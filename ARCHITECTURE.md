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
    Engine --> Arch["Archetype registry and solution scoring"]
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
   - **Question generation** — [The handler](question_engine/api/handler.py) selects a framework or registered archetype path per type and settings. [Challenge-Graph scoring](docs/generation/difficulty-model.md) models work at a learner stage. The experimental effort scorers and forward/inverse models in `question_engine/ml/` are separate.
   - **Curriculum discovery** — [Domain packs](question_engine/archetypes/) describe strategies and edges. Spec-only entries support planning without changing default generation. The dev explorer consumes the catalog API.

3. **Offline quality and curriculum work**
   - [Project map](docs/index.md) lists authoring, QA, human review, legacy integrations and the artifacts each produces.
   - [Evaluation](docs/evaluation/evaluation-guide.md) runs separately from worksheet serving. A worksheet request requires no external judge.
   - [CI](.github/workflows/pr-verify.yml) runs Python tests, typechecking, web tests and a production build. Include the sample marker described in [BACKLOG.md](BACKLOG.md) on generation PRs so CI can render affected examples.
