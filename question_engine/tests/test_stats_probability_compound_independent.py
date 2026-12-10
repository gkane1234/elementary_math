"""Targeted regression & SymPy CAS verification tests for stats_probability_compound_independent.

Covers all 6 affected catalog types across Algebra 2, Geometry, and Precalculus:
- Symbolic probability topics (non-word-problems) vs narrative word-problem siblings.
- Disjoint same-chapter prompt spaces (zero chapter collisions across D = 0, 5, 10, 15, 20, 25).
- Independent SymPy rational recomputation via ``question_engine.verification.cas`` for
  every symbolic and word-problem branch.
- Difficulty/complexity progression, determinism, variety, and LaTeX/grammar hygiene.
"""

from __future__ import annotations

import os
import re
import unittest

import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.core.registry import TYPE_CATALOG
from question_engine.verification.cas import (
    assert_equivalent,
    assert_reduced_rational,
    expr_complexity,
)
from scripts.ci_pr_samples import validate_latex_python
from scripts.quality_queue import run_quality_scan

SYMBOLIC_TYPES: tuple[str, ...] = (
    "a2_probability_and_statistics_probability_of_independent_and_dependent_events",
    "geo_probability_independent_and_dependent_events",
    "pc_probability_independent_dependent_events",
)

WORD_PROBLEM_TYPES: tuple[str, ...] = (
    "a2_probability_and_statistics_probability_of_independent_and_dependent_events_word_problems",
    "geo_probability_independent_and_dependent_events_word_problems",
    "pc_probability_independent_dependent_events_word_problems",
)

SIBLING_PAIRS: tuple[tuple[str, str], ...] = tuple(zip(SYMBOLIC_TYPES, WORD_PROBLEM_TYPES))
ALL_TYPES: tuple[str, ...] = SYMBOLIC_TYPES + WORD_PROBLEM_TYPES
DIFFICULTY_LADDER: tuple[int, ...] = (0, 5, 10, 15, 20, 25)

_FRAC_RE = re.compile(r"\\frac\{(-?\d+)\}\{(\d+)\}")

_DIE_EVENT_PROBS: dict[str, sp.Rational] = {
    "rolling an even number": sp.Rational(1, 2),
    "rolling an odd number": sp.Rational(1, 2),
    "rolling a number greater than 4": sp.Rational(1, 3),
    "rolling a number less than 3": sp.Rational(1, 3),
    "rolling a 6": sp.Rational(1, 6),
    "rolling a number greater than 2": sp.Rational(2, 3),
    "an even number": sp.Rational(1, 2),
    "an odd number": sp.Rational(1, 2),
    "a number greater than 4": sp.Rational(1, 3),
    "a 5 or 6": sp.Rational(1, 3),
    "a number less than 5": sp.Rational(2, 3),
    "a multiple of 3": sp.Rational(1, 3),
    "a number less than 3": sp.Rational(1, 3),
    "a 3": sp.Rational(1, 6),
    "a number greater than 2": sp.Rational(2, 3),
    "a 1 or 2": sp.Rational(1, 3),
    "a number at most 4": sp.Rational(2, 3),
}


def _gen(type_id: str, d: int | float, *, seed: int, count: int = 1, **extra):
    settings = {
        "difficulty": d,
        "seed": seed,
        "count": count,
        "include_answer_key": True,
        **extra,
    }
    return _generate_for_type(type_id, settings)


def _parse_latex_rational(tex: str) -> sp.Rational:
    s = tex.strip()
    m = re.fullmatch(r"(-?)\\frac\{(\d+)\}\{(\d+)\}", s)
    if m:
        sign = -1 if m.group(1) == "-" else 1
        num = sign * int(m.group(2))
        den = int(m.group(3))
        assert_reduced_rational(num, den, msg=f"Answer fraction not reduced: {tex}")
        return sp.Rational(num, den)
    return sp.Rational(int(s), 1)


def _extract_prompt_rationals(prompt: str) -> list[sp.Rational]:
    out: list[sp.Rational] = []
    for num_s, den_s in _FRAC_RE.findall(prompt):
        num, den = int(num_s), int(den_s)
        assert_reduced_rational(num, den, msg=f"Prompt fraction not reduced: {prompt}")
        out.append(sp.Rational(num, den))
    return out


def _recompute_symbolic_answer(prompt: str) -> tuple[str, sp.Rational, sp.Expr]:
    """Independently parse a symbolic prompt and return (branch, exact Rational, formula AST)."""
    fracs = _extract_prompt_rationals(prompt)
    pa, pb, pc = sp.symbols("pa pb pc", positive=True)

    # Band 1: direct products
    if r"\text{, find } P(A \text{ and } B)." in prompt:
        assert len(fracs) == 2, prompt
        branch = "dep_product" if r"\mid" in prompt else "indep_product"
        return branch, fracs[0] * fracs[1], pa * pb

    # Band 2: inverse independent P(B) from P(A and B)
    if r"P(A \text{ and } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_find_missing", fracs[1] / fracs[0], pb / pa

    # Band 2: conditional P(B | A) or P(A | B) from P(A and B)
    if r"P(A \text{ and } B) = " in prompt and (
        r"\text{, find } P(B \mid A)." in prompt or r"\text{, find } P(A \mid B)." in prompt
    ):
        assert len(fracs) == 2, prompt
        return "dep_find_conditional", fracs[1] / fracs[0], pb / pa

    # Band 2: independent with single complement
    if r"\text{, find } P(A \text{ and not } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_with_complement", fracs[0] * (1 - fracs[1]), pa * (1 - pb)
    if r"\text{, find } P(\text{not } A \text{ and } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_with_complement", (1 - fracs[0]) * fracs[1], (1 - pa) * pb

    # Band 3: 3-event product, 3-event with complement, double complement, chain rule
    if r"\text{, find } P(A \text{ and } B \text{ and } C)." in prompt:
        assert len(fracs) == 3, prompt
        branch = "dep_chain_three" if r"\mid" in prompt else "three_indep_product"
        return branch, fracs[0] * fracs[1] * fracs[2], pa * pb * pc
    if r"\text{, find } P(A \text{ and } B \text{ and not } C)." in prompt:
        assert len(fracs) == 3, prompt
        return "three_indep_complement", fracs[0] * fracs[1] * (1 - fracs[2]), pa * pb * (1 - pc)
    if r"\text{, find } P(\text{not } A \text{ and not } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_neither", (1 - fracs[0]) * (1 - fracs[1]), (1 - pa) * (1 - pb)

    # Band 4: at least one of A, B, or C
    if "at least one of" in prompt:
        assert len(fracs) == 3, prompt
        return (
            "indep_at_least_one_three",
            1 - (1 - fracs[0]) * (1 - fracs[1]) * (1 - fracs[2]),
            1 - (1 - pa) * (1 - pb) * (1 - pc),
        )

    # Band 4: reverse complement for P(B)
    if r"P(\text{not } A \text{ and } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_complement", fracs[1] / (1 - fracs[0]), pb / (1 - pa)
    if r"P(A \text{ and not } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_complement", 1 - fracs[1] / fracs[0], 1 - pb / pa

    # Band 4: reverse independent union for P(B)
    if r"P(A \text{ or } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_union", (fracs[1] - fracs[0]) / (1 - fracs[0]), (pb - pa) / (1 - pa)

    # Band 4: dependent complement conditional P(B | A) from P(A and not B)
    if r"P(A \text{ and not } B) = " in prompt and r"\text{, find } P(B \mid A)." in prompt:
        assert len(fracs) == 2, prompt
        return "dep_complement_conditional", 1 - fracs[1] / fracs[0], 1 - pb / pa

    raise AssertionError(f"Unrecognized symbolic prompt form: {prompt}")


def _recompute_word_problem_answer(prompt: str) -> tuple[str, sp.Rational]:
    """Independently parse a word-problem prompt and recompute (branch, exact Rational)."""
    # 1. Coin + die
    m = re.search(
        r"A fair coin is flipped and a fair die is rolled\. What is the probability of getting (?:heads|tails) and ([^?]+)\?",
        prompt,
    )
    if m:
        return "coin_die", sp.Rational(1, 2) * _DIE_EVENT_PROBS[m.group(1)]

    # 2. Coin + spinner
    m = re.search(r"a spinner with (\d+) equal sections \(numbered 1 to \d+\) is spun", prompt)
    if m:
        return "spinner_coin", sp.Rational(1, 2) * sp.Rational(1, int(m.group(1)))

    # 3. Marbles with replacement (2 colors)
    m = re.search(
        r"A bag has (\d+) red and (\d+) blue marbles\. You draw one marble, replace it, then draw again\. What is the probability of drawing (red|blue) (both times|first and (red|blue) second)\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2))}
        total = counts["red"] + counts["blue"]
        c1 = m.group(3)
        c2 = c1 if m.group(4) == "both times" else m.group(5)
        return "marbles_replace", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total)

    # 4. Marbles without replacement (2 draws, 3 colors)
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. Two marbles are drawn one at a time without replacement\. What is the probability of drawing (red|blue|green) (both times|first and (red|blue|green) second)\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2)), "green": int(m.group(3))}
        total = sum(counts.values())
        c1 = m.group(4)
        c2 = c1 if m.group(5) == "both times" else m.group(6)
        n1 = counts[c1]
        n2 = counts[c2] - (1 if c1 == c2 else 0)
        return "marbles_no_replace", sp.Rational(n1, total) * sp.Rational(n2, total - 1)

    # 5. Two dice
    m = re.search(
        r"Two fair six-sided dice are rolled\. What is the probability of rolling (.+?) on the first die and (.+?) on the second die\?",
        prompt,
    )
    if m:
        return "two_dice", _DIE_EVENT_PROBS[m.group(1)] * _DIE_EVENT_PROBS[m.group(2)]

    # 6. Two cards without replacement
    m = re.search(
        r"Two cards are drawn one at a time without replacement from a standard 52-card deck\. What is the probability of drawing (.+?)\?",
        prompt,
    )
    if m:
        desc = m.group(1)
        if desc in ("two aces", "two kings", "two queens", "two jacks"):
            return "cards_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51)
        if desc in ("two hearts", "two diamonds", "two clubs", "two spades"):
            return "cards_no_replace", sp.Rational(13, 52) * sp.Rational(12, 51)
        if desc == "two face cards":
            return "cards_no_replace", sp.Rational(12, 52) * sp.Rational(11, 51)
        if desc in ("two red cards", "two black cards"):
            return "cards_no_replace", sp.Rational(26, 52) * sp.Rational(25, 51)
        if desc == "a face card first and an ace second":
            return "cards_no_replace", sp.Rational(12, 52) * sp.Rational(4, 51)
        if re.fullmatch(r"(?:an ace|a king|a queen|a jack) first and (?:an ace|a king|a queen|a jack) second", desc):
            return "cards_no_replace", sp.Rational(4, 52) * sp.Rational(4, 51)
        if re.fullmatch(r"(?:a heart|a diamond|a club|a spade) first and (?:a heart|a diamond|a club|a spade) second", desc):
            return "cards_no_replace", sp.Rational(13, 52) * sp.Rational(13, 51)
        raise AssertionError(f"Unrecognized 2-card case: {desc}")

    # 7. Three marbles without replacement (all 3, ordered distinct, or mixed 2+1 / 1+2)
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. Three marbles are drawn in order without replacement\. What is the probability (.+?)\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2)), "green": int(m.group(3))}
        total = sum(counts.values())
        tail = m.group(4)
        m_all = re.fullmatch(r"that all three are (red|blue|green)", tail)
        if m_all:
            n = counts[m_all.group(1)]
            return "three_no_replace", sp.Rational(n, total) * sp.Rational(n - 1, total - 1) * sp.Rational(n - 2, total - 2)
        m_ord = re.fullmatch(r"of drawing (red|blue|green) first, (red|blue|green) second, and (red|blue|green) third", tail)
        if m_ord:
            c1, c2, c3 = m_ord.groups()
            return "three_no_replace", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total - 1) * sp.Rational(counts[c3], total - 2)
        m_21 = re.fullmatch(r"that the first two are (red|blue|green) and the third is (red|blue|green)", tail)
        if m_21:
            c1, c2 = m_21.groups()
            return "three_no_replace_mixed", sp.Rational(counts[c1], total) * sp.Rational(counts[c1] - 1, total - 1) * sp.Rational(counts[c2], total - 2)
        m_12 = re.fullmatch(r"that the first is (red|blue|green) and the last two are (red|blue|green)", tail)
        if m_12:
            c1, c2 = m_12.groups()
            return "three_no_replace_mixed", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total - 1) * sp.Rational(counts[c2] - 1, total - 2)
        raise AssertionError(f"Unrecognized 3-marble case: {tail}")

    # 8. Three-stage independent (coin + die + spinner)
    m = re.search(
        r"an? (\d+)-section spinner \(numbered 1 to \d+\) is spun\. What is the probability of getting (?:heads|tails), rolling (.+?), and spinning (.+?)\?",
        prompt,
    )
    if m:
        sections = int(m.group(1))
        die_p = _DIE_EVENT_PROBS[m.group(2)]
        spin_desc = m.group(3)
        if spin_desc == "a 1":
            spin_p = sp.Rational(1, sections)
        elif spin_desc == "an odd number":
            spin_p = sp.Rational((sections + 1) // 2, sections)
        elif spin_desc == "an even number":
            spin_p = sp.Rational(sections // 2, sections)
        elif spin_desc == "a number at most 2":
            spin_p = sp.Rational(2, sections)
        else:
            raise AssertionError(f"Unrecognized spinner event: {spin_desc}")
        return "three_stage_indep", sp.Rational(1, 2) * die_p * spin_p

    # 9. Real-world free throws (2 shots)
    if "basketball player makes each free throw independently with probability" in prompt and "at least one" not in prompt:
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 1, prompt
        p = fracs[0]
        if "makes both shots" in prompt:
            return "real_world_two_stage", p * p
        if "makes the first shot and misses the second" in prompt or "misses the first shot and makes the second" in prompt:
            return "real_world_two_stage", p * (1 - p)
        raise AssertionError(f"Unrecognized free-throw prompt: {prompt}")

    # 10. Real-world batteries without replacement
    m = re.search(
        r"A box contains (\d+) working batteries and (\d+) dead batteries\. Two batteries are selected one at a time without replacement\. What is the probability that (.+?)\?",
        prompt,
    )
    if m:
        w, d_cnt = int(m.group(1)), int(m.group(2))
        total = w + d_cnt
        tail = m.group(3)
        if tail == "both batteries are working":
            return "real_world_two_stage", sp.Rational(w, total) * sp.Rational(w - 1, total - 1)
        if tail == "both batteries are dead":
            return "real_world_two_stage", sp.Rational(d_cnt, total) * sp.Rational(d_cnt - 1, total - 1)
        if tail in ("the first battery is working and the second is dead", "the first battery is dead and the second is working"):
            return "real_world_two_stage", sp.Rational(w, total) * sp.Rational(d_cnt, total - 1)
        raise AssertionError(f"Unrecognized battery case: {tail}")

    # 11. At least one (die / spinner / archer or free-throw)
    m = re.search(r"A fair six-sided die is rolled (\d+) times\. What is the probability of rolling at least one \d+\?", prompt)
    if m:
        return "at_least_one", 1 - sp.Rational(5, 6) ** int(m.group(1))
    m = re.search(r"A spinner with (\d+) equal sections numbered 1 through \d+ is spun (\d+) times\. What is the probability of landing on \d+ at least once\?", prompt)
    if m:
        sec, trials = int(m.group(1)), int(m.group(2))
        return "at_least_one", 1 - sp.Rational(sec - 1, sec) ** trials
    m = re.search(r"takes (\d+) (?:shots|free throws), what is the probability of (?:hitting the target at least once|making at least one)\?", prompt)
    if m:
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 1, prompt
        return "at_least_one", 1 - (1 - fracs[0]) ** int(m.group(1))

    # 12. Three cards without replacement
    m = re.search(
        r"Three cards are drawn one at a time without replacement from a standard 52-card deck\. What is the probability of drawing (.+?)\?",
        prompt,
    )
    if m:
        desc = m.group(1)
        if desc in ("three hearts", "three diamonds", "three clubs", "three spades"):
            return "three_cards_no_replace", sp.Rational(13, 52) * sp.Rational(12, 51) * sp.Rational(11, 50)
        if desc in ("three aces", "three kings", "three queens", "three jacks"):
            return "three_cards_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51) * sp.Rational(2, 50)
        if desc == "three face cards":
            return "three_cards_no_replace", sp.Rational(12, 52) * sp.Rational(11, 51) * sp.Rational(10, 50)
        if desc in ("three red cards", "three black cards"):
            return "three_cards_no_replace", sp.Rational(26, 52) * sp.Rational(25, 51) * sp.Rational(24, 50)
        if re.fullmatch(r"two (?:aces|kings|queens|jacks) followed by (?:an ace|a king|a queen|a jack)", desc):
            return "three_cards_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51) * sp.Rational(4, 50)
        raise AssertionError(f"Unrecognized 3-card case: {desc}")

    raise AssertionError(f"Unrecognized word-problem prompt form: {prompt}")


class TestStatsProbabilityCompoundIndependent(unittest.TestCase):
    _prev_log: str | None = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._prev_log = os.environ.get("QE_LOG_GENERATED")
        os.environ["QE_LOG_GENERATED"] = "0"

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._prev_log is None:
            os.environ.pop("QE_LOG_GENERATED", None)
        else:
            os.environ["QE_LOG_GENERATED"] = cls._prev_log

    def test_sibling_topics_are_completely_disjoint_across_difficulty_ladder(self) -> None:
        """Symbolic and word-problem siblings in the same chapter never emit overlapping prompts."""
        for sym_tid, wp_tid in SIBLING_PAIRS:
            sym_prompts: set[str] = set()
            wp_prompts: set[str] = set()
            for d in DIFFICULTY_LADDER:
                for seed in range(100, 120):
                    qs_sym = _gen(sym_tid, d, seed=seed)
                    qs_wp = _gen(wp_tid, d, seed=seed)
                    p_sym = (qs_sym[0].prompt_latex or "").strip()
                    p_wp = (qs_wp[0].prompt_latex or "").strip()
                    sym_prompts.add(p_sym)
                    wp_prompts.add(p_wp)
                    self.assertIn("P(", p_sym, f"Symbolic topic {sym_tid} D={d} missing notation: {p_sym}")
                    self.assertNotIn("P(", p_wp, f"Word-problem topic {wp_tid} D={d} leaked symbolic notation: {p_wp}")
            overlap = sym_prompts & wp_prompts
            self.assertEqual(overlap, set(), f"Collision between {sym_tid} and {wp_tid}: {overlap}")

    def test_quality_queue_scan_reports_zero_defects_for_all_six_topics(self) -> None:
        """Live quality_queue scan across D=0,5,6,10,15,20,25 finds zero defects."""
        entries = [e for e in TYPE_CATALOG if e.id in ALL_TYPES]
        self.assertEqual(len(entries), 6)
        report = run_quality_scan(
            entries=entries,
            difficulties=(0, 5, 6, 10, 15, 20, 25),
            num_seeds=6,
            seed_salt="compound-indep-regression",
        )
        self.assertEqual(report["flagged_types_count"], 0, report["topics"])
        self.assertEqual(report["defect_counts"], {})

    def test_symbolic_topics_cas_mathematical_correctness_and_complexity_scaling(self) -> None:
        """Every symbolic prompt across D=0..25 matches exact SymPy recomputation and grows in AST ops."""
        ops_by_d: dict[int, list[int]] = {d: [] for d in DIFFICULTY_LADDER}
        seen_branches: set[str] = set()
        for tid in SYMBOLIC_TYPES:
            for d in DIFFICULTY_LADDER:
                for seed in range(1, 25):
                    q = _gen(tid, d, seed=seed)[0]
                    prompt = (q.prompt_latex or "").strip()
                    answer = (q.answer_latex or "").strip()
                    self.assertIsNone(validate_latex_python(prompt), prompt)
                    self.assertIsNone(validate_latex_python(answer), answer)
                    self.assertNotIn(r"\text{{", prompt)

                    branch, expected_val, formula_expr = _recompute_symbolic_answer(prompt)
                    seen_branches.add(branch)
                    got_val = _parse_latex_rational(answer)
                    assert_equivalent(
                        got_val,
                        expected_val,
                        msg=f"{tid} D={d} seed={seed}: {prompt} -> {answer}",
                    )
                    self.assertGreater(got_val, 0)
                    self.assertLess(got_val, 1)
                    ops_by_d[d].append(expr_complexity(formula_expr)["ops"])

        expected_branches = {
            "indep_product",
            "dep_product",
            "indep_find_missing",
            "dep_find_conditional",
            "indep_with_complement",
            "three_indep_product",
            "three_indep_complement",
            "indep_neither",
            "dep_chain_three",
            "indep_at_least_one_three",
            "indep_reverse_complement",
            "indep_reverse_union",
            "dep_complement_conditional",
        }
        self.assertEqual(seen_branches, expected_branches)

        avg_d0 = sum(ops_by_d[0]) / len(ops_by_d[0])
        avg_d10 = sum(ops_by_d[10]) / len(ops_by_d[10])
        avg_d15 = sum(ops_by_d[15]) / len(ops_by_d[15])
        avg_d25 = sum(ops_by_d[25]) / len(ops_by_d[25])
        self.assertLess(avg_d0, avg_d10)
        self.assertLess(avg_d10, avg_d15)
        self.assertLess(avg_d15, avg_d25)

    def test_word_problem_topics_cas_mathematical_correctness_and_grammar(self) -> None:
        """Every word-problem prompt across D=0..25 matches exact SymPy recomputation with clean grammar."""
        bad_article_re = re.compile(r"\ba\s+(?:8|11|18|ace|even|odd|orange|eight)\b", re.IGNORECASE)
        seen_branches: set[str] = set()
        for tid in WORD_PROBLEM_TYPES:
            for d in DIFFICULTY_LADDER:
                for seed in range(1, 30):
                    q = _gen(tid, d, seed=seed)[0]
                    prompt = (q.prompt_latex or "").strip()
                    answer = (q.answer_latex or "").strip()
                    self.assertIsNone(validate_latex_python(prompt), prompt)
                    self.assertIsNone(validate_latex_python(answer), answer)
                    self.assertNotIn(r"\text{{", prompt)
                    self.assertIsNone(bad_article_re.search(prompt), f"Grammar issue in {prompt}")

                    branch, expected_val = _recompute_word_problem_answer(prompt)
                    seen_branches.add(branch)
                    got_val = _parse_latex_rational(answer)
                    assert_equivalent(
                        got_val,
                        expected_val,
                        msg=f"{tid} D={d} seed={seed}: {prompt} -> {answer}",
                    )
                    self.assertGreater(got_val, 0)
                    self.assertLess(got_val, 1)

        expected_branches = {
            "coin_die",
            "spinner_coin",
            "marbles_replace",
            "marbles_no_replace",
            "two_dice",
            "cards_no_replace",
            "three_no_replace",
            "three_stage_indep",
            "real_world_two_stage",
            "at_least_one",
            "three_no_replace_mixed",
            "three_cards_no_replace",
        }
        self.assertEqual(seen_branches, expected_branches)

    def test_seed_determinism_and_probability_formats(self) -> None:
        """Fixed (type_id, D, seed) is 100% deterministic and honors mode & format settings."""
        for tid in ALL_TYPES:
            for d in (0, 10, 25):
                q1 = _gen(tid, d, seed=4242, count=3)
                q2 = _gen(tid, d, seed=4242, count=3)
                self.assertEqual(
                    [(q.prompt_latex, q.answer_latex) for q in q1],
                    [(q.prompt_latex, q.answer_latex) for q in q2],
                    f"Non-deterministic output for {tid} at D={d}",
                )

        # Decimal and percent format sanity check on both modes
        for tid in (SYMBOLIC_TYPES[0], WORD_PROBLEM_TYPES[0]):
            q_dec = _gen(tid, 5, seed=77, probability_format="decimal")[0]
            q_pct = _gen(tid, 5, seed=77, probability_format="percent")[0]
            self.assertRegex((q_dec.answer_latex or "").strip(), r"^0?\.\d+$|^1$")
            self.assertTrue((q_pct.answer_latex or "").strip().endswith(r"\%"))

        # Explicit probability_mode override works cleanly
        q_forced_wp = _gen(SYMBOLIC_TYPES[0], 10, seed=55, probability_mode="word_problems")[0]
        q_forced_sym = _gen(WORD_PROBLEM_TYPES[0], 10, seed=55, probability_mode="symbolic")[0]
        self.assertNotIn("P(", q_forced_wp.prompt_latex or "")
        self.assertIn("P(", q_forced_sym.prompt_latex or "")


if __name__ == "__main__":
    unittest.main()
