# Linear equations · first discovery review

Scope covers solving one-variable linear equalities with numeric coefficients. The starting inventory is the [Algebra 1 form catalog](../../question_engine/frameworks/primitives/openstax_form_catalogs/algebra1_linear_equations.json) at 7e2b547. It lists four relevant forms but supplies item IDs only for the first. Source references and proposed boundaries below are review evidence for a future blueprint.

**Recommendation.** Reuse three strategies and broaden the description of collection on both sides. Keep all six topic IDs. Review the [strategy decisions](#strategy-decisions) before relying on the current builder for targeted practice. Its additive setting produced division in 67 of 300 test draws.

## Existing construction and reproducible check

All four forms point to the shared [SolveLinear builder](../../question_engine/frameworks/primitives/equation_skeleton.py). Its form mapping sets the operation or structural options. The leaf can override the step count. This probe calls the builder with matching leaves through the [existing test helper](../../question_engine/tests/test_equation_skeleton.py). It checks construction directly. API presets and student difficulty require separate checks.

```python
from collections import Counter
from question_engine.tests.test_equation_skeleton import _ctx, sample_solve_linear

for form, steps in [
    ("one_step_add_sub", "one"), ("one_step_mul_div", "one"),
    ("two_step", "two"), ("vars_both_sides", "multi"),
]:
    draws = [
        sample_solve_linear(_ctx(d, seed, force=steps), form_id=form)
        for d in (0, 10, 20) for seed in range(1, 101)
    ]
    print(form, Counter(q.transforms for q in draws))
    print(draws[101].latex, draws[101].solution)
    print(sum(all("x" in side for side in q.latex.split("=")) for q in draws))
```

| Requested form | Observed in 300 draws each | Coverage decision |
|---|---|---|
| `one_step_add_sub` | 94 add, 139 subtract, **67 divide** | Partial. D=10, seed 2 yields x/2 = 5/2 with solution 5. The format tier permits division and `_one_step` appends it to the operation list. Require an explicit operation restriction before targeted use. |
| `one_step_mul_div` | 152 multiply, 148 divide | Candidate for both variants. Check reciprocal coefficients, signs and unit boundaries. |
| `two_step` | 300 add/multiply traces | Candidate. Verify simplification and coverage of division forms before approval. |
| `vars_both_sides` | Variable on both sides in 300, with combining terms in 200 | Candidate for collection. Check whether the class has learned combining like terms. Test equal-coefficient cases separately. |

These counts describe a fixed grid of construction traces. They establish neither full range nor a calibrated frequency. Preserve the counterexample for generator work.

## Legacy topic decisions

Keep `one_step_equations` as a selectable mix of additive and multiplicative targets. Keep `two_step_equations` for sequential isolation. Keep `multi_step_equations` as a broader collection, including both-sides and preprocessing variants. Preserve the Pre-Algebra, Algebra 2 and Geometry placements below, which reuse the multi-step generator. Review their eligible supporting skills separately before changing defaults.

- [Pre-Algebra](../../question_engine/catalogs/pre_algebra.py) — `pa_equations_multi_step_equations`
- [Algebra 1](../../question_engine/catalogs/algebra_1.py) — the three base IDs above
- [Algebra 2](../../question_engine/catalogs/algebra_2.py) — `a2_equations_and_inequalities_multi_step_equations`
- [Geometry](../../question_engine/catalogs/geometry.py) — `geo_review_multi_step_equations`

[Six proposed topic dispositions](linear-equations.topics.jsonl) use the existing decision schema. Keep the broader pools for review and give the instructor separate target and support controls in the blueprint.

## Strategy decisions

For the direct forms below, orient the sole variable side to the left, allow signed constants, and compare affine coefficients over the reals. Retain the displayed structure separately. Combining terms, expanding and clearing denominators can create extra work even if the reduced equation looks simple. Each row names a prior form in the shared builder. Source keys resolve in the section table below.

| Prior form | Evidence and boundary | Decision and outstanding check |
|---|---|---|
| `one_step_add_sub` | E21 `fs-id1168345195281` gives y + 37 = −13. P81 `fs-id1856064` uses subtraction. Require x + b = d with b ≠ 0. Exclude x = d. | Reuse the additive inverse strategy. Replace the catalog’s other supporting reference `fs-id1168345419326` in the proposed mapping. It asks for verification by substitution. Resolve the division leakage above. |
| `one_step_mul_div` | E22 `fs-id1168344337607` gives 5x = −27. P82 `fs-id1516712` gives a/(−7) = −42. Require ax = d with a outside {0,1}. Exclude 5x + 2 = d. | Reuse inverse scaling. Keep multiplication by a reciprocal and division as forms of the same operation. Check negation alone against E22 `fs-id1168342982417` before treating it as a separate strategy. |
| `two_step` | E23 `fs-id1168344197880`, P83 `fs-id1166482443070` and C22 `Example_02_02_01` require ax + b = d with a outside {0,1} and b ≠ 0. | Reuse sequential isolation. In 2x + 7 = 19 remove 7 then divide by 2. Setting b to zero gives the previous family. Prefer E23 over the earlier section-level E22 hint for direct examples. Check reach of fractional solutions. |
| `vars_both_sides` | E23 `fs-id1168344198560` has 9x = 8x − 6. E23 `fs-id1168344193073` has 8n − 4 = −2n + 6. P83 `fs-id1064518` also needs collection. Require ax + b = cx + d, ac ≠ 0 and a ≠ c. | Revise the description to allow zero constants. Collect the variable first. A unit difference can finish the task immediately, while the second example needs further isolation. Track the residual steps per instance. Review equal coefficients under classification. |

**Discovered boundaries.** Track verification (E21 above) and classification (E24 `fs-id1166503504702`, I21 `fs-id1167836666645`) as separate candidate tasks for follow-up. A verification prompt supplies a value. Classification asks for the solution-set type, including the conditional case. When a = c, b = d gives an identity and b ≠ d a contradiction. These outcomes alone do not establish two additional strategies. Check existing topics before adding IDs.

**Prerequisite proposal.** Treat additive and multiplicative isolation as peer targets with separate arithmetic prerequisites. Require both for the full two-step family. For both-sides collection, require equality-preserving subtraction of variable terms and combining like terms. Require the corresponding isolation skills only when the residual equation uses them. The curated [Elementary Algebra](../../scripts/example_mining/prerequisites/elementary-algebra-2e.json) and [Prealgebra](../../scripts/example_mining/prerequisites/prealgebra-2e.json) maps sequence additive before multiplicative lessons. That sequence supports a teaching order. The direct 5x = −27 example needs no additive isolation. Review this distinction before registering edges.

For a class that has learned integer isolation, exclude variants requiring untaught fraction arithmetic. After that lesson, permit fractions as support even with fraction practice deselected. A direction to clear denominators adds a method requirement. “Solve” leaves the method open. Compare E25 `fs-id1168341916916` with E21 `fs-id1168345560598` before assigning that requirement to every fraction. Likewise P83 `fs-id1166492477734` allows division first in 3(x + 2) = 18. Parentheses alone cannot establish that distribution is required.

## Source scope and objective ledger

OpenStax second editions. Links pin the modules used for this review. Item IDs above are searchable in the linked XML. The four books share editorial material, including an identical example in E24 `fs-id1166503534365` and I21 `fs-id1167836518499`. Count that as recurrence across courses. Independent curriculum corroboration remains open.

The miner extracted 1,277 items including 132 worked examples across 11 sections. Decisions use the worked examples and learning objectives. The [objective ledger](linear-equations.objectives.jsonl) records 36 decisions. Each row lists the prior forms relevant to the objective as a whole. Its references include supporting examples, so individual examples need not match every listed form. Two introductory verification examples, P81 `fs-id1769638` and I21 `fs-id1167836388234`, follow the E21 verification deferral outside their sections’ stated objectives.

The exercise bank has not been individually classified. Precalculus 2e’s linear-equation section titles concern systems, outside this single-variable pilot.

| Key | Section | Items | Objective disposition in source order |
|---|---|---:|---|
| C22 | [college-algebra-2e §2.2](https://github.com/openstax/osbooks-college-algebra-bundle/blob/709c7417a68293f40a42531c727fbb41877afed5/modules/m51253/index.cnxml) | 106 | 1 sequential isolation and mixed practice, 2 defer rational equations, 3–5 defer line construction and parallel/perpendicular comparisons |
| E21 | [elementary-algebra-2e §2.1](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m82463/index.cnxml) | 116 | 1 defer verification, 2 additive, 3 simplification as support, 4–5 defer translation and applications |
| E22 | [elementary-algebra-2e §2.2](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m82464/index.cnxml) | 141 | 1 scaling, 2 simplification as support, 3–4 defer translation and applications |
| E23 | [elementary-algebra-2e §2.3](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m82465/index.cnxml) | 89 | 1 sequential isolation, 2–3 collection with and without two nonzero constants |
| E24 | [elementary-algebra-2e §2.4](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m82467/index.cnxml) | 124 | 1 mixed strategy practice, 2 defer classification |
| E25 | [elementary-algebra-2e §2.5](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m82468/index.cnxml) | 91 | 1–2 fraction and decimal variants. Defer explicit clearing as in P84 |
| I21 | [intermediate-algebra-2e §2.1](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m81362/index.cnxml) | 122 | 1 mixed strategy practice, 2 defer classification, 3 numeric variants |
| P81 | [prealgebra-2e §8.1](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m81320/index.cnxml) | 106 | 1 additive, 2 simplification as support, 3–4 defer translation and applications |
| P82 | [prealgebra-2e §8.2](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m81321/index.cnxml) | 68 | 1 scaling, 2 simplification as support |
| P83 | [prealgebra-2e §8.3](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m81322/index.cnxml) | 151 | 1 sequential isolation, 2–3 collection, 4 mixed strategy practice with preprocessing |
| P84 | [prealgebra-2e §8.4](https://github.com/openstax/osbooks-prealgebra-bundle/blob/52bb56da630ec6397078aed1ae1cb4a8a35ee1ec/modules/m81323/index.cnxml) | 163 | 1–2 fraction and decimal variants. Defer forced denominator clearing for separate review |

Reproduce with the [CNXML setup](../../textbooks/README.md) at the linked revisions. Run the builder probe from the repository root with the project Python environment.

```bash
python scripts/mine_openstax_cnxml.py --book prealgebra-2e --chapter 8 --sections 1-4
python scripts/mine_openstax_cnxml.py --book elementary-algebra-2e --chapter 2 --sections 1-5
python scripts/mine_openstax_cnxml.py --book intermediate-algebra-2e --chapter 2 --sections 1-1
python scripts/mine_openstax_cnxml.py --book college-algebra-2e --chapter 2 --sections 2-2
```
