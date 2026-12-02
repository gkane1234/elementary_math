# Gmath — Adaptive Math Worksheet Generator

[![CI](https://github.com/gkane1234/elementary_math/actions/workflows/pr-verify.yml/badge.svg)](https://github.com/gkane1234/elementary_math/actions/workflows/pr-verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Gmath** is a full-stack **Next.js + Python/FastAPI** application that generates customizable, print-ready math worksheets across **615 problem types** from **Grade 6 through Calculus**, with a **continuous difficulty scale ($D \in [0, 25]$)** calibrated by machine-learning effort models ($r \approx 0.91\text{–}0.94$).

**Live app:** [elementary-math.vercel.app](https://elementary-math.vercel.app) *(migrating to `Gmath_Worksheets`)*

---

## Key Capabilities

- **615 Problem Types Across 7 Courses:** Grade 6, Pre-Algebra, Algebra 1, Algebra 2, Geometry, Precalculus, and Calculus—each with deterministic seeding, answer keys, and prerequisite-aware progressive topic ramps.
- **Continuous Difficulty Calibration ($D \in [0, 25]$):** Raising difficulty changes the mathematical structure of the problem (e.g., monic trinomial → non-unit leading coefficient → unsorted multi-step with GCF), and worksheet presets ramp difficulty smoothly across a page.
- **Typeset Math & Programmatic Diagrams:** Client-side KaTeX rendering plus programmatic SVG geometry figures, number lines, tape diagrams, and coordinate graphs—printable directly from the browser with no server-side LaTeX dependency.
- **17 Curated Gallery Examples:** Live-generated sample worksheets at `/gallery` covering single-topic lessons, adjacent-topic reviews, and spiral practice.
- **Production Product Shell:** Auth.js (Google OAuth), watermarked previews, Stripe Checkout (single-worksheet unlock or subscription), and Stripe Customer Portal.

---

## ML Difficulty Calibration

Rather than hand-labeling every question as "easy / medium / hard," Gmath models student effort continuously:

```mermaid
flowchart LR
    A["Curriculum Catalog (615 types)"] --> B["Parameterized Generation"]
    B --> C["Effort Scorers"]
    C --> D["Labeled Exports"]
    D --> E["Forward Effort Model (r ≈ 0.91–0.94)"]
    E --> F["Inverse Parameter Search for Target D"]
```

| Course | Labeled export | Forward-model Pearson $r$ |
| --- | --- | ---: |
| Algebra 1 | 73 types, 6,570 rows | `≈ 0.91` |
| Algebra 2 | 145 types, 13,050 rows | `≈ 0.91` |
| Precalculus | 93 types, 8,370 rows | `≈ 0.94` |
| Calculus | 64 types, 5,760 rows | `≈ 0.93` |

---

## Eval-Driven Agentic QA Workflow

Maintaining mathematical accuracy and pedagogical quality across 615 generators requires more than unit tests alone. Gmath includes a structured human-in-the-loop agentic improvement loop:

- **[`BACKLOG.md`](BACKLOG.md)** — Scoped, acceptance-criteria-driven tickets (`agent/<slug>`) targeting specific generator and difficulty-ramp issues.
- **[`QUALITY_RUBRIC.md`](QUALITY_RUBRIC.md)** & **[`DISAGREEMENT_LOG.md`](DISAGREEMENT_LOG.md)** — Explicit grading criteria (difficulty fidelity, textbook familiarity, prerequisite boundaries) refined from human review overrides.
- **[`AGENTS.md`](AGENTS.md)** & **[`.github/workflows/pr-verify.yml`](.github/workflows/pr-verify.yml)** — Automated CI running `pytest` (100+ test modules), `tsc --noEmit`, and `scripts/ci_pr_samples.py`, which automatically posts fresh generated sample problems for modified `type_id`s directly onto pull requests.

---

## Repository Structure

```text
├── app/                     # Next.js 15 App Router pages & API routes (auth, Stripe, gallery, generator)
├── components/              # Worksheet studio, KaTeX prompts, SVG diagram/graph renderers
├── lib/                     # Difficulty ramps, gallery config loaders, Stripe/entitlement helpers
├── backend/main.py          # FastAPI service entrypoint for Vercel Python runtime
├── question_engine/         # 615-type Python generation engine, ML effort models, diagrams, pytest suite
├── packages/polynomial_core/# Symbolic polynomial core library & unit tests
├── config/                  # Curated worksheet gallery definitions (17 presets)
├── ARCHITECTURE.md          # High-level system architecture (see also question_engine/ARCHITECTURE.md)
└── BACKLOG.md / QUALITY_RUBRIC.md / AGENTS.md
```

---

## Local Development

Run the Python question-engine API and the Next.js frontend in two terminals:

### Terminal 1 — Python Question Engine
```bash
pip install -r requirements.txt
# macOS / Linux:
PYTHONPATH=. python3 -m question_engine.dev_server
# Windows PowerShell:
# $env:PYTHONPATH='.'; python -m question_engine.dev_server
```

### Terminal 2 — Next.js Frontend
```bash
npm install
npm run dev
# Open http://localhost:3000
```

### Running Tests & Typecheck
```bash
# Python test suite (question_engine + polynomial_core)
PYTHONPATH=. pytest question_engine/tests packages/polynomial_core/tests -q

# TypeScript typecheck & production build
npm run typecheck
npm run build
```

---

## License

[MIT](LICENSE)
