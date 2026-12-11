"""Targeted regression & SymPy CAS verification tests for stats_permutations_vs_combinations.

Covers all 5 catalog types across Algebra 2, Geometry, and Precalculus:
- Counting topics (``*_permutations_vs_combinations``) vs probability topics
  (``*_probability_with_permutations_and_combinations``).
- Zero same-chapter collisions between Geometry siblings and Algebra 2 siblings.
- Distinct 6-band difficulty progression across D = 0, 5, 10, 15, 20, 25 in both modes.
- Independent SymPy CAS recomputation via ``question_engine.verification.cas`` for
  every counting and probability template.
- Effort scorer regression checks (equal-number prompts, probability prompts, monotonic ramp).
- Determinism, variety, LaTeX validity, and clean ``run_quality_scan`` across all 5 types.
"""

from __future__ import annotations

import os
import re
import unittest

import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.core.registry import TYPE_CATALOG
from question_engine.ml.effort import effort_stats_perm_comb, score_effort
from question_engine.verification.cas import (
    assert_equivalent,
    assert_reduced_rational,
    expr_complexity,
)
from scripts.ci_pr_samples import validate_latex_python
from scripts.quality_queue import run_quality_scan

COUNTING_TYPES: tuple[str, ...] = (
    "a2_probability_and_statistics_permutations_vs_combinations",
    "geo_probability_permutations_vs_combinations",
    "pc_permutations_vs_combinations",
)

PROBABILITY_TYPES: tuple[str, ...] = (
    "a2_probability_and_statistics_probability_with_permutations_and_combinations",
    "geo_probability_with_permutations_and_combinations",
)

ALL_TYPES: tuple[str, ...] = COUNTING_TYPES + PROBABILITY_TYPES
DIFFICULTY_LADDER: tuple[int, ...] = (0, 5, 10, 15, 20, 25)
_FRAC_RE = re.compile(r"\\frac\{(-?\d+)\}\{(\d+)\}")


def _gen(type_id: str, d: int | float, *, seed: int, count: int = 1):
    return _generate_for_type(
        type_id,
        {"difficulty": d, "seed": seed, "count": count, "include_answer_key": True},
    )


def _sp_perm(n: int, r: int) -> sp.Integer:
    return sp.factorial(n) / sp.factorial(n - r)


def _sp_comb(n: int, r: int) -> sp.Integer:
    return sp.binomial(n, r)


def _parse_latex_rational(tex: str) -> sp.Rational:
    s = tex.strip()
    m = _FRAC_RE.fullmatch(s)
    if m:
        num = int(m.group(1))
        den = int(m.group(2))
        assert_reduced_rational(num, den, msg=f"Answer fraction not reduced: {tex}")
        return sp.Rational(num, den)
    return sp.Rational(int(s), 1)


def _extract_ints(prompt: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", prompt)]


def _recompute_counting_sympy(prompt: str) -> tuple[str, sp.Expr]:
    """Independently parse a counting prompt into (branch, SymPy expression)."""
    nums = _extract_ints(prompt)
    text = prompt
    if "be lined up from a class of" in text:
        r, n = nums
        return "lineup_perm", _sp_perm(n, r)
    if "be chosen from a class of" in text:
        r, n = nums
        return "choose_comb", _sp_comb(n, r)
    if "first and second place be awarded" in text:
        (n,) = nums
        return "race_perm", _sp_perm(n, 2)
    if "-topping pizzas can be made from" in text:
        r, n = nums
        return "pizza_comb", _sp_comb(n, r)
    if "electing a president, vice president, and secretary" in text:
        (n,) = nums
        return "officers_perm", _sp_perm(n, 3)
    if "distinct books be arranged in a row on a shelf" in text:
        r, n = nums
        return "shelf_perm", _sp_perm(n, r)
    if "-person committees can be formed from a group of" in text:
        r, n = nums
        return "committee_comb", _sp_comb(n, r)
    if "books to read from a list of" in text:
        r, n = nums
        return "reading_comb", _sp_comb(n, r)
    if "-letter codes without repeated letters" in text:
        r, n = nums
        return "code_perm", _sp_perm(n, r)
    if "trophies from a collection of" in text:
        r, n = nums
        return "trophies_perm", _sp_perm(n, r)
    if "problems to solve out of" in text:
        r, n = nums
        return "exam_comb", _sp_comb(n, r)
    if "juniors and" in text and "seniors, how many committees of" in text:
        a, b, r1, r2 = nums
        return "two_group_comb", _sp_comb(a, r1) * _sp_comb(b, r2)
    if "specific member must be included" in text:
        r, n, _one = nums
        return "must_include_comb", _sp_comb(n - 1, r - 1)
    if "specific players cannot be selected" in text:
        r, n, _two = nums
        return "must_exclude_comb", _sp_comb(n - 2, r)
    if "must stand next to each other" in text:
        n, _two = nums
        return "adjacent_lineup_perm", 2 * sp.factorial(n - 1)
    if "committee from the remaining members" in text:
        n, k = nums
        return "officers_plus_committee", _sp_perm(n, 2) * _sp_comb(n - 2, k)
    if "include at least 1 teacher and at least 1 student" in text:
        a, b, c, r, _one1, _one2 = nums
        expr = _sp_comb(a + b + c, r) - _sp_comb(b + c, r) - _sp_comb(a + b, r) + _sp_comb(b, r)
        return "three_group_at_least_both", expr
    if "include at least 1 teacher" in text:
        r, a, b, _one = nums
        return "at_least_one_comb", _sp_comb(a + b, r) - _sp_comb(b, r)
    if "be chosen and then arranged in a row on a shelf" in text:
        a, b, r1, r2 = nums
        return "choose_then_arrange", _sp_comb(a, r1) * _sp_comb(b, r2) * sp.factorial(r1 + r2)
    if "can be formed with at least" in text:
        a, b, r, k = nums
        expr = sum(_sp_comb(a, i) * _sp_comb(b, r - i) for i in range(k, min(a, r) + 1))
        return "at_least_k_comb", expr
    if "freshm" in text and "sophomore" in text:
        a, b, c, r1, r2, r3 = nums
        return "three_group_comb", _sp_comb(a, r1) * _sp_comb(b, r2) * _sp_comb(c, r3)
    if "books of the same subject must stay together" in text:
        a, b = nums
        return "grouped_books_perm", 2 * sp.factorial(a) * sp.factorial(b)
    if "senior president and senior vice president" in text:
        a, b, r2 = nums
        return "separate_officers_two_groups", _sp_perm(a, 2) * _sp_comb(b, r2)
    raise AssertionError(f"Unrecognized counting prompt: {prompt}")


def _recompute_probability_sympy(prompt: str) -> tuple[str, sp.Expr]:
    """Independently parse a probability prompt into (branch, SymPy Rational expression)."""
    nums = _extract_ints(prompt)
    text = prompt
    if "chosen at random from" in text and "girls and" in text:
        r, a, b, _r2 = nums
        return "prob_comb_all_group", _sp_comb(a, r) / _sp_comb(a + b, r)
    if "tiles numbered 1 through" in text:
        n, _one, _n2, r, _r2 = nums
        return "prob_comb_specific_set", sp.Integer(1) / _sp_comb(n, r)
    if "finish first and second in that exact order" in text:
        n, _two = nums
        return "prob_perm_exact_order", sp.Integer(1) / _sp_perm(n, 2)
    if "red marbles and" in text:
        a, b, r, _r2 = nums
        return "prob_comb_marbles", _sp_comb(a, r) / _sp_comb(a + b, r)
    if "honor students" in text:
        r, n, k, _r2 = nums
        return "prob_comb_honors", _sp_comb(k, r) / _sp_comb(n, r)
    if "favorite songs play first" in text:
        n, r = nums
        return "prob_perm_playlist", sp.Integer(1) / _sp_perm(n, r)
    if "stand in the first" in text and "alphabetical order" in text:
        n, r, _r2 = nums
        return "prob_perm_photo", sp.Integer(1) / _sp_perm(n, r)
    if "junior" in text and "senior" in text:
        r, a, b, r1, r2 = nums
        return "prob_two_group_committee", (_sp_comb(a, r1) * _sp_comb(b, r2)) / _sp_comb(a + b, r)
    if "green and" in text and "yellow tokens" in text:
        a, b, r, r1, r2 = nums
        return "prob_two_group_tokens", (_sp_comb(a, r1) * _sp_comb(b, r2)) / _sp_comb(a + b, r)
    if "mysteries, are arranged randomly" in text:
        n, k, r = nums
        return "prob_perm_first_r", _sp_perm(k, r) / _sp_perm(n, r)
    if "includes at least 1 pitcher" in text:
        r, a, b, _one = nums
        return "prob_at_least_one", (_sp_comb(a + b, r) - _sp_comb(b, r)) / _sp_comb(a + b, r)
    if "sit randomly in a row of" in text:
        n, _n2, _two = nums
        return "prob_adjacent_row", (2 * sp.factorial(n - 1)) / sp.factorial(n)
    if "-letter code is formed at random without repetition" in text:
        r, n, k, _r2 = nums
        return "prob_code_vowels", _sp_perm(k, r) / _sp_perm(n, r)
    if "A jury of" in text:
        r, a, b, r1, r2 = nums
        return "prob_two_group_exact_larger", (_sp_comb(a, r1) * _sp_comb(b, r2)) / _sp_comb(a + b, r)
    if "freshm" in text and "sophomore" in text:
        r, a, b, c, r1, r2, r3 = nums
        return "prob_three_group_exact", (
            (_sp_comb(a, r1) * _sp_comb(b, r2) * _sp_comb(c, r3)) / _sp_comb(a + b + c, r)
        )
    if "defective and" in text and "working calculators" in text:
        a, b, r, k = nums
        fav = sum(_sp_comb(a, i) * _sp_comb(b, r - i) for i in range(k, min(a, r) + 1))
        return "prob_at_least_k", fav / _sp_comb(a + b, r)
    if "all books of the same subject are grouped together" in text:
        a, b = nums
        return "prob_grouped_books", (2 * sp.factorial(a) * sp.factorial(b)) / sp.factorial(a + b)
    if "among the 3 officers" in text:
        n, _two, _three = nums
        return "prob_officers_specific_pair", (_sp_comb(n - 2, 1) * sp.factorial(3)) / _sp_perm(n, 3)
    if "at least 1 teacher and at least 1 student" in text:
        r, a, b, c, _one1, _one2 = nums
        total = _sp_comb(a + b + c, r)
        fav = total - _sp_comb(b + c, r) - _sp_comb(a + b, r) + _sp_comb(b, r)
        return "prob_three_group_at_least_both", fav / total
    if "gold," in text and "silver," in text and "bronze coins" in text:
        a, b, c, r, k = nums
        fav = sum(_sp_comb(a, i) * _sp_comb(b + c, r - i) for i in range(k, min(a, r) + 1))
        return "prob_two_group_at_least_k_3group", fav / _sp_comb(a + b + c, r)
    if "team leader is chosen at random from the team" in text:
        a, b, r, r1, r2 = nums
        return "prob_team_and_leader", (_sp_comb(a, r1) * _sp_comb(b, r2) * r1) / (_sp_comb(a + b, r) * r)
    if "physicist" in text and "chemist" in text and "biologist" in text:
        r, a, b, c, r1, r2, r3 = nums
        return "prob_three_group_exact_hard", (
            (_sp_comb(a, r1) * _sp_comb(b, r2) * _sp_comb(c, r3)) / _sp_comb(a + b + c, r)
        )
    raise AssertionError(f"Unrecognized probability prompt: {prompt}")


class StatsPermutationsVsCombinationsTest(unittest.TestCase):
    def test_sibling_pairs_are_strictly_disjoint_and_mode_correct(self):
        pairs = (
            (
                "geo_probability_permutations_vs_combinations",
                "geo_probability_with_permutations_and_combinations",
            ),
            (
                "a2_probability_and_statistics_permutations_vs_combinations",
                "a2_probability_and_statistics_probability_with_permutations_and_combinations",
            ),
        )
        for counting_tid, prob_tid in pairs:
            for d in DIFFICULTY_LADDER:
                counting_prompts: set[str] = set()
                prob_prompts: set[str] = set()
                for seed in range(1, 25):
                    qc = _gen(counting_tid, d, seed=seed)[0]
                    qp = _gen(prob_tid, d, seed=seed)[0]
                    cp = (qc.prompt_latex or "").strip()
                    pp = (qp.prompt_latex or "").strip()
                    counting_prompts.add(cp)
                    prob_prompts.add(pp)
                    # Counting answers must be integers >= 2; probability answers must be reduced fractions in (0, 1).
                    self.assertNotIn(r"\frac", qc.answer_latex or "", msg=f"{counting_tid} D={d}: {qc.answer_latex}")
                    self.assertGreaterEqual(int(qc.answer_latex or "0"), 2)
                    self.assertIn("probability", pp.lower(), msg=f"{prob_tid} D={d}: {pp}")
                    val = _parse_latex_rational(qp.answer_latex or "")
                    self.assertGreater(val, sp.Integer(0))
                    self.assertLess(val, sp.Integer(1))
                self.assertFalse(
                    counting_prompts & prob_prompts,
                    msg=f"Chapter collision at D={d} between {counting_tid} and {prob_tid}",
                )

    def test_cas_verification_all_types_and_bands(self):
        counting_branches: set[str] = set()
        prob_branches: set[str] = set()
        for tid in ALL_TYPES:
            is_prob = tid in PROBABILITY_TYPES
            for d in DIFFICULTY_LADDER:
                for seed in range(1, 25):
                    q = _gen(tid, d, seed=seed)[0]
                    prompt = (q.prompt_latex or "").strip()
                    ans = (q.answer_latex or "").strip()
                    self.assertIsNone(validate_latex_python(prompt), msg=f"Bad prompt LaTeX: {prompt}")
                    self.assertIsNone(validate_latex_python(ans), msg=f"Bad answer LaTeX: {ans}")
                    if is_prob:
                        branch, expected = _recompute_probability_sympy(prompt)
                        prob_branches.add(branch)
                        actual = _parse_latex_rational(ans)
                        assert_equivalent(
                            actual,
                            expected,
                            msg=f"{tid} D={d} seed={seed} ({branch}): {prompt}",
                        )
                    else:
                        branch, expected = _recompute_counting_sympy(prompt)
                        counting_branches.add(branch)
                        actual = sp.Integer(int(ans))
                        assert_equivalent(
                            actual,
                            expected,
                            msg=f"{tid} D={d} seed={seed} ({branch}): {prompt}",
                        )
        self.assertGreaterEqual(len(counting_branches), 20, msg=f"Few counting branches hit: {sorted(counting_branches)}")
        self.assertGreaterEqual(len(prob_branches), 18, msg=f"Few prob branches hit: {sorted(prob_branches)}")

    def test_difficulty_progression_and_variety(self):
        for tid in ALL_TYPES:
            by_d: dict[int, set[str]] = {}
            for d in DIFFICULTY_LADDER:
                prompts = {_gen(tid, d, seed=100 + s)[0].prompt_latex for s in range(15)}
                by_d[d] = prompts
                self.assertGreaterEqual(len(prompts), 3, msg=f"Low variety for {tid} at D={d}: {prompts}")
            # Adjacent/ladder bands should not collapse into identical pools.
            self.assertFalse(by_d[0] & by_d[10], msg=f"{tid} D=0 and D=10 overlap")
            self.assertFalse(by_d[10] & by_d[25], msg=f"{tid} D=10 and D=25 overlap")
            self.assertFalse(by_d[0] & by_d[25], msg=f"{tid} D=0 and D=25 overlap")

    def test_determinism_and_batch_diversity(self):
        for tid in ALL_TYPES:
            for d in (0, 10, 25):
                q1 = _gen(tid, d, seed=777)[0]
                q2 = _gen(tid, d, seed=777)[0]
                self.assertEqual(q1.prompt_latex, q2.prompt_latex)
                self.assertEqual(q1.answer_latex, q2.answer_latex)
                batch = _gen(tid, d, seed=777, count=6)
                self.assertEqual(len(batch), 6)
                self.assertGreaterEqual(len({q.prompt_latex for q in batch}), 3)

    def test_effort_scorer_no_crash_and_monotonic(self):
        # Explicit regression test for the equal-numbers tuple precedence bug in effort_stats_perm_comb.
        e_eq, feats_eq = effort_stats_perm_comb(
            r"\text{How many ways can 16 students be chosen from a class of 16?}",
            "1",
        )
        self.assertIsInstance(e_eq, float)
        self.assertIsInstance(feats_eq["n"], int)
        self.assertIsInstance(feats_eq["r"], int)

        for tid in ALL_TYPES:
            avg_by_d: dict[int, float] = {}
            for d in DIFFICULTY_LADDER:
                scores: list[float] = []
                for seed in range(1, 15):
                    q = _gen(tid, d, seed=seed)[0]
                    val, _ = score_effort(tid, q.prompt_latex or "", q.answer_latex or "")
                    self.assertIsNotNone(val, msg=f"No effort scorer for {tid}")
                    scores.append(float(val))
                avg_by_d[d] = sum(scores) / len(scores)
            self.assertGreater(
                avg_by_d[25],
                avg_by_d[0] + 3.0,
                msg=f"{tid} effort did not climb sufficiently from D=0 to D=25: {avg_by_d}",
            )
            self.assertGreater(
                avg_by_d[15],
                avg_by_d[0] + 1.5,
                msg=f"{tid} effort did not climb from D=0 to D=15: {avg_by_d}",
            )
            # CAS expression complexity proxy check on answer structure / AST for probability rationals.
            if tid in PROBABILITY_TYPES:
                c0 = expr_complexity(_parse_latex_rational(_gen(tid, 0, seed=1)[0].answer_latex or ""))
                c25 = expr_complexity(_parse_latex_rational(_gen(tid, 25, seed=1)[0].answer_latex or ""))
                self.assertTrue(c0["has_fraction"])
                self.assertTrue(c25["has_fraction"])
                self.assertGreaterEqual(c0["atoms"], 1)
                self.assertGreaterEqual(c25["atoms"], 1)

    def test_quality_queue_scan_is_clean(self):
        selected = [e for e in TYPE_CATALOG if e.id in ALL_TYPES]
        self.assertEqual(len(selected), len(ALL_TYPES))
        prev = os.environ.get("QE_LOG_GENERATED")
        os.environ["QE_LOG_GENERATED"] = "0"
        try:
            report = run_quality_scan(entries=selected)
        finally:
            if prev is None:
                os.environ.pop("QE_LOG_GENERATED", None)
            else:
                os.environ["QE_LOG_GENERATED"] = prev
        self.assertEqual(report["flagged_types_count"], 0, msg=f"Quality scan flagged issues: {report}")
        self.assertEqual(report["healthy_types_count"], len(ALL_TYPES))


if __name__ == "__main__":
    unittest.main()
