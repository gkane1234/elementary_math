"""Targeted regression & SymPy CAS verification tests for stats_probability_compound_independent.

Covers all 6 affected catalog types across Algebra 2, Geometry, and Precalculus:
- Symbolic probability topics (non-word-problems) vs narrative word-problem siblings.
- Disjoint same-chapter prompt spaces across both standard and arbitrary non-grid D values.
- Smooth overlapping soft-D progression (no brittle D=5/10/15/20 step cutoffs) and
  decoupled story contexts across same-D batches.
- Explicit opt-in external overlap gating (``bayes_theorem`` blocked in standalone mode,
  unlocked via ``allowed_overlaps=["bayes_theorem"]``).
- Independent SymPy rational recomputation via ``question_engine.verification.cas`` for
  every symbolic and decoupled word-problem branch.
- Determinism, probability formatting, 3-axis metadata integrity, and zero quality_queue defects.
"""

from __future__ import annotations

import os
import re
import unittest

import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.core.registry import TYPE_CATALOG
from question_engine.frameworks.statistics import (
    _SYMBOLIC_COMPOUND_FORMS,
    _WORD_PROBLEM_COMPOUND_FORMS,
)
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
NON_GRID_LADDER: tuple[int, ...] = (1, 6, 11, 14, 19, 23)

_FORM_COST_MAP: dict[str, float] = {
    f.form_id: f.d_cost for f in (*_SYMBOLIC_COMPOUND_FORMS, *_WORD_PROBLEM_COMPOUND_FORMS)
}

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

    if r"\text{, find } P(A \text{ and } B)." in prompt:
        assert len(fracs) == 2, prompt
        if r"\mid" in prompt:
            return "dep_product", fracs[0] * fracs[1], pa * pb
        return "indep_product", fracs[0] * fracs[1], pa * pb

    if r"\text{, find } P(A \text{ and not } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_with_complement", fracs[0] * (1 - fracs[1]), pa * (1 - pb)
    if r"\text{, find } P(\text{not } A \text{ and } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_with_complement", (1 - fracs[0]) * fracs[1], (1 - pa) * pb

    if r"P(A \text{ and } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_find_missing", fracs[1] / fracs[0], pb / pa
    if r"P(A \text{ and } B) = " in prompt and (
        r"\text{, find } P(B \mid A)." in prompt or r"\text{, find } P(A \mid B)." in prompt
    ):
        assert len(fracs) == 2, prompt
        return "dep_find_conditional", fracs[1] / fracs[0], pb / pa
    if r"\text{, find } P(\text{not } A \text{ and not } B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_neither", (1 - fracs[0]) * (1 - fracs[1]), (1 - pa) * (1 - pb)

    if r"\text{, find } P(A \text{ and } B \text{ and } C)." in prompt:
        assert len(fracs) == 3, prompt
        if r"\mid" in prompt:
            return "dep_chain_three", fracs[0] * fracs[1] * fracs[2], pa * pb * pc
        return "three_indep_product", fracs[0] * fracs[1] * fracs[2], pa * pb * pc
    if r"\text{, find } P(A \text{ and } B \text{ and not } C)." in prompt:
        assert len(fracs) == 3, prompt
        return "three_indep_complement", fracs[0] * fracs[1] * (1 - fracs[2]), pa * pb * (1 - pc)
    if r"P(\text{not } A \text{ and } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_complement", fracs[1] / (1 - fracs[0]), pb / (1 - pa)
    if r"P(A \text{ and not } B) = " in prompt and r"\text{, find } P(B)." in prompt:
        assert len(fracs) == 2, prompt
        return "indep_reverse_complement", 1 - fracs[1] / fracs[0], 1 - pb / pa
    if r"P(A \text{ and not } B) = " in prompt and r"\text{, find } P(B \mid A)." in prompt:
        assert len(fracs) == 2, prompt
        return "dep_complement_conditional", 1 - fracs[1] / fracs[0], 1 - pb / pa

    if "find the probability that at least one of" in prompt:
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

    if "at least one of" in prompt and r"\text{, find } P(C)." in prompt:
        assert len(fracs) == 3, prompt
        return (
            "indep_reverse_at_least_one_three",
            1 - (1 - fracs[2]) / ((1 - fracs[0]) * (1 - fracs[1])),
            1 - (1 - pc) / ((1 - pa) * (1 - pb)),
        )
    if r"P(B \mid \text{not } A) = " in prompt and r"\text{, find } P(A \mid B)." in prompt:
        assert len(fracs) == 3, prompt
        denom = fracs[0] * fracs[1] + (1 - fracs[0]) * fracs[2]
        return (
            "bayes_posterior",
            (fracs[0] * fracs[1]) / denom,
            (pa * pb) / (pa * pb + (1 - pa) * pc),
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


def _parse_container_counts(text: str) -> dict[str, int]:
    """Parse '3 red and 4 blue' or '3 red, 4 blue, and 5 green' into {color: count}."""
    pairs = re.findall(r"(\d+)\s+([a-z]+)", text)
    return {color: int(num) for num, color in pairs}


def _recompute_word_problem_answer(prompt: str) -> tuple[str, sp.Rational]:
    """Independently parse any decoupled word-problem prompt and recompute (branch, exact Rational)."""
    # Coin + die
    m = re.search(
        r"A fair coin is flipped and a fair six-sided die is rolled\. What is the probability of getting (?:heads|tails) and ([^?]+)\?",
        prompt,
    )
    if m:
        return "coin_die", sp.Rational(1, 2) * _DIE_EVENT_PROBS[m.group(1)]

    # Coin + spinner
    m = re.search(r"a spinner with (\d+) equal sections \(numbered 1 to \d+\) is spun", prompt)
    if m and "deck" not in prompt:
        return "spinner_coin", sp.Rational(1, 2) * sp.Rational(1, int(m.group(1)))

    # Two dice
    m = re.search(
        r"Two fair six-sided dice are rolled\. What is the probability of rolling (.+?) on the first die and (.+?) on the second die\?",
        prompt,
    )
    if m:
        return "two_dice", _DIE_EVENT_PROBS[m.group(1)] * _DIE_EVENT_PROBS[m.group(2)]

    # Decoupled container WITH replacement (2 or 3 colors)
    m = re.search(
        r"(?:A|An) [a-z]+ has ((?:\d+ [a-z]+(?:, | ))+and \d+ [a-z]+) [a-z ]+\. You draw one [a-z ]+, replace it, then draw again\. What is the probability of [a-z]+ ([a-z]+) (both times|first and ([a-z]+) second)\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        c1 = m.group(2)
        c2 = c1 if m.group(3) == "both times" else m.group(4)
        return "container_replace", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total)

    # Decoupled repeated binary trials (2 trials, 3 mixed trials, or at-least-once)
    if "independently with probability" in prompt:
        from question_engine.word_problems.contexts import BINARY_TRIAL_CONTEXTS

        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 1, prompt
        p = fracs[0]
        if "at least one" in prompt or "at least once" in prompt:
            m_n = re.search(r"(\d+)\s+[a-z ]+, what is the probability", prompt)
            assert m_n, prompt
            trials = int(m_n.group(1))
            return f"at_least_one_{trials}", 1 - (1 - p) ** trials
        for ctx in BINARY_TRIAL_CONTEXTS:
            if f"{ctx.ok_both}?" in prompt:
                return "binary_trials_two", p * p
            if f"{ctx.fail_both}?" in prompt:
                return "binary_trials_two", (1 - p) * (1 - p)
            if f"{ctx.ok_then_fail}?" in prompt or f"{ctx.fail_then_ok}?" in prompt:
                return "binary_trials_two", p * (1 - p)
            if f"{ctx.ok2_fail1}?" in prompt or f"{ctx.fail1_ok2}?" in prompt:
                return "binary_trials_three_mixed", p * p * (1 - p)
            if f"{ctx.ok1_fail2}?" in prompt:
                return "binary_trials_three_mixed", p * (1 - p) * (1 - p)
        raise AssertionError(f"Unrecognized binary-trial prompt: {prompt}")

    # Decoupled container: 2 draws WITHOUT replacement
    m = re.search(
        r"(?:A|An) [a-z]+ has (\d+ [a-z]+, \d+ [a-z]+, and \d+ [a-z]+) [a-z ]+\. Two [a-z ]+ are [a-z]+ one at a time without replacement\. What is the probability of [a-z]+ ([a-z]+) (both times|first and ([a-z]+) second)\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        c1 = m.group(2)
        c2 = c1 if m.group(3) == "both times" else m.group(4)
        n1 = counts[c1]
        n2 = counts[c2] - (1 if c1 == c2 else 0)
        return "container_two_no_replace", sp.Rational(n1, total) * sp.Rational(n2, total - 1)

    # Decoupled quality batch: 2 items WITHOUT replacement
    m = re.search(
        r"(?:A|An) [a-z]+ contains (\d+) ([a-z-]+) ([a-z ]+) and (\d+) ([a-z-]+) \3\. Two \3 are [a-z]+ one at a time without replacement\. What is the probability that (.+?)\?",
        prompt,
    )
    if m:
        good, good_adj, _, bad, bad_adj, tail = int(m.group(1)), m.group(2), m.group(3), int(m.group(4)), m.group(5), m.group(6)
        total = good + bad
        if f"are {good_adj}" in tail:
            return "quality_batch_two", sp.Rational(good, total) * sp.Rational(good - 1, total - 1)
        if f"are {bad_adj}" in tail:
            return "quality_batch_two", sp.Rational(bad, total) * sp.Rational(bad - 1, total - 1)
        if f"is {good_adj}" in tail and f"is {bad_adj}" in tail:
            return "quality_batch_two", sp.Rational(good, total) * sp.Rational(bad, total - 1)
        raise AssertionError(f"Unrecognized quality-batch tail: {tail}")

    # 2 cards without replacement
    m = re.search(
        r"Two cards are drawn one at a time without replacement from a standard 52-card deck\. What is the probability of drawing (.+?)\?",
        prompt,
    )
    if m:
        desc = m.group(1)
        if desc in ("two aces", "two kings", "two queens", "two jacks"):
            return "cards_two_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51)
        if desc in ("two hearts", "two diamonds", "two clubs", "two spades"):
            return "cards_two_no_replace", sp.Rational(13, 52) * sp.Rational(12, 51)
        if desc == "two face cards":
            return "cards_two_no_replace", sp.Rational(12, 52) * sp.Rational(11, 51)
        if desc in ("two red cards", "two black cards"):
            return "cards_two_no_replace", sp.Rational(26, 52) * sp.Rational(25, 51)
        if desc == "a face card first and an ace second":
            return "cards_two_no_replace", sp.Rational(12, 52) * sp.Rational(4, 51)
        if re.fullmatch(r"(?:an ace|a king|a queen|a jack) first and (?:an ace|a king|a queen|a jack) second", desc):
            return "cards_two_no_replace", sp.Rational(4, 52) * sp.Rational(4, 51)
        if re.fullmatch(r"(?:a heart|a diamond|a club|a spade) first and (?:a heart|a diamond|a club|a spade) second", desc):
            return "cards_two_no_replace", sp.Rational(13, 52) * sp.Rational(13, 51)
        raise AssertionError(f"Unrecognized 2-card case: {desc}")

    # Decoupled container: 3 draws in order WITHOUT replacement
    m = re.search(
        r"(?:A|An) [a-z]+ has (\d+ [a-z]+, \d+ [a-z]+, and \d+ [a-z]+) [a-z ]+\. Three [a-z ]+ are [a-z]+ in order without replacement\. What is the probability (.+?)\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        tail = m.group(2)
        m_all = re.fullmatch(r"that all three are ([a-z]+)", tail)
        if m_all:
            n = counts[m_all.group(1)]
            return "container_three_ordered", sp.Rational(n, total) * sp.Rational(n - 1, total - 1) * sp.Rational(n - 2, total - 2)
        m_ord = re.fullmatch(r"of [a-z]+ ([a-z]+) first, ([a-z]+) second, and ([a-z]+) third", tail)
        if m_ord:
            c1, c2, c3 = m_ord.groups()
            return "container_three_ordered", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total - 1) * sp.Rational(counts[c3], total - 2)
        m_21 = re.fullmatch(r"that the first two are ([a-z]+) and the third is ([a-z]+)", tail)
        if m_21:
            c1, c2 = m_21.groups()
            return "container_three_ordered", sp.Rational(counts[c1], total) * sp.Rational(counts[c1] - 1, total - 1) * sp.Rational(counts[c2], total - 2)
        m_12 = re.fullmatch(r"that the first is ([a-z]+) and the last two are ([a-z]+)", tail)
        if m_12:
            c1, c2 = m_12.groups()
            return "container_three_ordered", sp.Rational(counts[c1], total) * sp.Rational(counts[c2], total - 1) * sp.Rational(counts[c2] - 1, total - 2)
        raise AssertionError(f"Unrecognized 3-draw case: {tail}")

    # Hybrid independent + 2-draw dependent without replacement (die + container OR spinner + cards)
    m = re.search(
        r"A fair six-sided die is rolled, and two [a-z ]+ are [a-z]+ one at a time without replacement from (?:a|an) [a-z]+ containing (\d+ [a-z]+, \d+ [a-z]+, and \d+ [a-z]+) [a-z ]+\. What is the probability of rolling (.+?) and [a-z]+ ([a-z]+) (both times|first and ([a-z]+) second)\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        die_p = _DIE_EVENT_PROBS[m.group(2)]
        c1 = m.group(3)
        c2 = c1 if m.group(4) == "both times" else m.group(5)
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

    # At least one on fair die / spinner
    m = re.search(r"A fair six-sided die is rolled (\d+) times\. What is the probability of rolling at least one \d+\?", prompt)
    if m:
        trials = int(m.group(1))
        return f"at_least_one_{trials}", 1 - sp.Rational(5, 6) ** trials
    m = re.search(r"A spinner with (\d+) equal sections numbered 1 through \d+ is spun (\d+) times\. What is the probability of landing on \d+ at least once\?", prompt)
    if m:
        sec, trials = int(m.group(1)), int(m.group(2))
        return f"at_least_one_{trials}", 1 - sp.Rational(sec - 1, sec) ** trials

    # 3 cards without replacement
    m = re.search(
        r"Three cards are drawn one at a time without replacement from a standard 52-card deck\. What is the probability of drawing (.+?)\?",
        prompt,
    )
    if m:
        desc = m.group(1)
        if desc in ("three hearts", "three diamonds", "three clubs", "three spades"):
            return "cards_three_no_replace", sp.Rational(13, 52) * sp.Rational(12, 51) * sp.Rational(11, 50)
        if desc in ("three aces", "three kings", "three queens", "three jacks"):
            return "cards_three_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51) * sp.Rational(2, 50)
        if desc == "three face cards":
            return "cards_three_no_replace", sp.Rational(12, 52) * sp.Rational(11, 51) * sp.Rational(10, 50)
        if desc == "two face cards followed by an ace":
            return "cards_three_no_replace", sp.Rational(12, 52) * sp.Rational(11, 51) * sp.Rational(4, 50)
        if re.fullmatch(r"two (?:aces|kings|queens|jacks) followed by (?:an ace|a king|a queen|a jack)", desc):
            return "cards_three_no_replace", sp.Rational(4, 52) * sp.Rational(3, 51) * sp.Rational(4, 50)
        if re.fullmatch(
            r"(?:an ace|a king|a queen|a jack) first, (?:an ace|a king|a queen|a jack) second, and (?:an ace|a king|a queen|a jack) third",
            desc,
        ):
            return "cards_three_no_replace", sp.Rational(4, 52) * sp.Rational(4, 51) * sp.Rational(4, 50)
        raise AssertionError(f"Unrecognized 3-card case: {desc}")

    # At least one WITHOUT replacement (container or quality batch)
    m = re.search(
        r"(?:A|An) [a-z]+ has (\d+ [a-z]+, \d+ [a-z]+, and \d+ [a-z]+) [a-z ]+\. Three [a-z ]+ are [a-z]+ without replacement\. What is the probability of [a-z]+ at least one ([a-z]+) [a-z ]+\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        other = total - counts[m.group(2)]
        return "at_least_one_no_replace", 1 - sp.Rational(other, total) * sp.Rational(other - 1, total - 1) * sp.Rational(other - 2, total - 2)
    m = re.search(
        r"(?:A|An) [a-z]+ contains (\d+) [a-z-]+ ([a-z ]+) and (\d+) [a-z-]+ \2\. Three \2 are [a-z]+ without replacement\. What is the probability that at least one of the three \2 is [a-z-]+\?",
        prompt,
    )
    if m:
        good, bad = int(m.group(1)), int(m.group(3))
        total = good + bad
        return "at_least_one_no_replace", 1 - sp.Rational(good, total) * sp.Rational(good - 1, total - 1) * sp.Rational(good - 2, total - 2)

    # Same color without replacement (2 or 3 draws)
    m = re.search(
        r"(?:A|An) [a-z]+ has (\d+ [a-z]+, \d+ [a-z]+, and \d+ [a-z]+) [a-z ]+\. (Two|Three) [a-z ]+ are [a-z]+ without replacement\. What is the probability that (?:both|all three) [a-z ]+ are the same color\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        vals = list(counts.values())
        if m.group(2) == "Two":
            return "same_color_two", sp.Rational(sum(v * (v - 1) for v in vals), total * (total - 1))
        return "same_color_three", sp.Rational(sum(v * (v - 1) * (v - 2) for v in vals), total * (total - 1) * (total - 2))

    # Exactly one of target color in 3 draws without replacement
    m = re.search(
        r"(?:A|An) [a-z]+ has (\d+ [a-z]+, \d+ [a-z]+, and \d+ [a-z]+) [a-z ]+\. Three [a-z ]+ are [a-z]+ without replacement\. What is the probability that exactly one of the three [a-z ]+ is ([a-z]+)\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        k = counts[m.group(2)]
        other = total - k
        return "exactly_one_three", sp.Rational(3 * k * other * (other - 1), total * (total - 1) * (total - 2))

    # 4 draws in order without replacement
    m = re.search(
        r"(?:A|An) [a-z]+ has (\d+ [a-z]+, \d+ [a-z]+, and \d+ [a-z]+) [a-z ]+\. Four [a-z ]+ are [a-z]+ in order without replacement\. What is the probability (.+?)\?",
        prompt,
    )
    if m:
        counts = _parse_container_counts(m.group(1))
        total = sum(counts.values())
        tail = m.group(2)
        m_all = re.fullmatch(r"that all four are ([a-z]+)", tail)
        if m_all:
            n = counts[m_all.group(1)]
            return "container_four_no_replace", sp.Rational(n * (n - 1) * (n - 2) * (n - 3), total * (total - 1) * (total - 2) * (total - 3))
        m_22 = re.fullmatch(r"that the first two are ([a-z]+) and the last two are ([a-z]+)", tail)
        if m_22:
            c1, c2 = m_22.groups()
            n1, n2 = counts[c1], counts[c2]
            return "container_four_no_replace", sp.Rational(n1 * (n1 - 1) * n2 * (n2 - 1), total * (total - 1) * (total - 2) * (total - 3))
        raise AssertionError(f"Unrecognized 4-draw case: {tail}")

    # Opt-in Bayes factory posterior OR Total probability factory
    if "A factory uses two machines." in prompt:
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 3, prompt
        assert fracs[1] <= sp.Rational(1, 4) and fracs[2] <= sp.Rational(1, 4), prompt
        assert fracs[1] != fracs[2], prompt
        p_def = fracs[0] * fracs[1] + (1 - fracs[0]) * fracs[2]
        if "Given that a randomly selected item is defective" in prompt:
            return "bayes_factory", (fracs[0] * fracs[1]) / p_def
        return "total_prob_word_problem", p_def

    # Total probability weather
    if "The probability that it rains today is" in prompt:
        fracs = _extract_prompt_rationals(prompt)
        assert len(fracs) == 3, prompt
        return "total_prob_word_problem", fracs[0] * fracs[1] + (1 - fracs[0]) * fracs[2]

    # Decoupled two-container transfer
    m = re.search(
        r"([A-Z][a-z]+) 1 has (\d+) ([a-z]+) and (\d+) ([a-z]+) [a-z ]+, and \1 2 has (\d+) \3 and (\d+) \5 [a-z ]+\. One [a-z ]+ is [a-z]+ at random from \1 1 and placed into \1 2, and then one [a-z ]+ is [a-z]+ at random from \1 2\. What is the probability that the [a-z ]+ [a-z]+ from \1 2 is \3\?",
        prompt,
    )
    if m:
        r1, b1, r2, b2 = int(m.group(2)), int(m.group(4)), int(m.group(6)), int(m.group(7))
        assert r1 != b1 and r2 != b2, prompt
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

    def test_sibling_topics_are_completely_disjoint_across_non_grid_difficulties(self) -> None:
        """Symbolic and word-problem siblings never emit overlapping prompts on any D."""
        for sym_tid, wp_tid in SIBLING_PAIRS:
            sym_prompts: set[str] = set()
            wp_prompts: set[str] = set()
            for d in NON_GRID_LADDER:
                for seed in range(100, 115):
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

    def test_same_d_worksheet_batches_have_genuine_form_and_context_variety(self) -> None:
        """Generating 5 questions at any fixed non-grid D avoids madlib collapse."""
        for tid in (SYMBOLIC_TYPES[0], WORD_PROBLEM_TYPES[0]):
            for d in (6, 11, 14, 19, 23):
                qs = _gen(tid, d, seed=404, count=5)
                form_ids = [q.metadata.get("form_id") for q in qs]
                self.assertGreaterEqual(
                    len(set(form_ids)),
                    3,
                    f"{tid} D={d} collapsed to too few forms in 5-question batch: {form_ids}",
                )
                for q in qs:
                    self.assertIn("difficulty_split", q.metadata)
                    self.assertNotIn("cost_pad", q.metadata)
                if tid in WORD_PROBLEM_TYPES:
                    ctx_ids = [q.metadata.get("context_id") for q in qs]
                    self.assertGreaterEqual(
                        len(set(ctx_ids)),
                        3,
                        f"{tid} D={d} repeated story contexts in 5-question batch: {ctx_ids}",
                    )

    def test_external_overlap_bayes_is_strictly_opt_in_and_cas_verified(self) -> None:
        """Standalone mode never leaks Bayes; allowed_overlaps=['bayes_theorem'] unlocks it."""
        for tid, bayes_form_id, recomputer in (
            (SYMBOLIC_TYPES[0], "sym_bayes_posterior", lambda p: _recompute_symbolic_answer(p)[:2]),
            (WORD_PROBLEM_TYPES[0], "wp_bayes_factory", _recompute_word_problem_answer),
        ):
            standalone_forms = {
                _gen(tid, 22, seed=s)[0].metadata.get("form_id")
                for s in range(1, 80)
            }
            self.assertNotIn(bayes_form_id, standalone_forms)

            opt_in_hits = []
            for s in range(1, 120):
                q = _gen(tid, 22, seed=s, allowed_overlaps=["bayes_theorem"])[0]
                if q.metadata.get("form_id") == bayes_form_id:
                    _, expected_val = recomputer((q.prompt_latex or "").strip())
                    got_val = _parse_latex_rational((q.answer_latex or "").strip())
                    assert_equivalent(got_val, expected_val, msg=q.prompt_latex or "")
                    opt_in_hits.append(q)
            self.assertGreater(len(opt_in_hits), 0, f"Expected {bayes_form_id} when opted in")

    def test_quality_queue_scan_reports_zero_defects_for_all_six_topics(self) -> None:
        """Live quality_queue scan across arbitrary & standard D finds zero defects."""
        entries = [e for e in TYPE_CATALOG if e.id in ALL_TYPES]
        self.assertEqual(len(entries), 6)
        report = run_quality_scan(
            entries=entries,
            difficulties=(0, 6, 11, 15, 20, 25),
            num_seeds=6,
            seed_salt="compound-indep-soft-d",
        )
        self.assertEqual(report["flagged_types_count"], 0, report["topics"])
        self.assertEqual(report["defect_counts"], {})

    def test_symbolic_topics_cas_correctness_and_smooth_progression(self) -> None:
        """Every symbolic prompt across non-grid D matches exact SymPy math and escalates smoothly."""
        ops_by_d: dict[int, list[int]] = {d: [] for d in NON_GRID_LADDER}
        costs_by_d: dict[int, list[float]] = {d: [] for d in NON_GRID_LADDER}
        forms_by_d: dict[int, set[str]] = {d: set() for d in NON_GRID_LADDER}

        for tid in SYMBOLIC_TYPES:
            for d in NON_GRID_LADDER:
                for seed in range(1, 30):
                    q = _gen(tid, d, seed=seed)[0]
                    prompt = (q.prompt_latex or "").strip()
                    answer = (q.answer_latex or "").strip()
                    self.assertIsNone(validate_latex_python(prompt), prompt)
                    self.assertIsNone(validate_latex_python(answer), answer)
                    self.assertNotIn(r"\text{{", prompt)

                    _, expected_val, formula_expr = _recompute_symbolic_answer(prompt)
                    got_val = _parse_latex_rational(answer)
                    assert_equivalent(got_val, expected_val, msg=f"{tid} D={d} seed={seed}: {prompt} -> {answer}")
                    self.assertGreater(got_val, 0)
                    self.assertLess(got_val, 1)

                    fid = q.metadata.get("form_id")
                    self.assertIn(fid, _FORM_COST_MAP)
                    forms_by_d[d].add(fid)
                    costs_by_d[d].append(_FORM_COST_MAP[fid])
                    ops_by_d[d].append(expr_complexity(formula_expr)["ops"])

        # Smooth progression: mean form d_cost increases strictly across the non-grid D ladder
        mean_costs = [sum(costs_by_d[d]) / len(costs_by_d[d]) for d in NON_GRID_LADDER]
        for idx in range(len(mean_costs) - 1):
            self.assertLess(
                mean_costs[idx],
                mean_costs[idx + 1],
                f"Expected smooth d_cost progression across D={NON_GRID_LADDER}, got {mean_costs}",
            )
        # High D genuinely uses higher AST complexity than low D
        self.assertGreater(sum(ops_by_d[23]) / len(ops_by_d[23]), sum(ops_by_d[1]) / len(ops_by_d[1]) + 2.0)
        # Smooth overlap: adjacent mid/high D levels share at least one overlapping form (no hard cliffs!)
        self.assertTrue(forms_by_d[11] & forms_by_d[14], "Expected smooth overlap between D=11 and D=14")

    def test_word_problem_topics_cas_correctness_and_smooth_progression(self) -> None:
        """Every decoupled word-problem prompt across non-grid D matches exact SymPy math."""
        bad_article_re = re.compile(r"\ba\s+(?:8|11|18|ace|even|odd|orange|eight|amber)\b", re.IGNORECASE)
        bare_die_re = re.compile(r"\ba fair die\b", re.IGNORECASE)
        costs_by_d: dict[int, list[float]] = {d: [] for d in NON_GRID_LADDER}
        contexts_seen: set[str] = set()

        for tid in WORD_PROBLEM_TYPES:
            for d in NON_GRID_LADDER:
                for seed in range(1, 30):
                    q = _gen(tid, d, seed=seed)[0]
                    prompt = (q.prompt_latex or "").strip()
                    answer = (q.answer_latex or "").strip()
                    self.assertIsNone(validate_latex_python(prompt), prompt)
                    self.assertIsNone(validate_latex_python(answer), answer)
                    self.assertNotIn(r"\text{{", prompt)
                    self.assertIsNone(bad_article_re.search(prompt), f"Grammar issue in {prompt}")
                    self.assertIsNone(bare_die_re.search(prompt), f"Inconsistent die wording in {prompt}")

                    _, expected_val = _recompute_word_problem_answer(prompt)
                    got_val = _parse_latex_rational(answer)
                    assert_equivalent(got_val, expected_val, msg=f"{tid} D={d} seed={seed}: {prompt} -> {answer}")
                    self.assertGreater(got_val, 0)
                    self.assertLess(got_val, 1)

                    fid = q.metadata.get("form_id")
                    self.assertIn(fid, _FORM_COST_MAP)
                    costs_by_d[d].append(_FORM_COST_MAP[fid])
                    if q.metadata.get("context_id"):
                        contexts_seen.add(q.metadata["context_id"])

        # Decoupled context pool produces rich variety beyond marbles/free-throws/batteries
        self.assertGreaterEqual(len(contexts_seen), 12, f"Expected broad decoupled contexts, got {contexts_seen}")

        mean_costs = [sum(costs_by_d[d]) / len(costs_by_d[d]) for d in NON_GRID_LADDER]
        for idx in range(len(mean_costs) - 1):
            self.assertLess(
                mean_costs[idx],
                mean_costs[idx + 1],
                f"Expected smooth d_cost progression across D={NON_GRID_LADDER}, got {mean_costs}",
            )

    def test_seed_determinism_and_probability_formats(self) -> None:
        """Fixed (type_id, D, seed) is 100% deterministic and honors mode & format settings."""
        for tid in ALL_TYPES:
            for d in NON_GRID_LADDER:
                q1 = _gen(tid, d, seed=4242, count=4)
                q2 = _gen(tid, d, seed=4242, count=4)
                self.assertEqual(
                    [(q.prompt_latex, q.answer_latex) for q in q1],
                    [(q.prompt_latex, q.answer_latex) for q in q2],
                    f"Non-deterministic output for {tid} at D={d}",
                )

        for tid in (SYMBOLIC_TYPES[0], WORD_PROBLEM_TYPES[0]):
            q_dec = _gen(tid, 5, seed=77, probability_format="decimal")[0]
            q_pct = _gen(tid, 5, seed=77, probability_format="percent")[0]
            self.assertRegex((q_dec.answer_latex or "").strip(), r"^0?\.\d+$|^1$")
            self.assertTrue((q_pct.answer_latex or "").strip().endswith(r"\%"))

        q_forced_wp = _gen(SYMBOLIC_TYPES[0], 11, seed=55, probability_mode="word_problems")[0]
        q_forced_sym = _gen(WORD_PROBLEM_TYPES[0], 11, seed=55, probability_mode="symbolic")[0]
        self.assertNotIn("P(", q_forced_wp.prompt_latex or "")
        self.assertIn("P(", q_forced_sym.prompt_latex or "")


if __name__ == "__main__":
    unittest.main()
