"""Constructive Calc-1 apps of differentiation (OpenStax Vol 1 Ch.4 / §3.4).

Leaves that were on ``calculus_foundations`` stubs. Each sampler builds a
polynomial whose critical / inflection / Newton data is known, so answers are
not metadata pads.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Callable, Literal

from question_engine.generators.utils import (
    format_linear_latex,
    format_monomial_latex,
    format_polynomial_latex,
    frac_latex,
)
from question_engine.settings.params import calc_application_structure_from_continuous

Kind = Literal[
    "relative_extrema",
    "absolute_extrema",
    "concavity",
    "newtons_method",
    "motion",
    "motion_integral",
    "area_under_curve",
    "area_between_curves",
    "volume_disk_washer",
    "volume_shell",
    "volume_cross_sections",
    "def_int_mean_value",
    "riemann_sum_tables",
    "riemann_approximate_area",
    "de_intro",
    "slope_field",
    "separable",
    "growth_decay",
    "optimization",
    "increase_decrease",
    "mean_value",
    "rolles",
    "curve_sketching",
    "graphical_f_fp",
    "related_rates",
    "differentials",
    "linear_approximation",
    "tangent_normal",
]


@dataclass(frozen=True)
class AppDiffItem:
    prompt_latex: str
    answer_latex: str
    label: str
    form_id: str
    metadata: dict[str, Any] = field(default_factory=dict)


def _d(settings: dict[str, Any]) -> float:
    try:
        return max(0.0, float(settings.get("difficulty") or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _cubic_odd(rng: random.Random) -> tuple[int, int, str]:
    """f = x^3 - 3 a^2 x + c with integer a≥1. Crit ±a; f'' = 6x."""
    a = rng.randint(1, 4)
    c = rng.choice([0, 1, -1, 2, -2])
    aa = 3 * a * a
    body = rf"x^{{3}}-{aa}x" if c == 0 else (
        rf"x^{{3}}-{aa}x+{c}" if c > 0 else rf"x^{{3}}-{aa}x-{abs(c)}"
    )
    return a, c, body


def _poly_eval(coeffs: list[int], x: int) -> int:
    v = 0
    for a in coeffs:
        v = v * x + a
    return v


def _shifted_cubic_integer_crits(
    rng: random.Random,
) -> tuple[int, int, int, list[int]]:
    """Ex. 4.17: integer crits p<q, f'=3(x-p)(x-q), p+q even so coeffs are ints."""
    p, q = rng.choice(((-1, 3), (-2, 4), (-3, 1), (-4, 2), (-1, 5), (-5, 1)))
    c = rng.choice([0, 1, -1, -2])
    a_coef = (3 * (p + q)) // 2
    b_coef = 3 * p * q
    return p, q, c, [1, -a_coef, b_coef, c]


RELATIVE_EXTREMA_GENERATOR = "relative_extrema"

_EXTREMA_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("parabola_vertex",),
    "medium": ("parabola_vertex", "cubic_first_derivative_test"),
    "hard": ("cubic_first_derivative_test", "cubic_shifted_extrema"),
    "expert": ("cubic_shifted_extrema",),
}


def relative_extrema_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _EXTREMA_BANDS["easy"]
    if d < 16.0:
        return _EXTREMA_BANDS["medium"]
    if d < 20.0:
        return _EXTREMA_BANDS["hard"]
    return _EXTREMA_BANDS["expert"]


def _extrema_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [RELATIVE_EXTREMA_GENERATOR],
        }
        for fid in forms
    ]


def _sample_parabola_vertex(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: f=(x-h)^2-k, relative min at the vertex."""
    h = rng.randint(1, 5)
    k = rng.randint(1, 6)
    prompt = rf"\text{{Find the relative minimum of }}f(x)=(x-{h})^{{2}}-{k}."
    answer = rf"\text{{relative minimum }}-{k}\text{{ at }}x={h}"
    return AppDiffItem(
        prompt, answer, "relative extrema", "parabola_vertex",
        {"h": h, "k": k},
    )


def _sample_cubic_odd_extrema(rng: random.Random) -> AppDiffItem:
    """Reuse ``_cubic_odd``: crits ±a. Mid-D leftover."""
    a, c, body = _cubic_odd(rng)
    ymax = 2 * a**3 + c
    ymin = -2 * a**3 + c
    prompt = rf"\text{{Find the relative extrema of }}f(x)={body}."
    answer = (
        rf"\text{{rel max }}{ymax}\text{{ at }}x={-a};"
        rf"\text{{ rel min }}{ymin}\text{{ at }}x={a}"
    )
    return AppDiffItem(
        prompt, answer, "relative extrema", "cubic_first_derivative_test",
        {"a": a, "c": c},
    )


def _sample_cubic_shifted_extrema(rng: random.Random) -> AppDiffItem:
    """Ex. 4.17 shape: integer crits p<q; rel max at p, rel min at q."""
    p, q, c, coeffs = _shifted_cubic_integer_crits(rng)
    body = format_polynomial_latex(coeffs, variable="x")
    ymax = _poly_eval(coeffs, p)
    ymin = _poly_eval(coeffs, q)
    prompt = rf"\text{{Find the relative extrema of }}f(x)={body}."
    answer = (
        rf"\text{{rel max }}{ymax}\text{{ at }}x={p};"
        rf"\text{{ rel min }}{ymin}\text{{ at }}x={q}"
    )
    return AppDiffItem(
        prompt, answer, "relative extrema", "cubic_shifted_extrema",
        {"p": p, "q": q, "c": c},
    )


_EXTREMA_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "parabola_vertex": _sample_parabola_vertex,
    "cubic_first_derivative_test": _sample_cubic_odd_extrema,
    "cubic_shifted_extrema": _sample_cubic_shifted_extrema,
}


def sample_relative_extrema(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """First-derivative test. High D unlocks Ex. 4.17 shifted crits."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = relative_extrema_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _extrema_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _EXTREMA_BUILDERS:
        fid = forms[0]
    item = _EXTREMA_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": RELATIVE_EXTREMA_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": RELATIVE_EXTREMA_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


ABSOLUTE_EXTREMA_GENERATOR = "absolute_extrema"

_ABS_EXTREMA_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("closed_interval_parabola",),
    "medium": ("closed_interval_parabola", "closed_interval_cubic"),
    "hard": ("closed_interval_cubic", "closed_interval_shifted_cubic"),
    "expert": ("closed_interval_shifted_cubic",),
}


def absolute_extrema_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _ABS_EXTREMA_BANDS["easy"]
    if d < 16.0:
        return _ABS_EXTREMA_BANDS["medium"]
    if d < 20.0:
        return _ABS_EXTREMA_BANDS["hard"]
    return _ABS_EXTREMA_BANDS["expert"]


def _abs_extrema_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [ABSOLUTE_EXTREMA_GENERATOR],
        }
        for fid in forms
    ]


def _closed_interval_answer(vals: dict[int, int]) -> str:
    mn = min(vals.values())
    mx = max(vals.values())
    xmins = ", ".join(str(x) for x in sorted(x for x, v in vals.items() if v == mn))
    xmaxs = ", ".join(str(x) for x in sorted(x for x, v in vals.items() if v == mx))
    return (
        rf"\text{{abs min }}{mn}\text{{ at }}x={xmins};"
        rf"\text{{ abs max }}{mx}\text{{ at }}x={xmaxs}"
    )


def _sample_closed_interval_parabola(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: f=x^2 on [0,b] (vertex at the left endpoint)."""
    b = rng.randint(2, 5)
    prompt = (
        rf"\text{{Find the absolute extrema of }}f(x)=x^{{2}}"
        rf"\text{{ on }}[0,{b}]."
    )
    answer = _closed_interval_answer({0: 0, b: b * b})
    return AppDiffItem(
        prompt, answer, "absolute extrema", "closed_interval_parabola",
        {"b": b, "interval": (0, b)},
    )


def _sample_closed_interval_cubic(rng: random.Random) -> AppDiffItem:
    """Reuse ``_cubic_odd`` on [-2a, 2a]. Mid-D leftover; crits ±a."""
    a, c, body = _cubic_odd(rng)
    lo, hi = -2 * a, 2 * a
    vals = {
        lo: (lo**3) - 3 * a * a * lo + c,
        -a: 2 * a**3 + c,
        a: -2 * a**3 + c,
        hi: (hi**3) - 3 * a * a * hi + c,
    }
    prompt = (
        rf"\text{{Find the absolute extrema of }}f(x)={body}"
        rf"\text{{ on }}[{lo},{hi}]."
    )
    return AppDiffItem(
        prompt, _closed_interval_answer(vals), "absolute extrema",
        "closed_interval_cubic",
        {"a": a, "c": c, "interval": (lo, hi)},
    )


def _sample_closed_interval_shifted(rng: random.Random) -> AppDiffItem:
    """Ex. 4.17 cubic on a closed interval containing both integer crits.

    Pad one side past the half-span so an endpoint strictly beats the matching
    local extremum (OpenStax §4.3 closed-interval method).
    """
    p, q, c, coeffs = _shifted_cubic_integer_crits(rng)
    body = format_polynomial_latex(coeffs, variable="x")
    extra = (q - p) // 2 + 1
    if rng.choice((True, False)):
        lo, hi = p - extra, q + 1
    else:
        lo, hi = p - 1, q + extra
    vals = {
        lo: _poly_eval(coeffs, lo),
        p: _poly_eval(coeffs, p),
        q: _poly_eval(coeffs, q),
        hi: _poly_eval(coeffs, hi),
    }
    prompt = (
        rf"\text{{Find the absolute extrema of }}f(x)={body}"
        rf"\text{{ on }}[{lo},{hi}]."
    )
    return AppDiffItem(
        prompt, _closed_interval_answer(vals), "absolute extrema",
        "closed_interval_shifted_cubic",
        {"p": p, "q": q, "c": c, "interval": (lo, hi)},
    )


_ABS_EXTREMA_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "closed_interval_parabola": _sample_closed_interval_parabola,
    "closed_interval_cubic": _sample_closed_interval_cubic,
    "closed_interval_shifted_cubic": _sample_closed_interval_shifted,
}


def sample_absolute_extrema(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Closed-interval EVT. High D unlocks Ex. 4.17 shifted crits."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = absolute_extrema_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _abs_extrema_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _ABS_EXTREMA_BUILDERS:
        fid = forms[0]
    item = _ABS_EXTREMA_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": ABSOLUTE_EXTREMA_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": ABSOLUTE_EXTREMA_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


INCREASE_DECREASE_GENERATOR = "intervals_increase_decrease"

_INCDEC_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("parabola_increasing",),
    "medium": ("parabola_increasing", "cubic_odd_sign_chart"),
    "hard": ("cubic_odd_sign_chart", "cubic_shifted_sign_chart"),
    "expert": ("cubic_shifted_sign_chart",),
}


def increase_decrease_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _INCDEC_BANDS["easy"]
    if d < 16.0:
        return _INCDEC_BANDS["medium"]
    if d < 20.0:
        return _INCDEC_BANDS["hard"]
    return _INCDEC_BANDS["expert"]


def _incdec_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [INCREASE_DECREASE_GENERATOR],
        }
        for fid in forms
    ]


def _poly_body(coeffs: list[int]) -> str:
    return format_polynomial_latex(coeffs, variable="x")


def _sample_parabola_increasing(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: f=x^2+bx+c, increasing on (-b/2, ∞)."""
    b = rng.randint(-8, 8)
    while b == 0:
        b = rng.randint(-8, 8)
    c = rng.randint(-5, 5)
    crit = frac_latex(Fraction(-b, 2))
    body = _poly_body([1, b, c])
    prompt = rf"\text{{Find the intervals where }}f(x)={body}\text{{ is increasing.}}"
    answer = rf"\left({crit},\infty\right)"
    return AppDiffItem(
        prompt, answer, "intervals of increase", "parabola_increasing",
        {"b": b, "c": c, "crit": str(Fraction(-b, 2))},
    )


def _sample_cubic_odd_sign_chart(rng: random.Random) -> AppDiffItem:
    """Reuse ``_cubic_odd``: f'=3(x-a)(x+a). OpenStax §4.5 odd-cubic shape."""
    a, c, body = _cubic_odd(rng)
    prompt = (
        rf"\text{{Find the intervals of increase and decrease of }}f(x)={body}."
    )
    answer = (
        rf"\text{{increasing on }}(-\infty,{-a})\cup({a},\infty);"
        rf"\text{{ decreasing on }}({-a},{a})"
    )
    return AppDiffItem(
        prompt, answer, "intervals of increase", "cubic_odd_sign_chart",
        {"a": a, "c": c},
    )


def _sample_cubic_shifted_sign_chart(rng: random.Random) -> AppDiffItem:
    """Ex. 4.17 shape: integer crits p<q, f'=3(x-p)(x-q), p+q even."""
    p, q, c, coeffs = _shifted_cubic_integer_crits(rng)
    body = _poly_body(coeffs)
    prompt = (
        rf"\text{{Find the intervals of increase and decrease of }}f(x)={body}."
    )
    answer = (
        rf"\text{{increasing on }}(-\infty,{p})\cup({q},\infty);"
        rf"\text{{ decreasing on }}({p},{q})"
    )
    return AppDiffItem(
        prompt, answer, "intervals of increase", "cubic_shifted_sign_chart",
        {"p": p, "q": q, "c": c},
    )


_INCDEC_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "parabola_increasing": _sample_parabola_increasing,
    "cubic_odd_sign_chart": _sample_cubic_odd_sign_chart,
    "cubic_shifted_sign_chart": _sample_cubic_shifted_sign_chart,
}


def sample_intervals_increase(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """First-derivative sign chart. Reuses extrema cubics; D=0 stays the old parabola."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = increase_decrease_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _incdec_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _INCDEC_BUILDERS:
        fid = forms[0]
    item = _INCDEC_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": INCREASE_DECREASE_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": INCREASE_DECREASE_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


CONCAVITY_GENERATOR = "intervals_concavity"

_CONCAVITY_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("odd_power_positive_ray",),
    "medium": ("odd_power_positive_ray", "cubic_second_derivative"),
    "hard": ("cubic_second_derivative", "cubic_shifted_inflection"),
    "expert": ("cubic_shifted_inflection",),
}


def concavity_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _CONCAVITY_BANDS["easy"]
    if d < 16.0:
        return _CONCAVITY_BANDS["medium"]
    if d < 20.0:
        return _CONCAVITY_BANDS["hard"]
    return _CONCAVITY_BANDS["expert"]


def _concavity_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [CONCAVITY_GENERATOR],
        }
        for fid in forms
    ]


def _sample_odd_power_positive_ray(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: f=x^p on (0,∞) is concave up."""
    p = rng.choice([3, 5])
    prompt = (
        rf"\text{{Determine the concavity of }}f(x)=x^{{{p}}}"
        rf"\text{{ on }}(0,\infty)."
    )
    return AppDiffItem(
        prompt, r"\text{concave up}", "concavity", "odd_power_positive_ray",
        {"p": p},
    )


def _sample_cubic_second_derivative(rng: random.Random) -> AppDiffItem:
    """Reuse ``_cubic_odd``: f''=6x, inflection at 0. Mid-D leftover."""
    a, c, body = _cubic_odd(rng)
    prompt = rf"\text{{Find the intervals of concavity of }}f(x)={body}."
    answer = (
        r"\text{concave down on }(-\infty,0);\text{ concave up on }(0,\infty)"
    )
    return AppDiffItem(
        prompt, answer, "concavity", "cubic_second_derivative",
        {"a": a, "inflection": 0},
    )


def _sample_cubic_shifted_inflection(rng: random.Random) -> AppDiffItem:
    """Ex. 4.19 shape: f=±(x³−3hx²)+bx+c, inflection at h≠0."""
    h = rng.choice((-3, -2, -1, 1, 2, 3, 4))
    b = rng.choice((-9, -6, 0, 6, 9))
    c = rng.choice((0, 1, -1, 2, -2, 30))
    leading_pos = rng.choice((True, False))
    if leading_pos:
        coeffs = [1, -3 * h, b, c]
        down = rf"(-\infty,{h})"
        up = rf"({h},\infty)"
    else:
        coeffs = [-1, 3 * h, b, c]
        down = rf"({h},\infty)"
        up = rf"(-\infty,{h})"
    body = _poly_body(coeffs)
    prompt = (
        rf"\text{{Find the intervals of concavity of }}f(x)={body}"
        rf"\text{{ and the inflection point.}}"
    )
    answer = (
        rf"\text{{concave down on }}{down};\text{{ concave up on }}{up};"
        rf"\text{{ inflection at }}x={h}"
    )
    return AppDiffItem(
        prompt, answer, "concavity", "cubic_shifted_inflection",
        {"h": h, "b": b, "c": c, "leading_pos": leading_pos, "inflection": h},
    )


_CONCAVITY_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "odd_power_positive_ray": _sample_odd_power_positive_ray,
    "cubic_second_derivative": _sample_cubic_second_derivative,
    "cubic_shifted_inflection": _sample_cubic_shifted_inflection,
}


def sample_concavity(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Second-derivative sign chart. High D unlocks Ex. 4.19 shifted inflections."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = concavity_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _concavity_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _CONCAVITY_BUILDERS:
        fid = forms[0]
    item = _CONCAVITY_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": CONCAVITY_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": CONCAVITY_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


MVT_GENERATOR = "mean_value_theorem"

_MVT_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("mvt_x_squared",),
    "medium": ("mvt_x_squared", "mvt_k_x_cubed"),
    "hard": ("mvt_k_x_cubed", "mvt_sqrt_x"),
    "expert": ("mvt_sqrt_x",),
}


def mvt_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _MVT_BANDS["easy"]
    if d < 16.0:
        return _MVT_BANDS["medium"]
    if d < 20.0:
        return _MVT_BANDS["hard"]
    return _MVT_BANDS["expert"]


def _mvt_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [MVT_GENERATOR],
        }
        for fid in forms
    ]


def _sample_mvt_x_squared(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: f=x² on [0,b], c=b/2."""
    b = rng.randint(2, 4)
    prompt = (
        rf"\text{{Find }}c\text{{ guaranteed by the Mean Value Theorem for }}"
        rf"f(x)=x^{{2}}\text{{ on }}[0,{b}]."
    )
    answer = frac_latex(Fraction(b, 2))
    return AppDiffItem(
        prompt, answer, "Mean Value Theorem", "mvt_x_squared",
        {"b": b, "c": str(Fraction(b, 2))},
    )


def _sample_mvt_k_x_cubed(rng: random.Random) -> AppDiffItem:
    """Existing cubic on the core: f=kx³ on [0,b], c=b/√3."""
    k = rng.randint(1, 3)
    b = rng.randint(2, 6)
    f = format_polynomial_latex([k, 0, 0, 0], variable="x")
    prompt = (
        rf"\text{{Find }}c\text{{ guaranteed by the Mean Value Theorem for }}"
        rf"f(x)={f}\text{{ on }}[0,{b}]."
    )
    answer = rf"\frac{{{b}}}{{\sqrt{{3}}}}"
    return AppDiffItem(
        prompt, answer, "Mean Value Theorem", "mvt_k_x_cubed",
        {"k": k, "b": b},
    )


def _sample_mvt_sqrt_x(rng: random.Random) -> AppDiffItem:
    """OpenStax Ex. 4.15: f=√x on [0,b], c=b/4."""
    b = rng.choice((4, 9, 16, 25))
    prompt = (
        rf"\text{{Find }}c\text{{ guaranteed by the Mean Value Theorem for }}"
        rf"f(x)=\sqrt{{x}}\text{{ on }}[0,{b}]."
    )
    answer = frac_latex(Fraction(b, 4))
    return AppDiffItem(
        prompt, answer, "Mean Value Theorem", "mvt_sqrt_x",
        {"b": b, "c": str(Fraction(b, 4))},
    )


_MVT_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "mvt_x_squared": _sample_mvt_x_squared,
    "mvt_k_x_cubed": _sample_mvt_k_x_cubed,
    "mvt_sqrt_x": _sample_mvt_sqrt_x,
}


def sample_mean_value(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Find c with f'(c)=(f(b)-f(a))/(b-a). High D locks out x² leftovers."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = mvt_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _mvt_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _MVT_BUILDERS:
        fid = forms[0]
    item = _MVT_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": MVT_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": MVT_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


ROLLES_GENERATOR = "rolles_theorem"

_ROLLES_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("rolles_even_quad",),
    "medium": ("rolles_even_quad", "rolles_two_roots", "rolles_two_roots_scaled"),
    "hard": ("rolles_two_roots", "rolles_two_roots_scaled", "rolles_cubic_odd"),
    "expert": ("rolles_cubic_odd",),
}


def rolles_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _ROLLES_BANDS["easy"]
    if d < 16.0:
        return _ROLLES_BANDS["medium"]
    if d < 20.0:
        return _ROLLES_BANDS["hard"]
    return _ROLLES_BANDS["expert"]


def _rolles_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [ROLLES_GENERATOR],
        }
        for fid in forms
    ]


def _sample_rolles_even_quad(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: f=x²−n² on [−n,n], c=0."""
    n = rng.randint(2, 5)
    body = _poly_body([1, 0, -n * n])
    prompt = (
        rf"\text{{Find }}c\text{{ guaranteed by Rolle's Theorem for }}"
        rf"f(x)={body}\text{{ on }}[{-n},{n}]."
    )
    return AppDiffItem(
        prompt, "0", "Rolle's Theorem", "rolles_even_quad",
        {"n": n, "c": 0},
    )


def _rolles_two_root_interval(rng: random.Random) -> tuple[int, int]:
    """Ex. 4.14 first: roots a<b with midpoint c≠0 (not even-quad leftover)."""
    a, b = -2, 0
    for _ in range(24):
        lo = rng.randint(-4, 1)
        hi = lo + rng.randint(2, 5)
        if lo + hi != 0:
            a, b = lo, hi
            break
    return a, b


def _rolles_two_root_item(a: int, b: int, k: int, form_id: str) -> AppDiffItem:
    mid = Fraction(a + b, 2)
    body = _poly_body([k, -k * (a + b), k * a * b])
    prompt = (
        rf"\text{{Find }}c\text{{ guaranteed by Rolle's Theorem for }}"
        rf"f(x)={body}\text{{ on }}[{a},{b}]."
    )
    return AppDiffItem(
        prompt, frac_latex(mid), "Rolle's Theorem", form_id,
        {"a": a, "b": b, "k": k, "c": str(mid)},
    )


def _sample_rolles_two_roots_k(rng: random.Random, k: int, form_id: str) -> AppDiffItem:
    a, b = _rolles_two_root_interval(rng)
    return _rolles_two_root_item(a, b, k, form_id)


def _sample_rolles_two_roots(rng: random.Random) -> AppDiffItem:
    """Ex. 4.14 first: f=(x−a)(x−b) on [a,b], midpoint c≠0 (not even-quad)."""
    return _sample_rolles_two_roots_k(rng, 1, "rolles_two_roots")


def _sample_rolles_two_roots_scaled(rng: random.Random) -> AppDiffItem:
    """Checkpoint 4.14: k(x−a)(x−b) on [a,b], same midpoint (k∈{2,3})."""
    k = rng.choice((2, 3))
    return _sample_rolles_two_roots_k(rng, k, "rolles_two_roots_scaled")


def _sample_rolles_cubic_odd(rng: random.Random) -> AppDiffItem:
    """Ex. 4.14 second: f=x³−n²x on [−n,n], c=±n/√3."""
    n = rng.choice((2, 3, 4))
    body = _poly_body([1, 0, -n * n, 0])
    prompt = (
        rf"\text{{Find all }}c\text{{ guaranteed by Rolle's Theorem for }}"
        rf"f(x)={body}\text{{ on }}[{-n},{n}]."
    )
    answer = rf"c=\pm\frac{{{n}}}{{\sqrt{{3}}}}"
    return AppDiffItem(
        prompt, answer, "Rolle's Theorem", "rolles_cubic_odd",
        {"n": n},
    )


_ROLLES_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "rolles_even_quad": _sample_rolles_even_quad,
    "rolles_two_roots": _sample_rolles_two_roots,
    "rolles_two_roots_scaled": _sample_rolles_two_roots_scaled,
    "rolles_cubic_odd": _sample_rolles_cubic_odd,
}


def sample_rolles(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Find c with f'(c)=0 when f(a)=f(b). High D locks out even-quad c=0."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = rolles_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _rolles_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _ROLLES_BUILDERS:
        fid = forms[0]
    item = _ROLLES_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": ROLLES_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": ROLLES_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


NEWTON_GENERATOR = "newtons_method"

_NEWTON_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("newton_one_quad",),
    "medium": ("newton_one_quad", "newton_one_cubic"),
    "hard": ("newton_one_cubic", "newton_two_cubic"),
    "expert": ("newton_two_cubic",),
}


def newton_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _NEWTON_BANDS["easy"]
    if d < 16.0:
        return _NEWTON_BANDS["medium"]
    if d < 20.0:
        return _NEWTON_BANDS["hard"]
    return _NEWTON_BANDS["expert"]


def _newton_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [NEWTON_GENERATOR],
        }
        for fid in forms
    ]


def _sample_newton_one_quad(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: one step on f=x²−a (OpenStax square-root shape)."""
    a = rng.choice([2, 3, 5, 10])
    x0 = rng.choice([1, 2])
    if x0 * x0 == a:
        x0 = 1 if a != 1 else 2
    fx = x0 * x0 - a
    fpx = 2 * x0
    x1 = Fraction(x0) - Fraction(fx, fpx)
    prompt = (
        rf"\text{{Use one Newton step for }}f(x)=x^{{2}}-{a}"
        rf"\text{{ from }}x_0={x0}."
    )
    return AppDiffItem(
        prompt, rf"x_1={frac_latex(x1)}", "Newton", "newton_one_quad",
        {"steps": 1, "x0": x0, "a": a},
    )


def _newton_cubic_start(rng: random.Random) -> tuple[int, int, Fraction]:
    """Old-path cubic: f=x³−a, first iterate from x0∈{1,2}."""
    a = rng.choice([2, 3, 5, 7, 10])
    x0 = rng.choice([1, 2])
    if x0**3 == a:
        x0 = 1
    fx = x0**3 - a
    fpx = 3 * x0 * x0
    x1 = Fraction(x0) - Fraction(fx, fpx)
    return a, x0, x1


def _sample_newton_one_cubic(rng: random.Random) -> AppDiffItem:
    """Mid-D leftover: one step on f=x³−a."""
    a, x0, x1 = _newton_cubic_start(rng)
    prompt = (
        rf"\text{{Use one Newton step for }}f(x)=x^{{3}}-{a}"
        rf"\text{{ from }}x_0={x0}."
    )
    return AppDiffItem(
        prompt, rf"x_1={frac_latex(x1)}", "Newton", "newton_one_cubic",
        {"steps": 1, "x0": x0, "a": a},
    )


def _sample_newton_two_cubic(rng: random.Random) -> AppDiffItem:
    """High D: two steps on f=x³−a (old-path expert)."""
    a, x0, x1 = _newton_cubic_start(rng)
    x1n, x1d = x1.numerator, x1.denominator
    x1_3 = x1**3
    fp = 3 * x1 * x1
    x2 = x1 - (x1_3 - a) / fp
    prompt = (
        rf"\text{{Use two Newton steps for }}f(x)=x^{{3}}-{a}"
        rf"\text{{ from }}x_0={x0}."
    )
    return AppDiffItem(
        prompt, rf"x_2={frac_latex(x2)}", "Newton", "newton_two_cubic",
        {"steps": 2, "x0": x0, "x1": str(x1), "a": a, "x1_frac": (x1n, x1d)},
    )


_NEWTON_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "newton_one_quad": _sample_newton_one_quad,
    "newton_one_cubic": _sample_newton_one_cubic,
    "newton_two_cubic": _sample_newton_two_cubic,
}


def sample_newton(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Newton iterates. High D locks out one-quad leftovers for two cubic steps."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = newton_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _newton_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _NEWTON_BUILDERS:
        fid = forms[0]
    item = _NEWTON_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": NEWTON_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": NEWTON_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


TANGENT_GENERATOR = "tangent_normal_line"

_TANGENT_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("poly_mono", "poly_quad", "trig", "exp", "ln"),
    "medium": (
        "poly_mono", "poly_quad", "trig", "exp", "ln", "reciprocal", "radical",
    ),
    "hard": (
        "reciprocal", "radical", "poly_cubic", "rational_linear", "trig_chain",
    ),
    "expert": ("poly_cubic", "rational_linear", "trig_chain"),
}


def tangent_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _TANGENT_BANDS["easy"]
    if d < 16.0:
        return _TANGENT_BANDS["medium"]
    if d < 20.0:
        return _TANGENT_BANDS["hard"]
    return _TANGENT_BANDS["expert"]


def _tangent_d(settings: dict[str, Any]) -> float:
    if "difficulty" in settings and settings["difficulty"] is not None:
        try:
            return max(0.0, float(settings["difficulty"]))
        except (TypeError, ValueError):
            pass
    tier = str(settings.get("difficulty_tier", "")).strip().lower()
    return {"easy": 0.0, "medium": 8.0, "hard": 16.0}.get(tier, _d(settings))


def _tangent_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [TANGENT_GENERATOR],
        }
        for fid in forms
    ]


def _tangent_want_normal(d: float, rng: random.Random) -> bool:
    """Old-path overlay: D=0 always tangent; mid D some normals; D≥12 coin-flip."""
    if d >= 12.0:
        return bool(rng.choice([True, False]))
    if d >= 6.0:
        return rng.random() < min(0.55, 0.15 + (d - 6.0) / 20.0)
    return False


def _tangent_poly_display(
    rng: random.Random,
    coeffs: list[int],
    variable: str,
    *,
    styles: tuple[str, ...] = ("standard", "reversed", "factored_linear"),
) -> str:
    from question_engine.generators.calculus_pilot import _poly_display

    return _poly_display(coeffs, variable, style=rng.choice(list(styles)))


def _poly_deriv_coeffs(coeffs: list[int]) -> list[int]:
    deg = len(coeffs) - 1
    if deg <= 0:
        return [0]
    out = []
    for i, c in enumerate(coeffs[:-1]):
        power = deg - i
        out.append(c * power)
    return out if any(out) else [0]


def _tn_int_item(
    f_latex: str,
    y0: int,
    m: int,
    a: int,
    x: str,
    want_normal: bool,
    form_id: str,
    extra: dict[str, Any] | None = None,
) -> AppDiffItem:
    """Old-path integer point-slope (poly / mono / exp / trig with m≠0)."""
    if want_normal and m != 0:
        ns = frac_latex(Fraction(-1, m))
        prompt = (
            rf"\text{{Find the normal line to }}y={f_latex}"
            rf"\text{{ at }}{x}={a}."
        )
        answer = rf"y-{y0}={ns}\left({x}-{a}\right)"
        label = "normal line"
        variant = "normal"
    elif want_normal and m == 0:
        prompt = (
            rf"\text{{Find the normal line to }}y={f_latex}"
            rf"\text{{ at }}{x}={a}."
        )
        answer = rf"{x}={a}"
        label = "normal line"
        variant = "normal"
    else:
        prompt = (
            rf"\text{{Find the tangent line to }}y={f_latex}"
            rf"\text{{ at }}{x}={a}."
        )
        answer = rf"y-{y0}={m}\left({x}-{a}\right)"
        label = "tangent line"
        variant = "tangent"
    meta = {"variant": variant, "a": a, **(extra or {})}
    return AppDiffItem(prompt, answer, label, form_id, meta)


def _sample_tangent_poly_mono(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D=0 leftover: y=x^n at a∈{1,…,4} (OpenStax Ex. 3.1 is x²)."""
    n = rng.randint(2, 4)
    a = rng.randint(1, 4)
    f_latex = f"{x}^{{{n}}}"
    y0 = a**n
    m = n * a ** (n - 1)
    return _tn_int_item(
        f_latex, y0, m, a, x, want_normal, "poly_mono", {"n": n}
    )


def _sample_tangent_poly_quad(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D=0 leftover: textbook-like Ax²+Bx+C."""
    A = rng.randint(1, 3)
    B = rng.choice([i for i in range(-4, 5) if i != 0])
    C = rng.randint(-3, 3)
    coeffs = [A, B, C]
    a = rng.randint(1, 3)
    f_latex = _tangent_poly_display(rng, coeffs, x)
    y0 = _poly_eval(coeffs, a)
    m = _poly_eval(_poly_deriv_coeffs(coeffs), a)
    return _tn_int_item(
        f_latex, y0, m, a, x, want_normal, "poly_quad",
        {"coeffs": coeffs},
    )


def _sample_tangent_poly_cubic(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D≥10 unlock: A x³ + B x."""
    A = rng.randint(1, 2)
    B = rng.choice([i for i in range(-3, 4) if i != 0])
    coeffs = [A, 0, B, 0]
    a = rng.randint(1, 2)
    f_latex = _tangent_poly_display(
        rng, coeffs, x, styles=("standard", "reversed")
    )
    y0 = _poly_eval(coeffs, a)
    m = _poly_eval(_poly_deriv_coeffs(coeffs), a)
    return _tn_int_item(
        f_latex, y0, m, a, x, want_normal, "poly_cubic",
        {"coeffs": coeffs},
    )


def _sample_tangent_reciprocal(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D≥2 unlock: OpenStax Ex. 3.3 f=1/x (also x^{-1})."""
    a = rng.choice([1, 2, 3, 4])
    f_latex = rng.choice([rf"\frac{{1}}{{{x}}}", rf"{x}^{{-1}}"])
    y0_tex = frac_latex(Fraction(1, a))
    m_frac = Fraction(-1, a * a)
    if want_normal:
        ns = a * a
        prompt = (
            rf"\text{{Find the normal line to }}y={f_latex}"
            rf"\text{{ at }}{x}={a}."
        )
        answer = rf"y-{y0_tex}={ns}\left({x}-{a}\right)"
        return AppDiffItem(
            prompt, answer, "normal line", "reciprocal",
            {"a": a, "variant": "normal"},
        )
    prompt = (
        rf"\text{{Find the tangent line to }}y={f_latex}"
        rf"\text{{ at }}{x}={a}."
    )
    answer = rf"y-{y0_tex}={frac_latex(m_frac)}\left({x}-{a}\right)"
    return AppDiffItem(
        prompt, answer, "tangent line", "reciprocal",
        {"a": a, "variant": "tangent"},
    )


def _sample_tangent_radical(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D≥5 unlock: √(ax+b) at a perfect-square inside (Checkpoint 3.1)."""
    a_coef = rng.choice([1, 4, 9])
    b = rng.choice([0, 5, 7, 12])
    squares = [k * k for k in range(1, 6)]
    candidates = [t for t in range(0, 6) if a_coef * t + b in squares]
    x0 = rng.choice(candidates) if candidates else 0
    inside = a_coef * x0 + b
    root = int(inside**0.5)
    f_latex = (
        rf"\sqrt{{{a_coef}{x}}}"
        if b == 0
        else rf"\sqrt{{{format_linear_latex(a_coef, b, variable=x)}}}"
    )
    y0 = root
    m_frac = Fraction(a_coef, 2 * root)
    if want_normal and m_frac != 0:
        ns = -Fraction(1) / m_frac
        prompt = (
            rf"\text{{Find the normal line to }}y={f_latex}"
            rf"\text{{ at }}{x}={x0}."
        )
        answer = rf"y-{y0}={frac_latex(ns)}\left({x}-{x0}\right)"
        return AppDiffItem(
            prompt, answer, "normal line", "radical",
            {"a": x0, "variant": "normal"},
        )
    prompt = (
        rf"\text{{Find the tangent line to }}y={f_latex}"
        rf"\text{{ at }}{x}={x0}."
    )
    answer = rf"y-{y0}={frac_latex(m_frac)}\left({x}-{x0}\right)"
    return AppDiffItem(
        prompt, answer, "tangent line", "radical",
        {"a": x0, "variant": "tangent"},
    )


def _sample_tangent_trig(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D=0 leftover: sin x / cos x at 0."""
    fn = rng.choice(["sin", "cos"])
    a = 0
    if fn == "sin":
        f_latex = rf"\sin({x})"
        y0, m = 0, 1
    else:
        f_latex = rf"\cos({x})"
        y0, m = 1, 0
        prompt = (
            rf"\text{{Find the tangent line to }}y={f_latex}"
            rf"\text{{ at }}{x}={a}."
        )
        return AppDiffItem(
            prompt, rf"y={y0}", "tangent line", "trig",
            {"a": a, "variant": "tangent", "fn": fn},
        )
    return _tn_int_item(
        f_latex, y0, m, a, x, want_normal, "trig", {"fn": fn}
    )


def _sample_tangent_trig_chain(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path nested: sin(kx) / cos(kx) / sin(x²) at 0."""
    k = rng.randint(2, 4)
    f_latex = rng.choice(
        [rf"\sin({k}{x})", rf"\cos({k}{x})", rf"\sin({x}^{{2}})"]
    )
    a = 0
    if "sin" in f_latex and "^{" not in f_latex:
        y0, m = 0, k
        return _tn_int_item(
            f_latex, y0, m, a, x, want_normal, "trig_chain", {"k": k}
        )
    if "cos" in f_latex:
        prompt = (
            rf"\text{{Find the tangent line to }}y={f_latex}"
            rf"\text{{ at }}{x}={a}."
        )
        return AppDiffItem(
            prompt, "y=1", "tangent line", "trig_chain",
            {"a": a, "variant": "tangent", "k": k},
        )
    prompt = (
        rf"\text{{Find the tangent line to }}y={f_latex}"
        rf"\text{{ at }}{x}={a}."
    )
    return AppDiffItem(
        prompt, r"y=0", "tangent line", "trig_chain",
        {"a": a, "variant": "tangent"},
    )


def _sample_tangent_exp(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D=0 leftover: e^{kx} / exp(kx) at 0."""
    k = rng.randint(1, 3)
    a = 0
    form = rng.choice(["e^{kx}", "exp rewritten"])
    if form == "e^{kx}":
        f_latex = rf"e^{{{k}{x}}}" if k != 1 else rf"e^{{{x}}}"
    else:
        f_latex = rf"\exp({k}{x})" if k != 1 else rf"\exp({x})"
    return _tn_int_item(
        f_latex, 1, k, a, x, want_normal, "exp", {"k": k, "display": form}
    )


def _sample_tangent_ln(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path D=0 leftover: ln x / ln(x²) / ln(2x) at 1 or 2."""
    a = rng.choice([1, 2])
    f_latex = rng.choice([rf"\ln({x})", rf"\ln({x}^{{2}})", rf"\ln(2{x})"])
    if f_latex == rf"\ln({x})":
        y0_tex = r"0" if a == 1 else rf"\ln({a})"
        m_frac = Fraction(1, a)
    elif f_latex == rf"\ln({x}^{{2}})":
        y0_tex = r"0" if a == 1 else rf"\ln({a * a})"
        m_frac = Fraction(2, a)
    else:
        y0_tex = r"\ln(2)" if a == 1 else rf"\ln({2 * a})"
        m_frac = Fraction(1, a)
    if want_normal:
        ns = -Fraction(1) / m_frac
        prompt = (
            rf"\text{{Find the normal line to }}y={f_latex}"
            rf"\text{{ at }}{x}={a}."
        )
        answer = rf"y-{y0_tex}={frac_latex(ns)}\left({x}-{a}\right)"
        return AppDiffItem(
            prompt, answer, "normal line", "ln",
            {"a": a, "variant": "normal"},
        )
    prompt = (
        rf"\text{{Find the tangent line to }}y={f_latex}"
        rf"\text{{ at }}{x}={a}."
    )
    answer = rf"y-{y0_tex}={frac_latex(m_frac)}\left({x}-{a}\right)"
    return AppDiffItem(
        prompt, answer, "tangent line", "ln",
        {"a": a, "variant": "tangent"},
    )


def _sample_tangent_rational_linear(
    rng: random.Random, x: str = "x", want_normal: bool = False
) -> AppDiffItem:
    """Old-path nested: (x+p)/(x+q) at 0. Always tangent (old builder)."""
    del want_normal
    p = rng.randint(1, 3)
    q = rng.randint(1, 4)
    if p == q:
        q = p + 1
    a = 0
    order = rng.choice(["fraction", "factored_num"])
    if order == "fraction":
        f_latex = rf"\frac{{{x}+{p}}}{{{x}+{q}}}"
    else:
        f_latex = (
            rf"\frac{{{format_linear_latex(1, p, variable=x)}}}"
            rf"{{{format_linear_latex(1, q, variable=x)}}}"
        )
    y0_tex = frac_latex(Fraction(p, q))
    m_frac = Fraction(q - p, q * q)
    prompt = (
        rf"\text{{Find the tangent line to }}y={f_latex}"
        rf"\text{{ at }}{x}={a}."
    )
    answer = rf"y-{y0_tex}={frac_latex(m_frac)}\left({x}-{a}\right)"
    return AppDiffItem(
        prompt, answer, "tangent line", "rational_linear",
        {"a": a, "variant": "tangent", "p": p, "q": q},
    )


_TANGENT_BUILDERS: dict[
    str, Callable[[random.Random, str, bool], AppDiffItem]
] = {
    "poly_mono": _sample_tangent_poly_mono,
    "poly_quad": _sample_tangent_poly_quad,
    "poly_cubic": _sample_tangent_poly_cubic,
    "reciprocal": _sample_tangent_reciprocal,
    "radical": _sample_tangent_radical,
    "trig": _sample_tangent_trig,
    "trig_chain": _sample_tangent_trig_chain,
    "exp": _sample_tangent_exp,
    "ln": _sample_tangent_ln,
    "rational_linear": _sample_tangent_rational_linear,
}


def sample_tangent_normal_line(
    rng: random.Random, settings: dict[str, Any]
) -> AppDiffItem:
    """Tangent/normal at a point. High D locks out D=0 poly/trig/exp/ln leftovers."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _tangent_d(settings)
    x = str(settings.get("variable") or "x")
    forms = tangent_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _tangent_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _TANGENT_BUILDERS:
        fid = forms[0]
    want_normal = _tangent_want_normal(d, rng)
    item = _TANGENT_BUILDERS[fid](rng, x, want_normal)
    variant = item.metadata.get("variant") or (
        "normal" if want_normal else "tangent"
    )
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": TANGENT_GENERATOR,
        "structure_id": f"{TANGENT_GENERATOR}:{fid}",
        "variant": variant,
        "spec_snapshot": {
            "pack": "structured_tangent_normal_line",
            "form_id": fid,
            "family": fid,
            "generator": TANGENT_GENERATOR,
            "variant": variant,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


DIFFERENTIALS_GENERATOR = "differentials"

_DIFF_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("poly_power", "poly_quad", "trig", "exp", "ln"),
    "medium": (
        "poly_power", "poly_quad", "trig", "exp", "ln", "radical", "reciprocal",
    ),
    "hard": (
        "radical", "reciprocal", "product", "quotient", "chain_exp", "eval_dx",
    ),
    "expert": ("product", "quotient", "chain_exp", "eval_dx"),
}


def differential_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _DIFF_BANDS["easy"]
    if d < 16.0:
        return _DIFF_BANDS["medium"]
    if d < 20.0:
        return _DIFF_BANDS["hard"]
    return _DIFF_BANDS["expert"]


def _diff_d(settings: dict[str, Any]) -> float:
    if "difficulty" in settings and settings["difficulty"] is not None:
        try:
            return max(0.0, float(settings["difficulty"]))
        except (TypeError, ValueError):
            pass
    tier = str(settings.get("difficulty_tier", "")).strip().lower()
    return {"easy": 0.0, "medium": 8.0, "hard": 16.0}.get(tier, _d(settings))


def _diff_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [DIFFERENTIALS_GENERATOR],
        }
        for fid in forms
    ]


def _diff_poly_y(rng: random.Random, coeffs: list[int], x: str) -> str:
    """Old-path poly display: standard / reversed / factored x(x+b)."""
    from question_engine.generators.calculus_pilot import _poly_display

    style = rng.choice(["standard", "reversed", "factored_linear"])
    return _poly_display(coeffs, x, style=style)


def _sample_diff_poly_power(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D=0: y=x^n, n∈{2,3,4,5}."""
    n = rng.randint(2, 5)
    y = f"{x}^{{{n}}}"
    dy = rf"{n}{x}^{{{n - 1}}}\,d{x}" if n - 1 != 1 else rf"{n}{x}\,d{x}"
    if n - 1 == 0:
        dy = rf"{n}\,d{x}"
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy={dy}",
        "differential",
        "poly_power",
        {"n": n, "variant": f"power:{n}"},
    )


def _sample_diff_poly_quad(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D=0: OpenStax Ex. 4.8 y=x^2+bx (also reversed / factored)."""
    b = rng.randint(1, 5)
    coeffs = [1, b, 0]
    y = _diff_poly_y(rng, coeffs, x)
    inner = format_linear_latex(2, b, variable=x)
    dy = rf"\left({inner}\right)\,d{x}"
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy={dy}",
        "differential",
        "poly_quad",
        {"b": b},
    )


def _sample_diff_trig(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D=0: y=sin/cos/tan (OpenStax Ex. 4.8 includes cos x)."""
    fn = rng.choice(["sin", "cos", "tan"])
    if fn == "sin":
        y = rng.choice([rf"\sin({x})", rf"\sin {x}"])
        dy = rf"\cos({x})\,d{x}"
    elif fn == "cos":
        y = rng.choice([rf"\cos({x})", rf"\cos {x}"])
        dy = rf"-\sin({x})\,d{x}"
    else:
        y = rf"\tan({x})"
        dy = rf"\sec^{{2}}({x})\,d{x}"
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy={dy}",
        "differential",
        "trig",
        {"variant": fn},
    )


def _sample_diff_exp(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D=0 leftover: y=e^{kx} / exp(kx)."""
    k = rng.randint(1, 4)
    form = rng.choice(["e", "exp"])
    y = rng.choice(
        [
            rf"e^{{{k}{x}}}" if k != 1 else rf"e^{{{x}}}",
            rf"\exp({k}{x})" if k != 1 else rf"\exp({x})",
        ]
    )
    dy = rf"{k}e^{{{k}{x}}}\,d{x}" if k != 1 else rf"e^{{{x}}}\,d{x}"
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy={dy}",
        "differential",
        "exp",
        {"k": k, "variant": f"{form}:k{k}"},
    )


def _sample_diff_ln(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D=0 leftover: y=ln x / ln|x| / log(x)."""
    form = rng.choice(["ln", "ln_abs", "log"])
    y = rng.choice([rf"\ln({x})", rf"\ln|{x}|", rf"\log({x})"])
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy=\frac{{1}}{{{x}}}\,d{x}",
        "differential",
        "ln",
        {"variant": form},
    )


def _sample_diff_radical(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D≥5 unlock: y=√x or x^{1/2}."""
    form = rng.choice(["sqrt", "half_power"])
    y = rng.choice([rf"\sqrt{{{x}}}", rf"{x}^{{1/2}}"])
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy=\frac{{1}}{{2\sqrt{{{x}}}}}\,d{x}",
        "differential",
        "radical",
        {"variant": form},
    )


def _sample_diff_reciprocal(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D≥5 unlock: y=1/x or x^{-1}."""
    form = rng.choice(["frac", "neg_power"])
    y = rng.choice([rf"\frac{{1}}{{{x}}}", rf"{x}^{{-1}}"])
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy=-\frac{{1}}{{{x}^{{2}}}}\,d{x}",
        "differential",
        "reciprocal",
        {"variant": form},
    )


def _sample_diff_product(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path nested: y=x sin x."""
    form = rng.choice(["juxtapose", "sin_first", "cdot"])
    y = rng.choice(
        [rf"{x}\sin({x})", rf"\sin({x})\,{x}", rf"{x}\cdot\sin({x})"]
    )
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy=\left(\sin({x})+{x}\cos({x})\right)\,d{x}",
        "differential",
        "product",
        {"variant": form},
    )


def _sample_diff_quotient(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path nested: y=x/(x+1)."""
    form = rng.choice(["frac", "neg_power"])
    y = rng.choice(
        [
            rf"\frac{{{x}}}{{{x}+1}}",
            rf"{x}({x}+1)^{{-1}}",
        ]
    )
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy=\frac{{1}}{{\left({x}+1\right)^{{2}}}}\,d{x}",
        "differential",
        "quotient",
        {"variant": form},
    )


def _sample_diff_chain_exp(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path nested: y=e^{x^2}."""
    form = rng.choice(["e", "exp"])
    y = rng.choice([rf"e^{{{x}^{{2}}}}", rf"\exp({x}^{{2}})"])
    return AppDiffItem(
        rf"\text{{For }}y={y},\text{{ find }}dy.",
        rf"dy=2{x}e^{{{x}^{{2}}}}\,d{x}",
        "differential",
        "chain_exp",
        {"variant": form},
    )


def _sample_diff_eval_dx(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path nested: OpenStax Ex. 4.8 evaluate dy at x=a, dx=h."""
    a = rng.randint(2, 5)
    h = rng.choice([Fraction(1, 10), Fraction(1, 5), Fraction(1, 2)])
    b = rng.randint(1, 4)
    coeffs = [1, b, 0]
    y = _diff_poly_y(rng, coeffs, x)
    slope = 2 * a + b
    dy_val = frac_latex(Fraction(slope) * h)
    prompt = (
        rf"\text{{For }}y={y},\text{{ find }}dy\text{{ when }}"
        rf"{x}={a}\text{{ and }}d{x}={frac_latex(h)}."
    )
    return AppDiffItem(
        prompt, dy_val, "differential evaluation", "eval_dx",
        {"a": a, "h": str(h), "b": b},
    )


_DIFF_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "poly_power": _sample_diff_poly_power,
    "poly_quad": _sample_diff_poly_quad,
    "trig": _sample_diff_trig,
    "exp": _sample_diff_exp,
    "ln": _sample_diff_ln,
    "radical": _sample_diff_radical,
    "reciprocal": _sample_diff_reciprocal,
    "product": _sample_diff_product,
    "quotient": _sample_diff_quotient,
    "chain_exp": _sample_diff_chain_exp,
    "eval_dx": _sample_diff_eval_dx,
}


def sample_differentials(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """dy = f'(x) dx. High D locks out D=0 log/power leftovers; D=22 nested only."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _diff_d(settings)
    forms = differential_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _diff_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _DIFF_BUILDERS:
        fid = forms[0]
    item = _DIFF_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": DIFFERENTIALS_GENERATOR,
        "structure_id": f"{DIFFERENTIALS_GENERATOR}:{fid}",
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": DIFFERENTIALS_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


LINEAR_APPROX_GENERATOR = "linear_approximation"

_LINAPPROX_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("quad", "sqrt"),
    "medium": ("quad", "sqrt", "quad_estimate", "sqrt_estimate", "reciprocal", "exp"),
    "hard": ("sqrt", "sqrt_estimate", "reciprocal", "exp"),
    "expert": ("reciprocal", "exp"),
}


def linear_approx_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _LINAPPROX_BANDS["easy"]
    if d < 16.0:
        return _LINAPPROX_BANDS["medium"]
    if d < 20.0:
        return _LINAPPROX_BANDS["hard"]
    return _LINAPPROX_BANDS["expert"]


def _linapprox_d(settings: dict[str, Any]) -> float:
    if "difficulty" in settings and settings["difficulty"] is not None:
        try:
            return max(0.0, float(settings["difficulty"]))
        except (TypeError, ValueError):
            pass
    tier = str(settings.get("difficulty_tier", "")).strip().lower()
    return {"easy": 0.0, "medium": 8.0, "hard": 16.0}.get(tier, _d(settings))


def _linapprox_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [LINEAR_APPROX_GENERATOR],
        }
        for fid in forms
    ]


def _sample_linapprox_quad(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D=0 leftover: L(x) of f=x² at a∈{1,2,3,4}."""
    a = rng.randint(1, 4)
    fa = a * a
    fp = 2 * a
    f_body = rf"{x}^{{2}}"
    L = rf"{fa}+{fp}({x}-{a})" if fp != 1 else rf"{fa}+({x}-{a})"
    prompt = (
        rf"\text{{Find the linear approximation of }}f({x})={f_body}"
        rf"\text{{ at }}{x}={a}."
    )
    return AppDiffItem(
        prompt, rf"L({x})={L}", "linear approximation", "quad",
        {"a": a, "variant": "formula"},
    )


def _sample_linapprox_quad_estimate(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D≥8 leftover: use L of x² to estimate f(a+h)."""
    a = rng.randint(1, 4)
    fa = a * a
    fp = 2 * a
    f_body = rf"{x}^{{2}}"
    h = rng.choice([Fraction(1, 10), Fraction(1, 5), Fraction(1, 2)])
    x0 = a + h
    est = fa + fp * h
    prompt = (
        rf"\text{{Use the linear approximation of }}f({x})={f_body}"
        rf"\text{{ at }}{x}={a}\text{{ to estimate }}f({frac_latex(x0)})."
    )
    return AppDiffItem(
        prompt, frac_latex(est), "linear approximation", "quad_estimate",
        {"a": a, "h": str(h), "variant": "estimate"},
    )


def _sample_linapprox_sqrt(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D=0 leftover: L(x) of √x at a perfect square (OpenStax Ex. 4.5)."""
    a = rng.choice([1, 4, 9])
    fa_s = {1: "1", 4: "2", 9: "3"}[a]
    prompt = (
        rf"\text{{Find the linear approximation of }}f({x})=\sqrt{{{x}}}"
        rf"\text{{ at }}{x}={a}."
    )
    answer = rf"L({x})={fa_s}+\frac{{1}}{{{2 * int(fa_s)}}}({x}-{a})"
    return AppDiffItem(
        prompt, answer, "linear approximation", "sqrt",
        {"a": a, "variant": "formula"},
    )


def _sample_linapprox_sqrt_estimate(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Ex. 4.5 estimate half: use L of √x at a perfect square to estimate √(a+h)."""
    a = rng.choice([1, 4, 9])
    fa = {1: 1, 4: 2, 9: 3}[a]
    h = rng.choice([Fraction(1, 10), Fraction(1, 5), Fraction(1, 2)])
    x0 = a + h
    est = Fraction(fa) + h / (2 * fa)
    prompt = (
        rf"\text{{Use the linear approximation of }}f({x})=\sqrt{{{x}}}"
        rf"\text{{ at }}{x}={a}\text{{ to estimate }}\sqrt{{{frac_latex(x0)}}}."
    )
    return AppDiffItem(
        prompt, frac_latex(est), "linear approximation", "sqrt_estimate",
        {"a": a, "h": str(h), "variant": "estimate"},
    )


def _sample_linapprox_reciprocal(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D≥10 unlock: L(x) of 1/x at a∈{2,…,5}."""
    a = rng.randint(2, 5)
    prompt = (
        rf"\text{{Find the linear approximation of }}f({x})=\frac{{1}}{{{x}}}"
        rf"\text{{ at }}{x}={a}."
    )
    answer = rf"L({x})=\frac{{1}}{{{a}}}-\frac{{1}}{{{a * a}}}({x}-{a})"
    return AppDiffItem(
        prompt, answer, "linear approximation", "reciprocal",
        {"a": a, "variant": "formula"},
    )


def _sample_linapprox_exp(rng: random.Random, x: str = "x") -> AppDiffItem:
    """Old-path D≥10 unlock: L(x) of e^x at 0."""
    prompt = (
        rf"\text{{Find the linear approximation of }}f({x})=e^{{{x}}}"
        rf"\text{{ at }}{x}=0."
    )
    return AppDiffItem(
        prompt, rf"L({x})=1+{x}", "linear approximation", "exp",
        {"a": 0, "variant": "formula"},
    )


_LINAPPROX_BUILDERS: dict[str, Callable[[random.Random, str], AppDiffItem]] = {
    "quad": _sample_linapprox_quad,
    "quad_estimate": _sample_linapprox_quad_estimate,
    "sqrt": _sample_linapprox_sqrt,
    "sqrt_estimate": _sample_linapprox_sqrt_estimate,
    "reciprocal": _sample_linapprox_reciprocal,
    "exp": _sample_linapprox_exp,
}


def sample_linear_approximation(
    rng: random.Random, settings: dict[str, Any]
) -> AppDiffItem:
    """L(x)=f(a)+f'(a)(x−a). High D locks out x² leftovers; D=22 reciprocal/exp only."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _linapprox_d(settings)
    x = str(settings.get("variable") or "x")
    forms = linear_approx_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _linapprox_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _LINAPPROX_BUILDERS:
        fid = forms[0]
    item = _LINAPPROX_BUILDERS[fid](rng, x)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": LINEAR_APPROX_GENERATOR,
        "structure_id": f"{LINEAR_APPROX_GENERATOR}:{fid}",
        "tricks_required": ["linearization"],
        "spec_snapshot": {
            "pack": "structured_linear_approximation",
            "form_id": fid,
            "family": fid,
            "generator": LINEAR_APPROX_GENERATOR,
            "variant": item.metadata.get("variant"),
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


MOTION_GENERATOR = "motion_along_a_line"

_MOTION_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("eval_velocity",),
    "medium": ("eval_velocity", "particle_at_rest"),
    "hard": ("particle_at_rest", "cubic_at_rest"),
    "expert": ("cubic_at_rest", "cubic_speed_sign"),
}


def motion_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _MOTION_BANDS["easy"]
    if d < 16.0:
        return _MOTION_BANDS["medium"]
    if d < 20.0:
        return _MOTION_BANDS["hard"]
    return _MOTION_BANDS["expert"]


def _motion_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [MOTION_GENERATOR],
        }
        for fid in forms
    ]


def _sample_eval_velocity(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: s=t²−nt, v(n)=n."""
    n = rng.randint(2, 6)
    prompt = rf"s(t)=t^{{2}}-{n}t.\quad\text{{Find }}v({n})."
    return AppDiffItem(
        prompt, str(n), "motion along a line", "eval_velocity",
        {"n": n, "ask": "v"},
    )


def _sample_particle_at_rest(rng: random.Random) -> AppDiffItem:
    """Old-path mid D leftover: s=t²−nt, rest at t=n/2 (even n)."""
    n = rng.choice([2, 4, 6])
    prompt = rf"s(t)=t^{{2}}-{n}t.\quad\text{{When is the particle at rest?}}"
    t_rest = frac_latex(Fraction(n, 2))
    return AppDiffItem(
        prompt, rf"t={t_rest}", "motion along a line", "particle_at_rest",
        {"n": n, "ask": "rest"},
    )


def _positive_cubic_rest_times(
    rng: random.Random,
) -> tuple[int, int, int, list[int]]:
    """Ex. 3.36: v=3(t−p)(t−q) with p,q>0 and p+q even so coeffs are ints."""
    p, q = rng.choice(((1, 3), (2, 4), (1, 5), (2, 6), (3, 5)))
    c = rng.choice([0, 1, -1, 2, 4])
    a_coef = (3 * (p + q)) // 2
    b_coef = 3 * p * q
    return p, q, c, [1, -a_coef, b_coef, c]


def _sample_cubic_at_rest(rng: random.Random) -> AppDiffItem:
    """OpenStax Ex. 3.36: cubic s(t), particle at rest at two positive times."""
    p, q, c, coeffs = _positive_cubic_rest_times(rng)
    body = format_polynomial_latex(coeffs, variable="t")
    prompt = rf"s(t)={body}.\quad\text{{When is the particle at rest?}}"
    answer = rf"t={p},\,t={q}"
    return AppDiffItem(
        prompt, answer, "motion along a line", "cubic_at_rest",
        {"p": p, "q": q, "c": c, "ask": "rest"},
    )


def _sample_cubic_speed_sign(rng: random.Random) -> AppDiffItem:
    """OpenStax Ex. 3.35: s=t³−kt+c; direction and speeding up / slowing down."""
    t0 = rng.choice((1, 2))
    k = rng.choice([2, 4, 5, 6, 8])
    if k == 3 * t0 * t0:
        k = 4 if t0 == 1 else 8
    c = rng.choice([0, 1, 2, -1])
    body = format_polynomial_latex([1, 0, -k, c], variable="t")
    v = 3 * t0 * t0 - k
    a = 6 * t0
    direction = "left to right" if v > 0 else "right to left"
    speed = "speeding up" if (v > 0) == (a > 0) else "slowing down"
    prompt = (
        rf"s(t)={body}.\quad\text{{Find }}v({t0})\text{{ and }}a({t0})."
        rf"\text{{ Is the particle moving left to right or right to left? "
        rf"Speeding up or slowing down?}}"
    )
    answer = (
        rf"v({t0})={v},\,a({t0})={a};\text{{ {direction}; {speed}}}"
    )
    return AppDiffItem(
        prompt, answer, "motion along a line", "cubic_speed_sign",
        {"t0": t0, "k": k, "c": c, "v": v, "a": a, "ask": "speed_sign"},
    )


_MOTION_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "eval_velocity": _sample_eval_velocity,
    "particle_at_rest": _sample_particle_at_rest,
    "cubic_at_rest": _sample_cubic_at_rest,
    "cubic_speed_sign": _sample_cubic_speed_sign,
}


def sample_motion(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """s(t)→v/a motion. High D locks out t²−nt leftovers for OpenStax cubics."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = motion_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _motion_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _MOTION_BUILDERS:
        fid = forms[0]
    item = _MOTION_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": MOTION_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": MOTION_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


MOTION_INTEGRAL_GENERATOR = "motion_along_a_line_integral"

_MOTION_INT_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("disp_linear_v",),
    "medium": ("disp_linear_v", "disp_const_v"),
    "hard": ("disp_const_v", "disp_sign_change", "disp_distance"),
    "expert": ("disp_distance",),
}


def motion_integral_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _MOTION_INT_BANDS["easy"]
    if d < 16.0:
        return _MOTION_INT_BANDS["medium"]
    if d < 20.0:
        return _MOTION_INT_BANDS["hard"]
    return _MOTION_INT_BANDS["expert"]


def _motion_int_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [MOTION_INTEGRAL_GENERATOR],
        }
        for fid in forms
    ]


def _sample_disp_linear_v(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: v=2t on [0,b]; displacement b²."""
    b = rng.randint(2, 5)
    prompt = (
        rf"v(t)=2t.\quad\text{{Find the displacement from }}t=0\text{{ to }}t={b}."
    )
    return AppDiffItem(
        prompt, str(b * b), "motion integral", "disp_linear_v",
        {"b": b},
    )


def _sample_disp_const_v(rng: random.Random) -> AppDiffItem:
    """Old exclusive D=8: constant v=b on [0,b]; displacement b²."""
    b = rng.randint(2, 5)
    prompt = (
        rf"v(t)={b}.\quad\text{{Find the displacement from }}t=0\text{{ to }}t={b}."
    )
    return AppDiffItem(
        prompt, str(b * b), "motion integral", "disp_const_v",
        {"b": b},
    )


def _sign_change_v(rng: random.Random) -> tuple[int, int]:
    """Old-path sign-change: v=2t−2c on [0,2c], zero at t=c."""
    c = rng.randint(1, 3)
    return c, 2 * c


def _sample_disp_sign_change(rng: random.Random) -> AppDiffItem:
    """v=2t−2c changes sign at t=c; net displacement on [0,2c] is 0."""
    c, t_end = _sign_change_v(rng)
    prompt = (
        rf"v(t)=2t-{2 * c}.\quad\text{{Find the displacement from }}"
        rf"t=0\text{{ to }}t={t_end}."
    )
    return AppDiffItem(
        prompt, "0", "motion integral", "disp_sign_change",
        {"c": c, "note": "net displacement zero"},
    )


def _sample_disp_distance(rng: random.Random) -> AppDiffItem:
    """Ex. 5.25 / Ex. 225: same v=2t−2c; total distance ∫|v|=2c²."""
    c, t_end = _sign_change_v(rng)
    prompt = (
        rf"v(t)=2t-{2 * c}.\quad\text{{Find the total distance traveled from }}"
        rf"t=0\text{{ to }}t={t_end}."
    )
    return AppDiffItem(
        prompt, str(2 * c * c), "motion integral", "disp_distance",
        {"c": c, "note": "total distance 2c^2"},
    )


_MOTION_INT_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "disp_linear_v": _sample_disp_linear_v,
    "disp_const_v": _sample_disp_const_v,
    "disp_sign_change": _sample_disp_sign_change,
    "disp_distance": _sample_disp_distance,
}


def sample_motion_integral(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Displacement from v(t); expert asks total distance ∫|v| on the sign-change v."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = motion_integral_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _motion_int_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _MOTION_INT_BUILDERS:
        fid = forms[0]
    item = _MOTION_INT_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": MOTION_INTEGRAL_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": MOTION_INTEGRAL_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


AREA_UNDER_CURVE_GENERATOR = "area_under_curve"

_AUC_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("auc_linear",),
    "medium": ("auc_linear", "auc_quad"),
    "hard": ("auc_quad", "auc_quad_coef"),
    "expert": ("auc_quad_coef",),
}


def area_under_curve_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _AUC_BANDS["easy"]
    if d < 16.0:
        return _AUC_BANDS["medium"]
    if d < 20.0:
        return _AUC_BANDS["hard"]
    return _AUC_BANDS["expert"]


def _auc_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [AREA_UNDER_CURVE_GENERATOR],
        }
        for fid in forms
    ]


def _auc_limits(settings: dict[str, Any]) -> tuple[int, int]:
    """Copy old `_area_under_curve` bound/k caps (min(6, bound_max), min(4, k_max))."""
    from question_engine.settings.params import calc_topic_structure_from_continuous

    structure = calc_topic_structure_from_continuous(settings)
    if structure is None:
        return 5, 4
    b_hi = max(2, min(6, int(structure.get("bound_max", 5))))
    k_hi = max(2, min(4, int(structure.get("k_max", 4))))
    return b_hi, k_hi


def _sample_auc_linear(rng: random.Random, b_hi: int) -> AppDiffItem:
    """Old-path D=0: area under y=x from 0 to b (triangle)."""
    b = rng.randint(2, max(2, b_hi))
    prompt = (
        rf"\text{{Find the area under }}y=x"
        rf"\text{{ from }}x=0\text{{ to }}x={b}."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(b * b, 2)), "area under a curve", "auc_linear",
        {"b": b},
    )


def _sample_auc_quad(rng: random.Random, b_hi: int) -> AppDiffItem:
    """Old mid: area under y=x^2 from 0 to b."""
    b = rng.randint(2, max(2, b_hi))
    prompt = (
        rf"\text{{Find the area under }}y=x^{{2}}"
        rf"\text{{ from }}x=0\text{{ to }}x={b}."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(b**3, 3)), "area under a curve", "auc_quad",
        {"b": b},
    )


def _sample_auc_quad_coef(rng: random.Random, b_hi: int, k_hi: int) -> AppDiffItem:
    """Old exclusive D≥10: area under y=k x^2 from 0 to b."""
    b = rng.randint(2, max(2, b_hi))
    k = rng.randint(2, max(2, k_hi))
    f = format_monomial_latex(k, variable="x", degree=2) or f"{k}x^{{2}}"
    prompt = (
        rf"\text{{Find the area under }}y={f}"
        rf"\text{{ from }}x=0\text{{ to }}x={b}."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(k * b**3, 3)), "area under a curve",
        "auc_quad_coef",
        {"b": b, "k": k},
    )


def sample_area_under_curve(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """FTC area under y=f(x) on [0,b]. High D locks out y=x leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = area_under_curve_forms_for_difficulty(d)
    b_hi, k_hi = _auc_limits(settings)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _auc_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "auc_linear" and fid in forms:
        item = _sample_auc_linear(rng, b_hi)
    elif fid == "auc_quad" and fid in forms:
        item = _sample_auc_quad(rng, b_hi)
    elif fid == "auc_quad_coef" and fid in forms:
        item = _sample_auc_quad_coef(rng, b_hi, k_hi)
    else:
        fid = forms[0]
        if fid == "auc_quad":
            item = _sample_auc_quad(rng, b_hi)
        elif fid == "auc_quad_coef":
            item = _sample_auc_quad_coef(rng, b_hi, k_hi)
        else:
            item = _sample_auc_linear(rng, b_hi)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": AREA_UNDER_CURVE_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": AREA_UNDER_CURVE_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


DEF_INT_MEAN_VALUE_GENERATOR = "def_int_mean_value"

_DIMVT_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("dimvt_linear",),
    "medium": ("dimvt_linear", "dimvt_quad"),
    "hard": ("dimvt_quad", "dimvt_quad_coef"),
    "expert": ("dimvt_quad_coef",),
}


def def_int_mean_value_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _DIMVT_BANDS["easy"]
    if d < 16.0:
        return _DIMVT_BANDS["medium"]
    if d < 20.0:
        return _DIMVT_BANDS["hard"]
    return _DIMVT_BANDS["expert"]


def _dimvt_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [DEF_INT_MEAN_VALUE_GENERATOR],
        }
        for fid in forms
    ]


def _dimvt_limits(settings: dict[str, Any]) -> tuple[int, int]:
    """Copy old `_def_int_mean_value` bound/k caps (min(6, bound_max), min(4, k_max))."""
    return _auc_limits(settings)


def _sample_dimvt_linear(rng: random.Random, b_hi: int) -> AppDiffItem:
    """Old-path D=0: average value of f(x)=x on [0,b]."""
    b = rng.randint(2, max(2, b_hi))
    prompt = (
        rf"\text{{Find the average value of }}f(x)=x"
        rf"\text{{ on }}[0,{b}]."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(b, 2)), "average value (integral MVT)",
        "dimvt_linear",
        {"b": b},
    )


def _sample_dimvt_quad(rng: random.Random, b_hi: int) -> AppDiffItem:
    """Old mid: average value of f(x)=x^2 on [0,b]."""
    b = rng.randint(2, max(2, b_hi))
    prompt = (
        rf"\text{{Find the average value of }}f(x)=x^{{2}}"
        rf"\text{{ on }}[0,{b}]."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(b**2, 3)), "average value (integral MVT)",
        "dimvt_quad",
        {"b": b},
    )


def _sample_dimvt_quad_coef(rng: random.Random, b_hi: int, k_hi: int) -> AppDiffItem:
    """Old exclusive D≥10: average value of f(x)=k x^2 on [0,b]."""
    b = rng.randint(2, max(2, b_hi))
    k = rng.randint(2, max(2, k_hi))
    f = format_monomial_latex(k, variable="x", degree=2) or f"{k}x^{{2}}"
    prompt = (
        rf"\text{{Find the average value of }}f(x)={f}"
        rf"\text{{ on }}[0,{b}]."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(k * b**2, 3)), "average value (integral MVT)",
        "dimvt_quad_coef",
        {"b": b, "k": k},
    )


def sample_def_int_mean_value(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Average value of f on [0,b]. High D locks out f(x)=x leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = def_int_mean_value_forms_for_difficulty(d)
    b_hi, k_hi = _dimvt_limits(settings)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _dimvt_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "dimvt_linear" and fid in forms:
        item = _sample_dimvt_linear(rng, b_hi)
    elif fid == "dimvt_quad" and fid in forms:
        item = _sample_dimvt_quad(rng, b_hi)
    elif fid == "dimvt_quad_coef" and fid in forms:
        item = _sample_dimvt_quad_coef(rng, b_hi, k_hi)
    else:
        fid = forms[0]
        if fid == "dimvt_quad":
            item = _sample_dimvt_quad(rng, b_hi)
        elif fid == "dimvt_quad_coef":
            item = _sample_dimvt_quad_coef(rng, b_hi, k_hi)
        else:
            item = _sample_dimvt_linear(rng, b_hi)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": DEF_INT_MEAN_VALUE_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": DEF_INT_MEAN_VALUE_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


RIEMANN_SUM_TABLES_GENERATOR = "riemann_sum_tables"

_RST_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("rst_left3",),
    "medium": ("rst_left3", "rst_left_right4"),
    "hard": ("rst_left_right4", "rst_midpoint"),
    "expert": ("rst_midpoint",),
}


def riemann_sum_tables_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _RST_BANDS["easy"]
    if d < 16.0:
        return _RST_BANDS["medium"]
    if d < 20.0:
        return _RST_BANDS["hard"]
    return _RST_BANDS["expert"]


def _rst_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [RIEMANN_SUM_TABLES_GENERATOR],
        }
        for fid in forms
    ]


def _sample_rst_left3(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: 3-point table, left Riemann on [0,2], Δx=1."""
    xs = [0, 1, 2]
    ys = [rng.randint(1, 5) for _ in xs]
    table = ", ".join(rf"f({x})={y}" for x, y in zip(xs, ys))
    prompt = (
        rf"{table}.\quad\text{{Approximate }}\int_{{{xs[0]}}}^{{{xs[-1]}}} f(x)\,dx"
        rf"\text{{ with a left Riemann sum.}}"
    )
    return AppDiffItem(
        prompt, str(sum(ys[:-1])), "Riemann sum from table", "rst_left3",
        {"xs": xs, "ys": ys, "kind": "left"},
    )


def _sample_rst_left_right4(rng: random.Random) -> AppDiffItem:
    """Old mid: 4-point table, left or right Riemann on [0,3], Δx=1."""
    xs = [0, 1, 2, 3]
    ys = [rng.randint(1, 6) for _ in xs]
    table = ", ".join(rf"f({x})={y}" for x, y in zip(xs, ys))
    if rng.choice((True, False)):
        total = sum(ys[:-1])
        kind = "left"
    else:
        total = sum(ys[1:])
        kind = "right"
    prompt = (
        rf"{table}.\quad\text{{Approximate }}\int_{{{xs[0]}}}^{{{xs[-1]}}} f(x)\,dx"
        rf"\text{{ with a {kind} Riemann sum.}}"
    )
    return AppDiffItem(
        prompt, str(total), "Riemann sum from table", "rst_left_right4",
        {"xs": xs, "ys": ys, "kind": kind},
    )


def _sample_rst_midpoint(rng: random.Random) -> AppDiffItem:
    """Old exclusive D≥10: midpoint values on [0,4] with Δx=2."""
    mid_vals = [rng.randint(1, 6), rng.randint(1, 6)]
    prompt = (
        rf"\text{{On }}[0,4]\text{{ with }}\Delta x=2,\text{{ the midpoint values are }}"
        rf"f(1)={mid_vals[0]}\text{{ and }}f(3)={mid_vals[1]}."
        rf"\quad\text{{Find the midpoint Riemann sum.}}"
    )
    return AppDiffItem(
        prompt, str(sum(mid_vals) * 2), "Riemann sum from table", "rst_midpoint",
        {"mid_vals": mid_vals},
    )


def sample_riemann_sum_tables(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Table Riemann sums. High D locks out 3-point left leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = riemann_sum_tables_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _rst_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "rst_left3" and fid in forms:
        item = _sample_rst_left3(rng)
    elif fid == "rst_left_right4" and fid in forms:
        item = _sample_rst_left_right4(rng)
    elif fid == "rst_midpoint" and fid in forms:
        item = _sample_rst_midpoint(rng)
    else:
        fid = forms[0]
        if fid == "rst_left_right4":
            item = _sample_rst_left_right4(rng)
        elif fid == "rst_midpoint":
            item = _sample_rst_midpoint(rng)
        else:
            item = _sample_rst_left3(rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": RIEMANN_SUM_TABLES_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": RIEMANN_SUM_TABLES_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


RIEMANN_APPROXIMATE_AREA_GENERATOR = "riemann_approximate_area"

_RAA_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("raa_linear",),
    "medium": ("raa_linear", "raa_affine"),
    "hard": ("raa_affine", "raa_quad"),
    "expert": ("raa_quad",),
}


def riemann_approximate_area_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _RAA_BANDS["easy"]
    if d < 16.0:
        return _RAA_BANDS["medium"]
    if d < 20.0:
        return _RAA_BANDS["hard"]
    return _RAA_BANDS["expert"]


def _raa_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [RIEMANN_APPROXIMATE_AREA_GENERATOR],
        }
        for fid in forms
    ]


def _raa_eval(curve: str, t: Fraction) -> Fraction:
    if curve == "linear":
        return t
    if curve == "affine":
        return t + 1
    return t * t


def _raa_total(curve: str, method: str, n_intervals: int, L: int) -> Fraction:
    dx = Fraction(L, n_intervals)
    if method == "midpoint":
        pts = [Fraction(2 * i + 1, 2) * dx for i in range(n_intervals)]
    elif method == "left":
        pts = [i * dx for i in range(n_intervals)]
    else:
        pts = [(i + 1) * dx for i in range(n_intervals)]
    return sum((_raa_eval(curve, t) * dx for t in pts), Fraction(0))


def _raa_item(
    curve: str, method: str, n_intervals: int, L: int, fid: str,
) -> AppDiffItem:
    if curve == "linear":
        f_tex, curve_kind, a, b, c = "x", "linear", 1.0, 0.0, 0.0
    elif curve == "affine":
        f_tex, curve_kind, a, b, c = r"x+1", "linear", 1.0, 1.0, 0.0
    else:
        f_tex, curve_kind, a, b, c = r"x^{2}", "quadratic", 0.0, 0.0, 1.0
    prompt = (
        rf"\text{{Use a {method} Riemann sum with }}{n_intervals}"
        rf"\text{{ equal intervals to approximate the area under }}"
        rf"f(x)={f_tex}\text{{ on }}[0,{L}]."
    )
    return AppDiffItem(
        prompt,
        frac_latex(_raa_total(curve, method, n_intervals, L)),
        "approximate area",
        fid,
        {
            "curve": curve,
            "method": method,
            "n": n_intervals,
            "L": L,
            "curve_kind": curve_kind,
            "a": a,
            "b": b,
            "c": c,
        },
    )


def _sample_raa_linear(rng: random.Random) -> AppDiffItem:
    """Easy band: f(x)=x on [0,L] with varied method, intervals, and upper bound."""
    method = rng.choice(("left", "right", "midpoint"))
    n = rng.choice((2, 4))
    L = rng.choice((2, 4, 6, 8))
    return _raa_item("linear", method, n, L, "raa_linear")


def _sample_raa_affine(rng: random.Random) -> AppDiffItem:
    """Old mid: f(x)=x+1 on [0,4], n in {2,4}, left / right / midpoint."""
    n = rng.choice((2, 4))
    method = rng.choice(("left", "right", "midpoint"))
    return _raa_item("affine", method, n, 4, "raa_affine")


def _raa_quad_nl_choices(settings: dict[str, Any]) -> list[tuple[int, int]]:
    """Copy old hard+ ``(n, L)`` pool from ``_riemann_approximate_area``."""
    from question_engine.settings.params import calc_topic_structure_from_continuous

    structure = calc_topic_structure_from_continuous(settings)
    if structure is None:
        d = _d(settings)
        structure = {
            "riemann_n_max": 4,
            "riemann_L_max": 8 if d >= 10.0 else 4,
            "unlock_medium": d >= 4.0,
            "unlock_hard": d >= 10.0,
            "unlock_advanced": d >= 14.0,
        }
    n_max = max(2, int(structure.get("riemann_n_max", 4)))
    L_max = max(4, int(structure.get("riemann_L_max", 4)))
    raw = [(2, 4)]
    if structure.get("unlock_medium"):
        raw.append((min(4, n_max), 4))
    if structure.get("unlock_hard"):
        raw.append((min(4, n_max), min(8, L_max)))
    if structure.get("unlock_advanced"):
        raw.append((n_max, L_max))
    out: list[tuple[int, int]] = []
    for pair in raw:
        if pair not in out:
            out.append(pair)
    return out


def _sample_raa_quad(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Old hard: f(x)=x^2, L/R/mid, n/L from the old structure knobs."""
    n, L = rng.choice(_raa_quad_nl_choices(settings))
    method = rng.choice(("left", "right", "midpoint"))
    return _raa_item("quad", method, n, L, "raa_quad")


def sample_riemann_approximate_area(
    rng: random.Random, settings: dict[str, Any],
) -> AppDiffItem:
    """Formula-curve finite Riemann. High D locks out f(x)=x leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = riemann_approximate_area_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _raa_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "raa_linear" and fid in forms:
        item = _sample_raa_linear(rng)
    elif fid == "raa_affine" and fid in forms:
        item = _sample_raa_affine(rng)
    elif fid == "raa_quad" and fid in forms:
        item = _sample_raa_quad(rng, settings)
    else:
        fid = forms[0]
        if fid == "raa_affine":
            item = _sample_raa_affine(rng)
        elif fid == "raa_quad":
            item = _sample_raa_quad(rng, settings)
        else:
            item = _sample_raa_linear(rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": RIEMANN_APPROXIMATE_AREA_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": RIEMANN_APPROXIMATE_AREA_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


AREA_BETWEEN_CURVES_GENERATOR = "area_between_curves"

_ABC_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("abc_linear_axis",),
    "medium": (
        "abc_linear_axis",
        "abc_quad_axis",
        "abc_hline_linear",
        "abc_diag_axis",
    ),
    "hard": ("abc_quad_axis", "abc_hline_linear", "abc_linear_quad"),
    "expert": ("abc_linear_quad",),
}


def area_between_curves_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _ABC_BANDS["easy"]
    if d < 16.0:
        return _ABC_BANDS["medium"]
    if d < 20.0:
        return _ABC_BANDS["hard"]
    return _ABC_BANDS["expert"]


def _abc_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [AREA_BETWEEN_CURVES_GENERATOR],
        }
        for fid in forms
    ]


def _abc_bound_max(settings: dict[str, Any]) -> int:
    """Copy old `_area_between_curves` bound_max (application structure, else D cliffs)."""
    d = _d(settings)
    structure = calc_application_structure_from_continuous(settings)
    if structure is not None:
        return max(2, int(structure.get("bound_max", 4)))
    return 4 if d < 8 else (5 if d < 16 else 6)


def _sample_abc_linear_axis(rng: random.Random, x: str, b_hi: int) -> AppDiffItem:
    """Old-path D=0: y=x vs y=0 on [0,b] (triangle)."""
    b = rng.randint(2, max(2, b_hi))
    prompt = (
        rf"\text{{Find the area between }}y={x}\text{{ and }}y=0"
        rf"\text{{ from }}{x}=0\text{{ to }}{x}={b}."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(b * b, 2)), "area between curves",
        "abc_linear_axis",
        {"b": b},
    )


def _sample_abc_quad_axis(rng: random.Random, x: str, b_hi: int) -> AppDiffItem:
    """Quadratic vs axis: y=a*x^2, y=b^2-x^2, or dy region x=y^2."""
    b = rng.randint(2, max(2, b_hi))
    kind = rng.choice(["x2_dx", "ax2_dx", "arch_dx", "y2_dy"])
    if kind == "ax2_dx":
        a = rng.randint(2, 4)
        prompt = (
            rf"\text{{Find the area between }}y={a}{x}^{{2}}\text{{ and }}y=0"
            rf"\text{{ from }}{x}=0\text{{ to }}{x}={b}."
        )
        ans = frac_latex(Fraction(a * b**3, 3))
        return AppDiffItem(prompt, ans, "area between curves", "abc_quad_axis", {"a": a, "b": b})
    if kind == "arch_dx":
        c = rng.randint(1, 3)
        prompt = (
            rf"\text{{Find the area between }}y={c * c}-{x}^{{2}}\text{{ and }}y=0"
            rf"\text{{ from }}{x}=-{c}\text{{ to }}{x}={c}."
        )
        ans = frac_latex(Fraction(4 * c**3, 3))
        return AppDiffItem(prompt, ans, "area between curves", "abc_quad_axis", {"c": c})
    if kind == "y2_dy":
        prompt = (
            rf"\text{{Find the area between }}{x}=y^{{2}}\text{{ and }}{x}=0"
            rf"\text{{ from }}y=0\text{{ to }}y={b}."
        )
        ans = frac_latex(Fraction(b**3, 3))
        return AppDiffItem(prompt, ans, "area between curves", "abc_quad_axis", {"b": b, "axis": "dy"})
    prompt = (
        rf"\text{{Find the area between }}y={x}^{{2}}\text{{ and }}y=0"
        rf"\text{{ from }}{x}=0\text{{ to }}{x}={b}."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(b**3, 3)), "area between curves",
        "abc_quad_axis",
        {"b": b},
    )


def _sample_abc_hline_linear(rng: random.Random, x: str, b_hi: int) -> AppDiffItem:
    """Region bounded by horizontal/vertical line, oblique line, and axis."""
    k = rng.randint(2, max(2, min(5, b_hi)))
    kind = rng.choice(["hline_x", "hline_mx", "vline_y"])
    if kind == "hline_mx":
        m = rng.randint(2, 3)
        y_top = m * k
        prompt = (
            rf"\text{{Find the area of the region bounded by }}"
            rf"y={y_top},\ y={m}{x},\text{{ and }}{x}=0."
        )
        ans = frac_latex(Fraction(k * y_top, 2))
        return AppDiffItem(prompt, ans, "area between curves", "abc_hline_linear", {"k": k, "m": m})
    if kind == "vline_y":
        prompt = (
            rf"\text{{Find the area of the region bounded by }}"
            rf"{x}={k},\ {x}=y,\text{{ and }}y=0."
        )
        ans = frac_latex(Fraction(k * k, 2))
        return AppDiffItem(prompt, ans, "area between curves", "abc_hline_linear", {"k": k, "axis": "dy"})
    prompt = (
        rf"\text{{Find the area of the region bounded by }}"
        rf"y={k},\ y={x},\text{{ and }}{x}=0."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(k * k, 2)), "area between curves",
        "abc_hline_linear",
        {"k": k},
    )


def _sample_abc_diag_axis(rng: random.Random, x: str) -> AppDiffItem:
    """Old hard-band leftover: y=k-x vs y=0 on [0,k] (same triangle as D=0)."""
    k = rng.randint(2, 4)
    prompt = (
        rf"\text{{Find the area between }}y={k}-{x}\text{{ and }}y=0"
        rf"\text{{ from }}{x}=0\text{{ to }}{x}={k}."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(k * k, 2)), "area between curves",
        "abc_diag_axis",
        {"k": k},
    )


def _sample_abc_linear_quad(rng: random.Random, x: str, *, d: float) -> AppDiffItem:
    """Two-curve crossing-bounds area (dx and dy)."""
    kind = rng.choice(["kx_x2", "ky_y2", "two_parabolas", "x_x2"])
    if kind == "kx_x2":
        k = rng.randint(2, 4)
        prompt = (
            rf"\text{{Find the area of the region bounded by }}"
            rf"y={k}{x}\text{{ and }}y={x}^{{2}}."
        )
        return AppDiffItem(
            prompt, frac_latex(Fraction(k**3, 6)), "area between curves",
            "abc_linear_quad",
            {"k": k},
        )
    if kind == "ky_y2":
        k = rng.randint(1, 3)
        kx = "y" if k == 1 else f"{k}y"
        prompt = (
            rf"\text{{Find the area of the region bounded by }}"
            rf"{x}={kx}\text{{ and }}{x}=y^{{2}}."
        )
        return AppDiffItem(
            prompt, frac_latex(Fraction(k**3, 6)), "area between curves",
            "abc_linear_quad",
            {"k": k, "axis": "dy"},
        )
    if kind == "two_parabolas":
        r = rng.randint(1, 3)
        c = 2 * r * r
        prompt = (
            rf"\text{{Find the area of the region bounded by }}"
            rf"y={x}^{{2}}\text{{ and }}y={c}-{x}^{{2}}."
        )
        return AppDiffItem(
            prompt, frac_latex(Fraction(8 * (r**3), 3)), "area between curves",
            "abc_linear_quad",
            {"r": r},
        )
    prompt = (
        rf"\text{{Find the area of the region bounded by }}"
        rf"y={x}\text{{ and }}y={x}^{{2}}."
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(1, 6)), "area between curves",
        "abc_linear_quad",
        {},
    )


def sample_area_between_curves(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """∫(top−bottom). High D locks out D=0 triangle leftovers (y=x vs 0, y=k-x vs 0)."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = area_between_curves_forms_for_difficulty(d)
    b_hi = _abc_bound_max(settings)
    x = str(settings.get("variable", "x"))
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _abc_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "abc_linear_axis" and fid in forms:
        item = _sample_abc_linear_axis(rng, x, b_hi)
    elif fid == "abc_quad_axis" and fid in forms:
        item = _sample_abc_quad_axis(rng, x, b_hi)
    elif fid == "abc_hline_linear" and fid in forms:
        item = _sample_abc_hline_linear(rng, x, b_hi)
    elif fid == "abc_diag_axis" and fid in forms:
        item = _sample_abc_diag_axis(rng, x)
    elif fid == "abc_linear_quad" and fid in forms:
        item = _sample_abc_linear_quad(rng, x, d=d)
    else:
        fid = forms[0]
        if fid == "abc_quad_axis":
            item = _sample_abc_quad_axis(rng, x, b_hi)
        elif fid == "abc_hline_linear":
            item = _sample_abc_hline_linear(rng, x, b_hi)
        elif fid == "abc_diag_axis":
            item = _sample_abc_diag_axis(rng, x)
        elif fid == "abc_linear_quad":
            item = _sample_abc_linear_quad(rng, x, d=d)
        else:
            item = _sample_abc_linear_axis(rng, x, b_hi)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": AREA_BETWEEN_CURVES_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": AREA_BETWEEN_CURVES_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


VOLUME_DISK_WASHER_GENERATOR = "volume_disk_washer"

_VDW_METHOD_TO_FORM = {
    "disk_linear": "vdw_disk_linear",
    "disk_quadratic": "vdw_disk_quadratic",
    "washer": "vdw_washer",
    # Old volume_methods aliases all emitted the washer builder.
    "shell": "vdw_washer",
    "cross_semi": "vdw_washer",
}


def volume_disk_washer_forms_for_difficulty(d: float) -> tuple[str, ...]:
    """Copy leftover cliffs from ``volume_methods`` (disk_linear out at d>=10)."""
    structure = calc_application_structure_from_continuous({"difficulty": d})
    methods = (
        structure["volume_methods"] if structure is not None else ("disk_linear",)
    )
    out: list[str] = []
    seen: set[str] = set()
    for method in methods:
        fid = _VDW_METHOD_TO_FORM.get(str(method))
        if fid and fid not in seen:
            seen.add(fid)
            out.append(fid)
    return tuple(out) or ("vdw_disk_linear",)


def _vdw_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [VOLUME_DISK_WASHER_GENERATOR],
        }
        for fid in forms
    ]


def _vdw_bound_max(settings: dict[str, Any]) -> int:
    """Copy old ``_volume_disk_washer`` bound_max from application structure."""
    structure = calc_application_structure_from_continuous(settings)
    if structure is not None:
        return max(2, int(structure.get("bound_max", 4)))
    d = _d(settings)
    if d < 4.0:
        return 4
    if d < 16.0:
        return 5
    return 6


def _vdw_pi_frac(numer: int, denom: int) -> str:
    """Format (numer/denom)·π as tidy LaTeX (old ``_pi_frac``)."""
    value = Fraction(numer, denom)
    if value.denominator == 1:
        if value.numerator == 1:
            return r"\pi"
        if value.numerator == -1:
            return r"-\pi"
        return rf"{value.numerator}\pi"
    if value.numerator == 1:
        return rf"\frac{{\pi}}{{{value.denominator}}}"
    if value.numerator == -1:
        return rf"-\frac{{\pi}}{{{value.denominator}}}"
    return rf"\frac{{{value.numerator}\pi}}{{{value.denominator}}}"


def _sample_vdw_disk_linear(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old-path D=0: rotate y=x on [0,n] about the x-axis (disk)."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{Find the volume of the solid formed by rotating }}"
        rf"y={x}\text{{ on }}[0,{n}]\text{{ about the }}{x}\text{{-axis (disk method).}}"
    )
    return AppDiffItem(
        prompt, _vdw_pi_frac(n**3, 3), "volume disk/washer", "vdw_disk_linear",
        {"n": n},
    )


def _sample_vdw_disk_quadratic(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old mid: rotate y=x^2 on [0,n] about the x-axis (disk)."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{Find the volume of the solid formed by rotating }}"
        rf"y={x}^{{2}}\text{{ on }}[0,{n}]\text{{ about the }}{x}\text{{-axis (disk method).}}"
    )
    return AppDiffItem(
        prompt, _vdw_pi_frac(n**5, 5), "volume disk/washer", "vdw_disk_quadratic",
        {"n": n},
    )


def _sample_vdw_washer(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old exclusive high D: washer between y=n and y=x on [0,n]."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{Find the volume of the solid formed by rotating the region between }}"
        rf"y={n}\text{{ and }}y={x}\text{{ on }}[0,{n}]"
        rf"\text{{ about the }}{x}\text{{-axis (washer method).}}"
    )
    return AppDiffItem(
        prompt, _vdw_pi_frac(2 * n**3, 3), "volume disk/washer", "vdw_washer",
        {"n": n},
    )


def sample_volume_disk_washer(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Rotate about the x-axis. High D locks out disk y=x leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = volume_disk_washer_forms_for_difficulty(d)
    n_hi = _vdw_bound_max(settings)
    x = str(settings.get("variable", "x"))
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _vdw_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "vdw_disk_linear" and fid in forms:
        item = _sample_vdw_disk_linear(rng, x, n_hi)
    elif fid == "vdw_disk_quadratic" and fid in forms:
        item = _sample_vdw_disk_quadratic(rng, x, n_hi)
    elif fid == "vdw_washer" and fid in forms:
        item = _sample_vdw_washer(rng, x, n_hi)
    else:
        fid = forms[0]
        if fid == "vdw_disk_quadratic":
            item = _sample_vdw_disk_quadratic(rng, x, n_hi)
        elif fid == "vdw_washer":
            item = _sample_vdw_washer(rng, x, n_hi)
        else:
            item = _sample_vdw_disk_linear(rng, x, n_hi)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": VOLUME_DISK_WASHER_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": VOLUME_DISK_WASHER_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


VOLUME_SHELL_GENERATOR = "volume_shell"

_VSH_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("vsh_linear",),
    "medium": ("vsh_linear", "vsh_quadratic"),
    "hard": ("vsh_quadratic", "vsh_line"),
    "expert": ("vsh_line",),
}


def volume_shell_forms_for_difficulty(d: float) -> tuple[str, ...]:
    """Leftover lockout of exclusive cliffs (old band == easy/medium/hard)."""
    if d < 8.0:
        return _VSH_BANDS["easy"]
    if d < 16.0:
        return _VSH_BANDS["medium"]
    if d < 20.0:
        return _VSH_BANDS["hard"]
    return _VSH_BANDS["expert"]


def _vsh_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [VOLUME_SHELL_GENERATOR],
        }
        for fid in forms
    ]


def _vsh_bound_max(settings: dict[str, Any]) -> int:
    """Copy old ``_volume_shell`` bound_max from application structure."""
    structure = calc_application_structure_from_continuous(settings)
    if structure is not None:
        return max(2, int(structure.get("bound_max", 4)))
    d = _d(settings)
    if d < 16.0:
        return 4
    return 5


def _sample_vsh_linear(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old-path D=0: rotate y=x on [0,n] about the y-axis (shell)."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{Find the volume of the solid formed by rotating }}"
        rf"y={x}\text{{ on }}[0,{n}]\text{{ about the }}y\text{{-axis (shell method).}}"
    )
    return AppDiffItem(
        prompt, _vdw_pi_frac(2 * n**3, 3), "volume by shells", "vsh_linear",
        {"n": n},
    )


def _sample_vsh_quadratic(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old mid: rotate y=x^2 on [0,n] about the y-axis (shell)."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{Find the volume of the solid formed by rotating }}"
        rf"y={x}^{{2}}\text{{ on }}[0,{n}]\text{{ about the }}y\text{{-axis (shell method).}}"
    )
    return AppDiffItem(
        prompt, _vdw_pi_frac(n**4, 2), "volume by shells", "vsh_quadratic",
        {"n": n},
    )


def _sample_vsh_line(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old exclusive high D: rotate y=n-x on [0,n] about the y-axis (shell)."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{Find the volume of the solid formed by rotating }}"
        rf"y={n}-{x}\text{{ on }}[0,{n}]\text{{ about the }}y\text{{-axis (shell method).}}"
    )
    return AppDiffItem(
        prompt, _vdw_pi_frac(n**3, 3), "volume by shells", "vsh_line",
        {"n": n},
    )


def sample_volume_shell(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Rotate about the y-axis (shell). High D locks out leftover y=x."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = volume_shell_forms_for_difficulty(d)
    n_hi = _vsh_bound_max(settings)
    x = str(settings.get("variable", "x"))
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _vsh_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "vsh_linear" and fid in forms:
        item = _sample_vsh_linear(rng, x, n_hi)
    elif fid == "vsh_quadratic" and fid in forms:
        item = _sample_vsh_quadratic(rng, x, n_hi)
    elif fid == "vsh_line" and fid in forms:
        item = _sample_vsh_line(rng, x, n_hi)
    else:
        fid = forms[0]
        if fid == "vsh_quadratic":
            item = _sample_vsh_quadratic(rng, x, n_hi)
        elif fid == "vsh_line":
            item = _sample_vsh_line(rng, x, n_hi)
        else:
            item = _sample_vsh_linear(rng, x, n_hi)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": VOLUME_SHELL_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": VOLUME_SHELL_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


VOLUME_CROSS_SECTIONS_GENERATOR = "volume_cross_sections"

_VCS_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("vcs_square",),
    "medium": ("vcs_square", "vcs_equilateral"),
    "hard": ("vcs_equilateral", "vcs_semicircle"),
    "expert": ("vcs_semicircle",),
}


def volume_cross_sections_forms_for_difficulty(d: float) -> tuple[str, ...]:
    """Leftover lockout of exclusive cliffs (old band == easy/medium/hard)."""
    if d < 8.0:
        return _VCS_BANDS["easy"]
    if d < 16.0:
        return _VCS_BANDS["medium"]
    if d < 20.0:
        return _VCS_BANDS["hard"]
    return _VCS_BANDS["expert"]


def _vcs_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [VOLUME_CROSS_SECTIONS_GENERATOR],
        }
        for fid in forms
    ]


def _vcs_bound_max(settings: dict[str, Any]) -> int:
    """Copy old ``_volume_cross_sections`` bound_max from application structure."""
    structure = calc_application_structure_from_continuous(settings)
    if structure is not None:
        return max(2, int(structure.get("bound_max", 4)))
    return 5


def _sample_vcs_square(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old-path D=0: square cross sections of side x on [0, n]."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{A solid has square cross sections of side length }}{x}"
        rf"\text{{ for }}0\le {x}\le {n}.\text{{ Find its volume.}}"
    )
    return AppDiffItem(
        prompt, frac_latex(Fraction(n**3, 3)), "volume cross sections",
        "vcs_square", {"n": n},
    )


def _sample_vcs_equilateral(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old mid: equilateral-triangle cross sections of side x on [0, n]."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{A solid has equilateral-triangle cross sections of side }}{x}"
        rf"\text{{ for }}0\le {x}\le {n}.\text{{ Find its volume.}}"
    )
    # Old path left n^3/12 unreduced (e.g. 64√3/12, not 16√3/3).
    return AppDiffItem(
        prompt, rf"\frac{{{n**3}\sqrt{{3}}}}{{12}}", "volume cross sections",
        "vcs_equilateral", {"n": n},
    )


def _sample_vcs_semicircle(rng: random.Random, x: str, n_hi: int) -> AppDiffItem:
    """Old exclusive high D: semicircles with diameter x on [0, n]."""
    n = rng.randint(2, max(2, n_hi))
    prompt = (
        rf"\text{{Cross sections perpendicular to the }}{x}\text{{-axis on }}[0,{n}]"
        rf"\text{{ are semicircles with diameter }}{x}.\text{{ Find the volume.}}"
    )
    return AppDiffItem(
        prompt, _vdw_pi_frac(n**3, 24), "volume cross sections",
        "vcs_semicircle", {"n": n},
    )


def sample_volume_cross_sections(
    rng: random.Random, settings: dict[str, Any]
) -> AppDiffItem:
    """Known cross sections. High D locks out leftover squares."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = volume_cross_sections_forms_for_difficulty(d)
    n_hi = _vcs_bound_max(settings)
    x = str(settings.get("variable", "x"))
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _vcs_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid == "vcs_square" and fid in forms:
        item = _sample_vcs_square(rng, x, n_hi)
    elif fid == "vcs_equilateral" and fid in forms:
        item = _sample_vcs_equilateral(rng, x, n_hi)
    elif fid == "vcs_semicircle" and fid in forms:
        item = _sample_vcs_semicircle(rng, x, n_hi)
    else:
        fid = forms[0]
        if fid == "vcs_equilateral":
            item = _sample_vcs_equilateral(rng, x, n_hi)
        elif fid == "vcs_semicircle":
            item = _sample_vcs_semicircle(rng, x, n_hi)
        else:
            item = _sample_vcs_square(rng, x, n_hi)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": VOLUME_CROSS_SECTIONS_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": VOLUME_CROSS_SECTIONS_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


DE_INTRO_GENERATOR = "de_introduction"

_DE_INTRO_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("verify_exp",),
    "medium": ("verify_exp", "verify_euler"),
    "hard": ("verify_euler",),
    "expert": ("verify_euler",),
}


def de_intro_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _DE_INTRO_BANDS["easy"]
    if d < 16.0:
        return _DE_INTRO_BANDS["medium"]
    if d < 20.0:
        return _DE_INTRO_BANDS["hard"]
    return _DE_INTRO_BANDS["expert"]


def _de_intro_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [DE_INTRO_GENERATOR],
        }
        for fid in forms
    ]


def _sample_verify_exp(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: y=Ce^{kx} solves y'=ky (OpenStax Vol 2 §4.1 verify)."""
    k = rng.randint(2, 5)
    prompt = rf"\text{{Verify that }}y=Ce^{{{k}x}}\text{{ solves }}y'={k}y."
    answer = rf"y'={k}Ce^{{{k}x}}={k}y"
    return AppDiffItem(
        prompt, answer, "DE intro", "verify_exp",
        {"k": k},
    )


def _sample_verify_euler(rng: random.Random) -> AppDiffItem:
    """Old exclusive D≥8: y=Cx^n solves x y'=n y for x>0."""
    n = rng.randint(2, 4)
    prompt = (
        rf"\text{{Verify that }}y=Cx^{{{n}}}\text{{ solves }}"
        rf"x\,y'={n}y\text{{ for }}x>0."
    )
    power = n - 1
    deriv = rf"{n}Cx" if power == 1 else rf"{n}Cx^{{{power}}}"
    answer = rf"y'={deriv}\Rightarrow x y'={n}y"
    return AppDiffItem(
        prompt, answer, "DE intro", "verify_euler",
        {"n": n},
    )


_DE_INTRO_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "verify_exp": _sample_verify_exp,
    "verify_euler": _sample_verify_euler,
}


def sample_de_intro(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Verify a proposed DE solution. High D locks out exponential leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = de_intro_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _de_intro_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _DE_INTRO_BUILDERS:
        fid = forms[0]
    item = _DE_INTRO_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": DE_INTRO_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": DE_INTRO_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


SLOPE_FIELD_GENERATOR = "slope_field_interpret"

_SLOPE_FIELD_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("sf_x",),
    "medium": ("sf_x", "sf_x_plus_y"),
    "hard": ("sf_x_plus_y", "sf_xy"),
    "expert": ("sf_xy",),
}


def slope_field_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _SLOPE_FIELD_BANDS["easy"]
    if d < 16.0:
        return _SLOPE_FIELD_BANDS["medium"]
    if d < 20.0:
        return _SLOPE_FIELD_BANDS["hard"]
    return _SLOPE_FIELD_BANDS["expert"]


def _slope_field_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [SLOPE_FIELD_GENERATOR],
        }
        for fid in forms
    ]


def _sample_sf_x(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: evaluate y'=x at a lattice point (OpenStax Vol 2 §4.2)."""
    px = rng.randint(-3, 3)
    py = rng.randint(-3, 3)
    prompt = rf"\text{{For }}y'=x,\text{{ what is the slope at }}({px},{py})?"
    answer = str(px)
    return AppDiffItem(
        prompt, answer, "slope field interpret", "sf_x",
        {"px": px, "py": py},
    )


def _sample_sf_x_plus_y(rng: random.Random) -> AppDiffItem:
    """Old mid: evaluate y'=x+y at a lattice point."""
    px = rng.randint(-3, 3)
    py = rng.randint(-3, 3)
    prompt = rf"\text{{For }}y'=x+y,\text{{ what is the slope at }}({px},{py})?"
    answer = str(px + py)
    return AppDiffItem(
        prompt, answer, "slope field interpret", "sf_x_plus_y",
        {"px": px, "py": py},
    )


def _sample_sf_xy(rng: random.Random) -> AppDiffItem:
    """Old exclusive D≥16: evaluate y'=xy at a lattice point."""
    px = rng.randint(-3, 3)
    py = rng.randint(-3, 3)
    prompt = rf"\text{{For }}y'=xy,\text{{ what is the slope at }}({px},{py})?"
    answer = str(px * py)
    return AppDiffItem(
        prompt, answer, "slope field interpret", "sf_xy",
        {"px": px, "py": py},
    )


_SLOPE_FIELD_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "sf_x": _sample_sf_x,
    "sf_x_plus_y": _sample_sf_x_plus_y,
    "sf_xy": _sample_sf_xy,
}


def sample_slope_field(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Eval y' at a point. High D locks out y'=x leftover, then y'=x+y leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = slope_field_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _slope_field_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _SLOPE_FIELD_BUILDERS:
        fid = forms[0]
    item = _SLOPE_FIELD_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": SLOPE_FIELD_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": SLOPE_FIELD_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


SEPARABLE_GENERATOR = "separable_diff_eq"

_SEPARABLE_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("sep_poly",),
    "medium": ("sep_poly", "sep_exp"),
    "hard": ("sep_exp", "sep_homogeneous"),
    "expert": ("sep_homogeneous",),
}


def separable_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _SEPARABLE_BANDS["easy"]
    if d < 16.0:
        return _SEPARABLE_BANDS["medium"]
    if d < 20.0:
        return _SEPARABLE_BANDS["hard"]
    return _SEPARABLE_BANDS["expert"]


def _separable_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [SEPARABLE_GENERATOR],
        }
        for fid in forms
    ]


def _sample_sep_poly(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: dy/dx=ax, y(0)=c0 (OpenStax Vol 2 §4.3 separate+integrate)."""
    a = rng.randint(1, 3)
    c0 = rng.randint(1, 5)
    rhs = "x" if a == 1 else rf"{a}x"
    prompt = rf"\text{{Solve }}\frac{{dy}}{{dx}}={rhs},\ y(0)={c0}."
    if a == 1:
        answer = rf"y=\frac{{1}}{{2}}x^2+{c0}"
    elif a == 2:
        answer = rf"y=x^2+{c0}"
    elif a % 2 == 0:
        answer = rf"y={a // 2}x^2+{c0}"
    else:
        answer = rf"y=\frac{{{a}}}{{2}}x^2+{c0}"
    return AppDiffItem(
        prompt, answer, "separable DE", "sep_poly",
        {"a": a, "c0": c0},
    )


def _sample_sep_exp(rng: random.Random) -> AppDiffItem:
    """Old exclusive D=8: dy/dx=ky, y(0)=c0."""
    k = rng.randint(2, 4)
    c0 = rng.randint(1, 5)
    prompt = rf"\text{{Solve }}\frac{{dy}}{{dx}}={k}y,\ y(0)={c0}."
    answer = rf"y={c0}e^{{{k}x}}"
    return AppDiffItem(
        prompt, answer, "separable DE", "sep_exp",
        {"k": k, "c0": c0},
    )


def _sample_sep_homogeneous(rng: random.Random) -> AppDiffItem:
    """D>=16: dy/dx = k*y/x for x>0, y(1)=c0 => y = c0*x^k."""
    k = rng.choice((1, 2, 3))
    c0 = rng.randint(2, 7)
    num = "y" if k == 1 else f"{k}y"
    prompt = rf"\text{{Solve }}\frac{{dy}}{{dx}}=\frac{{{num}}}{{x}}\text{{ for }}x>0,\ y(1)={c0}."
    x_pow = "x" if k == 1 else rf"x^{{{k}}}"
    answer = rf"y={c0}{x_pow}"
    return AppDiffItem(
        prompt, answer, "separable DE", "sep_homogeneous",
        {"k": k, "c0": c0},
    )


_SEPARABLE_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "sep_poly": _sample_sep_poly,
    "sep_exp": _sample_sep_exp,
    "sep_homogeneous": _sample_sep_homogeneous,
}


def sample_separable_de(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Separable IVP. High D locks out poly leftover, then exp leftover."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = separable_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _separable_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _SEPARABLE_BUILDERS:
        fid = forms[0]
    item = _SEPARABLE_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": SEPARABLE_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": SEPARABLE_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


GROWTH_DECAY_GENERATOR = "calc_continuous_growth_decay"

_GROWTH_DECAY_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("egd_growth_story",),
    "medium": ("egd_growth_story", "egd_decay_story", "egd_ivp"),
    "hard": ("egd_decay_story", "egd_ivp", "egd_doubling", "egd_half_life"),
    "expert": ("egd_doubling", "egd_half_life"),
}

_EGD_GROWTH_CONTEXTS = (
    ("A", "population", "people", "years"),
    ("A", "bacterial culture", "cells", "hours"),
    ("An", "investment", "dollars", "years"),
)
_EGD_DECAY_CONTEXTS = (
    ("A", "radioactive sample", "grams", "years"),
    ("A", "medicine dose", "mg", "hours"),
    ("A", "population", "people", "years"),
)


def growth_decay_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _GROWTH_DECAY_BANDS["easy"]
    if d < 16.0:
        return _GROWTH_DECAY_BANDS["medium"]
    if d < 20.0:
        return _GROWTH_DECAY_BANDS["hard"]
    return _GROWTH_DECAY_BANDS["expert"]


def _growth_decay_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [GROWTH_DECAY_GENERATOR],
        }
        for fid in forms
    ]


def _sample_egd_growth_story(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: story find y(t) from y'=ky (OpenStax Vol 1 §6.8)."""
    k = rng.randint(1, 3)
    y0 = rng.choice([10, 20, 50, 100])
    t = rng.randint(1, 3)
    art, name, unit, time_unit = rng.choice(_EGD_GROWTH_CONTEXTS)
    ky = "y" if k == 1 else f"{k}y"
    prompt = (
        rf"\text{{{art} {name} of }}{y0}\text{{ {unit} grows continuously according to }}"
        rf"y'={ky}.\text{{ Find }}y({t})\text{{ ({time_unit}).}}"
    )
    answer = rf"{y0}e^{{{k * t}}}"
    return AppDiffItem(
        prompt, answer, "continuous growth/decay", "egd_growth_story",
        {"k": k, "y0": y0, "t": t},
    )


def _sample_egd_decay_story(rng: random.Random) -> AppDiffItem:
    """Old exclusive D=8: story find y(t) from y'=-ky."""
    k = rng.randint(1, 3)
    y0 = rng.choice([80, 100, 200])
    t = rng.randint(1, 4)
    art, name, unit, time_unit = rng.choice(_EGD_DECAY_CONTEXTS)
    ky = "-y" if k == 1 else f"-{k}y"
    prompt = (
        rf"\text{{{art} {name} of }}{y0}\text{{ {unit} decays continuously according to }}"
        rf"y'={ky}.\text{{ Find }}y({t})\text{{ ({time_unit}).}}"
    )
    answer = rf"{y0}e^{{-{k * t}}}"
    return AppDiffItem(
        prompt, answer, "continuous growth/decay", "egd_decay_story",
        {"k": k, "y0": y0, "t": t},
    )


def _sample_egd_ivp(rng: random.Random) -> AppDiffItem:
    """Old exclusive D=8: solve y'=ky, y(0)=y0."""
    k = rng.randint(2, 4)
    y0 = rng.randint(2, 8)
    prompt = rf"\text{{Solve }}y'={k}y,\ y(0)={y0}."
    answer = rf"y={y0}e^{{{k}x}}"
    return AppDiffItem(
        prompt, answer, "continuous growth/decay", "egd_ivp",
        {"k": k, "y0": y0},
    )


def _sample_egd_doubling(rng: random.Random) -> AppDiffItem:
    """Old exclusive D≥16: amount after n doubling times."""
    y0 = rng.choice([50, 100, 200])
    n_dbl = rng.randint(2, 4)
    art, name, unit, _tu = rng.choice(_EGD_GROWTH_CONTEXTS)
    prompt = (
        rf"\text{{{art} {name} of }}{y0}\text{{ {unit} doubles continuously every }}"
        rf"T\text{{ years. How much is present after }}{n_dbl}T\text{{ years?}}"
    )
    answer = str(y0 * (2 ** n_dbl))
    return AppDiffItem(
        prompt, answer, "continuous growth/decay", "egd_doubling",
        {"y0": y0, "n": n_dbl},
    )


def _sample_egd_half_life(rng: random.Random) -> AppDiffItem:
    """Old exclusive D≥16: amount after n half-lives."""
    y0 = rng.choice([64, 128, 256])
    n_half = rng.randint(2, 4)
    art, name, unit, _tu = rng.choice(_EGD_DECAY_CONTEXTS)
    prompt = (
        rf"\text{{{art} {name} of }}{y0}\text{{ {unit} has continuous half-life }}"
        rf"T.\text{{ How much remains after }}{n_half}T?"
    )
    answer = str(y0 // (2 ** n_half))
    return AppDiffItem(
        prompt, answer, "continuous growth/decay", "egd_half_life",
        {"y0": y0, "n": n_half},
    )


_GROWTH_DECAY_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "egd_growth_story": _sample_egd_growth_story,
    "egd_decay_story": _sample_egd_decay_story,
    "egd_ivp": _sample_egd_ivp,
    "egd_doubling": _sample_egd_doubling,
    "egd_half_life": _sample_egd_half_life,
}


def sample_growth_decay(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Continuous y'=ky. High D locks out easy growth leftover, then mid IVP/decay."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = growth_decay_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _growth_decay_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _GROWTH_DECAY_BUILDERS:
        fid = forms[0]
    item = _GROWTH_DECAY_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": GROWTH_DECAY_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": GROWTH_DECAY_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


def sample_optimization(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """OpenStax §4.7 WP frames; ``form_id`` is the frame id for the live loop."""
    from question_engine.frameworks.primitives.optimization_frames import (
        optimization_frames_for_difficulty,
        optimization_live_metadata,
        sample_optimization_frame,
    )

    d = _d(settings)
    structure = calc_application_structure_from_continuous(settings)
    if structure is None:
        frames: tuple[str, ...] = ("rectangle_perimeter",)
    else:
        raw = structure.get("opt_frames")
        frames = tuple(str(f) for f in raw) if raw else optimization_frames_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    item = sample_optimization_frame(
        rng, frames=frames, d=d, quality_weights=quality_weights
    )
    meta = optimization_live_metadata(item)
    return AppDiffItem(
        item.prompt_latex,
        item.answer_latex,
        item.label,
        item.frame_id,
        meta,
    )


CURVE_SKETCH_GENERATOR = "curve_sketching"

_SKETCH_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("parabola_sketch",),
    "medium": ("parabola_sketch", "cubic_sketch_checklist"),
    "hard": ("cubic_sketch_checklist", "cubic_shifted_sketch"),
    "expert": ("cubic_shifted_sketch",),
}


def curve_sketch_forms_for_difficulty(d: float) -> tuple[str, ...]:
    if d < 8.0:
        return _SKETCH_BANDS["easy"]
    if d < 16.0:
        return _SKETCH_BANDS["medium"]
    if d < 20.0:
        return _SKETCH_BANDS["hard"]
    return _SKETCH_BANDS["expert"]


def _sketch_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [CURVE_SKETCH_GENERATOR],
        }
        for fid in forms
    ]


def _sample_parabola_sketch(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: vertex + concavity of (x−h)²."""
    h = rng.randint(1, 4)
    prompt = (
        rf"\text{{For }}f(x)=(x-{h})^{{2}},\text{{ list the vertex "
        rf"and concavity.}}"
    )
    answer = rf"\text{{vertex }}({h},0);\text{{ concave up}}"
    return AppDiffItem(
        prompt, answer, "curve sketch", "parabola_sketch",
        {"h": h},
    )


def _sample_cubic_sketch_checklist(rng: random.Random) -> AppDiffItem:
    """Reuse ``_cubic_odd``: extrema at ±a, inflection at 0. Mid-D leftover."""
    a, c, body = _cubic_odd(rng)
    ymax, ymin = 2 * a**3 + c, -2 * a**3 + c
    prompt = (
        rf"\text{{For }}f(x)={body},\text{{ list relative extrema and "
        rf"the inflection point.}}"
    )
    answer = (
        rf"\text{{rel max }}{ymax}\text{{ at }}x={-a};"
        rf"\text{{ rel min }}{ymin}\text{{ at }}x={a};"
        rf"\text{{ inflection at }}x=0"
    )
    return AppDiffItem(
        prompt, answer, "curve sketch", "cubic_sketch_checklist",
        {"a": a, "c": c, "inflection": 0},
    )


def _sample_cubic_shifted_sketch(rng: random.Random) -> AppDiffItem:
    """Translate ``_cubic_odd`` so the inflection is at h≠0 (same idea as Ex. 4.19)."""
    a, k, _ = _cubic_odd(rng)
    h = rng.choice((-3, -2, -1, 1, 2, 3, 4))
    coeffs = [
        1,
        -3 * h,
        3 * h * h - 3 * a * a,
        -h**3 + 3 * a * a * h + k,
    ]
    body = _poly_body(coeffs)
    xmax, xmin = h - a, h + a
    ymax, ymin = 2 * a**3 + k, -2 * a**3 + k
    prompt = (
        rf"\text{{For }}f(x)={body},\text{{ list relative extrema and "
        rf"the inflection point.}}"
    )
    answer = (
        rf"\text{{rel max }}{ymax}\text{{ at }}x={xmax};"
        rf"\text{{ rel min }}{ymin}\text{{ at }}x={xmin};"
        rf"\text{{ inflection at }}x={h}"
    )
    return AppDiffItem(
        prompt, answer, "curve sketch", "cubic_shifted_sketch",
        {"a": a, "h": h, "k": k, "inflection": h},
    )


_SKETCH_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "parabola_sketch": _sample_parabola_sketch,
    "cubic_sketch_checklist": _sample_cubic_sketch_checklist,
    "cubic_shifted_sketch": _sample_cubic_shifted_sketch,
}


def sample_curve_sketching(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Checklist of vertex / extrema / inflection. High D locks out inflect-at-0."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = curve_sketch_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _sketch_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _SKETCH_BUILDERS:
        fid = forms[0]
    item = _SKETCH_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "generator": CURVE_SKETCH_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": CURVE_SKETCH_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


def sample_related_rates(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """OpenStax §4.1 WP frames; ``form_id`` is the frame id for the live loop."""
    from question_engine.frameworks.primitives.related_rates_frames import (
        related_frames_for_difficulty,
        related_rates_live_metadata,
        sample_related_rates_frame,
    )

    d = _d(settings)
    structure = calc_application_structure_from_continuous(settings)
    if structure is None:
        frames: tuple[str, ...] = ("expanding_circle",)
        r_max, rate_max = 10, 5
    else:
        raw = structure.get("related_frames") or structure.get("related_shapes") or (
            "expanding_circle",
        )
        legacy = {
            "circle": "expanding_circle",
            "sphere": "expanding_sphere",
            "cone": "cone_similar",
        }
        frames = tuple(legacy.get(str(f), str(f)) for f in raw) or related_frames_for_difficulty(d)
        r_max = max(3, int(structure["radius_max"]))
        rate_max = max(1, int(structure["rate_max"]))
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    item = sample_related_rates_frame(
        rng,
        frames=frames,
        r_max=r_max,
        rate_max=rate_max,
        d=d,
        quality_weights=quality_weights,
    )
    meta = related_rates_live_metadata(item)
    return AppDiffItem(
        item.prompt_latex,
        item.answer_latex,
        item.label,
        item.frame_id,
        meta,
    )


GRAPHICAL_F_FP_GENERATOR = "graphical_f_fp"

_GRAPHICAL_F_FP_BANDS: dict[str, tuple[str, ...]] = {
    "easy": ("fp_linear_sign",),
    "hard": ("fp_quadratic_sign",),
}


def graphical_f_fp_forms_for_difficulty(d: float) -> tuple[str, ...]:
    """Exclusive cliff already: linear leftover only below D=8, else quadratic."""
    if d < 8.0:
        return _GRAPHICAL_F_FP_BANDS["easy"]
    return _GRAPHICAL_F_FP_BANDS["hard"]


def _graphical_f_fp_form_rows(forms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [
        {
            "form_id": fid,
            "d_min": 0.0,
            "d_weight": 1.0,
            "generation_status": "implemented",
            "generator_keys": [GRAPHICAL_F_FP_GENERATOR],
        }
        for fid in forms
    ]


def _sample_fp_linear_sign(rng: random.Random) -> AppDiffItem:
    """Old-path D=0: sign chart of linear f' (no figure bank)."""
    c = rng.randint(1, 5)
    prompt = (
        rf"f'(x)=x-{c}.\text{{ On which interval is }}f\text{{ decreasing?}}"
    )
    answer = rf"(-\infty,{c})"
    return AppDiffItem(
        prompt, answer, "graphical f/f'", "fp_linear_sign",
        {"c": c},
    )


def _sample_fp_quadratic_sign(rng: random.Random) -> AppDiffItem:
    """Old exclusive D≥8: sign chart of quadratic f' (no figure bank)."""
    a = rng.randint(1, 4)
    prompt = (
        rf"f'(x)=x^{{2}}-{a * a}.\text{{ On which intervals is }}f"
        rf"\text{{ increasing?}}"
    )
    answer = rf"(-\infty,{-a})\cup({a},\infty)"
    return AppDiffItem(
        prompt, answer, "graphical f/f'", "fp_quadratic_sign",
        {"a": a},
    )


_GRAPHICAL_F_FP_BUILDERS: dict[str, Callable[[random.Random], AppDiffItem]] = {
    "fp_linear_sign": _sample_fp_linear_sign,
    "fp_quadratic_sign": _sample_fp_quadratic_sign,
}


def sample_graphical_f_fp(rng: random.Random, settings: dict[str, Any]) -> AppDiffItem:
    """Sign of explicit f'. High D locks out linear leftover. No figure bank."""
    from question_engine.frameworks.primitives.openstax_form_catalogs import (
        select_form_id,
    )

    d = _d(settings)
    forms = graphical_f_fp_forms_for_difficulty(d)
    qw = settings.get("live_quality_form_weights")
    quality_weights = qw if isinstance(qw, dict) else None
    form = select_form_id(
        _graphical_f_fp_form_rows(forms), d=d, rng=rng, quality_weights=quality_weights
    )
    fid = str(form.get("form_id") or forms[0])
    if fid not in _GRAPHICAL_F_FP_BUILDERS:
        fid = forms[0]
    item = _GRAPHICAL_F_FP_BUILDERS[fid](rng)
    meta = {
        **item.metadata,
        "form_id": fid,
        "family": fid,
        "frame_id": fid,
        "generator": GRAPHICAL_F_FP_GENERATOR,
        "spec_snapshot": {
            "form_id": fid,
            "family": fid,
            "generator": GRAPHICAL_F_FP_GENERATOR,
        },
    }
    return AppDiffItem(
        item.prompt_latex, item.answer_latex, item.label, fid, meta
    )


_SAMPLERS: dict[Kind, Callable[[random.Random, dict[str, Any]], AppDiffItem]] = {
    "relative_extrema": sample_relative_extrema,
    "absolute_extrema": sample_absolute_extrema,
    "concavity": sample_concavity,
    "mean_value": sample_mean_value,
    "rolles": sample_rolles,
    "newtons_method": sample_newton,
    "motion": sample_motion,
    "motion_integral": sample_motion_integral,
    "area_under_curve": sample_area_under_curve,
    "area_between_curves": sample_area_between_curves,
    "volume_disk_washer": sample_volume_disk_washer,
    "volume_shell": sample_volume_shell,
    "volume_cross_sections": sample_volume_cross_sections,
    "def_int_mean_value": sample_def_int_mean_value,
    "riemann_sum_tables": sample_riemann_sum_tables,
    "riemann_approximate_area": sample_riemann_approximate_area,
    "de_intro": sample_de_intro,
    "slope_field": sample_slope_field,
    "separable": sample_separable_de,
    "growth_decay": sample_growth_decay,
    "optimization": sample_optimization,
    "increase_decrease": sample_intervals_increase,
    "curve_sketching": sample_curve_sketching,
    "graphical_f_fp": sample_graphical_f_fp,
    "related_rates": sample_related_rates,
    "differentials": sample_differentials,
    "linear_approximation": sample_linear_approximation,
    "tangent_normal": sample_tangent_normal_line,
}


def sample_app_diff(
    kind: Kind,
    settings: dict[str, Any],
    *,
    rng: random.Random | None = None,
) -> AppDiffItem:
    rng = rng or random.Random()
    return _SAMPLERS[kind](rng, settings)
