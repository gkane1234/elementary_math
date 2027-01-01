# Project map

Start with [PROJECT.md](../PROJECT.md) and [AGENTS.md](../AGENTS.md). Follow one row for the job at hand. Existing paths used by scripts remain stable. Code and tests describe running behavior. Design goals and example contracts do not imply deployment.

## Sources of truth

| Question | Read | Status and boundaries |
|---|---|---|
| What should I work on? | [Handoff](work/next.json), [decisions](decisions/README.md) | Active curriculum work and decisions. For product work see [ROADMAP](../ROADMAP.md), [BACKLOG](../BACKLOG.md) and historical [PROGRESS](../PROGRESS.md). |
| How does the application run? | [README](../README.md), [architecture](../ARCHITECTURE.md) | Active setup and web/API boundaries. [UX rubric](../UX_RUBRIC.md) is for the product. |
| What should we teach? | [Blueprint guide](curriculum/blueprint-guide.md), [textbook setup](../textbooks/README.md), [prerequisite evidence](../scripts/example_mining/prerequisites/) | Active authoring workflow. Legacy topic assignments and source caches need reconciliation. |
| How does a generator work? | [Generation and difficulty](generation/difficulty-model.md), [schema](../question_engine/archetypes/schema.py) | Active Challenge-Graph definitions. [Engine architecture](../question_engine/ARCHITECTURE.md) and [framework reference](../question_engine/FRAMEWORK.md) cover the older production path. |
| What supports that math? | [Polynomial core](../packages/polynomial_core/README.md), [diagrams](../question_engine/diagrams/README.md) | Component references. |
| How is quality judged? | [Evaluation guide](evaluation/evaluation-guide.md), [quality rubric](../QUALITY_RUBRIC.md) | Portable workflow and human-controlled criteria. [Disagreement log](../DISAGREEMENT_LOG.md) and [calibration bank](../.agents/skills/project-improver/calibration.jsonl) are historical evidence. |
| How do sessions exchange work? | [Contracts](contracts/README.md) | Versioned handoff, topic disposition, evaluation input and verdict. |
| Which host can automate it? | [Project Improver](../.agents/skills/project-improver/SKILL.md), [fix playbook](../.agents/skills/project-improver/FIX_PLAYBOOK.md), [Cursor rules](../.cursor/rules/) | Host integrations. The portable procedure does not require the host. |

## Generated views

| Read-only output | Regenerate from |
|---|---|
| [ARCHETYPE_CATALOG.md](../ARCHETYPE_CATALOG.md) | Registered packs and exemplars via `preview_archetypes.py --catalog` |
| [archetype_graph.json](../question_engine/archetypes/archetype_graph.json) | Registry and curriculum inputs via `--audit-blueprint --export-dag` |
| [source_exemplars.json](../question_engine/archetypes/source_exemplars.json) | Exact registered refs, local CNXML and curated standards via `--sync-sources` |
| [prerequisite-index.json](../lib/data/prerequisite-index.json) | UI curriculum, curated JSON and local source inputs via `export_prerequisite_browser.py` |

Use the [blueprint guide](curriculum/blueprint-guide.md) for complete commands. Do not hand-edit generated views or infer curriculum completeness from graph node counts. The catalog, roadmap, section graph and picker index use different populations. Ignored `scripts/output/` reports are local evidence only.

## Automation map

Paths below are relative to [scripts/](../scripts/) unless noted. Check CLI options and output paths before writing artifacts.

| Job | Entrypoints and scope |
|---|---|
| Orientation | `project_context.py` reads current state. `preview_archetypes.py` reports roadmap, strategy inventory, calibration and audits. |
| Source discovery | `mine_openstax_cnxml.py` is primary. `mirror_openstax.py` and `mine_openstax_section.py` support HTML. [example_mining/](../scripts/example_mining/) contains parsers, unit maps, progression and prerequisite loading. |
| Curriculum maintenance | `map_curriculum_types.py`, `verify_curriculum_types.py`, `rebuild_curriculum_openstax.py`, `build_progression.py`, `export_prerequisite_browser.py`. Review legacy mappings before rebuilding. |
| Mechanical QA | `quality_queue.py`, `consistency_sweep.py`, `framework_stats.py`, `topic_fit_*.py`, `verify_*.py`. A queue rank is a lead for investigation. |
| Sample review | `ci_pr_samples.py`, `build_*galler*.py`, `render_*.py`, `generate_*pdf.py`, `print_examples_pdf.cjs`. Check samples and renderings in context. |
| Experimental difficulty and preference models | `export_generation_dataset.py`, `train_forward_effort_model.py`, `optimize_inverse_difficulty.py`, `difficulty_knobs_server.py`, `build_hand_rating_set.py`, `live_rating_server.py`. Keep campaign data separate from judge labels. |
| Host-specific improvement | [Adapter scripts](../.agents/skills/project-improver/scripts/) contain `run_implementer.py` (backlog), `run_improver.py` (quality queue), `select_next_target.py`, `manage_calibration.py` and `eval_rubric_workflow.py`. `improver_dashboard.py` reads local run state. |
| Web and deployment | [npm scripts](../package.json), `run-web-tests.mjs`, `verify-subscription-store.ts`, Stripe setup/listen/price scripts, [CI](../.github/workflows/pr-verify.yml), [Vercel](../vercel.json). Billing scripts are outside curriculum work. |

## Checks

From the root with Python 3.12 and [project dependencies](../README.md#local-development), run only the checks relevant to the task. The docs checker uses the development-only dependency `jsonschema` and runs independently of the engine.

```bash
python -m pip install 'jsonschema>=4.18,<5'
python scripts/check_project_docs.py
python scripts/project_context.py
python scripts/preview_archetypes.py --audit-blueprint
PYTHONPATH=. pytest question_engine/tests/test_project_context.py question_engine/tests/test_eval_rubric.py -q
```

For a stronger handoff test, use a fresh session with only the task and this repository. Identify the next action, evidence and stop condition, then inspect a single domain, archetype and topic. Confirm sparse or missing information stays explicit. No external model calls, textbook downloads or billable services are needed for these checks.
