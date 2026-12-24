"""Proof-of-concept Question-as-Unit implementation for **Factoring** (Challenge-Graph v2).

Removes the 5 integer number-theory archetypes (``num_*``) and their 7 Grade 6 /
Pre-Algebra topics, keeping the **19 algebraic/polynomial factoring and
solve-by-factoring archetypes** (Tiers B, C, D, E), **7 composable modifiers**,
and **17 Algebra 1, Algebra 2, and Precalculus ``TopicSpec``s**.

Every generated :class:`QuestionInstance` emits one unified, sparse, step-local
:class:`ChallengeGraph` scored via ``S(q; l)`` with no artificial ``0..25`` fitting.
Topics classify valid instances into five regions:
``too_easy | easy | medium | hard | too_hard``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
import random
from typing import Any

import sympy as sp

from .schema import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    ArchetypeTopicRule,
    ModifierDef,
    QuestionArchetype,
    QuestionInstance,
    StepTraceBuilder,
    TopicSpec,
)

_VARS_SINGLE = ("x", "y", "t", "n", "m", "p", "u", "a")
_VAR_PAIRS = (("x", "y"), ("a", "b"), ("u", "v"), ("m", "n"), ("r", "s"), ("p", "q"))

_RECT_CTX = [
    ("garden", "rectangular garden", "feet"),
    ("rug", "rectangular area rug", "feet"),
    ("poster", "rectangular poster", "inches"),
    ("patio", "rectangular stone patio", "meters"),
    ("placemat", "rectangular placemat", "inches"),
    ("courtyard", "rectangular courtyard", "meters"),
]

_PYTH_TRIPLES = [
    (3, 4, 5),
    (5, 12, 13),
    (6, 8, 10),
    (8, 15, 17),
    (9, 12, 15),
    (7, 24, 25),
    (10, 24, 26),
    (12, 16, 20),
]

_ALG1_EXCLUDED_SKILLS: frozenset[str] = frozenset({
    "sum_diff_cubes",
    "quadratic_form",
    "grouping_3x1",
    "complex_numbers",
    "factor_theorem",
    "rational_zero_theorem",
    "fractional_exponents",
    "higher_degree_equations",
})


# ---------------------------------------------------------------------------
# Formatting & symbol helpers (preserved verified math rendering)
# ---------------------------------------------------------------------------


def _clamp_frac(intensity: float) -> float:
    return max(0.0, min(1.0, float(intensity)))


def _branching_factor(settings: Mapping[str, Any]) -> int:
    try:
        return max(1, int(settings.get("_prompt_branching_factor", 1)))
    except (TypeError, ValueError):
        return 1


def _pick_var(rng: random.Random, settings: Mapping[str, Any]) -> str:
    if settings.get("only_x"):
        return "x"
    return rng.choice(_VARS_SINGLE)


def _pick_var_pair(rng: random.Random, settings: Mapping[str, Any]) -> tuple[str, str]:
    if settings.get("only_x"):
        return ("x", "y")
    return rng.choice(_VAR_PAIRS)


def _fmt_plain(expr: sp.Expr) -> str:
    return str(expr).replace("**", "^").replace("*", "")


def _fmt_tex(expr: sp.Expr) -> str:
    return sp.latex(expr)


def _fmt_term_tex(term: sp.Expr, first: bool) -> str:
    t = sp.latex(term)
    if first:
        return t
    if t.startswith("-"):
        return f" - {t[1:].lstrip()}"
    return f" + {t}"


def _fmt_term_plain(term: sp.Expr, first: bool) -> str:
    t = _fmt_plain(term)
    if first:
        return t
    if t.startswith("-"):
        return f" - {t[1:].lstrip()}"
    return f" + {t}"


def _render_terms(terms: list[sp.Expr]) -> tuple[str, str]:
    nonzero = [t for t in terms if sp.simplify(t) != 0]
    if not nonzero:
        return "0", "0"
    tex = "".join(_fmt_term_tex(t, i == 0) for i, t in enumerate(nonzero))
    txt = "".join(_fmt_term_plain(t, i == 0) for i, t in enumerate(nonzero))
    return tex, txt


def _fmt_monomial_factor(lead: sp.Expr) -> tuple[str, str]:
    if lead == 1:
        return "", ""
    if lead == -1:
        return "-", "-"
    return _fmt_tex(lead), _fmt_plain(lead)


def _fmt_factored_product(lead: sp.Expr, factors: list[tuple[sp.Expr, int]]) -> tuple[str, str]:
    """Render ``lead * prod(fac**exp)`` cleanly in textbook factored form."""
    lead_tex, lead_txt = _fmt_monomial_factor(lead)
    tex_parts: list[str] = [lead_tex] if lead_tex else []
    txt_parts: list[str] = [lead_txt] if lead_txt else []
    for fac, exp in factors:
        ft = _fmt_tex(fac)
        fp = _fmt_plain(fac)
        if exp == 1:
            tex_parts.append(f"({ft})")
            txt_parts.append(f"({fp})")
        else:
            tex_parts.append(f"({ft})^{{{exp}}}")
            txt_parts.append(f"({fp})^{exp}")
    if not tex_parts:
        return "1", "1"
    return "".join(tex_parts), "".join(txt_parts)


def _fmt_root_tex(r: sp.Expr) -> str:
    return sp.latex(sp.nsimplify(r))


def _fmt_roots(var: str, roots: list[sp.Expr]) -> str:
    def _sort_key(v: sp.Expr) -> tuple[int, float, float, str]:
        cv = complex(sp.N(v))
        is_cplx = 0 if abs(cv.imag) < 1e-12 else 1
        return (is_cplx, round(cv.real, 8), round(cv.imag, 8), str(v))

    uniq: list[sp.Expr] = []
    for r in roots:
        rs = sp.simplify(r)
        if not any(sp.simplify(rs - u) == 0 for u in uniq):
            uniq.append(rs)
    uniq.sort(key=_sort_key)
    return ", ".join(f"{var} = {_fmt_root_tex(r)}" for r in uniq)


def _poly_int_coeffs(expr: sp.Expr) -> list[int]:
    coeffs: list[int] = []
    for term in sp.Add.make_args(sp.expand(expr)):
        c = term.as_coeff_Mul()[0]
        if c.is_integer:
            coeffs.append(int(c))
    return coeffs or [1]


def _has_unit_term(expr: sp.Expr) -> bool:
    """True if any expanded term is +1 or -1 (triggers unit GCF remainder trap)."""
    for term in sp.Add.make_args(sp.expand(expr)):
        if term in (sp.Integer(1), sp.Integer(-1)):
            return True
    return False


# ---------------------------------------------------------------------------
# Reusable in-context operation builders (kind="computation")
# ---------------------------------------------------------------------------


def _op_int_gcd(coeffs: Sequence[int], g: int = 1) -> tuple[str, str, float, int]:
    max_abs = max((abs(c) for c in coeffs), default=1)
    w = (
        0.65
        + 0.30 * max(0, len(coeffs) - 2)
        + 0.25 * math.log2(1 + max_abs)
        + (0.45 if abs(g) >= 12 else 0.0)
    )
    return ("op:int_gcd", "arithmetic", w, 2)


def _op_poly_div_gcf(
    n_terms: int, total_var_power: int, two_var: bool = False
) -> tuple[str, str, float, int]:
    w = 0.75 + 0.28 * n_terms + 0.22 * total_var_power + (0.55 if two_var else 0.0)
    return ("op:poly_div_gcf", "polynomials", w, 3)


def _op_ac_product(a: int, c: int) -> tuple[str, str, float, int]:
    w = 0.85 + 0.35 * len(sp.divisors(max(1, abs(a)))) + 0.25 * math.log2(1 + abs(a * c))
    return ("op:ac_product", "quadratics", w, 4)


def _op_factor_pair_search(prod_val: int, sum_val: int) -> tuple[str, str, float, int]:
    w = (
        0.80
        + 0.32 * len(sp.divisors(max(1, abs(prod_val))))
        + 0.24 * math.log2(1 + abs(prod_val))
        + (0.55 if prod_val < 0 else 0.0)
        + (0.35 if sum_val < 0 else 0.0)
    )
    return ("op:factor_pair_search", "quadratics", w, 4)


def _op_power_root(
    power: int, max_coeff: int, *, fractional: bool = False
) -> tuple[str, str, float, int]:
    w = (
        0.60
        + 0.25 * power
        + 0.28 * math.log2(1 + max(1, abs(max_coeff)))
        + (1.20 if fractional else 0.0)
    )
    skill = "fractions" if fractional else "special_products"
    stage = 3 if power == 2 else 4
    return ("op:power_root", skill, w, stage)


def _op_synthetic_trials(
    degree: int, candidate_count: int, sum_abs_coeffs: int
) -> tuple[str, str, float, int]:
    w = (
        1.25
        + 0.40 * degree
        + 0.22 * min(12, candidate_count)
        + 0.20 * math.log2(1 + max(1, sum_abs_coeffs))
    )
    return ("op:synthetic_trials", "rational_zero_theorem", w, 5)


def _op_linear_root(a: int, b: int, idx: int = 1) -> tuple[str, str, float, int]:
    w = 0.50 + (0.65 if abs(a) > 1 else 0.0) + 0.18 * math.log2(1 + abs(b))
    return (f"op:linear_root_{idx}", "zero_product", w, 3)


def _op_frac_exp_simplify(
    low_exp: sp.Expr, a_b: int, c1: int, c2: int, k: int
) -> tuple[str, str, float, int]:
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


# ---------------------------------------------------------------------------
# Step-local modifier application & paper-offloading trace helper
# ---------------------------------------------------------------------------


def _prepare_poly_trace_and_modifiers(
    builder: StepTraceBuilder,
    core_expr: sp.Expr,
    lead: sp.Expr,
    factors: list[tuple[sp.Expr, int]],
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
    later core factoring operations never wire long-range edges back to Step 0.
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
        lead = sp.simplify(lead * gcf_expr)
        knobs["gcf"] = str(gcf_expr)

    if has_neg:
        core_expr = sp.expand(-core_expr)
        lead = -lead
        knobs["negative_lead"] = True

    expanded = sp.expand(core_expr)
    terms = list(sp.Add.make_args(expanded))
    terms.sort(
        key=lambda t: (
            int(sp.Poly(t, x).degree()) if t.has(x) else 0,
            sum(sp.Poly(t, *t.free_symbols).monoms()[0]) if t.free_symbols else 0,
        ),
        reverse=True,
    )

    reordered = False
    if has_reorder and len(terms) >= 2:
        orig = list(terms)
        if len(terms) == 2:
            terms = [terms[1], terms[0]]
        else:
            for _ in range(6):
                rng.shuffle(terms)
                if terms != orig:
                    break
        reordered = terms != orig
        knobs["reordered"] = reordered

    # Pre-step recognition for scrambled term order.
    if reordered:
        builder.add_recognition(
            "recog:reordered_terms", 1.8, skill="polynomials", intro_stage=4
        )

    # Step 0 (Prep step): GCF and/or leading -1 extraction, isolated from core step.
    if has_gcf or has_neg:
        prep_concepts: list[tuple[str, str, float, int]] = []
        prep_ops: list[tuple[str, str, float, int]] = []
        prep_traps: list[tuple[str, str, float, int]] = []
        if has_gcf:
            prep_concepts.append(("concept:factor_out_gcf", "polynomials", 2.8, 4))
            prep_ops.append(_op_int_gcd(_poly_int_coeffs(expanded), g_coeff))
            prep_ops.append(
                _op_poly_div_gcf(
                    len(terms), g_xpow + g_ypow, two_var=(y is not None and g_ypow > 0)
                )
            )
            if _has_unit_term(residual_before_gcf):
                prep_traps.append(("trap:unit_gcf_remainder", "polynomials", 2.8, 4))
        else:
            prep_concepts.append(("concept:factor_out_neg_one", "polynomials", 1.6, 4))
            prep_ops.append(
                ("op:negate_polynomial_terms", "polynomials", 0.55 + 0.18 * len(terms), 3)
            )
        if has_neg:
            prep_traps.append(("trap:negative_leading_sign_flip", "polynomials", 2.6, 4))
        builder.add_step(concepts=prep_concepts, operations=prep_ops, traps=prep_traps)

    prompt_body_tex, prompt_body_txt = _render_terms(terms)

    if is_prime_core and (lead == 1 or lead == -1):
        ans_tex = r"\text{Prime}"
    elif is_prime_core:
        ans_tex, _ = _fmt_factored_product(lead, [(sp.expand(expanded / lead), 1)])
    else:
        ans_tex, _ = _fmt_factored_product(lead, factors)

    return prompt_body_tex, prompt_body_txt, ans_tex, knobs


def _start_builder(settings: Mapping[str, Any]) -> tuple[StepTraceBuilder, int]:
    branching = _branching_factor(settings)
    builder = StepTraceBuilder()
    builder.add_strategy_selection(branching, intro_stage=4)
    return builder, branching


# ---------------------------------------------------------------------------
# Tier B — Monomial GCF & Grouping (5 Archetypes)
# ---------------------------------------------------------------------------


def _gen_poly_gcf_monomial_list(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)

    n_terms = 3 if frac >= 0.5 else 2
    two_var = frac >= 0.45 and not settings.get("only_x")
    if frac < 0.35:
        g = rng.choice([2, 3, 4, 5, 6])
        ms_hi = 6
        ex_min = rng.randint(1, 2)
        ex_delta_hi = 2
    elif frac < 0.7:
        g = rng.choice([4, 6, 8, 9, 10, 12])
        ms_hi = 8
        ex_min = rng.randint(1, 3)
        ex_delta_hi = 3
    else:
        g = rng.choice([8, 9, 12, 14, 15, 18])
        ms_hi = 10
        ex_min = rng.randint(2, 4)
        ex_delta_hi = 4

    while True:
        ms = rng.sample(range(2, ms_hi + 1), n_terms)
        if math.gcd(*ms) == 1:
            break

    ex_deltas = [0] + [rng.randint(0, ex_delta_hi) for _ in range(n_terms - 1)]
    rng.shuffle(ex_deltas)
    if two_var:
        ey_min = rng.randint(1, 2 if frac < 0.7 else 3)
        ey_deltas = [0] + [rng.randint(0, ex_delta_hi) for _ in range(n_terms - 1)]
        rng.shuffle(ey_deltas)
    else:
        ey_min = 0
        ey_deltas = [0] * n_terms

    monos = [
        sp.Integer(g * ms[i]) * (x ** (ex_min + ex_deltas[i])) * (y ** (ey_min + ey_deltas[i]))
        for i in range(n_terms)
    ]
    coeffs = [g * m for m in ms]
    gcf_expr = sp.Integer(g) * (x ** ex_min) * (y ** ey_min)

    concepts: list[tuple[str, str, float, int]] = [("concept:monomial_gcf", "polynomials", 2.4, 4)]
    if two_var:
        concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
    max_var_pow = max(ex_min + ex_deltas[i] + ey_min + ey_deltas[i] for i in range(n_terms))
    builder.add_step(
        concepts=concepts,
        operations=[
            _op_int_gcd(coeffs, g),
            _op_poly_div_gcf(n_terms, max_var_pow, two_var=two_var),
        ],
    )

    tex_list = ", ".join(_fmt_tex(m) for m in monos)
    txt_list = ", ".join(_fmt_plain(m) for m in monos)
    return QuestionInstance(
        archetype_id="poly_gcf_monomial_list",
        prompt_latex=rf"\text{{Find the greatest common factor of }} {tex_list}.",
        prompt_text=f"Find the greatest common factor of {txt_list}.",
        answer_latex=_fmt_tex(gcf_expr),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"n_terms": n_terms, "two_var": two_var, "g": g, "ex_min": ex_min, "ey_min": ey_min},
        sub_form="gcf_monomials_2var" if two_var else "gcf_monomials_1var",
        context_id=f"gcf_mono_{n_terms}_{int(two_var)}",
    )


def build_monomial_gcf_instance(
    res: sp.Expr,
    gcf_expr: sp.Expr,
    *,
    x: sp.Symbol,
    y: sp.Symbol | None = None,
    modifiers: frozenset[str] = frozenset(),
    branching_factor: int = 1,
    knobs: Mapping[str, Any] | None = None,
) -> QuestionInstance:
    """Build a ``poly_factor_monomial_gcf`` instance and step-local trace from exact expressions."""
    builder = StepTraceBuilder()
    builder.add_strategy_selection(branching_factor, intro_stage=4)

    res_exp = sp.expand(res)
    full = sp.expand(gcf_expr * res_exp)
    lead = gcf_expr

    if "mod_negative_leading_coeff" in modifiers:
        full = sp.expand(-full)
        lead = -lead

    terms = list(sp.Add.make_args(full))
    terms.sort(
        key=lambda t: (
            int(sp.Poly(t, x).degree()) if t.has(x) else 0,
            sum(sp.Poly(t, *t.free_symbols).monoms()[0]) if t.free_symbols else 0,
        ),
        reverse=True,
    )
    reordered = False
    if "mod_reorder_terms" in modifiers and len(terms) >= 2:
        terms = list(reversed(terms))
        reordered = True
    if reordered:
        builder.add_recognition("recog:reordered_terms", 1.8, skill="polynomials", intro_stage=4)

    two_var = (y is not None and full.has(y)) or ("mod_two_variable_homogeneous" in modifiers)
    concepts: list[tuple[str, str, float, int]] = [("concept:factor_out_gcf", "polynomials", 2.8, 4)]
    if two_var:
        concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))

    traps: list[tuple[str, str, float, int]] = []
    if _has_unit_term(res_exp):
        traps.append(("trap:unit_gcf_remainder", "polynomials", 2.8, 4))
    if "mod_negative_leading_coeff" in modifiers:
        traps.append(("trap:negative_leading_sign_flip", "polynomials", 2.6, 4))

    g_num_expr = gcf_expr.as_coeff_Mul()[0]
    g_int = abs(int(g_num_expr)) if g_num_expr.is_integer else 1
    gx = int(sp.Poly(gcf_expr, x).degree()) if gcf_expr.has(x) else 0
    gy = int(sp.Poly(gcf_expr, y).degree()) if (y is not None and gcf_expr.has(y)) else 0

    builder.add_step(
        concepts=concepts,
        traps=traps,
        operations=[
            _op_int_gcd(_poly_int_coeffs(full), g_int),
            _op_poly_div_gcf(len(terms), gx + gy, two_var=two_var),
        ],
    )

    p_tex, p_txt = _render_terms(terms)
    ans_tex, _ = _fmt_factored_product(lead, [(res_exp, 1)])
    n_terms = len(terms)
    return QuestionInstance(
        archetype_id="poly_factor_monomial_gcf",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=dict(knobs or {"g": g_int, "gx": gx, "gy": gy, "n_terms": n_terms, "two_var": two_var}),
        sub_form="monomial_gcf_3term" if n_terms >= 3 else "monomial_gcf_2term",
        context_id=f"mgcf_{n_terms}_{int(two_var)}",
    )


def _gen_poly_factor_monomial_gcf(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    branching = _branching_factor(settings)
    two_var = ("mod_two_variable_homogeneous" in modifiers) or (
        frac >= 0.72 and not settings.get("only_x")
    )
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)

    n_terms = 3 if frac >= 0.45 else 2
    if frac < 0.35:
        g = rng.choice([2, 3, 4, 5, 6])
        gx = 0 if rng.random() < 0.7 else 1
    elif frac < 0.7:
        g = rng.choice([4, 6, 7, 8, 9, 10])
        gx = rng.randint(1, 2)
    else:
        g = rng.choice([6, 8, 9, 12, 14])
        gx = rng.randint(2, 3)
    gy = rng.randint(1, 2) if two_var else 0
    gcf_expr = sp.Integer(g) * (x ** gx) * (y ** gy)

    res = x + sp.Integer(1)
    for _ in range(35):
        if n_terms == 2:
            c1 = rng.choice([1, 2, 3, 5]) if frac < 0.5 else rng.choice([2, 3, 5, 7])
            c2_pool = [1, 2, 3, 5, 7] if frac < 0.3 else [-7, -5, -3, -2, -1, 1, 2, 3, 5, 7]
            c2 = rng.choice(c2_pool)
            if math.gcd(abs(c1), abs(c2)) != 1:
                continue
            deg_gap = 1 if frac < 0.6 else rng.choice([1, 2])
            res = sp.Integer(c1) * (x ** deg_gap) + (
                sp.Integer(c2) * y if two_var else sp.Integer(c2)
            )
        else:
            c1 = rng.choice([2, 3, 4, 5])
            c2 = rng.choice([-7, -5, -3, -2, 2, 3, 5, 7])
            c3 = rng.choice([-5, -3, -1, 1, 3, 5, 7])
            if math.gcd(math.gcd(abs(c1), abs(c2)), abs(c3)) != 1:
                continue
            res = (
                sp.Integer(c1) * (x ** 2) + sp.Integer(c2) * x * y + sp.Integer(c3) * (y ** 2)
                if two_var
                else sp.Integer(c1) * (x ** 2) + sp.Integer(c2) * x + sp.Integer(c3)
            )
        _, fac_list = sp.factor_list(res)
        if len(fac_list) == 1 and fac_list[0][1] == 1:
            break

    return build_monomial_gcf_instance(
        res,
        gcf_expr,
        x=x,
        y=(y if two_var else None),
        modifiers=modifiers,
        branching_factor=branching,
        knobs={"g": g, "gx": gx, "gy": gy, "n_terms": n_terms, "two_var": two_var},
    )


def _gen_poly_factor_common_binomial(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)

    if frac < 0.35:
        a = 1
        b = rng.choice([v for v in range(-5, 6) if v != 0])
        p = rng.choice([2, 3, 4, 5])
        q = rng.choice([v for v in range(-5, 6) if v != 0 and math.gcd(p, abs(v)) == 1])
        sign_flip = False
    elif frac < 0.7:
        a = rng.choice([1, 2, 3])
        b = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(a, abs(v)) == 1])
        p = rng.choice([2, 3, 4, 5, 6])
        q = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(p, abs(v)) == 1])
        sign_flip = rng.random() < 0.5
    else:
        a = rng.choice([2, 3, 4])
        b = rng.choice([v for v in range(-9, 10) if v != 0 and math.gcd(a, abs(v)) == 1])
        p = rng.choice([3, 4, 5, 6, 7])
        q = rng.choice([v for v in range(-8, 9) if v != 0 and math.gcd(p, abs(v)) == 1])
        sign_flip = True

    binom = sp.Integer(a) * x + sp.Integer(b)
    outer = sp.Integer(p) * x + sp.Integer(q)
    if "mod_negative_leading_coeff" in modifiers:
        p_disp, q_disp = -p, -q
        lead = sp.Integer(-1)
    else:
        p_disp, q_disp = p, q
        lead = sp.Integer(1)

    t1 = sp.Integer(p_disp) * x
    if sign_flip:
        q_shown = -q_disp
        binom_shown = sp.expand(-binom)
    else:
        q_shown = q_disp
        binom_shown = binom

    sign_str = " + " if q_shown > 0 else " - "
    q_abs = abs(q_shown)
    q_coeff_tex = "" if q_abs == 1 else str(q_abs)
    p_tex = f"{_fmt_tex(t1)}({_fmt_tex(binom)}){sign_str}{q_coeff_tex}({_fmt_tex(binom_shown)})"
    p_txt = f"{_fmt_plain(t1)}({_fmt_plain(binom)}){sign_str}{q_coeff_tex}({_fmt_plain(binom_shown)})"

    traps: list[tuple[str, str, float, int]] = []
    if sign_flip:
        traps.append(("trap:opposite_sign_binomial", "grouping", 3.2, 4))
    if "mod_negative_leading_coeff" in modifiers:
        traps.append(("trap:negative_leading_sign_flip", "polynomials", 2.6, 4))

    builder.add_step(
        concepts=[("concept:common_binomial_factor", "polynomials", 3.4, 4)],
        traps=traps,
        operations=[
            _op_poly_div_gcf(2, 1 + (1 if a > 1 else 0)),
            (
                "op:binomial_match",
                "polynomials",
                0.65 + 0.14 * (abs(b) + abs(q)) + (0.45 if a > 1 else 0.0),
                4,
            ),
        ],
    )

    ans_tex, _ = _fmt_factored_product(lead, [(binom, 1), (outer, 1)])
    return QuestionInstance(
        archetype_id="poly_factor_common_binomial",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": b, "p": p, "q": q, "sign_flip": sign_flip},
        sub_form="common_binom_sign_flip" if sign_flip else "common_binom_direct",
        context_id="common_binom_sign_flip" if sign_flip else "common_binom_direct",
    )


def _gen_poly_factor_grouping_2x2(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, branching = _start_builder(settings)
    two_var = ("mod_two_variable_homogeneous" in modifiers) or (
        frac < 0.45 and not settings.get("only_x") and rng.random() < 0.45
    )
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    iterated = "mod_iterated_factoring" in modifiers

    neg_pair_trap = False
    k_iter = 0
    if iterated:
        a = rng.choice([1, 2]) if frac < 0.5 else rng.choice([2, 3, 4])
        b = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(a, abs(v)) == 1])
        k_iter = rng.choice([2, 3]) if frac < 0.5 else rng.choice([3, 4, 5])
        f1 = sp.Integer(a) * x + sp.Integer(b)
        f2 = x - sp.Integer(k_iter)
        f3 = x + sp.Integer(k_iter)
        core = sp.expand(f1 * (x ** 2 - sp.Integer(k_iter ** 2)))
        factors = [(f1, 1), (f2, 1), (f3, 1)]
        sub = "grouping_cubic_diff_squares"
        coeffs = [a, b, -a * k_iter * k_iter, -b * k_iter * k_iter]
        b_abs, d_abs = abs(b), k_iter * k_iter
        neg_pair_trap = True
    elif two_var:
        a = 1 if frac < 0.5 else rng.choice([2, 3])
        c = 1 if frac < 0.5 else rng.choice([2, 3])
        b = rng.choice([v for v in range(-8, 9) if v != 0 and math.gcd(a, abs(v)) == 1])
        d_pool = [v for v in (range(1, 6) if frac < 0.35 else range(-8, 9)) if v != 0 and math.gcd(c, abs(v)) == 1]
        if frac >= 0.72:
            d_pool = [v for v in range(-8, 0) if math.gcd(c, abs(v)) == 1]
        d = rng.choice(d_pool)
        f1 = sp.Integer(a) * x + sp.Integer(b)
        f2 = sp.Integer(c) * y + sp.Integer(d)
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        sub = "grouping_two_var"
        coeffs = [a * c, b * c, a * d, b * d]
        b_abs, d_abs = abs(b), abs(d)
        neg_pair_trap = d < 0
    else:
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4])
        c = 1 if frac < 0.55 else rng.choice([2, 3])
        b = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(a, abs(v)) == 1])
        if frac < 0.35:
            d_choices = [2, 3, 5]
        elif frac < 0.72:
            d_choices = [-7, -5, -3, -2, 2, 3, 5, 7]
        else:
            d_choices = [-11, -7, -5, -3, -2]
        d = rng.choice([v for v in d_choices if math.gcd(c, abs(v)) == 1])
        f1 = sp.Integer(a) * x + sp.Integer(b)
        f2 = sp.Integer(c) * (x ** 2) + sp.Integer(d)
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        sub = "grouping_cubic"
        coeffs = [a * c, b * c, a * d, b * d]
        b_abs, d_abs = abs(b), abs(d)
        neg_pair_trap = d < 0

    p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
        builder,
        core,
        sp.Integer(1),
        factors,
        x=x,
        y=(y if two_var else None),
        modifiers=modifiers,
        frac=frac,
        rng=rng,
    )

    step_a_concepts: list[tuple[str, str, float, int]] = [("concept:grouping_2x2", "grouping", 4.4, 4)]
    if two_var:
        step_a_concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
    step_a_traps: list[tuple[str, str, float, int]] = []
    if neg_pair_trap:
        step_a_traps.append(("trap:opposite_sign_binomial", "grouping", 3.2, 4))

    builder.add_step(
        concepts=step_a_concepts,
        traps=step_a_traps,
        operations=[
            _op_int_gcd(coeffs),
            _op_poly_div_gcf(4, 2 if two_var else 3, two_var=two_var),
        ],
    )
    builder.add_step(
        concepts=[("concept:common_binomial_factor", "polynomials", 2.2, 4)],
        operations=[("op:binomial_collect", "grouping", 0.60 + 0.12 * (b_abs + d_abs), 4)],
    )
    if iterated:
        builder.add_step(
            concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
            operations=[_op_power_root(2, k_iter * k_iter)],
        )

    # Cue opacity: strip method hint when branching_factor >= 4.
    if branching >= 4:
        prompt_tex = rf"\text{{Factor completely: }} {p_tex}"
        prompt_txt = f"Factor completely: {p_txt}"
    else:
        prompt_tex = rf"\text{{Factor completely by grouping: }} {p_tex}"
        prompt_txt = f"Factor completely by grouping: {p_txt}"

    return QuestionInstance(
        archetype_id="poly_factor_grouping_2x2",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


def _gen_poly_factor_grouping_3x1_diff_squares(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)

    a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5])
    b_lim = 5 if frac < 0.45 else 8
    b = rng.choice([v for v in range(-b_lim, b_lim + 1) if v != 0 and math.gcd(a, abs(v)) == 1])
    c = rng.choice([1, 2, 3] if frac < 0.45 else [4, 5, 6, 7])
    use_y_in_pst = frac >= 0.45 and rng.choice([True, False])
    negated_pst = frac >= 0.65

    if use_y_in_pst:
        u_expr = sp.Integer(a) * x + sp.Integer(b) * y
        v_expr = sp.Integer(c)
    else:
        u_expr = sp.Integer(a) * x + sp.Integer(b)
        v_expr = sp.Integer(c) * y

    if negated_pst:
        core = sp.expand(v_expr ** 2 - u_expr ** 2)
        f1 = sp.expand(v_expr - u_expr)
        f2 = sp.expand(v_expr + u_expr)
        sub = "grouping_3x1_negated_pst"
    else:
        core = sp.expand(u_expr ** 2 - v_expr ** 2)
        f1 = sp.expand(u_expr - v_expr)
        f2 = sp.expand(u_expr + v_expr)
        sub = "grouping_3x1_pst_minus_sq"

    p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
        builder,
        core,
        sp.Integer(1),
        [(f1, 1), (f2, 1)],
        x=x,
        y=y,
        modifiers=modifiers,
        frac=frac,
        rng=rng,
    )

    step_a_traps: list[tuple[str, str, float, int]] = []
    if negated_pst:
        step_a_traps.append(("trap:negative_leading_sign_flip", "polynomials", 2.6, 4))
    builder.add_step(
        concepts=[
            ("concept:grouping_3x1_pst", "grouping_3x1", 6.2, 5),
            ("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4),
        ],
        traps=step_a_traps,
        operations=[_op_power_root(2, max(a * a, b * b))],
    )
    builder.add_step(
        concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
        operations=[_op_power_root(2, c * c)],
    )

    return QuestionInstance(
        archetype_id="poly_factor_grouping_3x1_diff_squares",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": b, "c": c, "negated_pst": negated_pst, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Tier C — Quadratic & Special-Product Factoring (6 Archetypes)
# ---------------------------------------------------------------------------


def _gen_poly_factor_trinomial_monic(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    two_var = "mod_two_variable_homogeneous" in modifiers
    is_prime = "mod_prime_irreducible" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if is_prime:
        b_pool = [v for v in (range(-6, 7) if frac < 0.45 else range(-12, 13)) if v != 0]
        c_pool = [v for v in (range(3, 14) if frac < 0.45 else range(-24, 28)) if v != 0]
        b, c = 1, 5
        for _ in range(50):
            cb = rng.choice(b_pool)
            cc = rng.choice(c_pool)
            disc = cb * cb - 4 * cc
            if disc < 0 or (disc > 0 and math.isqrt(disc) ** 2 != disc):
                b, c = cb, cc
                break
        core = sp.expand(x ** 2 + sp.Integer(b) * x * y_sym + sp.Integer(c) * (y_sym ** 2))
        factors: list[tuple[sp.Expr, int]] = []
        b_signed, c_signed = b, c
        knobs: dict[str, Any] = {"b": b, "c": c, "prime": True}
    else:
        if frac < 0.34:
            lo_r, hi_r, allow_neg = 1, 5, False
        elif frac < 0.7:
            lo_r, hi_r, allow_neg = 2, 9, True
        else:
            lo_r, hi_r, allow_neg = 4, 14, True
        r1, r2 = 1, 2
        for _ in range(50):
            cand1 = rng.randint(lo_r, hi_r)
            cand2 = rng.randint(lo_r, hi_r)
            if allow_neg:
                if frac >= 0.7:
                    # Ensure at least one negative sign at high intensity.
                    s1 = rng.choice([-1, 1])
                    s2 = -1 if s1 == 1 else rng.choice([-1, 1])
                else:
                    s1, s2 = rng.choice([-1, 1]), rng.choice([-1, 1])
                cand1 *= s1
                cand2 *= s2
            # Disjointness: exclude perfect squares (r1 == r2) and diff of squares (r1 == -r2).
            if cand1 == cand2 or cand1 == -cand2:
                continue
            r1, r2 = cand1, cand2
            break
        f1 = x + sp.Integer(r1) * y_sym
        f2 = x + sp.Integer(r2) * y_sym
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        b_signed, c_signed = r1 + r2, r1 * r2
        knobs = {"r1": r1, "r2": r2, "c_divisors": len(sp.divisors(abs(c_signed)))}

    p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
        builder,
        core,
        sp.Integer(1),
        factors,
        x=x,
        y=(y if two_var else None),
        modifiers=modifiers,
        frac=frac,
        rng=rng,
        is_prime_core=is_prime,
    )

    concepts: list[tuple[str, str, float, int]] = [("concept:monic_trinomial", "quadratics", 3.6, 4)]
    if two_var:
        concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
    traps: list[tuple[str, str, float, int]] = []
    if is_prime:
        traps.append(("trap:prime_trinomial_exhaustion", "prime_irreducible", 3.0, 4))

    builder.add_step(
        concepts=concepts,
        traps=traps,
        operations=[_op_factor_pair_search(c_signed, b_signed)],
    )

    return QuestionInstance(
        archetype_id="poly_factor_trinomial_monic",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={**knobs, **mknobs},
        sub_form="monic_prime" if is_prime else ("monic_2var" if two_var else "monic_trinomial"),
        context_id="monic_prime" if is_prime else ("monic_2var" if two_var else "monic_trinomial"),
    )


def _gen_poly_factor_trinomial_nonmonic(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    two_var = "mod_two_variable_homogeneous" in modifiers
    is_prime = "mod_prime_irreducible" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if is_prime:
        a_pool = [2, 3] if frac < 0.45 else [3, 4, 5, 6]
        a_val, b_signed, c_signed = 2, 1, 3
        for _ in range(60):
            ca = rng.choice(a_pool)
            cb = rng.choice([v for v in range(-11, 12) if v != 0])
            cc = rng.choice([v for v in range(-12, 13) if v != 0])
            if math.gcd(math.gcd(ca, abs(cb)), abs(cc)) != 1:
                continue
            disc = cb * cb - 4 * ca * cc
            if disc < 0 or (disc > 0 and math.isqrt(disc) ** 2 != disc):
                a_val, b_signed, c_signed = ca, cb, cc
                break
        core = sp.expand(
            sp.Integer(a_val) * (x ** 2)
            + sp.Integer(b_signed) * x * y_sym
            + sp.Integer(c_signed) * (y_sym ** 2)
        )
        factors: list[tuple[sp.Expr, int]] = []
        sub = "nonmonic_prime"
        knobs: dict[str, Any] = {"a": a_val, "b": b_signed, "c": c_signed, "prime": True}
    else:
        p1, p2, q1, q2, a_val, b_signed, c_signed = 2, 1, 1, 1, 2, 3, 1
        for _ in range(80):
            if frac < 0.36:
                p1, p2 = rng.choice([(2, 1), (3, 1)])
                q_lim = 4
            elif frac < 0.72:
                p1, p2 = rng.choice([(2, 2), (2, 3), (3, 2), (4, 1), (5, 1), (7, 1)])
                q_lim = 7
            else:
                p1, p2 = rng.choice([(2, 3), (3, 4), (2, 5), (3, 5), (4, 3), (2, 6), (3, 6)])
                q_lim = 9
            q1 = rng.choice([v for v in range(-q_lim, q_lim + 1) if v != 0 and math.gcd(p1, abs(v)) == 1])
            q2 = rng.choice([v for v in range(-q_lim, q_lim + 1) if v != 0 and math.gcd(p2, abs(v)) == 1])
            if p1 == p2 and (q1 == q2 or q1 == -q2):
                continue
            ca = p1 * p2
            cb = p1 * q2 + p2 * q1
            cc = q1 * q2
            if cb == 0 or math.gcd(math.gcd(ca, abs(cb)), abs(cc)) != 1:
                continue
            a_val, b_signed, c_signed = ca, cb, cc
            break
        f1 = sp.Integer(p1) * x + sp.Integer(q1) * y_sym
        f2 = sp.Integer(p2) * x + sp.Integer(q2) * y_sym
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        sub = "nonmonic_composite_a" if (p1 > 1 and p2 > 1) else "nonmonic_prime_a"
        knobs = {"a": a_val, "p1": p1, "p2": p2, "q1": q1, "q2": q2, "ac": abs(a_val * c_signed)}

    p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
        builder,
        core,
        sp.Integer(1),
        factors,
        x=x,
        y=(y if two_var else None),
        modifiers=modifiers,
        frac=frac,
        rng=rng,
        is_prime_core=is_prime,
    )

    concepts: list[tuple[str, str, float, int]] = [("concept:nonmonic_trinomial", "quadratics", 5.4, 4)]
    if two_var:
        concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
    traps: list[tuple[str, str, float, int]] = []
    if is_prime:
        traps.append(("trap:prime_trinomial_exhaustion", "prime_irreducible", 3.0, 4))

    builder.add_step(
        concepts=concepts,
        traps=traps,
        operations=[
            _op_ac_product(a_val, c_signed),
            _op_factor_pair_search(a_val * c_signed, b_signed),
        ],
    )

    return QuestionInstance(
        archetype_id="poly_factor_trinomial_nonmonic",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={**knobs, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


def _gen_poly_factor_diff_squares(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    two_var = "mod_two_variable_homogeneous" in modifiers
    iterated = "mod_iterated_factoring" in modifiers
    is_prime = "mod_prime_irreducible" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if is_prime:
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5])
        b = rng.choice([v for v in (range(2, 7) if frac < 0.45 else range(3, 12)) if math.gcd(a, v) == 1])
        core = sp.expand((sp.Integer(a) * x) ** 2 + (sp.Integer(b) * y_sym) ** 2)
        p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
            builder,
            core,
            sp.Integer(1),
            [],
            x=x,
            y=(y if two_var else None),
            modifiers=modifiers,
            frac=frac,
            rng=rng,
            is_prime_core=True,
        )
        concepts: list[tuple[str, str, float, int]] = [("concept:diff_of_squares", "special_products", 3.5, 4)]
        if two_var:
            concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
        builder.add_step(
            concepts=concepts,
            traps=[("trap:sum_of_squares_irreducible", "prime_irreducible", 3.4, 4)],
            operations=[_op_power_root(2, max(a * a, b * b))],
        )
        return QuestionInstance(
            archetype_id="poly_factor_diff_squares",
            prompt_latex=rf"\text{{Factor completely over the integers: }} {p_tex}",
            prompt_text=f"Factor completely over the integers: {p_txt}",
            answer_latex=ans_tex,
            graph=builder.build(),
            modifiers=tuple(sorted(modifiers)),
            knobs={"a": a, "b": b, "sum_of_squares_prime": True, **mknobs},
            sub_form="sum_squares_prime",
            context_id="diff_squares_prime",
        )

    if iterated:
        a = 1 if frac < 0.5 else rng.choice([2, 3])
        b = rng.choice([v for v in ((1, 2, 3) if frac < 0.5 else (2, 3, 4, 5)) if math.gcd(a, v) == 1])
        u = sp.Integer(a) * x
        v = sp.Integer(b) * y_sym
        core = sp.expand(u ** 4 - v ** 4)
        factors = [(u ** 2 + v ** 2, 1), (u - v, 1), (u + v, 1)]
        sub = "diff_fourth_powers"
        p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
            builder, core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
            modifiers=modifiers, frac=frac, rng=rng,
        )
        concepts_1: list[tuple[str, str, float, int]] = [("concept:diff_of_squares", "special_products", 3.5, 4)]
        if two_var:
            concepts_1.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
        builder.add_step(
            concepts=concepts_1,
            operations=[_op_power_root(4, max(a ** 4, b ** 4))],
        )
        # Use skill="special_products" so allow_prime_irreducible=False does not block A^4 - B^4.
        builder.add_step(
            concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
            traps=[("trap:sum_of_squares_irreducible", "special_products", 2.0, 4)],
            operations=[_op_power_root(2, max(a * a, b * b))],
        )
        return QuestionInstance(
            archetype_id="poly_factor_diff_squares",
            prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
            prompt_text=f"Factor completely: {p_txt}",
            answer_latex=ans_tex,
            graph=builder.build(),
            modifiers=tuple(sorted(modifiers)),
            knobs={"sub": sub, "a": a, "b": b, **mknobs},
            sub_form=sub,
            context_id=sub,
        )

    if frac >= 0.72 and not modifiers and rng.random() < 0.55:
        p_num, p_den = rng.choice([(1, 2), (1, 3), (2, 3), (3, 4), (2, 5), (3, 5)])
        q_num, q_den = rng.choice([(1, 4), (1, 5), (3, 5), (4, 5), (1, 6), (5, 6)])
        A = sp.Rational(p_num, p_den) * x
        B = sp.Rational(q_num, q_den)
        core = sp.expand(A ** 2 - B ** 2)
        ans_tex = rf"\left({_fmt_tex(A - B)}\right)\left({_fmt_tex(A + B)}\right)"
        builder.add_step(
            concepts=[
                ("concept:diff_of_squares", "special_products", 3.5, 4),
                ("concept:fractional_square_roots", "fractions", 1.8, 4),
            ],
            operations=[_op_power_root(2, max(p_den ** 2, q_den ** 2), fractional=True)],
        )
        return QuestionInstance(
            archetype_id="poly_factor_diff_squares",
            prompt_latex=rf"\text{{Factor completely: }} {_fmt_tex(core)}",
            prompt_text=f"Factor completely: {_fmt_plain(core)}",
            answer_latex=ans_tex,
            graph=builder.build(),
            modifiers=(),
            knobs={"fraction_squares": True, "A": str(A), "B": str(B)},
            sub_form="diff_squares_fractional",
            context_id="diff_squares_frac",
        )

    a = 1 if frac < 0.35 else rng.choice([2, 3, 4, 5] if frac < 0.7 else [3, 4, 5, 6, 7, 8, 9, 11, 12])
    b_hi = 6 if frac < 0.35 else (10 if frac < 0.7 else 13)
    b_pool = [v for v in range(1, b_hi + 1) if math.gcd(a, v) == 1 and (a > 1 or v >= 2)]
    b = rng.choice(b_pool)
    u = sp.Integer(a) * x
    v = sp.Integer(b) * y_sym
    core = sp.expand(u ** 2 - v ** 2)
    factors = [(u - v, 1), (u + v, 1)]
    sub = "diff_squares_nonmonic" if a > 1 else "diff_squares_monic"

    p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
        builder, core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
        modifiers=modifiers, frac=frac, rng=rng,
    )
    concepts = [("concept:diff_of_squares", "special_products", 3.5, 4)]
    if two_var:
        concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
    builder.add_step(
        concepts=concepts,
        operations=[_op_power_root(2, max(a * a, b * b))],
    )
    return QuestionInstance(
        archetype_id="poly_factor_diff_squares",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, "a": a, "b": b, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


def _gen_poly_factor_perfect_square_trinomial(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    two_var = "mod_two_variable_homogeneous" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if frac < 0.35:
        a = 1
        b_mag = rng.randint(2, 5)
        sign = 1
    elif frac < 0.7:
        a = rng.choice([1, 2, 3, 4])
        b_mag = rng.choice([v for v in range(1, 8) if math.gcd(a, v) == 1 and (a > 1 or v >= 2)])
        sign = rng.choice([-1, 1])
    else:
        a = rng.choice([3, 4, 5, 6, 7, 9])
        b_mag = rng.choice([v for v in range(3, 10) if math.gcd(a, v) == 1])
        sign = -1

    fac = sp.Integer(a) * x + sp.Integer(sign * b_mag) * y_sym
    core = sp.expand(fac ** 2)

    p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
        builder, core, sp.Integer(1), [(fac, 2)], x=x, y=(y if two_var else None),
        modifiers=modifiers, frac=frac, rng=rng,
    )
    concepts: list[tuple[str, str, float, int]] = [
        ("concept:perfect_square_trinomial", "special_products", 4.1, 4)
    ]
    if two_var:
        concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
    builder.add_step(
        concepts=concepts,
        operations=[
            _op_power_root(2, max(a * a, b_mag * b_mag)),
            (
                "op:verify_middle_2ab",
                "special_products",
                0.65 + 0.25 * math.log2(1 + 2 * a * b_mag) + (0.35 if sign < 0 else 0.0),
                4,
            ),
        ],
    )

    return QuestionInstance(
        archetype_id="poly_factor_perfect_square_trinomial",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": sign * b_mag, **mknobs},
        sub_form="pst_nonmonic" if a > 1 else "pst_monic",
        context_id="pst_nonmonic" if a > 1 else "pst_monic",
    )


def _gen_poly_factor_sum_diff_cubes(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    two_var = "mod_two_variable_homogeneous" in modifiers
    iterated = "mod_iterated_factoring" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if iterated:
        b = rng.choice([1, 2] if frac < 0.5 else [2, 3])
        v = sp.Integer(b) * y_sym
        core = sp.expand(x ** 6 - v ** 6)
        factors = [
            (x - v, 1),
            (x + v, 1),
            (sp.expand(x ** 2 + x * v + v ** 2), 1),
            (sp.expand(x ** 2 - x * v + v ** 2), 1),
        ]
        sub = "diff_sixth_powers"
        p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
            builder, core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
            modifiers=modifiers, frac=frac, rng=rng,
        )
        step1_concepts: list[tuple[str, str, float, int]] = [("concept:diff_of_squares", "special_products", 3.5, 4)]
        if two_var:
            step1_concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
        builder.add_step(concepts=step1_concepts, operations=[_op_power_root(2, b ** 6)])
        builder.add_step(
            concepts=[("concept:sum_diff_cubes", "sum_diff_cubes", 5.8, 5)],
            operations=[_op_power_root(3, b ** 3)],
        )
        return QuestionInstance(
            archetype_id="poly_factor_sum_diff_cubes",
            prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
            prompt_text=f"Factor completely: {p_txt}",
            answer_latex=ans_tex,
            graph=builder.build(),
            modifiers=tuple(sorted(modifiers)),
            knobs={"b": b, "sixth_power": True, **mknobs},
            sub_form=sub,
            context_id=sub,
        )

    if frac >= 0.72 and not modifiers and rng.random() < 0.6:
        k = rng.choice([-5, -4, -3, -2, 2, 3, 4, 5])
        c = rng.choice([2, 3, 4])
        is_sum = rng.choice([True, False])
        A = x + sp.Integer(k)
        B = sp.Integer(c) * x
        if is_sum:
            p_tex = rf"({_fmt_tex(A)})^{{3}} + {c**3}{vx}^{{3}}"
            p_txt = f"({_fmt_plain(A)})^3 + {c**3}{vx}^3"
        else:
            p_tex = rf"({_fmt_tex(A)})^{{3}} - {c**3}{vx}^{{3}}"
            p_txt = f"({_fmt_plain(A)})^3 - {c**3}{vx}^3"
        expr_full = sp.expand((A ** 3 + B ** 3) if is_sum else (A ** 3 - B ** 3))
        lead, flist = sp.factor_list(expr_full)
        ans_tex, _ = _fmt_factored_product(lead, flist)
        builder.add_recognition("recog:binomial_base_chunk", 2.0, skill="sum_diff_cubes", intro_stage=5)
        builder.add_step(
            concepts=[("concept:sum_diff_cubes", "sum_diff_cubes", 5.8, 5)],
            operations=[_op_power_root(3, c ** 3)],
        )
        builder.add_step(
            concepts=[("concept:simplify_binomial_factors", "polynomials", 1.8, 4)],
            operations=[
                ("op:combine_binomial_cube_factors", "polynomials", 1.5 + 0.25 * (abs(k) + c), 4)
            ],
        )
        return QuestionInstance(
            archetype_id="poly_factor_sum_diff_cubes",
            prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
            prompt_text=f"Factor completely: {p_txt}",
            answer_latex=ans_tex,
            graph=builder.build(),
            modifiers=(),
            knobs={"k": k, "c": c, "is_sum": is_sum, "binomial_base": True},
            sub_form="cubes_binomial_base",
            context_id="cubes_binomial_base",
        )

    if frac < 0.36:
        a = 1
        b = rng.choice([2, 3, 4])
    elif frac < 0.72:
        a = rng.choice([1, 2, 3])
        b = rng.choice([v for v in range(2, 6) if math.gcd(a, v) == 1])
    else:
        a = rng.choice([3, 4, 5])
        b = rng.choice([v for v in range(3, 8) if math.gcd(a, v) == 1])
    is_sum = rng.choice([True, False])
    u = sp.Integer(a) * x
    v = sp.Integer(b) * y_sym
    if is_sum:
        core = sp.expand(u ** 3 + v ** 3)
        factors = [(u + v, 1), (sp.expand(u ** 2 - u * v + v ** 2), 1)]
    else:
        core = sp.expand(u ** 3 - v ** 3)
        factors = [(u - v, 1), (sp.expand(u ** 2 + u * v + v ** 2), 1)]
    sub = "sum_cubes" if is_sum else "diff_cubes"

    p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
        builder, core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
        modifiers=modifiers, frac=frac, rng=rng,
    )
    concepts = [("concept:sum_diff_cubes", "sum_diff_cubes", 5.8, 5)]
    if two_var:
        concepts.append(("concept:two_variable_homogeneity", "two_variable_factoring", 1.9, 4))
    builder.add_step(
        concepts=concepts,
        operations=[
            _op_power_root(3, max(a ** 3, b ** 3)),
            (
                "op:soap_trinomial_squares",
                "sum_diff_cubes",
                0.80 + 0.30 * math.log2(1 + a * a + a * b + b * b),
                5,
            ),
        ],
    )
    return QuestionInstance(
        archetype_id="poly_factor_sum_diff_cubes",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": b, "is_sum": is_sum, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


def _gen_poly_factor_quadratic_form_sub(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, branching = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    iterated = "mod_iterated_factoring" in modifiers

    if not iterated and 0.42 <= frac < 0.74 and not modifiers and rng.random() < 0.5:
        k = rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
        r1, r2 = rng.sample([v for v in range(-6, 7) if v != 0], 2)
        b_u = r1 + r2
        c_u = r1 * r2
        base = x + sp.Integer(k)
        b_sign = " + " if b_u > 0 else " - "
        c_sign = " + " if c_u > 0 else " - "
        b_str = "" if abs(b_u) == 1 else str(abs(b_u))
        p_tex = rf"({_fmt_tex(base)})^{{2}}{b_sign}{b_str}({_fmt_tex(base)}){c_sign}{abs(c_u)}"
        p_txt = f"({_fmt_plain(base)})^2{b_sign}{b_str}({_fmt_plain(base)}){c_sign}{abs(c_u)}"
        f1 = sp.expand(base + sp.Integer(r1))
        f2 = sp.expand(base + sp.Integer(r2))
        lead, flist = sp.factor_list(sp.expand(f1 * f2))
        ans_tex, _ = _fmt_factored_product(lead, flist)

        builder.add_recognition("recog:binomial_base_chunk", 2.0, skill="quadratic_form", intro_stage=5)
        builder.add_step(
            concepts=[("concept:quadratic_form_substitution", "quadratic_form", 5.2, 5)],
            operations=[_op_factor_pair_search(c_u, b_u)],
        )
        builder.add_step(
            concepts=[("concept:back_substitute_simplify", "polynomials", 2.0, 4)],
            operations=[
                ("op:backsub_combine", "polynomials", 0.90 + 0.20 * (abs(k) + abs(r1) + abs(r2)), 4)
            ],
        )
        if branching >= 4:
            prompt_tex = rf"\text{{Factor completely: }} {p_tex}"
            prompt_txt = f"Factor completely: {p_txt}"
        else:
            prompt_tex = rf"\text{{Factor completely by substitution: }} {p_tex}"
            prompt_txt = f"Factor completely by substitution: {p_txt}"
        return QuestionInstance(
            archetype_id="poly_factor_quadratic_form_sub",
            prompt_latex=prompt_tex,
            prompt_text=prompt_txt,
            answer_latex=ans_tex,
            graph=builder.build(),
            modifiers=(),
            knobs={"kind": "binomial_sub", "k": k, "r1": r1, "r2": r2},
            sub_form="quad_form_binomial_sub",
            context_id="quad_form_binomial_sub",
        )

    lead: sp.Expr = sp.Integer(1)
    if iterated:
        s1, s2 = rng.sample([1, 2, 3] if frac < 0.5 else [2, 3, 4], 2)
        core = sp.expand((x ** 2 - sp.Integer(s1 ** 2)) * (x ** 2 - sp.Integer(s2 ** 2)))
        factors = [
            (x - sp.Integer(s1), 1),
            (x + sp.Integer(s1), 1),
            (x - sp.Integer(s2), 1),
            (x + sp.Integer(s2), 1),
        ]
        sub = "quad_form_4_linear"
        knobs: dict[str, Any] = {"s1": s1, "s2": s2}
        p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
            builder, core, lead, factors, x=x, y=None,
            modifiers=modifiers, frac=frac, rng=rng,
        )
        builder.add_step(
            concepts=[("concept:quadratic_form_substitution", "quadratic_form", 5.2, 5)],
            operations=[],
        )
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.2, 4)],
            operations=[_op_factor_pair_search((s1 * s1) * (s2 * s2), -(s1 * s1 + s2 * s2))],
        )
        builder.add_step(
            concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
            operations=[_op_power_root(2, max(s1, s2) ** 2)],
        )
    elif frac >= 0.74:
        # Degree 6 quadratic form or heavy non-monic biquadratic.
        if rng.random() < 0.65:
            r1 = rng.choice([-7, -5, -3, -2, 2, 3, 5, 7])
            r2 = rng.choice([v for v in (-6, -5, -3, -2, 2, 3, 5, 6) if v != r1 and v != -r1])
            core = sp.expand((x ** 3 + sp.Integer(r1)) * (x ** 3 + sp.Integer(r2)))
            lead, factors = sp.factor_list(core)
            sub = "quad_form_sixth"
            knobs = {"r1": r1, "r2": r2, "deg": 6}
            p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
                builder, core, lead, factors, x=x, y=None,
                modifiers=modifiers, frac=frac, rng=rng,
            )
            builder.add_step(
                concepts=[("concept:quadratic_form_substitution", "quadratic_form", 5.8, 5)],
                operations=[_op_power_root(3, max(abs(r1), abs(r2)))],
            )
            builder.add_step(
                concepts=[("concept:monic_trinomial", "quadratics", 3.4, 4)],
                operations=[_op_factor_pair_search(r1 * r2, r1 + r2)],
            )
        else:
            a = rng.choice([2, 3, 4])
            r1 = rng.choice([v for v in (-9, -7, -5, -3, 2, 3, 5, 7) if math.gcd(a, abs(v)) == 1])
            r2 = rng.choice([v for v in (3, 5, 7, 11) if v != abs(r1)])
            core = sp.expand((sp.Integer(a) * (x ** 2) + sp.Integer(r1)) * (x ** 2 + sp.Integer(r2)))
            lead, factors = sp.factor_list(core)
            sub = "quad_form_biquadratic_nonmonic"
            knobs = {"a": a, "r1": r1, "r2": r2}
            p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
                builder, core, lead, factors, x=x, y=None,
                modifiers=modifiers, frac=frac, rng=rng,
            )
            builder.add_step(
                concepts=[("concept:quadratic_form_substitution", "quadratic_form", 5.2, 5)],
                operations=[],
            )
            builder.add_step(
                concepts=[("concept:nonmonic_trinomial", "quadratics", 5.0, 4)],
                operations=[
                    _op_ac_product(a, r1 * r2),
                    _op_factor_pair_search(a * r1 * r2, a * r2 + r1),
                ],
            )
    elif frac >= 0.42:
        a = rng.choice([2, 3])
        r1 = rng.choice([v for v in (-7, -5, -3, -2, 2, 3, 5, 7) if math.gcd(a, abs(v)) == 1])
        r2 = rng.choice([v for v in (2, 3, 5, 7) if v != abs(r1)])
        core = sp.expand((sp.Integer(a) * (x ** 2) + sp.Integer(r1)) * (x ** 2 + sp.Integer(r2)))
        lead, factors = sp.factor_list(core)
        sub = "quad_form_biquadratic_nonmonic"
        knobs = {"a": a, "r1": r1, "r2": r2}
        p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
            builder, core, lead, factors, x=x, y=None,
            modifiers=modifiers, frac=frac, rng=rng,
        )
        builder.add_step(
            concepts=[("concept:quadratic_form_substitution", "quadratic_form", 5.2, 5)],
            operations=[],
        )
        builder.add_step(
            concepts=[("concept:nonmonic_trinomial", "quadratics", 4.8, 4)],
            operations=[
                _op_ac_product(a, r1 * r2),
                _op_factor_pair_search(a * r1 * r2, a * r2 + r1),
            ],
        )
    else:
        r1 = rng.choice([-5, -3, -2, 2, 3, 5])
        r2 = rng.choice([v for v in (2, 3, 5, 6, 7) if v != abs(r1)])
        core = sp.expand((x ** 2 + sp.Integer(r1)) * (x ** 2 + sp.Integer(r2)))
        lead, factors = sp.factor_list(core)
        sub = "quad_form_biquadratic"
        knobs = {"a": 1, "r1": r1, "r2": r2}
        p_tex, p_txt, ans_tex, mknobs = _prepare_poly_trace_and_modifiers(
            builder, core, lead, factors, x=x, y=None,
            modifiers=modifiers, frac=frac, rng=rng,
        )
        builder.add_step(
            concepts=[("concept:quadratic_form_substitution", "quadratic_form", 5.2, 5)],
            operations=[],
        )
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.2, 4)],
            operations=[_op_factor_pair_search(r1 * r2, r1 + r2)],
        )

    return QuestionInstance(
        archetype_id="poly_factor_quadratic_form_sub",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={**knobs, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Tier D — Higher-Degree, Complex & Fractional-Exponent Factoring (4 Archetypes)
# ---------------------------------------------------------------------------


def _gen_poly_factor_over_complex_conjugates(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)

    if frac < 0.36:
        mode = "sum_of_squares_C"
        a = 1 if frac < 0.2 else rng.choice([2, 3, 4])
        b = rng.choice([v for v in (range(1, 7) if frac < 0.2 else range(2, 11)) if math.gcd(a, v) == 1])
        core = sp.expand((sp.Integer(a) * x) ** 2 + sp.Integer(b ** 2))
        a_s = "" if a == 1 else str(a)
        b_i = "i" if b == 1 else f"{b}i"
        ans_tex = f"({a_s}{vx} - {b_i})({a_s}{vx} + {b_i})"
        knobs: dict[str, Any] = {"mode": mode, "a": a, "b": b}
    elif frac < 0.70:
        mode = "quartic_over_C"
        a = 1 if frac < 0.52 else rng.choice([1, 2])
        k = rng.choice([v for v in range(1, 6) if math.gcd(a, v) == 1])
        core = sp.expand((sp.Integer(a) * x) ** 4 - sp.Integer(k ** 4))
        a_s = "" if a == 1 else str(a)
        ki = "i" if k == 1 else f"{k}i"
        ans_tex = f"({a_s}{vx} - {k})({a_s}{vx} + {k})({a_s}{vx} - {ki})({a_s}{vx} + {ki})"
        knobs = {"mode": mode, "a": a, "k": k}
    else:
        mode = "cubic_with_complex_pair"
        a = rng.choice([1, 2])
        r = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a, abs(v)) == 1])
        b = rng.choice([1, 2, 3, 4, 5, 6])
        core = sp.expand((sp.Integer(a) * x - sp.Integer(r)) * (x ** 2 + sp.Integer(b ** 2)))
        lin_tex = _fmt_tex(sp.Integer(a) * x - sp.Integer(r))
        bi = "i" if b == 1 else f"{b}i"
        ans_tex = f"({lin_tex})({vx} - {bi})({vx} + {bi})"
        knobs = {"mode": mode, "a": a, "r": r, "b": b}

    has_gcf = "mod_pull_monomial_gcf" in modifiers
    has_neg = "mod_negative_leading_coeff" in modifiers
    if has_gcf or has_neg:
        g = rng.choice([2, 3, 4, 5]) if has_gcf else 1
        signed_g = -g if has_neg else g
        core = sp.expand(signed_g * core)
        lead_prefix = "-" if signed_g == -1 else (str(signed_g) if signed_g != 1 else "")
        ans_tex = f"{lead_prefix}{ans_tex}"
        prep_concepts: list[tuple[str, str, float, int]] = []
        prep_ops: list[tuple[str, str, float, int]] = []
        prep_traps: list[tuple[str, str, float, int]] = []
        if has_gcf:
            prep_concepts.append(("concept:factor_out_gcf", "polynomials", 2.8, 4))
            prep_ops.append(_op_int_gcd(_poly_int_coeffs(core), g))
            prep_ops.append(_op_poly_div_gcf(len(sp.Add.make_args(core)), 0, False))
        else:
            prep_concepts.append(("concept:factor_out_neg_one", "polynomials", 1.6, 4))
            prep_ops.append(("op:negate_polynomial_terms", "polynomials", 0.9, 3))
        if has_neg:
            prep_traps.append(("trap:negative_leading_sign_flip", "polynomials", 2.6, 4))
        builder.add_step(concepts=prep_concepts, operations=prep_ops, traps=prep_traps)

    if mode == "sum_of_squares_C":
        a, b = int(knobs["a"]), int(knobs["b"])
        builder.add_step(
            concepts=[("concept:complex_conjugate_factoring", "complex_numbers", 5.4, 5)],
            operations=[_op_power_root(2, max(a * a, b * b))],
        )
    elif mode == "quartic_over_C":
        a, k = int(knobs["a"]), int(knobs["k"])
        builder.add_step(
            concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
            operations=[_op_power_root(4, max(a ** 4, k ** 4))],
        )
        builder.add_step(
            concepts=[("concept:complex_conjugate_factoring", "complex_numbers", 5.4, 5)],
            operations=[_op_power_root(2, max(a * a, k * k))],
        )
    else:
        a, r, b = int(knobs["a"]), int(knobs["r"]), int(knobs["b"])
        builder.add_step(
            concepts=[("concept:grouping_2x2", "grouping", 4.4, 4)],
            operations=[
                _op_int_gcd([a, -r, a * b * b, -r * b * b]),
                _op_poly_div_gcf(4, 3, False),
            ],
        )
        builder.add_step(
            concepts=[("concept:complex_conjugate_factoring", "complex_numbers", 5.4, 5)],
            operations=[_op_power_root(2, b * b)],
        )

    return QuestionInstance(
        archetype_id="poly_factor_over_complex_conjugates",
        prompt_latex=rf"\text{{Factor completely over the complex numbers: }} {_fmt_tex(core)}",
        prompt_text=f"Factor completely over the complex numbers: {_fmt_plain(core)}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=mode,
        context_id=mode,
    )


def _gen_poly_factor_given_factor_theorem(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)

    r_lim = 3 if frac < 0.35 else 5
    q_lim = 4 if frac < 0.35 else 6
    r0 = rng.choice([v for v in range(-r_lim, r_lim + 1) if v != 0])
    a = 1 if frac < 0.5 else rng.choice([2, 3])
    q1 = rng.choice([v for v in range(-q_lim, q_lim + 1) if v != 0 and math.gcd(a, abs(v)) == 1])
    q2 = rng.choice([v for v in range(-q_lim, q_lim + 1) if v != 0 and v != r0])

    given_fac = x - sp.Integer(r0)
    f2 = sp.Integer(a) * x + sp.Integer(q1)
    f3 = x + sp.Integer(q2)
    core = sp.expand(given_fac * f2 * f3)
    lead, flist = sp.factor_list(core)
    ans_tex, _ = _fmt_factored_product(lead, flist)

    sum_abs = sum(abs(c) for c in _poly_int_coeffs(core))
    builder.add_step(
        concepts=[("concept:factor_theorem_deflation", "factor_theorem", 5.4, 5)],
        operations=[_op_synthetic_trials(3, 1, sum_abs)],
    )
    if a == 1:
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
            operations=[_op_factor_pair_search(q1 * q2, q1 + q2)],
        )
    else:
        builder.add_step(
            concepts=[("concept:nonmonic_trinomial", "quadratics", 5.4, 4)],
            operations=[
                _op_ac_product(a, q1 * q2),
                _op_factor_pair_search(a * q1 * q2, a * q2 + q1),
            ],
        )

    return QuestionInstance(
        archetype_id="poly_factor_given_factor_theorem",
        prompt_latex=(
            rf"\text{{Given that }} ({_fmt_tex(given_fac)}) \text{{ is a factor of }} "
            rf"{_fmt_tex(core)}\text{{, factor the polynomial completely.}}"
        ),
        prompt_text=f"Given that ({_fmt_plain(given_fac)}) is a factor of {_fmt_plain(core)}, factor the polynomial completely.",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"r0": r0, "a": a, "q1": q1, "q2": q2},
        sub_form="given_factor_nonmonic" if a > 1 else "given_factor_monic",
        context_id="given_factor_nonmonic" if a > 1 else "given_factor_monic",
    )


def _gen_poly_factor_rational_zero_synthetic(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, branching = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    deg4 = frac >= 0.78

    a, r1, q2, r3 = 1, 1, 1, -2
    core = x ** 3
    for _ in range(100):
        a = 1 if frac < 0.4 else rng.choice([2, 3] if frac < 0.78 else [2, 3, 4])
        r_lim = 3 if frac < 0.4 else 4
        q_lim = 3 if frac < 0.4 else 5
        r1 = rng.choice([v for v in range(-r_lim, r_lim + 1) if v != 0])
        q2 = rng.choice([v for v in range(-q_lim, q_lim + 1) if v != 0 and math.gcd(a, abs(v)) == 1])
        r3 = rng.choice([v for v in range(-5, 6) if v != 0 and v != r1])
        expr = (x - sp.Integer(r1)) * (sp.Integer(a) * x + sp.Integer(q2)) * (x - sp.Integer(r3))
        if deg4:
            r4 = rng.choice([-3, -2, -1, 1, 2, 3])
            expr = expr * (x - sp.Integer(r4))
        cand_core = sp.expand(expr)
        coeffs = sp.Poly(cand_core, x).all_coeffs()
        # Disjointness rule: reject 2+2 groupable cubics (c3*c0 == c2*c1).
        if len(coeffs) == 4 and coeffs[0] * coeffs[3] == coeffs[1] * coeffs[2]:
            continue
        core = cand_core
        break

    lead, flist = sp.factor_list(core)
    ans_tex, _ = _fmt_factored_product(lead, flist)
    coeffs_int = [int(c) for c in sp.Poly(core, x).all_coeffs()]
    const_term = max(1, abs(coeffs_int[-1]))
    sum_abs = sum(abs(c) for c in coeffs_int)
    cand_cnt = len(sp.divisors(const_term)) * len(sp.divisors(max(1, a)))

    builder.add_step(
        concepts=[("concept:rational_zero_candidates", "rational_zero_theorem", 6.4, 5)],
        operations=[_op_synthetic_trials(4 if deg4 else 3, cand_cnt, sum_abs)],
    )
    if deg4:
        builder.add_step(
            concepts=[("concept:factor_theorem_deflation", "factor_theorem", 3.6, 5)],
            operations=[_op_synthetic_trials(3, max(2, cand_cnt // 2), max(1, sum_abs // 2))],
        )
    if a == 1:
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
            operations=[_op_factor_pair_search(-q2 * r3, q2 - r3)],
        )
    else:
        builder.add_step(
            concepts=[("concept:nonmonic_trinomial", "quadratics", 5.4, 4)],
            operations=[
                _op_ac_product(a, -q2 * r3),
                _op_factor_pair_search(-a * q2 * r3, q2 - a * r3),
            ],
        )

    if branching >= 4:
        prompt_tex = rf"\text{{Factor completely: }} {_fmt_tex(core)}"
        prompt_txt = f"Factor completely: {_fmt_plain(core)}"
    else:
        prompt_tex = rf"\text{{Use the Rational Zero Theorem to factor completely: }} {_fmt_tex(core)}"
        prompt_txt = f"Use the Rational Zero Theorem to factor completely: {_fmt_plain(core)}"

    return QuestionInstance(
        archetype_id="poly_factor_rational_zero_synthetic",
        prompt_latex=prompt_tex,
        prompt_text=prompt_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"deg": 4 if deg4 else 3, "a": a, "r1": r1, "q2": q2, "r3": r3},
        sub_form="rzt_quartic" if deg4 else "rzt_cubic",
        context_id="rzt_quartic" if deg4 else "rzt_cubic",
    )


def _gen_expr_factor_fractional_negative_exponents(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    """OpenStax College Algebra §1.5 Example 1.5.8: factor out lowest negative/fractional power."""
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)

    if frac < 0.34:
        a_b = 1
        k = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        c1 = rng.choice([1, 2, 3])
        c2 = rng.choice([-3, -2, -1, 1, 2, 3])
        low_exp: sp.Expr = sp.Integer(rng.choice([-2, -3]))
        hi_exp = low_exp + 1
        sub = "negative_int_exp"
    elif frac < 0.68:
        a_b = 1
        k = rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
        c1 = rng.choice([1, 2, 3, 4, 5])
        c2 = rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
        den = rng.choice([2, 3, 4])
        low_exp = sp.Rational(-1, den)
        hi_exp = low_exp + 1
        sub = "fractional_unit_exp"
    else:
        a_b = rng.choice([2, 3, 4])
        k = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a_b, abs(v)) == 1])
        c1 = rng.choice([2, 3, 4, 5, 6])
        c2 = rng.choice([-6, -5, -4, -3, -2, 2, 3, 4, 5, 6])
        low_exp = rng.choice([sp.Rational(-2, 3), sp.Rational(-3, 4), sp.Rational(-3, 2), sp.Rational(-4, 3)])
        hi_exp = low_exp + 1
        sub = "fractional_nonmonic_exp"

    base = sp.Integer(a_b) * x + sp.Integer(k)
    residual = sp.expand(sp.Integer(c1) * x + sp.Integer(c2) * base)
    if residual == 0:
        c2 = -c2
        residual = sp.expand(sp.Integer(c1) * x + sp.Integer(c2) * base)

    c1_tex = f"{c1}{vx}" if c1 > 1 else vx
    sign_s = " + " if c2 > 0 else " - "
    c2_abs = "" if abs(c2) == 1 else str(abs(c2))
    low_tex = _fmt_tex(low_exp)
    hi_tex = _fmt_tex(hi_exp)
    base_tex = _fmt_tex(base)
    base_txt = _fmt_plain(base)

    p_tex = rf"{c1_tex}({base_tex})^{{{low_tex}}}{sign_s}{c2_abs}({base_tex})^{{{hi_tex}}}"
    p_txt = f"{c1_tex}({base_txt})^({low_exp}){sign_s}{c2_abs}({base_txt})^({hi_exp})"

    res_lead, res_flist = sp.factor_list(residual)
    lead_tex, _ = _fmt_monomial_factor(res_lead)
    if res_flist:
        fac_tex, _ = _fmt_factored_product(sp.Integer(1), res_flist)
        ans_tex = rf"{lead_tex}({base_tex})^{{{low_tex}}}{fac_tex}"
    else:
        ans_tex = rf"{lead_tex}({base_tex})^{{{low_tex}}}"

    builder.add_step(
        concepts=[("concept:factor_lowest_rational_power", "fractional_exponents", 6.5, 6)],
        operations=[_op_frac_exp_simplify(low_exp, a_b, c1, c2, k)],
    )
    step2_ops: list[tuple[str, str, float, int]] = [
        (
            "op:linear_expand_combine",
            "polynomials",
            0.75 + 0.25 * math.log2(1 + abs(c1) + abs(c2 * a_b) + abs(c2 * k)),
            3,
        )
    ]
    if abs(int(res_lead)) > 1:
        step2_ops.append(_op_int_gcd([int(c1 + c2 * a_b), int(c2 * k)], abs(int(res_lead))))
    builder.add_step(
        concepts=[("concept:combine_residual_bracket", "polynomials", 2.2, 4)],
        operations=step2_ops,
    )

    return QuestionInstance(
        archetype_id="expr_factor_fractional_negative_exponents",
        prompt_latex=rf"\text{{Factor out the lowest power and simplify: }} {p_tex}",
        prompt_text=f"Factor out the lowest power and simplify: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a_b": a_b, "k": k, "c1": c1, "c2": c2, "low_exp": str(low_exp), "hi_exp": str(hi_exp)},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Tier E — Solving Equations & Word Problems via Factoring (4 Archetypes)
# ---------------------------------------------------------------------------


def _gen_eq_zero_product_already_factored(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)

    if frac < 0.35:
        mode = rng.choice(["repeated_square", "two_linear"])
    elif frac < 0.70:
        mode = rng.choice(["monomial_and_linear", "two_linear"])
    else:
        mode = rng.choice(["three_factors", "two_linear"])

    traps: list[tuple[str, str, float, int]] = []
    ops: list[tuple[str, str, float, int]] = []
    if mode == "repeated_square":
        a = 1 if frac < 0.5 else rng.choice([2, 3])
        b = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a, abs(v)) == 1])
        fac = sp.Integer(a) * x + sp.Integer(b)
        p_tex, p_txt = _fmt_factored_product(sp.Integer(1), [(fac, 2)])
        roots = [sp.Rational(-b, a)]
        ops.append(_op_linear_root(a, b, 1))
    elif mode == "monomial_and_linear":
        lead = sp.Integer(rng.choice([2, 3, 4, 5])) * x
        a = 1 if frac < 0.5 else rng.choice([2, 3, 4, 5])
        b = rng.choice([v for v in range(-9, 10) if v != 0 and math.gcd(a, abs(v)) == 1])
        fac = sp.Integer(a) * x + sp.Integer(b)
        p_tex, p_txt = _fmt_factored_product(lead, [(fac, 1)])
        roots = [sp.Integer(0), sp.Rational(-b, a)]
        traps.append(("trap:zero_root_monomial_factor", "zero_product", 2.4, 4))
        ops.extend([_op_linear_root(1, 0, 1), _op_linear_root(a, b, 2)])
    elif mode == "three_factors":
        a2 = rng.choice([2, 3])
        r1 = rng.choice([-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6])
        q2 = rng.choice(
            [v for v in range(-7, 8) if v != 0 and math.gcd(a2, abs(v)) == 1 and sp.Rational(-v, a2) != r1]
        )
        p_tex, p_txt = _fmt_factored_product(x, [(x - sp.Integer(r1), 1), (sp.Integer(a2) * x + sp.Integer(q2), 1)])
        roots = [sp.Integer(0), sp.Integer(r1), sp.Rational(-q2, a2)]
        traps.append(("trap:zero_root_monomial_factor", "zero_product", 2.4, 4))
        ops.extend([_op_linear_root(1, 0, 1), _op_linear_root(1, -r1, 2), _op_linear_root(a2, q2, 3)])
    else:
        if frac < 0.35:
            a1, a2, b_lim = 1, 1, 6
        elif frac < 0.70:
            a1 = rng.choice([2, 3])
            a2 = rng.choice([1, 2])
            b_lim = 8
        else:
            a1 = rng.choice([3, 4, 5])
            a2 = rng.choice([2, 3, 5, 6])
            b_lim = 9
        b1 = rng.choice([v for v in range(-b_lim, b_lim + 1) if v != 0 and math.gcd(a1, abs(v)) == 1])
        b2 = rng.choice([
            v for v in range(-b_lim, b_lim + 1)
            if v != 0 and math.gcd(a2, abs(v)) == 1 and sp.Rational(-v, a2) != sp.Rational(-b1, a1)
        ])
        p_tex, p_txt = _fmt_factored_product(
            sp.Integer(1),
            [(sp.Integer(a1) * x + sp.Integer(b1), 1), (sp.Integer(a2) * x + sp.Integer(b2), 1)],
        )
        roots = [sp.Rational(-b1, a1), sp.Rational(-b2, a2)]
        ops.extend([_op_linear_root(a1, b1, 1), _op_linear_root(a2, b2, 2)])

    builder.add_step(
        concepts=[("concept:zero_product_property", "zero_product", 2.8, 4)],
        traps=traps,
        operations=ops,
    )

    return QuestionInstance(
        archetype_id="eq_zero_product_already_factored",
        prompt_latex=rf"\text{{Solve: }} {p_tex} = 0",
        prompt_text=f"Solve: {p_txt} = 0",
        answer_latex=_fmt_roots(vx, roots),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": mode, "roots": [str(r) for r in roots]},
        sub_form=f"zpp_{mode}",
        context_id=f"zpp_{mode}",
    )


def _gen_eq_solve_quadratic_by_factoring(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    nonstd = "mod_nonstandard_equation_lhs_rhs" in modifiers
    with_gcf = "mod_pull_monomial_gcf" in modifiers
    neg_lead = "mod_negative_leading_coeff" in modifiers

    if frac < 0.36:
        sub = rng.choice(["eq_monic", "eq_diff_squares"])
    elif frac < 0.72:
        sub = rng.choice(["eq_monic", "eq_nonmonic", "eq_diff_squares", "eq_function_zeros"])
    else:
        sub = "eq_nonmonic"

    if sub == "eq_diff_squares":
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5, 7, 12])
        b_pool = [v for v in range(1, 6 if frac < 0.45 else 11) if math.gcd(a, v) == 1]
        b = rng.choice(b_pool)
        core = sp.expand((sp.Integer(a) * x) ** 2 - sp.Integer(b ** 2))
        roots = [sp.Rational(-b, a), sp.Rational(b, a)]
        root_params = [(a, -b), (a, b)]
    elif sub == "eq_nonmonic":
        if frac < 0.72:
            p1, p2 = rng.choice([(2, 1), (3, 1), (2, 3), (3, 2), (4, 1), (5, 1)])
            q_hi = 5
        else:
            p1, p2 = rng.choice([(2, 3), (3, 4), (2, 5), (3, 5), (4, 3)])
            q_hi = 8
        q1 = rng.choice([v for v in range(-q_hi, q_hi + 1) if v != 0 and math.gcd(p1, abs(v)) == 1])
        q2 = rng.choice([v for v in range(-q_hi, q_hi + 1) if v != 0 and math.gcd(p2, abs(v)) == 1])
        core = sp.expand((sp.Integer(p1) * x + sp.Integer(q1)) * (sp.Integer(p2) * x + sp.Integer(q2)))
        roots = [sp.Rational(-q1, p1), sp.Rational(-q2, p2)]
        root_params = [(p1, q1), (p2, q2)]
    else:
        r_lo, r_hi = (1, 5) if frac < 0.36 else (3, 9)
        r_pool = [s * v for v in range(r_lo, r_hi + 1) for s in (-1, 1)]
        r1 = rng.choice(r_pool)
        r2 = rng.choice([v for v in r_pool if v != r1])
        core = sp.expand((x - sp.Integer(r1)) * (x - sp.Integer(r2)))
        roots = [sp.Integer(r1), sp.Integer(r2)]
        root_params = [(1, -r1), (1, -r2)]

    g = 1
    if with_gcf:
        g = rng.choice([2, 3, 4, 5])
        core = sp.expand(g * core)
    if neg_lead:
        core = sp.expand(-core)

    if nonstd:
        builder.add_step(
            concepts=[("concept:equation_standard_form", "zero_product", 2.4, 4)],
            operations=[("op:rearrange_standard_form", "polynomials", 1.1, 3)],
        )
    if with_gcf or neg_lead:
        prep_c: list[tuple[str, str, float, int]] = []
        prep_o: list[tuple[str, str, float, int]] = []
        prep_t: list[tuple[str, str, float, int]] = []
        if with_gcf:
            prep_c.append(("concept:factor_out_gcf", "polynomials", 2.8, 4))
            prep_o.append(_op_int_gcd(_poly_int_coeffs(core), g))
            prep_o.append(_op_poly_div_gcf(3, 0, False))
        else:
            prep_c.append(("concept:factor_out_neg_one", "polynomials", 1.6, 4))
            prep_o.append(("op:negate_polynomial_terms", "polynomials", 1.0, 3))
        if neg_lead:
            prep_t.append(("trap:negative_leading_sign_flip", "polynomials", 2.6, 4))
        builder.add_step(concepts=prep_c, operations=prep_o, traps=prep_t)

    if sub == "eq_function_zeros" and not nonstd:
        builder.add_recognition("recog:function_zeros_framing", 1.2, skill="zero_product", intro_stage=4)

    if sub == "eq_diff_squares":
        builder.add_step(
            concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
            operations=[_op_power_root(2, max(a * a, b * b))],
        )
    elif sub == "eq_nonmonic":
        ac = (p1 * p2) * (q1 * q2)
        b_s = p1 * q2 + p2 * q1
        builder.add_step(
            concepts=[("concept:nonmonic_trinomial", "quadratics", 5.4, 4)],
            operations=[_op_ac_product(p1 * p2, q1 * q2), _op_factor_pair_search(ac, b_s)],
        )
    else:
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
            operations=[_op_factor_pair_search(r1 * r2, -(r1 + r2))],
        )

    builder.add_step(
        concepts=[("concept:zero_product_property", "zero_product", 2.8, 4)],
        operations=[
            _op_linear_root(root_params[0][0], root_params[0][1], 1),
            _op_linear_root(root_params[1][0], root_params[1][1], 2),
        ],
    )

    if sub == "eq_function_zeros" and not nonstd:
        p_tex = rf"\text{{Find the zeros of }} f({vx}) = {_fmt_tex(core)}."
        p_txt = f"Find the zeros of f({vx}) = {_fmt_plain(core)}."
    elif nonstd:
        poly = sp.Poly(core, x)
        a_c, b_c, c_c = poly.all_coeffs()
        if rng.choice([True, False]) and sub != "eq_diff_squares":
            lhs = a_c * (x ** 2)
            rhs = sp.expand(-b_c * x - c_c)
        else:
            shift = rng.choice([-6, -4, -3, 3, 4, 6])
            lhs = sp.expand(core + shift * x)
            rhs = sp.Integer(shift) * x
        p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(lhs)} = {_fmt_tex(rhs)}"
        p_txt = f"Solve by factoring: {_fmt_plain(lhs)} = {_fmt_plain(rhs)}"
    else:
        p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(core)} = 0"
        p_txt = f"Solve by factoring: {_fmt_plain(core)} = 0"

    return QuestionInstance(
        archetype_id="eq_solve_quadratic_by_factoring",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=_fmt_roots(vx, roots),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, "roots": [str(r) for r in roots]},
        sub_form=sub,
        context_id=sub,
    )


def _gen_eq_solve_higher_degree_by_factoring(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    nonstd = "mod_nonstandard_equation_lhs_rhs" in modifiers
    with_gcf = "mod_pull_monomial_gcf" in modifiers

    if frac < 0.36:
        sub = "cubic_gcf_quad"
    elif frac < 0.72:
        sub = rng.choice(["cubic_grouping_roots", "quartic_biquadratic"])
    else:
        sub = "cubic_rzt_roots"

    root_params: list[tuple[int, int]] = []
    if sub == "cubic_gcf_quad":
        a = 1 if frac < 0.2 else rng.choice([2, 3])
        q1 = rng.choice([v for v in range(-5, 6) if v != 0 and math.gcd(a, abs(v)) == 1])
        q2 = rng.choice([v for v in range(-5, 6) if v != 0])
        core = sp.expand(x * (sp.Integer(a) * x + sp.Integer(q1)) * (x + sp.Integer(q2)))
        roots = [sp.Integer(0), sp.Rational(-q1, a), sp.Integer(-q2)]
        root_params = [(1, 0), (a, q1), (1, q2)]
    elif sub == "cubic_grouping_roots":
        a = rng.choice([1, 2, 3])
        b = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a, abs(v)) == 1])
        k = rng.choice([1, 2, 3, 4])
        core = sp.expand((sp.Integer(a) * x + sp.Integer(b)) * (x ** 2 - sp.Integer(k ** 2)))
        roots = [sp.Rational(-b, a), sp.Integer(-k), sp.Integer(k)]
        root_params = [(a, b), (1, k), (1, -k)]
    elif sub == "quartic_biquadratic":
        s1, s2 = rng.sample([1, 2, 3, 4], 2)
        core = sp.expand((x ** 2 - sp.Integer(s1 ** 2)) * (x ** 2 - sp.Integer(s2 ** 2)))
        roots = [sp.Integer(-s1), sp.Integer(s1), sp.Integer(-s2), sp.Integer(s2)]
        root_params = [(1, s1), (1, -s1), (1, s2), (1, -s2)]
    else:
        a, r1, q2, r3 = 2, 1, 1, -2
        core = x ** 3
        for _ in range(80):
            a = rng.choice([2, 3])
            r1 = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
            q2 = rng.choice([v for v in range(-5, 6) if v != 0 and math.gcd(a, abs(v)) == 1])
            r3 = rng.choice([v for v in (-5, -4, -3, -2, -1, 1, 2, 3, 4, 5) if v != r1])
            cand = sp.expand((x - sp.Integer(r1)) * (sp.Integer(a) * x + sp.Integer(q2)) * (x - sp.Integer(r3)))
            coeffs = sp.Poly(cand, x).all_coeffs()
            if len(coeffs) == 4 and coeffs[0] * coeffs[3] == coeffs[1] * coeffs[2]:
                continue
            core = cand
            break
        roots = [sp.Integer(r1), sp.Rational(-q2, a), sp.Integer(r3)]
        root_params = [(1, -r1), (a, q2), (1, -r3)]

    g = 1
    if with_gcf:
        g = rng.choice([2, 3, 4, 5])
        core = sp.expand(g * core)

    if nonstd:
        builder.add_step(
            concepts=[("concept:equation_standard_form", "zero_product", 2.4, 4)],
            operations=[("op:rearrange_standard_form", "polynomials", 1.2, 3)],
        )
    if with_gcf:
        builder.add_step(
            concepts=[("concept:factor_out_gcf", "polynomials", 2.8, 4)],
            operations=[_op_int_gcd(_poly_int_coeffs(core), g), _op_poly_div_gcf(len(sp.Add.make_args(core)), 0, False)],
        )

    zpp_traps: list[tuple[str, str, float, int]] = []
    if sub == "cubic_gcf_quad":
        builder.add_step(
            concepts=[("concept:factor_out_gcf", "polynomials", 2.8, 4)],
            operations=[_op_poly_div_gcf(3, 1, False)],
        )
        if a == 1:
            builder.add_step(
                concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
                operations=[_op_factor_pair_search(q1 * q2, q1 + q2)],
            )
        else:
            builder.add_step(
                concepts=[("concept:nonmonic_trinomial", "quadratics", 5.4, 4)],
                operations=[_op_ac_product(a, q1 * q2), _op_factor_pair_search(a * q1 * q2, a * q2 + q1)],
            )
        zpp_traps.append(("trap:zero_root_monomial_factor", "zero_product", 2.4, 4))
    elif sub == "cubic_grouping_roots":
        builder.add_step(
            concepts=[("concept:grouping_2x2", "grouping", 4.4, 4)],
            traps=[("trap:opposite_sign_binomial", "grouping", 3.2, 4)],
            operations=[_op_poly_div_gcf(4, 3, False)],
        )
        builder.add_step(
            concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
            operations=[_op_power_root(2, k * k)],
        )
    elif sub == "quartic_biquadratic":
        builder.add_step(
            concepts=[("concept:quadratic_form_substitution", "quadratic_form", 5.2, 5)],
            operations=[_op_factor_pair_search(s1 * s1 * s2 * s2, -(s1 * s1 + s2 * s2))],
        )
        builder.add_step(
            concepts=[("concept:diff_of_squares", "special_products", 3.5, 4)],
            operations=[_op_power_root(2, max(s1, s2) ** 2)],
        )
    else:
        coeffs_int = [int(c) for c in sp.Poly(core, x).all_coeffs()]
        cand_cnt = len(sp.divisors(max(1, abs(coeffs_int[-1])))) * len(sp.divisors(max(1, a)))
        builder.add_step(
            concepts=[("concept:rational_zero_candidates", "rational_zero_theorem", 6.4, 5)],
            operations=[_op_synthetic_trials(3, cand_cnt, sum(abs(c) for c in coeffs_int))],
        )
        builder.add_step(
            concepts=[("concept:nonmonic_trinomial", "quadratics", 5.4, 4)],
            operations=[_op_ac_product(a, -q2 * r3), _op_factor_pair_search(-a * q2 * r3, q2 - a * r3)],
        )

    builder.add_step(
        concepts=[("concept:zero_product_property", "zero_product", 2.8, 4)],
        traps=zpp_traps,
        operations=[_op_linear_root(ra, rb, i + 1) for i, (ra, rb) in enumerate(root_params)],
    )

    if nonstd:
        terms = list(sp.Add.make_args(core))
        mid = max(1, len(terms) // 2)
        lhs = sp.Add(*terms[:mid])
        rhs = sp.expand(-sp.Add(*terms[mid:]))
        p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(lhs)} = {_fmt_tex(rhs)}"
        p_txt = f"Solve by factoring: {_fmt_plain(lhs)} = {_fmt_plain(rhs)}"
    else:
        p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(core)} = 0"
        p_txt = f"Solve by factoring: {_fmt_plain(core)} = 0"

    return QuestionInstance(
        archetype_id="eq_solve_higher_degree_by_factoring",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=_fmt_roots(vx, roots),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, "roots": [str(r) for r in roots]},
        sub_form=sub,
        context_id=sub,
    )


def _gen_eq_factoring_word_problem(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = _clamp_frac(arith_intensity)
    builder, _ = _start_builder(settings)

    if frac < 0.35:
        mode = rng.choice(["consecutive_int", "rectangle_area"])
    elif frac < 0.72:
        mode = rng.choice(["consecutive_int", "rectangle_area", "right_triangle"])
    else:
        mode = rng.choice(["right_triangle", "projectile_height"])

    if mode == "consecutive_int":
        parity = rng.choice(["positive consecutive", "positive consecutive even", "positive consecutive odd"])
        step = 1 if parity == "positive consecutive" else 2
        if parity == "positive consecutive even":
            n = 2 * rng.randint(2 if frac < 0.5 else 6, 6 if frac < 0.5 else 14)
        elif parity == "positive consecutive odd":
            n = 2 * rng.randint(2 if frac < 0.5 else 5, 6 if frac < 0.5 else 13) + 1
        else:
            n = rng.randint(3 if frac < 0.5 else 10, 10 if frac < 0.5 else 24)
        prod = n * (n + step)
        s = f"The product of two {parity} integers is {prod}. Find the two integers."
        ans = f"{n}, {n + step}"
        p_tex = rf"\text{{{s}}}"
        ctx_id = f"consec_{step}"
        builder.add_step(
            concepts=[("concept:word_problem_quadratic_model", "word_problem", 4.5, 4)],
            operations=[("op:setup_expand_equation", "polynomials", 1.0 + 0.2 * math.log2(1 + prod), 4)],
        )
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
            operations=[_op_factor_pair_search(-prod, step)],
        )
        builder.add_step(
            concepts=[("concept:zero_product_property", "zero_product", 2.8, 4)],
            traps=[("trap:extraneous_negative_root", "word_problem", 2.2, 4)],
            operations=[_op_linear_root(1, -n, 1), _op_linear_root(1, n + step, 2)],
        )
        knobs: dict[str, Any] = {"mode": mode, "ans": ans}
    elif mode == "rectangle_area":
        ctx_id, noun, unit = rng.choice(_RECT_CTX)
        w = rng.randint(3 if frac < 0.5 else 7, 8 if frac < 0.5 else 16)
        diff = rng.randint(2, 7)
        area = w * (w + diff)
        s = f"A {noun} has an area of {area} square {unit}. Its length is {diff} {unit} longer than its width. Find the width (in {unit})."
        ans = str(w)
        p_tex = rf"\text{{{s}}}"
        builder.add_step(
            concepts=[("concept:word_problem_quadratic_model", "word_problem", 4.5, 4)],
            operations=[("op:setup_expand_equation", "polynomials", 1.0 + 0.2 * math.log2(1 + area), 4)],
        )
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
            operations=[_op_factor_pair_search(-area, diff)],
        )
        builder.add_step(
            concepts=[("concept:zero_product_property", "zero_product", 2.8, 4)],
            traps=[("trap:extraneous_negative_root", "word_problem", 2.2, 4)],
            operations=[_op_linear_root(1, -w, 1), _op_linear_root(1, w + diff, 2)],
        )
        knobs = {"mode": mode, "ans": ans}
    elif mode == "right_triangle":
        a, b, c = rng.choice(_PYTH_TRIPLES[:4] if frac < 0.5 else _PYTH_TRIPLES[3:])
        diff = b - a
        s = f"A right-triangular sail has a hypotenuse of {c} feet. One leg is {diff} feet longer than the other leg. Find the length of the shorter leg (in feet)."
        ans = str(a)
        p_tex = rf"\text{{{s}}}"
        ctx_id = f"pyth_{a}_{b}_{c}"
        const_mag = a * b
        builder.add_step(
            concepts=[
                ("concept:word_problem_quadratic_model", "word_problem", 4.5, 4),
                ("concept:pythagorean_relation", "word_problem", 1.8, 4),
            ],
            operations=[("op:setup_expand_equation", "polynomials", 1.0 + 0.2 * math.log2(1 + c * c), 4)],
        )
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
            operations=[_op_factor_pair_search(-const_mag, diff)],
        )
        builder.add_step(
            concepts=[("concept:zero_product_property", "zero_product", 2.8, 4)],
            traps=[("trap:extraneous_negative_root", "word_problem", 2.2, 4)],
            operations=[_op_linear_root(1, -a, 1), _op_linear_root(1, b, 2)],
        )
        knobs = {"mode": mode, "ans": ans}
    else:
        t_hit = rng.randint(2, 6 if frac < 0.85 else 8)
        t_neg = rng.choice([1, 2, 3])
        if t_hit <= t_neg:
            t_hit = t_neg + rng.randint(1, 3)
        v0 = 16 * (t_hit - t_neg)
        h0 = 16 * t_hit * t_neg
        s = (
            f"A ball is thrown upward from a roof {h0} feet high so its height after t seconds is "
            f"h(t) = -16t^2 + {v0}t + {h0}. After how many seconds does the ball hit the ground?"
        )
        p_tex = (
            rf"\text{{A ball is thrown upward from a roof {h0} feet high so its height after }} t "
            rf"\text{{ seconds is }} h(t) = -16t^{{2}} + {v0}t + {h0}"
            rf"\text{{. After how many seconds does the ball hit the ground?}}"
        )
        ans = str(t_hit)
        ctx_id = "wp_projectile"
        builder.add_step(
            concepts=[
                ("concept:word_problem_quadratic_model", "word_problem", 4.5, 4),
                ("concept:projectile_ground_zero", "word_problem", 1.4, 4),
            ],
            operations=[("op:setup_expand_equation", "polynomials", 1.0 + 0.2 * math.log2(1 + h0), 4)],
        )
        builder.add_step(
            concepts=[("concept:factor_out_gcf", "polynomials", 2.8, 4)],
            traps=[("trap:negative_leading_sign_flip", "polynomials", 2.6, 4)],
            operations=[_op_int_gcd([-16, v0, h0], 16), _op_poly_div_gcf(3, 0, False)],
        )
        builder.add_step(
            concepts=[("concept:monic_trinomial", "quadratics", 3.6, 4)],
            operations=[_op_factor_pair_search(-t_hit * t_neg, -(t_hit - t_neg))],
        )
        builder.add_step(
            concepts=[("concept:zero_product_property", "zero_product", 2.8, 4)],
            traps=[("trap:extraneous_negative_root", "word_problem", 2.2, 4)],
            operations=[_op_linear_root(1, -t_hit, 1), _op_linear_root(1, t_neg, 2)],
        )
        knobs = {"mode": mode, "t_hit": t_hit, "v0": v0, "h0": h0}

    return QuestionInstance(
        archetype_id="eq_factoring_word_problem",
        prompt_latex=p_tex,
        prompt_text=s,
        answer_latex=ans,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=f"wp_{mode}",
        context_id=ctx_id,
    )


# ---------------------------------------------------------------------------
# Registration: 7 Modifiers, 19 Pure Factoring Archetypes, 17 TopicSpecs
# ---------------------------------------------------------------------------

FACTORING_MODIFIERS: tuple[ModifierDef, ...] = (
    ModifierDef(
        "mod_pull_monomial_gcf",
        description="Multiply core by a numeric or monomial GCF so student factors GCF first.",
    ),
    ModifierDef(
        "mod_negative_leading_coeff",
        description="Negate leading coefficient so student factors out -1 first.",
    ),
    ModifierDef(
        "mod_reorder_terms",
        description="Present terms out of descending standard order.",
    ),
    ModifierDef(
        "mod_two_variable_homogeneous",
        description="Homogenize polynomial in two variables (e.g. x^2 + bxy + cy^2).",
        skills_added=frozenset({"two_variable_factoring"}),
    ),
    ModifierDef(
        "mod_iterated_factoring",
        description="One resulting factor factors again (e.g. A^4 - B^4 or 4 linear factors).",
    ),
    ModifierDef(
        "mod_prime_irreducible",
        description="Irreducible polynomial over the integers (Prime or GCF-only sum of squares).",
        skills_added=frozenset({"prime_irreducible"}),
        opt_out_flag="allow_prime_irreducible",
        default_enabled=True,
    ),
    ModifierDef(
        "mod_nonstandard_equation_lhs_rhs",
        description="Present polynomial equation with non-zero RHS requiring rearrangement first.",
    ),
)


FACTORING_ARCHETYPES: tuple[QuestionArchetype, ...] = (
    # --- Tier B: Monomial GCF & Grouping (5) ---
    QuestionArchetype(
        archetype_id="poly_gcf_monomial_list",
        domain="factoring",
        title="GCF of Monomials",
        solving_strategy="Combine integer GCF with lowest exponent of each shared variable.",
        disjointness_rule="Returns a single monomial GCF from a list of 2-3 monomials.",
        required_skills=frozenset({"polynomials"}),
        topics=frozenset({"polynomial_factoring_common_factor"}),
        source_refs=("prealgebra-2e:10-6:fs-id2108364", "elementary-algebra-2e:7-1:fs-id1168341863655"),
        generator_fn=_gen_poly_gcf_monomial_list,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_monomial_gcf",
        domain="factoring",
        title="Factor Out Monomial GCF Only",
        solving_strategy="Extract the greatest common monomial factor leaving an irreducible residual.",
        disjointness_rule="Residual polynomial is strictly irreducible over Z.",
        compatible_modifiers=frozenset({"mod_negative_leading_coeff", "mod_reorder_terms", "mod_two_variable_homogeneous"}),
        required_skills=frozenset({"polynomials"}),
        topics=frozenset({
            "polynomial_factoring_common_factor",
            "polynomial_factoring_general_strategy",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("prealgebra-2e:10-6:fs-id1508203", "elementary-algebra-2e:7-1:fs-id1168345669988"),
        generator_fn=_gen_poly_factor_monomial_gcf,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_common_binomial",
        domain="factoring",
        title="Factor Out Common Binomial Factor",
        solving_strategy="Factor out a shared binomial expression, including opposite-sign flips.",
        disjointness_rule="Binomial factor appears explicitly in two grouped terms.",
        compatible_modifiers=frozenset({"mod_negative_leading_coeff"}),
        required_skills=frozenset({"polynomials"}),
        topics=frozenset({
            "polynomial_factoring_common_factor",
            "polynomial_factoring_grouping",
            "a2_polynomial_functions_factoring_by_grouping",
        }),
        source_refs=("elementary-algebra-2e:7-1:fs-id1168345414768", "intermediate-algebra-2e:6-1:fs-id1167834308954"),
        generator_fn=_gen_poly_factor_common_binomial,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_grouping_2x2",
        domain="factoring",
        title="Factor Four-Term Polynomial by 2+2 Grouping",
        solving_strategy="Group four terms into two pairs, extract pair GCFs, then factor shared binomial.",
        disjointness_rule="Expanded 4-term polynomial with two distinct binomial factors.",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_iterated_factoring",
        }),
        required_skills=frozenset({"polynomials", "grouping"}),
        topics=frozenset({
            "polynomial_factoring_grouping",
            "polynomial_factoring_general_strategy",
            "a2_polynomial_functions_factoring_by_grouping",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-1:fs-id1168345423458", "intermediate-algebra-2e:6-1:fs-id1167835321886"),
        generator_fn=_gen_poly_factor_grouping_2x2,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_grouping_3x1_diff_squares",
        domain="factoring",
        title="Factor Four-Term Polynomial by 3+1 Grouping (PST - Square)",
        solving_strategy="Group three terms as a perfect-square trinomial and apply difference of squares.",
        disjointness_rule="3+1 structure (A ± B)^2 - C^2; not solvable by 2+2 grouping.",
        compatible_modifiers=frozenset({"mod_pull_monomial_gcf", "mod_reorder_terms"}),
        required_skills=frozenset({"polynomials", "grouping", "grouping_3x1", "two_variable_factoring"}),
        topics=frozenset({
            "a2_polynomial_functions_factoring_by_grouping",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("intermediate-algebra-2e:6-3:fs-id1167835377553", "intermediate-algebra-2e:6-4:fs-id1167833369923"),
        generator_fn=_gen_poly_factor_grouping_3x1_diff_squares,
    ),
    # --- Tier C: Quadratic & Special-Product Factoring (6) ---
    QuestionArchetype(
        archetype_id="poly_factor_trinomial_monic",
        domain="factoring",
        title="Factor Monic Trinomial x^2 + bx + c",
        solving_strategy="Find factor pair of c whose sum equals b.",
        disjointness_rule="Strictly a = 1, r1 != r2, and r1 + r2 != 0 (excludes PST and diff of squares).",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_prime_irreducible",
        }),
        required_skills=frozenset({"polynomials", "quadratics"}),
        topics=frozenset({
            "quadratic_factoring",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-2:fs-id1168344333319", "intermediate-algebra-2e:6-2:fs-id1167836732680"),
        generator_fn=_gen_poly_factor_trinomial_monic,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_trinomial_nonmonic",
        domain="factoring",
        title="Factor Non-Monic Trinomial ax^2 + bx + c (a >= 2)",
        solving_strategy="Apply ac-method / grouping or trial factors of a and c.",
        disjointness_rule="Strictly a >= 2, gcd(a,b,c) = 1, excludes perfect squares.",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_prime_irreducible",
        }),
        required_skills=frozenset({"polynomials", "quadratics"}),
        topics=frozenset({
            "quadratic_factoring",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-3:fs-id1168345473320", "intermediate-algebra-2e:6-2:fs-id1167829812485"),
        generator_fn=_gen_poly_factor_trinomial_nonmonic,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_diff_squares",
        domain="factoring",
        title="Factor Difference of Squares A^2 - B^2",
        solving_strategy="Recognize A^2 - B^2 = (A - B)(A + B), including fractional and iterated A^4 - B^4.",
        disjointness_rule="Binomial difference (or irreducible sum under mod_prime_irreducible) of squares.",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_iterated_factoring",
            "mod_prime_irreducible",
        }),
        required_skills=frozenset({"polynomials", "special_products"}),
        topics=frozenset({
            "polynomial_factoring_special_cases",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_special_case_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-4:fs-id1168341852477", "intermediate-algebra-2e:6-3:fs-id1167832042561"),
        generator_fn=_gen_poly_factor_diff_squares,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_perfect_square_trinomial",
        domain="factoring",
        title="Factor Perfect-Square Trinomial A^2 ± 2AB + B^2",
        solving_strategy="Identify square endpoints and 2AB middle term to factor as (A ± B)^2.",
        disjointness_rule="Repeated linear factor (A ± B)^2.",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_two_variable_homogeneous",
        }),
        required_skills=frozenset({"polynomials", "special_products"}),
        topics=frozenset({
            "polynomial_factoring_special_cases",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_special_case_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-4:fs-id1168345414926", "intermediate-algebra-2e:6-3:fs-id1167832056529"),
        generator_fn=_gen_poly_factor_perfect_square_trinomial,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_sum_diff_cubes",
        domain="factoring",
        title="Factor Sum or Difference of Cubes A^3 ± B^3",
        solving_strategy="Apply A^3 ± B^3 = (A ± B)(A^2 ∓ AB + B^2), including binomial bases and A^6 - B^6.",
        disjointness_rule="Cubic (or sixth-power) binomial sum/difference of cubes.",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_iterated_factoring",
        }),
        required_skills=frozenset({"polynomials", "sum_diff_cubes"}),
        topics=frozenset({
            "a2_polynomial_functions_factoring_sum_difference_of_cubes",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("intermediate-algebra-2e:6-3:fs-id1167830963362", "intermediate-algebra-2e:6-3:fs-id1167835417027"),
        generator_fn=_gen_poly_factor_sum_diff_cubes,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_quadratic_form_sub",
        domain="factoring",
        title="Factor Quadratic Form via u-Substitution",
        solving_strategy="Substitute u = x^2, x^3, or (x + k) to factor au^2 + bu + c, then back-substitute.",
        disjointness_rule="Degree 4/6 quadratic form or explicit binomial-base substitution.",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_iterated_factoring",
        }),
        required_skills=frozenset({"polynomials", "quadratic_form"}),
        topics=frozenset({
            "a2_polynomial_functions_factoring_quadratic_form",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("intermediate-algebra-2e:6-2:fs-id1167829908071", "intermediate-algebra-2e:6-2:fs-id1167836320647"),
        generator_fn=_gen_poly_factor_quadratic_form_sub,
    ),
    # --- Tier D: Higher-Degree, Complex & Fractional-Exponent (4) ---
    QuestionArchetype(
        archetype_id="poly_factor_over_complex_conjugates",
        domain="factoring",
        title="Factor Over Complex Numbers (Conjugate Pairs)",
        solving_strategy="Factor sums of squares and higher-degree polynomials into linear complex conjugate factors.",
        disjointness_rule="Requires complex imaginary unit i (factoring over C).",
        compatible_modifiers=frozenset({"mod_pull_monomial_gcf", "mod_negative_leading_coeff"}),
        required_skills=frozenset({"polynomials", "complex_numbers"}),
        topics=frozenset({"a2_polynomial_functions_conjugate_roots_and_factoring"}),
        source_refs=("precalculus-2e:3-6:Example_03_06_07",),
        generator_fn=_gen_poly_factor_over_complex_conjugates,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_given_factor_theorem",
        domain="factoring",
        title="Factor Completely Given One Linear Factor (Factor Theorem)",
        solving_strategy="Divide out the given linear factor via synthetic/long division, then factor residual quadratic.",
        disjointness_rule="Provides one explicit linear factor (x - c).",
        required_skills=frozenset({"polynomials", "factor_theorem"}),
        topics=frozenset({
            "a2_polynomial_functions_rational_zero_root_theorem",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("precalculus-2e:3-6:Example_03_06_02",),
        generator_fn=_gen_poly_factor_given_factor_theorem,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_rational_zero_synthetic",
        domain="factoring",
        title="Factor Degree >= 3 via Rational Zero Theorem & Synthetic Division",
        solving_strategy="Test rational candidates ±p/q, deflate with synthetic division, and factor completely.",
        disjointness_rule="Degree 3-4 polynomial explicitly non-groupable by 2+2.",
        required_skills=frozenset({"polynomials", "rational_zero_theorem"}),
        topics=frozenset({"a2_polynomial_functions_rational_zero_root_theorem"}),
        source_refs=("precalculus-2e:3-6:Example_03_06_03", "precalculus-2e:3-6:Example_03_06_05"),
        generator_fn=_gen_poly_factor_rational_zero_synthetic,
    ),
    QuestionArchetype(
        archetype_id="expr_factor_fractional_negative_exponents",
        domain="factoring",
        title="Factor Expressions with Fractional or Negative Exponents",
        solving_strategy="Extract the lowest negative/fractional power of a shared binomial base and simplify.",
        disjointness_rule="Contains negative or rational exponents (Precalc/Calc algebra skill).",
        required_skills=frozenset({"polynomials", "fractional_exponents"}),
        topics=frozenset({"pc_factoring_fractional_exponents"}),
        source_refs=("college-algebra-2e:1-5:Example_01_05_08",),
        generator_fn=_gen_expr_factor_fractional_negative_exponents,
    ),
    # --- Tier E: Equations & Word Problems (4) ---
    QuestionArchetype(
        archetype_id="eq_zero_product_already_factored",
        domain="factoring",
        title="Zero Product Property (Already Factored)",
        solving_strategy="Set each linear or monomial factor equal to zero and solve.",
        disjointness_rule="Equation is already given in factored product = 0 form.",
        required_skills=frozenset({"polynomials", "quadratics", "zero_product"}),
        topics=frozenset({
            "quadratic_factoring_equations",
            "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        }),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168341961578", "intermediate-algebra-2e:6-5:fs-id1167836619617"),
        generator_fn=_gen_eq_zero_product_already_factored,
    ),
    QuestionArchetype(
        archetype_id="eq_solve_quadratic_by_factoring",
        domain="factoring",
        title="Solve Quadratic Equation by Factoring",
        solving_strategy="Rearrange to standard form if needed, factor quadratic, and apply Zero Product Property.",
        disjointness_rule="Degree-2 equation requiring factoring before Zero Product Property.",
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_nonstandard_equation_lhs_rhs",
        }),
        required_skills=frozenset({"polynomials", "quadratics", "zero_product"}),
        topics=frozenset({
            "quadratic_factoring_equations",
            "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        }),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168345251303", "intermediate-algebra-2e:6-5:fs-id1167836625705"),
        generator_fn=_gen_eq_solve_quadratic_by_factoring,
    ),
    QuestionArchetype(
        archetype_id="eq_solve_higher_degree_by_factoring",
        domain="factoring",
        title="Solve Higher-Degree Polynomial Equation by Factoring",
        solving_strategy="Factor degree 3-4 polynomial via GCF, grouping, quadratic form, or RZT and solve all roots.",
        disjointness_rule="Degree >= 3 polynomial equation.",
        compatible_modifiers=frozenset({"mod_nonstandard_equation_lhs_rhs", "mod_pull_monomial_gcf"}),
        required_skills=frozenset({"polynomials", "higher_degree_equations", "zero_product"}),
        topics=frozenset({"a2_polynomial_functions_solving_polynomial_equations"}),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168345633340", "intermediate-algebra-2e:6-5:fs-id1167829644842"),
        generator_fn=_gen_eq_solve_higher_degree_by_factoring,
    ),
    QuestionArchetype(
        archetype_id="eq_factoring_word_problem",
        domain="factoring",
        title="Modeling Word Problems Solved by Factoring",
        solving_strategy="Translate context into quadratic equation, solve by factoring, and keep valid physical root.",
        disjointness_rule="Contextual modeling (consecutive integers, area, Pythagorean, projectile).",
        required_skills=frozenset({"polynomials", "quadratics", "zero_product", "word_problem"}),
        topics=frozenset({
            "quadratic_factoring_equations",
            "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        }),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168345374678", "intermediate-algebra-2e:6-5:fs-id1167833022018"),
        generator_fn=_gen_eq_factoring_word_problem,
    ),
)


# Empirically calibrated 5-region cutoffs (c1, c2, c3, c4) over unbounded S(q; l).
FACTORING_TOPIC_SPECS: tuple[TopicSpec, ...] = (
    # Algebra 1 (learner_stage=4, 6 topics)
    TopicSpec(
        "polynomial_factoring_common_factor",
        learner_stage=4,
        cutoffs=(4.2, 7.6, 11.2, 16.8),
        excluded_skills=_ALG1_EXCLUDED_SKILLS,
        max_computation=6.0,
    ),
    TopicSpec(
        "polynomial_factoring_grouping",
        learner_stage=4,
        cutoffs=(5.8, 12.5, 18.5, 27.5),
        excluded_skills=_ALG1_EXCLUDED_SKILLS,
        max_computation=6.5,
    ),
    TopicSpec(
        "quadratic_factoring",
        learner_stage=4,
        cutoffs=(5.6, 10.0, 14.8, 21.5),
        excluded_skills=_ALG1_EXCLUDED_SKILLS,
        max_computation=6.5,
    ),
    TopicSpec(
        "polynomial_factoring_special_cases",
        learner_stage=4,
        cutoffs=(4.8, 9.2, 13.8, 22.5),
        excluded_skills=_ALG1_EXCLUDED_SKILLS,
        max_computation=6.5,
    ),
    TopicSpec(
        "polynomial_factoring_general_strategy",
        learner_stage=4,
        cutoffs=(9.0, 14.8, 20.5, 34.0),
        prompt_branching_factor=5,
        excluded_skills=_ALG1_EXCLUDED_SKILLS,
        max_computation=6.8,
    ),
    TopicSpec(
        "quadratic_factoring_equations",
        learner_stage=4,
        cutoffs=(3.4, 8.5, 14.5, 20.5),
        excluded_skills=_ALG1_EXCLUDED_SKILLS,
        max_computation=6.5,
    ),
    # Algebra 2 (learner_stage=5, 10 topics)
    TopicSpec(
        "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
        learner_stage=5,
        cutoffs=(6.5, 10.5, 15.5, 23.5),
    ),
    TopicSpec(
        "a2_quadratic_functions_and_inequalities_factoring_special_case_quadratic_expressions",
        learner_stage=5,
        cutoffs=(4.8, 8.0, 10.8, 14.5),
    ),
    TopicSpec(
        "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        learner_stage=5,
        cutoffs=(4.8, 10.5, 16.5, 22.5),
    ),
    TopicSpec(
        "a2_polynomial_functions_factoring_by_grouping",
        learner_stage=5,
        cutoffs=(7.5, 12.0, 16.5, 22.0),
    ),
    TopicSpec(
        "a2_polynomial_functions_factoring_sum_difference_of_cubes",
        learner_stage=5,
        cutoffs=(9.8, 12.8, 15.8, 19.5),
    ),
    TopicSpec(
        "a2_polynomial_functions_factoring_quadratic_form",
        learner_stage=5,
        cutoffs=(9.5, 14.2, 18.0, 23.2),
    ),
    TopicSpec(
        "a2_polynomial_functions_factoring_all_techniques",
        learner_stage=5,
        cutoffs=(9.0, 14.0, 19.5, 27.5),
        prompt_branching_factor=7,
    ),
    TopicSpec(
        "a2_polynomial_functions_conjugate_roots_and_factoring",
        learner_stage=5,
        cutoffs=(6.0, 10.0, 14.5, 18.5),
    ),
    TopicSpec(
        "a2_polynomial_functions_rational_zero_root_theorem",
        learner_stage=5,
        cutoffs=(13.8, 18.0, 25.0, 38.0),
    ),
    TopicSpec(
        "a2_polynomial_functions_solving_polynomial_equations",
        learner_stage=5,
        cutoffs=(11.2, 16.5, 25.0, 37.0),
    ),
    # Precalculus (learner_stage=6, 1 topic)
    TopicSpec(
        "pc_factoring_fractional_exponents",
        learner_stage=6,
        cutoffs=(9.6, 10.7, 12.25, 13.8),
    ),
)


def register_factoring_archetypes(registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY) -> None:
    """Register all Factoring modifiers, 19 pure algebraic/equation archetypes, and 17 TopicSpecs."""
    for mod in FACTORING_MODIFIERS:
        registry.register_modifier(mod)
    for arch in FACTORING_ARCHETYPES:
        registry.register_archetype(arch)
    for spec in FACTORING_TOPIC_SPECS:
        registry.register_topic_spec(spec)
