# Gmath — Adaptive Math Worksheet Generator

[![CI](https://github.com/gkane1234/elementary_math/actions/workflows/pr-verify.yml/badge.svg)](https://github.com/gkane1234/elementary_math/actions/workflows/pr-verify.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Gmath** is a full-stack **Next.js + Python/FastAPI** application that generates customizable, print-ready math worksheets across **615 catalog entries** from **Grade 6 through Calculus**, with a **continuous difficulty scale**.

**Live app:** [elementary-math.vercel.app](https://elementary-math.vercel.app) *(migrating to `Gmath_Worksheets`)*

---

## Key Capabilities

- **615 Catalog Entries Across 7 Courses:** Grade 6, Pre-Algebra, Algebra 1, Algebra 2, Geometry, Precalculus, and Calculus—each with deterministic seeding, answer keys, and prerequisite-aware progressive topic ramps.
- **Continuous Difficulty Calibration ($D \in [0, 25]$):** Raising difficulty changes the mathematical structure of the problem (e.g., monic trinomial → non-unit leading coefficient → unsorted multi-step with GCF), and worksheet presets ramp difficulty smoothly across a page.
- **Typeset Math & Programmatic Diagrams:** Client-side KaTeX rendering plus programmatic SVG geometry figures, number lines, tape diagrams, and coordinate graphs—printable directly from the browser with no server-side LaTeX dependency.
- **17 Curated Gallery Examples:** Live-generated sample worksheets at `/gallery` covering single-topic lessons, adjacent-topic reviews, and spiral practice.
- **Production Product Shell:** Auth.js (Google OAuth), watermarked previews, Stripe Checkout (single-worksheet unlock or subscription), and Stripe Customer Portal.
  
---

## Contributing

Start with [PROJECT.md](PROJECT.md) for the curriculum goals and vocabulary, [AGENTS.md](AGENTS.md) for task routing, and the [project map](docs/index.md) for guides and tooling. After Python setup, run `python scripts/project_context.py` for the current curriculum handoff and registry summary.

Catalog IDs group practice for the worksheet app. The [blueprint workflow](docs/curriculum/blueprint-guide.md) identifies distinct solving strategies from curriculum evidence, including skills missing from those IDs. The [evaluation workflow](docs/evaluation/evaluation-guide.md) separates deterministic verification, independent judging and human feedback.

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

Use Python 3.12 and Node 22 as in CI. Run the Python question-engine API and the Next.js frontend in two terminals. Stop the development server before a production build because both use `.next/`.

### Terminal 1 — Python Question Engine
```bash
python -m pip install -r requirements.txt pytest
# macOS / Linux:
PYTHONPATH=. python3 -m question_engine.dev_server
# Windows PowerShell:
# $env:PYTHONPATH='.'; python -m question_engine.dev_server
```

### Terminal 2 — Next.js Frontend
```bash
npm ci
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
