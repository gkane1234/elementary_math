---
name: project-improver
description: >-
  Run the iterative Project Improver maintenance loop for elementary_math:
  pick the highest-value unchecked item from BACKLOG.md, implement a small
  localized fix in an isolated branch with a fresh independent Reviewer/Quality
  Judge (up to 3 rounds), verify with pytest and scripts/ci_pr_samples.py, open
  a draft PR on GitHub, and handle human PR approvals or Learning Judge
  disagreements against QUALITY_RUBRIC.md and DISAGREEMENT_LOG.md.
---

# Project Improver (Local Antigravity Workflow)

Autonomous, human-gated iterative improver for `gkane1234/elementary_math` using Antigravity's native `run_workflow` orchestration (zero external LLM API keys required).

> **CRITICAL BOUNDARY — overrides `AGENTS.md`:**
> `AGENTS.md` instructs interactive local edits to commit directly to `main`.
> When running **Project Improver**, ALWAYS work on an `agent/<short-slug>` branch and open a **DRAFT pull request** as the human gate. NEVER commit code changes directly to `main`, NEVER open a non-draft PR, NEVER merge a PR, NEVER force-push, and NEVER delete files you did not create in the current task.

---

## Mode 1: Run a backlog iteration (default)

When the user asks to run Project Improver (e.g. *"Run project-improver"*, *"Work the next backlog item"*):

1. Invoke `run_workflow` with:
   - `ScriptPath`: `<workspace_root>/.agents/skills/project-improver/scripts/run_improver.py`
   - `Description`: `"Project Improver: implement, verify, and review top BACKLOG.md item"`
   - `Args` (all optional):
     - `dry_run` (`bool`, default `false`): if `true`, runs the full Coder → Verify → Independent Reviewer loop locally without pushing or opening a draft PR.
     - `max_rounds` (`int`, default `3`): maximum self-review/fix rounds.
     - `item_index` (`int`, default `0`): 0-based index among unchecked `- [ ]` items in `BACKLOG.md`.
     - `allow_when_pr_open` (`bool`, default `false`): override the duplicate-PR guard only if the user explicitly asks to run a second item while an `agent/*` PR is open.
     - `coder_model` (`str`, default `"inherit"`): `"inherit"`, `"flash"`, or `"pro"`.
     - `reviewer_model` (`str`, default `"inherit"`): `"inherit"`, `"flash"`, or `"pro"`.
2. Wait for the workflow to finish (do not poll).
3. Report back to the user concisely:
   - Which backlog item was worked, its kind (`generation` / `web` / `docs`), and the branch / draft PR URL (or dry-run status).
   - Deterministic verification results (`pytest` and `ci_pr_samples.py` for generation; `tsc`, `npm test`, and `npm run build` for web; link checks for docs).
   - Summary of the Independent Reviewer's checks against `QUALITY_RUBRIC.md` (generation) or `UX_RUBRIC.md` (web), plus a reminder when `<!-- human-led -->` is present.
   - If the item failed after `max_rounds` (no PR opened) or was flagged as needing a wholesale rewrite, present the criticisms and ask before modifying `BACKLOG.md` or opening an issue.

---

## Backlog item markers (`kind` and `human-led`)

`run_improver.py` reads optional HTML comments inside each `BACKLOG.md` item:
- `<!-- kind: generation | web | docs -->` (if omitted, inferred as `generation` when `<!-- sample-types: ... -->` is present, or `web` when `.ts`/`.tsx`/`app/`/`components/`/`lib/` paths appear).
  - `generation`: Coder writes `question_engine/tests/` tests; verified with `pytest`, `ci_pr_samples.py`, and `QUALITY_RUBRIC.md`.
  - `web`: Coder writes `lib/*.test.ts` or `app/**/*.test.ts` tests; verified with `npx tsc --noEmit`, `node scripts/run-web-tests.mjs`, `npm run build`, and `UX_RUBRIC.md`.
  - `docs`: Verified by checking changed Markdown files and local relative links; external citations require human verification.
- `<!-- human-led -->`: Marks login, payment, persistence, and privacy items so the draft PR displays a warning calling for line-by-line human review before merge.

---

## Mode 2: Human approves a draft PR

When the user approves an open `agent/*` draft PR (e.g. *"Approve PR #31"*):

1. Check out the PR's `agent/<slug>` branch (do not merge it yourself unless explicitly asked).
2. In `BACKLOG.md`, mark that item `- [x]`.
3. Append a dated entry to `PROGRESS.md` noting the PR number, branch, what changed, and how it was verified (`pytest`, CI `pr-verify-report`, and sample review).
4. Commit and push to that `agent/<slug>` branch so the human can merge the PR on GitHub.

---

## Mode 3: Human disagrees with a quality verdict (The Learning Judge)

When the user overrides a quality verdict on a generated question (e.g. *"Disagree on PR #31: D=5 shouldn't use negative fractions"*):

1. **Log the disagreement:** Append an entry to `DISAGREEMENT_LOG.md` with date, `type_id`, `D`, the exact question/answer, the agent's verdict, the human's verdict, and the human's one-sentence reason.
2. **Propose a rubric edit (do NOT commit yet):**
   - **Hard cap:** at most **10 criteria** in `QUALITY_RUBRIC.md`.
   - Every criterion added or updated after seeding must cite the real disagreement case (date + question) in `DISAGREEMENT_LOG.md` that motivated it.
   - Prefer **MERGE** into an existing criterion, **GENERALIZE** an existing criterion, or **REPLACE** a redundant one. Never append past 10.
3. **Regression-test the proposed rubric:** Re-grade EVERY logged case in `DISAGREEMENT_LOG.md` against the proposed rubric. It must still FAIL every failing case and PASS every passing case; if not, narrow the edit until it passes 100%.
4. **Distillation every 10 disagreements:** Whenever `DISAGREEMENT_LOG.md` reaches a multiple of 10 cases, rewrite `QUALITY_RUBRIC.md` from scratch into its most compact equivalent form and verify 100% agreement across all logged cases.
5. **Human gate:** Present the proposed `QUALITY_RUBRIC.md` diff and regression-test results to the user and commit ONLY after they approve.

---

## Project Objective & Boundaries

- **Objective:** Generate practice questions that are challenging and interesting — appropriately difficult for their stated `D` value (`0–25`), familiar in textbook form, and free of untaught prerequisites.
- **No wholesale rewrites:** Changes to generation must be small, localized, and one at a time. If an item requires a wholesale rewrite, stop, explain why, and ask to open a GitHub issue instead.
- **Reference bank:** Locally mined OpenStax Stage-1 inventories live under `scripts/output/example_mining/<book>/stage1/` (gitignored; use for local paired textbook comparisons). Committed form catalogs live under `question_engine/frameworks/primitives/openstax_form_catalogs/`.
