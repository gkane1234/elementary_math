"""Read-only local monitoring dashboard for Project Improver.

Serves a live, auto-refreshing overview at ``http://127.0.0.1:8788/`` showing:
  1. Live / latest Project Improver run telemetry (``scripts/output/improver_state.json``,
     ``scripts/output/improver_runs.jsonl``, and open ``agent/*`` Draft PRs via ``gh``)
  2. ``BACKLOG.md`` & ``PROGRESS.md`` metrics (done vs. remaining by kind & human-led)
  3. Repo-wide Quality Queue leverage leaderboard (``scripts/output/quality_queue.json``)
     with client-side copy-to-clipboard for ``BACKLOG.md`` candidate blocks
  4. Learning Judge & Rubric health (``QUALITY_RUBRIC.md``, ``UX_RUBRIC.md``,
     ``DISAGREEMENT_LOG.md``, ``.agents/skills/project-improver/calibration.jsonl``,
     and ``scripts/output/rubric_eval_latest.json``)

Strictly read-only: binds to ``127.0.0.1`` by default and rejects all non-GET/HEAD
HTTP methods with ``405 Method Not Allowed``.
"""

from __future__ import annotations

import argparse
from collections import Counter, deque
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]

_GH_CACHE_LOCK = threading.Lock()
_GH_CACHE_BY_ROOT: dict[str, dict[str, Any]] = {}
_GH_CACHE_TTL_SEC = 15.0

_FILE_CACHE_LOCK = threading.Lock()
_FILE_PARSE_CACHE: dict[tuple[str, str], tuple[tuple[int, int] | None, Any]] = {}

_CRITERION_RE = re.compile(r"^\s*(\d+)\.\s+\*\*(.+?)\*\*(.*)$")


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _file_stat_sig(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _cached_file_parse(
    path: Path,
    parser_key: str,
    parse_fn: Callable[[Path], Any],
    default_fn: Callable[[], Any],
) -> tuple[Any, tuple[int, int] | None]:
    """Return cached parse result keyed on (path, parser_key, mtime_ns, size)."""
    sig = _file_stat_sig(path)
    cache_key = (str(path), parser_key)
    with _FILE_CACHE_LOCK:
        hit = _FILE_PARSE_CACHE.get(cache_key)
        if hit is not None and hit[0] == sig:
            return hit[1], sig
    value = default_fn() if sig is None else parse_fn(path)
    with _FILE_CACHE_LOCK:
        _FILE_PARSE_CACHE[cache_key] = (sig, value)
    return value, sig


def _read_json_if_exists(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _read_jsonl_if_exists(path: Path, max_rows: int = 200) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    tail: deque[str] = deque(maxlen=max_rows)
    try:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    tail.append(line)
    except OSError:
        return []
    rows: list[dict[str, Any]] = []
    for raw in tail:
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                rows.append(obj)
        except json.JSONDecodeError:
            continue
    return rows


def _parse_backlog_summary(backlog_path: Path) -> dict[str, Any]:
    if not backlog_path.is_file():
        return {
            "exists": False,
            "done_count": 0,
            "remaining_count": 0,
            "done_by_kind": {},
            "remaining_by_kind": {},
            "human_led_remaining": 0,
            "next_items": [],
        }

    lines = backlog_path.read_text(encoding="utf-8").splitlines()
    done_by_kind: Counter[str] = Counter()
    rem_by_kind: Counter[str] = Counter()
    done_count = 0
    rem_count = 0
    human_led_rem = 0
    next_items: list[dict[str, Any]] = []
    current_section = "Backlog"

    i = 0
    while i < len(lines):
        line = lines[i]
        sec_m = re.match(r"^##\s+(.+)$", line.strip())
        if sec_m:
            current_section = sec_m.group(1).strip()
            i += 1
            continue

        item_m = re.match(r"^- \[([ xX])\]\s+(.*)$", line)
        if not item_m:
            i += 1
            continue

        is_done = item_m.group(1).lower() == "x"
        raw_title = re.sub(r"\*\*", "", item_m.group(2)).strip()
        block = [line]
        i += 1
        while i < len(lines) and (
            lines[i].startswith("  ")
            or lines[i].startswith("\t")
            or lines[i].strip() == ""
        ):
            if lines[i].strip() == "" and i + 1 < len(lines) and (
                re.match(r"^- \[[ xX]\]", lines[i + 1]) or lines[i + 1].startswith("## ")
            ):
                break
            block.append(lines[i])
            i += 1
        body = "\n".join(block)

        sample_types: list[str] = []
        for sm in re.finditer(r"<!--\s*sample-types\s*:\s*([^>]+?)\s*-->", body, re.I):
            for part in re.split(r"[,\s]+", sm.group(1).strip()):
                tid = part.strip("`'\" ")
                if tid and tid not in sample_types:
                    sample_types.append(tid)

        km = re.search(r"<!--\s*kind\s*:\s*(generation|web|docs)\s*-->", body, re.I)
        if km:
            kind = km.group(1).lower()
        elif sample_types:
            kind = "generation"
        elif re.search(r"(?:^|\W)(?:auth\.ts|package\.json|(?:app|components|lib)/[^\s`]+|\.(?:ts|tsx|mjs)\b)", body):
            kind = "web"
        else:
            kind = "generation"

        human_led = bool(re.search(r"<!--\s*human-led\s*-->", body, re.I))

        if is_done:
            done_count += 1
            done_by_kind[kind] += 1
        else:
            rem_count += 1
            rem_by_kind[kind] += 1
            if human_led:
                human_led_rem += 1
            if len(next_items) < 20:
                next_items.append(
                    {
                        "index": rem_count - 1,
                        "title": raw_title,
                        "section": current_section,
                        "kind": kind,
                        "human_led": human_led,
                        "sample_types": sample_types,
                    }
                )

    total = done_count + rem_count
    return {
        "exists": True,
        "total_count": total,
        "done_count": done_count,
        "remaining_count": rem_count,
        "completion_pct": round(100.0 * done_count / total, 1) if total else 0.0,
        "done_by_kind": dict(done_by_kind),
        "remaining_by_kind": dict(rem_by_kind),
        "human_led_remaining": human_led_rem,
        "next_items": next_items,
    }


def _parse_progress_entries(progress_path: Path, limit: int = 12) -> list[dict[str, str]]:
    if not progress_path.is_file():
        return []
    text = progress_path.read_text(encoding="utf-8")
    # Strip HTML comments so format examples aren't parsed as real entries
    text = re.sub(r"<!--[\s\S]*?-->", "", text)
    entries: list[dict[str, str]] = []
    current: dict[str, Any] | None = None

    for line in text.splitlines():
        hm = re.match(r"^##\s+(\d{4}-\d{2}-\d{2})\s+—\s+(.+)$", line.strip())
        if hm:
            if current:
                entries.append(
                    {
                        "date": current["date"],
                        "title": current["title"],
                        "summary": " ".join(current["lines"])[:360],
                    }
                )
            current = {"date": hm.group(1), "title": hm.group(2).strip(), "lines": []}
        elif current is not None and line.strip():
            current["lines"].append(line.strip().lstrip("- ").strip())

    if current:
        entries.append(
            {
                "date": current["date"],
                "title": current["title"],
                "summary": " ".join(current["lines"])[:360],
            }
        )
    return list(reversed(entries))[:limit]


def _parse_rubric_doc(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"exists": False, "count": 0, "cap": 10, "criteria": []}
    text = path.read_text(encoding="utf-8")
    in_crit = False
    criteria: list[dict[str, Any]] = []
    for line in text.splitlines():
        if re.match(r"^##\s+Criteria\b", line.strip(), re.I):
            in_crit = True
            continue
        if in_crit and line.strip().startswith("## "):
            break
        if not in_crit:
            continue
        m = _CRITERION_RE.match(line)
        if m:
            criteria.append(
                {
                    "number": int(m.group(1)),
                    "title": m.group(2).strip().rstrip(":"),
                    "body": m.group(3).strip(),
                    "is_seed": "*(seed criterion)*" in line.lower(),
                }
            )
    return {"exists": True, "count": len(criteria), "cap": 10, "criteria": criteria}


def _parse_disagreement_markdown(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    text = re.sub(r"<!--[\s\S]*?-->", "", path.read_text(encoding="utf-8"))
    items: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in text.splitlines():
        hm = re.match(r"^##\s+(.+)$", line.strip())
        if hm:
            if current:
                items.append(current)
            current = {"heading": hm.group(1).strip(), "details": ""}
        elif current is not None and line.strip():
            current["details"] = (current["details"] + " " + line.strip()).strip()[:400]
    if current:
        items.append(current)
    return list(reversed(items))[:20]


def _query_open_agent_prs(repo_root: Path) -> tuple[list[dict[str, Any]], bool]:
    cache_key = str(Path(repo_root).resolve())
    now = time.monotonic()
    with _GH_CACHE_LOCK:
        entry = _GH_CACHE_BY_ROOT.get(cache_key)
        if entry is not None and (now - float(entry["ts"])) < _GH_CACHE_TTL_SEC:
            return list(entry["prs"]), bool(entry["available"])

    gh_bin = shutil.which("gh") or (
        r"C:\Program Files\GitHub CLI\gh.exe"
        if Path(r"C:\Program Files\GitHub CLI\gh.exe").is_file()
        else ""
    )
    if not gh_bin:
        with _GH_CACHE_LOCK:
            _GH_CACHE_BY_ROOT[cache_key] = {"ts": now, "prs": [], "available": False}
        return [], False

    try:
        proc = subprocess.run(
            [
                gh_bin,
                "pr",
                "list",
                "--state",
                "open",
                "--json",
                "number,title,headRefName,url,isDraft,updatedAt",
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=6,
        )
        if proc.returncode == 0:
            all_prs = json.loads(proc.stdout or "[]")
            agent_prs = [
                p for p in all_prs if str(p.get("headRefName", "")).startswith("agent/")
            ]
            with _GH_CACHE_LOCK:
                _GH_CACHE_BY_ROOT[cache_key] = {"ts": now, "prs": agent_prs, "available": True}
            return agent_prs, True
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass

    with _GH_CACHE_LOCK:
        _GH_CACHE_BY_ROOT[cache_key] = {"ts": now, "prs": [], "available": False}
    return [], False


def _parse_quality_queue_compact(path: Path) -> dict[str, Any]:
    raw_queue = _read_json_if_exists(path)
    if not isinstance(raw_queue, dict):
        return {"available": False, "generators": [], "defect_counts": {}}
    return {
        "available": True,
        "generated_at": raw_queue.get("generated_at"),
        "seed_salt": raw_queue.get("seed_salt"),
        "total_ready_types_scanned": raw_queue.get("total_ready_types_scanned", 0),
        "healthy_types_count": raw_queue.get("healthy_types_count", 0),
        "flagged_types_count": raw_queue.get("flagged_types_count", 0),
        "health_pct": raw_queue.get("health_pct", 0.0),
        "total_generators_scanned": raw_queue.get("total_generators_scanned", 0),
        "flagged_generators_count": raw_queue.get("flagged_generators_count", 0),
        "defect_counts": raw_queue.get("defect_counts") or {},
        "generators": (raw_queue.get("generators") or [])[:50],
    }


def collect_dashboard_snapshot_with_etag(
    repo_root: Path = ROOT,
    *,
    include_gh: bool = True,
) -> tuple[dict[str, Any], str]:
    """Read-only aggregation with mtime/size file caching and a content ETag."""
    root = Path(repo_root)
    out_dir = root / "scripts" / "output"
    sig_parts: list[Any] = []

    live_state, s1 = _cached_file_parse(out_dir / "improver_state.json", "json", _read_json_if_exists, lambda: None)
    runs, s2 = _cached_file_parse(
        out_dir / "improver_runs.jsonl",
        "jsonl:100",
        lambda p: _read_jsonl_if_exists(p, max_rows=100),
        list,
    )
    backlog, s3 = _cached_file_parse(
        root / "BACKLOG.md",
        "backlog",
        _parse_backlog_summary,
        lambda: _parse_backlog_summary(root / "BACKLOG.md"),
    )
    progress, s4 = _cached_file_parse(root / "PROGRESS.md", "progress", _parse_progress_entries, list)
    quality_queue, s5 = _cached_file_parse(
        out_dir / "quality_queue.json",
        "quality_queue",
        _parse_quality_queue_compact,
        lambda: {"available": False, "generators": [], "defect_counts": {}},
    )
    quality_rubric, s6 = _cached_file_parse(
        root / "QUALITY_RUBRIC.md",
        "rubric",
        _parse_rubric_doc,
        lambda: {"exists": False, "count": 0, "cap": 10, "criteria": []},
    )
    ux_rubric, s7 = _cached_file_parse(
        root / "UX_RUBRIC.md",
        "rubric",
        _parse_rubric_doc,
        lambda: {"exists": False, "count": 0, "cap": 10, "criteria": []},
    )
    disagreement_md, s8 = _cached_file_parse(
        root / "DISAGREEMENT_LOG.md",
        "disagree",
        _parse_disagreement_markdown,
        list,
    )
    cal_cases, s9 = _cached_file_parse(
        root / ".agents" / "skills" / "project-improver" / "calibration.jsonl",
        "jsonl:300",
        lambda p: _read_jsonl_if_exists(p, max_rows=300),
        list,
    )
    rubric_eval, s10 = _cached_file_parse(
        out_dir / "rubric_eval_latest.json",
        "json",
        _read_json_if_exists,
        lambda: None,
    )

    open_prs, gh_available = _query_open_agent_prs(root) if include_gh else ([], False)
    sig_parts.extend([s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, gh_available, open_prs])
    etag = '"' + hashlib.sha256(json.dumps(sig_parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:20] + '"'

    passed_statuses = {"draft_pr_opened", "dry_run_passed", "branch_pushed_no_gh", "branch_pushed_gh_failed"}
    passed_runs = [r for r in runs if r.get("status") in passed_statuses]
    rounds_list = [len(r.get("rounds") or []) for r in passed_runs if r.get("rounds")]

    run_metrics = {
        "total_runs": len(runs),
        "passed_runs": len(passed_runs),
        "pass_rate_pct": round(100.0 * len(passed_runs) / len(runs), 1) if runs else None,
        "avg_rounds_to_pass": round(sum(rounds_list) / len(rounds_list), 2) if rounds_list else None,
    }

    cal_summary = {
        "total_cases": len(cal_cases),
        "pass_anchors": sum(1 for c in cal_cases if str(c.get("human_verdict")).upper() == "PASS"),
        "fail_cases": sum(1 for c in cal_cases if str(c.get("human_verdict")).upper() == "FAIL"),
        "disagreements": sum(1 for c in cal_cases if c.get("source") == "disagreement"),
        "train_cases": sum(1 for c in cal_cases if c.get("split", "train") == "train"),
        "holdout_cases": sum(1 for c in cal_cases if c.get("split") == "holdout"),
        "recent_cases": list(reversed(cal_cases))[:20],
    }

    snap = {
        "snapshot_at": _utc_iso(),
        "read_only": True,
        "live_state": live_state,
        "run_metrics": run_metrics,
        "recent_runs": list(reversed(runs))[:20],
        "gh_available": gh_available,
        "open_agent_prs": open_prs,
        "backlog": backlog,
        "progress": progress,
        "quality_queue": quality_queue,
        "judge": {
            "quality_rubric": quality_rubric,
            "ux_rubric": ux_rubric,
            "calibration": cal_summary,
            "disagreement_log": disagreement_md,
            "latest_eval": rubric_eval,
        },
    }
    return snap, etag


def collect_dashboard_snapshot(
    repo_root: Path = ROOT,
    *,
    include_gh: bool = True,
) -> dict[str, Any]:
    """Read-only aggregation of all Project Improver telemetry and repo artifacts."""
    snap, _etag = collect_dashboard_snapshot_with_etag(repo_root, include_gh=include_gh)
    return snap


DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Project Improver Dashboard (Read-Only)</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" />
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
  <style>
    :root {
      --bg: #0f172a;
      --panel: #1e293b;
      --panel-alt: #273449;
      --border: #334155;
      --text: #f1f5f9;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
    }
    header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 16px 24px;
      border-bottom: 1px solid var(--border);
      background: #0b1120;
      position: sticky;
      top: 0;
      z-index: 10;
    }
    header h1 { margin: 0; font-size: 1.15rem; font-weight: 650; }
    .sub { color: var(--muted); font-size: 0.82rem; }
    .controls { display: flex; align-items: center; gap: 10px; font-size: 0.84rem; }
    button, select, input {
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 6px 10px;
      font-size: 0.82rem;
    }
    button { cursor: pointer; }
    button:hover { border-color: var(--accent); }
    main { max-width: 1360px; margin: 0 auto; padding: 20px 24px 48px; }
    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }
    .kpi-label { color: var(--muted); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; }
    .kpi-val { font-size: 1.55rem; font-weight: 700; margin: 4px 0 2px; }
    .grid-2 {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(440px, 1fr));
      gap: 16px;
      margin-bottom: 18px;
    }
    h2 { margin: 0 0 10px; font-size: 1rem; font-weight: 600; }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.73rem;
      font-weight: 600;
      background: var(--panel-alt);
      border: 1px solid var(--border);
    }
    .badge.green { color: #86efac; border-color: #166534; background: #052e16; }
    .badge.amber { color: #fde68a; border-color: #92400e; background: #451a03; }
    .badge.red { color: #fca5a5; border-color: #991b1b; background: #450a0a; }
    .badge.blue { color: #7dd3fc; border-color: #075985; background: #082f49; }
    table { width: 100%; border-collapse: collapse; font-size: 0.83rem; }
    th, td { text-align: left; padding: 8px 9px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { color: var(--muted); font-weight: 600; font-size: 0.76rem; text-transform: uppercase; }
    code { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 0.8rem; color: #bae6fd; }
    .bar-track { height: 8px; background: #0b1120; border-radius: 999px; overflow: hidden; margin-top: 6px; }
    .bar-fill { height: 100%; background: var(--green); transition: width 0.3s ease; }
    .list-item { padding: 8px 0; border-bottom: 1px solid var(--border); font-size: 0.84rem; }
    .list-item:last-child { border-bottom: none; }
    .math-box {
      background: #0b1120;
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 8px 10px;
      margin-top: 6px;
      overflow-x: auto;
    }
    .filter-row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; align-items: center; }
    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Project Improver Dashboard <span class="badge blue">Read-Only</span></h1>
      <div class="sub" id="updatedAt">Loading snapshot…</div>
    </div>
    <div class="controls">
      <label><input type="checkbox" id="autoPoll" checked /> Live poll (3s)</label>
      <button type="button" id="refreshBtn">Refresh now</button>
    </div>
  </header>

  <main>
    <section class="kpis" id="kpiGrid"></section>

    <div class="grid-2">
      <section class="card">
        <h2>1. Live / Latest Improver Run &amp; Open Agent PRs</h2>
        <div id="liveRunBox"></div>
        <div id="openPrsBox" style="margin-top:12px;"></div>
      </section>

      <section class="card">
        <h2>2. Backlog &amp; Recent Progress</h2>
        <div id="backlogBox"></div>
        <div id="progressBox" style="margin-top:12px;"></div>
      </section>
    </div>

    <section class="card" style="margin-bottom:18px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <h2>3. Repo Quality Queue (Leverage per Shared Generator)</h2>
        <span class="sub" id="queueMeta"></span>
      </div>
      <div class="filter-row">
        <input type="search" id="genSearch" placeholder="Filter generator or type_id…" style="min-width:220px;" />
        <select id="defectFilter">
          <option value="">All defects</option>
        </select>
        <select id="courseFilter">
          <option value="">All courses</option>
          <option value="g6">g6</option>
          <option value="pa">pa</option>
          <option value="a1">a1</option>
          <option value="a2">a2</option>
          <option value="geo">geo</option>
          <option value="pc">pc</option>
          <option value="calc">calc</option>
        </select>
      </div>
      <div id="queueTableBox"></div>
    </section>

    <div class="grid-2">
      <section class="card">
        <h2>4A. Quality &amp; UX Rubrics (10-Criteria Cap)</h2>
        <div id="rubricBox"></div>
      </section>

      <section class="card">
        <h2>4B. Learning Judge Calibration &amp; Disagreements</h2>
        <div id="calibrationBox"></div>
      </section>
    </div>
  </main>

  <script>
    let latestData = null;
    let lastEtag = null;
    let lastDefectSig = "";

    function esc(s) {
      return String(s == null ? "" : s)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function statusBadge(status) {
      const s = String(status || "idle");
      if (s === "running") return `<span class="badge blue">RUNNING</span>`;
      if (s.includes("passed") || s === "draft_pr_opened" || s === "PASS") return `<span class="badge green">${esc(s)}</span>`;
      if (s.includes("fail") || s === "FAIL") return `<span class="badge red">${esc(s)}</span>`;
      return `<span class="badge amber">${esc(s)}</span>`;
    }

    function renderMathSnippet(latex) {
      const raw = String(latex || "");
      if (window.katex && raw) {
        try {
          return window.katex.renderToString(raw, { throwOnError: false, displayMode: false });
        } catch (_e) {}
      }
      return `<code>${esc(raw)}</code>`;
    }

    function renderKpis(d) {
      const b = d.backlog || {};
      const q = d.quality_queue || {};
      const j = (d.judge || {});
      const qr = j.quality_rubric || {};
      const cal = j.calibration || {};
      const rm = d.run_metrics || {};
      const ls = d.live_state;

      const runLabel = ls ? (ls.active ? `Round ${ls.current_round}/${ls.max_rounds}` : ls.status) : "Idle";
      const passRate = rm.pass_rate_pct != null ? `${rm.pass_rate_pct}% (${rm.passed_runs}/${rm.total_runs})` : "No runs logged yet";
      const healthVal = q.available ? `${q.health_pct}%` : "Not scanned";
      const healthSub = q.available ? `${q.healthy_types_count}/${q.total_ready_types_scanned} Ready types clean` : "Run scripts/quality_queue.py";

      let evalSub = `${cal.pass_anchors || 0} PASS anchors · ${cal.disagreements || 0} disagreements`;
      if (j.latest_eval && j.latest_eval.candidate && j.latest_eval.candidate.overall_accuracy != null) {
        evalSub += ` · Acc ${(j.latest_eval.candidate.overall_accuracy * 100).toFixed(0)}%`;
      }

      document.getElementById("kpiGrid").innerHTML = `
        <div class="card">
          <div class="kpi-label">Improver Status</div>
          <div class="kpi-val">${esc(runLabel)}</div>
          <div class="sub">Pass rate: ${esc(passRate)}</div>
        </div>
        <div class="card">
          <div class="kpi-label">Backlog Progress</div>
          <div class="kpi-val">${b.done_count || 0} / ${b.total_count || 0}</div>
          <div class="sub">${b.remaining_count || 0} remaining (${b.human_led_remaining || 0} human-led)</div>
          <div class="bar-track"><div class="bar-fill" style="width:${b.completion_pct || 0}%"></div></div>
        </div>
        <div class="card">
          <div class="kpi-label">Catalog Quality Health</div>
          <div class="kpi-val">${esc(healthVal)}</div>
          <div class="sub">${esc(healthSub)}</div>
          <div class="bar-track"><div class="bar-fill" style="width:${q.health_pct || 0}%"></div></div>
        </div>
        <div class="card">
          <div class="kpi-label">Learning Judge Rubric</div>
          <div class="kpi-val">${qr.count || 0} / ${qr.cap || 10}</div>
          <div class="sub">${esc(evalSub)}</div>
        </div>
      `;
    }

    function renderLiveAndPrs(d) {
      const ls = d.live_state;
      const box = document.getElementById("liveRunBox");
      if (!ls) {
        box.innerHTML = `<div class="sub">No live state recorded yet (<code>scripts/output/improver_state.json</code> will populate on the next <code>run_implementer.py</code> or <code>run_improver.py</code> run).</div>`;
      } else {
        const rounds = (ls.rounds || []).map(r =>
          `<div class="list-item"><strong>Round ${esc(r.round)}</strong> (${esc((r.commit_sha || "").slice(0, 8))}) — ${statusBadge(r.verdict)}
           ${(r.criticisms && r.criticisms.length) ? `<div class="sub" style="margin-top:4px;">${r.criticisms.map(esc).join(" · ")}</div>` : ""}</div>`
        ).join("");
        const prLink = ls.pr_url ? `<div><a href="${esc(ls.pr_url)}" target="_blank" rel="noreferrer">${esc(ls.pr_url)}</a></div>` : "";
        box.innerHTML = `
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;">
            <strong>${esc(ls.item_title || "(Preflight)")}</strong>
            ${statusBadge(ls.active ? "running" : ls.status)}
          </div>
          <div class="sub" style="margin-top:4px;">
            Phase: <code>${esc(ls.phase)}</code> · Kind: <code>${esc(ls.kind || "—")}</code> · Branch: <code>${esc(ls.branch || "—")}</code>
          </div>
          ${prLink}
          <div style="margin-top:8px;">${rounds}</div>
        `;
      }

      const prs = d.open_agent_prs || [];
      const prBox = document.getElementById("openPrsBox");
      if (prs.length) {
        prBox.innerHTML = `<div class="kpi-label" style="margin-bottom:4px;">Open agent/* PRs</div>` + prs.map(p =>
          `<div class="list-item"><a href="${esc(p.url)}" target="_blank" rel="noreferrer">#${esc(p.number)} ${esc(p.title)}</a>
           <span class="badge ${p.isDraft ? 'amber' : 'green'}">${p.isDraft ? 'DRAFT' : 'READY'}</span>
           <div class="sub"><code>${esc(p.headRefName)}</code></div></div>`
        ).join("");
      } else {
        prBox.innerHTML = `<div class="sub">${d.gh_available ? "No open agent/* PRs." : "GitHub CLI (gh) not signed in — open PR lookup skipped."}</div>`;
      }
    }

    function renderBacklog(d) {
      const b = d.backlog || {};
      const rem = b.remaining_by_kind || {};
      const nextItems = (b.next_items || []).slice(0, 6);
      document.getElementById("backlogBox").innerHTML = `
        <div class="sub" style="margin-bottom:8px;">
          Remaining by kind: <code>generation=${rem.generation || 0}</code> · <code>web=${rem.web || 0}</code> · <code>docs=${rem.docs || 0}</code>
        </div>
        <div class="kpi-label">Next unchecked items in BACKLOG.md</div>
        ${nextItems.map(it => `
          <div class="list-item">
            <span class="badge">${esc(it.kind)}</span>
            ${it.human_led ? '<span class="badge amber">human-led</span>' : ''}
            <strong>${esc(it.title)}</strong>
            <div class="sub">${esc(it.section)}${it.sample_types.length ? ' · ' + it.sample_types.map(t => '<code>' + esc(t) + '</code>').join(', ') : ''}</div>
          </div>
        `).join("") || '<div class="sub">Backlog empty.</div>'}
      `;

      const prog = (d.progress || []).slice(0, 4);
      document.getElementById("progressBox").innerHTML = `
        <div class="kpi-label">Recent completed entries (PROGRESS.md)</div>
        ${prog.map(p => `
          <div class="list-item">
            <strong>${esc(p.date)} — ${esc(p.title)}</strong>
            <div class="sub">${esc(p.summary)}</div>
          </div>
        `).join("") || '<div class="sub">No entries yet.</div>'}
      `;
    }

    function populateDefectDropdown(defectCounts) {
      const sig = JSON.stringify(defectCounts || {});
      if (sig === lastDefectSig) return;
      lastDefectSig = sig;
      const sel = document.getElementById("defectFilter");
      const current = sel.value;
      const keys = Object.keys(defectCounts || {});
      sel.innerHTML = `<option value="">All defects</option>` + keys.map(k =>
        `<option value="${esc(k)}">${esc(k)} (${defectCounts[k]})</option>`
      ).join("");
      sel.value = current;
    }

    function renderQueueTable(d) {
      const q = d.quality_queue || {};
      const meta = document.getElementById("queueMeta");
      const box = document.getElementById("queueTableBox");
      if (!q.available) {
        meta.textContent = "";
        box.innerHTML = `<div class="sub">No <code>scripts/output/quality_queue.json</code> found yet. Run <code>PYTHONPATH=. python scripts/quality_queue.py</code> to scan all Ready topics.</div>`;
        return;
      }
      meta.textContent = `Salt: ${q.seed_salt || "—"} · Scanned: ${q.generated_at || "—"} · ${q.flagged_generators_count} flagged generators`;

      const term = document.getElementById("genSearch").value.trim().toLowerCase();
      const defect = document.getElementById("defectFilter").value;
      const course = document.getElementById("courseFilter").value;

      const filtered = (q.generators || []).filter(g => {
        if (defect && !(g.defect_counts && g.defect_counts[defect])) return false;
        if (course && !(g.courses || []).includes(course)) return false;
        if (term) {
          const hay = (g.generator + " " + (g.affected_topics || []).map(t => t.type_id).join(" ")).toLowerCase();
          if (!hay.includes(term)) return false;
        }
        return true;
      });

      if (!filtered.length) {
        box.innerHTML = `<div class="sub">No flagged generators match the current filter.</div>`;
        return;
      }

      box.innerHTML = `
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Generator</th>
              <th>Leverage</th>
              <th>Fan-out</th>
              <th>Defects</th>
              <th>Affected Topics</th>
              <th>Backlog Snippet</th>
            </tr>
          </thead>
          <tbody>
            ${filtered.slice(0, 25).map((g, idx) => {
              const pills = Object.entries(g.defect_counts || {}).map(([k, v]) => {
                const cls = (k === "crash_or_invalid" || k === "stuck_pool") ? "red" : "amber";
                return `<span class="badge ${cls}">${esc(k)}:${esc(v)}</span>`;
              }).join(" ");
              const tids = (g.affected_topics || []).slice(0, 4).map(t => `<code>${esc(t.type_id)}</code>`).join(", ");
              const extra = (g.affected_topics || []).length > 4 ? ` <span class="sub">+${g.affected_topics.length - 4}</span>` : "";
              return `
                <tr>
                  <td>${idx + 1}</td>
                  <td><code>${esc(g.generator)}</code><div class="sub">${esc((g.courses || []).join(", "))}</div></td>
                  <td><strong>${esc(g.leverage)}</strong><div class="sub">${esc(g.total_defect_score)} / tier ${esc(g.effort_tier)}</div></td>
                  <td>${esc(g.affected_topic_count)} / ${esc(g.total_generator_topics)}</td>
                  <td>${pills}</td>
                  <td>${tids}${extra}</td>
                  <td><button type="button" data-copy-idx="${idx}">Copy MD</button></td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
      `;

      box.querySelectorAll("button[data-copy-idx]").forEach(btn => {
        btn.addEventListener("click", () => {
          const g = filtered[Number(btn.getAttribute("data-copy-idx"))];
          if (g && g.backlog_markdown && navigator.clipboard) {
            navigator.clipboard.writeText(g.backlog_markdown);
            const orig = btn.textContent;
            btn.textContent = "Copied!";
            setTimeout(() => { btn.textContent = orig; }, 1200);
          }
        });
      });
    }

    function renderJudge(d) {
      const j = d.judge || {};
      const qr = j.quality_rubric || {};
      const ur = j.ux_rubric || {};
      document.getElementById("rubricBox").innerHTML = `
        <div style="margin-bottom:8px;">
          <strong>QUALITY_RUBRIC.md</strong> <span class="badge ${qr.count > 10 ? 'red' : 'green'}">${qr.count || 0} / ${qr.cap || 10} criteria</span>
        </div>
        ${(qr.criteria || []).map(c => `
          <div class="list-item">
            <strong>${esc(c.number)}. ${esc(c.title)}</strong> ${c.is_seed ? '<span class="badge">seed</span>' : '<span class="badge blue">learned</span>'}
            <div class="sub">${esc(c.body)}</div>
          </div>
        `).join("")}
        <div style="margin-top:12px;">
          <strong>UX_RUBRIC.md</strong> <span class="badge green">${ur.count || 0} / ${ur.cap || 10} criteria</span>
        </div>
      `;

      const cal = j.calibration || {};
      const ev = j.latest_eval && j.latest_eval.candidate ? j.latest_eval.candidate : null;
      const evalHtml = ev ? `
        <div class="list-item">
          <strong>Latest Rubric Scorecard (${esc(ev.rubric_label)})</strong>:
          ${statusBadge(ev.perfect_agreement ? "PASS" : "WARN")}
          <div class="sub">
            Overall: ${((ev.overall_accuracy || 0) * 100).toFixed(1)}% (${ev.matched}/${ev.total}) ·
            Train: ${ev.train_accuracy != null ? (ev.train_accuracy * 100).toFixed(1) + '%' : '—'} ·
            Holdout: ${ev.holdout_accuracy != null ? (ev.holdout_accuracy * 100).toFixed(1) + '%' : '—'}
          </div>
        </div>
      ` : "";

      const cases = (cal.recent_cases || []).slice(0, 5);
      document.getElementById("calibrationBox").innerHTML = `
        <div class="sub" style="margin-bottom:8px;">
          Calibration cases: <strong>${cal.total_cases || 0}</strong>
          (${cal.pass_anchors || 0} PASS anchors · ${cal.fail_cases || 0} FAIL ·
           train=${cal.train_cases || 0}, holdout=${cal.holdout_cases || 0})
        </div>
        ${evalHtml}
        ${cases.map(c => `
          <div class="list-item">
            <code>${esc(c.id)}</code> · <code>${esc(c.type_id)}</code> (D=${esc(c.difficulty)}) ·
            Human: ${statusBadge(c.human_verdict)} <span class="badge">${esc(c.split || "train")}</span>
            <div class="math-box">${renderMathSnippet(c.prompt_latex)}</div>
            <div class="sub" style="margin-top:4px;">${esc(c.human_reason || "")}</div>
          </div>
        `).join("") || '<div class="sub">No calibration cases found yet.</div>'}
      `;
    }

    async function refreshSnapshot(force = false) {
      try {
        const headers = (!force && lastEtag) ? { "If-None-Match": lastEtag } : {};
        const res = await fetch("/api/snapshot", { cache: "no-store", headers });
        if (res.status === 304) return;
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        lastEtag = res.headers.get("ETag");
        const data = await res.json();
        latestData = data;
        document.getElementById("updatedAt").textContent = `Snapshot: ${data.snapshot_at}`;
        renderKpis(data);
        renderLiveAndPrs(data);
        renderBacklog(data);
        populateDefectDropdown((data.quality_queue || {}).defect_counts);
        renderQueueTable(data);
        renderJudge(data);
      } catch (err) {
        document.getElementById("updatedAt").textContent = `Refresh error: ${err.message}`;
      }
    }

    document.getElementById("refreshBtn").addEventListener("click", () => refreshSnapshot(true));
    document.getElementById("genSearch").addEventListener("input", () => latestData && renderQueueTable(latestData));
    document.getElementById("defectFilter").addEventListener("change", () => latestData && renderQueueTable(latestData));
    document.getElementById("courseFilter").addEventListener("change", () => latestData && renderQueueTable(latestData));

    setInterval(() => {
      if (!document.hidden && document.getElementById("autoPoll").checked) {
        refreshSnapshot(false);
      }
    }, 3000);

    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && document.getElementById("autoPoll").checked) {
        refreshSnapshot(false);
      }
    });

    window.addEventListener("DOMContentLoaded", () => refreshSnapshot(true));
  </script>
</body>
</html>
"""


def make_dashboard_handler(repo_root: Path = ROOT, *, include_gh: bool = True):
    class ReadOnlyDashboardHandler(BaseHTTPRequestHandler):
        def _send(
            self,
            code: int,
            content_type: str,
            payload: bytes,
            *,
            head_only: bool = False,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if not head_only:
                self.wfile.write(payload)

        def _reject_mutation(self) -> None:
            body = json.dumps({"error": "Method not allowed: Project Improver dashboard is strictly read-only."}).encode("utf-8")
            self.send_response(405)
            self.send_header("Allow", "GET, HEAD")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            self._reject_mutation()

        def do_PUT(self) -> None:  # noqa: N802
            self._reject_mutation()

        def do_PATCH(self) -> None:  # noqa: N802
            self._reject_mutation()

        def do_DELETE(self) -> None:  # noqa: N802
            self._reject_mutation()

        def do_HEAD(self) -> None:  # noqa: N802
            self._handle_read(head_only=True)

        def do_GET(self) -> None:  # noqa: N802
            self._handle_read(head_only=False)

        def _handle_read(self, *, head_only: bool) -> None:
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._send(200, "text/html; charset=utf-8", DASHBOARD_HTML.encode("utf-8"), head_only=head_only)
                return
            if parsed.path == "/healthz":
                self._send(200, "application/json; charset=utf-8", b'{"ok":true,"read_only":true}', head_only=head_only)
                return
            if parsed.path == "/api/snapshot":
                snap, etag = collect_dashboard_snapshot_with_etag(repo_root, include_gh=include_gh)
                inm = (self.headers.get("If-None-Match") or "").strip()
                if inm and inm == etag:
                    self.send_response(304)
                    self.send_header("ETag", etag)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                raw = json.dumps(snap, ensure_ascii=False).encode("utf-8")
                self._send(
                    200,
                    "application/json; charset=utf-8",
                    raw,
                    head_only=head_only,
                    extra_headers={"ETag": etag},
                )
                return
            self._send(404, "application/json; charset=utf-8", b'{"error":"Not found"}', head_only=head_only)

        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep terminal output quiet during 3s polling
            return

    return ReadOnlyDashboardHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8788,
    *,
    repo_root: Path = ROOT,
    include_gh: bool = True,
) -> ThreadingHTTPServer:
    handler_cls = make_dashboard_handler(repo_root, include_gh=include_gh)
    return ThreadingHTTPServer((host, port), handler_cls)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--no-gh", action="store_true", help="Skip querying GitHub CLI for open agent/* PRs.")
    parser.add_argument("--dump-json", action="store_true", help="Print one snapshot JSON to stdout and exit.")
    args = parser.parse_args(argv)

    if args.dump_json:
        snap = collect_dashboard_snapshot(ROOT, include_gh=not args.no_gh)
        print(json.dumps(snap, indent=2))
        return 0

    server = create_server(args.host, args.port, repo_root=ROOT, include_gh=not args.no_gh)
    actual_host, actual_port = server.server_address[:2]
    print(f"Project Improver Read-Only Dashboard listening on http://{actual_host}:{actual_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
