# Disagreement Log

Log of cases where the human overrode Project Improver's quality verdict.
Used to refine `QUALITY_RUBRIC.md` (max 10 criteria) and regression-test every rubric edit.

<!-- Format:
## YYYY-MM-DD — `<type_id>` (D=<value>)
- **Question:** <prompt and answer>
- **Agent verdict:** PASS | FAIL (<brief reason>)
- **Human verdict:** PASS | FAIL
- **Human reason:** <one-sentence reason>
- **Rubric update:** <criterion merged/generalized/replaced, or pending>
-->

## 2026-12-11 — `geo_probability_with_permutations_and_combinations` (D=15) [`cal_0004`]
- **Question:** `\text{A jury of 8 is selected at random from 7 men and 7 women. What is the probability of selecting 4 men and 4 women?}` → Answer: `\frac{175}{429}`
- **Agent verdict:** PASS (Independent Reviewer passed PR #48 Round 1 on structural checks and cold answerability without flagging rigid story skeletons or step-cutoff D bands.)
- **Human verdict:** FAIL
- **Human reason:** Rigid story skeletons glued to brittle D step cutoffs (PR #47 & PR #48): D=10 (7 juniors/4 seniors) and D=15 (7 men/7 women) use the exact same hypergeometric formula with slightly larger numbers and renamed nouns, while each band repeats only 1-2 hardcoded story templates (feels like reward hacking the sample D grid). Use overlapping soft D weights across genuinely distinct math structures and decouple surface stories from math skeletons (without smuggling unrelated topics unless hybrid overlap is requested).
- **Rubric update:** Added Criterion 4 (Genuine structural variety & smooth D progression)
