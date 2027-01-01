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

For the portable review procedure see the [evaluation guide](../../../docs/evaluation/evaluation-guide.md). This file specifies Antigravity commands and existing record formats. The separate [curriculum handoff](../../../docs/work/next.json) does not select a maintenance ticket.

> **Project Improver delivery exception in [AGENTS.md](../../../AGENTS.md)**
> When running **Project Improver**, ALWAYS work on an `agent/<short-slug>` branch and open a **DRAFT pull request** as the human gate. NEVER commit code changes directly to `main`, NEVER open a non-draft PR, NEVER merge a PR, NEVER force-push, and NEVER delete files you did not create in the current task.

---

## Mode 1 — Track 1: Feature and Bug Backlog Implementer (`run_implementer.py`)

When the user asks to work a `BACKLOG.md` feature or known bug fix (e.g. *"Run implementer"*, *"Work the next backlog item"*):

1. Invoke `run_workflow` with:
   - `ScriptPath`: `<workspace_root>/.agents/skills/project-improver/scripts/run_implementer.py`
   - `Description`: `"Feature and Bug Backlog Implementer: implement, verify, and review top BACKLOG.md item"`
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

`run_implementer.py` reads optional HTML comments inside each `BACKLOG.md` item:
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
3. If the PR touched question generation (`<!-- sample-types: ... -->`), record approved `PASS` anchors into `.agents/skills/project-improver/calibration.jsonl` so future rubric edits cannot silently break good questions:
   ```bash
   PYTHONPATH=. python .agents/skills/project-improver/scripts/manage_calibration.py record-pass --type-id <type_id> --pr <pr_number>
   ```
4. Append a dated entry to `PROGRESS.md` noting the PR number, branch, what changed, and how it was verified (`pytest`, CI `pr-verify-report`, and sample review).
5. Commit and push to that `agent/<slug>` branch so the human can merge the PR on GitHub.

---

## Mode 3: Human disagrees with a quality verdict (The Learning Judge)

When the user overrides a quality verdict on a generated question (e.g. *"Disagree on PR #31: D=5 shouldn't use negative fractions"*):

1. **Log the disagreement into both `DISAGREEMENT_LOG.md` and `calibration.jsonl`:**
   ```bash
   PYTHONPATH=. python .agents/skills/project-improver/scripts/manage_calibration.py record-disagreement \
     --type-id <type_id> --difficulty <D> \
     --prompt-latex "<prompt>" --answer-latex "<answer>" \
     --agent-verdict <PASS|FAIL> --agent-reason "<agent_reason>" \
     --human-verdict <PASS|FAIL> --human-reason "<one_sentence_reason>"
   ```
2. **Propose a rubric edit in a scratch file first (do NOT overwrite `QUALITY_RUBRIC.md` yet):**
   - **Hard cap:** at most **10 criteria** in `QUALITY_RUBRIC.md` (verify deterministically with `python .agents/skills/project-improver/scripts/manage_calibration.py --rubric <proposed_rubric.md> validate-rubric`).
   - Every criterion added or updated after seeding must cite the real disagreement case (`YYYY-MM-DD` or `cal_XXXX`) in `DISAGREEMENT_LOG.md` / `calibration.jsonl` that motivated it.
   - Prefer **MERGE** into an existing criterion, **GENERALIZE** an existing criterion, or **REPLACE** a redundant one. Never append past 10.
3. **Executable regression-test of the proposed rubric:** Invoke `run_workflow` with `ScriptPath: "<workspace_root>/.agents/skills/project-improver/scripts/eval_rubric_workflow.py"` and `Args: {"candidate_rubric_path": "<proposed_rubric.md>", "baseline_rubric_path": "QUALITY_RUBRIC.md"}` to re-grade EVERY case in `calibration.jsonl` (both `FAIL` disagreements and `PASS` anchors, across `train` and `holdout`). Require zero regressions and 100% agreement on logged failures. Treat this bank as regression evidence, including any historical `holdout` cases used to refine criteria. Keep genuinely unseen evaluation cases separate and out of tuning.
4. **Distillation every 10 disagreements:** Whenever `manage_calibration.py summary` reports `distillation_due: true` (multiples of 10 disagreement cases), rewrite the proposed `QUALITY_RUBRIC.md` into its most compact equivalent form and verify 100% agreement via `eval_rubric_workflow.py`.
5. **Human gate:** Present the proposed `QUALITY_RUBRIC.md` diff and the `eval_rubric_workflow.py` scorecard (train/holdout accuracy, PASS anchor preservation, FAIL recall) to the user and commit ONLY after they approve.

---

## Mode 4 — Track 2: Topic Quality Improver (`run_improver.py`)

When the user asks to automatically find and fix the highest-leverage topic generation defect cold (e.g. *"Run topic quality improver"*, *"Run improver"*, *"Improve the highest-leverage calc generator"*):

1. Invoke `run_workflow` with:
   - `ScriptPath`: `<workspace_root>/.agents/skills/project-improver/scripts/run_improver.py`
   - `Description`: `"Topic Quality Improver: select highest-leverage generator, fix, verify defect delta, and open draft PR"`
   - `Args` (all optional):
     - `dry_run` (`bool`, default `false`): run locally without pushing or opening a draft PR.
     - `refresh_queue` (`bool`, default `true`): re-run `scripts/quality_queue.py` before selecting.
     - `course` (`str`, default `""`): optional course filter (`g6`, `pa`, `a1`, `a2`, `geo`, `pc`, `calc`).
     - `defect` (`str`, default `""`): optional defect filter (`stuck_pool`, `chapter_collision`, `low_variety`, `flat_effort`, `topic_fit_fail`, `nondeterministic_seed`).
     - `max_effort_tier` (`float`, default `2.0`): skip `4.0` missing-diagram / new-core items automatically.
     - `rank_index` (`int`, default `0`): 0-based index among eligible ranked generators.
     - `skip_generators` (`list[str]`, default `[]`): explicit generator keys to skip.
     - `retry_failed` (`bool`, default `false`): allow retrying generators whose most recent run failed `max_rounds` or needed a wholesale rewrite.
     - `max_rounds` (`int`, default `3`), `allow_when_pr_open` (`bool`, default `false`), `coder_model` / `reviewer_model` (`"inherit"` | `"flash"` | `"pro"`).
2. `run_improver.py` automatically skips generators above `max_effort_tier`, open `agent/improve-*` PRs, and recently failed/rewrite generators, runs `pytest` + `ci_pr_samples.py --strict` + a before-vs-after `quality_queue.py` defect-score check in parallel, runs the Independent Reviewer against `QUALITY_RUBRIC.md`, streams live telemetry to `scripts/output/improver_state.json` (visible in `scripts/improver_dashboard.py`), and opens a **Draft PR** on `agent/improve-<slug>`.
3. Preview the next target without running agents via:
   ```bash
   PYTHONPATH=. python .agents/skills/project-improver/scripts/select_next_target.py
   ```

---

## Project Objective & Boundaries

- **Objective:** Generate practice questions that are challenging and interesting — appropriately difficult for their stated `D` value (`0–25`), familiar in textbook form, and free of untaught prerequisites.
- **No wholesale rewrites:** Changes to generation must be small, localized, and one at a time. If an item requires a wholesale rewrite, stop, explain why, and ask to open a GitHub issue instead.
- **Reference bank:** Locally mined OpenStax Stage-1 inventories live under `scripts/output/example_mining/<book>/stage1/` (gitignored; use for local paired textbook comparisons). Committed form catalogs live under `question_engine/frameworks/primitives/openstax_form_catalogs/`.
