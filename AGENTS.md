# Agent instructions

Read [PROJECT.md](PROJECT.md) for the shared vocabulary, current direction and phase boundaries. Start at the repository root. Follow the user's task and load only the relevant guide. Paths and status are indexed in [docs/index.md](docs/index.md).

## Select the task

| Task | First read or command |
|---|---|
| Resume curriculum work | `python scripts/project_context.py` and the guide in the handoff |
| Discover or revise archetypes, topics or edges | [Blueprint guide](docs/curriculum/blueprint-guide.md) |
| Inspect a cluster | `python scripts/project_context.py --domain factoring`, then `--archetype poly_factor_monomial_gcf` or `--topic g6_comparing_ratios` |
| Implement, verify or calibrate generation | [Generation and difficulty](docs/generation/difficulty-model.md) |
| Judge samples, handle feedback or improve a generator | [Evaluation guide](docs/evaluation/evaluation-guide.md) |
| Work on the website | [Architecture](ARCHITECTURE.md), [UX rubric](UX_RUBRIC.md) and [setup](README.md#local-development) |
| Explicit Project Improver task | [Host-specific workflow](.agents/skills/project-improver/SKILL.md) and its applicable rubric |

## Invariants

- Generation, preview, worksheet, variety and formatting changes apply to **all topics** unless the user names a subset. An example alone does not narrow scope.
- For each new domain migration, follow the textbook-first workflow in the blueprint guide. Mine all relevant OpenStax CNXML sections, inspect actual items and objectives, record provenance, strategy boundaries, permitted overlaps, modifiers and deferrals, then reconcile the legacy inventory. Never derive the blueprint by translating old generators.
- For each discovery cluster, trace prior forms and builders to source evidence. Record reuse decisions and gaps. Distinguish practice targets, supporting skills and worksheet cues. Require disjointness within explicit partitions.
- Keep new blueprints spec-only pending review. Preserve live behavior, seeded reproducibility and existing user work. Do not invent difficulty costs, pad scores or relax tests to meet a target. Report real shortfalls.
- Keep rubric edits separate and obtain human approval before committing them. Do not change human labels to improve a score.

## Verify and hand off

Run the checks for the changed path and report what passed, failed or was not run. For domain changes follow the guide's source sync, blueprint audit, graph export and catalog steps. Calibrate and run the domain audit for executable generators. Verify the user-facing path for behavior changes.

- Python suite — `PYTHONPATH=. pytest question_engine/tests packages/polynomial_core/tests -q`
- Web — `npm run typecheck`, `npm test`, `npm run build`
- Project guides and contracts — [documentation checks](docs/index.md#checks)

When advancing the curriculum handoff, record the next bounded task, evidence, open decisions and stop condition in [next.json](docs/work/next.json). Do not store conversation transcripts or regenerate unrelated artifacts.

## Delivery

For ordinary requested changes commit and push to main. Open a PR only when explicitly requested or an exception below applies.

- Use a feature branch and **draft PR** for authentication, payments/Stripe, database or persistence migrations, privacy/security, CI workflows or any `human-led` backlog item.
- Project Improver uses its own `agent/<slug>` branch and draft PR review gate. Never auto-merge that workflow.
- For generation PRs list affected type IDs in the [sample marker](BACKLOG.md).
