"""Domain #6: Arithmetic, Integers, Order of Operations & Expressions (Grade 6 -> Algebra 2).

Implements 6 shared orthogonal modifiers, 29 course-agnostic atomic
``QuestionArchetype`` units backed by 25 mined OpenStax CNXML sections and
14 Grade 6 CCSS standards, 37 calibrated ``TopicSpec`` mappings (35 catalog
topics + 2 archetype-only OpenStax topics:
``pa_whole_number_place_value_and_rounding`` and
``pa_properties_of_identity_inverses_and_zero``), and 9 ``CrossTopicShiftPair``
checks.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import math
import random
from typing import Any

import sympy as sp

from question_engine.diagrams.grade6_figures import (
    area_model_svg,
    number_line_points_svg,
    tape_svg,
)

from .formatting import clamp_intensity, pick_var, pick_var_pair
from .primitives import (
    MOD_MIXED_NUMBERS,
    MOD_NESTED_GROUPING_OR_ABS,
    MOD_RATIONAL_QUANTITIES,
    MOD_SIGNED_NUMBERS,
    MOD_THREE_OPERANDS,
    MOD_TWO_VARIABLES_OR_POWERS,
    NodeSpec,
    TRAP_DISTRIBUTE_FIRST_TERM_ONLY_OR_NEG_SIGN,
    TRAP_DIVISION_BY_ZERO_ZERO,
    TRAP_NEGATED_POWER_VS_PAREN_BASE,
    TRAP_NEGATIVE_ORDER_MAGNITUDE,
    TRAP_OUTSIDE_NEG_ABS_VALUE,
    TRAP_PEMDAS_LEFT_TO_RIGHT_MD_AS,
    TRAP_QUOTIENT_INTERNAL_ZERO,
    TRAP_ROUNDING_NINE_CARRY,
    TRAP_SUBTRACT_NEGATIVE_SIGN,
    TRAP_VERBAL_LESS_THAN_REVERSAL,
    op_decimal_arith,
    op_fraction_arith,
    op_integer_arith,
    op_linear_expr_combine_or_distribute,
    op_long_division_euclid,
    op_number_line_or_order,
    op_pemdas_eval,
    op_whole_place_or_word,
    start_trace,
)
from .schema import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    CrossTopicShiftPair,
    DomainPack,
    ModifierDef,
    QuestionArchetype,
    QuestionInstance,
    TopicSpec,
)
from .verifiers import (
    verify_algebraic_expression_instance,
    verify_number_line_or_ordering,
    verify_properties_of_operations,
    verify_real_number_sets,
    verify_signed_or_pemdas_eval,
    verify_whole_number_or_division,
)

# ---------------------------------------------------------------------------
# Pure-Python exact formatting & English number-word helpers
# ---------------------------------------------------------------------------

_ONES = (
    "", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
)
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
_SCALES = ("", "thousand", "million", "billion", "trillion")


def _chunk_to_words(n: int) -> str:
    parts: list[str] = []
    if n >= 100:
        parts.append(f"{_ONES[n // 100]} hundred")
        n %= 100
    if n >= 20:
        t = _TENS[n // 10]
        r = n % 10
        parts.append(f"{t}-{_ONES[r]}" if r else t)
    elif n > 0:
        parts.append(_ONES[n])
    return " ".join(parts)


def _int_to_words(n: int) -> str:
    if n == 0:
        return "zero"
    groups: list[str] = []
    idx = 0
    cur = n
    while cur > 0:
        rem = cur % 1000
        if rem:
            w = _chunk_to_words(rem)
            sc = _SCALES[idx]
            groups.append(f"{w} {sc}" if sc else w)
        cur //= 1000
        idx += 1
    return ", ".join(reversed(groups))


def _fmt_int_commas_tex(n: int) -> str:
    return f"{n:,}".replace(",", "{,}")


def _fmt_int_commas_txt(n: int) -> str:
    return f"{n:,}"


def _f_str(val: Fraction) -> str:
    return str(val.numerator) if val.denominator == 1 else f"{val.numerator}/{val.denominator}"


def _fmt_dec(val: Decimal) -> str:
    if val == 0:
        return "0"
    s = format(val.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _fmt_frac_tex(val: Fraction, *, mixed: bool = False) -> str:
    if val.denominator == 1:
        return str(val.numerator)
    neg = val < 0
    aval = abs(val)
    if mixed and aval.numerator > aval.denominator:
        w, r = divmod(aval.numerator, aval.denominator)
        body = rf"{w}\frac{{{r}}}{{{aval.denominator}}}"
    else:
        body = rf"\frac{{{aval.numerator}}}{{{aval.denominator}}}"
    return f"-{body}" if neg else body


def _fmt_frac_plain(val: Fraction, *, mixed: bool = False) -> str:
    if val.denominator == 1:
        return str(val.numerator)
    neg = val < 0
    aval = abs(val)
    if mixed and aval.numerator > aval.denominator:
        w, r = divmod(aval.numerator, aval.denominator)
        body = f"{w} {r}/{aval.denominator}"
    else:
        body = f"{aval.numerator}/{aval.denominator}"
    return f"-{body}" if neg else body


def _wrap_neg_tex(val_tex: str, is_neg: bool) -> str:
    return f"({val_tex})" if is_neg else val_tex


def _frac_paren_tex(val: Fraction) -> str:
    s = _fmt_frac_tex(val)
    return f"({s})" if val < 0 else s


def _fmt_dec_from_frac(val: Fraction) -> tuple[str, str]:
    d = Decimal(val.numerator) / Decimal(val.denominator)
    s = _fmt_dec(d)
    return s, s


def _fmt_coeff_var_tex(c: Fraction, var: str, *, power: int = 1, first: bool = True) -> str:
    if c == 0:
        return ""
    neg = c < 0
    ac = abs(c)
    vp = var if power == 1 else f"{var}^{{{power}}}"
    if ac == 1:
        mag = vp
    elif ac.denominator == 1:
        mag = f"{ac.numerator} {vp}"
    else:
        mag = rf"\frac{{{ac.numerator}}}{{{ac.denominator}}} {vp}"
    if first:
        return f"-{mag}" if neg else mag
    return f" - {mag}" if neg else f" + {mag}"


def _fmt_lin_terms_tex(terms: list[tuple[Fraction, str]]) -> tuple[str, str]:
    """Format list of (coeff, var_or_empty_or_pow) into (latex, plain) skipping zeros."""
    nz = [(c, v) for c, v in terms if c != 0]
    if not nz:
        return "0", "0"
    tex_parts: list[str] = []
    txt_parts: list[str] = []
    for idx, (c, v) in enumerate(nz):
        neg = c < 0
        ac = abs(c)
        if not v:
            mag_tex = _fmt_frac_tex(ac)
            mag_txt = _fmt_frac_plain(ac)
        else:
            v_plain = v.replace("{", "").replace("}", "")
            if ac == 1:
                mag_tex, mag_txt = v, v_plain
            elif ac.denominator == 1:
                mag_tex = f"{ac.numerator} {v}"
                mag_txt = f"{ac.numerator}{v_plain}"
            else:
                mag_tex = rf"\frac{{{ac.numerator}}}{{{ac.denominator}}} {v}"
                mag_txt = f"({ac.numerator}/{ac.denominator}){v_plain}"
        if idx == 0:
            tex_parts.append(f"-{mag_tex}" if neg else mag_tex)
            txt_parts.append(f"-{mag_txt}" if neg else mag_txt)
        else:
            tex_parts.append(f" - {mag_tex}" if neg else f" + {mag_tex}")
            txt_parts.append(f" - {mag_txt}" if neg else f" + {mag_txt}")
    return "".join(tex_parts), "".join(txt_parts)


def _fmt_signed_paren_tex(v: int | Fraction) -> str:
    if isinstance(v, int):
        return f"({v})" if v < 0 else str(v)
    s = _fmt_frac_tex(v)
    return f"({s})" if v < 0 else s


def _fmt_signed_paren_txt(v: int | Fraction) -> str:
    if isinstance(v, int):
        return f"({v})" if v < 0 else str(v)
    s = _fmt_frac_plain(v)
    return f"({s})" if v < 0 else s


def _make_rational_val(rng: random.Random, *, allow_neg: bool = True, dens: tuple[int, ...] = (2, 3, 4, 5, 6, 8, 10)) -> tuple[Fraction, str, str, bool]:
    """Return (Fraction, tex, plain, is_decimal)."""
    if rng.random() < 0.45:
        p = rng.choice([10, 100])
        num = rng.randint(2, 95 if p == 10 else 395)
        while num % p == 0:
            num += 1
        if allow_neg and rng.random() < 0.65:
            num = -num
        f = Fraction(num, p)
        s = _fmt_dec(Decimal(num) / Decimal(p))
        return f, s, s, True
    d = rng.choice(dens)
    n = rng.randint(1, d * 2 - 1)
    while math.gcd(n, d) != 1 or n % d == 0:
        n = rng.randint(1, d * 2 + 1)
    if allow_neg and rng.random() < 0.65:
        n = -n
    f = Fraction(n, d)
    return f, _fmt_frac_tex(f), _fmt_frac_plain(f), False


def _make_terminating_frac(rng: random.Random, *, allow_neg: bool = True, max_num: int = 19) -> Fraction:
    d = rng.choice([2, 4, 5, 8, 10])
    n = rng.randint(1, max_num)
    while n % d == 0 or math.gcd(n, d) != 1:
        n = rng.randint(1, max_num + 2)
    if allow_neg and rng.random() < 0.6:
        n = -n
    return Fraction(n, d)


# ---------------------------------------------------------------------------
# 1. whole_word_and_standard_form
# ---------------------------------------------------------------------------


def _gen_whole_word_and_standard_form(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)
    mode = rng.choice(["int_to_words", "words_to_int"])
    zero_periods = 0

    if frac < 0.35:
        val = rng.randint(1200, 98799)
    elif frac < 0.72:
        millions = rng.randint(2, 850)
        thousands = 0 if rng.random() < 0.35 else rng.randint(1, 909)
        ones = rng.randint(1, 999)
        if thousands == 0:
            zero_periods += 1
        elif thousands < 100:
            zero_periods += 1
        val = millions * 10**6 + thousands * 10**3 + ones
    else:
        if rng.random() < 0.55:
            billions = rng.randint(2, 94)
            millions = rng.choice([0, rng.randint(1, 909)])
            thousands = rng.randint(1, 909)
            ones = rng.randint(1, 999)
            zero_periods = sum(1 for g in (millions, thousands, ones) if g == 0 or g < 100)
            val = billions * 10**9 + millions * 10**6 + thousands * 10**3 + ones
        else:
            trillions = rng.randint(1, 9)
            billions = rng.choice([0, rng.randint(1, 49)])
            millions = rng.randint(10, 909)
            thousands = rng.choice([0, rng.randint(1, 89)])
            ones = rng.randint(1, 999)
            zero_periods = sum(1 for g in (billions, millions, thousands, ones) if g == 0 or g < 100)
            val = trillions * 10**12 + billions * 10**9 + millions * 10**6 + thousands * 10**3 + ones

    words = _int_to_words(val)
    n_digits = len(str(val))
    if mode == "int_to_words":
        prompt_tex = rf"\text{{Write the whole number in words: }} {_fmt_int_commas_tex(val)}"
        prompt_txt = f"Write the whole number in words: {_fmt_int_commas_txt(val)}"
        ans_tex = rf"\text{{{words}}}"
    else:
        prompt_tex = rf"\text{{Write the number in standard form (digits): {words}}}"
        prompt_txt = f"Write the number in standard form (digits): {words}"
        ans_tex = _fmt_int_commas_tex(val)

    builder.add_step(
        concepts=[("concept:place_value_periods", "place_value", 1.5, 1)],
        operations=[op_whole_place_or_word(n_digits, zero_periods=zero_periods)],
    )
    return QuestionInstance(
        archetype_id="whole_word_and_standard_form",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": mode, "value": val},
        sub_form=f"{mode}_{n_digits}d",
    )


# ---------------------------------------------------------------------------
# 2. whole_place_value_and_rounding
# ---------------------------------------------------------------------------

_PLACE_NAMES: tuple[tuple[int, str], ...] = (
    (0, "ones"),
    (1, "tens"),
    (2, "hundreds"),
    (3, "thousands"),
    (4, "ten-thousands"),
    (5, "hundred-thousands"),
    (6, "millions"),
    (7, "ten-millions"),
)


def _gen_whole_place_value_and_rounding(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)
    carry_chain = 0
    traps: list[NodeSpec] = []

    if frac < 0.35:
        if rng.random() < 0.45:
            # Distinct digits for place-value naming
            digits = rng.sample("1234567890", 5)
            if digits[0] == "0":
                digits[0], digits[1] = digits[1], digits[0]
            val = int("".join(digits))
            place_pow = rng.randint(0, 4)
            p_name = _PLACE_NAMES[place_pow][1]
            ans_d = str(val)[-(place_pow + 1)]
            prompt_tex = rf"\text{{In }} {_fmt_int_commas_tex(val)}\text{{, which digit is in the {p_name} place?}}"
            prompt_txt = f"In {_fmt_int_commas_txt(val)}, which digit is in the {p_name} place?"
            ans_tex = ans_d
            knobs: dict[str, Any] = {"mode": "place_digit", "value": val, "place_pow": place_pow}
            sub_form = "identify_digit"
        else:
            val = rng.randint(123, 9876)
            place_pow = rng.choice([1, 2])
            unit = 10 ** place_pow
            rounded = int((Decimal(val) / Decimal(unit)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) * unit
            p_name = "ten" if place_pow == 1 else "hundred"
            prompt_tex = rf"\text{{Round }} {_fmt_int_commas_tex(val)}\text{{ to the nearest {p_name}.}}"
            prompt_txt = f"Round {_fmt_int_commas_txt(val)} to the nearest {p_name}."
            ans_tex = _fmt_int_commas_tex(rounded)
            knobs = {"mode": "round_whole", "value": val, "unit": unit}
            sub_form = "round_basic"
    elif frac < 0.72:
        val = rng.randint(12400, 987654)
        place_pow = rng.choice([2, 3, 4])
        unit = 10 ** place_pow
        rounded = int((Decimal(val) / Decimal(unit)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) * unit
        p_name = {2: "hundred", 3: "thousand", 4: "ten-thousand"}[place_pow]
        prompt_tex = rf"\text{{Round }} {_fmt_int_commas_tex(val)}\text{{ to the nearest {p_name}.}}"
        prompt_txt = f"Round {_fmt_int_commas_txt(val)} to the nearest {p_name}."
        ans_tex = _fmt_int_commas_tex(rounded)
        knobs = {"mode": "round_whole", "value": val, "unit": unit}
        sub_form = "round_multi_digit"
    else:
        # 9-carry cascade across thousands/millions
        place_pow = rng.choice([2, 3, 4])
        unit = 10 ** place_pow
        nines = rng.choice([2, 3])
        prefix = rng.randint(1, 89)
        tail = rng.randint(5, 9) * (unit // 10) + rng.randint(1, max(1, unit // 10 - 1))
        val = prefix * (10 ** (place_pow + nines)) + (10 ** nines - 1) * unit + tail
        carry_chain = nines
        rounded = int((Decimal(val) / Decimal(unit)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) * unit
        p_name = {2: "hundred", 3: "thousand", 4: "ten-thousand"}[place_pow]
        prompt_tex = rf"\text{{Round }} {_fmt_int_commas_tex(val)}\text{{ to the nearest {p_name}.}}"
        prompt_txt = f"Round {_fmt_int_commas_txt(val)} to the nearest {p_name}."
        ans_tex = _fmt_int_commas_tex(rounded)
        knobs = {"mode": "round_whole", "value": val, "unit": unit}
        traps.append(TRAP_ROUNDING_NINE_CARRY)
        sub_form = "round_nine_carry"

    builder.add_step(
        concepts=[("concept:place_value_rounding", "place_value", 1.5 + 0.35 * (carry_chain > 0), 1)],
        operations=[op_whole_place_or_word(len(str(val)), carry_chain=carry_chain)],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="whole_place_value_and_rounding",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 3. whole_long_division_quotient_remainder
# ---------------------------------------------------------------------------

_DIV_CONTEXTS = (
    ("books", "shelf", "shelves", "hold"),
    ("apples", "crate", "crates", "hold"),
    ("tiles", "box", "boxes", "contain"),
    ("chairs", "row", "rows", "seat"),
    ("students", "bus", "buses", "seat"),
)


def _gen_whole_long_division_quotient_remainder(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)
    has_zero_q = False
    traps: list[NodeSpec] = []

    if frac < 0.35:
        divisor = rng.randint(3, 9)
        q = rng.randint(21, 98)
        r = rng.randint(1, divisor - 1)
        dividend = divisor * q + r
        ask = "q_and_r"
        prompt_tex = rf"\text{{Divide and write the quotient with remainder (use }} q\text{{ R }}r\text{{): }} {_fmt_int_commas_tex(dividend)} \div {divisor}"
        prompt_txt = f"Divide and write the quotient with remainder (use q R r): {_fmt_int_commas_txt(dividend)} / {divisor}"
        ans_tex = rf"{q}\text{{ R }}{r}"
        sub_form = "single_digit_divisor"
    elif frac < 0.72:
        if rng.random() < 0.55:
            divisor = rng.randint(4, 9)
            q = rng.randint(1, 9) * 100 + rng.randint(1, 9)
            r = rng.randint(1, divisor - 1)
            has_zero_q = True
            traps.append(TRAP_QUOTIENT_INTERNAL_ZERO)
        else:
            divisor = rng.randint(11, 29)
            q = rng.randint(42, 240)
            r = rng.randint(1, divisor - 1)
        dividend = divisor * q + r
        ask = "q_and_r"
        prompt_tex = rf"\text{{Divide and write the quotient with remainder (use }} q\text{{ R }}r\text{{): }} {_fmt_int_commas_tex(dividend)} \div {divisor}"
        prompt_txt = f"Divide and write the quotient with remainder (use q R r): {_fmt_int_commas_txt(dividend)} / {divisor}"
        ans_tex = rf"{_fmt_int_commas_tex(q)}\text{{ R }}{r}"
        sub_form = "two_digit_or_zero_q"
    else:
        if rng.random() < 0.5:
            divisor = rng.randint(105, 295)
            q = rng.randint(1, 4) * 100 + rng.randint(1, 9)
            r = rng.randint(1, divisor - 1)
            dividend = divisor * q + r
            has_zero_q = True
            traps.append(TRAP_QUOTIENT_INTERNAL_ZERO)
            ask = "q_and_r"
            prompt_tex = rf"\text{{Divide and write the quotient with remainder (use }} q\text{{ R }}r\text{{): }} {_fmt_int_commas_tex(dividend)} \div {divisor}"
            prompt_txt = f"Divide and write the quotient with remainder (use q R r): {_fmt_int_commas_txt(dividend)} / {divisor}"
            ans_tex = rf"{_fmt_int_commas_tex(q)}\text{{ R }}{r}"
            sub_form = "three_digit_divisor"
        else:
            item, unit_sg, unit_pl, verb = rng.choice(_DIV_CONTEXTS)
            divisor = rng.randint(14, 48)
            q = rng.randint(15, 160)
            r = rng.randint(1, divisor - 1)
            dividend = divisor * q + r
            if rng.random() < 0.5:
                ask = "containers_ceil"
                prompt_tex = rf"\text{{A warehouse packs }} {_fmt_int_commas_tex(dividend)}\text{{ {item} into {unit_pl} that each {verb} {divisor} {item}. How many {unit_pl} are needed to hold all of them?}}"
                prompt_txt = f"A warehouse packs {_fmt_int_commas_txt(dividend)} {item} into {unit_pl} that each {verb} {divisor} {item}. How many {unit_pl} are needed to hold all of them?"
                ans_tex = _fmt_int_commas_tex(q + 1)
            else:
                ask = "leftover"
                prompt_tex = rf"\text{{A school arranges }} {_fmt_int_commas_tex(dividend)}\text{{ {item} into full {unit_pl} of {divisor} each. How many {item} are left over?}}"
                prompt_txt = f"A school arranges {_fmt_int_commas_txt(dividend)} {item} into full {unit_pl} of {divisor} each. How many {item} are left over?"
                ans_tex = str(r)
            sub_form = "remainder_word_problem"

    builder.add_step(
        concepts=[("concept:euclidean_long_division", "whole_numbers", 1.7 + (0.4 if ask != "q_and_r" else 0.0), 2)],
        operations=[op_long_division_euclid(dividend, divisor, has_zero_in_quotient=has_zero_q)],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="whole_long_division_quotient_remainder",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "euclid_div", "dividend": dividend, "divisor": divisor, "ask": ask},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 4. arith_equal_groups_how_many_groups (SVG: tape_svg)
# ---------------------------------------------------------------------------

_MEAS_TEMPLATES = (
    ("trail mix", "bags", "cup"),
    ("ribbon", "pieces", "foot"),
    ("juice", "servings", "liter"),
    ("paint", "coats", "gallon"),
    ("rope", "lengths", "meter"),
)


def _gen_arith_equal_groups_how_many_groups(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    noun, grp_pl, unit = rng.choice(_MEAS_TEMPLATES)

    if frac < 0.35:
        d = rng.choice([2, 3, 4, 5])
        total = Fraction(rng.randint(2, 6), 1)
        size = Fraction(1, d)
        if has_mixed:
            total = Fraction(rng.randint(1, 3) * 2 + 1, 2)
            size = Fraction(1, 2)
    elif frac < 0.72:
        d = rng.choice([3, 4, 5, 6, 8])
        size_n = rng.randint(2, d - 1)
        while math.gcd(size_n, d) != 1:
            size_n = rng.randint(2, d - 1)
        mult = rng.randint(2, 5)
        size = Fraction(size_n, d)
        total = size * mult if not has_mixed else Fraction(rng.randint(d + 2, 3 * d - 1), d)
    else:
        d1, d2 = rng.sample([3, 4, 5, 6, 8, 9, 10], 2)
        size = Fraction(rng.randint(2, d2 - 1), d2)
        if has_mixed:
            total = Fraction(rng.randint(d1 + 1, 3 * d1 - 1), d1)
        else:
            total = Fraction(rng.randint(d1 + 1, 2 * d1 + 5), d1)

    ans = total / size
    t_tex = _fmt_frac_tex(total, mixed=has_mixed)
    s_tex = _fmt_frac_tex(size, mixed=False)
    t_txt = _fmt_frac_plain(total, mixed=has_mixed)
    s_txt = _fmt_frac_plain(size, mixed=False)
    ans_tex = _fmt_frac_tex(ans, mixed=has_mixed)

    if rng.random() < 0.5:
        prompt_tex = rf"\text{{A container holds }} {t_tex}\text{{ {unit}s of {noun}. Each group uses }} {s_tex}\text{{ {unit}. How many {grp_pl} can be made (as a reduced fraction or mixed number if needed)?}}"
        prompt_txt = f"A container holds {t_txt} {unit}s of {noun}. Each group uses {s_txt} {unit}. How many {grp_pl} can be made?"
    else:
        prompt_tex = rf"\text{{How many times as large as }} {s_tex}\text{{ {unit} is }} {t_tex}\text{{ {unit}s? Write your answer in simplest form.}}"
        prompt_txt = f"How many times as large as {s_txt} {unit} is {t_txt} {unit}s? Write your answer in simplest form."

    shown_parts = min(5, max(2, int(math.ceil(float(ans)))))
    svg = tape_svg(
        labels=[s_txt] * shown_parts,
        total=f"{t_txt} {unit}s",
        title=f"Groups of {s_txt} in {t_txt}",
    )
    builder.add_step(
        concepts=[("concept:measurement_division_groups", "fractions", 1.8, 2), ("concept:word_problem_setup", "word_problem", 1.2, 2)],
        operations=[op_fraction_arith([total.denominator, size.denominator], [total.numerator, size.numerator], kind="div")],
    )
    return QuestionInstance(
        archetype_id="arith_equal_groups_how_many_groups",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "equal_groups_div", "total": _f_str(total), "divisor": _f_str(size), "has_diagram": True},
        sub_form="how_many_groups" if not has_mixed else "how_many_groups_mixed",
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "tape", "total": t_txt, "part": s_txt}},
    )


# ---------------------------------------------------------------------------
# 5. arith_equal_groups_amount_per_group (SVG: tape_svg)
# ---------------------------------------------------------------------------

_PART_TEMPLATES = (
    ("flour", "cups", "batch", "batches"),
    ("water", "liters", "tank", "tanks"),
    ("mulch", "bags", "garden bed", "garden beds"),
    ("paint", "gallons", "wall", "walls"),
    ("fabric", "yards", "curtain", "curtains"),
)


def _gen_arith_equal_groups_amount_per_group(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    noun, unit, grp_sg, grp_pl = rng.choice(_PART_TEMPLATES)

    if frac < 0.35:
        g_int = rng.randint(2, 6)
        divisor = Fraction(g_int, 1)
        d = rng.choice([2, 3, 4, 5])
        total = Fraction(rng.randint(1, d * 2 - 1), d) if not has_mixed else Fraction(rng.randint(d + 1, 3 * d - 1), d)
        tape_labels = ["?"] * g_int
    elif frac < 0.72:
        k = rng.choice([2, 3, 4, 5, 6])
        divisor = Fraction(1, k)
        d = rng.choice([2, 3, 4, 5])
        total = Fraction(rng.randint(1, d * 2 - 1), d) if not has_mixed else Fraction(rng.randint(d + 1, 3 * d - 1), d)
        tape_labels = [_fmt_frac_plain(total, mixed=has_mixed)] + ["?"] * (k - 1)
    else:
        q = rng.choice([3, 4, 5, 6, 8])
        p = rng.randint(2, q - 1)
        while math.gcd(p, q) != 1:
            p = rng.randint(2, q - 1)
        divisor = Fraction(p, q)
        d = rng.choice([2, 3, 4, 5, 6])
        total = Fraction(rng.randint(2, d * 2 + 1), d) if not has_mixed else Fraction(rng.randint(d + 1, 3 * d + 1), d)
        tape_labels = [f"{p}/{q} = {_fmt_frac_plain(total, mixed=has_mixed)}"] + ["..."]

    ans = total / divisor
    t_tex = _fmt_frac_tex(total, mixed=has_mixed)
    g_tex = _fmt_frac_tex(divisor, mixed=False)
    t_txt = _fmt_frac_plain(total, mixed=has_mixed)
    g_txt = _fmt_frac_plain(divisor, mixed=False)
    ans_tex = _fmt_frac_tex(ans, mixed=has_mixed)

    if divisor.denominator == 1:
        prompt_tex = rf"{t_tex}\text{{ {unit} of {noun} are shared equally among {g_tex} {grp_pl}. How many {unit} are in 1 {grp_sg}?}}"
        prompt_txt = f"{t_txt} {unit} of {noun} are shared equally among {g_txt} {grp_pl}. How many {unit} are in 1 {grp_sg}?"
    else:
        prompt_tex = rf"{t_tex}\text{{ {unit} of {noun} fill }} {g_tex}\text{{ of a {grp_sg}. How many {unit} are needed for 1 full {grp_sg}?}}"
        prompt_txt = f"{t_txt} {unit} of {noun} fill {g_txt} of a {grp_sg}. How many {unit} are needed for 1 full {grp_sg}?"
    prompt_tex = r"\text{}" + prompt_tex

    svg = tape_svg(labels=tape_labels, total=f"1 {grp_sg} = ?" if divisor.denominator > 1 else f"{t_txt} {unit}")
    builder.add_step(
        concepts=[("concept:partitive_division_per_group", "fractions", 1.9, 2), ("concept:word_problem_setup", "word_problem", 1.3, 2)],
        operations=[op_fraction_arith([total.denominator, divisor.denominator], [total.numerator, divisor.numerator], kind="div")],
    )
    return QuestionInstance(
        archetype_id="arith_equal_groups_amount_per_group",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "equal_groups_div", "total": _f_str(total), "divisor": _f_str(divisor), "has_diagram": True},
        sub_form="amount_per_group_int" if divisor.denominator == 1 else "amount_per_group_frac",
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "tape", "total": t_txt, "groups": g_txt}},
    )


# ---------------------------------------------------------------------------
# 6. numline_read_and_locate_points (SVG: number_line_points_svg)
# ---------------------------------------------------------------------------


def _gen_numline_read_and_locate_points(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    label = rng.choice(["A", "B", "P", "M", "K", "Q"])
    traps: list[NodeSpec] = []

    if has_rat or frac >= 0.72:
        sub = rng.choice([2, 4, 5]) if not has_rat else rng.choice([4, 5, 10])
        min_v, max_v, step = -3, 3, 1.0
        base = rng.randint(-3, 2)
        off = rng.randint(1, sub - 1)
        val = Fraction(base * sub + off, sub)
        if val < 0:
            traps.append(TRAP_NEGATIVE_ORDER_MAGNITUDE)
        as_dec = sub in (2, 5, 10) and rng.random() < 0.5
        if as_dec:
            ans_tex, _ = _fmt_dec_from_frac(val)
            fmt_hint = "as a decimal"
        else:
            ans_tex = _fmt_frac_tex(val, mixed=False)
            fmt_hint = "as a reduced fraction"
        prompt_tex = rf"\text{{Give the coordinate of point {label} on the number line ({fmt_hint}).}}"
        prompt_txt = f"Give the coordinate of point {label} on the number line ({fmt_hint})."
    elif frac < 0.35:
        min_v, max_v, step, sub = -6, 6, 1.0, 1
        val_i = rng.choice([x for x in range(-5, 6) if x != 0])
        val = Fraction(val_i, 1)
        ans_tex = str(val_i)
        prompt_tex = rf"\text{{What integer is represented by point {label} on the number line?}}"
        prompt_txt = f"What integer is represented by point {label} on the number line?"
    else:
        step = rng.choice([2.0, 5.0])
        sub = 2
        half_span = 4 if step == 2.0 else 3
        min_v, max_v = int(-half_span * step), int(half_span * step)
        k = rng.choice([x for x in range(-half_span * 2 + 1, half_span * 2) if x != 0])
        val = Fraction(int(k * step), 2)
        ans_tex, _ = _fmt_dec_from_frac(val) if val.denominator != 1 else (str(val.numerator), str(val.numerator))
        prompt_tex = rf"\text{{Give the coordinate of point {label} on the number line.}}"
        prompt_txt = f"Give the coordinate of point {label} on the number line."

    svg = number_line_points_svg(
        min_v, max_v, [(float(val), label)], tick_step=step, sub_ticks=sub, title=f"Point {label}"
    )
    builder.add_step(
        concepts=[("concept:signed_number_line_position", "number_line_opposites_abs", 1.5 + (0.3 if sub > 1 else 0.0), 2)],
        operations=[op_number_line_or_order(1, [float(max_v), abs(float(val))], sub_divisions=sub)],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="numline_read_and_locate_points",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "read_point", "expected": _f_str(val), "has_diagram": True},
        sub_form="rational_tick" if sub > 1 else "integer_tick",
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "number_line", "value": float(val), "label": label}},
    )


# ---------------------------------------------------------------------------
# 7. numline_signed_context_and_hops (SVG: number_line_points_svg)
# ---------------------------------------------------------------------------


def _gen_numline_signed_context_and_hops(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        mag = rng.randint(3, 28)
        ctx = rng.choice([
            (f"A submarine cruises {mag} meters below sea level. Write this elevation as a signed integer.", -mag, "elevation"),
            (f"The morning temperature was {mag} degrees Fahrenheit below zero. Write this temperature as a signed integer.", -mag, "temp"),
            (f"A hiker stands {mag} meters above sea level. Write this elevation as a signed integer.", mag, "elevation_pos"),
            (f"A bank account receives a deposit of {mag} dollars. Write this change as a signed integer.", mag, "bank_pos"),
            (f"A bank account has a withdrawal of {mag} dollars. Write this change as a signed integer.", -mag, "bank_neg"),
        ])
        sent, ans_i, ctx_id = ctx
        ans = Fraction(ans_i, 1)
        lo = min(-10, -mag - 4) if ans_i < 0 else -4
        hi = max(10, mag + 4) if ans_i > 0 else 4
        step = 2.0 if (hi - lo) <= 24 else 5.0
        lo = int(math.floor(lo / step) * step)
        hi = int(math.ceil(hi / step) * step)
        svg = number_line_points_svg(lo, hi, [(float(ans_i), "?")], tick_step=step, title="Reference 0")
        prompt_tex, prompt_txt = rf"\text{{{sent}}}", sent
        ans_tex = str(ans_i)
        sub_form = "signed_represent"
        ops: list[NodeSpec] = [op_number_line_or_order(1, [mag])]
    elif frac < 0.72:
        start = -rng.randint(2, 7) if rng.random() < 0.6 else rng.randint(2, 7)
        if has_rat:
            hop = Fraction(rng.randint(3, 9) * 2 + 1, 2) * (-1 if start > 0 else 1)
            start_f = Fraction(start, 1)
        else:
            hop = Fraction(rng.randint(abs(start) + 1, abs(start) + 6) * (-1 if start > 0 else 1), 1)
            start_f = Fraction(start, 1)
        ans = start_f + hop
        dir_word = "rises" if hop > 0 else "drops"
        mag_s = _fmt_dec_from_frac(abs(hop))[0]
        sent = f"A thermometer starts at {start} degrees C and {dir_word} by {mag_s} degrees C. What is the new temperature?"
        lo = int(math.floor(min(float(start_f), float(ans), -2) - 1))
        hi = int(math.ceil(max(float(start_f), float(ans), 2) + 1))
        svg = number_line_points_svg(
            lo, hi,
            [(float(start_f), "Start"), (float(ans), "End")],
            tick_step=1.0 if (hi - lo) <= 14 else 2.0,
            hops=[(float(start_f), float(ans), f"{'+' if hop > 0 else '-'}{mag_s}")],
            title="Temperature Change",
        )
        prompt_tex, prompt_txt = rf"\text{{{sent}}}", sent
        ans_tex = _fmt_dec_from_frac(ans)[0] if ans.denominator != 1 else str(ans.numerator)
        ctx_id = "temp_hop"
        sub_form = "signed_hop_crossing_zero"
        ops = [op_number_line_or_order(2, [abs(float(start_f)), abs(float(hop)), abs(float(ans))], sub_divisions=2 if has_rat else 1)]
    else:
        pos_a = rng.randint(8, 35)
        neg_b = -rng.randint(5, 29)
        if has_rat:
            pa = Fraction(pos_a * 2 + 1, 2)
            nb = Fraction(neg_b * 2 - 1, 2)
        else:
            pa, nb = Fraction(pos_a, 1), Fraction(neg_b, 1)
        ans = pa - nb  # positive vertical distance
        pa_s, _ = _fmt_dec_from_frac(pa)
        nb_s, _ = _fmt_dec_from_frac(nb)
        sent = f"A drone flies at {pa_s} meters above sea level directly above a diver at {nb_s} meters elevation. What is the vertical distance in meters between them?"
        lo = int(math.floor(float(nb) / 5.0) * 5) - 5
        hi = int(math.ceil(float(pa) / 5.0) * 5) + 5
        svg = number_line_points_svg(
            lo, hi,
            [(float(nb), "Diver"), (float(pa), "Drone")],
            tick_step=10.0 if (hi - lo) > 40 else 5.0,
            hops=[(float(nb), float(pa), "?")],
            title="Vertical Distance",
        )
        prompt_tex, prompt_txt = rf"\text{{{sent}}}", sent
        ans_tex = _fmt_dec_from_frac(ans)[0] if ans.denominator != 1 else str(ans.numerator)
        ctx_id = "vertical_distance"
        sub_form = "distance_across_zero"
        ops = [op_number_line_or_order(2, [float(pa), abs(float(nb))], has_abs=True)]

    builder.add_step(
        concepts=[("concept:signed_context_number_line", "number_line_opposites_abs", 1.7 + (0.35 if sub_form == "distance_across_zero" else 0.0), 2), ("concept:word_problem_setup", "word_problem", 1.2, 2)],
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="numline_signed_context_and_hops",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "signed_context", "expected": _f_str(ans), "has_diagram": True},
        sub_form=sub_form,
        context_id=ctx_id,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "number_line_context", "sub_form": sub_form}},
    )


# ---------------------------------------------------------------------------
# 8. num_opposites_and_double_negation
# ---------------------------------------------------------------------------


def _gen_num_opposites_and_double_negation(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        if has_rat:
            val, v_tex, v_txt, _ = _make_rational_val(rng, allow_neg=True)
        else:
            vi = rng.choice([x for x in range(-29, 30) if x != 0])
            val, v_tex, v_txt = Fraction(vi, 1), str(vi), str(vi)
        ans = -val
        prompt_tex = rf"\text{{Find the opposite of: }} {v_tex}"
        prompt_txt = f"Find the opposite of: {v_txt}"
        sub_form = "single_opposite"
        depth = 1
    elif frac < 0.72:
        if has_rat:
            val, v_tex, v_txt, _ = _make_rational_val(rng, allow_neg=False)
        else:
            vi = rng.randint(4, 65)
            val, v_tex, v_txt = Fraction(vi, 1), str(vi), str(vi)
        if rng.random() < 0.55:
            ans = val
            prompt_tex = rf"\text{{Simplify: }} -(-{v_tex})"
            prompt_txt = f"Simplify: -(-{v_txt})"
        else:
            ans = -val
            prompt_tex = rf"\text{{Find the opposite of the opposite of: }} -{v_tex}"
            prompt_txt = f"Find the opposite of the opposite of: -{v_txt}"
        sub_form = "double_negation"
        depth = 2
    else:
        var = pick_var(rng, settings)
        if has_rat:
            val, v_tex, v_txt, _ = _make_rational_val(rng, allow_neg=True)
        else:
            vi = rng.randint(-85, -3) if rng.random() < 0.7 else rng.randint(3, 85)
            val, v_tex, v_txt = Fraction(vi, 1), str(vi), str(vi)
        if rng.random() < 0.5:
            ans = -val
            prompt_tex = rf"\text{{Evaluate }} -{var}\text{{ when }} {var} = {v_tex}\text{{.}}"
            prompt_txt = f"Evaluate -{var} when {var} = {v_txt}."
            depth = 2
        else:
            ans = val
            prompt_tex = rf"\text{{Evaluate }} -(-{var})\text{{ when }} {var} = {v_tex}\text{{.}}"
            prompt_txt = f"Evaluate -(-{var}) when {var} = {v_txt}."
            depth = 3
        sub_form = "evaluate_neg_var"

    ans_tex = _fmt_frac_tex(ans) if "/" in _f_str(ans) else str(ans.numerator)
    if has_rat and ans.denominator in (2, 4, 5, 10, 20, 25, 50, 100) and "." in v_txt:
        ans_tex, _ = _fmt_dec_from_frac(ans)

    builder.add_step(
        concepts=[("concept:opposite_and_double_negation", "number_line_opposites_abs", 1.3 + 0.3 * depth, 2)],
        operations=[op_number_line_or_order(depth, [abs(float(val))], sub_divisions=2 if has_rat else 1)],
    )
    return QuestionInstance(
        archetype_id="num_opposites_and_double_negation",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "opposite", "expected": _f_str(ans)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 9. num_absolute_value_evaluate
# ---------------------------------------------------------------------------


def _gen_num_absolute_value_evaluate(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    traps: list[NodeSpec] = []

    if frac < 0.35:
        if has_rat:
            v, v_tex, v_txt, _ = _make_rational_val(rng, allow_neg=True)
        else:
            vi = rng.choice([x for x in range(-49, 50) if x != 0])
            v, v_tex, v_txt = Fraction(vi, 1), str(vi), str(vi)
        ans = abs(v)
        expr_tex = rf"\lvert {v_tex} \rvert"
        prompt_tex = rf"\text{{Evaluate: }} {expr_tex}"
        prompt_txt = f"Evaluate: |{v_txt}|"
        sub_form = "single_abs"
        mags = [abs(float(v))]
        cnt = 1
    elif frac < 0.72:
        if has_rat:
            v, v_tex, v_txt, _ = _make_rational_val(rng, allow_neg=True)
            v = -abs(v)
            v_tex = f"-{_fmt_frac_tex(abs(v))}" if "." not in v_tex else f"-{_fmt_dec_from_frac(abs(v))[0]}"
            v_txt = v_tex.replace(r"\frac{", "").replace("}{", "/").replace("}", "")
        else:
            vi = -rng.randint(3, 65)
            v, v_tex, v_txt = Fraction(vi, 1), str(vi), str(vi)
        traps.append(TRAP_OUTSIDE_NEG_ABS_VALUE)
        if rng.random() < 0.65:
            ans = -abs(v)
            expr_tex = rf"-\lvert {v_tex} \rvert"
            prompt_tex = rf"\text{{Evaluate: }} {expr_tex}"
            prompt_txt = f"Evaluate: -|{v_txt}|"
        else:
            var = pick_var(rng, settings)
            ans = -abs(v)
            expr_tex = rf"-\lvert {v_tex} \rvert"
            prompt_tex = rf"\text{{Evaluate }} -\lvert {var} \rvert\text{{ when }} {var} = {v_tex}\text{{.}}"
            prompt_txt = f"Evaluate -|{var}| when {var} = {v_txt}."
        sub_form = "neg_outside_abs"
        mags = [abs(float(v))]
        cnt = 2
    else:
        a = rng.randint(2, 6)
        b = -rng.randint(4, 15)
        c = rng.randint(5, 18)
        d = rng.randint(2, 9)
        if rng.random() < 0.5:
            ans = Fraction(abs(c - d) - abs(b), 1)
            expr_tex = rf"\lvert {c} - {d} \rvert - \lvert {b} \rvert"
            prompt_tex = rf"\text{{Evaluate: }} {expr_tex}"
            prompt_txt = f"Evaluate: |{c} - {d}| - |{b}|"
        else:
            ans = Fraction(a * abs(b) - abs(-c), 1)
            expr_tex = rf"{a}\lvert {b} \rvert - \lvert -{c} \rvert"
            prompt_tex = rf"\text{{Evaluate: }} {expr_tex}"
            prompt_txt = f"Evaluate: {a}|{b}| - |-{c}|"
        traps.append(TRAP_OUTSIDE_NEG_ABS_VALUE)
        sub_form = "combined_abs"
        mags = [a, abs(b), c, d]
        cnt = 3

    ans_tex = _fmt_frac_tex(ans)
    if has_rat and ans.denominator > 1 and "." in expr_tex:
        ans_tex, _ = _fmt_dec_from_frac(ans)

    builder.add_step(
        concepts=[("concept:absolute_value_distance", "number_line_opposites_abs", 1.5 + 0.3 * (cnt - 1), 2)],
        operations=[op_number_line_or_order(cnt, mags, has_abs=True, sub_divisions=2 if has_rat else 1)],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="num_absolute_value_evaluate",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "abs_eval", "expected": _f_str(ans), "expr_tex": expr_tex},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 10. num_compare_signed_rationals
# ---------------------------------------------------------------------------


def _gen_num_compare_signed_rationals(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    traps: list[NodeSpec] = []

    if has_rat or frac >= 0.72:
        if rng.random() < 0.5:
            # Close negative decimals (e.g. -0.83 vs -0.803)
            base_d = rng.randint(1, 9)
            a_int = rng.randint(1, 9)
            b_int = rng.randint(1, 9)
            while b_int == a_int:
                b_int = rng.randint(1, 9)
            if rng.random() < 0.5:
                lv = -Decimal(f"0.{base_d}{a_int}")
                rv = -Decimal(f"0.{base_d}0{a_int}")
            else:
                lv = -Decimal(f"0.{base_d}{a_int}")
                rv = -Decimal(f"0.{base_d}{b_int}")
            left, right = Fraction(lv), Fraction(rv)
            lt, rt = _fmt_dec(lv), _fmt_dec(rv)
            lp, rp = lt, rt
        else:
            d1, d2 = rng.sample([3, 4, 5, 6, 8, 9, 10, 12], 2)
            n1 = rng.randint(1, d1 - 1)
            n2 = rng.randint(1, d2 - 1)
            left, right = -Fraction(n1, d1), -Fraction(n2, d2)
            lt, rt = _fmt_frac_tex(left), _fmt_frac_tex(right)
            lp, rp = _fmt_frac_plain(left), _fmt_frac_plain(right)
        traps.append(TRAP_NEGATIVE_ORDER_MAGNITUDE)
        sub_form = "compare_neg_rationals"
        sub_div = 4
    elif frac < 0.35:
        a = rng.randint(1, 20)
        b = -rng.randint(1, 20)
        if rng.random() < 0.5:
            a, b = b, a
        left, right = Fraction(a, 1), Fraction(b, 1)
        lt = lp = str(a)
        rt = rp = str(b)
        sub_form = "compare_opp_signs"
        sub_div = 1
    else:
        a = -rng.randint(2, 48)
        b = -rng.randint(2, 48)
        while b == a:
            b = -rng.randint(2, 48)
        left, right = Fraction(a, 1), Fraction(b, 1)
        lt = lp = str(a)
        rt = rp = str(b)
        traps.append(TRAP_NEGATIVE_ORDER_MAGNITUDE)
        sub_form = "compare_two_neg_ints"
        sub_div = 1

    sym = "<" if left < right else (">" if left > right else "=")
    prompt_tex = rf"\text{{Compare using }} <,\; >,\; \text{{or }} =\text{{: }} {lt} \;\square\; {rt}"
    prompt_txt = f"Compare using <, >, or =: {lp} ___ {rp}"
    builder.add_step(
        concepts=[("concept:compare_signed_order", "number_line_opposites_abs", 1.5 + (0.35 if sub_div > 1 else 0.0), 2)],
        operations=[op_number_line_or_order(
            2 if sub_div == 1 else 3,
            [abs(float(left)), abs(float(right))]
            if sub_div == 1
            else [max(16, left.denominator, right.denominator), abs(left.numerator), abs(right.numerator)],
            sub_divisions=sub_div,
        )],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="num_compare_signed_rationals",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=sym,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "compare", "left_val": _f_str(left), "right_val": _f_str(right)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 11. num_compare_with_absolute_value
# ---------------------------------------------------------------------------


def _gen_num_compare_with_absolute_value(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    def _pick_mag() -> tuple[Fraction, str, str]:
        if has_rat:
            f, tx, pl, _ = _make_rational_val(rng, allow_neg=False)
            return f, tx, pl
        vi = rng.randint(2, 35)
        return Fraction(vi, 1), str(vi), str(vi)

    a, at, ap = _pick_mag()
    b, bt, bp = _pick_mag()
    while b == a:
        b, bt, bp = _pick_mag()

    if frac < 0.35:
        if rng.random() < 0.5:
            lt, lp, lv = rf"\lvert -{at} \rvert", f"|-{ap}|", a
            rt, rp, rv = at, ap, a
        else:
            lt, lp, lv = rf"\lvert -{at} \rvert", f"|-{ap}|", a
            rt, rp, rv = f"-{at}", f"-{ap}", -a
        sub_form = "abs_vs_signed"
        cnt = 1
    elif frac < 0.72:
        if rng.random() < 0.55:
            lt, lp, lv = rf"-\lvert -{at} \rvert", f"-|-{ap}|", -a
            rt, rp, rv = f"-(-{at})", f"-(-{ap})", a
        else:
            lt, lp, lv = rf"\lvert -{at} \rvert", f"|-{ap}|", a
            rt, rp, rv = rf"\lvert {bt} \rvert", f"|{bp}|", b
        sub_form = "neg_abs_vs_double_neg"
        cnt = 2
    else:
        if rng.random() < 0.5:
            lt, lp, lv = rf"-\lvert -{at} \rvert", f"-|-{ap}|", -a
            rt, rp, rv = rf"-\lvert {bt} \rvert", f"-|{bp}|", -b
        else:
            c_i = rng.randint(1, 5)
            d_i = c_i + rng.randint(1, 6)
            lt, lp, lv = rf"\lvert {c_i} - {d_i} \rvert", f"|{c_i} - {d_i}|", Fraction(abs(c_i - d_i), 1)
            rt, rp, rv = rf"-\lvert -{at} \rvert", f"-|-{ap}|", -a
        sub_form = "compare_neg_abs_pairs"
        cnt = 3

    if rng.random() < 0.5:
        lt, rt = rt, lt
        lp, rp = rp, lp
        lv, rv = rv, lv

    sym = "<" if lv < rv else (">" if lv > rv else "=")
    prompt_tex = rf"\text{{Compare using }} <,\; >,\; \text{{or }} =\text{{: }} {lt} \;\square\; {rt}"
    prompt_txt = f"Compare using <, >, or =: {lp} ___ {rp}"
    builder.add_step(
        concepts=[("concept:compare_absolute_value", "number_line_opposites_abs", 1.65 + 0.25 * (cnt - 1), 2)],
        operations=[op_number_line_or_order(cnt + 1, [float(a), float(b)], has_abs=True, sub_divisions=2 if has_rat else 1)],
        traps=[TRAP_OUTSIDE_NEG_ABS_VALUE],
    )
    return QuestionInstance(
        archetype_id="num_compare_with_absolute_value",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=sym,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "compare", "left_val": _f_str(lv), "right_val": _f_str(rv)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 12. num_order_signed_rationals
# ---------------------------------------------------------------------------


def _gen_num_order_signed_rationals(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    count = 3 if frac < 0.35 else (4 if frac < 0.72 else 5)
    direction = "asc" if frac < 0.72 else rng.choice(["asc", "desc"])
    dir_phrase = "least to greatest" if direction == "asc" else "greatest to least"

    items: list[tuple[Fraction, str, str]] = []
    seen_vals: set[Fraction] = set()
    while len(items) < count:
        if has_rat or (frac >= 0.72 and len(items) < 2):
            f, tx, pl, _ = _make_rational_val(rng, allow_neg=True, dens=(2, 3, 4, 5, 6, 8))
        else:
            vi = rng.randint(-15 - int(frac * 15), 15 + int(frac * 15))
            f, tx, pl = Fraction(vi, 1), str(vi), str(vi)
        if f not in seen_vals:
            seen_vals.add(f)
            items.append((f, tx, pl))

    rng.shuffle(items)
    ordered = sorted(items, key=lambda it: it[0], reverse=(direction == "desc"))
    prompt_list_tex = ",\\; ".join(it[1] for it in items)
    prompt_list_txt = ", ".join(it[2] for it in items)
    ans_tex = ", ".join(it[1] for it in ordered)

    prompt_tex = rf"\text{{Order from {dir_phrase}: }} {prompt_list_tex}"
    prompt_txt = f"Order from {dir_phrase}: {prompt_list_txt}"
    builder.add_step(
        concepts=[("concept:order_signed_rationals", "number_line_opposites_abs", 1.55 + 0.25 * (count - 3), 2)],
        operations=[op_number_line_or_order(count, [abs(float(it[0])) for it in items], sub_divisions=2 if (has_rat or frac >= 0.72) else 1)],
        traps=[TRAP_NEGATIVE_ORDER_MAGNITUDE],
    )
    return QuestionInstance(
        archetype_id="num_order_signed_rationals",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "mode": "order_list",
            "direction": direction,
            "item_tex": [it[1] for it in items],
            "item_vals": [_f_str(it[0]) for it in items],
        },
        sub_form=f"order_{count}_{direction}",
    )


# ---------------------------------------------------------------------------
# 13. num_order_with_absolute_value
# ---------------------------------------------------------------------------


def _gen_num_order_with_absolute_value(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    count = 3 if frac < 0.35 else (4 if frac < 0.72 else 5)
    direction = "asc" if frac < 0.72 else rng.choice(["asc", "desc"])
    dir_phrase = "least to greatest" if direction == "asc" else "greatest to least"

    items: list[tuple[Fraction, str, str]] = []
    seen_vals: set[Fraction] = set()
    templates = ("abs_neg", "neg_abs", "plain_neg", "plain_pos", "double_neg")
    while len(items) < count:
        kind = templates[len(items) % len(templates)] if len(items) < 4 else rng.choice(templates)
        if has_rat:
            mag, mt, mp, _ = _make_rational_val(rng, allow_neg=False, dens=(2, 4, 5, 8))
        else:
            mi = rng.randint(1, 14 + int(frac * 18))
            mag, mt, mp = Fraction(mi, 1), str(mi), str(mi)
        if kind == "abs_neg":
            val, tx, pl = mag, rf"\lvert -{mt} \rvert", f"|-{mp}|"
        elif kind == "neg_abs":
            val, tx, pl = -mag, rf"-\lvert -{mt} \rvert", f"-|-{mp}|"
        elif kind == "plain_neg":
            val, tx, pl = -mag, f"-{mt}", f"-{mp}"
        elif kind == "double_neg":
            val, tx, pl = mag, f"-(-{mt})", f"-(-{mp})"
        else:
            val, tx, pl = mag, mt, mp
        if val not in seen_vals:
            seen_vals.add(val)
            items.append((val, tx, pl))

    rng.shuffle(items)
    ordered = sorted(items, key=lambda it: it[0], reverse=(direction == "desc"))
    prompt_list_tex = ",\\; ".join(it[1] for it in items)
    prompt_list_txt = ", ".join(it[2] for it in items)
    ans_tex = ", ".join(it[1] for it in ordered)

    prompt_tex = rf"\text{{Order from {dir_phrase}: }} {prompt_list_tex}"
    prompt_txt = f"Order from {dir_phrase}: {prompt_list_txt}"
    builder.add_step(
        concepts=[("concept:order_with_absolute_value", "number_line_opposites_abs", 1.7 + 0.25 * (count - 3), 2)],
        operations=[op_number_line_or_order(count, [abs(float(it[0])) for it in items], has_abs=True, sub_divisions=2 if has_rat else 1)],
        traps=[TRAP_OUTSIDE_NEG_ABS_VALUE],
    )
    return QuestionInstance(
        archetype_id="num_order_with_absolute_value",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "mode": "order_list",
            "direction": direction,
            "item_tex": [it[1] for it in items],
            "item_vals": [_f_str(it[0]) for it in items],
        },
        sub_form=f"order_abs_{count}_{direction}",
    )


# ---------------------------------------------------------------------------
# 14. real_classify_number_sets
# ---------------------------------------------------------------------------

_NON_SQUARES = tuple(n for n in range(2, 130) if math.isqrt(n) ** 2 != n)


def _gen_real_classify_number_sets(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)

    if frac < 0.35:
        choice = rng.choice(["pos_int", "zero", "neg_int", "simple_frac", "term_dec"])
        if choice == "pos_int":
            v = rng.randint(1, 95)
            tex, txt = str(v), str(v)
            knobs: dict[str, Any] = {"kind": "int", "val": v}
            sets = ("Natural", "Whole", "Integer", "Rational", "Real")
        elif choice == "zero":
            tex, txt = "0", "0"
            knobs = {"kind": "int", "val": 0}
            sets = ("Whole", "Integer", "Rational", "Real")
        elif choice == "neg_int":
            v = -rng.randint(1, 85)
            tex, txt = str(v), str(v)
            knobs = {"kind": "int", "val": v}
            sets = ("Integer", "Rational", "Real")
        elif choice == "simple_frac":
            d = rng.choice([2, 3, 4, 5, 6, 7, 8, 9])
            n = rng.randint(1, d * 3 - 1)
            while n % d == 0 or math.gcd(n, d) != 1:
                n = rng.randint(1, d * 3)
            if rng.random() < 0.5:
                n = -n
            f = Fraction(n, d)
            tex, txt = _fmt_frac_tex(f), _fmt_frac_plain(f)
            knobs = {"kind": "rational_non_int", "val": _f_str(f)}
            sets = ("Rational", "Real")
        else:
            p = rng.choice([10, 100])
            num = rng.randint(11, 899)
            while num % p == 0:
                num += 1
            if rng.random() < 0.5:
                num = -num
            f = Fraction(num, p)
            tex = txt = _fmt_dec(Decimal(num) / Decimal(p))
            knobs = {"kind": "rational_non_int", "val": _f_str(f)}
            sets = ("Rational", "Real")
        sub_form = "direct_real_set"
        rad_mag = 10
    elif frac < 0.72:
        choice = rng.choice(["sqrt_pos", "sqrt_neg", "sqrt_irr", "repeat_dec"])
        if choice == "sqrt_pos":
            k = rng.randint(2, 16)
            tex, txt = rf"\sqrt{{{k * k}}}", f"sqrt({k * k})"
            knobs = {"kind": "sqrt_int", "radicand": k * k, "sign": 1}
            sets = ("Natural", "Whole", "Integer", "Rational", "Real")
            rad_mag = k * k
        elif choice == "sqrt_neg":
            k = rng.randint(2, 15)
            tex, txt = rf"-\sqrt{{{k * k}}}", f"-sqrt({k * k})"
            knobs = {"kind": "sqrt_int", "radicand": k * k, "sign": -1}
            sets = ("Integer", "Rational", "Real")
            rad_mag = k * k
        elif choice == "sqrt_irr":
            n = rng.choice(_NON_SQUARES[:45])
            sign = -1 if rng.random() < 0.35 else 1
            tex = rf"-\sqrt{{{n}}}" if sign < 0 else rf"\sqrt{{{n}}}"
            txt = f"-sqrt({n})" if sign < 0 else f"sqrt({n})"
            knobs = {"kind": "sqrt_int", "radicand": n, "sign": sign}
            sets = ("Irrational", "Real")
            rad_mag = n
        else:
            whole = rng.randint(0, 6)
            rep = rng.randint(1, 8)
            f = Fraction(whole * 9 + rep, 9)
            neg = rng.random() < 0.45
            if neg:
                f = -f
            tex = rf"{'-' if neg else ''}{whole}.\overline{{{rep}}}"
            txt = f"{'-' if neg else ''}{whole}.{rep}..."
            knobs = {"kind": "rational_non_int", "val": _f_str(f)}
            sets = ("Rational", "Real")
            rad_mag = 25
        sub_form = "radical_or_repeating"
    else:
        choice = rng.choice(["reducible_neg_frac", "reducible_pos_frac", "pi_mult", "big_sqrt_irr", "repeat_two_digit"])
        if choice in ("reducible_neg_frac", "reducible_pos_frac"):
            den = rng.randint(3, 14)
            q = rng.randint(2, 12)
            num = -q * den if choice == "reducible_neg_frac" else q * den
            tex, txt = rf"\frac{{{num}}}{{{den}}}", f"{num}/{den}"
            knobs = {"kind": "reducible_quotient", "num": num, "den": den}
            sets = ("Integer", "Rational", "Real") if num < 0 else ("Natural", "Whole", "Integer", "Rational", "Real")
            rad_mag = abs(num)
        elif choice == "pi_mult":
            k = rng.choice([-4, -3, -2, -1, 1, 2, 3, 5])
            if rng.random() < 0.4:
                d = rng.choice([2, 3, 4])
                f = Fraction(k, d)
                tex = rf"\frac{{{k}\pi}}{{{d}}}" if abs(k) != 1 else (rf"-\frac{{\pi}}{{{d}}}" if k < 0 else rf"\frac{{\pi}}{{{d}}}")
                txt = f"({k}*pi)/{d}"
            else:
                f = Fraction(k, 1)
                tex = r"\pi" if k == 1 else (r"-\pi" if k == -1 else rf"{k}\pi")
                txt = "pi" if k == 1 else ("-pi" if k == -1 else f"{k}*pi")
            knobs = {"kind": "pi_multiple", "coeff": _f_str(f)}
            sets = ("Irrational", "Real")
            rad_mag = 60
        elif choice == "big_sqrt_irr":
            n = rng.choice(_NON_SQUARES[30:])
            sign = -1 if rng.random() < 0.4 else 1
            tex = rf"-\sqrt{{{n}}}" if sign < 0 else rf"\sqrt{{{n}}}"
            txt = f"-sqrt({n})" if sign < 0 else f"sqrt({n})"
            knobs = {"kind": "sqrt_int", "radicand": n, "sign": sign}
            sets = ("Irrational", "Real")
            rad_mag = n
        else:
            whole = rng.randint(0, 9)
            rep = rng.randint(12, 98)
            while rep % 11 == 0:
                rep += 1
            f = Fraction(whole * 99 + rep, 99)
            neg = rng.random() < 0.5
            if neg:
                f = -f
            tex = rf"{'-' if neg else ''}{whole}.\overline{{{rep}}}"
            txt = f"{'-' if neg else ''}{whole}.{rep}..."
            knobs = {"kind": "rational_non_int", "val": _f_str(f)}
            sets = ("Rational", "Real")
            rad_mag = 99
        sub_form = "disguised_real_classification"

    ans_tex = rf"\text{{{', '.join(sets)}}}"
    prompt_tex = rf"\text{{List all sets from (Natural, Whole, Integer, Rational, Irrational, Real) containing the number (most specific to Real): }} {tex}"
    prompt_txt = f"List all sets from (Natural, Whole, Integer, Rational, Irrational, Real) containing the number (most specific to Real): {txt}"
    builder.add_step(
        concepts=[("concept:real_number_hierarchy", "real_number_sets", 1.8 + 0.4 * (sub_form != "direct_real_set"), 4)],
        operations=[("op:real_set_test", "real_number_sets", 0.70 + 0.20 * math.log2(1 + rad_mag) + (0.45 if sub_form == "disguised_real_classification" else 0.0), 4)],
    )
    return QuestionInstance(
        archetype_id="real_classify_number_sets",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 15. signed_add_subtract
# ---------------------------------------------------------------------------


def _gen_signed_add_subtract(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_three = "mod_three_operands" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)
    traps: list[NodeSpec] = []

    if has_rat:
        vals: list[tuple[Fraction, str, str, bool]] = []
        n_ops = 3 if (has_three or frac >= 0.72) else 2
        for _ in range(n_ops):
            vals.append(_make_rational_val(rng, allow_neg=True, dens=(2, 3, 4, 5, 6, 8)))
        if all(v[0] > 0 for v in vals):
            f0 = -vals[0][0]
            s0 = _fmt_dec_from_frac(f0)[0] if vals[0][3] else _fmt_frac_tex(f0)
            p0 = s0 if vals[0][3] else _fmt_frac_plain(f0)
            vals[0] = (f0, s0, p0, vals[0][3])
        ans = vals[0][0]
        expr_tex_parts = [vals[0][1]]
        expr_txt_parts = [vals[0][2]]
        for idx in range(1, n_ops):
            op = rng.choice(["+", "-"])
            if op == "-" and vals[idx][0] < 0:
                traps.append(TRAP_SUBTRACT_NEGATIVE_SIGN)
            ans = ans + vals[idx][0] if op == "+" else ans - vals[idx][0]
            t_disp = f"({vals[idx][1]})" if vals[idx][0] < 0 else vals[idx][1]
            p_disp = f"({vals[idx][2]})" if vals[idx][0] < 0 else vals[idx][2]
            expr_tex_parts.append(f" {op} {t_disp}")
            expr_txt_parts.append(f" {op} {p_disp}")
        expr_tex = "".join(expr_tex_parts)
        prompt_tex = rf"\text{{Evaluate: }} {expr_tex}"
        prompt_txt = f"Evaluate: {''.join(expr_txt_parts)}"
        ans_tex = _fmt_frac_tex(ans)
        if all(v[3] for v in vals):
            ans_tex, _ = _fmt_dec_from_frac(ans)
        op_node = op_fraction_arith([v[0].denominator for v in vals], [v[0].numerator for v in vals], kind="add_sub")
        knobs: dict[str, Any] = {"expected": _f_str(ans)}
        sub_form = "signed_rational_add_sub"
    elif frac < 0.35 and not has_three:
        a = rng.randint(-15, 15)
        b = rng.randint(-15, -1) if rng.random() < 0.7 else rng.randint(1, 15)
        if a == 0:
            a = -7
        op = rng.choice(["+", "-"])
        if op == "-" and b < 0:
            traps.append(TRAP_SUBTRACT_NEGATIVE_SIGN)
        ans = Fraction(a + b if op == "+" else a - b, 1)
        prompt_tex = rf"\text{{Evaluate: }} {a} {op} {_fmt_signed_paren_tex(b)}"
        prompt_txt = f"Evaluate: {a} {op} {_fmt_signed_paren_txt(b)}"
        ans_tex = str(ans.numerator)
        op_node = op_integer_arith([a, b], kind="add_sub")
        knobs = {"expected": _f_str(ans)}
        sub_form = "binary_signed_int"
    elif frac < 0.72 and not has_three:
        if rng.random() < 0.35:
            t1 = rng.randint(-18, 22)
            t2 = rng.randint(-28, 12)
            while t2 == t1:
                t2 -= 5
            ans = Fraction(t2 - t1, 1)
            sent = f"In the morning, the temperature was {t1} degrees F. By evening, it changed to {t2} degrees F. What was the net change in temperature?"
            prompt_tex, prompt_txt = rf"\text{{{sent}}}", sent
            ans_tex = str(ans.numerator)
            knobs = {"mode": "word", "expected": _f_str(ans), "prompt_tokens": (str(t1), str(t2))}
            op_node = op_integer_arith([t1, t2], kind="add_sub")
            sub_form = "signed_change_word"
        else:
            a = rng.randint(-95, 95)
            b = -rng.randint(18, 95)
            if a == 0:
                a = -24
            op = rng.choice(["+", "-"])
            if op == "-":
                traps.append(TRAP_SUBTRACT_NEGATIVE_SIGN)
            ans = Fraction(a + b if op == "+" else a - b, 1)
            prompt_tex = rf"\text{{Evaluate: }} {a} {op} ({b})"
            prompt_txt = f"Evaluate: {a} {op} ({b})"
            ans_tex = str(ans.numerator)
            knobs = {"expected": _f_str(ans)}
            op_node = op_integer_arith([a, b], kind="add_sub")
            sub_form = "two_digit_signed_int"
    else:
        a = rng.randint(-25, 25)
        b = rng.randint(-25, -2)
        c = rng.randint(2, 24)
        d = rng.randint(2, 22)
        if has_three:
            op1, op2 = rng.choice(["+", "-"]), rng.choice(["+", "-"])
            val_i = a + (b if op1 == "+" else -b) + (c if op2 == "+" else -c)
            ans = Fraction(val_i, 1)
            prompt_tex = rf"\text{{Evaluate: }} {a} {op1} ({b}) {op2} {c}"
            prompt_txt = f"Evaluate: {a} {op1} ({b}) {op2} {c}"
            op_node = op_integer_arith([a, b, c], kind="add_sub")
            sub_form = "three_operand_signed"
        else:
            ans = Fraction(a - (b - c) - d, 1)
            prompt_tex = rf"\text{{Evaluate: }} {a} - ({b} - {c}) - {d}"
            prompt_txt = f"Evaluate: {a} - ({b} - {c}) - {d}"
            op_node = op_integer_arith([a, b, c, d], kind="add_sub")
            sub_form = "grouped_signed_int"
        traps.append(TRAP_SUBTRACT_NEGATIVE_SIGN)
        ans_tex = str(ans.numerator)
        knobs = {"expected": _f_str(ans)}

    builder.add_step(
        concepts=[("concept:signed_add_subtract_rules", "signed_integers", 1.7 + (0.3 if frac >= 0.72 else 0.0), 3)],
        operations=[op_node],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="signed_add_subtract",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 16. signed_multiply
# ---------------------------------------------------------------------------


def _gen_signed_multiply(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_three = "mod_three_operands" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if has_rat:
        n_f = 3 if (has_three or frac >= 0.72) else 2
        if rng.random() < 0.5:
            fracs = [_make_terminating_frac(rng, allow_neg=True, max_num=13) for _ in range(n_f)]
            if all(x > 0 for x in fracs):
                fracs[0] = -fracs[0]
            ans = Fraction(1, 1)
            for x in fracs:
                ans *= x
            p_tex = r" \cdot ".join(_fmt_signed_paren_tex(x) if i > 0 else _fmt_frac_tex(x) for i, x in enumerate(fracs))
            p_txt = " * ".join(_fmt_signed_paren_txt(x) if i > 0 else _fmt_frac_plain(x) for i, x in enumerate(fracs))
            ans_tex = _fmt_frac_tex(ans)
            op_node = op_fraction_arith([x.denominator for x in fracs], [x.numerator for x in fracs], kind="mul")
        else:
            decs = [Decimal(rng.choice([-1, 1]) * rng.randint(2, 35)) / Decimal(10) for _ in range(n_f)]
            if all(d > 0 for d in decs):
                decs[0] = -decs[0]
            ans_d = Decimal(1)
            for d in decs:
                ans_d *= d
            ans = Fraction(ans_d)
            p_tex = r" \cdot ".join(f"({_fmt_dec(d)})" if (d < 0 and i > 0) else _fmt_dec(d) for i, d in enumerate(decs))
            p_txt = " * ".join(f"({_fmt_dec(d)})" if (d < 0 and i > 0) else _fmt_dec(d) for i, d in enumerate(decs))
            ans_tex = _fmt_dec(ans_d)
            op_node = op_decimal_arith([len(_fmt_dec(d).replace("-", "").replace(".", "")) for d in decs], [1] * n_f, kind="mul")
        prompt_tex = rf"\text{{Evaluate: }} {p_tex}"
        prompt_txt = f"Evaluate: {p_txt}"
        knobs: dict[str, Any] = {"expected": _f_str(ans)}
        sub_form = "signed_rational_mul"
    elif frac < 0.35 and not has_three:
        a = rng.randint(2, 12) * rng.choice([-1, 1])
        b = rng.randint(2, 12) * (-1 if a > 0 else rng.choice([-1, 1]))
        ans = Fraction(a * b, 1)
        prompt_tex = rf"\text{{Evaluate: }} {a} \cdot {_fmt_signed_paren_tex(b)}"
        prompt_txt = f"Evaluate: {a} * {_fmt_signed_paren_txt(b)}"
        ans_tex = str(ans.numerator)
        op_node = op_integer_arith([a, b], kind="mul")
        knobs = {"expected": _f_str(ans)}
        sub_form = "binary_signed_mul"
    elif frac < 0.72 and not has_three:
        if rng.random() < 0.32:
            n_pen = rng.randint(3, 9)
            loss = rng.randint(5, 25)
            ans = Fraction(-n_pen * loss, 1)
            sent = f"A football team received {n_pen} penalties, each causing a change of -{loss} yards. What was the total yardage change?"
            prompt_tex, prompt_txt = rf"\text{{{sent}}}", sent
            ans_tex = str(ans.numerator)
            knobs = {"mode": "word", "expected": _f_str(ans), "prompt_tokens": (str(n_pen), str(loss))}
            op_node = op_integer_arith([n_pen, -loss], kind="mul")
            sub_form = "repeated_loss_word"
        else:
            a = -rng.randint(11, 32)
            b = rng.randint(6, 24) * rng.choice([-1, 1])
            ans = Fraction(a * b, 1)
            prompt_tex = rf"\text{{Evaluate: }} ({a})({_fmt_signed_paren_txt(b).strip('()')})"
            prompt_txt = f"Evaluate: ({a})({b})"
            ans_tex = str(ans.numerator)
            knobs = {"expected": _f_str(ans)}
            op_node = op_integer_arith([a, b], kind="mul")
            sub_form = "two_digit_signed_mul"
    else:
        n_f = 3 if has_three else rng.choice([3, 4])
        factors = [rng.choice([-1, 1]) * rng.randint(2, 9) for _ in range(n_f)]
        if sum(1 for x in factors if x < 0) < 2:
            factors[0] = -abs(factors[0])
            factors[1] = -abs(factors[1])
        prod = 1
        for x in factors:
            prod *= x
        ans = Fraction(prod, 1)
        prompt_tex = r"\text{Evaluate: } " + "".join(f"({x})" for x in factors)
        prompt_txt = "Evaluate: " + "".join(f"({x})" for x in factors)
        ans_tex = str(prod)
        knobs = {"expected": _f_str(ans)}
        op_node = op_integer_arith(factors, kind="mul")
        sub_form = f"multi_factor_parity_{n_f}"

    builder.add_step(
        concepts=[("concept:signed_product_parity", "signed_integers", 1.65 + (0.35 if frac >= 0.72 else 0.0), 3)],
        operations=[op_node],
    )
    return QuestionInstance(
        archetype_id="signed_multiply",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 17. signed_divide
# ---------------------------------------------------------------------------


def _gen_signed_divide(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if has_rat:
        a = _make_terminating_frac(rng, allow_neg=True, max_num=15)
        b = _make_terminating_frac(rng, allow_neg=True, max_num=11)
        if a > 0 and b > 0:
            a = -a
        ans = a / b
        prompt_tex = rf"\text{{Evaluate: }} {_fmt_frac_tex(a)} \div {_fmt_signed_paren_tex(b)}"
        prompt_txt = f"Evaluate: {_fmt_frac_plain(a)} / {_fmt_signed_paren_txt(b)}"
        ans_tex = _fmt_frac_tex(ans)
        op_node = op_fraction_arith([a.denominator, b.denominator], [a.numerator, b.numerator], kind="div")
        sub_form = "signed_rational_div"
    elif frac < 0.35:
        divisor = rng.randint(2, 9) * rng.choice([-1, 1])
        q = rng.randint(2, 9) * (-1 if divisor > 0 else rng.choice([-1, 1]))
        dividend = divisor * q
        ans = Fraction(q, 1)
        prompt_tex = rf"\text{{Evaluate: }} {dividend} \div {_fmt_signed_paren_tex(divisor)}"
        prompt_txt = f"Evaluate: {dividend} / {_fmt_signed_paren_txt(divisor)}"
        ans_tex = str(q)
        op_node = op_integer_arith([dividend, divisor], kind="div")
        sub_form = "exact_small_signed_div"
    elif frac < 0.72:
        divisor = rng.randint(4, 24) * rng.choice([-1, 1])
        q = rng.randint(11, 35) * rng.choice([-1, 1])
        if divisor > 0 and q > 0:
            q = -q
        dividend = divisor * q
        ans = Fraction(q, 1)
        prompt_tex = rf"\text{{Evaluate: }} \frac{{{dividend}}}{{{divisor}}}"
        prompt_txt = f"Evaluate: ({dividend})/({divisor})"
        ans_tex = str(q)
        op_node = op_integer_arith([dividend, divisor], kind="div")
        sub_form = "exact_large_signed_div"
    else:
        if rng.random() < 0.5:
            g = rng.randint(3, 9)
            p = rng.randint(2, 15)
            q_den = rng.randint(2, 13)
            while math.gcd(p, q_den) != 1 or p % q_den == 0:
                q_den = rng.randint(2, 15)
            num = -g * p
            den = g * q_den * rng.choice([-1, 1])
            ans = Fraction(num, den)
            prompt_tex = rf"\text{{Simplify to lowest terms: }} \frac{{{num}}}{{{den}}}"
            prompt_txt = f"Simplify to lowest terms: ({num})/({den})"
            ans_tex = _fmt_frac_tex(ans)
            op_node = op_integer_arith([num, den, g], kind="div")
            sub_form = "reduced_signed_quotient"
        else:
            c = rng.randint(2, 9) * rng.choice([-1, 1])
            k = rng.randint(2, 8)
            a = -rng.randint(2, 12)
            b = c * k
            ans = Fraction(a * b, c)
            prompt_tex = rf"\text{{Evaluate: }} ({a} \cdot {_fmt_signed_paren_tex(b)}) \div {_fmt_signed_paren_tex(c)}"
            prompt_txt = f"Evaluate: ({a} * ({b})) / ({c})"
            ans_tex = str(ans.numerator)
            op_node = op_integer_arith([a, b, c], kind="div")
            sub_form = "chained_signed_mul_div"

    builder.add_step(
        concepts=[("concept:signed_quotient_rules", "signed_integers", 1.7 + (0.35 if frac >= 0.72 else 0.0), 3)],
        operations=[op_node],
    )
    if frac >= 0.72 and not has_rat:
        builder.add_step(
            concepts=[("concept:reduce_or_chain_signed_div", "signed_integers", 1.4, 3)],
            operations=[op_integer_arith([abs(ans.numerator), max(2, ans.denominator)], kind="div", node_id="op:signed_div_finish")],
        )
    return QuestionInstance(
        archetype_id="signed_divide",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"expected": _f_str(ans)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 18. expr_numeric_whole_exponents
# ---------------------------------------------------------------------------


def _gen_expr_numeric_whole_exponents(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    traps: list[NodeSpec] = []

    if has_rat:
        b = _make_terminating_frac(rng, allow_neg=has_neg, max_num=5)
        if b.denominator > 5:
            b = Fraction(rng.choice([-3, -2, 2, 3]) if has_neg else rng.choice([2, 3, 5]), rng.choice([2, 3, 4, 5]))
            if math.gcd(abs(b.numerator), b.denominator) != 1:
                b = Fraction(2 if not has_neg else -2, 3)
        exp = rng.choice([2, 3])
        ans = b ** exp
        b_tex = f"({_fmt_frac_tex(b)})"
        b_txt = f"({_fmt_frac_plain(b)})"
        prompt_tex = rf"\text{{Evaluate: }} {b_tex}^{{{exp}}}"
        prompt_txt = f"Evaluate: {b_txt}^{exp}"
        ans_tex = _fmt_frac_tex(ans)
        op_node = op_pemdas_eval(exp, abs(float(ans)), nesting_depth=1, has_exponents=True)
        sub_form = "rational_power"
    elif frac < 0.35:
        base = rng.randint(2, 9)
        exp = rng.choice([2, 3]) if base >= 5 else rng.choice([2, 3, 4])
        if has_neg:
            traps.append(TRAP_NEGATED_POWER_VS_PAREN_BASE)
            if rng.random() < 0.5:
                ans = Fraction((-base) ** exp, 1)
                prompt_tex = rf"\text{{Evaluate: }} (-{base})^{{{exp}}}"
                prompt_txt = f"Evaluate: (-{base})^{exp}"
            else:
                ans = Fraction(-(base ** exp), 1)
                prompt_tex = rf"\text{{Evaluate: }} -{base}^{{{exp}}}"
                prompt_txt = f"Evaluate: -{base}^{exp}"
        else:
            ans = Fraction(base ** exp, 1)
            prompt_tex = rf"\text{{Evaluate: }} {base}^{{{exp}}}"
            prompt_txt = f"Evaluate: {base}^{exp}"
        ans_tex = str(ans.numerator)
        op_node = op_pemdas_eval(1, abs(float(ans)), has_exponents=True)
        sub_form = "single_power"
    elif frac < 0.72:
        a = rng.randint(2, 6)
        e1 = rng.choice([2, 3])
        b = rng.randint(2, 7)
        e2 = 2
        if has_neg:
            traps.append(TRAP_NEGATED_POWER_VS_PAREN_BASE)
            val = (-a) ** e1 + b ** e2
            prompt_tex = rf"\text{{Evaluate: }} (-{a})^{{{e1}}} + {b}^{{{e2}}}"
            prompt_txt = f"Evaluate: (-{a})^{e1} + {b}^{e2}"
        else:
            k = rng.randint(2, 5)
            val = k * (a ** e1) + b ** e2
            prompt_tex = rf"\text{{Evaluate: }} {k} \cdot {a}^{{{e1}}} + {b}^{{{e2}}}"
            prompt_txt = f"Evaluate: {k} * {a}^{e1} + {b}^{e2}"
        ans = Fraction(val, 1)
        ans_tex = str(val)
        op_node = op_pemdas_eval(3, abs(val), has_exponents=True)
        sub_form = "two_power_combo"
    else:
        a = rng.randint(2, 5)
        b = rng.randint(2, 4)
        c = rng.randint(2, 6)
        if has_neg:
            traps.append(TRAP_NEGATED_POWER_VS_PAREN_BASE)
            val = -(a ** 2) + (b ** 3) - ((-c) ** 2)
            prompt_tex = rf"\text{{Evaluate: }} -{a}^{{2}} + {b}^{{3}} - (-{c})^{{2}}"
            prompt_txt = f"Evaluate: -{a}^2 + {b}^3 - (-{c})^2"
        else:
            # Exact power division: a^3 + b^4 / b - c^2
            e_hi = rng.choice([3, 4])
            val = a ** 3 + b ** (e_hi - 1) + c ** 2
            prompt_tex = rf"\text{{Evaluate: }} {a}^{{3}} + {b}^{{{e_hi}}} \div {b} + {c}^{{2}}"
            prompt_txt = f"Evaluate: {a}^3 + {b}^{e_hi} / {b} + {c}^2"
        ans = Fraction(val, 1)
        ans_tex = str(val)
        op_node = op_pemdas_eval(4, max(abs(val), b ** 4), has_exponents=True)
        sub_form = "three_power_combo"

    builder.add_step(
        concepts=[("concept:whole_number_exponents", "numeric_exponents_order", 1.55 + (0.35 if frac >= 0.72 else 0.0), 2)],
        operations=[op_node],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="expr_numeric_whole_exponents",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"expected": _f_str(ans)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 19. expr_order_of_operations_numeric
# ---------------------------------------------------------------------------


def _gen_expr_order_of_operations_numeric(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    has_nest = "mod_nested_grouping_or_abs" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    traps: list[NodeSpec] = [TRAP_PEMDAS_LEFT_TO_RIGHT_MD_AS]

    if has_nest:
        choice = rng.choice(["brackets", "frac_bar", "abs_bar"])
        if choice == "brackets":
            a = rng.randint(2, 12)
            b = rng.randint(2, 4)
            c = rng.randint(2, 5)
            f = rng.randint(3, 8)
            g = rng.randint(1, f - 1)
            e = rng.randint(2, 4)
            d = e * (f - g) + rng.randint(1, 6)
            val = a + b ** 3 + c * (d - e * (f - g))
            prompt_tex = rf"\text{{Evaluate: }} {a} + {b}^{{3}} + {c} [ {d} - {e}({f} - {g}) ]"
            prompt_txt = f"Evaluate: {a} + {b}^3 + {c}[{d} - {e}({f} - {g})]"
            ans = Fraction(val, 1)
            ans_tex = str(val)
        elif choice == "frac_bar":
            a = rng.randint(4, 9)
            b = rng.randint(2, 12)
            c = rng.randint(2, 5)
            d = rng.randint(2, 6)
            e = rng.randint(1, c * d - 1)
            if has_neg:
                b = a * a + rng.randint(2, 10)
            ans = Fraction(a * a - b, c * d - e)
            prompt_tex = rf"\text{{Evaluate: }} \frac{{{a}^{{2}} - {b}}}{{{c} \cdot {d} - {e}}}"
            prompt_txt = f"Evaluate: ({a}^2 - {b})/({c} * {d} - {e})"
            ans_tex = _fmt_frac_tex(ans)
        else:
            a = rng.randint(10, 35)
            b = rng.randint(3, 18)
            c = rng.randint(2, 5)
            d = rng.randint(4, 11)
            e = rng.randint(1, d - 1)
            val = a - abs(b - c * (d - e))
            if not has_neg and val < 0:
                a = abs(b - c * (d - e)) + rng.randint(2, 12)
                val = a - abs(b - c * (d - e))
            prompt_tex = rf"\text{{Evaluate: }} {a} - \lvert {b} - {c}({d} - {e}) \rvert"
            prompt_txt = f"Evaluate: {a} - |{b} - {c}({d} - {e})|"
            ans = Fraction(val, 1)
            ans_tex = str(val)
        op_node = op_pemdas_eval(5, max(20, abs(float(ans))), nesting_depth=2, has_exponents=(choice != "abs_bar"))
        sub_form = f"nested_{choice}"
    elif has_rat:
        q = rng.choice([2, 3, 4, 5])
        a = Fraction(rng.randint(1, q * 2 - 1), q)
        b = Fraction(rng.randint(1, q * 2 - 1), q)
        k = rng.randint(2, 5)
        ans = a + k * b if not has_neg else -a + k * b
        a_tex = _fmt_frac_tex(-a if has_neg else a)
        prompt_tex = rf"\text{{Evaluate: }} {a_tex} + {k} \cdot {_fmt_frac_tex(b)}"
        prompt_txt = f"Evaluate: {_fmt_frac_plain(-a if has_neg else a)} + {k} * {_fmt_frac_plain(b)}"
        ans_tex = _fmt_frac_tex(ans)
        op_node = op_pemdas_eval(2, abs(float(ans)) + q, nesting_depth=0)
        sub_form = "rational_pemdas"
    elif frac < 0.35:
        if rng.random() < 0.5:
            a = rng.randint(2, 18)
            b = rng.randint(2, 9)
            c = rng.randint(2, 9)
            val = a + b * c
            prompt_tex = rf"\text{{Evaluate: }} {a} + {b} \cdot {c}"
            prompt_txt = f"Evaluate: {a} + {b} * {c}"
        else:
            b = rng.randint(2, 9)
            q = rng.randint(2, 12)
            a = b * q
            c = rng.randint(2, 7)
            val = q * c
            prompt_tex = rf"\text{{Evaluate: }} {a} \div {b} \cdot {c}"
            prompt_txt = f"Evaluate: {a} / {b} * {c}"
        ans = Fraction(val, 1)
        ans_tex = str(val)
        op_node = op_pemdas_eval(2, val, nesting_depth=0)
        sub_form = "two_op_precedence"
    elif frac < 0.72:
        b = rng.randint(2, 8)
        q = rng.randint(2, 9)
        a = b * q
        c = rng.randint(2, 5)
        e = rng.randint(1, 6)
        d = e + rng.randint(2, 5)
        if has_neg:
            d, e = e, d
        val = q + c * ((d - e) ** 2)
        prompt_tex = rf"\text{{Evaluate: }} {a} \div {b} + {c}({d} - {e})^{{2}}"
        prompt_txt = f"Evaluate: {a} / {b} + {c}({d} - {e})^2"
        ans = Fraction(val, 1)
        ans_tex = str(val)
        op_node = op_pemdas_eval(4, val, nesting_depth=1, has_exponents=True)
        sub_form = "paren_exponent_pemdas"
    else:
        a = rng.randint(2, 6)
        e_div = rng.randint(2, 5)
        q = rng.randint(2, 8)
        b = rng.randint(2, 5)
        # Ensure b * (c - d) divisible by e_div
        diff = e_div * q
        d = rng.randint(2, 9)
        c = d + diff
        if has_neg:
            val = -(a ** 2) - b * diff // e_div
            prompt_tex = rf"\text{{Evaluate: }} -{a}^{{2}} - {b}({c} - {d}) \div {e_div}"
            prompt_txt = f"Evaluate: -{a}^2 - {b}({c} - {d}) / {e_div}"
        else:
            extra = rng.randint(2, 15)
            val = a ** 2 + (b * diff) // e_div + extra
            prompt_tex = rf"\text{{Evaluate: }} {a}^{{2}} + {b}({c} - {d}) \div {e_div} + {extra}"
            prompt_txt = f"Evaluate: {a}^2 + {b}({c} - {d}) / {e_div} + {extra}"
        ans = Fraction(val, 1)
        ans_tex = str(val)
        op_node = op_pemdas_eval(5, max(20, abs(val)), nesting_depth=1, has_exponents=True)
        sub_form = "multi_group_pemdas"

    builder.add_step(
        concepts=[("concept:order_of_operations", "numeric_exponents_order", 1.7 + (0.35 if frac >= 0.72 else 0.0), 2)],
        operations=[op_node],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="expr_order_of_operations_numeric",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"expected": _f_str(ans)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 20. expr_translate_verbal_numeric
# ---------------------------------------------------------------------------


def _gen_expr_translate_verbal_numeric(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    traps: list[NodeSpec] = []

    a = rng.randint(3, 19)
    b = rng.randint(2, 15)
    c = rng.randint(2, 9)
    if has_neg:
        b = -b

    if frac < 0.35:
        kind = rng.choice(["sum", "diff", "prod", "quot"])
        if kind == "sum":
            phrase = f"the sum of {a} and {b}"
            ans_tex = f"{a} + {_fmt_signed_paren_tex(b)}"
            val = Fraction(a + b, 1)
            toks: tuple[str, ...] = ("+",)
        elif kind == "diff":
            phrase = f"the difference of {a} and {b}"
            ans_tex = f"{a} - {_fmt_signed_paren_tex(b)}"
            val = Fraction(a - b, 1)
            toks = ("-",)
        elif kind == "prod":
            phrase = f"the product of {a} and {b}"
            ans_tex = rf"{a} \cdot {_fmt_signed_paren_tex(b)}"
            val = Fraction(a * b, 1)
            toks = (r"\cdot",)
        else:
            q = rng.randint(2, 9)
            a = abs(c) * q
            phrase = f"the quotient of {a} and {c}"
            ans_tex = rf"\frac{{{a}}}{{{c}}}"
            val = Fraction(q, 1)
            toks = (r"\frac",)
        sub_form = f"single_{kind}"
        op_cnt = 1
    elif frac < 0.72:
        if rng.random() < 0.55:
            traps.append(TRAP_VERBAL_LESS_THAN_REVERSAL)
            hi = a + abs(b) + 2
            phrase = f"{abs(b)} less than {hi}"
            ans_tex = f"{hi} - {abs(b)}"
            val = Fraction(hi - abs(b), 1)
            toks = ("-",)
        else:
            phrase = f"{c} times the sum of {a} and {b}"
            ans_tex = f"{c}({a} + {_fmt_signed_paren_tex(b)})"
            val = Fraction(c * (a + b), 1)
            toks = ("(", ")")
        sub_form = "grouped_or_reversal"
        op_cnt = 2
    else:
        if rng.random() < 0.5:
            phrase = f"the sum of {a} and {b}, increased by {c}"
            ans_tex = f"({a} + {_fmt_signed_paren_tex(b)}) + {c}"
            val = Fraction(a + b + c, 1)
            toks = ("+",)
        else:
            phrase = f"{c} more than the product of {a} and {abs(b)}"
            ans_tex = rf"{a} \cdot {abs(b)} + {c}"
            val = Fraction(a * abs(b) + c, 1)
            toks = (r"\cdot", "+")
        sub_form = "two_step_numeric_verbal"
        op_cnt = 3

    prompt_tex = rf"\text{{Write a numerical expression (do not evaluate): {phrase}}}"
    prompt_txt = f"Write a numerical expression (do not evaluate): {phrase}"
    builder.add_step(
        concepts=[("concept:verbal_to_numeric_expr", "numeric_exponents_order", 1.5 + 0.3 * (op_cnt - 1), 2)],
        operations=[op_pemdas_eval(op_cnt, max(a, abs(b), c), nesting_depth=1 if "(" in ans_tex else 0)],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="expr_translate_verbal_numeric",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "verbal_numeric_expr", "expected_val": _f_str(val), "required_answer_tokens": toks},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 21. prop_commutative_and_associative_regroup
# ---------------------------------------------------------------------------


def _gen_prop_commutative_and_associative_regroup(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        a = rng.randint(2, 19)
        b = rng.randint(2, 19)
        c = rng.randint(2, 19)
        if rng.random() < 0.5:
            val = Fraction(c, 1)
            prompt_tex = rf"\text{{Find the missing number using the associative property: }} ({a} + {b}) + {c} = {a} + ({b} + \square)"
            prompt_txt = f"Find the missing number using the associative property: ({a} + {b}) + {c} = {a} + ({b} + ?)"
            ans_tex = str(c)
            knobs: dict[str, Any] = {"mode": "numeric_equiv_eval", "expected": _f_str(val)}
            sub_form = "assoc_missing"
        else:
            var = pick_var(rng, settings)
            ans_tex = f"{a * b} {var}"
            prompt_tex = rf"\text{{Use the associative property to simplify: }} {a}({b}{var})"
            prompt_txt = f"Use the associative property to simplify: {a}({b}{var})"
            knobs = {"mode": "symbolic_equiv", "expected_tex": ans_tex}
            sub_form = "assoc_monomial_mul"
        ops: list[NodeSpec] = [op_integer_arith([a, b, c], kind="mul" if sub_form == "assoc_monomial_mul" else "add_sub")]
    elif frac < 0.72:
        if has_rat:
            d = rng.choice([4, 5, 8, 10])
            n1 = rng.randint(1, d - 1)
            n2 = d - n1
            q_other = rng.choice([7, 9, 11, 13])
            p_other = rng.randint(2, q_other - 1)
            a_f = Fraction(p_other, q_other)
            b_f = Fraction(n1, d)
            c_f = Fraction(n2, d)
            ans = a_f + b_f + c_f
            expr_tex = rf"\left({_fmt_frac_tex(a_f)} + {_fmt_frac_tex(b_f)}\right) + {_fmt_frac_tex(c_f)}"
            prompt_tex = rf"\text{{Regroup and simplify: }} {expr_tex}"
            prompt_txt = f"Regroup and simplify: ({_fmt_frac_plain(a_f)} + {_fmt_frac_plain(b_f)}) + {_fmt_frac_plain(c_f)}"
            ans_tex = _fmt_frac_tex(ans)
            knobs = {"mode": "numeric_equiv_eval", "expected": _f_str(ans), "expr_tex": expr_tex}
            ops = [op_fraction_arith([q_other, d, d], [p_other, n1, n2], kind="add_sub")]
        else:
            b = rng.randint(12, 88)
            c = 100 - b
            a = rng.randint(15, 240)
            if has_neg:
                a = -a
            ans = Fraction(a + b + c, 1)
            expr_tex = f"({a} + {b}) + {c}"
            prompt_tex = rf"\text{{Regroup using compatible numbers and simplify: }} {expr_tex}"
            prompt_txt = f"Regroup using compatible numbers and simplify: {expr_tex}"
            ans_tex = str(ans.numerator)
            knobs = {"mode": "numeric_equiv_eval", "expected": _f_str(ans), "expr_tex": expr_tex}
            ops = [op_integer_arith([a, b, c], kind="add_sub")]
        sub_form = "compatible_regroup"
    else:
        if has_rat or rng.random() < 0.55:
            p = rng.randint(2, 11)
            q = rng.randint(p + 1, 17)
            while math.gcd(p, q) != 1:
                q += 1
            r = rng.randint(2, 13)
            s = rng.randint(r + 1, 19)
            while math.gcd(r, s) != 1:
                s += 1
            sign = -1 if has_neg else 1
            ans = Fraction(sign * r, s)
            f1 = Fraction(sign * p, q)
            f2 = Fraction(r, s)
            f3 = Fraction(q, p)
            expr_tex = rf"{_fmt_frac_tex(f1)} \cdot {_fmt_frac_tex(f2)} \cdot {_fmt_frac_tex(f3)}"
            prompt_tex = rf"\text{{Regroup and simplify: }} {expr_tex}"
            prompt_txt = f"Regroup and simplify: {_fmt_frac_plain(f1)} * {_fmt_frac_plain(f2)} * {_fmt_frac_plain(f3)}"
            ans_tex = _fmt_frac_tex(ans)
            knobs = {"mode": "numeric_equiv_eval", "expected": _f_str(ans), "expr_tex": expr_tex}
            ops = [op_fraction_arith([q, s, p], [p, r, q], kind="mul")]
        else:
            var = pick_var(rng, settings)
            a = rng.randint(14, 95)
            b = rng.randint(12, 85)
            ans_tex = f"-{b} {var}" if has_neg else f"{b} {var}"
            sign_b = "-" if has_neg else "+"
            prompt_tex = rf"\text{{Regroup and simplify: }} {a}{var} {sign_b} {b}{var} - {a}{var}"
            prompt_txt = f"Regroup and simplify: {a}{var} {sign_b} {b}{var} - {a}{var}"
            knobs = {"mode": "symbolic_equiv", "expected_tex": ans_tex}
            ops = [op_linear_expr_combine_or_distribute(3, max(a, b))]
        sub_form = "inverse_cancel_regroup"

    builder.add_step(
        concepts=[("concept:comm_assoc_properties", "numeric_exponents_order", 1.5 + (0.35 if frac >= 0.72 else 0.0), 2)],
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="prop_commutative_and_associative_regroup",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 22. prop_identity_inverses_and_zero
# ---------------------------------------------------------------------------


def _gen_prop_identity_inverses_and_zero(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)
    traps: list[NodeSpec] = []

    if frac < 0.35:
        if has_rat:
            val, v_tex, v_txt, _ = _make_rational_val(rng, allow_neg=True)
        else:
            vi = rng.choice([x for x in range(-45, 46) if x not in (0, 1, -1)])
            val, v_tex, v_txt = Fraction(vi, 1), str(vi), str(vi)
        if rng.random() < 0.5:
            ans = -val
            prompt_tex = rf"\text{{Find the additive inverse of: }} {v_tex}"
            prompt_txt = f"Find the additive inverse of: {v_txt}"
            ans_tex = _fmt_frac_tex(ans)
            knobs: dict[str, Any] = {"mode": "additive_inverse", "val": _f_str(val)}
            sub_form = "additive_inverse"
        else:
            ans = Fraction(1, 1) / val
            prompt_tex = rf"\text{{Find the multiplicative inverse (reciprocal) of: }} {v_tex}"
            prompt_txt = f"Find the multiplicative inverse (reciprocal) of: {v_txt}"
            ans_tex = _fmt_frac_tex(ans)
            knobs = {"mode": "multiplicative_inverse", "val": _f_str(val)}
            sub_form = "multiplicative_inverse"
        ops: list[NodeSpec] = [op_integer_arith([abs(val.numerator), val.denominator], kind="div")]
    elif frac < 0.72:
        num = rng.choice([x for x in range(-99, 100) if x != 0])
        if rng.random() < 0.55:
            traps.append(TRAP_DIVISION_BY_ZERO_ZERO)
            prompt_tex = rf"\text{{Simplify (write }} \text{{undefined}}\text{{ if it does not exist): }} \frac{{{num}}}{{0}}"
            prompt_txt = f"Simplify (write undefined if it does not exist): {num}/0"
            ans_tex = r"\text{undefined}"
            knobs = {"mode": "undefined_zero_div", "num": num, "den": 0}
            sub_form = "div_by_zero_undefined"
        else:
            prompt_tex = rf"\text{{Simplify: }} \frac{{0}}{{{num}}}"
            prompt_txt = f"Simplify: 0/{num}"
            ans_tex = "0"
            knobs = {"mode": "numeric_equiv_eval", "expected": "0", "expr_tex": rf"\frac{{0}}{{{num}}}"}
            sub_form = "zero_divided_by_nonzero"
        ops = [op_integer_arith([abs(num), 1], kind="div")]
    else:
        if has_rat or rng.random() < 0.5:
            p = rng.randint(2, 11)
            q = rng.randint(p + 1, 15)
            while math.gcd(p, q) != 1:
                q += 1
            f_val = -Fraction(p, q) if rng.random() < 0.5 else Fraction(p, q)
            if rng.random() < 0.5:
                ans = Fraction(1, 1) / f_val
                dec_s = _fmt_dec(Decimal(rng.randint(1, 9)) / Decimal(10))
                if rng.random() < 0.45:
                    f_val = Fraction(Decimal(dec_s)) * (-1 if rng.random() < 0.5 else 1)
                    ans = Fraction(1, 1) / f_val
                    v_tex = _fmt_dec(Decimal(f_val.numerator) / Decimal(f_val.denominator))
                    v_txt = v_tex
                else:
                    v_tex = _fmt_frac_tex(f_val)
                    v_txt = _fmt_frac_plain(f_val)
                prompt_tex = rf"\text{{Find the multiplicative inverse (write as a reduced fraction): }} {v_tex}"
                prompt_txt = f"Find the multiplicative inverse (write as a reduced fraction): {v_txt}"
                ans_tex = _fmt_frac_tex(ans)
                knobs = {"mode": "multiplicative_inverse", "val": _f_str(f_val)}
                ops = [op_fraction_arith([f_val.denominator], [f_val.numerator], kind="div")]
                sub_form = "reciprocal_signed_rational"
            else:
                var = pick_var(rng, settings)
                a = rng.randint(2, 11)
                b = rng.randint(3, 19)
                ans_tex = f"{a} {var} + {b}"
                prompt_tex = rf"\text{{Use inverse and identity properties to simplify: }} \frac{{{p}}}{{{q}}} \cdot \frac{{{q}}}{{{p}}}({a}{var} + {b})"
                prompt_txt = f"Use inverse and identity properties to simplify: ({p}/{q})*({q}/{p})*({a}{var} + {b})"
                knobs = {"mode": "symbolic_equiv", "expected_tex": ans_tex}
                ops = [op_linear_expr_combine_or_distribute(3, max(p, q, a, b), rational_coeffs=True)]
                sub_form = "reciprocal_cancel_expr"
        else:
            var = pick_var(rng, settings)
            a = rng.randint(3, 25)
            b = rng.randint(4, 35)
            ans_tex = str(b)
            prompt_tex = rf"\text{{Use additive inverse and identity properties to simplify: }} {a}{var} + {b} - {a}{var}"
            prompt_txt = f"Use additive inverse and identity properties to simplify: {a}{var} + {b} - {a}{var}"
            knobs = {"mode": "symbolic_equiv", "expected_tex": ans_tex}
            ops = [op_linear_expr_combine_or_distribute(3, max(a, b))]
            sub_form = "add_inverse_cancel_expr"

    builder.add_step(
        concepts=[("concept:identity_inverse_zero_rules", "signed_integers", 1.6 + (0.4 if frac >= 0.72 else 0.0), 3)],
        operations=ops,
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="prop_identity_inverses_and_zero",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 23. prop_distributive_numeric
# ---------------------------------------------------------------------------


def _gen_prop_distributive_numeric(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        a = rng.randint(2, 9)
        b = rng.randint(2, 12)
        c = rng.randint(2, 12)
        while c == b:
            c += 1
        op = rng.choice(["+", "-"]) if b > c else "+"
        val = a * (b + c) if op == "+" else a * (b - c)
        prompt_tex = rf"\text{{Apply the distributive property to expand (do not combine into one number): }} {a}({b} {op} {c})"
        prompt_txt = f"Apply the distributive property to expand (do not combine): {a}({b} {op} {c})"
        ans_tex = f"{a * b} {op} {a * c}"
        knobs: dict[str, Any] = {"mode": "expanded_numeric_dist", "expected_val": str(val)}
        ops: list[NodeSpec] = [op_integer_arith([a, b, c], kind="mul")]
        sub_form = "expand_numeric_dist"
    elif frac < 0.72:
        g = rng.randint(2, 12)
        p = rng.randint(2, 11)
        q = rng.randint(2, 11)
        while math.gcd(p, q) != 1 or p == q:
            q = rng.randint(2, 13)
        prompt_tex = rf"\text{{Factor out the greatest common factor using the distributive property: }} {g * p} + {g * q}"
        prompt_txt = f"Factor out the greatest common factor using the distributive property: {g * p} + {g * q}"
        ans_tex = f"{g}({p} + {q})"
        knobs = {"mode": "factored_numeric_dist", "g": g, "p": p, "q": q}
        ops = [op_integer_arith([g * p, g * q, g], kind="div")]
        sub_form = "factor_gcf_numeric"
    else:
        a = rng.randint(3, 12)
        base = rng.choice([100, 200, 50, 300])
        d = rng.randint(1, 6)
        op = rng.choice(["-", "+"])
        b = base - d if op == "-" else base + d
        val = a * b
        prompt_tex = rf"\text{{Use the distributive property to compute: }} {a} \cdot {b}"
        prompt_txt = f"Use the distributive property to compute: {a} * {b}"
        ans_tex = _fmt_int_commas_tex(val)
        knobs = {"mode": "numeric_equiv_eval", "expected": str(val), "expr_tex": rf"{a} \cdot {b}"}
        ops = [op_integer_arith([a, base, d], kind="mul")]
        sub_form = "mental_math_dist"

    builder.add_step(
        concepts=[("concept:distributive_numeric", "numeric_exponents_order", 1.65 + (0.3 if frac >= 0.72 else 0.0), 2)],
        operations=ops,
        traps=[TRAP_DISTRIBUTE_FIRST_TERM_ONLY_OR_NEG_SIGN],
    )
    return QuestionInstance(
        archetype_id="prop_distributive_numeric",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 24. prop_distributive_numeric_area_model (SVG: area_model_svg)
# ---------------------------------------------------------------------------


def _gen_prop_distributive_numeric_area_model(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    split = rng.choice(["vertical", "horizontal"])

    if has_rat or frac >= 0.72:
        a = rng.randint(2, 9)
        if has_rat:
            dec_b = Decimal(rng.randint(12, 48)) / Decimal(10)
            c = rng.randint(2, 8)
            ans = Fraction(a, 1) * (Fraction(dec_b) + Fraction(c, 1))
            b_s, c_s = _fmt_dec(dec_b), str(c)
            ans_tex, _ = _fmt_dec_from_frac(ans)
            svg = area_model_svg(str(a), b_s, c_s, split=split)
            prompt_tex = rf"\text{{Find the total area of the split rectangle modeling }} {a}({b_s} + {c_s})\text{{.}}"
            prompt_txt = f"Find the total area of the split rectangle modeling {a}({b_s} + {c_s})."
            knobs: dict[str, Any] = {"mode": "numeric_equiv_eval", "expected": _f_str(ans), "has_diagram": True}
            ops: list[NodeSpec] = [op_decimal_arith([1, 2], [0, 1], kind="mul")]
        else:
            b = rng.randint(2, 6) * 10
            c = rng.randint(2, 9)
            a = rng.randint(11, 24)
            ans = Fraction(a * (b + c), 1)
            svg = area_model_svg(str(a), str(b), str(c), split=split)
            prompt_tex = rf"\text{{Find the total area of the partitioned rectangle representing }} {a}({b} + {c})\text{{.}}"
            prompt_txt = f"Find the total area of the partitioned rectangle representing {a}({b} + {c})."
            ans_tex = _fmt_int_commas_tex(ans.numerator)
            knobs = {"mode": "numeric_equiv_eval", "expected": _f_str(ans), "has_diagram": True}
            ops = [op_integer_arith([a, b, c], kind="mul")]
        sub_form = "area_dist_high"
    elif frac < 0.35:
        a = rng.randint(2, 9)
        b = rng.randint(2, 10)
        c = rng.randint(2, 10)
        ans = Fraction(a * (b + c), 1)
        svg = area_model_svg(str(a), str(b), str(c), split=split)
        prompt_tex = rf"\text{{Use the area diagram to find the total area of }} {a}({b} + {c})\text{{.}}"
        prompt_txt = f"Use the area diagram to find the total area of {a}({b} + {c})."
        ans_tex = str(ans.numerator)
        knobs = {"mode": "numeric_equiv_eval", "expected": _f_str(ans), "has_diagram": True}
        ops = [op_integer_arith([a, b, c], kind="mul")]
        sub_form = "area_dist_total"
    else:
        a = rng.randint(3, 12)
        b = rng.randint(4, 15)
        c = rng.randint(3, 11)
        part_a = a * b
        ans = Fraction(c, 1)
        svg = area_model_svg(str(a), str(b), "?", split=split)
        prompt_tex = rf"\text{{The total area of the diagram is }} {a * (b + c)}\text{{ and the left/top section has area {part_a}. Find the missing side length (?).}}"
        prompt_txt = f"The total area of the diagram is {a * (b + c)} and the first section has area {part_a}. Find the missing side length (?)."
        ans_tex = str(c)
        knobs = {"mode": "numeric_equiv_eval", "expected": _f_str(ans), "has_diagram": True}
        ops = [op_integer_arith([a * (b + c), part_a, a], kind="div")]
        sub_form = "area_dist_missing_side"

    builder.add_step(
        concepts=[("concept:distributive_area_model", "numeric_exponents_order", 1.55 + (0.3 if frac >= 0.35 else 0.0), 2)],
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="prop_distributive_numeric_area_model",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "area_model", "sub_form": sub_form}},
    )


# ---------------------------------------------------------------------------
# 25. expr_translate_verbal_algebraic
# ---------------------------------------------------------------------------


def _gen_expr_translate_verbal_algebraic(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_two = "mod_two_variables_or_powers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    x_v, y_v = pick_var_pair(rng, settings)
    traps: list[NodeSpec] = []

    a = rng.randint(2, 16)
    b = rng.randint(2, 12)
    k = rng.randint(2, 9)

    if has_two:
        kind = rng.choice(["k_diff_sq", "sum_sq", "linear_combo_2v"])
        if kind == "k_diff_sq":
            phrase = f"{k} times the difference of the square of {x_v} and {y_v}"
            ans_tex = f"{k}({x_v}^{{2}} - {y_v})"
        elif kind == "sum_sq":
            phrase = f"the sum of {a} times {x_v} squared and {b} times {y_v}"
            ans_tex = f"{a}{x_v}^{{2}} + {b}{y_v}"
        else:
            phrase = f"{a} less than the product of {k} and the sum of {x_v} and {y_v}"
            ans_tex = f"{k}({x_v} + {y_v}) - {a}"
            traps.append(TRAP_VERBAL_LESS_THAN_REVERSAL)
        prompt_tex = rf"\text{{Translate the phrase into an algebraic expression: {phrase}.}}"
        prompt_txt = f"Translate the phrase into an algebraic expression: {phrase}."
        op_node = op_linear_expr_combine_or_distribute(3, max(a, b, k), n_groups=2, two_var=True)
        sub_form = "two_var_or_power_translate"
    elif frac < 0.35:
        kind = rng.choice(["more", "prod", "quot", "sum"])
        if kind == "more":
            phrase = f"{a} more than {x_v}"
            ans_tex = f"{x_v} + {a}"
        elif kind == "prod":
            phrase = f"the product of {k} and {x_v}"
            ans_tex = f"{k}{x_v}"
        elif kind == "quot":
            phrase = f"the quotient of {x_v} and {k}"
            ans_tex = rf"\frac{{{x_v}}}{{{k}}}"
        else:
            phrase = f"the sum of {x_v} and {a}"
            ans_tex = f"{x_v} + {a}"
        prompt_tex = rf"\text{{Translate the phrase into an algebraic expression: {phrase}.}}"
        prompt_txt = f"Translate the phrase into an algebraic expression: {phrase}."
        op_node = op_linear_expr_combine_or_distribute(2, max(a, k))
        sub_form = f"basic_{kind}"
    elif frac < 0.72:
        traps.append(TRAP_VERBAL_LESS_THAN_REVERSAL)
        kind = rng.choice(["less_than", "sub_from", "less_than_kx"])
        if kind == "less_than":
            phrase = f"{a} less than {x_v}"
            ans_tex = f"{x_v} - {a}"
        elif kind == "sub_from":
            phrase = f"{a} subtracted from {k} times {x_v}"
            ans_tex = f"{k}{x_v} - {a}"
        else:
            phrase = f"{b} less than {k} times {x_v}"
            ans_tex = f"{k}{x_v} - {b}"
        prompt_tex = rf"\text{{Translate the phrase into an algebraic expression: {phrase}.}}"
        prompt_txt = f"Translate the phrase into an algebraic expression: {phrase}."
        op_node = op_linear_expr_combine_or_distribute(2, max(a, b, k))
        sub_form = "reversal_translate"
    else:
        traps.append(TRAP_VERBAL_LESS_THAN_REVERSAL)
        kind = rng.choice(["k_times_sum", "sum_k_times", "rect_width", "coins_phrase"])
        if kind == "k_times_sum":
            phrase = f"{k} times the sum of {x_v} and {a}"
            ans_tex = f"{k}({x_v} + {a})"
        elif kind == "sum_k_times":
            phrase = f"the sum of {k} times {x_v} and {a}"
            ans_tex = f"{k}{x_v} + {a}"
        elif kind == "rect_width":
            phrase = f"The width of a rectangle is {a} units less than {k} times its length {x_v}. Write an expression for the width"
            ans_tex = f"{k}{x_v} - {a}"
        else:
            phrase = f"The number of dimes is {a} less than {k} times the number of quarters {x_v}. Write an expression for the number of dimes"
            ans_tex = f"{k}{x_v} - {a}"
        prompt_tex = rf"\text{{{phrase}.}}"
        prompt_txt = f"{phrase}."
        op_node = op_linear_expr_combine_or_distribute(3, max(a, k), n_groups=2 if kind == "k_times_sum" else 1)
        sub_form = "grouped_or_context_translate"

    builder.add_step(
        concepts=[("concept:verbal_to_algebraic", "intro_algebraic_expressions", 1.55 + (0.3 if frac >= 0.35 else 0.0), 2)],
        operations=[op_node],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="expr_translate_verbal_algebraic",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "translate", "expected_tex": ans_tex},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 26. expr_evaluate_algebraic_substitution
# ---------------------------------------------------------------------------


def _gen_expr_evaluate_algebraic_substitution(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    has_two = "mod_two_variables_or_powers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    x_v, y_v = pick_var_pair(rng, settings)
    traps: list[NodeSpec] = []

    if has_two:
        xv = rng.randint(-6, -2) if has_neg else rng.randint(2, 6)
        yv = rng.randint(2, 6) * (rng.choice([-1, 1]) if has_neg else 1)
        if has_neg:
            traps.append(TRAP_NEGATED_POWER_VS_PAREN_BASE)
        a = rng.randint(2, 5)
        b = rng.randint(2, 5)
        c = rng.randint(1, 7)
        choice = rng.choice(["quad_1v", "quad_2v", "sq_sum"])
        if choice == "quad_1v":
            expr_tex = f"{a} {x_v}^{{2}} - {b} {x_v} + {c}"
            val = Fraction(a * xv * xv - b * xv + c, 1)
            prompt_tex = rf"\text{{Evaluate }} {expr_tex}\text{{ when }} {x_v} = {xv}\text{{.}}"
            prompt_txt = f"Evaluate {a}{x_v}^2 - {b}{x_v} + {c} when {x_v} = {xv}."
            vmap = {x_v: str(xv)}
        elif choice == "quad_2v":
            expr_tex = f"{a} {x_v}^{{2}} - {b} {x_v} {y_v} + {c} {y_v}^{{2}}"
            val = Fraction(a * xv * xv - b * xv * yv + c * yv * yv, 1)
            prompt_tex = rf"\text{{Evaluate }} {expr_tex}\text{{ when }} {x_v} = {xv}\text{{ and }} {y_v} = {yv}\text{{.}}"
            prompt_txt = f"Evaluate {a}{x_v}^2 - {b}{x_v}{y_v} + {c}{y_v}^2 when {x_v} = {xv} and {y_v} = {yv}."
            vmap = {x_v: str(xv), y_v: str(yv)}
        else:
            expr_tex = f"({x_v} + {y_v})^{{2}}"
            val = Fraction((xv + yv) ** 2, 1)
            prompt_tex = rf"\text{{Evaluate }} {expr_tex}\text{{ when }} {x_v} = {xv}\text{{ and }} {y_v} = {yv}\text{{.}}"
            prompt_txt = f"Evaluate ({x_v} + {y_v})^2 when {x_v} = {xv} and {y_v} = {yv}."
            vmap = {x_v: str(xv), y_v: str(yv)}
        ans_tex = str(val.numerator)
        op_node = op_pemdas_eval(4, max(abs(xv * xv), abs(val.numerator)), nesting_depth=1, has_exponents=True)
        sub_form = f"eval_{choice}"
    elif has_rat:
        a = rng.randint(2, 8)
        b = rng.randint(1, 9)
        xv, xt, xp, is_dec = _make_rational_val(rng, allow_neg=has_neg, dens=(2, 3, 4, 5, 6))
        op = rng.choice(["+", "-"])
        if not has_neg and op == "-" and a * xv < b:
            op = "+"
        expr_tex = f"{a} {x_v} {op} {b}"
        val = a * xv + b if op == "+" else a * xv - b
        ans_tex = _fmt_dec_from_frac(val)[0] if is_dec else _fmt_frac_tex(val)
        prompt_tex = rf"\text{{Evaluate }} {expr_tex}\text{{ when }} {x_v} = {xt}\text{{.}}"
        prompt_txt = f"Evaluate {a}{x_v} {op} {b} when {x_v} = {xp}."
        vmap = {x_v: _f_str(xv)}
        op_node = op_linear_expr_combine_or_distribute(2, max(a, b), rational_coeffs=True)
        sub_form = "eval_rational_linear"
    elif frac < 0.35:
        a = rng.randint(2, 9)
        xv = rng.randint(-9, -2) if has_neg else rng.randint(2, 10)
        b = rng.randint(1, 12)
        op = rng.choice(["+", "-"])
        if not has_neg and op == "-" and a * xv < b:
            b = rng.randint(1, a * xv - 1)
        expr_tex = f"{a} {x_v} {op} {b}"
        val = Fraction(a * xv + b if op == "+" else a * xv - b, 1)
        prompt_tex = rf"\text{{Evaluate }} {expr_tex}\text{{ when }} {x_v} = {xv}\text{{.}}"
        prompt_txt = f"Evaluate {a}{x_v} {op} {b} when {x_v} = {xv}."
        ans_tex = str(val.numerator)
        vmap = {x_v: str(xv)}
        op_node = op_linear_expr_combine_or_distribute(2, max(a, b))
        sub_form = "eval_one_step_linear"
    elif frac < 0.72:
        a = rng.randint(2, 7)
        b = rng.randint(2, 10)
        c = rng.randint(2, 15)
        xv = rng.randint(-8, -2) if has_neg else rng.randint(2, 9)
        expr_tex = f"{a}({x_v} + {b}) + {c}"
        val = Fraction(a * (xv + b) + c, 1)
        prompt_tex = rf"\text{{Evaluate }} {expr_tex}\text{{ when }} {x_v} = {xv}\text{{.}}"
        prompt_txt = f"Evaluate {a}({x_v} + {b}) + {c} when {x_v} = {xv}."
        ans_tex = str(val.numerator)
        vmap = {x_v: str(xv)}
        op_node = op_pemdas_eval(3, abs(val.numerator), nesting_depth=1)
        sub_form = "eval_grouped_linear"
    else:
        a = rng.randint(3, 12)
        c = rng.randint(1, a - 1)
        b = rng.randint(2, 14)
        d = rng.randint(2, 14)
        xv = rng.randint(-9, -2) if has_neg else rng.randint(2, 12)
        expr_tex = f"{a} {x_v} + {b} - {c} {x_v} + {d}"
        val = Fraction(a * xv + b - c * xv + d, 1)
        prompt_tex = rf"\text{{Evaluate }} {expr_tex}\text{{ when }} {x_v} = {xv}\text{{.}}"
        prompt_txt = f"Evaluate {a}{x_v} + {b} - {c}{x_v} + {d} when {x_v} = {xv}."
        ans_tex = str(val.numerator)
        vmap = {x_v: str(xv)}
        op_node = op_pemdas_eval(4, max(abs(val.numerator), a * abs(xv)), nesting_depth=1)
        sub_form = "eval_multiterm_linear"

    builder.add_step(
        concepts=[("concept:substitution_evaluation", "intro_algebraic_expressions", 1.6 + (0.3 if frac >= 0.35 else 0.0), 2)],
        operations=[op_node],
        traps=traps,
    )
    return QuestionInstance(
        archetype_id="expr_evaluate_algebraic_substitution",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "evaluate", "expr_tex": expr_tex, "var_values": vmap},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 27. expr_combine_like_terms
# ---------------------------------------------------------------------------


def _gen_expr_combine_like_terms(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    has_two = "mod_two_variables_or_powers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    x_v, y_v = pick_var_pair(rng, settings)

    if has_two:
        a = rng.randint(2, 9)
        c = rng.randint(2, 9) * (rng.choice([-1, 1]) if has_neg else 1)
        b = rng.randint(2, 8)
        d = rng.randint(2, 8) * (rng.choice([-1, 1]) if has_neg else 1)
        e = rng.randint(1, 12) * (rng.choice([-1, 1]) if has_neg else 1)
        if rng.random() < 0.5:
            terms = [(Fraction(a), f"{x_v}^{{2}}"), (Fraction(b), x_v), (Fraction(c), f"{x_v}^{{2}}"), (Fraction(d), x_v), (Fraction(e), "")]
            ans_terms = [(Fraction(a + c), f"{x_v}^{{2}}"), (Fraction(b + d), x_v), (Fraction(e), "")]
            sub_form = "combine_quadratic_1v"
        else:
            terms = [(Fraction(a), x_v), (Fraction(b), y_v), (Fraction(c), x_v), (Fraction(d), y_v), (Fraction(e), "")]
            ans_terms = [(Fraction(a + c), x_v), (Fraction(b + d), y_v), (Fraction(e), "")]
            sub_form = "combine_two_var"
        op_node = op_linear_expr_combine_or_distribute(5, max(a, b, abs(c), abs(d), abs(e)), two_var=True)
    elif has_rat:
        d = rng.choice([2, 3, 4, 5, 6])
        c1 = Fraction(rng.randint(1, d * 2 - 1), d)
        c2 = Fraction(rng.randint(1, d * 2 - 1), d) * (-1 if (has_neg and rng.random() < 0.6) else 1)
        k1 = Fraction(rng.randint(1, 9), 1)
        k2 = Fraction(rng.randint(1, 7), 1) * (-1 if (has_neg and rng.random() < 0.5) else 1)
        terms = [(c1, x_v), (k1, ""), (c2, x_v), (k2, "")]
        ans_terms = [(c1 + c2, x_v), (k1 + k2, "")]
        op_node = op_linear_expr_combine_or_distribute(4, 12, rational_coeffs=True)
        sub_form = "combine_rational_1v"
    elif frac < 0.35:
        a = rng.randint(2, 12)
        b = rng.randint(2, 12) * (-1 if has_neg else 1)
        if has_neg and a + b == 0:
            a += 3
        c = rng.randint(1, 15)
        terms = [(Fraction(a), x_v), (Fraction(b), x_v), (Fraction(c), "")]
        ans_terms = [(Fraction(a + b), x_v), (Fraction(c), "")]
        op_node = op_linear_expr_combine_or_distribute(3, max(a, abs(b), c))
        sub_form = "combine_3_terms"
    elif frac < 0.72:
        a = rng.randint(3, 14)
        c = rng.randint(2, 12) * (rng.choice([-1, 1]) if has_neg else 1)
        b = rng.randint(2, 14)
        d = rng.randint(1, 14) * (rng.choice([-1, 1]) if has_neg else 1)
        terms = [(Fraction(a), x_v), (Fraction(b), ""), (Fraction(c), x_v), (Fraction(d), "")]
        ans_terms = [(Fraction(a + c), x_v), (Fraction(b + d), "")]
        op_node = op_linear_expr_combine_or_distribute(4, max(a, b, abs(c), abs(d)))
        sub_form = "combine_4_terms"
    else:
        a = rng.randint(4, 18)
        c = rng.randint(2, 14) * (-1 if has_neg else 1)
        e = rng.randint(2, 11)
        b = rng.randint(5, 22)
        d = -rng.randint(1, b - 1) if not has_neg else -rng.randint(3, 25)
        terms = [(Fraction(a), x_v), (Fraction(b), ""), (Fraction(c), x_v), (Fraction(d), ""), (Fraction(e), x_v)]
        ans_terms = [(Fraction(a + c + e), x_v), (Fraction(b + d), "")]
        op_node = op_linear_expr_combine_or_distribute(5, max(a, b, abs(c), abs(d), e))
        sub_form = "combine_5_terms"

    expr_tex, expr_txt = _fmt_lin_terms_tex(terms)
    ans_tex, _ = _fmt_lin_terms_tex(ans_terms)
    prompt_tex = rf"\text{{Simplify by combining like terms: }} {expr_tex}"
    prompt_txt = f"Simplify by combining like terms: {expr_txt}"
    builder.add_step(
        concepts=[("concept:combine_like_terms", "intro_algebraic_expressions", 1.55 + (0.25 if len(terms) >= 4 else 0.0), 2)],
        operations=[op_node],
    )
    return QuestionInstance(
        archetype_id="expr_combine_like_terms",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "symbolic_simplify", "expr_tex": expr_tex, "forbid_parens": True},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 28. prop_distributive_algebraic_area_model (SVG: area_model_svg)
# ---------------------------------------------------------------------------


def _gen_prop_distributive_algebraic_area_model(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_rat = "mod_rational_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    var = pick_var(rng, settings)
    split = rng.choice(["vertical", "horizontal"])

    if has_rat:
        d = rng.choice([2, 3, 4, 5])
        a_f = Fraction(rng.randint(1, d - 1), d)
        b_i = d * rng.randint(1, 5)
        c_i = d * rng.randint(1, 6)
        a_s, a_tex = _fmt_frac_plain(a_f), _fmt_frac_tex(a_f)
        expr_tex = rf"{a_tex}({b_i}{var} + {c_i})"
        ans_tex, _ = _fmt_lin_terms_tex([(a_f * b_i, var), (a_f * c_i, "")])
        svg = area_model_svg(a_s, f"{b_i}{var}", str(c_i), split=split)
        op_node = op_linear_expr_combine_or_distribute(3, max(b_i, c_i), rational_coeffs=True)
        sub_form = "area_alg_rational"
    elif frac < 0.35:
        a = rng.randint(2, 9)
        c = rng.randint(2, 12)
        expr_tex = f"{a}({var} + {c})"
        ans_tex, _ = _fmt_lin_terms_tex([(Fraction(a), var), (Fraction(a * c), "")])
        svg = area_model_svg(str(a), var, str(c), split=split)
        op_node = op_linear_expr_combine_or_distribute(2, max(a, c))
        sub_form = "area_alg_monic"
    elif frac < 0.72:
        a = rng.randint(2, 11)
        b = rng.randint(2, 7)
        c = rng.randint(2, 12)
        expr_tex = f"{a}({b}{var} + {c})"
        ans_tex, _ = _fmt_lin_terms_tex([(Fraction(a * b), var), (Fraction(a * c), "")])
        svg = area_model_svg(str(a), f"{b}{var}", str(c), split=split)
        op_node = op_linear_expr_combine_or_distribute(3, max(a * b, a * c))
        sub_form = "area_alg_nonmonic"
    else:
        a = rng.randint(4, 15)
        b = rng.randint(2, 9)
        c = rng.randint(3, 14)
        expr_tex = f"{a}({b}{var} + {c})"
        ans_tex, _ = _fmt_lin_terms_tex([(Fraction(a * b), var), (Fraction(a * c), "")])
        svg = area_model_svg(str(a), f"{b}{var}", str(c), split=split, orientation="flipped")
        op_node = op_linear_expr_combine_or_distribute(3, max(a * b, a * c))
        sub_form = "area_alg_flipped_large"

    prompt_tex = rf"\text{{Use the area model to write an equivalent expanded expression for: }} {expr_tex}"
    prompt_txt = f"Use the area model to write an equivalent expanded expression for the shown rectangle."
    builder.add_step(
        concepts=[("concept:algebraic_area_distributive", "intro_algebraic_expressions", 1.6 + (0.25 if frac >= 0.35 else 0.0), 2)],
        operations=[op_node],
        traps=[TRAP_DISTRIBUTE_FIRST_TERM_ONLY_OR_NEG_SIGN],
    )
    return QuestionInstance(
        archetype_id="prop_distributive_algebraic_area_model",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "symbolic_simplify", "expr_tex": expr_tex, "forbid_parens": True, "has_diagram": True},
        sub_form=sub_form,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "area_model_alg", "expr": expr_tex}},
    )


# ---------------------------------------------------------------------------
# 29. prop_distributive_and_simplify_algebraic
# ---------------------------------------------------------------------------


def _gen_prop_distributive_and_simplify_algebraic(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_rat = "mod_rational_quantities" in modifiers
    has_two = "mod_two_variables_or_powers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    x_v, y_v = pick_var_pair(rng, settings)
    traps: list[NodeSpec] = [TRAP_DISTRIBUTE_FIRST_TERM_ONLY_OR_NEG_SIGN]

    if has_two:
        a = rng.randint(2, 7)
        b = rng.randint(1, 5)
        c = rng.randint(2, 6)
        d = rng.randint(2, 6)
        e = rng.randint(1, 5)
        f = rng.randint(2, 6)
        if has_neg:
            expr_tex = f"{a}({b}{x_v} - {c}{y_v}) - {d}({e}{x_v} + {f}{y_v})"
            ans_terms = [(Fraction(a * b - d * e), x_v), (Fraction(-a * c - d * f), y_v)]
        else:
            expr_tex = f"{a}({b}{x_v} + {c}{y_v}) + {d}({e}{x_v} + {f}{y_v})"
            ans_terms = [(Fraction(a * b + d * e), x_v), (Fraction(a * c + d * f), y_v)]
        op_node = op_linear_expr_combine_or_distribute(6, max(a * c, d * f), n_groups=2, two_var=True)
        sub_form = "dist_two_var_groups"
    elif has_rat:
        den = rng.choice([2, 3, 4, 5, 6, 8])
        k = den * rng.randint(1, 3)
        n1 = rng.randint(1, den - 1)
        while math.gcd(n1, den) != 1:
            n1 = rng.randint(1, den - 1)
        d2 = rng.choice([x for x in (2, 3, 4, 5) if k % x == 0] or [den])
        n2 = rng.randint(1, d2 - 1) if d2 > 1 else 1
        f1 = Fraction(n1, den)
        f2 = Fraction(n2, d2)
        sign_k = -1 if has_neg else 1
        op_in = "-" if has_neg else "+"
        expr_tex = rf"{sign_k * k}\left({_fmt_frac_tex(f1)}{x_v} {op_in} {_fmt_frac_tex(f2)}\right)"
        c_x = Fraction(sign_k * k) * f1
        c_0 = Fraction(sign_k * k) * (-f2 if has_neg else f2)
        ans_terms = [(c_x, x_v), (c_0, "")]
        op_node = op_linear_expr_combine_or_distribute(3, k, n_groups=1, rational_coeffs=True)
        sub_form = "dist_rational_clear"
    elif frac < 0.35:
        a = rng.randint(2, 11)
        c = rng.randint(2, 12)
        if has_neg:
            if rng.random() < 0.35:
                expr_tex = f"-({x_v} + {c})"
                ans_terms = [(Fraction(-1), x_v), (Fraction(-c), "")]
            else:
                expr_tex = f"-{a}({x_v} - {c})"
                ans_terms = [(Fraction(-a), x_v), (Fraction(a * c), "")]
        else:
            expr_tex = f"{a}({x_v} + {c})"
            ans_terms = [(Fraction(a), x_v), (Fraction(a * c), "")]
        op_node = op_linear_expr_combine_or_distribute(2, max(a, c), n_groups=1)
        sub_form = "dist_single_group"
    elif frac < 0.72:
        a = rng.randint(2, 8)
        b = rng.randint(2, 6)
        c = rng.randint(2, 10)
        d = rng.randint(2, 12)
        if has_neg:
            expr_tex = f"{d} - {a}({b}{x_v} - {c})"
            ans_terms = [(Fraction(-a * b), x_v), (Fraction(d + a * c), "")]
        else:
            expr_tex = f"{a}({b}{x_v} + {c}) + {d}{x_v}"
            ans_terms = [(Fraction(a * b + d), x_v), (Fraction(a * c), "")]
        op_node = op_linear_expr_combine_or_distribute(3, max(a * b, a * c, d), n_groups=1)
        sub_form = "dist_and_combine_one"
    else:
        a = rng.randint(2, 7)
        b = rng.randint(2, 6)
        c = rng.randint(2, 9)
        d = rng.randint(2, 6)
        e = rng.randint(1, 5)
        f = rng.randint(2, 9)
        if has_neg:
            expr_tex = f"{a}({b}{x_v} - {c}) - {d}({e}{x_v} + {f})"
            ans_terms = [(Fraction(a * b - d * e), x_v), (Fraction(-a * c - d * f), "")]
        else:
            expr_tex = f"{a}({b}{x_v} + {c}) + {d}({e}{x_v} + {f})"
            ans_terms = [(Fraction(a * b + d * e), x_v), (Fraction(a * c + d * f), "")]
        op_node = op_linear_expr_combine_or_distribute(4, max(a * c, d * f), n_groups=2)
        sub_form = "dist_two_groups"

    ans_tex, _ = _fmt_lin_terms_tex(ans_terms)
    prompt_tex = rf"\text{{Distribute and simplify: }} {expr_tex}"
    prompt_txt = f"Distribute and simplify: {expr_tex}"
    builder.add_step(
        concepts=[("concept:distribute_and_simplify", "intro_algebraic_expressions", 1.65 + (0.35 if frac >= 0.72 else 0.0), 2)],
        operations=[op_node],
        traps=traps,
    )
    if (frac >= 0.72 and not has_rat) or has_two:
        builder.add_step(
            concepts=[("concept:combine_after_distribute", "intro_algebraic_expressions", 1.55, 2)],
            operations=[op_linear_expr_combine_or_distribute(4 if not has_two else 6, max(a * c, d * f), two_var=has_two, node_id="op:combine_after_distribute")],
        )
    return QuestionInstance(
        archetype_id="prop_distributive_and_simplify_algebraic",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "symbolic_simplify", "expr_tex": expr_tex, "forbid_parens": True},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# Registry declarations (6 modifiers, 29 archetypes, 37 TopicSpecs, 9 shifts)
# ---------------------------------------------------------------------------

ARITHMETIC_AND_EXPRESSIONS_MODIFIERS: tuple[ModifierDef, ...] = (
    MOD_SIGNED_NUMBERS,
    MOD_MIXED_NUMBERS,
    MOD_THREE_OPERANDS,
    MOD_RATIONAL_QUANTITIES,
    MOD_NESTED_GROUPING_OR_ABS,
    MOD_TWO_VARIABLES_OR_POWERS,
)

ARITHMETIC_AND_EXPRESSIONS_ARCHETYPES: tuple[QuestionArchetype, ...] = (
    QuestionArchetype(
        archetype_id="whole_word_and_standard_form",
        domain="arithmetic_and_expressions",
        title="Whole Numbers: Word Form & Standard Form",
        solving_strategy="Read or construct place-value periods (thousands, millions, billions, trillions), tracking skipped zero periods.",
        disjointness_rule="Whole-number English words <-> digits only; no rounding or decimal place names.",
        topics=frozenset({"pa_writing_numbers_with_words"}),
        required_skills=frozenset({"whole_numbers", "place_value"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:1-1:fs-id2326974",
            "prealgebra-2e:1-1:fs-id2376697",
            "elementary-algebra-2e:1-1:fs-id1170655164754",
            "elementary-algebra-2e:1-1:fs-id1170655171204",
        ),
        generator_fn=_gen_whole_word_and_standard_form,
        verify_fn=verify_whole_number_or_division,
    ),
    QuestionArchetype(
        archetype_id="whole_place_value_and_rounding",
        domain="arithmetic_and_expressions",
        title="Whole-Number Place Value & Rounding",
        solving_strategy="Locate the target place-value digit and round half up, cascading carries across consecutive 9s when required.",
        disjointness_rule="Whole-number place identification and rounding only; excludes decimal rounding and word naming.",
        topics=frozenset({"pa_whole_number_place_value_and_rounding"}),
        required_skills=frozenset({"whole_numbers", "place_value"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:1-1:fs-id1891091",
            "prealgebra-2e:1-1:fs-id1395272",
            "prealgebra-2e:1-1:fs-id3407439",
            "prealgebra-2e:1-1:fs-id1263758",
            "elementary-algebra-2e:1-1:fs-id1170655108736",
        ),
        generator_fn=_gen_whole_place_value_and_rounding,
        verify_fn=verify_whole_number_or_division,
        prereq_archetypes=("whole_word_and_standard_form",),
    ),
    QuestionArchetype(
        archetype_id="whole_long_division_quotient_remainder",
        domain="arithmetic_and_expressions",
        title="Multi-Digit Long Division with Remainders",
        solving_strategy="Apply the standard Euclidean division algorithm to find quotient and nonzero remainder (or interpret leftover/ceiling).",
        disjointness_rule="Whole-number division with remainder q R r or container/leftover word problems; no fraction quotients.",
        topics=frozenset({"g6_long_division_with_remainders"}),
        required_skills=frozenset({"whole_numbers", "arithmetic"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:1-5:fs-id2466254",
            "prealgebra-2e:1-5:fs-id2597529",
            "prealgebra-2e:1-5:fs-id2482169",
            "prealgebra-2e:1-5:fs-id2316210",
            "CCSS:6.NS.B.2",
        ),
        generator_fn=_gen_whole_long_division_quotient_remainder,
        verify_fn=verify_whole_number_or_division,
        prereq_archetypes=("whole_word_and_standard_form",),
    ),
    QuestionArchetype(
        archetype_id="arith_equal_groups_how_many_groups",
        domain="arithmetic_and_expressions",
        title="Measurement Division: How Many Groups / Times?",
        solving_strategy="Divide total quantity by group size to determine how many groups fit or how many times larger one quantity is, modeled with a tape diagram.",
        disjointness_rule="Measurement division (unknown number of groups) with tape_svg diagram.",
        topics=frozenset({"g6_how_many_groups_times"}),
        required_skills=frozenset({"arithmetic", "fractions", "word_problem"}),
        compatible_modifiers=frozenset({"mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:1-5:fs-id1567366",
            "CCSS:6.NS.A.1",
        ),
        generator_fn=_gen_arith_equal_groups_how_many_groups,
        verify_fn=verify_whole_number_or_division,
        prereq_archetypes=("whole_long_division_quotient_remainder",),
        coreq_archetypes=("arith_equal_groups_amount_per_group",),
    ),
    QuestionArchetype(
        archetype_id="arith_equal_groups_amount_per_group",
        domain="arithmetic_and_expressions",
        title="Partitive Division: Amount in One Group?",
        solving_strategy="Divide total quantity by the number (or fraction) of groups to find the amount in 1 full group, modeled with a tape diagram.",
        disjointness_rule="Partitive division (unknown size of 1 full group) with tape_svg diagram.",
        topics=frozenset({"g6_how_much_in_each_group_time"}),
        required_skills=frozenset({"arithmetic", "fractions", "word_problem"}),
        compatible_modifiers=frozenset({"mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:1-5:fs-id1918047",
            "prealgebra-2e:1-4:fs-id2215808",
            "CCSS:6.NS.A.1",
        ),
        generator_fn=_gen_arith_equal_groups_amount_per_group,
        verify_fn=verify_whole_number_or_division,
        prereq_archetypes=("whole_long_division_quotient_remainder",),
    ),
    QuestionArchetype(
        archetype_id="numline_read_and_locate_points",
        domain="arithmetic_and_expressions",
        title="Locate & Read Signed Numbers on a Number Line",
        solving_strategy="Read signed integer, half, or fractional tick subdivisions relative to 0 on a horizontal number line.",
        disjointness_rule="Pure coordinate reading on number_line_points_svg without word-problem hops.",
        topics=frozenset({"g6_numbers_on_a_number_line"}),
        required_skills=frozenset({"number_line_opposites_abs"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-1:fs-id1975221",
            "elementary-algebra-2e:1-8:fs-id1170654932285",
            "elementary-algebra-2e:1-8:fs-id1170655097828",
            "CCSS:6.NS.C.6c",
        ),
        generator_fn=_gen_numline_read_and_locate_points,
        verify_fn=verify_number_line_or_ordering,
    ),
    QuestionArchetype(
        archetype_id="numline_signed_context_and_hops",
        domain="arithmetic_and_expressions",
        title="Number-Line Contexts: Elevation, Temperature & Hops",
        solving_strategy="Represent signed quantities relative to 0, follow directed hop arcs across 0, or compute vertical distance between opposite signs.",
        disjointness_rule="Contextual signed word problem paired with number_line_points_svg.",
        topics=frozenset({"g6_number_line_word_problems"}),
        required_skills=frozenset({"number_line_opposites_abs", "word_problem"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-1:fs-id1199536",
            "prealgebra-2e:3-2:fs-id1166761492962",
            "prealgebra-2e:3-3:fs-id2369853",
            "CCSS:6.NS.C.5",
        ),
        generator_fn=_gen_numline_signed_context_and_hops,
        verify_fn=verify_number_line_or_ordering,
        prereq_archetypes=("numline_read_and_locate_points",),
    ),
    QuestionArchetype(
        archetype_id="num_opposites_and_double_negation",
        domain="arithmetic_and_expressions",
        title="Opposites & Double Negation",
        solving_strategy="Reflect signed values across 0 and simplify nested negation such as -(-a) or -x at signed substitutions.",
        disjointness_rule="Additive opposite/double-negation only; no absolute-value bars.",
        topics=frozenset({"g6_opposites_of_numbers", "pa_properties_of_identity_inverses_and_zero"}),
        required_skills=frozenset({"number_line_opposites_abs"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-1:fs-id3416212",
            "prealgebra-2e:3-1:fs-id1335351",
            "prealgebra-2e:3-1:fs-id1976792",
            "elementary-algebra-2e:1-3:fs-id1170655126382",
            "CCSS:6.NS.C.6a",
        ),
        generator_fn=_gen_num_opposites_and_double_negation,
        verify_fn=verify_number_line_or_ordering,
        prereq_archetypes=("numline_read_and_locate_points",),
    ),
    QuestionArchetype(
        archetype_id="num_absolute_value_evaluate",
        domain="arithmetic_and_expressions",
        title="Evaluate Absolute-Value Expressions",
        solving_strategy="Compute distance from 0 inside absolute-value bars before applying any outside negation, coefficient, or difference.",
        disjointness_rule="Single/combined numerical absolute-value evaluation; no inequalities or lists.",
        topics=frozenset({"g6_absolute_values"}),
        required_skills=frozenset({"number_line_opposites_abs"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-1:fs-id1272287",
            "prealgebra-2e:3-1:fs-id3917008",
            "prealgebra-2e:3-1:fs-id2580509",
            "prealgebra-2e:3-1:fs-id1750035",
            "CCSS:6.NS.C.7c",
        ),
        generator_fn=_gen_num_absolute_value_evaluate,
        verify_fn=verify_number_line_or_ordering,
        prereq_archetypes=("numline_read_and_locate_points", "num_opposites_and_double_negation"),
    ),
    QuestionArchetype(
        archetype_id="num_compare_signed_rationals",
        domain="arithmetic_and_expressions",
        title="Compare Two Signed Numbers",
        solving_strategy="Compare relative left-to-right position on the number line (remembering larger magnitude negative numbers are smaller).",
        disjointness_rule="Binary <, >, = comparison of signed numbers without absolute-value bars.",
        topics=frozenset({"g6_comparing_numbers"}),
        required_skills=frozenset({"number_line_opposites_abs"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-1:fs-id3350134",
            "elementary-algebra-2e:1-8:fs-id1170654942212",
            "elementary-algebra-2e:1-8:fs-id1170655062741",
            "CCSS:6.NS.C.7a",
        ),
        generator_fn=_gen_num_compare_signed_rationals,
        verify_fn=verify_number_line_or_ordering,
        prereq_archetypes=("numline_read_and_locate_points",),
    ),
    QuestionArchetype(
        archetype_id="num_compare_with_absolute_value",
        domain="arithmetic_and_expressions",
        title="Compare Signed Numbers with Absolute Values",
        solving_strategy="Evaluate each absolute-value expression (respecting outside minus signs) before choosing <, >, or =.",
        disjointness_rule="Binary <, >, = comparison containing at least one absolute-value expression.",
        topics=frozenset({"g6_comparing_with_absolute_values"}),
        required_skills=frozenset({"number_line_opposites_abs"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-1:fs-id1271821",
            "elementary-algebra-2e:1-3:fs-id1170654887753",
            "intermediate-algebra-2e:1-2:fs-id1167835595046",
            "CCSS:6.NS.C.7d",
        ),
        generator_fn=_gen_num_compare_with_absolute_value,
        verify_fn=verify_number_line_or_ordering,
        prereq_archetypes=("num_absolute_value_evaluate", "num_compare_signed_rationals"),
    ),
    QuestionArchetype(
        archetype_id="num_order_signed_rationals",
        domain="arithmetic_and_expressions",
        title="Order Lists of Signed Numbers",
        solving_strategy="Sort 3–5 signed integers, decimals, or fractions in ascending or descending order using number-line position.",
        disjointness_rule="Orders 3–5 plain signed numbers without absolute-value bars.",
        topics=frozenset({"g6_ordering_numbers"}),
        required_skills=frozenset({"number_line_opposites_abs"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "elementary-algebra-2e:1-8:fs-id1170654932285",
            "CCSS:6.NS.C.7b",
        ),
        generator_fn=_gen_num_order_signed_rationals,
        verify_fn=verify_number_line_or_ordering,
        prereq_archetypes=("num_compare_signed_rationals",),
    ),
    QuestionArchetype(
        archetype_id="num_order_with_absolute_value",
        domain="arithmetic_and_expressions",
        title="Order Lists Mixed with Absolute Values",
        solving_strategy="Evaluate each signed or absolute-value entry first, then sort the original expressions in the requested order.",
        disjointness_rule="Orders 3–5 distinct-valued items mixing absolute-value bars and signed numbers.",
        topics=frozenset({"g6_ordering_with_absolute_values"}),
        required_skills=frozenset({"number_line_opposites_abs"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-1:fs-id1271821",
            "CCSS:6.NS.C.7d",
        ),
        generator_fn=_gen_num_order_with_absolute_value,
        verify_fn=verify_number_line_or_ordering,
        prereq_archetypes=("num_compare_with_absolute_value", "num_order_signed_rationals"),
    ),
    QuestionArchetype(
        archetype_id="real_classify_number_sets",
        domain="arithmetic_and_expressions",
        title="Classify Real Number Subsets",
        solving_strategy="Simplify disguised radicals or quotients first, then list all applicable subsets from Natural through Real.",
        disjointness_rule="Set-membership classification (Natural/Whole/Integer/Rational/Irrational/Real).",
        topics=frozenset({"sets_of_numbers"}),
        required_skills=frozenset({"real_number_sets", "perfect_squares_roots"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:7-1:fs-id1297343",
            "prealgebra-2e:7-1:fs-id1218956",
            "prealgebra-2e:7-1:fs-id1383864",
            "elementary-algebra-2e:1-8:fs-id1170655060241",
            "college-algebra-2e:1-1:Example_01_01_05",
        ),
        generator_fn=_gen_real_classify_number_sets,
        verify_fn=verify_real_number_sets,
        prereq_archetypes=("conv_fraction_and_decimal", "rad_evaluate_perfect_squares_and_roots"),
    ),
    QuestionArchetype(
        archetype_id="signed_add_subtract",
        domain="arithmetic_and_expressions",
        title="Add & Subtract Signed Numbers",
        solving_strategy="Convert subtraction to adding the opposite, combine same/opposite signs accurately, and simplify nested parentheses.",
        disjointness_rule="Signed addition/subtraction only (no multiplication, division, or exponents).",
        topics=frozenset({"pa_integers_adding_and_subtracting", "rational_add_subtract"}),
        required_skills=frozenset({"signed_integers"}),
        compatible_modifiers=frozenset({"mod_three_operands", "mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-2:fs-id1166761426960",
            "prealgebra-2e:3-3:fs-id2670060",
            "prealgebra-2e:3-3:fs-id1522872",
            "prealgebra-2e:3-3:fs-id2306385",
            "intermediate-algebra-2e:1-2:fs-id1167835416831",
        ),
        generator_fn=_gen_signed_add_subtract,
        verify_fn=verify_signed_or_pemdas_eval,
        prereq_archetypes=("numline_signed_context_and_hops", "num_opposites_and_double_negation", "num_absolute_value_evaluate"),
    ),
    QuestionArchetype(
        archetype_id="signed_multiply",
        domain="arithmetic_and_expressions",
        title="Multiply Signed Numbers",
        solving_strategy="Track negative-factor parity (even -> positive, odd -> negative) and multiply exact magnitudes.",
        disjointness_rule="Signed multiplication only (integers, repeated-loss contexts, or rationals).",
        topics=frozenset({"pa_integers_multiplying", "rational_multiply"}),
        required_skills=frozenset({"signed_integers"}),
        compatible_modifiers=frozenset({"mod_three_operands", "mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-4:fs-id1365812",
            "elementary-algebra-2e:1-4:fs-id1170654115992",
            "elementary-algebra-2e:1-4:fs-id1170652620542",
        ),
        generator_fn=_gen_signed_multiply,
        verify_fn=verify_signed_or_pemdas_eval,
        prereq_archetypes=("signed_add_subtract",),
    ),
    QuestionArchetype(
        archetype_id="signed_divide",
        domain="arithmetic_and_expressions",
        title="Divide Signed Numbers",
        solving_strategy="Apply quotient sign rules and reduce exact integer or rational quotients to lowest terms.",
        disjointness_rule="Signed division (or chained signed mul/div) excluding division by zero.",
        topics=frozenset({"pa_integers_dividing", "rational_divide"}),
        required_skills=frozenset({"signed_integers"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:3-4:fs-id1355068",
            "prealgebra-2e:3-4:fs-id1792489",
            "elementary-algebra-2e:1-4:fs-id1170653767572",
        ),
        generator_fn=_gen_signed_divide,
        verify_fn=verify_signed_or_pemdas_eval,
        prereq_archetypes=("signed_multiply", "whole_long_division_quotient_remainder"),
    ),
    QuestionArchetype(
        archetype_id="expr_numeric_whole_exponents",
        domain="arithmetic_and_expressions",
        title="Evaluate Numeric Expressions with Whole Exponents",
        solving_strategy="Evaluate repeated multiplication powers carefully distinguishing (-b)^n from -b^n, then combine terms.",
        disjointness_rule="Numeric power evaluation without nested grouping brackets or algebraic variables.",
        topics=frozenset({"g6_numeric_expressions_with_exponents", "order_of_operations"}),
        required_skills=frozenset({"numeric_exponents_order"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:2-1:fs-id1971784",
            "prealgebra-2e:2-1:fs-id1962334",
            "prealgebra-2e:2-1:fs-id1956303",
            "prealgebra-2e:3-4:fs-id2218242",
            "CCSS:6.EE.A.1",
        ),
        generator_fn=_gen_expr_numeric_whole_exponents,
        verify_fn=verify_signed_or_pemdas_eval,
        prereq_archetypes=("whole_word_and_standard_form",),
    ),
    QuestionArchetype(
        archetype_id="expr_order_of_operations_numeric",
        domain="arithmetic_and_expressions",
        title="Numeric Order of Operations (PEMDAS)",
        solving_strategy="Evaluate grouping symbols (including brackets, fraction bars, or absolute values), exponents, multiply/divide left-to-right, then add/subtract left-to-right.",
        disjointness_rule="Multi-operation numeric PEMDAS evaluation without variables.",
        topics=frozenset({"g6_numeric_expressions_and_order_of_operations", "order_of_operations", "a2_beginning_algebra_order_of_operations"}),
        required_skills=frozenset({"numeric_exponents_order"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_rational_quantities", "mod_nested_grouping_or_abs"}),
        source_refs=(
            "prealgebra-2e:2-1:fs-id1949613",
            "prealgebra-2e:2-1:fs-id1201946",
            "prealgebra-2e:2-1:fs-id2877211",
            "prealgebra-2e:2-1:fs-id2563011",
            "prealgebra-2e:3-1:fs-id1708871",
            "prealgebra-2e:3-4:fs-id1919519",
            "college-algebra-2e:1-1:Example_01_01_06",
        ),
        generator_fn=_gen_expr_order_of_operations_numeric,
        verify_fn=verify_signed_or_pemdas_eval,
        prereq_archetypes=("expr_numeric_whole_exponents", "whole_long_division_quotient_remainder"),
    ),
    QuestionArchetype(
        archetype_id="expr_translate_verbal_numeric",
        domain="arithmetic_and_expressions",
        title="Translate Verbal Phrases to Numerical Expressions",
        solving_strategy="Translate English operation keywords (including reversal phrases and grouped sums) into an unevaluated numerical expression.",
        disjointness_rule="Produces an unevaluated numerical expression with no variables.",
        topics=frozenset({"g6_writing_numeric_expressions"}),
        required_skills=frozenset({"numeric_exponents_order"}),
        compatible_modifiers=frozenset({"mod_signed_numbers"}),
        source_refs=(
            "prealgebra-2e:1-2:fs-id1826874",
            "prealgebra-2e:1-3:fs-id2297604",
            "prealgebra-2e:1-4:fs-id1361120",
            "prealgebra-2e:3-2:fs-id1166761494197",
            "CCSS:6.EE.A.2a",
        ),
        generator_fn=_gen_expr_translate_verbal_numeric,
        verify_fn=verify_properties_of_operations,
        prereq_archetypes=("expr_order_of_operations_numeric",),
    ),
    QuestionArchetype(
        archetype_id="prop_commutative_and_associative_regroup",
        domain="arithmetic_and_expressions",
        title="Commutative & Associative Properties Regrouping",
        solving_strategy="Reorder or regroup addends/factors to pair compatible numbers (100s, 1s, reciprocals, or additive opposites).",
        disjointness_rule="Applies commutative/associative regrouping rather than distributive expansion or zero division.",
        topics=frozenset({"g6_properties_of_addition_and_multiplication", "pa_properties_of_identity_inverses_and_zero"}),
        required_skills=frozenset({"numeric_exponents_order"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:7-2:fs-id1166497310010",
            "prealgebra-2e:7-2:fs-id1228597",
            "prealgebra-2e:7-2:fs-id1946840",
            "prealgebra-2e:7-2:fs-id1166491053466",
            "prealgebra-2e:7-2:fs-id1280568",
            "CCSS:6.EE.A.3",
        ),
        generator_fn=_gen_prop_commutative_and_associative_regroup,
        verify_fn=verify_properties_of_operations,
        prereq_archetypes=("expr_order_of_operations_numeric",),
    ),
    QuestionArchetype(
        archetype_id="prop_identity_inverses_and_zero",
        domain="arithmetic_and_expressions",
        title="Properties of Identity, Inverses & Zero",
        solving_strategy="Find additive/multiplicative inverses, distinguish 0/a = 0 from undefined a/0, and cancel reciprocal or opposite pairs.",
        disjointness_rule="Focuses on additive/multiplicative inverses, identity, and division by zero.",
        topics=frozenset({"pa_properties_of_identity_inverses_and_zero"}),
        required_skills=frozenset({"signed_integers"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:7-4:fs-id1166497472973",
            "prealgebra-2e:7-4:fs-id1166497475337",
            "prealgebra-2e:7-4:fs-id1166497462627",
            "prealgebra-2e:7-4:fs-id1166497463421",
            "prealgebra-2e:7-4:fs-id1166497502588",
            "elementary-algebra-2e:1-9:fs-id1170654012879",
        ),
        generator_fn=_gen_prop_identity_inverses_and_zero,
        verify_fn=verify_properties_of_operations,
        prereq_archetypes=("num_opposites_and_double_negation", "signed_add_subtract", "signed_multiply"),
    ),
    QuestionArchetype(
        archetype_id="prop_distributive_numeric",
        domain="arithmetic_and_expressions",
        title="Numeric Distributive Property (Expand, Factor GCF & Mental Math)",
        solving_strategy="Expand a(b +- c), factor out the numeric GCF g(p + q), or split products near multiples of 10/100.",
        disjointness_rule="Symbolic numeric distributive rewriting/mental math without area-model SVG or variables.",
        topics=frozenset({"g6_distributive_property_numeric"}),
        required_skills=frozenset({"numeric_exponents_order"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "college-algebra-2e:1-1:Example_01_01_07",
            "CCSS:6.NS.B.4",
            "CCSS:6.EE.A.3",
        ),
        generator_fn=_gen_prop_distributive_numeric,
        verify_fn=verify_properties_of_operations,
        prereq_archetypes=("prop_commutative_and_associative_regroup",),
    ),
    QuestionArchetype(
        archetype_id="prop_distributive_numeric_area_model",
        domain="arithmetic_and_expressions",
        title="Numeric Distributive Property with Area Models",
        solving_strategy="Sum or invert partial rectangular areas in an area diagram modeling a(b + c).",
        disjointness_rule="Numeric distributive rectangle diagram via area_model_svg.",
        topics=frozenset({"g6_distributive_property_area_diagrams_numeric"}),
        required_skills=frozenset({"numeric_exponents_order"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "college-algebra-2e:1-1:Example_01_01_07",
            "CCSS:6.NS.B.4",
            "CCSS:6.EE.A.3",
        ),
        generator_fn=_gen_prop_distributive_numeric_area_model,
        verify_fn=verify_properties_of_operations,
        prereq_archetypes=("whole_word_and_standard_form",),
        coreq_archetypes=("prop_distributive_numeric",),
    ),
    QuestionArchetype(
        archetype_id="expr_translate_verbal_algebraic",
        domain="arithmetic_and_expressions",
        title="Translate Verbal Phrases to Algebraic Expressions",
        solving_strategy="Map English operation phrases (handling 'less than'/'subtracted from' reversals and grouping) into an algebraic expression.",
        disjointness_rule="Translates verbal phrases into algebraic expressions containing variables.",
        topics=frozenset({"g6_writing_algebraic_expressions", "verbal_expressions"}),
        required_skills=frozenset({"intro_algebraic_expressions"}),
        compatible_modifiers=frozenset({"mod_two_variables_or_powers"}),
        source_refs=(
            "prealgebra-2e:2-2:fs-id1563391",
            "prealgebra-2e:2-2:fs-id1313657",
            "prealgebra-2e:2-2:fs-id1683696",
            "elementary-algebra-2e:1-2:fs-id1170655354222",
            "intermediate-algebra-2e:1-1:fs-id1167836513192",
            "CCSS:6.EE.A.2a",
        ),
        generator_fn=_gen_expr_translate_verbal_algebraic,
        verify_fn=verify_algebraic_expression_instance,
        prereq_archetypes=("expr_translate_verbal_numeric",),
    ),
    QuestionArchetype(
        archetype_id="expr_evaluate_algebraic_substitution",
        domain="arithmetic_and_expressions",
        title="Evaluate Algebraic Expressions by Substitution",
        solving_strategy="Substitute the given numeric value(s) into the expression (preserving parentheses around negatives) and apply PEMDAS.",
        disjointness_rule="Numeric substitution evaluation producing a single constant value.",
        topics=frozenset({"g6_evaluating_algebraic_expressions", "order_of_operations", "a2_beginning_algebra_order_of_operations"}),
        required_skills=frozenset({"intro_algebraic_expressions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_rational_quantities", "mod_two_variables_or_powers"}),
        source_refs=(
            "prealgebra-2e:2-2:fs-id3218226",
            "prealgebra-2e:2-2:fs-id1948577",
            "prealgebra-2e:3-4:fs-id1943438",
            "intermediate-algebra-2e:1-2:fs-id1167832053133",
            "college-algebra-2e:1-1:Example_01_01_09",
            "CCSS:6.EE.A.2c",
        ),
        generator_fn=_gen_expr_evaluate_algebraic_substitution,
        verify_fn=verify_algebraic_expression_instance,
        prereq_archetypes=("expr_order_of_operations_numeric",),
    ),
    QuestionArchetype(
        archetype_id="expr_combine_like_terms",
        domain="arithmetic_and_expressions",
        title="Combine Like Terms",
        solving_strategy="Group terms sharing identical variable/exponent parts and add their signed or rational coefficients.",
        disjointness_rule="No parentheses to distribute; purely collecting like algebraic terms.",
        topics=frozenset({"g6_combining_like_terms", "a2_beginning_algebra_simplifying_algebraic_expressions"}),
        required_skills=frozenset({"intro_algebraic_expressions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_rational_quantities", "mod_two_variables_or_powers"}),
        source_refs=(
            "prealgebra-2e:2-2:fs-id1177028",
            "prealgebra-2e:2-2:fs-id1365874",
            "prealgebra-2e:7-2:fs-id1166483693176",
            "intermediate-algebra-2e:1-1:fs-id1167836652573",
            "CCSS:6.EE.A.3",
        ),
        generator_fn=_gen_expr_combine_like_terms,
        verify_fn=verify_algebraic_expression_instance,
        prereq_archetypes=("prop_commutative_and_associative_regroup", "expr_evaluate_algebraic_substitution"),
    ),
    QuestionArchetype(
        archetype_id="prop_distributive_algebraic_area_model",
        domain="arithmetic_and_expressions",
        title="Algebraic Distributive Property with Area Models",
        solving_strategy="Multiply the outer height across both variable and constant base segments shown in the area model and add the partial areas.",
        disjointness_rule="Algebraic distributive rectangle diagram via area_model_svg.",
        topics=frozenset({"g6_distributive_property_area_diagrams_algebraic"}),
        required_skills=frozenset({"intro_algebraic_expressions"}),
        compatible_modifiers=frozenset({"mod_rational_quantities"}),
        source_refs=(
            "prealgebra-2e:7-3:fs-id1477557",
            "CCSS:6.EE.A.3",
        ),
        generator_fn=_gen_prop_distributive_algebraic_area_model,
        verify_fn=verify_algebraic_expression_instance,
        prereq_archetypes=("prop_distributive_numeric_area_model", "expr_combine_like_terms"),
    ),
    QuestionArchetype(
        archetype_id="prop_distributive_and_simplify_algebraic",
        domain="arithmetic_and_expressions",
        title="Distribute & Simplify Algebraic Expressions",
        solving_strategy="Distribute outer scalar/signed/rational factors across each parenthesized group, then combine resulting like terms.",
        disjointness_rule="Symbolic algebraic expression with one or two parenthesized groups to expand and simplify.",
        topics=frozenset({"g6_distributive_property_algebraic", "distributive_property", "a2_beginning_algebra_simplifying_algebraic_expressions"}),
        required_skills=frozenset({"intro_algebraic_expressions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_rational_quantities", "mod_two_variables_or_powers"}),
        source_refs=(
            "prealgebra-2e:7-3:fs-id1477557",
            "prealgebra-2e:7-3:fs-id1951782",
            "prealgebra-2e:7-3:fs-id1486948",
            "prealgebra-2e:7-3:fs-id1535131",
            "prealgebra-2e:7-3:fs-id1491736",
            "prealgebra-2e:7-3:fs-id1166491429518",
            "college-algebra-2e:1-1:Example_01_01_12",
        ),
        generator_fn=_gen_prop_distributive_and_simplify_algebraic,
        verify_fn=verify_algebraic_expression_instance,
        prereq_archetypes=("prop_distributive_numeric", "expr_combine_like_terms"),
        coreq_archetypes=("prop_distributive_algebraic_area_model",),
    ),
)

# Calibrated via `preview_archetypes.py --domain arithmetic_and_expressions --calibrate` (with cross-stage shift refinement).
ARITHMETIC_AND_EXPRESSIONS_TOPIC_SPECS: tuple[TopicSpec, ...] = (
    # --- Grade 6 (l = 2, 22 topics) ---
    TopicSpec("g6_long_division_with_remainders", learner_stage=2, cutoffs=(4.13, 4.96, 6.63, 11.23)),
    TopicSpec("g6_how_many_groups_times", learner_stage=2, cutoffs=(5.25, 5.65, 5.91, 6.89)),
    TopicSpec("g6_how_much_in_each_group_time", learner_stage=2, cutoffs=(5.32, 5.93, 6.11, 6.82)),
    TopicSpec("g6_numbers_on_a_number_line", learner_stage=2, cutoffs=(2.44, 3.15, 3.25, 9.37)),
    TopicSpec("g6_number_line_word_problems", learner_stage=2, cutoffs=(3.95, 4.53, 5.55, 5.95)),
    TopicSpec("g6_opposites_of_numbers", learner_stage=2, cutoffs=(2.44, 3.02, 3.51, 4.55)),
    TopicSpec("g6_absolute_values", learner_stage=2, cutoffs=(2.83, 3.56, 7.24, 7.91)),
    TopicSpec("g6_comparing_numbers", learner_stage=2, cutoffs=(2.72, 5.41, 6.29, 11.18)),
    TopicSpec("g6_comparing_with_absolute_values", learner_stage=2, cutoffs=(6.12, 6.61, 7.47, 7.95)),
    TopicSpec("g6_ordering_numbers", learner_stage=2, cutoffs=(5.51, 5.94, 7.09, 7.79)),
    TopicSpec("g6_ordering_with_absolute_values", learner_stage=2, cutoffs=(6.37, 6.78, 7.84, 8.32)),
    TopicSpec("g6_numeric_expressions_with_exponents", learner_stage=2, cutoffs=(3.18, 4.18, 4.59, 5.75)),
    TopicSpec("g6_numeric_expressions_and_order_of_operations", learner_stage=2, cutoffs=(5.86, 6.41, 6.65, 9.42)),
    TopicSpec("g6_writing_numeric_expressions", learner_stage=2, cutoffs=(2.73, 3.29, 4.77, 6.57)),
    TopicSpec("g6_properties_of_addition_and_multiplication", learner_stage=2, cutoffs=(2.28, 2.73, 4.75, 6.62)),
    TopicSpec("g6_distributive_property_numeric", learner_stage=2, cutoffs=(5.2, 5.5, 6.09, 6.87)),
    TopicSpec("g6_distributive_property_area_diagrams_numeric", learner_stage=2, cutoffs=(2.41, 3.32, 3.68, 3.93)),
    TopicSpec("g6_writing_algebraic_expressions", learner_stage=2, cutoffs=(2.56, 3.14, 5.85, 6.25)),
    TopicSpec("g6_evaluating_algebraic_expressions", learner_stage=2, cutoffs=(2.56, 3.42, 3.75, 5.64)),
    TopicSpec("g6_combining_like_terms", learner_stage=2, cutoffs=(2.73, 3.82, 4.17, 4.32)),
    TopicSpec("g6_distributive_property_algebraic", learner_stage=2, cutoffs=(5.28, 6.1, 6.45, 6.95)),
    TopicSpec("g6_distributive_property_area_diagrams_algebraic", learner_stage=2, cutoffs=(5.22, 6.57, 6.78, 7.23)),
    # --- Pre-Algebra / Stage 3 (l = 3, 7 catalog + 2 archetype-only = 9 topics) ---
    TopicSpec("pa_writing_numbers_with_words", learner_stage=3, cutoffs=(1.08, 1.25, 1.55, 2.28)),
    TopicSpec("pa_whole_number_place_value_and_rounding", learner_stage=3, cutoffs=(1.02, 1.21, 3.04, 3.63)),
    TopicSpec("pa_properties_of_identity_inverses_and_zero", learner_stage=3, cutoffs=(2.15, 2.49, 3.5, 5.4)),
    TopicSpec(
        "pa_integers_adding_and_subtracting",
        learner_stage=3,
        cutoffs=(2.05, 4.93, 5.29, 5.64),
        excluded_modifiers=frozenset({"mod_rational_quantities"}),
    ),
    TopicSpec(
        "pa_integers_multiplying",
        learner_stage=3,
        cutoffs=(2.1, 2.53, 2.89, 3.17),
        excluded_modifiers=frozenset({"mod_rational_quantities"}),
    ),
    TopicSpec(
        "pa_integers_dividing",
        learner_stage=3,
        cutoffs=(2.3, 2.74, 4.8, 5.35),
        excluded_modifiers=frozenset({"mod_rational_quantities"}),
    ),
    TopicSpec("order_of_operations", learner_stage=3, cutoffs=(4.05, 4.9, 6.44, 8.04)),
    TopicSpec("verbal_expressions", learner_stage=3, cutoffs=(2.06, 3.66, 3.76, 7.28)),
    TopicSpec(
        "distributive_property",
        learner_stage=3,
        cutoffs=(3.73, 4.08, 4.34, 8.15),
        excluded_modifiers=frozenset({"mod_two_variables_or_powers"}),
    ),
    # --- Algebra 1 / Stage 4 (l = 4, 4 topics) ---
    TopicSpec("sets_of_numbers", learner_stage=4, cutoffs=(3.24, 3.46, 4.62, 5.23)),
    TopicSpec("rational_add_subtract", learner_stage=4, cutoffs=(3.14, 3.37, 4.03, 4.61)),
    TopicSpec("rational_multiply", learner_stage=4, cutoffs=(1.75, 1.95, 2.21, 2.67)),
    TopicSpec("rational_divide", learner_stage=4, cutoffs=(1.97, 2.24, 2.5, 3.71)),
    # --- Algebra 2 / Stage 5 (l = 5, 2 topics) ---
    TopicSpec("a2_beginning_algebra_order_of_operations", learner_stage=5, cutoffs=(1.56, 2.1, 2.71, 3.28)),
    TopicSpec("a2_beginning_algebra_simplifying_algebraic_expressions", learner_stage=5, cutoffs=(1.47, 1.64, 3.97, 4.38)),
)

ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK = DomainPack(
    domain="arithmetic_and_expressions",
    title="Arithmetic, Integers, Order of Ops & Expressions",
    modifiers=ARITHMETIC_AND_EXPRESSIONS_MODIFIERS,
    archetypes=ARITHMETIC_AND_EXPRESSIONS_ARCHETYPES,
    topic_specs=ARITHMETIC_AND_EXPRESSIONS_TOPIC_SPECS,
    shift_pairs=(
        CrossTopicShiftPair(
            early_topic_id="g6_opposites_of_numbers",
            late_topic_id="pa_properties_of_identity_inverses_and_zero",
            archetype_id="num_opposites_and_double_negation",
        ),
        CrossTopicShiftPair(
            early_topic_id="pa_integers_adding_and_subtracting",
            late_topic_id="rational_add_subtract",
            archetype_id="signed_add_subtract",
        ),
        CrossTopicShiftPair(
            early_topic_id="pa_integers_multiplying",
            late_topic_id="rational_multiply",
            archetype_id="signed_multiply",
        ),
        CrossTopicShiftPair(
            early_topic_id="pa_integers_dividing",
            late_topic_id="rational_divide",
            archetype_id="signed_divide",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_numeric_expressions_and_order_of_operations",
            late_topic_id="order_of_operations",
            archetype_id="expr_order_of_operations_numeric",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_evaluating_algebraic_expressions",
            late_topic_id="a2_beginning_algebra_order_of_operations",
            archetype_id="expr_evaluate_algebraic_substitution",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_writing_algebraic_expressions",
            late_topic_id="verbal_expressions",
            archetype_id="expr_translate_verbal_algebraic",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_distributive_property_algebraic",
            late_topic_id="distributive_property",
            archetype_id="prop_distributive_and_simplify_algebraic",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_combining_like_terms",
            late_topic_id="a2_beginning_algebra_simplifying_algebraic_expressions",
            archetype_id="expr_combine_like_terms",
        ),
    ),
    mined_sections=(
        "prealgebra-2e:1-1",
        "prealgebra-2e:1-2",
        "prealgebra-2e:1-3",
        "prealgebra-2e:1-4",
        "prealgebra-2e:1-5",
        "prealgebra-2e:2-1",
        "prealgebra-2e:2-2",
        "prealgebra-2e:3-1",
        "prealgebra-2e:3-2",
        "prealgebra-2e:3-3",
        "prealgebra-2e:3-4",
        "prealgebra-2e:7-1",
        "prealgebra-2e:7-2",
        "prealgebra-2e:7-3",
        "prealgebra-2e:7-4",
        "elementary-algebra-2e:1-1",
        "elementary-algebra-2e:1-2",
        "elementary-algebra-2e:1-3",
        "elementary-algebra-2e:1-4",
        "elementary-algebra-2e:1-8",
        "elementary-algebra-2e:1-9",
        "intermediate-algebra-2e:1-1",
        "intermediate-algebra-2e:1-2",
        "intermediate-algebra-2e:1-5",
        "college-algebra-2e:1-1",
    ),
    deferred_textbook_objectives=(
        "Single-step elementary whole-number +, -, * fact drills and base-10 block / two-color counter manipulative modeling (Prealgebra §1.1-§1.4, §3.2-§3.3) — subsumed into multi-digit division, signed arithmetic, and order-of-operations expressions.",
        "Divisibility tests, prime factorization, and LCM subsections embedded inside Beginning Algebra review sections (Elem. Alg. §1.1, Int. Alg. §1.1) — already covered in Domain #1 number_theory.",
        "Decimal/fraction ordering & repeating-decimal conversion subsections in Real Numbers sections (Elem. Alg. §1.8, College Alg. §1.1) and principal square-root evaluation (Elem. Alg. §1.8) — already covered in Domain #4 fractions_decimals_percents and Domain #3 exponents_and_radicals.",
        "Classifying equations vs. expressions and geometric surface-area/perimeter formula applications (Prealgebra §2.1, Elem. Alg. §1.2, College Alg. §1.1) — equation solving and geometry formulas belong to linear_equations_inequalities and geometry.",
    ),
)


def register_arithmetic_and_expressions_archetypes(
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> None:
    """Register the Arithmetic, Integers, Order of Ops & Expressions DomainPack (6 modifiers, 29 archetypes, 37 TopicSpecs)."""
    registry.register_domain_pack(ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK)
