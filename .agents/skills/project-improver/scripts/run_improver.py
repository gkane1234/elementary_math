"""Antigravity run_workflow script for Project Improver.

Orchestrates:
  1. Duplicate-PR guard (checks open agent/* PRs via gh)
  2. Pick top unchecked item from BACKLOG.md
  3. Isolated Coder agent (workspace="share") -> branch agent/<slug>
  4. Deterministic verification (math312 pytest + scripts/ci_pr_samples.py + git diff)
  5. Brand-new read-only Independent Reviewer + Quality Judge (type_name="research")
     with ZERO visibility into the Coder's explanation
  6. Up to max_rounds (default 3) fix/review iterations
  7. Push branch + open DRAFT PR (triggering GitHub Actions PR Verify & Sample Report)

Optional Args (passed via run_workflow Args dict):
  - dry_run (bool, default False): skip git push and gh pr create
  - max_rounds (int, default 3): max review/fix rounds
  - item_index (int, default 0): 0-based index among unchecked items in BACKLOG.md
  - allow_when_pr_open (bool, default False): bypass open agent/* PR guard
  - coder_model (str, default "inherit"): model tier for Coder
  - reviewer_model (str, default "inherit"): model tier for Independent Reviewer
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration & tool discovery
# ---------------------------------------------------------------------------

REPO_ROOT = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
WF_ARGS = args if isinstance(args, dict) else {}

DRY_RUN = bool(WF_ARGS.get("dry_run", False))
MAX_ROUNDS = max(1, min(5, int(WF_ARGS.get("max_rounds", 3))))
ITEM_INDEX = max(0, int(WF_ARGS.get("item_index", 0)))
ALLOW_WHEN_PR_OPEN = bool(WF_ARGS.get("allow_when_pr_open", False))
CODER_MODEL = str(WF_ARGS.get("coder_model", "inherit"))
REVIEWER_MODEL = str(WF_ARGS.get("reviewer_model", "inherit"))


def _find_env_bin(name):
    candidates = [
        Path.home() / "opt" / "anaconda3" / "envs" / "math312" / "bin" / name,
        Path.home() / "miniconda3" / "envs" / "math312" / "bin" / name,
        Path.home() / "anaconda3" / "envs" / "math312" / "bin" / name,
    ]
    for cand in candidates:
        if cand.exists() and os.access(str(cand), os.X_OK):
            return str(cand)
    found = shutil.which(name)
    return found or ""


PYTHON_BIN = _find_env_bin("python") or _find_env_bin("python3") or "python3"
GH_BIN = _find_env_bin("gh")
NPM_BIN = _find_env_bin("npm") or "npm"
NPX_BIN = _find_env_bin("npx") or "npx"
NODE_BIN = _find_env_bin("node") or "node"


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
# Phase 1: Guard check & pick work
# ---------------------------------------------------------------------------

phase("Preflight & pick backlog item")
log(f"Repo: {REPO_ROOT}")
log(f"Python: {PYTHON_BIN} | gh: {GH_BIN or '(not found)'} | dry_run={DRY_RUN} | max_rounds={MAX_ROUNDS}")

if GH_BIN and not ALLOW_WHEN_PR_OPEN:
    rc, out, err = _run(
        [GH_BIN, "pr", "list", "--state", "open", "--json", "number,headRefName,title,url,isDraft"],
        REPO_ROOT,
        timeout=30,
    )
    if rc == 0:
        open_prs = json.loads(out or "[]")
        agent_prs = [p for p in open_prs if str(p.get("headRefName", "")).startswith("agent/")]
        if agent_prs:
            log("STOPPED: An agent/* PR is already open. Review/merge or pass allow_when_pr_open=true.")
            for p in agent_prs:
                log(f"  - PR #{p['number']} ({p['headRefName']}): {p['title']} -> {p['url']}")
            print(json.dumps({"status": "skipped_open_agent_pr", "open_prs": agent_prs}, indent=2))
            raise SystemExit(0)
    else:
        log(f"Warning: could not list open PRs via gh ({err.strip()}); continuing.")

backlog_path = REPO_ROOT / "BACKLOG.md"
rubric_path = REPO_ROOT / "QUALITY_RUBRIC.md"
ux_rubric_path = REPO_ROOT / "UX_RUBRIC.md"
if not backlog_path.exists():
    raise RuntimeError(f"Missing {backlog_path}")
if not rubric_path.exists():
    raise RuntimeError(f"Missing {rubric_path}")

unchecked = _parse_unchecked_backlog(backlog_path.read_text(encoding="utf-8"))
if not unchecked:
    log("No unchecked items left in BACKLOG.md.")
    print(json.dumps({"status": "backlog_empty"}, indent=2))
    raise SystemExit(0)

if ITEM_INDEX >= len(unchecked):
    raise RuntimeError(f"item_index={ITEM_INDEX} out of range (only {len(unchecked)} unchecked items)")

item = unchecked[ITEM_INDEX]
item_kind = item.get("kind", "generation")
item_human_led = bool(item.get("human_led", False))
rubric_text = rubric_path.read_text(encoding="utf-8")
ux_rubric_text = ux_rubric_path.read_text(encoding="utf-8") if ux_rubric_path.exists() else rubric_text
branch_name = f"agent/{_slugify(item['title'])}"

log(f"Selected item #{ITEM_INDEX}: {item['title']}")
log(f"Kind: {item_kind} | human_led: {item_human_led} | Target branch: {branch_name}")
log(f"Initial sample_types: {item['sample_types']}")


# ---------------------------------------------------------------------------
# Phase 2: Spawn persistent Coder in an isolated shared workspace
# ---------------------------------------------------------------------------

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
        "5. If any question-generation files also changed, run `PYTHONPATH=. "
        + PYTHON_BIN
        + " scripts/ci_pr_samples.py --types <comma_separated_type_ids>`."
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
        f"- Always run Python tests using `{PYTHON_BIN}` (with `PYTHONPATH=.`)."
    )
    coder_step_3 = (
        "3. Make the smallest clean fix that satisfies every acceptance criterion, and add a targeted regression test under `question_engine/tests/`."
    )
    coder_step_4 = (
        f"4. Run `PYTHONPATH=. {PYTHON_BIN} -m pytest <your_test_file> <any_existing_related_test_files> -q --tb=short` and ensure all tests pass."
    )
    coder_step_5 = (
        f"5. If this item touches question generation, also run `PYTHONPATH=. {PYTHON_BIN} scripts/ci_pr_samples.py --types <comma_separated_type_ids>` to sanity-check the generated output yourself."
    )

CODER_SYSTEM = f"""You are the Coder for Project Improver on elementary_math.

STRICT BOUNDARIES (OVERRIDE AGENTS.md):
- NEVER commit directly to main. Work ONLY on branch `{branch_name}` branched from `origin/main`.
- Keep changes small, localized, and scoped to the single backlog item. If an item requires a wholesale rewrite, make NO code changes and set requires_wholesale_rewrite=true.
- NEVER push to origin and NEVER open a pull request — the orchestrator handles review, pushing, and draft PR creation.
- NEVER delete files you did not create in this task.
{kind_guidance}

When finished with a round, commit all your changes cleanly on `{branch_name}` (working tree clean) and return the JSON result via `finish`."""

coder = agent(
    prompt=CODER_SYSTEM,
    role=f"Coder ({branch_name})",
    type_name="self",
    workspace="share",
    model=CODER_MODEL,
)

initial_coder_prompt = f"""Implement the following single backlog item cleanly on branch `{branch_name}`:

{item['body']}

Steps:
1. Run `git fetch origin main` and create/reset branch `{branch_name}` from `origin/main` (`git checkout -B {branch_name} origin/main`).
2. Explore ONLY the code relevant to this item and respect its declared scope.
{coder_step_3}
{coder_step_4}
{coder_step_5}
6. Commit your changes cleanly on `{branch_name}` (`git status` must be clean). Do NOT push or open a PR.
7. Return `workspace_dir` (exact output of `pwd`), `branch`, `commit_sha` (`git rev-parse HEAD`), `changed_files`, `targeted_test_paths`, `sample_types` (list of affected type_ids), and `requires_wholesale_rewrite`."""

final_result = {
    "status": "failed",
    "item_title": item["title"],
    "branch": branch_name,
    "rounds": [],
}

passed = False
last_coder_out = None
last_review = None
last_samples_md = ""
last_verify_summary = ""
last_diff_stat = ""

try:
    for round_num in range(1, MAX_ROUNDS + 1):
        phase(f"Round {round_num}/{MAX_ROUNDS} — Implement")
        if round_num == 1:
            turn_prompt = initial_coder_prompt
        else:
            crit_bullets = "\n".join(f"- {c}" for c in (last_review.get("criticisms") or []))
            turn_prompt = f"""Independent review Round {round_num - 1} FAILED. Fix ONLY these specific issues on branch `{branch_name}`:

Deterministic verification notes:
{last_verify_summary}

Independent Reviewer criticisms:
{crit_bullets or '- See verification notes above.'}

Re-run the required deterministic checks for `{item_kind}`, commit your fixes on `{branch_name}` (working tree clean, do NOT push), and return the updated JSON."""

        coder_out = await coder(turn_prompt, schema=CODER_SCHEMA)
        last_coder_out = coder_out
        log(f"Coder commit: {coder_out['commit_sha'][:10]} | files: {coder_out['changed_files']}")

        if coder_out.get("requires_wholesale_rewrite"):
            log(f"Flagged wholesale rewrite: {coder_out.get('rewrite_reason')}")
            final_result["status"] = "needs_wholesale_rewrite"
            final_result["rewrite_reason"] = coder_out.get("rewrite_reason", "")
            break

        ws_dir = Path(str(coder_out.get("workspace_dir", "")).strip())
        if not ws_dir.exists():
            # Smaller coder models occasionally mistype the worktree path; recover from git worktree list.
            wt_rc, wt_out, _ = _run(["git", "worktree", "list", "--porcelain"], REPO_ROOT, timeout=30)
            recovered = None
            if wt_rc == 0:
                cur_wt = None
                for wt_line in wt_out.splitlines():
                    if wt_line.startswith("worktree "):
                        cur_wt = wt_line.split(" ", 1)[1].strip()
                    elif wt_line.strip() == f"branch refs/heads/{branch_name}" and cur_wt:
                        cand = Path(cur_wt)
                        if cand.exists():
                            recovered = cand
                            break
            if recovered is not None:
                log(f"Recovered Coder workspace_dir from git worktree list: {recovered} (reported: {ws_dir})")
                ws_dir = recovered
            else:
                raise RuntimeError(f"Coder workspace_dir does not exist: {ws_dir}")

        # -------------------------------------------------------------------
        # Deterministic verification (executed directly by orchestrator)
        # -------------------------------------------------------------------
        phase(f"Round {round_num}/{MAX_ROUNDS} — Deterministic Verify")

        _, diff_stat, _ = _run(["git", "diff", "--stat", "origin/main...HEAD"], ws_dir)
        _, full_diff, _ = _run(["git", "diff", "origin/main...HEAD"], ws_dir)
        last_diff_stat = diff_stat.strip()
        diff_for_review = full_diff if len(full_diff) <= 24000 else (full_diff[:24000] + "\n\n... [diff truncated at 24k chars] ...")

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

        verify_sections = []
        checks_ok = []

        # Python tests
        if item_kind == "generation" or touches_py:
            if py_tests:
                pt_rc, pt_out, pt_err = _run(
                    [PYTHON_BIN, "-m", "pytest", *py_tests, "-q", "--tb=short"],
                    ws_dir,
                    timeout=180,
                )
                pt_ok = pt_rc == 0
                pt_text = (pt_out + "\n" + pt_err).strip()
                verify_sections.append(f"pytest ({', '.join(py_tests)}): {'PASS' if pt_ok else 'FAIL'}\n{pt_text[-3000:]}")
                checks_ok.append(pt_ok)
            elif item_kind == "generation":
                verify_sections.append("pytest: FAIL — No valid Python targeted_test_paths returned by Coder.")
                checks_ok.append(False)

        # Web tests + tsc + next build
        if item_kind == "web" or touches_web:
            if not (ws_dir / "node_modules").exists():
                root_nm = REPO_ROOT / "node_modules"
                if root_nm.exists() and "package-lock.json" not in changed_files:
                    try:
                        os.symlink(str(root_nm), str(ws_dir / "node_modules"))
                    except OSError:
                        _run([NPM_BIN, "ci"], ws_dir, timeout=180)
                else:
                    _run([NPM_BIN, "ci"], ws_dir, timeout=180)

            tsc_rc, tsc_out, tsc_err = _run([NPX_BIN, "tsc", "--noEmit"], ws_dir, timeout=120)
            tsc_ok = tsc_rc == 0
            tsc_text = (tsc_out + "\n" + tsc_err).strip()
            verify_sections.append(f"tsc --noEmit: {'PASS' if tsc_ok else 'FAIL'}\n{tsc_text[-2000:]}")
            checks_ok.append(tsc_ok)

            if web_tests:
                wt_rc, wt_out, wt_err = _run(
                    [NODE_BIN, "scripts/run-web-tests.mjs", *web_tests],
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

            nb_rc, nb_out, nb_err = _run([NPM_BIN, "run", "build"], ws_dir, timeout=240)
            nb_ok = nb_rc == 0
            nb_text = (nb_out + "\n" + nb_err).strip()
            verify_sections.append(f"npm run build: {'PASS' if nb_ok else 'FAIL'}\n{nb_text[-2000:]}")
            checks_ok.append(nb_ok)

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

        det_ok = bool(checks_ok) and all(checks_ok)
        last_verify_summary = "\n\n".join(verify_sections) if verify_sections else "FAIL: No verification checks ran."
        log(f"Deterministic verification ({item_kind}): {'PASS' if det_ok else 'FAIL'}")

        sample_types = []
        for tid in (item["sample_types"] + list(coder_out.get("sample_types", []))):
            if tid and tid not in sample_types:
                sample_types.append(tid)

        samples_ok = True
        samples_md = "(No sample_types specified for this item.)"
        if sample_types:
            s_rc, s_out, s_err = _run(
                [PYTHON_BIN, "scripts/ci_pr_samples.py", "--types", ",".join(sample_types)],
                ws_dir,
                timeout=120,
            )
            samples_ok = s_rc == 0
            samples_md = s_out.strip() if s_rc == 0 else f"ERROR running ci_pr_samples.py:\n{s_out}\n{s_err}"
            log(f"Deterministic samples ({', '.join(sample_types)}): {'OK' if samples_ok else 'ERROR'}")
        last_samples_md = samples_md

        # -------------------------------------------------------------------
        # Brand-new, read-only Independent Reviewer
        # -------------------------------------------------------------------
        phase(f"Round {round_num}/{MAX_ROUNDS} — Independent Review")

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

== DETERMINISTIC GENERATED SAMPLES (D = 0, 5, 10, 15, 20, 25) ==
{samples_md}

== YOUR VERIFICATION CHECKLIST (all must pass for verdict="PASS") ==
1. Static correctness & scope: Check the diff for syntax/logic bugs, regressions, edge cases, acceptance criteria gaps, or scope creep / wholesale rewrites. If any deterministic test failed, verdict MUST be FAIL.
2. Structural checks on generated samples: No empty prompts, no missing answer keys, no same-D duplicates, clean KaTeX/LaTeX formatting.
3. Cold answerability: For representative generated samples across low/mid/high D, solve them fresh using ONLY skills taught at that grade/course. Confirm the answer key is mathematically right and the effort matches the stated D.
4. Quality judgment & textbook paired comparison: Grade the samples against every criterion in QUALITY_RUBRIC.md. Then inspect comparable OpenStax textbook problems in `scripts/output/example_mining/` (e.g. `prealgebra-2e/stage1/`, `elementary-algebra-2e/stage1/`, etc.) or `question_engine/frameworks/primitives/openstax_form_catalogs/` using your read-only tools and compare: are the generated questions at least as good as comparable textbook questions, and why?

Return your structured verdict JSON via `finish`. Be strict and specific: if anything fails or misses an acceptance criterion, set verdict="FAIL" and list exact actionable criticisms."""

        review = await agent(
            prompt=review_prompt,
            schema=REVIEW_SCHEMA,
            role=f"Independent Reviewer (Round {round_num})",
            type_name="research",
            model=REVIEWER_MODEL,
        )
        last_review = review
        log(f"Round {round_num} Reviewer verdict: {review['verdict']} | criticisms: {len(review.get('criticisms', []))}")

        final_result["rounds"].append(
            {
                "round": round_num,
                "commit_sha": coder_out["commit_sha"],
                "deterministic_ok": det_ok,
                "samples_ok": samples_ok,
                "verdict": review["verdict"],
                "criticisms": review.get("criticisms", []),
            }
        )

        if review["verdict"] == "PASS" and det_ok and samples_ok:
            passed = True
            break

    # -----------------------------------------------------------------------
    # Phase 3: Open Draft PR (or finish dry run / failed run)
    # -----------------------------------------------------------------------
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

        if DRY_RUN:
            phase("Dry run complete")
            log("Dry run PASSED — skipped git push and draft PR creation.")
            final_result["status"] = "dry_run_passed"
            final_result["pr_body_preview"] = pr_body[:4000]
        else:
            phase("Push branch & open Draft PR")
            push_rc, push_out, push_err = _run(["git", "push", "-u", "origin", branch_name], ws_dir, timeout=60)
            if push_rc != 0:
                raise RuntimeError(f"git push failed: {push_err}\n{push_out}")
            log(f"Pushed branch {branch_name} to origin.")

            if GH_BIN:
                pr_rc, pr_out, pr_err = _run(
                    [
                        GH_BIN,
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
                if pr_rc != 0:
                    raise RuntimeError(f"gh pr create failed: {pr_err}\n{pr_out}")
                pr_url = pr_out.strip().splitlines()[-1]
                log(f"Opened Draft PR: {pr_url}")
                final_result["status"] = "draft_pr_opened"
                final_result["pr_url"] = pr_url
            else:
                final_result["status"] = "branch_pushed_no_gh"
                final_result["compare_url"] = f"https://github.com/gkane1234/elementary_math/compare/main...{branch_name}?expand=1"
                final_result["pr_body_preview"] = pr_body[:4000]
                log(f"Pushed {branch_name}; open draft PR at {final_result['compare_url']}")
    elif final_result["status"] != "needs_wholesale_rewrite":
        phase("Failed after max rounds")
        log(f"Did NOT open a PR after {MAX_ROUNDS} rounds.")
        final_result["status"] = "failed_max_rounds"
        final_result["final_criticisms"] = (last_review or {}).get("criticisms", [])
finally:
    del coder

print(json.dumps(final_result, indent=2))
