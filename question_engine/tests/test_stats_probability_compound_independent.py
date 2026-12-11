"""Targeted regression & SymPy CAS verification tests for stats_probability_compound_independent.

Covers all 6 affected catalog types across Algebra 2, Geometry, and Precalculus:
- Symbolic probability topics (non-word-problems) vs narrative word-problem siblings.
- Disjoint same-chapter prompt spaces (zero chapter collisions across D = 0, 5, 10, 15, 20, 25).
- Distinct 6-band difficulty progression across D = 0, 5, 10, 15, 20, 25 in BOTH modes
  (no D=0/5 collapse, no D=20/25 collapse, no difficulty inversions).
- Independent SymPy rational recomputation via ``question_engine.verification.cas`` for
  every symbolic and word-problem branch.
- Determinism, variety, probability formatting, and LaTeX/grammar/wording consistency.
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

    # Band 0 & Band 1: direct products
    if r"\text{, find } P(A \text{ and } B)." in prompt:
        assert len(fracs) == 2, prompt
        if r"\mid" in prompt:
            return "dep_product", fracs[0] * fracs[1], pa * pb
        return "indep_product", fracs[0] * fracs[1], pa * pb

    # Band 1: independent with single complement
    if r"\text{, find } P(A \text{ and not } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_with_complement", fracs[0] * (1 - fracs[1]), pa * (1 - pb)
    if r"\text{, find } P(\text{not } A \text{ and } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_with_complement", (1 - fracs[0]) * fracs[1], (1 - pa) * pb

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

    # Band 2: double complement P(not A and not B)
    if r"\text{, find } P(\text{not } A \text{ and not } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_neither", (1 - fracs[0]) * (1 - fracs[1]), (1 - pa) * (1 - pb)

    # Band 3: 3-event product, 3-event with complement, 3-stage chain rule
    if r"\text{, find } P(A \text{ and } B \text{ and } C)." in prompt:
        assert len(fracs) == 3, prompt
        branch = "dep_chain_three" if r"\mid" in prompt else "three_indep_product"
        return branch, fracs[0] * fracs[1] * fracs[2], pa * pb * pc
    if r"\text{, find } P(A \text{ and } B \text{ and not } C)." in prompt:
        assert len(fracs) == 3, prompt
        return "three_indep_complement", fracs[0] * fracs[1] * (1 - fracs[2]), pa * pb * (1 - pc)

    # Band 3: reverse complement for P(B) and dependent complement conditional P(B | A)
    if r"P(\text{not } A \text{ and } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_complement", fracs[1] / (1 - fracs[0]), pb / (1 - pa)
    if r"P(A \text{ and not } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_complement", 1 - fracs[1] / fracs[0], 1 - pb / pa
    if r"P(A \text{ and not } B) = " in prompt and r"\text{, find } P(B \mid A)." in prompt:
        assert len(fracs) == 2, prompt
        return "dep_complement_conditional", 1 - fracs[1] / fracs[0], 1 - pb / pa

    # Band 4: 3-event forward at-least-one, independent reverse union, 3-event reverse with complement
    if r"\text{, find the probability that at least one of }" in prompt:
        assert len(fracs) == 3, prompt
        return (
            "indep_at_least_one_three",
            1 - (1 - fracs[0]) * (1 - fracs[1]) * (1 - fracs[2]),
            1 - (1 - pa) * (1 - pb) * (1 - pc),
        )
    if r"P(A \text{ or } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_union", (fracs[1] - fracs[0]) / (1 - fracs[0]), (pb - pa) / (1 - pa)
    if r"P(A \text{ and } B \text{ and not } C) = " in prompt and r"\text{, find } P(C)." in prompt:
        assert len(fracs) == 3, prompt
        return "three_indep_reverse", 1 - fracs[2] / (fracs[0] * fracs[1]), 1 - pc / (pa * pb)
    if r"P(A \text{ and not } B \text{ and } C) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 3, prompt
        return "three_indep_reverse", 1 - fracs[2] / (fracs[0] * fracs[1]), 1 - pc / (pa * pb)

    # Band 5: reverse 3-event at-least-one, total probability (fwd/rev), reverse exactly-one, 3-stage reverse complement
    if "at least one of" in prompt and r"\text{, find } P(C)." in prompt:
        assert len(fracs) == 3, prompt
        return (
            "indep_reverse_at_least_one_three",
            1 - (1 - fracs[2]) / ((1 - fracs[0]) * (1 - fracs[1])),
            1 - (1 - pc) / ((1 - pa) * (1 - pb)),
        )
    if r"P(B \mid \text{not } A) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 3, prompt
        return (
            "total_probability_forward",
            fracs[0] * fracs[1] + (1 - fracs[0]) * fracs[2],
            pa * pb + (1 - pa) * pc,
        )
    if r"\text{, find } P(B \mid \text{not } A)." in prompt:
        assert len(fracs) == 3, prompt
        return (
            "total_probability_reverse",
            (fracs[2] - fracs[0] * fracs[1]) / (1 - fracs[0]),
            (pc - pa * pb) / (1 - pa),
        )
    if "exactly one of" in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        assert fracs[0] != sp.Rational(1, 2), f"Degenerate P(A)=1/2 in {prompt}"
        return (
            "indep_reverse_exactly_one",
            (fracs[1] - fracs[0]) / (1 - 2 * fracs[0]),
            (pb - pa) / (1 - 2 * pa),
        )
    if (
        r"P(\text{not } B \mid A) = " in prompt
        and r"P(A \text{ and } B \text{ and not } C) = " in prompt
        and r"\text{, find } P(C \mid A \text{ and } B)." in prompt
    ):
        assert len(fracs) == 3, prompt
        return (
            "dep_chain_three_reverse_complement",
            1 - fracs[2] / (fracs[0] * (1 - fracs[1])),
            1 - pc / (pa * (1 - pb)),
        )

    raise AssertionError(f"Unrecognized symbolic prompt form: {prompt}")


def _recompute_word_problem_answer(prompt: str) -> tuple[str, sp.Rational]:
    """Independently parse a word-problem prompt and recompute (branch, exact Rational)."""
    # Band 0: coin + die
    m = re.search(
        r"A fair coin is flipped and a fair six-sided die is rolled\. What is the probability of getting (?:heads|tails) and ([^?]+)\?",
        prompt,
    )
    if m:
        return "coin_die", sp.Rational(1, 2) * _DIE_EVENT_PROBS[m.group(1)]

    # Band 0: coin + spinner
    m = re.search(r"a spinner with (\d+) equal sections \(numbered 1 to \d+\) is spun", prompt)
    if m:
        return "spinner_coin", sp.Rational(1, 2) * sp.Rational(1, int(m.group(1)))

    # Band 0: 2-color marbles with replacement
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

    # Band 1: 3-color marbles with replacement
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. You draw one marble, replace it, then draw again\. What is the probability of drawing (red|blue|green) (both times|first and (red|blue|green) second)\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2)), "green": int(m.group(3))}
        total = sum(counts.values())
        c1 = m.group(4)
        c2 = c1 if m.group(5) == "both times" else m.group(6)
        return "marbles_replace_three", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total)

    # Band 1: two dice
    m = re.search(
        r"Two fair six-sided dice are rolled\. What is the probability of rolling (.+?) on the first die and (.+?) on the second die\?",
        prompt,
    )
    if m:
        return "two_dice", _DIE_EVENT_PROBS[m.group(1)] * _DIE_EVENT_PROBS[m.group(2)]

    # Band 1 & Band 3: free throws (2 shots or 3 shots mixed, explicit attempt count)
    if "basketball player makes each free throw independently with probability" in prompt and "at least one" not in prompt:
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 1, prompt
        p = fracs[0]
        if "If the player takes 2 free throws," in prompt:
            if "makes both shots" in prompt:
                return "free_throws_two", p * p
            if "misses both shots" in prompt:
                return "free_throws_two", (1 - p) * (1 - p)
            if "makes the first shot and misses the second" in prompt or "misses the first shot and makes the second" in prompt:
                return "free_throws_two", p * (1 - p)
        if "If the player takes 3 free throws," in prompt:
            if "makes the first two shots and misses the third" in prompt or "misses the first shot and makes the next two" in prompt:
                return "free_throws_three_mixed", p * p * (1 - p)
            if "makes the first shot and misses the next two" in prompt:
                return "free_throws_three_mixed", p * (1 - p) * (1 - p)
        raise AssertionError(f"Unrecognized free-throw prompt: {prompt}")

    # Band 2: 2 marbles without replacement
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

    # Band 2: 2 cards without replacement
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

    # Band 2: 2 batteries without replacement
    m = re.search(
        r"A box contains (\d+) working batteries and (\d+) dead batteries\. Two batteries are selected one at a time without replacement\. What is the probability that (.+?)\?",
        prompt,
    )
    if m:
        w, d_cnt = int(m.group(1)), int(m.group(2))
        total = w + d_cnt
        tail = m.group(3)
        if tail == "both batteries are working":
            return "batteries_no_replace", sp.Rational(w, total) * sp.Rational(w - 1, total - 1)
        if tail == "both batteries are dead":
            return "batteries_no_replace", sp.Rational(d_cnt, total) * sp.Rational(d_cnt - 1, total - 1)
        if tail in ("the first battery is working and the second is dead", "the first battery is dead and the second is working"):
            return "batteries_no_replace", sp.Rational(w, total) * sp.Rational(d_cnt, total - 1)
        raise AssertionError(f"Unrecognized battery case: {tail}")

    # Band 3: 3 marbles in order without replacement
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
            return "three_no_replace", sp.Rational(counts[c1], total) * sp.Rational(counts[c1] - 1, total - 1) * sp.Rational(counts[c2], total - 2)
        m_12 = re.fullmatch(r"that the first is (red|blue|green) and the last two are (red|blue|green)", tail)
        if m_12:
            c1, c2 = m_12.groups()
            return "three_no_replace", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total - 1) * sp.Rational(counts[c2] - 1, total - 2)
        raise AssertionError(f"Unrecognized 3-marble case: {tail}")

    # Band 3: hybrid independent + 2-draw dependent without replacement (die + 2 marbles OR spinner + 2 cards)
    m = re.search(
        r"A fair six-sided die is rolled, and two marbles are drawn one at a time without replacement from a bag containing (\d+) red, (\d+) blue, and (\d+) green marbles\. What is the probability of rolling (.+?) and drawing (red|blue|green) (both times|first and (red|blue|green) second)\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2)), "green": int(m.group(3))}
        total = sum(counts.values())
        die_p = _DIE_EVENT_PROBS[m.group(4)]
        c1 = m.group(5)
        c2 = c1 if m.group(6) == "both times" else m.group(7)
        n1 = counts[c1]
        n2 = counts[c2] - (1 if c1 == c2 else 0)
        return "indep_plus_two_dep", die_p * sp.Rational(n1, total) * sp.Rational(n2, total - 1)
    m = re.search(
        r"A spinner with (\d+) equal sections \(numbered 1 to \d+\) is spun, and two cards are drawn one at a time without replacement from a standard 52-card deck\. What is the probability of spinning (.+?) and drawing (.+?)\?",
        prompt,
    )
    if m:
        sections = int(m.group(1))
        spin_desc = m.group(2)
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
        desc = m.group(3)
        if desc in ("two aces", "two kings", "two queens", "two jacks"):
            card_p = sp.Rational(4, 52) * sp.Rational(3, 51)
        elif desc in ("two hearts", "two diamonds", "two clubs", "two spades"):
            card_p = sp.Rational(13, 52) * sp.Rational(12, 51)
        elif desc == "two face cards":
            card_p = sp.Rational(12, 52) * sp.Rational(11, 51)
        elif desc == "a face card first and an ace second":
            card_p = sp.Rational(12, 52) * sp.Rational(4, 51)
        elif re.fullmatch(r"(?:an ace|a king|a queen|a jack) first and (?:an ace|a king|a queen|a jack) second", desc):
            card_p = sp.Rational(4, 52) * sp.Rational(4, 51)
        else:
            raise AssertionError(f"Unrecognized hybrid 2-card case: {desc}")
        return "indep_plus_two_dep", spin_p * card_p

    # Band 2 / Band 3 / Band 4: at least one (2, 3, or 4 trials)
    m = re.search(r"A fair six-sided die is rolled (\d+) times\. What is the probability of rolling at least one \d+\?", prompt)
    if m:
        trials = int(m.group(1))
        return f"at_least_one_{trials}", 1 - sp.Rational(5, 6) ** trials
    m = re.search(r"A spinner with (\d+) equal sections numbered 1 through \d+ is spun (\d+) times\. What is the probability of landing on \d+ at least once\?", prompt)
    if m:
        sec, trials = int(m.group(1)), int(m.group(2))
        return f"at_least_one_{trials}", 1 - sp.Rational(sec - 1, sec) ** trials
    m = re.search(r"takes (\d+) (?:shots|free throws), what is the probability of (?:hitting the target at least once|making at least one)\?", prompt)
    if m:
        trials = int(m.group(1))
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 1, prompt
        return f"at_least_one_{trials}", 1 - (1 - fracs[0]) ** trials

    # Band 4: 3 cards without replacement (no trivial red/black)
    m = re.search(
        r"Three cards are drawn one at a time without replacement from a standard 52-card deck\. What is the probability of drawing (.+?)\?",
        prompt,
    )
    if m:
        desc = m.group(1)
        assert "red cards" not in desc and "black cards" not in desc, f"Trivial red/black at D=20: {desc}"
        if desc in ("three hearts", "three diamonds", "three clubs", "three spades"):
            return "three_cards_no_replace", sp.Rational(13, 52) * sp.Rational(12, 51) * sp.Rational(11, 50)
        if desc in ("three aces", "three kings", "three queens", "three jacks"):
            return "three_cards_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51) * sp.Rational(2, 50)
        if desc == "three face cards":
            return "three_cards_no_replace", sp.Rational(12, 52) * sp.Rational(11, 51) * sp.Rational(10, 50)
        if desc == "two face cards followed by an ace":
            return "three_cards_no_replace", sp.Rational(12, 52) * sp.Rational(11, 51) * sp.Rational(4, 50)
        if re.fullmatch(r"two (?:aces|kings|queens|jacks) followed by (?:an ace|a king|a queen|a jack)", desc):
            return "three_cards_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51) * sp.Rational(4, 50)
        if re.fullmatch(
            r"(?:an ace|a king|a queen|a jack) first, (?:an ace|a king|a queen|a jack) second, and (?:an ace|a king|a queen|a jack) third",
            desc,
        ):
            return "three_cards_no_replace", sp.Rational(4, 52) * sp.Rational(4, 51) * sp.Rational(4, 50)
        raise AssertionError(f"Unrecognized 3-card case: {desc}")

    # Band 4: at least one WITHOUT replacement (marbles or batteries)
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. Three marbles are drawn without replacement\. What is the probability of drawing at least one (red|blue|green) marble\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2)), "green": int(m.group(3))}
        total = sum(counts.values())
        other = total - counts[m.group(4)]
        return "at_least_one_no_replace", 1 - sp.Rational(other, total) * sp.Rational(other - 1, total - 1) * sp.Rational(other - 2, total - 2)
    m = re.search(
        r"A box contains (\d+) working batteries and (\d+) dead batteries\. Three batteries are selected without replacement\. What is the probability that at least one of the three batteries is dead\?",
        prompt,
    )
    if m:
        w, d_cnt = int(m.group(1)), int(m.group(2))
        total = w + d_cnt
        return "at_least_one_no_replace", 1 - sp.Rational(w, total) * sp.Rational(w - 1, total - 1) * sp.Rational(w - 2, total - 2)

    # Band 4 (2 draws) & Band 5 (3 draws): same color multi-branch without replacement
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. Two marbles are drawn without replacement\. What is the probability that both marbles are the same color\?",
        prompt,
    )
    if m:
        r, b, g = int(m.group(1)), int(m.group(2)), int(m.group(3))
        total = r + b + g
        return "same_color_two_no_replace", sp.Rational(r * (r - 1) + b * (b - 1) + g * (g - 1), total * (total - 1))
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. Three marbles are drawn without replacement\. What is the probability that all three marbles are the same color\?",
        prompt,
    )
    if m:
        r, b, g = int(m.group(1)), int(m.group(2)), int(m.group(3))
        total = r + b + g
        num = r * (r - 1) * (r - 2) + b * (b - 1) * (b - 2) + g * (g - 1) * (g - 2)
        return "same_color_three_no_replace", sp.Rational(num, total * (total - 1) * (total - 2))

    # Band 5: exactly one <color> in 3 draws without replacement
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. Three marbles are drawn without replacement\. What is the probability that exactly one of the three marbles is (red|blue|green)\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2)), "green": int(m.group(3))}
        total = sum(counts.values())
        k = counts[m.group(4)]
        other = total - k
        return "exactly_one_three_draws_no_replace", sp.Rational(3 * k * other * (other - 1), total * (total - 1) * (total - 2))

    # Band 5: 4 draws without replacement
    m = re.search(
        r"A bag has (\d+) red, (\d+) blue, and (\d+) green marbles\. Four marbles are drawn in order without replacement\. What is the probability (.+?)\?",
        prompt,
    )
    if m:
        counts = {"red": int(m.group(1)), "blue": int(m.group(2)), "green": int(m.group(3))}
        total = sum(counts.values())
        tail = m.group(4)
        m_all = re.fullmatch(r"that all four are (red|blue|green)", tail)
        if m_all:
            n = counts[m_all.group(1)]
            return "four_no_replace", sp.Rational(n * (n - 1) * (n - 2) * (n - 3), total * (total - 1) * (total - 2) * (total - 3))
        m_22 = re.fullmatch(r"that the first two are (red|blue|green) and the last two are (red|blue|green)", tail)
        if m_22:
            c1, c2 = m_22.groups()
            n1, n2 = counts[c1], counts[c2]
            return "four_no_replace", sp.Rational(n1 * (n1 - 1) * n2 * (n2 - 1), total * (total - 1) * (total - 2) * (total - 3))
        raise AssertionError(f"Unrecognized 4-marble case: {tail}")

    # Band 5: Law of Total Probability word problems (machines / weather / two-bag marble transfer)
    if "A factory uses two machines." in prompt:
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 3, prompt
        assert fracs[1] <= sp.Rational(1, 4) and fracs[2] <= sp.Rational(1, 4), f"Unrealistic defective rate: {prompt}"
        assert fracs[1] != fracs[2], f"Identical machine defective rates: {prompt}"
        return "total_prob_word_problem", fracs[0] * fracs[1] + (1 - fracs[0]) * fracs[2]
    if "The probability that it rains today is" in prompt:
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 3, prompt
        assert fracs[2] <= sp.Rational(1, 3), f"Unrealistic dry-day lateness rate: {prompt}"
        assert sp.Rational(1, 2) <= fracs[1] <= sp.Rational(5, 6), f"Unexpected rainy-day lateness rate: {prompt}"
        assert fracs[1] > fracs[2], f"Expected P(late|rain) > P(late|dry): {prompt}"
        return "total_prob_word_problem", fracs[0] * fracs[1] + (1 - fracs[0]) * fracs[2]
    m = re.search(
        r"Bag 1 has (\d+) red and (\d+) blue marbles, and Bag 2 has (\d+) red and (\d+) blue marbles\. One marble is drawn at random from Bag 1 and placed into Bag 2, and then one marble is drawn at random from Bag 2\. What is the probability that the marble drawn from Bag 2 is red\?",
        prompt,
    )
    if m:
        r1, b1, r2, b2 = (int(g) for g in m.groups())
        assert r1 != b1 and r2 != b2, f"Symmetric bag collapse in marble transfer: {prompt}"
        t1, t2 = r1 + b1, r2 + b2
        return (
            "total_prob_word_problem",
            sp.Rational(r1, t1) * sp.Rational(r2 + 1, t2 + 1)
            + sp.Rational(b1, t1) * sp.Rational(r2, t2 + 1),
        )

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

    def test_six_difficulty_bands_are_distinct_for_same_seed(self) -> None:
        """D=0, 5, 10, 15, 20, 25 occupy 6 disjoint structural bands (no D=0/5 or D=20/25 collapse)."""
        for tid in ALL_TYPES:
            for seed in (101, 202, 303):
                prompts = [(_gen(tid, d, seed=seed)[0].prompt_latex or "").strip() for d in DIFFICULTY_LADDER]
                self.assertEqual(
                    len(set(prompts)),
                    6,
                    f"{tid} seed={seed} collapsed bands across D={DIFFICULTY_LADDER}: {prompts}",
                )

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

    def test_symbolic_topics_cas_mathematical_correctness_and_band_progression(self) -> None:
        """Every symbolic prompt across D=0..25 matches exact SymPy recomputation and escalates per branch."""
        ops_by_d: dict[int, list[int]] = {d: [] for d in DIFFICULTY_LADDER}
        branch_complexity: dict[tuple[int, str], tuple[int, int]] = {}
        branches_by_d: dict[int, set[str]] = {d: set() for d in DIFFICULTY_LADDER}
        for tid in SYMBOLIC_TYPES:
            for d in DIFFICULTY_LADDER:
                for seed in range(1, 35):
                    q = _gen(tid, d, seed=seed)[0]
                    prompt = (q.prompt_latex or "").strip()
                    answer = (q.answer_latex or "").strip()
                    self.assertIsNone(validate_latex_python(prompt), prompt)
                    self.assertIsNone(validate_latex_python(answer), answer)
                    self.assertNotIn(r"\text{{", prompt)

                    branch, expected_val, formula_expr = _recompute_symbolic_answer(prompt)
                    branches_by_d[d].add(branch)
                    got_val = _parse_latex_rational(answer)
                    assert_equivalent(
                        got_val,
                        expected_val,
                        msg=f"{tid} D={d} seed={seed}: {prompt} -> {answer}",
                    )
                    self.assertGreater(got_val, 0)
                    self.assertLess(got_val, 1)
                    comp = expr_complexity(formula_expr)
                    ops_by_d[d].append(comp["ops"])
                    prev = branch_complexity.get((d, branch))
                    if prev is None:
                        branch_complexity[(d, branch)] = (comp["ops"], comp["depth"])
                    else:
                        branch_complexity[(d, branch)] = (min(prev[0], comp["ops"]), min(prev[1], comp["depth"]))

        # Each band owns disjoint symbolic forms with no cross-band leaks
        self.assertEqual(branches_by_d[0], {"indep_product"})
        self.assertEqual(branches_by_d[5], {"dep_product", "indep_with_complement"})
        self.assertEqual(branches_by_d[10], {"indep_find_missing", "dep_find_conditional", "indep_neither"})
        self.assertEqual(
            branches_by_d[15],
            {
                "three_indep_product",
                "three_indep_complement",
                "dep_chain_three",
                "indep_reverse_complement",
                "dep_complement_conditional",
            },
        )
        self.assertEqual(
            branches_by_d[20],
            {"indep_at_least_one_three", "indep_reverse_union", "three_indep_reverse"},
        )
        self.assertEqual(
            branches_by_d[25],
            {
                "indep_reverse_at_least_one_three",
                "total_probability_forward",
                "total_probability_reverse",
                "indep_reverse_exactly_one",
                "dep_chain_three_reverse_complement",
            },
        )

        # Per-branch complexity floors prevent a light branch from hiding behind a heavy sibling
        for (d, branch), (min_ops, min_depth) in branch_complexity.items():
            if d == 0:
                self.assertEqual(min_ops, 1, (d, branch))
            elif d == 15:
                self.assertGreaterEqual(min_ops, 2, (d, branch))
            elif d == 20:
                self.assertGreaterEqual(min_ops, 3, (d, branch))
                self.assertGreaterEqual(min_depth, 3, (d, branch))
            elif d == 25:
                self.assertGreaterEqual(min_ops, 4, (d, branch))
                self.assertGreaterEqual(min_depth, 4, (d, branch))

        # Average AST op count strictly increases across all 6 bands
        avgs = [sum(ops_by_d[d]) / len(ops_by_d[d]) for d in DIFFICULTY_LADDER]
        for idx in range(len(avgs) - 1):
            self.assertLess(
                avgs[idx],
                avgs[idx + 1],
                f"Expected strict AST op escalation across D={DIFFICULTY_LADDER}, got {avgs}",
            )

    def test_word_problem_topics_cas_mathematical_correctness_and_band_progression(self) -> None:
        """Every word-problem prompt across D=0..25 matches exact SymPy recomputation with clean wording."""
        bad_article_re = re.compile(r"\ba\s+(?:8|11|18|ace|even|odd|orange|eight)\b", re.IGNORECASE)
        bare_die_re = re.compile(r"\ba fair die\b", re.IGNORECASE)
        branches_by_d: dict[int, set[str]] = {d: set() for d in DIFFICULTY_LADDER}
        for tid in WORD_PROBLEM_TYPES:
            for d in DIFFICULTY_LADDER:
                for seed in range(1, 35):
                    q = _gen(tid, d, seed=seed)[0]
                    prompt = (q.prompt_latex or "").strip()
                    answer = (q.answer_latex or "").strip()
                    self.assertIsNone(validate_latex_python(prompt), prompt)
                    self.assertIsNone(validate_latex_python(answer), answer)
                    self.assertNotIn(r"\text{{", prompt)
                    self.assertIsNone(bad_article_re.search(prompt), f"Grammar issue in {prompt}")
                    self.assertIsNone(bare_die_re.search(prompt), f"Inconsistent die wording in {prompt}")

                    branch, expected_val = _recompute_word_problem_answer(prompt)
                    branches_by_d[d].add(branch)
                    got_val = _parse_latex_rational(answer)
                    assert_equivalent(
                        got_val,
                        expected_val,
                        msg=f"{tid} D={d} seed={seed}: {prompt} -> {answer}",
                    )
                    self.assertGreater(got_val, 0)
                    self.assertLess(got_val, 1)

        # Each band owns disjoint word-problem tiers with no difficulty inversions
        self.assertEqual(branches_by_d[0], {"coin_die", "spinner_coin", "marbles_replace"})
        self.assertEqual(branches_by_d[5], {"two_dice", "free_throws_two", "marbles_replace_three"})
        self.assertEqual(
            branches_by_d[10],
            {"marbles_no_replace", "cards_no_replace", "batteries_no_replace", "at_least_one_2"},
        )
        self.assertEqual(
            branches_by_d[15],
            {"three_no_replace", "indep_plus_two_dep", "free_throws_three_mixed", "at_least_one_3"},
        )
        self.assertEqual(
            branches_by_d[20],
            {"three_cards_no_replace", "at_least_one_4", "at_least_one_no_replace", "same_color_two_no_replace"},
        )
        self.assertEqual(
            branches_by_d[25],
            {
                "same_color_three_no_replace",
                "exactly_one_three_draws_no_replace",
                "four_no_replace",
                "total_prob_word_problem",
            },
        )

    def test_seed_determinism_and_probability_formats(self) -> None:
        """Fixed (type_id, D, seed) is 100% deterministic and honors mode & format settings."""
        for tid in ALL_TYPES:
            for d in DIFFICULTY_LADDER:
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
