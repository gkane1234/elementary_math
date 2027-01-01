"""Domain #3: Exponents, Scientific Notation, Radicals & Coordinate Distance/Midpoint.

Implements 3 shared orthogonal modifiers, 23 course-agnostic atomic
``QuestionArchetype`` units, 27 calibrated ``TopicSpec`` mappings across
Pre-Algebra (1), Algebra 1 (11), Geometry Review (4), and Algebra 2 (11),
and 7 ``CrossTopicShiftPair`` assertions.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
import math
import random
from typing import Any

import sympy as sp

from .formatting import (
    build_function_graph_metadata,
    clamp_intensity,
    fmt_nth_root_plain,
    fmt_nth_root_tex,
    fmt_plain,
    fmt_scientific_notation,
    fmt_tex,
    pick_var,
    pick_var_pair,
)
from .primitives import (
    MOD_HIGHER_INDEX_RADICAL,
    MOD_NEGATIVE_EXPONENTS,
    MOD_VARIABLE_RADICAND,
    NodeSpec,
    TRAP_ADD_EXPONENTS_IN_SCI_SUM,
    TRAP_ADD_RADICANDS_DIRECTLY,
    TRAP_BINOMIAL_SQUARE_DROP_MIDDLE,
    TRAP_EVEN_NUMERATOR_TWO_BRANCHES,
    TRAP_EXTRANEOUS_DOMAIN_ROOT,
    TRAP_NEGATIVE_EXPONENT_SIGN,
    TRAP_ODD_ROOT_FALSE_RESTRICTION,
    TRAP_POWER_TO_COEFF_DISTRIBUTION,
    TRAP_PRINCIPAL_ROOT_NEGATIVE_RHS,
    TRAP_SCI_NOTATION_DIRECTION,
    TRAP_SUBTRACT_INSTEAD_OF_AVERAGE_MIDPOINT,
    TRAP_ZERO_EXPONENT_ONE,
    op_combine_like_terms,
    op_coord_delta_or_avg,
    op_decimal_mantissa_arith,
    op_domain_check_candidates,
    op_exponent_laws,
    op_integer_arith,
    op_isolate_and_power,
    op_linear_root,
    op_power_root,
    op_radical_simplify,
    op_rationalize_conjugate,
    op_rearrange_standard_form,
    op_sci_notation_shift,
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
    verify_consecutive_integer_root_bound,
    verify_coordinate_distance,
    verify_coordinate_midpoint,
    verify_exact_numeric_evaluation,
    verify_positive_var_symbolic_equivalence,
    verify_radical_domain_range,
    verify_radical_expression_equivalence,
    verify_radical_function_evaluation,
    verify_radical_graph_instance,
    verify_radical_rational_conversion,
    verify_radical_word_problem,
    verify_rationalized_radical_quotient,
    verify_real_radical_equation_roots,
    verify_real_variable_root_abs_value,
    verify_scientific_notation_value,
)

TRAP_EVEN_ROOT_ABS_VALUE: NodeSpec = ("trap:even_root_abs_value", "absolute_value", 2.1, 4)
TRAP_EVEN_ROOT_NONREAL: NodeSpec = ("trap:even_root_nonreal", "radicals", 2.0, 4)

# ---------------------------------------------------------------------------
# Pure-Python exact formatting & arithmetic helpers (no sp.simplify)
# ---------------------------------------------------------------------------


def _fmt_frac_tex(num: int, den: int) -> str:
    if den < 0:
        num, den = -num, -den
    g = math.gcd(abs(num), den)
    num //= g
    den //= g
    if den == 1:
        return str(num)
    if num < 0:
        return rf"-\frac{{{-num}}}{{{den}}}"
    return rf"\frac{{{num}}}{{{den}}}"


def _fmt_frac_plain(num: int, den: int) -> str:
    if den < 0:
        num, den = -num, -den
    g = math.gcd(abs(num), den)
    num //= g
    den //= g
    return str(num) if den == 1 else f"{num}/{den}"


def _fmt_exp_tex(num: int, den: int = 1) -> str:
    if den == 1:
        return str(num)
    return _fmt_frac_tex(num, den)


def _fmt_decimal_exact(val: Decimal) -> str:
    s = format(val.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _fmt_thousands_tex(n: int) -> str:
    return f"{n:,}".replace(",", "{,}")


def _decimal_sig_digits(val: Decimal) -> int:
    digits = _fmt_decimal_exact(abs(val)).replace(".", "").lstrip("0").rstrip("0")
    return max(1, len(digits))


def _normalize_decimal_sci(val: Decimal, exp_in: int = 0) -> tuple[str, int, int]:
    """Return ``(mantissa_str, exponent, shift_places)`` with ``1 <= |m| < 10``."""
    assert val != 0
    m = val
    shift = 0
    while abs(m) >= Decimal(10):
        m /= Decimal(10)
        shift += 1
    while abs(m) < Decimal(1):
        m *= Decimal(10)
        shift -= 1
    return _fmt_decimal_exact(m), exp_in + shift, abs(shift)


def _fmt_var_pow_tex(var: str, p: int, q: int = 1) -> str:
    if p == 0:
        return ""
    if q == 1 and p == 1:
        return var
    return rf"{var}^{{{_fmt_exp_tex(p, q)}}}"


def _fmt_var_pow_plain(var: str, p: int, q: int = 1) -> str:
    if p == 0:
        return ""
    if q == 1 and p == 1:
        return var
    return f"{var}^{_fmt_frac_plain(p, q)}" if q > 1 else f"{var}^{p}"


def _fmt_pos_monomial_frac(
    coeff_num: int,
    coeff_den: int,
    var_exps: list[tuple[str, int, int]],
) -> tuple[str, str]:
    """Format a positive-exponent rational monomial ``(num/den) * prod(v^(p/q))``."""
    g = math.gcd(abs(coeff_num), abs(coeff_den))
    cn = coeff_num // g
    cd = coeff_den // g
    if cd < 0:
        cn, cd = -cn, -cd
    sign = "-" if cn < 0 else ""
    cn = abs(cn)

    num_tex_parts: list[str] = []
    den_tex_parts: list[str] = []
    num_txt_parts: list[str] = []
    den_txt_parts: list[str] = []

    if cn != 1:
        num_tex_parts.append(str(cn))
        num_txt_parts.append(str(cn))
    if cd != 1:
        den_tex_parts.append(str(cd))
        den_txt_parts.append(str(cd))

    for var, p, q in var_exps:
        if p == 0:
            continue
        if p > 0:
            num_tex_parts.append(_fmt_var_pow_tex(var, p, q))
            num_txt_parts.append(_fmt_var_pow_plain(var, p, q))
        else:
            den_tex_parts.append(_fmt_var_pow_tex(var, -p, q))
            den_txt_parts.append(_fmt_var_pow_plain(var, -p, q))

    n_tex = " ".join(num_tex_parts) or "1"
    n_txt = "".join(num_txt_parts) or "1"
    if not den_tex_parts:
        return f"{sign}{n_tex}", f"{sign}{n_txt}"
    d_tex = " ".join(den_tex_parts)
    d_txt = "".join(den_txt_parts)
    return rf"{sign}\frac{{{n_tex}}}{{{d_tex}}}", f"{sign}({n_txt})/({d_txt})"


def _fmt_raw_monomial(coeff: int, var_exps: list[tuple[str, int, int]]) -> tuple[str, str]:
    """Format ``coeff * prod(v^(p/q))`` preserving negative exponents for prompts."""
    if coeff == 0:
        return "0", "0"
    sign = "-" if coeff < 0 else ""
    c_abs = abs(coeff)
    t_parts: list[str] = []
    p_parts: list[str] = []
    if c_abs != 1 or all(p == 0 for _, p, _ in var_exps):
        t_parts.append(str(c_abs))
        p_parts.append(str(c_abs))
    for v, p, q in var_exps:
        if p == 0:
            continue
        t_parts.append(_fmt_var_pow_tex(v, p, q))
        p_parts.append(_fmt_var_pow_plain(v, p, q))
    return f"{sign}{' '.join(t_parts)}", f"{sign}{''.join(p_parts)}"


def _extract_nth_power(val: int, index: int) -> tuple[int, int]:
    """Return ``(out, rem)`` with ``val == (out ** index) * rem`` and ``rem`` index-power-free."""
    assert val >= 0
    if val in (0, 1):
        return val, 1
    out = 1
    rem = 1
    for p, e in sp.factorint(val).items():
        q, r = divmod(e, index)
        out *= p ** q
        rem *= p ** r
    return out, rem


def _nth_power_free_cores(index: int, hi: int) -> list[int]:
    cores: list[int] = []
    for k in range(2, hi + 1):
        out, rem = _extract_nth_power(k, index)
        if out == 1 and rem == k:
            cores.append(k)
    return cores


def _fmt_rad_term(coeff: int, index: int, rad_int: int, vars_out: tuple[tuple[str, int], ...] = (), vars_in: tuple[tuple[str, int], ...] = ()) -> tuple[str, str]:
    """Render ``coeff * vars_out * root_index(rad_int * vars_in)`` cleanly."""
    if coeff == 0:
        return "0", "0"
    sign = "-" if coeff < 0 else ""
    c_abs = abs(coeff)
    has_rad = (rad_int != 1) or any(e > 0 for _, e in vars_in)
    has_vars_out = any(e > 0 for _, e in vars_out)

    t_out: list[str] = []
    p_out: list[str] = []
    if c_abs != 1 or (not has_rad and not has_vars_out):
        t_out.append(str(c_abs))
        p_out.append(str(c_abs))
    for v, e in vars_out:
        if e > 0:
            t_out.append(_fmt_var_pow_tex(v, e))
            p_out.append(_fmt_var_pow_plain(v, e))

    if has_rad:
        in_t: list[str] = []
        in_p: list[str] = []
        if rad_int != 1 or all(e == 0 for _, e in vars_in):
            in_t.append(str(rad_int))
            in_p.append(str(rad_int))
        for v, e in vars_in:
            if e > 0:
                in_t.append(_fmt_var_pow_tex(v, e))
                in_p.append(_fmt_var_pow_plain(v, e))
        t_out.append(fmt_nth_root_tex(index, " ".join(in_t)))
        p_out.append(fmt_nth_root_plain(index, "".join(in_p)))

    return f"{sign}{' '.join(t_out)}", f"{sign}{''.join(p_out)}"


def _join_signed_terms(terms: list[tuple[str, str]]) -> tuple[str, str]:
    nonzero = [(t, p) for t, p in terms if t != "0"]
    if not nonzero:
        return "0", "0"
    tex_out = nonzero[0][0]
    txt_out = nonzero[0][1]
    for t, p in nonzero[1:]:
        if t.startswith("-"):
            tex_out += f" - {t[1:].lstrip()}"
        else:
            tex_out += f" + {t}"
        if p.startswith("-"):
            txt_out += f" - {p[1:].lstrip()}"
        else:
            txt_out += f" + {p}"
    return tex_out, txt_out


def _fmt_linear_expr(a: int, b: int, var: str) -> tuple[str, str]:
    """Render ``a * var + b`` cleanly."""
    if a == 0:
        return str(b), str(b)
    lead_t = var if a == 1 else (f"-{var}" if a == -1 else f"{a}{var}")
    if b == 0:
        return lead_t, lead_t
    if b > 0:
        return f"{lead_t} + {b}", f"{lead_t} + {b}"
    return f"{lead_t} - {-b}", f"{lead_t} - {-b}"


def _fmt_shifted_linear(b: int, h: int, var: str = "x") -> tuple[str, str]:
    """Format ``b * (var - h)`` cleanly without ``+-`` or ``-0``."""
    const = -b * h
    if b > 0:
        head = var if b == 1 else f"{b}{var}"
        if const == 0:
            return head, head
        return (
            (f"{head} + {const}", f"{head} + {const}")
            if const > 0
            else (f"{head} - {-const}", f"{head} - {-const}")
        )
    # b < 0: prefer const - |b|x when const > 0.
    abs_b = -b
    mag = var if abs_b == 1 else f"{abs_b}{var}"
    if const == 0:
        return f"-{mag}", f"-{mag}"
    if const > 0:
        return f"{const} - {mag}", f"{const} - {mag}"
    return f"-{mag} - {-const}", f"-{mag} - {-const}"


def _fmt_radical_fn_expr(a: int, b: int, h: int, k: int, index: int = 2) -> tuple[str, str]:
    inner_t, inner_p = _fmt_shifted_linear(b, h, "x")
    root_t = fmt_nth_root_tex(index, inner_t)
    root_p = fmt_nth_root_plain(index, inner_p)
    coef = "" if a == 1 else ("-" if a == -1 else str(a))
    body_t = f"{coef}{root_t}"
    body_p = f"{coef}{root_p}"
    if k == 0:
        return body_t, body_p
    if k > 0:
        return f"{body_t} + {k}", f"{body_p} + {k}"
    return f"{body_t} - {-k}", f"{body_p} - {-k}"


def _fmt_js_radical_expr(a: int, b: int, h: int, k: int, index: int = 2) -> str:
    const = -b * h
    if abs(b) == 1:
        inner_js = f"{'-' if b < 0 else ''}x{'' if const == 0 else f'{const:+d}'}"
    else:
        _, inner_p = _fmt_shifted_linear(b, h, "x")
        inner_js = inner_p.replace(" ", "")
    fn = "cbrt" if index == 3 else "sqrt"
    if a == 1:
        head = f"{fn}({inner_js})"
    elif a == -1:
        head = f"-{fn}({inner_js})"
    else:
        head = f"{a}*{fn}({inner_js})"
    if k == 0:
        return head
    return f"{head}{k:+d}"


def _fmt_js_sqrt_expr(a: int, b: int, h: int, k: int) -> str:
    return _fmt_js_radical_expr(a, b, h, k, index=2)


def _fmt_roots_list(var: str, roots: list[sp.Rational | sp.Integer]) -> str:
    if not roots:
        return r"\text{No solution}"
    uniq = sorted({sp.Rational(r) for r in roots})
    parts = [f"{var} = {_fmt_frac_tex(int(r.p), int(r.q))}" for r in uniq]
    return ", ".join(parts)


# ---------------------------------------------------------------------------
# Group A — Properties of Exponents & Rational Exponents (4 Archetypes)
# ---------------------------------------------------------------------------


def _gen_exp_product_quotient_power_laws(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)
    neg_on = "mod_negative_exponents" in modifiers
    vx, vy = pick_var_pair(rng, settings)

    traps: list[NodeSpec] = []
    if neg_on:
        traps.append(TRAP_NEGATIVE_EXPONENT_SIGN)

    if frac < 0.35:
        kind = rng.choice(["product", "power", "zero_factor"])
        if kind == "product":
            c1 = rng.choice([2, 3, 4, 5])
            c2 = rng.choice([2, 3, 4, 5, 6])
            m = rng.choice([-5, -4, -3, -2, -1] if neg_on else [1, 2, 3, 4, 5])
            n = rng.choice([2, 3, 4, 5, 6] if neg_on else [1, 2, 3, 4, 5, 6])
            if neg_on and m == n:
                n = -m + 1
            f1_t, f1_p = _fmt_raw_monomial(c1, [(vx, m, 1)])
            f2_t, f2_p = _fmt_raw_monomial(c2, [(vx, n, 1)])
            p_tex = rf"({f1_t})({f2_t})"
            p_txt = f"({f1_p})({f2_p})"
            ans_t, _ = _fmt_pos_monomial_frac(c1 * c2, 1, [(vx, m + n, 1)])
            n_laws, n_vars, max_e, max_cp = (2 if neg_on else 1), 1, max(abs(m), abs(n)), c1 * c2
            sub = "single_product"
        elif kind == "zero_factor":
            c1 = rng.choice([2, 3, 4, 5, 6])
            c2 = rng.choice([2, 3, 4, 5])
            m = rng.choice([-4, -3, -2] if neg_on else [2, 3, 4, 5])
            f1_t, f1_p = _fmt_raw_monomial(c1, [(vx, m, 1)])
            p_tex = rf"({f1_t})({c2} {vx}^{{0}})"
            p_txt = f"({f1_p})({c2}{vx}^0)"
            ans_t, _ = _fmt_pos_monomial_frac(c1 * c2, 1, [(vx, m, 1)])
            traps.append(TRAP_ZERO_EXPONENT_ONE)
            n_laws, n_vars, max_e, max_cp = 2, 1, abs(m), c1 * c2
            sub = "zero_exponent_product"
        else:
            c = rng.choice([2, 3, 4])
            m = rng.choice([-4, -3, -2] if neg_on else [2, 3, 4, 5])
            k = rng.choice([-2, 2, 3] if neg_on else [2, 3])
            inner_t, inner_p = _fmt_raw_monomial(c, [(vx, m, 1)])
            p_tex = rf"({inner_t})^{{{k}}}"
            p_txt = f"({inner_p})^{k}"
            if k >= 0:
                ans_t, _ = _fmt_pos_monomial_frac(c ** k, 1, [(vx, m * k, 1)])
            else:
                ans_t, _ = _fmt_pos_monomial_frac(1, c ** (-k), [(vx, m * k, 1)])
            traps.append(TRAP_POWER_TO_COEFF_DISTRIBUTION)
            n_laws, n_vars, max_e, max_cp = (2 if neg_on else 1), 1, abs(m * k), c ** abs(k)
            sub = "single_power"
    elif frac < 0.7:
        kind = rng.choice(["quotient", "power_product"])
        if kind == "quotient":
            g = rng.choice([2, 3, 4, 5])
            c1 = g * rng.choice([2, 3, 4, 5])
            c2 = g * rng.choice([1, 2, 3])
            while c1 == c2:
                c1 += g
            m1 = rng.choice([-5, -3, -2, 2, 4] if neg_on else [3, 4, 5, 6, 7])
            m2 = rng.choice([-4, -2, 2, 3, 5] if neg_on else [1, 2, 3, 4])
            n1 = rng.choice([-4, -2, -1, 3, 5] if neg_on else [2, 3, 4, 5, 6])
            n2 = rng.choice([-3, -1, 2, 4] if neg_on else [1, 2, 3, 4, 5])
            num_t, num_p = _fmt_raw_monomial(c1, [(vx, m1, 1), (vy, n1, 1)])
            den_t, den_p = _fmt_raw_monomial(c2, [(vx, m2, 1), (vy, n2, 1)])
            p_tex = rf"\frac{{{num_t}}}{{{den_t}}}"
            p_txt = f"({num_p})/({den_p})"
            ans_t, _ = _fmt_pos_monomial_frac(c1, c2, [(vx, m1 - m2, 1), (vy, n1 - n2, 1)])
            n_laws, n_vars, max_e, max_cp = (3 if neg_on else 2), 2, max(abs(m1), abs(m2), abs(n1), abs(n2)), max(c1, c2)
            sub = "two_var_quotient"
        else:
            c1 = rng.choice([2, 3, 4])
            c2 = rng.choice([2, 3, 5])
            m = rng.choice([-3, -2, 2, 3] if neg_on else [1, 2, 3, 4])
            n = rng.choice([-2, 1, 2, 3] if neg_on else [1, 2, 3])
            k = rng.choice([2, 3])
            p_v = rng.choice([-4, -2, 1, 2, 3] if neg_on else [1, 2, 3, 4])
            q_v = rng.choice([-3, -1, 2, 3] if neg_on else [1, 2, 3])
            f1_t, f1_p = _fmt_raw_monomial(c1, [(vx, m, 1), (vy, n, 1)])
            f2_t, f2_p = _fmt_raw_monomial(c2, [(vx, p_v, 1), (vy, q_v, 1)])
            p_tex = rf"({f1_t})^{{{k}}}({f2_t})"
            p_txt = f"({f1_p})^{k}({f2_p})"
            ans_t, _ = _fmt_pos_monomial_frac((c1 ** k) * c2, 1, [(vx, m * k + p_v, 1), (vy, n * k + q_v, 1)])
            traps.append(TRAP_POWER_TO_COEFF_DISTRIBUTION)
            n_laws, n_vars, max_e, max_cp = (4 if neg_on else 3), 2, max(abs(m * k), abs(n * k)), (c1 ** k) * c2
            sub = "power_times_product"
    else:
        c1 = rng.choice([2, 3, 4, 6])
        c2 = rng.choice([v for v in (2, 3, 4, 5, 6) if v != c1])
        m1 = rng.choice([-5, -4, -2, 2, 4] if neg_on else [3, 4, 5, 6, 7])
        m2 = rng.choice([-3, -1, 2, 4] if neg_on else [1, 2, 3, 4])
        n1 = rng.choice([-4, -3, -1, 2, 5] if neg_on else [2, 3, 5, 6])
        n2 = rng.choice([-4, -2, 1, 3] if neg_on else [1, 2, 4, 5])
        k = rng.choice([-3, -2] if neg_on else [2, 3])
        num_t, num_p = _fmt_raw_monomial(c1, [(vx, m1, 1), (vy, n1, 1)])
        den_t, den_p = _fmt_raw_monomial(c2, [(vx, m2, 1), (vy, n2, 1)])
        p_tex = rf"\left(\frac{{{num_t}}}{{{den_t}}}\right)^{{{k}}}"
        p_txt = f"(({num_p})/({den_p}))^{k}"
        if k > 0:
            cn, cd = c1 ** k, c2 ** k
        else:
            cn, cd = c2 ** (-k), c1 ** (-k)
        ans_t, _ = _fmt_pos_monomial_frac(cn, cd, [(vx, (m1 - m2) * k, 1), (vy, (n1 - n2) * k, 1)])
        traps.append(TRAP_POWER_TO_COEFF_DISTRIBUTION)
        n_laws, n_vars, max_e, max_cp = (5 if neg_on else 4), 2, max(abs((m1 - m2) * k), abs((n1 - n2) * k)), max(cn, cd)
        sub = "power_of_quotient"

    builder.add_step(
        concepts=[("concept:exponent_laws", "exponent_rules", 2.8 + (0.6 if neg_on else 0.0), 3)],
        traps=traps,
        operations=[op_exponent_laws(n_laws, n_vars, max_e, max_coeff_power=max_cp)],
    )
    return QuestionInstance(
        archetype_id="exp_product_quotient_power_laws",
        prompt_latex=rf"\text{{Simplify (write with positive exponents): }} {p_tex}",
        prompt_text=f"Simplify (write with positive exponents): {p_txt}",
        answer_latex=ans_t,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub_form": sub, "neg": neg_on, "n_laws": n_laws},
        sub_form=sub,
        context_id=f"exp_laws_{sub}_{int(neg_on)}",
    )


def _gen_exp_convert_radical_rational_form(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)
    neg_on = "mod_negative_exponents" in modifiers
    vx = pick_var(rng, settings)
    to_rad = rng.choice([True, False])
    traps: list[NodeSpec] = [TRAP_NEGATIVE_EXPONENT_SIGN] if neg_on else []

    if frac < 0.35:
        q = rng.choice([2, 3, 4, 5, 6])
        p = 1
        c = 1
        k = 1
        sub = "unit_fraction_convert"
    elif frac < 0.7:
        q = rng.choice([3, 4, 5, 7])
        p = rng.choice([v for v in range(2, q) if math.gcd(v, q) == 1])
        c = 1
        k = 1
        sub = "nonunit_fraction_convert"
    else:
        q = rng.choice([3, 4, 5, 7])
        p = rng.choice([v for v in range(2, q + 3) if v != q and math.gcd(v, q) == 1])
        c = rng.choice([2, 3, 4, 5, 6])
        k = rng.choice([1, 2, 3])
        sub = "monomial_base_convert"

    signed_p = -p if neg_on else p
    exp_t = _fmt_frac_tex(signed_p, q)
    exp_p = _fmt_frac_plain(signed_p, q)

    if c == 1 and k == 1:
        rat_t, rat_p = rf"{vx}^{{{exp_t}}}", f"{vx}^({exp_p})"
        inner_t = vx if p == 1 else rf"{vx}^{{{p}}}"
        inner_p = vx if p == 1 else f"{vx}^{p}"
        root_t = fmt_nth_root_tex(q, inner_t)
        root_p = fmt_nth_root_plain(q, inner_p)
        rad_t = rf"\frac{{1}}{{{root_t}}}" if neg_on else root_t
        rad_p = f"1/({root_p})" if neg_on else root_p
    else:
        base_t = f"{c} {vx}" if k == 1 else rf"{c} {vx}^{{{k}}}"
        base_p = f"{c}{vx}" if k == 1 else f"{c}{vx}^{k}"
        rat_t, rat_p = rf"({base_t})^{{{exp_t}}}", f"({base_p})^({exp_p})"
        pow_inner_t = base_t if p == 1 else rf"({base_t})^{{{p}}}"
        pow_inner_p = base_p if p == 1 else f"({base_p})^{p}"
        root_t = fmt_nth_root_tex(q, pow_inner_t)
        root_p = fmt_nth_root_plain(q, pow_inner_p)
        rad_t = rf"\frac{{1}}{{{root_t}}}" if neg_on else root_t
        rad_p = f"1/({root_p})" if neg_on else root_p

    if to_rad:
        p_tex = rf"\text{{Write in radical form: }} {rat_t}"
        p_txt = f"Write in radical form: {rat_p}"
        ans_tex = rad_t
    else:
        p_tex = rf"\text{{Write using rational exponents: }} {rad_t}"
        p_txt = f"Write using rational exponents: {rad_p}"
        ans_tex = rat_t

    builder.add_step(
        concepts=[("concept:radical_rational_equiv", "rational_exponents", 3.0 + (0.5 if neg_on else 0.0), 5)],
        traps=traps,
        operations=[op_exponent_laws(2 if c > 1 else 1, 1, max(p, q), fractional_exp=True, max_coeff_power=c)],
    )
    return QuestionInstance(
        archetype_id="exp_convert_radical_rational_form",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"p": signed_p, "q": q, "c": c, "k": k, "to_rad": to_rad},
        sub_form=f"{sub}_{'to_rad' if to_rad else 'to_exp'}",
        context_id=sub,
    )


def _gen_exp_evaluate_numerical_rational_exponent(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)
    neg_on = "mod_negative_exponents" in modifiers
    traps: list[NodeSpec] = [TRAP_NEGATIVE_EXPONENT_SIGN] if neg_on else []

    if frac < 0.35:
        q = rng.choice([2, 3, 4])
        b_max = {2: 12, 3: 6, 4: 4}[q]
        b = rng.randint(2, b_max)
        val = b ** q
        p = 1
        signed_p = -p if neg_on else p
        exp_t, exp_p = _fmt_frac_tex(signed_p, q), _fmt_frac_plain(signed_p, q)
        p_tex = rf"{val}^{{{exp_t}}}"
        p_txt = f"{val}^({exp_p})"
        ans_tex = _fmt_frac_tex(1, b) if neg_on else str(b)
        max_coeff = val
        sub = "num_unit_rat_exp"
    elif frac < 0.7:
        q = rng.choice([2, 3, 4])
        b = rng.choice({2: [2, 3, 4, 5, 6, 7], 3: [2, 3, 4, 5], 4: [2, 3]}[q])
        p = rng.choice([v for v in (2, 3, 4, 5) if math.gcd(v, q) == 1 and b ** v <= 1024])
        val = b ** q
        res_num = b ** p
        signed_p = -p if neg_on else p
        exp_t, exp_p = _fmt_frac_tex(signed_p, q), _fmt_frac_plain(signed_p, q)
        p_tex = rf"{val}^{{{exp_t}}}"
        p_txt = f"{val}^({exp_p})"
        ans_tex = _fmt_frac_tex(1, res_num) if neg_on else str(res_num)
        max_coeff = max(val, res_num)
        sub = "num_nonunit_rat_exp"
    else:
        q = rng.choice([2, 3, 4])
        pool = {2: [2, 3, 4, 5], 3: [2, 3, 4], 4: [2, 3]}[q]
        a, b = rng.sample(pool, 2)
        p = rng.choice([v for v in (2, 3) if math.gcd(v, q) == 1])
        signed_p = -p if neg_on else p
        exp_t, exp_p = _fmt_frac_tex(signed_p, q), _fmt_frac_plain(signed_p, q)
        if rng.choice([True, False]):
            va, vb = a ** q, b ** q
            p_tex = rf"\left(\frac{{{va}}}{{{vb}}}\right)^{{{exp_t}}}"
            p_txt = f"({va}/{vb})^({exp_p})"
            ans_tex = _fmt_frac_tex(b ** p, a ** p) if neg_on else _fmt_frac_tex(a ** p, b ** p)
            max_coeff = max(va, vb, a ** p, b ** p)
            sub = "num_rational_base_rat_exp"
        else:
            va, vb = a ** q, b ** q
            sign = rng.choice(["+", "-"])
            p_tex = rf"{va}^{{{exp_t}}} {sign} {vb}^{{{exp_t}}}"
            p_txt = f"{va}^({exp_p}) {sign} {vb}^({exp_p})"
            r1 = sp.Rational(1, a ** p) if neg_on else sp.Rational(a ** p)
            r2 = sp.Rational(1, b ** p) if neg_on else sp.Rational(b ** p)
            tot = r1 + r2 if sign == "+" else r1 - r2
            ans_tex = _fmt_frac_tex(int(tot.p), int(tot.q))
            max_coeff = max(va, vb, a ** p, b ** p)
            sub = "num_two_term_rat_exp"

    ops: list[NodeSpec] = [op_power_root(q, max_coeff, fractional=True)]
    if sub == "num_nonunit_rat_exp":
        ops.append(op_exponent_laws(1, 1, p, fractional_exp=True, max_coeff_power=max_coeff))
    elif sub == "num_rational_base_rat_exp":
        ops.append(op_exponent_laws(2, 1, p, fractional_exp=True, max_coeff_power=max_coeff))
    elif sub == "num_two_term_rat_exp":
        ops.append(op_exponent_laws(2, 1, p, fractional_exp=True, max_coeff_power=max_coeff))
        ops.append(op_integer_arith([va, vb], kind="add_sub"))

    builder.add_step(
        concepts=[("concept:eval_rational_exponent", "rational_exponents", 3.4 + (0.6 if neg_on else 0.0), 5)],
        traps=traps,
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="exp_evaluate_numerical_rational_exponent",
        prompt_latex=rf"\text{{Evaluate: }} {p_tex}",
        prompt_text=f"Evaluate: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"q": q, "neg": neg_on, "sub": sub},
        sub_form=sub,
        context_id=f"{sub}_{int(neg_on)}",
    )


def _gen_exp_rational_exponent_laws(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)
    neg_on = "mod_negative_exponents" in modifiers
    vx, vy = pick_var_pair(rng, settings)
    traps: list[NodeSpec] = [TRAP_NEGATIVE_EXPONENT_SIGN] if neg_on else []

    if frac < 0.35:
        d = rng.choice([2, 3, 4, 5])
        a = rng.choice([-3, -2, -1, 1, 2, 3] if neg_on else [1, 2, 3, 4])
        b = rng.choice([v for v in (1, 2, 3, 4, 5) if a + v != 0])
        if neg_on and a > 0:
            a = -a
        r = sp.Rational(a, d) + sp.Rational(b, d)
        p_tex = rf"{vx}^{{{_fmt_frac_tex(a, d)}}} \cdot {vx}^{{{_fmt_frac_tex(b, d)}}}"
        p_txt = f"{vx}^({_fmt_frac_plain(a, d)}) * {vx}^({_fmt_frac_plain(b, d)})"
        ans_t, _ = _fmt_pos_monomial_frac(1, 1, [(vx, int(r.p), int(r.q))])
        n_laws, n_vars, max_e, max_cp = 1, 1, max(abs(a), abs(b), d), 1
        sub = "same_denom_rat_exp"
    elif frac < 0.7:
        d1, d2, d3 = rng.sample([2, 3, 4, 5, 6], 3)
        n1 = rng.choice([-3, -1, 1, 2, 3] if neg_on else [1, 2, 3])
        n2 = rng.choice([1, 2, 3, 4])
        n3 = rng.choice([-2, -1, 1, 2] if neg_on else [1, 2])
        r = sp.Rational(n1, d1) + sp.Rational(n2, d2) - sp.Rational(n3, d3)
        if r == 0:
            n2 += 1
            r = sp.Rational(n1, d1) + sp.Rational(n2, d2) - sp.Rational(n3, d3)
        p_tex = rf"\frac{{{vx}^{{{_fmt_frac_tex(n1, d1)}}} \cdot {vx}^{{{_fmt_frac_tex(n2, d2)}}}}}{{{vx}^{{{_fmt_frac_tex(n3, d3)}}}}}"
        p_txt = f"({vx}^({_fmt_frac_plain(n1, d1)}) * {vx}^({_fmt_frac_plain(n2, d2)})) / {vx}^({_fmt_frac_plain(n3, d3)})"
        ans_t, _ = _fmt_pos_monomial_frac(1, 1, [(vx, int(r.p), int(r.q))])
        n_laws, n_vars, max_e, max_cp = 3, 1, max(d1, d2, d3, abs(n1), n2), 1
        sub = "unlike_denom_rat_exp"
    else:
        q = rng.choice([2, 3])
        b_c = rng.choice([2, 3, 4] if q == 2 else [2, 3])
        c_big = b_c ** q
        d1 = rng.choice([2, 3, 4])
        d2 = rng.choice([v for v in (2, 3, 5) if v != d1])
        m1 = rng.choice([-3, -2, -1, 1, 2, 3] if neg_on else [1, 2, 3, 4])
        m2 = rng.choice([-2, 1, 2, 3] if neg_on else [1, 2, 3])
        outer_p = -1 if neg_on else 1
        outer_r = sp.Rational(outer_p, q)
        rx = sp.Rational(m1, d1) * outer_r
        ry = sp.Rational(m2, d2) * outer_r
        p_tex = rf"\left({c_big} {vx}^{{{_fmt_frac_tex(m1, d1)}}} {vy}^{{{_fmt_frac_tex(m2, d2)}}}\right)^{{{_fmt_frac_tex(outer_p, q)}}}"
        p_txt = f"({c_big}{vx}^({_fmt_frac_plain(m1, d1)}){vy}^({_fmt_frac_plain(m2, d2)}))^({_fmt_frac_plain(outer_p, q)})"
        cn, cd = (1, b_c) if neg_on else (b_c, 1)
        ans_t, _ = _fmt_pos_monomial_frac(cn, cd, [(vx, int(rx.p), int(rx.q)), (vy, int(ry.p), int(ry.q))])
        traps.append(TRAP_POWER_TO_COEFF_DISTRIBUTION)
        n_laws, n_vars, max_e, max_cp = 4, 2, max(d1, d2, abs(m1), abs(m2)), c_big
        sub = "nested_two_var_rat_exp"

    builder.add_step(
        concepts=[("concept:rational_exponent_laws", "rational_exponents", 3.8 + (0.6 if neg_on else 0.0), 5)],
        traps=traps,
        operations=[op_exponent_laws(n_laws, n_vars, max_e, fractional_exp=True, max_coeff_power=max_cp)],
    )
    return QuestionInstance(
        archetype_id="exp_rational_exponent_laws",
        prompt_latex=rf"\text{{Simplify (write with positive exponents): }} {p_tex}",
        prompt_text=f"Simplify (write with positive exponents): {p_txt}",
        answer_latex=ans_t,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, "neg": neg_on},
        sub_form=sub,
        context_id=f"{sub}_{int(neg_on)}",
    )


# ---------------------------------------------------------------------------
# Group B — Scientific Notation (3 Archetypes)
# ---------------------------------------------------------------------------


def _gen_sci_convert_standard_and_scientific(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if frac < 0.35:
        to_std = rng.choice([True, False])
        exp = rng.randint(3, 5)
        sig = rng.randint(12, 98)
        m = Decimal(sig) / Decimal(10)
        m_str = _fmt_decimal_exact(m)
        std_val = m * (Decimal(10) ** exp)
        std_int = int(std_val)
        if to_std:
            s_t, s_p = fmt_scientific_notation(m_str, exp)
            p_tex = rf"\text{{Write in standard decimal notation: }} {s_t}"
            p_txt = f"Write in standard decimal notation: {s_p}"
            ans_tex = _fmt_thousands_tex(std_int)
            sub = "sci_to_std_pos"
        else:
            p_tex = rf"\text{{Write in scientific notation: }} {_fmt_thousands_tex(std_int)}"
            p_txt = f"Write in scientific notation: {std_int:,}"
            ans_tex, _ = fmt_scientific_notation(m_str, exp)
            sub = "std_to_sci_large"
        sig_d, shift_p, renorm = _decimal_sig_digits(m), exp, False
        traps: list[NodeSpec] = []
    elif frac < 0.7:
        to_std = rng.choice([True, False])
        exp = -rng.randint(3, 7)
        sig = rng.randint(12, 989)
        m = Decimal(sig) / (Decimal(10) ** (len(str(sig)) - 1))
        m_str = _fmt_decimal_exact(m)
        std_str = _fmt_decimal_exact(m * (Decimal(10) ** exp))
        if to_std:
            s_t, s_p = fmt_scientific_notation(m_str, exp)
            p_tex = rf"\text{{Write in standard decimal notation: }} {s_t}"
            p_txt = f"Write in standard decimal notation: {s_p}"
            ans_tex = std_str
            sub = "sci_to_std_neg"
        else:
            p_tex = rf"\text{{Write in scientific notation: }} {std_str}"
            p_txt = f"Write in scientific notation: {std_str}"
            ans_tex, _ = fmt_scientific_notation(m_str, exp)
            sub = "std_to_sci_small"
        sig_d, shift_p, renorm = _decimal_sig_digits(m), abs(exp), False
        traps = [TRAP_SCI_NOTATION_DIRECTION]
    else:
        raw_exp = rng.choice([v for v in range(-9, 10) if v != 0])
        if rng.choice([True, False]):
            raw_m = Decimal(rng.randint(115, 9899)) / Decimal(10)
        else:
            raw_m = Decimal(rng.randint(12, 985)) / Decimal(10000)
        m_norm, exp_norm, shift_p = _normalize_decimal_sci(raw_m, raw_exp)
        in_t, in_p = fmt_scientific_notation(_fmt_decimal_exact(raw_m), raw_exp)
        p_tex = rf"\text{{Write in normalized scientific notation: }} {in_t}"
        p_txt = f"Write in normalized scientific notation: {in_p}"
        ans_tex, _ = fmt_scientific_notation(m_norm, exp_norm)
        sig_d, renorm = _decimal_sig_digits(raw_m), True
        traps = [TRAP_SCI_NOTATION_DIRECTION]
        sub = "renormalize_sci"

    builder.add_step(
        concepts=[("concept:scientific_notation_form", "scientific_notation", 2.4 + (0.6 if renorm else 0.0), 3)],
        traps=traps,
        operations=[op_sci_notation_shift(shift_p, sig_d, renormalize=renorm)],
    )
    return QuestionInstance(
        archetype_id="sci_convert_standard_and_scientific",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=(),
        knobs={"sub": sub, "shift": shift_p},
        sub_form=sub,
        context_id=sub,
    )


def _gen_sci_add_subtract(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)
    op = rng.choice(["+", "-"])
    traps: list[NodeSpec] = [TRAP_ADD_EXPONENTS_IN_SCI_SUM]

    if frac < 0.35:
        e1 = e2 = rng.randint(2, 8) * rng.choice([1, -1])
        a = rng.randint(12, 48)
        b = rng.randint(11, 45)
        if op == "+":
            while a + b >= 100:
                b -= 5
        else:
            if a <= b:
                a, b = b + 15, a
            while a - b < 10:
                a += 10
        m1, m2 = Decimal(a) / Decimal(10), Decimal(b) / Decimal(10)
        sub = "sci_same_exp_no_carry"
    elif frac < 0.7:
        e1 = e2 = rng.randint(3, 9) * rng.choice([1, -1])
        if op == "+":
            a = rng.randint(52, 95)
            b = rng.randint(51, 95)
        else:
            a = rng.randint(21, 55)
            b = rng.randint(13, a - 1)
            while a - b >= 10:
                b += 1
        m1, m2 = Decimal(a) / Decimal(10), Decimal(b) / Decimal(10)
        sub = "sci_same_exp_carry"
    else:
        e_lo = rng.randint(-8, 7)
        diff = rng.choice([1, 2, 3])
        e1, e2 = e_lo + diff, e_lo
        m1 = Decimal(rng.randint(15, 89)) / Decimal(10)
        m2 = Decimal(rng.randint(14, 92)) / Decimal(10)
        if rng.choice([True, False]):
            m1, e1, m2, e2 = m2, e2, m1, e1
        sub = f"sci_diff_exp_{diff}"

    # Compute exact value in Decimal scaled to min exponent.
    e_min = min(e1, e2)
    v1 = m1 * (Decimal(10) ** (e1 - e_min))
    v2 = m2 * (Decimal(10) ** (e2 - e_min))
    res = v1 + v2 if op == "+" else v1 - v2
    if res == 0:
        res = v1 + v2
        op = "+"
    m_ans, e_ans, shift_p = _normalize_decimal_sci(res, e_min)
    renorm = (e_ans != max(e1, e2)) or (e1 != e2)

    s1_t, s1_p = fmt_scientific_notation(_fmt_decimal_exact(m1), e1)
    s2_t, s2_p = fmt_scientific_notation(_fmt_decimal_exact(m2), e2)
    p_tex = rf"\text{{Evaluate in scientific notation: }} ({s1_t}) {op} ({s2_t})"
    p_txt = f"Evaluate in scientific notation: ({s1_p}) {op} ({s2_p})"
    ans_tex, _ = fmt_scientific_notation(m_ans, e_ans)

    sig_d = max(_decimal_sig_digits(m1), _decimal_sig_digits(m2))
    builder.add_step(
        concepts=[("concept:sci_add_sub_align", "scientific_notation", 2.8 + (0.7 if e1 != e2 else 0.0), 3)],
        traps=traps,
        operations=[
            op_decimal_mantissa_arith(sig_d, kind="add_sub"),
            op_sci_notation_shift(abs(e1 - e2) + shift_p, sig_d, renormalize=renorm),
        ],
    )
    return QuestionInstance(
        archetype_id="sci_add_subtract",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=(),
        knobs={"e1": e1, "e2": e2, "op": op, "sub": sub},
        sub_form=sub,
        context_id=sub,
    )


def _gen_sci_multiply_divide(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)

    if frac < 0.35:
        m1 = Decimal(rng.choice([12, 15, 20, 24, 25, 30, 32])) / Decimal(10)
        m2 = Decimal(rng.choice([15, 20, 25, 30, 35, 40])) / Decimal(10)
        while m1 * m2 >= Decimal(10):
            m2 = Decimal(rng.choice([15, 20, 25])) / Decimal(10)
        e1 = rng.randint(-5, 6)
        e2 = rng.randint(-5, 6)
        m_ans, e_ans, shift_p = _normalize_decimal_sci(m1 * m2, e1 + e2)
        s1_t, s1_p = fmt_scientific_notation(_fmt_decimal_exact(m1), e1)
        s2_t, s2_p = fmt_scientific_notation(_fmt_decimal_exact(m2), e2)
        p_tex = rf"\text{{Evaluate in scientific notation: }} ({s1_t})({s2_t})"
        p_txt = f"Evaluate in scientific notation: ({s1_p})({s2_p})"
        kind, renorm, sub = "mul", False, "sci_mul_no_carry"
        sig_d = max(_decimal_sig_digits(m1), _decimal_sig_digits(m2))
    elif frac < 0.7:
        if rng.choice([True, False]):
            m1 = Decimal(rng.choice([32, 36, 42, 45, 54, 64, 72, 84])) / Decimal(10)
            m2 = Decimal(rng.choice([35, 40, 45, 50, 55, 60, 75])) / Decimal(10)
            e1 = rng.randint(-7, 7)
            e2 = rng.randint(-7, 7)
            m_ans, e_ans, shift_p = _normalize_decimal_sci(m1 * m2, e1 + e2)
            s1_t, s1_p = fmt_scientific_notation(_fmt_decimal_exact(m1), e1)
            s2_t, s2_p = fmt_scientific_notation(_fmt_decimal_exact(m2), e2)
            p_tex = rf"\text{{Evaluate in scientific notation: }} ({s1_t})({s2_t})"
            p_txt = f"Evaluate in scientific notation: ({s1_p})({s2_p})"
            kind, renorm, sub = "mul", (shift_p > 0), "sci_mul_carry"
            sig_d = max(_decimal_sig_digits(m1), _decimal_sig_digits(m2))
        else:
            q_val = Decimal(rng.choice([2, 3, 4, 5, 6, 8, 12, 15, 25])) / Decimal(10)
            m2 = Decimal(rng.choice([12, 14, 15, 16, 18, 20, 24, 25, 32, 36])) / Decimal(10)
            m1 = m2 * q_val
            e_adj = 0
            while m1 >= Decimal(10):
                m1 /= Decimal(10)
                e_adj += 1
            while m1 < Decimal(1):
                m1 *= Decimal(10)
                e_adj -= 1
            e1 = rng.randint(-8, 8)
            e2 = rng.randint(-8, 8)
            m_ans, e_ans, shift_p = _normalize_decimal_sci(q_val, e1 - e2 - e_adj)
            s1_t, s1_p = fmt_scientific_notation(_fmt_decimal_exact(m1), e1)
            s2_t, s2_p = fmt_scientific_notation(_fmt_decimal_exact(m2), e2)
            p_tex = rf"\text{{Evaluate in scientific notation: }} \frac{{{s1_t}}}{{{s2_t}}}"
            p_txt = f"Evaluate in scientific notation: ({s1_p})/({s2_p})"
            kind, renorm, sub = "div", (shift_p > 0), "sci_div_exact"
            sig_d = max(_decimal_sig_digits(m1), _decimal_sig_digits(m2))
    else:
        q_val = Decimal(rng.choice([4, 5, 6, 8, 12, 15, 18, 25])) / Decimal(10)
        m3 = Decimal(rng.choice([15, 20, 24, 25, 30, 32])) / Decimal(10)
        m2 = Decimal(rng.choice([12, 16, 18, 25, 30, 36, 40])) / Decimal(10)
        # m1 * m2 / m3 = q_val => pick m1 = (m3 / m2) nicely by picking m1 = m3 * f1, m2 = f2!
        f1 = Decimal(rng.choice([12, 15, 16, 18, 24, 25, 30])) / Decimal(10)
        m1 = m3 * f1
        e_adj = 0
        while m1 >= Decimal(10):
            m1 /= Decimal(10)
            e_adj += 1
        while m1 < Decimal(1):
            m1 *= Decimal(10)
            e_adj -= 1
        e1 = rng.randint(-6, 8)
        e2 = rng.randint(-6, 8)
        e3 = rng.randint(-6, 8)
        m_ans, e_ans, shift_p = _normalize_decimal_sci(f1 * m2, e1 + e2 - e3 - e_adj)
        s1_t, s1_p = fmt_scientific_notation(_fmt_decimal_exact(m1), e1)
        s2_t, s2_p = fmt_scientific_notation(_fmt_decimal_exact(m2), e2)
        s3_t, s3_p = fmt_scientific_notation(_fmt_decimal_exact(m3), e3)
        p_tex = rf"\text{{Evaluate in scientific notation: }} \frac{{({s1_t})({s2_t})}}{{{s3_t}}}"
        p_txt = f"Evaluate in scientific notation: (({s1_p})({s2_p}))/({s3_p})"
        kind, renorm, sub = "div", True, "sci_mul_div_three"
        sig_d = max(_decimal_sig_digits(m1), _decimal_sig_digits(m2), _decimal_sig_digits(m3))

    ans_tex, _ = fmt_scientific_notation(m_ans, e_ans)
    builder.add_step(
        concepts=[("concept:sci_mul_div_laws", "scientific_notation", 2.9 + (0.7 if frac >= 0.7 else 0.0), 3)],
        traps=[TRAP_SCI_NOTATION_DIRECTION] if renorm else [],
        operations=[
            op_decimal_mantissa_arith(sig_d, kind=kind),
            op_sci_notation_shift(shift_p, sig_d, renormalize=renorm),
        ],
    )
    return QuestionInstance(
        archetype_id="sci_multiply_divide",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=(),
        knobs={"sub": sub, "kind": kind},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Group C — Radical Simplification & Operations (5 Archetypes)
# ---------------------------------------------------------------------------


def _gen_rad_evaluate_perfect_squares_and_roots(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)
    hi_idx = "mod_higher_index_radical" in modifiers

    if hi_idx:
        traps: list[NodeSpec] = []
        ops: list[NodeSpec] = []
        if frac < 0.35:
            index, b = rng.choice(
                [(3, k) for k in range(2, 13)]
                + [(4, k) for k in range(2, 7)]
                + [(5, k) for k in range(2, 5)]
            )
            max_rad = b ** index
            p_tex = fmt_nth_root_tex(index, str(max_rad))
            p_txt = fmt_nth_root_plain(index, str(max_rad))
            ans_tex = str(b)
            sub = "pos_perfect_higher_root"
            ops.append(op_power_root(index, max_rad, skill="higher_index_roots"))
        elif frac < 0.7:
            if rng.random() < 0.65:
                index, b = rng.choice(
                    [(3, k) for k in range(2, 11)] + [(5, k) for k in range(2, 5)]
                )
                max_rad = b ** index
                p_tex = fmt_nth_root_tex(index, str(-max_rad))
                p_txt = fmt_nth_root_plain(index, str(-max_rad))
                ans_tex = str(-b)
                sub = "neg_odd_higher_root"
                ops.append(op_power_root(index, max_rad, skill="higher_index_roots"))
            else:
                index, b = rng.choice([(4, k) for k in range(2, 9)])
                max_rad = b ** index
                p_tex = fmt_nth_root_tex(index, str(-max_rad))
                p_txt = fmt_nth_root_plain(index, str(-max_rad))
                ans_tex = r"\text{Not a real number}"
                traps.append(TRAP_EVEN_ROOT_NONREAL)
                sub = "neg_even_higher_root_nonreal"
                ops.append(op_power_root(index, max_rad, skill="higher_index_roots"))
        else:
            mode = rng.choice(["neg_outer_odd", "frac_odd", "combo_higher"])
            if mode == "neg_outer_odd":
                index, b = rng.choice([(3, k) for k in range(2, 11)] + [(5, k) for k in range(2, 4)])
                max_rad = b ** index
                p_tex = f"-{fmt_nth_root_tex(index, str(-max_rad))}"
                p_txt = f"-{fmt_nth_root_plain(index, str(-max_rad))}"
                ans_tex = str(b)
                ops.append(op_power_root(index, max_rad, skill="higher_index_roots"))
                ops.append(op_integer_arith([-b, -1], kind="mul"))
                sub = "signed_odd_higher_root"
            elif mode == "frac_odd":
                index = 3
                a = rng.randint(2, 7)
                b = rng.choice([v for v in range(2, 8) if math.gcd(a, v) == 1])
                neg_in = rng.choice([True, False])
                num_r = -(a ** 3) if neg_in else (a ** 3)
                den_r = b ** 3
                max_rad = max(abs(num_r), den_r)
                p_tex = fmt_nth_root_tex(3, _fmt_frac_tex(num_r, den_r))
                p_txt = fmt_nth_root_plain(3, f"{num_r}/{den_r}")
                ans_tex = _fmt_frac_tex(-a if neg_in else a, b)
                ops.append(op_power_root(3, max_rad, fractional=True, skill="higher_index_roots"))
                sub = "frac_higher_root"
            else:
                b1 = rng.randint(2, 7)
                b2 = rng.randint(2, 5)
                c1 = rng.choice([-2, 2, 3])
                c2 = rng.choice([1, 2])
                sign1 = rng.choice([-1, 1])
                op = rng.choice(["+", "-"])
                r1_tex = fmt_nth_root_tex(3, str(sign1 * (b1 ** 3)))
                r2_tex = fmt_nth_root_tex(4, str(b2 ** 4))
                c2_s = "" if c2 == 1 else str(c2)
                p_tex = f"{c1}{r1_tex} {op} {c2_s}{r2_tex}"
                p_txt = f"{c1}*{fmt_nth_root_plain(3, str(sign1 * (b1 ** 3)))} {op} {c2}*{fmt_nth_root_plain(4, str(b2 ** 4))}"
                v1 = c1 * sign1 * b1
                v2 = c2 * b2
                ans_tex = str(v1 + v2 if op == "+" else v1 - v2)
                max_rad = max(b1 ** 3, b2 ** 4)
                ops.append(op_power_root(3, b1 ** 3, skill="higher_index_roots"))
                ops.append(op_power_root(4, b2 ** 4, skill="higher_index_roots"))
                ops.append(op_integer_arith([v1, v2], kind="add_sub"))
                sub = "combo_higher_roots"

        builder.add_step(
            concepts=[
                ("concept:higher_index_eval", "higher_index_roots", 2.2 + (0.6 if frac >= 0.7 else 0.0), 5),
                ("concept:perfect_square_root", "perfect_squares_roots", 1.2, 3),
            ],
            traps=traps,
            operations=ops,
        )
        return QuestionInstance(
            archetype_id="rad_evaluate_perfect_squares_and_roots",
            prompt_latex=rf"\text{{Evaluate: }} {p_tex}",
            prompt_text=f"Evaluate: {p_txt}",
            answer_latex=ans_tex,
            graph=builder.build(),
            modifiers=tuple(sorted(modifiers)),
            knobs={"sub": sub, "max_rad": max_rad},
            sub_form=sub,
            context_id=sub,
        )

    if frac < 0.35:
        n = rng.randint(2, 15)
        p_tex = rf"\sqrt{{{n * n}}}"
        p_txt = f"sqrt({n * n})"
        ans_tex = str(n)
        max_rad = n * n
        sub = "pos_perfect_square"
    elif frac < 0.7:
        if rng.choice([True, False]):
            n = rng.randint(6, 20)
            p_tex = rf"-\sqrt{{{n * n}}}"
            p_txt = f"-sqrt({n * n})"
            ans_tex = str(-n)
            max_rad = n * n
            sub = "neg_perfect_square"
        else:
            a = rng.randint(2, 14)
            b = rng.choice([v for v in range(2, 13) if math.gcd(a, v) == 1])
            p_tex = rf"\sqrt{{\frac{{{a * a}}}{{{b * b}}}}}"
            p_txt = f"sqrt({a * a}/{b * b})"
            ans_tex = _fmt_frac_tex(a, b)
            max_rad = max(a * a, b * b)
            sub = "frac_perfect_square"
    else:
        a = rng.randint(4, 22)
        b = rng.choice([v for v in range(3, 25) if v != a])
        c1 = rng.choice([1, 2, 3, 4])
        c2 = rng.choice([1, 2, 3, 4])
        op = rng.choice(["+", "-"])
        s1_t = rf"\sqrt{{{a * a}}}" if c1 == 1 else rf"{c1}\sqrt{{{a * a}}}"
        s2_t = rf"\sqrt{{{b * b}}}" if c2 == 1 else rf"{c2}\sqrt{{{b * b}}}"
        p_tex = rf"{s1_t} {op} {s2_t}"
        p_txt = f"{c1}*sqrt({a * a}) {op} {c2}*sqrt({b * b})"
        val = c1 * a + c2 * b if op == "+" else c1 * a - c2 * b
        ans_tex = str(val)
        max_rad = max(a * a, b * b)
        sub = "linear_combo_perfect_squares"

    builder.add_step(
        concepts=[("concept:perfect_square_root", "perfect_squares_roots", 2.0 + (0.6 if frac >= 0.7 else 0.0), 3)],
        operations=[op_power_root(2, max_rad, skill="perfect_squares_roots")],
    )
    return QuestionInstance(
        archetype_id="rad_evaluate_perfect_squares_and_roots",
        prompt_latex=rf"\text{{Evaluate: }} {p_tex}",
        prompt_text=f"Evaluate: {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=(),
        knobs={"sub": sub, "max_rad": max_rad},
        sub_form=sub,
        context_id=sub,
    )


def _gen_rad_simplify_nth_root(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    has_var = "mod_variable_radicand" in modifiers
    hi_idx = "mod_higher_index_radical" in modifiers
    index = rng.choice([3, 4]) if hi_idx else 2
    vx, vy = pick_var_pair(rng, settings)

    if index == 2:
        out_pool = [2, 3, 4] if frac < 0.35 else ([3, 4, 5, 6] if frac < 0.7 else [4, 5, 6, 7, 8, 9])
        rem_pool = _nth_power_free_cores(2, 10 if frac < 0.5 else 15)
    elif index == 3:
        out_pool = [2, 3] if frac < 0.5 else [2, 3, 4]
        rem_pool = _nth_power_free_cores(3, 7 if frac < 0.5 else 11)
    else:
        out_pool = [2, 3]
        rem_pool = _nth_power_free_cores(4, 6 if frac < 0.5 else 10)

    out_i = rng.choice(out_pool)
    rem_i = rng.choice(rem_pool)
    rad_i = (out_i ** index) * rem_i

    k_out = rng.choice([2, 3, 4, -2, -3]) if frac >= 0.35 else 1
    if not has_var and frac >= 0.7 and index == 2 and rng.choice([True, False]):
        den_b = rng.choice([v for v in (2, 3, 4, 5, 6) if math.gcd(v, out_i) == 1])
        p_in = rf"\frac{{{rad_i}}}{{{den_b * den_b}}}"
        root_t = fmt_nth_root_tex(index, p_in)
        root_p = fmt_nth_root_plain(index, f"{rad_i}/{den_b * den_b}")
        p_tex = f"{k_out} {root_t}" if k_out != 1 else root_t
        p_txt = f"{k_out}*{root_p}" if k_out != 1 else root_p
        num_c = k_out * out_i
        g = math.gcd(abs(num_c), den_b)
        nc, dc = num_c // g, den_b // g
        rad_t, _ = _fmt_rad_term(nc, index, rem_i)
        ans_tex = rad_t if dc == 1 else rf"\frac{{{rad_t}}}{{{dc}}}"
        sub = "simplify_frac_radical"
    else:
        vars_prompt: list[tuple[str, int]] = []
        vars_out: list[tuple[str, int]] = []
        vars_in: list[tuple[str, int]] = []
        if has_var:
            p1 = rng.randint(index, index * 3 + 2)
            vars_prompt.append((vx, p1))
            vars_out.append((vx, p1 // index))
            if p1 % index:
                vars_in.append((vx, p1 % index))
            if frac >= 0.45:
                p2 = rng.randint(index, index * 2 + 2)
                vars_prompt.append((vy, p2))
                vars_out.append((vy, p2 // index))
                if p2 % index:
                    vars_in.append((vy, p2 % index))

        rad_body_t, rad_body_p = _fmt_rad_term(1, index, rad_i, vars_in=tuple(vars_prompt))
        if k_out == 1:
            p_tex, p_txt = rad_body_t, rad_body_p
        else:
            p_tex = rf"{k_out} {rad_body_t}"
            p_txt = f"{k_out}*{rad_body_p}"
        ans_tex, _ = _fmt_rad_term(k_out * out_i, index, rem_i, vars_out=tuple(vars_out), vars_in=tuple(vars_in))
        sub = f"simplify_idx{index}{'_var' if has_var else ''}"

    prefix = "Simplify (assume variables are positive):" if has_var else "Simplify:"
    concepts: list[NodeSpec] = [("concept:simplify_radical", "radicals", 2.8, 4)]
    if hi_idx:
        concepts.append(("concept:higher_index_extraction", "higher_index_roots", 2.2, 5))
    builder.add_step(
        concepts=concepts,
        operations=[op_radical_simplify(rad_i, index=index)],
    )
    return QuestionInstance(
        archetype_id="rad_simplify_nth_root",
        prompt_latex=rf"\text{{{prefix} }} {p_tex}",
        prompt_text=f"{prefix} {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"index": index, "rad_i": rad_i, "out_i": out_i, "rem_i": rem_i, "has_var": has_var},
        sub_form=sub,
        context_id=sub,
    )


def _gen_rad_add_subtract_like_and_reducible(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    has_var = "mod_variable_radicand" in modifiers
    hi_idx = "mod_higher_index_radical" in modifiers
    index = rng.choice([3, 4]) if hi_idx else 2
    vx = pick_var(rng, settings)

    cores = _nth_power_free_cores(index, 7 if index > 2 else 11)
    core1 = rng.choice(cores)
    core2 = rng.choice([c for c in cores if c != core1])
    out_choices = [2, 3, 4] if index == 2 else [2, 3]

    v_in = ((vx, 1),) if has_var else ()
    if has_var:
        p_extra = index  # pull x^1 out when reducing.
        v_out_extra = ((vx, 1),)
        v_in_extra = ((vx, 1 + index),)
    else:
        v_out_extra = ()
        v_in_extra = ()

    prompt_terms: list[tuple[str, str]] = []
    net_by_core: dict[int, int] = {core1: 0, core2: 0}
    max_rad = core1
    if frac < 0.35:
        c1 = rng.choice([-4, -3, -2, 2, 3, 4, 5])
        c2 = rng.choice([v for v in (-5, -3, -2, 2, 3, 4, 6) if c1 + v != 0])
        prompt_terms.append(_fmt_rad_term(c1, index, core1, vars_in=v_in))
        prompt_terms.append(_fmt_rad_term(c2, index, core1, vars_in=v_in))
        net_by_core[core1] = c1 + c2
        sub = "rad_add_like_2"
        n_steps = 1
    elif frac < 0.7:
        f1 = rng.choice(out_choices)
        f2 = rng.choice([v for v in out_choices if v != f1] or out_choices)
        c1 = rng.choice([-3, -2, 1, 2, 3])
        c2 = rng.choice([-3, -2, 1, 2, 3])
        if c1 * f1 + c2 * f2 == 0:
            c2 = -c2
        prompt_terms.append(_fmt_rad_term(c1, index, (f1 ** index) * core1, vars_in=(v_in_extra if has_var else v_in)))
        prompt_terms.append(_fmt_rad_term(c2, index, (f2 ** index) * core1, vars_in=(v_in_extra if has_var else v_in)))
        net_by_core[core1] = c1 * f1 + c2 * f2
        max_rad = max((f1 ** index) * core1, (f2 ** index) * core1)
        sub = "rad_add_reducible_2"
        n_steps = 2
    else:
        f1, f2 = rng.sample(out_choices, 2) if len(out_choices) >= 2 else (2, 2)
        f3 = rng.choice(out_choices)
        c1 = rng.choice([-3, -2, 1, 2, 3])
        c2 = rng.choice([-3, -2, 1, 2, 3])
        c3 = rng.choice([-4, -3, -2, 1, 2, 3, 4])
        if c1 * f1 + c2 * f2 == 0:
            c1 += 1 if c1 >= 0 else -1
        prompt_terms.append(_fmt_rad_term(c1, index, (f1 ** index) * core1, vars_in=(v_in_extra if has_var else v_in)))
        prompt_terms.append(_fmt_rad_term(c3, index, (f3 ** index) * core2, vars_in=(v_in_extra if has_var else v_in)))
        prompt_terms.append(_fmt_rad_term(c2, index, (f2 ** index) * core1, vars_in=(v_in_extra if has_var else v_in)))
        net_by_core[core1] = c1 * f1 + c2 * f2
        net_by_core[core2] = c3 * f3
        max_rad = max((f1 ** index) * core1, (f2 ** index) * core1, (f3 ** index) * core2)
        sub = "rad_add_reducible_3_mixed"
        n_steps = 3

    p_tex_body, p_txt_body = _join_signed_terms(prompt_terms)
    ans_terms: list[tuple[str, str]] = []
    ans_v_out = v_out_extra if (has_var and n_steps >= 2) else ()
    for c_key in (core1, core2):
        nc = net_by_core[c_key]
        if nc != 0:
            ans_terms.append(_fmt_rad_term(nc, index, c_key, vars_out=ans_v_out, vars_in=v_in))
    ans_tex, _ = _join_signed_terms(ans_terms)

    prefix = "Simplify (assume variables are positive):" if has_var else "Simplify:"
    concepts: list[NodeSpec] = [("concept:combine_like_radicals", "radicals", 2.8, 4)]
    if hi_idx:
        concepts.append(("concept:higher_index_extraction", "higher_index_roots", 2.2, 5))
    traps: list[NodeSpec] = [TRAP_ADD_RADICANDS_DIRECTLY]
    builder.add_step(
        concepts=concepts,
        traps=traps,
        operations=[op_radical_simplify(max_rad, index=index)],
    )
    if n_steps >= 2:
        builder.add_step(
            concepts=[("concept:like_radical_merge", "radicals", 1.8, 4)],
            operations=[op_integer_arith([v for v in net_by_core.values() if v != 0], kind="add_sub")],
        )

    return QuestionInstance(
        archetype_id="rad_add_subtract_like_and_reducible",
        prompt_latex=rf"\text{{{prefix} }} {p_tex_body}",
        prompt_text=f"{prefix} {p_txt_body}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"index": index, "sub": sub, "max_rad": max_rad, "has_var": has_var},
        sub_form=sub,
        context_id=sub,
    )


def _gen_rad_multiply_monomial_and_binomial(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    has_var = "mod_variable_radicand" in modifiers
    hi_idx = "mod_higher_index_radical" in modifiers
    index = 3 if hi_idx else 2
    vx = pick_var(rng, settings)
    traps: list[NodeSpec] = []

    if frac < 0.35:
        c1 = rng.choice([1, 2, 3])
        c2 = rng.choice([1, 2, 3, 4])
        pool = list(range(2, 13)) if index == 2 else list(range(2, 10))
        a = rng.choice(pool)
        b = rng.choice(pool)
        vp1 = ((vx, rng.randint(1, 3)),) if has_var else ()
        vp2 = ((vx, rng.randint(1, 3)),) if has_var else ()
        t1, p1 = _fmt_rad_term(c1, index, a, vars_in=vp1)
        t2, p2 = _fmt_rad_term(c2, index, b, vars_in=vp2)
        p_tex = rf"({t1})({t2})" if c1 < 0 or c2 < 0 else rf"{t1} \cdot {t2}"
        p_txt = f"({p1})({p2})"
        out_i, rem_i = _extract_nth_power(a * b, index)
        tot_vp = sum(e for _, e in vp1) + sum(e for _, e in vp2)
        vo = ((vx, tot_vp // index),) if (has_var and tot_vp >= index) else ()
        vi = ((vx, tot_vp % index),) if (has_var and tot_vp % index) else ()
        ans_tex, _ = _fmt_rad_term(c1 * c2 * out_i, index, rem_i, vars_out=vo, vars_in=vi)
        max_rad = a * b
        sub = "rad_mul_monomial"
    elif frac < 0.7 or hi_idx or has_var:
        c1 = rng.choice([1, 2, 3])
        c2 = rng.choice([1, 2, 3, 4])
        c3 = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        r_base = rng.choice([2, 3, 5, 6] if index == 2 else [2, 3, 4, 5])
        b1 = rng.choice([2, 3, 5, 6] if index == 2 else [2, 3, 4])
        b2 = rng.choice([v for v in ([2, 3, 5, 7, 10] if index == 2 else [2, 3, 4, 5]) if v != b1])
        vp0 = ((vx, 1),) if has_var else ()
        vp1 = ((vx, 2),) if has_var else ()
        vp2 = ((vx, 1),) if has_var else ()
        f_t, f_p = _fmt_rad_term(c1, index, r_base, vars_in=vp0)
        b1_t, b1_p = _fmt_rad_term(c2, index, b1, vars_in=vp1)
        b2_t, b2_p = _fmt_rad_term(c3, index, b2, vars_in=vp2)
        in_t, in_p = _join_signed_terms([(b1_t, b1_p), (b2_t, b2_p)])
        p_tex = rf"{f_t}\left({in_t}\right)"
        p_txt = f"{f_p}({in_p})"
        out1, rem1 = _extract_nth_power(r_base * b1, index)
        out2, rem2 = _extract_nth_power(r_base * b2, index)
        if has_var:
            # vp0 + vp1 = 3; vp0 + vp2 = 2
            vo1, vi1 = ((vx, 3 // index),), (((vx, 3 % index),) if 3 % index else ())
            vo2, vi2 = (((vx, 2 // index),) if 2 >= index else ()), (((vx, 2 % index),) if 2 % index else ())
        else:
            vo1 = vi1 = vo2 = vi2 = ()
        if rem1 == rem2 and vo1 == vo2 and vi1 == vi2:
            ans_tex, _ = _fmt_rad_term(c1 * c2 * out1 + c1 * c3 * out2, index, rem1, vars_out=vo1, vars_in=vi1)
        else:
            ans_tex, _ = _join_signed_terms([
                _fmt_rad_term(c1 * c2 * out1, index, rem1, vars_out=vo1, vars_in=vi1),
                _fmt_rad_term(c1 * c3 * out2, index, rem2, vars_out=vo2, vars_in=vi2),
            ])
        max_rad = max(r_base * b1, r_base * b2)
        sub = "rad_mul_distributive"
    else:
        r = rng.choice([2, 3, 5, 6, 7])
        if rng.choice([True, False]):
            # Binomial square: (a +/- b sqrt(r))^2
            a = rng.choice([1, 2, 3, 4, 5])
            b = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
            in_t, in_p = _join_signed_terms([(str(a), str(a)), _fmt_rad_term(b, 2, r)])
            p_tex = rf"\left({in_t}\right)^{{2}}"
            p_txt = f"({in_p})^2"
            rat_part = a * a + b * b * r
            rad_part = 2 * a * b
            ans_tex, _ = _join_signed_terms([(str(rat_part), str(rat_part)), _fmt_rad_term(rad_part, 2, r)])
            traps.append(TRAP_BINOMIAL_SQUARE_DROP_MIDDLE)
            max_rad = (b * b) * r + a * a
            sub = "rad_mul_binomial_square"
        else:
            # FOIL: (a + b sqrt(r))(c + d sqrt(r))
            a = rng.choice([1, 2, 3, 4, 5])
            b = rng.choice([-3, -2, -1, 1, 2, 3])
            c = rng.choice([1, 2, 3, 4, 5])
            d = rng.choice([-3, -2, -1, 1, 2, 3])
            t1, p1 = _join_signed_terms([(str(a), str(a)), _fmt_rad_term(b, 2, r)])
            t2, p2 = _join_signed_terms([(str(c), str(c)), _fmt_rad_term(d, 2, r)])
            p_tex = rf"\left({t1}\right)\left({t2}\right)"
            p_txt = f"({p1})({p2})"
            rat_part = a * c + b * d * r
            rad_part = a * d + b * c
            ans_tex, _ = _join_signed_terms([(str(rat_part), str(rat_part)), _fmt_rad_term(rad_part, 2, r)])
            max_rad = max(abs(rat_part), abs(rad_part) * r)
            sub = "rad_mul_binomial_foil"

    prefix = "Simplify (assume variables are positive):" if has_var else "Simplify:"
    concepts: list[NodeSpec] = [("concept:multiply_radicals", "radicals", 2.8 + (0.7 if "binomial" in sub else 0.0), 4)]
    if hi_idx:
        concepts.append(("concept:higher_index_extraction", "higher_index_roots", 2.2, 5))
    ops: list[NodeSpec] = [op_radical_simplify(max(2, max_rad), index=index)]
    if sub == "rad_mul_distributive":
        ops.append(op_combine_like_terms(2, max(2, max_rad)))
    elif sub in ("rad_mul_binomial_square", "rad_mul_binomial_foil"):
        ops.append(op_combine_like_terms(4, max(2, max_rad)))
    builder.add_step(
        concepts=concepts,
        traps=traps,
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="rad_multiply_monomial_and_binomial",
        prompt_latex=rf"\text{{{prefix} }} {p_tex}",
        prompt_text=f"{prefix} {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"index": index, "sub": sub, "max_rad": max_rad, "has_var": has_var},
        sub_form=sub,
        context_id=sub,
    )


def _gen_rad_divide_and_rationalize(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    has_var = "mod_variable_radicand" in modifiers
    hi_idx = "mod_higher_index_radical" in modifiers
    index = 3 if hi_idx else 2
    vx = pick_var(rng, settings)

    concepts: list[NodeSpec] = [("concept:divide_rationalize_radical", "radicals", 2.8, 4)]
    ops: list[NodeSpec] = []

    if frac < 0.35:
        b = rng.choice([2, 3, 5, 6, 7] if index == 2 else [2, 3, 5])
        m = rng.choice([2, 3, 5, 6, 7, 8, 10] if index == 2 else [2, 3, 4, 5, 8])
        c2 = rng.choice([1, 2, 3, 4])
        c1 = c2 * rng.choice([2, 3, 4, 5])
        vp_d = ((vx, 1),) if has_var else ()
        vp_n = ((vx, 1 + index),) if has_var else ()
        nt, np = _fmt_rad_term(c1, index, m * b, vars_in=vp_n)
        dt, dp = _fmt_rad_term(c2, index, b, vars_in=vp_d)
        p_tex = rf"\frac{{{nt}}}{{{dt}}}"
        p_txt = f"({np})/({dp})"
        out_m, rem_m = _extract_nth_power(m, index)
        vo = ((vx, 1),) if has_var else ()
        ans_tex, _ = _fmt_rad_term((c1 // c2) * out_m, index, rem_m, vars_out=vo)
        ops.append(op_radical_simplify(m * b, index=index))
        sub = "rad_div_exact_quotient"
    elif frac < 0.7 or hi_idx or has_var:
        p = rng.choice([2, 3, 5, 7] if index == 2 else [2, 3, 5])
        k = 1 if index == 2 else rng.choice([1, 2])
        d_coef = rng.choice([1, 2, 3])
        c = rng.choice([2, 3, 4, 5, 6, 7, 8, 9, 10, 12])
        if has_var:
            r_v = rng.randint(1, index - 1)
            m_v = rng.randint(0, 2)
            nt, np = _fmt_rad_term(c, index, 1, vars_out=((vx, m_v),) if m_v else ())
            dt, dp = _fmt_rad_term(d_coef, index, p ** k, vars_in=((vx, r_v),))
            p_tex = rf"\frac{{{nt}}}{{{dt}}}"
            p_txt = f"({np})/({dp})"
            # Multiply top/bottom by root_index(p^(index-k) * x^(index-r_v))
            den_int = d_coef * p
            g = math.gcd(c, den_int)
            nc, dc = c // g, den_int // g
            rad_mul_n = p ** (index - k)
            rad_mul_v = index - r_v
            top_v_out = ((vx, m_v - 1),) if m_v >= 1 else ()
            if m_v == 0:
                dc_t = f"{dc} {vx}" if dc > 1 else vx
                top_t, _ = _fmt_rad_term(nc, index, rad_mul_n, vars_in=((vx, rad_mul_v),))
                ans_tex = rf"\frac{{{top_t}}}{{{dc_t}}}"
            else:
                top_t, _ = _fmt_rad_term(nc, index, rad_mul_n, vars_out=top_v_out, vars_in=((vx, rad_mul_v),))
                ans_tex = top_t if dc == 1 else rf"\frac{{{top_t}}}{{{dc}}}"
        else:
            p_tex = rf"\frac{{{c}}}{{{_fmt_rad_term(d_coef, index, p ** k)[0]}}}"
            p_txt = f"{c}/({_fmt_rad_term(d_coef, index, p ** k)[1]})"
            den_int = d_coef * p
            g = math.gcd(c, den_int)
            nc, dc = c // g, den_int // g
            top_t, _ = _fmt_rad_term(nc, index, p ** (index - k))
            ans_tex = top_t if dc == 1 else rf"\frac{{{top_t}}}{{{dc}}}"
        concepts.append(("concept:rationalize_monomial", "rationalize_denominator", 2.6, 4))
        if hi_idx:
            concepts.append(("concept:higher_index_extraction", "higher_index_roots", 2.2, 5))
        ops.append(op_radical_simplify(p ** index, index=index, rationalize=True))
        sub = "rad_div_rationalize_monomial"
    else:
        r = rng.choice([2, 3, 5, 6, 7])
        a = rng.choice([1, 2, 3, 4, 5])
        b = rng.choice([-2, -1, 1, 2])
        while a * a == b * b * r:
            a += 1
        den_val = a * a - b * b * r
        sign_d = 1 if den_val > 0 else -1
        den_abs = abs(den_val)
        if rng.choice([True, False]):
            u = rng.choice([1, 2, 3, 4, 5, 6])
            v = 0
            num_t, num_p = str(u), str(u)
            n_terms = 1
        else:
            u = rng.choice([1, 2, 3, 4])
            v = rng.choice([-2, -1, 1, 2])
            num_t, num_p = _join_signed_terms([(str(u), str(u)), _fmt_rad_term(v, 2, r)])
            n_terms = 2
        den_t, den_p = _join_signed_terms([(str(a), str(a)), _fmt_rad_term(b, 2, r)])
        p_tex = rf"\frac{{{num_t}}}{{{den_t}}}"
        p_txt = f"({num_p})/({den_p})"
        # (u + v sqrt(r)) * (a - b sqrt(r)) = (ua - vbr) + (va - ub) sqrt(r)
        r_num = (u * a - v * b * r) * sign_d
        s_num = (v * a - u * b) * sign_d
        g = math.gcd(math.gcd(abs(r_num), abs(s_num)), den_abs)
        r_num //= g
        s_num //= g
        dc = den_abs // g
        top_t, _ = _join_signed_terms([(str(r_num), str(r_num)), _fmt_rad_term(s_num, 2, r)])
        ans_tex = top_t if dc == 1 else rf"\frac{{{top_t}}}{{{dc}}}"
        concepts.append(("concept:rationalize_conjugate", "rationalize_denominator", 3.6, 4))
        ops.append(op_rationalize_conjugate(a, b, r, num_terms=n_terms))
        sub = "rad_div_conjugate"

    prefix = "Rationalize and simplify (assume variables are positive):" if has_var else "Simplify (rationalize denominators):"
    builder.add_step(concepts=concepts, operations=ops)
    return QuestionInstance(
        archetype_id="rad_divide_and_rationalize",
        prompt_latex=rf"\text{{{prefix} }} {p_tex}",
        prompt_text=f"{prefix} {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"index": index, "sub": sub, "has_var": has_var},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Group D — Radical & Rational-Exponent Equations (3 Archetypes)
# ---------------------------------------------------------------------------


def _gen_eq_solve_single_radical(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    hi_idx = "mod_higher_index_radical" in modifiers
    index = 3 if hi_idx else 2
    vx = pick_var(rng, settings)
    traps: list[NodeSpec] = []
    concepts: list[NodeSpec] = [("concept:solve_single_radical", "radical_equations", 2.8, 4)]
    if hi_idx:
        concepts.append(("concept:odd_root_powering", "higher_index_roots", 2.0, 5))

    if frac < 0.35:
        a = rng.choice([1, 2, 3])
        x_star = rng.randint(-4, 8)
        m = rng.randint(2, 6) if index == 2 else rng.choice([-3, -2, 2, 3])
        b = (m ** index) - a * x_star
        in_t, in_p = _fmt_linear_expr(a, b, vx)
        d = rng.choice([-4, -3, -2, 0, 2, 3, 4])
        rhs = m + d
        root_t = fmt_nth_root_tex(index, in_t)
        root_p = fmt_nth_root_plain(index, in_p)
        if d == 0:
            eq_t, eq_p = f"{root_t} = {rhs}", f"{root_p} = {rhs}"
        else:
            s_d = f"+ {d}" if d > 0 else f"- {-d}"
            eq_t, eq_p = f"{root_t} {s_d} = {rhs}", f"{root_p} {s_d} = {rhs}"
        cands = [sp.Integer(x_star)]
        ans_tex = _fmt_roots_list(vx, [sp.Integer(x_star)])
        ops: list[NodeSpec] = [op_isolate_and_power(index, m)]
        sub = "rad_eq_linear_basic"
    elif frac < 0.7:
        if index == 2 and rng.random() < 0.25:
            # Principal root negative RHS trap -> No solution
            a = rng.choice([1, 2, 3])
            b = rng.randint(-5, 9)
            d = rng.randint(3, 9)
            c = d - rng.randint(1, 5)
            in_t, in_p = _fmt_linear_expr(a, b, vx)
            eq_t = rf"{fmt_nth_root_tex(2, in_t)} + {d} = {c}"
            eq_p = f"{fmt_nth_root_plain(2, in_p)} + {d} = {c}"
            r_alg = sp.Rational((c - d) ** 2 - b, a)
            cands = [r_alg]
            ans_tex = r"\text{No solution}"
            traps.append(TRAP_PRINCIPAL_ROOT_NEGATIVE_RHS)
            ops = [op_isolate_and_power(2, c - d), op_domain_check_candidates(1, 2)]
            sub = "rad_eq_no_solution_neg_rhs"
        elif index == 2 and rng.random() < 0.4:
            # sqrt(a1 x + b1) = sqrt(a2 x + b2)
            a1 = rng.choice([2, 3, 4, 5])
            a2 = rng.choice([v for v in (1, 2, 3, 4) if v != a1])
            x_star = rng.randint(-2, 7)
            val = rng.randint(4, 24)
            while val - a1 * x_star == 0:
                val += 1
            b1 = val - a1 * x_star
            b2 = val - a2 * x_star
            t1, p1 = _fmt_linear_expr(a1, b1, vx)
            t2, p2 = _fmt_linear_expr(a2, b2, vx)
            eq_t = rf"\sqrt{{{t1}}} = \sqrt{{{t2}}}"
            eq_p = f"sqrt({p1}) = sqrt({p2})"
            cands = [sp.Integer(x_star)]
            ans_tex = _fmt_roots_list(vx, [sp.Integer(x_star)])
            ops = [op_isolate_and_power(2, int(math.sqrt(val))), op_domain_check_candidates(1, 2)]
            sub = "rad_eq_both_sides_sqrt"
        else:
            k = rng.choice([2, 3, 4])
            a = rng.choice([1, 2, 3, 4])
            x_star = rng.randint(-5, 9)
            m = rng.randint(2, 7) if index == 2 else rng.choice([-4, -3, -2, 2, 3, 4])
            b = (m ** index) - a * x_star
            d = rng.choice([-7, -5, -3, 2, 4, 6, 8])
            c = k * m + d
            in_t, in_p = _fmt_linear_expr(a, b, vx)
            s_d = f"+ {d}" if d > 0 else f"- {-d}"
            eq_t = rf"{k} {fmt_nth_root_tex(index, in_t)} {s_d} = {c}"
            eq_p = f"{k}*{fmt_nth_root_plain(index, in_p)} {s_d} = {c}"
            cands = [sp.Integer(x_star)]
            ans_tex = _fmt_roots_list(vx, [sp.Integer(x_star)])
            ops = [op_isolate_and_power(index, m), op_domain_check_candidates(1, index)]
            sub = "rad_eq_multi_step_linear"
    else:
        if index == 2:
            # Construct sqrt(a x + b) = x + c with 1 valid root r_v and 1 extraneous root r_e!
            c = rng.randint(-4, 5)
            r_v = rng.randint(max(1, -c + 1), max(6, -c + 6))
            r_e = rng.randint(-c - 6, -c - 1)
            a = r_v + r_e + 2 * c
            b = c * c - r_v * r_e
            if a == 0:
                r_v += 1
                a = r_v + r_e + 2 * c
                b = c * c - r_v * r_e
            lhs_in_t, lhs_in_p = _fmt_linear_expr(a, b, vx)
            rhs_t, rhs_p = _fmt_linear_expr(1, c, vx)
            eq_t = rf"\sqrt{{{lhs_in_t}}} = {rhs_t}"
            eq_p = f"sqrt({lhs_in_p}) = {rhs_p}"
            cands = [sp.Integer(r_v), sp.Integer(r_e)]
            ans_tex = _fmt_roots_list(vx, [sp.Integer(r_v)])
            concepts.append(("concept:quad_after_squaring", "quadratics", 2.0, 4))
            traps.append(TRAP_EXTRANEOUS_DOMAIN_ROOT)
            ops = [
                op_isolate_and_power(2, r_v + c, expand_binomial_rhs=True),
                op_domain_check_candidates(2, 2),
            ]
            sub = "rad_eq_extraneous_quadratic"
        else:
            k = rng.choice([2, 3, -2, -3])
            a = rng.choice([2, 3, 4, 5])
            m = rng.choice([-4, -3, -2, 2, 3, 4])
            x_num = rng.randint(-12, 14)
            b = (m ** 3) - x_num
            # Solve a*x + b = m^3 -> rational root x_num/a if a*x + b has coeff a:
            x_star_r = sp.Rational(m ** 3 - b, a)
            d = rng.choice([-9, -6, -4, 3, 5, 7, 11])
            c = k * m + d
            in_t, in_p = _fmt_linear_expr(a, b, vx)
            s_d = f"+ {d}" if d > 0 else f"- {-d}"
            eq_t = rf"{k} \sqrt[3]{{{in_t}}} {s_d} = {c}"
            eq_p = f"{k}*root(3, {in_p}) {s_d} = {c}"
            cands = [x_star_r]
            ans_tex = _fmt_roots_list(vx, [x_star_r])
            ops = [op_isolate_and_power(3, m), op_domain_check_candidates(1, 3)]
            sub = "rad_eq_cube_signed_rational"

    builder.add_step(concepts=concepts, traps=traps, operations=ops)
    return QuestionInstance(
        archetype_id="eq_solve_single_radical",
        prompt_latex=rf"\text{{Solve for }} {vx}\text{{: }} {eq_t}",
        prompt_text=f"Solve for {vx}: {eq_p}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "index": index,
            "sub": sub,
            "algebraic_candidates": [str(r) for r in cands],
        },
        sub_form=sub,
        context_id=sub,
    )


def _gen_eq_solve_two_radicals(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)
    vx = pick_var(rng, settings)

    if frac < 0.35:
        u = rng.randint(1, 3)
        w = u + rng.choice([1, 2])
        mode = "diff"
    elif frac < 0.7:
        u = rng.randint(2, 5)
        w = u + rng.choice([1, 2, 3])
        mode = rng.choice(["diff", "rhs_plus"])
    else:
        u = rng.randint(2, 6)
        w = u + rng.choice([2, 3, 4])
        mode = rng.choice(["sum", "diff"])

    x_star = rng.randint(-4, 10)
    a = w * w - x_star
    b = u * u - x_star
    t_a, p_a = _fmt_linear_expr(1, a, vx)
    t_b, p_b = _fmt_linear_expr(1, b, vx)

    if mode == "diff":
        c = w - u
        eq_t = rf"\sqrt{{{t_a}}} - \sqrt{{{t_b}}} = {c}"
        eq_p = f"sqrt({p_a}) - sqrt({p_b}) = {c}"
        sub = "two_rad_diff"
    elif mode == "rhs_plus":
        c = w - u
        eq_t = rf"\sqrt{{{t_a}}} = \sqrt{{{t_b}}} + {c}"
        eq_p = f"sqrt({p_a}) = sqrt({p_b}) + {c}"
        sub = "two_rad_rhs_plus"
    else:
        c = w + u
        eq_t = rf"\sqrt{{{t_a}}} + \sqrt{{{t_b}}} = {c}"
        eq_p = f"sqrt({p_a}) + sqrt({p_b}) = {c}"
        sub = "two_rad_sum"

    # Unique algebraic root after isolating & squaring twice:
    # (a - b - c^2)^2 = 4 c^2 (x + b)
    r_unique = sp.Rational((a - b - c * c) ** 2, 4 * c * c) - sp.Integer(b)
    assert r_unique == x_star

    builder.add_step(
        concepts=[
            ("concept:isolate_one_radical", "two_radical_squaring", 3.6, 5),
            ("concept:double_squaring", "radical_equations", 2.2, 4),
        ],
        traps=[TRAP_EXTRANEOUS_DOMAIN_ROOT],
        operations=[op_isolate_and_power(2, c, expand_binomial_rhs=True)],
    )
    builder.add_step(
        concepts=[("concept:verify_domain", "radical_equations", 1.8, 4)],
        operations=[op_domain_check_candidates(1, 2)],
    )
    return QuestionInstance(
        archetype_id="eq_solve_two_radicals",
        prompt_latex=rf"\text{{Solve for }} {vx}\text{{: }} {eq_t}",
        prompt_text=f"Solve for {vx}: {eq_p}",
        answer_latex=_fmt_roots_list(vx, [sp.Integer(x_star)]),
        graph=builder.build(),
        modifiers=(),
        knobs={
            "sub": sub,
            "c": c,
            "algebraic_candidates": [str(x_star)],
        },
        sub_form=sub,
        context_id=sub,
    )


def _gen_eq_solve_rational_exponent(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)
    neg_on = "mod_negative_exponents" in modifiers
    vx = pick_var(rng, settings)
    traps: list[NodeSpec] = [TRAP_NEGATIVE_EXPONENT_SIGN] if neg_on else []

    if neg_on:
        q = rng.choice([2, 3])
        m = rng.randint(2, 5)
        a = rng.choice([1, 2, 3]) if frac >= 0.4 else 1
        x_star = rng.randint(-3, 7)
        b = (m ** q) - a * x_star
        in_t, in_p = _fmt_linear_expr(a, b, vx)
        exp_t = _fmt_frac_tex(-1, q)
        exp_p = _fmt_frac_plain(-1, q)
        eq_t = rf"({in_t})^{{{exp_t}}} = \frac{{1}}{{{m}}}"
        eq_p = f"({in_p})^({exp_p}) = 1/{m}"
        cands = [sp.Integer(x_star)]
        ans_tex = _fmt_roots_list(vx, cands)
        ops: list[NodeSpec] = [op_isolate_and_power(q, m), op_domain_check_candidates(1, q)]
        sub = f"rat_exp_eq_neg_q{q}"
    elif frac < 0.35:
        q = rng.choice([2, 3])
        m = rng.randint(2, 6) if q == 2 else rng.choice([-3, -2, 2, 3])
        b = rng.randint(-8, 8)
        x_star = (m ** q) - b
        in_t, in_p = _fmt_linear_expr(1, b, vx)
        eq_t = rf"({in_t})^{{{_fmt_frac_tex(1, q)}}} = {m}"
        eq_p = f"({in_p})^({_fmt_frac_plain(1, q)}) = {m}"
        cands = [sp.Integer(x_star)]
        ans_tex = _fmt_roots_list(vx, cands)
        ops = [op_isolate_and_power(q, m)]
        sub = "rat_exp_eq_unit"
    elif frac < 0.7:
        p, q = rng.choice([(3, 2), (3, 4)])
        k = rng.choice([1, 2, 3])
        a = rng.choice([1, 2, 3])
        m = rng.randint(2, 5 if q == 2 else 3)
        x_num = m ** q
        b = rng.randint(-7, 7)
        x_star = sp.Rational(x_num - b, a)
        d = rng.choice([-8, -5, -2, 3, 6, 9])
        rhs = k * (m ** p) + d
        in_t, in_p = _fmt_linear_expr(a, b, vx)
        k_t = "" if k == 1 else f"{k}"
        s_d = f"+ {d}" if d > 0 else f"- {-d}"
        eq_t = rf"{k_t}({in_t})^{{{_fmt_frac_tex(p, q)}}} {s_d} = {rhs}"
        eq_p = f"{k_t}({in_p})^({_fmt_frac_plain(p, q)}) {s_d} = {rhs}"
        cands = [x_star]
        ans_tex = _fmt_roots_list(vx, cands)
        ops = [op_isolate_and_power(q, m), op_domain_check_candidates(1, q)]
        sub = "rat_exp_eq_odd_num"
    else:
        if rng.random() < 0.7:
            # Two-branch even numerator p=2, q=3 -> +/- m^3!
            k = rng.choice([1, 2, 3])
            a = rng.choice([1, 2, 3])
            m = rng.choice([2, 3, 4])
            b = rng.randint(-6, 6)
            d = rng.choice([-9, -4, 3, 7, 11])
            rhs = k * (m * m) + d
            r1 = sp.Rational(m ** 3 - b, a)
            r2 = sp.Rational(-(m ** 3) - b, a)
            in_t, in_p = _fmt_linear_expr(a, b, vx)
            k_t = "" if k == 1 else f"{k}"
            s_d = f"+ {d}" if d > 0 else f"- {-d}"
            eq_t = rf"{k_t}({in_t})^{{\frac{{2}}{{3}}}} {s_d} = {rhs}"
            eq_p = f"{k_t}({in_p})^(2/3) {s_d} = {rhs}"
            cands = [r1, r2]
            ans_tex = _fmt_roots_list(vx, cands)
            traps.append(TRAP_EVEN_NUMERATOR_TWO_BRANCHES)
            ops = [op_isolate_and_power(3, m), op_domain_check_candidates(2, 3)]
            sub = "rat_exp_eq_two_branch_2_3"
        else:
            # Negative isolated RHS with even denominator -> No solution
            a = rng.choice([1, 2, 3])
            b = rng.randint(-6, 6)
            d = rng.randint(5, 12)
            rhs = d - rng.randint(2, 6)
            in_t, in_p = _fmt_linear_expr(a, b, vx)
            eq_t = rf"({in_t})^{{\frac{{3}}{{2}}}} + {d} = {rhs}"
            eq_p = f"({in_p})^(3/2) + {d} = {rhs}"
            cands = [sp.Integer(0)]
            ans_tex = r"\text{No solution}"
            traps.append(TRAP_PRINCIPAL_ROOT_NEGATIVE_RHS)
            ops = [op_isolate_and_power(2, rhs - d), op_domain_check_candidates(1, 2)]
            sub = "rat_exp_eq_no_solution"

    builder.add_step(
        concepts=[("concept:solve_rational_exponent_eq", "rational_exponents", 3.6 + (0.6 if neg_on else 0.0), 5)],
        traps=traps,
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="eq_solve_rational_exponent",
        prompt_latex=rf"\text{{Solve for }} {vx}\text{{: }} {eq_t}",
        prompt_text=f"Solve for {vx}: {eq_p}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={
            "sub": sub,
            "neg": neg_on,
            "algebraic_candidates": [str(r) for r in cands],
        },
        sub_form=sub,
        context_id=f"{sub}_{int(neg_on)}",
    )


# ---------------------------------------------------------------------------
# Group E — Radical Functions & Graphing (2 Archetypes)
# ---------------------------------------------------------------------------


def _gen_fn_radical_domain_and_range(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)
    hi_idx = "mod_higher_index_radical" in modifiers
    index = rng.choice([3, 4]) if hi_idx else 2
    traps: list[NodeSpec] = []

    if frac < 0.35:
        a = rng.choice([1, 2, 3])
        b = 1
        h = rng.randint(-6, 6)
        k = rng.randint(-4, 4)
        sub = f"dom_rng_basic_idx{index}"
    elif frac < 0.7:
        a = rng.choice([-3, -2, -1, 1, 2, 3])
        b = 1
        h = rng.randint(-8, 8)
        k = rng.choice([v for v in range(-8, 9) if v != 0])
        sub = f"dom_rng_reflected_idx{index}"
    else:
        a = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        b = rng.choice([-3, -2, -1, 2, 3])
        h = rng.randint(-6, 6)
        k = rng.randint(-8, 8)
        sub = f"dom_rng_horiz_scale_idx{index}"

    body_t, body_p = _fmt_radical_fn_expr(a, b, h, k, index=index)
    if index % 2 == 1:
        dom_tex, rng_tex = r"(-\infty, \infty)", r"(-\infty, \infty)"
        traps.append(TRAP_ODD_ROOT_FALSE_RESTRICTION)
    else:
        dom_tex = rf"[{h}, \infty)" if b > 0 else rf"(-\infty, {h}]"
        rng_tex = rf"[{k}, \infty)" if a > 0 else rf"(-\infty, {k}]"
    ans_tex = rf"\text{{Domain: }} {dom_tex}\text{{; Range: }} {rng_tex}"

    concepts: list[NodeSpec] = [("concept:radical_domain_range", "radical_functions", 3.2 + (0.6 if b < 0 else 0.0), 5)]
    if hi_idx:
        concepts.append(("concept:even_vs_odd_domain", "higher_index_roots", 2.0, 5))
    ops: list[NodeSpec] = [
        op_rearrange_standard_form(
            moved_terms=1 + (1 if h != 0 else 0) + (1 if k != 0 else 0) + (1 if abs(b) > 1 or b < 0 else 0),
            max_coeff=max(abs(a), abs(b), abs(b * h), abs(k), 1),
        )
    ]
    if abs(b) > 1 or b < 0:
        ops.append(op_domain_check_candidates(2 if b < 0 else 1, index=index))
    builder.add_step(
        concepts=concepts,
        traps=traps,
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="fn_radical_domain_and_range",
        prompt_latex=rf"\text{{Find the domain and range of }} f(x) = {body_t}",
        prompt_text=f"Find the domain and range of f(x) = {body_p}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": b, "h": h, "k": k, "index": index},
        sub_form=sub,
        context_id=sub,
    )


def _gen_fn_graph_radical_function(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)

    hi_idx = "mod_higher_index_radical" in modifiers
    index = 3 if hi_idx else 2

    if hi_idx:
        for _ in range(80):
            if frac < 0.35:
                a, b = 1, 1
                if rng.choice([True, False]):
                    h, k = rng.choice([v for v in range(-5, 6) if v != 0]), 0
                else:
                    h, k = 0, rng.choice([v for v in range(-5, 6) if v != 0])
                sub = "graph_cbrt_single_shift"
            elif frac < 0.7:
                a = rng.choice([-1, 1, 2])
                b = 1
                h = rng.choice([v for v in range(-4, 5) if v != 0])
                k = rng.choice([v for v in range(-4, 5) if v != 0])
                sub = "graph_cbrt_two_shifts"
            else:
                a = rng.choice([-3, -2, -1, 2, 3])
                b = rng.choice([-1, 1])
                h = rng.randint(-4, 4)
                k = rng.randint(-4, 4)
                sub = "graph_cbrt_stretch_reflect"

            p_lo = (h - b, k - a)
            p_hi = (h + b, k + a)
            pts = [p_lo, (h, k), p_hi]
            if all(-10 <= px <= 10 and -10 <= py <= 10 for px, py in pts):
                extra_p = (h + 8 * b, k + 2 * a)
                if -10 <= extra_p[0] <= 10 and -10 <= extra_p[1] <= 10:
                    pts.append(extra_p)
                break
        else:
            a, b, h, k = 1, 1, -1, 2
            p_lo, p_hi = (-2, 1), (0, 3)
            pts = [p_lo, (h, k), p_hi, (7, 4)]
            sub = "graph_cbrt_two_shifts"
        ans_tex = (
            rf"\text{{Inflection point }} ({h}, {k})\text{{; passes through }} "
            rf"({p_lo[0]}, {p_lo[1]}), ({p_hi[0]}, {p_hi[1]})"
        )
    else:
        for _ in range(80):
            if frac < 0.35:
                a, b = 1, 1
                if rng.choice([True, False]):
                    h, k = rng.choice([v for v in range(-5, 6) if v != 0]), 0
                else:
                    h, k = 0, rng.choice([v for v in range(-5, 6) if v != 0])
                sub = "graph_rad_single_shift"
            elif frac < 0.7:
                a = rng.choice([-1, 1, 2])
                b = 1
                h = rng.choice([v for v in range(-5, 5) if v != 0])
                k = rng.choice([v for v in range(-5, 6) if v != 0])
                sub = "graph_rad_two_shifts"
            else:
                a = rng.choice([-3, -2, -1, 2, 3])
                b = rng.choice([-1, 1])
                h = rng.randint(-5, 5)
                k = rng.randint(-5, 5)
                sub = "graph_rad_stretch_reflect"

            p1 = (h + b, k + a)
            p2 = (h + 4 * b, k + 2 * a)
            pts = [(h, k), p1, p2]
            if all(-10 <= px <= 10 and -10 <= py <= 10 for px, py in pts):
                break
        else:
            a, b, h, k = 1, 1, -2, 1
            p1, p2 = (-1, 2), (2, 3)
            pts = [(h, k), p1, p2]
            sub = "graph_rad_two_shifts"
        ans_tex = (
            rf"\text{{Endpoint }} ({h}, {k})\text{{; passes through }} "
            rf"({p1[0]}, {p1[1]}), ({p2[0]}, {p2[1]})"
        )

    body_t, body_p = _fmt_radical_fn_expr(a, b, h, k, index=index)
    js_expr = _fmt_js_radical_expr(a, b, h, k, index=index)
    extra_meta = build_function_graph_metadata([js_expr], points=[(float(px), float(py)) for px, py in pts])

    concepts: list[NodeSpec] = [
        ("concept:radical_transformations", "radical_functions", 3.2 + (0.6 if b < 0 else 0.0) + (0.4 if abs(a) > 1 else 0.0), 5),
    ]
    if hi_idx:
        concepts.append(("concept:higher_index_graph", "higher_index_roots", 2.0, 5))
    ops: list[NodeSpec] = [op_coord_delta_or_avg([h, k, a, b], mode="midpoint")]
    if sub in ("graph_rad_two_shifts", "graph_cbrt_two_shifts"):
        ops.append(op_rearrange_standard_form(moved_terms=2, max_coeff=max(abs(a), abs(h), abs(k), 1)))
    elif sub in ("graph_rad_stretch_reflect", "graph_cbrt_stretch_reflect"):
        ops.append(op_rearrange_standard_form(moved_terms=3, max_coeff=max(abs(a), abs(h), abs(k), 1)))
        ops.append(op_domain_check_candidates(2 if b < 0 else 1, index=index))
    builder.add_step(
        concepts=concepts,
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="fn_graph_radical_function",
        prompt_latex=rf"\text{{Graph the radical equation: }} y = {body_t}",
        prompt_text=f"Graph the radical equation: y = {body_p}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": b, "h": h, "k": k, "index": index, "guide_points": pts, "js_expr": js_expr},
        sub_form=sub,
        context_id=sub,
        extra_metadata=extra_meta,
    )


def _gen_rad_estimate_between_consecutive_integers(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=3)
    hi_idx = "mod_higher_index_radical" in modifiers
    index = rng.choice([3, 4]) if hi_idx else 2

    if index == 2:
        m = rng.randint(3, 7) if frac < 0.35 else (rng.randint(8, 15) if frac < 0.7 else rng.randint(16, 26))
        sub = "est_sqrt_bounds"
    elif index == 3:
        m = rng.randint(2, 4) if frac < 0.5 else rng.randint(4, 7)
        sub = "est_cbrt_bounds"
    else:
        m = rng.randint(2, 3) if frac < 0.5 else rng.randint(3, 5)
        sub = "est_fourth_root_bounds"

    lo_pow = m ** index
    hi_pow = (m + 1) ** index
    k = rng.randint(lo_pow + 1, hi_pow - 1)
    rt_tex = fmt_nth_root_tex(index, str(k))
    rt_txt = fmt_nth_root_plain(index, str(k))

    concepts: list[NodeSpec] = [
        ("concept:estimate_root_bounds", "perfect_squares_roots", 2.2 + (0.6 if frac >= 0.7 else 0.0), 3),
    ]
    if hi_idx:
        concepts.append(("concept:higher_index_bounds", "higher_index_roots", 2.0, 5))
    builder.add_step(
        concepts=concepts,
        operations=[op_power_root(index, k, skill="perfect_squares_roots")],
    )
    return QuestionInstance(
        archetype_id="rad_estimate_between_consecutive_integers",
        prompt_latex=rf"\text{{Estimate between two consecutive whole numbers: }} {rt_tex}",
        prompt_text=f"Estimate between two consecutive whole numbers: {rt_txt}",
        answer_latex=rf"{m} < {rt_tex} < {m + 1}",
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"index": index, "radicand": k, "m_lo": m, "m_hi": m + 1},
        sub_form=sub,
        context_id=sub,
    )


def _fmt_var_root_abs_answer(
    coeff_out: int,
    var_powers: list[tuple[str, int]],
    index: int,
) -> tuple[str, bool]:
    """Render exact real nth-root monomial using ``\\lvert...\\rvert`` only where required."""
    plain_parts: list[str] = []
    abs_parts: list[str] = []
    for var, exp in var_powers:
        atom = var if exp == 1 else f"{var}^{{{exp}}}"
        if index % 2 == 0 and exp % 2 == 1:
            abs_parts.append(atom)
        else:
            plain_parts.append(atom)

    c_str = "" if coeff_out == 1 else ("-" if coeff_out == -1 else str(coeff_out))
    body = c_str + " ".join(plain_parts)
    if abs_parts:
        abs_tex = rf"\lvert {' '.join(abs_parts)} \rvert"
        body = f"{body} {abs_tex}".strip() if body else abs_tex
        if body.startswith("- "):
            body = "-" + body[2:]
    return body or "1", bool(abs_parts)


def _gen_rad_simplify_variable_root_abs_value(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    hi_idx = "mod_higher_index_radical" in modifiers
    index = rng.choice([3, 4]) if hi_idx else 2
    vx, vy = pick_var_pair(rng, settings)

    neg_outer = False
    neg_radicand = False
    two_var = False
    c_base = 1

    if frac < 0.35:
        q = rng.randint(1, 5)
        v_in = [(vx, q * index)]
        v_out = [(vx, q)]
        if index == 3 and rng.random() < 0.35:
            neg_radicand = True
        sub = "var_root_single_var"
    elif frac < 0.7:
        c_base = rng.randint(2, 12 if index == 2 else (5 if index == 3 else 4))
        q = rng.randint(1, 4)
        v_in = [(vx, q * index)]
        v_out = [(vx, q)]
        if index % 2 == 1 and rng.random() < 0.5:
            neg_radicand = True
        elif rng.random() < 0.45:
            neg_outer = True
        sub = "var_root_coeff_single_var"
    else:
        two_var = True
        c_base = rng.randint(3, 14 if index == 2 else (5 if index == 3 else 4))
        p = rng.randint(1, 4)
        q = rng.randint(1, 4)
        # Ensure at least one odd power when index is even so absolute value shows up naturally.
        if index % 2 == 0 and p % 2 == 0 and q % 2 == 0:
            if rng.choice([True, False]):
                p -= 1
            else:
                q -= 1
        v_in = [(vx, p * index), (vy, q * index)]
        v_out = [(vx, p), (vy, q)]
        if index % 2 == 1 and rng.random() < 0.4:
            neg_radicand = True
        elif rng.random() < 0.4:
            neg_outer = True
        sub = "var_root_two_var"

    rad_num = c_base ** index
    in_terms: list[str] = []
    if c_base > 1:
        in_terms.append(str(-rad_num if neg_radicand else rad_num))
    elif neg_radicand:
        in_terms.append("-")
    for var, exp in v_in:
        in_terms.append(var if exp == 1 else f"{var}^{{{exp}}}")
    rad_in_tex = ("".join(in_terms[:2]) + " " + " ".join(in_terms[2:])).strip() if neg_radicand and c_base == 1 else " ".join(in_terms)
    rad_in_plain = " ".join(
        ([str(-rad_num if neg_radicand else rad_num)] if c_base > 1 else (["-"] if neg_radicand else []))
        + [f"{v}^{e}" if e > 1 else v for v, e in v_in]
    )
    prefix_sign = "-" if neg_outer else ""
    p_tex = f"{prefix_sign}{fmt_nth_root_tex(index, rad_in_tex)}"
    p_txt = f"{prefix_sign}{fmt_nth_root_plain(index, rad_in_plain)}"

    coeff_out = c_base
    if neg_radicand:
        coeff_out = -coeff_out
    if neg_outer:
        coeff_out = -coeff_out
    ans_tex, abs_req = _fmt_var_root_abs_answer(coeff_out, v_out, index)

    concepts: list[NodeSpec] = [
        ("concept:variable_root_abs_value", "absolute_value", 2.4 + (0.7 if two_var else 0.0), 4),
        ("concept:simplify_radical_var", "radicals", 1.6, 4),
    ]
    traps: list[NodeSpec] = [TRAP_EVEN_ROOT_ABS_VALUE] if index % 2 == 0 else []
    if hi_idx:
        concepts.append(("concept:higher_index_extraction", "higher_index_roots", 2.0, 5))
    ops: list[NodeSpec] = [op_radical_simplify(max(4, rad_num), index=index)]
    if two_var:
        ops.append(op_exponent_laws(2, 2, max(e for _v, e in v_in)))
    builder.add_step(concepts=concepts, traps=traps, operations=ops)
    return QuestionInstance(
        archetype_id="rad_simplify_variable_root_abs_value",
        prompt_latex=rf"\text{{Simplify (variables may represent any real number): }} {p_tex}",
        prompt_text=f"Simplify (variables may represent any real number): {p_txt}",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"abs_required": abs_req, "index": index, "sub": sub},
        sub_form=sub,
        context_id=sub,
    )


def _gen_eq_radical_application_word_problem(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    inverse = False

    if frac < 0.35:
        if rng.choice([True, False]):
            t_val = rng.randint(3, 12)
            h_val = 16 * t_val * t_val
            obj = rng.choice(["a pebble", "a wrench", "a sunglasses case", "a coin", "a pine cone", "a tennis ball"])
            place = rng.choice(["a bridge", "an observation tower", "a cliff ledge", "a balcony", "a canyon overlook"])
            p_tex = (
                rf"\text{{{obj.capitalize()} is dropped from {place} {h_val} feet above the ground. "
                rf"Using }} t = \frac{{\sqrt{{h}}}}{{4}}\text{{, find the exact fall time }} t\text{{ in seconds.}}"
            )
            p_txt = (
                f"{obj.capitalize()} is dropped from {place} {h_val} feet above the ground. "
                f"Using t = sqrt(h)/4, find the exact fall time t in seconds."
            )
            num_tex = str(t_val)
            ans_tex = rf"{t_val}\text{{ seconds}}"
            knobs: dict[str, Any] = {"formula": "free_fall", "h": h_val, "t": t_val, "expected_num_latex": num_tex, "expected_latex": ans_tex}
            ops: list[NodeSpec] = [op_power_root(2, h_val, skill="radicals")]
            sub, ctx_id = "wp_free_fall_forward", f"free_fall_fwd_{place}"
        else:
            if rng.random() < 0.55:
                s_val = rng.randint(6, 24)
                area = s_val * s_val
                num_tex = str(s_val)
            else:
                out_i = rng.randint(2, 10)
                rem_i = rng.choice([2, 3, 5, 6, 7])
                area = out_i * out_i * rem_i
                num_tex, _ = _fmt_rad_term(out_i, 2, rem_i)
            noun = rng.choice(["square patio", "square courtyard", "square garden plot", "square tiled floor", "square deck"])
            unit = rng.choice(["feet", "meters"])
            p_tex = (
                rf"\text{{A {noun} has an area of {area} square {unit}. "
                rf"Using }} s = \sqrt{{A}}\text{{, find its exact side length in {unit}.}}"
            )
            p_txt = f"A {noun} has an area of {area} square {unit}. Using s = sqrt(A), find its exact side length in {unit}."
            ans_tex = rf"{num_tex}\text{{ {unit}}}"
            knobs = {"formula": "square_area", "area": area, "expected_num_latex": num_tex, "expected_latex": ans_tex}
            ops = [op_radical_simplify(area, index=2)]
            sub, ctx_id = "wp_square_area", f"square_area_{noun}"
    elif frac < 0.7:
        if rng.choice([True, False]):
            inverse = True
            t_val = rng.randint(3, 11)
            h_val = 16 * t_val * t_val
            obj = rng.choice(["a dropped marble", "a falling acorn", "a water balloon", "a rubber ball", "a rescue flare"])
            place = rng.choice(["a lighthouse", "a stadium roof", "a fire tower", "a suspension bridge", "a mesa cliff"])
            p_tex = (
                rf"\text{{It takes {t_val} seconds for {obj} to fall from {place} to the ground. "
                rf"Using }} t = \frac{{\sqrt{{h}}}}{{4}}\text{{, find the height }} h\text{{ in feet.}}"
            )
            p_txt = (
                f"It takes {t_val} seconds for {obj} to fall from {place} to the ground. "
                f"Using t = sqrt(h)/4, find the height h in feet."
            )
            num_tex = str(h_val)
            ans_tex = rf"{h_val}\text{{ feet}}"
            knobs = {"formula": "free_fall", "h": h_val, "t": t_val, "expected_num_latex": num_tex, "expected_latex": ans_tex}
            ops = [op_isolate_and_power(2, 4 * t_val)]
            sub, ctx_id = "wp_free_fall_inverse", f"free_fall_inv_{place}"
        else:
            k_val = rng.randint(2, 8)
            d_val = 6 * k_val * k_val
            s_val = 12 * k_val
            veh = rng.choice(["a sedan", "a delivery van", "a pickup truck", "a hatchback", "a minivan"])
            road = rng.choice(["a wet highway", "an asphalt ramp", "a rural road", "a downtown avenue", "a test track"])
            p_tex = (
                rf"\text{{After sudden braking on {road}, {veh} leaves skid marks {d_val} feet long. "
                rf"Using }} s = \sqrt{{24 d}}\text{{, find its exact speed }} s\text{{ in mph.}}"
            )
            p_txt = (
                f"After sudden braking on {road}, {veh} leaves skid marks {d_val} feet long. "
                f"Using s = sqrt(24d), find its exact speed s in mph."
            )
            num_tex = str(s_val)
            ans_tex = rf"{s_val}\text{{ mph}}"
            knobs = {"formula": "skid_mark", "d": d_val, "s": s_val, "expected_num_latex": num_tex, "expected_latex": ans_tex}
            ops = [op_power_root(2, 24 * d_val, skill="radicals")]
            sub, ctx_id = "wp_skid_mark_forward", f"skid_fwd_{veh}"
    else:
        inverse = True
        if rng.choice([True, False]):
            k_val = rng.randint(3, 9)
            s_val = 12 * k_val
            d_val = 6 * k_val * k_val
            veh = rng.choice(["a patrol car", "a commuter bus", "a touring motorcycle", "a box truck", "a race car"])
            p_tex = (
                rf"\text{{Emergency braking by {veh} starts at {s_val} mph. "
                rf"Using }} s = \sqrt{{24 d}}\text{{, solve for the skid-mark length }} d\text{{ in feet.}}"
            )
            p_txt = (
                f"Emergency braking by {veh} starts at {s_val} mph. "
                f"Using s = sqrt(24d), solve for the skid-mark length d in feet."
            )
            num_tex = str(d_val)
            ans_tex = rf"{d_val}\text{{ feet}}"
            knobs = {"formula": "skid_mark", "d": d_val, "s": s_val, "expected_num_latex": num_tex, "expected_latex": ans_tex}
            ops = [op_isolate_and_power(2, s_val)]
            sub, ctx_id = "wp_skid_mark_inverse", f"skid_inv_{veh}"
        else:
            k_val = rng.randint(2, 10)
            d_val = 3 * k_val
            h_val = 6 * k_val * k_val
            obs = rng.choice(["a hiker", "a harbor lookout", "a lifeguard", "a surveyor", "a park ranger"])
            spot = rng.choice(["a coastal bluff", "a watchtower", "a rooftop deck", "a lighthouse rail", "a ridge peak"])
            p_tex = (
                rf"\text{{From {spot}, {obs} can see {d_val} miles to the horizon. "
                rf"Using }} d = \sqrt{{\frac{{3 h}}{{2}}}}\text{{, solve for the eye height }} h\text{{ in feet.}}"
            )
            p_txt = (
                f"From {spot}, {obs} can see {d_val} miles to the horizon. "
                f"Using d = sqrt(3h/2), solve for the eye height h in feet."
            )
            num_tex = str(h_val)
            ans_tex = rf"{h_val}\text{{ feet}}"
            knobs = {"formula": "horizon", "h": h_val, "d": d_val, "expected_num_latex": num_tex, "expected_latex": ans_tex}
            ops = [op_isolate_and_power(2, d_val)]
            sub, ctx_id = "wp_horizon_inverse", f"horizon_inv_{spot}"

    builder.add_step(
        concepts=[
            ("concept:model_radical_formula", "word_problem", 2.6 + (0.7 if inverse else 0.0), 4),
            ("concept:solve_single_radical", "radical_equations", 2.2, 4),
        ],
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="eq_radical_application_word_problem",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=(),
        knobs=knobs,
        sub_form=sub,
        context_id=ctx_id,
    )


def _gen_fn_evaluate_radical_function(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=5)
    hi_idx = "mod_higher_index_radical" in modifiers
    index = rng.choice([3, 4]) if hi_idx else 2
    fn_name = rng.choice(["f", "g", "h"])
    traps: list[NodeSpec] = []
    not_real = False

    if frac < 0.35:
        p = rng.randint(1, 4)
        x_val = rng.randint(-3, 8)
        m = rng.randint(2, 9) if index == 2 else (rng.choice([-4, -3, -2, 2, 3, 4]) if index == 3 else rng.choice([2, 3, 4]))
        rad_val = m ** index
        q = rad_val - p * x_val
        c_out, k_out = 1, 0
        ans_tex = str(m)
        sub = "fn_eval_exact_root"
    elif frac < 0.7:
        p = rng.randint(1, 5)
        x_val = rng.randint(-5, 9)
        if index % 2 == 0 and rng.random() < 0.35:
            not_real = True
            rad_val = -rng.randint(2, 25 if index == 2 else 30)
            q = rad_val - p * x_val
            c_out = rng.choice([-2, 1, 2])
            k_out = rng.choice([-4, -2, 0, 3, 5])
            ans_tex = r"\text{Not a real number}"
            traps.append(TRAP_EVEN_ROOT_NONREAL)
            sub = "fn_eval_not_real"
        else:
            m = rng.randint(2, 11) if index == 2 else (rng.choice([-5, -4, -3, -2, 2, 3, 4]) if index == 3 else rng.choice([2, 3, 4]))
            rad_val = m ** index
            q = rad_val - p * x_val
            c_out = rng.choice([-3, -2, 2, 3])
            k_out = rng.choice([-6, -4, -2, 2, 4, 6])
            ans_tex = str(c_out * m + k_out)
            sub = "fn_eval_shifted_exact"
    else:
        p = rng.choice([-3, -2, 2, 3, 4, 5])
        x_val = rng.randint(-6, 9)
        if index % 2 == 0 and rng.random() < 0.25:
            not_real = True
            rad_val = -rng.randint(5, 45)
            q = rad_val - p * x_val
            c_out = rng.choice([-3, -2, 2, 3])
            k_out = rng.choice([-5, -3, 2, 4, 7])
            ans_tex = r"\text{Not a real number}"
            traps.append(TRAP_EVEN_ROOT_NONREAL)
            sub = "fn_eval_not_real_hard"
        else:
            m = rng.randint(2, 5 if index == 2 else 3)
            rem = rng.choice(_nth_power_free_cores(index, 11 if index == 2 else 6))
            sign_r = -1 if (index == 3 and rng.random() < 0.45) else 1
            rad_val = sign_r * (m ** index) * rem
            q = rad_val - p * x_val
            c_out = rng.choice([-3, -2, 1, 2, 3])
            k_out = rng.choice([-6, -3, -2, 0, 2, 3, 5, 7])
            rt_out_t, _ = _fmt_rad_term(c_out * sign_r * m, index, rem)
            if k_out == 0:
                ans_tex = rt_out_t
            else:
                ans_tex = f"{rt_out_t} + {k_out}" if k_out > 0 else f"{rt_out_t} - {-k_out}"
            sub = "fn_eval_reducible_radical"

    in_t, in_p = _fmt_linear_expr(p, q, "x")
    root_t = fmt_nth_root_tex(index, in_t)
    root_p = fmt_nth_root_plain(index, in_p)
    coef_s = "" if c_out == 1 else ("-" if c_out == -1 else str(c_out))
    rhs_t = f"{coef_s}{root_t}"
    rhs_p = f"{coef_s}{root_p}"
    if k_out > 0:
        rhs_t = f"{rhs_t} + {k_out}"
        rhs_p = f"{rhs_p} + {k_out}"
    elif k_out < 0:
        rhs_t = f"{rhs_t} - {-k_out}"
        rhs_p = f"{rhs_p} - {-k_out}"

    concepts: list[NodeSpec] = [
        ("concept:evaluate_radical_function", "radical_functions", 2.4 + (0.7 if frac >= 0.7 else 0.0), 5),
    ]
    if hi_idx:
        concepts.append(("concept:higher_index_extraction", "higher_index_roots", 2.0, 5))
    if frac < 0.35:
        ops: list[NodeSpec] = [op_linear_root(p, q), op_power_root(index, max(4, abs(rad_val)), skill="radicals")]
    elif frac < 0.7:
        ops = [
            op_linear_root(p, q),
            op_power_root(index, max(4, abs(rad_val)), skill="radicals"),
            op_integer_arith([c_out, k_out], kind="add_sub"),
        ]
    else:
        ops = [
            op_linear_root(p, q),
            op_radical_simplify(max(4, abs(rad_val)), index=index),
            op_combine_like_terms(2, max(4, abs(c_out * k_out))),
        ]
    builder.add_step(concepts=concepts, traps=traps, operations=ops)
    return QuestionInstance(
        archetype_id="fn_evaluate_radical_function",
        prompt_latex=rf"\text{{For }} {fn_name}(x) = {rhs_t}\text{{, find }} {fn_name}({x_val}).",
        prompt_text=f"For {fn_name}(x) = {rhs_p}, find {fn_name}({x_val}).",
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"x_val": x_val, "index": index, "not_real": not_real, "sub": sub},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Group F — Coordinate Distance & Midpoint (2 Archetypes)
# ---------------------------------------------------------------------------


def _gen_coord_distance_two_points(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)

    if frac < 0.35:
        dx, dy = rng.choice([(3, 4), (4, 3), (5, 12), (6, 8), (8, 6), (8, 15)])
        sx, sy = rng.choice([(1, 1), (-1, 1), (1, -1)])
        x1 = rng.randint(-3, 5)
        y1 = rng.randint(-3, 5)
        x2 = x1 + sx * dx
        y2 = y1 + sy * dy
        dist_sq = dx * dx + dy * dy
        ans_tex = str(math.isqrt(dist_sq))
        p_tex = rf"\text{{Find the exact distance between }} ({x1}, {y1}) \text{{ and }} ({x2}, {y2})."
        p_txt = f"Find the exact distance between ({x1}, {y1}) and ({x2}, {y2})."
        coords = [x1, y1, x2, y2]
        p1_s, p2_s = (str(x1), str(y1)), (str(x2), str(y2))
        sub = "dist_pythag_integer"
    elif frac < 0.7:
        for _ in range(40):
            dx = rng.randint(2, 9)
            dy = rng.randint(2, 9)
            dist_sq = dx * dx + dy * dy
            out_i, rem_i = _extract_nth_power(dist_sq, 2)
            if out_i >= 2 and rem_i > 1:
                break
        else:
            dx, dy, dist_sq, out_i, rem_i = 2, 4, 20, 2, 5
        sx, sy = rng.choice([-1, 1]), rng.choice([-1, 1])
        x1 = rng.randint(-7, 6)
        y1 = rng.randint(-7, 6)
        x2 = x1 + sx * dx
        y2 = y1 + sy * dy
        ans_tex, _ = _fmt_rad_term(out_i, 2, rem_i)
        p_tex = rf"\text{{Find the exact distance between }} ({x1}, {y1}) \text{{ and }} ({x2}, {y2})."
        p_txt = f"Find the exact distance between ({x1}, {y1}) and ({x2}, {y2})."
        coords = [x1, y1, x2, y2]
        p1_s, p2_s = (str(x1), str(y1)), (str(x2), str(y2))
        sub = "dist_reducible_radical"
    else:
        r = rng.choice([2, 3, 5, 6, 7])
        c_x = rng.randint(-3, 3)
        a1 = rng.choice([-2, -1, 1, 2])
        a2 = a1 + rng.choice([2, 3, 4])
        dx_r = a2 - a1
        # Make dy = dx_r * sqrt(r) impossible with int dy; instead pick matching radical shifts (a1*sqrt(r), b1*sqrt(r))!
        b1 = rng.choice([-2, -1, 1, 2])
        b2 = b1 + rng.choice([1, 2, 3])
        db_r = b2 - b1
        def _fmt_shift_rad(base: int, k_r: int) -> tuple[str, str, str]:
            if k_r == 0:
                return str(base), str(base), str(base)
            rt, rp = _fmt_rad_term(k_r, 2, r)
            sym_s = f"({base}) + ({k_r}*sqrt({r}))"
            if base == 0:
                return rt, rp, f"{k_r}*sqrt({r})"
            if rt.startswith("-"):
                return f"{base} - {rt[1:]}", f"{base} - {rp[1:]}", sym_s
            return f"{base} + {rt}", f"{base} + {rp}", sym_s
        x1_t, x1_p, x1_s = _fmt_shift_rad(c_x, a1)
        x2_t, x2_p, x2_s = _fmt_shift_rad(c_x, a2)
        c_y = rng.randint(-3, 3)
        y1_t, y1_p, y1_s = _fmt_shift_rad(c_y, b1)
        y2_t, y2_p, y2_s = _fmt_shift_rad(c_y, b2)
        dist_sq = (dx_r * dx_r + db_r * db_r) * r
        out_i, rem_i = _extract_nth_power(dist_sq, 2)
        ans_tex, _ = _fmt_rad_term(out_i, 2, rem_i)
        p_tex = rf"\text{{Find the exact distance between }} ({x1_t}, {y1_t}) \text{{ and }} ({x2_t}, {y2_t})."
        p_txt = f"Find the exact distance between ({x1_p}, {y1_p}) and ({x2_p}, {y2_p})."
        coords = [c_x, c_y, a2 - a1, b2 - b1, r]
        p1_s, p2_s = (x1_s, y1_s), (x2_s, y2_s)
        sub = "dist_radical_coords"

    ops: list[NodeSpec] = [op_coord_delta_or_avg(coords, mode="distance")]
    if sub == "dist_pythag_integer":
        ops.append(op_power_root(2, dist_sq))
    elif sub == "dist_reducible_radical":
        ops.append(op_radical_simplify(max(2, dist_sq), index=2))
    else:
        ops.append(op_combine_like_terms(4, max(2, dist_sq)))
        ops.append(op_radical_simplify(max(2, dist_sq), index=2))
    builder.add_step(
        concepts=[("concept:distance_formula", "distance_midpoint", 2.8 + (0.9 if sub == "dist_radical_coords" else 0.0), 4)],
        operations=ops,
    )
    return QuestionInstance(
        archetype_id="coord_distance_two_points",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=(),
        knobs={"sub": sub, "p1": p1_s, "p2": p2_s, "dist_sq": dist_sq},
        sub_form=sub,
        context_id=sub,
    )


def _gen_coord_midpoint_and_endpoint(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=4)
    traps: list[NodeSpec] = [TRAP_SUBTRACT_INSTEAD_OF_AVERAGE_MIDPOINT]

    if frac < 0.35:
        x1 = rng.randint(-5, 7)
        y1 = rng.randint(-5, 7)
        x2 = x1 + 2 * rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        y2 = y1 + 2 * rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        mx, my = sp.Rational(x1 + x2, 2), sp.Rational(y1 + y2, 2)
        p_tex = rf"\text{{Find the midpoint of the segment joining }} ({x1}, {y1}) \text{{ and }} ({x2}, {y2})."
        p_txt = f"Find the midpoint of the segment joining ({x1}, {y1}) and ({x2}, {y2})."
        ans_tex = rf"\left({int(mx)}, {int(my)}\right)"
        sub = "midpoint_integer"
        coords = [x1, y1, x2, y2]
    elif frac < 0.7:
        x1 = rng.randint(-10, 9)
        y1 = rng.randint(-10, 9)
        x2 = x1 + rng.choice([-9, -7, -5, -3, -1, 1, 3, 5, 7, 9])
        y2 = y1 + rng.choice([-8, -5, -3, -1, 1, 3, 5, 8])
        mx, my = sp.Rational(x1 + x2, 2), sp.Rational(y1 + y2, 2)
        p_tex = rf"\text{{Find the midpoint of the segment joining }} ({x1}, {y1}) \text{{ and }} ({x2}, {y2})."
        p_txt = f"Find the midpoint of the segment joining ({x1}, {y1}) and ({x2}, {y2})."
        ans_tex = rf"\left({_fmt_frac_tex(int(mx.p), int(mx.q))}, {_fmt_frac_tex(int(my.p), int(my.q))}\right)"
        sub = "midpoint_half_integer"
        coords = [x1, y1, x2, y2]
    else:
        x1 = rng.randint(-9, 9)
        y1 = rng.randint(-9, 9)
        x2 = x1 + rng.choice([-11, -9, -7, -5, -4, -3, 3, 4, 5, 7, 9, 11])
        y2 = y1 + rng.choice([-9, -7, -5, -3, 3, 5, 7, 9])
        mx, my = sp.Rational(x1 + x2, 2), sp.Rational(y1 + y2, 2)
        mx_t = _fmt_frac_tex(int(mx.p), int(mx.q))
        my_t = _fmt_frac_tex(int(my.p), int(my.q))
        mx_p = _fmt_frac_plain(int(mx.p), int(mx.q))
        my_p = _fmt_frac_plain(int(my.p), int(my.q))
        p_tex = (
            rf"\text{{The midpoint of }} \overline{{AB}} \text{{ is }} M\!\left({mx_t}, {my_t}\right) "
            rf"\text{{ and }} A \text{{ is }} ({x1}, {y1})\text{{. Find the coordinates of }} B."
        )
        p_txt = f"The midpoint of AB is M({mx_p}, {my_p}) and A is ({x1}, {y1}). Find the coordinates of B."
        ans_tex = rf"\left({x2}, {y2}\right)"
        sub = "find_missing_endpoint"
        coords = [x1, y1, int(mx.p), int(my.p)]

    builder.add_step(
        concepts=[("concept:midpoint_formula", "distance_midpoint", 2.4 + (0.8 if sub == "find_missing_endpoint" else 0.0), 4)],
        traps=traps,
        operations=[op_coord_delta_or_avg(coords, mode="midpoint")],
    )
    return QuestionInstance(
        archetype_id="coord_midpoint_and_endpoint",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans_tex,
        graph=builder.build(),
        modifiers=(),
        knobs={
            "sub": sub,
            "p1": (str(x1), str(y1)),
            "p2": (str(x2), str(y2)),
            "mid": (str(mx), str(my)),
        },
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Modifiers, Archetypes (19), TopicSpecs (27) & DomainPack
# ---------------------------------------------------------------------------

EXPONENTS_RADICALS_MODIFIERS: tuple[ModifierDef, ...] = (
    MOD_NEGATIVE_EXPONENTS,
    MOD_VARIABLE_RADICAND,
    MOD_HIGHER_INDEX_RADICAL,
)

EXPONENTS_RADICALS_ARCHETYPES: tuple[QuestionArchetype, ...] = (
    QuestionArchetype(
        archetype_id="exp_product_quotient_power_laws",
        domain="exponents_and_radicals",
        title="Product, Quotient, Zero & Power Laws of Exponents",
        solving_strategy="Combine integer-exponent monomials and write answers with positive exponents.",
        disjointness_rule="Integer exponents only (no rational/fractional exponents).",
        compatible_modifiers=frozenset({"mod_negative_exponents"}),
        required_skills=frozenset({"exponent_rules"}),
        topics=frozenset({
            "properties_of_exponents",
            "a2_radical_functions_and_rational_exponents_the_properties_of_exponents",
        }),
        source_refs=(
            "elementary-algebra-2e:6-2:fs-id1169597505948",
            "elementary-algebra-2e:6-7:fs-id1169597687988",
            "intermediate-algebra-2e:5-2:fs-id1167835337754",
        ),
        generator_fn=_gen_exp_product_quotient_power_laws,
        verify_fn=verify_positive_var_symbolic_equivalence,
        prereq_archetypes=("expr_numeric_whole_exponents", "signed_multiply", "expr_combine_like_terms"),
    ),
    QuestionArchetype(
        archetype_id="exp_convert_radical_rational_form",
        domain="exponents_and_radicals",
        title="Convert Between Radical and Rational-Exponent Forms",
        solving_strategy="Rewrite a^(p/q) <-> root_q(a^p) preserving reciprocal signs.",
        disjointness_rule="Syntactic conversion only (no simplification or numeric evaluation).",
        compatible_modifiers=frozenset({"mod_negative_exponents"}),
        required_skills=frozenset({"exponent_rules", "rational_exponents"}),
        topics=frozenset({
            "a2_radical_functions_and_rational_exponents_connecting_radical_expressions_and_rational_exponents",
        }),
        source_refs=(
            "intermediate-algebra-2e:8-3:fs-id1169148251198",
            "intermediate-algebra-2e:8-3:fs-id1169145489074",
            "intermediate-algebra-2e:8-3:fs-id1169147873518",
        ),
        generator_fn=_gen_exp_convert_radical_rational_form,
        verify_fn=verify_radical_rational_conversion,
        prereq_archetypes=("exp_product_quotient_power_laws", "rad_simplify_nth_root", "frac_add_unlike_denominators"),
    ),
    QuestionArchetype(
        archetype_id="exp_evaluate_numerical_rational_exponent",
        domain="exponents_and_radicals",
        title="Evaluate Numerical Rational-Exponent Expressions",
        solving_strategy="Extract the q-th root first, raise to power p, and reciprocate if negative.",
        disjointness_rule="Pure numerical bases yielding exact integers or reduced fractions.",
        compatible_modifiers=frozenset({"mod_negative_exponents"}),
        required_skills=frozenset({"exponent_rules", "rational_exponents"}),
        topics=frozenset({
            "a2_radical_functions_and_rational_exponents_evaluating_rational_exponent_expressions",
        }),
        source_refs=(
            "intermediate-algebra-2e:8-3:fs-id1169147727373",
            "intermediate-algebra-2e:8-3:fs-id1169147947260",
        ),
        generator_fn=_gen_exp_evaluate_numerical_rational_exponent,
        verify_fn=verify_exact_numeric_evaluation,
        prereq_archetypes=("exp_convert_radical_rational_form", "rad_evaluate_perfect_squares_and_roots"),
    ),
    QuestionArchetype(
        archetype_id="exp_rational_exponent_laws",
        domain="exponents_and_radicals",
        title="Simplify Expressions Using Rational-Exponent Laws",
        solving_strategy="Apply product, quotient, and power laws using exact fraction arithmetic.",
        disjointness_rule="Contains non-integer rational exponents on variables.",
        compatible_modifiers=frozenset({"mod_negative_exponents"}),
        required_skills=frozenset({"exponent_rules", "fractions", "rational_exponents"}),
        topics=frozenset({
            "a2_radical_functions_and_rational_exponents_the_properties_of_exponents",
        }),
        source_refs=(
            "intermediate-algebra-2e:8-3:fs-id1169147740829",
            "intermediate-algebra-2e:8-3:fs-id1169147828309",
            "intermediate-algebra-2e:8-3:fs-id1169143303335",
        ),
        generator_fn=_gen_exp_rational_exponent_laws,
        verify_fn=verify_positive_var_symbolic_equivalence,
        prereq_archetypes=("exp_convert_radical_rational_form", "exp_evaluate_numerical_rational_exponent"),
    ),
    QuestionArchetype(
        archetype_id="sci_convert_standard_and_scientific",
        domain="exponents_and_radicals",
        title="Convert Between Standard & Scientific Notation",
        solving_strategy="Shift the decimal point so 1 <= |m| < 10 and track the signed power of 10.",
        disjointness_rule="Single value conversion or re-normalization (no binary arithmetic).",
        required_skills=frozenset({"scientific_notation", "decimals"}),
        topics=frozenset({"scientific_notation_write"}),
        source_refs=(
            "elementary-algebra-2e:6-7:fs-id1169597691146",
            "elementary-algebra-2e:6-7:fs-id1169597701090",
            "elementary-algebra-2e:6-7:fs-id1169597741741",
        ),
        generator_fn=_gen_sci_convert_standard_and_scientific,
        verify_fn=verify_scientific_notation_value,
        prereq_archetypes=("dec_multiply", "exp_product_quotient_power_laws"),
    ),
    QuestionArchetype(
        archetype_id="sci_add_subtract",
        domain="exponents_and_radicals",
        title="Add and Subtract in Scientific Notation",
        solving_strategy="Align powers of 10, add/subtract mantissas, and re-normalize.",
        disjointness_rule="Additive/subtractive scientific-notation expressions.",
        required_skills=frozenset({"scientific_notation", "decimals", "exponent_rules"}),
        topics=frozenset({"scientific_notation_add_subtract", "scientific_notation_operations"}),
        source_refs=("CCSS:8.EE.A.4",),
        generator_fn=_gen_sci_add_subtract,
        verify_fn=verify_scientific_notation_value,
        prereq_archetypes=("sci_convert_standard_and_scientific", "dec_add"),
    ),
    QuestionArchetype(
        archetype_id="sci_multiply_divide",
        domain="exponents_and_radicals",
        title="Multiply and Divide in Scientific Notation",
        solving_strategy="Operate on mantissas and powers of 10 separately, then re-normalize.",
        disjointness_rule="Multiplicative/divisive scientific-notation expressions.",
        required_skills=frozenset({"scientific_notation", "decimals", "exponent_rules"}),
        topics=frozenset({"scientific_notation_operations"}),
        source_refs=(
            "elementary-algebra-2e:6-7:fs-id1169597704326",
            "elementary-algebra-2e:6-7:fs-id1169597705340",
        ),
        generator_fn=_gen_sci_multiply_divide,
        verify_fn=verify_scientific_notation_value,
        prereq_archetypes=("sci_convert_standard_and_scientific", "dec_divide_decimal_by_decimal"),
        coreq_archetypes=("sci_add_subtract",),
    ),
    QuestionArchetype(
        archetype_id="rad_evaluate_perfect_squares_and_roots",
        domain="exponents_and_radicals",
        title="Evaluate Perfect-Power Radicals",
        solving_strategy="Recognize exact n-th powers, apply outer signs/combinations, and flag even roots of negatives.",
        disjointness_rule="Exact rational result or Not a real number (no residual radical symbol).",
        compatible_modifiers=frozenset({"mod_higher_index_radical"}),
        required_skills=frozenset({"perfect_squares_roots"}),
        topics=frozenset({
            "pa_squares_and_square_roots",
            "radical_simplification",
            "a2_radical_functions_and_rational_exponents_simplifying_radicals",
        }),
        source_refs=(
            "prealgebra-2e:5-7:fs-id2760375",
            "prealgebra-2e:5-7:fs-id2166561",
            "elementary-algebra-2e:9-1:fs-id1169596338140",
            "intermediate-algebra-2e:8-1:fs-id1169148871714",
            "intermediate-algebra-2e:8-1:fs-id1169148948239",
        ),
        generator_fn=_gen_rad_evaluate_perfect_squares_and_roots,
        verify_fn=verify_exact_numeric_evaluation,
        prereq_archetypes=("expr_numeric_whole_exponents", "signed_multiply"),
    ),
    QuestionArchetype(
        archetype_id="rad_simplify_nth_root",
        domain="exponents_and_radicals",
        title="Simplify nth-Root Radicals",
        solving_strategy="Extract the largest perfect n-th power factor (numeric and variable).",
        disjointness_rule="Single radical expression with non-trivial residual radicand.",
        compatible_modifiers=frozenset({"mod_variable_radicand", "mod_higher_index_radical"}),
        required_skills=frozenset({"radicals"}),
        topics=frozenset({
            "radical_simplification",
            "geo_review_simplifying_square_roots",
            "a2_radical_functions_and_rational_exponents_simplifying_radicals",
        }),
        source_refs=(
            "elementary-algebra-2e:9-2:fs-id1169594051758",
            "elementary-algebra-2e:9-2:fs-id1169596287619",
            "intermediate-algebra-2e:8-2:fs-id1169146668109",
        ),
        generator_fn=_gen_rad_simplify_nth_root,
        verify_fn=verify_radical_expression_equivalence,
        prereq_archetypes=("rad_evaluate_perfect_squares_and_roots", "num_prime_factorization"),
    ),
    QuestionArchetype(
        archetype_id="rad_add_subtract_like_and_reducible",
        domain="exponents_and_radicals",
        title="Add and Subtract Radical Expressions",
        solving_strategy="Simplify each radical term first, then combine like radicands.",
        disjointness_rule="Additive/subtractive sum of two or more radical terms.",
        compatible_modifiers=frozenset({"mod_variable_radicand", "mod_higher_index_radical"}),
        required_skills=frozenset({"radicals"}),
        topics=frozenset({
            "radical_add_subtract",
            "geo_review_adding_and_subtracting_square_roots",
            "a2_radical_functions_and_rational_exponents_adding_and_subtracting_radical_expressions",
        }),
        source_refs=(
            "elementary-algebra-2e:9-3:fs-id1169594055295",
            "intermediate-algebra-2e:8-4:fs-id1169148197525",
            "intermediate-algebra-2e:8-4:fs-id1169143601714",
        ),
        generator_fn=_gen_rad_add_subtract_like_and_reducible,
        verify_fn=verify_radical_expression_equivalence,
        prereq_archetypes=("rad_simplify_nth_root", "expr_combine_like_terms"),
    ),
    QuestionArchetype(
        archetype_id="rad_multiply_monomial_and_binomial",
        domain="exponents_and_radicals",
        title="Multiply Radical Expressions",
        solving_strategy="Multiply outside/inside parts (or distribute/FOIL) and simplify.",
        disjointness_rule="Multiplicative product or square of radical expressions.",
        compatible_modifiers=frozenset({"mod_variable_radicand", "mod_higher_index_radical"}),
        required_skills=frozenset({"radicals"}),
        topics=frozenset({
            "radical_multiply",
            "geo_review_multiplying_square_roots",
            "a2_radical_functions_and_rational_exponents_multiplying_radical_expressions",
        }),
        source_refs=(
            "elementary-algebra-2e:9-4:fs-id1169595122767",
            "intermediate-algebra-2e:8-4:fs-id1169145722714",
            "intermediate-algebra-2e:8-4:fs-id1169145712924",
        ),
        generator_fn=_gen_rad_multiply_monomial_and_binomial,
        verify_fn=verify_radical_expression_equivalence,
        prereq_archetypes=("rad_simplify_nth_root", "prop_distributive_and_simplify_algebraic"),
    ),
    QuestionArchetype(
        archetype_id="rad_divide_and_rationalize",
        domain="exponents_and_radicals",
        title="Divide Radicals & Rationalize Denominators",
        solving_strategy="Reduce common radicands or multiply by rationalizing factor/conjugate.",
        disjointness_rule="Quotient with radical denominator requiring exact rationalization.",
        compatible_modifiers=frozenset({"mod_variable_radicand", "mod_higher_index_radical"}),
        required_skills=frozenset({"radicals", "rationalize_denominator"}),
        topics=frozenset({
            "radical_divide",
            "geo_review_dividing_square_roots",
            "a2_radical_functions_and_rational_exponents_dividing_radical_expressions",
        }),
        source_refs=(
            "elementary-algebra-2e:9-5:fs-id1169596685209",
            "intermediate-algebra-2e:8-5:fs-id1169146612955",
            "intermediate-algebra-2e:8-5:fs-id1169146812808",
        ),
        generator_fn=_gen_rad_divide_and_rationalize,
        verify_fn=verify_rationalized_radical_quotient,
        prereq_archetypes=("rad_multiply_monomial_and_binomial", "frac_simplify_and_equivalent"),
    ),
    QuestionArchetype(
        archetype_id="eq_solve_single_radical",
        domain="exponents_and_radicals",
        title="Solve Single-Radical Equations",
        solving_strategy="Isolate the radical, raise both sides to index n, and filter extraneous roots.",
        disjointness_rule="Single radical (or sqrt = sqrt) equation.",
        compatible_modifiers=frozenset({"mod_higher_index_radical"}),
        required_skills=frozenset({"radicals", "radical_equations", "linear_equations"}),
        topics=frozenset({
            "radical_equations",
            "a2_radical_functions_and_rational_exponents_radical_equations",
        }),
        source_refs=(
            "elementary-algebra-2e:9-6:fs-id1169597576500",
            "intermediate-algebra-2e:8-6:fs-id1169144604426",
            "intermediate-algebra-2e:8-6:fs-id1169144365771",
            "intermediate-algebra-2e:8-6:fs-id1169149212535",
        ),
        generator_fn=_gen_eq_solve_single_radical,
        verify_fn=verify_real_radical_equation_roots,
        prereq_archetypes=("rad_evaluate_perfect_squares_and_roots", "prop_distributive_and_simplify_algebraic"),
    ),
    QuestionArchetype(
        archetype_id="eq_solve_two_radicals",
        domain="exponents_and_radicals",
        title="Solve Two-Radical Equations (Double Squaring)",
        solving_strategy="Isolate one radical, square both sides, re-isolate remaining radical, square again.",
        disjointness_rule="Sum/difference of two linear square roots equals a nonzero constant.",
        required_skills=frozenset({"radicals", "radical_equations", "quadratics", "two_radical_squaring"}),
        topics=frozenset({"a2_radical_functions_and_rational_exponents_radical_equations"}),
        source_refs=(
            "intermediate-algebra-2e:8-6:fs-id1169149376671",
            "intermediate-algebra-2e:8-6:fs-id1169146664073",
        ),
        generator_fn=_gen_eq_solve_two_radicals,
        verify_fn=verify_real_radical_equation_roots,
        prereq_archetypes=("eq_solve_single_radical", "rad_multiply_monomial_and_binomial"),
    ),
    QuestionArchetype(
        archetype_id="eq_solve_rational_exponent",
        domain="exponents_and_radicals",
        title="Solve Rational-Exponent Equations",
        solving_strategy="Isolate power, apply reciprocal exponent tracking even-numerator +/- branches.",
        disjointness_rule="Written with rational exponent notation (ax + b)^(p/q).",
        compatible_modifiers=frozenset({"mod_negative_exponents"}),
        required_skills=frozenset({"exponent_rules", "rational_exponents", "radical_equations"}),
        topics=frozenset({"a2_radical_functions_and_rational_exponents_rational_exponent_equations"}),
        source_refs=(
            "intermediate-algebra-2e:8-6:fs-id1169148952413",
            "college-algebra-2e:2-6:Example_02_06_02",
            "college-algebra-2e:2-6:fs-id1267637",
        ),
        generator_fn=_gen_eq_solve_rational_exponent,
        verify_fn=verify_real_radical_equation_roots,
        prereq_archetypes=("eq_solve_single_radical", "exp_rational_exponent_laws"),
    ),
    QuestionArchetype(
        archetype_id="fn_radical_domain_and_range",
        domain="exponents_and_radicals",
        title="Domain and Range of Radical Functions",
        solving_strategy="Solve radicand >= 0 (even index) or R (odd index) and use sign of a for range.",
        disjointness_rule="Interval-notation domain and range of a radical function.",
        compatible_modifiers=frozenset({"mod_higher_index_radical"}),
        required_skills=frozenset({"radicals", "functions_domain_range", "radical_functions"}),
        topics=frozenset({"a2_radical_functions_and_rational_exponents_domain_and_range_of_radical_functions"}),
        source_refs=(
            "intermediate-algebra-2e:8-7:fs-id1169145747305",
            "intermediate-algebra-2e:8-7:fs-id1169147833926",
        ),
        generator_fn=_gen_fn_radical_domain_and_range,
        verify_fn=verify_radical_domain_range,
        prereq_archetypes=("fn_evaluate_radical_function", "num_compare_signed_rationals"),
    ),
    QuestionArchetype(
        archetype_id="fn_graph_radical_function",
        domain="exponents_and_radicals",
        title="Graph Transformed Square-Root & Cube-Root Functions",
        solving_strategy="Plot endpoint/inflection point (h, k) and integer guide points under stretches/reflections.",
        disjointness_rule="Emits blank graph_spec + keyed answer_graph_spec curve metadata.",
        compatible_modifiers=frozenset({"mod_higher_index_radical"}),
        required_skills=frozenset({"radicals", "coordinate_plane", "radical_functions"}),
        topics=frozenset({"a2_radical_functions_and_rational_exponents_graphing_radical_equations"}),
        source_refs=(
            "intermediate-algebra-2e:8-7:fs-id1169148132081",
            "intermediate-algebra-2e:8-7:fs-id1169145735224",
            "intermediate-algebra-2e:8-7:fs-id1169147876087",
        ),
        generator_fn=_gen_fn_graph_radical_function,
        verify_fn=verify_radical_graph_instance,
        prereq_archetypes=("fn_radical_domain_and_range",),
    ),
    QuestionArchetype(
        archetype_id="coord_distance_two_points",
        domain="exponents_and_radicals",
        title="Distance Formula in the Coordinate Plane",
        solving_strategy="Compute sqrt((x2-x1)^2 + (y2-y1)^2) and simplify the radical completely.",
        disjointness_rule="Exact distance between two given coordinate pairs.",
        required_skills=frozenset({"radicals", "coordinate_plane", "distance_midpoint"}),
        topics=frozenset({"radical_distance_formula"}),
        source_refs=(
            "intermediate-algebra-2e:11-1:fs-id1169145759684",
            "intermediate-algebra-2e:11-1:fs-id1169147835469",
        ),
        generator_fn=_gen_coord_distance_two_points,
        verify_fn=verify_coordinate_distance,
        prereq_archetypes=("rad_simplify_nth_root", "signed_add_subtract"),
    ),
    QuestionArchetype(
        archetype_id="coord_midpoint_and_endpoint",
        domain="exponents_and_radicals",
        title="Midpoint Formula & Missing Endpoint",
        solving_strategy="Average coordinates ((x1+x2)/2, (y1+y2)/2) or invert to recover B.",
        disjointness_rule="Midpoint or missing endpoint in exact rational coordinates.",
        required_skills=frozenset({"fractions", "coordinate_plane", "distance_midpoint"}),
        topics=frozenset({"radical_midpoint_formula"}),
        source_refs=(
            "intermediate-algebra-2e:11-1:fs-id1169147741999",
            "college-algebra-2e:2-1:Example_02_01_07",
        ),
        generator_fn=_gen_coord_midpoint_and_endpoint,
        verify_fn=verify_coordinate_midpoint,
        prereq_archetypes=("signed_add_subtract", "frac_divide"),
        coreq_archetypes=("coord_distance_two_points",),
    ),
    QuestionArchetype(
        archetype_id="rad_estimate_between_consecutive_integers",
        domain="exponents_and_radicals",
        title="Estimate Roots Between Consecutive Whole Numbers",
        solving_strategy="Bracket a non-perfect radicand between adjacent perfect n-th powers m^n < k < (m+1)^n.",
        disjointness_rule="Inequality bounding output (no calculator decimal rounding).",
        compatible_modifiers=frozenset({"mod_higher_index_radical"}),
        required_skills=frozenset({"perfect_squares_roots"}),
        topics=frozenset({
            "pa_squares_and_square_roots",
            "radical_simplification",
            "a2_radical_functions_and_rational_exponents_simplifying_radicals",
        }),
        source_refs=(
            "elementary-algebra-2e:9-1:fs-id1169594120341",
            "intermediate-algebra-2e:8-1:fs-id1169148951142",
        ),
        generator_fn=_gen_rad_estimate_between_consecutive_integers,
        verify_fn=verify_consecutive_integer_root_bound,
        prereq_archetypes=("rad_evaluate_perfect_squares_and_roots", "num_compare_signed_rationals"),
    ),
    QuestionArchetype(
        archetype_id="rad_simplify_variable_root_abs_value",
        domain="exponents_and_radicals",
        title="Simplify Variable Roots Over All Reals (Absolute Value)",
        solving_strategy="Extract exact n-th power variables; place odd resulting powers under even roots inside |...|.",
        disjointness_rule="Variables may be negative (no positive-variable assumption).",
        compatible_modifiers=frozenset({"mod_higher_index_radical"}),
        required_skills=frozenset({"radicals", "absolute_value"}),
        topics=frozenset({
            "radical_simplification",
            "a2_radical_functions_and_rational_exponents_simplifying_radicals",
        }),
        source_refs=(
            "elementary-algebra-2e:9-1:fs-id1169596658428",
            "elementary-algebra-2e:9-1:fs-id1169594212721",
            "intermediate-algebra-2e:8-1:fs-id1169146616758",
            "intermediate-algebra-2e:8-1:fs-id1169149297123",
        ),
        generator_fn=_gen_rad_simplify_variable_root_abs_value,
        verify_fn=verify_real_variable_root_abs_value,
        prereq_archetypes=("rad_simplify_nth_root", "num_absolute_value_evaluate"),
    ),
    QuestionArchetype(
        archetype_id="eq_radical_application_word_problem",
        domain="exponents_and_radicals",
        title="Radical Formula Application Word Problems",
        solving_strategy="Substitute into or invert a physical/geometric radical formula for the exact positive quantity.",
        disjointness_rule="Contextual modeling (free-fall, square area, skid marks, horizon distance).",
        required_skills=frozenset({"radicals", "radical_equations", "word_problem"}),
        topics=frozenset({
            "radical_equations",
            "a2_radical_functions_and_rational_exponents_radical_equations",
        }),
        source_refs=(
            "elementary-algebra-2e:9-6:fs-id1169597578940",
            "elementary-algebra-2e:9-6:fs-id1169595309273",
            "intermediate-algebra-2e:8-6:fs-id1169149292896",
        ),
        generator_fn=_gen_eq_radical_application_word_problem,
        verify_fn=verify_radical_word_problem,
        prereq_archetypes=("eq_solve_single_radical",),
    ),
    QuestionArchetype(
        archetype_id="fn_evaluate_radical_function",
        domain="exponents_and_radicals",
        title="Evaluate Radical Functions Over the Reals",
        solving_strategy="Substitute x = a into f(x), check even-root domain restrictions, and simplify exactly.",
        disjointness_rule="Point evaluation f(a) (may return Not a real number for negative even radicands).",
        compatible_modifiers=frozenset({"mod_higher_index_radical"}),
        required_skills=frozenset({"radicals", "radical_functions"}),
        topics=frozenset({
            "a2_radical_functions_and_rational_exponents_domain_and_range_of_radical_functions",
        }),
        source_refs=(
            "intermediate-algebra-2e:8-7:fs-id1169147834542",
            "intermediate-algebra-2e:8-7:fs-id1169145664723",
            "intermediate-algebra-2e:8-7:fs-id1169145667545",
        ),
        generator_fn=_gen_fn_evaluate_radical_function,
        verify_fn=verify_radical_function_evaluation,
        prereq_archetypes=("rad_evaluate_perfect_squares_and_roots", "expr_evaluate_algebraic_substitution"),
    ),
)

_GEO_EXCL_SKILLS = frozenset({"higher_index_roots"})
_GEO_EXCL_MODS = frozenset({"mod_variable_radicand", "mod_higher_index_radical"})

# Empirically calibrated 5-region cutoffs (c1, c2, c3, c4) via calibration.py.
EXPONENTS_RADICALS_TOPIC_SPECS: tuple[TopicSpec, ...] = (
    # Pre-Algebra (1)
    TopicSpec("pa_squares_and_square_roots", learner_stage=3, cutoffs=(3.85, 5.45, 6.30, 6.95)),
    # Algebra 1 (11)
    TopicSpec("properties_of_exponents", learner_stage=4, cutoffs=(3.10, 5.95, 7.29, 9.63), max_computation=3.8),
    TopicSpec("scientific_notation_write", learner_stage=4, cutoffs=(2.27, 2.65, 4.71, 5.07)),
    TopicSpec("scientific_notation_add_subtract", learner_stage=4, cutoffs=(4.50, 4.65, 5.98, 6.54)),
    TopicSpec("scientific_notation_operations", learner_stage=4, cutoffs=(2.97, 4.65, 5.71, 6.54)),
    TopicSpec("radical_simplification", learner_stage=4, cutoffs=(3.77, 5.74, 6.03, 6.88), max_computation=3.5),
    TopicSpec("radical_add_subtract", learner_stage=4, cutoffs=(6.99, 7.70, 10.87, 11.40), max_computation=3.8),
    TopicSpec("radical_multiply", learner_stage=4, cutoffs=(4.82, 5.80, 6.28, 9.69), max_computation=3.6),
    TopicSpec("radical_divide", learner_stage=4, cutoffs=(4.65, 5.46, 9.88, 10.59), max_computation=4.2),
    TopicSpec("radical_equations", learner_stage=4, cutoffs=(4.40, 5.20, 9.90, 15.60), max_computation=4.5),
    TopicSpec("radical_distance_formula", learner_stage=4, cutoffs=(6.21, 7.33, 9.64, 11.12)),
    TopicSpec("radical_midpoint_formula", learner_stage=4, cutoffs=(6.02, 6.91, 7.53, 8.47)),
    # Geometry Review (4) — square roots only, no variables or higher indices
    TopicSpec(
        "geo_review_simplifying_square_roots",
        learner_stage=5,
        cutoffs=(3.01, 3.50, 3.73, 4.39),
        excluded_skills=_GEO_EXCL_SKILLS,
        excluded_modifiers=_GEO_EXCL_MODS,
    ),
    TopicSpec(
        "geo_review_adding_and_subtracting_square_roots",
        learner_stage=5,
        cutoffs=(4.32, 4.75, 6.78, 7.16),
        excluded_skills=_GEO_EXCL_SKILLS,
        excluded_modifiers=_GEO_EXCL_MODS,
    ),
    TopicSpec(
        "geo_review_multiplying_square_roots",
        learner_stage=5,
        cutoffs=(3.01, 3.54, 4.74, 7.31),
        excluded_skills=_GEO_EXCL_SKILLS,
        excluded_modifiers=_GEO_EXCL_MODS,
    ),
    TopicSpec(
        "geo_review_dividing_square_roots",
        learner_stage=5,
        cutoffs=(2.90, 3.42, 6.22, 6.58),
        excluded_skills=_GEO_EXCL_SKILLS,
        excluded_modifiers=_GEO_EXCL_MODS,
    ),
    # Algebra 2 (11)
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_the_properties_of_exponents",
        learner_stage=5,
        cutoffs=(3.50, 5.52, 8.53, 12.74),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_connecting_radical_expressions_and_rational_exponents",
        learner_stage=5,
        cutoffs=(5.28, 6.33, 7.45, 8.58),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_evaluating_rational_exponent_expressions",
        learner_stage=5,
        cutoffs=(5.09, 8.47, 11.76, 15.12),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_simplifying_radicals",
        learner_stage=5,
        cutoffs=(3.80, 6.55, 6.88, 7.62),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_adding_and_subtracting_radical_expressions",
        learner_stage=5,
        cutoffs=(4.96, 7.01, 10.10, 11.04),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_multiplying_radical_expressions",
        learner_stage=5,
        cutoffs=(3.81, 6.00, 6.58, 7.31),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_dividing_radical_expressions",
        learner_stage=5,
        cutoffs=(3.54, 6.22, 9.28, 9.92),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_radical_equations",
        learner_stage=5,
        cutoffs=(3.43, 6.54, 11.47, 13.03),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_rational_exponent_equations",
        learner_stage=5,
        cutoffs=(4.63, 7.30, 8.44, 10.45),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_domain_and_range_of_radical_functions",
        learner_stage=5,
        cutoffs=(3.71, 5.02, 9.44, 11.78),
    ),
    TopicSpec(
        "a2_radical_functions_and_rational_exponents_graphing_radical_equations",
        learner_stage=5,
        cutoffs=(3.69, 4.06, 6.23, 7.81),
    ),
)

EXPONENTS_RADICALS_DOMAIN_PACK = DomainPack(
    domain="exponents_and_radicals",
    title="Exponents, Scientific Notation, Radicals & Coordinate Distance/Midpoint",
    modifiers=EXPONENTS_RADICALS_MODIFIERS,
    archetypes=EXPONENTS_RADICALS_ARCHETYPES,
    topic_specs=EXPONENTS_RADICALS_TOPIC_SPECS,
    shift_pairs=(
        CrossTopicShiftPair(
            early_topic_id="pa_squares_and_square_roots",
            late_topic_id="radical_simplification",
            archetype_id="rad_evaluate_perfect_squares_and_roots",
        ),
        CrossTopicShiftPair(
            early_topic_id="properties_of_exponents",
            late_topic_id="a2_radical_functions_and_rational_exponents_the_properties_of_exponents",
            archetype_id="exp_product_quotient_power_laws",
        ),
        CrossTopicShiftPair(
            early_topic_id="radical_simplification",
            late_topic_id="a2_radical_functions_and_rational_exponents_simplifying_radicals",
            archetype_id="rad_simplify_nth_root",
        ),
        CrossTopicShiftPair(
            early_topic_id="radical_add_subtract",
            late_topic_id="a2_radical_functions_and_rational_exponents_adding_and_subtracting_radical_expressions",
            archetype_id="rad_add_subtract_like_and_reducible",
        ),
        CrossTopicShiftPair(
            early_topic_id="radical_multiply",
            late_topic_id="a2_radical_functions_and_rational_exponents_multiplying_radical_expressions",
            archetype_id="rad_multiply_monomial_and_binomial",
        ),
        CrossTopicShiftPair(
            early_topic_id="radical_divide",
            late_topic_id="a2_radical_functions_and_rational_exponents_dividing_radical_expressions",
            archetype_id="rad_divide_and_rationalize",
        ),
        CrossTopicShiftPair(
            early_topic_id="radical_equations",
            late_topic_id="a2_radical_functions_and_rational_exponents_radical_equations",
            archetype_id="eq_solve_single_radical",
        ),
    ),
    mined_sections=(
        "prealgebra-2e:5-7",
        "prealgebra-2e:10-2",
        "prealgebra-2e:10-4",
        "prealgebra-2e:10-5",
        "elementary-algebra-2e:6-2",
        "elementary-algebra-2e:6-5",
        "elementary-algebra-2e:6-7",
        "elementary-algebra-2e:9-1",
        "elementary-algebra-2e:9-2",
        "elementary-algebra-2e:9-3",
        "elementary-algebra-2e:9-4",
        "elementary-algebra-2e:9-5",
        "elementary-algebra-2e:9-6",
        "elementary-algebra-2e:9-7",
        "elementary-algebra-2e:9-8",
        "intermediate-algebra-2e:5-2",
        "intermediate-algebra-2e:8-1",
        "intermediate-algebra-2e:8-2",
        "intermediate-algebra-2e:8-3",
        "intermediate-algebra-2e:8-4",
        "intermediate-algebra-2e:8-5",
        "intermediate-algebra-2e:8-6",
        "intermediate-algebra-2e:8-7",
        "intermediate-algebra-2e:11-1",
        "college-algebra-2e:1-2",
        "college-algebra-2e:1-3",
        "college-algebra-2e:2-1",
        "college-algebra-2e:2-6",
    ),
    deferred_textbook_objectives=(
        "Calculator decimal approximations of irrational roots (Prealgebra §5.7, Elem. Alg. §9.1, Int. Alg. §8.1) and rounded scientific-notation ratios (College Alg. §1.2) — exact symbolic and integer-bound forms are preferred over calculator rounding.",
        "Complex imaginary unit i (Int. Alg. §8.8) — belongs to quadratics_and_complex.",
        "Circle equations (Int. Alg. §11.1) and non-radical equation types (College Alg. §2.1, §2.6) — belong to their respective domains.",
    ),
)


def register_exponents_and_radicals_archetypes(
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> None:
    """Register the Exponents & Radicals DomainPack (3 modifiers, 23 archetypes, 27 TopicSpecs)."""
    registry.register_domain_pack(EXPONENTS_RADICALS_DOMAIN_PACK)
