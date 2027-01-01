"""Domain #4: Fractions, Decimals & Percents (Grade 6 -> Algebra 1).

Implements 3 shared orthogonal modifiers (``mod_signed_numbers``,
``mod_mixed_numbers``, ``mod_three_operands``), 33 course-agnostic atomic
``QuestionArchetype`` units backed by 21 mined OpenStax sections and 5 Grade 6
CCSS standards, 36 calibrated ``TopicSpec`` mappings (35 catalog topics +
archetype-only ``pa_complex_fractions``), and 5 ``CrossTopicShiftPair`` checks.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import math
import random
from typing import Any

from question_engine.diagrams.grade6_figures import (
    area_model_svg,
    decimal_hundredths_shade_svg,
    decimal_place_value_svg,
    percent_bar_svg,
    percent_circle_svg,
    percent_grid_svg,
    percent_hundred_grid_svg,
    prism_svg,
    rectangle_measure_svg,
    triangle_measure_svg,
)

from .formatting import clamp_intensity
from .primitives import (
    MOD_MIXED_NUMBERS,
    MOD_SIGNED_NUMBERS,
    MOD_THREE_OPERANDS,
    NodeSpec,
    TRAP_ADD_DENOMINATORS_DIRECTLY,
    TRAP_DECIMAL_DIVISOR_SHIFT,
    TRAP_DECIMAL_MISALIGN_RAGGED,
    TRAP_DECIMAL_PRODUCT_LEADING_ZEROS,
    TRAP_DISCOUNT_AMOUNT_VS_SALE_PRICE,
    TRAP_INTEREST_TIME_IN_MONTHS,
    TRAP_MIXED_NUMBER_BORROW_OR_IMPROPER,
    TRAP_PERCENT_CHANGE_WRONG_BASE,
    TRAP_PERCENT_DECIMAL_SHIFT_DIRECTION,
    TRAP_RECIPROCAL_WRONG_OPERAND,
    TRAP_ROUNDING_NINE_CARRY,
    op_decimal_arith,
    op_decimal_place_round,
    op_fraction_arith,
    op_int_gcd,
    op_int_lcm,
    op_integer_arith,
    op_percent_application,
    op_percent_convert,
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
    verify_exact_decimal_arithmetic,
    verify_fraction_decimal_conversion,
    verify_fraction_simplification_or_equivalence,
    verify_fraction_word_or_geometry,
    verify_mixed_improper_conversion,
    verify_percent_application,
    verify_percent_conversion_or_model,
    verify_reduced_fraction_arithmetic,
    verify_decimal_place_value_or_rounding,
)

# ---------------------------------------------------------------------------
# Pure-Python exact Fraction / Decimal formatting helpers
# ---------------------------------------------------------------------------


def _fmt_frac_tex(f: Fraction, *, mixed: bool = False) -> str:
    if f == 0:
        return "0"
    neg = f < 0
    af = abs(f)
    n, d = af.numerator, af.denominator
    sign = "-" if neg else ""
    if d == 1:
        return f"{sign}{n}"
    if mixed and n > d:
        w, r = divmod(n, d)
        return rf"{sign}{w}\frac{{{r}}}{{{d}}}"
    return rf"{sign}\frac{{{n}}}{{{d}}}"


def _fmt_frac_plain(f: Fraction, *, mixed: bool = False) -> str:
    if f == 0:
        return "0"
    neg = f < 0
    af = abs(f)
    n, d = af.numerator, af.denominator
    sign = "-" if neg else ""
    if d == 1:
        return f"{sign}{n}"
    if mixed and n > d:
        w, r = divmod(n, d)
        return f"{sign}{w} {r}/{d}"
    return f"{sign}{n}/{d}"


def _fmt_raw_frac_tex(num: int, den: int) -> str:
    if den < 0:
        num, den = -num, -den
    if num < 0:
        return rf"-\frac{{{-num}}}{{{den}}}"
    return rf"\frac{{{num}}}{{{den}}}"


def _fmt_operand_tex(f: Fraction, *, mixed: bool = False, wrap_neg: bool = False) -> str:
    s = _fmt_frac_tex(f, mixed=mixed)
    if wrap_neg and f < 0:
        return rf"\left({s}\right)"
    return s


def _fmt_operand_plain(f: Fraction, *, mixed: bool = False, wrap_neg: bool = False) -> str:
    s = _fmt_frac_plain(f, mixed=mixed)
    if wrap_neg and f < 0:
        return f"({s})"
    return s


def _fmt_dec(val: Decimal) -> str:
    if val == 0:
        return "0"
    s = format(val.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _fmt_dec_fixed(val: Decimal, places: int) -> str:
    q = Decimal(1).scaleb(-places)
    return format(val.quantize(q, rounding=ROUND_HALF_UP), "f")


def _dec_stats(s: str) -> tuple[int, int]:
    """Return ``(sig_digits, frac_places)`` for a decimal string."""
    clean = s.strip().lstrip("-+")
    if "." in clean:
        whole, frac = clean.split(".", 1)
        frac_places = len(frac)
    else:
        whole, frac = clean, ""
        frac_places = 0
    sig = (whole + frac).lstrip("0")
    return max(1, len(sig)), frac_places


def _frac_to_repeating_dec_tex(f: Fraction) -> tuple[str, str]:
    """Convert ``Fraction`` to exact ``(latex, plain)`` decimal, using ``\\overline`` if repeating."""
    neg = f < 0
    af = abs(f)
    whole, rem = divmod(af.numerator, af.denominator)
    sign = "-" if neg else ""
    if rem == 0:
        s = f"{sign}{whole}"
        return s, s
    seen: dict[int, int] = {}
    digits: list[str] = []
    pos = 0
    rep_start: int | None = None
    while rem != 0:
        if rem in seen:
            rep_start = seen[rem]
            break
        seen[rem] = pos
        rem *= 10
        d, rem = divmod(rem, af.denominator)
        digits.append(str(d))
        pos += 1
    if rep_start is None:
        s = f"{sign}{whole}.{''.join(digits)}"
        return s, s
    nonrep = "".join(digits[:rep_start])
    rep = "".join(digits[rep_start:])
    return rf"{sign}{whole}.{nonrep}\overline{{{rep}}}", f"{sign}{whole}.{nonrep}({rep})..."


def _make_mixed_operand(rng: random.Random, frac: float, *, allow_neg: bool) -> Fraction:
    if frac < 0.35:
        w = rng.randint(1, 3)
        d = rng.choice([2, 3, 4, 5])
    elif frac < 0.72:
        w = rng.randint(1, 5)
        d = rng.choice([3, 4, 5, 6, 8])
    else:
        w = rng.randint(2, 8)
        d = rng.choice([5, 6, 8, 9, 10, 12])
    r = rng.randint(1, d - 1)
    while math.gcd(r, d) != 1:
        r = rng.randint(1, d - 1)
    val = Fraction(w * d + r, d)
    if allow_neg and rng.random() < 0.55:
        val = -val
    return val


def _make_proper_operand(
    rng: random.Random,
    frac: float,
    *,
    den_pool: Sequence[int] | None = None,
    allow_neg: bool = False,
) -> Fraction:
    if den_pool is None:
        if frac < 0.35:
            den_pool = (2, 3, 4, 5, 6)
        elif frac < 0.72:
            den_pool = (4, 5, 6, 8, 9, 10, 12)
        else:
            den_pool = (6, 8, 9, 10, 12, 14, 15, 16, 18, 20)
    d = rng.choice(list(den_pool))
    n = rng.randint(1, d - 1)
    val = Fraction(n, d)
    if allow_neg and rng.random() < 0.55:
        val = -val
    return val


def _make_unlike_pair(rng: random.Random, frac: float) -> tuple[int, int]:
    if frac < 0.35:
        pairs = [(2, 4), (2, 6), (3, 6), (2, 3), (3, 4), (2, 5), (4, 8), (5, 10)]
    elif frac < 0.72:
        pairs = [(3, 5), (4, 6), (3, 8), (4, 10), (6, 8), (5, 6), (6, 9), (4, 12), (5, 8)]
    else:
        pairs = [
            (6, 10), (8, 12), (6, 14), (9, 12), (8, 15), (10, 12),
            (9, 15), (12, 16), (7, 12), (8, 14), (10, 15), (12, 18),
        ]
    d1, d2 = rng.choice(pairs)
    return (d2, d1) if rng.random() < 0.5 else (d1, d2)


def _rand_decimal_str(
    rng: random.Random,
    *,
    whole_min: int,
    whole_max: int,
    places: int,
    allow_neg: bool = False,
) -> str:
    w = rng.randint(whole_min, whole_max)
    if places <= 0:
        s = str(w)
    else:
        scale = 10 ** places
        f_int = rng.randint(1, scale - 1)
        if f_int % 10 == 0:
            f_int += rng.choice([1, 3, 7, 9]) % 10 or 1
            f_int = min(f_int, scale - 1)
        s = f"{w}.{f_int:0{places}d}"
    val = Decimal(s)
    if val == 0:
        val = Decimal(1).scaleb(-places)
        s = _fmt_dec(val)
    if allow_neg and rng.random() < 0.5:
        s = f"-{s}"
    return s


def _int_to_words(n: int) -> str:
    ones = [
        "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
        "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
        "seventeen", "eighteen", "nineteen",
    ]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    if n < 20:
        return ones[n]
    if n < 100:
        q, r = divmod(n, 10)
        return tens[q] if r == 0 else f"{tens[q]}-{ones[r]}"
    q, r = divmod(n, 100)
    return f"{ones[q]} hundred" if r == 0 else f"{ones[q]} hundred {_int_to_words(r)}"


def _decimal_to_words(val_str: str) -> str:
    neg = val_str.startswith("-")
    clean = val_str.lstrip("-")
    whole_s, frac_s = clean.split(".") if "." in clean else (clean, "")
    whole = int(whole_s)
    place_names = {1: "tenth", 2: "hundredth", 3: "thousandth", 4: "ten-thousandth"}
    if not frac_s:
        words = _int_to_words(whole)
    else:
        f_num = int(frac_s)
        pname = place_names[len(frac_s)]
        if f_num != 1:
            pname += "s"
        if whole == 0:
            words = f"{_int_to_words(f_num)} {pname}"
        else:
            words = f"{_int_to_words(whole)} and {_int_to_words(f_num)} {pname}"
    return f"negative {words}" if neg else words


def _fmt_frac_or_mixed_unit(f: Fraction) -> str:
    return _fmt_frac_plain(f, mixed=(abs(f) > 1 and f.denominator > 1))


# ---------------------------------------------------------------------------
# 1. frac_simplify_and_equivalent
# ---------------------------------------------------------------------------


def _gen_frac_simplify_and_equivalent(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    builder, bf = start_trace(settings, cue_intro_stage=2)

    sub_form = "simplify" if (has_neg or rng.random() < 0.72) else "find_equivalent"
    if sub_form == "simplify":
        if frac < 0.35:
            b = rng.choice([2, 3, 4, 5, 6])
            k = rng.choice([2, 3, 4])
        elif frac < 0.72:
            b = rng.choice([4, 5, 6, 7, 8, 9, 10])
            k = rng.choice([3, 4, 5, 6, 7])
        else:
            b = rng.choice([7, 8, 9, 11, 12, 13, 15])
            k = rng.choice([4, 5, 6, 7, 8, 9, 12])
        a = rng.randint(1, b * (2 if frac >= 0.72 else 1) - 1)
        while math.gcd(a, b) != 1:
            a = rng.randint(1, b * (2 if frac >= 0.72 else 1) - 1)
        num, den = a * k, b * k
        if has_neg:
            if rng.random() < 0.3:
                num, den = -num, -den
            else:
                num = -num
        f_ans = Fraction(num, den)
        body_tex = _fmt_raw_frac_tex(num, den)
        body_txt = f"{num}/{den}"
        prompt_tex = rf"\text{{Write the fraction in simplest (lowest-terms) form:}} {body_tex}"
        prompt_txt = f"Write the fraction in simplest (lowest-terms) form: {body_txt}"
        ans_tex = _fmt_frac_tex(f_ans, mixed=False)
        concepts: list[NodeSpec] = [("concept:fraction_equivalence", "fractions", 1.8, 2)]
        ops: list[NodeSpec] = [op_int_gcd([abs(num), abs(den)], k)]
        traps: list[NodeSpec] = []
        if has_neg:
            concepts.append(("concept:signed_quotient_sign", "signed_integers", 1.4, 3))
        builder.add_step(concepts=concepts, operations=ops, traps=traps)
        knobs: dict[str, Any] = {"raw_num": num, "raw_den": den, "gcd": k}
    else:
        if frac < 0.35:
            b = rng.choice([2, 3, 4, 5])
            k = rng.choice([2, 3, 4])
        elif frac < 0.72:
            b = rng.choice([3, 4, 5, 6, 8])
            k = rng.choice([3, 4, 5, 6])
        else:
            b = rng.choice([5, 6, 7, 8, 9, 12])
            k = rng.choice([5, 6, 7, 8, 9])
        a = rng.randint(1, b - 1)
        while math.gcd(a, b) != 1:
            a = rng.randint(1, b - 1)
        target_den = b * k
        ans_num = a * k
        prompt_tex = (
            rf"\text{{Find the missing numerator that makes the fractions equivalent:}} "
            rf"\frac{{{a}}}{{{b}}} = \frac{{?}}{{{target_den}}}"
        )
        prompt_txt = (
            f"Find the missing numerator that makes the fractions equivalent: "
            f"{a}/{b} = ?/{target_den}"
        )
        ans_tex = str(ans_num)
        builder.add_step(
            concepts=[("concept:fraction_equivalence", "fractions", 1.8, 2)],
            operations=[op_integer_arith([target_den, b], kind="div", node_id="op:scale_factor"),
                        op_integer_arith([a, k], kind="mul", node_id="op:scale_num")],
        )
        knobs = {"a": a, "b": b, "target_den": target_den, "k": k}

    return QuestionInstance(
        archetype_id="frac_simplify_and_equivalent",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 2. frac_convert_mixed_and_improper
# ---------------------------------------------------------------------------


def _gen_frac_convert_mixed_and_improper(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    sub_form = rng.choice(["improper_to_mixed", "mixed_to_improper"])
    if frac < 0.35:
        d = rng.choice([2, 3, 4, 5])
        w = rng.randint(1, 3)
    elif frac < 0.72:
        d = rng.choice([3, 4, 5, 6, 7, 8])
        w = rng.randint(2, 6)
    else:
        d = rng.choice([7, 8, 9, 11, 12, 15])
        w = rng.randint(4, 11)
    r = rng.randint(1, d - 1)
    while math.gcd(r, d) != 1:
        r = rng.randint(1, d - 1)
    val = Fraction(w * d + r, d)
    if has_neg:
        val = -val

    if sub_form == "improper_to_mixed":
        p_body_tex = _fmt_frac_tex(val, mixed=False)
        p_body_txt = _fmt_frac_plain(val, mixed=False)
        prompt_tex = rf"\text{{Convert the improper fraction to a mixed number:}} {p_body_tex}"
        prompt_txt = f"Convert the improper fraction to a mixed number: {p_body_txt}"
        ans_tex = _fmt_frac_tex(val, mixed=True)
        ops = [op_integer_arith([abs(val.numerator), d], kind="div")]
    else:
        p_body_tex = _fmt_frac_tex(val, mixed=True)
        p_body_txt = _fmt_frac_plain(val, mixed=True)
        prompt_tex = rf"\text{{Convert the mixed number to an improper fraction:}} {p_body_tex}"
        prompt_txt = f"Convert the mixed number to an improper fraction: {p_body_txt}"
        ans_tex = _fmt_frac_tex(val, mixed=False)
        ops = [
            op_integer_arith([w, d], kind="mul", node_id="op:whole_times_den"),
            op_integer_arith([w * d, r], kind="add_sub", node_id="op:add_rem"),
        ]

    concepts: list[NodeSpec] = [("concept:mixed_improper_conversion", "fractions", 1.9, 2)]
    traps: list[NodeSpec] = [TRAP_MIXED_NUMBER_BORROW_OR_IMPROPER]
    if has_neg:
        concepts.append(("concept:signed_fraction_negation", "signed_integers", 1.5, 3))
    builder.add_step(concepts=concepts, operations=ops, traps=traps)

    return QuestionInstance(
        archetype_id="frac_convert_mixed_and_improper",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"whole": w, "rem": r, "den": d, "negative": has_neg},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 3-6. Fraction add / subtract (like & unlike denominators)
# ---------------------------------------------------------------------------


def _gen_frac_add_sub(
    archetype_id: str,
    *,
    is_add: bool,
    unlike: bool,
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_mixed = "mod_mixed_numbers" in modifiers
    has_three = "mod_three_operands" in modifiers
    n_ops = 3 if has_three else 2
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if unlike:
        d1, d2 = _make_unlike_pair(rng, frac)
        dens = [d1, d2]
        if has_three:
            extra_pool = [d for d in (2, 3, 4, 5, 6, 8, 9, 10, 12) if d != d1 or d != d2]
            dens.append(rng.choice(extra_pool))
    else:
        if frac < 0.35:
            d = rng.choice([3, 4, 5, 6, 7, 8])
        elif frac < 0.72:
            d = rng.choice([8, 9, 10, 11, 12, 14, 15])
        else:
            d = rng.choice([12, 15, 16, 18, 20, 21, 24, 25])
        dens = [d] * n_ops

    operands: list[Fraction] = []
    for idx, d in enumerate(dens):
        if has_mixed and (idx == 0 or rng.random() < 0.7):
            w = rng.randint(1, 2 + int(frac * 5))
            n = rng.randint(1, d - 1)
            val = Fraction(w * d + n, d)
        else:
            n = rng.randint(1, d - 1)
            val = Fraction(n, d)
        if has_neg and (idx == 0 or rng.random() < 0.65):
            val = -val
        operands.append(val)

    # Ensure subtraction without signed modifier stays non-negative and nonzero.
    if not is_add and not has_neg:
        rest = sum(operands[1:], Fraction(0))
        while operands[0] <= rest:
            bump = Fraction(rng.randint(1, 4) * dens[0] + rng.randint(1, dens[0] - 1), dens[0])
            operands[0] += bump
            if not has_mixed and operands[0].numerator >= dens[0]:
                # Keep operands ordered simply for non-mixed subtraction.
                operands[0], operands[1] = max(operands[0], operands[1]), min(operands[0], operands[1])
                break
        if operands[0] - sum(operands[1:], Fraction(0)) <= 0:
            operands[0] = sum(operands[1:], Fraction(0)) + Fraction(1, dens[0])

    # Build exact operator sequence
    ops_chars = [("+" if is_add else "-")] * (n_ops - 1)
    if has_three and not is_add and rng.random() < 0.5:
        ops_chars = ["-", "+"]
    result = operands[0]
    for ch, val in zip(ops_chars, operands[1:]):
        result = result + val if ch == "+" else result - val

    # Ensure reduced numerator/denominator isn't trivial zero too often
    if result == 0:
        operands[0] += Fraction(1, dens[0])
        result = operands[0]
        for ch, val in zip(ops_chars, operands[1:]):
            result = result + val if ch == "+" else result - val

    tex_parts = [_fmt_operand_tex(operands[0], mixed=has_mixed, wrap_neg=False)]
    txt_parts = [_fmt_operand_plain(operands[0], mixed=has_mixed, wrap_neg=False)]
    for ch, val in zip(ops_chars, operands[1:]):
        tex_parts.append(f" {ch} {_fmt_operand_tex(val, mixed=has_mixed, wrap_neg=True)}")
        txt_parts.append(f" {ch} {_fmt_operand_plain(val, mixed=has_mixed, wrap_neg=True)}")

    body_tex = "".join(tex_parts)
    body_txt = "".join(txt_parts)

    if has_mixed and abs(result) > 1 and result.denominator > 1:
        prompt_tex = rf"\text{{Evaluate and write your answer as a reduced fraction or mixed number:}} {body_tex}"
        prompt_txt = f"Evaluate and write your answer as a reduced fraction or mixed number: {body_txt}"
        ans_tex = _fmt_frac_tex(result, mixed=True)
    else:
        prompt_tex = rf"\text{{Evaluate and write your answer in simplest form:}} {body_tex}"
        prompt_txt = f"Evaluate and write your answer in simplest form: {body_txt}"
        ans_tex = _fmt_frac_tex(result, mixed=False)

    if has_mixed:
        builder.add_step(
            concepts=[("concept:mixed_improper_conversion", "fractions", 1.7, 2)],
            operations=[op_integer_arith([max(1, abs(o.numerator) // o.denominator), o.denominator], kind="mul", node_id="op:mixed_prep") for o in operands[:1]],
            traps=[TRAP_MIXED_NUMBER_BORROW_OR_IMPROPER],
        )

    lcm_d = math.lcm(*[o.denominator for o in operands])
    concepts_core: list[NodeSpec] = [
        (
            "concept:fraction_unlike_lcd" if unlike else "concept:fraction_like_combine",
            "fractions",
            2.2 if unlike else 1.6,
            2,
        )
    ]
    ops_core: list[NodeSpec] = []
    if unlike:
        ops_core.append(op_int_lcm([o.denominator for o in operands], lcm_d))
    ops_core.append(
        op_fraction_arith(
            [o.denominator for o in operands],
            [o.numerator for o in operands],
            kind="add_sub",
        )
    )
    if has_neg:
        concepts_core.append(("concept:signed_rational_add_sub", "signed_integers", 1.6, 3))
    traps_core: list[NodeSpec] = [TRAP_ADD_DENOMINATORS_DIRECTLY] if unlike else []
    builder.add_step(concepts=concepts_core, operations=ops_core, traps=traps_core)

    return QuestionInstance(
        archetype_id=archetype_id,
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "operands": [f"{o.numerator}/{o.denominator}" for o in operands],
            "ops": ops_chars,
            "lcm": lcm_d,
        },
        sub_form=f"{'unlike' if unlike else 'like'}_{'add' if is_add else 'sub'}",
    )


# ---------------------------------------------------------------------------
# 7. frac_multiply
# ---------------------------------------------------------------------------


def _gen_frac_multiply(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_mixed = "mod_mixed_numbers" in modifiers
    has_three = "mod_three_operands" in modifiers
    n_ops = 3 if has_three else 2
    builder, _ = start_trace(settings, cue_intro_stage=2)

    operands: list[Fraction] = []
    for idx in range(n_ops):
        if has_mixed and (idx == 0 or rng.random() < 0.65):
            val = _make_mixed_operand(rng, frac, allow_neg=has_neg)
        elif not has_mixed and rng.random() < 0.16 and idx == 0:
            val = Fraction(rng.randint(2, 4 + int(frac * 6)), 1)
            if has_neg and rng.random() < 0.5:
                val = -val
        else:
            val = _make_proper_operand(rng, frac, allow_neg=has_neg)
        operands.append(val)

    result = Fraction(1)
    for o in operands:
        result *= o

    tex_parts = [_fmt_operand_tex(operands[0], mixed=has_mixed, wrap_neg=False)]
    txt_parts = [_fmt_operand_plain(operands[0], mixed=has_mixed, wrap_neg=False)]
    for o in operands[1:]:
        tex_parts.append(rf" \cdot {_fmt_operand_tex(o, mixed=has_mixed, wrap_neg=True)}")
        txt_parts.append(f" * {_fmt_operand_plain(o, mixed=has_mixed, wrap_neg=True)}")

    body_tex = "".join(tex_parts)
    body_txt = "".join(txt_parts)
    if has_mixed and abs(result) > 1 and result.denominator > 1:
        prompt_tex = rf"\text{{Multiply and write your answer as a reduced fraction or mixed number:}} {body_tex}"
        prompt_txt = f"Multiply and write your answer as a reduced fraction or mixed number: {body_txt}"
        ans_tex = _fmt_frac_tex(result, mixed=True)
    else:
        prompt_tex = rf"\text{{Multiply and simplify:}} {body_tex}"
        prompt_txt = f"Multiply and simplify: {body_txt}"
        ans_tex = _fmt_frac_tex(result, mixed=False)

    if has_mixed:
        builder.add_step(
            concepts=[("concept:mixed_improper_conversion", "fractions", 1.7, 2)],
            operations=[op_integer_arith([abs(operands[0].numerator), operands[0].denominator], kind="mul", node_id="op:mixed_prep")],
            traps=[TRAP_MIXED_NUMBER_BORROW_OR_IMPROPER],
        )

    concepts: list[NodeSpec] = [("concept:fraction_multiplication", "fractions", 1.8, 2)]
    ops: list[NodeSpec] = [
        op_fraction_arith(
            [o.denominator for o in operands],
            [o.numerator for o in operands],
            kind="mul",
        )
    ]
    if has_neg:
        concepts.append(("concept:signed_product_sign", "signed_integers", 1.4, 3))
    builder.add_step(concepts=concepts, operations=ops)

    return QuestionInstance(
        archetype_id="frac_multiply",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"operands": [f"{o.numerator}/{o.denominator}" for o in operands]},
        sub_form="three_factor" if has_three else "binary",
    )


# ---------------------------------------------------------------------------
# 8. frac_divide
# ---------------------------------------------------------------------------


def _gen_frac_divide(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if has_mixed:
        a = _make_mixed_operand(rng, frac, allow_neg=has_neg)
        b = _make_mixed_operand(rng, frac, allow_neg=has_neg) if rng.random() < 0.65 else _make_proper_operand(rng, frac, allow_neg=has_neg)
    else:
        sub_choice = rng.random()
        if sub_choice < 0.22:
            a = Fraction(rng.randint(2, 4 + int(frac * 8)), 1)
            b = _make_proper_operand(rng, frac, allow_neg=has_neg)
        elif sub_choice < 0.40:
            a = _make_proper_operand(rng, frac, allow_neg=has_neg)
            b = Fraction(rng.randint(2, 4 + int(frac * 7)), 1)
        else:
            a = _make_proper_operand(rng, frac, allow_neg=has_neg)
            b = _make_proper_operand(rng, frac, allow_neg=has_neg)
        if has_neg and a > 0 and b > 0:
            a = -a

    result = a / b
    body_tex = rf"{_fmt_operand_tex(a, mixed=has_mixed)} \div {_fmt_operand_tex(b, mixed=has_mixed, wrap_neg=True)}"
    body_txt = f"{_fmt_operand_plain(a, mixed=has_mixed)} / {_fmt_operand_plain(b, mixed=has_mixed, wrap_neg=True)}"

    if has_mixed and abs(result) > 1 and result.denominator > 1:
        prompt_tex = rf"\text{{Divide and write your answer as a reduced fraction or mixed number:}} {body_tex}"
        prompt_txt = f"Divide and write your answer as a reduced fraction or mixed number: {body_txt}"
        ans_tex = _fmt_frac_tex(result, mixed=True)
    else:
        prompt_tex = rf"\text{{Divide and simplify:}} {body_tex}"
        prompt_txt = f"Divide and simplify: {body_txt}"
        ans_tex = _fmt_frac_tex(result, mixed=False)

    if has_mixed:
        builder.add_step(
            concepts=[("concept:mixed_improper_conversion", "fractions", 1.7, 2)],
            operations=[op_integer_arith([abs(a.numerator), a.denominator], kind="mul", node_id="op:mixed_prep")],
            traps=[TRAP_MIXED_NUMBER_BORROW_OR_IMPROPER],
        )

    concepts: list[NodeSpec] = [("concept:fraction_division_reciprocal", "fractions", 2.1, 2)]
    ops: list[NodeSpec] = [
        op_fraction_arith([a.denominator, b.numerator], [a.numerator, b.denominator], kind="div")
    ]
    if has_neg:
        concepts.append(("concept:signed_quotient_sign", "signed_integers", 1.4, 3))
    builder.add_step(concepts=concepts, operations=ops, traps=[TRAP_RECIPROCAL_WRONG_OPERAND])

    return QuestionInstance(
        archetype_id="frac_divide",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": f"{a.numerator}/{a.denominator}", "b": f"{b.numerator}/{b.denominator}"},
        sub_form="mixed_div" if has_mixed else "fraction_div",
    )


# ---------------------------------------------------------------------------
# 9. frac_part_of_whole_comparison
# ---------------------------------------------------------------------------

_PART_WHOLE_TEMPLATES = (
    ("ribbon", "cut from a", "piece of ribbon", "foot"),
    ("flour", "scooped from a", "bag of flour", "cup"),
    ("juice", "poured from a", "pitcher of juice", "liter"),
    ("trail", "hiked on a", "trail", "mile"),
    ("water", "used from a", "tank of water", "gallon"),
)


def _gen_frac_part_of_whole_comparison(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    sub_form = rng.choice(["part_of_whole", "how_many_groups"])
    ctx_id, verb, noun, unit = rng.choice(_PART_WHOLE_TEMPLATES)

    if sub_form == "part_of_whole":
        if has_mixed:
            whole = _make_mixed_operand(rng, frac, allow_neg=False)
            part = _make_proper_operand(rng, frac, allow_neg=False) if rng.random() < 0.6 else _make_mixed_operand(rng, frac * 0.5, allow_neg=False)
            if part >= whole:
                whole += Fraction(rng.randint(2, 4), 1)
        elif frac < 0.35:
            whole = Fraction(rng.choice([4, 5, 6, 8, 9, 10]), 1)
            part = Fraction(rng.randint(1, int(whole) - 1), 1)
        elif frac < 0.72:
            if rng.random() < 0.5:
                whole = Fraction(rng.choice([12, 15, 16, 18, 20, 24, 30]), 1)
                part = Fraction(rng.randint(3, int(whole) - 2), 1)
            else:
                whole = Fraction(rng.randint(3, 9), rng.choice([2, 3, 4]))
                part = Fraction(rng.randint(1, 5), rng.choice([2, 3, 4]))
                if part >= whole:
                    whole += Fraction(2, 1)
        else:
            d1, d2 = rng.sample([6, 8, 9, 10, 12, 15, 16], 2)
            whole = Fraction(rng.randint(d1 + 1, 2 * d1 + 5), d1)
            part = Fraction(rng.randint(2, d2 - 1), d2)
            if part >= whole:
                whole += Fraction(1, 1)
        ans = part / whole
        a_f, b_f = part, whole
        p_tex_val = _fmt_frac_tex(part, mixed=has_mixed)
        w_tex_val = _fmt_frac_tex(whole, mixed=has_mixed)
        p_txt_val = _fmt_frac_plain(part, mixed=has_mixed)
        w_txt_val = _fmt_frac_plain(whole, mixed=has_mixed)
        prompt_tex = rf"\text{{What fraction of }} {w_tex_val}\text{{ {unit}s is }} {p_tex_val}\text{{ {unit}s? Write in simplest form.}}"
        prompt_txt = f"What fraction of {w_txt_val} {unit}s is {p_txt_val} {unit}s? Write in simplest form."
    else:
        if has_mixed:
            total = _make_mixed_operand(rng, frac, allow_neg=False)
            size = _make_proper_operand(rng, frac, den_pool=(2, 3, 4, 5, 6, 8))
        elif frac < 0.35:
            total = Fraction(rng.randint(2, 5), 1)
            size = _make_proper_operand(rng, frac, den_pool=(2, 3, 4, 5))
        elif frac < 0.72:
            total = _make_proper_operand(rng, frac, den_pool=(2, 3, 4, 5, 6))
            size = _make_proper_operand(rng, frac, den_pool=(4, 5, 6, 8, 9, 10))
            if total <= size:
                total = Fraction(rng.randint(3, 8), total.denominator)
        else:
            d1, d2 = rng.sample([6, 8, 9, 10, 12, 15, 16], 2)
            total = Fraction(rng.randint(d1 + 1, 2 * d1 + 7), d1)
            size = Fraction(rng.randint(2, d2 - 1), d2)
        ans = total / size
        a_f, b_f = total, size
        t_tex = _fmt_frac_tex(total, mixed=has_mixed)
        s_tex = _fmt_frac_tex(size, mixed=has_mixed)
        t_txt = _fmt_frac_plain(total, mixed=has_mixed)
        s_txt = _fmt_frac_plain(size, mixed=has_mixed)
        prompt_tex = (
            rf"\text{{A }} {t_tex}\text{{-}}{unit}\text{{ {noun} is divided into equal servings of }} "
            rf"{s_tex}\text{{ {unit}. How many servings are there?}}"
        )
        prompt_txt = (
            f"A {t_txt}-{unit} {noun} is divided into equal servings of "
            f"{s_txt} {unit}. How many servings are there?"
        )

    ans_tex = _fmt_frac_tex(ans, mixed=(ans > 1 and ans.denominator > 1 and sub_form == "how_many_groups"))
    builder.add_step(
        concepts=[
            ("concept:part_of_whole_ratio", "fractions", 2.0, 2),
            ("concept:word_problem_setup", "word_problem", 1.5, 2),
        ],
        operations=[
            op_fraction_arith(
                [a_f.denominator, b_f.numerator, b_f.denominator],
                [a_f.numerator * b_f.denominator, a_f.denominator * b_f.numerator],
                kind="div",
            )
        ],
        traps=[TRAP_RECIPROCAL_WRONG_OPERAND],
    )

    return QuestionInstance(
        archetype_id="frac_part_of_whole_comparison",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "op": "div",
            "a": f"{a_f.numerator}/{a_f.denominator}",
            "b": f"{b_f.numerator}/{b_f.denominator}",
            "prompt_tokens": [_fmt_frac_plain(a_f, mixed=has_mixed), _fmt_frac_plain(b_f, mixed=has_mixed)],
        },
        sub_form=sub_form,
        context_id=ctx_id,
    )


# ---------------------------------------------------------------------------
# 10. frac_simplify_complex_numeric
# ---------------------------------------------------------------------------


def _gen_frac_simplify_complex_numeric(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if frac >= 0.65:
        sub_form = "sum_over_sum"
        d1, d2 = _make_unlike_pair(rng, frac)
        n1 = Fraction(rng.randint(1, d1 - 1), d1)
        n2 = Fraction(rng.randint(1, d1 - 1), d2)
        m1 = Fraction(rng.randint(1, d2 - 1), d2)
        m2 = Fraction(rng.randint(1, d1 - 1), d1)
        if has_neg:
            n1 = -n1
            if rng.random() < 0.5:
                m2 = -m2
        op_top = rng.choice(["+", "-"])
        op_bot = rng.choice(["+", "-"])
        top_val = n1 + n2 if op_top == "+" else n1 - n2
        bot_val = m1 + m2 if op_bot == "+" else m1 - m2
        while top_val == 0 or bot_val == 0:
            n1 += Fraction(1, d1)
            m1 += Fraction(1, d2)
            top_val = n1 + n2 if op_top == "+" else n1 - n2
            bot_val = m1 + m2 if op_bot == "+" else m1 - m2
        ans = top_val / bot_val
        top_tex = rf"{_fmt_frac_tex(n1)} {op_top} {_fmt_operand_tex(n2, wrap_neg=True)}"
        bot_tex = rf"{_fmt_frac_tex(m1)} {op_bot} {_fmt_operand_tex(m2, wrap_neg=True)}"
        body_tex = rf"\frac{{{top_tex}}}{{{bot_tex}}}"
        body_txt = f"({_fmt_frac_plain(n1)} {op_top} {_fmt_frac_plain(n2)}) / ({_fmt_frac_plain(m1)} {op_bot} {_fmt_frac_plain(m2)})"
        builder.add_step(
            concepts=[("concept:fraction_unlike_lcd", "fractions", 2.0, 2), ("concept:order_of_operations", "order_of_operations", 1.5, 3)],
            operations=[op_fraction_arith([d1, d2], [n1.numerator, n2.numerator], kind="add_sub", node_id="op:top_combine"),
                        op_fraction_arith([d2, d1], [m1.numerator, m2.numerator], kind="add_sub", node_id="op:bot_combine")],
        )
        builder.add_step(
            concepts=[("concept:complex_fraction_simplify", "complex_fractions", 2.5, 3)],
            operations=[op_fraction_arith([top_val.denominator, bot_val.numerator], [top_val.numerator, bot_val.denominator], kind="div")],
            traps=[TRAP_RECIPROCAL_WRONG_OPERAND],
        )
    else:
        sub_form = "single_over_single"
        a = _make_mixed_operand(rng, frac, allow_neg=has_neg) if has_mixed else _make_proper_operand(rng, frac, allow_neg=has_neg)
        b = _make_mixed_operand(rng, frac, allow_neg=has_neg) if (has_mixed and rng.random() < 0.6) else _make_proper_operand(rng, frac, allow_neg=has_neg)
        if has_neg and a > 0 and b > 0:
            b = -b
        ans = a / b
        body_tex = rf"\frac{{{_fmt_frac_tex(a, mixed=has_mixed)}}}{{{_fmt_frac_tex(b, mixed=has_mixed)}}}"
        body_txt = f"({_fmt_frac_plain(a, mixed=has_mixed)}) / ({_fmt_frac_plain(b, mixed=has_mixed)})"
        concepts = [("concept:complex_fraction_simplify", "complex_fractions", 2.3, 3)]
        if has_neg:
            concepts.append(("concept:signed_quotient_sign", "signed_integers", 1.4, 3))
        if has_mixed:
            concepts.append(("concept:mixed_improper_conversion", "fractions", 1.6, 2))
        builder.add_step(
            concepts=concepts,
            operations=[op_fraction_arith([a.denominator, b.numerator], [a.numerator, b.denominator], kind="div")],
            traps=[TRAP_RECIPROCAL_WRONG_OPERAND],
        )

    prompt_tex = rf"\text{{Simplify the complex fraction:}} {body_tex}"
    prompt_txt = f"Simplify the complex fraction: {body_txt}"
    ans_tex = _fmt_frac_tex(ans, mixed=False)

    return QuestionInstance(
        archetype_id="frac_simplify_complex_numeric",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub_form": sub_form},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 11-13. Fraction geometry (rectangle, triangle, prism) with SVGs
# ---------------------------------------------------------------------------


def _gen_frac_geometry_rectangle_area(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    unit = rng.choice(["cm", "in", "ft", "m"])
    sub_form = rng.choice(["rect_area", "rect_side", "rect_perim"])

    l_val = _make_mixed_operand(rng, frac, allow_neg=False) if has_mixed else _make_proper_operand(rng, frac)
    w_val = _make_mixed_operand(rng, frac, allow_neg=False) if (has_mixed and rng.random() < 0.7) else _make_proper_operand(rng, frac)
    l_txt, w_txt = _fmt_frac_plain(l_val, mixed=has_mixed), _fmt_frac_plain(w_val, mixed=has_mixed)
    l_tex, w_tex = _fmt_frac_tex(l_val, mixed=has_mixed), _fmt_frac_tex(w_val, mixed=has_mixed)

    if sub_form == "rect_area":
        ans = l_val * w_val
        svg = rectangle_measure_svg(f"{l_txt} {unit}", f"{w_txt} {unit}")
        prompt_tex = rf"\text{{Find the area (in square {unit}) of the rectangle with length }} {l_tex}\text{{ {unit} and width }} {w_tex}\text{{ {unit}.}}"
        prompt_txt = f"Find the area (in square {unit}) of the rectangle with length {l_txt} {unit} and width {w_txt} {unit}."
        op_kind = "mul"
        knobs: dict[str, Any] = {
            "op": "rect_area",
            "length": f"{l_val.numerator}/{l_val.denominator}",
            "width": f"{w_val.numerator}/{w_val.denominator}",
            "has_diagram": True,
            "prompt_tokens": [l_txt, w_txt],
        }
    elif sub_form == "rect_side":
        area = l_val * w_val
        ans = l_val
        area_tex = _fmt_frac_tex(area, mixed=has_mixed)
        area_txt = _fmt_frac_plain(area, mixed=has_mixed)
        svg = rectangle_measure_svg("? " + unit, f"{w_txt} {unit}")
        prompt_tex = rf"\text{{A rectangle has area }} {area_tex}\text{{ square {unit} and width }} {w_tex}\text{{ {unit}. Find its length (in {unit}).}}"
        prompt_txt = f"A rectangle has area {area_txt} square {unit} and width {w_txt} {unit}. Find its length (in {unit})."
        op_kind = "div"
        knobs = {
            "op": "rect_side",
            "area": f"{area.numerator}/{area.denominator}",
            "known_side": f"{w_val.numerator}/{w_val.denominator}",
            "has_diagram": True,
            "prompt_tokens": [area_txt, w_txt],
        }
    else:
        ans = 2 * (l_val + w_val)
        svg = rectangle_measure_svg(f"{l_txt} {unit}", f"{w_txt} {unit}")
        prompt_tex = rf"\text{{Find the perimeter (in {unit}) of the rectangle with length }} {l_tex}\text{{ {unit} and width }} {w_tex}\text{{ {unit}.}}"
        prompt_txt = f"Find the perimeter (in {unit}) of the rectangle with length {l_txt} {unit} and width {w_txt} {unit}."
        op_kind = "add_sub"
        knobs = {
            "op": "rect_perim",
            "length": f"{l_val.numerator}/{l_val.denominator}",
            "width": f"{w_val.numerator}/{w_val.denominator}",
            "has_diagram": True,
            "prompt_tokens": [l_txt, w_txt],
        }

    ans_tex = _fmt_frac_tex(ans, mixed=(ans > 1 and ans.denominator > 1))
    builder.add_step(
        concepts=[("concept:rectangle_area_perimeter", "geometry_area_volume", 1.9, 2)],
        operations=[op_fraction_arith([l_val.denominator, w_val.denominator], [l_val.numerator, w_val.numerator], kind=op_kind)],
        traps=[TRAP_RECIPROCAL_WRONG_OPERAND] if op_kind == "div" else [],
    )
    return QuestionInstance(
        archetype_id="frac_geometry_rectangle_area",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "rectangle", "labels": [l_txt, w_txt]}},
    )


def _gen_frac_geometry_triangle_area(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    unit = rng.choice(["cm", "in", "ft", "m"])
    sub_form = "tri_area" if rng.random() < 0.72 else "tri_dim"

    b_val = _make_mixed_operand(rng, frac, allow_neg=False) if has_mixed else _make_proper_operand(rng, frac)
    h_val = _make_mixed_operand(rng, frac, allow_neg=False) if (has_mixed and rng.random() < 0.7) else _make_proper_operand(rng, frac)
    b_txt, h_txt = _fmt_frac_plain(b_val, mixed=has_mixed), _fmt_frac_plain(h_val, mixed=has_mixed)
    b_tex, h_tex = _fmt_frac_tex(b_val, mixed=has_mixed), _fmt_frac_tex(h_val, mixed=has_mixed)

    area = Fraction(1, 2) * b_val * h_val
    if sub_form == "tri_area":
        ans = area
        svg = triangle_measure_svg(f"{b_txt} {unit}", f"{h_txt} {unit}")
        prompt_tex = rf"\text{{Find the area (in square {unit}) of the right triangle with base }} {b_tex}\text{{ {unit} and height }} {h_tex}\text{{ {unit}.}}"
        prompt_txt = f"Find the area (in square {unit}) of the right triangle with base {b_txt} {unit} and height {h_txt} {unit}."
        knobs: dict[str, Any] = {
            "op": "tri_area",
            "base": f"{b_val.numerator}/{b_val.denominator}",
            "height": f"{h_val.numerator}/{h_val.denominator}",
            "has_diagram": True,
            "prompt_tokens": [b_txt, h_txt],
        }
    else:
        ans = h_val
        area_tex = _fmt_frac_tex(area, mixed=has_mixed)
        area_txt = _fmt_frac_plain(area, mixed=has_mixed)
        svg = triangle_measure_svg(f"{b_txt} {unit}", "? " + unit)
        prompt_tex = rf"\text{{A right triangle has area }} {area_tex}\text{{ square {unit} and base }} {b_tex}\text{{ {unit}. Find its height (in {unit}).}}"
        prompt_txt = f"A right triangle has area {area_txt} square {unit} and base {b_txt} {unit}. Find its height (in {unit})."
        knobs = {
            "op": "tri_dim",
            "area": f"{area.numerator}/{area.denominator}",
            "known_dim": f"{b_val.numerator}/{b_val.denominator}",
            "has_diagram": True,
            "prompt_tokens": [area_txt, b_txt],
        }

    ans_tex = _fmt_frac_tex(ans, mixed=(ans > 1 and ans.denominator > 1))
    builder.add_step(
        concepts=[("concept:triangle_area_formula", "geometry_area_volume", 2.1, 2)],
        operations=[op_fraction_arith([2, b_val.denominator, h_val.denominator], [b_val.numerator, h_val.numerator], kind="mul" if sub_form == "tri_area" else "div")],
    )
    return QuestionInstance(
        archetype_id="frac_geometry_triangle_area",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "triangle", "labels": [b_txt, h_txt]}},
    )


def _gen_frac_geometry_prism_volume(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    unit = rng.choice(["cm", "in", "ft", "m"])
    sub_form = rng.choice(["prism_vol", "prism_edge", "prism_cubes"])

    if sub_form == "prism_cubes":
        u_den = rng.choice([2, 3, 4]) if frac < 0.7 else rng.choice([3, 4, 5])
        u_edge = Fraction(1, u_den)
        nl = rng.randint(2, 4 + int(frac * 3))
        nw = rng.randint(2, 3 + int(frac * 3))
        nh = rng.randint(2, 3 + int(frac * 3))
        l_val, w_val, h_val = nl * u_edge, nw * u_edge, nh * u_edge
        ans = Fraction(nl * nw * nh, 1)
        l_txt = _fmt_frac_plain(l_val, mixed=has_mixed)
        w_txt = _fmt_frac_plain(w_val, mixed=has_mixed)
        h_txt = _fmt_frac_plain(h_val, mixed=has_mixed)
        l_tex = _fmt_frac_tex(l_val, mixed=has_mixed)
        w_tex = _fmt_frac_tex(w_val, mixed=has_mixed)
        h_tex = _fmt_frac_tex(h_val, mixed=has_mixed)
        u_tex, u_txt = _fmt_frac_tex(u_edge), _fmt_frac_plain(u_edge)
        svg = prism_svg(f"{l_txt} {unit}", f"{w_txt} {unit}", f"{h_txt} {unit}")
        prompt_tex = (
            rf"\text{{How many cubes of edge length }} {u_tex}\text{{ {unit} fill a right rectangular prism of dimensions }} "
            rf"{l_tex}\text{{ {unit}}} \times {w_tex}\text{{ {unit}}} \times {h_tex}\text{{ {unit}?}}"
        )
        prompt_txt = (
            f"How many cubes of edge length {u_txt} {unit} fill a right rectangular prism of dimensions "
            f"{l_txt} {unit} x {w_txt} {unit} x {h_txt} {unit}?"
        )
        knobs: dict[str, Any] = {
            "op": "prism_cubes",
            "length": f"{l_val.numerator}/{l_val.denominator}",
            "width": f"{w_val.numerator}/{w_val.denominator}",
            "height": f"{h_val.numerator}/{h_val.denominator}",
            "cube_edge": f"{u_edge.numerator}/{u_edge.denominator}",
            "has_diagram": True,
            "prompt_tokens": [l_txt, w_txt, h_txt, u_txt],
        }
        ops = [op_fraction_arith([u_den, l_val.denominator, w_val.denominator], [nl, nw, nh], kind="div")]
    else:
        l_val = _make_mixed_operand(rng, frac, allow_neg=False) if has_mixed else _make_proper_operand(rng, frac, den_pool=(2, 3, 4, 5, 6))
        w_val = _make_mixed_operand(rng, frac, allow_neg=False) if (has_mixed and rng.random() < 0.6) else _make_proper_operand(rng, frac, den_pool=(2, 3, 4, 5))
        h_val = _make_proper_operand(rng, frac, den_pool=(2, 3, 4, 5, 6))
        vol = l_val * w_val * h_val
        l_txt = _fmt_frac_plain(l_val, mixed=has_mixed)
        w_txt = _fmt_frac_plain(w_val, mixed=has_mixed)
        h_txt = _fmt_frac_plain(h_val, mixed=has_mixed)
        l_tex = _fmt_frac_tex(l_val, mixed=has_mixed)
        w_tex = _fmt_frac_tex(w_val, mixed=has_mixed)
        h_tex = _fmt_frac_tex(h_val, mixed=has_mixed)
        if sub_form == "prism_vol":
            ans = vol
            svg = prism_svg(f"{l_txt} {unit}", f"{w_txt} {unit}", f"{h_txt} {unit}")
            prompt_tex = rf"\text{{Find the volume (in cubic {unit}) of a right rectangular prism with length }} {l_tex}\text{{ {unit}, width }} {w_tex}\text{{ {unit}, and height }} {h_tex}\text{{ {unit}.}}"
            prompt_txt = f"Find the volume (in cubic {unit}) of a right rectangular prism with length {l_txt} {unit}, width {w_txt} {unit}, and height {h_txt} {unit}."
            knobs = {
                "op": "prism_vol",
                "length": f"{l_val.numerator}/{l_val.denominator}",
                "width": f"{w_val.numerator}/{w_val.denominator}",
                "height": f"{h_val.numerator}/{h_val.denominator}",
                "has_diagram": True,
                "prompt_tokens": [l_txt, w_txt, h_txt],
            }
            ops = [op_fraction_arith([l_val.denominator, w_val.denominator, h_val.denominator], [l_val.numerator, w_val.numerator, h_val.numerator], kind="mul")]
        else:
            ans = l_val
            v_tex, v_txt = _fmt_frac_tex(vol, mixed=has_mixed), _fmt_frac_plain(vol, mixed=has_mixed)
            svg = prism_svg("? " + unit, f"{w_txt} {unit}", f"{h_txt} {unit}")
            prompt_tex = rf"\text{{A right rectangular prism has volume }} {v_tex}\text{{ cubic {unit}, width }} {w_tex}\text{{ {unit}, and height }} {h_tex}\text{{ {unit}. Find its length (in {unit}).}}"
            prompt_txt = f"A right rectangular prism has volume {v_txt} cubic {unit}, width {w_txt} {unit}, and height {h_txt} {unit}. Find its length (in {unit})."
            knobs = {
                "op": "prism_edge",
                "volume": f"{vol.numerator}/{vol.denominator}",
                "width": f"{w_val.numerator}/{w_val.denominator}",
                "height": f"{h_val.numerator}/{h_val.denominator}",
                "has_diagram": True,
                "prompt_tokens": [v_txt, w_txt, h_txt],
            }
            ops = [op_fraction_arith([vol.denominator, w_val.denominator, h_val.denominator], [vol.numerator, w_val.numerator, h_val.numerator], kind="div")]

    ans_tex = _fmt_frac_tex(ans, mixed=(ans > 1 and ans.denominator > 1))
    builder.add_step(
        concepts=[("concept:prism_volume_formula", "geometry_area_volume", 2.2, 2)],
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="frac_geometry_prism_volume",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "prism", "labels": [l_txt, w_txt, h_txt]}},
    )


# ---------------------------------------------------------------------------
# 14. dec_place_value_and_rounding
# ---------------------------------------------------------------------------


def _gen_dec_place_value_and_rounding(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    sub_form = rng.choice(["round_decimal", "order_decimals", "word_to_decimal", "name_place_digit"])
    if sub_form == "round_decimal":
        if frac < 0.35:
            places, target_name, quant = 2, "tenth", "0.1"
            val_s = _rand_decimal_str(rng, whole_min=1, whole_max=19, places=places, allow_neg=has_neg)
            carry = False
        elif frac < 0.72:
            places, target_name, quant = rng.choice([(3, "hundredth", "0.01"), (3, "tenth", "0.1")])
            val_s = _rand_decimal_str(rng, whole_min=1, whole_max=99, places=places, allow_neg=has_neg)
            carry = "9" in val_s
        else:
            places, target_name, quant = rng.choice([(4, "thousandth", "0.001"), (4, "hundredth", "0.01")])
            # Occasionally force a 9-carry cascade
            if rng.random() < 0.45:
                w = rng.randint(2, 48)
                val_s = (f"-{w}.99{rng.randint(5, 9)}{rng.randint(1, 9)}" if has_neg else f"{w}.99{rng.randint(5, 9)}{rng.randint(1, 9)}")
                target_name, quant = "hundredth", "0.01"
                carry = True
            else:
                val_s = _rand_decimal_str(rng, whole_min=10, whole_max=199, places=places, allow_neg=has_neg)
                carry = "9" in val_s
        ans_val = Decimal(val_s).quantize(Decimal(quant), rounding=ROUND_HALF_UP)
        ans_tex = _fmt_dec(ans_val)
        prompt_tex = rf"\text{{Round }} {val_s}\text{{ to the nearest {target_name}.}}"
        prompt_txt = f"Round {val_s} to the nearest {target_name}."
        tot_d, fp = _dec_stats(val_s)
        builder.add_step(
            concepts=[("concept:decimal_rounding_place_value", "decimals", 1.8, 2)],
            operations=[op_decimal_place_round(tot_d, fp, carry_cascade=carry)],
            traps=[TRAP_ROUNDING_NINE_CARRY] if carry else [],
        )
        knobs: dict[str, Any] = {"value": val_s, "quant": quant}
    elif sub_form == "order_decimals":
        places = 2 if frac < 0.35 else (3 if frac < 0.72 else 4)
        a_w = rng.randint(0, 15 + int(frac * 40))
        a_f = rng.randint(1, 10 ** places - 2)
        b_f = a_f + rng.choice([-9, -1, 1, 9, 10, -10])
        b_f = max(1, min(10 ** places - 1, b_f))
        a_s = f"{a_w}.{a_f:0{places}d}"
        b_s = f"{a_w}.{b_f:0{places}d}".rstrip("0") if rng.random() < 0.4 else f"{a_w}.{b_f:0{places}d}"
        if b_s.endswith("."):
            b_s += "1"
        if has_neg:
            a_s, b_s = f"-{a_s}", f"-{b_s}"
        a_d, b_d = Decimal(a_s), Decimal(b_s)
        ans_tex = "<" if a_d < b_d else (">" if a_d > b_d else "=")
        prompt_tex = rf"\text{{Compare using }} <, >, \text{{ or }} =\text{{: }} {a_s}\; \square \; {b_s}"
        prompt_txt = f"Compare using <, >, or =: {a_s} ? {b_s}"
        tot_d, fp = _dec_stats(a_s)
        builder.add_step(
            concepts=[("concept:decimal_order_comparison", "decimals", 1.7, 2)],
            operations=[op_decimal_place_round(tot_d, fp, carry_cascade=False)],
            traps=[TRAP_DECIMAL_MISALIGN_RAGGED],
        )
        knobs = {"a": a_s, "b": b_s}
    elif sub_form == "word_to_decimal":
        places = 1 if frac < 0.35 else (2 if frac < 0.72 else 3)
        w = rng.randint(0, 25 + int(frac * 60))
        f_int = rng.randint(1, 10 ** places - 1)
        val_s = f"{w}.{f_int:0{places}d}"
        if has_neg:
            val_s = f"-{val_s}"
        words = _decimal_to_words(val_s)
        ans_tex = _fmt_dec(Decimal(val_s))
        prompt_tex = rf"\text{{Write as a decimal: {words}.}}"
        prompt_txt = f"Write as a decimal: {words}."
        tot_d, fp = _dec_stats(val_s)
        builder.add_step(
            concepts=[("concept:decimal_place_naming", "decimals", 1.6, 2)],
            operations=[op_decimal_place_round(tot_d, fp)],
        )
        knobs = {"value": val_s}
    else:
        places = 2 if frac < 0.35 else (3 if frac < 0.72 else 4)
        place_options = [("tenths", 0), ("hundredths", 1)]
        if places >= 3:
            place_options.append(("thousandths", 2))
        if places >= 4:
            place_options.append(("ten-thousandths", 3))
        pname, idx = rng.choice(place_options)
        digits = [str(rng.randint(0, 9)) for _ in range(places)]
        if digits[-1] == "0":
            digits[-1] = str(rng.randint(1, 9))
        # Ensure all digits distinct when possible
        w = rng.randint(1, 99 + int(frac * 400))
        val_s = f"{w}.{''.join(digits)}"
        if has_neg:
            val_s = f"-{val_s}"
        ans_tex = digits[idx]
        prompt_tex = rf"\text{{Which digit is in the {pname} place of }} {val_s}\text{{?}}"
        prompt_txt = f"Which digit is in the {pname} place of {val_s}?"
        tot_d, fp = _dec_stats(val_s)
        builder.add_step(
            concepts=[("concept:decimal_place_naming", "decimals", 1.5, 2)],
            operations=[op_decimal_place_round(tot_d, fp)],
        )
        knobs = {"value": val_s, "expected_digit": digits[idx], "place": pname}

    return QuestionInstance(
        archetype_id="dec_place_value_and_rounding",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 15-18. Decimal add / subtract (+ visual model variants)
# ---------------------------------------------------------------------------


def _gen_dec_add_sub(
    archetype_id: str,
    *,
    is_add: bool,
    with_diagram: bool,
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_three = (not with_diagram) and ("mod_three_operands" in modifiers)
    n_ops = 3 if has_three else 2
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if with_diagram and frac < 0.45 and rng.random() < 0.5:
        # Hundredths grid visual model (values in (0, 1))
        p1, p2 = 2, 2
        if is_add:
            c1 = rng.randint(12, 48)
            c2 = rng.randint(12, 95 - c1)
        else:
            c1 = rng.randint(45, 95)
            c2 = rng.randint(11, c1 - 12)
        strs = [format(Decimal(c1) / Decimal(100), "f"), format(Decimal(c2) / Decimal(100), "f")]
        vals = [Decimal(s) for s in strs]
        ans = vals[0] + vals[1] if is_add else vals[0] - vals[1]
        svg_prompt = decimal_hundredths_shade_svg(float(vals[0]), blank=False, title=f"{strs[0]} on hundredths grid")
        svg_ans = decimal_hundredths_shade_svg(float(ans), blank=False, title=f"{_fmt_dec(ans)} on hundredths grid")
        extra_meta: dict[str, Any] = {
            "diagram_svg": svg_prompt,
            "answer_diagram_svg": svg_ans,
            "diagram_spec": {"kind": "decimal_hundredths_grid", "labels": strs},
        }
    else:
        if frac < 0.35:
            p_choices = [1, 1] if not with_diagram else [1, 2]
            w_max = 12
        elif frac < 0.72:
            p_choices = [1, 2, 2]
            w_max = 45
        else:
            p_choices = [1, 2, 3]
            w_max = 180
        strs = [
            _rand_decimal_str(rng, whole_min=1 if i == 0 else 0, whole_max=w_max, places=rng.choice(p_choices))
            for i in range(n_ops)
        ]
        vals = [Decimal(s) for s in strs]
        if not is_add:
            rest = sum(vals[1:], Decimal(0))
            if vals[0] <= rest:
                vals[0] = rest + Decimal(rng.randint(1, 25)) + Decimal(rng.randint(1, 9)) / Decimal(10)
                strs[0] = _fmt_dec(vals[0])
        ans = vals[0] + sum(vals[1:], Decimal(0)) if is_add else vals[0] - sum(vals[1:], Decimal(0))
        if with_diagram:
            svg_prompt = decimal_place_value_svg(strs[0], strs[1], op=("+" if is_add else "-"))
            extra_meta = {
                "diagram_svg": svg_prompt,
                "diagram_spec": {"kind": "decimal_place_value", "labels": strs},
            }
        else:
            extra_meta = {}

    op_ch = "+" if is_add else "-"
    body = f" {op_ch} ".join(strs)
    verb = "Add" if is_add else "Subtract"
    if with_diagram:
        prompt_tex = rf"\text{{Use the diagram to {verb.lower()}: }} {body}"
        prompt_txt = f"Use the diagram to {verb.lower()}: {body}"
    else:
        prompt_tex = rf"\text{{{verb}: }} {body}"
        prompt_txt = f"{verb}: {body}"
    ans_tex = _fmt_dec(ans)

    stats = [_dec_stats(s) for s in strs]
    ragged = len({fp for _, fp in stats}) > 1
    concepts: list[NodeSpec] = [("concept:decimal_place_alignment", "decimals", 1.7 + (0.3 if ragged else 0.0), 2)]
    if with_diagram:
        concepts.append(("concept:decimal_visual_model", "decimals", 1.2, 2))
    builder.add_step(
        concepts=concepts,
        operations=[op_decimal_arith([d for d, _ in stats], [fp for _, fp in stats], kind="add_sub")],
        traps=[TRAP_DECIMAL_MISALIGN_RAGGED] if ragged else [],
    )

    knobs: dict[str, Any] = {"op": op_ch, "operands": strs, "prompt_tokens": strs}
    if with_diagram:
        knobs["has_diagram"] = True

    return QuestionInstance(
        archetype_id=archetype_id,
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form="diagram" if with_diagram else ("three_operands" if has_three else "standard"),
        extra_metadata=extra_meta,
    )


# ---------------------------------------------------------------------------
# 19-21. Decimal multiplication (standard, area model, equivalent fractions)
# ---------------------------------------------------------------------------


def _gen_dec_multiply(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_three = "mod_three_operands" in modifiers
    n_ops = 3 if has_three else 2
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        specs = [(0, 6, 1), (0, 5, 1)]
    elif frac < 0.72:
        specs = [(0, 12, rng.choice([1, 2])), (0, 8, rng.choice([1, 2]))]
    else:
        specs = [(0, 24, 2), (0, 15, rng.choice([2, 3]))]
    if has_three:
        specs.append((0, 4, 1))

    strs = [_rand_decimal_str(rng, whole_min=lo, whole_max=hi, places=pl) for lo, hi, pl in specs]
    vals = [Decimal(s) for s in strs]
    ans = Decimal(1)
    for v in vals:
        ans *= v

    body_tex = r" \cdot ".join(strs)
    body_txt = " * ".join(strs)
    prompt_tex = rf"\text{{Multiply: }} {body_tex}"
    prompt_txt = f"Multiply: {body_txt}"
    ans_tex = _fmt_dec(ans)

    stats = [_dec_stats(s) for s in strs]
    leading_zero_trap = ans < Decimal("0.1")
    builder.add_step(
        concepts=[("concept:decimal_place_shift_mul", "decimals", 1.9, 2)],
        operations=[op_decimal_arith([d for d, _ in stats], [fp for _, fp in stats], kind="mul")],
        traps=[TRAP_DECIMAL_PRODUCT_LEADING_ZEROS] if leading_zero_trap else [],
    )
    return QuestionInstance(
        archetype_id="dec_multiply",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"op": "*", "operands": strs, "prompt_tokens": strs},
        sub_form="three_factor" if has_three else "binary",
    )


def _gen_dec_multiply_area_model(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        a = rng.randint(1, 5)
        w = rng.randint(1, 4)
        t = rng.randint(1, 9)
        left_s, ra, rb = str(a), str(w), f"0.{t}"
        b_s = f"{w}.{t}"
    elif frac < 0.72:
        a_w, a_t = rng.randint(1, 3), rng.randint(1, 9)
        w, t = rng.randint(1, 6), rng.randint(1, 9)
        left_s, ra, rb = f"{a_w}.{a_t}", str(w), f"0.{t}"
        b_s = f"{w}.{t}"
    else:
        a_w, a_t = rng.randint(1, 5), rng.randint(1, 9)
        w, t, h = rng.randint(2, 8), rng.randint(1, 9), rng.randint(1, 9)
        left_s, ra, rb = f"{a_w}.{a_t}", f"{w}.{t}", f"0.0{h}"
        b_s = f"{w}.{t}{h}"

    ans = Decimal(left_s) * Decimal(b_s)
    split = rng.choice(["vertical", "horizontal"])
    orient = rng.choice(["standard", "flipped"])
    svg = area_model_svg(left_s, ra, rb, split=split, orientation=orient)
    prompt_tex = rf"\text{{Use the area model to find the product: }} {left_s} \times {b_s}"
    prompt_txt = f"Use the area model to find the product: {left_s} * {b_s}"
    stats = [_dec_stats(left_s), _dec_stats(b_s)]
    builder.add_step(
        concepts=[("concept:decimal_area_model_distributive", "decimals", 2.0, 2)],
        operations=[op_decimal_arith([d for d, _ in stats], [fp for _, fp in stats], kind="mul")],
    )
    return QuestionInstance(
        archetype_id="dec_multiply_area_model",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=_fmt_dec(ans),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"op": "*", "operands": [left_s, b_s], "has_diagram": True, "prompt_tokens": [left_s, b_s]},
        sub_form=f"{split}_{orient}",
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "area_model", "labels": [left_s, ra, rb]}},
    )


def _gen_dec_multiply_via_equivalent_fractions(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        p1, p2 = 1, 1
        a_s = _rand_decimal_str(rng, whole_min=0, whole_max=2, places=p1)
        b_s = _rand_decimal_str(rng, whole_min=0, whole_max=2, places=p2)
    elif frac < 0.72:
        p1, p2 = rng.choice([(1, 2), (2, 1)])
        a_s = _rand_decimal_str(rng, whole_min=1, whole_max=6, places=p1)
        b_s = _rand_decimal_str(rng, whole_min=1, whole_max=6, places=p2)
    else:
        p1, p2 = rng.choice([(2, 2), (2, 3)])
        a_s = _rand_decimal_str(rng, whole_min=3, whole_max=12, places=p1)
        b_s = _rand_decimal_str(rng, whole_min=3, whole_max=12, places=p2)
    a_d, b_d = Decimal(a_s), Decimal(b_s)
    ans = a_d * b_d
    d1, d2 = 10 ** p1, 10 ** p2
    n1, n2 = int(a_d * d1), int(b_d * d2)
    prompt_tex = (
        rf"\text{{Rewrite }} {a_s} \text{{ and }} {b_s}\text{{ as fractions with denominators }} "
        rf"{d1}\text{{ and }} {d2}\text{{, multiply, and write the product as a decimal.}}"
    )
    prompt_txt = (
        f"Rewrite {a_s} and {b_s} as fractions with denominators {d1} and {d2}, "
        f"multiply, and write the product as a decimal."
    )
    builder.add_step(
        concepts=[("concept:decimal_as_fraction_power_of_ten", "decimals", 1.9, 2), ("concept:fraction_multiplication", "fractions", 1.5, 2)],
        operations=[op_decimal_arith([_dec_stats(a_s)[0], _dec_stats(b_s)[0]], [p1, p2], kind="mul")],
        traps=[TRAP_DECIMAL_PRODUCT_LEADING_ZEROS] if ans < Decimal("0.1") else [],
    )
    return QuestionInstance(
        archetype_id="dec_multiply_via_equivalent_fractions",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=_fmt_dec(ans),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"op": "*", "operands": [a_s, b_s], "n1": n1, "n2": n2, "d1": d1, "d2": d2, "prompt_tokens": [a_s, b_s]},
        sub_form="equiv_fractions",
    )


# ---------------------------------------------------------------------------
# 22-25. Decimal division (4 atomic archetypes)
# ---------------------------------------------------------------------------


def _gen_dec_divide_by_whole_number(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        divisor = rng.randint(2, 6)
        q_s = _rand_decimal_str(rng, whole_min=1, whole_max=9, places=1)
    elif frac < 0.72:
        divisor = rng.randint(3, 12)
        q_s = _rand_decimal_str(rng, whole_min=1, whole_max=18, places=2)
    else:
        divisor = rng.choice([7, 8, 9, 12, 15, 16, 24, 25])
        q_s = _rand_decimal_str(rng, whole_min=0, whole_max=25, places=3)
    q = Decimal(q_s)
    dividend = q * Decimal(divisor)
    a_s, b_s = _fmt_dec(dividend), str(divisor)
    prompt_tex = rf"\text{{Divide: }} {a_s} \div {b_s}"
    prompt_txt = f"Divide: {a_s} / {b_s}"
    st_a, st_b = _dec_stats(a_s), _dec_stats(b_s)
    builder.add_step(
        concepts=[("concept:decimal_divide_by_whole", "decimals", 1.8, 2)],
        operations=[op_decimal_arith([st_a[0], st_b[0]], [st_a[1], st_b[1]], kind="div")],
    )
    return QuestionInstance(
        archetype_id="dec_divide_by_whole_number",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=_fmt_dec(q),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"op": "/", "operands": [a_s, b_s], "prompt_tokens": [a_s, b_s]},
        sub_form="dec_by_whole",
    )


def _gen_dec_divide_whole_by_decimal(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        d_s = rng.choice(["0.2", "0.4", "0.5", "0.8"])
        q = Decimal(rng.randint(2, 9))
    elif frac < 0.72:
        d_s = rng.choice(["1.2", "1.5", "1.6", "2.4", "2.5", "3.5"])
        q = Decimal(rng.randint(12, 32))
    else:
        d_s = rng.choice(["0.12", "0.15", "0.16", "0.24", "0.08", "0.025", "0.125", "1.25"])
        q = Decimal(rng.randint(25, 80))
    divisor = Decimal(d_s)
    # Choose q divisible enough so dividend is an exact integer.
    scale = 10 ** _dec_stats(d_s)[1]
    if (q * divisor) != int(q * divisor):
        q = Decimal(rng.randint(2, 8) * (scale // math.gcd(scale, int(divisor * scale))))
    dividend = q * divisor
    a_s = _fmt_dec(dividend)
    shift = _dec_stats(d_s)[1]
    prompt_tex = rf"\text{{Divide: }} {a_s} \div {d_s}"
    prompt_txt = f"Divide: {a_s} / {d_s}"
    builder.add_step(
        concepts=[("concept:decimal_divisor_shift", "decimals", 2.1, 2)],
        operations=[op_decimal_arith([_dec_stats(a_s)[0], _dec_stats(d_s)[0]], [0, shift], kind="div", shift_places=shift)],
        traps=[TRAP_DECIMAL_DIVISOR_SHIFT],
    )
    return QuestionInstance(
        archetype_id="dec_divide_whole_by_decimal",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=_fmt_dec(q),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"op": "/", "operands": [a_s, d_s], "prompt_tokens": [a_s, d_s]},
        sub_form="whole_by_dec",
    )


def _gen_dec_divide_decimal_by_decimal(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        d_s = _rand_decimal_str(rng, whole_min=0, whole_max=1, places=1)
        q_s = _rand_decimal_str(rng, whole_min=1, whole_max=8, places=1)
    elif frac < 0.72:
        d_s = _rand_decimal_str(rng, whole_min=0, whole_max=3, places=rng.choice([1, 2]))
        q_s = _rand_decimal_str(rng, whole_min=1, whole_max=14, places=1)
    else:
        d_s = _rand_decimal_str(rng, whole_min=0, whole_max=4, places=2)
        q_s = _rand_decimal_str(rng, whole_min=0, whole_max=20, places=2)

    divisor = Decimal(d_s)
    q = Decimal(q_s)
    dividend = q * divisor
    a_s = _fmt_dec(dividend)
    shift = _dec_stats(d_s)[1]
    prompt_tex = rf"\text{{Divide: }} {a_s} \div {d_s}"
    prompt_txt = f"Divide: {a_s} / {d_s}"
    st_a, st_b = _dec_stats(a_s), _dec_stats(d_s)
    builder.add_step(
        concepts=[("concept:decimal_divisor_shift", "decimals", 2.2, 2)],
        operations=[op_decimal_arith([st_a[0], st_b[0]], [st_a[1], st_b[1]], kind="div", shift_places=shift)],
        traps=[TRAP_DECIMAL_DIVISOR_SHIFT],
    )
    return QuestionInstance(
        archetype_id="dec_divide_decimal_by_decimal",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=_fmt_dec(q),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"op": "/", "operands": [a_s, d_s], "prompt_tokens": [a_s, d_s]},
        sub_form="dec_by_dec",
    )


def _gen_dec_divide_wholes_to_decimal(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        divisor = rng.choice([2, 4, 5, 10])
        dividend = rng.randint(1, 25)
    elif frac < 0.72:
        divisor = rng.choice([4, 5, 8, 20, 25])
        dividend = rng.randint(3, 60)
    else:
        divisor = rng.choice([8, 16, 25, 40, 80, 125])
        dividend = rng.randint(5, 180)
    while dividend % divisor == 0:
        dividend += 1
    ans = Decimal(dividend) / Decimal(divisor)
    a_s, b_s = str(dividend), str(divisor)
    prompt_tex = rf"\text{{Divide and express your answer as an exact decimal: }} {a_s} \div {b_s}"
    prompt_txt = f"Divide and express your answer as an exact decimal: {a_s} / {b_s}"
    builder.add_step(
        concepts=[("concept:whole_division_decimal_remainder", "decimals", 1.9, 2)],
        operations=[op_decimal_arith([len(a_s), len(b_s)], [0, 0], kind="div", shift_places=len(_fmt_dec(ans).split(".")[-1]))],
    )
    return QuestionInstance(
        archetype_id="dec_divide_wholes_to_decimal",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=_fmt_dec(ans),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"op": "/", "operands": [a_s, b_s], "prompt_tokens": [a_s, b_s]},
        sub_form="wholes_to_dec",
    )


# ---------------------------------------------------------------------------
# 26. conv_fraction_and_decimal
# ---------------------------------------------------------------------------


def _gen_conv_fraction_and_decimal(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if has_mixed:
        sub_form = rng.choice(["mixed_dec_to_frac", "frac_to_dec_exact"])
    else:
        sub_form = rng.choice(["frac_to_dec_exact", "frac_to_dec_rep", "frac_to_dec_round", "dec_to_frac", "order_frac_and_dec"])

    if sub_form == "frac_to_dec_exact":
        den = rng.choice([2, 4, 5, 8, 10, 20, 25] if frac < 0.7 else [8, 16, 20, 25, 40, 50])
        num = rng.randint(1, den - 1)
        while math.gcd(num, den) != 1:
            num = rng.randint(1, den - 1)
        f = Fraction(num + (rng.randint(1, 3) * den if has_mixed else 0), den)
        if has_neg:
            f = -f
        ans_tex, _ = _frac_to_repeating_dec_tex(f)
        prompt_tex = rf"\text{{Convert the fraction to an exact decimal: }} {_fmt_frac_tex(f, mixed=has_mixed)}"
        prompt_txt = f"Convert the fraction to an exact decimal: {_fmt_frac_plain(f, mixed=has_mixed)}"
        knobs: dict[str, Any] = {"expected_frac": f"{f.numerator}/{f.denominator}"}
        op_node = op_decimal_arith([len(str(abs(f.numerator))), len(str(f.denominator))], [0, 0], kind="div")
    elif sub_form == "frac_to_dec_rep":
        den = rng.choice([3, 6, 9, 11, 12, 15] if frac < 0.75 else [7, 9, 11, 12, 15, 18, 33])
        num = rng.randint(1, den - 1)
        while math.gcd(num, den) != 1 or den in (2, 5):
            num = rng.randint(1, den - 1)
        f = Fraction(num, den)
        if has_neg:
            f = -f
        ans_tex, _ = _frac_to_repeating_dec_tex(f)
        prompt_tex = rf"\text{{Convert to a decimal using overbar notation for repeating digits: }} {_fmt_frac_tex(f)}"
        prompt_txt = f"Convert to a decimal using overbar notation for repeating digits: {_fmt_frac_plain(f)}"
        knobs = {"expected_frac": f"{f.numerator}/{f.denominator}"}
        op_node = op_decimal_arith([len(str(num)), len(str(den))], [0, 2], kind="div", shift_places=2)
    elif sub_form == "frac_to_dec_round":
        den = rng.choice([3, 6, 7, 9, 11, 12, 13, 14, 15])
        num = rng.randint(1, den - 1)
        while math.gcd(num, den) != 1:
            num = rng.randint(1, den - 1)
        f = Fraction(num, den)
        if has_neg:
            f = -f
        places, pname, quant = (2, "hundredth", "0.01") if frac < 0.7 else (3, "thousandth", "0.001")
        dec_val = (Decimal(f.numerator) / Decimal(f.denominator)).quantize(Decimal(quant), rounding=ROUND_HALF_UP)
        ans_tex = _fmt_dec(dec_val)
        prompt_tex = rf"\text{{Convert to a decimal rounded to the nearest {pname}: }} {_fmt_frac_tex(f)}"
        prompt_txt = f"Convert to a decimal rounded to the nearest {pname}: {_fmt_frac_plain(f)}"
        knobs = {"expected_frac": f"{f.numerator}/{f.denominator}", "quant": quant}
        op_node = op_decimal_place_round(len(str(num)) + places, places + 1)
    elif sub_form in ("dec_to_frac", "mixed_dec_to_frac"):
        places = 1 if frac < 0.35 else (2 if frac < 0.72 else 3)
        w = rng.randint(1, 5) if sub_form == "mixed_dec_to_frac" else 0
        f_int = rng.randint(1, 10 ** places - 1)
        if f_int % 10 == 0:
            f_int += 5
            f_int = min(f_int, 10 ** places - 1)
        d_s = f"{w}.{f_int:0{places}d}"
        if has_neg:
            d_s = f"-{d_s}"
        f = Fraction(Decimal(d_s))
        if sub_form == "mixed_dec_to_frac" and abs(f) > 1 and f.denominator > 1:
            ans_tex = _fmt_frac_tex(f, mixed=True)
            prompt_tex = rf"\text{{Convert the decimal to a reduced mixed number: }} {d_s}"
            prompt_txt = f"Convert the decimal to a reduced mixed number: {d_s}"
        else:
            sub_form = "dec_to_frac"
            ans_tex = _fmt_frac_tex(f, mixed=False)
            prompt_tex = rf"\text{{Convert the decimal to a fraction in simplest form: }} {d_s}"
            prompt_txt = f"Convert the decimal to a fraction in simplest form: {d_s}"
        knobs = {"expected_frac": f"{f.numerator}/{f.denominator}"}
        op_node = op_int_gcd([abs(f.numerator) * 2, f.denominator * 2], 2)
    else:
        den = rng.choice([3, 4, 5, 6, 8, 9, 10])
        num = rng.randint(1, den - 1)
        f = Fraction(num, den)
        approx = round(float(f), 2)
        delta = rng.choice([-0.05, -0.02, 0.02, 0.05])
        d_val = max(Decimal("0.05"), min(Decimal("0.95"), Decimal(str(round(approx + delta, 2)))))
        if has_neg:
            f = -f
            d_val = -d_val
        df = Fraction(d_val)
        ans_tex = "<" if f < df else (">" if f > df else "=")
        prompt_tex = rf"\text{{Compare using }} <, >, \text{{ or }} =\text{{: }} {_fmt_frac_tex(f)}\; \square \; {_fmt_dec(d_val)}"
        prompt_txt = f"Compare using <, >, or =: {_fmt_frac_plain(f)} ? {_fmt_dec(d_val)}"
        knobs = {"a": f"{f.numerator}/{f.denominator}", "b": f"{df.numerator}/{df.denominator}"}
        op_node = op_decimal_arith([len(str(num)), len(str(den))], [0, 2], kind="div")

    concepts: list[NodeSpec] = [("concept:fraction_decimal_conversion", "fractions", 2.0, 2)]
    if has_neg:
        concepts.append(("concept:signed_fraction_negation", "signed_integers", 1.3, 3))
    builder.add_step(concepts=concepts, operations=[op_node])

    return QuestionInstance(
        archetype_id="conv_fraction_and_decimal",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 27. conv_percent_fraction_decimal
# ---------------------------------------------------------------------------


def _gen_conv_percent_fraction_decimal(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_mixed = "mod_mixed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    sub_form = rng.choice(["pct_to_dec", "pct_to_frac", "dec_to_pct", "frac_to_pct"])
    if has_mixed:
        pct_frac = rng.choice([Fraction(25, 2), Fraction(75, 2), Fraction(125, 2), Fraction(133, 1), Fraction(175, 1), Fraction(250, 1), Fraction(22, 2) + Fraction(1, 2)])
        rep_or_mixed = True
    elif frac < 0.35:
        pct_val = rng.choice([5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 80, 90])
        pct_frac = Fraction(pct_val, 1)
        rep_or_mixed = False
    elif frac < 0.72:
        pct_val = rng.choice([4, 6, 8, 12, 16, 24, 32, 35, 45, 55, 65, 68, 72, 84, 96, 120, 150])
        pct_frac = Fraction(pct_val, 1)
        rep_or_mixed = False
    else:
        pct_frac = rng.choice([Fraction(5, 2), Fraction(15, 2), Fraction(25, 2), Fraction(35, 2), Fraction(65, 4), Fraction(135, 1), Fraction(240, 1), Fraction(175, 2), Fraction(13, 2)])
        rep_or_mixed = True

    ratio = pct_frac / 100
    pct_dec_s = _fmt_dec(Decimal(pct_frac.numerator) / Decimal(pct_frac.denominator))
    dec_s = _fmt_dec(Decimal(ratio.numerator) / Decimal(ratio.denominator))
    frac_tex = _fmt_frac_tex(ratio, mixed=(has_mixed and ratio > 1 and ratio.denominator > 1))
    frac_txt = _fmt_frac_plain(ratio, mixed=(has_mixed and ratio > 1 and ratio.denominator > 1))

    if sub_form == "pct_to_dec":
        prompt_tex = rf"\text{{Convert }} {pct_dec_s}\%\text{{ to a decimal.}}"
        prompt_txt = f"Convert {pct_dec_s}% to a decimal."
        ans_tex = dec_s
        target_kind = "decimal"
    elif sub_form == "pct_to_frac":
        prompt_tex = rf"\text{{Convert }} {pct_dec_s}\%\text{{ to a fraction in simplest form.}}"
        prompt_txt = f"Convert {pct_dec_s}% to a fraction in simplest form."
        ans_tex = frac_tex
        target_kind = "fraction"
    elif sub_form == "dec_to_pct":
        prompt_tex = rf"\text{{Convert }} {dec_s}\text{{ to a percent.}}"
        prompt_txt = f"Convert {dec_s} to a percent."
        ans_tex = rf"{pct_dec_s}\%"
        target_kind = "percent"
    else:
        # Ensure clean exact fraction for frac_to_pct
        prompt_tex = rf"\text{{Convert }} {frac_tex}\text{{ to a percent.}}"
        prompt_txt = f"Convert {frac_txt} to a percent."
        ans_tex = rf"{pct_dec_s}\%"
        target_kind = "percent"

    sig_d = max(1, len(pct_dec_s.replace(".", "").lstrip("0")))
    if has_mixed:
        builder.add_step(
            concepts=[("concept:mixed_improper_conversion", "fractions", 1.7, 2)],
            operations=[op_integer_arith([abs(pct_frac.numerator), pct_frac.denominator], kind="div", node_id="op:mixed_pct_prep")],
            traps=[TRAP_MIXED_NUMBER_BORROW_OR_IMPROPER],
        )
    builder.add_step(
        concepts=[("concept:percent_fraction_decimal_triad", "percents", 1.9, 2)],
        operations=[op_percent_convert(sig_d, repeating_or_mixed=rep_or_mixed, denom=ratio.denominator)],
        traps=[TRAP_PERCENT_DECIMAL_SHIFT_DIRECTION],
    )
    return QuestionInstance(
        archetype_id="conv_percent_fraction_decimal",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"expected_frac": f"{ratio.numerator}/{ratio.denominator}", "target_kind": target_kind},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 28. pct_visual_grid_and_bar_model
# ---------------------------------------------------------------------------


def _gen_pct_visual_grid_and_bar_model(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        fig_kind = rng.choice(["hundred_grid", "bar_read"])
        if fig_kind == "hundred_grid":
            pct = rng.choice([10, 15, 20, 25, 30, 35, 40, 45, 50, 60, 65, 70, 75, 80, 90])
            pat = rng.choice(["row", "col", "checker", "blocks"])
            ask_shade = rng.random() < 0.45
            svg = percent_hundred_grid_svg(pct, blank=ask_shade, shade_pattern=pat)
            ans_svg = percent_hundred_grid_svg(pct, blank=False, shade_pattern=pat) if ask_shade else None
            if ask_shade:
                prompt_tex = rf"\text{{A 100-square grid is shown. How many squares should be shaded to model }} {pct}\%\text{{?}}"
                prompt_txt = f"A 100-square grid is shown. How many squares should be shaded to model {pct}%?"
                ans_tex = str(pct)
                expected = Fraction(pct, 1)
                target_kind = "part_value"
            else:
                prompt_tex = rf"\text{{A 100-square grid has {pct} shaded squares, as shown. What percent of the grid is shaded?}}"
                prompt_txt = f"A 100-square grid has {pct} shaded squares, as shown. What percent of the grid is shaded?"
                ans_tex = rf"{pct}\%"
                expected = Fraction(pct, 100)
                target_kind = "percent"
            denom = 10 if pct % 10 == 0 else 100
            sig_d = 1 if pct % 10 == 0 else 2
        else:
            segs_shaded = rng.randint(1, 9)
            pct = segs_shaded * 10
            svg = percent_bar_svg(pct, blank=False, segments=10)
            ans_svg = None
            prompt_tex = rf"\text{{A 10-segment percent bar has {segs_shaded} shaded segments, as shown. What percent is shaded?}}"
            prompt_txt = f"A 10-segment percent bar has {segs_shaded} shaded segments, as shown. What percent is shaded?"
            ans_tex = rf"{pct}\%"
            expected = Fraction(pct, 100)
            target_kind = "percent"
            denom = 10
            sig_d = 1
        builder.add_step(
            concepts=[("concept:percent_visual_model", "percents", 1.7, 2)],
            operations=[op_percent_convert(sig_d, repeating_or_mixed=False, denom=denom)],
        )
    elif frac < 0.72:
        fig_kind = rng.choice(["custom_grid", "circle_20"])
        if fig_kind == "custom_grid":
            rows, cols = rng.choice([(4, 5), (5, 5), (2, 10), (4, 10), (5, 8)])
            total = rows * cols
            # Ensure exact integer percent
            valid = [k for k in range(1, total) if (k * 100) % total == 0]
            shaded = rng.choice(valid)
            pct = (shaded * 100) // total
            svg = percent_grid_svg(pct, blank=False, rows=rows, cols=cols, shade_pattern=rng.choice(["row", "col"]))
            ans_svg = None
            prompt_tex = rf"\text{{A }} {rows}\times{cols}\text{{ grid has {shaded} of its {total} equal squares shaded, as shown. What percent of the grid is shaded?}}"
            prompt_txt = f"A {rows}x{cols} grid has {shaded} of its {total} equal squares shaded, as shown. What percent of the grid is shaded?"
            ans_tex = rf"{pct}\%"
            expected = Fraction(pct, 100)
            target_kind = "percent"
        else:
            total = 20
            shaded = rng.randint(1, 19)
            pct = shaded * 5
            start_deg = rng.choice([-90.0, 0.0, 90.0, 180.0])
            svg = percent_circle_svg(pct, blank=False, start_angle_deg=start_deg)
            ans_svg = None
            prompt_tex = rf"\text{{A 20-sector circle chart has {shaded} of its 20 equal sectors shaded, as shown. What percent of the circle is shaded?}}"
            prompt_txt = f"A 20-sector circle chart has {shaded} of its 20 equal sectors shaded, as shown. What percent of the circle is shaded?"
            ans_tex = rf"{pct}\%"
            expected = Fraction(pct, 100)
            target_kind = "percent"
        builder.add_step(
            concepts=[("concept:percent_visual_model", "percents", 1.9, 2)],
            operations=[
                op_percent_convert(2, repeating_or_mixed=True, denom=total),
                op_integer_arith([shaded * 100, total], kind="div"),
            ],
        )
    else:
        fig_kind = rng.choice(["bar_of_whole", "grid_of_whole"])
        if fig_kind == "bar_of_whole":
            pct = rng.choice([15, 25, 35, 45, 55, 65, 75, 85])
            whole = rng.choice([60, 80, 120, 140, 160, 200, 240, 300, 360])
            segs = rng.choice([10, 20])
            svg = percent_bar_svg(pct, blank=False, segments=segs)
            ans_svg = None
            part = Fraction(pct * whole, 100)
            prompt_tex = rf"\text{{Using the percent bar shaded to }} {pct}\%\text{{, find }} {pct}\%\text{{ of }} {whole}\text{{.}}"
            prompt_txt = f"Using the percent bar shaded to {pct}%, find {pct}% of {whole}."
        else:
            rows, cols = rng.choice([(4, 5), (5, 5), (4, 10), (5, 8)])
            total = rows * cols
            valid = [k for k in range(2, total - 1) if (k * 100) % total == 0]
            shaded = rng.choice(valid)
            pct = (shaded * 100) // total
            whole = rng.choice([40, 80, 100, 120, 160, 200, 240, 300])
            svg = percent_grid_svg(pct, blank=False, rows=rows, cols=cols, shade_pattern=rng.choice(["row", "col"]))
            ans_svg = None
            part = Fraction(pct * whole, 100)
            prompt_tex = rf"\text{{A }} {rows}\times{cols}\text{{ grid has {shaded} of its {total} equal squares shaded. Find that same percent of }} {whole}\text{{.}}"
            prompt_txt = f"A {rows}x{cols} grid has {shaded} of its {total} equal squares shaded. Find that same percent of {whole}."
        ans_tex = _fmt_frac_tex(part, mixed=False)
        expected = part
        target_kind = "part_value"
        builder.add_step(
            concepts=[("concept:percent_visual_model", "percents", 1.9, 2)],
            operations=[op_percent_convert(2, repeating_or_mixed=True, denom=100)],
        )
        builder.add_step(
            concepts=[("concept:percent_proportion_equation", "percents", 1.8, 2)],
            operations=[op_percent_application([float(part), float(pct), float(whole)], multi_step=True)],
            traps=[TRAP_PERCENT_DECIMAL_SHIFT_DIRECTION],
        )

    meta: dict[str, Any] = {"diagram_svg": svg, "diagram_spec": {"kind": f"percent_{fig_kind}", "percent": pct}}
    if ans_svg is not None:
        meta["answer_diagram_svg"] = ans_svg

    return QuestionInstance(
        archetype_id="pct_visual_grid_and_bar_model",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"expected_frac": f"{expected.numerator}/{expected.denominator}", "target_kind": target_kind, "has_diagram": True},
        sub_form=fig_kind,
        extra_metadata=meta,
    )


# ---------------------------------------------------------------------------
# 29. pct_via_equivalent_fractions
# ---------------------------------------------------------------------------


def _gen_pct_via_equivalent_fractions(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        den = rng.choice([2, 4, 5, 10, 20, 25, 50])
        num = rng.randint(1, den - 1)
    elif frac < 0.72:
        den = rng.choice([15, 20, 25, 30, 40, 50, 200])
        num = rng.randint(1, den - 1)
        while (num * 100) % den != 0:
            num = rng.randint(1, den - 1)
    else:
        den = rng.choice([8, 16, 24, 32, 40, 75, 125, 250])
        num = rng.randint(1, den - 1)
        # Keep exact terminating percent (at most 1-2 decimal places)
        if den in (24, 75):
            num = rng.randint(1, den // 3 - 1) * 3
        while (num * 1000) % den != 0:
            num = rng.randint(1, den - 1)

    f = Fraction(num, den)
    pct_val = f * 100
    pct_tex = _fmt_dec(Decimal(pct_val.numerator) / Decimal(pct_val.denominator))
    prompt_tex = rf"\text{{Use an equivalent fraction with denominator 100 to write }} {_fmt_raw_frac_tex(num, den)}\text{{ as a percent.}}"
    prompt_txt = f"Use an equivalent fraction with denominator 100 to write {num}/{den} as a percent."
    ans_tex = rf"{pct_tex}\%"

    builder.add_step(
        concepts=[("concept:percent_as_out_of_100", "percents", 1.8, 2), ("concept:fraction_equivalence", "fractions", 1.5, 2)],
        operations=[op_percent_convert(len(pct_tex.replace(".", "")), repeating_or_mixed=(pct_val.denominator > 1), denom=den)],
    )
    return QuestionInstance(
        archetype_id="pct_via_equivalent_fractions",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"expected_frac": f"{f.numerator}/{f.denominator}", "target_kind": "percent"},
        sub_form="equiv_100",
    )


# ---------------------------------------------------------------------------
# 30. pct_basic_equation_part_rate_base
# ---------------------------------------------------------------------------


def _gen_pct_basic_equation_part_rate_base(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, bf = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        ask = "part"
        rate = Decimal(rng.choice([10, 20, 25, 30, 40, 50, 60, 75, 80]))
        base = Decimal(rng.choice([20, 40, 50, 60, 80, 100, 120, 200]))
        multi_step = False
    elif frac < 0.72:
        ask = rng.choice(["rate", "base"])
        rate = Decimal(rng.choice([12, 15, 16, 24, 32, 35, 45, 55, 65, 72, 85, 120, 150]))
        base = Decimal(rng.choice([25, 40, 50, 75, 80, 120, 150, 200, 250, 400]))
        multi_step = False
    else:
        ask = rng.choice(["rate", "base"])
        rate = Decimal(rng.choice(["6.5", "7.5", "12.5", "18", "22.5", "37.5", "62.5", "135", "175"]))
        base = Decimal(rng.choice([40, 80, 120, 160, 240, 320, 400, 480, 600, 800]))
        multi_step = True

    part = (rate / Decimal(100)) * base
    rate_s, base_s, part_s = _fmt_dec(rate), _fmt_dec(base), _fmt_dec(part)

    if ask == "part":
        prompt_tex = rf"\text{{What number is }} {rate_s}\%\text{{ of }} {base_s}\text{{?}}"
        prompt_txt = f"What number is {rate_s}% of {base_s}?"
        ans_tex = part_s
        solve_inv = False
    elif ask == "rate":
        prompt_tex = rf"{part_s}\text{{ is what percent of }} {base_s}\text{{?}}"
        prompt_txt = f"{part_s} is what percent of {base_s}?"
        ans_tex = rf"{rate_s}\%"
        solve_inv = True
    else:
        prompt_tex = rf"{part_s}\text{{ is }} {rate_s}\%\text{{ of what number?}}"
        prompt_txt = f"{part_s} is {rate_s}% of what number?"
        ans_tex = base_s
        solve_inv = True

    builder.add_step(
        concepts=[("concept:percent_proportion_equation", "percents", 2.0 + (0.4 if bf >= 4 else 0.0), 2)],
        operations=[op_percent_application([float(part), float(rate), float(base)], multi_step=multi_step, solve_for_base_or_rate=solve_inv)],
        traps=[TRAP_PERCENT_DECIMAL_SHIFT_DIRECTION],
    )
    return QuestionInstance(
        archetype_id="pct_basic_equation_part_rate_base",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "kind": "part_rate_base",
            "ask": ask,
            "part": part_s,
            "rate": rate_s,
            "base": base_s,
            "is_percent_answer": (ask == "rate"),
        },
        sub_form=f"find_{ask}",
    )


# ---------------------------------------------------------------------------
# 31. pct_increase_and_decrease
# ---------------------------------------------------------------------------

_PCT_CHANGE_CONTEXTS = (
    ("population", "a town's population", "residents"),
    ("enrollment", "club enrollment", "members"),
    ("price", "the price of a jacket", "dollars"),
    ("attendance", "concert attendance", "guests"),
    ("rainfall", "monthly rainfall", "millimeters"),
)


def _gen_pct_increase_and_decrease(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, bf = start_trace(settings, cue_intro_stage=3)

    ctx_id, label, unit = rng.choice(_PCT_CHANGE_CONTEXTS)
    is_inc = rng.random() < 0.52

    if frac < 0.35:
        old = Decimal(rng.choice([20, 40, 50, 80, 100, 200]))
        rate = Decimal(rng.choice([10, 20, 25, 30, 40, 50]))
        ask = "new"
    elif frac < 0.72:
        old = Decimal(rng.choice([40, 50, 60, 75, 80, 120, 150, 200, 250, 400]))
        rate = Decimal(rng.choice([8, 12, 15, 20, 24, 35, 45, 60, 75]))
        ask = "rate"
    else:
        old = Decimal(rng.choice([80, 120, 160, 200, 240, 320, 400, 500, 600, 800]))
        rate = Decimal(rng.choice(["6.5", "7.5", "12.5", "17.5", "22.5", "32", "37.5", "42.5", "65"]))
        ask = "old"

    delta = old * (rate / Decimal(100))
    new = old + delta if is_inc else old - delta
    old_s, new_s, rate_s = _fmt_dec(old), _fmt_dec(new), _fmt_dec(rate)
    word = "increases" if is_inc else "decreases"
    dir_noun = "increase" if is_inc else "decrease"

    if ask == "rate":
        prompt_tex = rf"\text{{If {label} changes from }} {old_s}\text{{ {unit} to }} {new_s}\text{{ {unit}, what is the percent {dir_noun}?}}"
        prompt_txt = f"If {label} changes from {old_s} {unit} to {new_s} {unit}, what is the percent {dir_noun}?"
        ans_tex = rf"{rate_s}\%"
        builder.add_step(
            concepts=[
                ("concept:percent_change_original_base", "percent_applications", 2.3 + (0.3 if bf >= 4 else 0.0), 3),
                ("concept:word_problem_setup", "word_problem", 1.5, 2),
            ],
            operations=[op_percent_application([float(old), float(new), float(rate)], multi_step=False, solve_for_base_or_rate=True)],
            traps=[TRAP_PERCENT_CHANGE_WRONG_BASE],
        )
    elif ask == "new":
        prompt_tex = rf"\text{{If {label} starts at }} {old_s}\text{{ {unit} and {word} by }} {rate_s}\%\text{{, what is the new value (in {unit})?}}"
        prompt_txt = f"If {label} starts at {old_s} {unit} and {word} by {rate_s}%, what is the new value (in {unit})?"
        ans_tex = new_s
        builder.add_step(
            concepts=[
                ("concept:percent_change_original_base", "percent_applications", 2.1 + (0.2 if bf >= 4 else 0.0), 3),
                ("concept:word_problem_setup", "word_problem", 1.5, 2),
            ],
            operations=[op_percent_application([float(old), float(new), float(rate)], multi_step=False, solve_for_base_or_rate=False)],
        )
    else:
        prompt_tex = rf"\text{{After a }} {rate_s}\%\text{{ {dir_noun}, {label} is }} {new_s}\text{{ {unit}. What was the original value (in {unit})?}}"
        prompt_txt = f"After a {rate_s}% {dir_noun}, {label} is {new_s} {unit}. What was the original value (in {unit})?"
        ans_tex = old_s
        builder.add_step(
            concepts=[
                ("concept:percent_change_original_base", "percent_applications", 2.2 + (0.2 if bf >= 4 else 0.0), 3),
                ("concept:word_problem_setup", "word_problem", 1.5, 2),
            ],
            operations=[op_percent_application([float(old), float(new), float(rate)], multi_step=True, solve_for_base_or_rate=True)],
        )
        builder.add_step(
            concepts=[("concept:reverse_percent_change_base", "percent_applications", 2.2, 3)],
            operations=[op_decimal_arith([len(new_s.replace(".", "")), len(rate_s.replace(".", ""))], [1 if "." in new_s else 0, 2], kind="div", node_id="op:reverse_change_div")],
            traps=[TRAP_PERCENT_CHANGE_WRONG_BASE],
        )
    return QuestionInstance(
        archetype_id="pct_increase_and_decrease",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "kind": "percent_change",
            "ask": ask,
            "old": old_s,
            "new": new_s,
            "rate": rate_s,
            "is_percent_answer": (ask == "rate"),
        },
        sub_form=f"{'inc' if is_inc else 'dec'}_find_{ask}",
        context_id=ctx_id,
    )


# ---------------------------------------------------------------------------
# 32. pct_markup_discount_tax_commission
# ---------------------------------------------------------------------------

_RETAIL_ITEMS = ("bicycle", "laptop", "coat", "desk", "guitar", "camera", "backpack", "printer")


def _gen_pct_markup_discount_tax_commission(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, bf = start_trace(settings, cue_intro_stage=3)

    item = rng.choice(_RETAIL_ITEMS)
    if frac < 0.35:
        base = Decimal(rng.choice([20, 40, 50, 60, 80, 100, 120, 200]))
        rate = Decimal(rng.choice([10, 15, 20, 25, 30]))
        mode = "amount"
    elif frac < 0.72:
        base = Decimal(rng.choice([45, 60, 75, 80, 90, 120, 150, 180, 240, 250, 300]))
        rate = Decimal(rng.choice([5, 6, 8, 12, 15, 20, 25, 35, 40]))
        mode = rng.choice(["sale_price", "final_with_markup_or_tax", "rate"])
    else:
        base = Decimal(rng.choice([80, 120, 150, 160, 200, 240, 320, 400, 500]))
        rate = Decimal(rng.choice(["6", "7.5", "8", "12.5", "15", "20", "25", "30", "35"]))
        mode = "discount_then_tax"

    base_s, rate_s = _fmt_dec(base), _fmt_dec(rate)
    traps: list[NodeSpec] = []
    round_quant: str | None = None
    extra_knobs: dict[str, Any] = {}

    if mode == "amount":
        label = rng.choice(["discount", "sales tax", "commission"])
        ans = base * rate / Decimal(100)
        if label == "commission":
            prompt_tex = rf"\text{{A salesperson earns }} {rate_s}\%\text{{ commission on sales of }} {base_s}\text{{ dollars. Find the commission (in dollars).}}"
            prompt_txt = f"A salesperson earns {rate_s}% commission on sales of {base_s} dollars. Find the commission (in dollars)."
        else:
            prompt_tex = rf"\text{{A {item} is priced at }} {base_s}\text{{ dollars with a }} {rate_s}\%\text{{ {label}. Find the {label} amount (in dollars).}}"
            prompt_txt = f"A {item} is priced at {base_s} dollars with a {rate_s}% {label}. Find the {label} amount (in dollars)."
        ans_tex = _fmt_dec(ans)
        multi_step, inv = False, False
    elif mode == "sale_price":
        ans = base * (Decimal(1) - rate / Decimal(100))
        prompt_tex = rf"\text{{A {item} originally costs }} {base_s}\text{{ dollars and is on sale for }} {rate_s}\%\text{{ off. Find the sale price (in dollars).}}"
        prompt_txt = f"A {item} originally costs {base_s} dollars and is on sale for {rate_s}% off. Find the sale price (in dollars)."
        ans_tex = _fmt_dec(ans)
        multi_step, inv = True, False
        traps.append(TRAP_DISCOUNT_AMOUNT_VS_SALE_PRICE)
    elif mode == "final_with_markup_or_tax":
        kind_word = rng.choice(["markup", "sales tax"])
        ans = base * (Decimal(1) + rate / Decimal(100))
        prompt_tex = rf"\text{{A {item} costs }} {base_s}\text{{ dollars before a }} {rate_s}\%\text{{ {kind_word}. Find the final price (in dollars).}}"
        prompt_txt = f"A {item} costs {base_s} dollars before a {rate_s}% {kind_word}. Find the final price (in dollars)."
        ans_tex = _fmt_dec(ans)
        multi_step, inv = True, False
    elif mode == "discount_then_tax":
        tax_rate = Decimal(rng.choice([5, 6, 8, 10]))
        tax_s = _fmt_dec(tax_rate)
        sale = base * (Decimal(1) - rate / Decimal(100))
        ans = (sale * (Decimal(1) + tax_rate / Decimal(100))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        round_quant = "0.01"
        extra_knobs["tax_rate"] = tax_s
        prompt_tex = (
            rf"\text{{A {item} is priced at }} {base_s}\text{{ dollars. It is discounted by }} {rate_s}\%\text{{, "
            rf"and then a }} {tax_s}\%\text{{ sales tax is applied. Find the total cost (in dollars, rounded to the nearest cent).}}"
        )
        prompt_txt = (
            f"A {item} is priced at {base_s} dollars. It is discounted by {rate_s}%, "
            f"and then a {tax_s}% sales tax is applied. Find the total cost (in dollars, rounded to the nearest cent)."
        )
        ans_tex = _fmt_dec(ans)
        multi_step, inv = True, False
        traps.append(TRAP_DISCOUNT_AMOUNT_VS_SALE_PRICE)
    else:
        amount = base * rate / Decimal(100)
        amt_s = _fmt_dec(amount)
        extra_knobs["amount"] = amt_s
        prompt_tex = rf"\text{{A {item} priced at }} {base_s}\text{{ dollars is discounted by }} {amt_s}\text{{ dollars. What is the discount rate (as a percent)?}}"
        prompt_txt = f"A {item} priced at {base_s} dollars is discounted by {amt_s} dollars. What is the discount rate (as a percent)?"
        ans_tex = rf"{rate_s}\%"
        multi_step, inv = False, True

    knobs: dict[str, Any] = {
        "kind": "markup_discount_tax",
        "mode": mode,
        "base": base_s,
        "rate": rate_s,
        "is_percent_answer": (mode == "rate"),
        **extra_knobs,
    }
    if round_quant:
        knobs["round_quant"] = round_quant

    if mode == "discount_then_tax":
        builder.add_step(
            concepts=[
                ("concept:retail_discount_step", "percent_applications", 2.0 + (0.2 if bf >= 4 else 0.0), 3),
                ("concept:word_problem_setup", "word_problem", 1.5, 2),
            ],
            operations=[op_percent_application([float(base), float(rate)], multi_step=True, solve_for_base_or_rate=False)],
            traps=traps,
        )
        builder.add_step(
            concepts=[("concept:sequential_tax_on_sale_price", "percent_applications", 2.1, 3)],
            operations=[op_decimal_arith([len(str(int(base))), 2], [2, 2], kind="mul", node_id="op:apply_tax")],
        )
    else:
        builder.add_step(
            concepts=[
                ("concept:retail_percent_application", "percent_applications", 2.2 + (0.3 if bf >= 4 else 0.0), 3),
                ("concept:word_problem_setup", "word_problem", 1.5, 2),
            ],
            operations=[op_percent_application([float(base), float(rate)], multi_step=multi_step, solve_for_base_or_rate=inv)],
            traps=traps,
        )
    return QuestionInstance(
        archetype_id="pct_markup_discount_tax_commission",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=mode,
        context_id=item,
    )


# ---------------------------------------------------------------------------
# 33. pct_simple_interest
# ---------------------------------------------------------------------------


def _gen_pct_simple_interest(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, bf = start_trace(settings, cue_intro_stage=3)

    if frac < 0.35:
        principal = Decimal(rng.choice([200, 400, 500, 800, 1000, 1500, 2000]))
        rate = Decimal(rng.choice([2, 3, 4, 5, 6]))
        t_years = Decimal(rng.choice([1, 2, 3, 4]))
        t_phrase = f"{int(t_years)} year" + ("" if t_years == 1 else "s")
        months = 0
        months_trap = False
        ask = "interest"
    elif frac < 0.72:
        principal = Decimal(rng.choice([500, 600, 800, 1000, 1200, 1600, 2500, 3000]))
        rate = Decimal(rng.choice(["3", "4", "4.5", "5", "6", "7.5", "8"]))
        t_years = Decimal(rng.choice([2, 3, 4, 5]))
        t_phrase = f"{int(t_years)} years"
        months = 0
        months_trap = False
        ask = rng.choice(["total_balance", "principal", "rate"])
    else:
        principal = Decimal(rng.choice([800, 1200, 1600, 2000, 2400, 3200, 4000, 5000]))
        rate = Decimal(rng.choice(["2.5", "3.5", "4.5", "5.5", "6.5", "7.5"]))
        months = rng.choice([6, 9, 18, 30])
        t_years = Decimal(months) / Decimal(12)
        t_phrase = f"{months} months"
        months_trap = True
        ask = rng.choice(["total_balance", "principal", "rate", "time"])

    interest = principal * (rate / Decimal(100)) * t_years
    total = principal + interest
    p_s, r_s, t_s = _fmt_dec(principal), _fmt_dec(rate), _fmt_dec(t_years)
    i_s, tot_s = _fmt_dec(interest), _fmt_dec(total)

    if ask == "interest":
        prompt_tex = rf"\text{{Find the simple interest (in dollars) earned on }} {p_s}\text{{ dollars at an annual rate of }} {r_s}\%\text{{ for {t_phrase}.}}"
        prompt_txt = f"Find the simple interest (in dollars) earned on {p_s} dollars at an annual rate of {r_s}% for {t_phrase}."
        ans_tex = i_s
        inv = False
    elif ask == "total_balance":
        prompt_tex = rf"\text{{An account holds }} {p_s}\text{{ dollars earning }} {r_s}\%\text{{ simple annual interest for {t_phrase}. Find the total balance (in dollars).}}"
        prompt_txt = f"An account holds {p_s} dollars earning {r_s}% simple annual interest for {t_phrase}. Find the total balance (in dollars)."
        ans_tex = tot_s
        inv = False
    elif ask == "principal":
        prompt_tex = rf"\text{{What principal (in dollars) earns }} {i_s}\text{{ dollars in simple interest at }} {r_s}\%\text{{ per year over {t_phrase}?}}"
        prompt_txt = f"What principal (in dollars) earns {i_s} dollars in simple interest at {r_s}% per year over {t_phrase}?"
        ans_tex = p_s
        inv = True
    elif ask == "rate":
        prompt_tex = rf"\text{{A deposit of }} {p_s}\text{{ dollars earns }} {i_s}\text{{ dollars in simple interest over {t_phrase}. Find the annual interest rate (as a percent).}}"
        prompt_txt = f"A deposit of {p_s} dollars earns {i_s} dollars in simple interest over {t_phrase}. Find the annual interest rate (as a percent)."
        ans_tex = rf"{r_s}\%"
        inv = True
    else:
        prompt_tex = rf"\text{{How many years does it take for }} {p_s}\text{{ dollars to earn }} {i_s}\text{{ dollars in simple interest at }} {r_s}\%\text{{ per year?}}"
        prompt_txt = f"How many years does it take for {p_s} dollars to earn {i_s} dollars in simple interest at {r_s}% per year?"
        ans_tex = t_s
        inv = True

    if months_trap:
        builder.add_step(
            concepts=[("concept:months_to_years_conversion", "percent_applications", 1.8, 3)],
            operations=[op_decimal_arith([len(str(months)), 2], [0, 0], kind="div", node_id="op:months_to_years")],
            traps=[TRAP_INTEREST_TIME_IN_MONTHS],
        )
    builder.add_step(
        concepts=[
            ("concept:simple_interest_formula", "percent_applications", 2.3 + (0.3 if bf >= 4 else 0.0), 3),
            ("concept:word_problem_setup", "word_problem", 1.5, 2),
        ],
        operations=[op_percent_application([float(principal), float(rate)], multi_step=(ask == "total_balance" or months_trap), solve_for_base_or_rate=inv)],
    )
    return QuestionInstance(
        archetype_id="pct_simple_interest",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "kind": "simple_interest",
            "ask": ask,
            "principal": p_s,
            "rate": r_s,
            "t_years": t_s,
            "is_percent_answer": (ask == "rate"),
        },
        sub_form=f"find_{ask}",
    )


# ---------------------------------------------------------------------------
# Pack Declarations: Modifiers, Archetypes, TopicSpecs & Shift Pairs
# ---------------------------------------------------------------------------

FRACTIONS_DECIMALS_PERCENTS_MODIFIERS: tuple[ModifierDef, ...] = (
    MOD_SIGNED_NUMBERS,
    MOD_MIXED_NUMBERS,
    MOD_THREE_OPERANDS,
)

FRACTIONS_DECIMALS_PERCENTS_ARCHETYPES: tuple[QuestionArchetype, ...] = (
    QuestionArchetype(
        archetype_id="frac_simplify_and_equivalent",
        domain="fractions_decimals_percents",
        title="Simplify Fractions & Find Equivalent Numerators",
        solving_strategy="Divide numerator and denominator by their GCF, or scale to an equivalent denominator.",
        disjointness_rule="Pure equivalence/reduction of a single fraction; no arithmetic or mixed/improper conversion.",
        topics=frozenset({"pa_simplifying_fractions"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers"}),
        source_refs=(
            "prealgebra-2e:4-1:fs-id1710979",
            "prealgebra-2e:4-2:fs-id1330187",
            "elementary-algebra-2e:1-5:fs-id1170654030441",
        ),
        generator_fn=lambda i, m, r, s: _gen_frac_simplify_and_equivalent(i, m, r, s),
        verify_fn=verify_fraction_simplification_or_equivalence,
        prereq_archetypes=("num_gcf_integers",),
    ),
    QuestionArchetype(
        archetype_id="frac_convert_mixed_and_improper",
        domain="fractions_decimals_percents",
        title="Convert Between Mixed Numbers & Improper Fractions",
        solving_strategy="Rewrite an improper fraction as a reduced mixed number or vice versa.",
        disjointness_rule="Form conversion between mixed number and improper fraction without combining two operands.",
        topics=frozenset({"pa_simplifying_fractions"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers"}),
        source_refs=(
            "prealgebra-2e:4-1:fs-id1824816",
            "prealgebra-2e:4-1:fs-id2085291",
            "prealgebra-2e:4-1:fs-id1581575",
        ),
        generator_fn=_gen_frac_convert_mixed_and_improper,
        verify_fn=verify_mixed_improper_conversion,
        prereq_archetypes=("whole_long_division_quotient_remainder", "frac_simplify_and_equivalent"),
    ),
    QuestionArchetype(
        archetype_id="frac_add_like_denominators",
        domain="fractions_decimals_percents",
        title="Add Fractions with Like Denominators",
        solving_strategy="Combine numerators over a shared denominator and simplify to lowest terms.",
        disjointness_rule="Addition only with identical denominators; excludes subtraction and unlike denominators.",
        topics=frozenset({"pa_fractions_add_like"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers", "mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:4-4:fs-id2716815",
            "prealgebra-2e:4-4:fs-id2290550",
            "prealgebra-2e:4-6:fs-id1389212",
        ),
        generator_fn=lambda i, m, r, s: _gen_frac_add_sub("frac_add_like_denominators", is_add=True, unlike=False, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_reduced_fraction_arithmetic,
        prereq_archetypes=("frac_simplify_and_equivalent",),
    ),
    QuestionArchetype(
        archetype_id="frac_subtract_like_denominators",
        domain="fractions_decimals_percents",
        title="Subtract Fractions with Like Denominators",
        solving_strategy="Subtract numerators over a shared denominator and simplify to lowest terms.",
        disjointness_rule="Subtraction only with identical denominators; excludes addition and unlike denominators.",
        topics=frozenset({"pa_fractions_subtract_like"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers", "mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:4-4:fs-id2932730",
            "prealgebra-2e:4-4:fs-id1525903",
            "prealgebra-2e:4-6:fs-id1984707",
        ),
        generator_fn=lambda i, m, r, s: _gen_frac_add_sub("frac_subtract_like_denominators", is_add=False, unlike=False, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_reduced_fraction_arithmetic,
        prereq_archetypes=("frac_simplify_and_equivalent",),
        coreq_archetypes=("frac_add_like_denominators",),
    ),
    QuestionArchetype(
        archetype_id="frac_add_unlike_denominators",
        domain="fractions_decimals_percents",
        title="Add Fractions with Unlike Denominators",
        solving_strategy="Find the least common denominator, convert to equivalent fractions, add, and reduce.",
        disjointness_rule="Addition only requiring an LCD for distinct denominators; excludes like denominators.",
        topics=frozenset({"pa_fractions_add_unlike"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers", "mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:4-5:fs-id2376018",
            "prealgebra-2e:4-5:fs-id1851766",
            "prealgebra-2e:4-6:fs-id2670691",
        ),
        generator_fn=lambda i, m, r, s: _gen_frac_add_sub("frac_add_unlike_denominators", is_add=True, unlike=True, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_reduced_fraction_arithmetic,
        prereq_archetypes=("frac_add_like_denominators", "num_lcm_integers"),
    ),
    QuestionArchetype(
        archetype_id="frac_subtract_unlike_denominators",
        domain="fractions_decimals_percents",
        title="Subtract Fractions with Unlike Denominators",
        solving_strategy="Find the least common denominator, convert to equivalent fractions, subtract, and reduce.",
        disjointness_rule="Subtraction only requiring an LCD for distinct denominators; excludes like denominators.",
        topics=frozenset({"pa_fractions_subtract_unlike"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers", "mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:4-5:fs-id1457880",
            "prealgebra-2e:4-5:fs-id2668537",
            "prealgebra-2e:4-6:fs-id1525903",
        ),
        generator_fn=lambda i, m, r, s: _gen_frac_add_sub("frac_subtract_unlike_denominators", is_add=False, unlike=True, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_reduced_fraction_arithmetic,
        prereq_archetypes=("frac_subtract_like_denominators", "num_lcm_integers"),
        coreq_archetypes=("frac_add_unlike_denominators",),
    ),
    QuestionArchetype(
        archetype_id="frac_multiply",
        domain="fractions_decimals_percents",
        title="Multiply Fractions & Mixed Numbers",
        solving_strategy="Multiply numerators and denominators (converting mixed numbers first) and cross-reduce.",
        disjointness_rule="Fraction/mixed-number multiplication only; excludes division and geometric models.",
        topics=frozenset({"pa_fractions_multiply"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers", "mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:4-2:fs-id1863495",
            "prealgebra-2e:4-2:fs-id1460940",
            "prealgebra-2e:4-3:fs-id2484501",
        ),
        generator_fn=_gen_frac_multiply,
        verify_fn=verify_reduced_fraction_arithmetic,
        prereq_archetypes=("frac_simplify_and_equivalent",),
    ),
    QuestionArchetype(
        archetype_id="frac_divide",
        domain="fractions_decimals_percents",
        title="Divide Fractions & Mixed Numbers",
        solving_strategy="Multiply the dividend by the reciprocal of the divisor and simplify to lowest terms.",
        disjointness_rule="Direct symbolic fraction/mixed-number division only; excludes word problems and complex fractions.",
        topics=frozenset({"g6_dividing_fractions", "pa_fractions_divide"}),
        required_skills=frozenset({"fractions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:4-2:fs-id2961464",
            "prealgebra-2e:4-3:fs-id1516809",
            "intermediate-algebra-2e:1-3:fs-id1167836356409",
        ),
        generator_fn=_gen_frac_divide,
        verify_fn=verify_reduced_fraction_arithmetic,
        prereq_archetypes=("frac_multiply", "arith_equal_groups_how_many_groups"),
    ),
    QuestionArchetype(
        archetype_id="frac_part_of_whole_comparison",
        domain="fractions_decimals_percents",
        title="What Fraction of a Whole & Equal-Groups Division",
        solving_strategy="Model part-of-whole ratios and equal-serving division contexts using fractions.",
        disjointness_rule="Contextual part-of-whole ratio or equal-serving division word problem; no geometric area/volume.",
        topics=frozenset({"g6_what_fraction_of_a_whole", "g6_dividing_fractions"}),
        required_skills=frozenset({"fractions", "word_problem"}),
        compatible_modifiers=frozenset({"mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:4-2:fs-id1340751",
            "prealgebra-2e:4-2:fs-id2269244",
            "CCSS:6.NS.A.1",
        ),
        generator_fn=_gen_frac_part_of_whole_comparison,
        verify_fn=verify_fraction_word_or_geometry,
        prereq_archetypes=("arith_equal_groups_amount_per_group", "frac_multiply"),
    ),
    QuestionArchetype(
        archetype_id="frac_simplify_complex_numeric",
        domain="fractions_decimals_percents",
        title="Simplify Numeric Complex Fractions",
        solving_strategy="Combine numerator and denominator expressions if needed, then divide the outer fraction.",
        disjointness_rule="Stacked numerator/denominator complex fraction bar; no algebraic variables.",
        topics=frozenset({"pa_complex_fractions", "pa_fractions_divide"}),
        required_skills=frozenset({"fractions", "complex_fractions", "order_of_operations"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:4-3:fs-id1357286",
            "prealgebra-2e:4-3:fs-id4126359",
            "intermediate-algebra-2e:1-3:fs-id1167829750481",
        ),
        generator_fn=_gen_frac_simplify_complex_numeric,
        verify_fn=verify_reduced_fraction_arithmetic,
        prereq_archetypes=("frac_add_unlike_denominators", "frac_divide", "expr_order_of_operations_numeric"),
    ),
    QuestionArchetype(
        archetype_id="frac_geometry_rectangle_area",
        domain="fractions_decimals_percents",
        title="Rectangles with Fractional Side Lengths",
        solving_strategy="Find area, perimeter, or a missing side of a rectangle with fractional dimensions.",
        disjointness_rule="Rectangle area, perimeter, or missing side with fractional edges and SVG diagram.",
        topics=frozenset({"g6_rectangles_with_fraction_side_lengths"}),
        required_skills=frozenset({"fractions", "geometry_area_volume"}),
        compatible_modifiers=frozenset({"mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:9-4:fs-id1498031",
            "prealgebra-2e:9-4:fs-id1171505622642",
            "CCSS:6.G.A.1",
        ),
        generator_fn=_gen_frac_geometry_rectangle_area,
        verify_fn=verify_fraction_word_or_geometry,
        prereq_archetypes=("frac_multiply",),
    ),
    QuestionArchetype(
        archetype_id="frac_geometry_triangle_area",
        domain="fractions_decimals_percents",
        title="Triangles with Fractional Side Lengths",
        solving_strategy="Apply A = (1/2)bh to find the area or a missing dimension of a right triangle.",
        disjointness_rule="Right-triangle area or missing dimension with fractional edges and SVG diagram.",
        topics=frozenset({"g6_triangles_with_fraction_side_lengths"}),
        required_skills=frozenset({"fractions", "geometry_area_volume"}),
        compatible_modifiers=frozenset({"mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:9-4:fs-id1772767",
            "prealgebra-2e:9-4:fs-id1171505623563",
            "CCSS:6.G.A.1",
        ),
        generator_fn=_gen_frac_geometry_triangle_area,
        verify_fn=verify_fraction_word_or_geometry,
        prereq_archetypes=("frac_geometry_rectangle_area",),
    ),
    QuestionArchetype(
        archetype_id="frac_geometry_prism_volume",
        domain="fractions_decimals_percents",
        title="Right Rectangular Prisms with Fractional Edges",
        solving_strategy="Compute volume, missing edge length, or unit-cube packing count for fractional prisms.",
        disjointness_rule="Right rectangular prism volume, missing edge, or unit-cube packing with fractional edges and SVG.",
        topics=frozenset({"g6_right_rectangular_prisms_with_fraction_side_lengths"}),
        required_skills=frozenset({"fractions", "geometry_area_volume"}),
        compatible_modifiers=frozenset({"mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:9-6:fs-id1924768",
            "CCSS:6.G.A.2",
        ),
        generator_fn=_gen_frac_geometry_prism_volume,
        verify_fn=verify_fraction_word_or_geometry,
        prereq_archetypes=("frac_geometry_rectangle_area",),
    ),
    QuestionArchetype(
        archetype_id="dec_place_value_and_rounding",
        domain="fractions_decimals_percents",
        title="Decimal Place Value, Naming, Ordering & Rounding",
        solving_strategy="Identify digits by place, convert words to decimals, compare decimals, and round.",
        disjointness_rule="Decimal place naming, word-to-decimal, ordering, or rounding; no binary arithmetic.",
        topics=frozenset({"pa_naming_decimal_places_and_rounding"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset({"mod_signed_numbers"}),
        source_refs=(
            "prealgebra-2e:5-1:fs-id3399354",
            "prealgebra-2e:5-1:fs-id1567354",
            "intermediate-algebra-2e:1-4:fs-id1167836309901",
        ),
        generator_fn=_gen_dec_place_value_and_rounding,
        verify_fn=verify_decimal_place_value_or_rounding,
        prereq_archetypes=("whole_place_value_and_rounding",),
    ),
    QuestionArchetype(
        archetype_id="dec_add",
        domain="fractions_decimals_percents",
        title="Add Decimals",
        solving_strategy="Align decimal points (including ragged decimal lengths) and add exactly.",
        disjointness_rule="Symbolic decimal addition without diagram stimulus.",
        topics=frozenset({"g6_decimal_addition"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset({"mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:5-2:fs-id1224422",
            "prealgebra-2e:5-2:fs-id1932244",
            "elementary-algebra-2e:1-7:fs-id1170654942217",
        ),
        generator_fn=lambda i, m, r, s: _gen_dec_add_sub("dec_add", is_add=True, with_diagram=False, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("whole_place_value_and_rounding",),
    ),
    QuestionArchetype(
        archetype_id="dec_subtract",
        domain="fractions_decimals_percents",
        title="Subtract Decimals",
        solving_strategy="Align decimal points, pad trailing zeros where needed, and subtract with regrouping.",
        disjointness_rule="Symbolic decimal subtraction without diagram stimulus.",
        topics=frozenset({"g6_decimal_subtraction"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset({"mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:5-2:fs-id1198588",
            "prealgebra-2e:5-2:fs-id2924948",
            "elementary-algebra-2e:1-7:fs-id1170655197222",
        ),
        generator_fn=lambda i, m, r, s: _gen_dec_add_sub("dec_subtract", is_add=False, with_diagram=False, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("whole_place_value_and_rounding",),
        coreq_archetypes=("dec_add",),
    ),
    QuestionArchetype(
        archetype_id="dec_add_visual_model",
        domain="fractions_decimals_percents",
        title="Add Decimals with Place-Value & Grid Diagrams",
        solving_strategy="Interpret a place-value column chart or hundredths grid to add decimals.",
        disjointness_rule="Decimal addition paired with a place-value chart or hundredths-grid SVG diagram.",
        topics=frozenset({"g6_decimal_addition_with_diagrams"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-2:fs-id1932244",
            "CCSS:6.NS.B.3",
        ),
        generator_fn=lambda i, m, r, s: _gen_dec_add_sub("dec_add_visual_model", is_add=True, with_diagram=True, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("whole_word_and_standard_form",),
        coreq_archetypes=("dec_add",),
    ),
    QuestionArchetype(
        archetype_id="dec_subtract_visual_model",
        domain="fractions_decimals_percents",
        title="Subtract Decimals with Place-Value & Grid Diagrams",
        solving_strategy="Interpret a place-value column chart or hundredths grid to subtract decimals.",
        disjointness_rule="Decimal subtraction paired with a place-value chart or hundredths-grid SVG diagram.",
        topics=frozenset({"g6_decimal_subtraction_with_diagrams"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-2:fs-id1198588",
            "CCSS:6.NS.B.3",
        ),
        generator_fn=lambda i, m, r, s: _gen_dec_add_sub("dec_subtract_visual_model", is_add=False, with_diagram=True, intensity=i, modifiers=m, rng=r, settings=s),
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("whole_word_and_standard_form",),
        coreq_archetypes=("dec_subtract",),
    ),
    QuestionArchetype(
        archetype_id="dec_multiply",
        domain="fractions_decimals_percents",
        title="Multiply Decimals",
        solving_strategy="Multiply integer mantissas and place the decimal point by summing factor decimal places.",
        disjointness_rule="Standard decimal multiplication without area diagram or explicit fraction rewriting.",
        topics=frozenset({"g6_decimal_multiplication"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset({"mod_three_operands"}),
        source_refs=(
            "prealgebra-2e:5-2:fs-id2161854",
            "prealgebra-2e:5-2:fs-id1256088",
            "prealgebra-2e:5-2:fs-id1862797",
        ),
        generator_fn=_gen_dec_multiply,
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("dec_add", "dec_subtract"),
    ),
    QuestionArchetype(
        archetype_id="dec_multiply_area_model",
        domain="fractions_decimals_percents",
        title="Multiply Decimals Using Area Models",
        solving_strategy="Decompose factors along a partitioned rectangle, compute partial products, and sum.",
        disjointness_rule="Decimal multiplication paired with a partitioned rectangle area-model SVG diagram.",
        topics=frozenset({"g6_decimal_multiplication_with_area_diagrams"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-2:fs-id2161854",
            "CCSS:6.NS.B.3",
        ),
        generator_fn=_gen_dec_multiply_area_model,
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("prop_distributive_numeric_area_model",),
        coreq_archetypes=("dec_multiply",),
    ),
    QuestionArchetype(
        archetype_id="dec_multiply_via_equivalent_fractions",
        domain="fractions_decimals_percents",
        title="Multiply Decimals via Equivalent Fractions",
        solving_strategy="Rewrite decimal factors over powers of 10, multiply fractions, and convert back.",
        disjointness_rule="Explicitly converts decimal factors over powers of 10 before multiplying.",
        topics=frozenset({"g6_decimal_multiplication_with_equivalent_fractions"}),
        required_skills=frozenset({"decimals", "fractions"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-1:fs-id1906106",
            "prealgebra-2e:5-2:fs-id1256088",
            "CCSS:6.NS.B.3",
        ),
        generator_fn=_gen_dec_multiply_via_equivalent_fractions,
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("frac_multiply", "dec_multiply"),
    ),
    QuestionArchetype(
        archetype_id="dec_divide_by_whole_number",
        domain="fractions_decimals_percents",
        title="Divide Decimals by Whole Numbers",
        solving_strategy="Perform exact long division while bringing the decimal point straight up into the quotient.",
        disjointness_rule="Decimal dividend divided by whole-number divisor (no decimal shift needed).",
        topics=frozenset({"g6_dividing_decimals_by_whole_numbers"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-2:fs-id2262154",
            "prealgebra-2e:5-2:fs-id1732964",
        ),
        generator_fn=_gen_dec_divide_by_whole_number,
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("whole_long_division_quotient_remainder", "dec_multiply"),
    ),
    QuestionArchetype(
        archetype_id="dec_divide_whole_by_decimal",
        domain="fractions_decimals_percents",
        title="Divide Whole Numbers by Decimals",
        solving_strategy="Multiply dividend and divisor by a power of 10 to clear the decimal divisor, then divide.",
        disjointness_rule="Whole-number dividend divided by decimal divisor requiring power-of-10 shift.",
        topics=frozenset({"g6_dividing_whole_numbers_by_decimals"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-2:fs-id1808573",
            "CCSS:6.NS.B.3",
        ),
        generator_fn=_gen_dec_divide_whole_by_decimal,
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("dec_divide_by_whole_number",),
    ),
    QuestionArchetype(
        archetype_id="dec_divide_decimal_by_decimal",
        domain="fractions_decimals_percents",
        title="Divide Decimals by Decimals",
        solving_strategy="Shift decimal points in both divisor and dividend by the same power of 10 and divide.",
        disjointness_rule="Decimal dividend divided by decimal divisor requiring shift in both operands.",
        topics=frozenset({"g6_dividing_decimals_by_decimals"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-2:fs-id2671573",
            "prealgebra-2e:5-2:fs-id1405387",
            "elementary-algebra-2e:1-7:fs-id1170655120809",
        ),
        generator_fn=_gen_dec_divide_decimal_by_decimal,
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("dec_divide_whole_by_decimal",),
    ),
    QuestionArchetype(
        archetype_id="dec_divide_wholes_to_decimal",
        domain="fractions_decimals_percents",
        title="Divide Whole Numbers Yielding Terminating Decimals",
        solving_strategy="Extend whole-number division past the decimal point with trailing zeros to exact completion.",
        disjointness_rule="Whole-number dividend and divisor producing an exact terminating decimal quotient.",
        topics=frozenset({"g6_dividing_whole_numbers_that_result_in_decimals"}),
        required_skills=frozenset({"decimals"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-3:fs-id1785989",
            "CCSS:6.NS.B.3",
        ),
        generator_fn=_gen_dec_divide_wholes_to_decimal,
        verify_fn=verify_exact_decimal_arithmetic,
        prereq_archetypes=("dec_divide_by_whole_number",),
    ),
    QuestionArchetype(
        archetype_id="conv_fraction_and_decimal",
        domain="fractions_decimals_percents",
        title="Convert & Order Fractions and Decimals",
        solving_strategy="Convert terminating, repeating, and rounded fractions to decimals, decimals to fractions, and compare.",
        disjointness_rule="Direct conversion/comparison between fractions and decimals (terminating, repeating, or rounded); no percents.",
        topics=frozenset({"pa_converting_fractions_and_decimals"}),
        required_skills=frozenset({"fractions", "decimals"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:5-1:fs-id1906106",
            "prealgebra-2e:5-3:fs-id1785989",
            "prealgebra-2e:5-3:fs-id2716698",
        ),
        generator_fn=_gen_conv_fraction_and_decimal,
        verify_fn=verify_fraction_decimal_conversion,
        prereq_archetypes=("dec_divide_wholes_to_decimal", "frac_simplify_and_equivalent", "dec_place_value_and_rounding"),
    ),
    QuestionArchetype(
        archetype_id="conv_percent_fraction_decimal",
        domain="fractions_decimals_percents",
        title="Convert Between Percents, Fractions & Decimals",
        solving_strategy="Translate fluently across percent, decimal, and reduced fraction representations.",
        disjointness_rule="Symbolic conversion across percent, decimal, and fraction representations; no visual grid or word problem.",
        topics=frozenset({"g6_relating_percents_fractions_and_decimals", "pa_fractions_decimals_and_percents"}),
        required_skills=frozenset({"percents", "decimals"}),
        compatible_modifiers=frozenset({"mod_mixed_numbers"}),
        source_refs=(
            "prealgebra-2e:6-1:fs-id1369508",
            "prealgebra-2e:6-1:fs-id1358120",
            "prealgebra-2e:6-1:fs-id1166498435106",
        ),
        generator_fn=_gen_conv_percent_fraction_decimal,
        verify_fn=verify_percent_conversion_or_model,
        prereq_archetypes=("conv_fraction_and_decimal",),
    ),
    QuestionArchetype(
        archetype_id="pct_visual_grid_and_bar_model",
        domain="fractions_decimals_percents",
        title="Percent Visual Grid, Bar & Circle Models",
        solving_strategy="Read or apply percents using 100-grids, custom rectangular grids, percent bars, and circles.",
        disjointness_rule="Percent interpretation or shading on 100-grid, custom grid, bar, or circle SVG model.",
        topics=frozenset({"g6_introduction_to_percents", "g6_solving_percent_problems_with_diagrams"}),
        required_skills=frozenset({"percents"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-1:fs-id1485914",
            "CCSS:6.RP.A.3c",
        ),
        generator_fn=_gen_pct_visual_grid_and_bar_model,
        verify_fn=verify_percent_conversion_or_model,
        prereq_archetypes=("conv_percent_fraction_decimal",),
    ),
    QuestionArchetype(
        archetype_id="pct_via_equivalent_fractions",
        domain="fractions_decimals_percents",
        title="Find Percents via Equivalent Fractions",
        solving_strategy="Scale or reduce a fraction to denominator 100 to read its exact percent value.",
        disjointness_rule="Fraction-to-percent conversion explicitly using an equivalent fraction out of 100.",
        topics=frozenset({"g6_introduction_to_percents", "g6_finding_percents_with_equivalent_fractions"}),
        required_skills=frozenset({"percents", "fractions"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-1:fs-id1485914",
            "prealgebra-2e:6-1:fs-id1166498435106",
            "CCSS:6.RP.A.3c",
        ),
        generator_fn=_gen_pct_via_equivalent_fractions,
        verify_fn=verify_percent_conversion_or_model,
        prereq_archetypes=("frac_simplify_and_equivalent", "pct_visual_grid_and_bar_model"),
    ),
    QuestionArchetype(
        archetype_id="pct_basic_equation_part_rate_base",
        domain="fractions_decimals_percents",
        title="Basic Percent Equation (Part, Rate & Base)",
        solving_strategy="Translate part = (rate/100) * base to solve for the unknown part, percent rate, or whole.",
        disjointness_rule="Direct numeric part = (rate/100)*base equation without change, retail, or interest context.",
        topics=frozenset({"g6_solving_percent_problems_with_formulas", "percents", "percent_word_problems"}),
        required_skills=frozenset({"percents"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-2:fs-id1166490756880",
            "prealgebra-2e:6-2:fs-id1492772",
            "prealgebra-2e:6-2:fs-id1166495279525",
        ),
        generator_fn=_gen_pct_basic_equation_part_rate_base,
        verify_fn=verify_percent_application,
        prereq_archetypes=("conv_percent_fraction_decimal", "pct_via_equivalent_fractions"),
    ),
    QuestionArchetype(
        archetype_id="pct_increase_and_decrease",
        domain="fractions_decimals_percents",
        title="Percent Increase & Decrease",
        solving_strategy="Compute percent change relative to the original value, or find a new value after a percent change.",
        disjointness_rule="Percent change relative to original value or value after percent increase/decrease.",
        topics=frozenset({"percent_of_change", "percents", "percent_word_problems"}),
        required_skills=frozenset({"percents", "percent_applications", "word_problem"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-2:fs-id1179776",
            "prealgebra-2e:6-2:fs-id1166497355603",
            "elementary-algebra-2e:3-2:fs-id1168345346735",
        ),
        generator_fn=_gen_pct_increase_and_decrease,
        verify_fn=verify_percent_application,
        prereq_archetypes=("pct_basic_equation_part_rate_base",),
    ),
    QuestionArchetype(
        archetype_id="pct_markup_discount_tax_commission",
        domain="fractions_decimals_percents",
        title="Markup, Discount, Sales Tax & Commission",
        solving_strategy="Solve single- and multi-step retail pricing and commission problems using percent rates.",
        disjointness_rule="Retail pricing, discount, markup, sales tax, or commission applications.",
        topics=frozenset({"pa_markup_discount_and_tax", "percent_word_problems"}),
        required_skills=frozenset({"percents", "percent_applications", "word_problem"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-3:fs-id1377283",
            "prealgebra-2e:6-3:fs-id1879269",
            "prealgebra-2e:6-3:fs-id1454220",
        ),
        generator_fn=_gen_pct_markup_discount_tax_commission,
        verify_fn=verify_percent_application,
        prereq_archetypes=("pct_increase_and_decrease",),
    ),
    QuestionArchetype(
        archetype_id="pct_simple_interest",
        domain="fractions_decimals_percents",
        title="Simple Interest (I = Prt)",
        solving_strategy="Apply I = Prt (converting months to years when needed) to find interest, balance, P, r, or t.",
        disjointness_rule="Simple annual interest formula I = Prt (including months-to-years conversion).",
        topics=frozenset({"percent_word_problems"}),
        required_skills=frozenset({"percents", "percent_applications", "word_problem"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-4:fs-id1166491003534",
            "prealgebra-2e:6-4:fs-id1945008",
            "elementary-algebra-2e:3-2:fs-id1168345374984",
        ),
        generator_fn=_gen_pct_simple_interest,
        verify_fn=verify_percent_application,
        prereq_archetypes=("pct_basic_equation_part_rate_base", "expr_evaluate_algebraic_substitution"),
    ),
)

# Calibrated cutoffs via `preview_archetypes.py --domain fractions_decimals_percents --calibrate`.
FRACTIONS_DECIMALS_PERCENTS_TOPIC_SPECS: tuple[TopicSpec, ...] = (
    # --- Grade 6 (l = 2, 21 topics) ---
    TopicSpec("g6_dividing_fractions", learner_stage=2, cutoffs=(6.54, 9.48, 12.1, 13.5)),
    TopicSpec("g6_what_fraction_of_a_whole", learner_stage=2, cutoffs=(8.92, 10.05, 11.19, 13.15)),
    TopicSpec("g6_rectangles_with_fraction_side_lengths", learner_stage=2, cutoffs=(3.25, 5.03, 7.25, 8.83)),
    TopicSpec("g6_triangles_with_fraction_side_lengths", learner_stage=2, cutoffs=(3.97, 4.78, 5.08, 5.95)),
    TopicSpec("g6_right_rectangular_prisms_with_fraction_side_lengths", learner_stage=2, cutoffs=(4.34, 4.65, 5.58, 7.79)),
    TopicSpec("g6_decimal_addition", learner_stage=2, cutoffs=(3.08, 4.1, 7.31, 9.91)),
    TopicSpec("g6_decimal_addition_with_diagrams", learner_stage=2, cutoffs=(4.95, 5.73, 8.48, 9.97)),
    TopicSpec("g6_decimal_subtraction", learner_stage=2, cutoffs=(3.08, 4.3, 5.51, 10.13)),
    TopicSpec("g6_decimal_subtraction_with_diagrams", learner_stage=2, cutoffs=(4.95, 5.92, 7.03, 9.97)),
    TopicSpec("g6_decimal_multiplication", learner_stage=2, cutoffs=(3.49, 4.66, 5.06, 6.32)),
    TopicSpec("g6_decimal_multiplication_with_area_diagrams", learner_stage=2, cutoffs=(3.8, 3.95, 4.52, 4.8)),
    TopicSpec("g6_decimal_multiplication_with_equivalent_fractions", learner_stage=2, cutoffs=(5.35, 6.0, 6.44, 7.55)),
    TopicSpec("g6_dividing_decimals_by_whole_numbers", learner_stage=2, cutoffs=(3.79, 4.19, 4.84, 5.62)),
    TopicSpec("g6_dividing_whole_numbers_by_decimals", learner_stage=2, cutoffs=(6.93, 7.31, 7.89, 9.05)),
    TopicSpec("g6_dividing_decimals_by_decimals", learner_stage=2, cutoffs=(7.56, 8.06, 9.43, 10.06)),
    TopicSpec("g6_dividing_whole_numbers_that_result_in_decimals", learner_stage=2, cutoffs=(3.79, 4.18, 4.41, 5.27)),
    TopicSpec("g6_introduction_to_percents", learner_stage=2, cutoffs=(2.99, 5.24, 6.48, 12.73)),
    TopicSpec("g6_finding_percents_with_equivalent_fractions", learner_stage=2, cutoffs=(4.87, 5.39, 6.16, 6.95)),
    TopicSpec(
        "g6_relating_percents_fractions_and_decimals",
        learner_stage=2,
        cutoffs=(5.6, 6.1, 6.85, 7.8),
        excluded_modifiers=frozenset({'mod_mixed_numbers'}),
    ),
    TopicSpec("g6_solving_percent_problems_with_diagrams", learner_stage=2, cutoffs=(3.04, 4.45, 12.21, 12.73)),
    TopicSpec("g6_solving_percent_problems_with_formulas", learner_stage=2, cutoffs=(6.5, 7.2, 8.2, 9.05)),
    # --- Pre-Algebra / Stage 3 (l = 3, 14 topics incl. archetype-only pa_complex_fractions) ---
    TopicSpec("pa_simplifying_fractions", learner_stage=3, cutoffs=(1.96, 3.59, 4.23, 6.48)),
    TopicSpec("pa_fractions_add_like", learner_stage=3, cutoffs=(1.82, 3.88, 5.85, 8.51)),
    TopicSpec("pa_fractions_subtract_like", learner_stage=3, cutoffs=(1.94, 4.1, 5.88, 8.51)),
    TopicSpec("pa_fractions_add_unlike", learner_stage=3, cutoffs=(4.69, 7.98, 9.52, 13.11)),
    TopicSpec("pa_fractions_subtract_unlike", learner_stage=3, cutoffs=(5.05, 7.98, 9.46, 13.11)),
    TopicSpec("pa_fractions_multiply", learner_stage=3, cutoffs=(2.18, 4.07, 6.14, 8.55)),
    TopicSpec("pa_fractions_divide", learner_stage=3, cutoffs=(4.7, 7.3, 13.0, 15.41)),
    TopicSpec("pa_complex_fractions", learner_stage=3, cutoffs=(5.19, 7.47, 13.81, 15.41)),
    TopicSpec("pa_naming_decimal_places_and_rounding", learner_stage=3, cutoffs=(1.97, 2.61, 4.03, 5.01)),
    TopicSpec("pa_converting_fractions_and_decimals", learner_stage=3, cutoffs=(2.21, 3.06, 4.11, 5.88)),
    TopicSpec("pa_fractions_decimals_and_percents", learner_stage=3, cutoffs=(3.62, 4.25, 7.5, 8.6)),
    TopicSpec("pa_markup_discount_and_tax", learner_stage=3, cutoffs=(4.64, 5.05, 8.6, 12.31)),
    TopicSpec("percents", learner_stage=3, cutoffs=(4.45, 5.2, 9.5, 13.4)),
    TopicSpec("percent_of_change", learner_stage=3, cutoffs=(4.44, 5.05, 8.7, 13.4)),
    # --- Algebra 1 / Stage 4 (l = 4, 1 topic) ---
    TopicSpec(
        "percent_word_problems",
        learner_stage=4,
        cutoffs=(5.91, 6.64, 9.9, 11.04),
        prompt_branching_factor=4,
    ),
)

FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK = DomainPack(
    domain="fractions_decimals_percents",
    title="Fractions, Decimals & Percents",
    modifiers=FRACTIONS_DECIMALS_PERCENTS_MODIFIERS,
    archetypes=FRACTIONS_DECIMALS_PERCENTS_ARCHETYPES,
    topic_specs=FRACTIONS_DECIMALS_PERCENTS_TOPIC_SPECS,
    shift_pairs=(
        CrossTopicShiftPair(
            early_topic_id="g6_dividing_fractions",
            late_topic_id="pa_fractions_divide",
            archetype_id="frac_divide",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_relating_percents_fractions_and_decimals",
            late_topic_id="pa_fractions_decimals_and_percents",
            archetype_id="conv_percent_fraction_decimal",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_solving_percent_problems_with_formulas",
            late_topic_id="percents",
            archetype_id="pct_basic_equation_part_rate_base",
        ),
        CrossTopicShiftPair(
            early_topic_id="percent_of_change",
            late_topic_id="percent_word_problems",
            archetype_id="pct_increase_and_decrease",
        ),
        CrossTopicShiftPair(
            early_topic_id="pa_markup_discount_and_tax",
            late_topic_id="percent_word_problems",
            archetype_id="pct_markup_discount_tax_commission",
        ),
    ),
    mined_sections=(
        "prealgebra-2e:4-1",
        "prealgebra-2e:4-2",
        "prealgebra-2e:4-3",
        "prealgebra-2e:4-4",
        "prealgebra-2e:4-5",
        "prealgebra-2e:4-6",
        "prealgebra-2e:5-1",
        "prealgebra-2e:5-2",
        "prealgebra-2e:5-3",
        "prealgebra-2e:6-1",
        "prealgebra-2e:6-2",
        "prealgebra-2e:6-3",
        "prealgebra-2e:6-4",
        "prealgebra-2e:9-4",
        "prealgebra-2e:9-6",
        "elementary-algebra-2e:1-5",
        "elementary-algebra-2e:1-6",
        "elementary-algebra-2e:1-7",
        "elementary-algebra-2e:3-2",
        "intermediate-algebra-2e:1-3",
        "intermediate-algebra-2e:1-4",
    ),
    deferred_textbook_objectives=(
        "Fraction models using fraction tiles / counters (Prealgebra §4.1–§4.5) and reading decimals off shaded money coins (Prealgebra §5.1) — numeric equivalence and Grade 6 SVG grids/bars cover visual foundations.",
        "Algebraic variable fractions and variable complex fractions (Prealgebra §4.2–§4.5, Elem. Alg. §1.5, Int. Alg. §1.3) — belong to polynomials_and_rationals / arithmetic_and_expressions.",
        "Decimal equations, proportions, circle circumference/area with pi, and mixture/investment systems (Prealgebra §5.4–§5.6, §6.5, §9.4, Elem. Alg. §1.6–§1.7, §3.2) — belong to linear_equations_inequalities, ratios_proportions_rates, geometry, and systems_and_matrices.",
        "Non-terminating decimal long-division rounding problems without exact fraction context (Prealgebra §5.2–§5.3) — exact terminating decimals and repeating overbar forms are prioritized.",
    ),
)


def register_fractions_decimals_percents_archetypes(
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> None:
    """Register the Fractions, Decimals & Percents DomainPack (3 modifiers, 33 archetypes, 36 TopicSpecs)."""
    registry.register_domain_pack(FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK)
