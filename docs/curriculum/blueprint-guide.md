# Author a curriculum blueprint

**Scope** — discover and review the questions a student should be able to solve. A blueprint change must leave production generation unchanged. Start with [the shared vocabulary](../../PROJECT.md) and `python scripts/project_context.py --domain linear_equations_inequalities`. Replace the domain as needed. The output includes provisional keyword assignments. Inspect nearby domains for misclassified topics.

## 1. Define the source scope

Agree on courses, relevant chapters and candidate neighboring strategies. Record the book edition, source revision and section list before clustering. Start from worked examples, exercises and learning objectives. Legacy code can help locate a gap after mining, but cannot establish a strategy.

- Wave A covers linear equations/inequalities, linear functions/graphing, systems/matrices, polynomials/rationals, quadratics/complex numbers, functions/conics, exponentials/logs/sequences and trigonometry/vectors. Include earlier and later treatments across courses.
- Wave B covers geometry, probability/combinatorics/statistics and calculus, plus the full prerequisite index. Revisit the original six domains when boundaries overlap.
- Coordinate by assigning one owner per domain and a shared list of proposed IDs. Resolve duplicate strategies and cross-domain references centrally. One integrator registers packs, regenerates shared artifacts and runs global checks after combining the work. The same sequence works for a single contributor.

Use the [CNXML setup](../../textbooks/README.md) and inspect [the parser](../../scripts/example_mining/openstax_cnxml_parse.py). Local mirrors and inventories are ignored. Check for them in each fresh checkout.

```bash
# Example of a focused inspection, then mine every relevant section
python scripts/mine_openstax_cnxml.py --book prealgebra-2e --chapter 2 --sections 1-3
python scripts/mine_openstax_cnxml.py --all
```

Inspect each book's `scripts/output/example_mining/<book>/stage1/INDEX.md` and section files. Confirm the expected sections and nonempty item counts. The current `--all` list covers Prealgebra, Elementary Algebra, Intermediate Algebra, Precalculus and Calculus 1–3. Check College Algebra 2e explicitly in Wave A and Introductory Statistics in Wave B. Verify collection names and parser support, extend the list and test extraction before claiming coverage. For geometry, use Prealgebra fundamentals and investigate a dedicated source such as Illustrative Mathematics for proofs and constructions. Record licensing and item-level citation support before adopting a supplement. A unit DAG describes order, not source evidence.

If evidence is missing, record a blocked task and exact missing sections. Never synthesize item IDs. Use `CCSS:*` only for a documented OpenStax omission, with a curated standard exemplar. Respect attribution and redistribution terms. Keep full inventories local.

## 2. Account for every objective

For each section, inspect **all** examples and objectives. Maintain one row per objective, keyed by book, section and objective identifier or stable text. Include supporting item IDs and a rationale. Route each to an existing strategy, a new strategy, a modifier, a new instructional topic, or explicit deferral. Record all affected IDs when one objective spans strategies. Check the rows against the source list so omissions are visible.

Record every mined `book:chapter-section` in `DomainPack.mined_sections`. Mirror intentional omissions with reasons in `deferred_textbook_objectives`. Use exact item references, e.g. `prealgebra-2e:10-6:fs-id2108364` for the corresponding monomial GCF example. Compare resolved prompts to the actual strategy. A valid ID alone cannot establish fit.

## 3. Partition by solving strategy

Group by the reasoning a student must perform. Split when the method changes or the textbook teaches a subset as a separate method (such as monic vs nonmonic factoring). Reuse one course-independent archetype across lessons. Coefficients, signs, order, notation, literal parameters and stories are modifiers only while the underlying strategy stays the same. An inequality that requires reversing direction or a parameter that introduces cases deserves a fresh strategy check.

Each sibling pair needs an explicit mathematical boundary. Specify the input form, allowed domain, normalization, positive examples and excluded boundary cases. Preserve instructional steps during normalization. For example, collecting variables across the equals sign would erase the very strategy being tested.

**Illustrative partition, pending mining.** For real linear equations with numeric coefficients, simplify within each side and swap sides if needed to put the sole variable term on the left. Exclude distribution, unsimplified like terms, identities with no variable terms, and prompts already in solved form from this cluster.

| Form | Predicate | Example | Excluded neighbor |
|---|---|---|---|
| Additive | x + b = d, b ≠ 0 | x + 4 = 9 | x = 9 |
| Multiplicative | ax = d, a ∉ {0, 1} | 3x = 9 | 3x + 4 = 9 |
| Two-step | ax + b = d, a ∉ {0, 1}, b ≠ 0 | 3x + 4 = 9 | x + 4 = 9 |
| Both sides, unique | ax + b = cx + d, ac ≠ 0, a ≠ c | 3x + 4 = 2x + 9 | 3x + 4 = 3x + 9 |
| Inconsistent | same form, a = c ≠ 0, b ≠ d | 3x + 4 = 3x + 9 | equal constants |
| Identity | same form, a = c ≠ 0, b = d | 3x + 4 = 3x + 4 | unequal constants |

The last two rows may be outcomes of one taught strategy. Decide from the sources. Test boundaries again after modifiers and simplification. For prompts admitting several valid methods, include explicit task instructions or a canonical selection rule in the partition.

## 4. Reconcile topics and edges

Compare against the [roadmap](../../question_engine/archetypes/roadmap.py), catalog IDs, UI redirects and existing placements. Record [topic decisions](../contracts/README.md) by stable ID. Account for every original ID once, including retired ones. Allow additional archetype-only topics for uncovered skills. Track unresolved reviews separately. Check for many-to-one merges, one-to-many splits and orphan destinations. A rename of a display label can preserve the ID.

Do not delete an endpoint during discovery. Before a later migration, check worksheet snapshots, gallery presets, UI routes, prerequisite links, tests and saved IDs. Define aliases or an explicit migration for ambiguous splits.

- Store immediate `prereq_archetypes` only. For A → B → C, omit A → C. Require prerequisites to be teachable by the earliest dependent placement. Review each course explicitly.
- Use `coreq_archetypes` for same-unit peers with no directed ancestry in either direction. Derive postrequisites by inversion. Check [curated prerequisites and topic leaves](../../scripts/example_mining/prerequisites/) against the proposed paths and explain conflicts.
- Put optional dependencies on `ModifierDef.prereq_archetypes` with matching `skills_added`. Verify that the base remains accessible without the modifier. Current stage/skill filtering alone cannot prove downstream graph gating.
- Map the strategy across courses through `topics`. Record intended stages, branching, allowed complexity, excluded skills/modifiers and cross-topic shifts for later placement checks. Keep measured cutoffs pending until calibration.

## 5. Register and review

Use the [spec-only test](../../question_engine/tests/test_archetypes_dag.py) and [schema](../../question_engine/archetypes/schema.py). Supply stable ID, domain, title, solving strategy, `disjointness_rule`, registered skills, compatible modifiers, topics, source references, direct edges and base weight. Set `generator_fn=None`, `verify_fn=None` and `DomainPack.blueprint_only=True`. Use `topic_specs=()` where cutoffs are unknown. Any new specs retain `default_live=False`. Register via [the package initializer](../../question_engine/archetypes/__init__.py). Never replace an established live pack with a blueprint.

```bash
python scripts/preview_archetypes.py --sync-sources
python scripts/preview_archetypes.py --audit-blueprint --export-dag
python scripts/preview_archetypes.py --catalog --domain all --out ARCHETYPE_CATALOG.md
python scripts/preview_archetypes.py --roadmap
PYTHONPATH=. pytest question_engine/tests packages/polynomial_core/tests -q
```

Source sync rebuilds the complete exemplar file from local CNXML and curated entries. Ensure all referenced books are available. Review generated diffs. Use `--audit-blueprint` alone for read-only validation against committed exemplars. For the picker index, inspect [the separate exporter](../../scripts/export_prerequisite_browser.py) and its local HTML inputs before regenerating.

**Review gate.** The audit catches missing metadata, invalid references, cycles, peer/ancestor conflicts and some stage inversions. It compares a prerequisite minimum to a dependent maximum. It cannot prove earliest-course fit, edge minimality, objective completeness, alignment with each curated link or mathematical disjointness. Check those explicitly. Compare topic membership directly with registry placements, because `has_topic()` also requires a TopicSpec. Preserve the original live IDs and routing in regression checks when updating count snapshots. Include sample boundaries, deferrals, unresolved decisions and before/after counts in the PR. Stop before generator work.
