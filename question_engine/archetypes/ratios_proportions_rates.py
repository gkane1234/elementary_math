"""Domain #5: Ratios, Proportions, Rates & Variation (Grade 6 -> Precalculus).

Implements 3 shared orthogonal modifiers (``mod_signed_numbers``,
``mod_fractional_or_decimal_quantities``, ``mod_root_power_variation``),
22 course-agnostic atomic ``QuestionArchetype`` units backed by 16 mined
OpenStax sections across all 5 curriculum textbooks and 5 Grade 6 CCSS
``6.RP.*`` standards, 20 calibrated ``TopicSpec`` mappings (18 catalog topics
+ 2 archetype-only OpenStax topics: ``pa_systems_of_measurement`` and
``pc_joint_and_combined_variation``, all ``default_live=False``), and 6
``CrossTopicShiftPair`` checks.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import math
import random
from typing import Any

from question_engine.diagrams.builders import similar_figures_pair_figure
from question_engine.diagrams.grade6_figures import (
    comparing_rates_double_number_lines_svg,
    double_number_line_svg,
    tape_svg,
)

from .formatting import clamp_intensity, pick_var, pick_var_pair
from .primitives import (
    MOD_FRACTIONAL_OR_DECIMAL_QUANTITIES,
    MOD_ROOT_POWER_VARIATION,
    MOD_SIGNED_NUMBERS,
    NodeSpec,
    TRAP_ADDITIVE_RATIO_SCALING,
    TRAP_DIRECT_VS_INVERSE_CONFUSION,
    TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN,
    TRAP_PART_TO_PART_VS_WHOLE,
    TRAP_RATE_RECIPROCAL_DIRECTION,
    TRAP_RATIO_ORDER_REVERSAL,
    TRAP_SIMILAR_CORRESPONDENCE_MISMATCH,
    TRAP_UNIT_FACTOR_INVERTED,
    op_cross_multiply_proportion,
    op_decimal_arith,
    op_integer_arith,
    op_power_root,
    op_ratio_scale_or_reduce,
    op_unit_factor_chain,
    op_variation_k_solve_eval,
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
    verify_proportion_or_similar_figures,
    verify_rate_or_unit_conversion,
    verify_ratio_or_part_whole,
    verify_uniform_motion,
    verify_variation_instance,
)

# ---------------------------------------------------------------------------
# Pure-Python exact formatting helpers (zero SymPy simplify, zero literal $)
# ---------------------------------------------------------------------------


def _f_str(f: Fraction) -> str:
    return f"{f.numerator}/{f.denominator}"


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


def _fmt_dec(val: Decimal) -> str:
    if val == 0:
        return "0"
    s = format(val.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _fmt_exact_dec_or_frac(f: Fraction) -> tuple[str, str]:
    """Format terminating decimals cleanly as decimals, else as reduced fractions."""
    d = f.denominator
    while d % 2 == 0:
        d //= 2
    while d % 5 == 0:
        d //= 5
    if d == 1:
        s = _fmt_dec(Decimal(f.numerator) / Decimal(f.denominator))
        return s, s
    return _fmt_frac_tex(f), _fmt_frac_plain(f)


def _fmt_money_dec(f: Fraction) -> str:
    val = (Decimal(f.numerator) / Decimal(f.denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return _fmt_dec(val)


def _fmt_linear_coeff_tex(k: Fraction, var: str) -> str:
    if k == 1:
        return var
    if k == -1:
        return f"-{var}"
    return f"{_fmt_frac_tex(k)} {var}"


def _fmt_lin_expr_tex(a: int, var: str, b: int) -> str:
    if a == 1:
        lead = var
    elif a == -1:
        lead = f"-{var}"
    else:
        lead = f"{a} {var}"
    if b == 0:
        return lead
    if b > 0:
        return f"{lead} + {b}"
    return f"{lead} - {-b}"


def _fmt_lin_expr_plain(a: int, var: str, b: int) -> str:
    lead = var if a == 1 else (f"-{var}" if a == -1 else f"{a}{var}")
    if b == 0:
        return lead
    if b > 0:
        return f"{lead} + {b}"
    return f"{lead} - {-b}"


def _make_coprime_pair(rng: random.Random, lo: int, hi: int) -> tuple[int, int]:
    for _ in range(50):
        a = rng.randint(lo, hi)
        b = rng.randint(lo, hi)
        if a != b and math.gcd(a, b) == 1:
            return a, b
    return lo, lo + 1


# ---------------------------------------------------------------------------
# 1. ratio_write_and_simplify
# ---------------------------------------------------------------------------

_RATIO_UNIT_PAIRS = (
    ("inches", "foot", "feet", 12),
    ("minutes", "hour", "hours", 60),
    ("ounces", "pound", "pounds", 16),
    ("centimeters", "meter", "meters", 100),
    ("feet", "yard", "yards", 3),
    ("days", "week", "weeks", 7),
)


def _gen_ratio_write_and_simplify(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    out_mode = rng.choice(["colon_ratio", "fraction_ratio"])
    form_word = "a simplified colon ratio (a:b)" if out_mode == "colon_ratio" else "a fraction in simplest form"
    traps: list[NodeSpec] = []

    if has_frac_dec or frac >= 0.72:
        non_int = has_frac_dec or rng.random() < 0.65
        if non_int:
            if rng.random() < 0.5:
                # Decimal ratio: (a*k)/10 to (b*k)/10
                p, q = _make_coprime_pair(rng, 2, 11)
                k = rng.choice([2, 3, 4, 6, 7, 8, 9])
                scale = rng.choice([10, 100])
                a_f = Fraction(p * k, scale)
                b_f = Fraction(q * k, scale)
                a_s = _fmt_dec(Decimal(a_f.numerator) / Decimal(a_f.denominator))
                b_s = _fmt_dec(Decimal(b_f.numerator) / Decimal(b_f.denominator))
                prompt_tex = rf"\text{{Write the ratio of }} {a_s}\text{{ to }} {b_s}\text{{ as {form_word}.}}"
                prompt_txt = f"Write the ratio of {a_s} to {b_s} as {form_word}."
                sub_form = "decimal_terms"
            else:
                d1, d2 = rng.choice([(2, 4), (3, 6), (4, 8), (2, 3), (3, 4), (4, 5)])
                a_f = Fraction(rng.randint(1, 3) * d1 + rng.randint(1, d1 - 1), d1)
                b_f = Fraction(rng.randint(1, 3) * d2 + rng.randint(1, d2 - 1), d2)
                prompt_tex = (
                    rf"\text{{Write the ratio of }} {_fmt_frac_tex(a_f, mixed=True)}\text{{ to }} "
                    rf"{_fmt_frac_tex(b_f, mixed=True)}\text{{ as {form_word}.}}"
                )
                prompt_txt = (
                    f"Write the ratio of {_fmt_frac_plain(a_f, mixed=True)} to "
                    f"{_fmt_frac_plain(b_f, mixed=True)} as {form_word}."
                )
                sub_form = "mixed_terms"
            red = a_f / b_f
            builder.add_step(
                concepts=[("concept:ratio_clear_decimals_or_fractions", "ratios_proportions", 2.1, 2)],
                operations=[op_ratio_scale_or_reduce([float(a_f) * 10, float(b_f) * 10], scale_factor=10, non_integer_terms=True)],
            )
            num_str, den_str = _f_str(a_f), _f_str(b_f)
        else:
            sm_u, lg_sg, lg_pl, factor = rng.choice(_RATIO_UNIT_PAIRS)
            lg_cnt = rng.randint(1, 3)
            sm_cnt = rng.randint(2, lg_cnt * factor - 1)
            lg_word = lg_sg if lg_cnt == 1 else lg_pl
            if rng.random() < 0.5:
                a_f, b_f = Fraction(sm_cnt, 1), Fraction(lg_cnt * factor, 1)
                prompt_tex = rf"\text{{Convert to the same unit and write the ratio of }} {sm_cnt}\text{{ {sm_u} to }} {lg_cnt}\text{{ {lg_word} as {form_word}.}}"
                prompt_txt = f"Convert to the same unit and write the ratio of {sm_cnt} {sm_u} to {lg_cnt} {lg_word} as {form_word}."
            else:
                a_f, b_f = Fraction(lg_cnt * factor, 1), Fraction(sm_cnt, 1)
                prompt_tex = rf"\text{{Convert to the same unit and write the ratio of }} {lg_cnt}\text{{ {lg_word} to }} {sm_cnt}\text{{ {sm_u} as {form_word}.}}"
                prompt_txt = f"Convert to the same unit and write the ratio of {lg_cnt} {lg_word} to {sm_cnt} {sm_u} as {form_word}."
            red = a_f / b_f
            sub_form = "unit_aligned"
            builder.add_step(
                concepts=[("concept:unit_align_before_ratio", "ratios_proportions", 2.0, 2)],
                operations=[
                    op_unit_factor_chain(1, [factor], node_id="op:align_ratio_unit"),
                    op_ratio_scale_or_reduce([int(a_f), int(b_f)], scale_factor=math.gcd(int(a_f), int(b_f))),
                ],
                traps=[TRAP_UNIT_FACTOR_INVERTED],
            )
            num_str, den_str = _f_str(a_f), _f_str(b_f)
    elif frac < 0.35:
        p, q = _make_coprime_pair(rng, 2, 7)
        k = rng.randint(2, 5)
        a_i, b_i = p * k, q * k
        red = Fraction(p, q)
        num_str, den_str = str(a_i), str(b_i)
        prompt_tex = rf"\text{{Write the ratio of }} {a_i}\text{{ to }} {b_i}\text{{ as {form_word}.}}"
        prompt_txt = f"Write the ratio of {a_i} to {b_i} as {form_word}."
        sub_form = "whole_reduce"
        builder.add_step(
            concepts=[("concept:ratio_simplify_gcf", "ratios_proportions", 1.7, 2)],
            operations=[op_ratio_scale_or_reduce([a_i, b_i], scale_factor=k)],
        )
    else:
        p, q = _make_coprime_pair(rng, 2, 13)
        k = rng.randint(4, 11)
        a_i, b_i = p * k, q * k
        red = Fraction(p, q)
        num_str, den_str = str(a_i), str(b_i)
        noun_a, noun_b = rng.choice([("apples", "oranges"), ("boys", "girls"), ("blue marbles", "red marbles"), ("cats", "dogs"), ("sedans", "trucks")])
        # Reverse order in sentence to test TRAP_RATIO_ORDER_REVERSAL
        prompt_tex = rf"\text{{A bin has }} {b_i}\text{{ {noun_b} and }} {a_i}\text{{ {noun_a}. Write the ratio of {noun_a} to {noun_b} as {form_word}.}}"
        prompt_txt = f"A bin has {b_i} {noun_b} and {a_i} {noun_a}. Write the ratio of {noun_a} to {noun_b} as {form_word}."
        sub_form = "verbal_reversed_order"
        traps.append(TRAP_RATIO_ORDER_REVERSAL)
        builder.add_step(
            concepts=[("concept:ratio_simplify_gcf", "ratios_proportions", 1.9, 2)],
            operations=[op_ratio_scale_or_reduce([a_i, b_i], scale_factor=k)],
            traps=traps,
        )

    ans_tex = f"{red.numerator}:{red.denominator}" if out_mode == "colon_ratio" else _fmt_frac_tex(red, mixed=False)
    return QuestionInstance(
        archetype_id="ratio_write_and_simplify",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": out_mode, "num": num_str, "den": den_str},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 2. ratio_part_part_whole_tape_model (SVG: tape_svg)
# ---------------------------------------------------------------------------

_TAPE_CONTEXTS = (
    ("paint", "blue paint", "yellow paint", "liters"),
    ("marbles", "green marbles", "silver marbles", "marbles"),
    ("students", "band members", "choir members", "students"),
    ("trail_mix", "raisins", "almonds", "ounces"),
    ("books", "fiction books", "nonfiction books", "books"),
)


def _gen_ratio_part_part_whole_tape_model(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)
    ctx_id, part_a, part_b, unit = rng.choice(_TAPE_CONTEXTS)

    if frac < 0.35:
        a, b = _make_coprime_pair(rng, 2, 7)
        k = rng.randint(1, 4)
        ca, cb = a * k, b * k
        total = ca + cb
        ask_first = rng.random() < 0.5
        target = ca if ask_first else cb
        target_name = part_a if ask_first else part_b
        red = Fraction(target, total)
        svg = tape_svg(
            labels=[f"{ca}", f"{cb}"],
            weights=[float(ca), float(cb)],
            total=f"{total} {unit}",
            title=f"{part_a} vs {part_b}",
        )
        prompt_tex = (
            rf"\text{{A tape diagram shows }} {ca}\text{{ {part_a} and }} {cb}\text{{ {part_b}. "
            rf"What fraction (in simplest form) of the total is {target_name}?}}"
        )
        prompt_txt = (
            f"A tape diagram shows {ca} {part_a} and {cb} {part_b}. "
            f"What fraction (in simplest form) of the total is {target_name}?"
        )
        ans_tex = _fmt_frac_tex(red, mixed=False)
        knobs: dict[str, Any] = {
            "mode": "fraction_ratio",
            "num": str(target),
            "den": str(total),
            "has_diagram": True,
        }
        builder.add_step(
            concepts=[("concept:part_to_whole_ratio", "ratios_proportions", 1.8, 2)],
            operations=[op_ratio_scale_or_reduce([ca, cb, total], scale_factor=math.gcd(target, total))],
        )
        sub_form = "part_to_whole"
    elif frac < 0.72:
        a, b = _make_coprime_pair(rng, 2, 9)
        k = rng.randint(3, 12)
        total = (a + b) * k
        ask_first = rng.random() < 0.5
        ans_val = a * k if ask_first else b * k
        target_name = part_a if ask_first else part_b
        svg = tape_svg(
            labels=[f"{a}p", f"{b}p"],
            weights=[float(a), float(b)],
            total=f"{total} {unit}",
            title=f"Ratio {a}:{b}",
        )
        prompt_tex = (
            rf"\text{{The ratio of {part_a} to {part_b} is }} {a}:{b}\text{{, and the total is }} "
            rf"{total}\text{{ {unit}. How many {target_name} are there?}}"
        )
        prompt_txt = (
            f"The ratio of {part_a} to {part_b} is {a}:{b}, and the total is "
            f"{total} {unit}. How many {target_name} are there?"
        )
        ans_tex = str(ans_val)
        knobs = {"mode": "part_value", "expected": str(ans_val), "has_diagram": True}
        builder.add_step(
            concepts=[
                ("concept:part_part_whole_tape", "ratios_proportions", 2.0, 2),
                ("concept:word_problem_setup", "word_problem", 1.4, 2),
            ],
            operations=[op_ratio_scale_or_reduce([a, b, total], scale_factor=k)],
            traps=[TRAP_PART_TO_PART_VS_WHOLE],
        )
        sub_form = "ratio_and_total"
    else:
        if rng.random() < 0.5:
            a, b = _make_coprime_pair(rng, 3, 11)
            if a < b:
                a, b = b, a
            k = rng.randint(4, 15)
            diff = (a - b) * k
            total = (a + b) * k
            svg = tape_svg(
                labels=[f"{a}p", f"{b}p"],
                weights=[float(a), float(b)],
                total="? " + unit,
                title=f"Diff = {diff}",
            )
            prompt_tex = (
                rf"\text{{The ratio of {part_a} to {part_b} is }} {a}:{b}\text{{. There are }} "
                rf"{diff}\text{{ more {part_a} than {part_b}. Find the total number of {unit}.}}"
            )
            prompt_txt = (
                f"The ratio of {part_a} to {part_b} is {a}:{b}. There are "
                f"{diff} more {part_a} than {part_b}. Find the total number of {unit}."
            )
            ans_tex = str(total)
            knobs = {"mode": "part_value", "expected": str(total), "has_diagram": True}
            builder.add_step(
                concepts=[("concept:ratio_unit_value_from_diff", "ratios_proportions", 2.1, 2)],
                operations=[op_integer_arith([diff, a - b], kind="div", node_id="op:unit_part")],
                traps=[TRAP_PART_TO_PART_VS_WHOLE],
            )
            builder.add_step(
                concepts=[("concept:part_part_whole_tape", "ratios_proportions", 1.8, 2)],
                operations=[op_ratio_scale_or_reduce([a, b, total], scale_factor=k)],
            )
            sub_form = "part_difference"
        else:
            a, b, c = rng.randint(2, 6), rng.randint(2, 7), rng.randint(2, 8)
            while math.gcd(math.gcd(a, b), c) != 1:
                a += 1
            k = rng.randint(3, 12)
            total = (a + b + c) * k
            idx = rng.choice([0, 1, 2])
            label_name = ("first", "second", "third")[idx]
            ans_val = (a, b, c)[idx] * k
            svg = tape_svg(
                labels=[f"{a}p", f"{b}p", f"{c}p"],
                weights=[float(a), float(b), float(c)],
                total=f"{total} {unit}",
                title=f"Ratio {a}:{b}:{c}",
            )
            prompt_tex = (
                rf"\text{{Three quantities are in the ratio }} {a}:{b}:{c}\text{{ with a total of }} "
                rf"{total}\text{{ {unit}. Find the {label_name} quantity.}}"
            )
            prompt_txt = (
                f"Three quantities are in the ratio {a}:{b}:{c} with a total of "
                f"{total} {unit}. Find the {label_name} quantity."
            )
            ans_tex = str(ans_val)
            knobs = {"mode": "part_value", "expected": str(ans_val), "has_diagram": True}
            builder.add_step(
                concepts=[("concept:three_part_ratio_sum", "ratios_proportions", 2.2, 2)],
                operations=[op_integer_arith([a, b, c], kind="add_sub", node_id="op:sum_parts")],
            )
            builder.add_step(
                concepts=[("concept:part_part_whole_tape", "ratios_proportions", 1.8, 2)],
                operations=[op_ratio_scale_or_reduce([a, b, c, total], scale_factor=k)],
                traps=[TRAP_PART_TO_PART_VS_WHOLE],
            )
            sub_form = "three_part_ratio"

    return QuestionInstance(
        archetype_id="ratio_part_part_whole_tape_model",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        context_id=ctx_id,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "tape_ratio", "context": ctx_id}},
    )


# ---------------------------------------------------------------------------
# 3. ratio_equivalent_table_and_double_number_line (SVG: double_number_line_svg)
# ---------------------------------------------------------------------------

_DNL_PAIRS = (
    ("Flour (cups)", "Water (cups)", "cups of flour", "cups of water"),
    ("Apples", "Dollars", "apples", "dollars"),
    ("Miles", "Minutes", "miles", "minutes"),
    ("Red drops", "Blue drops", "red drops", "blue drops"),
    ("Laps", "Meters", "laps", "meters"),
)


def _gen_ratio_equivalent_table_and_double_number_line(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)
    top_lab, bot_lab, top_u, bot_u = rng.choice(_DNL_PAIRS)

    if frac < 0.35:
        a, b = _make_coprime_pair(rng, 2, 7)
        k = rng.randint(2, 5)
        a2, b2 = a * k, b * k
        ask_bot = rng.random() < 0.5
        if ask_bot:
            top_vals = [0, a, a2]
            bot_vals: list[Any] = [0, b, "?"]
            ans_val = b2
            prompt_tex = rf"\text{{On a double number line for equivalent ratios, }} {a}\text{{ {top_u} pairs with }} {b}\text{{ {bot_u}. How many {bot_u} pair with }} {a2}\text{{ {top_u}?}}"
            prompt_txt = f"On a double number line for equivalent ratios, {a} {top_u} pairs with {b} {bot_u}. How many {bot_u} pair with {a2} {top_u}?"
        else:
            top_vals = [0, a, "?"]
            bot_vals = [0, b, b2]
            ans_val = a2
            prompt_tex = rf"\text{{On a double number line for equivalent ratios, }} {a}\text{{ {top_u} pairs with }} {b}\text{{ {bot_u}. How many {top_u} pair with }} {b2}\text{{ {bot_u}?}}"
            prompt_txt = f"On a double number line for equivalent ratios, {a} {top_u} pairs with {b} {bot_u}. How many {top_u} pair with {b2} {bot_u}?"
        builder.add_step(
            concepts=[("concept:equivalent_ratio_scaling", "ratios_proportions", 1.7, 2)],
            operations=[op_ratio_scale_or_reduce([a, b, a2, b2], scale_factor=k)],
        )
        sub_form = "dnl_small_scale"
    elif frac < 0.72:
        a, b = _make_coprime_pair(rng, 3, 11)
        k = rng.randint(6, 15)
        a2, b2 = a * k, b * k
        top_vals = [0, a, a2]
        bot_vals = [0, b, "?"]
        ans_val = b2
        prompt_tex = rf"\text{{In an equivalent-ratio table, }} {a}\text{{ {top_u} corresponds to }} {b}\text{{ {bot_u}. Find the missing number of {bot_u} for }} {a2}\text{{ {top_u}.}}"
        prompt_txt = f"In an equivalent-ratio table, {a} {top_u} corresponds to {b} {bot_u}. Find the missing number of {bot_u} for {a2} {top_u}."
        builder.add_step(
            concepts=[("concept:equivalent_ratio_scaling", "ratios_proportions", 2.0, 2)],
            operations=[op_ratio_scale_or_reduce([a, b, a2, b2], scale_factor=k)],
            traps=[TRAP_ADDITIVE_RATIO_SCALING],
        )
        sub_form = "table_large_scale"
    else:
        p, q = _make_coprime_pair(rng, 2, 11)
        g = rng.randint(2, 6)
        k = rng.randint(3, 9)
        while k == g:
            k += 1
        a1, b1 = p * g, q * g
        a2, b2 = p * k, q * k
        top_vals = [0, a1, a2]
        bot_vals = [0, b1, "?"]
        ans_val = b2
        prompt_tex = rf"\text{{Equivalent ratios show }} {a1}\text{{ {top_u} for }} {b1}\text{{ {bot_u}. First simplify the ratio, then find the number of {bot_u} for }} {a2}\text{{ {top_u}.}}"
        prompt_txt = f"Equivalent ratios show {a1} {top_u} for {b1} {bot_u}. First simplify the ratio, then find the number of {bot_u} for {a2} {top_u}."
        builder.add_step(
            concepts=[("concept:ratio_simplify_gcf", "ratios_proportions", 1.8, 2)],
            operations=[op_ratio_scale_or_reduce([a1, b1], scale_factor=g, node_id="op:reduce_base")],
        )
        builder.add_step(
            concepts=[("concept:equivalent_ratio_scaling", "ratios_proportions", 2.0, 2)],
            operations=[op_ratio_scale_or_reduce([p, q, a2, b2], scale_factor=k)],
            traps=[TRAP_ADDITIVE_RATIO_SCALING],
        )
        sub_form = "reduce_then_scale"

    svg = double_number_line_svg(
        title="Equivalent Ratios",
        top_label=top_lab[:10],
        bottom_label=bot_lab[:10],
        top_values=top_vals,
        bottom_values=bot_vals,
    )
    return QuestionInstance(
        archetype_id="ratio_equivalent_table_and_double_number_line",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=str(ans_val),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "part_value", "expected": str(ans_val), "has_diagram": True},
        sub_form=sub_form,
        extra_metadata={"diagram_svg": svg, "diagram_spec": {"kind": "double_number_line", "top": top_vals, "bottom": bot_vals}},
    )


# ---------------------------------------------------------------------------
# 4. ratio_compare_two_ratios
# ---------------------------------------------------------------------------

_COMPARE_CTX = (
    ("lemonade", "lemon juice to water"),
    ("paint", "blue tint to white base"),
    ("free throws", "made shots to attempts"),
    ("punch", "berry syrup to seltzer"),
    ("concrete", "cement to sand"),
)


def _gen_ratio_compare_two_ratios(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        b1 = rng.choice([2, 3, 4, 5, 6])
        m = rng.randint(2, 4)
        b2 = b1 * m
        a1 = rng.randint(1, b1 - 1)
        a2 = rng.randint(1, b2 - 1)
        r1, r2 = Fraction(a1, b1), Fraction(a2, b2)
        ans_tex = "<" if r1 < r2 else (">" if r1 > r2 else "=")
        prompt_tex = rf"\text{{Compare the ratios using }} <, >, \text{{ or }} =\text{{: }} \frac{{{a1}}}{{{b1}}}\; \square \; \frac{{{a2}}}{{{b2}}}"
        prompt_txt = f"Compare the ratios using <, >, or =: {a1}/{b1} ? {a2}/{b2}"
        knobs: dict[str, Any] = {"mode": "compare_symbol", "r1": _f_str(r1), "r2": _f_str(r2)}
        builder.add_step(
            concepts=[("concept:compare_ratios_common_base", "ratios_proportions", 1.7, 2)],
            operations=[op_ratio_scale_or_reduce([a1, b1, a2, b2], scale_factor=m)],
        )
        sub_form = "symbolic_multiple_den"
    elif frac < 0.72:
        ctx_id, label = rng.choice(_COMPARE_CTX)
        b1, b2 = _make_coprime_pair(rng, 4, 11)
        a1 = rng.randint(1, b1 - 1)
        a2 = rng.randint(1, b2 - 1)
        r1, r2 = Fraction(a1, b1), Fraction(a2, b2)
        if r1 == r2:
            a2 = max(1, a2 - 1)
            r2 = Fraction(a2, b2)
        ans_tex = "<" if r1 < r2 else ">"
        prompt_tex = (
            rf"\text{{For {ctx_id} ({label}), Batch A has ratio }} {a1}:{b1}\text{{ and Batch B has ratio }} "
            rf"{a2}:{b2}\text{{. Compare Batch A to Batch B using }} <, >, \text{{ or }} =\text{{.}}"
        )
        prompt_txt = (
            f"For {ctx_id} ({label}), Batch A has ratio {a1}:{b1} and Batch B has ratio "
            f"{a2}:{b2}. Compare Batch A to Batch B using <, >, or =."
        )
        knobs = {"mode": "compare_symbol", "r1": _f_str(r1), "r2": _f_str(r2)}
        builder.add_step(
            concepts=[("concept:compare_ratios_cross_or_lcd", "ratios_proportions", 2.0, 2)],
            operations=[op_ratio_scale_or_reduce([a1, b1, a2, b2], scale_factor=max(b1, b2))],
        )
        sub_form = "contextual_coprime"
    else:
        b1 = rng.randint(7, 17)
        a1 = rng.randint(3, b1 - 2)
        k = rng.randint(2, 9)
        a2, b2 = a1 + k, b1 + k
        if rng.random() < 0.5:
            a1, b1, a2, b2 = a2, b2, a1, b1
        r1, r2 = Fraction(a1, b1), Fraction(a2, b2)
        ans_tex = _fmt_frac_tex(max(r1, r2), mixed=False)
        prompt_tex = (
            rf"\text{{Between the ratios }} {a1}:{b1}\text{{ and }} {a2}:{b2}\text{{, "
            rf"which ratio is greater? Write it as a reduced fraction.}}"
        )
        prompt_txt = f"Between the ratios {a1}:{b1} and {a2}:{b2}, which ratio is greater? Write it as a reduced fraction."
        knobs = {"mode": "greater_ratio", "r1": _f_str(r1), "r2": _f_str(r2)}
        builder.add_step(
            concepts=[("concept:compare_ratios_cross_or_lcd", "ratios_proportions", 2.2, 2)],
            operations=[
                op_ratio_scale_or_reduce([a1, b1, a2, b2], scale_factor=b1),
                op_cross_multiply_proportion([a1, b1, a2, b2]),
            ],
            traps=[TRAP_ADDITIVE_RATIO_SCALING],
        )
        sub_form = "additive_illusion_greater"

    return QuestionInstance(
        archetype_id="ratio_compare_two_ratios",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 5. rate_unit_rate_and_unit_price
# ---------------------------------------------------------------------------

_UNIT_RATE_CTX = (
    ("pay", "dollars", "hours", "hourly pay rate (in dollars per hour)"),
    ("mpg", "miles", "gallons", "fuel efficiency (in miles per gallon)"),
    ("speed", "miles", "hours", "speed (in miles per hour)"),
    ("typing", "words", "minutes", "typing rate (in words per minute)"),
    ("price", "dollars", "bottles", "unit price (in dollars per bottle)"),
)


def _gen_rate_unit_rate_and_unit_price(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    ctx_id, num_u, den_u, ask_phrase = rng.choice(_UNIT_RATE_CTX)

    if has_frac_dec and frac < 0.72:
        # Fractional complex unit rate: (a/b) per (c/d)
        d1, d2 = rng.choice([2, 3, 4, 5]), rng.choice([2, 3, 4, 6])
        amt = Fraction(rng.randint(1, 3) * d1 + rng.randint(1, d1 - 1), d1)
        uts = Fraction(rng.randint(1, d2 - 1), d2)
        rate = amt / uts
        ans_tex, _ = _fmt_exact_dec_or_frac(rate)
        prompt_tex = rf"\text{{Find the unit rate ({num_u} per {den_u[:-1] if den_u.endswith('s') else den_u}): }} {_fmt_frac_tex(amt, mixed=True)}\text{{ {num_u} in }} {_fmt_frac_tex(uts)}\text{{ {den_u}.}}"
        prompt_txt = f"Find the unit rate ({num_u} per {den_u[:-1] if den_u.endswith('s') else den_u}): {_fmt_frac_plain(amt, mixed=True)} {num_u} in {_fmt_frac_plain(uts)} {den_u}."
        knobs: dict[str, Any] = {"mode": "unit_rate", "amount": _f_str(amt), "units": _f_str(uts)}
        builder.add_step(
            concepts=[("concept:unit_rate_division", "unit_rates", 2.0, 2)],
            operations=[op_ratio_scale_or_reduce([float(amt) * 10, float(uts) * 10], non_integer_terms=True)],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        sub_form = "fractional_unit_rate"
    elif frac < 0.35:
        uts_i = rng.randint(3, 12)
        r_i = rng.randint(4, 35)
        amt_i = uts_i * r_i
        prompt_tex = rf"\text{{A quantity totals }} {amt_i}\text{{ {num_u} for }} {uts_i}\text{{ {den_u}. Find the {ask_phrase}.}}"
        prompt_txt = f"A quantity totals {amt_i} {num_u} for {uts_i} {den_u}. Find the {ask_phrase}."
        ans_tex = str(r_i)
        knobs = {"mode": "unit_rate", "amount": str(amt_i), "units": str(uts_i)}
        builder.add_step(
            concepts=[("concept:unit_rate_division", "unit_rates", 1.7, 2)],
            operations=[op_integer_arith([amt_i, uts_i], kind="div")],
        )
        sub_form = "integer_unit_rate"
    elif frac < 0.72:
        uts_i = rng.choice([4, 5, 8, 10, 12, 16, 20, 25])
        cents = rng.randint(12, 480) * 5  # clean 2-decimal terminating rate
        rate = Fraction(cents, 100)
        amt = rate * uts_i
        amt_s = _fmt_dec(Decimal(amt.numerator) / Decimal(amt.denominator))
        ans_tex = _fmt_dec(Decimal(rate.numerator) / Decimal(rate.denominator))
        prompt_tex = rf"\text{{A total is }} {amt_s}\text{{ {num_u} for }} {uts_i}\text{{ {den_u}. Find the {ask_phrase}.}}"
        prompt_txt = f"A total is {amt_s} {num_u} for {uts_i} {den_u}. Find the {ask_phrase}."
        knobs = {"mode": "unit_rate", "amount": _f_str(amt), "units": str(uts_i)}
        builder.add_step(
            concepts=[("concept:unit_rate_division", "unit_rates", 1.9, 2)],
            operations=[op_decimal_arith([len(amt_s.replace(".", "")), len(str(uts_i))], [1 if "." in amt_s else 0, 0], kind="div")],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        sub_form = "decimal_unit_rate"
    else:
        if has_frac_dec:
            uts = Fraction(rng.choice([3, 5, 7]), rng.choice([4, 8]))
            rate = Fraction(rng.randint(4, 18), rng.choice([2, 3, 4]))
            amt = rate * uts
            target = Fraction(rng.randint(2, 5), 1)
            ans = rate * target
            ans_tex, _ = _fmt_exact_dec_or_frac(ans)
            prompt_tex = (
                rf"\text{{At a constant rate of }} {_fmt_frac_tex(amt, mixed=True)}\text{{ {num_u} in }} "
                rf"{_fmt_frac_tex(uts)}\text{{ {den_u}, how many {num_u} correspond to }} {target.numerator}\text{{ {den_u}?}}"
            )
            prompt_txt = (
                f"At a constant rate of {_fmt_frac_plain(amt, mixed=True)} {num_u} in "
                f"{_fmt_frac_plain(uts)} {den_u}, how many {num_u} correspond to {target.numerator} {den_u}?"
            )
            knobs = {"mode": "unit_rate", "amount": _f_str(amt), "units": _f_str(uts), "scale_to": _f_str(target)}
        else:
            uts_i = rng.randint(4, 14)
            target_i = rng.randint(15, 35)
            while target_i % uts_i == 0:
                target_i += 1
            rate_d = Decimal(rng.randint(15, 95)) / Decimal(10)
            rate = Fraction(rate_d)
            amt = rate * uts_i
            ans = rate * target_i
            amt_s = _fmt_dec(Decimal(amt.numerator) / Decimal(amt.denominator))
            ans_tex = _fmt_dec(Decimal(ans.numerator) / Decimal(ans.denominator))
            prompt_tex = (
                rf"\text{{At a constant rate of }} {amt_s}\text{{ {num_u} for }} {uts_i}\text{{ {den_u}, "
                rf"how many {num_u} correspond to }} {target_i}\text{{ {den_u}?}}"
            )
            prompt_txt = (
                f"At a constant rate of {amt_s} {num_u} for {uts_i} {den_u}, "
                f"how many {num_u} correspond to {target_i} {den_u}?"
            )
            knobs = {"mode": "unit_rate", "amount": _f_str(amt), "units": str(uts_i), "scale_to": str(target_i)}
        builder.add_step(
            concepts=[("concept:unit_rate_division", "unit_rates", 1.9, 2)],
            operations=[op_unit_factor_chain(1, [max(4, abs(float(Fraction(knobs["units"]))))])],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        builder.add_step(
            concepts=[("concept:unit_rate_scaling", "unit_rates", 1.9, 2)],
            operations=[op_decimal_arith([3, 2], [1, 0], kind="mul", node_id="op:scale_unit_rate")],
        )
        sub_form = "unit_rate_then_scale"

    return QuestionInstance(
        archetype_id="rate_unit_rate_and_unit_price",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        context_id=ctx_id,
    )


# ---------------------------------------------------------------------------
# 6. rate_compare_unit_rates_visual_and_verbal (SVG)
# ---------------------------------------------------------------------------


def _gen_rate_compare_unit_rates_visual_and_verbal(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        r1 = rng.randint(4, 15)
        r2 = r1 + rng.choice([-3, -2, 2, 3, 4])
        r2 = max(2, r2)
        t1, t2 = rng.randint(2, 5), rng.randint(2, 5)
        d1, d2 = r1 * t1, r2 * t2
        svg = comparing_rates_double_number_lines_svg(
            {"title": "Runner A", "top_label": "miles", "bottom_label": "hours", "top_values": [0, d1, d1 * 2], "bottom_values": [0, t1, t1 * 2]},
            {"title": "Runner B", "top_label": "miles", "bottom_label": "hours", "top_values": [0, d2, d2 * 2], "bottom_values": [0, t2, t2 * 2]},
        )
        ans_tex = str(max(r1, r2))
        prompt_tex = (
            rf"\text{{Runner A travels }} {d1}\text{{ miles in }} {t1}\text{{ hours, and Runner B travels }} "
            rf"{d2}\text{{ miles in }} {t2}\text{{ hours. Find the faster speed (in miles per hour).}}"
        )
        prompt_txt = f"Runner A travels {d1} miles in {t1} hours, and Runner B travels {d2} miles in {t2} hours. Find the faster speed (in miles per hour)."
        knobs: dict[str, Any] = {"mode": "compare_rates", "a1": str(d1), "b1": str(t1), "a2": str(d2), "b2": str(t2), "cmp_kind": "max", "has_diagram": True}
        extra: dict[str, Any] = {"diagram_svg": svg, "diagram_spec": {"kind": "comparing_rates_dnl"}}
        builder.add_step(
            concepts=[("concept:compare_unit_rates", "unit_rates", 1.8, 2)],
            operations=[op_integer_arith([d1, t1], kind="div", node_id="op:rate_a"), op_integer_arith([d2, t2], kind="div", node_id="op:rate_b")],
        )
        sub_form = "visual_dnl_max_speed"
    elif frac < 0.72:
        q1 = rng.choice([4, 5, 8, 10, 16, 20])
        q2 = rng.choice([8, 10, 12, 20, 25, 40])
        p1_cents = rng.randint(18, 95) * 5
        p2_cents = p1_cents + rng.choice([-25, -20, -15, 15, 20, 25, 30])
        p2_cents = max(10, p2_cents)
        r1 = Fraction(p1_cents, 100)
        r2 = Fraction(p2_cents, 100)
        cost1, cost2 = r1 * q1, r2 * q2
        c1_s, c2_s = _fmt_dec(Decimal(cost1.numerator) / Decimal(cost1.denominator)), _fmt_dec(Decimal(cost2.numerator) / Decimal(cost2.denominator))
        ans_f = min(r1, r2)
        ans_tex = _fmt_dec(Decimal(ans_f.numerator) / Decimal(ans_f.denominator))
        svg = comparing_rates_double_number_lines_svg(
            {"title": "Brand A", "top_label": "dollars", "bottom_label": "units", "top_values": [0, c1_s], "bottom_values": [0, q1]},
            {"title": "Brand B", "top_label": "dollars", "bottom_label": "units", "top_values": [0, c2_s], "bottom_values": [0, q2]},
        )
        prompt_tex = (
            rf"\text{{Brand A costs }} {c1_s}\text{{ dollars for }} {q1}\text{{ packs, and Brand B costs }} "
            rf"{c2_s}\text{{ dollars for }} {q2}\text{{ packs. What is the lower unit price (in dollars per pack)?}}"
        )
        prompt_txt = f"Brand A costs {c1_s} dollars for {q1} packs, and Brand B costs {c2_s} dollars for {q2} packs. What is the lower unit price (in dollars per pack)?"
        knobs = {"mode": "compare_rates", "a1": _f_str(cost1), "b1": str(q1), "a2": _f_str(cost2), "b2": str(q2), "cmp_kind": "min", "has_diagram": True}
        extra = {"diagram_svg": svg, "diagram_spec": {"kind": "comparing_rates_dnl"}}
        builder.add_step(
            concepts=[("concept:compare_unit_rates", "unit_rates", 2.0, 2)],
            operations=[
                op_decimal_arith([len(c1_s.replace(".", "")), len(str(q1))], [2, 0], kind="div", node_id="op:price_a"),
                op_decimal_arith([len(c2_s.replace(".", "")), len(str(q2))], [2, 0], kind="div", node_id="op:price_b"),
            ],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        sub_form = "better_buy_min_price"
    else:
        q1 = rng.choice([8, 12, 16, 20, 25, 32])
        q2 = rng.choice([10, 15, 20, 24, 40, 50])
        p1_cents = rng.randint(15, 85) * 5
        diff_cents = rng.choice([5, 10, 15, 20, 25, 35, 45])
        p2_cents = p1_cents + diff_cents
        if rng.random() < 0.5:
            p1_cents, p2_cents = p2_cents, p1_cents
        r1, r2 = Fraction(p1_cents, 100), Fraction(p2_cents, 100)
        cost1, cost2 = r1 * q1, r2 * q2
        c1_s, c2_s = _fmt_dec(Decimal(cost1.numerator) / Decimal(cost1.denominator)), _fmt_dec(Decimal(cost2.numerator) / Decimal(cost2.denominator))
        diff_f = abs(r1 - r2)
        ans_tex = _fmt_dec(Decimal(diff_f.numerator) / Decimal(diff_f.denominator))
        svg = comparing_rates_double_number_lines_svg(
            {"title": "Brand A", "top_label": "dollars", "bottom_label": "loads", "top_values": [0, c1_s], "bottom_values": [0, q1]},
            {"title": "Brand B", "top_label": "dollars", "bottom_label": "loads", "top_values": [0, c2_s], "bottom_values": [0, q2]},
        )
        prompt_tex = (
            rf"\text{{Brand A detergent costs }} {c1_s}\text{{ dollars for }} {q1}\text{{ loads, and Brand B costs }} "
            rf"{c2_s}\text{{ dollars for }} {q2}\text{{ loads. How many dollars per load apart are their unit prices?}}"
        )
        prompt_txt = f"Brand A detergent costs {c1_s} dollars for {q1} loads, and Brand B costs {c2_s} dollars for {q2} loads. How many dollars per load apart are their unit prices?"
        knobs = {"mode": "compare_rates", "a1": _f_str(cost1), "b1": str(q1), "a2": _f_str(cost2), "b2": str(q2), "cmp_kind": "diff", "has_diagram": True}
        extra = {"diagram_svg": svg, "diagram_spec": {"kind": "comparing_rates_dnl"}}
        builder.add_step(
            concepts=[("concept:compare_unit_rates", "unit_rates", 2.0, 2)],
            operations=[op_decimal_arith([len(c1_s.replace(".", "")), len(str(q1))], [2, 0], kind="div", node_id="op:price_a")],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        builder.add_step(
            concepts=[("concept:unit_price_difference", "unit_rates", 1.8, 2)],
            operations=[op_decimal_arith([len(c2_s.replace(".", "")), len(str(q2))], [2, 2], kind="add_sub", node_id="op:price_diff")],
        )
        sub_form = "unit_price_difference"

    return QuestionInstance(
        archetype_id="rate_compare_unit_rates_visual_and_verbal",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        extra_metadata=extra,
    )


# ---------------------------------------------------------------------------
# 7. rate_constant_rate_equation_y_eq_kx
# ---------------------------------------------------------------------------

_CONST_RATE_PAIRS = (
    ("d", "t", "miles", "hours"),
    ("c", "n", "dollars", "tickets"),
    ("w", "m", "gallons", "minutes"),
    ("p", "h", "pages", "hours"),
)


def _gen_rate_constant_rate_equation_y_eq_kx(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if settings.get("only_x"):
        dep_v, ind_v, dep_u, ind_u = "y", "x", "units", "seconds"
    else:
        dep_v, ind_v, dep_u, ind_u = rng.choice(_CONST_RATE_PAIRS)

    if frac < 0.35:
        k_i = rng.randint(3, 18)
        k = Fraction(k_i, 1)
        prompt_tex = (
            rf"\text{{A quantity }} {dep_v}\text{{ ({dep_u}) increases at a constant rate of }} {k_i}\text{{ {dep_u} per {ind_u[:-1]}. "
            rf"Write an equation relating }} {dep_v}\text{{ and }} {ind_v}\text{{.}}"
        )
        prompt_txt = f"A quantity {dep_v} ({dep_u}) increases at a constant rate of {k_i} {dep_u} per {ind_u[:-1]}. Write an equation relating {dep_v} and {ind_v}."
        ans_tex = f"{dep_v} = {k_i} {ind_v}"
        knobs: dict[str, Any] = {"mode": "rate_equation", "dep_var": dep_v, "indep_var": ind_v, "k": _f_str(k)}
        builder.add_step(
            concepts=[("concept:constant_rate_equation", "unit_rates", 1.7, 2)],
            operations=[op_integer_arith([k_i, 1], kind="mul")],
        )
        sub_form = "direct_integer_k"
    elif frac < 0.72:
        x0 = rng.choice([2, 3, 4, 5, 6, 8, 10])
        k = Fraction(rng.randint(3, 25), rng.choice([1, 2, 4]))
        y0 = k * x0
        if y0.denominator != 1:
            x0 *= y0.denominator
            y0 = k * x0
        k_tex = _fmt_linear_coeff_tex(k, ind_v)
        prompt_tex = (
            rf"\text{{At a constant rate, }} {dep_v} = {y0.numerator}\text{{ ({dep_u}) when }} {ind_v} = {x0}\text{{ ({ind_u}). "
            rf"Write the equation relating }} {dep_v}\text{{ and }} {ind_v}\text{{.}}"
        )
        prompt_txt = f"At a constant rate, {dep_v} = {y0.numerator} ({dep_u}) when {ind_v} = {x0} ({ind_u}). Write the equation relating {dep_v} and {ind_v}."
        ans_tex = f"{dep_v} = {k_tex}"
        knobs = {"mode": "rate_equation", "dep_var": dep_v, "indep_var": ind_v, "k": _f_str(k)}
        builder.add_step(
            concepts=[("concept:constant_rate_equation", "unit_rates", 2.0, 2)],
            operations=[op_ratio_scale_or_reduce([y0.numerator, x0], scale_factor=max(2, math.gcd(y0.numerator, x0)), non_integer_terms=(k.denominator > 1))],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        sub_form = "pair_to_equation"
    else:
        x0 = rng.randint(3, 12)
        x1 = rng.randint(13, 30)
        while x1 % x0 == 0:
            x1 += 1
        k = Fraction(rng.randint(5, 29), rng.choice([2, 3, 4, 5]))
        y0 = k * x0
        if y0.denominator != 1:
            x0 *= y0.denominator
            y0 = k * x0
        y1 = k * x1
        y1_tex, y1_txt = _fmt_exact_dec_or_frac(y1)
        ans_tex = str(x1)
        prompt_tex = (
            rf"\text{{A proportional relationship has }} {dep_v} = {y0.numerator}\text{{ {dep_u} for }} {ind_v} = {x0}\text{{ {ind_u}. "
            rf"Find }} {ind_v}\text{{ when }} {dep_v} = {y1_tex}\text{{.}}"
        )
        prompt_txt = f"A proportional relationship has {dep_v} = {y0.numerator} {dep_u} for {ind_v} = {x0} {ind_u}. Find {ind_v} when {dep_v} = {y1_txt}."
        knobs = {"mode": "rate_solve_x", "k": _f_str(k), "y_target": _f_str(y1)}
        builder.add_step(
            concepts=[("concept:constant_rate_equation", "unit_rates", 1.9, 2)],
            operations=[op_ratio_scale_or_reduce([y0.numerator, x0], scale_factor=max(2, math.gcd(y0.numerator, x0)))],
        )
        builder.add_step(
            concepts=[("concept:invert_constant_rate", "unit_rates", 2.0, 2)],
            operations=[op_cross_multiply_proportion([y0.numerator, x0, float(y1)])],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        sub_form = "find_k_then_solve_x"

    return QuestionInstance(
        archetype_id="rate_constant_rate_equation_y_eq_kx",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 8. unit_convert_single_step_customary_and_metric
# ---------------------------------------------------------------------------

_SINGLE_CONVERSIONS: tuple[tuple[str, str, int], ...] = (
    ("yards", "feet", 3),
    ("feet", "inches", 12),
    ("pounds", "ounces", 16),
    ("tons", "pounds", 2000),
    ("hours", "minutes", 60),
    ("kilometers", "meters", 1000),
    ("meters", "centimeters", 100),
    ("kilograms", "grams", 1000),
    ("liters", "milliliters", 1000),
    ("quarts", "cups", 4),
)


def _gen_unit_convert_single_step_customary_and_metric(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)

    lg_u, sm_u, factor = rng.choice(_SINGLE_CONVERSIONS)
    if frac < 0.35:
        if has_frac_dec:
            val = Fraction(rng.randint(1, 5) * 4 + rng.choice([1, 2, 3]), 4)
            start_tex, start_txt = _fmt_frac_tex(val, mixed=True), _fmt_frac_plain(val, mixed=True)
        else:
            val = Fraction(rng.randint(2, 18), 1)
            start_tex = start_txt = str(val.numerator)
        ans = val * factor
        ans_tex, _ = _fmt_exact_dec_or_frac(ans)
        prompt_tex = rf"\text{{Convert }} {start_tex}\text{{ {lg_u} to {sm_u}.}}"
        prompt_txt = f"Convert {start_txt} {lg_u} to {sm_u}."
        knobs: dict[str, Any] = {"mode": "unit_convert", "start": _f_str(val), "factors": [str(factor)]}
        builder.add_step(
            concepts=[("concept:unit_conversion_factor", "unit_rates", 1.7, 2)],
            operations=[op_unit_factor_chain(1, [factor])],
        )
        sub_form = "large_to_small"
    elif frac < 0.72:
        # Clean terminating division
        if factor in (100, 1000):
            sm_val = rng.randint(15, 95) * (factor // 20)
        elif factor == 2000:
            sm_val = rng.randint(3, 19) * 500
        elif factor == 16:
            sm_val = rng.randint(5, 35) * 4
        elif factor == 12:
            sm_val = rng.randint(5, 25) * 6
        elif factor == 60:
            sm_val = rng.randint(3, 17) * 15
        else:
            sm_val = rng.randint(5, 25) * factor + factor // 2 if factor % 2 == 0 else rng.randint(3, 15) * factor
        val = Fraction(sm_val, 1)
        ans = val / factor
        ans_tex, _ = _fmt_exact_dec_or_frac(ans)
        prompt_tex = rf"\text{{Convert }} {sm_val}\text{{ {sm_u} to {lg_u}.}}"
        prompt_txt = f"Convert {sm_val} {sm_u} to {lg_u}."
        knobs = {"mode": "unit_convert", "start": str(sm_val), "factors": [f"1/{factor}"]}
        builder.add_step(
            concepts=[("concept:unit_conversion_factor", "unit_rates", 1.9, 2)],
            operations=[op_unit_factor_chain(1, [factor])],
            traps=[TRAP_UNIT_FACTOR_INVERTED],
        )
        sub_form = "small_to_large"
    else:
        # 2-step convert and combine / compare
        if rng.random() < 0.5:
            # recipe/plank multiplier then convert to larger unit
            mult = rng.randint(3, 7)
            per_item = rng.choice([50, 75, 125, 150, 250, 350, 450]) if factor == 1000 else (rng.randint(2, 11) * (factor // 4 if factor >= 4 else 1))
            ans = Fraction(per_item * mult, factor)
            ans_tex, _ = _fmt_exact_dec_or_frac(ans)
            prompt_tex = rf"\text{{Each batch uses }} {per_item}\text{{ {sm_u}. How many {lg_u} are needed for }} {mult}\text{{ batches?}}"
            prompt_txt = f"Each batch uses {per_item} {sm_u}. How many {lg_u} are needed for {mult} batches?"
            knobs = {"mode": "unit_convert", "start": str(per_item), "mult_before": str(mult), "factors": [f"1/{factor}"]}
        else:
            lg_val = Decimal(rng.randint(12, 48)) / Decimal(10)
            sm_sub = rng.randint(15, 95) * (factor // 100) if factor >= 100 else rng.randint(2, factor - 1)
            lg_f = Fraction(lg_val)
            ans = lg_f * factor - sm_sub
            lg_s = _fmt_dec(lg_val)
            ans_tex, _ = _fmt_exact_dec_or_frac(ans)
            prompt_tex = rf"\text{{How many more {sm_u} are in }} {lg_s}\text{{ {lg_u} than in }} {sm_sub}\text{{ {sm_u}?}}"
            prompt_txt = f"How many more {sm_u} are in {lg_s} {lg_u} than in {sm_sub} {sm_u}?"
            knobs = {"mode": "unit_convert", "start": _f_str(lg_f), "factors": [str(factor)], "sub_after": str(sm_sub)}
        builder.add_step(
            concepts=[("concept:unit_conversion_factor", "unit_rates", 1.9, 2)],
            operations=[op_unit_factor_chain(1, [factor])],
            traps=[TRAP_UNIT_FACTOR_INVERTED],
        )
        builder.add_step(
            concepts=[("concept:word_problem_setup", "word_problem", 1.6, 2)],
            operations=[op_integer_arith([factor, 25], kind="add_sub")],
        )
        sub_form = "convert_and_combine"

    return QuestionInstance(
        archetype_id="unit_convert_single_step_customary_and_metric",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 9. unit_convert_multi_step_rates_and_temperature
# ---------------------------------------------------------------------------

_MULTI_CHAINS: tuple[tuple[str, str, list[str], str], ...] = (
    ("weeks", "hours", ["7", "24"], "2-step"),
    ("days", "minutes", ["24", "60"], "2-step"),
    ("hours", "seconds", ["60", "60"], "2-step"),
    ("gallons", "cups", ["4", "4"], "2-step"),
    ("gallons", "fluid ounces", ["4", "32"], "2-step"),
    ("miles", "inches", ["5280", "12"], "2-step"),
)

_THREE_CHAINS: tuple[tuple[str, str, list[str]], ...] = (
    ("weeks", "minutes", ["7", "24", "60"]),
    ("days", "seconds", ["24", "60", "60"]),
    ("gallons", "tablespoons", ["4", "16", "2"]),
)


def _gen_unit_convert_multi_step_rates_and_temperature(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if frac < 0.35 and not has_neg:
        from_u, to_u, factors, _ = rng.choice(_MULTI_CHAINS)
        start_i = rng.randint(1, 5)
        ans = Fraction(start_i, 1)
        for f_s in factors:
            ans *= Fraction(f_s)
        prompt_tex = rf"\text{{Convert }} {start_i}\text{{ {from_u} to {to_u}.}}"
        prompt_txt = f"Convert {start_i} {from_u} to {to_u}."
        ans_tex = str(ans.numerator)
        knobs: dict[str, Any] = {"mode": "unit_convert", "start": str(start_i), "factors": factors}
        builder.add_step(
            concepts=[("concept:dimensional_analysis_chain", "unit_conversions", 2.0, 3)],
            operations=[op_unit_factor_chain(len(factors), [float(Fraction(f)) for f in factors])],
            traps=[TRAP_UNIT_FACTOR_INVERTED],
        )
        sub_form = "two_step_chain"
    elif frac < 0.72 or has_neg:
        direction = rng.choice(["F_to_C", "C_to_F"])
        if direction == "F_to_C":
            k = rng.randint(-6, -1) if has_neg else rng.randint(1, 14)
            f_val = 32 + 9 * k
            c_val = 5 * k
            prompt_tex = rf"\text{{Convert }} {f_val}\text{{ degrees Fahrenheit to degrees Celsius.}}"
            prompt_txt = f"Convert {f_val} degrees Fahrenheit to degrees Celsius."
            ans_tex = str(c_val)
            knobs = {"mode": "temp_convert", "direction": "F_to_C", "value": str(f_val)}
            concepts: list[NodeSpec] = [("concept:temperature_formula_conversion", "unit_conversions", 2.1, 3)]
            if has_neg:
                concepts.append(("concept:signed_integer_temp", "signed_integers", 1.4, 3))
            builder.add_step(
                concepts=concepts,
                operations=[op_unit_factor_chain(2, [9, 5])],
            )
        else:
            k = rng.randint(-8, -1) if has_neg else rng.randint(1, 16)
            c_val = 5 * k
            f_val = 32 + 9 * k
            prompt_tex = rf"\text{{Convert }} {c_val}\text{{ degrees Celsius to degrees Fahrenheit.}}"
            prompt_txt = f"Convert {c_val} degrees Celsius to degrees Fahrenheit."
            ans_tex = str(f_val)
            knobs = {"mode": "temp_convert", "direction": "C_to_F", "value": str(c_val)}
            concepts = [("concept:temperature_formula_conversion", "unit_conversions", 2.1, 3)]
            if has_neg:
                concepts.append(("concept:signed_integer_temp", "signed_integers", 1.4, 3))
            builder.add_step(
                concepts=concepts,
                operations=[op_unit_factor_chain(2, [5, 9])],
            )
        sub_form = f"temp_{direction}"
    else:
        if rng.random() < 0.5:
            from_u, to_u, factors = rng.choice(_THREE_CHAINS)
            start_i = rng.randint(1, 6)
            ans = Fraction(start_i, 1)
            for f_s in factors:
                ans *= Fraction(f_s)
            prompt_tex = rf"\text{{Convert }} {start_i}\text{{ {from_u} to {to_u}.}}"
            prompt_txt = f"Convert {start_i} {from_u} to {to_u}."
            ans_tex = str(ans.numerator)
            knobs = {"mode": "unit_convert", "start": str(start_i), "factors": factors}
            builder.add_step(
                concepts=[("concept:dimensional_analysis_chain", "unit_conversions", 2.3, 3)],
                operations=[op_unit_factor_chain(3, [float(Fraction(f)) for f in factors])],
                traps=[TRAP_UNIT_FACTOR_INVERTED],
            )
            sub_form = "three_step_chain"
        else:
            if rng.random() < 0.5:
                m = rng.randint(1, 6)
                mph = 15 * m
                fps = 22 * m
                prompt_tex = rf"\text{{Convert a speed of }} {mph}\text{{ miles per hour to feet per second (1 mile = 5280 feet).}}"
                prompt_txt = f"Convert a speed of {mph} miles per hour to feet per second (1 mile = 5280 feet)."
                ans_tex = str(fps)
                knobs = {"mode": "unit_convert", "start": str(mph), "factors": ["5280/1", "1/3600"]}
                facs_n: list[float] = [5280, 3600]
            else:
                m = rng.randint(1, 8)
                kmh = 18 * m
                mps = 5 * m
                prompt_tex = rf"\text{{Convert a speed of }} {kmh}\text{{ kilometers per hour to meters per second.}}"
                prompt_txt = f"Convert a speed of {kmh} kilometers per hour to meters per second."
                ans_tex = str(mps)
                knobs = {"mode": "unit_convert", "start": str(kmh), "factors": ["1000/1", "1/3600"]}
                facs_n = [1000, 3600]
            builder.add_step(
                concepts=[("concept:compound_rate_conversion", "unit_conversions", 2.5, 3)],
                operations=[op_unit_factor_chain(2, facs_n, compound_rate=True)],
                traps=[TRAP_UNIT_FACTOR_INVERTED],
            )
            sub_form = "compound_rate_conversion"

    return QuestionInstance(
        archetype_id="unit_convert_multi_step_rates_and_temperature",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 10. prop_verify_true_or_false
# ---------------------------------------------------------------------------


def _gen_prop_verify_true_or_false(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    is_true = rng.random() < 0.5
    if has_frac_dec or frac >= 0.72:
        p, q = _make_coprime_pair(rng, 3, 13)
        k = Decimal(rng.choice(["1.5", "2.5", "3.5", "4.5", "0.5", "1.2", "2.4"]))
        a_d = Decimal(p) * k
        b_d = Decimal(q) * k
        c_i, d_i = p, q if is_true else q + rng.choice([-1, 1])
        if has_neg:
            a_d = -a_d
            if is_true:
                c_i = -c_i
        a_s, b_s = _fmt_dec(a_d), _fmt_dec(b_d)
        c_s, d_s = str(c_i), str(d_i)
        a_f, b_f, c_f, d_f = Fraction(a_d), Fraction(b_d), Fraction(c_i, 1), Fraction(d_i, 1)
        builder.add_step(
            concepts=[("concept:proportion_clear_decimals", "proportions_rates", 1.9, 3)],
            operations=[op_ratio_scale_or_reduce([float(abs(a_d)), float(abs(b_d))], non_integer_terms=True)],
        )
        builder.add_step(
            concepts=[("concept:proportion_cross_product_test", "proportions_rates", 2.0, 3)],
            operations=[op_cross_multiply_proportion([float(abs(a_d)), float(abs(b_d)), abs(c_i), abs(d_i)])],
        )
        sub_form = "decimal_check"
    elif frac < 0.35:
        p, q = _make_coprime_pair(rng, 2, 7)
        k = rng.randint(2, 5)
        a_i, b_i = p, q
        c_i = p * k
        d_i = q * k if is_true else q * k + rng.choice([-1, 1, 2])
        if has_neg:
            a_i = -a_i
            if is_true:
                c_i = -c_i
        a_s, b_s, c_s, d_s = str(a_i), str(b_i), str(c_i), str(d_i)
        a_f, b_f, c_f, d_f = Fraction(a_i), Fraction(b_i), Fraction(c_i), Fraction(d_i)
        builder.add_step(
            concepts=[("concept:proportion_cross_product_test", "proportions_rates", 1.8, 3)],
            operations=[op_cross_multiply_proportion([abs(a_i), abs(b_i), abs(c_i), abs(d_i)])],
        )
        sub_form = "small_int_check"
    else:
        p, q = _make_coprime_pair(rng, 3, 13)
        g1 = rng.randint(2, 5)
        a_i, b_i = p * g1, q * g1
        if is_true:
            g2 = rng.randint(3, 8)
            while g2 == g1:
                g2 += 1
            c_i, d_i = p * g2, q * g2
        else:
            shift = rng.randint(2, 7)
            c_i, d_i = a_i + shift, b_i + shift
        if has_neg:
            a_i = -a_i
            if is_true:
                c_i = -c_i
        a_s, b_s, c_s, d_s = str(a_i), str(b_i), str(c_i), str(d_i)
        a_f, b_f, c_f, d_f = Fraction(a_i), Fraction(b_i), Fraction(c_i), Fraction(d_i)
        builder.add_step(
            concepts=[("concept:proportion_cross_product_test", "proportions_rates", 2.1, 3)],
            operations=[op_cross_multiply_proportion([abs(a_i), abs(b_i), abs(c_i), abs(d_i)])],
            traps=[TRAP_ADDITIVE_RATIO_SCALING],
        )
        sub_form = "additive_trap_check"

    ans_tex = r"\text{Yes}" if a_f * d_f == b_f * c_f else r"\text{No}"
    prompt_tex = rf"\text{{Determine whether the equation is a proportion (answer Yes or No): }} \frac{{{a_s}}}{{{b_s}}} = \frac{{{c_s}}}{{{d_s}}}"
    prompt_txt = f"Determine whether the equation is a proportion (answer Yes or No): ({a_s})/({b_s}) = ({c_s})/({d_s})"

    return QuestionInstance(
        archetype_id="prop_verify_true_or_false",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "verify_tf", "a": _f_str(a_f), "b": _f_str(b_f), "c": _f_str(c_f), "d": _f_str(d_f)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 11. prop_solve_monomial_variable
# ---------------------------------------------------------------------------


def _gen_prop_solve_monomial_variable(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=2)
    var = pick_var(rng, settings)

    if frac < 0.35:
        p, q = _make_coprime_pair(rng, 2, 6)
        k = rng.randint(2, 4)
        sol = Fraction(p * k, 1)
        b_i = q * k
        if has_neg:
            sol = -sol
            p = -p
        num_lhs, den_lhs = var, str(b_i)
        num_rhs, den_rhs = str(p), str(q)
        mags: list[float] = [abs(p), abs(q), abs(b_i)]
        sub_form = "var_in_numerator"
        extra_step: tuple[list[NodeSpec], list[Any]] | None = None
    elif frac < 0.72:
        p, q = _make_coprime_pair(rng, 3, 11)
        k = rng.randint(3, 8)
        a_i = p * k
        sol = Fraction(q * k, 1)
        if has_neg:
            a_i = -a_i
            p = -p
            sol = Fraction(q * k, 1)
            # Negate one more to get negative solution
            q = -q
            sol = -sol
        num_lhs, den_lhs = str(a_i), var
        num_rhs, den_rhs = str(p), str(q)
        mags = [abs(a_i), abs(p), abs(q)]
        sub_form = "var_in_denominator_int"
        extra_step = (
            [("concept:var_in_denominator_proportion", "proportions_rates", 1.4, 3)],
            [op_integer_arith([abs(a_i) * abs(q), abs(p)], kind="div")],
        )
    else:
        p, q = _make_coprime_pair(rng, 5, 17)
        b_i = rng.randint(11, 29)
        while b_i % q == 0 or b_i % p == 0:
            b_i += 1
        if has_frac_dec:
            dec_b = Decimal(b_i) / Decimal(10)
            sol = Fraction(p, q) * Fraction(dec_b)
            num_lhs, den_lhs = var, _fmt_dec(dec_b)
            num_rhs, den_rhs = str(p), str(q)
            mags = [abs(p), abs(q), float(dec_b) * 10]
            prod_num, prod_den = abs(p * b_i), abs(q * 10)
        else:
            if has_neg:
                p = -p
            if rng.random() < 0.5:
                sol = Fraction(p * b_i, q)
                num_lhs, den_lhs = var, str(b_i)
                num_rhs, den_rhs = str(p), str(q)
                prod_num, prod_den = abs(p * b_i), abs(q)
            else:
                sol = Fraction(q * b_i, p)
                num_lhs, den_lhs = str(b_i), var
                num_rhs, den_rhs = str(p), str(q)
                prod_num, prod_den = abs(q * b_i), abs(p)
            mags = [abs(p), abs(q), abs(b_i)]
        sub_form = "non_integer_solution"
        extra_step = (
            [("concept:proportion_non_integer_solution", "proportions_rates", 1.7, 3)],
            [op_integer_arith([prod_num, prod_den], kind="div")],
        )

    prompt_tex = rf"\text{{Solve the proportion for }} {var}\text{{ (write as a reduced fraction if needed): }} \frac{{{num_lhs}}}{{{den_lhs}}} = \frac{{{num_rhs}}}{{{den_rhs}}}"
    prompt_txt = f"Solve the proportion for {var} (write as a reduced fraction if needed): ({num_lhs})/({den_lhs}) = ({num_rhs})/({den_rhs})"
    ans_tex = _fmt_frac_tex(sol, mixed=False)

    concepts: list[NodeSpec] = [("concept:cross_multiply_proportion", "ratios_proportions", 1.9, 2)]
    if has_neg:
        concepts.append(("concept:signed_quotient_sign", "signed_integers", 1.3, 3))
    if has_frac_dec:
        concepts.append(("concept:proportion_clear_decimals", "proportions_rates", 1.4, 3))
    builder.add_step(
        concepts=concepts,
        operations=[op_cross_multiply_proportion(mags, binomial_terms=0)],
    )
    if extra_step is not None:
        builder.add_step(concepts=extra_step[0], operations=extra_step[1])
    return QuestionInstance(
        archetype_id="prop_solve_monomial_variable",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "solve_equation", "var": var, "expected": _f_str(sol)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 12. prop_solve_binomial_rational
# ---------------------------------------------------------------------------


def _gen_prop_solve_binomial_rational(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=4)
    var = pick_var(rng, settings)

    if frac < 0.35:
        c, d = _make_coprime_pair(rng, 2, 7)
        b = d * rng.randint(2, 5)
        sol_i = rng.randint(-9, -2) if has_neg else rng.randint(2, 12)
        target_num = (c * b) // d
        a = target_num - sol_i
        if a == 0:
            a = 3
            sol_i = target_num - a
        sol = Fraction(sol_i, 1)
        lhs_tex = rf"\frac{{{_fmt_lin_expr_tex(1, var, a)}}}{{{b}}}"
        lhs_txt = f"({_fmt_lin_expr_plain(1, var, a)})/{b}"
        rhs_tex, rhs_txt = rf"\frac{{{c}}}{{{d}}}", f"{c}/{d}"
        builder.add_step(
            concepts=[("concept:algebraic_proportion_cross_mul", "algebraic_proportions", 2.0, 4)],
            operations=[op_cross_multiply_proportion([abs(a), b, c, d], binomial_terms=1)],
        )
        sub_form = "single_binomial_num"
    elif frac < 0.72:
        c, d = _make_coprime_pair(rng, 2, 9)
        if c == d:
            d += 1
        k = rng.randint(2, 7)
        if has_neg:
            sol_i = -c * k
            a = -(d - c) * k
        else:
            sol_i = c * k
            a = (d - c) * k
        if sol_i + a == 0:
            k += 1
            sol_i = c * k
            a = (d - c) * k
        sol = Fraction(sol_i, 1)
        lhs_tex = rf"\frac{{{var}}}{{{_fmt_lin_expr_tex(1, var, a)}}}"
        lhs_txt = f"{var}/({_fmt_lin_expr_plain(1, var, a)})"
        rhs_tex, rhs_txt = rf"\frac{{{c}}}{{{d}}}", f"{c}/{d}"
        builder.add_step(
            concepts=[("concept:algebraic_proportion_cross_mul", "algebraic_proportions", 2.3, 4)],
            operations=[op_cross_multiply_proportion([abs(a), c, d], binomial_terms=1)],
        )
        sub_form = "var_over_binomial_den"
    else:
        for _ in range(40):
            a1 = rng.randint(2, 5)
            a2 = rng.randint(1, 5)
            c_den = rng.randint(3, 12)
            f_den = rng.randint(3, 12)
            if a1 * f_den == a2 * c_den:
                continue
            b1 = rng.randint(-12, 12)
            if b1 == 0:
                b1 = 4
            b2 = rng.randint(-12, 12)
            if b2 == 0:
                b2 = -5
            sol = Fraction(c_den * b2 - f_den * b1, a1 * f_den - a2 * c_den)
            if sol == 0 or (has_neg and sol > 0) or abs(sol.numerator) > 80 or sol.denominator > 12:
                continue
            break
        lhs_tex = rf"\frac{{{_fmt_lin_expr_tex(a1, var, b1)}}}{{{c_den}}}"
        lhs_txt = f"({_fmt_lin_expr_plain(a1, var, b1)})/{c_den}"
        rhs_tex = rf"\frac{{{_fmt_lin_expr_tex(a2, var, b2)}}}{{{f_den}}}"
        rhs_txt = f"({_fmt_lin_expr_plain(a2, var, b2)})/{f_den}"
        builder.add_step(
            concepts=[("concept:algebraic_proportion_cross_mul", "algebraic_proportions", 2.3, 4)],
            operations=[op_cross_multiply_proportion([a1, a2, c_den, f_den, abs(b1), abs(b2)], binomial_terms=2)],
        )
        builder.add_step(
            concepts=[("concept:solve_linear_after_cross_mul", "linear_equations", 1.8, 3)],
            operations=[op_integer_arith([abs(a1 * f_den - a2 * c_den), abs(c_den * b2 - f_den * b1)], kind="div")],
        )
        sub_form = "two_linear_binomials"

    prompt_tex = rf"\text{{Solve for }} {var}\text{{ (write as a reduced fraction if needed): }} {lhs_tex} = {rhs_tex}"
    prompt_txt = f"Solve for {var} (write as a reduced fraction if needed): {lhs_txt} = {rhs_txt}"
    ans_tex = _fmt_frac_tex(sol, mixed=False)

    return QuestionInstance(
        archetype_id="prop_solve_binomial_rational",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": "solve_equation", "var": var, "expected": _f_str(sol)},
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 13. prop_word_problem_dosage_exchange_scale
# ---------------------------------------------------------------------------


def _gen_prop_word_problem_dosage_exchange_scale(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if frac < 0.35:
        b_ref = rng.choice([4, 5, 6, 8, 10])
        a_ref = rng.randint(2, 9)
        k = rng.randint(2, 6)
        ctx_id = rng.choice(["dosage", "recipe", "map"])
        if ctx_id == "map":
            c_val = a_ref * k
            ans = Fraction(b_ref * k, 1)
            sent = f"On a map, {a_ref} inches represent {b_ref} miles. How many miles do {c_val} inches represent?"
            a_ref, b_ref = b_ref, a_ref
        elif ctx_id == "dosage":
            c_val = b_ref * k
            ans = Fraction(a_ref * k, 1)
            sent = f"A medicine calls for {a_ref} milliliters for every {b_ref} kilograms of weight. How many milliliters are needed for {c_val} kilograms?"
        else:
            c_val = b_ref * k
            ans = Fraction(a_ref * k, 1)
            sent = f"A recipe uses {a_ref} cups of oats for every {b_ref} muffins. How many cups of oats are needed for {c_val} muffins?"
        prompt_tex = rf"\text{{{sent}}}"
        prompt_txt = sent
        ans_tex = str(ans.numerator)
        knobs: dict[str, Any] = {"mode": "scale_word", "a_ref": str(a_ref), "b_ref": str(b_ref), "c_val": str(c_val), "expected": _f_str(ans)}
        builder.add_step(
            concepts=[("concept:proportion_word_setup", "proportions_rates", 1.9, 3), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_cross_multiply_proportion([a_ref, b_ref, c_val])],
        )
        sub_form = "integer_scale_word"
    elif frac < 0.72:
        b_ref = rng.choice([8, 12, 16, 20, 24])
        a_ref = rng.randint(15, 45) * 5
        c_val = b_ref + rng.choice([4, 6, 8, 10, 12])
        ans = Fraction(a_ref * c_val, b_ref)
        ans_tex, _ = _fmt_exact_dec_or_frac(ans)
        sent = f"A {b_ref}-ounce smoothie contains {a_ref} calories. How many calories are in a {c_val}-ounce smoothie?"
        prompt_tex = rf"\text{{{sent}}}"
        prompt_txt = sent
        knobs = {"mode": "scale_word", "a_ref": str(a_ref), "b_ref": str(b_ref), "c_val": str(c_val), "expected": _f_str(ans)}
        builder.add_step(
            concepts=[("concept:proportion_word_setup", "proportions_rates", 2.1, 3), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_cross_multiply_proportion([a_ref, b_ref, c_val])],
            traps=[TRAP_RATE_RECIPROCAL_DIRECTION],
        )
        sub_form = "rational_scale_word"
        ctx_id = "nutrition"
    else:
        rate_cents = rng.randint(115, 1950)
        a_ref_f = Fraction(rate_cents, 100)
        b_ref = 1
        c_val = rng.randint(120, 450) if not has_frac_dec else Fraction(rng.randint(25, 95), 2)
        c_f = Fraction(c_val)
        extra_add = rng.choice([0, 1]) == 1
        base_calc = a_ref_f * c_f
        delta_val = Fraction(rng.randint(15, 80), 1) if extra_add else Fraction(0, 1)
        ans = base_calc + delta_val
        rate_s = _fmt_dec(Decimal(rate_cents) / Decimal(100))
        c_s = _fmt_dec(Decimal(c_f.numerator) / Decimal(c_f.denominator))
        ans_tex, _ = _fmt_exact_dec_or_frac(ans)
        if extra_add:
            sent = f"At an exchange rate of 1 U.S. dollar to {rate_s} pesos, a traveler converts {c_s} dollars and already holds {delta_val.numerator} pesos. How many pesos does the traveler have in total?"
            knobs = {"mode": "scale_word", "a_ref": _f_str(a_ref_f), "b_ref": "1", "c_val": _f_str(c_f), "add_base": _f_str(delta_val), "expected": _f_str(ans)}
        else:
            sent = f"At an exchange rate of 1 U.S. dollar to {rate_s} pesos, how many pesos equal {c_s} U.S. dollars?"
            knobs = {"mode": "scale_word", "a_ref": _f_str(a_ref_f), "b_ref": "1", "c_val": _f_str(c_f), "expected": _f_str(ans)}
        prompt_tex = rf"\text{{{sent}}}"
        prompt_txt = sent
        builder.add_step(
            concepts=[("concept:proportion_word_setup", "proportions_rates", 2.2, 3), ("concept:word_problem_setup", "word_problem", 1.5, 2)],
            operations=[op_ratio_scale_or_reduce([float(a_ref_f), float(c_f)], non_integer_terms=True)],
        )
        builder.add_step(
            concepts=[("concept:currency_decimal_total", "proportions_rates", 1.8, 3)],
            operations=[op_decimal_arith([len(rate_s.replace(".", "")), len(c_s.replace(".", ""))], [2, 1 if "." in c_s else 0], kind="mul")],
        )
        sub_form = "decimal_exchange_two_step"
        ctx_id = "exchange"

    return QuestionInstance(
        archetype_id="prop_word_problem_dosage_exchange_scale",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        context_id=ctx_id,
    )


# ---------------------------------------------------------------------------
# 14. prop_similar_figures_missing_side (SVG: similar_figures_pair_figure)
# ---------------------------------------------------------------------------


def _gen_prop_similar_figures_missing_side(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)

    shape = rng.choice(["triangle", "rectangle"])
    if shape == "triangle":
        s_labs, l_labs = ("A", "B", "C"), ("D", "E", "F")
        s_keys, l_keys = ("AB", "BC", "CA"), ("DE", "EF", "FD")
        base_sides = [rng.randint(3, 7), rng.randint(4, 9), rng.randint(5, 10)]
        # Ensure strict triangle inequality
        base_sides[2] = min(base_sides[2], base_sides[0] + base_sides[1] - 1)
    else:
        s_labs, l_labs = ("A", "B", "C", "D"), ("P", "Q", "R", "S")
        s_keys, l_keys = ("AB", "BC"), ("PQ", "QR")
        w, h = rng.randint(3, 8), rng.randint(5, 11)
        if w == h:
            h += 2
        base_sides = [w, h]

    if frac < 0.35:
        scale = Fraction(rng.randint(2, 5), 1)
        s_lbls = {k: str(v) for k, v in zip(s_keys, base_sides)}
        l_lbls = {l_keys[0]: str((Fraction(base_sides[0]) * scale).numerator), l_keys[1]: "?"}
        fig = similar_figures_pair_figure(
            shape=shape,
            small_labels=s_labs,
            large_labels=l_labs,
            small_side_labels=s_lbls,
            large_side_labels=l_lbls,
            scale_factor=float(scale),
        )
        ans = Fraction(base_sides[1]) * scale
        ans_tex, _ = _fmt_exact_dec_or_frac(ans)
        s_name = "".join(s_labs)
        l_name = "".join(l_labs)
        prompt_tex = (
            rf"\text{{{shape.title()} }} {s_name}\text{{ is similar to {shape} }} {l_name}\text{{. "
            rf"Given }} {s_keys[0]} = {base_sides[0]},\; {s_keys[1]} = {base_sides[1]}\text{{, and }} "
            rf"{l_keys[0]} = {l_lbls[l_keys[0]]}\text{{, find }} {l_keys[1]}\text{{.}}"
        )
        prompt_txt = f"{shape.title()} {s_name} is similar to {shape} {l_name}. Given {s_keys[0]} = {base_sides[0]}, {s_keys[1]} = {base_sides[1]}, and {l_keys[0]} = {l_lbls[l_keys[0]]}, find {l_keys[1]}."
        knobs: dict[str, Any] = {"mode": "similar_side", "scale": _f_str(scale), "base_side": str(base_sides[1]), "has_diagram": True}
        builder.add_step(
            concepts=[("concept:similar_figure_proportion", "similar_figures", 2.0, 3)],
            operations=[op_cross_multiply_proportion([base_sides[0], base_sides[1], float(scale)])],
        )
        sub_form = f"{shape}_int_scale"
    elif frac < 0.72:
        scale = rng.choice([Fraction(3, 2), Fraction(5, 2), Fraction(4, 3), Fraction(5, 3), Fraction(5, 4), Fraction(7, 4)])
        s_f = [Fraction(v, 1) for v in base_sides]
        if has_frac_dec:
            s_f = [v + Fraction(1, 2) for v in s_f]
        l_known = s_f[0] * scale
        ans = s_f[1] * scale
        s0_t, s0_p = _fmt_exact_dec_or_frac(s_f[0])
        s1_t, s1_p = _fmt_exact_dec_or_frac(s_f[1])
        lk_t, lk_p = _fmt_exact_dec_or_frac(l_known)
        ans_tex, _ = _fmt_exact_dec_or_frac(ans)
        s_lbls = {k: _fmt_exact_dec_or_frac(v)[1] for k, v in zip(s_keys, s_f)}
        l_lbls = {l_keys[0]: lk_p, l_keys[1]: "?"}
        fig = similar_figures_pair_figure(
            shape=shape,
            small_labels=s_labs,
            large_labels=l_labs,
            small_side_labels=s_lbls,
            large_side_labels=l_lbls,
            scale_factor=float(scale),
        )
        s_name = "".join(s_labs)
        l_name = "".join(l_labs)
        prompt_tex = (
            rf"\text{{{shape.title()} }} {s_name}\text{{ is similar to {shape} }} {l_name}\text{{. "
            rf"Given }} {s_keys[0]} = {s0_t},\; {s_keys[1]} = {s1_t}\text{{, and }} {l_keys[0]} = {lk_t}\text{{, "
            rf"find }} {l_keys[1]}\text{{ (as a reduced fraction or exact decimal).}}"
        )
        prompt_txt = f"{shape.title()} {s_name} is similar to {shape} {l_name}. Given {s_keys[0]} = {s0_p}, {s_keys[1]} = {s1_p}, and {l_keys[0]} = {lk_p}, find {l_keys[1]} (as a reduced fraction or exact decimal)."
        knobs = {"mode": "similar_side", "scale": _f_str(scale), "base_side": _f_str(s_f[1]), "has_diagram": True}
        builder.add_step(
            concepts=[("concept:similar_figure_proportion", "similar_figures", 2.2, 3)],
            operations=[op_cross_multiply_proportion([float(s_f[0]), float(s_f[1]), float(l_known)])],
            traps=[TRAP_SIMILAR_CORRESPONDENCE_MISMATCH],
        )
        sub_form = f"{shape}_rational_scale"
    else:
        scale = rng.choice([Fraction(3, 2), Fraction(5, 2), Fraction(4, 3), Fraction(5, 4), Fraction(7, 3)])
        perim_sides = base_sides if shape == "triangle" else [base_sides[0], base_sides[1], base_sides[0], base_sides[1]]
        s_lbls = {k: str(v) for k, v in zip(s_keys, base_sides)}
        lk = base_sides[0] * scale
        lk_t, lk_p = _fmt_exact_dec_or_frac(lk)
        l_lbls = {l_keys[0]: lk_p}
        fig = similar_figures_pair_figure(
            shape=shape,
            small_labels=s_labs,
            large_labels=l_labs,
            small_side_labels=s_lbls,
            large_side_labels=l_lbls,
            scale_factor=float(scale),
        )
        ans = sum((Fraction(v) for v in perim_sides), Fraction(0)) * scale
        ans_tex, _ = _fmt_exact_dec_or_frac(ans)
        s_name = "".join(s_labs)
        l_name = "".join(l_labs)
        sides_desc = ", ".join(f"{k} = {v}" for k, v in zip(s_keys, base_sides))
        prompt_tex = (
            rf"\text{{{shape.title()} }} {s_name}\text{{ with sides }} {sides_desc}\text{{ is similar to {shape} }} {l_name}\text{{. "
            rf"If }} {l_keys[0]} = {lk_t}\text{{, find the perimeter of }} {l_name}\text{{.}}"
        )
        prompt_txt = f"{shape.title()} {s_name} with sides {sides_desc} is similar to {shape} {l_name}. If {l_keys[0]} = {lk_p}, find the perimeter of {l_name}."
        knobs = {"mode": "similar_perimeter", "scale": _f_str(scale), "small_sides": [str(v) for v in perim_sides], "has_diagram": True}
        builder.add_step(
            concepts=[("concept:similar_figure_proportion", "similar_figures", 2.1, 3)],
            operations=[op_ratio_scale_or_reduce([base_sides[0], float(lk)], scale_factor=scale.numerator)],
            traps=[TRAP_SIMILAR_CORRESPONDENCE_MISMATCH],
        )
        builder.add_step(
            concepts=[("concept:similar_perimeter_scaling", "similar_figures", 2.0, 3)],
            operations=[op_cross_multiply_proportion([sum(perim_sides), base_sides[0], float(lk)])],
        )
        sub_form = f"{shape}_perimeter"

    return QuestionInstance(
        archetype_id="prop_similar_figures_missing_side",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        extra_metadata=fig.to_metadata(),
    )


# ---------------------------------------------------------------------------
# 15. prop_similar_triangles_indirect_measurement
# ---------------------------------------------------------------------------


def _gen_prop_similar_triangles_indirect_measurement(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=3)
    obj_name = rng.choice(["tree", "flagpole", "lamppost", "tower", "statue"])

    if frac < 0.35:
        person_h = rng.randint(4, 6)
        person_s = rng.choice([4, 5, 6, 8])
        k = rng.randint(2, 6)
        obj_s = person_s * k
        obj_h = Fraction(person_h * k, 1)
        prompt_tex = rf"\text{{A {person_h}-foot-tall person casts a {person_s}-foot shadow at the same time a {obj_name} casts a {obj_s}-foot shadow. Find the height of the {obj_name} (in feet).}}"
        prompt_txt = f"A {person_h}-foot-tall person casts a {person_s}-foot shadow at the same time a {obj_name} casts a {obj_s}-foot shadow. Find the height of the {obj_name} (in feet)."
        knobs: dict[str, Any] = {"mode": "similar_side", "scale": str(k), "base_side": str(person_h)}
        builder.add_step(
            concepts=[("concept:shadow_indirect_measurement", "similar_figures", 1.9, 3), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_cross_multiply_proportion([person_h, person_s, obj_s])],
        )
        sub_form = "shadow_int_scale"
    elif frac < 0.72:
        p_h = Fraction(rng.randint(5, 6), 1) + (Fraction(1, 2) if has_frac_dec else Fraction(0))
        p_s = rng.choice([4, 6, 8, 9, 10])
        obj_s = rng.randint(15, 42)
        while obj_s % p_s == 0:
            obj_s += 1
        scale = Fraction(obj_s, p_s)
        obj_h = p_h * scale
        ph_t, ph_p = _fmt_exact_dec_or_frac(p_h)
        prompt_tex = rf"\text{{A }} {ph_t}\text{{-foot post casts a {p_s}-foot shadow. Nearby, a {obj_name} casts a {obj_s}-foot shadow. Find the height of the {obj_name} (in feet).}}"
        prompt_txt = f"A {ph_p}-foot post casts a {p_s}-foot shadow. Nearby, a {obj_name} casts a {obj_s}-foot shadow. Find the height of the {obj_name} (in feet)."
        knobs = {"mode": "similar_side", "scale": _f_str(scale), "base_side": _f_str(p_h)}
        builder.add_step(
            concepts=[("concept:shadow_indirect_measurement", "similar_figures", 2.1, 3), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_cross_multiply_proportion([float(p_h), p_s, obj_s])],
            traps=[TRAP_SIMILAR_CORRESPONDENCE_MISMATCH],
        )
        sub_form = "shadow_rational_scale"
    else:
        person_in = rng.choice([60, 66, 72, 78])
        person_ft = Fraction(person_in, 12)
        person_s = rng.choice([4, 5, 6, 8, 9])
        obj_s = rng.randint(18, 48)
        scale = Fraction(obj_s, person_s)
        obj_h = person_ft * scale
        prompt_tex = (
            rf"\text{{A person who is {person_in} inches tall casts a {person_s}-foot shadow. "
            rf"At the same time, a {obj_name} casts a {obj_s}-foot shadow. Find the height of the {obj_name} (in feet).}}"
        )
        prompt_txt = f"A person who is {person_in} inches tall casts a {person_s}-foot shadow. At the same time, a {obj_name} casts a {obj_s}-foot shadow. Find the height of the {obj_name} (in feet)."
        knobs = {"mode": "similar_side", "scale": _f_str(scale), "base_side": _f_str(person_ft)}
        builder.add_step(
            concepts=[("concept:unit_align_before_ratio", "ratios_proportions", 1.9, 2)],
            operations=[op_unit_factor_chain(1, [12])],
            traps=[TRAP_UNIT_FACTOR_INVERTED],
        )
        builder.add_step(
            concepts=[("concept:shadow_indirect_measurement", "similar_figures", 2.2, 3), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_cross_multiply_proportion([float(person_ft), person_s, obj_s])],
            traps=[TRAP_SIMILAR_CORRESPONDENCE_MISMATCH],
        )
        sub_form = "shadow_with_unit_conversion"

    ans_tex, _ = _fmt_exact_dec_or_frac(obj_h)
    return QuestionInstance(
        archetype_id="prop_similar_triangles_indirect_measurement",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        context_id=obj_name,
    )


# ---------------------------------------------------------------------------
# 16. drt_single_trip_and_two_leg_average
# ---------------------------------------------------------------------------


def _gen_drt_single_trip_and_two_leg_average(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=4)
    vehicle = rng.choice(["bicycle", "train", "car", "ferry", "scooter"])

    if frac < 0.35:
        r = rng.randint(12, 65)
        t = Fraction(rng.randint(2, 6), 1) + (Fraction(1, 2) if has_frac_dec else Fraction(0))
        d = r * t
        t_tex, t_txt = _fmt_exact_dec_or_frac(t)
        d_tex, d_txt = _fmt_exact_dec_or_frac(d)
        if rng.random() < 0.5:
            prompt_tex = rf"\text{{A {vehicle} travels at a uniform rate of {r} mph for }} {t_tex}\text{{ hours. Find the distance traveled (in miles).}}"
            prompt_txt = f"A {vehicle} travels at a uniform rate of {r} mph for {t_txt} hours. Find the distance traveled (in miles)."
            ans_tex = d_tex
            knobs: dict[str, Any] = {"kind": "single_d", "r": str(r), "t": _f_str(t)}
        else:
            prompt_tex = rf"\text{{A {vehicle} travels }} {d_tex}\text{{ miles at a uniform rate of {r} mph. Find the travel time (in hours).}}"
            prompt_txt = f"A {vehicle} travels {d_txt} miles at a uniform rate of {r} mph. Find the travel time (in hours)."
            ans_tex = t_tex
            knobs = {"kind": "single_t", "d": _f_str(d), "r": str(r)}
        builder.add_step(
            concepts=[("concept:uniform_motion_drt", "uniform_motion", 1.8, 4), ("concept:word_problem_setup", "word_problem", 1.3, 2)],
            operations=[op_integer_arith([r, int(t.numerator)], kind="mul")],
        )
        sub_form = "single_trip_hours"
    elif frac < 0.72:
        mins = rng.choice([15, 20, 30, 40, 45, 75, 90, 105, 150])
        t = Fraction(mins, 60)
        r = rng.randint(12, 72)
        while (r * t).denominator != 1:
            r += 1
        d = r * t
        prompt_tex = rf"\text{{A {vehicle} moves at a constant rate of {r} mph for {mins} minutes. How many miles does it travel?}}"
        prompt_txt = f"A {vehicle} moves at a constant rate of {r} mph for {mins} minutes. How many miles does it travel?"
        ans_tex = str(d.numerator)
        knobs = {"kind": "single_d", "r": str(r), "t": _f_str(t)}
        builder.add_step(
            concepts=[("concept:uniform_motion_drt", "uniform_motion", 2.1, 4), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_unit_factor_chain(1, [60]), op_integer_arith([r, mins], kind="mul")],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        sub_form = "minutes_to_hours"
    else:
        r1 = rng.randint(25, 55)
        r2 = rng.randint(35, 70)
        t1 = rng.randint(1, 3)
        t2 = rng.randint(2, 4)
        d1, d2 = r1 * t1, r2 * t2
        avg = Fraction(d1 + d2, t1 + t2)
        ans_tex, _ = _fmt_exact_dec_or_frac(avg)
        prompt_tex = (
            rf"\text{{A {vehicle} travels {d1} miles in {t1} hours and then {d2} miles in {t2} hours. "
            rf"Find the average speed for the entire trip (in mph, as a reduced fraction or exact decimal).}}"
        )
        prompt_txt = f"A {vehicle} travels {d1} miles in {t1} hours and then {d2} miles in {t2} hours. Find the average speed for the entire trip (in mph, as a reduced fraction or exact decimal)."
        knobs = {"kind": "two_leg_avg", "d1": str(d1), "d2": str(d2), "t1": str(t1), "t2": str(t2)}
        builder.add_step(
            concepts=[("concept:two_leg_total_dist_time", "uniform_motion", 2.1, 4)],
            operations=[op_integer_arith([d1, d2], kind="add_sub")],
        )
        builder.add_step(
            concepts=[("concept:average_speed_definition", "uniform_motion", 2.2, 4)],
            operations=[op_ratio_scale_or_reduce([d1 + d2, t1 + t2], scale_factor=max(1, math.gcd(d1 + d2, t1 + t2)))],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        sub_form = "two_leg_average_speed"

    return QuestionInstance(
        archetype_id="drt_single_trip_and_two_leg_average",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
        context_id=vehicle,
    )


# ---------------------------------------------------------------------------
# 17. drt_linear_opposite_and_toward_meeting
# ---------------------------------------------------------------------------


def _gen_drt_linear_opposite_and_toward_meeting(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=4)

    if frac < 0.35:
        r1 = rng.randint(40, 68)
        r2 = rng.randint(45, 75)
        t = Fraction(rng.randint(2, 6), 1) + (Fraction(1, 2) if has_frac_dec else Fraction(0))
        dist = (r1 + r2) * t
        d_s, _ = _fmt_exact_dec_or_frac(dist)
        ans_tex, _ = _fmt_exact_dec_or_frac(t)
        prompt_tex = (
            rf"\text{{Two trucks leave a rest area at the same time traveling in opposite directions at {r1} mph and {r2} mph. "
            rf"In how many hours will they be }} {d_s}\text{{ miles apart?}}"
        )
        prompt_txt = f"Two trucks leave a rest area at the same time traveling in opposite directions at {r1} mph and {r2} mph. In how many hours will they be {d_s} miles apart?"
        knobs: dict[str, Any] = {"kind": "meet_time", "r1": str(r1), "r2": str(r2), "dist": _f_str(dist)}
        builder.add_step(
            concepts=[("concept:uniform_motion_opposite_sum", "uniform_motion", 2.0, 4), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_integer_arith([r1, r2, int(dist.numerator)], kind="div")],
        )
        sub_form = "simultaneous_find_time"
    elif frac < 0.72:
        r_slow = rng.randint(35, 62)
        dr = rng.randint(5, 18)
        t = Fraction(rng.randint(2, 5), 1) + (Fraction(1, 2) if has_frac_dec else Fraction(0))
        dist = (2 * r_slow + dr) * t
        t_s, _ = _fmt_exact_dec_or_frac(t)
        d_s, _ = _fmt_exact_dec_or_frac(dist)
        ans_tex = str(r_slow)
        prompt_tex = (
            rf"\text{{Two cars leave cities }} {d_s}\text{{ miles apart at the same time and meet after }} {t_s}\text{{ hours. "
            rf"One car travels {dr} mph faster than the other. Find the speed of the slower car (in mph).}}"
        )
        prompt_txt = f"Two cars leave cities {d_s} miles apart at the same time and meet after {t_s} hours. One car travels {dr} mph faster than the other. Find the speed of the slower car (in mph)."
        knobs = {"kind": "meet_rate", "t1": _f_str(t), "t2": _f_str(t), "dr": str(dr), "dist": _f_str(dist)}
        builder.add_step(
            concepts=[("concept:uniform_motion_opposite_sum", "uniform_motion", 2.2, 4), ("concept:linear_eq_setup", "linear_equations", 1.7, 3)],
            operations=[op_integer_arith([int(dist.numerator), dr, r_slow], kind="div")],
        )
        sub_form = "simultaneous_find_rate"
    else:
        r_slow = rng.randint(40, 66)
        dr = rng.randint(6, 20)
        t1 = Fraction(rng.randint(2, 4), 1)
        t2 = t1 + Fraction(rng.choice([1, 2]), 2 if has_frac_dec else 1)
        dist = r_slow * t1 + (r_slow + dr) * t2
        t1_s, _ = _fmt_exact_dec_or_frac(t1)
        t2_s, _ = _fmt_exact_dec_or_frac(t2)
        d_s, _ = _fmt_exact_dec_or_frac(dist)
        ans_tex = str(r_slow)
        prompt_tex = (
            rf"\text{{Two drivers start }} {d_s}\text{{ miles apart and drive toward each other. "
            rf"The slower driver travels for }} {t1_s}\text{{ hours, while the faster driver (moving {dr} mph faster) travels for }} "
            rf"{t2_s}\text{{ hours before they meet. Find the slower driver's speed (in mph).}}"
        )
        prompt_txt = f"Two drivers start {d_s} miles apart and drive toward each other. The slower driver travels for {t1_s} hours, while the faster driver (moving {dr} mph faster) travels for {t2_s} hours before they meet. Find the slower driver's speed (in mph)."
        knobs = {"kind": "meet_rate", "t1": _f_str(t1), "t2": _f_str(t2), "dr": str(dr), "dist": _f_str(dist)}
        builder.add_step(
            concepts=[("concept:uniform_motion_staggered_meeting", "uniform_motion", 2.4, 4), ("concept:word_problem_setup", "word_problem", 1.5, 2)],
            operations=[op_integer_arith([int(dist.numerator), dr], kind="add_sub")],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        builder.add_step(
            concepts=[("concept:linear_eq_setup", "linear_equations", 1.9, 3)],
            operations=[op_cross_multiply_proportion([int(dist.numerator), r_slow, dr], binomial_terms=1)],
        )
        sub_form = "staggered_meeting"

    return QuestionInstance(
        archetype_id="drt_linear_opposite_and_toward_meeting",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 18. drt_linear_equal_distance_and_two_leg_rates
# ---------------------------------------------------------------------------


def _gen_drt_linear_equal_distance_and_two_leg_rates(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=4)

    if frac < 0.35:
        t2 = rng.randint(2, 5)
        t1 = t2 + rng.randint(1, 3)
        # r_slow * t1 = (r_slow + dr) * t2 -> r_slow = dr * t2 / (t1 - t2)
        diff_t = t1 - t2
        r_slow = rng.randint(2, 12) * max(2, 4 // math.gcd(4, t2))
        if (r_slow * diff_t) % t2 != 0:
            r_slow = t2 * rng.randint(3, 10)
        dr = (r_slow * diff_t) // t2
        ans_tex = str(r_slow)
        prompt_tex = (
            rf"\text{{A local train takes {t1} hours to travel the same distance an express train travels in {t2} hours. "
            rf"The express train is {dr} mph faster than the local train. Find the speed of the local train (in mph).}}"
        )
        prompt_txt = f"A local train takes {t1} hours to travel the same distance an express train travels in {t2} hours. The express train is {dr} mph faster than the local train. Find the speed of the local train (in mph)."
        knobs: dict[str, Any] = {"kind": "equal_dist_rate", "t1": str(t1), "t2": str(t2), "dr": str(dr)}
        builder.add_step(
            concepts=[("concept:uniform_motion_equal_distance", "uniform_motion", 2.0, 4), ("concept:linear_eq_setup", "linear_equations", 1.7, 3)],
            operations=[op_integer_arith([t1, t2, dr], kind="mul")],
        )
        sub_form = "equal_dist_hours"
    elif frac < 0.72:
        m1, m2 = rng.choice([(45, 30), (60, 40), (50, 30), (40, 25), (36, 24), (48, 32), (30, 15)])
        t1, t2 = Fraction(m1, 60), Fraction(m2, 60)
        diff = m1 - m2
        k = rng.randint(2, 12)
        r_slow = (m2 // math.gcd(m2, diff)) * k
        dr = (r_slow * diff) // m2
        ans_tex = str(r_slow)
        prompt_tex = (
            rf"\text{{Walking to school takes {m1} minutes, while riding a bike along the same route takes {m2} minutes. "
            rf"If biking is {dr} mph faster than walking, find the walking speed (in mph).}}"
        )
        prompt_txt = f"Walking to school takes {m1} minutes, while riding a bike along the same route takes {m2} minutes. If biking is {dr} mph faster than walking, find the walking speed (in mph)."
        knobs = {"kind": "equal_dist_rate", "t1": _f_str(t1), "t2": _f_str(t2), "dr": str(dr)}
        builder.add_step(
            concepts=[("concept:uniform_motion_equal_distance", "uniform_motion", 2.2, 4)],
            operations=[op_unit_factor_chain(1, [60]), op_integer_arith([m1, m2, dr], kind="div")],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        sub_form = "equal_dist_minutes"
    else:
        r1 = rng.randint(5, 14)
        a_mul = rng.choice([2, 3])
        b_add = rng.choice([-4, -2, 2, 4, 6])
        t1 = Fraction(rng.randint(1, 3), 1) + (Fraction(1, 2) if has_frac_dec else Fraction(0))
        t2 = Fraction(rng.randint(2, 4), 1)
        dist = t1 * r1 + t2 * (a_mul * r1 + b_add)
        t1_s, _ = _fmt_exact_dec_or_frac(t1)
        t2_s, _ = _fmt_exact_dec_or_frac(t2)
        d_s, _ = _fmt_exact_dec_or_frac(dist)
        b_phrase = f"{b_add} mph faster than" if b_add > 0 else f"{-b_add} mph slower than"
        ans_tex = str(r1)
        prompt_tex = (
            rf"\text{{An athlete runs for }} {t1_s}\text{{ hours and then bikes for }} {t2_s}\text{{ hours, "
            rf"covering }} {d_s}\text{{ miles total. The biking speed is {b_phrase} {a_mul} times the running speed. "
            rf"Find the running speed (in mph).}}"
        )
        prompt_txt = f"An athlete runs for {t1_s} hours and then bikes for {t2_s} hours, covering {d_s} miles total. The biking speed is {b_phrase} {a_mul} times the running speed. Find the running speed (in mph)."
        knobs = {"kind": "two_stage_linear", "t1": _f_str(t1), "t2": _f_str(t2), "a_mul": str(a_mul), "b_add": str(b_add), "dist": _f_str(dist)}
        builder.add_step(
            concepts=[("concept:uniform_motion_two_stage", "uniform_motion", 2.3, 4), ("concept:word_problem_setup", "word_problem", 1.5, 2)],
            operations=[op_integer_arith([int(dist.numerator), abs(b_add), a_mul], kind="mul")],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        builder.add_step(
            concepts=[("concept:linear_eq_setup", "linear_equations", 1.9, 3)],
            operations=[op_cross_multiply_proportion([int(dist.numerator), r1, a_mul], binomial_terms=1)],
        )
        sub_form = "two_stage_triathlon"

    return QuestionInstance(
        archetype_id="drt_linear_equal_distance_and_two_leg_rates",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 19. drt_rational_wind_current_and_total_time
# ---------------------------------------------------------------------------


def _gen_drt_rational_wind_current_and_total_time(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)

    if frac < 0.35:
        c = rng.randint(2, 8)
        r = c + rng.randint(6, 22)
        t = rng.randint(2, 5)
        d1 = (r - c) * t
        d2 = (r + c) * t
        mode_ctx = rng.choice([("boat", "current", "upstream", "downstream"), ("plane", "wind", "into a headwind", "with a tailwind")])
        if mode_ctx[0] == "plane":
            c = rng.choice([20, 25, 30, 40])
            r = rng.randint(120, 260)
            t = rng.choice([2, 3, 4])
            d1, d2 = (r - c) * t, (r + c) * t
        ans_tex = str(r)
        prompt_tex = (
            rf"\text{{A {mode_ctx[0]} travels {d1} miles {mode_ctx[2]} ({c} mph {mode_ctx[1]}) in the same time "
            rf"it travels {d2} miles {mode_ctx[3]}. Find the speed of the {mode_ctx[0]} in still conditions (in mph).}}"
        )
        prompt_txt = f"A {mode_ctx[0]} travels {d1} miles {mode_ctx[2]} ({c} mph {mode_ctx[1]}) in the same time it travels {d2} miles {mode_ctx[3]}. Find the speed of the {mode_ctx[0]} in still conditions (in mph)."
        knobs: dict[str, Any] = {"kind": "wind_equal_time", "d1": str(d1), "d2": str(d2), "current": str(c)}
        builder.add_step(
            concepts=[("concept:rational_motion_equal_time", "rational_motion_equations", 2.3, 5), ("concept:word_problem_setup", "word_problem", 1.5, 2)],
            operations=[op_cross_multiply_proportion([d1, d2, c], binomial_terms=1)],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        sub_form = "equal_time_wind_current"
    elif frac < 0.72:
        c = rng.randint(2, 6)
        r = c + rng.randint(4, 14)
        denom_base = r * r - c * c
        g = math.gcd(denom_base, 2 * r)
        d_min = denom_base // g
        mult = rng.randint(1, 3)
        while d_min * mult > 360 and mult > 1:
            mult -= 1
        d = d_min * mult
        total_t = Fraction(2 * r * mult, g)
        # Keep total_t integer or clean half-hour
        while total_t.denominator not in (1, 2):
            c = rng.choice([2, 3, 4, 5])
            r = rng.choice([c + 4, c + 6, c + 8, c + 10])
            denom_base = r * r - c * c
            g = math.gcd(denom_base, 2 * r)
            d = denom_base // g
            total_t = Fraction(2 * r, g)
        t_s, _ = _fmt_exact_dec_or_frac(total_t)
        ans_tex = str(r)
        prompt_tex = (
            rf"\text{{A boat travels {d} miles upstream and {d} miles back downstream in a {c} mph current. "
            rf"The total round-trip time is }} {t_s}\text{{ hours. Find the speed of the boat in still water (in mph).}}"
        )
        prompt_txt = f"A boat travels {d} miles upstream and {d} miles back downstream in a {c} mph current. The total round-trip time is {t_s} hours. Find the speed of the boat in still water (in mph)."
        knobs = {"kind": "wind_round_trip", "d": str(d), "current": str(c), "total_t": _f_str(total_t)}
        builder.add_step(
            concepts=[("concept:rational_motion_total_time", "rational_motion_equations", 2.5, 5)],
            operations=[op_cross_multiply_proportion([d, c, float(total_t)], binomial_terms=2)],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        builder.add_step(
            concepts=[("concept:reject_negative_rate_root", "uniform_motion", 1.9, 4)],
            operations=[op_integer_arith([r, c, d], kind="div")],
        )
        sub_form = "round_trip_total_time"
    else:
        r1 = rng.randint(4, 12)
        dr = rng.randint(3, 12)
        t1 = Fraction(rng.choice([2, 3, 4, 5]), 2)
        t2 = Fraction(rng.choice([2, 3, 4, 5]), 2)
        d1 = r1 * t1
        d2 = (r1 + dr) * t2
        while d1.denominator != 1 or d2.denominator != 1:
            t1 = Fraction(rng.randint(1, 3), 1)
            t2 = Fraction(rng.randint(1, 3), 1)
            d1, d2 = r1 * t1, (r1 + dr) * t2
        total_t = t1 + t2
        t_s, _ = _fmt_exact_dec_or_frac(total_t)
        ans_tex = str(r1)
        prompt_tex = (
            rf"\text{{An athlete runs {d1.numerator} miles and then bikes {d2.numerator} miles, taking }} {t_s}\text{{ hours total. "
            rf"Her biking speed is {dr} mph faster than her running speed. Find her running speed (in mph).}}"
        )
        prompt_txt = f"An athlete runs {d1.numerator} miles and then bikes {d2.numerator} miles, taking {t_s} hours total. Her biking speed is {dr} mph faster than her running speed. Find her running speed (in mph)."
        knobs = {"kind": "two_leg_total_time", "d1": str(d1.numerator), "d2": str(d2.numerator), "dr": str(dr), "total_t": _f_str(total_t)}
        builder.add_step(
            concepts=[("concept:rational_motion_total_time", "rational_motion_equations", 2.6, 5), ("concept:word_problem_setup", "word_problem", 1.5, 2)],
            operations=[op_cross_multiply_proportion([d1.numerator, d2.numerator, dr, float(total_t)], binomial_terms=2)],
            traps=[TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN],
        )
        builder.add_step(
            concepts=[("concept:reject_negative_rate_root", "uniform_motion", 2.1, 4)],
            operations=[op_integer_arith([d1.numerator, d2.numerator, dr], kind="mul")],
        )
        sub_form = "asymmetric_two_leg_rational"

    return QuestionInstance(
        archetype_id="drt_rational_wind_current_and_total_time",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 20. var_direct_linear
# ---------------------------------------------------------------------------


def _gen_var_direct_linear(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=4)
    ind_v, dep_v = pick_var_pair(rng, settings)

    if frac < 0.35:
        k_i = rng.randint(2, 11)
        if has_neg:
            k_i = -k_i
        k = Fraction(k_i, 1)
        x1 = rng.randint(2, 9)
        y1 = k * x1
        if rng.random() < 0.55:
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies directly with }} {ind_v}\text{{ and }} {dep_v} = {y1.numerator}\text{{ when }} {ind_v} = {x1}\text{{, write the equation relating }} {dep_v}\text{{ and }} {ind_v}\text{{.}}"
            prompt_txt = f"If {dep_v} varies directly with {ind_v} and {dep_v} = {y1.numerator} when {ind_v} = {x1}, write the equation relating {dep_v} and {ind_v}."
            ans_tex = f"{dep_v} = {_fmt_linear_coeff_tex(k, ind_v)}"
            ask = "equation"
            knobs: dict[str, Any] = {
                "ask": "equation",
                "k": _f_str(k),
                "dep_var": dep_v,
                "num_factors": [[ind_v, 1, "pow"]],
                "den_factors": [],
                "init_inputs": {ind_v: str(x1)},
                "init_y": _f_str(y1),
            }
        else:
            x2 = rng.randint(10, 18)
            y2 = k * x2
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies directly with }} {ind_v}\text{{ and }} {dep_v} = {y1.numerator}\text{{ when }} {ind_v} = {x1}\text{{, find }} {dep_v}\text{{ when }} {ind_v} = {x2}\text{{.}}"
            prompt_txt = f"If {dep_v} varies directly with {ind_v} and {dep_v} = {y1.numerator} when {ind_v} = {x1}, find {dep_v} when {ind_v} = {x2}."
            ans_tex = str(y2.numerator)
            ask = "eval_y"
            knobs = {
                "ask": "eval_y",
                "k": _f_str(k),
                "dep_var": dep_v,
                "num_factors": [[ind_v, 1, "pow"]],
                "den_factors": [],
                "init_inputs": {ind_v: str(x1)},
                "init_y": _f_str(y1),
                "target_inputs": {ind_v: str(x2)},
            }
        builder.add_step(
            concepts=[("concept:direct_variation_model", "direct_inverse_variation", 1.9, 4)],
            operations=[op_variation_k_solve_eval([abs(k_i), x1, abs(y1.numerator)], n_vars=2)],
        )
        sub_form = f"int_k_{ask}"
    elif frac < 0.72:
        p, q = _make_coprime_pair(rng, 2, 9)
        if has_neg:
            p = -p
        k = Fraction(p, q)
        x1 = q * rng.randint(1, 3)
        y1 = k * x1
        if rng.random() < 0.55:
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies directly with }} {ind_v}\text{{ and }} {dep_v} = {y1.numerator}\text{{ when }} {ind_v} = {x1}\text{{, write the equation relating }} {dep_v}\text{{ and }} {ind_v}\text{{.}}"
            prompt_txt = f"If {dep_v} varies directly with {ind_v} and {dep_v} = {y1.numerator} when {ind_v} = {x1}, write the equation relating {dep_v} and {ind_v}."
            ans_tex = f"{dep_v} = {_fmt_linear_coeff_tex(k, ind_v)}"
            ask = "equation"
            knobs = {
                "ask": "equation",
                "k": _f_str(k),
                "dep_var": dep_v,
                "num_factors": [[ind_v, 1, "pow"]],
                "den_factors": [],
                "init_inputs": {ind_v: str(x1)},
                "init_y": _f_str(y1),
            }
        else:
            x2 = rng.randint(5, 19)
            if has_frac_dec:
                x2 = rng.randint(3, 15)
            y2 = k * x2
            ans_tex, _ = _fmt_exact_dec_or_frac(y2)
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies directly with }} {ind_v}\text{{ and }} {dep_v} = {y1.numerator}\text{{ when }} {ind_v} = {x1}\text{{, find }} {dep_v}\text{{ when }} {ind_v} = {x2}\text{{.}}"
            prompt_txt = f"If {dep_v} varies directly with {ind_v} and {dep_v} = {y1.numerator} when {ind_v} = {x1}, find {dep_v} when {ind_v} = {x2}."
            ask = "eval_y"
            knobs = {
                "ask": "eval_y",
                "k": _f_str(k),
                "dep_var": dep_v,
                "num_factors": [[ind_v, 1, "pow"]],
                "den_factors": [],
                "init_inputs": {ind_v: str(x1)},
                "init_y": _f_str(y1),
                "target_inputs": {ind_v: str(x2)},
            }
        builder.add_step(
            concepts=[("concept:direct_variation_model", "direct_inverse_variation", 2.1, 4)],
            operations=[op_variation_k_solve_eval([abs(p), q, x1, abs(y1.numerator)], n_vars=2)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        sub_form = f"rational_k_{ask}"
    else:
        p = rng.randint(3, 19)
        if has_neg:
            p = -p
        q = rng.choice([2, 4, 5]) if has_frac_dec else 1
        k = Fraction(p, q)
        x1 = q * rng.randint(4, 15)
        y1 = k * x1
        x2 = q * rng.randint(16, 35)
        y2 = k * x2
        y1_s, _ = _fmt_exact_dec_or_frac(y1)
        y2_s, _ = _fmt_exact_dec_or_frac(y2)
        ans_tex = str(x2)
        ctx = rng.choice([
            ("calories", "calories burned", "minutes of exercise"),
            ("spring", "spring stretch (cm)", "hanging mass (kg)"),
            ("fuel", "miles driven", "gallons of fuel"),
        ])
        prompt_tex = (
            rf"\text{{The {ctx[1]} varies directly with the {ctx[2]}. "
            rf"A value of }} {y1_s}\text{{ corresponds to {x1}. Find the {ctx[2]} for a value of }} {y2_s}\text{{.}}"
        )
        prompt_txt = f"The {ctx[1]} varies directly with the {ctx[2]}. A value of {y1_s} corresponds to {x1}. Find the {ctx[2]} for a value of {y2_s}."
        knobs = {
            "ask": "eval_x",
            "k": _f_str(k),
            "dep_var": dep_v,
            "target_var": ind_v,
            "num_factors": [[ind_v, 1, "pow"]],
            "den_factors": [],
            "init_inputs": {ind_v: str(x1)},
            "init_y": _f_str(y1),
            "target_y": _f_str(y2),
        }
        builder.add_step(
            concepts=[("concept:direct_variation_model", "direct_inverse_variation", 2.0, 4)],
            operations=[op_variation_k_solve_eval([abs(p), x1, float(abs(y1))], n_vars=2)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        builder.add_step(
            concepts=[("concept:solve_direct_for_input", "direct_inverse_variation", 2.0, 4), ("concept:word_problem_setup", "word_problem", 1.4, 2)],
            operations=[op_cross_multiply_proportion([float(abs(y1)), x1, float(abs(y2))])],
        )
        sub_form = "applied_solve_input"

    return QuestionInstance(
        archetype_id="var_direct_linear",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 21. var_inverse_hyperbolic
# ---------------------------------------------------------------------------


def _gen_var_inverse_hyperbolic(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_frac_dec = "mod_fractional_or_decimal_quantities" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=4)
    ind_v, dep_v = pick_var_pair(rng, settings)

    if frac < 0.35:
        x1 = rng.randint(2, 8)
        y1 = rng.randint(3, 12)
        k_i = x1 * y1
        if has_neg:
            y1 = -y1
            k_i = -k_i
        k = Fraction(k_i, 1)
        if rng.random() < 0.55:
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies inversely with }} {ind_v}\text{{ and }} {dep_v} = {y1}\text{{ when }} {ind_v} = {x1}\text{{, write the equation relating }} {dep_v}\text{{ and }} {ind_v}\text{{.}}"
            prompt_txt = f"If {dep_v} varies inversely with {ind_v} and {dep_v} = {y1} when {ind_v} = {x1}, write the equation relating {dep_v} and {ind_v}."
            ans_tex = rf"{dep_v} = -\frac{{{-k_i}}}{{{ind_v}}}" if k_i < 0 else rf"{dep_v} = \frac{{{k_i}}}{{{ind_v}}}"
            ask = "equation"
            knobs: dict[str, Any] = {
                "ask": "equation",
                "k": _f_str(k),
                "dep_var": dep_v,
                "num_factors": [],
                "den_factors": [[ind_v, 1, "pow"]],
                "init_inputs": {ind_v: str(x1)},
                "init_y": str(y1),
            }
        else:
            divs = [d for d in range(2, abs(k_i)) if abs(k_i) % d == 0 and d != x1]
            x2 = rng.choice(divs) if divs else x1
            y2 = k_i // x2
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies inversely with }} {ind_v}\text{{ and }} {dep_v} = {y1}\text{{ when }} {ind_v} = {x1}\text{{, find }} {dep_v}\text{{ when }} {ind_v} = {x2}\text{{.}}"
            prompt_txt = f"If {dep_v} varies inversely with {ind_v} and {dep_v} = {y1} when {ind_v} = {x1}, find {dep_v} when {ind_v} = {x2}."
            ans_tex = str(y2)
            ask = "eval_y"
            knobs = {
                "ask": "eval_y",
                "k": _f_str(k),
                "dep_var": dep_v,
                "num_factors": [],
                "den_factors": [[ind_v, 1, "pow"]],
                "init_inputs": {ind_v: str(x1)},
                "init_y": str(y1),
                "target_inputs": {ind_v: str(x2)},
            }
        builder.add_step(
            concepts=[("concept:inverse_variation_model", "direct_inverse_variation", 2.0, 4)],
            operations=[op_variation_k_solve_eval([abs(k_i), x1, abs(y1)], n_vars=2)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        sub_form = f"int_inverse_{ask}"
    elif frac < 0.72:
        x1 = rng.randint(4, 15)
        y1 = rng.randint(5, 22)
        if has_neg:
            y1 = -y1
        k = Fraction(x1 * y1, 1)
        x2 = rng.randint(6, 25)
        while x2 == x1:
            x2 += 1
        y2 = k / x2
        if has_frac_dec and rng.random() < 0.5:
            x1_f = Fraction(rng.randint(3, 15), 2)
            y1_f = Fraction(rng.randint(4, 18), 1)
            if has_neg:
                y1_f = -y1_f
            k = x1_f * y1_f
            y2 = k / x2
            x1_s, _ = _fmt_exact_dec_or_frac(x1_f)
            ans_tex, _ = _fmt_exact_dec_or_frac(y2)
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies inversely with }} {ind_v}\text{{ and }} {dep_v} = {y1_f.numerator}\text{{ when }} {ind_v} = {x1_s}\text{{, find }} {dep_v}\text{{ when }} {ind_v} = {x2}\text{{.}}"
            prompt_txt = f"If {dep_v} varies inversely with {ind_v} and {dep_v} = {y1_f.numerator} when {ind_v} = {x1_s}, find {dep_v} when {ind_v} = {x2}."
            init_in = {ind_v: _f_str(x1_f)}
            init_y_s = _f_str(y1_f)
        else:
            ans_tex, _ = _fmt_exact_dec_or_frac(y2)
            prompt_tex = rf"\text{{If }} {dep_v}\text{{ varies inversely with }} {ind_v}\text{{ and }} {dep_v} = {y1}\text{{ when }} {ind_v} = {x1}\text{{, find }} {dep_v}\text{{ when }} {ind_v} = {x2}\text{{.}}"
            prompt_txt = f"If {dep_v} varies inversely with {ind_v} and {dep_v} = {y1} when {ind_v} = {x1}, find {dep_v} when {ind_v} = {x2}."
            init_in = {ind_v: str(x1)}
            init_y_s = str(y1)
        knobs = {
            "ask": "eval_y",
            "k": _f_str(k),
            "dep_var": dep_v,
            "num_factors": [],
            "den_factors": [[ind_v, 1, "pow"]],
            "init_inputs": init_in,
            "init_y": init_y_s,
            "target_inputs": {ind_v: str(x2)},
        }
        builder.add_step(
            concepts=[("concept:inverse_variation_model", "direct_inverse_variation", 2.2, 4)],
            operations=[op_variation_k_solve_eval([float(abs(k)), x1, abs(y1), x2], n_vars=2)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        sub_form = "rational_inverse_eval"
    else:
        ctx = rng.choice([
            ("guitar", "frequency of a guitar string (Hz)", "length (in.)", rng.randint(18, 30), rng.choice([320, 360, 400, 440, 480])),
            ("pump", "time to empty a pool (hours)", "pumping rate (gal/min)", rng.choice([12, 15, 18, 20, 24]), rng.randint(2, 6)),
            ("gas", "pressure of a gas (psi)", "volume (liters)", rng.randint(10, 24), rng.randint(15, 40)),
        ])
        x1, y1 = ctx[3], ctx[4]
        k = Fraction(x1 * y1, 1)
        x2 = x1 + rng.choice([4, 6, 8, 10, 12])
        y2 = k / x2
        ans_tex, _ = _fmt_exact_dec_or_frac(y2)
        prompt_tex = (
            rf"\text{{The {ctx[1]} varies inversely with its {ctx[2]}. "
            rf"When the {ctx[2]} is {x1}, the {ctx[1]} is {y1}. Find the {ctx[1]} when the {ctx[2]} is {x2}.}}"
        )
        prompt_txt = f"The {ctx[1]} varies inversely with its {ctx[2]}. When the {ctx[2]} is {x1}, the {ctx[1]} is {y1}. Find the {ctx[1]} when the {ctx[2]} is {x2}."
        knobs = {
            "ask": "eval_y",
            "k": _f_str(k),
            "dep_var": dep_v,
            "num_factors": [],
            "den_factors": [[ind_v, 1, "pow"]],
            "init_inputs": {ind_v: str(x1)},
            "init_y": str(y1),
            "target_inputs": {ind_v: str(x2)},
        }
        builder.add_step(
            concepts=[("concept:inverse_variation_model", "direct_inverse_variation", 2.1, 4)],
            operations=[op_variation_k_solve_eval([x1 * y1, x1, y1], n_vars=2)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        builder.add_step(
            concepts=[("concept:word_problem_setup", "word_problem", 1.5, 2)],
            operations=[op_cross_multiply_proportion([x1, y1, x2])],
        )
        sub_form = f"applied_inverse_{ctx[0]}"

    return QuestionInstance(
        archetype_id="var_inverse_hyperbolic",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# 22. var_power_joint_and_combined
# ---------------------------------------------------------------------------


def _gen_var_power_joint_and_combined(
    intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(intensity)
    has_neg = "mod_signed_numbers" in modifiers
    has_root = "mod_root_power_variation" in modifiers
    builder, _ = start_trace(settings, cue_intro_stage=5)

    dep_v, x_v = ("y", "x") if settings.get("only_x") else ("y", "x")
    z_v, w_v = "z", "w"

    if has_root:
        # Root variation (Precalculus §3.9 Example_03_09_04): y = k * x^2 / sqrt(z) or cbrt(z)
        rt_kind = rng.choice(["sqrt", "cbrt"])
        rt_word = "square root" if rt_kind == "sqrt" else "cube root"
        r1 = rng.choice([2, 3, 4])
        r2 = rng.choice([2, 3, 4, 5])
        while r2 == r1:
            r2 = rng.choice([2, 3, 4, 5])
        z1 = r1 ** (2 if rt_kind == "sqrt" else 3)
        z2 = r2 ** (2 if rt_kind == "sqrt" else 3)
        p_x = rng.choice([1, 2])
        x1, x2 = rng.randint(2, 4), rng.randint(1, 5)
        k_i = rng.randint(2, 9)
        if has_neg:
            k_i = -k_i
        k = Fraction(k_i, 1)
        y1 = k * (Fraction(x1) ** p_x) / Fraction(r1, 1)
        if y1.denominator != 1:
            k *= y1.denominator
            y1 = k * (Fraction(x1) ** p_x) / Fraction(r1, 1)
        y2 = k * (Fraction(x2) ** p_x) / Fraction(r2, 1)
        ans_tex, _ = _fmt_exact_dec_or_frac(y2)
        xp_phrase = "the square of " if p_x == 2 else ""
        prompt_tex = (
            rf"\text{{A quantity }} {dep_v}\text{{ varies directly with {xp_phrase}}} {x_v}"
            rf"\text{{ and inversely with the {rt_word} of }} {z_v}\text{{. "
            rf"If }} {dep_v} = {y1.numerator}\text{{ when }} {x_v} = {x1}\text{{ and }} {z_v} = {z1}\text{{, "
            rf"find }} {dep_v}\text{{ when }} {x_v} = {x2}\text{{ and }} {z_v} = {z2}\text{{.}}"
        )
        prompt_txt = (
            f"A quantity {dep_v} varies directly with {xp_phrase}{x_v} and inversely with the {rt_word} of {z_v}. "
            f"If {dep_v} = {y1.numerator} when {x_v} = {x1} and {z_v} = {z1}, "
            f"find {dep_v} when {x_v} = {x2} and {z_v} = {z2}."
        )
        knobs: dict[str, Any] = {
            "ask": "eval_y",
            "k": _f_str(k),
            "dep_var": dep_v,
            "num_factors": [[x_v, p_x, "pow"]],
            "den_factors": [[z_v, 1, rt_kind]],
            "init_inputs": {x_v: str(x1), z_v: str(z1)},
            "init_y": _f_str(y1),
            "target_inputs": {x_v: str(x2), z_v: str(z2)},
        }
        builder.add_step(
            concepts=[("concept:variation_fractional_root_power", "fractional_exponents", 2.4, 6)],
            operations=[op_power_root(2 if rt_kind == "sqrt" else 3, max(z1, z2), skill="fractional_exponents")],
        )
        builder.add_step(
            concepts=[("concept:combined_variation_solve_k", "joint_combined_variation", 2.3, 5)],
            operations=[op_variation_k_solve_eval([abs(float(k)), x1, z1, x2, z2], powers=[p_x], n_vars=3, fractional_root=True)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        sub_form = f"combined_{rt_kind}"
    elif frac < 0.35:
        pow_n = rng.choice([2, 3])
        is_inv = rng.random() < 0.45
        p_word = "square" if pow_n == 2 else "cube"
        x1 = rng.randint(2, 4)
        x2 = rng.randint(2, 6)
        while x2 == x1:
            x2 += 1
        k_i = rng.randint(2, 8)
        if has_neg:
            k_i = -k_i
        k = Fraction(k_i, 1)
        if is_inv:
            y1 = k * (Fraction(1, x1 ** pow_n))
            # Scale k so y1 is integer
            k = Fraction(k_i * (x1 ** pow_n), 1)
            y1 = Fraction(k_i, 1)
            y2 = k / (x2 ** pow_n)
            rel_word = "inversely"
            num_fac, den_fac = [], [[x_v, pow_n, "pow"]]
        else:
            y1 = k * (x1 ** pow_n)
            y2 = k * (x2 ** pow_n)
            rel_word = "directly"
            num_fac, den_fac = [[x_v, pow_n, "pow"]], []
        ans_tex, _ = _fmt_exact_dec_or_frac(y2)
        prompt_tex = (
            rf"\text{{If }} {dep_v}\text{{ varies {rel_word} with the {p_word} of }} {x_v}\text{{ and }} "
            rf"{dep_v} = {y1.numerator}\text{{ when }} {x_v} = {x1}\text{{, find }} {dep_v}\text{{ when }} {x_v} = {x2}\text{{.}}"
        )
        prompt_txt = f"If {dep_v} varies {rel_word} with the {p_word} of {x_v} and {dep_v} = {y1.numerator} when {x_v} = {x1}, find {dep_v} when {x_v} = {x2}."
        knobs = {
            "ask": "eval_y",
            "k": _f_str(k),
            "dep_var": dep_v,
            "num_factors": num_fac,
            "den_factors": den_fac,
            "init_inputs": {x_v: str(x1)},
            "init_y": _f_str(y1),
            "target_inputs": {x_v: str(x2)},
        }
        builder.add_step(
            concepts=[("concept:power_variation_model", "joint_combined_variation", 2.2, 5)],
            operations=[op_variation_k_solve_eval([abs(float(k)), x1, x2], powers=[pow_n], n_vars=2)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        sub_form = f"power_{'inv' if is_inv else 'dir'}_{pow_n}"
    elif frac < 0.72:
        p_x = rng.choice([1, 2])
        x1, z1 = rng.randint(2, 4), rng.randint(2, 5)
        x2, z2 = rng.randint(2, 6), rng.randint(2, 6)
        k_i = rng.randint(2, 9)
        if has_neg:
            k_i = -k_i
        k = Fraction(k_i, 1)
        y1 = k * (x1 ** p_x) * z1
        y2 = k * (x2 ** p_x) * z2
        xp_phrase = "the square of " if p_x == 2 else ""
        ans_tex = str(y2.numerator)
        prompt_tex = (
            rf"\text{{If }} {dep_v}\text{{ varies jointly with {xp_phrase}}} {x_v}\text{{ and }} {z_v}\text{{, "
            rf"and }} {dep_v} = {y1.numerator}\text{{ when }} {x_v} = {x1}\text{{ and }} {z_v} = {z1}\text{{, "
            rf"find }} {dep_v}\text{{ when }} {x_v} = {x2}\text{{ and }} {z_v} = {z2}\text{{.}}"
        )
        prompt_txt = (
            f"If {dep_v} varies jointly with {xp_phrase}{x_v} and {z_v}, "
            f"and {dep_v} = {y1.numerator} when {x_v} = {x1} and {z_v} = {z1}, "
            f"find {dep_v} when {x_v} = {x2} and {z_v} = {z2}."
        )
        knobs = {
            "ask": "eval_y",
            "k": _f_str(k),
            "dep_var": dep_v,
            "num_factors": [[x_v, p_x, "pow"], [z_v, 1, "pow"]],
            "den_factors": [],
            "init_inputs": {x_v: str(x1), z_v: str(z1)},
            "init_y": _f_str(y1),
            "target_inputs": {x_v: str(x2), z_v: str(z2)},
        }
        builder.add_step(
            concepts=[("concept:joint_variation_model", "joint_combined_variation", 2.4, 5)],
            operations=[op_variation_k_solve_eval([abs(k_i), x1, z1, x2, z2], powers=[p_x], n_vars=3)],
        )
        sub_form = "joint_variation"
    else:
        p_x = rng.choice([1, 2])
        p_den = rng.choice([1, 2])
        x1, z1, w1 = rng.randint(2, 4), rng.randint(2, 5), rng.randint(2, 4)
        x2, z2, w2 = rng.randint(2, 6), rng.randint(2, 6), rng.randint(2, 5)
        k_i = rng.randint(2, 9)
        if has_neg:
            k_i = -k_i
        k = Fraction(k_i, 1)
        y1 = k * (Fraction(x1) ** p_x) * z1 / (Fraction(w1) ** p_den)
        if y1.denominator != 1:
            k *= y1.denominator
            y1 = k * (Fraction(x1) ** p_x) * z1 / (Fraction(w1) ** p_den)
        y2 = k * (Fraction(x2) ** p_x) * z2 / (Fraction(w2) ** p_den)
        ans_tex, _ = _fmt_exact_dec_or_frac(y2)
        xp_phrase = "the square of " if p_x == 2 else ""
        wp_phrase = "the square of " if p_den == 2 else ""
        prompt_tex = (
            rf"\text{{If }} {dep_v}\text{{ varies jointly with {xp_phrase}}} {x_v}\text{{ and }} {z_v}"
            rf"\text{{ and inversely with {wp_phrase}}} {w_v}\text{{, and }} {dep_v} = {y1.numerator}"
            rf"\text{{ when }} {x_v} = {x1},\; {z_v} = {z1},\; {w_v} = {w1}\text{{, "
            rf"find }} {dep_v}\text{{ when }} {x_v} = {x2},\; {z_v} = {z2},\; {w_v} = {w2}\text{{.}}"
        )
        prompt_txt = (
            f"If {dep_v} varies jointly with {xp_phrase}{x_v} and {z_v} and inversely with {wp_phrase}{w_v}, "
            f"and {dep_v} = {y1.numerator} when {x_v} = {x1}, {z_v} = {z1}, {w_v} = {w1}, "
            f"find {dep_v} when {x_v} = {x2}, {z_v} = {z2}, {w_v} = {w2}."
        )
        knobs = {
            "ask": "eval_y",
            "k": _f_str(k),
            "dep_var": dep_v,
            "num_factors": [[x_v, p_x, "pow"], [z_v, 1, "pow"]],
            "den_factors": [[w_v, p_den, "pow"]],
            "init_inputs": {x_v: str(x1), z_v: str(z1), w_v: str(w1)},
            "init_y": _f_str(y1),
            "target_inputs": {x_v: str(x2), z_v: str(z2), w_v: str(w2)},
        }
        builder.add_step(
            concepts=[("concept:combined_variation_solve_k", "joint_combined_variation", 2.4, 5)],
            operations=[op_variation_k_solve_eval([abs(float(k)), x1, z1, w1], powers=[p_x, p_den], n_vars=4)],
            traps=[TRAP_DIRECT_VS_INVERSE_CONFUSION],
        )
        builder.add_step(
            concepts=[("concept:combined_variation_evaluate", "joint_combined_variation", 2.1, 5)],
            operations=[op_variation_k_solve_eval([abs(float(k)), x2, z2, w2], powers=[p_x, p_den], n_vars=4, node_id="op:variation_eval")],
        )
        sub_form = "combined_4var"

    return QuestionInstance(
        archetype_id="var_power_joint_and_combined",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=sub_form,
    )


# ---------------------------------------------------------------------------
# Pack Declarations: Modifiers, Archetypes, TopicSpecs & Shift Pairs
# ---------------------------------------------------------------------------

RATIOS_PROPORTIONS_RATES_MODIFIERS: tuple[ModifierDef, ...] = (
    MOD_SIGNED_NUMBERS,
    MOD_FRACTIONAL_OR_DECIMAL_QUANTITIES,
    MOD_ROOT_POWER_VARIATION,
)

RATIOS_PROPORTIONS_RATES_ARCHETYPES: tuple[QuestionArchetype, ...] = (
    QuestionArchetype(
        archetype_id="ratio_write_and_simplify",
        domain="ratios_proportions_rates",
        title="Write & Simplify Ratios",
        solving_strategy="Express two quantities as a reduced colon ratio or lowest-terms fraction, clearing decimals/fractions or aligning units first.",
        disjointness_rule="Single ratio simplification only; no tape diagram, comparison, or proportion solving.",
        topics=frozenset({"g6_introduction_to_ratios", "g6_equivalent_ratios"}),
        required_skills=frozenset({"ratios_proportions"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "prealgebra-2e:5-6:fs-id2249085",
            "prealgebra-2e:5-6:fs-id2567360",
            "prealgebra-2e:5-6:fs-id1631437",
            "CCSS:6.RP.A.1",
        ),
        generator_fn=_gen_ratio_write_and_simplify,
        verify_fn=verify_ratio_or_part_whole,
        prereq_archetypes=("num_gcf_integers", "frac_simplify_and_equivalent"),
    ),
    QuestionArchetype(
        archetype_id="ratio_part_part_whole_tape_model",
        domain="ratios_proportions_rates",
        title="Part-Part-Whole Ratios & Tape Diagrams",
        solving_strategy="Use a tape diagram to relate individual parts, part differences, and the total whole.",
        disjointness_rule="Part-to-whole or ratio-partition word problem with tape_svg diagram.",
        topics=frozenset({"g6_introduction_to_ratios", "g6_part_part_whole_ratios"}),
        required_skills=frozenset({"ratios_proportions", "word_problem"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-6:fs-id1534673",
            "CCSS:6.RP.A.1",
            "CCSS:6.RP.A.3a",
        ),
        generator_fn=_gen_ratio_part_part_whole_tape_model,
        verify_fn=verify_ratio_or_part_whole,
        prereq_archetypes=("ratio_write_and_simplify", "arith_equal_groups_amount_per_group"),
    ),
    QuestionArchetype(
        archetype_id="ratio_equivalent_table_and_double_number_line",
        domain="ratios_proportions_rates",
        title="Equivalent Ratio Tables & Double Number Lines",
        solving_strategy="Scale both quantities multiplicatively (reducing first when helpful) on a double number line or ratio table.",
        disjointness_rule="Missing-value equivalent-ratio table/double-number-line prompt with SVG.",
        topics=frozenset({"g6_equivalent_ratios", "g6_equivalent_ratio_equations"}),
        required_skills=frozenset({"ratios_proportions"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-5:fs-id1166479044172",
            "CCSS:6.RP.A.3a",
        ),
        generator_fn=_gen_ratio_equivalent_table_and_double_number_line,
        verify_fn=verify_ratio_or_part_whole,
        prereq_archetypes=("ratio_write_and_simplify",),
    ),
    QuestionArchetype(
        archetype_id="ratio_compare_two_ratios",
        domain="ratios_proportions_rates",
        title="Compare Two Ratios",
        solving_strategy="Compare two ratios via common denominators or cross products to emit <, >, =, or the greater reduced ratio.",
        disjointness_rule="Orders two ratios without Yes/No proportion equation syntax or unit-rate pricing.",
        topics=frozenset({"g6_comparing_ratios"}),
        required_skills=frozenset({"ratios_proportions", "word_problem"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:6-5:fs-id1470247",
            "CCSS:6.RP.A.3a",
        ),
        generator_fn=_gen_ratio_compare_two_ratios,
        verify_fn=verify_ratio_or_part_whole,
        prereq_archetypes=("ratio_equivalent_table_and_double_number_line", "frac_divide"),
    ),
    QuestionArchetype(
        archetype_id="rate_unit_rate_and_unit_price",
        domain="ratios_proportions_rates",
        title="Unit Rates & Unit Prices",
        solving_strategy="Divide quantity by units to find a single unit rate or unit price, optionally scaling to a target amount.",
        disjointness_rule="Single rate reduction or unit-rate scaling; no side-by-side comparison diagram.",
        topics=frozenset({"g6_unit_rates_and_equivalent_rates"}),
        required_skills=frozenset({"ratios_proportions", "unit_rates"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "prealgebra-2e:5-6:fs-id2385626",
            "prealgebra-2e:5-6:fs-id1883330",
            "prealgebra-2e:5-6:fs-id1726969",
            "prealgebra-2e:5-6:fs-id1788760",
            "CCSS:6.RP.A.2",
        ),
        generator_fn=_gen_rate_unit_rate_and_unit_price,
        verify_fn=verify_rate_or_unit_conversion,
        prereq_archetypes=("ratio_write_and_simplify", "dec_divide_by_whole_number"),
    ),
    QuestionArchetype(
        archetype_id="rate_compare_unit_rates_visual_and_verbal",
        domain="ratios_proportions_rates",
        title="Compare Unit Rates & Better-Buy Pricing",
        solving_strategy="Compute two competing unit rates/prices from stacked double number lines or verbal packages and report max, min, or difference.",
        disjointness_rule="Compares two competing rates with comparing_rates_double_number_lines_svg.",
        topics=frozenset({"g6_comparing_rates", "g6_unit_rates_and_equivalent_rates"}),
        required_skills=frozenset({"ratios_proportions", "unit_rates", "word_problem"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-6:fs-id1543703",
            "CCSS:6.RP.A.3b",
        ),
        generator_fn=_gen_rate_compare_unit_rates_visual_and_verbal,
        verify_fn=verify_rate_or_unit_conversion,
        prereq_archetypes=("rate_unit_rate_and_unit_price", "ratio_compare_two_ratios"),
    ),
    QuestionArchetype(
        archetype_id="rate_constant_rate_equation_y_eq_kx",
        domain="ratios_proportions_rates",
        title="Constant-Rate Equations (y = kx)",
        solving_strategy="Determine the constant unit rate k and write y = kx or invert the equation to find the independent variable.",
        disjointness_rule="Grade 6 constant-rate proportional equation y = kx; distinct from Stage 4 symbolic variation.",
        topics=frozenset({"g6_constant_rate_equations"}),
        required_skills=frozenset({"ratios_proportions", "unit_rates"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "prealgebra-2e:5-6:fs-id1886396",
            "CCSS:6.RP.A.3b",
        ),
        generator_fn=_gen_rate_constant_rate_equation_y_eq_kx,
        verify_fn=verify_rate_or_unit_conversion,
        prereq_archetypes=("rate_unit_rate_and_unit_price", "expr_translate_verbal_algebraic"),
    ),
    QuestionArchetype(
        archetype_id="unit_convert_single_step_customary_and_metric",
        domain="ratios_proportions_rates",
        title="Single-Step Customary & Metric Unit Conversions",
        solving_strategy="Multiply or divide by one unit-conversion factor, optionally combining/comparing two measurements.",
        disjointness_rule="Single conversion factor only; excludes multi-step chains, compound rates, and temperature.",
        topics=frozenset({"g6_converting_units", "pa_systems_of_measurement"}),
        required_skills=frozenset({"ratios_proportions", "unit_rates"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "prealgebra-2e:7-5:fs-id972809",
            "prealgebra-2e:7-5:fs-id1398296",
            "prealgebra-2e:7-5:fs-id1878803",
            "prealgebra-2e:7-5:fs-id1407331",
            "CCSS:6.RP.A.3d",
        ),
        generator_fn=_gen_unit_convert_single_step_customary_and_metric,
        verify_fn=verify_rate_or_unit_conversion,
        prereq_archetypes=("ratio_equivalent_table_and_double_number_line", "rate_unit_rate_and_unit_price"),
    ),
    QuestionArchetype(
        archetype_id="unit_convert_multi_step_rates_and_temperature",
        domain="ratios_proportions_rates",
        title="Multi-Step Unit Chains, Compound Rates & Temperature",
        solving_strategy="Chain 2-3 dimensional-analysis factors, convert compound speeds (mph/ft/s, km/h/m/s), or apply F/C formulas.",
        disjointness_rule="Stage 3 multi-step chains, compound rates, and temperature conversions.",
        topics=frozenset({"pa_systems_of_measurement"}),
        required_skills=frozenset({"ratios_proportions", "unit_conversions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers"}),
        source_refs=(
            "prealgebra-2e:7-5:fs-id1525587",
            "prealgebra-2e:7-5:fs-id1423712",
            "prealgebra-2e:7-5:fs-id1319038",
            "prealgebra-2e:7-5:fs-id1762347",
            "elementary-algebra-2e:1-10:fs-id1170653884339",
        ),
        generator_fn=_gen_unit_convert_multi_step_rates_and_temperature,
        verify_fn=verify_rate_or_unit_conversion,
        prereq_archetypes=("unit_convert_single_step_customary_and_metric", "frac_multiply", "expr_evaluate_algebraic_substitution"),
    ),
    QuestionArchetype(
        archetype_id="prop_verify_true_or_false",
        domain="ratios_proportions_rates",
        title="Check Whether Two Ratios Form a Proportion",
        solving_strategy="Test cross-product equality ad = bc (including additive-illusion near misses and decimal terms) to answer Yes or No.",
        disjointness_rule="Boolean Yes/No test on a candidate proportion equation.",
        topics=frozenset({"pa_checking_for_a_proportion"}),
        required_skills=frozenset({"ratios_proportions", "proportions_rates"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities", "mod_signed_numbers"}),
        source_refs=(
            "prealgebra-2e:6-5:fs-id1470247",
            "prealgebra-2e:6-5:fs-id1166491298462",
            "prealgebra-2e:6-5:fs-id1516209",
        ),
        generator_fn=_gen_prop_verify_true_or_false,
        verify_fn=verify_proportion_or_similar_figures,
        prereq_archetypes=("ratio_compare_two_ratios", "frac_simplify_and_equivalent"),
    ),
    QuestionArchetype(
        archetype_id="prop_solve_monomial_variable",
        domain="ratios_proportions_rates",
        title="Solve Monomial Proportions",
        solving_strategy="Cross-multiply and isolate a single variable appearing in one numerator or denominator.",
        disjointness_rule="Single monomial variable in proportion; no binomial numerators/denominators.",
        topics=frozenset({"g6_equivalent_ratio_equations", "pa_proportions_word_problems", "solving_proportions"}),
        required_skills=frozenset({"ratios_proportions"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "prealgebra-2e:6-5:fs-id1166492887204",
            "prealgebra-2e:6-5:fs-id1166497375779",
            "prealgebra-2e:6-5:fs-id1166482427016",
            "elementary-algebra-2e:8-7:fs-id1169597485048",
        ),
        generator_fn=_gen_prop_solve_monomial_variable,
        verify_fn=verify_proportion_or_similar_figures,
        prereq_archetypes=("ratio_equivalent_table_and_double_number_line", "prop_verify_true_or_false"),
    ),
    QuestionArchetype(
        archetype_id="prop_solve_binomial_rational",
        domain="ratios_proportions_rates",
        title="Solve Proportions with Linear Binomials",
        solving_strategy="Cross-multiply, distribute across linear binomial expressions, and solve the resulting linear equation.",
        disjointness_rule="Algebraic proportion with one or two linear binomials (Stage 4).",
        topics=frozenset({"solving_proportions"}),
        required_skills=frozenset({"ratios_proportions", "algebraic_proportions", "linear_equations"}),
        compatible_modifiers=frozenset({"mod_signed_numbers"}),
        source_refs=(
            "elementary-algebra-2e:8-7:fs-id1169597530522",
            "elementary-algebra-2e:8-7:fs-id1169597456780",
            "elementary-algebra-2e:8-7:fs-id1169597823520",
            "intermediate-algebra-2e:7-5:fs-id1167832082005",
        ),
        generator_fn=_gen_prop_solve_binomial_rational,
        verify_fn=verify_proportion_or_similar_figures,
        prereq_archetypes=("prop_solve_monomial_variable", "prop_distributive_and_simplify_algebraic"),
    ),
    QuestionArchetype(
        archetype_id="prop_word_problem_dosage_exchange_scale",
        domain="ratios_proportions_rates",
        title="Proportion Word Problems (Dosage, Recipe, Map & Exchange)",
        solving_strategy="Set up a matching-unit proportion from a real-world rate and cross-multiply to find the unknown.",
        disjointness_rule="Non-geometric proportion word problem without similar-figure diagrams or shadow ratios.",
        topics=frozenset({"pa_proportions_word_problems", "solving_proportions"}),
        required_skills=frozenset({"ratios_proportions", "proportions_rates", "word_problem"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "prealgebra-2e:6-5:fs-id1317627",
            "prealgebra-2e:6-5:fs-id829816",
            "prealgebra-2e:6-5:fs-id1166494760094",
            "elementary-algebra-2e:8-7:fs-id1169597689598",
        ),
        generator_fn=_gen_prop_word_problem_dosage_exchange_scale,
        verify_fn=verify_proportion_or_similar_figures,
        prereq_archetypes=("prop_solve_monomial_variable", "rate_unit_rate_and_unit_price"),
    ),
    QuestionArchetype(
        archetype_id="prop_similar_figures_missing_side",
        domain="ratios_proportions_rates",
        title="Similar Figures: Missing Sides & Perimeter",
        solving_strategy="Match corresponding sides of two similar polygons shown side-by-side and scale to find a missing side or perimeter.",
        disjointness_rule="Diagrammed pair of similar triangles/rectangles via similar_figures_pair_figure.",
        topics=frozenset({"pa_similar_figures", "solving_proportions"}),
        required_skills=frozenset({"ratios_proportions", "similar_figures"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "prealgebra-2e:9-3:fs-id1172597150311",
            "elementary-algebra-2e:8-7:fs-id1169595176003",
        ),
        generator_fn=_gen_prop_similar_figures_missing_side,
        verify_fn=verify_proportion_or_similar_figures,
        prereq_archetypes=("prop_solve_monomial_variable",),
    ),
    QuestionArchetype(
        archetype_id="prop_similar_triangles_indirect_measurement",
        domain="ratios_proportions_rates",
        title="Indirect Measurement with Similar Triangles",
        solving_strategy="Use proportional height-to-shadow ratios (aligning units first when needed) to find an inaccessible height.",
        disjointness_rule="Verbal shadow/indirect-measurement similar-triangle word problem without paired polygon SVG.",
        topics=frozenset({"pa_similar_figures_word_problems", "pa_proportions_word_problems"}),
        required_skills=frozenset({"ratios_proportions", "similar_figures", "word_problem"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "elementary-algebra-2e:8-7:fs-id1169597509372",
            "elementary-algebra-2e:8-7:fs-id1169597412822",
            "intermediate-algebra-2e:7-5:fs-id1167835369388",
        ),
        generator_fn=_gen_prop_similar_triangles_indirect_measurement,
        verify_fn=verify_proportion_or_similar_figures,
        prereq_archetypes=("prop_similar_figures_missing_side", "prop_word_problem_dosage_exchange_scale"),
    ),
    QuestionArchetype(
        archetype_id="drt_single_trip_and_two_leg_average",
        domain="ratios_proportions_rates",
        title="Single-Trip d = rt & Two-Leg Average Speed",
        solving_strategy="Apply d = rt (converting minutes to hours) or compute total distance divided by total time for two legs.",
        disjointness_rule="Single traveler without simultaneous meeting, equal-distance equation, or wind/current.",
        topics=frozenset({"distance_rate_time_word_problems"}),
        required_skills=frozenset({"ratios_proportions", "uniform_motion", "word_problem"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "prealgebra-2e:9-7:fs-id1169947085162",
            "prealgebra-2e:9-7:fs-id1169947088458",
            "elementary-algebra-2e:2-6:fs-id1168345517802",
        ),
        generator_fn=_gen_drt_single_trip_and_two_leg_average,
        verify_fn=verify_uniform_motion,
        prereq_archetypes=("rate_constant_rate_equation_y_eq_kx", "expr_evaluate_algebraic_substitution"),
    ),
    QuestionArchetype(
        archetype_id="drt_linear_opposite_and_toward_meeting",
        domain="ratios_proportions_rates",
        title="Uniform Motion: Opposite & Converging Travelers",
        solving_strategy="Sum the two distances r1*t1 + r2*t2 = D to solve for meeting time or slower travel rate.",
        disjointness_rule="Two travelers moving apart or toward each other with known combined distance.",
        topics=frozenset({"distance_rate_time_word_problems", "a2_equations_and_inequalities_distance_rate_time_word_problems"}),
        required_skills=frozenset({"uniform_motion", "linear_equations", "word_problem"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "elementary-algebra-2e:3-5:fs-id1168345360320",
            "elementary-algebra-2e:3-5:fs-id1168345561826",
            "intermediate-algebra-2e:2-4:fs-id1167836512846",
        ),
        generator_fn=_gen_drt_linear_opposite_and_toward_meeting,
        verify_fn=verify_uniform_motion,
        prereq_archetypes=("drt_single_trip_and_two_leg_average", "prop_distributive_and_simplify_algebraic"),
    ),
    QuestionArchetype(
        archetype_id="drt_linear_equal_distance_and_two_leg_rates",
        domain="ratios_proportions_rates",
        title="Uniform Motion: Equal Distance & Two-Stage Linear Rates",
        solving_strategy="Equate t1*r = t2*(r + dr) or solve a two-stage linear distance equation for the unknown speed.",
        disjointness_rule="Linear equal-distance or multi-stage speed-relation equation without variable denominators.",
        topics=frozenset({"distance_rate_time_word_problems", "a2_equations_and_inequalities_distance_rate_time_word_problems"}),
        required_skills=frozenset({"uniform_motion", "linear_equations", "word_problem"}),
        compatible_modifiers=frozenset({"mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "elementary-algebra-2e:3-5:fs-id1168345283613",
            "elementary-algebra-2e:3-5:fs-id1168345561743",
            "elementary-algebra-2e:3-5:fs-id1168345302228",
            "college-algebra-2e:2-3:Example_02_03_03",
        ),
        generator_fn=_gen_drt_linear_equal_distance_and_two_leg_rates,
        verify_fn=verify_uniform_motion,
        prereq_archetypes=("drt_single_trip_and_two_leg_average", "prop_distributive_and_simplify_algebraic"),
        coreq_archetypes=("drt_linear_opposite_and_toward_meeting",),
    ),
    QuestionArchetype(
        archetype_id="drt_rational_wind_current_and_total_time",
        domain="ratios_proportions_rates",
        title="Uniform Motion: Wind/Current & Total-Time Rational Equations",
        solving_strategy="Write rational time equations d/(r +- c) or d1/r + d2/(r + dr) = T, clear denominators, and keep the physical positive root.",
        disjointness_rule="Variable appears in denominator (Stage 5 rational motion equation).",
        topics=frozenset({"a2_equations_and_inequalities_distance_rate_time_word_problems"}),
        required_skills=frozenset({"uniform_motion", "rational_motion_equations", "word_problem"}),
        compatible_modifiers=frozenset(),
        source_refs=(
            "elementary-algebra-2e:8-8:fs-id1169597466157",
            "elementary-algebra-2e:8-8:fs-id1169597340444",
            "elementary-algebra-2e:8-8:fs-id1169597748611",
            "intermediate-algebra-2e:7-5:fs-id1167835274969",
        ),
        generator_fn=_gen_drt_rational_wind_current_and_total_time,
        verify_fn=verify_uniform_motion,
        prereq_archetypes=("drt_linear_equal_distance_and_two_leg_rates", "prop_solve_binomial_rational"),
    ),
    QuestionArchetype(
        archetype_id="var_direct_linear",
        domain="ratios_proportions_rates",
        title="Direct Linear Variation (y = kx)",
        solving_strategy="Compute the variation constant k = y/x from initial data, then write y = kx or evaluate/invert for a target value.",
        disjointness_rule="Stage 4 linear direct variation y = kx; excludes inverse, power, joint, and root terms.",
        topics=frozenset({"direct_inverse_variation", "a2_direct_and_inverse_variation_direct_and_inverse_variation"}),
        required_skills=frozenset({"direct_inverse_variation"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "elementary-algebra-2e:8-9:fs-id1169597479866",
            "elementary-algebra-2e:8-9:fs-id1169597444531",
            "elementary-algebra-2e:8-9:fs-id1169597815290",
        ),
        generator_fn=_gen_var_direct_linear,
        verify_fn=verify_variation_instance,
        prereq_archetypes=("rate_constant_rate_equation_y_eq_kx", "prop_solve_monomial_variable"),
    ),
    QuestionArchetype(
        archetype_id="var_inverse_hyperbolic",
        domain="ratios_proportions_rates",
        title="Inverse Variation (y = k/x)",
        solving_strategy="Compute the variation constant k = xy from initial data, then write y = k/x or evaluate at a new input.",
        disjointness_rule="Stage 4 simple inverse variation y = k/x; excludes power, joint, and combined models.",
        topics=frozenset({"direct_inverse_variation", "a2_direct_and_inverse_variation_direct_and_inverse_variation"}),
        required_skills=frozenset({"direct_inverse_variation"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_fractional_or_decimal_quantities"}),
        source_refs=(
            "elementary-algebra-2e:8-9:fs-id1169597530623",
            "elementary-algebra-2e:8-9:fs-id1169597596636",
            "elementary-algebra-2e:8-9:fs-id1169597479704",
            "college-algebra-2e:5-8:Example_03_09_02",
        ),
        generator_fn=_gen_var_inverse_hyperbolic,
        verify_fn=verify_variation_instance,
        prereq_archetypes=("prop_solve_monomial_variable", "signed_divide"),
        coreq_archetypes=("var_direct_linear",),
    ),
    QuestionArchetype(
        archetype_id="var_power_joint_and_combined",
        domain="ratios_proportions_rates",
        title="Power, Joint, Combined & Root Variation",
        solving_strategy="Determine constant k for nonlinear power, multi-variable joint/combined, or root variation models and evaluate at target inputs.",
        disjointness_rule="Stage 5+ variation with degree >= 2, >= 3 variables, or root powers.",
        topics=frozenset({"a2_direct_and_inverse_variation_direct_and_inverse_variation", "pc_joint_and_combined_variation"}),
        required_skills=frozenset({"direct_inverse_variation", "joint_combined_variation"}),
        compatible_modifiers=frozenset({"mod_signed_numbers", "mod_root_power_variation"}),
        source_refs=(
            "elementary-algebra-2e:8-9:fs-id1169595664614",
            "college-algebra-2e:5-8:Example_03_09_01",
            "college-algebra-2e:5-8:Example_03_09_03",
            "college-algebra-2e:5-8:Example_03_09_04",
            "precalculus-2e:3-9:Example_03_09_04",
        ),
        generator_fn=_gen_var_power_joint_and_combined,
        verify_fn=verify_variation_instance,
        prereq_archetypes=("var_direct_linear", "var_inverse_hyperbolic", "exp_product_quotient_power_laws"),
    ),
)

# Calibrated via `preview_archetypes.py --domain ratios_proportions_rates --calibrate`.
RATIOS_PROPORTIONS_RATES_TOPIC_SPECS: tuple[TopicSpec, ...] = (
    # --- Grade 6 (l = 2, 9 topics) ---
    TopicSpec("g6_introduction_to_ratios", learner_stage=2, cutoffs=(3.29, 4.34, 7.97, 11.42)),
    TopicSpec("g6_part_part_whole_ratios", learner_stage=2, cutoffs=(3.38, 4.37, 10.34, 11.42)),
    TopicSpec("g6_equivalent_ratios", learner_stage=2, cutoffs=(3.29, 4.41, 7.76, 12.3)),
    TopicSpec("g6_equivalent_ratio_equations", learner_stage=2, cutoffs=(3.27, 4.47, 8.68, 12.3)),
    TopicSpec("g6_comparing_ratios", learner_stage=2, cutoffs=(3.43, 4.14, 9.59, 10.58)),
    TopicSpec("g6_unit_rates_and_equivalent_rates", learner_stage=2, cutoffs=(2.91, 4.72, 10.12, 11.84)),
    TopicSpec("g6_comparing_rates", learner_stage=2, cutoffs=(3.76, 4.76, 10.76, 11.84)),
    TopicSpec("g6_constant_rate_equations", learner_stage=2, cutoffs=(2.55, 2.8, 11.15, 12.67)),
    TopicSpec("g6_converting_units", learner_stage=2, cutoffs=(2.66, 3.8, 8.26, 9.74)),
    # --- Pre-Algebra / Stage 3 (l = 3, 5 topics incl. archetype-only pa_systems_of_measurement) ---
    TopicSpec("pa_systems_of_measurement", learner_stage=3, cutoffs=(2.59, 4.99, 6.75, 11.84)),
    TopicSpec("pa_checking_for_a_proportion", learner_stage=3, cutoffs=(2.74, 6.56, 6.73, 7.89)),
    TopicSpec("pa_proportions_word_problems", learner_stage=3, cutoffs=(2.04, 4.53, 6.6, 8.75)),
    TopicSpec("pa_similar_figures", learner_stage=3, cutoffs=(2.85, 3.1, 9.3, 9.75)),
    TopicSpec("pa_similar_figures_word_problems", learner_stage=3, cutoffs=(3.91, 4.38, 11.29, 11.63)),
    # --- Algebra 1 / Stage 4 (l = 4, 3 topics) ---
    TopicSpec("solving_proportions", learner_stage=4, cutoffs=(3.03, 4.37, 5.55, 7.82)),
    TopicSpec("distance_rate_time_word_problems", learner_stage=4, cutoffs=(2.77, 3.91, 7.5, 10.5)),
    TopicSpec("direct_inverse_variation", learner_stage=4, cutoffs=(3.51, 6.8, 8.4, 10.5)),
    # --- Algebra 2 / Stage 5 (l = 5, 2 topics) ---
    TopicSpec("a2_equations_and_inequalities_distance_rate_time_word_problems", learner_stage=5, cutoffs=(2.65, 6.92, 7.39, 9.77)),
    TopicSpec("a2_direct_and_inverse_variation_direct_and_inverse_variation", learner_stage=5, cutoffs=(4.61, 6.62, 7.07, 13.38)),
    # --- Precalculus / Stage 6 (l = 6, 1 archetype-only topic) ---
    TopicSpec("pc_joint_and_combined_variation", learner_stage=6, cutoffs=(4.34, 8.3, 9.27, 11.55)),
)

RATIOS_PROPORTIONS_RATES_DOMAIN_PACK = DomainPack(
    domain="ratios_proportions_rates",
    title="Ratios, Proportions, Rates & Variation",
    modifiers=RATIOS_PROPORTIONS_RATES_MODIFIERS,
    archetypes=RATIOS_PROPORTIONS_RATES_ARCHETYPES,
    topic_specs=RATIOS_PROPORTIONS_RATES_TOPIC_SPECS,
    shift_pairs=(
        CrossTopicShiftPair(
            early_topic_id="g6_converting_units",
            late_topic_id="pa_systems_of_measurement",
            archetype_id="unit_convert_single_step_customary_and_metric",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_equivalent_ratio_equations",
            late_topic_id="solving_proportions",
            archetype_id="prop_solve_monomial_variable",
        ),
        CrossTopicShiftPair(
            early_topic_id="pa_proportions_word_problems",
            late_topic_id="solving_proportions",
            archetype_id="prop_word_problem_dosage_exchange_scale",
        ),
        CrossTopicShiftPair(
            early_topic_id="distance_rate_time_word_problems",
            late_topic_id="a2_equations_and_inequalities_distance_rate_time_word_problems",
            archetype_id="drt_linear_opposite_and_toward_meeting",
        ),
        CrossTopicShiftPair(
            early_topic_id="direct_inverse_variation",
            late_topic_id="a2_direct_and_inverse_variation_direct_and_inverse_variation",
            archetype_id="var_direct_linear",
        ),
        CrossTopicShiftPair(
            early_topic_id="a2_direct_and_inverse_variation_direct_and_inverse_variation",
            late_topic_id="pc_joint_and_combined_variation",
            archetype_id="var_power_joint_and_combined",
        ),
    ),
    mined_sections=(
        "prealgebra-2e:5-6",
        "prealgebra-2e:6-5",
        "prealgebra-2e:7-5",
        "prealgebra-2e:9-3",
        "prealgebra-2e:9-7",
        "elementary-algebra-2e:1-10",
        "elementary-algebra-2e:2-6",
        "elementary-algebra-2e:3-5",
        "elementary-algebra-2e:8-7",
        "elementary-algebra-2e:8-8",
        "elementary-algebra-2e:8-9",
        "intermediate-algebra-2e:2-4",
        "intermediate-algebra-2e:7-5",
        "college-algebra-2e:2-3",
        "college-algebra-2e:5-8",
        "precalculus-2e:3-9",
    ),
    deferred_textbook_objectives=(
        "Percent-proportion translations (Prealgebra §6.5) — covered in Domain #4 fractions_decimals_percents.",
        "Mixed customary compound arithmetic with pounds-and-ounces or feet-and-inches (Prealgebra §7.5, Elem. Alg. §1.10) and rounded metric-to-customary decimal factors (mL to fl oz, km to mi) — exact rational factors and conversions are prioritized.",
        "Work-rate rational applications, coin/stamp/ticket mixture equations, and generic linear geometry/literal-equation problems (Prealgebra §9.7, Elem. Alg. §2.6, §8.8, Int. Alg. §2.4, §7.5, College Alg. §2.3) — belong to linear_equations_inequalities, systems_and_matrices, polynomials_and_rationals, and geometry.",
        "Euclidean similarity proofs, AA/SAS/SSS theorems, and 3D similar solids (geo_* catalog topics) — belong to geometry.",
    ),
)


def register_ratios_proportions_rates_archetypes(
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> None:
    """Register the Ratios, Proportions, Rates & Variation DomainPack (3 modifiers, 22 archetypes, 20 TopicSpecs)."""
    registry.register_domain_pack(RATIOS_PROPORTIONS_RATES_DOMAIN_PACK)
