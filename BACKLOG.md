# Project Improver Backlog

Ordered highest-value first. Work **one** unchecked (`- [ ]`) item per branch (`agent/<short-slug>`).
Do not reorder, edit, or remove existing human items; append newly discovered gaps to the bottom.

For any item that changes question generation, include an HTML comment in the draft PR body listing the affected `type_id`s so GitHub Actions posts fresh generated samples automatically:

```markdown
<!-- sample-types: type_id_1, type_id_2 -->
```

---

- [ ] **Fix `g6_distributive_property_numeric` number lane and `allow_negative=False` preset**
  - **Problem:** `distributive_property` in `question_engine/generators/primitive_g6.py` ignores `allow_negative=False` from `GENERATOR_DIFFICULTY_PRESETS["g6_distributive_property_numeric"]` (`question_engine/settings/presets.py`), allowing negative numbers, fractions, or decimals to appear in Grade 6 numeric distributive questions.
  - **Scope:** Single topic (`g6_distributive_property_numeric`) and its primitive call path — do not change algebraic distributive or other grade levels.
  - **Acceptance criteria:**
    - Across `difficulty` values `0, 5, 10, 15, 20, 25` (multiple seeds), `g6_distributive_property_numeric` generates only non-negative whole numbers (no negative integers, fractions, or decimals) under default settings.
    - Difficulty scales smoothly from small whole factors at low `D` to larger factors / richer forms at high `D`, matching Grade 6 prerequisites.
    - Add a unit test in `question_engine/tests/` verifying non-negative whole-number prompts and valid answer keys across `D = 0, 5, 10, 15, 20, 25`.
    - Include `<!-- sample-types: g6_distributive_property_numeric -->` in the draft PR description.

- [ ] **Unblock `allow_l_shape` and coordinate span ramp in `g6_shapes_and_perimeter_on_the_coordinate_plane`**
  - **Problem:** `setting_defaults` for `g6_coordinate_perimeter` in `question_engine/settings/generator_profiles.py` hardcodes `"allow_l_shape": False` and fixed bounds (`coord_min`, `coord_max`, `max_side`), overriding `GENERATOR_DIFFICULTY_PRESETS["g6_shapes_and_perimeter_on_the_coordinate_plane"]` (`question_engine/settings/presets.py`) so medium/hard never unlock L-shapes and coordinate spans stay flat.
  - **Scope:** Single topic (`g6_shapes_and_perimeter_on_the_coordinate_plane` / `g6_coordinate_perimeter`).
  - **Acceptance criteria:**
    - Low difficulty (`D = 0–5`) keeps Quadrant I rectangles (`allow_l_shape=False`).
    - Medium/high difficulty (`D = 15–25`) allows L-shapes (`allow_l_shape=True`) and uses the wider coordinate ranges from the presets.
    - Existing geometry skeleton tests continue to pass, plus a regression test verifying rectangle-only at `D = 0` and L-shape generation + expanded coordinate span at `D = 20`.
    - Include `<!-- sample-types: g6_shapes_and_perimeter_on_the_coordinate_plane -->` in the draft PR description.

- [ ] **Fix `g6_coordinate_plane_distances_word_problems` to use axis-aligned distances and ramp with continuous `D`**
  - **Problem:** `CoordinateDistanceWordFramework` in `question_engine/frameworks/word_problem.py` ignores continuous `difficulty` and always generates diagonal distances computed with `math.sqrt(dx * dx + dy * dy)` (Pythagorean theorem — Grade 8, not Grade 6).
  - **Scope:** `g6_coordinate_plane_distances_word_problems` (`wp_coordinate_distance`). Check whether any non-G6 catalog type also uses `wp_coordinate_distance`; if so, preserve higher-grade behavior while fixing Grade 6.
  - **Acceptance criteria:**
    - Grade 6 questions place points on the same horizontal or vertical line (shared `x` or shared `y` coordinate) with integer coordinates and exact whole-number distances solvable without the Pythagorean theorem.
    - Continuous `difficulty` (`D = 0 → 25`) visibly ramps complexity (e.g., Quadrant I small distances at low `D`, crossing an axis / negative coordinates and larger spans at higher `D`).
    - Add a unit test in `question_engine/tests/` verifying axis-aligned points, exact integer answers, and a difficulty ramp across `D = 0, 5, 10, 15, 20, 25`.
    - Include `<!-- sample-types: g6_coordinate_plane_distances_word_problems -->` in the draft PR description.

---

## Roadmap: Ultimate Teacher's Helper

These items break down the product vision in [ROADMAP.md](ROADMAP.md). IDs (`[R-xN]`) map to its epics. They are listed in suggested build order, and each one is meant to be a single small, reviewable change. If an item turns out to need a wholesale rewrite, stop and split it into smaller `[R-xN]` items instead.

Items that don't change question generation have no `sample-types` comment. For those, `pytest` (plus `npx tsc --noEmit` / the existing `lib/*.test.ts` suites for front-end work) is the deterministic gate.

### R-E / R-A: Research and source foundations

- [ ] **[R-E1] Write the pedagogy research foundation that drives spacing, interleaving, and challenge parameters**
  - **Problem:** Progression features (spaced repetition, interleaving slider, challenge cadence, discovery worksheets) need a cited research basis and concrete numeric parameters. Today none is written down.
  - **Scope:** Documentation plus one constants module. No generator behavior changes.
  - **Acceptance criteria:**
    - Add `docs/pedagogy/RESEARCH.md` summarizing, with citations: spacing effect (Cepeda et al. 2006, 2008), interleaved math practice (Rohrer & Taylor 2007; Rohrer, Dedrick & Stershic 2015), retrieval practice (Roediger & Karpicke 2006), desirable difficulties (Bjork & Bjork), cognitive load and worked examples (Sweller; Renkl), expertise reversal (Kalyuga), and productive failure / discovery (Kapur).
    - Each finding ends with a **"Parameter we use"** line (e.g., default review intervals in lessons, max fraction of interleaved questions, challenge-question frequency per week, fade-out of worked examples).
    - Add `question_engine/pedagogy_params.py` exposing those defaults as named constants with docstrings that link back to the doc section, plus a trivial import test.

- [ ] **[R-A1] Inventory open question sources and their licenses**
  - **Problem:** OpenStax is the only mined source. Other open question banks and ML datasets could widen form coverage, but licensing and usage rules are undefined.
  - **Scope:** Documentation only.
  - **Acceptance criteria:**
    - Add `docs/sources/QUESTION_SOURCES.md` with a table of candidate sources (OpenStax books already mined, Illustrative Mathematics, DeepMind `mathematics_dataset`, Hendrycks MATH, GSM8K, CK-12, EngageNY/Eureka, and any others found). For each: license, commercial-use status, courses covered, format, and how we may use it (form/structure mining vs. verbatim reuse).
    - Mark non-commercial or share-alike sources as "form mining only / do not ship verbatim."
    - Name the next two sources recommended for a miner, with reasons.

### R-B: Question taxonomy and quality

- [ ] **[R-B1] Add a generic `variant_tags` metadata contract and tag calculus limit questions**
  - **Problem:** Question types aren't described specifically enough to test quality or let teachers filter, e.g. "limit requiring L'Hôpital, trig over polynomial, 0/0 form."
  - **Scope:** Add `variant_tags: list[str]` to the typed metadata in `question_engine/core/metadata.py` (optional for all types, so every topic can adopt it) and document the tag vocabulary convention in `question_engine/FRAMEWORK.md`. Populate tags for the calculus limit generators only.
  - **Acceptance criteria:**
    - Limit questions carry tags drawn from a documented vocabulary (e.g., `form_0_over_0`, `form_inf_over_inf`, `requires_lhopital`, `requires_conjugate`, `requires_factoring`, `trig_numerator`, `polynomial_denominator`, `radical_plus_polynomial`).
    - A test generates limits across `D = 0, 5, 10, 15, 20, 25` (multiple seeds) and checks that the tags agree with the structure of the generated expression (e.g., `requires_lhopital` questions really are indeterminate after direct substitution).
    - Untagged types keep working unchanged.
    - Include `<!-- sample-types: calc_limits_by_direct_evaluation, calc_limits_at_removable_discontinuities, calc_limits_at_infinity, calc_app_diff_lhopitals_rule -->` in the draft PR description (add any other limit `type_id`s touched).

- [ ] **[R-B2] Tag hanger-diagram and quadratic-factoring questions with variant tags**
  - **Problem:** Two more high-traffic families need specific descriptions, e.g. "hanger diagram with expressions on both sides showing an inequality" and "quadratic with `a ≠ 1`."
  - **Scope:** Hanger-diagram generators and quadratic factoring generators only, using the R-B1 contract.
  - **Acceptance criteria:**
    - Hanger tags include `expressions_both_sides`, `variable_one_side`, `shows_inequality`, `shows_equality`, `negative_values`. Factoring tags include `a_eq_1`, `a_ne_1`, `gcf_first`, `difference_of_squares`, `perfect_square`, `prime`.
    - A structural test verifies the tags against the generated objects across `D = 0–25`.
    - Include a `sample-types` comment listing the affected `type_id`s.

- [ ] **[R-B3] Honor `include_variants` / `exclude_variants` settings in generation for all topics**
  - **Problem:** Teachers need to exclude specific subtopics, e.g. no `a ≠ 1` quadratics where factoring is only incidental (simplifying rationals, limit evaluation), or no conjugate limits with a radical + polynomial.
  - **Scope:** One generic mechanism in the settings/resolve path (`question_engine/settings/resolve.py` or the shared generation loop): resample until the generated question's `variant_tags` satisfy the filters, with a bounded retry count. It applies to every type. Types without tags ignore the filter and report `unsupported_variant_filter` in metadata.
  - **Acceptance criteria:**
    - Excluding `a_ne_1` yields only `a = 1` factoring prompts. Excluding `requires_conjugate` removes conjugate limits.
    - Impossible filter combinations fail fast with a clear error instead of looping.
    - The API (`question_engine/api/handler.py`) accepts both settings for any `type_id`.
    - Tests cover the include, exclude, impossible, and unsupported cases.
    - Include a `sample-types` comment for the tagged families.

- [ ] **[R-B4] Add a formatting linter that runs over every question type**
  - **Problem:** Formatting should be standard unless intentional, but nothing enforces conventions (e.g., `1x`, `+ -`, `\frac{a}{1}`, double negatives, inconsistent instruction phrasing, stray `$`).
  - **Scope:** New `question_engine/quality/format_lint.py` plus one test that runs it on every ready catalog type at `D = 0, 10, 20`. Intentional exceptions go in an explicit allowlist with a reason per entry.
  - **Acceptance criteria:**
    - The linter reports rule ID, `type_id`, `D`, seed, and the offending prompt.
    - The test passes on `main`. Current violations are either fixed or allowlisted with a reason and a follow-up backlog item appended.
    - Rules are documented at the top of the module.

- [ ] **[R-B5] Add explicit corequisite and extension links between question types**
  - **Problem:** `lib/data/prerequisite-index.json` and `topic_leaves` model prerequisites. Corequisites and extension (next-step) links needed for intro/extension problems are not explicit.
  - **Scope:** Data and validator only. Extend the prerequisite data with `corequisites` and `extensions` edges at `type_id` level and add a validator script and test.
  - **Acceptance criteria:**
    - The validator rejects dangling IDs, self-links, and prerequisite cycles.
    - At least one complete course (e.g., Algebra 1) has corequisite and extension links filled in.
    - `question_engine/progressive.py` exposes a read helper for these edges (no behavior change yet).

### R-C: Explicit difficulty model

- [ ] **[R-C1] Define the difficulty factor schema and the documented composite formula**
  - **Problem:** Difficulty `D` exists, but the factors behind it aren't explicit: steps, time, error likelihood, and topic overlap.
  - **Scope:** Add `docs/DIFFICULTY_MODEL.md` and an optional `difficulty_factors` metadata entry (`steps`, `est_seconds`, `error_likelihood`, `topic_overlap`) in `question_engine/core/metadata.py`. Write the composite formula with named weights in one module (e.g., `question_engine/difficulty_factors.py`). No generator changes yet.
  - **Acceptance criteria:**
    - The doc explains each factor, how it's measured, the default weights, and the research or human-rating basis for each weight (cite R-E1 where relevant). It also explains how the composite maps onto the existing `0–25` ladder in `QUALITY_RUBRIC.md`.
    - Unit tests cover the composite formula, including monotonicity in each factor.

- [ ] **[R-C2] Emit step counts and estimated time for one family (linear equations)**
  - **Problem:** The number of steps and the time required must be known per question.
  - **Scope:** Linear-equation generators only. Compute `steps` from the solution path the generator already builds, and `est_seconds` from a per-step-type time table in `difficulty_factors.py`.
  - **Acceptance criteria:**
    - Every linear-equation question has `difficulty_factors.steps` and `est_seconds`.
    - A test shows both are non-decreasing on average as `D` rises from 0 to 25.
    - Include a `sample-types` comment for the affected `type_id`s.

- [ ] **[R-C3] Model error likelihood from a catalog of common error patterns**
  - **Problem:** The likelihood of errors is a key part of difficulty, but nothing models it.
  - **Scope:** Add a small catalog of error patterns (sign error when distributing a negative, dropping a negative when squaring, fraction-operation errors, order of operations) with per-occurrence weights. Compute `error_likelihood` for the family from R-C2.
  - **Acceptance criteria:**
    - The doc section in `DIFFICULTY_MODEL.md` lists each pattern, its weight, and its source (research or hand rating).
    - Tests show that questions containing a known error trigger score higher than matched questions without it.

- [ ] **[R-C4] Compute topic overlap from the prerequisite graph**
  - **Problem:** The amount of overlap with other topics should count toward difficulty and toward "hybrid" questions.
  - **Scope:** Derive `topic_overlap` from the skills a question exercises (its own topic plus prerequisite or embedded skills such as factoring inside a limit), using R-B5 edges and R-B1 tags.
  - **Acceptance criteria:**
    - Overlap is documented, bounded in `[0, 1]`, and tested on hand-picked examples: a pure skill scores low, and a limit that needs factoring plus rationalizing scores higher.

- [ ] **[R-C5] Calibrate factor weights against human ratings and timings**
  - **Problem:** The factor weights must be based on human input where possible.
  - **Scope:** Extend `scripts/live_rating_server.py` / `scripts/build_hand_rating_set.py` to record time-to-solve and perceived difficulty. Add a script that fits the R-C1 weights and writes a report.
  - **Acceptance criteria:**
    - The fit script outputs the weights, per-factor contribution, and error versus human `D` on a held-out split.
    - `DIFFICULTY_MODEL.md` is updated with the calibrated weights and the date and size of the rating set.

### R-A: Course sequences and level presets

- [ ] **[R-A2] Add a course-sequence data model with a traditional US sequence**
  - **Problem:** Topic order varies by school. We need presets for the order courses teach topics in.
  - **Scope:** Add a JSON schema and loader for sequences (e.g., `question_engine/curriculum/sequences/*.json`). Each sequence lists ordered courses → units → topic IDs from `lib/curriculum.ts` / the catalogs. Ship one sequence: traditional Algebra 1 → Geometry → Algebra 2 → Precalculus → Calculus.
  - **Acceptance criteria:**
    - A validator test confirms every referenced topic ID exists and no topic appears twice within one course.
    - Loader API: `get_sequence(id)` and `list_sequences()`.

- [ ] **[R-A3] Add Integrated Math, Common Core 6–8, and accelerated/combined sequence presets**
  - **Problem:** Schools also use Integrated Math I/II/III and accelerated or compacted pathways.
  - **Scope:** Data files only, using the R-A2 schema: Integrated I/II/III, Common Core Grade 6–8, compacted Grade 7/8 + Algebra 1, combined Algebra 2/Precalculus.
  - **Acceptance criteria:** The R-A2 validator passes for all sequences. Each file names its source (e.g., state framework or publisher scope-and-sequence).

- [ ] **[R-A4] Add course-level presets (core / standard / honors / AP) for Algebra 1**
  - **Problem:** The course level should set which topics and subtopics are included by default and at what difficulty.
  - **Scope:** Schema plus Algebra 1 data. Each level maps topic IDs (and optionally variant tags from R-B) to included/excluded and a `d_min`/`d_max` range.
  - **Acceptance criteria:** The validator checks IDs and D ranges (`0–25`, `d_min ≤ d_max`). The doc explains how levels compose with sequences. A test confirms honors includes everything in standard.

- [ ] **[R-A5] Pre-populate the topic picker from a chosen sequence and level preset**
  - **Problem:** Teachers should be able to start from "Integrated Math II, Honors" instead of hand-picking topics.
  - **Scope:** Front end only. Add sequence and level selects to `components/CurriculumTopicPicker.tsx` / `lib/curriculum-picker.ts` that pre-check topics and set difficulty ranges. Manual edits still win.
  - **Acceptance criteria:** A unit test in `lib/` covers preset → selection mapping. Clearing the preset restores manual selection. `tsc` passes.

### R-F: Worksheet controls and length

- [ ] **[R-F1] Add a target worksheet duration in minutes**
  - **Problem:** Teachers think in class time, not question counts. They should be able to say "this should take 20 minutes."
  - **Scope:** Add a `target_minutes` input to worksheet generation. Fill questions using `difficulty_factors.est_seconds` where available, with a documented heuristic fallback per `D`. Add a class pace setting with non-demeaning labels (e.g., "Building", "Steady", "Accelerating") that scales time estimates approximately linearly with difficulty.
  - **Acceptance criteria:**
    - Generated worksheets land within ±15% of the target on estimated time.
    - A test confirms estimated time scales approximately linearly as the difficulty band rises.
    - The UI shows "≈ N min" for the worksheet and per section.

- [ ] **[R-F2] Shorten a worksheet, or lengthen or shorten a single section**
  - **Problem:** Teachers need "make it shorter" and per-section length tweaks without rebuilding the worksheet.
  - **Scope:** Editing functions in `lib/editable-worksheet.ts` plus toolbar/context-menu actions. Shortening removes questions evenly across the D ramp so the progression's shape is kept. Lengthening generates more questions in the same D band.
  - **Acceptance criteria:** Unit tests confirm that shortening keeps the first and last D values and stays monotone where the original was. Section-level changes don't touch other sections.

- [ ] **[R-F3] Per-section option: stay on topic, or include hybrid questions from other topics**
  - **Problem:** Teachers want some sections strictly on topic and others mixing in prior topics as hybrid questions.
  - **Scope:** Add a `mix_mode: "strict" | "hybrid"` field on `TopicSection`, honored by progressive section building (`question_engine/progressive.py`). Hybrid draws from prerequisite and covered topics via R-B5 edges.
  - **Acceptance criteria:** Tests confirm strict sections contain only the section's own type IDs and hybrid sections include at least one related type. The UI toggle is in the section header.
    - Include a `sample-types` comment for one representative progressive seed.

- [ ] **[R-F4] Answer keys for a chosen subset of questions (odds, evens, first N, every k-th)**
  - **Problem:** Teachers often give answers to only some problems.
  - **Scope:** Add a worksheet-level `answer_subset` setting, applied in preview and PDF export. Numbering-aware: keys follow the printed question number.
  - **Acceptance criteria:** Unit tests cover each mode, including across sections. The PDF answer key shows only the selected subset.

- [ ] **[R-F5] Plain-English summary of the worksheet's progression**
  - **Problem:** Teachers (and substitutes) should see what the worksheet is meant to do, e.g. "Warm-up on combining like terms, then two-step equations ramping from integers to fractions, ending with one challenge problem that mixes in distribution."
  - **Scope:** Deterministic templated summary built from the progressive plan (phases, topics, D ramp, mix mode). No LLM required.
  - **Acceptance criteria:** Function plus unit tests on three representative plans. The summary appears in the editor and optionally in the PDF teacher copy.

### R-J: Platform: persistence, accounts, privacy (needed before classes)

- [ ] **[R-J1] Replace the `.data/*.json` stores with a database behind a storage interface**
  - **Problem:** `lib/worksheet-store.ts` and `lib/subscription-store.ts` persist to local JSON files, which doesn't work on serverless hosting and doesn't scale to classes and history.
  - **Scope:** Introduce a storage interface plus a Postgres implementation (e.g., Neon via the Vercel Marketplace). Keep the JSON implementation for local development and tests. Add a schema migration. No new features.
  - **Acceptance criteria:**
    - Existing worksheet and subscription flows pass `scripts/verify-subscription-store.ts` and the existing tests against both implementations.
    - Environment variables are documented in the README. Secrets are never committed.

- [ ] **[R-J2] Harden authentication**
  - **Problem:** `auth.ts` falls back to `"unconfigured-auth-secret"` and only supports Google.
  - **Scope:** Fail closed in production when `AUTH_SECRET` is missing. Add at least one more provider teachers commonly use (Microsoft / school accounts, or email magic link). Persist users in the R-J1 database.
  - **Acceptance criteria:** Production builds refuse to start without a secret. Sign-in, sign-out, and session tests pass for each provider configuration.

- [ ] **[R-J3] Make subscription handling robust**
  - **Problem:** Subscriptions need to stay correct through out-of-order or duplicate Stripe events, failed payments, and cancellations.
  - **Scope:** `app/api/stripe/webhook`, entitlement logic (`app/api/me/entitlement`). Add idempotent event handling (stored event IDs), ordering by `created`, a grace period for `past_due`, trial support, and a single `hasEntitlement(user)` source of truth.
  - **Acceptance criteria:** Tests replay Stripe fixture sequences (duplicate, out-of-order, payment failed → recovered, canceled at period end) and confirm the correct entitlement at each step.

- [ ] **[R-J4] Account page with billing, data export, and account deletion**
  - **Problem:** Teachers need account support: see their plan, manage billing, export their data, and delete their account.
  - **Scope:** New `/account` page using the existing Stripe portal route, a JSON export of the user's worksheets, classes, and history, and account deletion that removes user data and cancels the subscription.
  - **Acceptance criteria:** Export contains every stored record for the user. Deletion leaves no rows tied to the user ID (test). Destructive actions require confirmation.

- [ ] **[R-J5] Privacy policy, terms, and a data inventory with student-data minimization**
  - **Problem:** Proper privacy and data practices are required, especially for school use (FERPA, COPPA, state student-privacy laws).
  - **Scope:** Add `/privacy` and `/terms` pages and `docs/privacy/DATA_INVENTORY.md` listing every stored field, its purpose, retention, and processor (Stripe, auth provider, host). Design rule: classes and bands never store student names or PII.
  - **Acceptance criteria:** The data inventory matches the R-J1 schema (a test or script checks the table and column list against the doc). Footer links to the policy pages. Mark the policy text for human/legal review before launch.

### R-D: Classes, sections and dynamic progression

- [ ] **[R-D1] Class and Section data model with CRUD API**
  - **Problem:** Dynamic progression needs a Class object (course, sequence, level preset) with Sections and optional student bands.
  - **Scope:** Types in `lib/types.ts`, R-J1 storage tables, and authenticated CRUD routes under `app/api/classes`. Bands are labels only (no student PII).
  - **Acceptance criteria:** Route tests for create, read, update, and delete with ownership checks (a user can't read another user's class). `tsc` passes.

- [ ] **[R-D2] Lesson log: record which topics were covered in each lesson**
  - **Problem:** Teachers should be able to say what was covered in class by picking topics from a list.
  - **Scope:** `LessonEntry { class_id, section_id?, date, topic_ids[], variant_excludes[] }` storage plus a quick-entry UI ("What did you cover today?") that reuses the topic picker.
  - **Acceptance criteria:** Entries persist and list in date order. The picker supports topic, subtopic, and variant depth. Tests cover the API.

- [ ] **[R-D3] Link generated worksheets to a class/section and record what they covered**
  - **Problem:** New worksheets must build on the ones generated earlier for the class or section.
  - **Scope:** When a worksheet is saved under a class, store its coverage summary (`type_id`, variant tags, D, count per topic). Add a `GET /api/classes/:id/coverage` endpoint.
  - **Acceptance criteria:** Tests confirm coverage aggregates correctly across multiple worksheets and filters by section and band.

- [ ] **[R-D4] Review vs. new-topic vs. blended worksheet modes driven by class history**
  - **Problem:** A teacher should be able to generate a worksheet on already-covered topics, only the new topic, or a blend.
  - **Scope:** Add a `mode` input to progressive generation that selects the topic pool from the R-D2 lesson log and R-D3 coverage.
  - **Acceptance criteria:** Tests with synthetic class history: review uses only covered topics, new-topic uses only the latest lesson's topics, and blend follows a documented ratio from `pedagogy_params.py`.

- [ ] **[R-D5] Interleaving slider: how much the worksheet draws on unrelated topics**
  - **Problem:** Teachers want control over how much a worksheet mixes in unrelated (vs. closely related) topics.
  - **Scope:** One continuous `interleave` parameter (0–1) in `question_engine/progressive.py` that weights topic selection by graph distance (R-B5), plus a UI slider.
  - **Acceptance criteria:** Tests confirm that 0 picks only the seed and its immediate neighbors, and that higher values monotonically increase the share of distant topics. Defaults come from `pedagogy_params.py`.
    - Include a `sample-types` comment for a representative seed.

- [ ] **[R-D6] Blocked vs. mixed ordering within a topic's question set**
  - **Problem:** Within one topic, teachers may want similar subtopic questions clumped together, or deliberately mixed.
  - **Scope:** Add an `ordering: "blocked" | "mixed"` option per section, using variant tags to group. Applied after D assignment, without breaking the D ramp beyond a documented tolerance.
  - **Acceptance criteria:** Tests confirm blocked groups each variant contiguously and mixed avoids runs longer than 2 of the same variant when possible.

- [ ] **[R-D7] Spaced-repetition scheduler for review questions**
  - **Problem:** Worksheets should bring back earlier topics at research-backed intervals.
  - **Scope:** A pure scheduler module that, given coverage history and today's date, returns review topics with weights (expanding intervals from `pedagogy_params.py`). Wire it into the blend mode from R-D4.
  - **Acceptance criteria:** Unit tests with synthetic histories confirm intervals expand, overdue topics are prioritized, and the review share stays within configured bounds.

- [ ] **[R-D8] Challenge-question cadence over weeks and months**
  - **Problem:** Occasional challenge questions help long-term learning but shouldn't make class too hard or annoying.
  - **Scope:** Extend the scheduler to insert at most one or two high-D or cross-topic challenge questions per configured period (per class or band), tracked in coverage.
  - **Acceptance criteria:** Tests confirm the cadence caps, that a challenge rotates topics, and that it never exceeds the band's max D plus a documented margin.

- [ ] **[R-D9] Per-class skill tree with deselection down to sub-subtopics, plus min/max D**
  - **Problem:** Teachers need to say what should or shouldn't appear using a dropdown of all skills, down to subtopic and variant level, and to set min/max difficulty per topic or subtopic.
  - **Scope:** A tree-select component built from curriculum, topic, and variant-tag data, plus per-node `d_min`/`d_max` overrides. Stored on the class and passed to generation as `exclude_variants` (R-B3) and D clamps.
  - **Acceptance criteria:** Tests confirm that deselecting a node excludes it in generation and that D clamps are respected. The tree supports search and keyboard navigation.

### R-F: Differentiation

- [ ] **[R-F6] Split a worksheet into intro and continuation, or generate tiered versions**
  - **Problem:** One class often needs different levels: an intro worksheet plus a more challenging continuation, or several tiered versions.
  - **Scope:** "Split at difficulty" action (one plan → two worksheets at a D cut) and "Generate N tiers" (same topics, shifted D bands), each tagged with a band label.
  - **Acceptance criteria:** Tests confirm the split keeps every question exactly once, tiers share topic coverage, and tier D bands are ordered and non-identical.

- [ ] **[R-F7] Track coverage per student band for spaced repetition**
  - **Problem:** Each band of students progresses differently, so spacing and challenge should follow the band.
  - **Scope:** Make R-D3 coverage and the R-D7 and R-D8 schedulers band-aware.
  - **Acceptance criteria:** Tests with two bands confirm independent review schedules from the same class history.

### R-G: Special worksheet types

- [ ] **[R-G1] Self-checking "riddle decoder" worksheets where answers spell out a joke**
  - **Problem:** Students can check their own work when correct answers decode to a punchline.
  - **Scope:** New worksheet template. Each answer maps to a letter via a printed key, with distractor entries for common wrong answers (from R-C3 error patterns where available). Requires distinct answers per letter slot. Supports any numeric-answer type.
  - **Acceptance criteria:** Tests confirm the decode is unambiguous (no two answers share a key entry) and that the worksheet regenerates questions until answers are distinct. Includes a small curated, school-appropriate joke list.

- [ ] **[R-G2] Self-checking pattern / color-by-answer worksheets**
  - **Problem:** Filling in a geometric or color pattern is another fun error-correction format.
  - **Scope:** A template that maps answers to cells in a simple grid or geometric pattern, rendered with the existing diagram tools.
  - **Acceptance criteria:** Tests confirm the answer → cell mapping is unique and the finished pattern matches the intended design.

- [ ] **[R-G3] Self-discovery exploration worksheet for introducing a new topic (exponent rules first)**
  - **Problem:** New topics can be introduced through guided exploration instead of direct instruction.
  - **Scope:** One discovery template for exponent product/quotient rules: expanded-form computations → notice the pattern → state the rule → apply it. Grounded in the R-E1 productive-failure notes.
  - **Acceptance criteria:** The template generates a coherent sequence with prompts and a teacher note. The test checks phase ordering and answer correctness.
    - Include a `sample-types` comment for the exponent `type_id`s.

### R-H: Word-processor-like UI

- [ ] **[R-H1] UX audit and information architecture for common teacher actions**
  - **Problem:** The UI should feel like a word processor, with common actions easy to reach.
  - **Scope:** Add `docs/ux/IA.md` that lists the top teacher tasks (new worksheet for today, make shorter, add review, answer key, differentiate, export), the current click paths, and a proposed toolbar and menu layout with wireframes.
  - **Acceptance criteria:** Every listed task reaches ≤ 2 clicks in the proposal. Follow-up implementation items are appended to this backlog.

- [ ] **[R-H2] Toolbar for common worksheet actions**
  - **Problem:** Actions are scattered across modals and panels.
  - **Scope:** A persistent toolbar in `WorksheetGenerator` per the R-H1 layout, wired to existing actions (add section, shorten, answer subset, difficulty, export).
  - **Acceptance criteria:** Each button calls an existing tested action. Accessible labels and focus order. `tsc` passes.

- [ ] **[R-H3] Undo/redo and keyboard shortcuts for worksheet edits**
  - **Problem:** Word-processor ease of use needs undo/redo and shortcuts.
  - **Scope:** A history stack around `lib/editable-worksheet.ts` operations. Shortcuts: Cmd/Ctrl+Z, Shift+Cmd/Ctrl+Z, regenerate question, delete question.
  - **Acceptance criteria:** Unit tests confirm undo/redo round-trips every edit operation exactly.

### R-I: Welcome / landing page

- [ ] **[R-I1] Showcase generated questions from every course on the landing page**
  - **Problem:** The welcome page should show off as many topics as possible.
  - **Scope:** Extend `components/LandingPage.tsx` / `lib/landing-demo.ts` with a lazily loaded, rotating showcase of real rendered questions across all courses (pre-generated at build time), limited to a few items on screen at once.
  - **Acceptance criteria:** Every course in the catalog appears in the showcase data (test). No layout shift. Lighthouse performance stays at or above the current score.

- [ ] **[R-I2] Feature manifest so the landing page can add screenshots or demos as features ship**
  - **Problem:** The landing page should grow with the product without becoming cluttered.
  - **Scope:** `lib/landing-features.ts` manifest (title, blurb, asset or interactive demo component, `shipped` flag). The landing page renders a capped number of featured entries.
  - **Acceptance criteria:** The test confirms every manifest asset exists and the cap is enforced. The doc comment explains how to add a feature when it ships.
