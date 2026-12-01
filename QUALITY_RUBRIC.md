# Quality Rubric

Criteria used by Project Improver's quality judge when grading generated sample questions.

**Rules:**
- **Hard cap:** at most 10 criteria.
- Every criterion added or updated after seeding must cite the disagreement case (date + question) in `DISAGREEMENT_LOG.md` that motivated it.
- Every rubric edit requires human approval before being committed.

---

## Criteria

1. **Difficulty matches stated value:** Difficulty matches the question's stated value on this ladder: `0` = very easy / minimal time; `5` = standard simple; `10` = more involved, maybe an extra trick; `15` = clearly more work; `20` = hard, awkward extras; `25` = mean-to-assign-five-examples level (fluid). A question claiming `5` that needs `15`-level work fails. *(Seed criterion)*
2. **Textbook familiarity:** Questions look like textbook questions for similar material, especially at low difficulties — familiar formats and phrasing, no novelty for novelty's sake. *(Seed criterion)*
3. **Prerequisite boundaries:** Questions contain no extra topics and require no non-prerequisite skills beyond what the target audience has been taught. *(Seed criterion)*
