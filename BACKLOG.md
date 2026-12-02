# Project Improver Backlog

Ordered highest-value first. Work **one** unchecked (`- [ ]`) item per branch (`agent/<short-slug>`).
Do not reorder, edit, or remove existing human items; append newly discovered gaps to the bottom.

For any item that changes question generation, include an HTML comment in the draft PR body listing the affected `type_id`s so GitHub Actions posts fresh generated samples automatically:

```markdown
<!-- sample-types: type_id_1, type_id_2 -->
```

Each item can also carry `<!-- kind: generation | web | docs -->` (so Project Improver picks the right checks and rubric) and `<!-- human-led -->` for login, payment, persistence, or privacy items that require line-by-line human review.

---

## Security (do first)

Added at the human's request (2026-12-01) to run before every other item. Login, payment, and privacy items are **human-led**: implement on a branch and open a draft PR, and expect line-by-line human review.

- [x] **[R-S1] Fail closed when `AUTH_SECRET` is missing in production**
  - **Problem:** `auth.ts` falls back to `secret: process.env.AUTH_SECRET ?? "unconfigured-auth-secret"`. A production deploy without `AUTH_SECRET` would sign session JWTs with a public string, so anyone could forge a session.
  - **Scope:** `auth.ts` only (plus a test and a README note). Keep the fallback for local development, where auth is optional, so the dev experience doesn't change.
  - **Acceptance criteria:**
    - When `NODE_ENV === "production"` (or `VERCEL_ENV` is `production`/`preview`) and `AUTH_SECRET` is unset, auth throws a clear startup error instead of using the fallback.
    - Local `npm run dev` without auth env vars still works.
    - A test covers both branches. The README's env-var table marks `AUTH_SECRET` as required in production.
  <!-- kind: web --> <!-- human-led -->

- [x] **[R-S2] Restrict `/api/debug/*` routes to local development**
  - **Problem:** `app/api/debug/difficulty-knobs/route.ts` exposes `GET` and an unauthenticated `PUT` that writes `question_engine/frameworks/primitives/difficulty_knobs.json` to disk. On any deployment with a writable filesystem, anyone could rewrite generator configuration.
  - **Scope:** Debug API routes only. Return `404` unless `NODE_ENV === "development"` (or an explicit `ENABLE_DEBUG_ROUTES=1` that is documented as never for production). Hide the matching debug UI (`components/DifficultyKnobsDebug.tsx`) in the same way.
  - **Acceptance criteria:** A test confirms `GET`/`PUT` return `404` in production mode and work in development. No other routes change.
  <!-- kind: web --> <!-- human-led -->

- [x] **[R-S3] Make the Stripe webhook idempotent and order-safe**
  - **Problem:** `app/api/stripe/webhook/route.ts` verifies signatures but doesn't record processed event IDs. Stripe retries and out-of-order delivery can apply duplicate or stale updates to `lib/subscription-store.ts`, e.g. an older `customer.subscription.updated` overwriting a newer cancellation.
  - **Scope:** Webhook handler plus the subscription store. Store processed `event.id`s and ignore repeats. Ignore subscription updates whose `event.created` is older than the last applied update for that subscription. Works with the current store and carries over to R-J1.
  - **Acceptance criteria:** Tests replay fixture sequences (a duplicate event; out-of-order `updated` → `deleted`; `payment_failed` → `payment_succeeded`) and confirm the final stored status is correct each time.
  <!-- kind: web --> <!-- human-led -->

- [x] **[R-S4] Limit request size on unauthenticated write endpoints**
  - **Problem:** `POST /api/worksheets` accepts any JSON worksheet from anyone and persists it, with no size limits. That's an easy way to fill storage or slow the server.
  - **Scope:** Validate payload size, question count, and string lengths in `app/api/worksheets/route.ts` (and any other public write route). Return `413`/`400` with clear messages. Limits are named constants.
  - **Acceptance criteria:** Tests cover oversized body, too many questions, and over-long fields being rejected, while normal worksheets still save.
  <!-- kind: web --> <!-- human-led -->

---

## Question-generation fixes (original human items)

- [x] **Fix `g6_distributive_property_numeric` number lane and `allow_negative=False` preset**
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

These items break down the product vision in [ROADMAP.md](ROADMAP.md). IDs (`[R-xN]`) map to its epics. They are listed in build order (security → original fixes → quick wins → foundations → platform → classes → extras), and each one is meant to be a single small, reviewable change. If an item turns out to need a wholesale rewrite, stop and split it into smaller `[R-xN]` items instead.

Items that don't change question generation have no `sample-types` comment. For those, `pytest` (plus `npx tsc --noEmit` / the existing `lib/*.test.ts` suites for front-end work) is the deterministic gate. Items under R-J are **human-led** (login, payments, privacy).

### Quick wins

- [ ] **[R-F4] Answer keys for a chosen subset of questions (odds, evens, first N, every k-th)**
  - **Problem:** Teachers often give answers to only some problems. The answer key in `components/InteractiveWorksheet.tsx` is all-or-nothing.
  - **Scope:** Add a worksheet-level `answer_subset` setting, applied in preview and print/PDF. Numbering-aware: keys follow the printed question number.
  - **Acceptance criteria:** Unit tests cover each mode, including across sections. The printed answer key shows only the selected subset.
  <!-- kind: web -->

- [ ] **[R-F2] Shorten a worksheet, or lengthen or shorten a single section**
  - **Problem:** Teachers need "make it shorter" and per-section length tweaks without rebuilding the worksheet.
  - **Scope:** Editing functions in `lib/editable-worksheet.ts` plus actions next to the existing per-question menu (`components/QuestionContextMenu.tsx`). Shortening removes questions evenly across the D ramp so the progression's shape is kept. Lengthening generates more questions in the same D band.
  - **Acceptance criteria:** Unit tests confirm that shortening keeps the first and last D values and stays monotone where the original was. Section-level changes don't touch other sections.
  <!-- kind: web -->

- [ ] **[R-F5] Plain-English summary of the worksheet's progression**
  - **Problem:** Teachers (and substitutes) should see what the worksheet is meant to do, e.g. "Warm-up on combining like terms, then two-step equations ramping from integers to fractions, ending with one challenge problem."
  - **Scope:** Deterministic templated summary built from the progressive plan (`lib/progressive.ts` phases, topics, D ramp). No LLM required.
  - **Acceptance criteria:** Function plus unit tests on three representative plans. The summary appears in the editor and optionally on the teacher copy.
  <!-- kind: web -->

- [ ] **[R-F8] Multiple versions (Form A / Form B) of the same worksheet**
  - **Problem:** For quizzes and tests, teachers need versions with the same skills and difficulty but different numbers.
  - **Scope:** "Make another version" action that regenerates every question with a new seed while keeping each question's `type_id`, settings, and D. Versions are labeled (Form A, B, …) and print with separate answer keys.
  - **Acceptance criteria:** Tests confirm the versions share `type_id` and D per position, prompts differ, and no version repeats another's prompt.
  <!-- kind: web -->

### R-B: Question correctness, taxonomy and quality

- [ ] **[R-B0] Independently verify answer keys (harness plus one family)**
  - **Problem:** A single wrong answer key costs teacher trust. Today the answer comes from the same generator that wrote the question.
  - **Scope:** Add a generic `question_engine/quality/verify_answers.py` harness that re-solves a question independently (e.g., SymPy for algebraic families) and compares the result with the key. Implement verifiers for linear equations and quadratic factoring first. The harness reports `unverified` for types without a verifier, plus a coverage count (e.g., "verified: 20/601 types").
  - **Acceptance criteria:**
    - A test generates each verified type across `D = 0, 5, 10, 15, 20, 25` (multiple seeds) with zero mismatches.
    - A deliberately corrupted answer key is caught.
    - Coverage is printed by the test or a script.
    - Include a `sample-types` comment for the verified `type_id`s.
  <!-- kind: generation -->

- [ ] **[R-B1] Add a generic `variant_tags` metadata contract and tag calculus limit questions**
  - **Problem:** Question types aren't described specifically enough to test quality or let teachers filter, e.g. "limit requiring L'Hôpital, trig over polynomial, 0/0 form."
  - **Scope:** Add `variant_tags: list[str]` to the typed metadata in `question_engine/core/metadata.py` (optional for all types, so every topic can adopt it) and document the tag vocabulary convention in `question_engine/FRAMEWORK.md`. Populate tags for the calculus limit generators only. Add a coverage count of tagged types.
  - **Acceptance criteria:**
    - Limit questions carry tags drawn from a documented vocabulary (e.g., `form_0_over_0`, `form_inf_over_inf`, `requires_lhopital`, `requires_conjugate`, `requires_factoring`, `trig_numerator`, `polynomial_denominator`, `radical_plus_polynomial`).
    - A test generates limits across `D = 0, 5, 10, 15, 20, 25` (multiple seeds) and checks that the tags agree with the generated expression's structure (e.g., `requires_lhopital` questions really are indeterminate after direct substitution).
    - Untagged types keep working unchanged.
    - Include `<!-- sample-types: calc_limits_by_direct_evaluation, calc_limits_at_removable_discontinuities, calc_limits_at_infinity, calc_app_diff_lhopitals_rule -->` in the draft PR description (add any other limit `type_id`s touched).
  <!-- kind: generation -->

- [ ] **[R-B2] Tag hanger-diagram and quadratic-factoring questions with variant tags**
  - **Problem:** Two more high-traffic families need specific descriptions, e.g. "hanger diagram with expressions on both sides showing an inequality" and "quadratic with `a ≠ 1`."
  - **Scope:** Hanger-diagram generators and quadratic factoring generators only, using the R-B1 contract.
  - **Acceptance criteria:**
    - Hanger tags include `expressions_both_sides`, `variable_one_side`, `shows_inequality`, `shows_equality`, `negative_values`. Factoring tags include `a_eq_1`, `a_ne_1`, `gcf_first`, `difference_of_squares`, `perfect_square`, `prime`.
    - A structural test verifies the tags against the generated objects across `D = 0–25`.
    - Include a `sample-types` comment listing the affected `type_id`s.
  <!-- kind: generation -->

- [ ] **[R-B3] Honor `include_variants` / `exclude_variants` settings in generation for all topics**
  - **Problem:** Teachers need to exclude specific subtopics, e.g. no `a ≠ 1` quadratics where factoring is only incidental (simplifying rationals, limit evaluation), or no conjugate limits with a radical + polynomial.
  - **Scope:** One generic mechanism in the settings/resolve path (`question_engine/settings/resolve.py` or the shared generation loop): resample until the generated question's `variant_tags` satisfy the filters, with a bounded retry count. It applies to every type. Types without tags ignore the filter and report `unsupported_variant_filter` in metadata.
  - **Acceptance criteria:**
    - Excluding `a_ne_1` yields only `a = 1` factoring prompts. Excluding `requires_conjugate` removes conjugate limits.
    - Impossible filter combinations fail fast with a clear error instead of looping.
    - The API (`question_engine/api/handler.py`) accepts both settings for any `type_id`.
    - Tests cover the include, exclude, impossible, and unsupported cases.
    - Include a `sample-types` comment for the tagged families.
  <!-- kind: generation -->

- [ ] **[R-B4] Add a formatting linter that runs over every question type**
  - **Problem:** Formatting should be standard unless intentional, but nothing enforces conventions (e.g., `1x`, `+ -`, `\frac{a}{1}`, double negatives, inconsistent instruction phrasing, stray `$`).
  - **Scope:** New `question_engine/quality/format_lint.py` plus one test that runs it on every ready catalog type at `D = 0, 10, 20`. Intentional exceptions go in an explicit allowlist with a reason per entry.
  - **Acceptance criteria:**
    - The linter reports rule ID, `type_id`, `D`, seed, and the offending prompt.
    - The test passes on `main`. Current violations are either fixed or allowlisted with a reason and a follow-up backlog item appended.
    - Rules are documented at the top of the module.
  <!-- kind: generation -->

- [ ] **[R-B5] Add explicit corequisite and extension links between question types**
  - **Problem:** `lib/data/prerequisite-index.json` and `topic_leaves` model prerequisites. Corequisites and extension (next-step) links needed for intro/extension problems are not explicit.
  - **Scope:** Data and validator only. Extend the prerequisite data with `corequisites` and `extensions` edges at `type_id` level and add a validator script and test.
  - **Acceptance criteria:**
    - The validator rejects dangling IDs, self-links, and prerequisite cycles.
    - At least one complete course (e.g., Algebra 1) has corequisite and extension links filled in.
    - `question_engine/progressive.py` exposes a read helper for these edges (no behavior change yet).
  <!-- kind: generation -->

### R-E / R-A: Research and source foundations

- [ ] **[R-E1] Write the pedagogy research foundation that drives spacing, interleaving, and challenge parameters**
  - **Problem:** Progression features (spaced repetition, interleaving slider, challenge cadence, discovery worksheets) need a cited research basis and concrete numeric parameters. Today none is written down.
  - **Scope:** Documentation plus one constants module. No generator behavior changes. A human must verify that every citation is real before merge.
  - **Acceptance criteria:**
    - Add `docs/pedagogy/RESEARCH.md` summarizing, with citations: spacing effect (Cepeda et al. 2006, 2008), interleaved math practice (Rohrer & Taylor 2007; Rohrer, Dedrick & Stershic 2015), retrieval practice (Roediger & Karpicke 2006), desirable difficulties (Bjork & Bjork), cognitive load and worked examples (Sweller; Renkl), expertise reversal (Kalyuga), and productive failure / discovery (Kapur).
    - Each finding ends with a **"Parameter we use"** line (e.g., default review intervals in lessons, max fraction of interleaved questions, challenge-question frequency per week, fade-out of worked examples).
    - Add `question_engine/pedagogy_params.py` exposing those defaults as named constants with docstrings that link back to the doc section, plus a trivial import test.
  <!-- kind: docs -->

- [ ] **[R-A1] Short inventory of additional open question sources and their licenses**
  - **Problem:** OpenStax is the only mined source. Before mining more, we need to know which sources are worth it and what their licenses allow.
  - **Scope:** One short doc, `docs/sources/QUESTION_SOURCES.md`. Focus on curriculum-aligned sources (Illustrative Mathematics, CK-12, EngageNY/Eureka). Give ML datasets (DeepMind `mathematics_dataset`, Hendrycks MATH, GSM8K) one paragraph, since they're competition or word-problem focused and only useful for form comparison.
  - **Acceptance criteria:** A table with license, commercial-use status, courses covered, and allowed use. Non-commercial or share-alike sources are marked "form mining only / do not ship verbatim." Name the single next source recommended for a miner.
  <!-- kind: docs -->

### R-C: Explicit difficulty model (build on the existing effort scorers)

> Effort scorers already exist for all 601 types (`question_engine/ml/effort.py`, `effort_calc.py`, `effort_geo.py`), and forward/inverse models exist in `question_engine/ml/`. Each scorer parses the prompt and adds hand-picked weights (e.g., `4.0 + 3.0 * steps`) and returns a free-form `feats` dict. These items make those factors **standard and explicit**. They don't build a second difficulty system.

- [ ] **[R-C1] Document the existing effort model and define a standard factor schema**
  - **Problem:** Difficulty factors (steps, time, error risk, topic overlap) are buried in per-type scorer code with inconsistent `feats` keys. Nobody can see what drives a question's `D` or how much each factor contributes.
  - **Scope:** Add `docs/DIFFICULTY_MODEL.md` describing how `score_effort` works today and how it maps onto the `0–25` ladder in `QUALITY_RUBRIC.md`. Define standard factors (`steps`, `est_seconds`, `error_risk`, `topic_overlap`, `magnitude`) in a new `question_engine/ml/factors.py` with a `standard_factors(type_id, feats)` adapter that maps existing `feats` keys (e.g., `meaningful_steps`, `steps`) where they exist. Effort values don't change.
  - **Acceptance criteria:** A coverage script reports, for each standard factor, how many of the 601 types provide it. Unit tests cover the adapter on several existing scorers. `error_risk` starts as a documented heuristic (negatives, fractions, distributing a negative) rather than a separate model.
  <!-- kind: generation -->

- [ ] **[R-C2] Make factor contributions explicit for one pilot family (Grade 6 ratios)**
  - **Problem:** Each scorer's weights are ad hoc constants, so the contribution of each factor to `D` isn't explicit.
  - **Scope:** Refactor the Grade 6 ratio scorers (the existing pilot with `scripts/output/ml/g6_ratios.jsonl`) so effort = a documented weighted sum of the R-C1 standard factors, with the weights in one table in `factors.py`. Output effort must stay within a small tolerance of today's values.
  - **Acceptance criteria:** A regression test compares the old and new effort on the pilot dataset (e.g., max |Δ| ≤ 0.5, Pearson r ≥ 0.98). `DIFFICULTY_MODEL.md` shows the per-factor contribution table. A follow-up backlog item is appended for the next family.
  <!-- kind: generation -->

- [ ] **[R-C3] Add estimated solve time per question**
  - **Problem:** The approximate time a question takes must be known, and target-duration worksheets (R-F1) depend on it.
  - **Scope:** Compute `est_seconds` from the standard factors using a documented per-step time table. Extend `question_engine/ml/live_rating.py` / `scripts/live_rating_server.py` to optionally record a human's time-to-solve so the table can be calibrated.
  - **Acceptance criteria:** Every type with `steps` gets `est_seconds`. A test shows `est_seconds` is non-decreasing on average with `D` for the pilot family. Recorded timings are saved in the existing rating format.
  <!-- kind: generation -->

- [ ] **[R-C4] Compute topic overlap from the prerequisite graph**
  - **Problem:** The amount of overlap with other topics should count toward difficulty and toward "hybrid" questions.
  - **Scope:** Derive `topic_overlap` from the skills a question exercises (its own topic plus prerequisite or embedded skills such as factoring inside a limit), using R-B5 edges and R-B1 tags.
  - **Acceptance criteria:** Overlap is documented, bounded in `[0, 1]`, and tested on hand-picked examples: a pure skill scores low, and a limit that needs factoring plus rationalizing scores higher.
  <!-- kind: generation -->

- [ ] **[R-C5] Calibrate factor weights against human ratings**
  - **Problem:** The factor weights must be based on human input where possible.
  - **Scope:** Use the existing hand-rating tools (`scripts/build_hand_rating_set.py`, `question_engine/ml/rating_regressor.py`) to fit the R-C2 weight table, including recorded timings from R-C3, and write a report.
  - **Acceptance criteria:** The fit script outputs the weights, per-factor contribution, and error versus human `D` on a held-out split. `DIFFICULTY_MODEL.md` is updated with the calibrated weights and the date and size of the rating set.
  <!-- kind: generation -->

### R-A: Course sequences, level presets and standards

- [ ] **[R-A2] Add a course-sequence data model with a traditional US sequence**
  - **Problem:** Topic order varies by school. We need presets for the order courses teach topics in.
  - **Scope:** Add a JSON schema and loader for sequences (e.g., `question_engine/curriculum/sequences/*.json`). Each sequence lists ordered courses → units → topic IDs from `lib/curriculum.ts` / the catalogs. Ship one sequence: traditional Algebra 1 → Geometry → Algebra 2 → Precalculus → Calculus.
  - **Acceptance criteria:**
    - A validator test confirms every referenced topic ID exists and no topic appears twice within one course.
    - Loader API: `get_sequence(id)` and `list_sequences()`.
  <!-- kind: generation -->

- [ ] **[R-A3] Add a Common Core Grade 6–8 sequence and one accelerated pathway**
  - **Problem:** Middle schools follow Common Core ordering, and many schools offer a compacted or accelerated track.
  - **Scope:** Data files only, using the R-A2 schema: Common Core Grade 6–8 and compacted Grade 7/8 + Algebra 1. Add other pathways (Integrated Math, combined Algebra 2/Precalculus) later, only when users ask for them.
  - **Acceptance criteria:** The R-A2 validator passes. Each file names its source (e.g., state framework or publisher scope-and-sequence).
  <!-- kind: generation -->

- [ ] **[R-A4] Add course-level presets (core / standard / honors) for Algebra 1**
  - **Problem:** The course level should set which topics and subtopics are included by default and at what difficulty. (AP is a separate course, e.g. AP Calculus AB/BC, not a level.)
  - **Scope:** Schema plus Algebra 1 data. Each level maps topic IDs (and optionally variant tags from R-B) to included/excluded and a `d_min`/`d_max` range.
  - **Acceptance criteria:** The validator checks IDs and D ranges (`0–25`, `d_min ≤ d_max`). The doc explains how levels compose with sequences. A test confirms honors includes everything in standard.
  <!-- kind: generation -->

- [ ] **[R-A5] Pre-populate the topic picker from a chosen sequence and level preset**
  - **Problem:** Teachers should be able to start from "Algebra 1, Honors" instead of hand-picking topics.
  - **Scope:** Front end only. Add sequence and level selects to `components/CurriculumTopicPicker.tsx` / `lib/curriculum-picker.ts` that pre-check topics and set difficulty ranges. Manual edits still win.
  - **Acceptance criteria:** A unit test in `lib/` covers preset → selection mapping. Clearing the preset restores manual selection. `tsc` passes.
  <!-- kind: web -->

- [ ] **[R-A6] Tag topics with standards codes (Common Core first)**
  - **Problem:** Teachers and administrators often need worksheets aligned to standards codes (e.g., `6.RP.A.3`).
  - **Scope:** Data mapping from topic/type IDs to Common Core codes for Grade 6–8 and Algebra 1, shown in the topic picker and optionally printed on the teacher copy.
  - **Acceptance criteria:** A validator checks code format and topic IDs. Coverage is reported per course.
  <!-- kind: generation -->

### R-F: Worksheet length, mixing, solutions and accessibility

- [ ] **[R-F1] Add a target worksheet duration in minutes**
  - **Problem:** Teachers think in class time, not question counts. They should be able to say "this should take 20 minutes."
  - **Scope:** Add a `target_minutes` input to worksheet generation. Fill questions using `est_seconds` (R-C3) where available, with a documented fallback per `D`. Add a class pace setting with non-demeaning labels (e.g., "Building", "Steady", "Accelerating") that scales time estimates approximately linearly with difficulty.
  - **Acceptance criteria:**
    - Generated worksheets land within ±15% of the target on estimated time.
    - A test confirms estimated time scales approximately linearly as the difficulty band rises.
    - The UI shows "≈ N min" for the worksheet and per section.
  <!-- kind: generation -->

- [ ] **[R-F3] Per-section option: stay on topic, or include hybrid questions from other topics**
  - **Problem:** Teachers want some sections strictly on topic and others mixing in prior topics as hybrid questions.
  - **Scope:** Add a `mix_mode: "strict" | "hybrid"` field on `TopicSection`, honored by progressive section building (`question_engine/progressive.py`). Hybrid draws from prerequisite and covered topics via R-B5 edges.
  - **Acceptance criteria:** Tests confirm strict sections contain only the section's own type IDs and hybrid sections include at least one related type. The UI toggle is in the section header.
    - Include a `sample-types` comment for one representative progressive seed.
  <!-- kind: generation -->

- [ ] **[R-F9] Step-by-step worked solutions and hints in the answer key**
  - **Problem:** Answer-only keys don't help students fix mistakes. Teachers want worked solutions, and optional hints.
  - **Scope:** Optional `solution_steps: list[str]` (LaTeX) in question metadata. Generic rendering in the answer key ("Answers only" / "Worked solutions"). Populate it for linear equations first.
  - **Acceptance criteria:** Linear-equation solutions are mathematically consistent (each step is checked with the R-B0 verifier where possible). Types without solutions fall back to answer-only. Include a `sample-types` comment.
  <!-- kind: generation -->

- [ ] **[R-F10] Accessible print options: large print, dyslexia-friendly font, extra spacing**
  - **Problem:** Some students need accommodations (often required by IEP/504 plans).
  - **Scope:** Print/preview options that build on `lib/worksheet-page-layout.ts` (font scale, font family, line spacing), plus a quick "Accessible version" action that produces a copy with those settings.
  - **Acceptance criteria:** Layout tests confirm the options apply and pages still fit without overlaps. Labels describe the format ("Large print"), not the student.
  <!-- kind: web -->

### R-K: Export and integrations

- [ ] **[R-K1] Export a worksheet to Word (.docx) with editable math**
  - **Problem:** Teachers often want to edit a worksheet in Word or Google Docs (Docs imports .docx) before printing.
  - **Scope:** Server- or client-side .docx export with questions, numbering, sections, and a separate answer key, converting LaTeX to Office math (OMML) where possible and falling back to images.
  - **Acceptance criteria:** A test confirms the generated .docx opens (parses) and contains every question and answer in order. A manual check note covers Word and Google Docs import.
  <!-- kind: web -->

- [ ] **[R-K2] Share to Google Classroom**
  - **Problem:** Many teachers distribute work through Google Classroom.
  - **Scope:** "Share to Classroom" button using Google's official share button/API (PDF or link), reusing the existing Google sign-in. No student data is stored.
  - **Acceptance criteria:** It works end to end in a test Classroom (documented manual check). The share is hidden when Google isn't configured.
  <!-- kind: web -->

### R-J: Platform: persistence, accounts, subscriptions, privacy (human-led)

- [ ] **[R-J1] Replace the `.data/*.json` stores with a database behind a storage interface**
  - **Problem:** `lib/worksheet-store.ts` and `lib/subscription-store.ts` persist to local JSON files, which doesn't work on serverless hosting and doesn't scale to classes and history.
  - **Scope:** Introduce a storage interface plus a Postgres implementation (e.g., Neon via the Vercel Marketplace). Keep the JSON implementation for local development and tests. Add a schema migration. No new features.
  - **Acceptance criteria:**
    - Existing worksheet and subscription flows pass `scripts/verify-subscription-store.ts` and the existing tests against both implementations.
    - Environment variables are documented in the README. Secrets are never committed.
  <!-- kind: web --> <!-- human-led -->

- [ ] **[R-J2] Add a second sign-in option and persist users**
  - **Problem:** Only Google sign-in exists, and users aren't stored.
  - **Scope:** Add Microsoft (school accounts) or email magic-link sign-in. Persist user records in the R-J1 database.
  - **Acceptance criteria:** Sign-in, sign-out, and session tests pass for each provider configuration.
  <!-- kind: web --> <!-- human-led -->

- [ ] **[R-J3] Subscription lifecycle: grace period, trial, and one entitlement check**
  - **Problem:** Beyond R-S3's idempotency, entitlement needs to handle failed payments, trials, and cancellations consistently.
  - **Scope:** `app/api/me/entitlement` and related code. A single `hasEntitlement(user)` function used everywhere, a grace period for `past_due`, trial support, and cancel-at-period-end handling.
  - **Acceptance criteria:** Tests replay Stripe fixture sequences (trial → active, payment failed → recovered, payment failed → expired, canceled at period end) and confirm the correct entitlement at each step.
  <!-- kind: web --> <!-- human-led -->

- [ ] **[R-J4] Account page with billing, data export, and account deletion**
  - **Problem:** Teachers need account support: see their plan, manage billing, export their data, and delete their account.
  - **Scope:** New `/account` page using the existing Stripe portal route, a JSON export of the user's worksheets, classes, and history, and account deletion that removes user data and cancels the subscription.
  - **Acceptance criteria:** Export contains every stored record for the user. Deletion leaves no rows tied to the user ID (test). Destructive actions require confirmation.
  <!-- kind: web --> <!-- human-led -->

- [ ] **[R-J5] Privacy policy, terms, and a data inventory with student-data minimization**
  - **Problem:** Proper privacy and data practices are required, especially for school use (FERPA, COPPA, state student-privacy laws).
  - **Scope:** Add `/privacy` and `/terms` pages and `docs/privacy/DATA_INVENTORY.md` listing every stored field, its purpose, retention, and processor (Stripe, auth provider, host). Design rule: classes and bands never store student names or PII.
  - **Acceptance criteria:** The data inventory matches the R-J1 schema (a test or script checks the table and column list against the doc). Footer links to the policy pages. Mark the policy text for human/legal review before launch.
  <!-- kind: web --> <!-- human-led -->

- [ ] **[R-J6] Error monitoring and privacy-respecting usage analytics**
  - **Problem:** Without monitoring, broken generation or checkout goes unnoticed, and there's no data on which features teachers actually use.
  - **Scope:** Server and client error reporting plus cookie-less, aggregate usage events (e.g., Vercel Analytics or similar). No student data, no third-party ad trackers. Listed in the R-J5 data inventory.
  - **Acceptance criteria:** A documented list of the events collected. Tests confirm no PII fields are sent. Analytics can be turned off with an environment flag.
  <!-- kind: web --> <!-- human-led -->

- [ ] **[R-J7] School and district plans: seats, invoices, purchase orders**
  - **Problem:** Schools often pay by purchase order and invoice rather than card, and need to manage several teachers under one plan.
  - **Scope:** Organization entity with seats and an admin role, Stripe invoicing for organization subscriptions, and entitlement through organization membership (via R-J3's `hasEntitlement`).
  - **Acceptance criteria:** Tests cover seat limits, inviting and removing teachers, and entitlement via organization. Invoice flow is checked against Stripe test mode.
  <!-- kind: web --> <!-- human-led -->

- [ ] **[R-J8] Share worksheets and templates with colleagues**
  - **Problem:** Teachers in a department want to reuse each other's worksheets.
  - **Scope:** Share a saved worksheet or template by link or to an organization (R-J7). Recipients get a copy, never edit access to the original.
  - **Acceptance criteria:** Permission tests confirm only intended recipients can open it and that copies are independent.
  <!-- kind: web --> <!-- human-led -->

### R-D: Classes, sections and dynamic progression

- [ ] **[R-D1] Class and Section data model with CRUD API**
  - **Problem:** Dynamic progression needs a Class object (course, sequence, level preset) with Sections and optional student bands.
  - **Scope:** Types in `lib/types.ts`, R-J1 storage tables, and authenticated CRUD routes under `app/api/classes`. Bands are labels only (no student PII). Can import existing saved presets (`lib/worksheet-presets.ts`).
  - **Acceptance criteria:** Route tests for create, read, update, and delete with ownership checks (a user can't read another user's class). `tsc` passes.
  <!-- kind: web -->

- [ ] **[R-D2] Lesson log: record which topics were covered in each lesson**
  - **Problem:** Teachers should be able to say what was covered in class by picking topics from a list.
  - **Scope:** `LessonEntry { class_id, section_id?, date, topic_ids[], variant_excludes[] }` storage plus a quick-entry UI ("What did you cover today?") that reuses the topic picker.
  - **Acceptance criteria:** Entries persist and list in date order. The picker supports topic, subtopic, and variant depth. Tests cover the API.
  <!-- kind: web -->

- [ ] **[R-D3] Link worksheets to a class/section/band and record what they covered**
  - **Problem:** New worksheets must build on the ones generated earlier for the class, section, or band.
  - **Scope:** When a worksheet is saved under a class, store its coverage summary (`type_id`, variant tags, D, count per topic) with optional section and band labels. Add a `GET /api/classes/:id/coverage` endpoint.
  - **Acceptance criteria:** Tests confirm coverage aggregates correctly across multiple worksheets and filters by section and band.
  <!-- kind: web -->

- [ ] **[R-D10] Record how the class did after each worksheet**
  - **Problem:** Worksheets should adapt to how the class is actually progressing, not just to what was covered.
  - **Scope:** After a worksheet, the teacher can mark questions or sections as "struggled / OK / easy" (or enter a rough percent correct per section). No per-student data. Stored with the R-D3 coverage and used by R-D7 to bring weak topics back sooner and adjust D.
  - **Acceptance criteria:** Entry takes ≤ 30 seconds per worksheet in the UI. Tests confirm "struggled" topics are scheduled sooner and at lower D on the next generated worksheet.
  <!-- kind: web -->

- [ ] **[R-D4] Review vs. new-topic vs. blended worksheet modes driven by class history**
  - **Problem:** A teacher should be able to generate a worksheet on already-covered topics, only the new topic, or a blend. (Existing `lesson` / `drill` / `spiral` pairings in `lib/progressive.ts` work from seed topics, not class history.)
  - **Scope:** Add a `mode` input to progressive generation that selects the topic pool from the R-D2 lesson log and R-D3 coverage, building on the existing pairings.
  - **Acceptance criteria:** Tests with synthetic class history: review uses only covered topics, new-topic uses only the latest lesson's topics, and blend follows a documented ratio from `pedagogy_params.py`.
  <!-- kind: generation -->

- [ ] **[R-D5] Interleaving slider: how much the worksheet draws on unrelated topics**
  - **Problem:** Teachers want control over how much a worksheet mixes in unrelated (vs. closely related) topics.
  - **Scope:** One continuous `interleave` parameter (0–1) in `question_engine/progressive.py` that weights topic selection by graph distance (R-B5), plus a UI slider.
  - **Acceptance criteria:** Tests confirm that 0 picks only the seed and its immediate neighbors, and that higher values monotonically increase the share of distant topics. Defaults come from `pedagogy_params.py`.
    - Include a `sample-types` comment for a representative seed.
  <!-- kind: generation -->

- [ ] **[R-D6] Blocked vs. mixed ordering within a topic's question set**
  - **Problem:** Within one topic, teachers may want similar subtopic questions clumped together, or deliberately mixed.
  - **Scope:** Add an `ordering: "blocked" | "mixed"` option per section, using variant tags to group. Applied after D assignment, without breaking the D ramp beyond a documented tolerance.
  - **Acceptance criteria:** Tests confirm blocked groups each variant contiguously and mixed avoids runs longer than 2 of the same variant when possible.
  <!-- kind: generation -->

- [ ] **[R-D7] Band-aware spaced repetition and challenge-question scheduler**
  - **Problem:** Worksheets should bring back earlier topics at research-backed intervals, and add occasional challenge questions over weeks and months, for each band of students separately.
  - **Scope:** A pure scheduler module that, given coverage history (R-D3), class feedback (R-D10), band, and today's date, returns review topics with weights (expanding intervals from `pedagogy_params.py`) plus at most one or two challenge questions per configured period. Wire it into the blend mode from R-D4.
  - **Acceptance criteria:** Unit tests with synthetic histories confirm intervals expand, overdue topics are prioritized, the review share stays within bounds, the challenge cadence cap holds, and two bands with different histories get independent schedules.
  <!-- kind: generation -->

- [ ] **[R-D9] Per-class skill tree with deselection down to sub-subtopics, plus min/max D**
  - **Problem:** Teachers need to say what should or shouldn't appear using a dropdown of all skills, down to subtopic and variant level, and to set min/max difficulty per topic or subtopic.
  - **Scope:** A tree-select component built from curriculum, topic, and variant-tag data, plus per-node `d_min`/`d_max` overrides. Stored on the class and passed to generation as `exclude_variants` (R-B3) and D clamps.
  - **Acceptance criteria:** Tests confirm that deselecting a node excludes it in generation and that D clamps are respected. The tree supports search and keyboard navigation.
  <!-- kind: web -->

- [ ] **[R-D11] School calendar so spacing skips days off**
  - **Problem:** Spaced-repetition intervals should count class days, not calendar days (holidays, breaks, testing weeks).
  - **Scope:** A per-class calendar (meeting days plus excluded dates) used by the R-D7 scheduler.
  - **Acceptance criteria:** Tests confirm intervals skip excluded dates and non-meeting days.
  <!-- kind: web -->

### R-F: Differentiation

- [ ] **[R-F6] Split a worksheet into intro and continuation, or generate tiered versions**
  - **Problem:** One class often needs different levels: an intro worksheet plus a more challenging continuation, or several tiered versions.
  - **Scope:** "Split at difficulty" action (one plan → two worksheets at a D cut) and "Generate N tiers" (same topics, shifted D bands), each tagged with a band label so R-D3 and R-D7 track them separately.
  - **Acceptance criteria:** Tests confirm the split keeps every question exactly once, tiers share topic coverage, and tier D bands are ordered and non-identical.
  <!-- kind: web -->

### R-G: Special worksheet types

- [ ] **[R-G1] Self-checking "riddle decoder" worksheets where answers spell out a joke**
  - **Problem:** Students can check their own work when correct answers decode to a punchline.
  - **Scope:** New worksheet template. Each answer maps to a letter via a printed key, with distractor entries for common wrong answers. Requires distinct answers per letter slot. Supports any numeric-answer type. Design the answer → slot mapping so a later color/pattern variant can reuse it.
  - **Acceptance criteria:** Tests confirm the decode is unambiguous (no two answers share a key entry) and that the worksheet regenerates questions until answers are distinct. Includes a small curated, school-appropriate joke list.
  <!-- kind: generation -->

- [ ] **[R-G3] Self-discovery exploration worksheet for introducing a new topic (exponent rules first)**
  - **Problem:** New topics can be introduced through guided exploration instead of direct instruction.
  - **Scope:** One discovery template for exponent product/quotient rules: expanded-form computations → notice the pattern → state the rule → apply it. Grounded in the R-E1 productive-failure notes.
  - **Acceptance criteria:** The template generates a coherent sequence with prompts and a teacher note. The test checks phase ordering and answer correctness.
    - Include a `sample-types` comment for the exponent `type_id`s.
  <!-- kind: generation -->

- [ ] **[R-G4] Short formats: warm-up, exit ticket, and quiz templates**
  - **Problem:** Teachers need quick formats beyond full worksheets: 3–5 question warm-ups, 1–3 question exit tickets, and quizzes.
  - **Scope:** Templates on top of existing generation (question count, layout, header fields such as name/date/score), with warm-ups defaulting to review via R-D4 once that exists.
  - **Acceptance criteria:** Tests confirm each template's question count and layout. Exit tickets fit on a quarter or half page in print.
  <!-- kind: web -->

### R-H: Word-processor-like UI

- [ ] **[R-H1] UX audit and information architecture for common teacher actions**
  - **Problem:** The UI should feel like a word processor, with common actions easy to reach.
  - **Scope:** Add `docs/ux/IA.md` that lists the top teacher tasks (new worksheet for today, make shorter, add review, answer key, differentiate, export), the current click paths (including the existing per-question menu: easier/harder, settings, regenerate, spacing, remove), and a proposed toolbar and menu layout with wireframes.
  - **Acceptance criteria:** Every listed task reaches ≤ 2 clicks in the proposal. Follow-up implementation items are appended to this backlog.
  <!-- kind: docs -->

- [ ] **[R-H2] Toolbar for common worksheet actions**
  - **Problem:** Actions are scattered across modals, panels, and the per-question menu.
  - **Scope:** A persistent toolbar in `WorksheetGenerator` per the R-H1 layout, wired to existing actions (add section, shorten, answer subset, difficulty, export). Reuse the `QuestionContextMenu` handlers rather than duplicating them.
  - **Acceptance criteria:** Each button calls an existing tested action. Accessible labels and focus order. `tsc` passes.
  <!-- kind: web -->

- [ ] **[R-H3] Undo/redo and keyboard shortcuts for worksheet edits**
  - **Problem:** Word-processor ease of use needs undo/redo and shortcuts.
  - **Scope:** A history stack around `lib/editable-worksheet.ts` operations. Shortcuts: Cmd/Ctrl+Z, Shift+Cmd/Ctrl+Z, regenerate question, delete question.
  - **Acceptance criteria:** Unit tests confirm undo/redo round-trips every edit operation exactly.
  <!-- kind: web -->

- [ ] **[R-H4] Teachers can write or insert their own questions**
  - **Problem:** Teachers often want to add a favorite problem that the generator doesn't produce.
  - **Scope:** "Add custom question" with a LaTeX-aware editor and live KaTeX preview, an optional answer, and placement anywhere in the worksheet. Custom questions are marked and skipped by regenerate.
  - **Acceptance criteria:** Tests confirm custom questions survive regenerate, reorder, shorten, save/load, and print.
  <!-- kind: web -->

- [ ] **[R-H5] First-run onboarding with a sample class and templates**
  - **Problem:** New teachers should reach a useful worksheet in under a minute.
  - **Scope:** A short first-run flow: pick a course and level → see a ready-made sample worksheet → one-click "make it mine." Skippable, shown once.
  - **Acceptance criteria:** Test confirms the flow shows only once per user and can be dismissed. The sample uses real generated questions.
  <!-- kind: web -->

### R-I: Welcome / landing page

- [ ] **[R-I1] Showcase generated questions from every course on the landing page**
  - **Problem:** The welcome page should show off as many topics as possible.
  - **Scope:** Extend `components/LandingPage.tsx` / `lib/landing-demo.ts` with a lazily loaded, rotating showcase of real rendered questions across all courses (pre-generated at build time), limited to a few items on screen at once.
  - **Acceptance criteria:** Every course in the catalog appears in the showcase data (test). No layout shift. Lighthouse performance stays at or above the current score.
  <!-- kind: web -->

- [ ] **[R-I2] Feature manifest so the landing page can add screenshots or demos as features ship**
  - **Problem:** The landing page should grow with the product without becoming cluttered.
  - **Scope:** `lib/landing-features.ts` manifest (title, blurb, asset or interactive demo component, `shipped` flag). The landing page renders a capped number of featured entries.
  - **Acceptance criteria:** The test confirms every manifest asset exists and the cap is enforced. The doc comment explains how to add a feature when it ships.
  <!-- kind: web -->
