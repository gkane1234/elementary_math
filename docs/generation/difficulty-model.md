# Generation and difficulty

**Use this for executable generators.** During discovery use the [blueprint guide](../curriculum/blueprint-guide.md). Review the blueprint before implementing new strategies.

## Trace one request

1. Inspect `python scripts/project_context.py --topic g6_comparing_ratios` and then a returned archetype. Check the UI topic's actual `type_id`.
2. [The API handler](../../question_engine/api/handler.py) resolves presets, settings and seeds. A registered placement, a callable generator and default routing are distinct. Check `use_archetype_engine`, topic availability and `default_live`. The [framework path](../../question_engine/ARCHITECTURE.md) still serves legacy types.
3. For v2, inspect [schema.py](../../question_engine/archetypes/schema.py) and [primitives.py](../../question_engine/archetypes/primitives.py). Generate a `QuestionInstance` with the supplied RNG, prompt, answer, actual solution graph, modifiers and knobs. Independently verify the mathematical result, partition and constraints. Test edge cases, no-answer or multiple-answer cases where applicable, and rendering.

## Three different measurements

**D** is the requested product difficulty on 0–25. In v2, `resolve_target_region` prefers a valid explicit region, then numeric D, then the tier. D below 8.5 requests easy, 8.5 to below 17 requests medium, and 17 to 25 requests hard. Position within the region also matters. A request of 12 is not a raw score of 12.

**S(q, l)** is the unbounded solution effort estimated for learner stage l. `StepTraceBuilder` records actual work, including recognition, strategy, operations and traps. The current defaults in `score_challenge_graph` are

```text
effective node weight = weight × max(0.15, 0.65 ^ max(0, learner_stage − intro_stage))
edge contribution     = 0.06 × rho × effective_weight_u × effective_weight_v
S                     = concept + computation + mixed coupling
```

Like-kind couplings go into their own subtotal. Mixed couplings go into the third. The implementation rounds each subtotal to four decimals before summing. Peak step load is a separate constraint. A weight of 2 introduced two stages earlier contributes 0.845 before couplings. Compare the same solution at two stages using `CrossTopicShiftPair`. Later learners can perform familiar operations with less effort.

**Perceived difficulty** is an independent human or model judgment. Record the learner context. For blind rankings withhold D, S and labels until after judging. Investigate mismatches before changing either the metric or generator. The [ML effort and inverse-search tools](../../question_engine/ml/) and pairwise human preference campaigns have separate scales and data.

## Review a graph change

A builder can serve multiple archetypes through different mathematical constraints. Keep construction reproducible at a fixed builder revision, seed and options. For a split or merge, retain the old IDs in the decision record and compare the union of supported forms and parameter ranges before and after. Review affected placements, edges, modifiers, evaluation cases and cutoffs.

- Replay the same prompts and answers at fixed learner stages. A label change alone should preserve raw effort. For a finer solution trace, identify the skills actually used and any coordination between them. Replace the old contribution once and check for double counting across steps and interactions.
- Explain score changes through actual work, familiarity discounts or coupling. Curriculum links alone carry no automatic cost. Test whether a method cue changes recognition effort with matched questions before assigning a numerical effect. The current scorer uses the supplied trace and stage.
- Compare worksheet frequencies separately at fixed targets. Changed eligibility or score bands may alter the mix. Check for accidental extra sampling weight when one strategy becomes two or a question belongs to overlapping groups.

## Placement and verification

A `TopicSpec` uses a learner stage, prompt branching factor and increasing cutoffs. Check skill exclusions (including future stages and explicit allowances), modifier restrictions, computation, concept and peak limits first. An `ArchetypeTopicRule` can further restrict or override the placement. For eligible instances the nominal bands are below c1, [c1,c2), [c2,c3), [c3,c4], and above c4. Only the middle three bands are requested. See `classify_instance` for tolerances and overrides.

```bash
python scripts/preview_archetypes.py --domain factoring --calibrate
python scripts/preview_archetypes.py --domain factoring --audit
PYTHONPATH=. pytest question_engine/tests packages/polynomial_core/tests -q
```

Replace factoring with the affected domain. [Calibration](../../question_engine/archetypes/calibration.py) proposes cutoffs from sampled observations. Inspect coverage, distinct prompts, modifiers and course shifts before adopting them. [The harness](../../question_engine/archetypes/harness.py) checks generated examples and placements. Also compare baseline and fresh seeds through the actual API with answer keys enabled. Confirm requested settings survive presets and opt-outs. Test the whole affected family.

Increase difficulty through real student work. If the requested band is infeasible, surface the shortfall. Never stamp invented metadata, inflate costs, or change a band label to hide a miss. Review [quality evidence](../evaluation/evaluation-guide.md) before enabling default generation.
