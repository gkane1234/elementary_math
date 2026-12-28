# Agent instructions

## Commit requested changes to main

When implementing a requested change, commit and push it to main. Do not open a pull request unless the user explicitly asks for one.

**Exception — open a draft PR instead:** For changes touching authentication, payments/Stripe, database or persistence migrations, privacy/security, CI workflows, or any backlog item marked `human-led`, work on a feature branch and open a **draft pull request** instead of pushing directly to `main` (so CI and Vercel preview checks run and the diff can be reviewed before going live).

## Changes apply to all topics

When the user asks for a change to question generation, previews, worksheets, variety, formatting, or similar behavior, the change applies to ALL topics unless they explicitly name a subset. Do not implement it only for the example they mentioned (for example Grade 6 ratios, or only calculus derivatives).

## Textbook-first archetype migration workflow

Every new Challenge-Graph v2 domain migration MUST start from real textbook/curriculum questions (never by translating legacy generators):

1. Run Stage-1 OpenStax CNXML mining (`scripts/mine_openstax_cnxml.py`) across every relevant OpenStax section (`prealgebra-2e`, `elementary-algebra-2e`, `intermediate-algebra-2e`, `college-algebra-2e`, `precalculus-2e`, and Calculus bundles when present) before writing generators.
2. Inspect all mined examples and learning objectives, cluster them into disjoint atomic `QuestionArchetype` units plus orthogonal `ModifierDef`s, and record every mined section in `DomainPack.mined_sections` (`"book:ch-sec"` tuples) and any intentionally omitted textbook objectives (e.g., calculator decimal rounding) in `DomainPack.deferred_textbook_objectives`.
3. Reconcile against the 615-topic catalog (adding `CCSS:*` archetypes only for standards OpenStax omits, and adding archetype-only topics when OpenStax covers a real skill absent from the legacy catalog).
4. Run `scripts/preview_archetypes.py --sync-sources`, `--catalog --domain all --out ARCHETYPE_CATALOG.md`, `--domain <dom> --calibrate`, `--domain <dom> --audit`, and `pytest`.

