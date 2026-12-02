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
            items.append(
                {
                    "title": clean_title,
                    "body": body,
                    "sample_types": sample_types,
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
rubric_text = rubric_path.read_text(encoding="utf-8")
branch_name = f"agent/{_slugify(item['title'])}"

log(f"Selected item #{ITEM_INDEX}: {item['title']}")
log(f"Target branch: {branch_name}")
log(f"Initial sample_types: {item['sample_types']}")


# ---------------------------------------------------------------------------
# Phase 2: Spawn persistent Coder in an isolated shared workspace
# ---------------------------------------------------------------------------

CODER_SYSTEM = f"""You are the Coder for Project Improver on elementary_math.

STRICT BOUNDARIES (OVERRIDE AGENTS.md):
- NEVER commit directly to main. Work ONLY on branch `{branch_name}` branched from `origin/main`.
- NEVER wholesale-rewrite how questions are generated. Changes must be small, localized, and scoped to the single backlog item. If the item requires a wholesale rewrite, make NO code changes and set requires_wholesale_rewrite=true.
- NEVER push to origin and NEVER open a pull request — the orchestrator handles review, pushing, and draft PR creation.
- NEVER delete files you did not create in this task.
- Always run Python tests using `{PYTHON_BIN}` (with `PYTHONPATH=.`).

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
3. Make the smallest clean fix that satisfies every acceptance criterion, and add a targeted regression test under `question_engine/tests/`.
4. Run `PYTHONPATH=. {PYTHON_BIN} -m pytest <your_test_file> <any_existing_related_test_files> -q --tb=short` and ensure all tests pass.
5. If this item touches question generation, also run `PYTHONPATH=. {PYTHON_BIN} scripts/ci_pr_samples.py --types <comma_separated_type_ids>` to sanity-check the generated output yourself.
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
last_pytest_summary = ""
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
{last_pytest_summary}

Independent Reviewer criticisms:
{crit_bullets or '- See verification notes above.'}

Re-run targeted pytest with `{PYTHON_BIN}`, commit your fixes on `{branch_name}` (working tree clean, do NOT push), and return the updated JSON."""

        coder_out = await coder(turn_prompt, schema=CODER_SCHEMA)
        last_coder_out = coder_out
        log(f"Coder commit: {coder_out['commit_sha'][:10]} | files: {coder_out['changed_files']}")

        if coder_out.get("requires_wholesale_rewrite"):
            log(f"Flagged wholesale rewrite: {coder_out.get('rewrite_reason')}")
            final_result["status"] = "needs_wholesale_rewrite"
            final_result["rewrite_reason"] = coder_out.get("rewrite_reason", "")
            break

        ws_dir = Path(coder_out["workspace_dir"])
        if not ws_dir.exists():
            raise RuntimeError(f"Coder workspace_dir does not exist: {ws_dir}")

        # -------------------------------------------------------------------
        # Deterministic verification (executed directly by orchestrator)
        # -------------------------------------------------------------------
        phase(f"Round {round_num}/{MAX_ROUNDS} — Deterministic Verify")

        _, diff_stat, _ = _run(["git", "diff", "--stat", "origin/main...HEAD"], ws_dir)
        _, full_diff, _ = _run(["git", "diff", "origin/main...HEAD"], ws_dir)
        last_diff_stat = diff_stat.strip()
        diff_for_review = full_diff if len(full_diff) <= 24000 else (full_diff[:24000] + "\n\n... [diff truncated at 24k chars] ...")

        test_paths = [t for t in coder_out.get("targeted_test_paths", []) if (ws_dir / t).exists()]
        if test_paths:
            pt_rc, pt_out, pt_err = _run(
                [PYTHON_BIN, "-m", "pytest", *test_paths, "-q", "--tb=short"],
                ws_dir,
                timeout=180,
            )
            pytest_ok = pt_rc == 0
            pytest_text = (pt_out + "\n" + pt_err).strip()
            last_pytest_summary = f"pytest ({', '.join(test_paths)}): {'PASS' if pytest_ok else 'FAIL'}\n{pytest_text[-4000:]}"
        else:
            pytest_ok = False
            last_pytest_summary = "FAIL: No valid targeted_test_paths returned by Coder."
        log(f"Deterministic pytest: {'PASS' if pytest_ok else 'FAIL'}")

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
        # Brand-new, read-only Independent Reviewer + Quality Judge
        # -------------------------------------------------------------------
        phase(f"Round {round_num}/{MAX_ROUNDS} — Independent Review & Quality Judge")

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

== DETERMINISTIC PYTEST OUTPUT ==
```text
{last_pytest_summary}
```

== DETERMINISTIC GENERATED SAMPLES (D = 0, 5, 10, 15, 20, 25) ==
{samples_md}

== YOUR VERIFICATION CHECKLIST (all must pass for verdict="PASS") ==
1. Static correctness & scope: Check the diff for syntax/logic bugs, regressions, edge cases, acceptance criteria gaps, or scope creep / wholesale rewrites. If deterministic pytest failed, verdict MUST be FAIL.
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
                "pytest_ok": pytest_ok,
                "samples_ok": samples_ok,
                "verdict": review["verdict"],
                "criticisms": review.get("criticisms", []),
            }
        )

        if review["verdict"] == "PASS" and pytest_ok and samples_ok:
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

        pr_body_parts = [
            sample_marker,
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
            "### Local Deterministic Tests",
            "```text",
            last_pytest_summary,
            "```",
            "",
            "### Independent Review",
            f"- **Static correctness:** {last_review['static_correctness']}",
            f"- **Structural checks:** {last_review['structural_checks']}",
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
