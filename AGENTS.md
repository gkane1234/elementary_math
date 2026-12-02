# Agent instructions

## Commit requested changes to main

When implementing a requested change, commit and push it to main. Do not open a pull request unless the user explicitly asks for one.

**Exception — open a draft PR instead:** For changes touching authentication, payments/Stripe, database or persistence migrations, privacy/security, CI workflows, or any backlog item marked `human-led`, work on a feature branch and open a **draft pull request** instead of pushing directly to `main` (so CI and Vercel preview checks run and the diff can be reviewed before going live).

## Changes apply to all topics

When the user asks for a change to question generation, previews, worksheets, variety, formatting, or similar behavior, the change applies to ALL topics unless they explicitly name a subset. Do not implement it only for the example they mentioned (for example Grade 6 ratios, or only calculus derivatives).
