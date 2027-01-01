"""Shared skill/stage taxonomy, cognitive operations, traps, modifiers, and trace helpers.

Every Question-as-Unit domain imports its reusable operations (``op_*``),
misconception traps (``TRAP_*``), orthogonal modifiers (``MOD_*``), and skill
introduction stages from this module so difficulty scores ``S(q; l)`` stay
comparable across Grade 6 -> Calculus.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
import random
from typing import Any

import sympy as sp

from .formatting import (
    fmt_factored_product,
    has_unit_term,
    poly_int_coeffs,
    render_poly_terms,
    scramble_terms,
    sort_poly_terms_descending,
)
from .schema import ModifierDef, StepTraceBuilder

NodeSpec = tuple[str, str, float, int]  # (node_id, skill, weight, intro_stage)


# ---------------------------------------------------------------------------
# Canonical Skill & Curriculum Stage Taxonomy (stages 1..7)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SkillDef:
    skill_id: str
    intro_stage: int
    domain: str


_RAW_SKILLS: tuple[tuple[int, str, tuple[str, ...]], ...] = (
    # Stage 1: arithmetic
    (1, "arithmetic_and_expressions", ("arithmetic", "whole_numbers", "place_value")),
    (1, "general", ("strategy_selection",)),
    # Stage 2: grade_6
    (2, "number_theory", ("number_theory", "divisibility", "prime_factorization", "gcf_lcm")),
    (2, "fractions_decimals_percents", ("fractions", "decimals", "percents")),
    (2, "ratios_proportions_rates", ("ratios_proportions", "unit_rates")),
    (2, "arithmetic_and_expressions", ("number_line_opposites_abs", "numeric_exponents_order", "intro_algebraic_expressions")),
    (2, "word_problems", ("word_problem",)),
    (2, "geometry", ("geometry_area_volume",)),
    (2, "probability_combinatorics_stats", ("statistics_basics",)),
    # Stage 3: pre_algebra
    (3, "arithmetic_and_expressions", ("signed_integers", "order_of_operations", "algebraic_expressions")),
    (3, "linear_equations_inequalities", ("linear_equations", "linear_inequalities")),
    (3, "ratios_proportions_rates", ("proportions_rates", "similar_figures", "unit_conversions")),
    (3, "exponents_and_radicals", ("exponent_rules", "scientific_notation", "perfect_squares_roots")),
    (3, "fractions_decimals_percents", ("complex_fractions", "percent_applications")),
    (3, "linear_functions_graphing", ("coordinate_plane",)),
    (3, "geometry", ("geometry_angles_triangles", "pythagorean_theorem")),
    (3, "probability_combinatorics_stats", ("probability_basics",)),
    # Stage 4: algebra_1
    (4, "arithmetic_and_expressions", ("real_number_sets",)),
    (4, "linear_functions_graphing", ("linear_functions",)),
    (4, "systems_and_matrices", ("systems_2x2",)),
    (4, "linear_equations_inequalities", ("absolute_value",)),
    (4, "polynomials_and_rationals", ("polynomials",)),
    (4, "quadratics_and_complex", ("quadratics", "quadratic_formula", "completing_the_square")),
    (4, "factoring", ("grouping", "special_products", "zero_product", "two_variable_factoring", "prime_irreducible")),
    (4, "exponents_and_radicals", ("radicals", "rationalize_denominator", "radical_equations", "distance_midpoint")),
    (4, "ratios_proportions_rates", ("algebraic_proportions", "uniform_motion", "direct_inverse_variation")),
    (4, "exponentials_logs_sequences", ("exponential_growth_decay",)),
    (4, "functions_and_conics", ("functions_domain_range",)),
    # Stage 5: algebra_2 / geometry
    (5, "factoring", ("sum_diff_cubes", "quadratic_form", "grouping_3x1", "factor_theorem", "rational_zero_theorem")),
    (5, "quadratics_and_complex", ("complex_numbers",)),
    (5, "polynomials_and_rationals", ("higher_degree_equations", "rational_expressions", "rational_equations")),
    (5, "exponents_and_radicals", ("higher_index_roots", "rational_exponents", "two_radical_squaring", "radical_functions")),
    (5, "ratios_proportions_rates", ("rational_motion_equations", "joint_combined_variation")),
    (5, "systems_and_matrices", ("systems_3x3", "matrices")),
    (5, "exponentials_logs_sequences", ("logarithms", "exponential_equations", "sequences_series")),
    (5, "functions_and_conics", ("conics",)),
    (5, "probability_combinatorics_stats", ("combinatorics", "probability")),
    (5, "trigonometry_and_vectors", ("trigonometry",)),
    (5, "geometry", ("geometry_similarity_congruence", "geometry_circles", "coordinate_geometry")),
    # Stage 6: precalculus
    (6, "exponents_and_radicals", ("fractional_exponents",)),
    (6, "trigonometry_and_vectors", ("trig_identities", "trig_equations", "law_of_sines_cosines", "inverse_trig", "polar_parametric", "vectors")),
    (6, "polynomials_and_rationals", ("partial_fractions", "binomial_theorem")),
    (6, "calculus", ("limits_intro",)),
    # Stage 7: calculus
    (7, "calculus", (
        "limits", "continuity", "derivatives", "chain_rule", "implicit_diff",
        "related_rates", "optimization", "integrals", "ftc",
        "integration_techniques", "differential_equations", "series_convergence",
    )),
)

SKILL_CATALOG: dict[str, SkillDef] = {
    sid: SkillDef(skill_id=sid, intro_stage=stage, domain=domain)
    for stage, domain, sids in _RAW_SKILLS
    for sid in sids
}

_SKILLS_ABOVE_CACHE: dict[int, frozenset[str]] = {}


def get_skill_stage(skill_id: str, default: int = 4) -> int:
    """Return canonical introduction stage ``1..7`` for ``skill_id``."""
    info = SKILL_CATALOG.get(skill_id)
    return info.intro_stage if info is not None else int(default)


def skills_above_stage(max_stage: int) -> frozenset[str]:
    """Return all canonical skills introduced strictly after ``max_stage``."""
    lvl = int(max_stage)
    cached = _SKILLS_ABOVE_CACHE.get(lvl)
    if cached is None:
        cached = frozenset(sid for sid, info in SKILL_CATALOG.items() if info.intro_stage > lvl)
        _SKILLS_ABOVE_CACHE[lvl] = cached
    return cached


def infer_learner_stage_from_type_id(type_id: str) -> int:
    """Infer default curriculum stage ``1..7`` from repository ``type_id`` prefix."""
    tid = str(type_id or "")
    if tid.startswith("g6_"):
        return 2
    if tid.startswith("pa_"):
        return 3
    if tid.startswith("a2_") or tid.startswith("geo_"):
        return 5
    if tid.startswith("pc_"):
        return 6
    if tid.startswith("calc_"):
        return 7
    return 4


# ---------------------------------------------------------------------------
# Trace & Cue-Opacity Helpers
# ---------------------------------------------------------------------------


def branching_factor_from_settings(settings: Mapping[str, Any] | None) -> int:
    """Extract sanitized ``_prompt_branching_factor`` (minimum ``1``)."""
    if not settings:
        return 1
    try:
        return max(1, int(settings.get("_prompt_branching_factor", 1)))
    except (TypeError, ValueError):
        return 1


def start_trace(
    settings: Mapping[str, Any] | None, *, cue_intro_stage: int = 4
) -> tuple[StepTraceBuilder, int]:
    """Initialize a :class:`StepTraceBuilder` with strategy-selection cue opacity."""
    branching = branching_factor_from_settings(settings)
    builder = StepTraceBuilder()
    builder.add_strategy_selection(branching, intro_stage=cue_intro_stage)
    return builder, branching


def format_cued_prompt(
    *,
    cued_prefix: str,
    generic_prefix: str,
    body_tex: str,
    body_txt: str,
    branching_factor: int,
    strip_at: int = 4,
    suffix_tex: str = "",
    suffix_txt: str = "",
) -> tuple[str, str]:
    """Strip method-giveaway prompt cues when ``branching_factor >= strip_at``."""
    prefix = generic_prefix if branching_factor >= strip_at else cued_prefix
    p_tex = rf"\text{{{prefix}}} {body_tex}{suffix_tex}"
    p_txt = f"{prefix} {body_txt}{suffix_txt}"
    return p_tex, p_txt


# ---------------------------------------------------------------------------
# Reusable In-Context Operation Builders (kind="computation")
# Exact weights for the 8 factoring operations are preserved verbatim from PR #52.
# ---------------------------------------------------------------------------


def op_int_gcd(coeffs: Sequence[int], g: int = 1) -> NodeSpec:
    max_abs = max((abs(c) for c in coeffs), default=1)
    w = (
        0.65
        + 0.30 * max(0, len(coeffs) - 2)
        + 0.25 * math.log2(1 + max_abs)
        + (0.45 if abs(g) >= 12 else 0.0)
    )
    return ("op:int_gcd", "arithmetic", w, 2)


def op_poly_div_gcf(
    n_terms: int, total_var_power: int, two_var: bool = False
) -> NodeSpec:
    w = 0.75 + 0.28 * n_terms + 0.22 * total_var_power + (0.55 if two_var else 0.0)
    return ("op:poly_div_gcf", "polynomials", w, 3)


def op_ac_product(a: int, c: int) -> NodeSpec:
    w = 0.85 + 0.35 * len(sp.divisors(max(1, abs(a)))) + 0.25 * math.log2(1 + abs(a * c))
    return ("op:ac_product", "quadratics", w, 4)


def op_factor_pair_search(prod_val: int, sum_val: int) -> NodeSpec:
    w = (
        0.80
        + 0.32 * len(sp.divisors(max(1, abs(prod_val))))
        + 0.24 * math.log2(1 + abs(prod_val))
        + (0.55 if prod_val < 0 else 0.0)
        + (0.35 if sum_val < 0 else 0.0)
    )
    return ("op:factor_pair_search", "quadratics", w, 4)


def op_power_root(
    power: int, max_coeff: int, *, fractional: bool = False, skill: str | None = None
) -> NodeSpec:
    w = (
        0.60
        + 0.25 * power
        + 0.28 * math.log2(1 + max(1, abs(max_coeff)))
        + (1.20 if fractional else 0.0)
    )
    eff_skill = skill if skill is not None else ("fractions" if fractional else "special_products")
    stage = 3 if power == 2 else 4
    return ("op:power_root", eff_skill, w, stage)


def op_synthetic_trials(
    degree: int, candidate_count: int, sum_abs_coeffs: int
) -> NodeSpec:
    w = (
        1.25
        + 0.40 * degree
        + 0.22 * min(12, candidate_count)
        + 0.20 * math.log2(1 + max(1, sum_abs_coeffs))
    )
    return ("op:synthetic_trials", "rational_zero_theorem", w, 5)


def op_linear_root(a: int, b: int, idx: int = 1) -> NodeSpec:
    w = 0.50 + (0.65 if abs(a) > 1 else 0.0) + 0.18 * math.log2(1 + abs(b))
    return (f"op:linear_root_{idx}", "zero_product", w, 3)


def op_frac_exp_simplify(
    low_exp: sp.Expr, a_b: int, c1: int, c2: int, k: int
) -> NodeSpec:
    p_expr, q_expr = sp.fraction(sp.nsimplify(low_exp))
    p = int(p_expr)
    q = int(q_expr)
    w = (
        1.10
        + 0.65 * (q - 1)
        + (0.85 if abs(p) > 1 and q > 1 else 0.20 * abs(p))
        + (0.80 if a_b > 1 else 0.0)
        + 0.22 * math.log2(1 + abs(c1) + abs(c2) + abs(k))
    )
    return ("op:frac_exp_simplify", "fractional_exponents", w, 5)


def op_divisibility_scan(n: int, n_checks: int) -> NodeSpec:
    w = 0.55 + 0.18 * min(10, n_checks) + 0.22 * math.log2(1 + abs(n))
    return ("op:divisibility_scan", "number_theory", w, 2)


def op_prime_factor_tree(n: int, pf: Mapping[int, int]) -> NodeSpec:
    total_exp = sum(pf.values())
    max_p = max(pf, default=2)
    w = (
        0.65
        + 0.34 * total_exp
        + 0.22 * math.log2(1 + abs(n))
        + (0.55 if max_p >= 7 else 0.0)
        + (0.55 if max_p >= 11 else 0.0)
    )
    return ("op:prime_factor_tree", "number_theory", w, 2)


def op_int_lcm(nums: Sequence[int], lcm_val: int) -> NodeSpec:
    w = 0.70 + 0.35 * max(0, len(nums) - 2) + 0.30 * math.log2(1 + max(2, abs(lcm_val)))
    return ("op:int_lcm", "number_theory", w, 2)


def op_integer_arith(
    operands: Sequence[int], *, kind: str = "add_sub", node_id: str = "op:int_arith"
) -> NodeSpec:
    max_abs = max((abs(v) for v in operands), default=1)
    neg_cnt = sum(1 for v in operands if v < 0)
    kind_bonus = {"add_sub": 0.0, "mul": 0.25, "div": 0.40}.get(kind, 0.15)
    w = (
        0.45
        + kind_bonus
        + 0.20 * max(0, len(operands) - 2)
        + 0.20 * math.log2(1 + max_abs)
        + 0.20 * neg_cnt
    )
    return (node_id, "arithmetic", w, 1)


def op_fraction_arith(
    denominators: Sequence[int],
    numerators: Sequence[int] = (),
    *,
    kind: str = "add_sub",
    node_id: str = "op:fraction_arith",
) -> NodeSpec:
    dens = [max(1, abs(int(d))) for d in denominators] or [1]
    lcm_d = math.lcm(*dens)
    unlike = len(set(dens)) > 1
    max_num = max((abs(int(n)) for n in numerators), default=1)
    kind_bonus = {"add_sub": 0.35 if unlike else 0.0, "mul": 0.15, "div": 0.45}.get(kind, 0.2)
    w = 0.85 + kind_bonus + 0.24 * math.log2(1 + lcm_d) + 0.12 * math.log2(1 + max_num)
    return (node_id, "fractions", w, 2)


def op_combine_like_terms(
    n_terms: int,
    max_coeff: int,
    *,
    two_var: bool = False,
    node_id: str = "op:combine_like_terms",
) -> NodeSpec:
    w = 0.55 + 0.22 * max(0, n_terms - 2) + 0.20 * math.log2(1 + abs(max_coeff)) + (0.45 if two_var else 0.0)
    return (node_id, "algebraic_expressions", w, 3)


def op_rearrange_standard_form(
    moved_terms: int = 2, max_coeff: int = 1, *, requires_expansion: bool = False
) -> NodeSpec:
    w = (
        0.65
        + 0.20 * max(1, moved_terms)
        + 0.16 * math.log2(1 + abs(max_coeff))
        + (0.75 if requires_expansion else 0.0)
    )
    return ("op:rearrange_standard_form", "linear_equations", w, 3)


def op_radical_simplify(
    radicand: int, index: int = 2, *, rationalize: bool = False
) -> NodeSpec:
    w = (
        0.75
        + 0.40 * max(0, index - 2)
        + 0.26 * math.log2(1 + abs(radicand))
        + (0.95 if rationalize else 0.0)
    )
    return ("op:radical_simplify", "radicals", w, 4)


def op_combinatorial_eval(n: int, r: int, *, ordered: bool = False) -> NodeSpec:
    eff_r = min(r, max(0, n - r)) if not ordered else r
    w = 0.85 + 0.22 * eff_r + 0.22 * math.log2(1 + max(1, n)) + (0.30 if not ordered else 0.0)
    return ("op:combinatorial_eval", "combinatorics", w, 5)


def op_exponent_laws(
    n_laws: int,
    n_vars: int,
    max_abs_exp: int,
    *,
    fractional_exp: bool = False,
    max_coeff_power: int = 1,
) -> NodeSpec:
    w = (
        0.60
        + 0.30 * max(1, n_laws)
        + 0.28 * max(0, n_vars - 1)
        + 0.18 * math.log2(1 + max(1, max_abs_exp))
        + 0.22 * math.log2(1 + max(1, max_coeff_power))
        + (0.65 if fractional_exp else 0.0)
    )
    return (
        "op:exponent_laws",
        "rational_exponents" if fractional_exp else "exponent_rules",
        w,
        5 if fractional_exp else 3,
    )


def op_sci_notation_shift(
    shift_places: int, sig_digits: int, *, renormalize: bool = False
) -> NodeSpec:
    w = (
        0.55
        + 0.16 * abs(shift_places)
        + 0.18 * max(1, sig_digits - 1)
        + (0.55 if renormalize else 0.0)
    )
    return ("op:sci_notation_shift", "scientific_notation", w, 3)


def op_decimal_mantissa_arith(sig_digits: int, *, kind: str = "mul") -> NodeSpec:
    bonus = {"add_sub": 0.15, "mul": 0.45, "div": 0.65}.get(kind, 0.25)
    w = 0.55 + bonus + 0.24 * max(1, sig_digits)
    return ("op:decimal_mantissa_arith", "decimals", w, 2)


def op_rationalize_conjugate(a: int, b: int, rad: int, num_terms: int = 1) -> NodeSpec:
    w = 1.15 + 0.35 * max(0, num_terms - 1) + 0.24 * math.log2(1 + a * a + b * b * rad)
    return ("op:rationalize_conjugate", "rationalize_denominator", w, 4)


def op_isolate_and_power(
    index: int, rhs_mag: int, *, expand_binomial_rhs: bool = False
) -> NodeSpec:
    w = (
        0.70
        + 0.35 * max(0, index - 2)
        + 0.24 * math.log2(1 + max(1, abs(rhs_mag) ** index))
        + (0.95 if expand_binomial_rhs else 0.0)
    )
    return ("op:isolate_and_power", "radical_equations", w, 4)


def op_domain_check_candidates(n_candidates: int, index: int = 2) -> NodeSpec:
    w = 0.55 + 0.35 * max(1, n_candidates) + (0.20 if index % 2 == 0 else 0.0)
    return ("op:domain_check_candidates", "radical_equations", w, 4)


def op_coord_delta_or_avg(coords: Sequence[int], *, mode: str = "distance") -> NodeSpec:
    max_c = max((abs(c) for c in coords), default=1)
    w = (
        (0.85 if mode == "distance" else 0.60)
        + 0.22 * math.log2(1 + max_c)
        + 0.15 * sum(1 for c in coords if c < 0)
    )
    return ("op:coord_delta_or_avg", "distance_midpoint", w, 4)


def op_decimal_place_round(
    total_digits: int, frac_places: int, *, carry_cascade: bool = False
) -> NodeSpec:
    w = (
        0.55
        + 0.16 * max(1, int(total_digits))
        + 0.24 * max(0, int(frac_places))
        + (0.55 if carry_cascade else 0.0)
    )
    return ("op:decimal_place_round", "decimals", w, 2)


def op_decimal_arith(
    sig_digits_list: Sequence[int],
    frac_places_list: Sequence[int],
    *,
    kind: str = "add_sub",
    shift_places: int = 0,
    node_id: str = "op:decimal_arith",
) -> NodeSpec:
    tot_sig = sum(max(1, int(d)) for d in sig_digits_list)
    max_fp = max((max(0, int(p)) for p in frac_places_list), default=0)
    ragged = len({max(0, int(p)) for p in frac_places_list}) > 1
    kind_bonus = {"add_sub": 0.25 if ragged else 0.0, "mul": 0.35, "div": 0.50}.get(kind, 0.2)
    w = (
        0.65
        + kind_bonus
        + 0.18 * tot_sig
        + 0.20 * max_fp
        + 0.28 * max(0, int(shift_places))
        + 0.25 * max(0, len(sig_digits_list) - 2)
    )
    return (node_id, "decimals", w, 2)


def op_percent_convert(
    sig_digits: int, *, repeating_or_mixed: bool = False, denom: int = 100
) -> NodeSpec:
    w = (
        0.60
        + 0.22 * max(1, int(sig_digits))
        + (0.55 if repeating_or_mixed else 0.0)
        + 0.14 * math.log2(1 + max(2, abs(int(denom))))
    )
    return ("op:percent_convert", "percents", w, 2)


def op_percent_application(
    magnitudes: Sequence[int | float],
    *,
    multi_step: bool = False,
    solve_for_base_or_rate: bool = False,
) -> NodeSpec:
    max_mag = max((abs(float(m)) for m in magnitudes), default=10.0)
    w = (
        0.85
        + 0.18 * math.log2(1.0 + max_mag)
        + (0.75 if multi_step else 0.0)
        + (0.55 if solve_for_base_or_rate else 0.0)
    )
    return ("op:percent_application", "percents", w, 2)


def op_ratio_scale_or_reduce(
    terms: Sequence[int | float],
    *,
    scale_factor: int = 1,
    non_integer_terms: bool = False,
    node_id: str = "op:ratio_scale_or_reduce",
) -> NodeSpec:
    max_t = max((abs(float(t)) for t in terms), default=2.0)
    w = (
        0.60
        + 0.18 * max(0, len(terms) - 2)
        + 0.20 * math.log2(1.0 + max_t)
        + 0.18 * math.log2(1 + max(1, abs(int(scale_factor))))
        + (0.65 if non_integer_terms else 0.0)
    )
    return (node_id, "ratios_proportions", w, 2)


def op_cross_multiply_proportion(
    terms: Sequence[int | float],
    *,
    binomial_terms: int = 0,
    node_id: str = "op:cross_multiply_proportion",
) -> NodeSpec:
    max_t = max((abs(float(t)) for t in terms), default=2.0)
    bt = max(0, int(binomial_terms))
    w = 0.75 + 0.22 * math.log2(1.0 + max_t) + 0.75 * bt
    return (
        node_id,
        "algebraic_proportions" if bt > 0 else "ratios_proportions",
        w,
        4 if bt > 0 else 2,
    )


def op_unit_factor_chain(
    n_steps: int,
    factors: Sequence[int | float],
    *,
    compound_rate: bool = False,
    node_id: str = "op:unit_factor_chain",
) -> NodeSpec:
    multi = int(n_steps) >= 2 or compound_rate
    w = (
        0.65
        + 0.45 * max(0, int(n_steps) - 1)
        + 0.18 * sum(math.log2(1.0 + abs(float(f))) for f in factors)
        + (0.65 if compound_rate else 0.0)
    )
    return (node_id, "unit_conversions" if multi else "unit_rates", w, 3 if multi else 2)


def op_variation_k_solve_eval(
    magnitudes: Sequence[int | float],
    *,
    powers: Sequence[int] = (1,),
    n_vars: int = 2,
    fractional_root: bool = False,
    node_id: str = "op:variation_k_solve_eval",
) -> NodeSpec:
    max_p = max((abs(int(p)) for p in powers), default=1)
    max_m = max((abs(float(m)) for m in magnitudes), default=2.0)
    w = (
        0.80
        + 0.35 * max(0, int(n_vars) - 2)
        + 0.35 * max(0, max_p - 1)
        + 0.20 * math.log2(1.0 + max_m)
        + (0.75 if fractional_root else 0.0)
    )
    if fractional_root:
        skill, stage = "fractional_exponents", 6
    elif n_vars >= 3 or max_p > 1:
        skill, stage = "joint_combined_variation", 5
    else:
        skill, stage = "direct_inverse_variation", 4
    return (node_id, skill, w, stage)


def op_whole_place_or_word(
    digit_count: int,
    *,
    zero_periods: int = 0,
    carry_chain: int = 0,
    node_id: str = "op:whole_place_or_word",
) -> NodeSpec:
    w = (
        0.55
        + 0.14 * max(1, int(digit_count))
        + 0.35 * max(0, int(zero_periods))
        + 0.30 * max(0, int(carry_chain))
    )
    return (node_id, "place_value", w, 1)


def op_long_division_euclid(
    dividend: int,
    divisor: int,
    *,
    has_zero_in_quotient: bool = False,
    node_id: str = "op:long_division_euclid",
) -> NodeSpec:
    w = (
        0.70
        + 0.16 * math.log2(1 + max(1, abs(int(dividend))))
        + 0.24 * math.log2(1 + max(1, abs(int(divisor))))
        + (0.55 if has_zero_in_quotient else 0.0)
    )
    return (node_id, "whole_numbers", w, 2)


def op_number_line_or_order(
    count: int,
    magnitudes: Sequence[int | float],
    *,
    sub_divisions: int = 1,
    has_abs: bool = False,
    node_id: str = "op:number_line_or_order",
) -> NodeSpec:
    max_m = max((abs(float(m)) for m in magnitudes), default=1.0)
    w = (
        0.55
        + 0.20 * max(0, int(count) - 1)
        + 0.16 * math.log2(1.0 + max_m)
        + (0.35 if int(sub_divisions) > 1 else 0.0)
        + (0.45 if has_abs else 0.0)
    )
    return (node_id, "number_line_opposites_abs", w, 2)


def op_pemdas_eval(
    op_count: int,
    max_mag: float,
    *,
    nesting_depth: int = 0,
    has_exponents: bool = False,
    node_id: str = "op:pemdas_eval",
) -> NodeSpec:
    nd = max(0, int(nesting_depth))
    w = (
        0.60
        + 0.30 * max(1, int(op_count))
        + 0.14 * math.log2(1.0 + abs(float(max_mag)))
        + 0.45 * nd
        + (0.40 if has_exponents else 0.0)
    )
    skill, stage = ("numeric_exponents_order", 2) if nd <= 1 else ("order_of_operations", 3)
    return (node_id, skill, w, stage)


def op_linear_expr_combine_or_distribute(
    n_terms: int,
    max_coeff: float,
    *,
    n_groups: int = 1,
    two_var: bool = False,
    rational_coeffs: bool = False,
    node_id: str = "op:linear_expr_combine_or_distribute",
) -> NodeSpec:
    ng = max(1, int(n_groups))
    w = (
        0.60
        + 0.20 * max(0, int(n_terms) - 2)
        + 0.16 * math.log2(1.0 + abs(float(max_coeff)))
        + 0.40 * max(0, ng - 1)
        + (0.50 if two_var else 0.0)
        + (0.55 if rational_coeffs else 0.0)
    )
    skill, stage = (
        ("intro_algebraic_expressions", 2)
        if (not two_var and ng <= 1)
        else ("algebraic_expressions", 3)
    )
    return (node_id, skill, w, stage)


# ---------------------------------------------------------------------------
# Shared Misconception Traps (kind="trap")
# ---------------------------------------------------------------------------

TRAP_UNIT_GCF_REMAINDER: NodeSpec = ("trap:unit_gcf_remainder", "polynomials", 2.8, 4)
TRAP_NEGATIVE_LEADING_SIGN_FLIP: NodeSpec = ("trap:negative_leading_sign_flip", "polynomials", 2.6, 4)
TRAP_OPPOSITE_SIGN_BINOMIAL: NodeSpec = ("trap:opposite_sign_binomial", "grouping", 3.2, 4)
TRAP_SUM_OF_SQUARES_IRREDUCIBLE: NodeSpec = ("trap:sum_of_squares_irreducible", "prime_irreducible", 3.4, 4)
TRAP_PRIME_TRINOMIAL_EXHAUSTION: NodeSpec = ("trap:prime_trinomial_exhaustion", "prime_irreducible", 3.0, 4)
TRAP_ZERO_ROOT_MONOMIAL_FACTOR: NodeSpec = ("trap:zero_root_monomial_factor", "zero_product", 2.4, 4)
TRAP_EXTRANEOUS_NEGATIVE_ROOT: NodeSpec = ("trap:extraneous_negative_root", "word_problem", 2.2, 4)

TRAP_PSEUDO_PRIME_ODD_COMPOSITE: NodeSpec = ("trap:pseudo_prime_odd_composite", "number_theory", 2.2, 2)
TRAP_PAIRWISE_PRODUCT_FOR_LCM: NodeSpec = ("trap:pairwise_product_for_lcm", "number_theory", 2.0, 2)
TRAP_GCF_VS_LCM_CONFUSION: NodeSpec = ("trap:gcf_vs_lcm_confusion", "number_theory", 2.4, 2)

TRAP_QUOTIENT_INTERNAL_ZERO: NodeSpec = ("trap:quotient_internal_zero", "whole_numbers", 2.1, 2)
TRAP_NEGATIVE_ORDER_MAGNITUDE: NodeSpec = ("trap:negative_order_magnitude", "number_line_opposites_abs", 2.2, 2)
TRAP_OUTSIDE_NEG_ABS_VALUE: NodeSpec = ("trap:outside_neg_abs_value", "number_line_opposites_abs", 2.3, 2)
TRAP_SUBTRACT_NEGATIVE_SIGN: NodeSpec = ("trap:subtract_negative_sign", "signed_integers", 2.1, 3)
TRAP_NEGATED_POWER_VS_PAREN_BASE: NodeSpec = ("trap:negated_power_vs_paren_base", "signed_integers", 2.4, 3)
TRAP_PEMDAS_LEFT_TO_RIGHT_MD_AS: NodeSpec = ("trap:pemdas_left_to_right_md_as", "numeric_exponents_order", 2.2, 2)
TRAP_DIVISION_BY_ZERO_ZERO: NodeSpec = ("trap:division_by_zero_zero", "signed_integers", 2.3, 3)
TRAP_VERBAL_LESS_THAN_REVERSAL: NodeSpec = ("trap:verbal_less_than_reversal", "intro_algebraic_expressions", 2.2, 2)
TRAP_DISTRIBUTE_FIRST_TERM_ONLY_OR_NEG_SIGN: NodeSpec = ("trap:distribute_first_term_only_or_neg_sign", "intro_algebraic_expressions", 2.3, 2)

TRAP_ADD_DENOMINATORS_DIRECTLY: NodeSpec = ("trap:add_denominators_directly", "fractions", 2.1, 2)
TRAP_MIXED_NUMBER_BORROW_OR_IMPROPER: NodeSpec = ("trap:mixed_number_borrow_or_improper", "fractions", 2.2, 2)
TRAP_RECIPROCAL_WRONG_OPERAND: NodeSpec = ("trap:reciprocal_wrong_operand", "fractions", 2.1, 2)
TRAP_DECIMAL_MISALIGN_RAGGED: NodeSpec = ("trap:decimal_misalign_ragged", "decimals", 2.0, 2)
TRAP_DECIMAL_PRODUCT_LEADING_ZEROS: NodeSpec = ("trap:decimal_product_leading_zeros", "decimals", 2.1, 2)
TRAP_DECIMAL_DIVISOR_SHIFT: NodeSpec = ("trap:decimal_divisor_shift", "decimals", 2.2, 2)
TRAP_ROUNDING_NINE_CARRY: NodeSpec = ("trap:rounding_nine_carry", "decimals", 1.9, 2)
TRAP_PERCENT_DECIMAL_SHIFT_DIRECTION: NodeSpec = ("trap:percent_decimal_shift_direction", "percents", 2.0, 2)
TRAP_PERCENT_CHANGE_WRONG_BASE: NodeSpec = ("trap:percent_change_wrong_base", "percent_applications", 2.3, 3)
TRAP_DISCOUNT_AMOUNT_VS_SALE_PRICE: NodeSpec = ("trap:discount_amount_vs_sale_price", "percent_applications", 2.1, 3)
TRAP_INTEREST_TIME_IN_MONTHS: NodeSpec = ("trap:interest_time_in_months", "percent_applications", 2.2, 3)

TRAP_RATIO_ORDER_REVERSAL: NodeSpec = ("trap:ratio_order_reversal", "ratios_proportions", 2.0, 2)
TRAP_PART_TO_PART_VS_WHOLE: NodeSpec = ("trap:part_to_part_vs_whole", "ratios_proportions", 2.1, 2)
TRAP_ADDITIVE_RATIO_SCALING: NodeSpec = ("trap:additive_ratio_scaling", "ratios_proportions", 2.2, 2)
TRAP_RATE_RECIPROCAL_DIRECTION: NodeSpec = ("trap:rate_reciprocal_direction", "unit_rates", 2.1, 2)
TRAP_UNIT_FACTOR_INVERTED: NodeSpec = ("trap:unit_factor_inverted", "unit_rates", 2.2, 2)
TRAP_SIMILAR_CORRESPONDENCE_MISMATCH: NodeSpec = ("trap:similar_correspondence_mismatch", "similar_figures", 2.3, 3)
TRAP_DRT_TIME_UNITS_OR_CURRENT_SIGN: NodeSpec = ("trap:drt_time_units_or_current_sign", "uniform_motion", 2.4, 4)
TRAP_DIRECT_VS_INVERSE_CONFUSION: NodeSpec = ("trap:direct_vs_inverse_confusion", "direct_inverse_variation", 2.4, 4)

TRAP_INEQUALITY_SIGN_FLIP: NodeSpec = ("trap:inequality_sign_flip", "linear_inequalities", 2.4, 3)
TRAP_EXTRANEOUS_DOMAIN_ROOT: NodeSpec = ("trap:extraneous_domain_root", "radical_equations", 2.8, 4)
TRAP_DIVIDE_BY_ZERO_RESTRICTION: NodeSpec = ("trap:divide_by_zero_restriction", "rational_expressions", 2.5, 5)

TRAP_NEGATIVE_EXPONENT_SIGN: NodeSpec = ("trap:negative_exponent_sign", "exponent_rules", 2.2, 3)
TRAP_ZERO_EXPONENT_ONE: NodeSpec = ("trap:zero_exponent_one", "exponent_rules", 1.8, 3)
TRAP_POWER_TO_COEFF_DISTRIBUTION: NodeSpec = ("trap:power_to_coeff_distribution", "exponent_rules", 2.1, 3)
TRAP_SCI_NOTATION_DIRECTION: NodeSpec = ("trap:sci_notation_direction", "scientific_notation", 2.0, 3)
TRAP_ADD_EXPONENTS_IN_SCI_SUM: NodeSpec = ("trap:add_exponents_in_sci_sum", "scientific_notation", 2.3, 3)
TRAP_ADD_RADICANDS_DIRECTLY: NodeSpec = ("trap:add_radicands_directly", "radicals", 2.3, 4)
TRAP_BINOMIAL_SQUARE_DROP_MIDDLE: NodeSpec = ("trap:binomial_square_drop_middle", "radicals", 2.4, 4)
TRAP_PRINCIPAL_ROOT_NEGATIVE_RHS: NodeSpec = ("trap:principal_root_negative_rhs", "radical_equations", 2.6, 4)
TRAP_EVEN_NUMERATOR_TWO_BRANCHES: NodeSpec = ("trap:even_numerator_two_branches", "rational_exponents", 2.6, 5)
TRAP_ODD_ROOT_FALSE_RESTRICTION: NodeSpec = ("trap:odd_root_false_restriction", "radical_functions", 2.2, 5)
TRAP_SUBTRACT_INSTEAD_OF_AVERAGE_MIDPOINT: NodeSpec = ("trap:subtract_instead_of_average_midpoint", "distance_midpoint", 2.0, 4)


# ---------------------------------------------------------------------------
# Shared Orthogonal Modifiers
# ---------------------------------------------------------------------------

MOD_PULL_MONOMIAL_GCF = ModifierDef(
    "mod_pull_monomial_gcf",
    description="Multiply core by a numeric or monomial GCF so student factors GCF first.",
    prereq_archetypes=("poly_factor_monomial_gcf",),
)
MOD_NEGATIVE_LEADING_COEFF = ModifierDef(
    "mod_negative_leading_coeff",
    description="Negate leading coefficient so student factors out -1 first.",
)
MOD_REORDER_TERMS = ModifierDef(
    "mod_reorder_terms",
    description="Present terms out of descending standard order.",
)
MOD_TWO_VARIABLE_HOMOGENEOUS = ModifierDef(
    "mod_two_variable_homogeneous",
    description="Homogenize polynomial in two variables (e.g. x^2 + bxy + cy^2).",
    skills_added=frozenset({"two_variable_factoring"}),
)
MOD_ITERATED_FACTORING = ModifierDef(
    "mod_iterated_factoring",
    description="One resulting factor factors again (e.g. A^4 - B^4 or 4 linear factors).",
)
MOD_PRIME_IRREDUCIBLE = ModifierDef(
    "mod_prime_irreducible",
    description="Irreducible polynomial over the integers (Prime or GCF-only sum of squares).",
    skills_added=frozenset({"prime_irreducible"}),
    opt_out_flag="allow_prime_irreducible",
    default_enabled=True,
)
MOD_NONSTANDARD_EQUATION_LHS_RHS = ModifierDef(
    "mod_nonstandard_equation_lhs_rhs",
    description="Present polynomial equation with non-zero RHS requiring rearrangement first.",
)
MOD_THREE_OPERANDS = ModifierDef(
    "mod_three_operands",
    description="Extend binary operation (GCF/LCM/fraction/decimal) to 3 operands.",
)
MOD_SIGNED_NUMBERS = ModifierDef(
    "mod_signed_numbers",
    description="Include negative signed rational or decimal operands requiring sign rules.",
    skills_added=frozenset({"signed_integers"}),
    prereq_archetypes=("signed_add_subtract",),
)
MOD_MIXED_NUMBERS = ModifierDef(
    "mod_mixed_numbers",
    description="Include mixed-number operands requiring improper-fraction conversion or borrowing.",
    skills_added=frozenset({"fractions"}),
    prereq_archetypes=("frac_convert_mixed_and_improper",),
)
MOD_RATIONAL_QUANTITIES = ModifierDef(
    "mod_rational_quantities",
    description="Use fractional or decimal rational operands/coefficients instead of integers.",
    skills_added=frozenset({"fractions", "decimals"}),
    prereq_archetypes=("frac_add_unlike_denominators", "dec_add"),
)
MOD_NESTED_GROUPING_OR_ABS = ModifierDef(
    "mod_nested_grouping_or_abs",
    description="Include nested brackets/fraction-bar grouping or absolute-value grouping bars.",
    skills_added=frozenset({"order_of_operations"}),
    prereq_archetypes=("expr_order_of_operations_numeric", "num_absolute_value_evaluate"),
)
MOD_TWO_VARIABLES_OR_POWERS = ModifierDef(
    "mod_two_variables_or_powers",
    description="Include two variables or quadratic/higher-degree terms in algebraic expressions.",
    skills_added=frozenset({"algebraic_expressions"}),
    prereq_archetypes=("expr_combine_like_terms",),
)
MOD_FRACTIONAL_OR_DECIMAL_QUANTITIES = ModifierDef(
    "mod_fractional_or_decimal_quantities",
    description="Use decimal or fractional/mixed-number terms instead of whole numbers.",
    skills_added=frozenset({"proportions_rates"}),
    prereq_archetypes=("frac_multiply", "dec_multiply"),
)
MOD_ROOT_POWER_VARIATION = ModifierDef(
    "mod_root_power_variation",
    description="Include square-root or cube-root powers in variation models.",
    skills_added=frozenset({"fractional_exponents"}),
    prereq_archetypes=("exp_convert_radical_rational_form",),
)
MOD_NEGATIVE_EXPONENTS = ModifierDef(
    "mod_negative_exponents",
    description="Include negative exponents requiring reciprocal normalization.",
    skills_added=frozenset({"exponent_rules"}),
    prereq_archetypes=("exp_product_quotient_power_laws",),
)
MOD_VARIABLE_RADICAND = ModifierDef(
    "mod_variable_radicand",
    description="Include positive variable powers inside the radicand.",
    skills_added=frozenset({"radicals"}),
    prereq_archetypes=("rad_simplify_nth_root",),
)
MOD_HIGHER_INDEX_RADICAL = ModifierDef(
    "mod_higher_index_radical",
    description="Use cube roots or fourth roots (index n in {3, 4}) instead of square roots.",
    skills_added=frozenset({"higher_index_roots"}),
    prereq_archetypes=("rad_simplify_nth_root",),
)


# ---------------------------------------------------------------------------
# Shared Step-Local Polynomial Modifier Helper
# ---------------------------------------------------------------------------


def apply_polynomial_modifiers_to_trace(
    builder: StepTraceBuilder,
    core_expr: sp.Expr,
    lead: sp.Expr,
    factors: Sequence[tuple[sp.Expr, int]],
    *,
    x: sp.Symbol,
    y: sp.Symbol | None,
    modifiers: frozenset[str],
    frac: float,
    rng: random.Random,
    is_prime_core: bool = False,
) -> tuple[str, str, str, dict[str, Any]]:
    """Apply GCF, negative-lead, and reorder twists with strictly step-local trace edges.

    Any GCF or negative-lead extraction is recorded as its own preceding step so
    later core steps never wire long-range edges back to Step 0.
    """
    knobs: dict[str, Any] = {}
    has_gcf = "mod_pull_monomial_gcf" in modifiers
    has_neg = "mod_negative_leading_coeff" in modifiers
    has_reorder = "mod_reorder_terms" in modifiers
    has_two_var = "mod_two_variable_homogeneous" in modifiers
    has_iter = "mod_iterated_factoring" in modifiers

    if has_two_var:
        knobs["two_variable"] = True
    if has_iter:
        knobs["iterated"] = True
    if is_prime_core:
        knobs["prime_irreducible"] = True

    residual_before_gcf = sp.expand(core_expr)
    g_coeff = 1
    g_xpow = 0
    g_ypow = 0

    if has_gcf:
        if frac >= 0.5:
            g_coeff = rng.choice([2, 3, 4, 5, 6])
            g_xpow = rng.choice([1, 2])
            g_ypow = rng.choice([0, 1]) if y is not None else 0
        else:
            g_coeff = rng.choice([2, 3, 4, 5, 6, 7])
            g_xpow = rng.choice([0, 1])
            g_ypow = 0
        gcf_expr = (
            sp.Integer(g_coeff)
            * (x ** g_xpow)
            * ((y ** g_ypow) if (y is not None and g_ypow) else 1)
        )
        core_expr = sp.expand(gcf_expr * core_expr)
        lead = sp.expand(lead * gcf_expr)
        knobs["gcf"] = str(gcf_expr)

    if has_neg:
        core_expr = sp.expand(-core_expr)
        lead = -lead
        knobs["negative_lead"] = True

    expanded = sp.expand(core_expr)
    terms = sort_poly_terms_descending(expanded, x)

    reordered = False
    if has_reorder and len(terms) >= 2:
        terms, reordered = scramble_terms(terms, rng)
        knobs["reordered"] = reordered

    if reordered:
        builder.add_recognition(
            "recog:reordered_terms", 1.8, skill="polynomials", intro_stage=4
        )

    if has_gcf or has_neg:
        prep_concepts: list[NodeSpec] = []
        prep_ops: list[NodeSpec] = []
        prep_traps: list[NodeSpec] = []
        if has_gcf:
            prep_concepts.append(("concept:factor_out_gcf", "polynomials", 2.8, 4))
            prep_ops.append(op_int_gcd(poly_int_coeffs(expanded), g_coeff))
            prep_ops.append(
                op_poly_div_gcf(
                    len(terms), g_xpow + g_ypow, two_var=(y is not None and g_ypow > 0)
                )
            )
            if has_unit_term(residual_before_gcf):
                prep_traps.append(TRAP_UNIT_GCF_REMAINDER)
        else:
            prep_concepts.append(("concept:factor_out_neg_one", "polynomials", 1.6, 4))
            prep_ops.append(
                ("op:negate_polynomial_terms", "polynomials", 0.55 + 0.18 * len(terms), 3)
            )
        if has_neg:
            prep_traps.append(TRAP_NEGATIVE_LEADING_SIGN_FLIP)
        builder.add_step(concepts=prep_concepts, operations=prep_ops, traps=prep_traps)

    prompt_body_tex, prompt_body_txt = render_poly_terms(terms)

    if is_prime_core and (lead == 1 or lead == -1):
        ans_tex = r"\text{Prime}"
    elif is_prime_core:
        ans_tex, _ = fmt_factored_product(lead, [(sp.expand(expanded / lead), 1)])
    else:
        ans_tex, _ = fmt_factored_product(lead, factors)

    return prompt_body_tex, prompt_body_txt, ans_tex, knobs
