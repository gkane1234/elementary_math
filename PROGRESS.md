# Progress Log

Dated record of completed Project Improver backlog items, what changed, and how each change was verified.

<!-- Format:
## YYYY-MM-DD — <Backlog item title>
- **PR:** #<number> (`agent/<slug>`)
- **What changed:** ...
- **Verification:** ...
-->

## 2026-12-02 — Website verification loop & security hardening (`R-S1`–`R-S4`)
- **Commit:** direct to `main` (per `AGENTS.md`, human-requested pre-Improver setup & security pass)
- **What changed:**
  - Added unified web test runner (`scripts/run-web-tests.mjs` + `npm test`), `UX_RUBRIC.md`, and `npm test` / `npm run build` gates in `.github/workflows/pr-verify.yml` (skipping missing `sample-types` noise on non-generation PRs).
  - Upgraded `.agents/skills/project-improver/scripts/run_improver.py` and `SKILL.md` to support `<!-- kind: generation | web | docs -->` and `<!-- human-led -->`, and tagged `BACKLOG.md` items.
  - **`[R-S1]`** Added `lib/auth-config.ts` and updated `auth.ts`, `.env.example`, and `README.md` so production/preview runtimes fail closed when `AUTH_SECRET` is missing while local dev and local/CI builds remain smooth.
  - **`[R-S2]`** Added `lib/debug-gate.ts` and gated `app/api/debug/difficulty-knobs/route.ts` (`404` outside dev, plus prototype-pollution key guard) and `app/layout.tsx` debug FAB.
  - **`[R-S3]`** Added event ID deduplication and `event.created` ordering in `lib/subscription-store.ts` and `lib/stripe-webhook.ts`, and wired `app/api/stripe/webhook/route.ts` (including `invoice.payment_failed` / `invoice.payment_succeeded` and a 1 MB payload cap).
  - **`[R-S4]`** Added bounded JSON reading and schema/length validation in `lib/worksheet-validation.ts` for `app/api/worksheets/route.ts` and `app/api/stripe/checkout/route.ts`.
- **Verification:** `npm test` (24 suites, 72 tests passed), `npx tsc --noEmit` (0 errors), `npm run build` (35 static pages built cleanly without `AUTH_SECRET`), `npx tsx scripts/verify-subscription-store.ts`, `run_improver.py` AST + backlog parser smoke check.

## 2026-12-02 — Fix `g6_distributive_property_numeric` number lane and `allow_negative=False` preset
- **PR:** #35 (`agent/fix-g6-distributive-property-numeric-num`)
- **What changed:** Updated `distributive_property` in `question_engine/generators/primitive_g6.py` to forward `allow_negative=False` to `PRIM_NUMBERS["allow_negatives"]` and lock `g6_distributive_property_numeric` to the positive whole-number lane (`integers_only=True`, `allow_fractions=False`, `allow_decimals=False`, `number_profile="friendly_wholes"`). Added regression test `test_g6_distributive_property_numeric_allow_negative_false` in `question_engine/tests/test_quality_sweep_fixes.py`.
- **Verification:** Local `pytest` (`question_engine/tests/test_quality_sweep_fixes.py`: 15 passed), CI `pr-verify-report` (`pytest`: 1,402 passed, `npx tsc --noEmit`, `npm test`, `npm run build`, and `ci_pr_samples.py` all PASS), Independent Reviewer cold-answerability + OpenStax Prealgebra 2e §7.3 comparison (PASS across all 3 rubric criteria), and human approval of PR #35.
