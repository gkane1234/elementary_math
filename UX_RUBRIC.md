# UX & Security Rubric

Criteria used by Project Improver's independent reviewer when grading website, UI, API, auth, payment, and privacy items (`<!-- kind: web -->`).

**Rules:**
- **Hard cap:** at most **10 criteria**.
- Every criterion added or updated after seeding must cite the disagreement case (date + item/screenshot) in `DISAGREEMENT_LOG.md` that motivated it.
- Every rubric edit requires human approval before being committed.

---

## Criteria

1. **Reachability (≤ 2 clicks):** Common teacher actions take at most 2 clicks from the workspace. *(Seed criterion)*
2. **Keyboard & accessibility:** New interactive controls have accessible labels, logical focus order, and keyboard support. *(Seed criterion)*
3. **No visual or print regressions:** Existing layouts, KaTeX rendering, and print-to-PDF formatting remain intact. *(Seed criterion)*
4. **API input safety & auth:** Endpoints validate types/sizes, enforce auth and ownership where required, and return clear 4xx responses. *(Seed criterion)*
5. **Secrets & config fail closed:** No committed secrets, no production fallback credentials, and dev-only routes are gated off outside local development. *(Seed criterion)*
6. **Non-demeaning language & zero student PII:** Pace and ability labels respect students; no student PII is collected or stored. *(Seed criterion)*
