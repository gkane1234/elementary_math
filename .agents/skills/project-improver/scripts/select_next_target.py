"""Automatic highest-leverage target selector for Project Improver.

Reads (or refreshes) ``scripts/output/quality_queue.json``, filters out:
  - generators above ``max_effort_tier`` (default ``2.0``, leaving ``4.0``
    missing-diagram / new-core items for human-led design)
  - generators that already have an open ``agent/*`` PR
  - generators that recently failed ``max_rounds`` or were flagged
    ``needs_wholesale_rewrite`` in ``scripts/output/improver_runs.jsonl``
    (unless ``retry_failed=True``)
  - optional ``course``, ``defect``, or explicit ``skip_generators`` filters

Returns a structured target payload ready for ``run_improver.py`` (Track 2:
Topic Quality Improver) or CLI inspection.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_QUEUE_PATH = REPO_ROOT / "scripts" / "output" / "quality_queue.json"
DEFAULT_RUNS_PATH = REPO_ROOT / "scripts" / "output" / "improver_runs.jsonl"

_BLOCKED_RUN_STATUSES = frozenset({"failed_max_rounds", "failed_deterministic", "needs_wholesale_rewrite"})


def slugify_generator(gen_key: str, max_len: int = 36) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(gen_key or "").lower()).strip("-")
    return (s[:max_len].rstrip("-")) or "generator"


def _load_recent_blocked_generators(runs_path: Path) -> set[str]:
    """Return generator keys whose most recent run failed max rounds or needed a rewrite."""
    if not runs_path.is_file():
        return set()
    latest_status: dict[str, str] = {}
    try:
        for raw in runs_path.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s:
                continue
            try:
                row = json.loads(s)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict):
                continue
            gen = str(row.get("generator") or "").strip()
            if not gen:
                # Infer from branch name agent/improve-<slug> (or legacy agent/auto-<slug>)
                branch = str(row.get("branch") or "")
                for prefix in ("agent/improve-", "agent/auto-"):
                    if branch.startswith(prefix):
                        gen = branch[len(prefix):]
                        break
            status = str(row.get("status") or "")
            if gen and status:
                latest_status[gen] = status
    except OSError:
        return set()

    return {g for g, st in latest_status.items() if st in _BLOCKED_RUN_STATUSES}


def select_highest_leverage_target(
    queue_data: dict[str, Any],
    *,
    course: str = "",
    defect: str = "",
    max_effort_tier: float = 2.0,
    rank_index: int = 0,
    skip_generators: set[str] | list[str] | tuple[str, ...] = (),
    open_pr_branches: set[str] | list[str] | tuple[str, ...] = (),
    runs_path: Path | None = None,
    retry_failed: bool = False,
) -> dict[str, Any]:
    """Pick the highest-leverage eligible generator from a quality_queue.json dict."""
    generators = queue_data.get("generators") or []
    explicit_skips = {str(g).strip() for g in skip_generators if str(g).strip()}
    open_branches = {str(b).strip() for b in open_pr_branches if str(b).strip()}
    blocked_recent = (
        set()
        if (retry_failed or runs_path is None)
        else _load_recent_blocked_generators(Path(runs_path))
    )

    course_f = course.strip().lower()
    defect_f = defect.strip().lower()

    eligible: list[dict[str, Any]] = []
    skipped_reasons: list[dict[str, str]] = []

    for g in generators:
        gen_key = str(g.get("generator") or "").strip()
        if not gen_key:
            continue
        slug = slugify_generator(gen_key)
        branch = f"agent/improve-{slug}"

        if gen_key in explicit_skips or slug in explicit_skips:
            skipped_reasons.append({"generator": gen_key, "reason": "explicit_skip"})
            continue
        if branch in open_branches:
            skipped_reasons.append({"generator": gen_key, "reason": f"open_pr ({branch})"})
            continue
        if not retry_failed and (gen_key in blocked_recent or slug in blocked_recent):
            skipped_reasons.append({"generator": gen_key, "reason": "recent_failed_or_rewrite"})
            continue

        effort = float(g.get("effort_tier", 2.0))
        if effort > float(max_effort_tier):
            skipped_reasons.append(
                {"generator": gen_key, "reason": f"effort_tier {effort} > {max_effort_tier}"}
            )
            continue

        if course_f and course_f not in [str(c).lower() for c in (g.get("courses") or [])]:
            continue
        if defect_f and defect_f not in {str(k).lower() for k in (g.get("defect_counts") or {})}:
            continue

        eligible.append(g)

    if not eligible:
        return {
            "selected": None,
            "eligible_count": 0,
            "skipped": skipped_reasons[:20],
        }

    idx = max(0, min(int(rank_index), len(eligible) - 1))
    chosen = eligible[idx]
    gen_key = str(chosen["generator"])
    affected_topics = chosen.get("affected_topics") or []
    all_affected_ids = [str(t["type_id"]) for t in affected_topics if t.get("type_id")]
    sample_types = all_affected_ids[:5]
    branch = f"agent/improve-{slugify_generator(gen_key)}"

    defect_summary = ", ".join(
        f"{k} ({v})" for k, v in (chosen.get("defect_counts") or {}).items()
    )
    title = f"Improve `{gen_key}` quality across {len(all_affected_ids)} topic(s) ({defect_summary})"
    body = str(chosen.get("backlog_markdown") or "").strip()
    if not body:
        body = (
            f"- [ ] **{title}**\n"
            f"  - **Scope:** Generator `{gen_key}` affecting {', '.join(f'`{t}`' for t in sample_types)}.\n"
            f"  <!-- kind: generation --> <!-- sample-types: {', '.join(sample_types)} -->"
        )

    return {
        "selected": {
            "generator": gen_key,
            "branch": branch,
            "title": title,
            "body": body,
            "kind": "generation",
            "human_led": False,
            "sample_types": sample_types,
            "all_affected_types": all_affected_ids,
            "before_leverage": chosen.get("leverage"),
            "before_defect_score": chosen.get("total_defect_score", 0),
            "before_effort_tier": chosen.get("effort_tier"),
            "before_defect_counts": chosen.get("defect_counts") or {},
            "courses": chosen.get("courses") or [],
            "seed_salt": queue_data.get("seed_salt") or "",
        },
        "eligible_count": len(eligible),
        "skipped": skipped_reasons[:20],
    }


def compute_leverage_delta(
    before_target: dict[str, Any],
    after_queue_data: dict[str, Any],
) -> dict[str, Any]:
    """Compare a generator's defect score before vs. after a Coder fix."""
    gen_key = str(before_target.get("generator") or "")
    before_score = int(before_target.get("before_defect_score") or 0)
    before_defects = dict(before_target.get("before_defect_counts") or {})

    after_gen = None
    for g in after_queue_data.get("generators") or []:
        if str(g.get("generator") or "") == gen_key:
            after_gen = g
            break

    after_score = int(after_gen.get("total_defect_score", 0)) if after_gen else 0
    after_defects = dict(after_gen.get("defect_counts") or {}) if after_gen else {}
    delta = after_score - before_score
    improved = after_score < before_score

    return {
        "generator": gen_key,
        "before_defect_score": before_score,
        "after_defect_score": after_score,
        "score_delta": delta,
        "improved": improved,
        "before_defect_counts": before_defects,
        "after_defect_counts": after_defects,
    }


def refresh_quality_queue(
    python_bin: str,
    repo_root: Path = REPO_ROOT,
    *,
    out_path: Path = DEFAULT_QUEUE_PATH,
    seed_salt: str = "",
) -> dict[str, Any]:
    """Run scripts/quality_queue.py to produce a fresh quality_queue.json."""
    cmd = [python_bin, "scripts/quality_queue.py", "--out", str(out_path)]
    if seed_salt:
        cmd.extend(["--seed-salt", seed_salt])
    env = dict(**__import__("os").environ)
    env["PYTHONPATH"] = str(repo_root)
    env["QE_LOG_GENERATED"] = "0"
    proc = subprocess.run(
        cmd,
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"quality_queue.py failed (rc={proc.returncode}): {proc.stderr or proc.stdout}")
    return json.loads(Path(out_path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue-file", default=str(DEFAULT_QUEUE_PATH))
    parser.add_argument("--runs-file", default=str(DEFAULT_RUNS_PATH))
    parser.add_argument("--refresh", action="store_true", help="Re-run quality_queue.py before selecting.")
    parser.add_argument("--course", default="", help="Filter by course prefix (g6, pa, a1, a2, geo, pc, calc).")
    parser.add_argument("--defect", default="", help="Filter by defect code (stuck_pool, chapter_collision, etc.).")
    parser.add_argument("--max-effort-tier", type=float, default=2.0)
    parser.add_argument("--rank-index", type=int, default=0)
    parser.add_argument("--skip", default="", help="Comma-separated generator keys to skip.")
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args(argv)

    qpath = Path(args.queue_file)
    if args.refresh or not qpath.is_file():
        queue_data = refresh_quality_queue(sys.executable, REPO_ROOT, out_path=qpath)
    else:
        queue_data = json.loads(qpath.read_text(encoding="utf-8"))

    skips = [s.strip() for s in args.skip.split(",") if s.strip()]
    res = select_highest_leverage_target(
        queue_data,
        course=args.course,
        defect=args.defect,
        max_effort_tier=args.max_effort_tier,
        rank_index=args.rank_index,
        skip_generators=skips,
        runs_path=Path(args.runs_file),
        retry_failed=args.retry_failed,
    )
    print(json.dumps(res, indent=2))
    return 0 if res["selected"] is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
