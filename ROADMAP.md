# Product Roadmap: The Ultimate Teacher's Helper

For curriculum discovery, follow the [project sequence](PROJECT.md) and [current handoff](docs/work/next.json). This roadmap orders product work only.

This is the long-term product vision for elementary_math. Actionable, small-scoped work items live in
[BACKLOG.md](BACKLOG.md) under **Roadmap**, tagged with IDs like `[R-B3]` that map to the epics below.
Project Improver works those items one at a time, in order, after the existing question-fix items.

> When an epic is too large for one localized change, split it into more `[R-xN]` backlog items.
> Don't implement it as one big rewrite.

---

## North star

A teacher says what was covered in class. The app produces solid, well-paced worksheets for that class
(or each section or band of students). Those worksheets build on everything generated before, use
research-backed spacing and interleaving, and can be adjusted as easily as a document in a word processor.

## Guiding principles

1. **Automate the curriculum.** Topics, order, and question forms come from open sources (OpenStax
   first) rather than hand-entry.
2. **Solid questions only.** Many generated questions are uninteresting, too hard, or awkward. A few
   are good, and fewer still really help students learn. Generation has to be both dynamic and good
   at a specified difficulty.
3. **Explicit, measurable difficulty.** Difficulty is built from known, documented factors weighted
   by research and human ratings, not intuition.
4. **Teacher-first UX.** Common actions take one or two clicks. The editor feels like a word processor.
5. **Respect for students.** Pace and ability settings use non-demeaning language. The product never
   needs student PII.
6. **Changes apply to all topics** (see [AGENTS.md](AGENTS.md)). Build mechanisms generically, then
   extend coverage one family at a time.

---

## Already built

See the [architecture](ARCHITECTURE.md) and [project map](docs/index.md) for file-level detail. Highlights, mapped to the epics below:

| Already built | Related epic |
|---|---|
| 601 question types from Grade 6 to Calculus, all with a continuous difficulty `D` (0–25) | R-B, R-C |
| Effort scorers for all 601 types (`question_engine/ml/effort*.py`) plus forward/inverse difficulty models | R-C |
| OpenStax Stage-1 mining (7 books), prerequisite graph, curriculum topic picker | R-A, R-B |
| Progressive worksheets (`lesson` / `drill` / `spiral` pairings, D ramp, Level 0–4 presets) | R-D |
| Per-question menu: easier/harder, edit settings, regenerate, spacing, remove | R-H |
| Answer key, print-to-PDF, page-fit layout, multiple choice, preview watermark | R-F |
| Saved worksheet presets (stored in the browser) | R-D |
| Worksheet gallery and landing-page demo | R-I |
| Google sign-in, Stripe pay-per-PDF, subscription and billing portal (stored in JSON files) | R-J |

---

## Epics

### R-S: Security hardening (first)
- Production must refuse to run with the fallback auth secret.
- Debug routes are local-only.
- The Stripe webhook is idempotent and order-safe.
- Public write endpoints have request size limits.

### R-A: Curriculum sources and course presets
- Mine topics and question forms from OpenStax (already started: `scripts/mine_openstax_*.py`,
  `question_engine/frameworks/primitives/openstax_form_catalogs/`).
- Add other open sources of questions, including ML datasets such as DeepMind `mathematics_dataset`,
  Hendrycks MATH, GSM8K, and Illustrative Mathematics. Every source gets a license review.
- Model the topic orders different schools use (traditional Algebra 1 → Geometry → Algebra 2,
  Integrated Math I/II/III, Common Core 6–8). Allow presets for accelerated or combined courses
  (compacted Grade 7/8 + Algebra 1, combined Algebra 2/Precalculus).
- Course-level presets (core, standard, honors) control which topics and subtopics are
  included by default and their difficulty ranges. AP is a separate course (e.g. AP Calculus
  AB/BC), not a level.
- Topics are tagged with standards codes (Common Core first).
- *Cut back:* ML datasets (MATH, GSM8K) are only for form comparison, and the only extra
  sequences built are the ones teachers ask for.

### R-B: Question correctness, taxonomy and quality
- **Answer keys are verified independently** (a separate solver re-checks each answer), with
  coverage tracked across all types.
- Every question type is described **very specifically** with variant tags. Examples:
  - *A limit that needs L'Hôpital's rule, is a quotient of a trig function and a polynomial, and is
    in 0/0 indeterminate form.*
  - *A hanger diagram with algebraic expressions on both sides that shows an inequality.*
- Formatting follows the standard unless a deviation is intentional, and an automated linter checks this.
- Prerequisite, corequisite, and extension links between question types are explicit. A worksheet
  can then add introductory (prerequisite) or extension problems.
- Teachers can include or exclude specific variants. Examples: no `a ≠ 1` quadratics when factoring
  is only a means to an end (simplifying rationals, limit evaluation), or no conjugate limits that
  combine a radical expression with a polynomial.

### R-C: Explicit difficulty model
For every question, the following must be known:
- the **number of steps** to solve it;
- the **approximate time** it takes;
- the **likelihood of errors**;
- the **amount of overlap** with other topics.

How much each factor contributes to the overall difficulty metric must be explicit and documented.
Weights come from research and from human ratings (`scripts/build_hand_rating_set.py`,
`scripts/live_rating_server.py`, `question_engine/ml/`) wherever possible.

**Build on what exists.** Effort scorers already cover all 601 types, but each one uses hand-picked
constants and its own `feats` keys. The plan is to:
1. document the current model;
2. define standard factors with an adapter over the existing `feats`;
3. refactor one pilot family (Grade 6 ratios) into an explicit weighted sum, without changing its
   values;
4. add time estimates and topic overlap;
5. calibrate the weights against human ratings.

Error likelihood starts as a documented heuristic, not a separate model.

### R-D: Classes, sections and dynamic progression
- A **Class** object (course, sequence, level preset) with **Sections** and optional **bands** of students.
- A lesson log: the teacher picks the topics covered in each lesson from a list.
- Worksheets are generated from the class's history: what was covered and what earlier worksheets already practiced.
- Worksheet modes: **review** (covered topics only), **new topic** (only the new material), or a blend.
- A slider for how much a worksheet draws on unrelated topics (interleaving).
- Progression control at three levels: across worksheets, within a worksheet, and within one
  topic's question set (similar subtopics clumped together, or deliberately mixed).
- Per-topic and per-subtopic min/max difficulty.
- Feedback on which topics should or shouldn't appear, using a dropdown of all skills that goes down
  to subtopics and sub-subtopics (variants).
- Spaced repetition, plus challenge questions scheduled over weeks or months, tracked per band.
  This is one scheduler.
- **Class feedback after each worksheet** ("struggled / OK / easy" per section, with no
  per-student data). It brings weak topics back sooner and adjusts difficulty.
- A school calendar, so spacing counts class days and skips holidays and testing weeks.

### R-E: Pedagogy research foundation
A strong, cited research basis for spacing, interleaving, retrieval practice, desirable difficulties,
cognitive load and worked examples, and productive failure and discovery learning. It must become
concrete parameters (intervals, mix ratios, challenge cadence) that the generator uses, so the class
gets the long-term benefit without becoming too hard or annoying.

### R-F: Worksheet controls, length and differentiation
- **Target duration in minutes.** It can be tuned to class pace in a non-demeaning way and is
  approximately linear in difficulty.
- Make a worksheet shorter. Make one section longer or shorter.
- Per section: stay strictly on topic, or include other topics in **hybrid** questions.
- Answer keys for a chosen subset (odds, evens, first N, and so on).
- A **plain-English explanation** of what the worksheet's progression is meant to do.
- **Differentiation**: split one worksheet into an intro worksheet and a more challenging
  continuation, or generate several tiered versions for one class. Track what each band has covered
  so spaced repetition works per band.
- **Multiple versions** (Form A/B) with the same skills and difficulty but different numbers.
- **Step-by-step worked solutions** and hints in the answer key.
- **Accessible print options**: large print, a dyslexia-friendly font, extra spacing.

### R-G: Special worksheet types
- **Self-checking** worksheets: the answers spell out a joke or punchline, or fill in a geometric or
  color pattern, so students can catch their own errors.
- **Self-discovery** worksheets that introduce a new topic through guided exploration.
- **Short formats**: warm-ups, exit tickets, quizzes.
- *Cut back:* color-by-number / pattern worksheets become a later variant of the riddle decoder
  instead of a separate feature.

### R-H: Word-processor-like UI
- A layout designed with care: a toolbar for common actions, direct manipulation of sections and
  questions, undo/redo, and keyboard shortcuts.
- Common teacher actions are easy to find ("What did you cover today?", "Make it shorter", "Answer key: odds").
- Teachers can write or insert their own questions.
- First-run onboarding with a sample class and templates.

### R-K: Export and integrations
- Export to Word (.docx) with editable math. Google Docs imports .docx.
- Share to Google Classroom.

### R-I: Welcome / landing page
- A detailed, polished welcome page that advertises the product and shows as many topics as possible.
- As features ship, it updates to include screenshots or interactive demos, without getting cluttered.

### R-J: Accounts, subscription, privacy
- A robust subscription system with proper authentication and account support.
- Proper privacy and data practices (FERPA/COPPA-aware, no student PII required, data export and deletion).
- Production-grade persistence. Today `lib/worksheet-store.ts` and `lib/subscription-store.ts` use
  `.data/*.json` files.
- School and district plans (seats, invoices, purchase orders), plus sharing worksheets with
  colleagues.
- Error monitoring and privacy-respecting usage analytics.
- These items are **human-led**: an agent drafts the change, and a human reviews it line by line.

---

## Suggested build order

Backlog order: **security (R-S) → original question fixes → quick wins** (answer subset,
shorten, progression summary, Form A/B) **→ foundations → platform → classes → extras.**

```mermaid
flowchart LR
    S["R-S Security"] --> Q["Quick wins"]
    Q --> B
    Q --> E
    E["R-E Research"] --> C["R-C Difficulty model"]
    B["R-B Taxonomy and quality"] --> C
    A["R-A Curriculum presets"] --> D
    J1["R-J Database and accounts"] --> D["R-D Classes and progression"]
    C --> F["R-F Length and differentiation"]
    D --> F
    B --> D
    F --> G["R-G Special worksheets"]
    F --> H["R-H Word-processor UI"]
    H --> I["R-I Landing page"]
    F --> K["R-K Export and integrations"]
    J1 --> J2["R-J Subscription and privacy polish"]
```
