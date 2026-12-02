# Gmath Architecture

Gmath is split into two cooperating layers deployed together on Vercel: a **Next.js 15 / TypeScript** web application and a **Python / FastAPI** question-generation & difficulty-calibration engine.

## System Overview

```mermaid
flowchart LR
    UI["Next.js App (app/, components/)"] -->|POST /api/generate| API["FastAPI Service (backend/main.py)"]
    UI -->|GET /api/question-types| API
    API --> Engine["Question Engine (question_engine/)"]
    Engine --> Catalog["615-Type Curriculum Catalog"]
    Engine --> Gen["Framework & Primitive Generators"]
    Engine --> Diagrams["SVG Diagrams & Coordinate Graphs"]
    Engine --> ML["Effort Scorers & Forward/Inverse Models"]
    UI --> Auth["Auth.js (Google OAuth)"]
    UI --> Stripe["Stripe Checkout & Billing Portal"]
```

## Layers

1. **Web Application (`app/`, `components/`, `lib/`)**
   - **Landing & Gallery (`app/page.tsx`, `app/gallery/`)**: Interactive preset previews and 17 curated worksheet templates across Grade 6 through Calculus.
   - **Worksheet Studio (`app/generate/`, `components/WorksheetGenerator.tsx`)**: Manual topic selection or progressive topic ramps, continuous worksheet difficulty levels (`0–4`), per-question difficulty nudging, KaTeX rendering, programmatic SVG diagrams/graphs, page-break guides, and print-to-PDF layout.
   - **Monetization & Auth (`auth.ts`, `app/api/payments/`, `lib/stripe.ts`)**: Auth.js Google sign-in, watermarked preview gating, Stripe Checkout (single worksheet or subscription), and billing portal.

2. **Python Question Engine (`question_engine/`, `backend/main.py`, `packages/polynomial_core/`)**
   - See [`question_engine/ARCHITECTURE.md`](question_engine/ARCHITECTURE.md) for detailed internals of the framework/primitive hierarchy, catalog metadata, progressive topic planner, and layout engine.
   - **Catalog (`question_engine/catalogs/`)**: 615 problem types spanning 7 courses (Grade 6, Pre-Algebra, Algebra 1, Algebra 2, Geometry, Precalculus, Calculus).
   - **ML Difficulty Calibration (`question_engine/ml/`)**: Every catalog type carries an effort scorer. Forward models predict student effort from generator parameters (`r ≈ 0.91–0.94`), and inverse search selects generator parameters to hit a requested continuous difficulty $D \in [0, 25]$.

3. **Eval-Driven Agentic QA Loop**
   - `BACKLOG.md` tracks scoped single-topic quality improvements with explicit acceptance criteria.
   - `QUALITY_RUBRIC.md` and `DISAGREEMENT_LOG.md` define human-calibrated grading criteria for generated math items.
   - `.github/workflows/pr-verify.yml` runs `pytest`, `tsc --noEmit`, and `scripts/ci_pr_samples.py` to post fresh rendered sample questions directly onto pull requests for review.
