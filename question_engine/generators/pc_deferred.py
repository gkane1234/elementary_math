"""Named Precalc engines for former ``precalc_foundations`` stub leaves.

Shapes follow OpenStax Precalculus 2e sections.
``pc_3d_vectors_operations`` is add/subtract/scalar/linear-combo (not cross product).
"""

from __future__ import annotations

import math
import random
from fractions import Fraction
from typing import Any, Callable

from question_engine.core.models import Question
from question_engine.generators.utils import (
    _make_questions,
    format_linear_latex,
    format_polynomial_latex,
    frac_latex,
)

Generator = Callable[[str, dict], list[Question]]

_RADIAN_LABELS: dict[int, str] = {
    0: "0",
    30: r"\frac{\pi}{6}",
    45: r"\frac{\pi}{4}",
    60: r"\frac{\pi}{3}",
    90: r"\frac{\pi}{2}",
    120: r"\frac{2\pi}{3}",
    135: r"\frac{3\pi}{4}",
    150: r"\frac{5\pi}{6}",
    180: r"\pi",
    210: r"\frac{7\pi}{6}",
    225: r"\frac{5\pi}{4}",
    240: r"\frac{4\pi}{3}",
    270: r"\frac{3\pi}{2}",
    300: r"\frac{5\pi}{3}",
    315: r"\frac{7\pi}{4}",
    330: r"\frac{11\pi}{6}",
    360: r"2\pi",
}

_TRIG_EXACT_COS_SIN: dict[int, tuple[str, str, str]] = {
    0: ("0", "1", "0"),
    30: (r"\frac{\pi}{6}", r"\frac{\sqrt{3}}{2}", r"\frac{1}{2}"),
    45: (r"\frac{\pi}{4}", r"\frac{\sqrt{2}}{2}", r"\frac{\sqrt{2}}{2}"),
    60: (r"\frac{\pi}{3}", r"\frac{1}{2}", r"\frac{\sqrt{3}}{2}"),
    90: (r"\frac{\pi}{2}", "0", "1"),
    180: (r"\pi", "-1", "0"),
    270: (r"\frac{3\pi}{2}", "0", "-1"),
}

_PYTHAG_QUADRUPLES: tuple[tuple[int, int, int, int], ...] = (
    (1, 2, 2, 3),
    (2, 3, 6, 7),
    (1, 4, 8, 9),
    (4, 4, 7, 9),
    (2, 6, 9, 11),
    (6, 6, 7, 11),
    (3, 4, 12, 13),
    (2, 5, 14, 15),
    (2, 10, 11, 15),
)


def _d(settings: dict) -> float:
    try:
        return float(settings.get("difficulty") or 0)
    except (TypeError, ValueError):
        return 0.0


def _span(settings: dict, *, lo: int = 2, mid: int = 4, hi: int = 6) -> int:
    d = _d(settings)
    if d < 8:
        return lo
    if d < 16:
        return mid
    return hi


def _meta(engine: str, **extra: Any) -> dict[str, Any]:
    return {
        "primitive_engine": engine,
        "generator": engine,
        "function_classes": ["algebraic"],
        **extra,
    }


def _with_meta(build_fn, engine: str, topic: str, settings: dict, **extra: Any):
    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    last: dict[str, Any] = {"meta": {}}

    def build() -> tuple[str, str, str | None]:
        prompt, topic_key, answer, meta = build_fn(keyed)
        last["meta"] = _meta(engine, **{**extra, **(meta or {})})
        return prompt, topic_key, answer

    def metadata_builder(_p: str, _t: str, _a: str | None) -> dict[str, Any]:
        return dict(last.get("meta") or {})

    return _make_questions(
        topic,
        count,
        keyed,
        build,
        metadata_builder=metadata_builder,
        settings=settings,
    )


# --- Formatting & algebra helpers ---------------------------------------------


def _signed_const(c: int) -> str:
    if c == 0:
        return ""
    return f"+{c}" if c > 0 else f"-{abs(c)}"


def _lin(m: int, b: int, var: str = "x") -> str:
    return format_linear_latex(m, b, variable=var)


def _poly(coeffs: list[int], var: str = "x") -> str:
    return format_polynomial_latex(coeffs, variable=var)


def _factor_lin(root: int, var: str = "x") -> str:
    """Format (x - root) cleanly; returns 'x' when root == 0."""
    if root == 0:
        return var
    if root > 0:
        return rf"({var}-{root})"
    return rf"({var}+{abs(root)})"


def _shift_sq(h: int, var: str = "x") -> str:
    """Format (var - h)^2 cleanly."""
    if h == 0:
        return rf"{var}^2"
    if h > 0:
        return rf"({var}-{h})^2"
    return rf"({var}+{abs(h)})^2"


def _frac_pi(num: int, den: int) -> str:
    """Format (num/den) * pi cleanly in reduced LaTeX."""
    f = Fraction(num, den)
    if f == 0:
        return "0"
    sign = "-" if f < 0 else ""
    n, d = abs(f.numerator), f.denominator
    if d == 1:
        return rf"{sign}\pi" if n == 1 else rf"{sign}{n}\pi"
    top = r"\pi" if n == 1 else rf"{n}\pi"
    return rf"{sign}\frac{{{top}}}{{{d}}}"


def _simplify_sqrt(n: int) -> str:
    """Simplify sqrt(n) for positive integer n into exact radical LaTeX."""
    if n <= 0:
        return "0"
    out = 1
    rem = n
    d = 2
    while d * d <= rem:
        while rem % (d * d) == 0:
            out *= d
            rem //= d * d
        d += 1
    if rem == 1:
        return str(out)
    if out == 1:
        return rf"\sqrt{{{rem}}}"
    return rf"{out}\sqrt{{{rem}}}"


def _vec_angle(v: list[int] | tuple[int, int, int]) -> str:
    return rf"\langle {v[0]}, {v[1]}, {v[2]}\rangle"


def _vec_ijk(v: list[int] | tuple[int, int, int]) -> str:
    """Format a 3D vector in i, j, k basis notation."""
    basis = (r"\mathbf{i}", r"\mathbf{j}", r"\mathbf{k}")
    parts: list[str] = []
    for coef, unit in zip(v, basis):
        if coef == 0:
            continue
        if not parts:
            if coef == 1:
                parts.append(unit)
            elif coef == -1:
                parts.append(f"-{unit}")
            else:
                parts.append(f"{coef}{unit}")
        else:
            sign = "+" if coef > 0 else "-"
            mag = abs(coef)
            if mag == 1:
                parts.append(f"{sign}{unit}")
            else:
                parts.append(f"{sign}{mag}{unit}")
    return "".join(parts) if parts else r"\mathbf{0}"


def _lin_eq_3(a: int, b: int, c: int, rhs: int) -> str:
    """Format ax + by + cz = rhs cleanly without 0-terms or 1x."""
    parts: list[str] = []
    for coef, var in ((a, "x"), (b, "y"), (c, "z")):
        if coef == 0:
            continue
        if not parts:
            if coef == 1:
                parts.append(var)
            elif coef == -1:
                parts.append(f"-{var}")
            else:
                parts.append(f"{coef}{var}")
        else:
            sign = "+" if coef > 0 else "-"
            mag = abs(coef)
            if mag == 1:
                parts.append(f"{sign}{var}")
            else:
                parts.append(f"{sign}{mag}{var}")
    lhs = "".join(parts) if parts else "0"
    return rf"{lhs}={rhs}"


def _format_interval_piece(
    lo: int | None, hi: int | None, lo_closed: bool, hi_closed: bool
) -> str:
    if lo is not None and hi is not None and lo == hi:
        return rf"\{{{lo}\}}"
    left_br = "[" if (lo is not None and lo_closed) else "("
    right_br = "]" if (hi is not None and hi_closed) else ")"
    lo_s = r"-\infty" if lo is None else str(lo)
    hi_s = r"\infty" if hi is None else str(hi)
    return rf"{left_br}{lo_s},{hi_s}{right_br}"


def _solve_sign_chart(
    num_factors: list[tuple[int, int]],
    den_factors: list[tuple[int, int]],
    lead_sign: int,
    op: str,
) -> str:
    """Exact sign-chart solver for rational/polynomial inequalities.

    ``num_factors`` and ``den_factors`` are lists of ``(root, multiplicity)``.
    ``lead_sign`` is +1 or -1. ``op`` is one of ``'<', '<=', '>', '>='``.
    Returns interval-notation LaTeX.
    """
    inclusive = op in ("<=", ">=")
    want_pos = op in (">", ">=")

    num_mult: dict[int, int] = {}
    for r, mult in num_factors:
        num_mult[r] = num_mult.get(r, 0) + mult
    den_mult: dict[int, int] = {}
    for r, mult in den_factors:
        den_mult[r] = den_mult.get(r, 0) + mult

    crits = sorted(set(num_mult) | set(den_mult))

    def eval_sign(x_val: float) -> int:
        s = lead_sign
        for r, mult in num_mult.items():
            if mult % 2 == 1 and x_val < r:
                s = -s
        for r, mult in den_mult.items():
            if mult % 2 == 1 and x_val < r:
                s = -s
        return s

    def point_included(r: int) -> bool:
        if r in den_mult:
            return False
        return inclusive and (r in num_mult)

    # Evaluate sign on each open sub-interval determined by crits.
    bounds: list[int | None] = [None, *crits, None]
    open_ok: list[bool] = []
    for i in range(len(bounds) - 1):
        lo, hi = bounds[i], bounds[i + 1]
        if lo is None and hi is None:
            sample = 0.0
        elif lo is None:
            sample = float(hi) - 1.0  # type: ignore[arg-type]
        elif hi is None:
            sample = float(lo) + 1.0
        else:
            sample = 0.5 * (lo + hi)
        sgn = eval_sign(sample)
        open_ok.append((sgn > 0) if want_pos else (sgn < 0))

    # Merge contiguous satisfied intervals and include/exclude endpoints.
    pieces: list[tuple[int | None, int | None, bool, bool]] = []
    idx = 0
    while idx < len(open_ok):
        if not open_ok[idx]:
            idx += 1
            continue
        lo = bounds[idx]
        lo_closed = lo is not None and point_included(lo)
        j = idx
        while j + 1 < len(open_ok) and open_ok[j + 1]:
            mid_pt = bounds[j + 1]
            if mid_pt is not None and point_included(mid_pt):
                j += 1
            else:
                break
        hi = bounds[j + 1]
        hi_closed = hi is not None and point_included(hi)
        pieces.append((lo, hi, lo_closed, hi_closed))
        idx = j + 1

    # Add isolated zero points when inclusive and neither adjacent interval is satisfied.
    for k_idx, r in enumerate(crits):
        if point_included(r) and not open_ok[k_idx] and not open_ok[k_idx + 1]:
            pieces.append((r, r, True, True))

    pieces.sort(key=lambda p: (-10**9 if p[0] is None else p[0]))
    if not pieces:
        return r"\varnothing"
    return r"\cup ".join(_format_interval_piece(*p) for p in pieces)


_OP_LATEX: dict[str, str] = {
    "<": "<",
    "<=": r"\le ",
    ">": ">",
    ">=": r"\ge ",
}


# --- Functions -----------------------------------------------------------------


def pc_continuity(topic: str, settings: dict) -> list[Question]:
    """Continuity at a point, find-k continuity, and discontinuity classification (OpenStax PC §1.3)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=3, mid=4, hi=6)
        modes = ["piecewise_at_a", "find_k_continuous"]
        if d >= 8:
            modes.append("classify_discontinuity")
        if d >= 10:
            modes.append("find_discontinuity_points")
        mode = random.choice(modes)

        if mode == "piecewise_at_a":
            a = 0 if d < 6 else random.randint(-3, 3)
            m1 = random.choice([1, 2, -1, 3] if d >= 8 else [1, 2])
            b1 = random.randint(-span, span)
            left_val = m1 * a + b1
            continuous = random.random() < 0.5
            if d >= 10 and random.random() < 0.5:
                m2 = random.choice([-2, -1, 1, 2])
                if m2 == m1:
                    m2 = -m1
                shift = 0 if continuous else random.choice([-3, -2, -1, 1, 2, 3])
                b2 = left_val + shift - m2 * a
                right_expr = _lin(m2, b2)
            else:
                right_val = left_val if continuous else left_val + random.choice([-3, -2, -1, 1, 2, 3])
                right_expr = str(right_val)
            left_expr = _lin(m1, b1)
            prompt = (
                rf"f(x)=\begin{{cases}}{left_expr},&x<{a}\\{right_expr},&x\ge{a}\end{{cases}}."
                rf"\quad\text{{Is }}f\text{{ continuous at }}x={a}?"
            )
            answer = "Yes" if continuous else "No"
            return prompt, "continuity", answer if keyed else None, {
                "methods_used": ["continuity"],
                "mode": mode,
                "continuous": continuous,
            }

        if mode == "find_k_continuous":
            a = random.randint(-3, 3)
            if d >= 12 and random.random() < 0.5:
                m = random.choice([1, 2, -1, -2])
                b = random.randint(-span, span)
                k_val = m * a + b - a * a
                left_expr = r"x^2+k"
                right_expr = _lin(m, b)
            else:
                m1 = random.choice([1, 2, 3, -1, -2])
                m2 = random.choice([1, 2, -1, -2])
                if m2 == m1:
                    m2 = m1 + 1
                b2 = random.randint(-span, span)
                k_val = m2 * a + b2 - m1 * a
                left_expr = rf"{_lin(m1, 0)}+k"
                right_expr = _lin(m2, b2)
            prompt = (
                rf"f(x)=\begin{{cases}}{left_expr},&x<{a}\\{right_expr},&x\ge{a}\end{{cases}}."
                rf"\quad\text{{Find }}k\text{{ so that }}f\text{{ is continuous at }}x={a}."
            )
            answer = rf"k={k_val}"
            return prompt, "continuity find k", answer if keyed else None, {
                "methods_used": ["continuity"],
                "mode": mode,
            }

        if mode == "classify_discontinuity":
            kind = random.choice(["removable", "infinite", "jump"])
            if kind == "removable":
                r = random.choice([-4, -3, -2, -1, 1, 2, 3, 4])
                if random.random() < 0.5:
                    num = _poly([1, 0, -(r * r)])
                    den = _lin(1, -r)
                else:
                    s = random.choice([v for v in range(-4, 5) if v != r and v != 0])
                    num = _poly([1, -(r + s), r * s])
                    den = _lin(1, -r)
                prompt = (
                    rf"\text{{Classify the discontinuity of }}f(x)=\frac{{{num}}}{{{den}}}"
                    rf"\text{{ at }}x={r}."
                )
                answer = r"\text{Removable discontinuity}"
            elif kind == "infinite":
                a = random.randint(-5, 5)
                c = random.choice([1, 2, 3, -2, -3])
                den = _lin(1, -a)
                prompt = (
                    rf"\text{{Classify the discontinuity of }}f(x)=\frac{{{c}}}{{{den}}}"
                    rf"\text{{ at }}x={a}."
                )
                answer = r"\text{Infinite discontinuity}"
            else:
                a = random.randint(-3, 3)
                m = random.choice([1, 2, -1])
                b1 = random.randint(-4, 4)
                left_val = m * a + b1
                right_val = left_val + random.choice([-3, -2, 2, 3])
                prompt = (
                    rf"f(x)=\begin{{cases}}{_lin(m, b1)},&x<{a}\\{right_val},&x\ge{a}\end{{cases}}."
                    rf"\quad\text{{Classify the discontinuity at }}x={a}."
                )
                answer = r"\text{Jump discontinuity}"
            return prompt, "classify discontinuity", answer if keyed else None, {
                "methods_used": ["continuity"],
                "mode": mode,
                "discontinuity_kind": kind,
            }

        # find_discontinuity_points
        r1 = random.randint(-5, 3)
        r2 = random.randint(r1 + 1, 6)
        c = random.choice([v for v in range(-4, 5) if v not in (-r1, -r2)])
        num = _lin(1, c)
        den = _poly([1, -(r1 + r2), r1 * r2])
        prompt = (
            rf"\text{{Find all values of }}x\text{{ where }}f(x)=\frac{{{num}}}{{{den}}}"
            rf"\text{{ is discontinuous.}}"
        )
        answer = rf"x={r1},\ x={r2}"
        return prompt, "discontinuity points", answer if keyed else None, {
            "methods_used": ["continuity"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_continuity", topic, settings)


def pc_extrema_intervals(topic: str, settings: dict) -> list[Question]:
    """Local extrema and intervals of increase/decrease (OpenStax PC §1.3)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        modes = ["quad_vertex", "quad_standard_inc_dec", "abs_val_extrema"]
        if d >= 10:
            modes.append("cubic_extrema")
        mode = random.choice(modes)

        if mode == "quad_vertex":
            a = random.choice([1, 2, 3, -1, -2] if d >= 6 else [1, 2, 3, -1])
            h = 0 if d < 6 else random.randint(-4, 4)
            k = 0 if d < 6 else random.randint(-5, 5)
            lead = "" if a == 1 else ("-" if a == -1 else str(a))
            fx = rf"{lead}{_shift_sq(h)}{_signed_const(k)}"
            if a > 0:
                ext = rf"\text{{minimum }}{k}\text{{ at }}x={h}"
                inc = rf"\text{{increasing on }}({h},\infty)"
            else:
                ext = rf"\text{{maximum }}{k}\text{{ at }}x={h}"
                inc = rf"\text{{increasing on }}(-\infty,{h})"
            prompt = rf"\text{{Find the extremum and interval of increase for }}f(x)={fx}."
            answer = rf"{ext};\ {inc}"
            return prompt, "extrema intervals", answer if keyed else None, {
                "methods_used": ["extrema"],
                "mode": mode,
            }

        if mode == "quad_standard_inc_dec":
            a = random.choice([1, 2, -1, -2])
            h = random.randint(-4, 4)
            k = random.randint(-6, 6)
            # a(x-h)^2 + k = a x^2 - 2ah x + (a h^2 + k)
            fx = _poly([a, -2 * a * h, a * h * h + k])
            if a > 0:
                answer = (
                    rf"\text{{increasing on }}({h},\infty);\ "
                    rf"\text{{decreasing on }}(-\infty,{h})"
                )
            else:
                answer = (
                    rf"\text{{increasing on }}(-\infty,{h});\ "
                    rf"\text{{decreasing on }}({h},\infty)"
                )
            prompt = (
                rf"\text{{Find the intervals on which }}f(x)={fx}"
                rf"\text{{ is increasing and decreasing.}}"
            )
            return prompt, "increase decrease intervals", answer if keyed else None, {
                "methods_used": ["extrema"],
                "mode": mode,
            }

        if mode == "abs_val_extrema":
            a = random.choice([1, 2, 3, -1, -2, -3])
            h = random.randint(-5, 5)
            k = random.randint(-5, 5)
            inner = "x" if h == 0 else (f"x-{h}" if h > 0 else f"x+{abs(h)}")
            lead = "" if a == 1 else ("-" if a == -1 else str(a))
            fx = rf"{lead}|{inner}|{_signed_const(k)}"
            if a > 0:
                answer = (
                    rf"\text{{minimum }}{k}\text{{ at }}x={h};\ "
                    rf"\text{{decreasing on }}(-\infty,{h}),\ \text{{increasing on }}({h},\infty)"
                )
            else:
                answer = (
                    rf"\text{{maximum }}{k}\text{{ at }}x={h};\ "
                    rf"\text{{increasing on }}(-\infty,{h}),\ \text{{decreasing on }}({h},\infty)"
                )
            prompt = (
                rf"\text{{Find the local extremum and intervals of increase and decrease for }}"
                rf"f(x)={fx}."
            )
            return prompt, "abs value extrema", answer if keyed else None, {
                "methods_used": ["extrema"],
                "mode": mode,
            }

        # cubic_extrema: integer critical points p < q with p + q even
        p, q = random.choice(((-1, 1), (-2, 2), (-1, 3), (-3, 1), (-2, 4), (0, 2), (-2, 0)))
        c = random.randint(-4, 4)
        flip = d >= 16 and random.random() < 0.45
        sign = -1 if flip else 1
        a2 = -sign * (3 * (p + q)) // 2
        a1 = sign * 3 * p * q
        coeffs = [sign, a2, a1, c]

        def eval_c(xv: int) -> int:
            return coeffs[0] * xv**3 + coeffs[1] * xv**2 + coeffs[2] * xv + coeffs[3]

        fx = _poly(coeffs)
        vp, vq = eval_c(p), eval_c(q)
        if not flip:
            answer = (
                rf"\text{{local max }}{vp}\text{{ at }}x={p};\ "
                rf"\text{{local min }}{vq}\text{{ at }}x={q};\ "
                rf"\text{{increasing on }}(-\infty,{p})\cup({q},\infty)"
            )
        else:
            answer = (
                rf"\text{{local min }}{vp}\text{{ at }}x={p};\ "
                rf"\text{{local max }}{vq}\text{{ at }}x={q};\ "
                rf"\text{{increasing on }}({p},{q})"
            )
        prompt = rf"\text{{Find the local extrema and intervals of increase for }}f(x)={fx}."
        return prompt, "cubic extrema", answer if keyed else None, {
            "methods_used": ["extrema"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_extrema_intervals", topic, settings)


def pc_power_functions(topic: str, settings: dict) -> list[Question]:
    """Power functions: evaluate, end behavior, symmetry, solve, find k (OpenStax PC §3.3)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        modes = ["evaluate", "end_behavior", "symmetry_and_degree"]
        if d >= 6:
            modes.append("solve_power")
        if d >= 10:
            modes.append("write_from_point")
        mode = random.choice(modes)

        def fmt_axn(a: int, n: int) -> str:
            if a == 1:
                return rf"x^{{{n}}}"
            if a == -1:
                return rf"-x^{{{n}}}"
            return rf"{a}x^{{{n}}}"

        if mode == "evaluate":
            if d >= 12 and random.random() < 0.35:
                # Negative exponent or rational root with exact answer
                if random.random() < 0.5:
                    a = random.choice([2, 3, 4, 5, -2, -3])
                    m = random.choice([2, 3, 4, 5])
                    n_neg = random.choice([-1, -2])
                    val = Fraction(a, m ** (-n_neg))
                    prompt = rf"\text{{Evaluate }}f(x)={a}x^{{{n_neg}}}\text{{ at }}x={m}."
                    answer = frac_latex(val)
                else:
                    root_deg = random.choice([2, 3])
                    base = random.randint(2, 5 if root_deg == 2 else 4)
                    if root_deg == 3 and random.random() < 0.4:
                        base = -base
                    x_val = base**root_deg
                    a = random.choice([1, 2, 3, -2])
                    lead = "" if a == 1 else str(a)
                    prompt = (
                        rf"\text{{Evaluate }}f(x)={lead}x^{{1/{root_deg}}}"
                        rf"\text{{ at }}x={x_val}."
                    )
                    answer = str(a * base)
            else:
                n = random.randint(2, 4 if d < 8 else 5)
                a = 1 if d < 6 else random.choice([1, 2, 3, -1, -2])
                m_choices = [2, 3, 4] if n >= 4 else [2, 3, 4, 5]
                if d >= 8:
                    m_choices = [-3, -2, 2, 3, 4] if n <= 4 else [-2, 2, 3]
                m = random.choice(m_choices)
                prompt = rf"\text{{Evaluate }}f(x)={fmt_axn(a, n)}\text{{ at }}x={m}."
                answer = str(a * (m**n))
            return prompt, "power function evaluate", answer if keyed else None, {
                "methods_used": ["evaluate"],
                "mode": mode,
            }

        if mode == "end_behavior":
            n = random.choice([2, 3, 4, 5, 6])
            a = random.choice([1, 2, 3, 4, -1, -2, -3, -4])
            fx = fmt_axn(a, n)
            even = n % 2 == 0
            right = r"\infty" if a > 0 else r"-\infty"
            left = right if even else (r"-\infty" if a > 0 else r"\infty")
            prompt = rf"\text{{Describe the end behavior of }}f(x)={fx}."
            answer = (
                rf"\text{{As }}x\to -\infty,\ f(x)\to {left};\ "
                rf"\text{{as }}x\to \infty,\ f(x)\to {right}"
            )
            return prompt, "power function end behavior", answer if keyed else None, {
                "methods_used": ["end_behavior"],
                "mode": mode,
            }

        if mode == "symmetry_and_degree":
            n = random.choice([2, 3, 4, 5, 6, 7])
            a = random.choice([2, 3, 4, 5, -2, -3, -4])
            fx = fmt_axn(a, n)
            parity = "Even" if n % 2 == 0 else "Odd"
            prompt = (
                rf"\text{{For }}f(x)={fx}\text{{, state the constant of variation, the power, }}"
                rf"\text{{and whether }}f\text{{ is even or odd.}}"
            )
            answer = rf"k={a},\ n={n},\ \text{{{parity}}}"
            return prompt, "power function properties", answer if keyed else None, {
                "methods_used": ["power_properties"],
                "mode": mode,
            }

        if mode == "solve_power":
            n = random.choice([2, 3, 4])
            r = random.randint(2, 4 if n <= 3 else 3)
            a = random.choice([1, 2, 3])
            if n == 3 and random.random() < 0.45:
                r = -r
            rhs = a * (r**n)
            prompt = rf"\text{{Solve }}{fmt_axn(a, n)}={rhs}\text{{ for real }}x."
            answer = rf"x=\pm {abs(r)}" if n % 2 == 0 else rf"x={r}"
            return prompt, "power function solve", answer if keyed else None, {
                "methods_used": ["solve_power"],
                "mode": mode,
            }

        # write_from_point
        n = random.choice([2, 3, 4])
        x0 = random.choice([2, 3] if n >= 3 else [2, 3, 4])
        k_val = random.choice([2, 3, 4, -2, -3, Fraction(1, 2)])
        if isinstance(k_val, Fraction):
            while (x0**n) % k_val.denominator != 0:
                x0 = 2
            y0 = int(k_val * (x0**n))
            k_str = frac_latex(k_val)
        else:
            y0 = k_val * (x0**n)
            k_str = str(k_val)
        prompt = (
            rf"\text{{Find the power function }}f(x)=k x^{{{n}}}"
            rf"\text{{ that passes through }}({x0},{y0})."
        )
        answer = rf"f(x)={k_str}x^{{{n}}}"
        return prompt, "power function write", answer if keyed else None, {
            "methods_used": ["write_power"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_power_functions", topic, settings)


def pc_piecewise_functions(topic: str, settings: dict) -> list[Question]:
    """Piecewise functions: evaluate, combo, continuity-k, and solve f(x)=y (OpenStax PC §1.5)."""

    def build_fn(keyed: bool):
        from question_engine.settings.params import piecewise_structure_from_continuous

        d = _d(settings)
        structure = piecewise_structure_from_continuous(settings)
        span = int(structure["coef_span"]) if structure else 4
        bp_span = int(structure["breakpoint_span"]) if structure else 2
        piece_count = int(structure["piece_count"]) if structure else 2
        allow_quad = bool(structure["allow_quadratic_piece"]) if structure else False

        modes = ["evaluate_single", "evaluate_combo"]
        if d >= 6:
            modes.append("find_k_match")
        if d >= 10:
            modes.append("solve_for_x")
        mode = random.choice(modes)

        if mode == "evaluate_single":
            c = random.randint(-span, span)
            bp = random.randint(-bp_span, bp_span)
            x0 = random.randint(bp - 3, bp + 3)
            m1 = random.choice([1, 2, -1] if d >= 8 else [1, 2])
            if piece_count >= 3:
                left = bp - 1
                right = bp + 1
                m3 = random.choice([1, 2, -1, -2])
                c2 = random.randint(-span, span)
                c3 = random.randint(-span, span)
                expr1 = _lin(m1, c)
                expr2 = str(c2)
                expr3 = _lin(m3, c3) if allow_quad else str(c3)
                if x0 < left:
                    value = str(m1 * x0 + c)
                elif x0 < right:
                    value = str(c2)
                else:
                    value = str(m3 * x0 + c3 if allow_quad else c3)
                prompt = (
                    rf"f(x)=\begin{{cases}}{expr1},&x<{left}\\{expr2},&"
                    rf"{left}\le x<{right}\\{expr3},&x\ge{right}\end{{cases}}."
                    rf"\quad\text{{Evaluate }}f({x0})."
                )
            elif allow_quad and random.random() < 0.5:
                a = random.randint(1, max(1, min(3, span // 2)))
                m2 = random.choice([1, 2, -1])
                b2 = random.randint(-span, span)
                expr1 = _poly([a, 0, c])
                expr2 = _lin(m2, b2)
                value = str(a * x0 * x0 + c if x0 < bp else m2 * x0 + b2)
                prompt = (
                    rf"f(x)=\begin{{cases}}{expr1},&x<{bp}\\{expr2},&x\ge{bp}\end{{cases}}."
                    rf"\quad\text{{Evaluate }}f({x0})."
                )
            else:
                m2 = random.choice([0, 1, 2, -1])
                b2 = random.randint(-span, span)
                if m2 == m1 and b2 == c:
                    b2 = c + (2 if c <= 0 else -2)
                expr1 = _lin(m1, c)
                expr2 = str(b2) if m2 == 0 else _lin(m2, b2)
                value = str(m1 * x0 + c if x0 < bp else m2 * x0 + b2)
                prompt = (
                    rf"f(x)=\begin{{cases}}{expr1},&x<{bp}\\{expr2},&x\ge{bp}\end{{cases}}."
                    rf"\quad\text{{Evaluate }}f({x0})."
                )
            return prompt, "piecewise evaluate", value if keyed else None, {
                "methods_used": ["piecewise"],
                "mode": mode,
            }

        if mode == "evaluate_combo":
            bp = random.randint(-bp_span, bp_span)
            m1 = random.choice([1, 2, -1])
            b1 = random.randint(-span, span)
            m2 = random.choice([1, 2, -2])
            b2 = random.randint(-span, span)
            if m2 == m1 and b2 == b1:
                b2 = b1 + (2 if b1 <= 0 else -2)
            x1 = bp - random.randint(1, 3)
            x2 = bp + random.randint(0, 3)
            v1 = m1 * x1 + b1
            v2 = m2 * x2 + b2
            expr1 = _lin(m1, b1)
            expr2 = _lin(m2, b2)
            op = random.choice(["+", "-"])
            ans = v1 + v2 if op == "+" else v1 - v2
            prompt = (
                rf"f(x)=\begin{{cases}}{expr1},&x<{bp}\\{expr2},&x\ge{bp}\end{{cases}}."
                rf"\quad\text{{Evaluate }}f({x1}){op}f({x2})."
            )
            return prompt, "piecewise combo", str(ans) if keyed else None, {
                "methods_used": ["piecewise"],
                "mode": mode,
            }

        if mode == "find_k_match":
            bp = random.randint(-bp_span, bp_span)
            m1 = random.choice([1, 2, 3, -1])
            m2 = random.choice([1, 2, -1, -2])
            if m2 == m1:
                m2 = m1 + 1
            b2 = random.randint(-span, span)
            k_val = m2 * bp + b2 - m1 * bp
            expr1 = rf"{_lin(m1, 0)}+k"
            expr2 = _lin(m2, b2)
            prompt = (
                rf"f(x)=\begin{{cases}}{expr1},&x<{bp}\\{expr2},&x\ge{bp}\end{{cases}}."
                rf"\quad\text{{Find }}k\text{{ so that the two pieces meet at }}x={bp}."
            )
            return prompt, "piecewise match", rf"k={k_val}" if keyed else None, {
                "methods_used": ["piecewise"],
                "mode": mode,
            }

        # solve_for_x: strictly increasing non-overlapping branch ranges => unique solution
        bp = random.randint(-2, 2)
        b1 = random.randint(-3, 3)
        # Branch 1: x + b1 for x < bp  => range (-inf, bp + b1)
        # Branch 2: 2x + b2 for x >= bp => range [2*bp + b2, +inf)
        # Choose b2 so 2*bp + b2 >= bp + b1 + 1 (strictly separated!)
        gap = random.randint(1, 4)
        b2 = (bp + b1 + gap) - 2 * bp
        pick_left = random.random() < 0.5
        if pick_left:
            x_sol = bp - random.randint(1, 4)
            y0 = x_sol + b1
        else:
            x_sol = bp + random.randint(0, 4)
            y0 = 2 * x_sol + b2
        prompt = (
            rf"f(x)=\begin{{cases}}{_lin(1, b1)},&x<{bp}\\{_lin(2, b2)},&x\ge{bp}\end{{cases}}."
            rf"\quad\text{{Solve }}f(x)={y0}."
        )
        return prompt, "piecewise solve", rf"x={x_sol}" if keyed else None, {
            "methods_used": ["piecewise"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_piecewise_functions", topic, settings)


# --- Polynomial / rational -----------------------------------------------------


def pc_complex_zeros(topic: str, settings: dict) -> list[Question]:
    """Complex zeros & Fundamental Theorem of Algebra (OpenStax PC §3.6)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=4, mid=6, hi=8)
        modes = ["pure_imaginary", "completing_square_complex", "conjugate_quadratic"]
        if d >= 8:
            modes.append("cubic_real_and_complex")
        if d >= 12:
            modes.append("factor_over_complex")
        mode = random.choice(modes)

        if mode == "pure_imaginary":
            k = random.randint(2, span)
            a = 1 if d < 10 else random.choice([1, 2, 3])
            c = a * k * k
            fx = _poly([a, 0, c])
            prompt = rf"\text{{Find all complex zeros of }}f(x)={fx}."
            answer = rf"x=\pm {k}i"
            return prompt, "complex zeros", answer if keyed else None, {
                "methods_used": ["complex_zeros"],
                "mode": mode,
            }

        if mode == "completing_square_complex":
            h = random.choice([v for v in range(-span // 2 - 1, span // 2 + 2) if v != 0])
            k = random.randint(1, max(2, span // 2))
            # (x - h)^2 + k^2 = x^2 - 2hx + (h^2 + k^2)
            fx = _poly([1, -2 * h, h * h + k * k])
            ki = "i" if k == 1 else f"{k}i"
            prompt = rf"\text{{Find all complex zeros of }}f(x)={fx}."
            answer = rf"x={h}\pm {ki}"
            return prompt, "complex zeros quadratic", answer if keyed else None, {
                "methods_used": ["complex_zeros"],
                "mode": mode,
            }

        if mode == "conjugate_quadratic":
            h = random.choice([v for v in range(-4, 5) if v != 0])
            k = random.randint(1, 5)
            ki = "i" if k == 1 else f"{k}i"
            poly = _poly([1, -2 * h, h * h + k * k])
            prompt = (
                rf"\text{{Write a polynomial of least degree with real coefficients and leading }}"
                rf"\text{{coefficient }}1\text{{ that has }}x={h}+{ki}\text{{ as a zero.}}"
            )
            answer = rf"f(x)={poly}"
            return prompt, "conjugate root polynomial", answer if keyed else None, {
                "methods_used": ["complex_zeros", "conjugate_roots"],
                "mode": mode,
            }

        if mode == "cubic_real_and_complex":
            r = random.choice([-4, -3, -2, -1, 1, 2, 3, 4])
            k = random.randint(1, 4)
            # (x - r)(x^2 + k^2) = x^3 - r x^2 + k^2 x - r k^2
            fx = _poly([1, -r, k * k, -r * k * k])
            ki = "i" if k == 1 else f"{k}i"
            prompt = rf"\text{{Find all complex zeros of }}f(x)={fx}."
            answer = rf"x={r},\ \pm {ki}"
            return prompt, "complex zeros cubic", answer if keyed else None, {
                "methods_used": ["complex_zeros", "grouping"],
                "mode": mode,
            }

        # factor_over_complex: x^4 - k^4 or x^3 - r x^2 + k^2 x - r k^2
        if random.random() < 0.5:
            k = random.randint(1, 3)
            fx = _poly([1, 0, 0, 0, -(k**4)])
            ki = "i" if k == 1 else f"{k}i"
            prompt = rf"\text{{Factor }}f(x)={fx}\text{{ completely over the complex numbers.}}"
            answer = rf"(x-{k})(x+{k})(x-{ki})(x+{ki})"
        else:
            r = random.choice([-3, -2, -1, 1, 2, 3])
            k = random.randint(1, 4)
            fx = _poly([1, -r, k * k, -r * k * k])
            ki = "i" if k == 1 else f"{k}i"
            prompt = rf"\text{{Factor }}f(x)={fx}\text{{ completely over the complex numbers.}}"
            answer = rf"{_factor_lin(r)}(x-{ki})(x+{ki})"
        return prompt, "factor over complex", answer if keyed else None, {
            "methods_used": ["complex_zeros", "fta"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_complex_zeros", topic, settings)


def pc_polynomial_inequalities(topic: str, settings: dict) -> list[Question]:
    """Polynomial inequalities via sign charts (OpenStax PC §3.8)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=4, mid=6, hi=8)
        ops = ["<", ">", "<=", ">="]
        op = random.choice(ops)
        op_tex = _OP_LATEX[op]

        modes = ["factored_quadratic", "expanded_quadratic"]
        if d >= 8:
            modes.append("factored_cubic")
        if d >= 12:
            modes.append("repeated_factor")
        mode = random.choice(modes)

        if mode == "factored_quadratic":
            r1 = random.randint(-span, span - 2)
            r2 = random.randint(r1 + 1, span)
            lead = -1 if (d >= 10 and random.random() < 0.35) else 1
            prefix = "-" if lead < 0 else ""
            prompt = rf"\text{{Solve }}{prefix}{_factor_lin(r1)}{_factor_lin(r2)}{op_tex}0."
            answer = _solve_sign_chart([(r1, 1), (r2, 1)], [], lead, op)
            return prompt, "polynomial inequality", answer if keyed else None, {
                "methods_used": ["sign_chart"],
                "mode": mode,
            }

        if mode == "expanded_quadratic":
            r1 = random.randint(-span + 1, span - 2)
            r2 = random.randint(r1 + 1, span)
            # Optional nonzero constant shifted to RHS at mid/high D
            c_const = r1 * r2
            if d >= 8 and c_const != 0 and random.random() < 0.45:
                lhs = _poly([1, -(r1 + r2), 0])
                rhs = -c_const
                prompt = rf"\text{{Solve }}{lhs}{op_tex}{rhs}."
            else:
                lhs = _poly([1, -(r1 + r2), c_const])
                prompt = rf"\text{{Solve }}{lhs}{op_tex}0."
            answer = _solve_sign_chart([(r1, 1), (r2, 1)], [], 1, op)
            return prompt, "polynomial inequality expanded", answer if keyed else None, {
                "methods_used": ["sign_chart"],
                "mode": mode,
            }

        if mode == "factored_cubic":
            roots = sorted(random.sample(range(-span + 1, span), 3))
            r1, r2, r3 = roots
            prompt = (
                rf"\text{{Solve }}{_factor_lin(r1)}{_factor_lin(r2)}{_factor_lin(r3)}{op_tex}0."
            )
            answer = _solve_sign_chart([(r1, 1), (r2, 1), (r3, 1)], [], 1, op)
            return prompt, "polynomial inequality cubic", answer if keyed else None, {
                "methods_used": ["sign_chart"],
                "mode": mode,
            }

        # repeated_factor: (x - a)^2 (x - b) op 0
        a = random.randint(-span + 1, span - 1)
        b = random.choice([v for v in range(-span + 1, span) if v != a])
        prompt = rf"\text{{Solve }}{_shift_sq(a)}{_factor_lin(b)}{op_tex}0."
        answer = _solve_sign_chart([(a, 2), (b, 1)], [], 1, op)
        return prompt, "polynomial inequality repeated", answer if keyed else None, {
            "methods_used": ["sign_chart"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_polynomial_inequalities", topic, settings)


def pc_rational_inequalities(topic: str, settings: dict) -> list[Question]:
    """Rational inequalities via sign charts, excluding asymptotes (OpenStax PC §3.7)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=4, mid=6, hi=8)
        op = random.choice(["<", ">", "<=", ">="])
        op_tex = _OP_LATEX[op]

        modes = ["simple_linear"]
        if d >= 6:
            modes.append("nonzero_rhs")
        if d >= 10:
            modes.append("quad_num_linear_den")
        if d >= 14:
            modes.append("linear_num_quad_den")
        mode = random.choice(modes)

        if mode == "simple_linear":
            r_num = random.randint(-span, span)
            r_den = random.choice([v for v in range(-span, span + 1) if v != r_num])
            num = _lin(1, -r_num)
            den = _lin(1, -r_den)
            prompt = rf"\text{{Solve }}\frac{{{num}}}{{{den}}}{op_tex}0."
            answer = _solve_sign_chart([(r_num, 1)], [(r_den, 1)], 1, op)
            return prompt, "rational inequality", answer if keyed else None, {
                "methods_used": ["sign_chart"],
                "mode": mode,
            }

        if mode == "nonzero_rhs":
            # (x + a) / (x + b) op c  <=>  [(1 - c)(x - r_num)] / (x + b) op 0
            # Choose r_den = -b, r_num != r_den, c in {-2, -1, 2, 3}
            c = random.choice([-2, -1, 2, 3])
            r_den = random.randint(-span + 1, span - 1)
            b = -r_den
            r_num = random.choice([v for v in range(-span + 1, span) if v != r_den])
            a = c * b - (1 - c) * r_num
            lead_sign = 1 if (1 - c) > 0 else -1
            num = _lin(1, a)
            den = _lin(1, b)
            prompt = rf"\text{{Solve }}\frac{{{num}}}{{{den}}}{op_tex}{c}."
            answer = _solve_sign_chart([(r_num, 1)], [(r_den, 1)], lead_sign, op)
            return prompt, "rational inequality nonzero rhs", answer if keyed else None, {
                "methods_used": ["sign_chart"],
                "mode": mode,
            }

        if mode == "quad_num_linear_den":
            roots = random.sample(range(-span + 1, span), 3)
            r1, r2 = sorted(roots[:2])
            r_den = roots[2]
            if random.random() < 0.5:
                num = rf"{_factor_lin(r1)}{_factor_lin(r2)}"
            else:
                num = _poly([1, -(r1 + r2), r1 * r2])
            den = _lin(1, -r_den)
            prompt = rf"\text{{Solve }}\frac{{{num}}}{{{den}}}{op_tex}0."
            answer = _solve_sign_chart([(r1, 1), (r2, 1)], [(r_den, 1)], 1, op)
            return prompt, "rational inequality quad num", answer if keyed else None, {
                "methods_used": ["sign_chart"],
                "mode": mode,
            }

        # linear_num_quad_den (either two distinct asymptotes or a squared asymptote)
        if random.random() < 0.5:
            roots = random.sample(range(-span + 1, span), 3)
            r_num = roots[0]
            r_d1, r_d2 = sorted(roots[1:])
            num = _lin(1, -r_num)
            den = rf"{_factor_lin(r_d1)}{_factor_lin(r_d2)}"
            answer = _solve_sign_chart([(r_num, 1)], [(r_d1, 1), (r_d2, 1)], 1, op)
        else:
            r_num = random.randint(-span + 1, span - 1)
            r_den = random.choice([v for v in range(-span + 1, span) if v != r_num])
            num = _lin(1, -r_num)
            den = _shift_sq(r_den)
            answer = _solve_sign_chart([(r_num, 1)], [(r_den, 2)], 1, op)
        prompt = rf"\text{{Solve }}\frac{{{num}}}{{{den}}}{op_tex}0."
        return prompt, "rational inequality quad den", answer if keyed else None, {
            "methods_used": ["sign_chart"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_rational_inequalities", topic, settings)


# --- Trig / parametric ---------------------------------------------------------


def pc_angles_and_angle_measure(topic: str, settings: dict) -> list[Question]:
    """Degrees <-> radians, coterminal, reference angle, arc length & sector area (OpenStax PC §5.1)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        degs = (
            [30, 45, 60, 90, 120, 135, 150, 180]
            if d < 8
            else [30, 45, 60, 90, 120, 135, 150, 180, 210, 225, 240, 270, 300, 315, 330]
        )
        modes = ["deg_to_rad", "rad_to_deg", "coterminal"]
        if d >= 6:
            modes.append("reference_angle")
        if d >= 8:
            modes.append("arc_sector")
        mode = random.choice(modes)

        if mode == "deg_to_rad":
            deg = random.choice(degs)
            if d >= 12 and random.random() < 0.4:
                deg = -deg
            prompt = rf"\text{{Convert }}{deg}^\circ\text{{ to radians.}}"
            answer = _frac_pi(deg, 180)
            return prompt, "angle measure deg to rad", answer if keyed else None, {
                "methods_used": ["angle_measure"],
                "mode": mode,
            }

        if mode == "rad_to_deg":
            deg = random.choice(degs)
            if d >= 12 and random.random() < 0.4:
                deg = -deg
            rad_tex = _frac_pi(deg, 180)
            prompt = rf"\text{{Convert }}{rad_tex}\text{{ radians to degrees.}}"
            answer = rf"{deg}^\circ"
            return prompt, "angle measure rad to deg", answer if keyed else None, {
                "methods_used": ["angle_measure"],
                "mode": mode,
            }

        if mode == "coterminal":
            deg = random.choice(degs)
            turns = random.choice([-2, -1, 1, 2] if d >= 10 else [-1, 1, 2])
            if d >= 12 and random.random() < 0.45:
                given_rad = _frac_pi(deg + 360 * turns, 180)
                ans_rad = _frac_pi(deg, 180)
                prompt = (
                    rf"\text{{Find a coterminal angle in }}[0, 2\pi)\text{{ for }}{given_rad}."
                )
                answer = ans_rad
            else:
                given = deg + 360 * turns
                prompt = (
                    rf"\text{{Find a coterminal angle between }}0^\circ\text{{ and }}360^\circ"
                    rf"\text{{ for }}{given}^\circ."
                )
                answer = rf"{deg}^\circ"
            return prompt, "angle measure coterminal", answer if keyed else None, {
                "methods_used": ["angle_measure"],
                "mode": mode,
            }

        if mode == "reference_angle":
            non_quad = [a for a in degs if a % 90 != 0]
            deg = random.choice(non_quad)
            if deg < 90:
                ref = deg
            elif deg < 180:
                ref = 180 - deg
            elif deg < 270:
                ref = deg - 180
            else:
                ref = 360 - deg
            if d >= 14 and random.random() < 0.45:
                prompt = rf"\text{{Find the reference angle for }}\theta={_frac_pi(deg, 180)}."
                answer = _frac_pi(ref, 180)
            else:
                prompt = rf"\text{{Find the reference angle for }}\theta={deg}^\circ."
                answer = rf"{ref}^\circ"
            return prompt, "reference angle", answer if keyed else None, {
                "methods_used": ["angle_measure"],
                "mode": mode,
            }

        # arc_sector: s = r * theta or A = (1/2) * r^2 * theta
        deg = random.choice([30, 45, 60, 90, 120, 135, 150, 240])
        theta_frac = Fraction(deg, 180)
        r = random.choice([3, 4, 6, 8, 9, 12])
        if random.random() < 0.55:
            arc_frac = theta_frac * r
            prompt = (
                rf"\text{{Find the arc length on a circle of radius }}r={r}"
                rf"\text{{ subtended by a central angle of }}\theta={_frac_pi(deg, 180)}."
            )
            answer = _frac_pi(arc_frac.numerator, arc_frac.denominator)
        else:
            area_frac = Fraction(1, 2) * r * r * theta_frac
            prompt = (
                rf"\text{{Find the area of a sector of a circle of radius }}r={r}"
                rf"\text{{ with central angle }}\theta={_frac_pi(deg, 180)}."
            )
            answer = _frac_pi(area_frac.numerator, area_frac.denominator)
        return prompt, "arc length sector area", answer if keyed else None, {
            "methods_used": ["angle_measure", "arc_sector"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_angles_and_angle_measure", topic, settings)


def pc_parametric_equations(topic: str, settings: dict) -> list[Question]:
    """Parametric equations: evaluate, find t, eliminate linear/parabola/trig (OpenStax PC §8.6)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=3, mid=5, hi=7)
        modes = ["evaluate_t", "eliminate_linear"]
        if d >= 6:
            modes.extend(["eliminate_parabola", "find_t_for_point"])
        if d >= 12:
            modes.append("eliminate_trig")
        mode = random.choice(modes)

        if mode == "evaluate_t":
            if d >= 10 and random.random() < 0.4:
                deg = random.choice([0, 30, 45, 60, 90, 180, 270])
                rad_tex, cos_tex, sin_tex = _TRIG_EXACT_COS_SIN[deg]
                a = random.choice([2, 4, 6])
                b = random.choice([2, 4, 6])

                def scale_trig(k: int, val_tex: str) -> str:
                    if val_tex == "0":
                        return "0"
                    if val_tex == "1":
                        return str(k)
                    if val_tex == "-1":
                        return str(-k)
                    if val_tex == r"\frac{1}{2}":
                        return str(k // 2)
                    if val_tex == r"\frac{\sqrt{2}}{2}":
                        return rf"{k // 2}\sqrt{{2}}" if k // 2 != 1 else r"\sqrt{2}"
                    if val_tex == r"\frac{\sqrt{3}}{2}":
                        return rf"{k // 2}\sqrt{{3}}" if k // 2 != 1 else r"\sqrt{3}"
                    return rf"{k}\cdot {val_tex}"

                prompt = (
                    rf"x={a}\cos t,\ y={b}\sin t.\quad"
                    rf"\text{{Find }}(x,y)\text{{ when }}t={rad_tex}."
                )
                answer = rf"\left({scale_trig(a, cos_tex)},\ {scale_trig(b, sin_tex)}\right)"
            else:
                t0 = random.randint(-3 if d >= 8 else 1, span)
                b = random.choice([1, 2, 3, -1, -2])
                c = random.randint(-span, span)
                a = random.choice([1, 2]) if d >= 10 else 1
                d0 = random.randint(-3, 3) if d >= 8 else 0
                x_expr = _poly([a, 0, d0], var="t")
                y_expr = _lin(b, c, var="t")
                x_val = a * t0 * t0 + d0
                y_val = b * t0 + c
                prompt = (
                    rf"x={x_expr},\ y={y_expr}.\quad"
                    rf"\text{{Find }}(x,y)\text{{ when }}t={t0}."
                )
                answer = f"({x_val}, {y_val})"
            return prompt, "parametric evaluate", answer if keyed else None, {
                "methods_used": ["parametric"],
                "mode": mode,
            }

        if mode == "eliminate_linear":
            a = 1 if d < 8 else random.choice([1, 2, 3])
            d0 = 0 if d < 8 else random.randint(-3, 3)
            b = random.choice([1, 2, 3, 4, -1, -2, -3])
            c = random.randint(-4, 4)
            # x = a*t + d0 => t = (x - d0)/a => y = (b/a)x + (c - b*d0/a)
            slope = Fraction(b, a)
            intercept = Fraction(c) - slope * d0
            x_expr = _lin(a, d0, var="t")
            y_expr = _lin(b, c, var="t")
            if slope == 1:
                mx = "x"
            elif slope == -1:
                mx = "-x"
            else:
                mx = rf"{frac_latex(slope)}x"
            if intercept == 0:
                rhs = mx
            elif intercept > 0:
                rhs = rf"{mx}+{frac_latex(intercept)}"
            else:
                rhs = rf"{mx}-{frac_latex(-intercept)}"
            prompt = rf"x={x_expr},\ y={y_expr}.\quad\text{{Eliminate the parameter.}}"
            answer = rf"y={rhs}"
            return prompt, "parametric eliminate linear", answer if keyed else None, {
                "methods_used": ["parametric"],
                "mode": mode,
            }

        if mode == "eliminate_parabola":
            h = random.randint(-3, 3)
            a = random.choice([1, 2, -1, -2])
            k = random.randint(-4, 4)
            x_expr = _lin(1, h, var="t")
            y_expr = _poly([a, 0, k], var="t")
            lead = "" if a == 1 else ("-" if a == -1 else str(a))
            # t = x - h => y = a(x - h)^2 + k
            rhs = rf"{lead}{_shift_sq(h)}{_signed_const(k)}"
            prompt = rf"x={x_expr},\ y={y_expr}.\quad\text{{Eliminate the parameter.}}"
            answer = rf"y={rhs}"
            return prompt, "parametric eliminate parabola", answer if keyed else None, {
                "methods_used": ["parametric"],
                "mode": mode,
            }

        if mode == "find_t_for_point":
            a = random.choice([1, 2, 3, -1, -2])
            d0 = random.randint(-4, 4)
            b = random.choice([1, 2, -1, -2, 3])
            c = random.randint(-4, 4)
            t0 = random.randint(-3, 5)
            x0 = a * t0 + d0
            y0 = b * t0 + c
            prompt = (
                rf"x={_lin(a, d0, var='t')},\ y={_lin(b, c, var='t')}.\quad"
                rf"\text{{Find }}t\text{{ corresponding to the point }}({x0}, {y0})."
            )
            answer = rf"t={t0}"
            return prompt, "parametric find t", answer if keyed else None, {
                "methods_used": ["parametric"],
                "mode": mode,
            }

        # eliminate_trig: circle or ellipse
        if random.random() < 0.55:
            r = random.randint(2, 6)
            h = random.randint(-3, 3)
            k = random.randint(-3, 3)
            x_expr = rf"{r}\cos t{_signed_const(h)}"
            y_expr = rf"{r}\sin t{_signed_const(k)}"
            prompt = rf"x={x_expr},\ y={y_expr}.\quad\text{{Eliminate the parameter.}}"
            answer = rf"{_shift_sq(h)}+{_shift_sq(k, var='y')}={r * r}"
        else:
            a = random.randint(2, 5)
            b = random.choice([v for v in range(2, 6) if v != a])
            prompt = rf"x={a}\cos t,\ y={b}\sin t.\quad\text{{Eliminate the parameter.}}"
            answer = rf"\frac{{x^2}}{{{a * a}}}+\frac{{y^2}}{{{b * b}}}=1"
        return prompt, "parametric eliminate trig", answer if keyed else None, {
            "methods_used": ["parametric"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_parametric_equations", topic, settings)


def pc_projectile_motion(topic: str, settings: dict) -> list[Question]:
    """Projectile motion: max height, time of max, height at t, ground time, parametric (OpenStax PC §8.6)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        modes = ["time_max", "max_height", "height_at_t"]
        if d >= 8:
            modes.append("time_to_ground")
        if d >= 12:
            modes.append("parametric_position")
        mode = random.choice(modes)

        if mode in ("time_max", "max_height"):
            t_max = random.randint(2, _span(settings, lo=5, mid=7, hi=9))
            v0 = 32 * t_max
            h0 = 0 if d < 6 else random.choice([0, 16, 24, 32, 48, 64])
            ht = _poly([-16, v0, h0], var="t")
            if mode == "time_max":
                prompt = (
                    rf"h(t)={ht}.\quad\text{{Find the time at which the projectile reaches "
                    rf"its maximum height.}}"
                )
                answer = rf"t={t_max}"
            else:
                h_max = -16 * t_max * t_max + v0 * t_max + h0
                prompt = rf"h(t)={ht}.\quad\text{{Find the maximum height.}}"
                answer = str(h_max)
            return prompt, "projectile", answer if keyed else None, {
                "methods_used": ["projectile"],
                "mode": mode,
            }

        if mode == "height_at_t":
            t_max = random.randint(3, 7)
            v0 = 32 * t_max
            h0 = random.choice([0, 10, 20, 32, 48])
            t0 = random.randint(1, 2 * t_max - 1)
            val = -16 * t0 * t0 + v0 * t0 + h0
            ht = _poly([-16, v0, h0], var="t")
            prompt = rf"h(t)={ht}.\quad\text{{Find the height of the projectile at }}t={t0}."
            return prompt, "projectile height", str(val) if keyed else None, {
                "methods_used": ["projectile"],
                "mode": mode,
            }

        if mode == "time_to_ground":
            # h(t) = -16(t - t_g)(t + t_neg) = -16 t^2 + 16(t_g - t_neg)t + 16 t_g t_neg
            t_neg = random.choice([0, 1, 2])
            t_g = random.randint(t_neg + 2, t_neg + 6)
            v0 = 16 * (t_g - t_neg)
            h0 = 16 * t_g * t_neg
            ht = _poly([-16, v0, h0], var="t")
            prompt = (
                rf"h(t)={ht}.\quad\text{{Find the time }}t>0"
                rf"\text{{ when the projectile hits the ground.}}"
            )
            return prompt, "projectile ground", rf"t={t_g}" if keyed else None, {
                "methods_used": ["projectile"],
                "mode": mode,
            }

        # parametric_position
        vx = random.choice([20, 25, 30, 40, 50, 60])
        t_max = random.randint(3, 6)
        vy = 32 * t_max
        h0 = random.choice([0, 16, 32])
        t0 = random.randint(1, 2 * t_max - 1)
        x_val = vx * t0
        y_val = -16 * t0 * t0 + vy * t0 + h0
        yt = _poly([-16, vy, h0], var="t")
        prompt = (
            rf"x(t)={vx}t,\ y(t)={yt}.\quad"
            rf"\text{{Find the position }}(x,y)\text{{ at }}t={t0}."
        )
        return prompt, "projectile parametric", f"({x_val}, {y_val})" if keyed else None, {
            "methods_used": ["projectile", "parametric"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_projectile_motion", topic, settings)


# --- Vectors / 3D / systems ----------------------------------------------------


def pc_3d_points(topic: str, settings: dict) -> list[Question]:
    """3D distance, 3D midpoint, and sphere equations (OpenStax PC §9.8 / 3D space)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=4, mid=6, hi=8)
        modes = ["distance_two_points", "midpoint_3d", "distance_origin"]
        if d >= 8:
            modes.extend(["sphere_equation", "sphere_center_radius"])
        mode = random.choice(modes)

        if mode == "distance_origin":
            if d < 10 or random.random() < 0.6:
                dx, dy, dz, dist = random.choice(_PYTHAG_QUADRUPLES[:6])
                coords = [dx, dy, dz]
                random.shuffle(coords)
                if d >= 8:
                    coords = [c * random.choice([-1, 1]) for c in coords]
                x, y, z = coords
                ans = str(dist)
            else:
                x, y, z = (random.randint(-span, span) for _ in range(3))
                if x == 0 and y == 0 and z == 0:
                    x = 2
                ans = _simplify_sqrt(x * x + y * y + z * z)
            prompt = rf"\text{{Find the distance from }}(0,0,0)\text{{ to }}({x},{y},{z})."
            return prompt, "3d distance origin", ans if keyed else None, {
                "methods_used": ["distance_3d"],
                "mode": mode,
            }

        if mode == "distance_two_points":
            x1, y1, z1 = (random.randint(-4, 4) for _ in range(3))
            if d < 14 or random.random() < 0.65:
                dx, dy, dz, dist = random.choice(_PYTHAG_QUADRUPLES[:6])
                deltas = [dx * random.choice([-1, 1]), dy * random.choice([-1, 1]), dz * random.choice([-1, 1])]
                random.shuffle(deltas)
                x2, y2, z2 = x1 + deltas[0], y1 + deltas[1], z1 + deltas[2]
                ans = str(dist)
            else:
                dx, dy, dz = (random.choice([-4, -3, -2, -1, 1, 2, 3, 4]) for _ in range(3))
                x2, y2, z2 = x1 + dx, y1 + dy, z1 + dz
                ans = _simplify_sqrt(dx * dx + dy * dy + dz * dz)
            prompt = (
                rf"\text{{Find the distance between }}({x1},{y1},{z1})"
                rf"\text{{ and }}({x2},{y2},{z2})."
            )
            return prompt, "3d distance", ans if keyed else None, {
                "methods_used": ["distance_3d"],
                "mode": mode,
            }

        if mode == "midpoint_3d":
            p1 = [random.randint(-span, span) for _ in range(3)]
            p2 = [random.randint(-span, span) for _ in range(3)]
            if p1 == p2:
                p2[0] += 2
            mids = [frac_latex(Fraction(p1[i] + p2[i], 2)) for i in range(3)]
            prompt = (
                rf"\text{{Find the midpoint of the segment joining }}({p1[0]},{p1[1]},{p1[2]})"
                rf"\text{{ and }}({p2[0]},{p2[1]},{p2[2]})."
            )
            answer = rf"\left({mids[0]}, {mids[1]}, {mids[2]}\right)"
            return prompt, "3d midpoint", answer if keyed else None, {
                "methods_used": ["midpoint_3d"],
                "mode": mode,
            }

        if mode == "sphere_equation":
            h, k, l = (random.randint(-5, 5) for _ in range(3))
            r = random.randint(2, 7)
            prompt = (
                rf"\text{{Write the standard equation of the sphere with center }}({h},{k},{l})"
                rf"\text{{ and radius }}r={r}."
            )
            answer = rf"{_shift_sq(h, 'x')}+{_shift_sq(k, 'y')}+{_shift_sq(l, 'z')}={r * r}"
            return prompt, "3d sphere equation", answer if keyed else None, {
                "methods_used": ["sphere_3d"],
                "mode": mode,
            }

        # sphere_center_radius
        h, k, l = (random.randint(-5, 5) for _ in range(3))
        r = random.randint(2, 8)
        eq = rf"{_shift_sq(h, 'x')}+{_shift_sq(k, 'y')}+{_shift_sq(l, 'z')}={r * r}"
        prompt = rf"\text{{Find the center and radius of the sphere }}{eq}."
        answer = rf"\text{{center }}({h},{k},{l}),\ r={r}"
        return prompt, "3d sphere properties", answer if keyed else None, {
            "methods_used": ["sphere_3d"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_3d_points", topic, settings)


def vector_3d_operations(topic: str, settings: dict) -> list[Question]:
    """3D vector add, subtract, scalar mult, linear combos, and PQ component form (OpenStax PC §9.8)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=3, mid=5, hi=7)
        modes = ["add", "subtract", "scalar_mult"]
        if d >= 6:
            modes.extend(["linear_combo", "component_from_points"])
        if d >= 10:
            modes.append("ijk_combo")
        mode = random.choice(modes)

        if mode in ("add", "subtract"):
            a = [random.randint(-span, span) for _ in range(3)]
            b = [random.randint(-span, span) for _ in range(3)]
            sym = "+" if mode == "add" else "-"
            c = [a[i] + b[i] if mode == "add" else a[i] - b[i] for i in range(3)]
            prompt = rf"\text{{Find }}{_vec_angle(a)}{sym}{_vec_angle(b)}."
            answer = _vec_angle(c)
            return prompt, f"3d vector {mode}", answer if keyed else None, {
                "methods_used": ["vector_ops"],
                "op": mode,
                "mode": mode,
            }

        if mode == "scalar_mult":
            k = random.choice([-4, -3, -2, 2, 3, 4, 5])
            a = [random.randint(-span, span) for _ in range(3)]
            if a == [0, 0, 0]:
                a[0] = 2
            c = [k * x for x in a]
            prompt = rf"\text{{Find }}{k}{_vec_angle(a)}."
            return prompt, "3d vector scalar", _vec_angle(c) if keyed else None, {
                "methods_used": ["vector_ops"],
                "mode": mode,
            }

        if mode == "linear_combo":
            u = [random.randint(-span, span) for _ in range(3)]
            v = [random.randint(-span, span) for _ in range(3)]
            p = random.choice([2, 3, 4, -2, -3])
            q = random.choice([2, 3, 4, -2, -3])
            c = [p * u[i] + q * v[i] for i in range(3)]
            q_part = rf"+{q}\mathbf{{v}}" if q > 0 else rf"-{abs(q)}\mathbf{{v}}"
            prompt = (
                rf"\text{{Let }}\mathbf{{u}}={_vec_angle(u)}\text{{ and }}"
                rf"\mathbf{{v}}={_vec_angle(v)}.\quad\text{{Find }}{p}\mathbf{{u}}{q_part}."
            )
            return prompt, "3d vector linear combo", _vec_angle(c) if keyed else None, {
                "methods_used": ["vector_ops"],
                "mode": mode,
            }

        if mode == "component_from_points":
            p = [random.randint(-span, span) for _ in range(3)]
            q = [random.randint(-span, span) for _ in range(3)]
            if p == q:
                q[0] += 2
            c = [q[i] - p[i] for i in range(3)]
            prompt = (
                rf"\text{{Find the component form of }}\overrightarrow{{PQ}}"
                rf"\text{{ for }}P({p[0]},{p[1]},{p[2]})\text{{ and }}Q({q[0]},{q[1]},{q[2]})."
            )
            return prompt, "3d vector component form", _vec_angle(c) if keyed else None, {
                "methods_used": ["vector_ops"],
                "mode": mode,
            }

        # ijk_combo
        u = [random.choice([v for v in range(-span, span + 1) if v != 0]) for _ in range(3)]
        v = [random.choice([w for w in range(-span, span + 1) if w != 0]) for _ in range(3)]
        p = random.choice([1, 2, 3])
        q = random.choice([-3, -2, -1, 2, 3])
        c = [p * u[i] + q * v[i] for i in range(3)]
        p_s = r"\mathbf{u}" if p == 1 else rf"{p}\mathbf{{u}}"
        if q == 1:
            q_s = r"+\mathbf{v}"
        elif q == -1:
            q_s = r"-\mathbf{v}"
        elif q > 0:
            q_s = rf"+{q}\mathbf{{v}}"
        else:
            q_s = rf"-{abs(q)}\mathbf{{v}}"
        prompt = (
            rf"\text{{Let }}\mathbf{{u}}={_vec_ijk(u)}\text{{ and }}"
            rf"\mathbf{{v}}={_vec_ijk(v)}.\quad\text{{Find }}{p_s}{q_s}."
        )
        return prompt, "3d vector ijk", _vec_ijk(c) if keyed else None, {
            "methods_used": ["vector_ops"],
            "mode": mode,
        }

    return _with_meta(build_fn, "vector_3d_operations", topic, settings)


def cross_products(topic: str, settings: dict) -> list[Question]:
    """3D cross products: components, ijk notation, orthogonal vector, parallelogram/triangle area."""

    def _cross(a: list[int], b: list[int]) -> list[int]:
        return [
            a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0],
        ]

    def _sample_nonparallel(span: int) -> tuple[list[int], list[int], list[int]]:
        for _ in range(25):
            a = [random.randint(-span, span) for _ in range(3)]
            b = [random.randint(-span, span) for _ in range(3)]
            c = _cross(a, b)
            if any(x != 0 for x in c):
                return a, b, c
        return [1, 2, 0], [0, 1, 3], [6, -3, 1]

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=3, mid=4, hi=5)
        modes = ["angle_brackets", "ijk_notation"]
        if d >= 6:
            modes.append("orthogonal_vector")
        if d >= 8:
            modes.append("parallelogram_area")
        if d >= 14:
            modes.append("triangle_area")
        mode = random.choice(modes)

        a, b, c = _sample_nonparallel(span)

        if mode == "angle_brackets":
            prompt = rf"\text{{Find }}{_vec_angle(a)}\times {_vec_angle(b)}."
            answer = _vec_angle(c)
            return prompt, "cross product", answer if keyed else None, {
                "methods_used": ["cross_product"],
                "mode": mode,
            }

        if mode == "ijk_notation":
            prompt = rf"\text{{Find }}({_vec_ijk(a)})\times({_vec_ijk(b)})."
            answer = _vec_ijk(c)
            return prompt, "cross product ijk", answer if keyed else None, {
                "methods_used": ["cross_product"],
                "mode": mode,
            }

        if mode == "orthogonal_vector":
            prompt = (
                rf"\text{{Find a nonzero vector orthogonal to both }}"
                rf"\mathbf{{u}}={_vec_angle(a)}\text{{ and }}\mathbf{{v}}={_vec_angle(b)}."
            )
            answer = _vec_angle(c)
            return prompt, "cross product orthogonal", answer if keyed else None, {
                "methods_used": ["cross_product"],
                "mode": mode,
            }

        norm_sq = c[0] * c[0] + c[1] * c[1] + c[2] * c[2]
        if mode == "parallelogram_area":
            prompt = (
                rf"\text{{Find the area of the parallelogram determined by }}"
                rf"\mathbf{{u}}={_vec_angle(a)}\text{{ and }}\mathbf{{v}}={_vec_angle(b)}."
            )
            answer = _simplify_sqrt(norm_sq)
            return prompt, "cross product parallelogram area", answer if keyed else None, {
                "methods_used": ["cross_product", "area"],
                "mode": mode,
            }

        # triangle_area: (1/2) ||u x v||
        root = int(math.isqrt(norm_sq))
        if root * root == norm_sq:
            answer = frac_latex(Fraction(root, 2))
        else:
            rad = _simplify_sqrt(norm_sq)
            # Check if simplified radical has an even integer coefficient
            out = 1
            rem = norm_sq
            div = 2
            while div * div <= rem:
                while rem % (div * div) == 0:
                    out *= div
                    rem //= div * div
                div += 1
            if out % 2 == 0:
                half = out // 2
                answer = rf"\sqrt{{{rem}}}" if half == 1 else rf"{half}\sqrt{{{rem}}}"
            else:
                answer = rf"\frac{{{rad}}}{{2}}"
        prompt = (
            rf"\text{{Find the area of the triangle spanned by }}"
            rf"\mathbf{{u}}={_vec_angle(a)}\text{{ and }}\mathbf{{v}}={_vec_angle(b)}."
        )
        return prompt, "cross product triangle area", answer if keyed else None, {
            "methods_used": ["cross_product", "area"],
            "mode": mode,
        }

    return _with_meta(build_fn, "cross_products", topic, settings)


def pc_multivariable_systems(topic: str, settings: dict) -> list[Question]:
    """3x3 multivariable linear systems and elementary row operations (OpenStax PC §7.2 / §7.6)."""

    def build_fn(keyed: bool):
        d = _d(settings)
        span = _span(settings, lo=3, mid=4, hi=5)
        modes = ["back_sub_triangular", "coupled_3x3"]
        if d >= 8:
            modes.append("row_operation_step")
        if d >= 10:
            modes.append("gaussian_3x3")
        mode = random.choice(modes)

        x = random.randint(-span if d >= 8 else 1, span)
        y = random.randint(-span if d >= 8 else 1, span)
        z = random.randint(-span if d >= 8 else 1, span)

        if mode == "back_sub_triangular":
            a = random.choice([-2, -1, 1, 2])
            b = random.choice([-2, -1, 1, 2])
            c = random.choice([-3, -2, -1, 1, 2, 3])
            k_z = 1 if d < 8 else random.choice([1, 2, 3])
            eq1 = _lin_eq_3(1, a, b, x + a * y + b * z)
            eq2 = _lin_eq_3(0, 1, c, y + c * z)
            eq3 = _lin_eq_3(0, 0, k_z, k_z * z)
            prompt = (
                rf"\text{{Solve the system: }}\begin{{cases}}{eq1}\\{eq2}\\{eq3}\end{{cases}}"
            )
            answer = f"({x}, {y}, {z})"
            return prompt, "multivariable system triangular", answer if keyed else None, {
                "methods_used": ["row_ops", "back_substitution"],
                "mode": mode,
            }

        if mode == "coupled_3x3":
            # Matrix [[1, 1, 1], [1, -1, 0], [0, 1, 1]] has det = -1 => always unique integer sol
            # or [[1, 1, 1], [1, 0, -1], [0, 1, 2]] has det = 3
            if random.random() < 0.5:
                rows = [(1, 1, 1), (1, -1, 0), (0, 1, 1)]
            else:
                rows = [(1, 1, 1), (1, 0, -1), (0, 1, -1)]
            eqs = [_lin_eq_3(a, b, c, a * x + b * y + c * z) for a, b, c in rows]
            prompt = (
                rf"\text{{Solve the system: }}\begin{{cases}}{eqs[0]}\\{eqs[1]}\\{eqs[2]}\end{{cases}}"
            )
            answer = f"({x}, {y}, {z})"
            return prompt, "multivariable system coupled", answer if keyed else None, {
                "methods_used": ["row_ops", "elimination"],
                "mode": mode,
            }

        if mode == "row_operation_step":
            # Build a clean 3x4 augmented matrix and apply R2 <- R2 + k*R1 or R3 <- R3 + k*R1
            r1 = [1, random.randint(-3, 3), random.randint(-3, 3), random.randint(-6, 6)]
            k = random.choice([-3, -2, 2, 3])
            # Choose R2 so leading entry cancels cleanly when we do R2 <- R2 - k*R1
            r2 = [k, random.randint(-4, 4), random.randint(-4, 4), random.randint(-6, 6)]
            r3 = [random.randint(-2, 2), random.randint(-3, 3), random.randint(-3, 3), random.randint(-6, 6)]
            new_r2 = [r2[i] - k * r1[i] for i in range(4)]
            op_str = rf"R_2 \leftarrow R_2 - {k}R_1" if k > 0 else rf"R_2 \leftarrow R_2 + {abs(k)}R_1"
            mat = (
                r"\left[\begin{array}{ccc|c}"
                + f"{r1[0]} & {r1[1]} & {r1[2]} & {r1[3]} \\\\ "
                + f"{r2[0]} & {r2[1]} & {r2[2]} & {r2[3]} \\\\ "
                + f"{r3[0]} & {r3[1]} & {r3[2]} & {r3[3]}"
                + r"\end{array}\right]"
            )
            prompt = (
                rf"\text{{Perform the row operation }}{op_str}\text{{ on }}{mat}"
                rf"\text{{ and state the new Row 2.}}"
            )
            answer = rf"\left[{new_r2[0]}\ \ {new_r2[1]}\ \ {new_r2[2]}\ \mid\ {new_r2[3]}\right]"
            return prompt, "row operation", answer if keyed else None, {
                "methods_used": ["row_ops"],
                "mode": mode,
            }

        # gaussian_3x3: unimodular transform of an upper-triangular unit-diagonal system
        u12 = random.choice([-2, -1, 1, 2])
        u13 = random.choice([-2, -1, 1, 2])
        u23 = random.choice([-2, -1, 1, 2])
        # U rows: [1, u12, u13], [0, 1, u23], [0, 0, 1]  (det = 1)
        # Apply R2 += m21*R1, R3 += m31*R1 + m32*R2
        m21 = random.choice([-2, -1, 1, 2])
        m31 = random.choice([-1, 1])
        m32 = random.choice([-2, -1, 1, 2])
        row1 = (1, u12, u13)
        row2 = (m21, 1 + m21 * u12, u23 + m21 * u13)
        row3 = (
            m31,
            m31 * u12 + m32,
            1 + m31 * u13 + m32 * u23,
        )
        eqs = [
            _lin_eq_3(a, b, c, a * x + b * y + c * z)
            for a, b, c in (row1, row2, row3)
        ]
        prompt = (
            rf"\text{{Solve the system using Gaussian elimination: }}"
            rf"\begin{{cases}}{eqs[0]}\\{eqs[1]}\\{eqs[2]}\end{{cases}}"
        )
        answer = f"({x}, {y}, {z})"
        return prompt, "multivariable system gaussian", answer if keyed else None, {
            "methods_used": ["row_ops", "gaussian_elimination"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_multivariable_systems", topic, settings)


# --- Discrete / series / calc intro --------------------------------------------


def pc_mathematical_induction(topic: str, settings: dict) -> list[Question]:
    """Verify base case for sum formula (retired from curriculum.ts; kept for compatibility)."""

    def build_fn(keyed: bool):
        n0 = 1 if _d(settings) < 8 else random.choice([1, 2, 3])
        if n0 == 1:
            answer = "1=1"
        elif n0 == 2:
            answer = r"1+2=3"
        else:
            answer = r"1+2+3=6"
        prompt = (
            rf"\text{{Verify the base case }}n={n0}\text{{ for }}"
            rf"\sum_{{k=1}}^n k=\frac{{n(n+1)}}2."
        )
        return prompt, "induction base", answer if keyed else None, {
            "methods_used": ["induction"],
        }

    return _with_meta(build_fn, "pc_mathematical_induction", topic, settings)


def pc_power_series(topic: str, settings: dict) -> list[Question]:
    """Power series: radius/interval of convergence, geometric sum, rational expansion, ratio test."""

    def build_fn(keyed: bool):
        d = _d(settings)
        modes = ["radius_geometric", "interval_geometric"]
        if d >= 6:
            modes.append("sum_of_series")
        if d >= 8:
            modes.append("expand_rational")
        if d >= 12:
            modes.append("radius_ratio_test")
        mode = random.choice(modes)

        if mode == "radius_geometric":
            if random.random() < 0.5:
                c = random.choice([2, 3, 4, 5] if d >= 8 else [2, 3])
                prompt = (
                    rf"\text{{Find the radius of convergence of }}"
                    rf"\sum_{{n=0}}^{{\infty}}({c}x)^n."
                )
                answer = rf"R={frac_latex(Fraction(1, c))}"
            else:
                r = random.choice([2, 3, 4, 5, 6])
                prompt = (
                    rf"\text{{Find the radius of convergence of }}"
                    rf"\sum_{{n=0}}^{{\infty}}\left(\frac{{x}}{{{r}}}\right)^n."
                )
                answer = rf"R={r}"
            return prompt, "power series radius", answer if keyed else None, {
                "methods_used": ["power_series"],
                "mode": mode,
            }

        if mode == "interval_geometric":
            a = 0 if d < 6 else random.randint(-4, 4)
            r = random.choice([2, 3, 4, 5])
            num = "x" if a == 0 else (f"x-{a}" if a > 0 else f"x+{abs(a)}")
            prompt = (
                rf"\text{{Find the interval of convergence of }}"
                rf"\sum_{{n=0}}^{{\infty}}\left(\frac{{{num}}}{{{r}}}\right)^n."
            )
            answer = rf"({a - r},{a + r})"
            return prompt, "power series interval", answer if keyed else None, {
                "methods_used": ["power_series"],
                "mode": mode,
            }

        if mode == "sum_of_series":
            k = random.choice([1, 2, 3, 4])
            alt = d >= 10 and random.random() < 0.45
            if random.random() < 0.5:
                c = random.choice([2, 3, 4])
                k_prefix = "" if k == 1 else f"{k}"
                if alt:
                    prompt = (
                        rf"\text{{Find the sum of }}\sum_{{n=0}}^{{\infty}}(-1)^n {k_prefix}({c}x)^n"
                        rf"\text{{ for }}|x|<\frac{{1}}{{{c}}}."
                    )
                    answer = rf"\frac{{{k}}}{{1+{c}x}}"
                else:
                    prompt = (
                        rf"\text{{Find the sum of }}\sum_{{n=0}}^{{\infty}}{k_prefix}({c}x)^n"
                        rf"\text{{ for }}|x|<\frac{{1}}{{{c}}}."
                    )
                    answer = rf"\frac{{{k}}}{{1-{c}x}}"
            else:
                r = random.choice([2, 3, 4, 5])
                k_prefix = "" if k == 1 else f"{k}"
                if alt:
                    prompt = (
                        rf"\text{{Find the sum of }}\sum_{{n=0}}^{{\infty}}(-1)^n {k_prefix}"
                        rf"\left(\frac{{x}}{{{r}}}\right)^n\text{{ for }}|x|<{r}."
                    )
                    answer = rf"\frac{{{k * r}}}{{{r}+x}}"
                else:
                    prompt = (
                        rf"\text{{Find the sum of }}\sum_{{n=0}}^{{\infty}}{k_prefix}"
                        rf"\left(\frac{{x}}{{{r}}}\right)^n\text{{ for }}|x|<{r}."
                    )
                    answer = rf"\frac{{{k * r}}}{{{r}-x}}"
            return prompt, "power series sum", answer if keyed else None, {
                "methods_used": ["power_series"],
                "mode": mode,
            }

        if mode == "expand_rational":
            k = random.choice([1, 2, 3, 4])
            c = random.choice([2, 3, 4, 5])
            plus = random.random() < 0.45
            k_prefix = "" if k == 1 else f"{k}"
            if plus:
                prompt = (
                    rf"\text{{Write }}f(x)=\frac{{{k}}}{{1+{c}x}}\text{{ as a power series "
                    rf"centered at }}0\text{{ and state its radius of convergence.}}"
                )
                answer = (
                    rf"\sum_{{n=0}}^{{\infty}}(-1)^n {k_prefix}({c}x)^n,\ "
                    rf"R=\frac{{1}}{{{c}}}"
                )
            else:
                prompt = (
                    rf"\text{{Write }}f(x)=\frac{{{k}}}{{1-{c}x}}\text{{ as a power series "
                    rf"centered at }}0\text{{ and state its radius of convergence.}}"
                )
                answer = (
                    rf"\sum_{{n=0}}^{{\infty}}{k_prefix}({c}x)^n,\ "
                    rf"R=\frac{{1}}{{{c}}}"
                )
            return prompt, "power series expand", answer if keyed else None, {
                "methods_used": ["power_series"],
                "mode": mode,
            }

        # radius_ratio_test
        sub = random.choice(["exp_inf", "fact_zero", "linear_denom", "geom_denom"])
        a = random.randint(-3, 3)
        shifted = "x" if a == 0 else _factor_lin(a)
        if sub == "exp_inf":
            prompt = (
                rf"\text{{Find the radius of convergence of }}"
                rf"\sum_{{n=0}}^{{\infty}}\frac{{{shifted}^n}}{{n!}}."
            )
            answer = r"R=\infty"
        elif sub == "fact_zero":
            prompt = (
                rf"\text{{Find the radius of convergence of }}"
                rf"\sum_{{n=0}}^{{\infty}}n!\,{shifted}^n."
            )
            answer = "R=0"
        elif sub == "linear_denom":
            c = random.choice([2, 3, 4, 5])
            prompt = (
                rf"\text{{Find the radius of convergence of }}"
                rf"\sum_{{n=1}}^{{\infty}}\frac{{{c}^n {shifted}^n}}{{n}}."
            )
            answer = rf"R=\frac{{1}}{{{c}}}"
        else:
            r = random.choice([2, 3, 4, 5])
            prompt = (
                rf"\text{{Find the radius of convergence of }}"
                rf"\sum_{{n=0}}^{{\infty}}\frac{{{shifted}^n}}{{{r}^n(n+1)}}."
            )
            answer = rf"R={r}"
        return prompt, "power series ratio test", answer if keyed else None, {
            "methods_used": ["power_series", "ratio_test"],
            "mode": mode,
        }

    return _with_meta(build_fn, "pc_power_series", topic, settings)


def pc_motion_along_a_line(topic: str, settings: dict) -> list[Question]:
    """Delegate to the shared OpenStax motion_along_a_line engine."""
    from question_engine.generators.calculus_app_diff import _motion_along_a_line

    return _motion_along_a_line(topic, settings)


GENERATORS: dict[str, Generator] = {
    "pc_continuity": pc_continuity,
    "pc_extrema_intervals": pc_extrema_intervals,
    "pc_power_functions": pc_power_functions,
    "pc_piecewise_functions": pc_piecewise_functions,
    "pc_complex_zeros": pc_complex_zeros,
    "pc_polynomial_inequalities": pc_polynomial_inequalities,
    "pc_rational_inequalities": pc_rational_inequalities,
    "pc_angles_and_angle_measure": pc_angles_and_angle_measure,
    "pc_parametric_equations": pc_parametric_equations,
    "pc_projectile_motion": pc_projectile_motion,
    "pc_3d_points": pc_3d_points,
    "vector_3d_operations": vector_3d_operations,
    "cross_products": cross_products,
    "pc_multivariable_systems": pc_multivariable_systems,
    "pc_mathematical_induction": pc_mathematical_induction,
    "pc_power_series": pc_power_series,
    "pc_motion_along_a_line": pc_motion_along_a_line,
}
