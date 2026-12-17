"""Antigravity run_workflow script for Track 2: Topic Quality Improver.

Automatically decides which shared generator to improve next by scanning
``scripts/quality_queue.py`` (no manual copy into BACKLOG.md required):
  1. Duplicate-PR guard (checks open agent/* PRs via gh)
  2. Runs (or reads) scripts/quality_queue.py and picks the highest-leverage
     eligible shared generator via select_next_target.py (skipping effort_tier > 2.0
     and recently failed/rewrite generators)
  3. Spawns an isolated Coder agent (workspace="share") on branch agent/improve-<slug>
  4. Runs deterministic verification in parallel:
       - targeted pytest / unittest
       - scripts/ci_pr_samples.py --strict --seed-salt <commit_sha>
       - targeted quality_queue.py before-vs-after defect score check
  5. Spawns a fresh read-only Independent Reviewer + Quality Judge (type_name="research")
     with ZERO visibility into the Coder's explanation (up to max_rounds=3)
  6. Pushes branch and opens a DRAFT PR on GitHub with the before/after defect delta
  7. Streams live telemetry to scripts/output/improver_state.json and
     scripts/output/improver_runs.jsonl so the read-only dashboard tracks it live

Optional Args (passed via run_workflow Args dict):
  - dry_run (bool, default False): skip git push and gh pr create
  - refresh_queue (bool, default True): run a fresh quality_queue.py scan first
  - course (str, default ""): filter by course (g6, pa, a1, a2, geo, pc, calc)
  - defect (str, default ""): filter by defect (stuck_pool, chapter_collision, low_variety, ...)
  - max_effort_tier (float, default 2.0): skip generators above this effort tier
  - rank_index (int, default 0): 0-based index among eligible ranked generators
  - skip_generators (list[str], default []): explicit generator keys to skip
  - retry_failed (bool, default False): allow re-trying recently failed generators
  - max_rounds (int, default 3): max Coder -> Verify -> Reviewer rounds
  - allow_when_pr_open (bool, default False): bypass open agent/* PR guard
  - revise_pr (int, default 0): send back & revise an existing open Draft PR in place (pulls disagreements from calibration.jsonl + PR comments)
  - human_feedback (str, default ""): extra human disagreement/revision instructions when revise_pr is set
  - coder_model (str, default "inherit")
  - reviewer_model (str, default "inherit")
"""

from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time


def _load_sibling_module(scripts_dir, filename, mod_name):
    """Load a sibling helper script cleanly (stripping any trailing workflow await guard)."""
    path = Path(scripts_dir) / filename
    src = path.read_text(encoding="utf-8")
    marker = '\nif "WORKSPACES" in globals() and "agent" in globals():'
    idx = src.rfind(marker)
    if idx != -1:
        src = src[:idx] + "\n"
    spec = importlib.util.spec_from_loader(mod_name, loader=None)
    mod = importlib.util.module_from_spec(spec)
    mod.__file__ = str(path)
    exec(compile(src, str(path), "exec"), mod.__dict__)
    return mod


async def _run_topic_quality_improver_workflow():
    repo_root = Path(WORKSPACES[0]).resolve() if WORKSPACES else Path.cwd().resolve()
    scripts_dir = repo_root / ".agents" / "skills" / "project-improver" / "scripts"
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    ri = _load_sibling_module(scripts_dir, "run_implementer.py", "_ri_helpers")
    sel = _load_sibling_module(scripts_dir, "select_next_target.py", "_sel_helpers")

    wf_args = args if isinstance(args, dict) else {}
    dry_run = bool(wf_args.get("dry_run", False))
    refresh_queue = bool(wf_args.get("refresh_queue", True))
    course = str(wf_args.get("course") or "").strip()
    defect = str(wf_args.get("defect") or "").strip()
    max_effort_tier = float(wf_args.get("max_effort_tier", 2.0))
    rank_index = max(0, int(wf_args.get("rank_index", 0)))
    skip_generators = list(wf_args.get("skip_generators") or [])
    retry_failed = bool(wf_args.get("retry_failed", False))
    max_rounds = max(1, min(5, int(wf_args.get("max_rounds", 3))))
    max_det_retries = max(1, min(10, int(wf_args.get("max_det_retries", 3))))
    allow_when_pr_open = bool(wf_args.get("allow_when_pr_open", False))
    revise_pr = int(wf_args.get("revise_pr") or 0)
    human_feedback = str(wf_args.get("human_feedback") or "").strip()
    allow_effort_edit = bool(wf_args.get("allow_effort_edit", False))
    coder_model = str(wf_args.get("coder_model", "inherit"))
    reviewer_model = str(wf_args.get("reviewer_model", "inherit"))

    python_bin = (
        ri._find_env_bin("python", repo_root=repo_root)
        or ri._find_env_bin("python3", repo_root=repo_root)
        or ("python" if os.name == "nt" else "python3")
    )
    gh_bin = ri._find_env_bin("gh", repo_root=repo_root)

    started_at = ri._utc_iso()
    t0 = time.monotonic()
    live_state = {
        "active": True,
        "track": "Track 2: Topic Quality Improver",
        "mode": "topic_quality_improver",
        "started_at": started_at,
        "phase": "Preflight & scan highest-leverage target",
        "dry_run": dry_run,
        "max_rounds": max_rounds,
        "current_round": 0,
        "item_title": None,
        "generator": None,
        "kind": "generation",
        "human_led": False,
        "branch": None,
        "status": "running",
        "rounds": [],
    }

    def _update_state(**updates):
        live_state.update(updates)
        try:
            ri._write_improver_state(repo_root, live_state)
        except OSError:
            pass

    # Phase 1: Guard check & select highest-leverage generator (or load existing PR for send-back revision)
    phase(f"Preflight & load PR #{revise_pr} for revision" if revise_pr else "Preflight & select highest-leverage generator")
    _update_state(phase=f"Preflight & load PR #{revise_pr} for revision" if revise_pr else "Preflight & select highest-leverage generator")

    open_pr_branches = []
    if gh_bin and not revise_pr:
        rc, out, err = ri._run(
            [gh_bin, "pr", "list", "--state", "open", "--json", "number,headRefName,title,url,isDraft"],
            repo_root,
            timeout=30,
        )
        if rc == 0:
            open_prs = json.loads(out or "[]")
            agent_prs = [p for p in open_prs if str(p.get("headRefName", "")).startswith("agent/")]
            open_pr_branches = [str(p.get("headRefName", "")) for p in agent_prs]
            if agent_prs and not allow_when_pr_open:
                log("STOPPED: An agent/* PR is already open. Review/merge or pass allow_when_pr_open=true.")
                _update_state(active=False, status="skipped_open_agent_pr", open_prs=agent_prs)
                print(json.dumps({"status": "skipped_open_agent_pr", "open_prs": agent_prs}, indent=2))
                raise SystemExit(0)
        else:
            log(f"Warning: could not list open PRs via gh ({err.strip()}); continuing.")

    queue_path = repo_root / "scripts" / "output" / "quality_queue.json"
    runs_path = repo_root / "scripts" / "output" / "improver_runs.jsonl"
    if refresh_queue or not queue_path.is_file():
        log("Running live scripts/quality_queue.py scan across Ready catalog...")
        queue_data = sel.refresh_quality_queue(python_bin, repo_root, out_path=queue_path)
    else:
        queue_data = json.loads(queue_path.read_text(encoding="utf-8"))

    revise_pr_url = None
    human_disagreement_notes = []

    if revise_pr:
        if not gh_bin:
            raise RuntimeError("revise_pr requires gh CLI to fetch PR metadata.")
        v_rc, v_out, v_err = ri._run(
            [gh_bin, "pr", "view", str(revise_pr), "--json", "number,url,headRefName,title,body,comments,reviews"],
            repo_root,
            timeout=30,
        )
        if v_rc != 0:
            raise RuntimeError(f"Failed to inspect PR #{revise_pr}: {v_err.strip() or v_out.strip()}")
        pr_info = json.loads(v_out or "{}")
        branch_name = str(pr_info.get("headRefName") or "").strip()
        revise_pr_url = str(pr_info.get("url") or "").strip()
        pr_body_text = str(pr_info.get("body") or "")
        pr_title_text = str(pr_info.get("title") or "")

        # Extract generator key from PR body/title or branch slug match in quality_queue
        gen_m = re.search(r"\*\*Generator:\*\*\s*`([^`]+)`", pr_body_text) or re.search(
            r"Improve\s+`([^`]+)`", pr_title_text + "\n" + pr_body_text
        )
        gen_key = gen_m.group(1).strip() if gen_m else ""

        # Match against quality_queue.json to preserve before_defect_score / all_affected_types
        matched_q = None
        for g in queue_data.get("generators") or []:
            gk = str(g.get("generator") or "").strip()
            if (gen_key and gk == gen_key) or (branch_name and f"agent/improve-{sel.slugify_generator(gk)}" == branch_name):
                matched_q = g
                gen_key = gk
                break

        sample_m = re.search(r"<!--\s*sample-types:\s*([^>]+?)\s*-->", pr_body_text, re.I)
        parsed_samples = [
            s.strip(" `'\"") for s in (sample_m.group(1).split(",") if sample_m else []) if s.strip(" `'\"")
        ]

        if matched_q is not None:
            affected = [t["type_id"] for t in (matched_q.get("affected_topics") or [])]
            target = {
                "generator": gen_key,
                "branch": branch_name,
                "title": f"Revise PR #{revise_pr}: Improve `{gen_key}` quality",
                "body": f"Sending back PR #{revise_pr} (`{branch_name}`) to address human quality disagreements while keeping all defects resolved.",
                "sample_types": parsed_samples or affected[:5],
                "all_affected_types": list(dict.fromkeys([*affected, *parsed_samples])),
                "before_leverage": float(matched_q.get("leverage", 0.0)),
                "before_defect_score": int(matched_q.get("total_defect_score", 0)),
                "before_effort_tier": float(matched_q.get("effort_tier", 2.0)),
                "before_defect_counts": dict(matched_q.get("defect_counts") or {}),
                "seed_salt": queue_data.get("seed_salt") or "",
            }
        else:
            if not gen_key:
                gen_key = branch_name.removeprefix("agent/improve-").replace("-", "_")
            target = {
                "generator": gen_key,
                "branch": branch_name,
                "title": f"Revise PR #{revise_pr}: Improve `{gen_key}` quality",
                "body": f"Sending back PR #{revise_pr} (`{branch_name}`) to address human quality disagreements while keeping all defects resolved.",
                "sample_types": parsed_samples,
                "all_affected_types": parsed_samples,
                "before_leverage": 0.0,
                "before_defect_score": 0,
                "before_effort_tier": 2.0,
                "before_defect_counts": {},
                "seed_salt": queue_data.get("seed_salt") or "",
            }

        # Collect human feedback from calibration.jsonl, GitHub PR comments/reviews, and explicit arg
        human_disagreement_notes.extend(
            ri._load_pr_disagreement_feedback(repo_root, pr_number=revise_pr, type_ids=target["all_affected_types"])
        )
        for rev in pr_info.get("reviews") or []:
            body = str(rev.get("body") or "").strip()
            if body:
                human_disagreement_notes.append(f"[PR #{revise_pr} review] {body}")
        for cmt in pr_info.get("comments") or []:
            body = str(cmt.get("body") or "").strip()
            if body and not body.startswith("<!-- track2-revision -->"):
                human_disagreement_notes.append(f"[PR #{revise_pr} comment] {body}")
        if human_feedback:
            human_disagreement_notes.append(f"[Human feedback] {human_feedback}")
    else:
        pick = sel.select_highest_leverage_target(
            queue_data,
            course=course,
            defect=defect,
            max_effort_tier=max_effort_tier,
            rank_index=rank_index,
            skip_generators=skip_generators,
            open_pr_branches=open_pr_branches,
            runs_path=runs_path,
            retry_failed=retry_failed,
        )
        target = pick.get("selected")
        if target is None:
            log("No eligible flagged generators matched the auto-selection criteria.")
            _update_state(active=False, status="queue_empty")
            print(json.dumps({"status": "queue_empty", "skipped": pick.get("skipped", [])}, indent=2))
            raise SystemExit(0)

    gen_key = target["generator"]
    branch_name = target["branch"]
    sample_types = list(target["sample_types"])
    all_affected_types = list(target["all_affected_types"])
    rubric_text = (repo_root / "QUALITY_RUBRIC.md").read_text(encoding="utf-8")

    log(
        f"{'Revising PR #' + str(revise_pr) + ' for' if revise_pr else 'Auto-selected'} generator `{gen_key}` "
        f"(leverage={target['before_leverage']}, score={target['before_defect_score']}, "
        f"effort={target['before_effort_tier']}, topics={len(all_affected_types)}) -> branch `{branch_name}`"
    )
    _update_state(
        item_title=target["title"],
        generator=gen_key,
        branch=branch_name,
        sample_types=sample_types,
        before_leverage=target["before_leverage"],
        before_defect_score=target["before_defect_score"],
    )

    effort_lock_rule = (
        ""
        if allow_effort_edit
        else "- NEVER edit `question_engine/ml/effort.py`, `effort_calc.py`, or `effort_geo.py`. Effort scoring is locked; deterministic verification will REJECT any commit modifying `question_engine/ml/effort*.py`.\n"
    )

    # Phase 2: Isolated Coder agent
    coder_system = f"""You are the Coder for Track 2: Topic Quality Improver on elementary_math.

STRICT BOUNDARIES (OVERRIDE AGENTS.md):
- NEVER commit directly to main. Work ONLY on branch `{branch_name}` branched from `origin/main`.
- Keep changes small, localized, and scoped to generator `{gen_key}` and its affected topics. If this requires a wholesale rewrite, make NO code changes and set requires_wholesale_rewrite=true.
{effort_lock_rule}- NEVER pad difficulty metrics (`cost_pad` or fake effort metadata). Fixes must improve real generated questions.
- NEVER push to origin and NEVER open a pull request — the orchestrator handles review, pushing, and draft PR creation.
- NEVER delete files you did not create in this task.
- Always run Python tests using `"{python_bin}"` (with `PYTHONPATH=.`).

When finished with a round, commit all your changes cleanly on `{branch_name}` (working tree clean) and return the JSON result via `finish`."""

    coder = agent(
        prompt=coder_system,
        role=f"Coder ({branch_name})",
        type_name="self",
        workspace="share",
        model=coder_model,
    )

    if revise_pr:
        ri._detach_stale_worktree_for_branch(repo_root, branch_name)
        resume_info = {"resumed": True, "commit_sha": f"origin/{branch_name}", "commits_ahead": 1, "prior_criticisms": []}
        log(f"Sending back PR #{revise_pr} on branch `{branch_name}` with {len(human_disagreement_notes)} human disagreement note(s)")
        prior_crit_block = (
            "\n\nHUMAN DISAGREEMENT / PR SEND-BACK FEEDBACK (MUST ADDRESS FULLY ON TOP OF EXISTING PR COMMITS):\n"
            + "\n".join(f"- {n}" for n in (human_disagreement_notes or ["Address all updated QUALITY_RUBRIC.md criteria (including Criterion 4: smooth overlapping D weights, decoupled story contexts, qualitative math jumps across D)."]))
        )
        step_1_git = (
            f"1. Run `git fetch origin main {branch_name}`, check out the existing PR branch "
            f"(`git checkout -B {branch_name} origin/{branch_name}`), and merge `origin/main` "
            f"(`git merge --no-edit origin/main`) so you keep all existing PR commits AND get the latest `QUALITY_RUBRIC.md`, `FIX_PLAYBOOK.md`, and `question_engine/verification/`. "
            f"Do NOT reset to `origin/main` — build directly on top of the existing PR branch."
        )
    else:
        resume_info = ri._prepare_resume_branch(repo_root, branch_name, generator=gen_key)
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
                f"(`git merge --no-edit origin/main`) so you have the latest shared helpers (`question_engine/verification/cas.py`, `sympy_ledger.json`, `FIX_PLAYBOOK.md`) without losing prior commits. "
                f"Do NOT reset to `origin/main` — inspect `git log --oneline origin/main..HEAD` and build on top of the existing progress."
            )
        else:
            prior_crit_block = ""
            step_1_git = f"1. Run `git fetch origin main` and create/reset branch `{branch_name}` from `origin/main` (`git checkout -B {branch_name} origin/main`)."

    playbook_keys = list((target.get("before_defect_counts") or {}).keys())
    for extra_key in ("rigid_skeletons_and_step_cutoffs", "compositional_radicals_vs_incidentals"):
        if extra_key not in playbook_keys:
            playbook_keys.append(extra_key)
    playbook_index = ri._build_fix_playbook_index(repo_root, defect_keys=playbook_keys)
    playbook_block = f"\n\n{playbook_index}" if playbook_index else ""

    initial_coder_prompt = f"""Fix the following highest-leverage generation defect automatically selected from `scripts/quality_queue.py`:

{target['body']}{prior_crit_block}{playbook_block}

All affected `type_id`s on generator `{gen_key}`: {', '.join(all_affected_types)}
Before defect counts: {json.dumps(target['before_defect_counts'])}

Steps:
{step_1_git}
2. Inspect generator `{gen_key}` and its catalog/preset wiring for the affected `type_id`s.
3. Design a compact compositional **"Radicals vs. Incidentals"** fix (~150–350 lines, reusing existing primitive engines rather than 20+ copy-pasted `if form_id ==` branches):
   - Use 6–10 well-spaced `FormSpec`s + optional `ModifierSpec`s (`question_engine.frameworks.form_selector`) with finite `d_max` ceilings on low/mid forms, wide parameter domains (>=15–25 distinct instances per mid/high-D form so `ci_pr_samples.py --strict` never hits duplicate or narrow-pool failures), and decoupled surface contexts (`question_engine.word_problems.contexts.pick_context`).
   - Stamp standardized metadata on every question via `build_form_metadata(form, split, modifiers=..., sub_form=..., context_id=..., prompt_latex=..., answer_latex=...)`.
   - Do **NOT** modify `question_engine/ml/effort*.py`.
   - For symbolic/algebraic/trig/precalc/calc math, construct and verify answers with SymPy (`question_engine/verification/cas.py`). For pure exact integer/`Fraction` math, keep exact Python arithmetic and verify mathematically in the regression test.
   - Note: The Independent Reviewer will blindly rank shuffled unlabeled slices (`Slice A .. Slice F` with zero `D` or `Effort` shown), so every adjacent D band must be noticeably harder than the last on the math alone!
4. Add a targeted regression test under `question_engine/tests/` covering mathematical correctness, non-grid D scaling, same-D variety, per-form pool breadth (>=12 unique prompts in 15 draws for mid/high forms), and overlap gating, and run it with `PYTHONPATH=. "{python_bin}" -m pytest <test_file> -q --tb=short`.
5. Sanity-check live output with `PYTHONPATH=. "{python_bin}" scripts/ci_pr_samples.py --types {','.join(sample_types)} --strict`. If all topics for `{gen_key}` are SymPy-verified, update `{gen_key}` to `"status": "cas_verified"` (and `uses_sympy_in_source` / `notes`) in `question_engine/verification/sympy_ledger.json`.
6. If you solve a genuinely new reusable defect pattern not in `.agents/skills/project-improver/FIX_PLAYBOOK.md`, optionally append a concise entry there. Commit cleanly on `{branch_name}` (`git status` must be clean). Do NOT push or open a PR.
7. Return `workspace_dir`, `branch`, `commit_sha`, `changed_files`, `targeted_test_paths`, `sample_types`, and `requires_wholesale_rewrite`."""

    final_result = {
        "status": "failed",
        "track": "Track 2: Topic Quality Improver",
        "mode": "topic_quality_improver",
        "generator": gen_key,
        "item_title": target["title"],
        "kind": "generation",
        "human_led": False,
        "branch": branch_name,
        "resumed_from_commit": resume_info["commit_sha"],
        "started_at": started_at,
        "before_leverage": target["before_leverage"],
        "before_defect_score": target["before_defect_score"],
        "rounds": [],
    }

    passed = False
    last_coder_out = None
    last_review = None
    last_samples_md = ""
    last_verify_summary = ""
    last_diff_stat = ""
    last_delta = None
    has_pytest_cache = None

    try:
        round_num = 1
        det_retries = 0
        while round_num <= max_rounds:
            retry_suffix = f" (det retry {det_retries}/{max_det_retries})" if det_retries > 0 else ""
            impl_phase = f"Round {round_num}/{max_rounds} — Implement ({gen_key}){retry_suffix}"
            phase(impl_phase)
            _update_state(current_round=round_num, det_retry=det_retries, phase=impl_phase)

            if round_num == 1 and det_retries == 0:
                turn_prompt = initial_coder_prompt
            elif det_retries > 0:
                turn_prompt = f"""Deterministic verification FAILED on `{branch_name}` (retry {det_retries}/{max_det_retries}; this does NOT count against your {max_rounds} Independent Review rounds).

Fix ONLY these deterministic failures:
{last_verify_summary}

Re-run your tests and strict sample checks, commit cleanly on `{branch_name}` (do NOT push), and return the updated JSON."""
            else:
                crit_bullets = "\n".join(f"- {c}" for c in ((last_review or {}).get("criticisms") or []))
                turn_prompt = f"""Review Round {round_num - 1} FAILED on `{branch_name}`. Fix ONLY these specific issues:

Deterministic verification notes:
{last_verify_summary}

Criticisms:
{crit_bullets or '- See verification notes above.'}

Re-run your tests and strict sample checks, commit cleanly on `{branch_name}` (do NOT push), and return the updated JSON."""

            coder_out = await coder(turn_prompt, schema=ri.CODER_SCHEMA)
            last_coder_out = dict(coder_out)
            log(f"Coder commit: {coder_out['commit_sha'][:10]} | files: {coder_out['changed_files']}")

            if coder_out.get("requires_wholesale_rewrite"):
                final_result["status"] = "needs_wholesale_rewrite"
                final_result["rewrite_reason"] = coder_out.get("rewrite_reason", "")
                break

            raw_ws = str(coder_out.get("workspace_dir", "")).strip()
            ws_dir = Path(raw_ws) if raw_ws else Path("__missing__")
            if not ws_dir.exists():
                wt_rc, wt_out, _ = ri._run(["git", "worktree", "list", "--porcelain"], repo_root, timeout=30)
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
                    ws_dir = recovered
                else:
                    raise RuntimeError(f"Coder workspace_dir does not exist: {ws_dir}")
            else:
                ws_dir = ws_dir.resolve()
            last_coder_out["workspace_dir"] = str(ws_dir)

            # Deterministic verification: pytest + ci_pr_samples --strict + before/after quality_queue delta
            det_phase = f"Round {round_num}/{max_rounds} — Deterministic Verify"
            phase(det_phase)
            _update_state(phase=det_phase)

            test_paths = [t for t in coder_out.get("targeted_test_paths", []) if (ws_dir / t).exists() and t.endswith(".py")]
            merged_sample_types = list(dict.fromkeys([*sample_types, *list(coder_out.get("sample_types", []))]))
            quiet_env = {"QE_LOG_GENERATED": "0"}

            def _run_py_task():
                nonlocal has_pytest_cache
                if not test_paths:
                    return None
                if has_pytest_cache is False:
                    return ri._run([python_bin, "-m", "unittest", *test_paths], ws_dir, timeout=180, extra_env=quiet_env)
                rc, out, err = ri._run([python_bin, "-m", "pytest", *test_paths, "-q", "--tb=short"], ws_dir, timeout=180, extra_env=quiet_env)
                if rc != 0 and "No module named pytest" in (err or ""):
                    has_pytest_cache = False
                    return ri._run([python_bin, "-m", "unittest", *test_paths], ws_dir, timeout=180, extra_env=quiet_env)
                has_pytest_cache = True
                return rc, out, err

            reviewer_salt = ri._make_blind_reviewer_salt(round_num)
            samples_cmd, _ = ri._build_ci_samples_cmd(
                python_bin,
                ws_dir,
                merged_sample_types,
                commit_sha=coder_out.get("commit_sha", ""),
                seed_salt=reviewer_salt,
            )

            tmp_after = Path(tempfile.gettempdir()) / f"topic_quality_improver_after_{os.getpid()}_{round_num}.json"
            tmp_blind_key = Path(tempfile.gettempdir()) / f"topic_quality_improver_blind_{os.getpid()}_{round_num}.json"
            delta_cmd = [
                python_bin,
                "scripts/quality_queue.py",
                "--types",
                ",".join(all_affected_types),
                "--seed-salt",
                target.get("seed_salt") or coder_out.get("commit_sha", "")[:12],
                "--out",
                str(tmp_after),
            ]
            blind_cmd = [
                python_bin,
                "scripts/ci_pr_samples.py",
                "--types",
                ",".join(merged_sample_types[:5]),
                "--seed-salt",
                reviewer_salt,
                "--blind-review",
                "--blind-key-out",
                str(tmp_blind_key),
            ]

            with ThreadPoolExecutor(max_workers=4) as pool:
                f_py = pool.submit(_run_py_task)
                f_sam = pool.submit(ri._run, samples_cmd, ws_dir, 120, quiet_env)
                f_del = pool.submit(ri._run, delta_cmd, ws_dir, 120, quiet_env)
                f_bld = pool.submit(ri._run, blind_cmd, ws_dir, 120, quiet_env)
                py_res = f_py.result()
                s_rc, s_out, s_err = f_sam.result()
                d_rc, _d_out, d_err = f_del.result()
                b_rc, b_out, b_err = f_bld.result()

            verify_sections = []
            checks_ok = []

            forbidden_effort = ri._check_forbidden_effort_edits(
                ws_dir, allow_effort_edit=allow_effort_edit
            )
            if forbidden_effort:
                verify_sections.append(
                    f"effort.py lock: FAIL — Forbidden edits to locked effort file(s): {', '.join(forbidden_effort)}. Revert `question_engine/ml/effort*.py`."
                )
                checks_ok.append(False)
            else:
                verify_sections.append("effort.py lock: PASS")
                checks_ok.append(True)

            if py_res is not None:
                pt_rc, pt_out, pt_err = py_res
                pt_ok = pt_rc == 0
                verify_sections.append(f"pytest ({', '.join(test_paths)}): {'PASS' if pt_ok else 'FAIL'}\n{(pt_out + chr(10) + pt_err).strip()[-3000:]}")
                checks_ok.append(pt_ok)
            else:
                verify_sections.append("pytest: FAIL — No valid Python targeted_test_paths returned by Coder.")
                checks_ok.append(False)

            samples_ok = s_rc == 0
            last_samples_md = s_out.strip() if s_out.strip() else f"ERROR:\n{s_err}"
            if not samples_ok:
                verify_sections.append(f"ci_pr_samples --strict: FAIL\n{(s_out + chr(10) + s_err).strip()[-3000:]}")
                checks_ok.append(False)
            else:
                verify_sections.append("ci_pr_samples --strict: PASS")
                checks_ok.append(True)

            blind_md = b_out.strip() if (b_rc == 0 and b_out.strip()) else last_samples_md
            blind_key = {}
            if b_rc == 0 and tmp_blind_key.is_file():
                try:
                    blind_key = json.loads(tmp_blind_key.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    blind_key = {}
            try:
                if tmp_blind_key.is_file():
                    tmp_blind_key.unlink()
            except OSError:
                pass
            if not blind_key and merged_sample_types:
                verify_sections.append(f"ci_pr_samples --blind-review: WARN ({b_err.strip()[:300]})")

            delta_ok = False
            if d_rc == 0 and tmp_after.is_file():
                after_data = json.loads(tmp_after.read_text(encoding="utf-8"))
                try:
                    tmp_after.unlink()
                except OSError:
                    pass
                last_delta = sel.compute_leverage_delta(target, after_data)
                delta_ok = bool(last_delta["improved"]) or (
                    bool(revise_pr) and int(last_delta.get("after_defect_score", 1)) == 0
                )
                verify_sections.append(
                    f"quality_queue defect delta ({gen_key}): {'PASS' if delta_ok else 'FAIL'} "
                    f"(score {last_delta['before_defect_score']} -> {last_delta['after_defect_score']}, "
                    f"before={last_delta['before_defect_counts']}, after={last_delta['after_defect_counts']})"
                )
                checks_ok.append(delta_ok)
            else:
                verify_sections.append(f"quality_queue defect delta: FAIL ({d_err.strip()[:400]})")
                checks_ok.append(False)

            det_ok = bool(checks_ok) and all(checks_ok)
            last_verify_summary = "\n\n".join(verify_sections)
            log(f"Round {round_num} deterministic verify: {'PASS' if det_ok else 'FAIL'}")

            if not det_ok:
                det_crit = [
                    "Deterministic verification, effort-lock check, or defect-score reduction check failed; see verification notes."
                ]
                det_retries += 1
                final_result["rounds"].append(
                    {
                        "round": round_num,
                        "det_retry": det_retries,
                        "counted_as_review_round": False,
                        "commit_sha": coder_out["commit_sha"],
                        "deterministic_ok": False,
                        "samples_ok": samples_ok,
                        "defect_delta": last_delta,
                        "verdict": "FAIL_DETERMINISTIC",
                        "criticisms": det_crit,
                    }
                )
                _update_state(rounds=final_result["rounds"], last_verify_summary=last_verify_summary[-2000:])
                if det_retries > max_det_retries:
                    log(f"Exceeded max deterministic retries ({max_det_retries}) in Round {round_num}; stopping.")
                    final_result["status"] = "failed_deterministic"
                    final_result["final_criticisms"] = det_crit
                    break
                continue

            det_retries = 0

            # Independent Reviewer (Stage A: Blind Shuffled Comparative Judgment + Stage B: Code/Rubric Audit)
            rev_phase = f"Round {round_num}/{max_rounds} — Independent Review"
            phase(rev_phase)
            _update_state(phase=rev_phase)

            _, diff_stat, _ = ri._run(["git", "diff", "--stat", "origin/main...HEAD"], ws_dir)
            _, full_diff, _ = ri._run(["git", "diff", "origin/main...HEAD"], ws_dir)
            last_diff_stat = diff_stat.strip()
            diff_for_review = full_diff if len(full_diff) <= 24000 else (full_diff[:24000] + "\n\n... [truncated] ...")

            human_review_block = ""
            if human_disagreement_notes:
                human_review_block = (
                    "\n\n== HUMAN DISAGREEMENT / SEND-BACK REQUIREMENTS (ALL MUST BE RESOLVED FOR PASS) ==\n"
                    + "\n".join(f"- {n}" for n in human_disagreement_notes)
                )

            review_prompt = f"""You are an INDEPENDENT code reviewer and math question Quality Judge for elementary_math.
You have NEVER seen the Coder's explanation — judge strictly from the target defect, git diff, deterministic verification & defect-score delta, the BLIND SHUFFLED sample packet below, and QUALITY_RUBRIC.md.

== AUTO-SELECTED TARGET ==
{target['body']}{human_review_block}

== QUALITY_RUBRIC.md ==
{rubric_text}

== GIT DIFF STAT (origin/main...HEAD) ==
{last_diff_stat}

== GIT DIFF ==
```diff
{diff_for_review}
```

== DETERMINISTIC VERIFICATION & DEFECT DELTA ==
```text
{last_verify_summary}
```

== BLIND SHUFFLED SAMPLE PACKET (SALT: {reviewer_salt} | D & EFFORT STRIPPED, RANDOM SLICE ORDER) ==
{blind_md}

== CHECKLIST (all must pass for verdict="PASS") ==
1. **Stage A — Blind Shuffled Difficulty Ordering (FIRST, before anchoring on code constants):**
   - For EVERY `type_id` in the Blind Shuffled Sample Packet above, solve all slices cold and rank them from **easiest to hardest** (`blind_rankings[type_id] = ["Slice ...", ...]`).
   - Flag any pair of slices that feel tied/madlib-identical or lack a clear qualitative step up in mathematical structure, or if the hardest slices fail to reach authentic `D=22..25` ceiling difficulty.
   - Populate `"blind_rankings"` in your JSON response for every topic in the packet! (The orchestrator deterministically checks your blind ranking against the hidden true D order.)
2. Static correctness, scope, and zero metric padding (no `cost_pad`, no edits to locked `question_engine/ml/effort*.py`, clean `prompt_text`).
3. Real reduction in the flagged defect without regressing mathematical accuracy or variety.
4. Same-D Madlib & Pool Breadth Check: Ensure no slice collapses into swapped-noun madlibs or tiny 2–4 option number stubs.
5. Cold answerability across all slices using ONLY skills taught at that grade/course (check prerequisite boundaries carefully).
6. Grade against every criterion in QUALITY_RUBRIC.md and compare with comparable OpenStax problems in `scripts/output/example_mining/` or `question_engine/frameworks/primitives/openstax_form_catalogs/`.

Return structured verdict JSON via `finish`."""

            review = await agent(
                prompt=review_prompt,
                schema=ri.REVIEW_SCHEMA,
                role=f"Independent Reviewer (Round {round_num})",
                type_name="research",
                model=reviewer_model,
            )

            blind_checks = {}
            if blind_key:
                from scripts.ci_pr_samples import verify_blind_slice_ranking

                pred_map = review.get("blind_rankings") or {}
                rev_crits = list(review.get("criticisms") or [])
                for b_tid, b_info in blind_key.items():
                    pred_list = pred_map.get(b_tid)
                    if not isinstance(pred_list, list) or not pred_list:
                        blind_checks[b_tid] = {"passed": False, "tau": -1.0, "error": "missing blind_rankings entry"}
                        review["verdict"] = "FAIL"
                        rev_crits.append(
                            f"Blind Comparative Judgment FAILED for `{b_tid}`: Reviewer omitted `blind_rankings[{b_tid!r}]`."
                        )
                        continue
                    b_res = verify_blind_slice_ranking(
                        pred_list, b_info["expected_order"], b_info["slice_to_d"]
                    )
                    blind_checks[b_tid] = b_res
                    if not b_res["passed"]:
                        review["verdict"] = "FAIL"
                        rev_crits.append(
                            f"Blind Comparative Judgment FAILED for `{b_tid}` (tau={b_res['tau']}): "
                            f"blind order {b_res['predicted_order']} disagreed with true D order {b_res['expected_order']} "
                            f"(inversions={b_res['inversions']}). Fix D-band separation and high-D ceiling so slices climb unmistakably on the math alone."
                        )
                review["criticisms"] = rev_crits

            last_review = review
            final_result["rounds"].append(
                {
                    "round": round_num,
                    "commit_sha": coder_out["commit_sha"],
                    "reviewer_seed_salt": reviewer_salt,
                    "deterministic_ok": True,
                    "samples_ok": True,
                    "defect_delta": last_delta,
                    "blind_ranking_checks": blind_checks,
                    "verdict": review["verdict"],
                    "criticisms": review.get("criticisms", []),
                }
            )
            _update_state(rounds=final_result["rounds"], last_verify_summary=last_verify_summary[-2000:])

            if review["verdict"] == "PASS":
                passed = True
                break
            round_num += 1

        # Phase 3: Push & open Draft PR
        if passed and last_coder_out and last_review:
            ws_dir = Path(last_coder_out["workspace_dir"])
            merged_sample_types = list(dict.fromkeys([*sample_types, *list(last_coder_out.get("sample_types", []))]))
            delta_md = (
                f"- **Generator:** `{gen_key}`\n"
                f"- **Defect score:** `{last_delta['before_defect_score']}` -> `{last_delta['after_defect_score']}` (delta `{last_delta['score_delta']}`)\n"
                f"- **Before defects:** `{json.dumps(last_delta['before_defect_counts'])}`\n"
                f"- **After defects:** `{json.dumps(last_delta['after_defect_counts'])}`"
                if last_delta
                else ""
            )
            pr_body = "\n".join(
                [
                    f"<!-- sample-types: {', '.join(merged_sample_types)} -->",
                    "## Auto-Selected Target (`quality_queue.py`)",
                    "",
                    target["body"],
                    "",
                    "## Quality Queue Delta",
                    delta_md,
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
                    "```text",
                    last_verify_summary,
                    "```",
                    "",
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
            ).strip() + "\n"

            if dry_run:
                phase("Dry run complete")
                final_result["status"] = "dry_run_passed"
                final_result["after_defect_score"] = (last_delta or {}).get("after_defect_score")
                final_result["pr_body_preview"] = pr_body[:4000]
            else:
                phase(f"Push revision & update PR #{revise_pr}" if revise_pr else "Push branch & open Draft PR")
                _update_state(phase=f"Push revision & update PR #{revise_pr}" if revise_pr else "Push branch & open Draft PR")
                push_rc, push_out, push_err = ri._run(["git", "push", "-u", "origin", branch_name], ws_dir, timeout=60)
                if push_rc != 0:
                    raise RuntimeError(f"git push failed: {push_err}\n{push_out}")

                if gh_bin and revise_pr:
                    ed_rc, ed_out, ed_err = ri._run(
                        [gh_bin, "pr", "edit", str(revise_pr), "--body", pr_body],
                        ws_dir,
                        timeout=60,
                    )
                    comment_body = (
                        f"<!-- track2-revision -->\n"
                        f"### Track 2 Revision Pushed (`{last_coder_out['commit_sha'][:10]}`)\n\n"
                        f"Addressed human disagreement feedback on top of the existing PR branch and re-passed deterministic verification + Independent Review.\n\n"
                        f"{last_review['pr_summary']}"
                    )
                    ri._run([gh_bin, "pr", "comment", str(revise_pr), "--body", comment_body], ws_dir, timeout=60)
                    final_result["status"] = "draft_pr_revised" if ed_rc == 0 else "branch_pushed_gh_failed"
                    final_result["pr_url"] = revise_pr_url or f"https://github.com/gkane1234/elementary_math/pull/{revise_pr}"
                    final_result["after_defect_score"] = (last_delta or {}).get("after_defect_score")
                    if ed_rc != 0:
                        final_result["gh_error"] = (ed_err or ed_out).strip()[-1000:]
                elif gh_bin:
                    pr_rc, pr_out, pr_err = ri._run(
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
                            f"[Topic Quality Improver] {target['title']}",
                            "--body",
                            pr_body,
                        ],
                        ws_dir,
                        timeout=60,
                    )
                    if pr_rc == 0:
                        pr_url = pr_out.strip().splitlines()[-1]
                        final_result["status"] = "draft_pr_opened"
                        final_result["pr_url"] = pr_url
                        final_result["after_defect_score"] = (last_delta or {}).get("after_defect_score")
                    else:
                        final_result["status"] = "branch_pushed_gh_failed"
                        final_result["gh_error"] = (pr_err or pr_out).strip()[-1000:]
                        final_result["compare_url"] = f"https://github.com/gkane1234/elementary_math/compare/main...{branch_name}?expand=1"
                else:
                    final_result["status"] = "branch_pushed_no_gh"
                    final_result["compare_url"] = f"https://github.com/gkane1234/elementary_math/compare/main...{branch_name}?expand=1"
        elif final_result["status"] not in ("needs_wholesale_rewrite", "failed_deterministic"):
            phase("Failed after max rounds")
            final_result["status"] = "failed_max_rounds"
            final_result["final_criticisms"] = (last_review or {}).get("criticisms", [])
    finally:
        del coder
        final_result["duration_sec"] = round(time.monotonic() - t0, 2)
        final_result["finished_at"] = ri._utc_iso()
        _update_state(
            active=False,
            phase="Finished",
            status=final_result["status"],
            duration_sec=final_result["duration_sec"],
            pr_url=final_result.get("pr_url"),
            compare_url=final_result.get("compare_url"),
        )
        try:
            ri._append_improver_run(repo_root, final_result)
        except OSError:
            pass

    print(json.dumps(final_result, indent=2))


if "WORKSPACES" in globals() and "agent" in globals():
    await _run_topic_quality_improver_workflow()
