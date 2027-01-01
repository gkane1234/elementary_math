# Version 1 exchange formats

These small [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) contracts are independent of model and host. Use UTF-8. A file holds one record, or a JSONL stream holds one record per line. Version breaking changes explicitly. Existing Project Improver records retain their own format.

| Record | Producer and consumer | Example |
|---|---|---|
| [Handoff](handoff.schema.json) | Contributor → next contributor via `scripts/project_context.py` | [Current task](../work/next.json) |
| [Topic decision](topic.schema.json) | Curriculum author → cross-domain reviewer | [Illustrative split](examples/topic.json) |
| [Evaluation case](case.schema.json) | Sampler → independent judge | [Synthetic case](examples/case.json) |
| [Verdict](verdict.schema.json) | Judge and runner → evaluator | [Synthetic response](examples/verdict.json) |

**Handoff.** Keep one current task in `docs/work/next.json`. Give the smallest resumable action, repository-relative guide and evidence paths, unresolved questions and a checkable stop condition. A blocked handoff names its missing input. Update it in the same change as the work it describes. Registry counts, live status and spec status are derived by the context command. A handoff is neither an approval nor a second backlog.

**Topic decisions.** During discovery use one record per original type ID. A merge lists its destination on each source record. A split lists all destinations. An addition has a null source and one new ID. A retirement has no destination. A review is unresolved. Evidence must identify actual sources or catalog records. Before a migration check the set of source IDs against the starting inventory and validate destinations, redirects and historical consumers. Examples here are fictional and never enter the catalog.

**Evaluation.** Keep the original case with full settings and revision so the runner can reproduce the sample set. Supply only the learner context, sample content and required task information to the judge. Hide targets and settings that reveal them in blind tasks. Join by case ID and rubric version. Sample indices are one-based. The runner records actual reviewer, prompt and rubric revisions. A verdict covers the review task only. Deterministic gates and human approval remain separate. Do not include credentials, student identifiers or hidden human labels in case payloads.

Use the [documentation checks](../index.md#checks) after editing. The checker verifies file links, the current handoff, example records and key negative cases. Cross-domain coverage and actual mathematical quality require separate audits.
