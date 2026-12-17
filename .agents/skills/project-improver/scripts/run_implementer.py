"""Antigravity run_workflow script for Track 1: Feature and Bug Backlog Implementer.

Orchestrates:
  1. Duplicate-PR guard (checks open agent/* PRs via gh)
  2. Pick top unchecked item from BACKLOG.md
  3. Isolated Coder agent (workspace="share") -> branch agent/<slug>
  4. Deterministic verification (pytest + scripts/ci_pr_samples.py + git diff)
  5. Brand-new read-only Independent Reviewer + Quality Judge (type_name="research")
     with ZERO visibility into the Coder's explanation (skipped when deterministic
     checks fail so mechanical failures bounce straight back to the Coder)
  6. Up to max_rounds (default 3) fix/review iterations
  7. Push branch + open DRAFT PR (triggering GitHub Actions PR Verify & Sample Report)
  8. Live telemetry writes to scripts/output/improver_state.json and
     scripts/output/improver_runs.jsonl for the read-only dashboard

Optional Args (passed via run_workflow Args dict):
  - dry_run (bool, default False): skip git push and gh pr create
  - max_rounds (int, default 3): max review/fix rounds
  - item_index (int, default 0): 0-based index among unchecked items in BACKLOG.md
  - allow_when_pr_open (bool, default False): bypass open agent/* PR guard
  - coder_model (str, default "inherit"): model tier for Coder
  - reviewer_model (str, default "inherit"): model tier for Independent Reviewer
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

# ---------------------------------------------------------------------------
# Testable helpers (safe to import outside run_workflow)
# ---------------------------------------------------------------------------

_WIN_EXEC_EXTS = (".exe", ".cmd", ".bat")


def _utc_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_windows_store_stub(path_str):
    norm = str(path_str or "").replace("/", "\\").lower()
    return "\\microsoft\\windowsapps\\" in norm


def _is_executable_file(path, *, is_windows=None):
    is_win = (os.name == "nt") if is_windows is None else bool(is_windows)
    p = Path(path)
    if not p.is_file():
        return False
    if is_win:
        if _is_windows_store_stub(p):
            return False
        if p.suffix.lower() not in _WIN_EXEC_EXTS:
            return False
        try:
            return p.stat().st_size > 0
        except OSError:
            return False
    return os.access(str(p), os.X_OK)


def _expand_win_candidates(directory, base_name):
    d = Path(directory)
    stem = base_name[:-4] if base_name.lower().endswith(_WIN_EXEC_EXTS) else base_name
    # Prefer .cmd for npm/npx batch wrappers and .exe for compiled binaries.
    if stem.lower() in ("npm", "npx"):
        exts = (".cmd", ".exe", ".bat")
    else:
        exts = (".exe", ".cmd", ".bat")
    return [d / f"{stem}{ext}" for ext in exts]


def _find_env_bin(
    name,
    *,
    repo_root=None,
    is_windows=None,
    env=None,
    home=None,
    which_fn=None,
):
    """Locate a working binary across macOS/Linux and Windows environments."""
    is_win = (os.name == "nt") if is_windows is None else bool(is_windows)
    env_map = os.environ if env is None else env
    home_dir = Path(home) if home is not None else Path.home()
    root_dir = Path(repo_root) if repo_root is not None else Path.cwd()
    which = shutil.which if which_fn is None else which_fn

    candidates = []

    # 1. Conda math312 environments (Windows + POSIX layouts)
    conda_roots = [
        home_dir / "opt" / "anaconda3",
        home_dir / "miniconda3",
        home_dir / "anaconda3",
    ]
    local_app_data = env_map.get("LOCALAPPDATA")
    if local_app_data:
        lad = Path(local_app_data)
        conda_roots.extend([lad / "miniconda3", lad / "anaconda3"])

    for croot in conda_roots:
        env_dir = croot / "envs" / "math312"
        if is_win:
            # Conda on Windows places python.exe at env root and tools in Scripts/
            candidates.extend(_expand_win_candidates(env_dir, name))
            candidates.extend(_expand_win_candidates(env_dir / "Scripts", name))
        else:
            candidates.append(env_dir / "bin" / name)

    # 2. Local project virtualenvs (.venv / venv)
    for venv_name in (".venv", "venv"):
        vdir = root_dir / venv_name
        if is_win:
            candidates.extend(_expand_win_candidates(vdir / "Scripts", name))
        else:
            candidates.append(vdir / "bin" / name)

    for cand in candidates:
        if _is_executable_file(cand, is_windows=is_win):
            return str(cand)

    # 3. Single-pass PATH scan (skips WindowsApps stubs so later real dirs in PATH still match)
    path_arg = env_map.get("PATH")
    if path_arg:
        for entry in path_arg.split(os.pathsep):
            entry = entry.strip().strip('"')
            if not entry or _is_windows_store_stub(entry + os.sep):
                continue
            entry_dir = Path(entry)
            if is_win:
                for cand in _expand_win_candidates(entry_dir, name):
                    if _is_executable_file(cand, is_windows=True):
                        return str(cand)
            else:
                cand = entry_dir / name
                if _is_executable_file(cand, is_windows=False):
                    return str(cand)
    elif which_fn is not None:
        found = which(name)
        if found and _is_executable_file(found, is_windows=is_win):
            return str(found)

    # 4. Windows standard per-user / system install locations
    if is_win:
        win_fallbacks = []
        low = name.lower()
        prog_files = Path(env_map.get("ProgramFiles", r"C:\Program Files"))
        lad = Path(local_app_data) if local_app_data else (home_dir / "AppData" / "Local")

        if low in ("python", "python3", "python.exe"):
            if sys.executable and _is_executable_file(sys.executable, is_windows=True):
                win_fallbacks.append(Path(sys.executable))
            win_fallbacks.append(lad / "Python" / "bin" / "python.exe")
            py_prog = lad / "Programs" / "Python"
            if py_prog.is_dir():
                for sub in sorted(py_prog.glob("Python*"), reverse=True):
                    win_fallbacks.append(sub / "python.exe")
        elif low in ("node", "npm", "npx", "node.exe", "npm.cmd", "npx.cmd"):
            portable_root = lad / "nodejs-portable"
            if portable_root.is_dir():
                for sub in sorted(portable_root.glob("node-*"), reverse=True):
                    win_fallbacks.extend(_expand_win_candidates(sub, name))
            win_fallbacks.extend(_expand_win_candidates(prog_files / "nodejs", name))
        elif low in ("gh", "gh.exe"):
            win_fallbacks.append(prog_files / "GitHub CLI" / "gh.exe")
            win_fallbacks.append(lad / "Programs" / "GitHub CLI" / "gh.exe")

        for fb in win_fallbacks:
            if _is_executable_file(fb, is_windows=True):
                return str(fb)

    return ""


def _link_node_modules(root_nm, target_nm, *, is_windows=None):
    """Link root node_modules into a shared worktree (symlink or Windows junction)."""
    is_win = (os.name == "nt") if is_windows is None else bool(is_windows)
    src = Path(root_nm).resolve()
    dst = Path(target_nm)
    if dst.exists():
        return True
    if not src.exists():
        return False
    try:
        os.symlink(str(src), str(dst), target_is_directory=True)
        return dst.exists()
    except OSError:
        if not is_win:
            return False
    try:
        proc = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(dst), str(src)],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return proc.returncode == 0 and dst.exists()
    except (OSError, subprocess.SubprocessError):
        return False


def _make_blind_reviewer_salt(round_num=1):
    """Generate a fresh per-round Reviewer audit salt unknown to the Coder at coding time."""
    return f"rev-r{int(round_num)}-{uuid.uuid4().hex[:10]}"


def _build_ci_samples_cmd(python_bin, ws_dir, sample_types, commit_sha="", *, seed_salt=""):
    """Build command for scripts/ci_pr_samples.py, auto-enabling --strict & --seed-salt when supported."""
    script_path = Path(ws_dir) / "scripts" / "ci_pr_samples.py"
    cmd = [python_bin, "scripts/ci_pr_samples.py", "--types", ",".join(sample_types)]
    uses_strict = False
    try:
        src = script_path.read_text(encoding="utf-8")
    except OSError:
        src = ""
    if "--strict" in src:
        cmd.append("--strict")
        uses_strict = True
    resolved_salt = str(seed_salt).strip() if seed_salt else (str(commit_sha)[:12] if commit_sha else "")
    if resolved_salt and "--seed-salt" in src:
        cmd.extend(["--seed-salt", resolved_salt])
    return cmd, uses_strict


def _check_forbidden_effort_edits(ws_dir, base_ref="origin/main", allow_effort_edit=False):
    """Return any modified question_engine/ml/effort*.py paths unless explicitly allowed."""
    if allow_effort_edit:
        return []
    base = str(base_ref or "origin/main").strip()
    rc, _, _ = _run(["git", "rev-parse", "--verify", base], ws_dir, timeout=15)
    diff_range = f"{base}...HEAD" if rc == 0 else "HEAD~1..HEAD"
    d_rc, out, _ = _run(["git", "diff", "--name-only", diff_range], ws_dir, timeout=30)
    if d_rc != 0:
        return []
    forbidden = []
    for raw in out.splitlines():
        rel = raw.strip().replace("\\", "/")
        if rel.startswith("question_engine/ml/effort") and rel.endswith(".py"):
            forbidden.append(rel)
    return forbidden


def _write_improver_state(repo_root, state):
    """Atomically write live workflow telemetry to scripts/output/improver_state.json."""
    out_dir = Path(repo_root) / "scripts" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "improver_state.json"
    tmp = out_dir / f".improver_state.{os.getpid()}.tmp"
    payload = dict(state)
    payload["updated_at"] = _utc_iso()
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(target))
    return target


def _append_improver_run(repo_root, record):
    """Append a completed workflow run record to scripts/output/improver_runs.jsonl."""
    out_dir = Path(repo_root) / "scripts" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "improver_runs.jsonl"
    row = dict(record)
    row.setdefault("finished_at", _utc_iso())
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    return target


def _run(cmd, cwd, timeout=300, extra_env=None):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(cwd)
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _find_prior_failed_run(repo_root, branch_name, generator=None):
    """Return prior failed run metadata (criticisms, last commit) if the latest run for this branch/generator failed."""
    runs_path = Path(repo_root) / "scripts" / "output" / "improver_runs.jsonl"
    if not runs_path.is_file():
        return None
    latest = None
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
            row_branch = str(row.get("branch") or "").strip()
            row_gen = str(row.get("generator") or "").strip()
            if (branch_name and row_branch == branch_name) or (generator and row_gen == generator):
                latest = row
    except OSError:
        return None

    if not latest:
        return None
    status = str(latest.get("status") or "")
    if status not in ("failed_max_rounds", "failed_deterministic", "failed"):
        return None

    criticisms = list(latest.get("final_criticisms") or [])
    last_commit = None
    rounds = latest.get("rounds") or []
    if rounds and isinstance(rounds, list):
        last_r = rounds[-1]
        if isinstance(last_r, dict):
            last_commit = last_r.get("commit_sha")
            if not criticisms:
                criticisms = list(last_r.get("criticisms") or [])
    return {
        "status": status,
        "criticisms": criticisms,
        "last_commit": last_commit,
        "finished_at": latest.get("finished_at"),
    }


def _detect_resume_branch(repo_root, branch_name, base_ref="origin/main"):
    """Return (commit_sha, commits_ahead) if local branch_name exists with commits ahead of base_ref, else (None, 0)."""
    rc, out, _ = _run(["git", "rev-parse", "--verify", f"refs/heads/{branch_name}"], repo_root, timeout=15)
    if rc != 0 or not out.strip():
        return None, 0
    commit_sha = out.strip()
    base_rc, _, _ = _run(["git", "rev-parse", "--verify", base_ref], repo_root, timeout=15)
    effective_base = base_ref if base_rc == 0 else "HEAD"
    cnt_rc, cnt_out, _ = _run(["git", "rev-list", "--count", f"{effective_base}..refs/heads/{branch_name}"], repo_root, timeout=15)
    if cnt_rc != 0:
        return None, 0
    try:
        ahead = int(cnt_out.strip())
    except ValueError:
        ahead = 0
    if ahead <= 0:
        return None, 0
    return commit_sha, ahead


def _detach_stale_worktree_for_branch(repo_root, branch_name):
    """Detach any leftover Antigravity subagent worktree holding branch_name so a new Coder can check it out."""
    wt_rc, wt_out, _ = _run(["git", "worktree", "list", "--porcelain"], repo_root, timeout=30)
    if wt_rc != 0:
        return False
    repo_resolved = Path(repo_root).resolve()
    detached = False
    cur_wt = None
    for line in wt_out.splitlines():
        if line.startswith("worktree "):
            cur_wt = line.split(" ", 1)[1].strip()
        elif line.strip() == f"branch refs/heads/{branch_name}" and cur_wt:
            wt_path = Path(cur_wt)
            try:
                if wt_path.resolve() == repo_resolved:
                    continue
            except OSError:
                pass
            # Only detach Antigravity-managed subagent worktrees (never user-owned worktrees)
            norm = str(wt_path).replace("\\", "/").lower()
            if "/.gemini/antigravity/worktrees/" not in norm and "/worktrees/" not in norm:
                continue
            if not wt_path.exists():
                _run(["git", "worktree", "prune"], repo_root, timeout=30)
                detached = True
            else:
                d_rc, _, _ = _run(["git", "checkout", "--detach", "HEAD"], wt_path, timeout=30)
                if d_rc == 0:
                    detached = True
    return detached


def _prepare_resume_branch(repo_root, branch_name, generator=None, base_ref="origin/main"):
    """Detect whether branch_name has prior unmerged progress to resume from, and unlock stale worktrees."""
    commit_sha, ahead = _detect_resume_branch(repo_root, branch_name, base_ref=base_ref)
    if not commit_sha:
        return {"resumed": False, "commit_sha": None, "commits_ahead": 0, "prior_criticisms": []}
    _detach_stale_worktree_for_branch(repo_root, branch_name)
    prior = _find_prior_failed_run(repo_root, branch_name, generator=generator)
    return {
        "resumed": True,
        "commit_sha": commit_sha,
        "commits_ahead": ahead,
        "prior_criticisms": (prior or {}).get("criticisms") or [],
    }


def _load_pr_disagreement_feedback(repo_root, pr_number=None, type_ids=None):
    """Return formatted human FAIL disagreement reasons from calibration.jsonl for a PR or its type_ids."""
    cal_path = Path(repo_root) / ".agents" / "skills" / "project-improver" / "calibration.jsonl"
    if not cal_path.is_file():
        return []
    wanted_tids = {str(t).strip() for t in (type_ids or []) if str(t).strip()}
    out = []
    try:
        for raw in cal_path.read_text(encoding="utf-8").splitlines():
            s = raw.strip()
            if not s:
                continue
            try:
                row = json.loads(s)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict):
                continue
            if str(row.get("human_verdict") or "").upper() != "FAIL":
                continue
            row_pr = row.get("pr_number")
            row_tid = str(row.get("type_id") or "").strip()
            pr_match = (pr_number is not None and row_pr == int(pr_number))
            tid_match = bool(wanted_tids and row_tid in wanted_tids)
            if not (pr_match or tid_match):
                continue
            cid = row.get("id") or "cal"
            d_val = row.get("difficulty")
            reason = str(row.get("human_reason") or "").strip()
            if reason:
                out.append(f"[{cid}, PR #{row_pr}, `{row_tid}` D={d_val}] {reason}")
    except OSError:
        return []
    return out


def _build_fix_playbook_index(repo_root, defect_keys=None):
    """Build a compact 1-line-per-pattern index from FIX_PLAYBOOK.md for prompt injection.

    Only injects the brief `**Short:**` summary for each pattern (prioritizing any keys
    matching `defect_keys`) so the Coder can spot overlap cheaply and read the full
    explanation in `.agents/skills/project-improver/FIX_PLAYBOOK.md` only when relevant.
    """
    playbook_path = Path(repo_root) / ".agents" / "skills" / "project-improver" / "FIX_PLAYBOOK.md"
    if not playbook_path.is_file():
        return ""
    try:
        text = playbook_path.read_text(encoding="utf-8")
    except OSError:
        return ""

    entries = []
    cur_id = None
    cur_title = ""
    for line in text.splitlines():
        hm = re.match(r"^##\s+`?([a-z0-9_/-]+)`?\s*(?:—|--|-)\s*(.+)$", line.strip(), re.I)
        if hm:
            cur_id = hm.group(1).strip()
            cur_title = hm.group(2).strip()
            continue
        if cur_id and line.strip().startswith("**Short:**"):
            short = line.strip()[len("**Short:**"):].strip()
            entries.append((cur_id, short or cur_title))
            cur_id = None

    if not entries:
        return ""

    wanted = {str(k).strip().lower() for k in (defect_keys or []) if str(k).strip()}
    matched = []
    others = []
    for eid, short in entries:
        eid_l = eid.lower()
        is_match = any(w == eid_l or w in eid_l or eid_l in w for w in wanted)
        if is_match:
            matched.append(f"- `{eid}` [match]: {short}")
        else:
            others.append(f"- `{eid}`: {short}")

    lines = [
        "Known fix patterns (if any overlaps, read the full section in `.agents/skills/project-improver/FIX_PLAYBOOK.md`):",
        *matched,
        *others,
    ]
    return "\n".join(lines)


def _slugify(text, max_len=40):
    s = re.sub(r"`([^`]*)`", r"\1", text).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s[:max_len].rstrip("-")) or "backlog-item"


def _parse_unchecked_backlog(backlog_text):
    """Parse top-level unchecked '- [ ] ...' items with indented body lines."""
    items = []
    lines = backlog_text.splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^- \[ \]\s+(.*)$", lines[i])
        if m:
            title_line = m.group(1).strip()
            block = [lines[i]]
            i += 1
            while i < len(lines) and (
                lines[i].startswith("  ")
                or lines[i].startswith("\t")
                or lines[i].strip() == ""
            ):
                if lines[i].strip() == "" and i + 1 < len(lines) and re.match(r"^- \[[ xX]\]", lines[i + 1]):
                    break
                block.append(lines[i])
                i += 1
            body = "\n".join(block).strip()
            clean_title = re.sub(r"\*\*", "", title_line).strip()
            sample_types = []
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

            items.append(
                {
                    "title": clean_title,
                    "body": body,
                    "sample_types": sample_types,
                    "kind": kind,
                    "human_led": human_led,
                }
            )
        else:
            i += 1
    return items


# ---------------------------------------------------------------------------
# Schemas for Coder & Independent Reviewer
# ---------------------------------------------------------------------------

CODER_SCHEMA = {
    "type": "object",
    "properties": {
        "workspace_dir": {"type": "string"},
        "branch": {"type": "string"},
        "commit_sha": {"type": "string"},
        "changed_files": {"type": "array", "items": {"type": "string"}},
        "targeted_test_paths": {"type": "array", "items": {"type": "string"}},
        "sample_types": {"type": "array", "items": {"type": "string"}},
        "requires_wholesale_rewrite": {"type": "boolean"},
        "rewrite_reason": {"type": "string"},
    },
    "required": [
        "workspace_dir",
        "branch",
        "commit_sha",
        "changed_files",
        "targeted_test_paths",
        "sample_types",
        "requires_wholesale_rewrite",
        "rewrite_reason",
    ],
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "FAIL"]},
        "static_correctness": {"type": "string"},
        "structural_checks": {"type": "string"},
        "cold_answerability": {"type": "string"},
        "rubric_grades": {"type": "string"},
        "bank_comparison": {"type": "string"},
        "criticisms": {"type": "array", "items": {"type": "string"}},
        "pr_summary": {"type": "string"},
        "blind_rankings": {
            "type": "object",
            "additionalProperties": {"type": "array", "items": {"type": "string"}},
        },
    },
    "required": [
        "verdict",
        "static_correctness",
        "structural_checks",
        "cold_answerability",
        "rubric_grades",
        "bank_comparison",
        "criticisms",
        "pr_summary",
    ],
}


# ---------------------------------------------------------------------------
# Workflow orchestration (executed only inside Antigravity run_workflow)
# ---------------------------------------------------------------------------

async def _run_workflow_main():
    repo_root = Path(WORKSPACES[0]).resolve() if WORKSPACES else Path.cwd().resolve()
    wf_args = args if isinstance(args, dict) else {}

    dry_run = bool(wf_args.get("dry_run", False))
    max_rounds = max(1, min(5, int(wf_args.get("max_rounds", 3))))
    max_det_retries = max(1, min(10, int(wf_args.get("max_det_retries", 3))))
    item_index = max(0, int(wf_args.get("item_index", 0)))
    allow_when_pr_open = bool(wf_args.get("allow_when_pr_open", False))
    coder_model = str(wf_args.get("coder_model", "inherit"))
    reviewer_model = str(wf_args.get("reviewer_model", "inherit"))

    python_bin = (
        _find_env_bin("python", repo_root=repo_root)
        or _find_env_bin("python3", repo_root=repo_root)
        or ("python" if os.name == "nt" else "python3")
    )
    gh_bin = _find_env_bin("gh", repo_root=repo_root)
    npm_bin = _find_env_bin("npm", repo_root=repo_root) or ("npm.cmd" if os.name == "nt" else "npm")
    npx_bin = _find_env_bin("npx", repo_root=repo_root) or ("npx.cmd" if os.name == "nt" else "npx")
    node_bin = _find_env_bin("node", repo_root=repo_root) or "node"

    started_at = _utc_iso()
    t0 = time.monotonic()
    live_state = {
        "active": True,
        "track": "Track 1: Feature and Bug Backlog Implementer",
        "started_at": started_at,
        "phase": "Preflight & pick backlog item",
        "dry_run": dry_run,
        "max_rounds": max_rounds,
        "current_round": 0,
        "item_index": item_index,
        "item_title": None,
        "kind": None,
        "human_led": False,
        "branch": None,
        "status": "running",
        "rounds": [],
    }

    def _update_state(**updates):
        live_state.update(updates)
        try:
            _write_improver_state(repo_root, live_state)
        except OSError:
            pass

    # Phase 1: Guard check & pick work
    phase("Preflight & pick backlog item")
    _update_state(phase="Preflight & pick backlog item")
    log(f"Repo: {repo_root}")
    log(f"Python: {python_bin} | gh: {gh_bin or '(not found)'} | dry_run={dry_run} | max_rounds={max_rounds}")

    if gh_bin and not allow_when_pr_open:
        rc, out, err = _run(
            [gh_bin, "pr", "list", "--state", "open", "--json", "number,headRefName,title,url,isDraft"],
            repo_root,
            timeout=30,
        )
        if rc == 0:
            open_prs = json.loads(out or "[]")
            agent_prs = [p for p in open_prs if str(p.get("headRefName", "")).startswith("agent/")]
            if agent_prs:
                log("STOPPED: An agent/* PR is already open. Review/merge or pass allow_when_pr_open=true.")
                for p in agent_prs:
                    log(f"  - PR #{p['number']} ({p['headRefName']}): {p['title']} -> {p['url']}")
                _update_state(active=False, status="skipped_open_agent_pr", open_prs=agent_prs)
                print(json.dumps({"status": "skipped_open_agent_pr", "open_prs": agent_prs}, indent=2))
                raise SystemExit(0)
        else:
            log(f"Warning: could not list open PRs via gh ({err.strip()}); continuing.")

    backlog_path = repo_root / "BACKLOG.md"
    rubric_path = repo_root / "QUALITY_RUBRIC.md"
    ux_rubric_path = repo_root / "UX_RUBRIC.md"
    if not backlog_path.exists():
        raise RuntimeError(f"Missing {backlog_path}")
    if not rubric_path.exists():
        raise RuntimeError(f"Missing {rubric_path}")

    unchecked = _parse_unchecked_backlog(backlog_path.read_text(encoding="utf-8"))
    if not unchecked:
        log("No unchecked items left in BACKLOG.md.")
        _update_state(active=False, status="backlog_empty")
        print(json.dumps({"status": "backlog_empty"}, indent=2))
        raise SystemExit(0)

    if item_index >= len(unchecked):
        raise RuntimeError(f"item_index={item_index} out of range (only {len(unchecked)} unchecked items)")

    item = unchecked[item_index]
    item_kind = item.get("kind", "generation")
    item_human_led = bool(item.get("human_led", False))
    rubric_text = rubric_path.read_text(encoding="utf-8")
    ux_rubric_text = ux_rubric_path.read_text(encoding="utf-8") if ux_rubric_path.exists() else rubric_text
    branch_name = f"agent/{_slugify(item['title'])}"

    log(f"Selected item #{item_index}: {item['title']}")
    log(f"Kind: {item_kind} | human_led: {item_human_led} | Target branch: {branch_name}")
    log(f"Initial sample_types: {item['sample_types']}")

    _update_state(
        item_title=item["title"],
        kind=item_kind,
        human_led=item_human_led,
        branch=branch_name,
        sample_types=item["sample_types"],
    )

    # Phase 2: Spawn persistent Coder in an isolated shared workspace
    if item_kind == "web":
        kind_guidance = (
            "- For website/API items, add targeted TypeScript/Node tests under `lib/*.test.ts` or `app/**/*.test.ts` "
            "(and Python tests under `question_engine/tests/` only if Python files change).\n"
            "- Verify with `npx tsc --noEmit`, `node scripts/run-web-tests.mjs <your_test_files>`, and `npm run build`."
        )
        coder_step_3 = (
            "3. Make the smallest clean fix that satisfies every acceptance criterion, and add targeted tests under `lib/*.test.ts` or `app/**/*.test.ts`."
        )
        coder_step_4 = (
            "4. Run `npx tsc --noEmit`, `node scripts/run-web-tests.mjs <your_test_files>`, and `npm run build` (plus `pytest` if you touched Python files) and ensure all pass."
        )
        coder_step_5 = (
            f'5. If any question-generation files also changed, run `PYTHONPATH=. "{python_bin}" scripts/ci_pr_samples.py --types <comma_separated_type_ids>`.'
        )
    elif item_kind == "docs":
        kind_guidance = (
            "- For docs/research items, write clear Markdown documentation, verify every referenced local repo path exists, "
            "and do not invent unverified claims or fake citations."
        )
        coder_step_3 = (
            "3. Create or update the target documentation cleanly, keeping every repo file path and link accurate."
        )
        coder_step_4 = (
            "4. If any code files were added or changed alongside the docs, add/run targeted tests; otherwise verify all local Markdown links resolve."
        )
        coder_step_5 = "5. Confirm `git status` shows only the intended documentation/test changes."
    else:
        kind_guidance = (
            "- NEVER wholesale-rewrite how questions are generated. Changes must be small, localized, and scoped to the single backlog item. "
            "If the item requires a wholesale rewrite, make NO code changes and set requires_wholesale_rewrite=true.\n"
            f'- Always run Python tests using `"{python_bin}"` (with `PYTHONPATH=.`).'
        )
        coder_step_3 = (
            "3. Make the smallest clean fix that satisfies every acceptance criterion, and add a targeted regression test under `question_engine/tests/`."
        )
        coder_step_4 = (
            f'4. Run `PYTHONPATH=. "{python_bin}" -m pytest <your_test_file> <any_existing_related_test_files> -q --tb=short` and ensure all tests pass.'
        )
        coder_step_5 = (
            f'5. If this item touches question generation, also run `PYTHONPATH=. "{python_bin}" scripts/ci_pr_samples.py --types <comma_separated_type_ids>` to sanity-check the generated output yourself.'
        )

    coder_system = f"""You are the Coder for Project Improver on elementary_math.

STRICT BOUNDARIES (OVERRIDE AGENTS.md):
- NEVER commit directly to main. Work ONLY on branch `{branch_name}` branched from `origin/main`.
- Keep changes small, localized, and scoped to the single backlog item. If an item requires a wholesale rewrite, make NO code changes and set requires_wholesale_rewrite=true.
- NEVER push to origin and NEVER open a pull request — the orchestrator handles review, pushing, and draft PR creation.
- NEVER delete files you did not create in this task.
{kind_guidance}

When finished with a round, commit all your changes cleanly on `{branch_name}` (working tree clean) and return the JSON result via `finish`."""

    coder = agent(
        prompt=coder_system,
        role=f"Coder ({branch_name})",
        type_name="self",
        workspace="share",
        model=coder_model,
    )

    resume_info = _prepare_resume_branch(repo_root, branch_name)
    if resume_info["resumed"]:
        log(
            f"Resuming existing branch `{branch_name}` at {resume_info['commit_sha'][:10]} "
            f"({resume_info['commits_ahead']} commit(s) ahead of origin/main, "
            f"{len(resume_info['prior_criticisms'])} prior criticism(s))"
        )
        prior_crit_block = ""
        if resume_info["prior_criticisms"]:
            prior_crit_block = (
                "\n\nPrior Independent Reviewer criticisms to address on top of existing commits:\n"
                + "\n".join(f"- {c}" for c in resume_info["prior_criticisms"])
            )
        step_1_git = (
            f"1. Run `git fetch origin main`, continue from the existing branch commit "
            f"(`git checkout -B {branch_name} {resume_info['commit_sha']}`), and merge `origin/main` "
            f"(`git merge --no-edit origin/main`) so you have the latest shared helpers without losing prior commits. "
            f"Do NOT reset to `origin/main` — inspect `git log --oneline origin/main..HEAD` and build on top of the existing progress."
        )
    else:
        prior_crit_block = ""
        step_1_git = f"1. Run `git fetch origin main` and create/reset branch `{branch_name}` from `origin/main` (`git checkout -B {branch_name} origin/main`)."

    playbook_index = _build_fix_playbook_index(repo_root) if item_kind == "generation" else ""
    playbook_block = f"\n\n{playbook_index}" if playbook_index else ""

    initial_coder_prompt = f"""Implement the following single backlog item cleanly on branch `{branch_name}`:

{item['body']}{prior_crit_block}{playbook_block}

Steps:
{step_1_git}
2. Explore ONLY the code relevant to this item and respect its declared scope.
{coder_step_3}
{coder_step_4}
{coder_step_5}
6. If you solve a genuinely new reusable defect pattern not in `.agents/skills/project-improver/FIX_PLAYBOOK.md`, optionally append a concise entry there. Commit your changes cleanly on `{branch_name}` (`git status` must be clean). Do NOT push or open a PR.
7. Return `workspace_dir` (exact output of `pwd`), `branch`, `commit_sha` (`git rev-parse HEAD`), `changed_files`, `targeted_test_paths`, `sample_types` (list of affected type_ids), and `requires_wholesale_rewrite`."""

    final_result = {
        "status": "failed",
        "item_title": item["title"],
        "kind": item_kind,
        "human_led": item_human_led,
        "branch": branch_name,
        "resumed_from_commit": resume_info["commit_sha"],
        "started_at": started_at,
        "rounds": [],
    }

    passed = False
    last_coder_out = None
    last_review = None
    last_samples_md = ""
    last_verify_summary = ""
    last_diff_stat = ""
    has_pytest_cache = None  # Cache pytest availability across rounds to avoid dead subprocess spawns

    try:
        round_num = 1
        det_retries = 0
        while round_num <= max_rounds:
            retry_suffix = f" (det retry {det_retries}/{max_det_retries})" if det_retries > 0 else ""
            phase_label = f"Round {round_num}/{max_rounds} — Implement{retry_suffix}"
            phase(phase_label)
            _update_state(current_round=round_num, det_retry=det_retries, phase=phase_label)

            if round_num == 1 and det_retries == 0:
                turn_prompt = initial_coder_prompt
            elif det_retries > 0:
                turn_prompt = f"""Deterministic verification FAILED on `{branch_name}` (retry {det_retries}/{max_det_retries}; this does NOT count against your {max_rounds} Independent Review rounds).

Fix ONLY these deterministic failures:
{last_verify_summary}

Re-run the required deterministic checks for `{item_kind}`, commit your fixes on `{branch_name}` (working tree clean, do NOT push), and return the updated JSON."""
            else:
                crit_bullets = "\n".join(f"- {c}" for c in ((last_review or {}).get("criticisms") or []))
                turn_prompt = f"""Independent review Round {round_num - 1} FAILED. Fix ONLY these specific issues on branch `{branch_name}`:

Deterministic verification notes:
{last_verify_summary}

Independent Reviewer criticisms:
{crit_bullets or '- See verification notes above.'}

Re-run the required deterministic checks for `{item_kind}`, commit your fixes on `{branch_name}` (working tree clean, do NOT push), and return the updated JSON."""

            coder_out = await coder(turn_prompt, schema=CODER_SCHEMA)
            last_coder_out = dict(coder_out)
            log(f"Coder commit: {coder_out['commit_sha'][:10]} | files: {coder_out['changed_files']}")

            if coder_out.get("requires_wholesale_rewrite"):
                log(f"Flagged wholesale rewrite: {coder_out.get('rewrite_reason')}")
                final_result["status"] = "needs_wholesale_rewrite"
                final_result["rewrite_reason"] = coder_out.get("rewrite_reason", "")
                break

            raw_ws = str(coder_out.get("workspace_dir", "")).strip()
            ws_dir = Path(raw_ws) if raw_ws else Path("__missing__")
            if not ws_dir.exists():
                wt_rc, wt_out, _ = _run(["git", "worktree", "list", "--porcelain"], repo_root, timeout=30)
                recovered = None
                if wt_rc == 0:
                    cur_wt = None
                    for wt_line in wt_out.splitlines():
                        if wt_line.startswith("worktree "):
                            cur_wt = wt_line.split(" ", 1)[1].strip()
                        elif wt_line.strip() == f"branch refs/heads/{branch_name}" and cur_wt:
                            cand = Path(cur_wt)
                            if cand.exists():
                                recovered = cand.resolve()
                                break
                if recovered is not None:
                    log(f"Recovered Coder workspace_dir from git worktree list: {recovered} (reported: {ws_dir})")
                    ws_dir = recovered
                else:
                    raise RuntimeError(f"Coder workspace_dir does not exist: {ws_dir}")
            else:
                ws_dir = ws_dir.resolve()
            last_coder_out["workspace_dir"] = str(ws_dir)

            # Deterministic verification (executed directly by orchestrator)
            det_phase = f"Round {round_num}/{max_rounds} — Deterministic Verify"
            phase(det_phase)
            _update_state(phase=det_phase)

            changed_files = list(coder_out.get("changed_files", []))
            test_paths = [t for t in coder_out.get("targeted_test_paths", []) if (ws_dir / t).exists()]
            py_tests = [t for t in test_paths if t.endswith(".py")]
            web_tests = [t for t in test_paths if t.endswith((".test.ts", ".test.tsx", ".test.mjs", ".test.js"))]

            touches_py = any(f.endswith(".py") for f in changed_files) or bool(py_tests)
            touches_web = (
                any(
                    f.endswith((".ts", ".tsx", ".mjs", ".js", ".css"))
                    or f in ("auth.ts", "package.json", "tsconfig.json", "next.config.mjs")
                    for f in changed_files
                )
                or bool(web_tests)
            )

            sample_types = []
            for tid in (item["sample_types"] + list(coder_out.get("sample_types", []))):
                if tid and tid not in sample_types:
                    sample_types.append(tid)

            verify_sections = []
            checks_ok = []
            quiet_env = {"QE_LOG_GENERATED": "0"}

            def _run_py_tests_task():
                nonlocal has_pytest_cache
                if has_pytest_cache is False:
                    return _run([python_bin, "-m", "unittest", *py_tests], ws_dir, timeout=180, extra_env=quiet_env)
                rc, out, err = _run(
                    [python_bin, "-m", "pytest", *py_tests, "-q", "--tb=short"],
                    ws_dir,
                    timeout=180,
                    extra_env=quiet_env,
                )
                if rc != 0 and "No module named pytest" in (err or ""):
                    has_pytest_cache = False
                    return _run([python_bin, "-m", "unittest", *py_tests], ws_dir, timeout=180, extra_env=quiet_env)
                has_pytest_cache = True
                return rc, out, err

            # Run Python tests and ci_pr_samples.py concurrently when both apply
            run_py = (item_kind == "generation" or touches_py) and bool(py_tests)
            samples_cmd = None
            uses_strict = False
            reviewer_salt = _make_blind_reviewer_salt(round_num)
            if sample_types:
                samples_cmd, uses_strict = _build_ci_samples_cmd(
                    python_bin,
                    ws_dir,
                    sample_types,
                    commit_sha=coder_out.get("commit_sha", ""),
                    seed_salt=reviewer_salt,
                )

            py_res = None
            samples_res = None
            if run_py and samples_cmd:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    f_py = pool.submit(_run_py_tests_task)
                    f_sam = pool.submit(_run, samples_cmd, ws_dir, 120, quiet_env)
                    py_res = f_py.result()
                    samples_res = f_sam.result()
            else:
                if run_py:
                    py_res = _run_py_tests_task()
                if samples_cmd:
                    samples_res = _run(samples_cmd, ws_dir, timeout=120, extra_env=quiet_env)

            if item_kind == "generation" or touches_py:
                if py_res is not None:
                    pt_rc, pt_out, pt_err = py_res
                    pt_ok = pt_rc == 0
                    pt_text = (pt_out + "\n" + pt_err).strip()
                    verify_sections.append(f"pytest ({', '.join(py_tests)}): {'PASS' if pt_ok else 'FAIL'}\n{pt_text[-3000:]}")
                    checks_ok.append(pt_ok)
                elif item_kind == "generation":
                    verify_sections.append("pytest: FAIL — No valid Python targeted_test_paths returned by Coder.")
                    checks_ok.append(False)

            # Web tests + tsc + next build (skip slow next build if tsc already failed)
            if item_kind == "web" or touches_web:
                if not (ws_dir / "node_modules").exists():
                    root_nm = repo_root / "node_modules"
                    if root_nm.exists() and "package-lock.json" not in changed_files:
                        if not _link_node_modules(root_nm, ws_dir / "node_modules"):
                            _run([npm_bin, "ci"], ws_dir, timeout=180)
                    else:
                        _run([npm_bin, "ci"], ws_dir, timeout=180)

                tsc_rc, tsc_out, tsc_err = _run([npx_bin, "tsc", "--noEmit"], ws_dir, timeout=120)
                tsc_ok = tsc_rc == 0
                tsc_text = (tsc_out + "\n" + tsc_err).strip()
                verify_sections.append(f"tsc --noEmit: {'PASS' if tsc_ok else 'FAIL'}\n{tsc_text[-2000:]}")
                checks_ok.append(tsc_ok)

                if web_tests:
                    wt_rc, wt_out, wt_err = _run(
                        [node_bin, "scripts/run-web-tests.mjs", *web_tests],
                        ws_dir,
                        timeout=120,
                    )
                    wt_ok = wt_rc == 0
                    wt_text = (wt_out + "\n" + wt_err).strip()
                    verify_sections.append(f"web tests ({', '.join(web_tests)}): {'PASS' if wt_ok else 'FAIL'}\n{wt_text[-3000:]}")
                    checks_ok.append(wt_ok)
                elif item_kind == "web":
                    verify_sections.append("web tests: FAIL — No valid web targeted_test_paths returned by Coder.")
                    checks_ok.append(False)

                if tsc_ok:
                    nb_rc, nb_out, nb_err = _run([npm_bin, "run", "build"], ws_dir, timeout=240)
                    nb_ok = nb_rc == 0
                    nb_text = (nb_out + "\n" + nb_err).strip()
                    verify_sections.append(f"npm run build: {'PASS' if nb_ok else 'FAIL'}\n{nb_text[-2000:]}")
                    checks_ok.append(nb_ok)
                else:
                    verify_sections.append("npm run build: SKIPPED (tsc --noEmit failed)")
                    checks_ok.append(False)

            # Docs link & file check
            if item_kind == "docs":
                doc_errors = []
                md_files = [f for f in changed_files if f.endswith(".md")]
                if not md_files:
                    doc_errors.append("No Markdown files were changed for a docs item.")
                for rel in md_files:
                    p = ws_dir / rel
                    if not p.exists():
                        doc_errors.append(f"Missing changed doc file: {rel}")
                        continue
                    content = p.read_text(encoding="utf-8")
                    for lm in re.finditer(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]*)?\)", content):
                        target = lm.group(1).strip()
                        if not target or target.startswith(("http://", "https://", "mailto:")):
                            continue
                        resolved = (p.parent / target).resolve()
                        repo_resolved = (ws_dir / target).resolve()
                        if not resolved.exists() and not repo_resolved.exists():
                            doc_errors.append(f"{rel}: broken link target `{target}`")
                docs_ok = not doc_errors
                verify_sections.append(
                    "docs link check: PASS" if docs_ok else "docs link check: FAIL\n" + "\n".join(doc_errors)
                )
                checks_ok.append(docs_ok)

            samples_ok = True
            samples_md = "(No sample_types specified for this item.)"
            if samples_res is not None:
                s_rc, s_out, s_err = samples_res
                samples_ok = s_rc == 0
                samples_md = s_out.strip() if s_out.strip() else f"ERROR running ci_pr_samples.py:\n{s_err}"
                if not samples_ok:
                    verify_sections.append(
                        f"ci_pr_samples.py ({'strict' if uses_strict else 'standard'}): FAIL\n{(s_out + chr(10) + s_err).strip()[-3000:]}"
                    )
                    checks_ok.append(False)
                log(f"Deterministic samples ({', '.join(sample_types)}): {'OK' if samples_ok else 'FAIL'}")
            last_samples_md = samples_md

            det_ok = bool(checks_ok) and all(checks_ok)
            last_verify_summary = "\n\n".join(verify_sections) if verify_sections else "FAIL: No verification checks ran."
            log(f"Deterministic verification ({item_kind}): {'PASS' if det_ok else 'FAIL'}")

            # Fast-fail before reading full git diff or spawning Independent Reviewer
            # Deterministic failures do NOT count as a review round (up to max_det_retries per round).
            if not det_ok or not samples_ok:
                det_crit = [
                    "Deterministic verification failed; fix all failing tests, builds, or strict sample checks before Independent Review."
                ]
                det_retries += 1
                round_record = {
                    "round": round_num,
                    "det_retry": det_retries,
                    "counted_as_review_round": False,
                    "commit_sha": coder_out["commit_sha"],
                    "deterministic_ok": det_ok,
                    "samples_ok": samples_ok,
                    "verdict": "FAIL_DETERMINISTIC",
                    "criticisms": det_crit,
                }
                final_result["rounds"].append(round_record)
                _update_state(rounds=final_result["rounds"], last_verify_summary=last_verify_summary[-2000:])
                if det_retries > max_det_retries:
                    log(f"Exceeded max deterministic retries ({max_det_retries}) in Round {round_num}; stopping.")
                    final_result["status"] = "failed_deterministic"
                    final_result["final_criticisms"] = det_crit
                    break
                continue

            det_retries = 0

            # Compute git diff only once deterministic checks are green
            _, diff_stat, _ = _run(["git", "diff", "--stat", "origin/main...HEAD"], ws_dir)
            _, full_diff, _ = _run(["git", "diff", "origin/main...HEAD"], ws_dir)
            last_diff_stat = diff_stat.strip()
            diff_for_review = full_diff if len(full_diff) <= 24000 else (full_diff[:24000] + "\n\n... [diff truncated at 24k chars] ...")

            # Brand-new, read-only Independent Reviewer
            rev_phase = f"Round {round_num}/{max_rounds} — Independent Review"
            phase(rev_phase)
            _update_state(phase=rev_phase)

            if item_kind == "web":
                review_prompt = f"""You are an INDEPENDENT code, UX, and security reviewer for elementary_math.
You have NEVER seen the Coder's explanation — judge strictly from the backlog item, the real git diff, deterministic test/build outputs, and UX_RUBRIC.md below.

== BACKLOG ITEM ==
{item['body']}

== UX_RUBRIC.md ==
{ux_rubric_text}

== GIT DIFF STAT (origin/main...HEAD) ==
{diff_stat.strip()}

== GIT DIFF ==
```diff
{diff_for_review}
```

== DETERMINISTIC VERIFICATION OUTPUT ==
```text
{last_verify_summary}
```

== YOUR VERIFICATION CHECKLIST (all must pass for verdict="PASS") ==
1. Static correctness & scope: Check the diff for logic bugs, edge cases, regressions, acceptance criteria gaps, or scope creep. If any deterministic check failed, verdict MUST be FAIL.
2. Security & data safety: Confirm no committed secrets, no production fallback credentials, input validation/size bounds on public endpoints, and auth/ownership checks where required.
3. Rubric grades (`UX_RUBRIC.md`): Grade the change against every applicable criterion in `UX_RUBRIC.md`. Put those grades in `rubric_grades`, summarize structural test coverage in `structural_checks`, and set `cold_answerability` and `bank_comparison` to `"N/A (web item)"`.

Return your structured verdict JSON via `finish`. Be strict and specific: if anything fails or misses an acceptance criterion, set verdict="FAIL" and list exact actionable criticisms."""
            elif item_kind == "docs":
                review_prompt = f"""You are an INDEPENDENT reviewer for elementary_math documentation.
You have NEVER seen the Coder's explanation — judge strictly from the backlog item, the real git diff, and deterministic link checks below.

== BACKLOG ITEM ==
{item['body']}

== GIT DIFF STAT (origin/main...HEAD) ==
{diff_stat.strip()}

== GIT DIFF ==
```diff
{diff_for_review}
```

== DETERMINISTIC VERIFICATION OUTPUT ==
```text
{last_verify_summary}
```

== YOUR VERIFICATION CHECKLIST (all must pass for verdict="PASS") ==
1. Accuracy & scope: Confirm every acceptance criterion is met, every cited repository file path/symbol actually exists in this repo, and no unrelated code was modified.
2. Deterministic checks: If the link/doc check failed, verdict MUST be FAIL.
3. Citations caveat: Note in `rubric_grades` any external citations or legal claims that still require human verification before merge. Set `cold_answerability` and `bank_comparison` to `"N/A (docs item)"`.

Return your structured verdict JSON via `finish`."""
            else:
                review_prompt = f"""You are an INDEPENDENT code reviewer and math question Quality Judge for elementary_math.
You have NEVER seen the Coder's explanation — judge strictly from the backlog item, the real git diff, deterministic test outputs, generated samples, and the rubric below.

== BACKLOG ITEM ==
{item['body']}

== QUALITY_RUBRIC.md ==
{rubric_text}

== GIT DIFF STAT (origin/main...HEAD) ==
{diff_stat.strip()}

== GIT DIFF ==
```diff
{diff_for_review}
```

== DETERMINISTIC VERIFICATION OUTPUT ==
```text
{last_verify_summary}
```

== DETERMINISTIC GENERATED SAMPLES (BLIND REVIEWER SALT: {reviewer_salt} | STRATIFIED JITTERED D, 5 DRAWS/D) ==
{samples_md}

== YOUR VERIFICATION CHECKLIST (all must pass for verdict="PASS") ==
1. Static correctness & scope: Check the diff for syntax/logic bugs, regressions, edge cases, acceptance criteria gaps, or scope creep / wholesale rewrites. If any deterministic test failed, verdict MUST be FAIL.
2. Structural checks on generated samples: No empty prompts, no missing answer keys, no same-D duplicates, clean KaTeX/LaTeX formatting.
3. Same-D Madlib & Boilerplate Check: Inspect all 5 draws at each sampled D (and any soft skeleton-diversity warnings in the sample header). If stripping numbers and nouns leaves only 1–2 cloned templates on a topic that supports richer structure/context variety, verdict MUST be FAIL. (Narrow topics that genuinely only have 1 textbook shape at very low D may pass if you explain why.)
4. Adjacent-D Qualitative Delta Check: Compare consecutive sampled D rows (e.g. band 2 vs band 3 vs band 4). Higher D must introduce genuine new mathematical structure, reasoning, or allowed prereq/coreq composition—not merely larger numbers or renamed nouns—and must avoid brittle `if d < 5/10/15/20` step-cutoff reward hacking.
5. Cold answerability: For representative generated samples across low/mid/high D, solve them fresh using ONLY skills taught at that grade/course. Confirm the answer key is mathematically right and the effort matches the stated D.
6. Quality judgment & textbook paired comparison: Grade the samples against every criterion in QUALITY_RUBRIC.md. Then inspect comparable OpenStax textbook problems in `scripts/output/example_mining/` (e.g. `prealgebra-2e/stage1/`, `elementary-algebra-2e/stage1/`, etc.) or `question_engine/frameworks/primitives/openstax_form_catalogs/` using your read-only tools and compare: are the generated questions at least as good as comparable textbook questions, and why?

Return your structured verdict JSON via `finish`. Be strict and specific: if anything fails or misses an acceptance criterion, set verdict="FAIL" and list exact actionable criticisms."""

            review = await agent(
                prompt=review_prompt,
                schema=REVIEW_SCHEMA,
                role=f"Independent Reviewer (Round {round_num})",
                type_name="research",
                model=reviewer_model,
            )
            last_review = review
            log(f"Round {round_num} Reviewer verdict: {review['verdict']} | criticisms: {len(review.get('criticisms', []))}")

            round_record = {
                "round": round_num,
                "commit_sha": coder_out["commit_sha"],
                "reviewer_seed_salt": reviewer_salt,
                "deterministic_ok": det_ok,
                "samples_ok": samples_ok,
                "verdict": review["verdict"],
                "criticisms": review.get("criticisms", []),
            }
            final_result["rounds"].append(round_record)
            _update_state(rounds=final_result["rounds"], last_verify_summary=last_verify_summary[-2000:])

            if review["verdict"] == "PASS" and det_ok and samples_ok:
                passed = True
                break
            round_num += 1

        # Phase 3: Open Draft PR (or finish dry run / failed run)
        if passed and last_coder_out and last_review:
            ws_dir = Path(last_coder_out["workspace_dir"])
            sample_types = []
            for tid in (item["sample_types"] + list(last_coder_out.get("sample_types", []))):
                if tid and tid not in sample_types:
                    sample_types.append(tid)
            sample_marker = f"<!-- sample-types: {', '.join(sample_types)} -->" if sample_types else ""
            human_led_banner = (
                "> [!WARNING]\n"
                "> **Human-led item (`<!-- human-led -->`):** Auth, payments, persistence, and privacy changes "
                "require line-by-line human review before merging.\n"
                if item_human_led
                else ""
            )

            pr_body_parts = [
                sample_marker,
                human_led_banner,
                "## Backlog Item",
                "",
                item["body"],
                "",
                "## Summary of Changes",
                "",
                last_review["pr_summary"],
                "",
                "```text",
                last_diff_stat,
                "```",
                "",
                "## Verification Evidence",
                "",
                "### Local Deterministic Checks",
                "```text",
                last_verify_summary,
                "```",
                "",
                "### Independent Review",
                f"- **Static correctness:** {last_review['static_correctness']}",
                f"- **Structural checks:** {last_review['structural_checks']}",
                "",
            ]

            if item_kind == "generation" or sample_types:
                pr_body_parts.extend(
                    [
                        "### Cold Answerability",
                        last_review["cold_answerability"],
                        "",
                        "### Quality Rubric Grades",
                        last_review["rubric_grades"],
                        "",
                        "### Textbook Paired Comparison",
                        last_review["bank_comparison"],
                        "",
                        "### Local Generated Samples",
                        last_samples_md,
                    ]
                )
            elif item_kind == "web":
                pr_body_parts.extend(
                    [
                        "### UX & Security Rubric Grades",
                        last_review["rubric_grades"],
                    ]
                )
            else:
                pr_body_parts.extend(
                    [
                        "### Documentation Review",
                        last_review["rubric_grades"],
                    ]
                )

            pr_body = "\n".join(p for p in pr_body_parts if p is not None).strip() + "\n"

            if dry_run:
                phase("Dry run complete")
                log("Dry run PASSED — skipped git push and draft PR creation.")
                final_result["status"] = "dry_run_passed"
                final_result["pr_body_preview"] = pr_body[:4000]
            else:
                phase("Push branch & open Draft PR")
                _update_state(phase="Push branch & open Draft PR")
                push_rc, push_out, push_err = _run(["git", "push", "-u", "origin", branch_name], ws_dir, timeout=60)
                if push_rc != 0:
                    raise RuntimeError(f"git push failed: {push_err}\n{push_out}")
                log(f"Pushed branch {branch_name} to origin.")

                if gh_bin:
                    pr_rc, pr_out, pr_err = _run(
                        [
                            gh_bin,
                            "pr",
                            "create",
                            "--draft",
                            "--base",
                            "main",
                            "--head",
                            branch_name,
                            "--title",
                            f"[Agent] {item['title']}",
                            "--body",
                            pr_body,
                        ],
                        ws_dir,
                        timeout=60,
                    )
                    if pr_rc == 0:
                        pr_url = pr_out.strip().splitlines()[-1]
                        log(f"Opened Draft PR: {pr_url}")
                        final_result["status"] = "draft_pr_opened"
                        final_result["pr_url"] = pr_url
                    else:
                        final_result["status"] = "branch_pushed_gh_failed"
                        final_result["gh_error"] = (pr_err or pr_out).strip()[-1000:]
                        final_result["compare_url"] = f"https://github.com/gkane1234/elementary_math/compare/main...{branch_name}?expand=1"
                        final_result["pr_body_preview"] = pr_body[:4000]
                        log(f"gh pr create failed ({final_result['gh_error']}); open draft PR at {final_result['compare_url']}")
                else:
                    final_result["status"] = "branch_pushed_no_gh"
                    final_result["compare_url"] = f"https://github.com/gkane1234/elementary_math/compare/main...{branch_name}?expand=1"
                    final_result["pr_body_preview"] = pr_body[:4000]
                    log(f"Pushed {branch_name}; open draft PR at {final_result['compare_url']}")
        elif final_result["status"] not in ("needs_wholesale_rewrite", "failed_deterministic"):
            phase("Failed after max rounds")
            log(f"Did NOT open a PR after {max_rounds} rounds.")
            final_result["status"] = "failed_max_rounds"
            final_result["final_criticisms"] = (last_review or {}).get("criticisms", [])
    finally:
        del coder
        final_result["duration_sec"] = round(time.monotonic() - t0, 2)
        final_result["finished_at"] = _utc_iso()
        _update_state(
            active=False,
            phase="Finished",
            status=final_result["status"],
            duration_sec=final_result["duration_sec"],
            pr_url=final_result.get("pr_url"),
            compare_url=final_result.get("compare_url"),
        )
        try:
            _append_improver_run(repo_root, final_result)
        except OSError:
            pass

    print(json.dumps(final_result, indent=2))


if "WORKSPACES" in globals() and "agent" in globals():
    await _run_workflow_main()
