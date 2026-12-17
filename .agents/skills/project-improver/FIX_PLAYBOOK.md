# Project Improver — Fix Playbook

Reusable, proven fix patterns for recurring generator and verification defects in `elementary_math`.

> **How this file is used:** Only the 1-line `**Short:**` summary of each section is injected into the Coder prompt. When an entry overlaps with your target defect, read that section here before coding so you reuse the proven fix instead of rediscovering it.
>
> **Maintenance rule:** When you solve a genuinely reusable defect pattern not covered below, append a concise section following the exact `## <defect_id> — <Title>` + `**Short:** ...` format. Keep entries grounded in real repo code and avoid duplicating existing sections.

---

## `chapter_collision` — Same-chapter topics emit overlapping prompts
**Short:** Two topics in the same chapter share a generator with overlapping modes -> partition by explicit `mode` / disjoint OpenStax form catalog subsets.

**Root cause:** Multiple `type_id`s in the same course/chapter wire to the same shared generator without disjoint `mode` or form-list filters, so `quality_queue.py` and `ci_pr_samples.py --strict` see identical prompt templates across sibling topics.

**Proven fix:**
1. Inspect the preset/catalog wiring for all affected `type_id`s on the shared generator (`question_engine/catalogs/*.py`, `question_engine/frameworks/primitives/openstax_form_catalogs/*.json`, and `question_engine/types/<course>/`).
2. Partition the sibling topics cleanly using explicit `mode` / `allowed_forms` / catalog subsets so each topic owns distinct OpenStax exercise families (e.g., `properties_of_logarithms` vs `writing_logs_in_terms_of_others`, or `independent` vs `dependent` probability).
3. Add a regression test verifying that sampled prompts across the sibling `type_id`s at D=0, 10, 20 are disjoint.

---

## `nondeterministic_seed` — Same `(type_id, D, seed)` returns different output
**Short:** Generator calls global `random.*` (or iterates an unsorted `set`) instead of the passed `rng` -> thread `rng` through every helper and sort sets before sampling.

**Root cause:** A helper or sub-branch calls module-level `random.randint`/`random.choice`, uses `hash()`/`set` iteration order, or mutates shared module-level lists/dicts across calls.

**Proven fix:**
1. Audit the generator and all helpers it calls for `import random` / `random.` usage and replace with the passed `rng` (`random.Random` instance).
2. Convert any `set` to `sorted(...)` before `rng.choice`/`rng.sample`.
3. Never mutate module-level constant lists/dicts in place (`list(BASE)` or copy before shuffling).
4. Add a regression test asserting `gen(d, rng=Random(seed)) == gen(d, rng=Random(seed))` across multiple D values and seeds.

---

## `stuck_pool` — Generator repeats the same few prompts at a given D
**Short:** Narrow parameter domain or overly tight rejection filter collapses variety -> widen coprime/valid parameter space and add distinct structural forms.

**Root cause:** Parameter bounds are tiny (e.g., 2–3 choices) or a rejection loop discards most draws and falls back to a hardcoded default.

**Proven fix:**
1. Widen the valid parameter space directly (generate valid coprime/factorable tuples constructively instead of brute-force rejection with a single fallback).
2. Add structurally distinct textbook forms appropriate for that D band rather than only tweaking coefficients.
3. Verify with `scripts/ci_pr_samples.py --types <type_ids> --strict` that variety passes across rotating seeds.

---

## `flat_difficulty_scaling` — High D (15–25) still emits trivial 1-step D=0 prompts
**Short:** Single-rule 1-step branches lack `d_max` gating so D=15–25 feels like D=0 -> gate 1-step forms to low D and add genuine multi-step combinations at mid/high D (never `cost_pad`).

**Root cause:** Easy single-rule branches remain eligible at all D values, or high-D branches only inflate numbers (`log_2(4)` -> `log_28(784)`) without adding cognitive steps.

**Proven fix:**
1. Gate single-rule 1-step forms to low D (e.g., `d_max` around 6–10).
2. For mid D (10–16), require a genuine second property/transformation step (e.g., reciprocal, root/fractional exponent, distribution + combine).
3. For high D (18–25), combine multiple rules cleanly (e.g., product + quotient + power/radical) matching OpenStax upper-tier exercises.
4. **Never** use `cost_pad` or fake effort metadata — `ci_pr_samples.py --strict` rejects it.

---

## `rigid_skeletons_and_step_cutoffs` — Hard D cutoffs with 1–2 cloned story skeletons per band
**Short:** Hard `if d < X` cutoffs + 1–2 fixed stories -> use `form_selector` (3-axis budget, soft-D `FormSpec` curves, skill gating) + `pick_context` for decoupled skins.

**Root cause:** Generators partition D with brittle step cutoffs (`if d < 5 / elif d < 10 / elif d < 15`) where each band has only 1–2 hardcoded word-problem stories, or adjacent bands reuse the exact same formula with slightly larger integers and swapped nouns (`C(7,3)C(4,2)/C(11,5)` vs `C(7,4)C(7,4)/C(14,8)`).

**Proven fix:**
1. Replace brittle hard step cutoffs (`if d < 10 / elif d < 15`) with `question_engine.frameworks.form_selector` (`FormSpec`, `ModifierSpec`, `split_difficulty_budget`, `select_form`, `select_modifiers`, `resolve_skill_policy`, `resolve_rng`):
   - Separate difficulty across 3 constrained axes: `core` (in-topic conceptual structure, capped at textbook-sane depth), `material` (numeric/vocabulary palette, capped so trivial concepts cannot fake high D with absurd numbers), and `composition` (curriculum-relative `old_prereq` / `recent_coreq` / opt-in `external_overlap` twists).
   - Give each distinct math structure a smooth overlapping bell curve (`d_cost`, `d_spread`) so arbitrary jittered D values transition smoothly and same-D batches draw varied forms without repeating.
   - Gate `external_overlap` skills strictly behind `resolve_skill_policy` so standalone topics never smuggle untaught topics, while opt-in `allowed_overlaps` / `hybrid` cleanly composes them.
2. Decouple surface story wording from math structures using `question_engine.word_problems.contexts` (`pick_context`), keyed by semantic shape rather than D band, so generating 5 questions at the same D never produces cloned story templates.
3. Ensure higher D introduces genuinely distinct in-topic mathematical reasoning or allowed same-chapter composition—never merely larger integers or swapped nouns.

---

## `trivial_or_ambiguous_forms` — Degenerate numbers, unreduced fractions, or ambiguous factorizations
**Short:** Prompts simplify trivially (`log_9(27)`, `log_b(b^k)`), contain unreduced fractions (`48/8`), or have ambiguous factorizations (`Expand: log_14(28)`) -> add coprime / non-common-root guards or use symbolic variables.

**Root cause:** Numeric arguments are sampled independently without checking common integer roots, divisibility, or unique factorization.

**Proven fix:**
1. For change-of-base / log evaluation, exclude pairs where `base` and `argument` share a common integer root `g >= 2` (so `log_9(27)` or `log_2(4)` cannot sneak in), and exclude `new_base == argument`.
2. For expand/condense prompts, prefer symbolic variables (`\log_b(x^2 y / z)`) or distinct-prime/coprime arguments so the expanded form is unique and textbook-standard.
3. Always reduce numeric fractions with `math.gcd` (or `sympy.Rational`) before rendering unless the topic specifically tests simplifying fractions.

---

## `katex_or_latex_syntax` — Broken LaTeX or KaTeX render failure
**Short:** Unbalanced braces, raw unicode math symbols, or unescaped `%`/`$` fails KaTeX -> use valid LaTeX commands and verify with `ci_pr_samples.py --strict`.

**Root cause:** String interpolation drops braces (`\frac12` with multi-digit args, unclosed `\left(`), emits unsupported macros, or mixes raw `$` delimiters inside math mode.

**Proven fix:**
1. Always brace multi-character superscripts/subscripts/fractions (`\frac{a}{b}`, `x^{2n}`, `\log_{10}`).
2. Pair every `\left` with `\right`.
3. Run `scripts/ci_pr_samples.py --types <type_ids> --strict` locally to confirm zero KaTeX warnings/errors.

---

## `scorer_crash` — `effort_fn` or `topic_fit_fn` raises an exception on generated output
**Short:** Effort or topic-fit scorer crashes on an unexpected metadata/AST shape -> fix the mismatched return shape or guard edge cases and test the scorer directly.

**Root cause:** Generator returns a tuple/string/None where `question_engine/ml/effort.py` expects an int/dict (e.g., `TypeError: unsupported operand type(s) for -: 'tuple' and 'int'`).

**Proven fix:**
1. Reproduce by calling `quality_queue.py --types <type_id>` directly to see the exact traceback.
2. Fix the schema mismatch in the generator or `effort.py` (never silence real math bugs).
3. Add a regression test invoking the scorer across D=0, 10, 20, 25.

---

## `compositional_radicals_vs_incidentals` — Compositional knobs + wide pools + locked `effort.py`
**Short:** 20+ cloned branches cause small pools & `effort.py` hacks -> lock `effort*.py`; use 6–10 `FormSpec`s + `build_form_metadata` (>=15-item pools) + Blind Shuffled Ordering.

**Root cause:** Writing 20+ separate `if form_id ==` branches often produces thin high-D stubs (2–4 valid numbers causing verbatim duplicates) or 80%+ concentration on one swapped-noun template, while editing `question_engine/ml/effort*.py` lets the Coder write its own difficulty reward.

**Proven fix:**
1. **Never edit `question_engine/ml/effort*.py`** during Topic Improver runs (`_check_forbidden_effort_edits` rejects diffs touching `effort*.py`).
2. **Design compositional "Radicals vs. Incidentals" generators** (`question_engine.frameworks.form_selector`):
   - **Radicals (difficulty drivers):** 6–10 well-spaced `FormSpec`s + `ModifierSpec`s sharing composable mathematical builders (~150–350 lines total, NOT 20+ copy-pasted string templates).
   - **Incidentals (surface variety):** Wide parameter domains and decoupled `pick_context` contexts so every mid/high-D form generates >=15 distinct `(prompt, answer)` pairs without collapsing on swapped nouns or 2-value lookups.
3. **Stamp `build_form_metadata(...)` onto `Question.metadata`**: records `form_id`, `sub_form`, `context_id`, `modifiers`, `form_d_cost`, and `compositional_effort` so `score_effort` and `ci_pr_samples.py --strict` can verify pool breadth, anti-madlib concentration, and universal math friction deterministically.
4. **Blind Comparative Judgment:** Ensure consecutive D slices are genuinely ordered easier -> harder so an Independent Reviewer given ONLY unlabeled, shuffled slices (`Slice A .. Slice F` with zero `D` or `Effort` shown) can recover the true difficulty ordering cold.


