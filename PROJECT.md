# Gmath · project brief

Gmath helps a teacher turn what a class has learned into varied, printable practice at an appropriate difficulty. A student should be able to solve each question using the intended strategy and previously taught skills. A reviewer should be able to explain *why* the question fits.

**Start here after a context reset.** Read [AGENTS.md](AGENTS.md) for task routing and delivery rules. For an open-ended continuation, run `python scripts/project_context.py` from the root with [Python dependencies installed](README.md#local-development). Read the returned handoff and its guide. Narrow to one domain, type or archetype before opening large files. An explicit user task takes priority over the suggested next task.

## Current direction

Discover question strategies from curriculum evidence, then calibrate generators, then improve them with independent evaluation. The existing worksheet app keeps working throughout discovery. The 615 catalog IDs at the start of this effort are an inventory to account for. They do **not** set the target size or define the correct partitions. Reassess existing archetypes too. Every legacy ID needs a reasoned disposition, every in-scope objective needs coverage or an explicit deferral, and every proposed strategy needs evidence.

## Shared vocabulary

| Term | Meaning | Example |
|---|---|---|
| Domain | Course-independent group of related strategies | Linear equations and inequalities |
| Skill | Reusable knowledge or operation | Applying the additive inverse |
| Archetype | One teachable solving strategy, with an explicit boundary | Undo an additive step, then a multiplicative step |
| Modifier | Independent change that preserves the strategy and may add skills | Decimal coefficients |
| Topic | Instructional goal with a rule for selecting eligible practice from class progress and teacher choices | Cumulative review of derivatives taught so far |
| Placement | Association between a strategy and a topic | Two-step equations in Pre-Algebra and Algebra 1 |
| Generator | Code producing instances from settings and randomness | An archetype's `generator_fn` |
| Instance | One concrete prompt, answer and supporting metadata | Solve 3x + 7 = 22 |
| Judge | Evaluator applying a versioned criterion to evidence | Independent reviewer of a difficulty sweep |

A UI topic ID, catalog `type_id`, shared generator key and `archetype_id` have different meanings. A topic can contain multiple archetypes and a single archetype can serve multiple topics. The **curriculum DAG** describes dependencies between strategies. A **ChallengeGraph** describes work inside one solution. Requested difficulty D, computed score S and perceived difficulty are three separate observations.

The [topic selection design](docs/curriculum/blueprint-guide.md#select-practice-for-a-class) treats placements as candidates. A teacher can specify what to practice, which supporting skills are available and how much of the method the header reveals. Future class progress tracking can supply defaults. The current registry records placements and topic constraints.

## Development sequence

| Phase | Exit evidence |
|---|---|
| 0 · Organization | A new contributor can find the next task, relevant evidence, checks and review boundaries from this checkout. |
| 1 · Discovery | A scoped source inventory, objective mapping, mathematical partitions and legacy topic decisions, including gaps. |
| 2 · Knowledge graph | Reviewed blueprint, immediate edges, course placements, exclusions, synchronized exports and audited cross-domain consistency. |
| 3 · Generators | Reproducible instances, independent verification, boundary tests and coverage of each approved strategy. |
| 4 · Difficulty | Empirical topic cutoffs, cross-course comparisons and reviewed difficulty sweeps before default activation. |
| 5 · Evaluation | Comparable model-independent cases and verdicts, evaluated against human labels on unseen examples. |
| 6 · Improvement | Bounded candidate changes beat a baseline on independent evidence, with regressions blocked and human review preserved. |

Phases 1 and 2 proceed together by [blueprint wave](docs/curriculum/blueprint-guide.md). Pause for human review of the complete blueprint before implementing new generators. Earlier plans call generation “Phase 2”. Use the activity name when referring to those plans.

## Where state lives

- [Next curriculum task](docs/work/next.json) records only the current handoff. Update it when the task advances. Derive implementation facts from the registry and code. A `live` archetype has a callable generator. This alone says nothing about default routing, calibration or human approval.
- [Project map](docs/index.md) distinguishes active guides, generated files, historical evidence and host integrations. [Decisions](docs/decisions/README.md) explain the enduring choices.
- [Product roadmap](ROADMAP.md) and [maintenance backlog](BACKLOG.md) serve separate work. Product tickets do not select the next discovery task.
- Deterministic checks establish mechanical constraints. Independent reviewers assess instructional quality. Humans settle contested judgments and control rubric changes. Keep generator improvement and judge improvement separate.
