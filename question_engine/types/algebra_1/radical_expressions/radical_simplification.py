"""Single-radical simplification across Geometry review, Algebra 1, and Algebra 2.

Uses ``question_engine.frameworks.form_selector`` for smooth overlapping soft-D
form curves, 3-axis difficulty budgeting, curriculum-relative skill gating, and
isolated deterministic RNG streams.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Any
import uuid

from question_engine.base import QuestionType, register
from question_engine.frameworks.difficulty_budget import clamp_difficulty
from question_engine.frameworks.form_selector import (
    FormSpec,
    resolve_rng,
    resolve_skill_policy,
    select_form,
    split_difficulty_budget,
)
from question_engine.models import Question
from question_engine.settings.generator_profiles import schema_for_generator
from question_engine.settings.params import radical_params_from_settings

_SQUARE_FREE_BASES = (2, 3, 5, 6, 7, 10, 11, 13, 14, 15, 17, 19, 21, 22, 23, 26, 29, 30)
_CUBE_FREE_BASES = (2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 18, 20)
_FOURTH_FREE_BASES = (2, 3, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15)
_FIFTH_FREE_BASES = (2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 18)

# Composite non-square denominators and extractable numerators for top-tier rationalization.
_GEO_HI_EXTRACTABLE_NUMS = (50, 72, 75, 98, 108, 125, 147, 162, 180, 245)
_GEO_HI_NONSQUARE_DENS = (12, 18, 20, 24, 27, 28, 32, 45, 48, 50, 75)

# ---------------------------------------------------------------------------
# Course-scoped FormSpec ladders (smooth overlapping soft-D curves)
# ---------------------------------------------------------------------------
# Mid-tier forms carry finite d_max bounds so soft_d_weight's 0.55 open-ended
# floor only applies to the top 4 genuinely hard multi-step forms per course.

_GEO_FORMS: tuple[FormSpec, ...] = (
    FormSpec(
        "geo_sqrt_basic",
        d_cost=1.5,
        d_spread=4.0,
        d_min=0.0,
        d_max=7.5,
        base_weight=1.4,
        required_skills=frozenset({"square_root_numeric"}),
        tags=frozenset({"numeric", "index_2"}),
    ),
    FormSpec(
        "geo_coeff_sqrt",
        d_cost=5.5,
        d_spread=4.5,
        d_min=1.0,
        d_max=13.5,
        base_weight=1.15,
        required_skills=frozenset({"square_root_numeric", "outer_coeff"}),
        tags=frozenset({"numeric", "coeff", "index_2"}),
    ),
    FormSpec(
        "geo_sqrt_multi",
        d_cost=7.5,
        d_spread=4.5,
        d_min=3.0,
        d_max=14.0,
        base_weight=0.95,
        required_skills=frozenset({"square_root_numeric"}),
        tags=frozenset({"numeric", "multi_factor", "index_2"}),
    ),
    FormSpec(
        "geo_sqrt_frac_square_den",
        d_cost=10.0,
        d_spread=4.5,
        d_min=5.5,
        d_max=16.5,
        base_weight=0.95,
        required_skills=frozenset({"square_root_numeric", "quotient_property"}),
        tags=frozenset({"numeric", "quotient", "index_2"}),
    ),
    FormSpec(
        "geo_frac_sqrt_reduce",
        d_cost=11.0,
        d_spread=5.0,
        d_min=4.0,
        d_max=17.5,
        base_weight=1.05,
        required_skills=frozenset({"square_root_numeric", "fraction_reduce"}),
        tags=frozenset({"numeric", "fraction_outer", "index_2"}),
    ),
    FormSpec(
        "geo_frac_coeff_outer_sqrt",
        d_cost=13.5,
        d_spread=5.0,
        d_min=6.5,
        d_max=19.5,
        base_weight=1.05,
        required_skills=frozenset({"square_root_numeric", "outer_coeff", "fraction_reduce"}),
        tags=frozenset({"numeric", "fraction_coeff", "index_2"}),
    ),
    FormSpec(
        "geo_frac_coeff_sqrt_reduce",
        d_cost=16.0,
        d_spread=5.0,
        d_min=8.5,
        d_max=21.5,
        base_weight=1.1,
        required_skills=frozenset({"square_root_numeric", "outer_coeff", "fraction_reduce"}),
        tags=frozenset({"numeric", "fraction_outer", "coeff", "index_2"}),
    ),
    FormSpec(
        "geo_sqrt_frac_rationalize",
        d_cost=19.0,
        d_spread=5.5,
        d_min=10.5,
        d_max=None,
        base_weight=0.95,
        required_skills=frozenset({"square_root_numeric", "quotient_property", "rationalize"}),
        tags=frozenset({"numeric", "quotient", "rationalize", "index_2"}),
    ),
    FormSpec(
        "geo_frac_coeff_sqrt_hard",
        d_cost=20.0,
        d_spread=5.5,
        d_min=12.0,
        d_max=None,
        base_weight=1.05,
        required_skills=frozenset({"square_root_numeric", "outer_coeff", "fraction_reduce"}),
        tags=frozenset({"numeric", "fraction_outer", "coeff", "index_2"}),
    ),
    FormSpec(
        "geo_coeff_sqrt_frac",
        d_cost=20.5,
        d_spread=5.5,
        d_min=11.0,
        d_max=None,
        base_weight=1.15,
        required_skills=frozenset(
            {"square_root_numeric", "outer_coeff", "quotient_property", "rationalize"}
        ),
        tags=frozenset({"numeric", "coeff", "quotient", "rationalize", "index_2"}),
    ),
    FormSpec(
        "geo_frac_coeff_sqrt_frac",
        d_cost=22.5,
        d_spread=5.5,
        d_min=13.0,
        d_max=None,
        base_weight=1.2,
        required_skills=frozenset(
            {"square_root_numeric", "outer_coeff", "quotient_property", "rationalize"}
        ),
        tags=frozenset({"numeric", "fraction_coeff", "quotient", "rationalize", "index_2"}),
    ),
)

_A1_FORMS: tuple[FormSpec, ...] = (
    FormSpec(
        "a1_sqrt_numeric_basic",
        d_cost=1.5,
        d_spread=4.0,
        d_min=0.0,
        d_max=7.5,
        base_weight=1.4,
        required_skills=frozenset({"square_root_numeric"}),
        tags=frozenset({"numeric", "index_2"}),
    ),
    FormSpec(
        "a1_coeff_sqrt_numeric",
        d_cost=5.0,
        d_spread=4.0,
        d_min=1.0,
        d_max=12.5,
        base_weight=1.05,
        required_skills=frozenset({"square_root_numeric", "outer_coeff"}),
        tags=frozenset({"numeric", "coeff", "index_2"}),
    ),
    FormSpec(
        "a1_sqrt_var_single",
        d_cost=7.5,
        d_spread=4.5,
        d_min=2.5,
        d_max=15.0,
        base_weight=1.2,
        required_skills=frozenset({"square_root_numeric", "variable_powers"}),
        tags=frozenset({"variables", "single_var", "index_2"}),
    ),
    FormSpec(
        "a1_sqrt_frac_numeric",
        d_cost=9.5,
        d_spread=4.5,
        d_min=4.0,
        d_max=16.5,
        base_weight=1.0,
        required_skills=frozenset({"square_root_numeric", "quotient_property"}),
        tags=frozenset({"numeric", "quotient", "index_2"}),
    ),
    FormSpec(
        "a1_coeff_sqrt_var_single",
        d_cost=12.0,
        d_spread=5.0,
        d_min=5.5,
        d_max=18.5,
        base_weight=1.1,
        required_skills=frozenset({"square_root_numeric", "outer_coeff", "variable_powers"}),
        tags=frozenset({"variables", "coeff", "single_var", "index_2"}),
    ),
    FormSpec(
        "a1_frac_sqrt_reduce",
        d_cost=14.0,
        d_spread=5.0,
        d_min=6.5,
        d_max=19.5,
        base_weight=1.05,
        required_skills=frozenset({"square_root_numeric", "fraction_reduce", "variable_powers"}),
        tags=frozenset({"variables", "fraction_outer", "index_2"}),
    ),
    FormSpec(
        "a1_sqrt_var_two",
        d_cost=15.5,
        d_spread=5.0,
        d_min=7.5,
        d_max=20.5,
        base_weight=1.15,
        required_skills=frozenset({"square_root_numeric", "variable_powers"}),
        tags=frozenset({"variables", "two_var", "index_2"}),
    ),
    FormSpec(
        "a1_coeff_sqrt_var_two",
        d_cost=19.0,
        d_spread=5.5,
        d_min=10.5,
        d_max=None,
        base_weight=1.05,
        required_skills=frozenset({"square_root_numeric", "outer_coeff", "variable_powers"}),
        tags=frozenset({"variables", "coeff", "two_var", "index_2"}),
    ),
    FormSpec(
        "a1_sqrt_var_quotient",
        d_cost=20.5,
        d_spread=5.5,
        d_min=11.5,
        d_max=None,
        base_weight=1.1,
        required_skills=frozenset(
            {"square_root_numeric", "variable_powers", "quotient_property", "rationalize"}
        ),
        tags=frozenset({"variables", "quotient", "rationalize", "index_2"}),
    ),
    FormSpec(
        "a1_frac_coeff_sqrt_var",
        d_cost=21.5,
        d_spread=5.5,
        d_min=12.5,
        d_max=None,
        base_weight=1.1,
        required_skills=frozenset(
            {"square_root_numeric", "outer_coeff", "fraction_reduce", "variable_powers"}
        ),
        tags=frozenset({"variables", "fraction_outer", "coeff", "index_2"}),
    ),
    FormSpec(
        "a1_frac_coeff_sqrt_var_quotient",
        d_cost=23.0,
        d_spread=5.5,
        d_min=13.5,
        d_max=None,
        base_weight=1.2,
        required_skills=frozenset(
            {
                "square_root_numeric",
                "outer_coeff",
                "variable_powers",
                "quotient_property",
                "rationalize",
            }
        ),
        tags=frozenset({"variables", "fraction_coeff", "quotient", "rationalize", "index_2"}),
    ),
)

_A2_FORMS: tuple[FormSpec, ...] = (
    FormSpec(
        "a2_sqrt_numeric_basic",
        d_cost=1.0,
        d_spread=3.5,
        d_min=0.0,
        d_max=6.5,
        base_weight=1.05,
        required_skills=frozenset({"square_root_numeric"}),
        tags=frozenset({"numeric", "index_2"}),
    ),
    FormSpec(
        "a2_cube_root_numeric",
        d_cost=4.0,
        d_spread=4.0,
        d_min=0.0,
        d_max=11.5,
        base_weight=1.2,
        required_skills=frozenset({"higher_roots"}),
        tags=frozenset({"numeric", "index_3"}),
    ),
    FormSpec(
        "a2_sqrt_var_single",
        d_cost=6.5,
        d_spread=4.5,
        d_min=2.5,
        d_max=13.5,
        base_weight=1.1,
        required_skills=frozenset({"square_root_numeric", "variable_powers"}),
        tags=frozenset({"variables", "single_var", "index_2"}),
    ),
    FormSpec(
        "a2_cube_root_var_single",
        d_cost=10.0,
        d_spread=4.5,
        d_min=3.5,
        d_max=16.5,
        base_weight=1.2,
        required_skills=frozenset({"higher_roots", "variable_powers"}),
        tags=frozenset({"variables", "single_var", "index_3"}),
    ),
    FormSpec(
        "a2_sqrt_var_two",
        d_cost=12.5,
        d_spread=5.0,
        d_min=5.0,
        d_max=17.5,
        base_weight=1.0,
        required_skills=frozenset({"square_root_numeric", "outer_coeff", "variable_powers"}),
        tags=frozenset({"variables", "two_var", "index_2"}),
    ),
    FormSpec(
        "a2_fourth_root_var",
        d_cost=14.0,
        d_spread=5.0,
        d_min=5.5,
        d_max=19.5,
        base_weight=1.1,
        required_skills=frozenset({"higher_roots", "variable_powers"}),
        tags=frozenset({"variables", "single_var", "index_4"}),
    ),
    FormSpec(
        "a2_cube_root_var_two",
        d_cost=16.0,
        d_spread=5.0,
        d_min=7.5,
        d_max=21.0,
        base_weight=1.1,
        required_skills=frozenset({"higher_roots", "variable_powers"}),
        tags=frozenset({"variables", "two_var", "index_3"}),
    ),
    FormSpec(
        "a2_coeff_nth_root_var",
        d_cost=19.5,
        d_spread=5.5,
        d_min=10.5,
        d_max=None,
        base_weight=1.05,
        required_skills=frozenset({"higher_roots", "outer_coeff", "variable_powers"}),
        tags=frozenset({"variables", "coeff", "two_var", "higher_index"}),
    ),
    FormSpec(
        "a2_nth_root_quotient",
        d_cost=20.5,
        d_spread=5.5,
        d_min=11.0,
        d_max=None,
        base_weight=1.15,
        required_skills=frozenset(
            {"higher_roots", "variable_powers", "quotient_property", "rationalize"}
        ),
        tags=frozenset({"variables", "quotient", "rationalize", "higher_index"}),
    ),
    FormSpec(
        "a2_frac_coeff_nth_root",
        d_cost=21.5,
        d_spread=5.5,
        d_min=12.0,
        d_max=None,
        base_weight=1.1,
        required_skills=frozenset(
            {"higher_roots", "outer_coeff", "fraction_reduce", "variable_powers"}
        ),
        tags=frozenset({"variables", "fraction_outer", "coeff", "higher_index"}),
    ),
    FormSpec(
        "a2_frac_coeff_nth_root_quotient",
        d_cost=23.5,
        d_spread=5.5,
        d_min=13.5,
        d_max=None,
        base_weight=1.2,
        required_skills=frozenset(
            {
                "higher_roots",
                "outer_coeff",
                "variable_powers",
                "quotient_property",
                "rationalize",
            }
        ),
        tags=frozenset({"variables", "fraction_coeff", "quotient", "rationalize", "higher_index"}),
    ),
)

_COURSE_FORMS: dict[str, tuple[FormSpec, ...]] = {
    "geo": _GEO_FORMS,
    "a1": _A1_FORMS,
    "a2": _A2_FORMS,
}


# ---------------------------------------------------------------------------
# Exact radical arithmetic & LaTeX rendering
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RadicalSpec:
    """Exact specification of (c_num / c_den) * root[index]((a * x^px * y^py) / (b * y^qy))."""

    index: int
    a: int
    b: int = 1
    c_num: int = 1
    c_den: int = 1
    px: int = 0
    py: int = 0
    qy: int = 0

    def domain_note_required(self) -> str:
        """Return 'positive' when even root has variables, 'nonzero_y' when odd root has y in den, else ''."""
        has_x = self.px > 0
        has_y = self.py > 0 or self.qy > 0
        if self.index % 2 == 0 and (has_x or has_y):
            if has_x and has_y:
                return "x, y > 0"
            return "x > 0" if has_x else "y > 0"
        if self.index % 2 == 1 and self.qy > 0:
            return "y \\neq 0"
        return ""

    def to_metadata(self) -> dict[str, int]:
        return {
            "index": self.index,
            "a": self.a,
            "b": self.b,
            "c_num": self.c_num,
            "c_den": self.c_den,
            "px": self.px,
            "py": self.py,
            "qy": self.qy,
        }


@dataclass(frozen=True)
class SimplifiedRadical:
    out_num: int
    out_den: int
    x_out: int
    y_out: int
    y_den_out: int
    index: int
    a_in: int
    x_in: int
    y_in: int


def prime_factor_exponents(n: int) -> dict[int, int]:
    """Return prime factorization ``{prime: exponent}`` for positive integer ``n``."""
    if n <= 0:
        raise ValueError(f"Expected positive integer, got {n}")
    exps: dict[int, int] = {}
    rem = int(n)
    p = 2
    while p * p <= rem:
        if rem % p == 0:
            exp = 0
            while rem % p == 0:
                rem //= p
                exp += 1
            exps[p] = exp
        p += 1 if p == 2 else 2
    if rem > 1:
        exps[rem] = 1
    return exps


def _factor_nth_power(n: int, index: int) -> tuple[int, int]:
    """Factor positive integer ``n`` as ``(outer ** index) * inner`` with ``inner`` nth-power-free."""
    if n <= 0:
        raise ValueError(f"Expected positive integer, got {n}")
    if n == 1:
        return 1, 1
    outer = 1
    inner = 1
    for p, exp in prime_factor_exponents(n).items():
        outer *= p ** (exp // index)
        inner *= p ** (exp % index)
    return outer, inner


def _rationalize_factor(b: int, index: int) -> tuple[int, int]:
    """Return minimal positive ``(mult, den_out)`` such that ``b * mult == den_out ** index``."""
    if b <= 1:
        return 1, 1
    mult = 1
    den_out = 1
    for p, exp in prime_factor_exponents(b).items():
        q = (exp + index - 1) // index
        need = q * index - exp
        den_out *= p**q
        mult *= p**need
    return mult, den_out


def simplify_radical_spec(spec: RadicalSpec) -> SimplifiedRadical:
    """Compute exact simplified radical components, including index reduction."""
    idx = spec.index
    if idx < 2:
        raise ValueError(f"index must be >= 2, got {idx}")
    if spec.b < 1 or spec.c_den < 1 or spec.c_num == 0 or spec.a == 0:
        raise ValueError(f"Invalid RadicalSpec: {spec}")
    if idx % 2 == 0 and spec.a < 0:
        raise ValueError(f"Even root cannot have negative radicand: {spec}")

    sign = -1 if (spec.a < 0 and idx % 2 == 1) else 1
    abs_a = abs(spec.a)

    mult, den_out = _rationalize_factor(spec.b, idx)
    num_rad = abs_a * mult

    y_den_out = (spec.qy + idx - 1) // idx if spec.qy > 0 else 0
    y_rad_extra = y_den_out * idx - spec.qy if spec.qy > 0 else 0

    a_out, a_in = _factor_nth_power(num_rad, idx)
    x_out, x_in = divmod(spec.px, idx)
    y_out, y_in = divmod(spec.py + y_rad_extra, idx)

    # Cancel any common y factor between outer numerator and outer denominator.
    if y_out > 0 and y_den_out > 0:
        y_cancel = min(y_out, y_den_out)
        y_out -= y_cancel
        y_den_out -= y_cancel

    # Reduce radical index when gcd(idx, prime_exponents(a_in), x_in, y_in) > 1.
    if a_in > 1 or x_in > 0 or y_in > 0:
        prime_exps = prime_factor_exponents(a_in)
        g = math.gcd(idx, *prime_exps.values(), x_in, y_in)
        if g > 1:
            idx //= g
            x_in //= g
            y_in //= g
            reduced_a = 1
            for p, exp in prime_exps.items():
                reduced_a *= p ** (exp // g)
            a_in = reduced_a

    out_num = spec.c_num * sign * a_out
    out_den = spec.c_den * den_out
    g_frac = math.gcd(abs(out_num), out_den)
    out_num //= g_frac
    out_den //= g_frac

    return SimplifiedRadical(
        out_num=out_num,
        out_den=out_den,
        x_out=x_out,
        y_out=y_out,
        y_den_out=y_den_out,
        index=idx,
        a_in=a_in,
        x_in=x_in,
        y_in=y_in,
    )


def _var_power_latex(var: str, exp: int) -> str:
    if exp <= 0:
        return ""
    if exp == 1:
        return var
    return f"{var}^{{{exp}}}"


def _var_power_text(var: str, exp: int) -> str:
    if exp <= 0:
        return ""
    if exp == 1:
        return var
    return f"{var}^{exp}"


def _monomial_latex(coef: int, px: int, py: int, *, omit_one_with_vars: bool = True) -> str:
    vars_part = _var_power_latex("x", px) + _var_power_latex("y", py)
    if not vars_part:
        return str(coef)
    if omit_one_with_vars:
        if coef == 1:
            return vars_part
        if coef == -1:
            return f"-{vars_part}"
    return f"{coef}{vars_part}"


def _monomial_text(coef: int, px: int, py: int, *, omit_one_with_vars: bool = True) -> str:
    vars_part = _var_power_text("x", px) + _var_power_text("y", py)
    if not vars_part:
        return str(coef)
    if omit_one_with_vars:
        if coef == 1:
            return vars_part
        if coef == -1:
            return f"-{vars_part}"
    return f"{coef}{vars_part}"


def _radical_symbol_latex(index: int, inner: str) -> str:
    if index == 2:
        return f"\\sqrt{{{inner}}}"
    return f"\\sqrt[{index}]{{{inner}}}"


def render_prompt_latex(spec: RadicalSpec) -> tuple[str, str]:
    """Return ``(prompt_latex, prompt_text)`` for a ``RadicalSpec``."""
    num_inner_latex = _monomial_latex(spec.a, spec.px, spec.py)
    num_inner_text = _monomial_text(spec.a, spec.px, spec.py)
    if spec.b > 1 or spec.qy > 0:
        den_inner_latex = _monomial_latex(spec.b, 0, spec.qy)
        den_inner_text = _monomial_text(spec.b, 0, spec.qy)
        inner_latex = f"\\frac{{{num_inner_latex}}}{{{den_inner_latex}}}"
        inner_text = f"({num_inner_text})/({den_inner_text})"
    else:
        inner_latex = num_inner_latex
        inner_text = num_inner_text

    rad_latex = _radical_symbol_latex(spec.index, inner_latex)
    rad_text = f"sqrt({inner_text})" if spec.index == 2 else f"root[{spec.index}]({inner_text})"

    neg = spec.c_num < 0
    abs_c = abs(spec.c_num)
    if spec.c_den == 1:
        if abs_c == 1:
            expr_latex = f"-{rad_latex}" if neg else rad_latex
            expr_text = f"-{rad_text}" if neg else rad_text
        else:
            prefix = f"-{abs_c}" if neg else str(abs_c)
            expr_latex = f"{prefix}{rad_latex}"
            expr_text = f"{prefix}*{rad_text}"
    else:
        num_outer_latex = rad_latex if abs_c == 1 else f"{abs_c}{rad_latex}"
        num_outer_text = rad_text if abs_c == 1 else f"{abs_c}*{rad_text}"
        frac = f"\\frac{{{num_outer_latex}}}{{{spec.c_den}}}"
        expr_latex = f"-{frac}" if neg else frac
        expr_text = (
            f"(-{num_outer_text})/{spec.c_den}" if neg else f"({num_outer_text})/{spec.c_den}"
        )

    note = spec.domain_note_required()
    if note:
        expr_latex = f"{expr_latex} \\; ({note})"
        expr_text = f"{expr_text} ({note.replace(chr(92) + 'neq', '!=')})"
    return expr_latex, expr_text


def render_prompt_outer_fraction_coeff(spec: RadicalSpec) -> tuple[str, str]:
    """Render ``(c_num / c_den) * sqrt[index](...)`` with fraction in front of the radical."""
    assert spec.c_den > 1
    num_inner_latex = _monomial_latex(spec.a, spec.px, spec.py)
    num_inner_text = _monomial_text(spec.a, spec.px, spec.py)
    if spec.b > 1 or spec.qy > 0:
        den_inner_latex = _monomial_latex(spec.b, 0, spec.qy)
        den_inner_text = _monomial_text(spec.b, 0, spec.qy)
        inner_latex = f"\\frac{{{num_inner_latex}}}{{{den_inner_latex}}}"
        inner_text = f"({num_inner_text})/({den_inner_text})"
    else:
        inner_latex = num_inner_latex
        inner_text = num_inner_text

    rad_latex = _radical_symbol_latex(spec.index, inner_latex)
    rad_text = f"sqrt({inner_text})" if spec.index == 2 else f"root[{spec.index}]({inner_text})"
    neg = spec.c_num < 0
    abs_c = abs(spec.c_num)
    frac = f"\\frac{{{abs_c}}}{{{spec.c_den}}}"
    expr_latex = f"-{frac}{rad_latex}" if neg else f"{frac}{rad_latex}"
    expr_text = f"-({abs_c}/{spec.c_den})*{rad_text}" if neg else f"({abs_c}/{spec.c_den})*{rad_text}"
    note = spec.domain_note_required()
    if note:
        expr_latex = f"{expr_latex} \\; ({note})"
        expr_text = f"{expr_text} ({note.replace(chr(92) + 'neq', '!=')})"
    return expr_latex, expr_text


def render_answer_latex(simp: SimplifiedRadical) -> str:
    """Render ``SimplifiedRadical`` into canonical textbook LaTeX."""
    neg = simp.out_num < 0
    abs_num = abs(simp.out_num)

    has_rad = not (simp.a_in == 1 and simp.x_in == 0 and simp.y_in == 0)
    rad_latex = ""
    if has_rad:
        inner = _monomial_latex(simp.a_in, simp.x_in, simp.y_in)
        rad_latex = _radical_symbol_latex(simp.index, inner)

    outer_vars = _var_power_latex("x", simp.x_out) + _var_power_latex("y", simp.y_out)
    if outer_vars or has_rad:
        coef_str = "" if abs_num == 1 else str(abs_num)
        num_body = f"{coef_str}{outer_vars}{rad_latex}"
    else:
        num_body = str(abs_num)

    den_vars = _var_power_latex("y", simp.y_den_out)
    if simp.out_den == 1 and not den_vars:
        return f"-{num_body}" if neg else num_body

    if den_vars:
        den_body = den_vars if simp.out_den == 1 else f"{simp.out_den}{den_vars}"
    else:
        den_body = str(simp.out_den)

    frac = f"\\frac{{{num_body}}}{{{den_body}}}"
    return f"-{frac}" if neg else frac


# ---------------------------------------------------------------------------
# Course resolution & constructive form builders
# ---------------------------------------------------------------------------


def _resolve_course_scope(topic: str) -> str:
    t = (topic or "").strip().lower()
    if t == "geo_review_simplifying_square_roots" or t.startswith("geo_"):
        return "geo"
    if t.startswith("a2_"):
        return "a2"
    return "a1"


def _resolve_difficulty(settings: dict[str, Any]) -> float:
    raw = settings.get("difficulty")
    if raw is not None:
        try:
            return clamp_difficulty(float(raw))
        except (TypeError, ValueError):
            pass
    tier = str(settings.get("difficulty_tier", "")).strip().lower()
    if tier in ("easy", "medium", "hard"):
        return {"easy": 2.0, "medium": 11.0, "hard": 20.0}[tier]
    return 6.0


def _normalize_range(min_value: int, max_value: int) -> tuple[int, int]:
    if min_value > max_value:
        return max_value, min_value
    return min_value, max_value


def _is_perfect_power(value: int, index: int) -> bool:
    if value < 0 and index % 2 == 0:
        return False
    av = abs(value)
    root = round(av ** (1.0 / index))
    return any(cand**index == av for cand in (max(0, root - 1), root, root + 1))


def _create_simplifiable_radicand(
    radicand_min: int,
    radicand_max: int,
    *,
    index: int = 2,
    rng: random.Random,
    material_d: float = 0.0,
) -> int:
    min_val, max_val = _normalize_range(max(4, radicand_min), max(12, radicand_max))
    if index == 2:
        candidates: list[int] = []
        max_k = int((max_val // 2) ** 0.5)
        for k in range(2, max(2, max_k) + 1):
            k2 = k * k
            for s in _SQUARE_FREE_BASES:
                val = k2 * s
                if min_val <= val <= max_val and not _is_perfect_power(val, 2):
                    candidates.append(val)
        if candidates:
            return rng.choice(candidates)
        outer = rng.randint(2, min(10, 4 + int(material_d)))
        inner = rng.choice(_SQUARE_FREE_BASES[:12])
        return outer * outer * inner

    bases_idx = _CUBE_FREE_BASES if index == 3 else (_FOURTH_FREE_BASES if index == 4 else _FIFTH_FREE_BASES)
    outer_hi = 5 if index == 3 else (3 if index == 4 else 3)
    outer = rng.randint(2, outer_hi)
    inner = rng.choice(bases_idx[:10])
    return (outer**index) * inner


def _create_irreducible_radicand(
    radicand_min: int,
    radicand_max: int,
    *,
    index: int = 2,
    rng: random.Random,
) -> int:
    min_val, max_val = _normalize_range(max(2, radicand_min), max(6, radicand_max))
    for _ in range(200):
        cand = rng.randint(min_val, max_val)
        out, _ = _factor_nth_power(cand, index)
        if out == 1 and not _is_perfect_power(cand, index):
            return cand
    return rng.choice(_SQUARE_FREE_BASES)


def _pick_outer_coeff(
    rng: random.Random,
    *,
    material_d: float,
    allow_negative: bool = True,
    hi_cap: int = 9,
) -> int:
    hi = min(hi_cap, 4 + int(material_d * 0.7))
    mag = rng.randint(2, max(3, hi))
    if allow_negative and material_d >= 2.5 and rng.random() < 0.35:
        return -mag
    return mag


def _pick_nth_radicand_components(
    rng: random.Random,
    *,
    index: int,
    material_d: float,
    allow_negative: bool = False,
    force_extract_factor: bool = True,
    with_vars: bool = False,
    min_outer: int = 2,
) -> int:
    """Build a textbook-clean integer ``a`` with ``|a| = outer^index * inner``."""
    if index == 2:
        if with_vars:
            outer_pool = [2, 3, 4] if material_d < 3.5 else [k for k in (3, 4, 5, 6, 7) if k >= min_outer]
            inner_pool = _SQUARE_FREE_BASES[:8] if material_d < 4.0 else _SQUARE_FREE_BASES[:12]
        else:
            outer_pool = [2, 3, 4, 5] if material_d < 3.5 else [k for k in (3, 4, 5, 6, 7, 8) if k >= min_outer]
            inner_pool = _SQUARE_FREE_BASES[:8] if material_d < 4.0 else _SQUARE_FREE_BASES[:12]
        outer = rng.choice(outer_pool or [3, 4]) if force_extract_factor else rng.choice([1, 2, 3, 4])
        inner = rng.choice(inner_pool)
        return (outer * outer) * inner
    if index == 3:
        outer_pool = [2, 3] if material_d < 4.0 else [2, 3, 4, 5]
        inner_pool = _CUBE_FREE_BASES[:10]
        outer = rng.choice(outer_pool) if force_extract_factor else rng.choice([1, 2, 3])
        inner = rng.choice(inner_pool)
        val = (outer**3) * inner
    elif index == 4:
        outer = rng.choice([2, 3] if material_d >= 3.5 else [2]) if force_extract_factor else rng.choice([1, 2])
        inner = rng.choice(_FOURTH_FREE_BASES[:8])
        val = (outer**4) * inner
    else:
        outer = rng.choice([2, 3] if material_d >= 3.0 else [2]) if (force_extract_factor or rng.random() < 0.7) else 1
        inner = rng.choice(_FIFTH_FREE_BASES)
        val = (outer**index) * inner

    if allow_negative and index % 2 == 1 and rng.random() < 0.45:
        val = -val
    return val


def _pick_var_exp(
    rng: random.Random,
    *,
    index: int,
    material_d: float,
    min_exp: int = 2,
    prefer_remainder: bool = False,
) -> int:
    lo = max(index, min_exp)
    hi = min(13, lo + 3 + int(material_d * 0.6))
    for _ in range(8):
        exp = rng.randint(lo, max(lo + 1, hi))
        if not prefer_remainder or exp % index != 0:
            return exp
    return lo + 1


def _pick_coprime_num_den(
    rng: random.Random,
    *,
    num_pool: tuple[int, ...] | list[int],
    den_pool: tuple[int, ...] | list[int],
) -> tuple[int, int]:
    pairs = [(a, b) for a in num_pool for b in den_pool if math.gcd(abs(a), b) == 1]
    if pairs:
        return rng.choice(pairs)
    return 5, 12


def _build_form_question(
    form_id: str,
    *,
    d: float,
    material_d: float,
    rng: random.Random,
    radicand_min: int,
    radicand_max: int,
    explicit_index: int | None,
) -> tuple[RadicalSpec, str, str, str]:
    """Construct ``(spec, prompt_latex, prompt_text, answer_latex)`` for a chosen ``form_id``."""
    idx = explicit_index if explicit_index is not None else 2
    use_outer_frac_prefix = False

    if form_id in ("geo_sqrt_basic", "a1_sqrt_numeric_basic", "a2_sqrt_numeric_basic"):
        lo = max(8, radicand_min)
        hi = min(max(lo + 20, radicand_max), 96) if d < 6.0 else radicand_max
        rad = _create_simplifiable_radicand(lo, hi, index=idx, rng=rng, material_d=material_d)
        spec = RadicalSpec(index=idx, a=rad)

    elif form_id == "geo_sqrt_multi":
        outer = rng.choice([6, 7, 8, 9, 10])
        inner = rng.choice([2, 3, 5, 6, 7])
        spec = RadicalSpec(index=2, a=(outer * outer) * inner)

    elif form_id in ("geo_coeff_sqrt", "a1_coeff_sqrt_numeric"):
        c = _pick_outer_coeff(rng, material_d=material_d, allow_negative=(d >= 5.0))
        rad = _pick_nth_radicand_components(rng, index=2, material_d=material_d)
        spec = RadicalSpec(index=2, a=rad, c_num=c)

    elif form_id == "geo_frac_sqrt_reduce":
        outer = rng.choice([2, 3, 4, 5, 6])
        inner = rng.choice(_SQUARE_FREE_BASES[:10])
        div_choices = [g for g in range(2, outer + 1) if outer % g == 0]
        g = rng.choice(div_choices)
        c_den = g * rng.choice([1, 2, 3, 5])
        spec = RadicalSpec(index=2, a=(outer * outer) * inner, c_den=c_den)

    elif form_id == "geo_sqrt_frac_square_den":
        if d < 10.0:
            den_root = rng.choice([2, 3, 4, 5])
            outer_choices = [2, 3]
            inner_choices = [2, 3, 5, 6, 7]
        else:
            den_root = rng.randint(4, min(9, 5 + int(material_d * 0.6)))
            outer_choices = [3, 4, 5]
            inner_choices = list(_SQUARE_FREE_BASES[:10])
        den = den_root * den_root
        candidates = [
            o * o * s
            for o in outer_choices
            for s in inner_choices
            if math.gcd(o * o * s, den) == 1
        ]
        num = rng.choice(candidates) if candidates else 18
        if math.gcd(num, den) != 1:
            num, den = 18, 25
        spec = RadicalSpec(index=2, a=num, b=den)

    elif form_id == "geo_frac_coeff_outer_sqrt":
        outer = rng.choice([3, 4, 5, 6] if d >= 14.0 else [2, 3, 4, 5])
        inner = rng.choice(_SQUARE_FREE_BASES[:10])
        c_den = rng.choice([2, 3, 4, 5, 6, 8, 9, 10])
        c_num = rng.choice([p for p in range(1, c_den + 4) if math.gcd(p, c_den) == 1])
        if d >= 12.0 and rng.random() < 0.35:
            c_num = -c_num
        spec = RadicalSpec(index=2, a=(outer * outer) * inner, c_num=c_num, c_den=c_den)
        use_outer_frac_prefix = True

    elif form_id in ("geo_frac_coeff_sqrt_reduce", "geo_frac_coeff_sqrt_hard"):
        outer = rng.choice([5, 6, 7, 8, 9] if form_id == "geo_frac_coeff_sqrt_hard" else [3, 4, 5, 6])
        inner = rng.choice(_SQUARE_FREE_BASES[:10])
        div_choices = [g for g in range(2, outer + 1) if outer % g == 0]
        g = rng.choice(div_choices)
        c_den = g * rng.choice([2, 3, 4, 5])
        c_num_candidates = [p for p in range(2, 11) if math.gcd(p, c_den) == 1]
        c_num = rng.choice(c_num_candidates or [1])
        if d >= 14.0 or rng.random() < 0.45:
            c_num = -c_num if rng.random() < 0.45 else c_num
        spec = RadicalSpec(index=2, a=(outer * outer) * inner, c_num=c_num, c_den=c_den)

    elif form_id in ("geo_sqrt_frac_rationalize", "a1_sqrt_frac_numeric"):
        if form_id == "a1_sqrt_frac_numeric" and d < 10.0 and rng.random() < 0.5:
            den_pool: tuple[int, ...] = (4, 9, 16, 25, 36, 49)
            num_pool: tuple[int, ...] = (12, 18, 20, 27, 28, 32, 45, 50, 75)
        else:
            den_pool = _GEO_HI_NONSQUARE_DENS
            num_pool = _GEO_HI_EXTRACTABLE_NUMS
        num, den = _pick_coprime_num_den(rng, num_pool=num_pool, den_pool=den_pool)
        spec = RadicalSpec(index=2, a=num, b=den)

    elif form_id == "geo_coeff_sqrt_frac":
        num, den = _pick_coprime_num_den(
            rng, num_pool=_GEO_HI_EXTRACTABLE_NUMS, den_pool=_GEO_HI_NONSQUARE_DENS
        )
        c_num = _pick_outer_coeff(rng, material_d=material_d, allow_negative=True, hi_cap=9)
        spec = RadicalSpec(index=2, a=num, b=den, c_num=c_num)

    elif form_id == "geo_frac_coeff_sqrt_frac":
        num, den = _pick_coprime_num_den(
            rng, num_pool=_GEO_HI_EXTRACTABLE_NUMS, den_pool=_GEO_HI_NONSQUARE_DENS
        )
        c_den = rng.choice([2, 3, 4, 5, 6, 8])
        c_num = rng.choice([p for p in range(2, 9) if math.gcd(p, c_den) == 1] or [1])
        if rng.random() < 0.4:
            c_num = -c_num
        spec = RadicalSpec(index=2, a=num, b=den, c_num=c_num, c_den=c_den)
        use_outer_frac_prefix = True

    elif form_id == "a1_sqrt_var_single":
        rad = _pick_nth_radicand_components(
            rng, index=2, material_d=material_d, force_extract_factor=(rng.random() < 0.7), with_vars=True
        )
        px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=2)
        spec = RadicalSpec(index=2, a=rad, px=px)

    elif form_id == "a1_coeff_sqrt_var_single":
        c = _pick_outer_coeff(rng, material_d=material_d, allow_negative=(d >= 10.0))
        rad = _pick_nth_radicand_components(rng, index=2, material_d=material_d, with_vars=True)
        px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=2)
        spec = RadicalSpec(index=2, a=rad, c_num=c, px=px)

    elif form_id == "a1_frac_sqrt_reduce":
        outer = rng.choice([3, 4, 5, 6])
        inner = rng.choice(_SQUARE_FREE_BASES[:10])
        g = rng.choice([k for k in range(2, outer + 1) if outer % k == 0])
        c_den = g * rng.choice([1, 2, 3])
        px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=3)
        spec = RadicalSpec(index=2, a=(outer * outer) * inner, c_den=c_den, px=px)

    elif form_id == "a1_sqrt_var_two":
        rad = _pick_nth_radicand_components(rng, index=2, material_d=material_d, with_vars=True)
        px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=3)
        py = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=3)
        spec = RadicalSpec(index=2, a=rad, px=px, py=py)

    elif form_id == "a1_coeff_sqrt_var_two":
        if d >= 16.0 and rng.random() < 0.45:
            c_den = rng.choice([2, 3, 4, 5])
            c_num = rng.choice([p for p in range(2, 8) if math.gcd(p, c_den) == 1] or [1])
            if rng.random() < 0.35:
                c_num = -c_num
            use_outer_frac_prefix = True
        else:
            c_den = 1
            c_num = _pick_outer_coeff(rng, material_d=material_d, allow_negative=True)
        rad = _pick_nth_radicand_components(
            rng, index=2, material_d=material_d, with_vars=True, min_outer=(4 if d >= 16.0 else 2)
        )
        px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=5 if d >= 16.0 else 3, prefer_remainder=True)
        py = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=4 if d >= 16.0 else 2, prefer_remainder=True)
        spec = RadicalSpec(index=2, a=rad, c_num=c_num, c_den=c_den, px=px, py=py)

    elif form_id == "a1_sqrt_var_quotient":
        if d >= 14.0:
            num, den = _pick_coprime_num_den(
                rng, num_pool=_GEO_HI_EXTRACTABLE_NUMS, den_pool=_GEO_HI_NONSQUARE_DENS
            )
            qy = rng.choice([1, 3, 5])
            px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=5, prefer_remainder=True)
        else:
            num, den = _pick_coprime_num_den(
                rng,
                num_pool=(12, 18, 20, 27, 28, 32, 45, 50),
                den_pool=(8, 9, 12, 18, 25, 27),
            )
            qy = rng.randint(1, 5)
            px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=3)
        spec = RadicalSpec(index=2, a=num, b=den, px=px, qy=qy)

    elif form_id == "a1_frac_coeff_sqrt_var":
        outer = rng.choice([4, 5, 6, 7] if d >= 16.0 else [3, 4, 5, 6])
        inner = rng.choice(_SQUARE_FREE_BASES[:10])
        g = rng.choice([k for k in range(2, outer + 1) if outer % k == 0])
        c_den = g * rng.choice([2, 3, 5])
        c_num = rng.choice([p for p in range(2, 9) if math.gcd(p, c_den) == 1] or [1])
        if rng.random() < 0.35:
            c_num = -c_num
        px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=5 if d >= 16.0 else 3, prefer_remainder=True)
        py = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=4 if d >= 16.0 else 2, prefer_remainder=True)
        spec = RadicalSpec(index=2, a=(outer * outer) * inner, c_num=c_num, c_den=c_den, px=px, py=py)

    elif form_id == "a1_frac_coeff_sqrt_var_quotient":
        num, den = _pick_coprime_num_den(
            rng, num_pool=_GEO_HI_EXTRACTABLE_NUMS, den_pool=_GEO_HI_NONSQUARE_DENS
        )
        c_den = rng.choice([2, 3, 4, 5, 6])
        c_num = rng.choice([p for p in range(2, 9) if math.gcd(p, c_den) == 1] or [1])
        if rng.random() < 0.4:
            c_num = -c_num
        px = _pick_var_exp(rng, index=2, material_d=material_d, min_exp=5, prefer_remainder=True)
        qy = rng.choice([1, 3, 5])
        spec = RadicalSpec(index=2, a=num, b=den, c_num=c_num, c_den=c_den, px=px, qy=qy)
        use_outer_frac_prefix = True

    elif form_id == "a2_cube_root_numeric":
        idx = explicit_index if explicit_index is not None else 3
        rad = _pick_nth_radicand_components(
            rng, index=idx, material_d=material_d, allow_negative=(d >= 3.0)
        )
        spec = RadicalSpec(index=idx, a=rad)

    elif form_id == "a2_sqrt_var_single":
        idx = explicit_index if explicit_index is not None else 2
        rad = _pick_nth_radicand_components(
            rng, index=idx, material_d=material_d, allow_negative=(idx % 2 == 1), with_vars=True
        )
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx)
        spec = RadicalSpec(index=idx, a=rad, px=px)

    elif form_id == "a2_cube_root_var_single":
        idx = explicit_index if explicit_index is not None else 3
        rad = _pick_nth_radicand_components(
            rng, index=idx, material_d=material_d, allow_negative=True
        )
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx)
        spec = RadicalSpec(index=idx, a=rad, px=px)

    elif form_id == "a2_fourth_root_var":
        idx = explicit_index if explicit_index is not None else 4
        rad = _pick_nth_radicand_components(rng, index=idx, material_d=material_d)
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx, prefer_remainder=True)
        spec = RadicalSpec(index=idx, a=rad, px=px)

    elif form_id == "a2_sqrt_var_two":
        idx = explicit_index if explicit_index is not None else 2
        c = _pick_outer_coeff(rng, material_d=material_d, allow_negative=True)
        rad = _pick_nth_radicand_components(
            rng, index=idx, material_d=material_d, allow_negative=(idx % 2 == 1), with_vars=True
        )
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx)
        py = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx)
        spec = RadicalSpec(index=idx, a=rad, c_num=c, px=px, py=py)

    elif form_id == "a2_cube_root_var_two":
        idx = explicit_index if explicit_index is not None else 3
        rad = _pick_nth_radicand_components(
            rng, index=idx, material_d=material_d, allow_negative=True
        )
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx)
        py = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx)
        spec = RadicalSpec(index=idx, a=rad, px=px, py=py)

    elif form_id == "a2_coeff_nth_root_var":
        idx = explicit_index if explicit_index is not None else rng.choice([3, 4, 5])
        c = _pick_outer_coeff(rng, material_d=material_d, allow_negative=True)
        rad = _pick_nth_radicand_components(
            rng, index=idx, material_d=material_d, allow_negative=(idx % 2 == 1)
        )
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx + 1, prefer_remainder=True)
        py = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx + 1, prefer_remainder=True)
        spec = RadicalSpec(index=idx, a=rad, c_num=c, px=px, py=py)

    elif form_id == "a2_nth_root_quotient":
        idx = explicit_index if explicit_index is not None else rng.choice([3, 4])
        if idx == 2:
            num, den = _pick_coprime_num_den(
                rng, num_pool=_GEO_HI_EXTRACTABLE_NUMS, den_pool=_GEO_HI_NONSQUARE_DENS
            )
            qy = rng.choice([1, 3, 5])
        elif idx == 3:
            # Strictly non-cube denominators (never 8, 27, 64, 125) and extractable cube numerators.
            num, den = _pick_coprime_num_den(
                rng,
                num_pool=(16, 24, 40, 54, 81, 108, 128, 135, 162, 192, 250),
                den_pool=(4, 9, 12, 18, 25, 36, 45, 50, 54, 75),
            )
            qy = rng.choice([1, 2, 4, 5])
        else:
            # Strictly non-4th-power denominators (never 16, 81) and extractable 4th-power numerators.
            num, den = _pick_coprime_num_den(
                rng,
                num_pool=(32, 48, 80, 96, 112, 162, 243, 405),
                den_pool=(8, 12, 27, 32, 48, 54, 72),
            )
            qy = rng.choice([1, 2, 3, 5])
        if idx % 2 == 1 and rng.random() < 0.4:
            num = -num
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx + 2, prefer_remainder=True)
        spec = RadicalSpec(index=idx, a=num, b=den, px=px, qy=qy)

    elif form_id == "a2_frac_coeff_nth_root":
        idx = explicit_index if explicit_index is not None else rng.choice([3, 4])
        if idx == 2:
            outer = rng.choice([4, 5, 6, 7])
            inner = rng.choice(_SQUARE_FREE_BASES[:10])
        elif idx == 3:
            outer = rng.choice([2, 3, 4, 5])
            inner = rng.choice(_CUBE_FREE_BASES[:9])
        else:
            outer = rng.choice([2, 3])
            inner = rng.choice(_FOURTH_FREE_BASES[:7])
        g = rng.choice([k for k in range(2, outer + 1) if outer % k == 0])
        c_den = g * rng.choice([2, 3, 5])
        c_num = rng.choice([p for p in range(2, 9) if math.gcd(p, c_den) == 1] or [1])
        if rng.random() < 0.35:
            c_num = -c_num
        rad = (outer**idx) * inner
        if idx % 2 == 1 and rng.random() < 0.35:
            rad = -rad
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx + 1, prefer_remainder=True)
        py = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx + 1, prefer_remainder=True)
        spec = RadicalSpec(index=idx, a=rad, c_num=c_num, c_den=c_den, px=px, py=py)

    else:  # a2_frac_coeff_nth_root_quotient
        idx = explicit_index if explicit_index is not None else rng.choice([3, 4])
        if idx == 2:
            num, den = _pick_coprime_num_den(
                rng, num_pool=_GEO_HI_EXTRACTABLE_NUMS, den_pool=_GEO_HI_NONSQUARE_DENS
            )
            qy = rng.choice([1, 3, 5])
        elif idx == 3:
            num, den = _pick_coprime_num_den(
                rng,
                num_pool=(16, 24, 40, 54, 81, 108, 128, 135, 162, 250),
                den_pool=(4, 9, 12, 18, 25, 36, 45, 50, 75),
            )
            qy = rng.choice([1, 2, 4, 5])
        else:
            num, den = _pick_coprime_num_den(
                rng,
                num_pool=(32, 48, 80, 96, 112, 162, 243, 405),
                den_pool=(8, 12, 27, 32, 48, 54, 72),
            )
            qy = rng.choice([1, 2, 3, 5])
        if idx % 2 == 1 and rng.random() < 0.45:
            num = -num
        c_den = rng.choice([2, 3, 4, 5, 6])
        c_num = rng.choice([p for p in range(2, 9) if math.gcd(p, c_den) == 1] or [1])
        if rng.random() < 0.4:
            c_num = -c_num
        px = _pick_var_exp(rng, index=idx, material_d=material_d, min_exp=idx + 2, prefer_remainder=True)
        spec = RadicalSpec(index=idx, a=num, b=den, c_num=c_num, c_den=c_den, px=px, qy=qy)
        use_outer_frac_prefix = True

    if use_outer_frac_prefix:
        prompt_latex, prompt_text = render_prompt_outer_fraction_coeff(spec)
    else:
        prompt_latex, prompt_text = render_prompt_latex(spec)
    simplified = simplify_radical_spec(spec)
    answer_latex = render_answer_latex(simplified)
    return spec, prompt_latex, prompt_text, answer_latex


def _eligible_forms_for_explicit_index(
    forms: tuple[FormSpec, ...],
    explicit_index: int | None,
) -> tuple[FormSpec, ...]:
    if explicit_index is None:
        return forms
    if explicit_index == 2:
        filtered = tuple(
            f for f in forms if "index_2" in f.tags or "higher_index" in f.tags
        )
        return filtered or forms
    if explicit_index == 3:
        filtered = tuple(
            f for f in forms if "index_3" in f.tags or "higher_index" in f.tags
        )
        return filtered or forms
    if explicit_index == 4:
        filtered = tuple(
            f for f in forms if "index_4" in f.tags or "higher_index" in f.tags
        )
        return filtered or forms
    filtered = tuple(f for f in forms if "higher_index" in f.tags)
    return filtered or forms


@register
class RadicalSimplificationQuestionType(QuestionType):
    id = "radical_simplification"
    name = "Simplifying single radicals"
    category = "Algebra 1 — Radical Expressions"
    description = "Simplify square roots and nth roots by factoring out perfect powers."
    instruction_latex = "\\text{Simplify.}"
    instruction_text = "Simplify."

    def settings_schema(self):
        return schema_for_generator(self.id)

    def generate(self, settings: dict) -> list[Question]:
        count = int(settings.get("count", 10))
        include_answer_key = bool(settings.get("include_answer_key", False))
        params = radical_params_from_settings(settings)

        topic = str(settings.get("_topic") or settings.get("topic") or self.id)
        course_scope = _resolve_course_scope(topic)
        d = _resolve_difficulty(settings)

        explicit_index: int | None = None
        if course_scope == "a2" and settings.get("radical_index") is not None:
            explicit_index = max(2, min(5, int(settings["radical_index"])))
        elif course_scope in ("geo", "a1"):
            explicit_index = 2

        if course_scope == "geo":
            default_skills = (
                "square_root_numeric",
                "outer_coeff",
                "fraction_reduce",
                "quotient_property",
                "rationalize",
            )
        elif course_scope == "a1":
            default_skills = (
                "square_root_numeric",
                "outer_coeff",
                "variable_powers",
                "fraction_reduce",
                "quotient_property",
                "rationalize",
            )
        else:
            default_skills = (
                "square_root_numeric",
                "higher_roots",
                "outer_coeff",
                "variable_powers",
                "fraction_reduce",
                "quotient_property",
                "rationalize",
            )

        policy = resolve_skill_policy(settings, default_skills=default_skills)
        base_forms = _COURSE_FORMS[course_scope]
        forms = _eligible_forms_for_explicit_index(
            base_forms,
            explicit_index if course_scope == "a2" else None,
        )

        used_form_counts: dict[str, int] = {}
        seen_prompts: set[str] = set()
        questions: list[Question] = []

        for item_idx in range(count):
            rng = resolve_rng(
                settings,
                salt=f"radical_simplification:{topic}:{course_scope}:d={d:.3f}:idx={item_idx}",
            )

            if not params.require_simplifiable:
                idx = explicit_index if explicit_index is not None else 2
                rad = _create_irreducible_radicand(
                    params.radicand_min, params.radicand_max, index=idx, rng=rng
                )
                spec = RadicalSpec(index=idx, a=rad)
                prompt_latex, prompt_text = render_prompt_latex(spec)
                answer_latex = prompt_latex if include_answer_key else None
                form_id = "irreducible_radical"
                split_meta = {
                    "target_d": round(d, 3),
                    "core_d": round(d, 3),
                    "material_d": 0.0,
                    "composition_d": 0.0,
                }
            else:
                split = split_difficulty_budget(d, rng=rng, allow_composition=True)
                form = select_form(
                    forms,
                    d=d,
                    rng=rng,
                    skill_policy=policy,
                    used_form_counts=used_form_counts,
                    settings=settings,
                )
                form_id = form.form_id
                split_meta = split.to_metadata()

                spec, prompt_latex, prompt_text, raw_answer = _build_form_question(
                    form_id,
                    d=d,
                    material_d=split.material_d,
                    rng=rng,
                    radicand_min=params.radicand_min,
                    radicand_max=params.radicand_max,
                    explicit_index=explicit_index if course_scope == "a2" else None,
                )
                for _ in range(8):
                    if prompt_latex not in seen_prompts:
                        break
                    spec, prompt_latex, prompt_text, raw_answer = _build_form_question(
                        form_id,
                        d=d,
                        material_d=split.material_d,
                        rng=rng,
                        radicand_min=params.radicand_min,
                        radicand_max=params.radicand_max,
                        explicit_index=explicit_index if course_scope == "a2" else None,
                    )
                seen_prompts.add(prompt_latex)
                answer_latex = raw_answer if include_answer_key else None

            simplified = simplify_radical_spec(spec)
            questions.append(
                Question(
                    id=str(uuid.uuid4()),
                    topic=topic,
                    prompt_latex=prompt_latex,
                    prompt_text=prompt_text,
                    answer_latex=answer_latex,
                    metadata={
                        "skeleton_pattern": "RadicalSimplify",
                        "primitive_engine": "radical_simplification",
                        "course_scope": course_scope,
                        "form_id": form_id,
                        "difficulty_split": split_meta,
                        "radical_spec": spec.to_metadata(),
                        "radicand": spec.a,
                        "simplified_coefficient": simplified.out_num,
                        "radical_index": spec.index,
                        "simplified_radical_index": simplified.index,
                    },
                )
            )

        return questions
