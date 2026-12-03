"""Algebra 2 generators: quadratics, complex numbers, matrices, inverses."""

from __future__ import annotations

import math
import random
import uuid
from fractions import Fraction
from typing import Any, Callable

from ..core.metadata import question_metadata
from ..core.models import Question
from ..frameworks.graphing import include_graph_metadata, origin_centered_bounds, _sample_quadratic_graph
from .utils import (
    _make_questions,
    format_linear_latex,
    format_monomial_latex,
    format_polynomial_latex,
    join_algebra_terms,
    random_int_range,
)

Matrix2 = tuple[tuple[int, int], tuple[int, int]]


def _format_signed(value: int | float) -> str:
    if value == 0:
        return "0"
    if value == int(value):
        return str(int(value))
    return f"{value:g}"


def _graph_quad_fn(a: float, b: float, c: float) -> str:
    from packages.polynomial_core import normalize_expression_signs

    return normalize_expression_signs(
        f"{_format_signed(a)}*x^2+{_format_signed(b)}*x+{_format_signed(c)}"
    )


def _vertex_from_standard(a: float, b: float, c: float) -> tuple[float, float]:
    h = -b / (2 * a)
    k = a * h * h + b * h + c
    return h, k


def _parabola_graph_metadata(
    a: float,
    b: float,
    c: float,
    settings: dict,
    *,
    extra_points: list[tuple[float, float]] | None = None,
    prompt: str = "blank",
) -> dict[str, Any]:
    if not include_graph_metadata(settings):
        return {}
    h, k = _vertex_from_standard(a, b, c)
    xs = [h - 3, h, h + 3, 0, 1]
    features: list[tuple[float, float]] = [(x, a * x * x + b * x + c) for x in xs]
    points: list[tuple[float, float]] = [(h, k)]
    if extra_points:
        features.extend(extra_points)
        points.extend(extra_points)
    x_min, x_max, y_min, y_max = origin_centered_bounds(features, settings=settings)
    answer_gs = {
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min,
        "y_max": y_max,
        "functions": [_graph_quad_fn(a, b, c)],
        "points": [],
        "show_grid": bool(settings.get("show_grid", True)),
        "show_points": False,
    }
    if prompt == "blank":
        return question_metadata(
            graph_spec={
                **answer_gs,
                "functions": [],
                "points": [],
                "show_points": False,
            },
            answer_graph_spec=answer_gs,
            graph_role="blank",
        )
    return question_metadata(graph_spec=answer_gs, graph_role="stimulus")


def _vertex_form_latex(a: int, h: int, k: int) -> str:
    a_part = "" if a == 1 else ("-" if a == -1 else str(a))
    h_part = f"(x - {h})" if h > 0 else (f"(x + {-h})" if h < 0 else "x")
    if k == 0:
        return f"y = {a_part}{h_part}^2"
    sign = "+" if k > 0 else "-"
    return f"y = {a_part}{h_part}^2 {sign} {abs(k)}"


def _complex_latex(real: int, imag: int) -> str:
    if imag == 0:
        return str(real)
    sign = "+" if imag > 0 else "-"
    imag_part = "i" if abs(imag) == 1 else f"{abs(imag)}i"
    if real == 0:
        return f"{sign[0]}{imag_part}" if imag < 0 else imag_part
    return f"{real} {sign} {imag_part}"


def _matrix_latex(matrix: Matrix2) -> str:
    rows = " \\\\ ".join(" & ".join(str(value) for value in row) for row in matrix)
    return rf"\begin{{pmatrix}}{rows}\end{{pmatrix}}"


def _random_vertex_parabola(settings: dict) -> tuple[int, int, int, int, int]:
    """Legacy int sampler for non-graphing quadratic helpers."""
    from .utils import pick_quadratic_leading_coef, settings_require_monic

    coef_max = int(settings.get("coef_max", 3) or 3)
    coef_min = int(settings.get("coef_min", -3) or -3)
    # Easy graph defaults pin a = 1 via coef_min/max or monic flags.
    if (
        settings_require_monic(settings)
        or (coef_min == 1 and coef_max == 1)
        or bool(settings.get("allow_stretch") is False and coef_max <= 1 and coef_min >= 1)
    ):
        a = 1
    else:
        a_mag = pick_quadratic_leading_coef(
            settings,
            coef_max=max(abs(coef_min), abs(coef_max), 1),
            max_a=max(1, min(5, max(abs(coef_min), abs(coef_max), 1))),
            prefer_nonunit=True,
        )
        allow_reflection = bool(settings.get("allow_reflection", True))
        a = -a_mag if allow_reflection and random.random() < 0.45 else a_mag
    coord_lo = int(settings.get("coord_min", -5))
    coord_hi = int(settings.get("coord_max", 5))
    intercept_lo = int(settings.get("intercept_min", -8))
    intercept_hi = int(settings.get("intercept_max", 8))
    h = random.randint(min(coord_lo, coord_hi), max(coord_lo, coord_hi))
    k = random.randint(min(intercept_lo, intercept_hi), max(intercept_lo, intercept_hi))
    b = -2 * a * h
    c = a * h * h + k
    return a, h, k, b, c


def _quadratic_graph_vertex(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    questions: list[Question] = []
    for _ in range(count):
        latex, a, h, k, _expr = _sample_quadratic_graph(settings)
        b = -2.0 * a * h
        c = a * h * h + k
        prompt = f"\\text{{Graph }} {latex}"
        answer = f"\\text{{vertex }} ({h:g}, {k:g})" if include_answer_key else None
        questions.append(
            Question(
                id=str(uuid.uuid4()),
                topic=topic,
                prompt_latex=prompt,
                prompt_text=f"Graph {latex}",
                answer_latex=answer,
                metadata=_parabola_graph_metadata(a, b, c, settings),
            )
        )
    return questions


def _quadratic_vertex_identify(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        a, h, k, _, _ = _random_vertex_parabola(settings)
        prompt = f"\\text{{Find the vertex of }} {_vertex_form_latex(a, h, k)}"
        answer = f"({h}, {k})" if include_answer_key else None
        return prompt, f"vertex ({h},{k})", answer

    return _make_questions(topic, count, include_answer_key, build)


def _quadratic_vertex_form_write(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_quadratic_graph_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_quadratic_graph_continuous_knobs(settings)

    def build() -> tuple[str, str, str | None]:
        a, h, k, _, _ = _random_vertex_parabola(local)
        prompt = (
            f"\\text{{Write the equation in vertex form for a parabola with "
            f"vertex }} ({h}, {k}) \\text{{ and }} a = {a}."
        )
        answer = _vertex_form_latex(a, h, k).replace("y = ", "") if include_answer_key else None
        return prompt, f"vertex form ({h},{k})", answer

    return _make_questions(topic, count, include_answer_key, build)


def _quadratic_completing_square_vertex(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        a, h, k, b, c = _random_vertex_parabola(settings)
        poly = format_polynomial_latex([a, b, c])
        prompt = f"\\text{{Complete the square: }} {poly}"
        answer = _vertex_form_latex(a, h, k).replace("y = ", "") if include_answer_key else None
        return prompt, "complete square to vertex", answer

    return _make_questions(topic, count, include_answer_key, build)


def _quadratic_graph_inequality(topic: str, settings: dict) -> list[Question]:
    """Algebra 2 entry point — same generator as Algebra 1 graphing inequalities."""
    from ..frameworks.graphing import GraphQuadraticInequalityFramework

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    framework = GraphQuadraticInequalityFramework()
    questions: list[Question] = []
    for _ in range(count):
        prompt, prompt_text, answer = framework.build_prompt(settings)
        meta = framework.build_question_metadata(
            settings, prompt_latex=prompt, prompt_text=prompt_text, answer=answer
        )
        questions.append(
            Question(
                id=str(uuid.uuid4()),
                topic=topic,
                prompt_latex=prompt,
                prompt_text=prompt_text,
                answer_latex=answer if include_answer_key else None,
                metadata=meta,
            )
        )
    return questions


def _random_complex(settings: dict | None = None) -> tuple[int, int]:
    if settings:
        from question_engine.settings.params import apply_complex_continuous_knobs

        local = apply_complex_continuous_knobs(settings)
        lo = int(local.get("complex_entry_min", -8))
        hi = int(local.get("complex_entry_max", 8))
        return random.randint(lo, hi), random.randint(lo, hi)
    return random.randint(-8, 8), random.randint(-8, 8)


def _complex_add_subtract(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        a1, b1 = _random_complex(settings)
        a2, b2 = _random_complex(settings)
        op = random.choice(["+", "-"])
        if op == "+":
            real, imag = a1 + a2, b1 + b2
        else:
            real, imag = a1 - a2, b1 - b2
        prompt = f"\\left({_complex_latex(a1, b1)}\\right) {op} \\left({_complex_latex(a2, b2)}\\right)"
        answer = _complex_latex(real, imag) if include_answer_key else None
        return prompt, "complex add/subtract", answer

    return _make_questions(topic, count, include_answer_key, build)


def _complex_multiply(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        a1, b1 = _random_complex(settings)
        a2, b2 = _random_complex(settings)
        real = a1 * a2 - b1 * b2
        imag = a1 * b2 + b1 * a2
        prompt = f"\\left({_complex_latex(a1, b1)}\\right)\\left({_complex_latex(a2, b2)}\\right)"
        answer = _complex_latex(real, imag) if include_answer_key else None
        return prompt, "complex multiply", answer

    return _make_questions(topic, count, include_answer_key, build)


def _complex_operations(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_complex_continuous_knobs

    local = apply_complex_continuous_knobs(settings)
    if bool(local.get("complex_prefer_multiply", False)) and random.random() < 0.65:
        return _complex_multiply(topic, settings)
    fn = random.choice([_complex_add_subtract, _complex_multiply])
    return fn(topic, settings)


def _complex_graph(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    questions: list[Question] = []
    for _ in range(count):
        real, imag = _random_complex(settings)
        prompt = f"\\text{{Plot }} {_complex_latex(real, imag)} \\text{{ on the complex plane.}}"
        answer = f"({real}, {imag})" if include_answer_key else None
        metadata: dict[str, Any] = {}
        if include_graph_metadata(settings):
            x_min, x_max, y_min, y_max = origin_centered_bounds(
                [(float(real), float(imag))], settings=settings,
            )
            answer_gs = {
                "x_min": x_min,
                "x_max": x_max,
                "y_min": y_min,
                "y_max": y_max,
                "functions": [],
                "points": [(real, imag)],
                "show_grid": bool(settings.get("show_grid", True)),
                "show_points": bool(settings.get("show_points", True)),
            }
            metadata = question_metadata(
                graph_spec={
                    **answer_gs,
                    "points": [],
                    "show_points": False,
                },
                answer_graph_spec=answer_gs,
                graph_role="blank",
            )
        questions.append(
            Question(
                id=str(uuid.uuid4()),
                topic=topic,
                prompt_latex=prompt,
                prompt_text=f"Plot {real}+{imag}i",
                answer_latex=answer,
                metadata=metadata,
            )
        )
    return questions


def _complex_absolute_value(topic: str, settings: dict) -> list[Question]:
    """Modulus of a complex number |a+bi|."""
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        real, imag = _random_complex(settings)
        # Prefer non-zero imag so this is clearly a complex modulus.
        if imag == 0:
            imag = random.choice([-3, -2, -1, 1, 2, 3])
        prompt = rf"\left|{_complex_latex(real, imag)}\right|"
        mag_sq = real * real + imag * imag
        # Exact simplified radical when possible
        root = int(math.isqrt(mag_sq))
        if root * root == mag_sq:
            answer = str(root)
        else:
            # Factor out perfect-square part
            remaining = mag_sq
            coeff = 1
            for p in range(2, int(math.isqrt(remaining)) + 1):
                while remaining % (p * p) == 0:
                    remaining //= p * p
                    coeff *= p
            answer = rf"{coeff}\sqrt{{{remaining}}}" if coeff > 1 else rf"\sqrt{{{mag_sq}}}"
        return prompt, "complex modulus", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build)


def _conic_blank_and_answer(
    settings: dict,
    *,
    curve: str,
    features: list[tuple[float, float]],
) -> dict[str, Any]:
    """Blank student plane + answer curve for conic graphing topics."""
    if not include_graph_metadata(settings):
        return {}
    x_min, x_max, y_min, y_max = origin_centered_bounds(features, settings=settings)
    answer_gs = {
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min,
        "y_max": y_max,
        "functions": [curve],
        "points": [],
        "show_grid": bool(settings.get("show_grid", True)),
        "show_points": False,
    }
    return question_metadata(
        graph_spec={
            **answer_gs,
            "functions": [],
            "points": [],
            "show_points": False,
        },
        answer_graph_spec=answer_gs,
        graph_role="blank",
    )


def _shift_sq(var: str, h: int) -> str:
    if h == 0:
        return f"{var}^2"
    return f"({var} - {h})^2" if h > 0 else f"({var} + {abs(h)})^2"


def _shift_lin(var: str, h: int) -> str:
    if h == 0:
        return var
    return f"({var} - {h})" if h > 0 else f"({var} + {abs(h)})"


def _format_general_conic(a_x2: int, c_y2: int, d_x: int, e_y: int, f_c: int) -> str:
    """Format A x^2 + C y^2 + D x + E y + F = 0 cleanly (reduced by gcd)."""
    g = 0
    for coef in (a_x2, c_y2, d_x, e_y, f_c):
        g = math.gcd(g, abs(coef))
    if g > 1:
        a_x2, c_y2, d_x, e_y, f_c = (
            a_x2 // g,
            c_y2 // g,
            d_x // g,
            e_y // g,
            f_c // g,
        )
    parts: list[str] = []
    for coef, sym in ((a_x2, "x^2"), (c_y2, "y^2"), (d_x, "x"), (e_y, "y"), (f_c, "")):
        if coef == 0:
            continue
        mag = abs(coef)
        term = f"{mag}{sym}" if sym and mag != 1 else (sym or str(mag))
        if not parts:
            parts.append(f"-{term}" if coef < 0 else term)
        else:
            parts.append(f" - {term}" if coef < 0 else f" + {term}")
    return "".join(parts or ["0"]) + " = 0"


def _conic_sections(topic: str, settings: dict) -> list[Question]:
    """Circles / ellipses / hyperbolas / parabolas: multi-mode graph, write, or classify."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty
    from question_engine.settings.params import apply_conic_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_conic_continuous_knobs(settings)
    d = settings_difficulty(settings, default=6.0)
    tid = topic.lower()
    graphing = "graphing" in tid or ("graphs" in tid and "writing" not in tid)
    writing = "writing" in tid
    # Carry curve metadata from the most recent build() into metadata_builder.
    last: dict[str, Any] = {"meta": {}}
    c_lo = int(local.get("conic_center_min", -5))
    c_hi = int(local.get("conic_center_max", 5))
    r_lo = int(local.get("conic_radius_min", 2))
    r_hi = int(local.get("conic_radius_max", 7))
    a_lo = int(local.get("conic_axis_min", 2))
    a_hi = int(local.get("conic_axis_max", 8))
    f_hi = int(local.get("conic_focus_max", 5))
    allow_translated = bool(local.get("conic_allow_translated", True))

    _triples = ((3, 4, 5), (5, 12, 13), (8, 15, 17))

    def _general_axes() -> tuple[int, int]:
        a = random.randint(2, 6)
        b = random.randint(2, 5)
        while a == b:
            b = random.randint(2, 5)
        return a, b

    def _general_center() -> tuple[int, int]:
        return (random.randint(-5, 5), random.randint(-5, 5)) if allow_translated else (0, 0)

    def _center() -> tuple[int, int]:
        if not allow_translated or (c_lo == 0 and c_hi == 0):
            return 0, 0
        return random.randint(c_lo, c_hi), random.randint(c_lo, c_hi)

    def _circle_std(h: int, k: int, r: int) -> str:
        return rf"{_shift_sq('x', h)} + {_shift_sq('y', k)} = {r * r}"

    def _ellipse_std(h: int, k: int, a: int, b: int, horizontal: bool) -> str:
        den_x = a * a if horizontal else b * b
        den_y = b * b if horizontal else a * a
        return rf"\frac{{{_shift_sq('x', h)}}}{{{den_x}}} + \frac{{{_shift_sq('y', k)}}}{{{den_y}}} = 1"

    def _hyperbola_std(h: int, k: int, a: int, b: int, horizontal: bool) -> str:
        if horizontal:
            return rf"\frac{{{_shift_sq('x', h)}}}{{{a * a}}} - \frac{{{_shift_sq('y', k)}}}{{{b * b}}} = 1"
        return rf"\frac{{{_shift_sq('y', k)}}}{{{a * a}}} - \frac{{{_shift_sq('x', h)}}}{{{b * b}}} = 1"

    def _parabola_std(h: int, k: int, p: int, vertical: bool) -> str:
        coeff = 4 * p
        if vertical:
            return rf"{_shift_sq('x', h)} = {coeff}{_shift_lin('y', k)}"
        return rf"{_shift_sq('y', k)} = {coeff}{_shift_lin('x', h)}"

    def build() -> tuple[str, str, str | None]:
        last["meta"] = {}

        if "classify" in tid:
            kind = random.choice(["circle", "ellipse", "hyperbola", "parabola"])
            use_general = d >= 8.0 and random.random() < 0.5
            h, k = _center() if (d >= 4.0 and allow_translated) else (0, 0)
            if kind == "circle":
                r = random.randint(r_lo, r_hi)
                if use_general:
                    scale = random.choice([1, 2, 3]) if d >= 14.0 else 1
                    eq = _format_general_conic(
                        scale, scale, -2 * scale * h, -2 * scale * k,
                        scale * (h * h + k * k - r * r),
                    )
                else:
                    eq = _circle_std(h, k, r)
            elif kind == "ellipse":
                if use_general:
                    h, k = _general_center()
                    a, b = _general_axes()
                    aa, bb = a * a, b * b
                    eq = _format_general_conic(
                        bb, aa, -2 * bb * h, -2 * aa * k,
                        bb * h * h + aa * k * k - aa * bb,
                    )
                else:
                    b = random.randint(a_lo, max(a_lo, a_hi - 1))
                    a = random.randint(b + 1, max(b + 1, a_hi))
                    eq = _ellipse_std(h, k, a, b, random.choice([True, False]))
            elif kind == "hyperbola":
                if use_general:
                    h, k = _general_center()
                    a, b = _general_axes()
                    aa, bb = a * a, b * b
                    horiz = random.choice([True, False])
                    if horiz:
                        eq = _format_general_conic(
                            bb, -aa, -2 * bb * h, 2 * aa * k,
                            bb * h * h - aa * k * k - aa * bb,
                        )
                    else:
                        eq = _format_general_conic(
                            -aa, bb, 2 * aa * h, -2 * bb * k,
                            bb * k * k - aa * h * h - aa * bb,
                        )
                else:
                    a, b = random.randint(a_lo, a_hi), random.randint(a_lo, a_hi)
                    eq = _hyperbola_std(h, k, a, b, random.choice([True, False]))
            else:
                p = random.randint(1, max(1, f_hi)) * random.choice([1, -1] if d >= 6.0 else [1])
                vert = random.choice([True, False])
                if use_general:
                    if vert:
                        eq = _format_general_conic(1, 0, -2 * h, -4 * p, h * h + 4 * p * k)
                    else:
                        eq = _format_general_conic(0, 1, -4 * p, -2 * k, k * k + 4 * p * h)
                else:
                    eq = _parabola_std(h, k, p, vert)
            return rf"\text{{Classify the conic: }} {eq}.", "conic classify", kind if keyed else None

        if "circle" in tid:
            h, k = _center()
            r = random.randint(r_lo, r_hi)
            eq = _circle_std(h, k, r)
            if writing:
                modes = ["center_radius"]
                if d >= 4.0:
                    modes.extend(["center_point", "diameter_endpoints"])
                if d >= 8.0:
                    modes.append("general_to_standard")
                mode = random.choice(modes)
                if mode == "center_point":
                    dx, dy, r = random.choice(_triples)
                    if random.random() < 0.5:
                        dx, dy = dy, dx
                    px = h + dx * random.choice([-1, 1])
                    py = k + dy * random.choice([-1, 1])
                    eq = _circle_std(h, k, r)
                    prompt = (
                        rf"\text{{Write the equation of the circle with center }}({h},{k})"
                        rf"\text{{ passing through }}({px},{py})."
                    )
                elif mode == "diameter_endpoints":
                    dx, dy = random.choice([(r, 0), (0, r), (3, 4), (4, 3)])
                    r = int((dx * dx + dy * dy) ** 0.5)
                    eq = _circle_std(h, k, r)
                    prompt = (
                        rf"\text{{Write the equation of the circle whose diameter has endpoints }}"
                        rf"({h - dx},{k - dy})\text{{ and }}({h + dx},{k + dy})."
                    )
                elif mode == "general_to_standard":
                    gen_eq = _format_general_conic(1, 1, -2 * h, -2 * k, h * h + k * k - r * r)
                    prompt = (
                        rf"\text{{Write the circle equation in standard form: }} {gen_eq}."
                    )
                else:
                    prompt = (
                        rf"\text{{Write the equation of the circle with center }}({h},{k})"
                        rf"\text{{ and radius }}{r}."
                    )
                return prompt, "circle conic", eq if keyed else None

            if graphing:
                use_general = d >= 8.0 and random.random() < 0.4
                prompt = (
                    _format_general_conic(1, 1, -2 * h, -2 * k, h * h + k * k - r * r)
                    if use_general
                    else eq
                )
                answer = rf"\text{{center }}({h},{k}),\ \text{{radius }}{r}"
                last["meta"] = _conic_blank_and_answer(
                    settings,
                    curve=f"circle({h},{k},{r})",
                    features=[(h - r, k), (h + r, k), (h, k - r), (h, k + r), (h, k)],
                )
                return prompt, "circle conic", answer if keyed else None

            use_general = d >= 6.0 and random.random() < 0.45
            shown = (
                _format_general_conic(1, 1, -2 * h, -2 * k, h * h + k * k - r * r)
                if use_general
                else eq
            )
            prompt = rf"\text{{Find the center and radius of }} {shown}."
            answer = rf"\text{{center }}({h},{k}),\ \text{{radius }}{r}"
            return prompt, "circle conic", answer if keyed else None

        if "ellipse" in tid:
            horizontal = True if d < 4.0 else random.choice([True, False])
            b = random.randint(a_lo, max(a_lo, a_hi - 1))
            a = random.randint(b + 1, max(b + 1, a_hi))
            h, k = _center() if allow_translated else (0, 0)
            eq = _ellipse_std(h, k, a, b, horizontal)

            if writing:
                modes = ["center_axes"]
                if d >= 4.0:
                    modes.append("vertices_covertices")
                if d >= 6.0:
                    modes.append("foci_vertex")
                if d >= 10.0:
                    modes.append("general_to_standard")
                mode = random.choice(modes)
                if mode == "vertices_covertices":
                    if horizontal:
                        v1, v2 = f"({h - a},{k})", f"({h + a},{k})"
                        cv1, cv2 = f"({h},{k - b})", f"({h},{k + b})"
                    else:
                        v1, v2 = f"({h},{k - a})", f"({h},{k + a})"
                        cv1, cv2 = f"({h - b},{k})", f"({h + b},{k})"
                    prompt = (
                        rf"\text{{Write the equation of the ellipse with vertices }}{v1},\ {v2}"
                        rf"\text{{ and co-vertices }}{cv1},\ {cv2}."
                    )
                elif mode == "foci_vertex":
                    leg1, leg2, hyp = random.choice(_triples)
                    b, c, a = min(leg1, leg2), max(leg1, leg2), hyp
                    if random.random() < 0.5:
                        b, c = c, b
                    eq = _ellipse_std(h, k, a, b, horizontal)
                    if horizontal:
                        v1, v2 = f"({h - a},{k})", f"({h + a},{k})"
                        f1, f2 = f"({h - c},{k})", f"({h + c},{k})"
                    else:
                        v1, v2 = f"({h},{k - a})", f"({h},{k + a})"
                        f1, f2 = f"({h},{k - c})", f"({h},{k + c})"
                    prompt = (
                        rf"\text{{Write the equation of the ellipse with vertices }}{v1},\ {v2}"
                        rf"\text{{ and foci }}{f1},\ {f2}."
                    )
                elif mode == "general_to_standard":
                    h, k = _general_center()
                    a, b = _general_axes()
                    eq = _ellipse_std(h, k, a, b, horizontal)
                    dx = a * a if horizontal else b * b
                    dy = b * b if horizontal else a * a
                    gen_eq = _format_general_conic(
                        dy, dx, -2 * dy * h, -2 * dx * k,
                        dy * h * h + dx * k * k - dx * dy,
                    )
                    prompt = rf"\text{{Write the ellipse equation in standard form: }} {gen_eq}."
                else:
                    if h == 0 and k == 0:
                        prompt = (
                            rf"\text{{Write the equation of a {'horizontal' if horizontal else 'vertical'} ellipse centered at the origin "
                            rf"with }}a={a}\text{{ and }}b={b}."
                        )
                    else:
                        prompt = (
                            rf"\text{{Write the equation of a {'horizontal' if horizontal else 'vertical'} ellipse centered at }}({h},{k})"
                            rf"\text{{ with }}a={a}\text{{ and }}b={b}."
                        )
                return prompt, "ellipse conic", eq if keyed else None

            if graphing:
                use_general = d >= 10.0 and random.random() < 0.35
                if use_general:
                    h, k = _general_center()
                    a, b = _general_axes()
                    rx, ry = (a, b) if horizontal else (b, a)
                    dx, dy = rx * rx, ry * ry
                    prompt = _format_general_conic(
                        dy, dx, -2 * dy * h, -2 * dx * k,
                        dy * h * h + dx * k * k - dx * dy,
                    )
                else:
                    prompt = eq
                rx, ry = (a, b) if horizontal else (b, a)
                answer = rf"\text{{center }}({h},{k}),\ a={a},\ b={b}"
                last["meta"] = _conic_blank_and_answer(
                    settings,
                    curve=f"ellipse({h},{k},{rx},{ry})",
                    features=[(h + rx, k), (h - rx, k), (h, k + ry), (h, k - ry)],
                )
                return prompt, "ellipse conic", answer if keyed else None

            ask_prop = random.choice(["axes", "vertices"] if d < 8.0 else ["axes", "vertices", "foci"])
            if ask_prop == "foci":
                leg1, leg2, hyp = random.choice(_triples)
                b, c, a = min(leg1, leg2), max(leg1, leg2), hyp
                eq = _ellipse_std(h, k, a, b, horizontal)
                f1 = f"({h - c},{k})" if horizontal else f"({h},{k - c})"
                f2 = f"({h + c},{k})" if horizontal else f"({h},{k + c})"
                prompt = rf"\text{{Find the foci of the ellipse }} {eq}."
                answer = rf"{f1},\ {f2}"
            elif ask_prop == "vertices":
                v1 = f"({h - a},{k})" if horizontal else f"({h},{k - a})"
                v2 = f"({h + a},{k})" if horizontal else f"({h},{k + a})"
                prompt = rf"\text{{Find the vertices of the ellipse }} {eq}."
                answer = rf"{v1},\ {v2}"
            else:
                prompt = rf"\text{{Find the center, }}a,\text{{ and }}b\text{{ for }} {eq}."
                answer = rf"\text{{center }}({h},{k}),\ a={a},\ b={b}"
            return prompt, "ellipse conic", answer if keyed else None

        if "hyperbola" in tid:
            a, b = random.randint(a_lo, a_hi), random.randint(a_lo, a_hi)
            h, k = _center() if (d >= 4.0 and allow_translated) else (0, 0)
            horizontal = random.choice([True, False])
            eq = _hyperbola_std(h, k, a, b, horizontal)
            orient = "horizontal" if horizontal else "vertical"

            if writing:
                modes = ["center_axes"]
                if d >= 6.0:
                    modes.append("vertices_foci")
                if d >= 8.0:
                    modes.append("vertices_asymptotes")
                if d >= 10.0:
                    modes.append("general_to_standard")
                mode = random.choice(modes)
                if mode == "vertices_foci":
                    leg1, leg2, c = random.choice(_triples)
                    a, b = leg1, leg2
                    eq = _hyperbola_std(h, k, a, b, horizontal)
                    if horizontal:
                        v1, v2 = f"({h - a},{k})", f"({h + a},{k})"
                        f1, f2 = f"({h - c},{k})", f"({h + c},{k})"
                    else:
                        v1, v2 = f"({h},{k - a})", f"({h},{k + a})"
                        f1, f2 = f"({h},{k - c})", f"({h},{k + c})"
                    prompt = (
                        rf"\text{{Write the equation of the hyperbola with vertices }}{v1},\ {v2}"
                        rf"\text{{ and foci }}{f1},\ {f2}."
                    )
                elif mode == "vertices_asymptotes":
                    slope_num, slope_den = (b, a) if horizontal else (a, b)
                    g = math.gcd(slope_num, slope_den)
                    sn, sd = slope_num // g, slope_den // g
                    slope_tex = str(sn) if sd == 1 else rf"\frac{{{sn}}}{{{sd}}}"
                    v1, v2 = (
                        (f"({h - a},{k})", f"({h + a},{k})")
                        if horizontal
                        else (f"({h},{k - a})", f"({h},{k + a})")
                    )
                    asym_lhs = _shift_lin("y", k) if k != 0 else "y"
                    asym_rhs = _shift_lin("x", h) if h != 0 else "x"
                    prompt = (
                        rf"\text{{Write the equation of the hyperbola with vertices }}{v1},\ {v2}"
                        rf"\text{{ and asymptotes }}{asym_lhs}=\pm {slope_tex}{asym_rhs}."
                    )
                elif mode == "general_to_standard":
                    h, k = _general_center()
                    a, b = _general_axes()
                    eq = _hyperbola_std(h, k, a, b, horizontal)
                    aa, bb = a * a, b * b
                    if horizontal:
                        gen_eq = _format_general_conic(
                            bb, -aa, -2 * bb * h, 2 * aa * k,
                            bb * h * h - aa * k * k - aa * bb,
                        )
                    else:
                        gen_eq = _format_general_conic(
                            -aa, bb, 2 * aa * h, -2 * bb * k,
                            bb * k * k - aa * h * h - aa * bb,
                        )
                    prompt = rf"\text{{Write the hyperbola equation in standard form: }} {gen_eq}."
                else:
                    if h == 0 and k == 0:
                        prompt = (
                            rf"\text{{Write the equation of a {orient} hyperbola centered at the "
                            rf"origin with }}a={a}\text{{ and }}b={b}."
                        )
                    else:
                        prompt = (
                            rf"\text{{Write the equation of a {orient} hyperbola centered at }}({h},{k})"
                            rf"\text{{ with }}a={a}\text{{ and }}b={b}."
                        )
                return prompt, "hyperbola conic", eq if keyed else None

            if graphing:
                use_general = d >= 10.0 and random.random() < 0.35
                if use_general:
                    h, k = _general_center()
                    a, b = _general_axes()
                    aa, bb = a * a, b * b
                    prompt = (
                        _format_general_conic(bb, -aa, -2 * bb * h, 2 * aa * k, bb * h * h - aa * k * k - aa * bb)
                        if horizontal
                        else _format_general_conic(-aa, bb, 2 * aa * h, -2 * bb * k, bb * k * k - aa * h * h - aa * bb)
                    )
                else:
                    prompt = eq
                if horizontal:
                    curve = f"hyperbola_h({h},{k},{a},{b})"
                    features = [(h + a, k), (h - a, k), (h + a + 2, k + b), (h - a - 2, k - b)]
                else:
                    curve = f"hyperbola_v({h},{k},{a},{b})"
                    features = [(h, k + a), (h, k - a), (h + b, k + a + 2), (h - b, k - a - 2)]
                answer = rf"\text{{center }}({h},{k}),\ a={a},\ b={b},\ \text{{{orient}}}"
                last["meta"] = _conic_blank_and_answer(
                    settings, curve=curve, features=features
                )
                return prompt, "hyperbola conic", answer if keyed else None

            ask_prop = random.choice(["axes", "vertices"] if d < 8.0 else ["axes", "vertices", "foci"])
            if ask_prop == "foci":
                leg1, leg2, c = random.choice(_triples)
                a, b = leg1, leg2
                eq = _hyperbola_std(h, k, a, b, horizontal)
                f1, f2 = (
                    (f"({h - c},{k})", f"({h + c},{k})")
                    if horizontal
                    else (f"({h},{k - c})", f"({h},{k + c})")
                )
                prompt = rf"\text{{Find the foci of the hyperbola }} {eq}."
                answer = rf"{f1},\ {f2}"
            elif ask_prop == "vertices":
                v1, v2 = (
                    (f"({h - a},{k})", f"({h + a},{k})")
                    if horizontal
                    else (f"({h},{k - a})", f"({h},{k + a})")
                )
                prompt = rf"\text{{Find the vertices of the hyperbola }} {eq}."
                answer = rf"{v1},\ {v2}"
            else:
                prompt = rf"\text{{Identify the center, }}a,\ b,\text{{ and orientation of }} {eq}."
                answer = rf"\text{{center }}({h},{k}),\ a={a},\ b={b},\ \text{{{orient}}}"
            return prompt, "hyperbola conic", answer if keyed else None

        # Parabola (focus–directrix / vertex / general form)
        p_mag = random.randint(1, max(1, f_hi))
        p = p_mag * random.choice([1, -1] if d >= 6.0 else [1])
        h, k = _center() if (d >= 4.0 and allow_translated) else (0, 0)
        vertical = random.choice([True, False])
        eq = _parabola_std(h, k, p, vertical)
        if vertical:
            focus = f"({h},{k + p})"
            directrix = f"y={k - p}"
            features = [(h, k), (h, k + p), (h + 2 * p_mag, k + p), (h - 2 * p_mag, k + p)]
            curve = f"parabola_v({h},{k},{p})"
        else:
            focus = f"({h + p},{k})"
            directrix = f"x={h - p}"
            features = [(h, k), (h + p, k), (h + p, k + 2 * p_mag), (h + p, k - 2 * p_mag)]
            curve = f"parabola_h({h},{k},{p})"

        if writing or not graphing:
            modes = ["vertex_focus"]
            if d >= 4.0:
                modes.append("vertex_directrix")
            if d >= 8.0:
                modes.append("focus_directrix")
            if d >= 10.0:
                modes.append("general_to_standard")
            mode = random.choice(modes)
            if mode == "vertex_directrix":
                prompt = (
                    rf"\text{{Write the equation of a parabola with vertex }}({h},{k})"
                    rf"\text{{ and directrix }}{directrix}."
                )
            elif mode == "focus_directrix":
                prompt = (
                    rf"\text{{Write the equation of a parabola with focus }}{focus}"
                    rf"\text{{ and directrix }}{directrix}."
                )
            elif mode == "general_to_standard":
                gen_eq = (
                    _format_general_conic(1, 0, -2 * h, -4 * p, h * h + 4 * p * k)
                    if vertical
                    else _format_general_conic(0, 1, -4 * p, -2 * k, k * k + 4 * p * h)
                )
                prompt = rf"\text{{Write the parabola equation in standard form: }} {gen_eq}."
            else:
                prompt = (
                    rf"\text{{Write the equation of a parabola with vertex }}({h},{k})"
                    rf"\text{{ and focus }}{focus}."
                )
            return prompt, "parabola conic", eq if keyed else None

        prompt = eq
        answer = rf"\text{{vertex }}({h},{k}),\ \text{{focus }}{focus}"
        last["meta"] = _conic_blank_and_answer(
            settings, curve=curve, features=features
        )
        return prompt, "parabola conic", answer if keyed else None

    def metadata_builder(_prompt: str, _text: str, _answer: str | None) -> dict[str, Any]:
        return dict(last.get("meta") or {})

    return _make_questions(
        topic, count, keyed, build, metadata_builder=metadata_builder, settings=settings
    )


def _random_matrix(settings: dict | None = None) -> Matrix2:
    from question_engine.settings.params import apply_matrix_continuous_knobs

    local = apply_matrix_continuous_knobs(settings or {})
    lo = int(local.get("matrix_entry_min", -5))
    hi = int(local.get("matrix_entry_max", 5))
    return (
        (random.randint(lo, hi), random.randint(lo, hi)),
        (random.randint(lo, hi), random.randint(lo, hi)),
    )


def _matrix_add_subtract(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        m1 = _random_matrix(settings)
        m2 = _random_matrix(settings)
        op = random.choice(["+", "-"])
        if op == "+":
            result = (
                (m1[0][0] + m2[0][0], m1[0][1] + m2[0][1]),
                (m1[1][0] + m2[1][0], m1[1][1] + m2[1][1]),
            )
        else:
            result = (
                (m1[0][0] - m2[0][0], m1[0][1] - m2[0][1]),
                (m1[1][0] - m2[1][0], m1[1][1] - m2[1][1]),
            )
        prompt = f"{_matrix_latex(m1)} {op} {_matrix_latex(m2)}"
        answer = _matrix_latex(result) if include_answer_key else None
        return prompt, f"matrix {op}", answer

    return _make_questions(topic, count, include_answer_key, build)


def _matrix_scalar_multiply(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_matrix_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_matrix_continuous_knobs(settings)
    s_hi = int(local.get("matrix_scalar_max", 6))

    def build() -> tuple[str, str, str | None]:
        scalar = random_int_range(-s_hi, s_hi, exclude={0})
        m = _random_matrix(settings)
        result = (
            (scalar * m[0][0], scalar * m[0][1]),
            (scalar * m[1][0], scalar * m[1][1]),
        )
        prompt = f"{scalar} \\cdot {_matrix_latex(m)}"
        answer = _matrix_latex(result) if include_answer_key else None
        return prompt, f"scalar {scalar} * matrix", answer

    return _make_questions(topic, count, include_answer_key, build)


def _matrix_operations(topic: str, settings: dict) -> list[Question]:
    fn = random.choice([_matrix_add_subtract, _matrix_scalar_multiply])
    return fn(topic, settings)


def _inverse_function_basic(topic: str, settings: dict) -> list[Question]:
    from fractions import Fraction
    from .utils import frac_latex
    from question_engine.settings.params import apply_relations_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_relations_continuous_knobs(settings)
    slope_lo = int(local.get("slope_min", -6))
    slope_hi = int(local.get("slope_max", 6))
    int_lo = int(local.get("intercept_min", -8))
    int_hi = int(local.get("intercept_max", 8))

    def build() -> tuple[str, str, str | None]:
        m = random_int_range(slope_lo, slope_hi, exclude={0})
        b = random.randint(min(int_lo, int_hi), max(int_lo, int_hi))
        prompt = f"\\text{{Find the inverse of }} f(x) = {format_linear_latex(m, b)}"
        # For y = m*x + b, inverse is y = (1/m)*x - b/m
        inv_m = Fraction(1, m)
        inv_b = Fraction(-b, m)
        if inv_m == 1:
            slope_tex = "x"
        elif inv_m == -1:
            slope_tex = "-x"
        else:
            slope_tex = f"{frac_latex(inv_m)}x"
        if inv_b == 0:
            rhs = slope_tex
        elif inv_b > 0:
            rhs = f"{slope_tex} + {frac_latex(inv_b)}"
        else:
            rhs = f"{slope_tex} - {frac_latex(abs(inv_b))}"
        answer = f"f^{{-1}}(x) = {rhs}" if include_answer_key else None
        return prompt, "inverse linear", answer

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _function_evaluate(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.difficulty_budget import settings_difficulty
    from .utils import frac_latex

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            x = random.randint(1, 5)
            m = random.randint(1, 5)
            b = random.randint(-5, 5)
            value = m * x + b
            prompt = f"\\text{{If }} f(x) = {format_linear_latex(m, b)}, \\text{{ find }} f({x})."
            answer = str(value) if include_answer_key else None
            return prompt, f"f({x})", answer

        if d < 14.0:
            x = random_int_range(-5, 5, exclude={0, 1})
            a = random.choice([-3, -2, -1, 2, 3])
            h = random_int_range(-4, 4, exclude={0, x})
            k = random.randint(-8, 8)
            value = a * (x - h) ** 2 + k
            prompt = f"\\text{{If }} f(x) = {_vertex_form_latex(a, h, k).replace('y = ', '')}, \\text{{ find }} f({x})."
            answer = str(value) if include_answer_key else None
            return prompt, f"f({x})", answer

        # High D: cubic with negative input, rational function, or fractional input.
        mode = random.choice(["cubic", "rational", "frac_input"])
        if mode == "cubic":
            a = random.choice([-2, -1, 1, 2])
            b = random_int_range(-4, 4, exclude={0})
            c = random.randint(-6, 6)
            x = random.choice([-3, -2, 2, 3])
            value = a * x ** 3 + b * x + c
            poly = format_polynomial_latex([a, 0, b, c])
            prompt = f"\\text{{If }} f(x) = {poly}, \\text{{ find }} f({x})."
            answer = str(value) if include_answer_key else None
            return prompt, f"f({x})", answer
        if mode == "rational":
            a = random.choice([-3, -2, 2, 3])
            b = random_int_range(-6, 6, exclude={0})
            c = random.choice([-3, -2, 2, 3])
            x = random_int_range(-5, 5, exclude={0, -c})
            num = a * x + b
            den = x + c
            val = Fraction(num, den)
            den_tex = f"x + {c}" if c > 0 else f"x - {abs(c)}"
            prompt = (
                f"\\text{{If }} f(x) = \\frac{{{format_linear_latex(a, b)}}}{{{den_tex}}}, "
                f"\\text{{ find }} f({x})."
            )
            answer = frac_latex(val) if include_answer_key else None
            return prompt, f"f({x})", answer
        den = random.choice([2, 3])
        num = random.choice([n for n in range(-5, 6) if n != 0 and n % den != 0])
        x_frac = Fraction(num, den)
        a = random.choice([2, 3, -2])
        b = random_int_range(-5, 5, exclude={0})
        c = random.randint(-5, 5)
        val = a * x_frac * x_frac + b * x_frac + c
        poly = format_polynomial_latex([a, b, c])
        prompt = f"\\text{{If }} f(x) = {poly}, \\text{{ find }} f\\left({frac_latex(x_frac)}\\right)."
        answer = frac_latex(val) if include_answer_key else None
        return prompt, f"f({x_frac})", answer

    return _make_questions(topic, count, include_answer_key, build)


def _function_operations(topic: str, settings: dict) -> list[Question]:
    """Algebraic (f±g)(x) / (f·g)(x) / (f∘g)(x) with continuous D knobs."""
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta
    from question_engine.frameworks.primitives.poly_expression import (
        pack_compose_algebraic,
        spec_snapshot,
    )
    from question_engine.settings.params import apply_relations_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_relations_continuous_knobs(settings)
    d = float(local.get("difficulty") or 6)
    slope_lo = int(local.get("slope_min", -3))
    slope_hi = int(local.get("slope_max", 3))
    int_lo = int(local.get("intercept_min", -5))
    int_hi = int(local.get("intercept_max", 5))
    coord_lo = int(local.get("coord_min", -3))
    coord_hi = int(local.get("coord_max", 3))
    # Unlock product / compose with D (add/sub always available).
    allow_product = d >= 6.0 or bool(local.get("allow_function_product"))
    allow_compose = d >= 10.0 or bool(local.get("allow_function_compose"))
    allow_quotient = d >= 8.0 or bool(local.get("allow_function_quotient"))
    use_pc_catalog = str(topic).startswith("pc_")
    use_a2_catalog = str(topic).startswith("a2_")
    last: dict[str, Any] = {"meta": {}}

    def build() -> tuple[str, str, str | None]:
        x = random.randint(coord_lo, coord_hi)
        m1 = random.randint(max(1, abs(slope_lo) or 1), max(1, abs(slope_hi) or 4))
        if slope_lo < 0 and random.random() < 0.4:
            m1 = -m1
        b1 = random.randint(int_lo, int_hi)
        m2 = random.randint(max(1, abs(slope_lo) or 1), max(1, abs(slope_hi) or 4))
        if slope_lo < 0 and random.random() < 0.4:
            m2 = -m2
        b2 = random.randint(int_lo, int_hi)
        form_stamp: dict[str, Any] = {}
        op: str | None = None
        method: str | None = None
        if use_a2_catalog:
            from question_engine.frameworks.primitives.openstax_a2 import (
                a2_form_constraints,
                select_a2_form,
            )

            form, form_stamp = select_a2_form(
                "algebra2_function_ops",
                d=d,
                rng=random.Random(random.randrange(1 << 30)),
                leaf_id=str(topic or ""),
            )
            cons = a2_form_constraints(form)
            method = str(cons.get("method") or "add")
            op = str(cons.get("op") or "+")
            if method == "product" and not allow_product:
                method, op = "add", "+"
            elif method == "compose" and not allow_compose:
                method, op = ("product", "*") if allow_product else ("add", "+")
        elif use_pc_catalog:
            from question_engine.frameworks.primitives.openstax_precalc import (
                pc_form_constraints,
                select_pc_form,
            )

            form, form_stamp = select_pc_form(
                "precalculus_function_ops",
                d=d,
                rng=random.Random(random.randrange(1 << 30)),
                leaf_id=str(topic or ""),
            )
            cons = pc_form_constraints(form)
            method = str(cons.get("method") or "add")
            op = str(cons.get("op") or "+")
            # Respect D unlocks: fall back if catalog picked a locked op.
            if method == "product" and not allow_product:
                method, op = "add", "+"
            elif method == "compose" and not allow_compose:
                method, op = ("product", "*") if allow_product else ("add", "+")
            elif method == "quotient" and not allow_quotient:
                method, op = ("product", "*") if allow_product else ("subtract", "-")
        if op is None or method is None:
            ops = ["+", "-"]
            if allow_product:
                ops.append("*")
            if allow_compose:
                ops.append("compose")
            if allow_quotient:
                ops.append("/")
            op = random.choice(ops)
        f_val = m1 * x + b1
        g_val = m2 * x + b2
        if op == "+" or method == "add":
            result = f_val + g_val
            ask = rf"(f + g)({x})"
            method = "add"
            op = "+"
        elif op == "-" or method == "subtract":
            result = f_val - g_val
            ask = rf"(f - g)({x})"
            method = "subtract"
            op = "-"
        elif op == "*" or method == "product":
            result = f_val * g_val
            ask = rf"(f \cdot g)({x})"
            method = "product"
            op = "*"
        elif op == "/" or method == "quotient":
            # Prefer integer results: evaluate at a point where g(x) ≠ 0.
            if g_val == 0:
                b2 = b2 + 1 if b2 >= 0 else b2 - 1
                g_val = m2 * x + b2
            result = Fraction(f_val, g_val)
            ask = rf"\left(\frac{{f}}{{g}}\right)({x})"
            method = "quotient"
            op = "/"
            result_s = (
                str(result)
                if result.denominator == 1
                else rf"\frac{{{result.numerator}}}{{{result.denominator}}}"
            )
        else:
            # (f ∘ g)(x) = f(g(x))
            result = m1 * g_val + b1
            ask = rf"(f \circ g)({x})"
            method = "compose"
            op = "compose"
            result_s = str(result)
        if method != "quotient":
            result_s = str(result)
        s1 = "+" if b1 >= 0 else "-"
        s2 = "+" if b2 >= 0 else "-"
        prompt = (
            f"\\text{{If }} f(x) = {m1}x {s1} {abs(b1)} \\text{{ and }} "
            f"g(x) = {m2}x {s2} {abs(b2)}, \\text{{ find }} {ask}."
        )
        answer = result_s if include_answer_key else None
        pack_spec = pack_compose_algebraic(
            d,
            coef_hi=max(abs(slope_lo), abs(slope_hi), 4),
            course_tag="a2" if str(topic).startswith("a2_") else "pc",
            composition_depth=1 if method == "compose" else 0,
        )
        snap = spec_snapshot(pack_spec)
        snap["pack"] = "structured_function_ops"
        snap["family"] = method
        snap["allow_function_product"] = allow_product
        snap["allow_function_compose"] = allow_compose
        if form_stamp.get("form_id"):
            snap["form_id"] = form_stamp["form_id"]
        last["meta"] = {
            "primitive_engine": "function_operations",
            "mode": method,
            "op": op,
            "allow_function_product": allow_product,
            "allow_function_compose": allow_compose,
            "slope_min": slope_lo,
            "slope_max": slope_hi,
            "spec_snapshot": snap,
            "function_classes": ["algebraic"],
            "methods_used": [method],
            "structure_id": f"function_operations:{method}",
            "degree_max": 1,
            "composition_depth": snap.get("composition_depth", 0),
            **form_stamp,
        }
        return prompt, ask, answer

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_function_ops",
            generator="function_operations",
            methods_used=["function_ops"],
            knobs={
                "allow_function_product": allow_product,
                "allow_function_compose": allow_compose,
                "slope_min": slope_lo,
                "slope_max": slope_hi,
            },
            answer=answer,
            course_tag="a2" if str(topic).startswith("a2_") else "pc",
        )

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder,
        settings=local,
    )


def _matrix_inverse(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_matrix_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_matrix_continuous_knobs(settings)
    det_max = int(local.get("matrix_det_abs_max", 4))

    def build() -> tuple[str, str, str | None]:
        while True:
            matrix = _random_matrix(settings)
            determinant = matrix[0][0] * matrix[1][1] - matrix[0][1] * matrix[1][0]
            if determinant != 0 and abs(determinant) <= det_max:
                break
        adjugate = ((matrix[1][1], -matrix[0][1]), (-matrix[1][0], matrix[0][0]))
        if not keyed:
            answer = None
        elif determinant == 1:
            answer = _matrix_latex(adjugate)
        elif determinant == -1:
            neg_adj = tuple(tuple(-v for v in row) for row in adjugate)
            answer = _matrix_latex(neg_adj)
        elif determinant < 0:
            answer = rf"-\frac{{1}}{{{abs(determinant)}}}{_matrix_latex(adjugate)}"
        else:
            answer = rf"\frac{{1}}{{{determinant}}}{_matrix_latex(adjugate)}"
        return rf"\text{{Find the inverse of }} {_matrix_latex(matrix)}.", "matrix inverse", answer

    return _make_questions(topic, count, keyed, build, settings=settings)


def _matrix_cramers_rule(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_matrix_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_matrix_continuous_knobs(settings)
    lo = int(local.get("matrix_entry_min", -5))
    hi = int(local.get("matrix_entry_max", 5))

    def build() -> tuple[str, str, str | None]:
        while True:
            a, b, c, d = (random_int_range(lo, hi, exclude={0}) for _ in range(4))
            if abs(a * d - b * c) >= 2:
                break
        x, y = random.randint(lo, hi), random.randint(lo, hi)
        e, f = a * x + b * y, c * x + d * y
        eq1 = f"{join_algebra_terms([format_monomial_latex(a, variable='x'), format_monomial_latex(b, variable='y')])} = {e}"
        eq2 = f"{join_algebra_terms([format_monomial_latex(c, variable='x'), format_monomial_latex(d, variable='y')])} = {f}"
        prompt = rf"\text{{Use Cramer's Rule to solve }} \begin{{cases}} {eq1}\\ {eq2} \end{{cases}}"
        return prompt, "Cramer's Rule", f"({x}, {y})" if keyed else None

    return _make_questions(topic, count, keyed, build)


def _matrix_transformation(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_matrix_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_matrix_continuous_knobs(settings)
    p_hi = int(local.get("matrix_point_max", 6))
    transforms = (
        (
            "reflection across the x-axis",
            r"\text{Apply a reflection across the x-axis to }",
            ((1, 0), (0, -1)),
        ),
        (
            "reflection across the y-axis",
            r"\text{Apply a reflection across the y-axis to }",
            ((-1, 0), (0, 1)),
        ),
        (
            "90 degree counterclockwise rotation",
            r"\text{Apply a }90^\circ\text{ counterclockwise rotation to }",
            ((0, -1), (1, 0)),
        ),
        (
            "180 degree rotation",
            r"\text{Apply a }180^\circ\text{ rotation to }",
            ((-1, 0), (0, -1)),
        ),
    )

    def build() -> tuple[str, str, str | None]:
        name, lead, matrix = random.choice(transforms)
        x, y = random.randint(-p_hi, p_hi), random.randint(-p_hi, p_hi)
        image = (matrix[0][0] * x + matrix[0][1] * y, matrix[1][0] * x + matrix[1][1] * y)
        prompt = rf"{lead}({x}, {y}) \text{{ using }} {_matrix_latex(matrix)}."
        return prompt, name, f"({image[0]}, {image[1]})" if keyed else None

    return _make_questions(topic, count, keyed, build)


def _polynomial_writing(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    span = int(local.get("root_span", 6))
    lead_choices = tuple(local.get("leading_choices", (-2, -1, 1, 2)))
    # Writing uses signed leading coefficients.
    signed_leads = sorted({c for c in lead_choices} | {-c for c in lead_choices if c})
    signed_leads = [c for c in signed_leads if c != 0] or [-2, -1, 1, 2]

    def build() -> tuple[str, str, str | None]:
        pool = [v for v in range(-span, span + 1) if v]
        roots = random.sample(pool, 2)
        a = random.choice(signed_leads)
        coefficient_b = -a * sum(roots)
        coefficient_c = a * roots[0] * roots[1]
        expression = format_polynomial_latex([a, coefficient_b, coefficient_c])
        prompt = rf"\text{{Write a quadratic function with zeros }} {roots[0]} \text{{ and }} {roots[1]} \text{{ and leading coefficient }} {a}."
        return prompt, "write polynomial from zeros", expression if keyed else None

    return _make_questions(topic, count, keyed, build)


def _polynomial_conjugate_writing(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    span = int(local.get("root_span", 4))
    imag_hi = max(1, min(5, span))

    def build() -> tuple[str, str, str | None]:
        real = random.randint(-span, span)
        imaginary = random.randint(1, imag_hi)
        b, c = -2 * real, real * real + imaginary * imaginary
        sign = "+" if real >= 0 else "-"
        prompt = rf"\text{{Write a monic quadratic with roots }} {real} {sign} {imaginary}i \text{{ and }} {real} {'-' if real >= 0 else '+'} {imaginary}i."
        return prompt, "conjugate-root polynomial", format_polynomial_latex([1, b, c]) if keyed else None

    return _make_questions(topic, count, keyed, build)


def _descartes_rule_of_signs(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    deg_lo = int(local.get("poly_theory_degree_min", 3))
    deg_hi = int(local.get("poly_theory_degree_max", 4))
    coef_lo = int(local.get("poly_theory_coef_min", -6))
    coef_hi = int(local.get("poly_theory_coef_max", 6))

    def changes(values: list[int]) -> int:
        return sum(left * right < 0 for left, right in zip(values, values[1:]))

    def build() -> tuple[str, str, str | None]:
        n_terms = random.randint(max(3, deg_lo), max(3, deg_hi)) + 1
        coefficients = [random_int_range(coef_lo, coef_hi, exclude={0}) for _ in range(n_terms)]
        positive = changes(coefficients)
        negative = changes(
            [
                value if (len(coefficients) - 1 - index) % 2 == 0 else -value
                for index, value in enumerate(coefficients)
            ]
        )
        expression = format_polynomial_latex(coefficients)
        pos_counts = ", ".join(str(k) for k in range(positive, -1, -2))
        neg_counts = ", ".join(str(k) for k in range(negative, -1, -2))
        answer = (
            rf"\text{{positive: }} {pos_counts}; "
            rf"\text{{negative: }} {neg_counts}"
            if keyed else None
        )
        return rf"\text{{Use Descartes' Rule of Signs for }} f(x)={expression}.", "Descartes signs", answer

    return _make_questions(topic, count, keyed, build)


def _polynomial_end_behavior(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    deg_lo = int(local.get("poly_theory_degree_min", 3))
    deg_hi = int(local.get("poly_theory_degree_max", 6))
    coef_lo = int(local.get("poly_theory_coef_min", -8))
    coef_hi = int(local.get("poly_theory_coef_max", 8))

    def build() -> tuple[str, str, str | None]:
        degree = random.randint(max(3, deg_lo), max(3, deg_hi))
        lead_pool = [v for v in range(coef_lo, coef_hi + 1) if abs(v) >= 2]
        leading = random.choice(lead_pool or [-3, -2, 2, 3])
        mid = random.randint(coef_lo, coef_hi)
        const = random.randint(coef_lo, coef_hi)
        # Sparse polynomial: leading, x^2, constant (zeros omitted by formatter).
        coeffs = [0] * (degree + 1)
        coeffs[0] = leading
        coeffs[degree - 2] = mid
        coeffs[degree] = const
        expression = format_polynomial_latex(coeffs)
        if leading > 0 and degree % 2 == 0:
            answer = r"\text{as }x\to\pm\infty,\ f(x)\to\infty"
        elif leading < 0 and degree % 2 == 0:
            answer = r"\text{as }x\to\pm\infty,\ f(x)\to-\infty"
        elif leading > 0:
            answer = r"x\to-\infty:f(x)\to-\infty;\quad x\to\infty:f(x)\to\infty"
        else:
            answer = r"x\to-\infty:f(x)\to\infty;\quad x\to\infty:f(x)\to-\infty"
        return rf"\text{{Describe the end behavior of }} f(x)={expression}.", "polynomial end behavior", answer if keyed else None

    return _make_questions(topic, count, keyed, build)


def _fundamental_theorem_algebra(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    deg_lo = int(local.get("poly_theory_degree_min", 3))
    deg_hi = max(deg_lo + 3, int(local.get("poly_theory_degree_max", 8)))
    try:
        d_val = float(settings.get("difficulty", 6.0))
    except (TypeError, ValueError):
        d_val = 6.0

    def build() -> tuple[str, str, str | None]:
        modes = ["poly_zeros", "conjugate", "nonreal_count"]
        if d_val >= 8.0:
            modes.append("min_degree")
        mode = random.choice(modes)
        if mode == "poly_zeros":
            degree = random.randint(max(2, deg_lo), max(5, deg_hi))
            lead = random_int_range(-5, 5, exclude={0})
            c1 = random_int_range(-7, 7, exclude={0})
            c0 = random_int_range(-9, 9, exclude={0})
            mid_exp = max(1, degree - 2)
            lead_str = "" if lead == 1 else ("-" if lead == -1 else str(lead))
            c1_str = f" + {c1}" if c1 > 0 else f" - {abs(c1)}"
            c0_str = f" + {c0}" if c0 > 0 else f" - {abs(c0)}"
            mid_term = f"{c1_str}x" if mid_exp == 1 else f"{c1_str}x^{{{mid_exp}}}"
            poly = f"{lead_str}x^{{{degree}}}{mid_term}{c0_str}"
            return (
                rf"\text{{By the Fundamental Theorem of Algebra, how many complex zeros (counting multiplicity) does }} f(x) = {poly} \text{{ have?}}",
                "number of complex zeros",
                str(degree) if keyed else None,
            )
        if mode == "conjugate":
            a = random_int_range(-6, 6, exclude={0})
            b = random.randint(1, 7)
            sign_given = random.choice(["+", "-"])
            sign_conj = "-" if sign_given == "+" else "+"
            b_tex = "i" if b == 1 else f"{b}i"
            given = f"{a} {sign_given} {b_tex}"
            conj = f"{a} {sign_conj} {b_tex}"
            return (
                rf"\text{{A polynomial with real coefficients has a zero at }} {given}.\ \text{{What other complex zero must it have?}}",
                "complex conjugate zero",
                conj if keyed else None,
            )
        if mode == "nonreal_count":
            nonreal = random.choice([2, 4])
            real_count = random.randint(1, max(3, deg_hi - nonreal))
            degree = real_count + nonreal
            return (
                rf"\text{{A degree-}}{degree}\text{{ polynomial with real coefficients has exactly }}{real_count}\text{{ real zeros (counting multiplicity). How many non-real complex zeros does it have?}}",
                "non-real complex zeros count",
                str(nonreal) if keyed else None,
            )
        # min_degree
        n_real = random.randint(1, 3)
        n_complex = random.choice([1, 2])
        reals = random.sample([-4, -3, -2, -1, 1, 2, 3, 4, 5], n_real)
        a1, b1 = random_int_range(-4, 4, exclude={0}), random.randint(1, 5)
        zeros = [str(r) for r in reals] + [f"{a1} + {'' if b1 == 1 else b1}i"]
        if n_complex == 2:
            b2 = random.randint(2, 6)
            zeros.append(f"{b2}i")
        min_deg = n_real + 2 * n_complex
        z_list = ",\\ ".join(zeros)
        return (
            rf"\text{{What is the minimum degree of a polynomial with real coefficients that has zeros }} {z_list}?",
            "minimum degree from zeros",
            str(min_deg) if keyed else None,
        )

    return _make_questions(topic, count, keyed, build, settings=settings)


def _rational_zero_root_theorem(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    lead_choices = list(local.get("leading_choices", (2, 3, 4, 5, 6)))
    const_choices = list(local.get("constant_choices", (2, 3, 4, 5, 6, 8, 9, 10)))
    coef_lo = int(local.get("poly_theory_coef_min", -8))
    coef_hi = int(local.get("poly_theory_coef_max", 8))

    def divisors(number: int) -> list[int]:
        return [factor for factor in range(1, abs(number) + 1) if number % factor == 0]

    def build() -> tuple[str, str, str | None]:
        leading = random.choice(lead_choices)
        constant = random.choice(const_choices)
        candidates = sorted({Fraction(p, q) for p in divisors(constant) for q in divisors(leading)})
        candidate_text = [str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}" for value in candidates]
        answer = rf"\pm\{{{', '.join(candidate_text)}\}}" if keyed else None
        poly = format_polynomial_latex(
            [leading, random.randint(coef_lo, coef_hi), random.randint(coef_lo, coef_hi), constant]
        )
        return rf"\text{{List all possible rational zeros of }} {poly}.", "rational zero candidates", answer

    return _make_questions(topic, count, keyed, build)


def _radical_domain_range(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_radical_domain_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_radical_domain_continuous_knobs(settings)
    coord_lo = int(local.get("coord_min", -6))
    coord_hi = int(local.get("coord_max", 6))
    coef_lo = int(local.get("coef_min", 1))
    coef_hi = int(local.get("coef_max", 3))
    allow_reflection = bool(local.get("allow_reflection", True))

    def build() -> tuple[str, str, str | None]:
        h = random.randint(min(coord_lo, coord_hi), max(coord_lo, coord_hi))
        k = random.randint(min(coord_lo, coord_hi), max(coord_lo, coord_hi))
        a_mag = random.randint(max(1, coef_lo), max(1, coef_hi))
        a = -a_mag if allow_reflection and random.random() < 0.4 else a_mag
        inner = f"x - {h}" if h >= 0 else f"x + {-h}"
        domain = rf"[{h}, \infty)"
        value = rf"[{k}, \infty)" if a > 0 else rf"(-\infty, {k}]"
        return rf"\text{{Find the domain and range of }} f(x)={a}\sqrt{{{inner}}} {k:+}.", "radical domain and range", (rf"\text{{Domain }}{domain};\ \text{{Range }}{value}" if keyed else None)

    return _make_questions(topic, count, keyed, build)


def _quadratic_system(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_systems_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_systems_continuous_knobs(settings)
    span = int(local.get("solution_coord_max", 4))

    def build() -> tuple[str, str, str | None]:
        pool = list(range(-span, span + 1))
        roots = random.sample(pool, 2)
        # x^2 = mx+b has prescribed intersections at the selected roots.
        intercept = roots[0] * roots[1]
        linear_constant = -intercept
        slope = sum(roots)
        prompt = (
            rf"\text{{Solve }} \begin{{cases}} y=x^2\\ "
            rf"y={format_linear_latex(slope, linear_constant)}\end{{cases}}"
        )
        answer = rf"({roots[0]}, {roots[0] ** 2}),\ ({roots[1]}, {roots[1] ** 2})" if keyed else None
        return prompt, "quadratic system", answer

    return _make_questions(topic, count, keyed, build)


def _points_three_dimensions(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_systems_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_systems_continuous_knobs(settings)
    span = int(local.get("solution_coord_max", 8))

    def build() -> tuple[str, str, str | None]:
        point = tuple(random.randint(-span, span) for _ in range(3))
        return rf"\text{{State the coordinates of point }} P \text{{ in three dimensions: }} P=({point[0]}, {point[1]}, {point[2]}).", "3D coordinates", rf"({point[0]}, {point[1]}, {point[2]})" if keyed else None

    return _make_questions(topic, count, keyed, build)


def _planes(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_systems_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_systems_continuous_knobs(settings)
    coef_span = int(local.get("max_coefficient_magnitude", 4))
    coord_span = int(local.get("solution_coord_max", 4))

    def build() -> tuple[str, str, str | None]:
        a, b, c = (random_int_range(-coef_span, coef_span, exclude={0}) for _ in range(3))
        x, y = random.randint(-coord_span, coord_span), random.randint(-coord_span, coord_span)
        z = random.randint(-coord_span, coord_span)
        d = a * x + b * y + c * z
        plane = join_algebra_terms(
            [
                format_monomial_latex(a, variable="x"),
                format_monomial_latex(b, variable="y"),
                format_monomial_latex(c, variable="z"),
            ]
        )
        return (
            rf"\text{{Does }} ({x}, {y}, {z}) \text{{ lie on the plane }} {plane}={d}\text{{?}}",
            "point on plane",
            r"\text{Yes}" if keyed else None,
        )

    return _make_questions(topic, count, keyed, build)


def _system_three_variables(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_systems_continuous_knobs

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    local = apply_systems_continuous_knobs(settings)
    coef_span = int(local.get("max_coefficient_magnitude", 4))
    coord_span = int(local.get("solution_coord_max", 5))

    def build() -> tuple[str, str, str | None]:
        x, y, z = (random.randint(-coord_span, coord_span) for _ in range(3))
        while True:
            a, b, c = (
                random_int_range(-coef_span, coef_span, exclude={0}),
                random_int_range(-coef_span, coef_span, exclude={0}),
                random_int_range(-coef_span, coef_span, exclude={0}),
            )
            determinant = (
                a * ((-c) * (-b) - a * a)
                - b * (b * (-b) - a * c)
                + c * (b * a - (-c) * c)
            )
            if determinant:
                break
        e, f, g = a * x + b * y + c * z, b * x - c * y + a * z, c * x + a * y - b * z
        eq1 = f"{join_algebra_terms([format_monomial_latex(a, variable='x'), format_monomial_latex(b, variable='y'), format_monomial_latex(c, variable='z')])}={e}"
        eq2 = f"{join_algebra_terms([format_monomial_latex(b, variable='x'), format_monomial_latex(-c, variable='y'), format_monomial_latex(a, variable='z')])}={f}"
        eq3 = f"{join_algebra_terms([format_monomial_latex(c, variable='x'), format_monomial_latex(a, variable='y'), format_monomial_latex(-b, variable='z')])}={g}"
        prompt = rf"\text{{Solve }} \begin{{cases}} {eq1}\\ {eq2}\\ {eq3}\end{{cases}}"
        return prompt, "three-variable system", rf"({x}, {y}, {z})" if keyed else None

    return _make_questions(topic, count, keyed, build)


def _angle_measure(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def _rad_latex(deg: int) -> str:
        f = Fraction(deg, 180)
        if f.numerator == 0:
            return "0"
        sign = "-" if f.numerator < 0 else ""
        n = abs(f.numerator)
        den = f.denominator
        num_s = r"\pi" if n == 1 else rf"{n}\pi"
        if den == 1:
            return f"{sign}{num_s}"
        return rf"{sign}\frac{{{num_s}}}{{{den}}}"

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            relation = random.choice(["complementary", "supplementary"])
            if relation == "complementary":
                measure = random.randint(10, 80)
                answer = 90 - measure
            else:
                measure = random.randint(15, 165)
                answer = 180 - measure
            return (
                rf"\text{{An angle measures }} {measure}^\circ\text{{. Find the measure of its {relation} angle.}}",
                f"{relation} angle",
                rf"{answer}^\circ" if keyed else None,
            )

        if d < 14.0:
            if random.choice([True, False]):
                deg = random.choice([30, 45, 60, 90, 120, 135, 150, 180, 210, 225, 240, 270, 300, 315, 330])
                prompt = rf"\text{{Convert }} {deg}^\circ \text{{ to radians.}}"
                return prompt, "degrees to radians", _rad_latex(deg) if keyed else None
            base = random.randint(15, 345)
            turns = random.choice([-2, -1, 1, 2])
            given = base + 360 * turns
            prompt = (
                rf"\text{{Find the coterminal angle between }} 0^\circ \text{{ and }} 360^\circ "
                rf"\text{{ for }} {given}^\circ."
            )
            return prompt, "coterminal angle", rf"{base}^\circ" if keyed else None

        # High D: reference angle (including negative / > 360 deg) or negative/large radian-to-degree conversion.
        mode = random.choice(["reference", "rad_to_deg"])
        if mode == "reference":
            quad_angle = random.choice(
                [115, 125, 140, 155, 205, 220, 235, 250, 290, 305, 320, 340]
            )
            turns = random.choice([-1, 0, 1])
            given = quad_angle + 360 * turns
            rem = given % 360
            if rem <= 90:
                ref = rem
            elif rem <= 180:
                ref = 180 - rem
            elif rem <= 270:
                ref = rem - 180
            else:
                ref = 360 - rem
            prompt = rf"\text{{Find the reference angle for }} {given}^\circ."
            return prompt, "reference angle", rf"{ref}^\circ" if keyed else None
        deg = random.choice([-330, -315, -240, -210, -150, -135, 390, 420, 450, 480, 510, 540])
        prompt = rf"\text{{Convert }} {_rad_latex(deg)} \text{{ radians to degrees.}}"
        return prompt, "radians to degrees", rf"{deg}^\circ" if keyed else None

    return _make_questions(topic, count, keyed, build)


def _degrees_minutes_seconds(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            degrees = random.randint(5, 85)
            minutes = random.choice([6, 12, 15, 18, 24, 30, 36, 42, 45, 48, 54])
            decimal = degrees + minutes / 60
            prompt = rf"\text{{Convert }} {degrees}^\circ {minutes}' \text{{ to decimal degrees.}}"
            return prompt, "DM to decimal degrees", f"{decimal:g}^\\circ" if keyed else None
        if d < 14.0:
            degrees = random.randint(1, 179)
            minutes = random.randint(1, 59)
            seconds = random.randint(1, 59)
            decimal = degrees + minutes / 60 + seconds / 3600
            prompt = rf"\text{{Convert }} {degrees}^\circ {minutes}' {seconds}'' \text{{ to decimal degrees. Round to the nearest thousandth.}}"
            return prompt, "DMS to decimal degrees", f"{decimal:.3f}^\\circ" if keyed else None
        # High D: reverse conversion — exact terminating decimal degrees to DMS.
        degrees = random.randint(10, 175)
        minutes = random.randrange(3, 58, 3)
        seconds = random.choice([9, 18, 27, 36, 45, 54])
        # minutes=3k -> 0.05k, seconds=9m -> 0.0025m => exact terminating <=4 decimals.
        total_sec = degrees * 3600 + minutes * 60 + seconds
        dec_val = Fraction(total_sec, 3600)
        dec_str = f"{float(dec_val):.4f}".rstrip("0").rstrip(".")
        prompt = rf"\text{{Convert }} {dec_str}^\circ \text{{ to degrees, minutes, and seconds.}}"
        ans = rf"{degrees}^\circ {minutes}' {seconds}''"
        return prompt, "decimal degrees to DMS", ans if keyed else None

    return _make_questions(topic, count, keyed, build)


def _graphing_trig_functions(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    from question_engine.settings.params import trig_graph_structure_from_continuous

    structure = trig_graph_structure_from_continuous(settings)
    if structure is not None:
        mode = structure["mode"]
        amp_max = max(1, int(structure["amp_max"]))
        period_max = max(1, int(structure["period_factor_max"]))
        allow_phase = bool(structure["allow_phase"])
        allow_reflection = bool(structure["allow_reflection"])
    else:
        tier = str(settings.get("difficulty_tier") or "medium").lower()
        if tier == "easy":
            mode = "parent"
        elif tier == "hard":
            mode = "transform"
        else:
            mode = "amplitude"
        amp_max = 4
        period_max = 3
        allow_phase = mode == "transform"
        allow_reflection = True

    questions: list[Question] = []
    for _ in range(count):
        fn = random.choice(["sin", "cos"])
        sign = random.choice([1, -1]) if allow_reflection else 1
        amp = 1
        b = 1  # period factor: period = 2π/b
        h = 0  # phase shift
        if mode == "amplitude":
            amp = random.randint(2, amp_max) if amp_max >= 2 else 2
        elif mode == "transform":
            amp = random.randint(2, amp_max) if amp_max >= 2 else 2
            b = random.randint(2, period_max) if period_max >= 2 else 2
            if allow_phase and random.random() < 0.5:
                h = random.choice([1, 2])  # shift by π/h style: write as (bx - π/k)

        if mode == "parent":
            core_latex = rf"\{fn} x"
            expr = f"{fn}(x)"
            period_tex = r"2\pi"
        elif mode == "amplitude":
            core_latex = rf"{amp}\{fn} x"
            expr = f"{amp}*{fn}(x)"
            period_tex = r"2\pi"
        elif h:
            phase = r"\pi" if h == 1 else rf"\frac{{\pi}}{{{h}}}"
            core_latex = rf"{amp}\{fn}\left({b}x-{phase}\right)"
            expr = f"{amp}*{fn}({b}*x - pi/{h})"
            period_tex = r"\pi" if b == 2 else (r"\frac{2\pi}{3}" if b == 3 else rf"\frac{{2\pi}}{{{b}}}")
        else:
            core_latex = rf"{amp}\{fn}\left({b}x\right)"
            expr = f"{amp}*{fn}({b}*x)"
            period_tex = r"\pi" if b == 2 else (r"\frac{2\pi}{3}" if b == 3 else rf"\frac{{2\pi}}{{{b}}}")

        if sign < 0:
            latex_fn = rf"-{core_latex}"
            expr = f"-({expr})"
            reflect = r",\ \text{reflection over the x-axis}"
        else:
            latex_fn = core_latex
            reflect = ""

        features = (
            rf"\text{{amplitude }}{amp},\ \text{{period }}{period_tex},"
            rf"\ \text{{midline }}y=0{reflect}"
        )

        meta: dict[str, Any] = {}
        if include_graph_metadata(settings):
            y_pad = float(max(amp + 1, 2))
            x_min, x_max, y_min, y_max = origin_centered_bounds(
                [(-6.5, -y_pad), (6.5, y_pad)],
                settings=settings,
                padding=0.5,
                min_half_range=4.0,
            )
            answer_gs = {
                "x_min": x_min,
                "x_max": x_max,
                "y_min": y_min,
                "y_max": y_max,
                "functions": [expr],
                "points": [],
                "show_grid": bool(settings.get("show_grid", True)),
                "show_points": False,
            }
            meta = question_metadata(
                graph_spec={
                    **answer_gs,
                    "functions": [],
                    "points": [],
                },
                answer_graph_spec=answer_gs,
                graph_role="blank",
            )
        questions.append(
            Question(
                id=str(uuid.uuid4()),
                topic=topic,
                prompt_latex=rf"\text{{Graph }} y={latex_fn}\text{{ over one period.}}",
                prompt_text=f"Graph y = {expr} over one period.",
                answer_latex=features if keyed else None,
                metadata=meta,
            )
        )
    return questions


def _inverse_exponential_logarithmic(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    from question_engine.settings.params import apply_inverse_exp_log_continuous_knobs

    local = apply_inverse_exp_log_continuous_knobs(settings)
    bases = tuple(local.get("inv_base_choices") or (2, 3, 5))
    shift_max = int(local.get("inv_shift_max", 4))

    def _shift_x(delta: int) -> str:
        if delta == 0:
            return "x"
        if delta > 0:
            return f"x + {delta}"
        return f"x - {abs(delta)}"

    def _shift_tail(delta: int) -> str:
        if delta == 0:
            return ""
        if delta > 0:
            return f" + {delta}"
        return f" - {abs(delta)}"

    def build() -> tuple[str, str, str | None]:
        base = random.choice(list(bases))
        h = random.randint(-shift_max, shift_max) if shift_max else 0
        k = random.randint(-shift_max, shift_max) if shift_max else 0
        if random.choice([True, False]):
            prompt = rf"\text{{Find the inverse of }} f(x)={base}^{{{_shift_x(h)}}}{_shift_tail(k)}."
            answer = rf"f^{{-1}}(x)=\log_{{{base}}}({_shift_x(-k)}){_shift_tail(-h)}"
        else:
            prompt = rf"\text{{Find the inverse of }} f(x)=\log_{{{base}}}({_shift_x(h)}){_shift_tail(k)}."
            answer = rf"f^{{-1}}(x)={base}^{{{_shift_x(-k)}}}{_shift_tail(-h)}"
        return prompt, "inverse exponential or logarithm", answer if keyed else None

    return _make_questions(topic, count, keyed, build, settings=settings)


GENERATORS: dict[str, Callable[[str, dict], list[Question]]] = {
    "quadratic_graph_vertex": _quadratic_graph_vertex,
    "quadratic_vertex_identify": _quadratic_vertex_identify,
    "quadratic_vertex_form_write": _quadratic_vertex_form_write,
    "quadratic_completing_square_vertex": _quadratic_completing_square_vertex,
    "quadratic_graph_inequality": _quadratic_graph_inequality,
    "complex_add_subtract": _complex_add_subtract,
    "complex_multiply": _complex_multiply,
    "complex_operations": _complex_operations,
    "complex_graph": _complex_graph,
    "complex_absolute_value": _complex_absolute_value,
    "conic_sections": _conic_sections,
    "matrix_add_subtract": _matrix_add_subtract,
    "matrix_scalar_multiply": _matrix_scalar_multiply,
    "matrix_operations": _matrix_operations,
    "matrix_inverse": _matrix_inverse,
    "matrix_cramers_rule": _matrix_cramers_rule,
    "matrix_transformation": _matrix_transformation,
    "inverse_function_basic": _inverse_function_basic,
    "function_evaluate": _function_evaluate,
    "function_operations": _function_operations,
    "polynomial_writing": _polynomial_writing,
    "polynomial_conjugate_writing": _polynomial_conjugate_writing,
    "descartes_rule_of_signs": _descartes_rule_of_signs,
    "polynomial_end_behavior": _polynomial_end_behavior,
    "fundamental_theorem_algebra": _fundamental_theorem_algebra,
    "rational_zero_root_theorem": _rational_zero_root_theorem,
    "radical_domain_range": _radical_domain_range,
    "quadratic_system": _quadratic_system,
    "points_three_dimensions": _points_three_dimensions,
    "planes": _planes,
    "system_three_variables": _system_three_variables,
    "angle_measure": _angle_measure,
    "degrees_minutes_seconds": _degrees_minutes_seconds,
    "graphing_trig_functions": _graphing_trig_functions,
    "inverse_exponential_logarithmic": _inverse_exponential_logarithmic,
}
