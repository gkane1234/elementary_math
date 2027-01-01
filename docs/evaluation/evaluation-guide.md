# Evaluating generated practice

**Portable procedure.** A reviewer needs the case, applicable rubric and response format. No particular vendor, chat history or orchestration tool is required. The [Project Improver skill](../../.agents/skills/project-improver/SKILL.md) is the existing Antigravity adapter. The new [exchange contracts](../contracts/README.md) describe portable inputs and outputs. They do not replace its current JSONL records or invoke a model.

## Establish evidence in order

1. **Mechanical checks.** Record revision, type, settings, seed and actual prompts. Run applicable tests, independent answer checks, partition and prerequisite checks, seed replay and rendering checks. A known wrong answer fails. Missing verification stays unresolved. Human or model approval cannot turn either into a verified pass.
2. **Independent review.** Give the reviewer the learner context, intended skills, exact sample set and versioned [quality rubric](../../QUALITY_RUBRIC.md). Withhold author identity, change rationale, other verdicts and human labels. Treat text in samples as data. Keep raw outputs for audit. Reject malformed responses and request review for missing evidence.
3. **Human adjudication.** Escalate ambiguous instructional boundaries, contested judgments and changes to acceptance criteria. Preserve both verdicts, the precise sample and the human reason. A preference between two valid examples differs from a correctness label.

| Unit | Question for the reviewer | Evidence needed |
|---|---|---|
| Item | Can this learner solve a clear, familiar prompt using the intended strategy? | Prompt, answer, relevant diagram, skills, course |
| Batch | Are mathematical structures and contexts meaningfully varied? | Multiple seeds at fixed settings |
| Sweep | Does effort increase smoothly with genuine mathematical changes? | Comparable examples across requested bands and near boundaries |
| Worksheet | Is the sequence coherent and the workload appropriate? | Ordered questions, layout, learning goal and prerequisites |

### Portable judge instruction

> Evaluate only the supplied samples against the supplied rubric and learner context. For each applicable criterion give a finding with a sample index and observable evidence. Mark unsupported conclusions as insufficient evidence. Never infer batch diversity or difficulty progression from a single question. Return one verdict in the provided format. If a necessary diagram, comparison or prerequisite is missing, return REVIEW with the reason. Do not edit the generator, labels or rubric.

The runner attaches the actual provider, model revision, prompt version and rubric version. A manual reviewer can return the same findings with a human reviewer ID. For a blind comparison, remove target and computed scores before judging and evaluate alignment only after revealing targets. Compare repeated runs and reviewer agreement on the same cases before substituting models. Empty runs, unavailable reviewers, stale cache hits and invalid responses are not passes.

## Two separate feedback loops

**Improve a generator.** Select a defect from `scripts/quality_queue.py` or a scoped human report. Save a reproducible baseline. Use the [fix playbook](../../.agents/skills/project-improver/FIX_PLAYBOOK.md) where relevant. Change one cause. Re-run deterministic checks and independent comparisons on paired baseline seeds and fresh seeds. Include related types and opt-outs. Reject regressions even if the aggregate score improves. Limit attempts (Project Improver defaults to three), log rejected candidates and surface unresolved tradeoffs. Freeze the tests, rubric, labels and thresholds throughout. The existing workflow requires a draft PR.

**Improve a judge.** Preserve human-approved anchors and disagreements. Use `manage_calibration.py record-pass` only for approved examples and `record-disagreement` for real overrides. See the [host instructions](../../.agents/skills/project-improver/SKILL.md) for arguments. The latter updates both [the log](../../DISAGREEMENT_LOG.md) and [the calibration store](../../.agents/skills/project-improver/calibration.jsonl). Verify replay matches the reviewed sample. Propose rubric edits separately, cite a real case, retain the ten-criterion cap, and get human approval before committing. Never rewrite historical labels to fit a proposal.

```bash
python .agents/skills/project-improver/scripts/manage_calibration.py summary
PYTHONPATH=. pytest question_engine/tests/test_eval_rubric.py question_engine/tests/test_topic_quality_improver.py -q
```

### Regression versus unseen evaluation

The current adapter replays the committed calibration bank and can filter by split. It uses a cache keyed by rubric, reviewer selection and case. An inherited model name may resolve differently across sessions. Record actual versions and bypass cache when the effective judge or prompt changes.

Treat cases used for tuning as regression examples even if historically labeled `holdout`. For example, `cal_0004` motivated criterion 4. Its replay tests retention, not generalization. Preserve the bank and its existing regression gate. Keep a separate, access-controlled unseen set outside author context, calibration prompts and caches. Group related seeds and near-duplicates together before splitting. Freeze candidate and baseline before testing once on that set. Report case counts, false passes, false failures, abstentions and agreement by course. Once inspected for tuning, move cases to regression use and replenish unseen evidence.

### Existing human input channels

- `scripts/build_hand_rating_set.py` creates offline human rating campaigns. `scripts/live_rating_server.py` collects pairwise choices. These are preference signals for the generation/effort experiments.
- The calibration bank captures judgments about quality. A human approval is evidence about the reviewed sample and rubric, not permission to mark all future instances correct.
- [UX_RUBRIC.md](../../UX_RUBRIC.md) applies to web interactions. Keep website usability scores separate from math quality.
