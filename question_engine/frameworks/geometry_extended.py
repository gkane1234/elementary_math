"""Additional geometry frameworks — angles, polygons, special triangles, circles."""

from __future__ import annotations

import math
import random
from typing import Any

from packages.polynomial_core import format_linear_latex, format_with_unit, unit_latex

from .base import QuestionFramework
from .geometry import (
    GeometryFramework,
    _ANGLE_LABELS,
    _TRIANGLE_LABELS,
    _angle_symbol,
    _area_side_bounds,
    _bounds,
    _diagram_enabled,
    _figure_metadata,
    _format_angle,
    _measurement_unit,
    _pythagorean_triple,
    _random_angle,
    _random_radius,
    _random_side,
    _sample_pair_for_half,
    _want_half_product_area,
)
from ..diagrams import (
    adjacent_angles_figure,
    angle_figure,
    circle_figure,
    complementary_angles_figure,
    kite_figure,
    parallel_lines_transversal_figure,
    parallelogram_figure,
    polygon_figure,
    rectangle_figure,
    rhombus_figure,
    right_triangle_figure,
    segment_figure,
    supplementary_angles_figure,
    trapezoid_figure,
    triangle_base_height_figure,
    triangle_figure,
    vertical_angles_figure,
)
from ..diagrams.builders import rendered_transversal_angle
from ..diagrams.primitives import AngleMark
from ..generators.utils import random_int_range


def _difficulty_tier(settings: dict) -> str:
    from .difficulty_budget import settings_difficulty_band

    return settings_difficulty_band(settings, default=8.0)


def _sample_trapezoid_dims(settings: dict) -> tuple[int, int, int]:
    """Bases + height with continuous half-area / base-gap effort."""
    from .difficulty_budget import settings_difficulty

    d = settings_difficulty(settings, default=8.0)
    want_half = _want_half_product_area(settings)
    lo, hi = _area_side_bounds(settings)
    for _ in range(100):
        b1 = random.randint(lo, hi)
        if d < 5:
            span = 2
            b2 = random.randint(max(lo, b1 - span), min(hi, b1 + span))
            if b2 == b1 and hi > lo:
                b2 = b1 + 1 if b1 < hi else b1 - 1
        elif d < 12:
            span = max(3, (hi - lo) // 2)
            b2 = random.randint(max(lo, b1 - span), min(hi, b1 + span))
        else:
            # Force a clear base gap (extra add-then-halve work).
            min_gap = max(3, int(2 + d / 5))
            candidates = [x for x in range(lo, hi + 1) if abs(x - b1) >= min_gap]
            if not candidates:
                candidates = list(range(lo, hi + 1))
            b2 = random.choice(candidates)
        h = random.randint(lo, hi)
        odd = ((b1 + b2) * h) % 2 == 1
        if odd == want_half:
            return b1, b2, h
    return random.randint(lo, hi), random.randint(lo, hi), random.randint(lo, hi)


def _coef_bound(settings: dict, default: int = 4) -> int:
    lo = abs(int(settings.get("coef_min", -default)))
    hi = abs(int(settings.get("coef_max", default)))
    return max(1, min(6, lo or default, hi or default))


def _linear_expr_for_value(value: int, x: int, coef_bound: int) -> tuple[int, int]:
    """Return ``(a, b)`` so ``a*x + b == value`` with small classroom coefficients."""
    candidates: list[tuple[int, int]] = []
    for a in range(1, coef_bound + 1):
        b = value - a * x
        if abs(b) <= 40:
            candidates.append((a, b))
        b_neg = value - (-a) * x
        if abs(b_neg) <= 40:
            candidates.append((-a, b_neg))
    if not candidates:
        a = random.randint(1, max(1, coef_bound))
        return a, value - a * x
    return random.choice(candidates)


def _expr_latex(a: int, b: int) -> str:
    return format_linear_latex(a, b, variable="x")


class AngleAdditionFramework(GeometryFramework):
    """Angle Addition Postulate: find a whole or part from a multi-ray figure."""

    def __init__(self) -> None:
        super().__init__(figure_type="composite")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.settings.params import (
            apply_geometry_continuous_knobs,
            geometry_angle_structure_from_continuous,
        )

        settings = apply_geometry_continuous_knobs(settings)
        symbol = _angle_symbol(settings)
        structure = geometry_angle_structure_from_continuous(settings)
        tier = _difficulty_tier(settings)

        if structure is not None:
            n = random.randint(structure["piece_min"], structure["piece_max"])
            mode_map = {
                "sum": "find_total",
                "subtract": "find_part",
                "sum_span": "find_span",
                "subtract_span": "find_span",
                "crowded_sum": "find_span",
            }
            mode = mode_map.get(random.choice(list(structure["modes"])), "find_total")
            cap = int(structure["total_cap"])
            hardish = structure["difficulty"] >= 10.0
        elif tier == "easy":
            n = 2
            mode = random.choice(["find_total", "find_part"])
            cap = 160
            hardish = False
        elif tier == "medium":
            n = random.choice([2, 3])
            mode = random.choice(["find_total", "find_part", "find_span"])
            cap = 165
            hardish = False
        else:
            n = random.choice([3, 4])
            mode = random.choice(["find_span", "find_part", "find_span", "find_total"])
            cap = 175
            hardish = True

        pieces: list[int] = []
        for _attempt in range(12):
            pieces = []
            remaining = random.randint(max(40, 20 * n), cap)
            ok = True
            for i in range(n - 1):
                left = n - i
                hi = remaining - 12 * (left - 1)
                if hi < 12:
                    ok = False
                    break
                pieces.append(
                    random.randint(12, max(12, min(hi, remaining // left + 15)))
                )
                remaining -= pieces[-1]
            if not ok:
                continue
            pieces.append(remaining)
            if pieces[-1] >= 12:
                break
        else:
            pieces = [20] * (n - 1) + [30]

        tip_count = n + 1
        labels = random.sample(_ANGLE_LABELS, tip_count + 1)
        vertex = labels[0]
        tips = labels[1:]

        if mode == "find_total":
            ask_start, ask_end = 0, n
            answer_val = sum(pieces)
            piece_marks = [f"{p}\u00b0" for p in pieces]
            span_marks = [(0, n, "?")]
            given_bits = [
                f"m\\angle {tips[i]}{vertex}{tips[i + 1]} = {pieces[i]}{symbol}"
                for i in range(n)
            ]
            prompt = (
                f"\\text{{In the diagram, }} "
                + "\\text{ and } ".join(given_bits)
                + f".\\ \\text{{Find }} m\\angle {tips[0]}{vertex}{tips[-1]}."
            )
        elif mode == "find_part":
            miss = random.randrange(n)
            ask_start, ask_end = miss, miss + 1
            answer_val = pieces[miss]
            piece_marks = [
                "?" if i == miss else f"{p}\u00b0" for i, p in enumerate(pieces)
            ]
            span_marks = [(0, n, f"{sum(pieces)}\u00b0")]
            labeled = [
                f"m\\angle {tips[i]}{vertex}{tips[i + 1]} = {pieces[i]}{symbol}"
                for i in range(n)
                if i != miss
            ]
            prompt = (
                f"\\text{{In the diagram, }} m\\angle {tips[0]}{vertex}{tips[-1]}"
                f" = {sum(pieces)}{symbol}"
            )
            if labeled:
                prompt += "\\text{ and } " + "\\text{, } ".join(labeled)
            prompt += (
                f".\\ \\text{{Find }} m\\angle {tips[miss]}{vertex}{tips[miss + 1]}."
            )
        else:
            max_start = n - 2
            ask_start = random.randint(0, max(0, max_start))
            ask_end = random.randint(ask_start + 2, n)
            answer_val = sum(pieces[ask_start:ask_end])
            piece_marks = [f"{p}\u00b0" for p in pieces]
            span_marks = [(ask_start, ask_end, "?")]
            if hardish and ask_end - ask_start < n and random.random() < 0.55:
                span_marks.append((0, n, f"{sum(pieces)}\u00b0"))
            prompt = (
                f"\\text{{Use the diagram to find }} "
                f"m\\angle {tips[ask_start]}{vertex}{tips[ask_end]}."
            )

        fig = adjacent_angles_figure(
            [float(p) for p in pieces],
            tip_labels=tips,
            vertex_label=vertex,
            piece_labels=piece_marks,
            span_marks=span_marks,
            kind="angle_addition",
        )
        answer = f"{answer_val}{symbol}"
        self._last = {
            "figure": fig,
            "labels": [tips[ask_start], vertex, tips[ask_end], *tips],
            "angle": answer_val,
            "pieces": pieces,
            "ask_span": (ask_start, ask_end),
            "mode": mode,
        }
        return prompt, "angle addition", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="composite",
            labels=last["labels"],
            dimensions={"angle_deg": float(last["angle"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class SegmentAdditionFramework(GeometryFramework):
    """Segment Addition Postulate."""

    def __init__(self) -> None:
        super().__init__(figure_type="composite")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from ..diagrams.figure_families import sample_figure_from_settings

        unit = _measurement_unit(settings)
        a_len = _random_side(settings)
        b_len = _random_side(settings)
        total = a_len + b_len
        p, q, r = random.sample(_ANGLE_LABELS, 3)
        # Diversity: number-line family params (tick density / range) vary with D.
        sample = sample_figure_from_settings("number_line", settings)
        if random.choice([True, False]):
            prompt = (
                f"\\text{{Point }} {q} \\text{{ is on }} \\overline{{{p}{r}}}.\\ "
                f"{p}{q} = {a_len}\\text{{ {unit}}} \\text{{ and }} "
                f"{q}{r} = {b_len}\\text{{ {unit}}}.\\ "
                f"\\text{{Find }} {p}{r}."
            )
            answer = f"{total}\\text{{ {unit}}}"
        else:
            prompt = (
                f"\\text{{Point }} {q} \\text{{ is on }} \\overline{{{p}{r}}}.\\ "
                f"{p}{r} = {total}\\text{{ {unit}}} \\text{{ and }} "
                f"{p}{q} = {a_len}\\text{{ {unit}}}.\\ "
                f"\\text{{Find }} {q}{r}."
            )
            answer = f"{b_len}\\text{{ {unit}}}"
        self._last = {
            "figure": segment_figure(float(total), labels=(p, r), unit=unit),
            "labels": [p, r],
            "length": total,
            "figure_sample": sample,
        }
        return prompt, "segment addition", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="composite",
            labels=last["labels"],
            dimensions={"length": float(last["length"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None and hasattr(sample, "to_metadata_extras"):
            # Keep segment SVG; attach family complexity metadata only.
            extras = sample.to_metadata_extras()
            extras.pop("diagram_svg", None)
            meta.update(extras)
            meta["figure_family"] = "number_line"
        return meta


class AngleRelationshipsFramework(GeometryFramework):
    """Complementary, supplementary, or vertical angles — from relationship diagrams."""

    def __init__(self) -> None:
        super().__init__(figure_type="composite")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty
        from ..diagrams.figure_families import sample_figure_from_settings

        symbol = _angle_symbol(settings)
        d = settings_difficulty(settings, default=6.0)
        kind = random.choice(["complementary", "supplementary", "vertical"])

        if d < 6.0:
            if kind == "complementary":
                sample = sample_figure_from_settings("complementary_angles", settings)
                angle = random.randrange(15, 76, 5)
                other = 90 - angle
                labels = tuple(random.sample(_ANGLE_LABELS, 4))
                fig = complementary_angles_figure(
                    float(angle),
                    labels=labels,
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                    reflect=bool(sample.params.get("reflect", False)),
                    unknown_on=str(sample.params.get("unknown_on", "second")),
                )
                prompt = (
                    f"\\text{{The diagram shows complementary angles. "
                    f"Find the measure of the unmarked angle.}}"
                )
                answer = f"{other}{symbol}"
                meta_labels = list(labels)
            elif kind == "supplementary":
                sample = sample_figure_from_settings("supplementary_angles", settings)
                angle = random.randrange(30, 151, 5)
                other = 180 - angle
                labels = tuple(random.sample(_ANGLE_LABELS, 4))
                fig = supplementary_angles_figure(
                    float(angle),
                    labels=labels,
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                    reflect=bool(sample.params.get("reflect", False)),
                )
                prompt = (
                    f"\\text{{The diagram shows supplementary angles on a straight line. "
                    f"Find the measure of the unmarked angle.}}"
                )
                answer = f"{other}{symbol}"
                meta_labels = list(labels)
            else:
                sample = sample_figure_from_settings("vertical_angles", settings)
                angle = random.choice([35, 40, 45, 50, 55, 65, 70, 110, 120, 130, 140])
                labels5 = tuple(random.sample(_ANGLE_LABELS, 5))
                fig = vertical_angles_figure(
                    float(angle),
                    labels=labels5,
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                )
                prompt = (
                    f"\\text{{The diagram shows vertical angles formed by intersecting lines. "
                    f"Find the measure of the unmarked angle.}}"
                )
                answer = f"{angle}{symbol}"
                meta_labels = list(labels5)
        elif d < 14.0:
            # Mid D: one-step algebraic angle relationships (ax + b or x + b).
            x_val = random.randint(6, 24)
            b = random.randint(4, 20)
            if kind == "complementary":
                sample = sample_figure_from_settings("complementary_angles", settings)
                a1 = x_val + b
                while a1 >= 78:
                    x_val = random.randint(6, 20)
                    b = random.randint(4, 18)
                    a1 = x_val + b
                a2 = 90 - a1
                labels = tuple(random.sample(_ANGLE_LABELS, 4))
                fig = complementary_angles_figure(
                    float(a2),
                    labels=labels,
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                )
                angle = a2
                prompt = (
                    f"\\text{{Two complementary angles measure }} (x + {b}){symbol} "
                    f"\\text{{ and }} {a2}{symbol}.\\ \\text{{Find }} x."
                )
                answer = str(x_val)
                meta_labels = list(labels)
            elif kind == "supplementary":
                sample = sample_figure_from_settings("supplementary_angles", settings)
                coef = random.choice([2, 3])
                x_val = random.randint(10, 35)
                b = random.randint(5, 25)
                a1 = coef * x_val + b
                while a1 >= 155:
                    x_val = random.randint(8, 25)
                    a1 = coef * x_val + b
                a2 = 180 - a1
                labels = tuple(random.sample(_ANGLE_LABELS, 4))
                fig = supplementary_angles_figure(
                    float(a2),
                    labels=labels,
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                )
                angle = a2
                prompt = (
                    f"\\text{{Two supplementary angles measure }} ({coef}x + {b}){symbol} "
                    f"\\text{{ and }} {a2}{symbol}.\\ \\text{{Find }} x."
                )
                answer = str(x_val)
                meta_labels = list(labels)
            else:
                sample = sample_figure_from_settings("vertical_angles", settings)
                coef = random.choice([2, 3, 4])
                x_val = random.randint(10, 30)
                b = random.randint(-15, 15)
                while b == 0:
                    b = random.randint(-15, 15)
                angle = coef * x_val + b
                while angle <= 20 or angle >= 160 or abs(angle - 90) < 8:
                    x_val = random.randint(10, 30)
                    angle = coef * x_val + b
                expr = f"{coef}x + {b}" if b > 0 else f"{coef}x - {abs(b)}"
                labels5 = tuple(random.sample(_ANGLE_LABELS, 5))
                fig = vertical_angles_figure(
                    float(angle),
                    labels=labels5,
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                )
                prompt = (
                    f"\\text{{Two vertical angles measure }} ({expr}){symbol} "
                    f"\\text{{ and }} {angle}{symbol}.\\ \\text{{Find }} x."
                )
                answer = str(x_val)
                meta_labels = list(labels5)
        else:
            # High D: two algebraic expressions (ax + b) and (cx + d), solve for x or angle measure.
            if kind == "complementary":
                sample = sample_figure_from_settings("complementary_angles", settings)
                a_c, c_c = random.choice([(2, 3), (3, 2), (2, 1), (4, 1), (3, 1)])
                x_val = random.randint(8, 16)
                b_c = random.randint(-10, 12)
                d_c = 90 - (a_c + c_c) * x_val - b_c
                a1 = a_c * x_val + b_c
                a2 = c_c * x_val + d_c
                while a1 <= 10 or a2 <= 10:
                    x_val = random.randint(8, 15)
                    b_c = random.randint(-5, 10)
                    d_c = 90 - (a_c + c_c) * x_val - b_c
                    a1 = a_c * x_val + b_c
                    a2 = c_c * x_val + d_c
                e1 = format_linear_latex(a_c, b_c)
                e2 = format_linear_latex(c_c, d_c)
                labels = tuple(random.sample(_ANGLE_LABELS, 4))
                fig = complementary_angles_figure(float(a1), labels=labels)
                angle = a1
                prompt = (
                    f"\\text{{Two complementary angles measure }} ({e1}){symbol} "
                    f"\\text{{ and }} ({e2}){symbol}.\\ \\text{{Find }} x."
                )
                answer = str(x_val)
                meta_labels = list(labels)
            elif kind == "supplementary":
                sample = sample_figure_from_settings("supplementary_angles", settings)
                a_c, c_c = random.choice([(2, 3), (3, 4), (4, 2), (5, 3), (3, 2)])
                x_val = random.randint(12, 24)
                b_c = random.randint(-15, 20)
                d_c = 180 - (a_c + c_c) * x_val - b_c
                a1 = a_c * x_val + b_c
                a2 = c_c * x_val + d_c
                while a1 <= 20 or a2 <= 20:
                    x_val = random.randint(12, 22)
                    b_c = random.randint(-10, 15)
                    d_c = 180 - (a_c + c_c) * x_val - b_c
                    a1 = a_c * x_val + b_c
                    a2 = c_c * x_val + d_c
                e1 = format_linear_latex(a_c, b_c)
                e2 = format_linear_latex(c_c, d_c)
                labels = tuple(random.sample(_ANGLE_LABELS, 4))
                fig = supplementary_angles_figure(float(a1), labels=labels)
                angle = a1
                prompt = (
                    f"\\text{{Two supplementary angles measure }} ({e1}){symbol} "
                    f"\\text{{ and }} ({e2}){symbol}.\\ \\text{{Find the measure of the first angle.}}"
                )
                answer = f"{a1}{symbol}"
                meta_labels = list(labels)
            else:
                sample = sample_figure_from_settings("vertical_angles", settings)
                a_c = random.choice([4, 5, 6])
                c_c = random.choice([2, 3])
                x_val = random.randint(10, 25)
                b_c = random.randint(-20, 20)
                angle = a_c * x_val + b_c
                while angle <= 25 or angle >= 155 or abs(angle - 90) < 8:
                    x_val = random.randint(10, 25)
                    b_c = random.randint(-20, 20)
                    angle = a_c * x_val + b_c
                d_c = angle - c_c * x_val
                e1 = format_linear_latex(a_c, b_c)
                e2 = format_linear_latex(c_c, d_c)
                labels5 = tuple(random.sample(_ANGLE_LABELS, 5))
                fig = vertical_angles_figure(float(angle), labels=labels5)
                prompt = (
                    f"\\text{{Two vertical angles measure }} ({e1}){symbol} "
                    f"\\text{{ and }} ({e2}){symbol}.\\ \\text{{Find the measure of each angle.}}"
                )
                answer = f"{angle}{symbol}"
                meta_labels = list(labels5)

        self._last = {
            "figure": fig,
            "labels": meta_labels,
            "angle": angle,
            "kind": kind,
            "figure_sample": sample,
        }
        return prompt, f"angle relationship {kind}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="composite",
            labels=last["labels"],
            dimensions={"angle_deg": float(last["angle"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None:
            meta.update(sample.to_metadata_extras())
        return meta


class AlgebraFindingAnglesFramework(GeometryFramework):
    """Algebra 1 angle relationships — no inverse trig.

    Easy: numeric complementary / supplementary / vertical / adjacent on a line.
    Medium: algebraic expressions for complementary or supplementary angles.
    Hard: triangle angle-sum (and multi-step) with algebraic expressions.
    """

    def __init__(self) -> None:
        super().__init__(figure_type="composite")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        tier = _difficulty_tier(settings)
        if tier == "easy":
            return self._build_easy(settings)
        if tier == "hard":
            return self._build_hard(settings)
        return self._build_medium(settings)

    def _build_easy(self, settings: dict) -> tuple[str, str, str | None]:
        symbol = _angle_symbol(settings)
        kind = random.choice(
            ["complementary", "supplementary", "vertical", "adjacent_line"]
        )
        vertex, p1, p2 = random.sample(_ANGLE_LABELS, 3)
        if kind == "complementary":
            angle = random.randint(15, 75)
            other = 90 - angle
            prompt = (
                f"\\text{{Two angles are complementary. One measures }} {angle}{symbol}."
                f"\\text{{ Find the measure of the other angle.}}"
            )
            answer = f"{other}{symbol}"
        elif kind == "supplementary":
            angle = random.randint(20, 160)
            other = 180 - angle
            prompt = (
                f"\\text{{Two angles are supplementary. One measures }} {angle}{symbol}."
                f"\\text{{ Find the measure of the other angle.}}"
            )
            answer = f"{other}{symbol}"
        elif kind == "vertical":
            angle = random.randint(20, 160)
            prompt = (
                f"\\text{{Vertical angles are congruent. If }} m\\angle {p1}{vertex}{p2}"
                f" = {angle}{symbol},\\text{{ find the measure of its vertical angle.}}"
            )
            answer = f"{angle}{symbol}"
        else:
            angle = random.randint(20, 160)
            other = 180 - angle
            prompt = (
                f"\\text{{Adjacent angles on a straight line are supplementary. "
                f"If one measures }} {angle}{symbol},"
                f"\\text{{ find the measure of the adjacent angle.}}"
            )
            answer = f"{other}{symbol}"
        self._last = {
            "figure": angle_figure(p1, vertex, p2, float(angle), show_measure=True),
            "labels": [p1, vertex, p2],
            "angle": angle,
            "figure_type": "composite",
        }
        return prompt, f"finding angles easy {kind}", answer

    def _build_medium(self, settings: dict) -> tuple[str, str, str | None]:
        symbol = _angle_symbol(settings)
        coef_bound = _coef_bound(settings, default=4)
        kind = random.choice(["complementary", "supplementary", "vertical"])
        ask = random.choice(["x", "measure"])
        x = random.randint(5, 25)
        vertex, p1, p2 = random.sample(_ANGLE_LABELS, 3)

        if kind == "vertical":
            measure = random.randint(25, 140)
            a1, b1 = _linear_expr_for_value(measure, x, coef_bound)
            a2, b2 = _linear_expr_for_value(measure, x, coef_bound)
            for _ in range(12):
                if (a1, b1) != (a2, b2):
                    break
                a2, b2 = _linear_expr_for_value(measure, x, coef_bound)
            e1, e2 = _expr_latex(a1, b1), _expr_latex(a2, b2)
            if ask == "x":
                prompt = (
                    f"\\text{{Vertical angles measure }} ({e1}){symbol}"
                    f"\\text{{ and }} ({e2}){symbol}."
                    f"\\text{{ Find }} x."
                )
                answer = str(x)
            else:
                prompt = (
                    f"\\text{{Vertical angles measure }} ({e1}){symbol}"
                    f"\\text{{ and }} ({e2}){symbol}."
                    f"\\text{{ Find the measure of each angle.}}"
                )
                answer = f"{measure}{symbol}"
            self._last = {
                "figure": angle_figure(p1, vertex, p2, float(measure), show_measure=False),
                "labels": [p1, vertex, p2],
                "angle": measure,
                "figure_type": "composite",
            }
            return prompt, "finding angles medium vertical", answer

        total = 90 if kind == "complementary" else 180
        lo, hi = (15, 75) if kind == "complementary" else (25, 155)
        m1 = random.randint(lo, hi)
        m2 = total - m1
        a1, b1 = _linear_expr_for_value(m1, x, coef_bound)
        a2, b2 = _linear_expr_for_value(m2, x, coef_bound)
        e1, e2 = _expr_latex(a1, b1), _expr_latex(a2, b2)
        relation = "complementary" if kind == "complementary" else "supplementary"
        if ask == "x":
            prompt = (
                f"\\text{{The angles }} ({e1}){symbol}\\text{{ and }} ({e2}){symbol}"
                f"\\text{{ are {relation}. Find }} x."
            )
            answer = str(x)
        else:
            which = random.choice([1, 2])
            target = m1 if which == 1 else m2
            prompt = (
                f"\\text{{The angles }} ({e1}){symbol}\\text{{ and }} ({e2}){symbol}"
                f"\\text{{ are {relation}. Find the measure of the "
                f"{'first' if which == 1 else 'second'} angle.}}"
            )
            answer = f"{target}{symbol}"
        self._last = {
            "figure": angle_figure(p1, vertex, p2, float(m1), show_measure=False),
            "labels": [p1, vertex, p2],
            "angle": m1,
            "figure_type": "composite",
        }
        return prompt, f"finding angles medium {kind}", answer

    def _build_hard(self, settings: dict) -> tuple[str, str, str | None]:
        symbol = _angle_symbol(settings)
        coef_bound = _coef_bound(settings, default=5)
        mode = random.choice(["triangle_algebra", "triangle_mixed", "multi_step"])
        labels = list(_TRIANGLE_LABELS)
        x = random.randint(5, 30)

        if mode == "multi_step":
            m1 = random.randint(20, 70)
            m2 = 90 - m1
            a1, b1 = _linear_expr_for_value(m1, x, coef_bound)
            a2, b2 = _linear_expr_for_value(m2, x, coef_bound)
            e1, e2 = _expr_latex(a1, b1), _expr_latex(a2, b2)
            ask_first = random.choice([True, False])
            ask_measure = m1 if ask_first else m2
            which = "first" if ask_first else "second"
            supplement = 180 - ask_measure
            prompt = (
                f"\\text{{Angles measuring }} ({e1}){symbol}\\text{{ and }} ({e2}){symbol}"
                f"\\text{{ are complementary. Find the measure of an angle that is "
                f"supplementary to the {which} angle.}}"
            )
            answer = f"{supplement}{symbol}"
            self._last = {
                "figure": angle_figure("A", "B", "C", float(ask_measure), show_measure=False),
                "labels": ["A", "B", "C"],
                "angle": ask_measure,
                "figure_type": "composite",
            }
            return prompt, "finding angles hard multi-step", answer

        a_ang = random.randint(20, 80)
        b_ang = random.randint(20, 80)
        while a_ang + b_ang >= 160:
            b_ang = random.randint(20, 80)
        c_ang = 180 - a_ang - b_ang
        angle_map = {"A": a_ang, "B": b_ang, "C": c_ang}
        angles = (a_ang, b_ang, c_ang)

        if mode == "triangle_mixed":
            known_label = random.choice(labels)
            alg_labels = [lab for lab in labels if lab != known_label]
            exprs: dict[str, str] = {}
            for lab in alg_labels:
                aa, bb = _linear_expr_for_value(angle_map[lab], x, coef_bound)
                exprs[lab] = _expr_latex(aa, bb)
            ask = random.choice(["x", "measure"])
            parts = [
                f"m\\angle {known_label} = {angle_map[known_label]}{symbol}",
            ]
            for lab in alg_labels:
                parts.append(f"m\\angle {lab} = ({exprs[lab]}){symbol}")
            random.shuffle(parts)
            if ask == "x":
                prompt = (
                    f"\\text{{In }} \\triangle {''.join(labels)},\\ "
                    f"{parts[0]},\\ {parts[1]},\\text{{ and }} {parts[2]}."
                    f"\\text{{ Find }} x."
                )
                answer = str(x)
            else:
                target = random.choice(alg_labels)
                prompt = (
                    f"\\text{{In }} \\triangle {''.join(labels)},\\ "
                    f"{parts[0]},\\ {parts[1]},\\text{{ and }} {parts[2]}."
                    f"\\text{{ Find }} m\\angle {target}."
                )
                answer = f"{angle_map[target]}{symbol}"
        else:
            exprs = {}
            for lab in labels:
                aa, bb = _linear_expr_for_value(angle_map[lab], x, coef_bound)
                exprs[lab] = _expr_latex(aa, bb)
            ask = random.choice(["x", "measure"])
            prompt = (
                f"\\text{{In }} \\triangle {''.join(labels)},\\ "
                f"m\\angle A = ({exprs['A']}){symbol},\\ "
                f"m\\angle B = ({exprs['B']}){symbol},\\text{{ and }} "
                f"m\\angle C = ({exprs['C']}){symbol}."
            )
            if ask == "x":
                prompt += f"\\text{{ Find }} x."
                answer = str(x)
            else:
                target = random.choice(labels)
                prompt += f"\\text{{ Find }} m\\angle {target}."
                answer = f"{angle_map[target]}{symbol}"

        self._last = {
            "figure": triangle_figure(labels, angles, missing=None),
            "labels": labels,
            "angle": c_ang,
            "figure_type": "triangle",
        }
        return prompt, f"finding angles hard {mode}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type=last.get("figure_type", "composite"),
            labels=last["labels"],
            dimensions={"angle_deg": float(last["angle"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class ExteriorAngleFramework(GeometryFramework):
    """Exterior Angle Theorem."""

    def __init__(self) -> None:
        super().__init__(figure_type="triangle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        symbol = _angle_symbol(settings)
        a, b = 50, 60
        for _ in range(40):
            cand_a = _random_angle(settings)
            cand_b = _random_angle(settings)
            if cand_a >= 10 and cand_b >= 10 and cand_a + cand_b <= 170:
                a, b = cand_a, cand_b
                break
        else:
            a = random.randint(20, 120)
            b = random.randint(15, min(145, 165 - a))
        exterior = a + b
        labels = list(_TRIANGLE_LABELS)
        prompt = (
            f"\\text{{In }} \\triangle {''.join(labels)},\\ "
            f"m\\angle {labels[0]} = {a}{symbol} \\text{{ and }} "
            f"m\\angle {labels[1]} = {b}{symbol}.\\ "
            f"\\text{{Find the exterior angle at }} {labels[2]}."
        )
        answer = f"{exterior}{symbol}"
        fig = triangle_figure(labels, (a, b, 180 - a - b), missing=labels[2])
        self._last = {"figure": fig, "labels": labels, "angles": (a, b, exterior)}
        return prompt, "exterior angle theorem", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={"exterior": float(last["angles"][2])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class ClassifyingTrianglesFramework(GeometryFramework):
    """Classify triangles by sides or angles."""

    def __init__(self) -> None:
        super().__init__(figure_type="triangle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty

        d = settings_difficulty(settings, default=6.0)
        labels = list(_TRIANGLE_LABELS)

        if d < 6.0:
            mode = random.choice(["sides", "angles"])
            if mode == "sides":
                kind = random.choice(["equilateral", "isosceles", "scalene"])
                if kind == "equilateral":
                    s = _random_side(settings)
                    sides = (s, s, s)
                    angles = (60, 60, 60)
                elif kind == "isosceles":
                    a = _random_side(settings)
                    b = _random_side(settings)
                    for _ in range(25):
                        if b != a and 2 * a > b:
                            break
                        b = _random_side(settings)
                    else:
                        b = a + 2 if 2 * a > a + 2 else max(1, a - 1)
                        if b == a:
                            b = a + 1
                    sides = (a, a, b)
                    angles = (70, 70, 40)
                else:
                    a, b, c = 5, 7, 9
                    for _ in range(40):
                        ca, cb, cc = _random_side(settings), _random_side(settings), _random_side(settings)
                        if len({ca, cb, cc}) == 3 and ca + cb > cc and ca + cc > cb and cb + cc > ca:
                            a, b, c = ca, cb, cc
                            break
                    sides = (a, b, c)
                    angles = (50, 60, 70)
                prompt = (
                    f"\\text{{Classify }} \\triangle {''.join(labels)} "
                    f"\\text{{ by its sides.}}"
                )
                answer = kind
                fig = triangle_figure(
                    labels,
                    angles,
                    side_labels={
                        f"{labels[1]}{labels[2]}": str(sides[0]),
                        f"{labels[0]}{labels[2]}": str(sides[1]),
                        f"{labels[0]}{labels[1]}": str(sides[2]),
                    },
                )
            else:
                kind = random.choice(["acute", "right", "obtuse"])
                if kind == "right":
                    angles = (90, 35, 55)
                elif kind == "obtuse":
                    angles = (120, 30, 30)
                else:
                    angles = (50, 60, 70)
                prompt = (
                    f"\\text{{Classify }} \\triangle {''.join(labels)} "
                    f"\\text{{ by its angles.}}"
                )
                answer = kind
                fig = triangle_figure(labels, angles)
            self._last = {"figure": fig, "labels": labels}
            return prompt, f"classify triangle {answer}", answer

        if d < 14.0:
            # Mid D: classify by BOTH angles and sides from given side lengths & angles.
            exact_cases = [
                ((6, 6, 6), (60, 60, 60), "acute equilateral", True),
                ((5, 5, 8), (37, 37, 106), "obtuse isosceles", False),
                ((7, 7, 4), (73, 73, 34), "acute isosceles", False),
                ((3, 4, 5), (37, 53, 90), "right scalene", False),
                ((5, 12, 13), (23, 67, 90), "right scalene", False),
                ((5, 7, 10), (28, 42, 110), "obtuse scalene", False),
                ((6, 7, 8), (47, 58, 75), "acute scalene", False),
            ]
            sides, angles, answer, is_exact = random.choice(exact_cases)
            ang_label = "and angles" if is_exact else "and approximate angles"
            prompt = (
                f"\\triangle {''.join(labels)} \\text{{ has side lengths }} "
                f"{sides[0]},\\ {sides[1]},\\ {sides[2]} \\text{{ {ang_label} }} "
                f"{angles[0]}^\\circ,\\ {angles[1]}^\\circ,\\ {angles[2]}^\\circ.\\ "
                f"\\text{{Classify it by both its angles and its sides.}}"
            )
            fig = triangle_figure(
                labels,
                angles,
                side_labels={
                    f"{labels[1]}{labels[2]}": str(sides[0]),
                    f"{labels[0]}{labels[2]}": str(sides[1]),
                    f"{labels[0]}{labels[1]}": str(sides[2]),
                },
            )
            self._last = {"figure": fig, "labels": labels}
            return prompt, f"classify triangle {answer}", answer

        # High D: Pythagorean converse (classify by angles from 3 side lengths) or find 3rd angle first.
        if random.choice([True, False]):
            side_cases = [
                ((5, 12, 13), (23, 67, 90), "right"),
                ((8, 15, 17), (28, 62, 90), "right"),
                ((6, 8, 9), (41, 61, 78), "acute"),
                ((7, 8, 10), (44, 53, 83), "acute"),
                ((5, 7, 10), (28, 42, 110), "obtuse"),
                ((6, 9, 13), (24, 38, 118), "obtuse"),
                ((7, 10, 14), (27, 41, 112), "obtuse"),
            ]
            sides, angles, answer = random.choice(side_cases)
            prompt = (
                f"\\text{{A triangle has side lengths }} {sides[0]},\\ {sides[1]},\\ {sides[2]}.\\ "
                f"\\text{{Classify the triangle as acute, right, or obtuse.}}"
            )
            fig = triangle_figure(
                labels,
                angles,
                show_angles=False,
                side_labels={
                    f"{labels[1]}{labels[2]}": str(sides[0]),
                    f"{labels[0]}{labels[2]}": str(sides[1]),
                    f"{labels[0]}{labels[1]}": str(sides[2]),
                },
            )
            self._last = {"figure": fig, "labels": labels}
            return prompt, f"classify triangle by converse {answer}", answer

        angle_cases = [
            (42, 48, 90, "right"),
            (35, 55, 90, "right"),
            (38, 44, 98, "obtuse"),
            (29, 36, 115, "obtuse"),
            (54, 62, 64, "acute"),
            (47, 58, 75, "acute"),
        ]
        a1, a2, a3, answer = random.choice(angle_cases)
        prompt = (
            f"\\text{{Two angles of }} \\triangle {''.join(labels)} \\text{{ measure }} "
            f"{a1}^\\circ \\text{{ and }} {a2}^\\circ.\\ "
            f"\\text{{Classify the triangle as acute, right, or obtuse.}}"
        )
        fig = triangle_figure(labels, (a1, a2, a3), missing=labels[2])
        self._last = {"figure": fig, "labels": labels}
        return prompt, f"classify triangle missing angle {answer}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class IsoscelesTriangleFramework(GeometryFramework):
    """Base angles of isosceles / equilateral triangles."""

    def __init__(self) -> None:
        super().__init__(figure_type="triangle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty

        symbol = _angle_symbol(settings)
        labels = list(_TRIANGLE_LABELS)
        d = settings_difficulty(settings, default=6.0)

        if d < 6.0:
            # Always even vertex_angle so base angle is an exact integer.
            vertex_angle = random.randrange(20, 102, 2)
            base = (180 - vertex_angle) // 2
            prompt = (
                f"\\triangle {''.join(labels)} \\text{{ is isosceles with }} "
                f"{labels[0]}{labels[1]} = {labels[0]}{labels[2]}.\\ "
                f"m\\angle {labels[0]} = {vertex_angle}{symbol}.\\ "
                f"\\text{{Find }} m\\angle {labels[1]}."
            )
            answer = f"{base}{symbol}"
            fig = triangle_figure(labels, (vertex_angle, base, base), missing=labels[1])
            self._last = {"figure": fig, "labels": labels}
            return prompt, "isosceles triangle", answer

        if d < 14.0:
            # Mid D: given a base angle, find the vertex angle (or exterior angle at base).
            base = random.randint(28, 78)
            vertex_angle = 180 - 2 * base
            if random.choice([True, False]):
                prompt = (
                    f"\\triangle {''.join(labels)} \\text{{ is isosceles with }} "
                    f"{labels[0]}{labels[1]} = {labels[0]}{labels[2]}.\\ "
                    f"m\\angle {labels[1]} = {base}{symbol}.\\ "
                    f"\\text{{Find the vertex angle }} m\\angle {labels[0]}."
                )
                answer = f"{vertex_angle}{symbol}"
                fig = triangle_figure(labels, (vertex_angle, base, base), missing=labels[0])
            else:
                ext = 180 - base
                prompt = (
                    f"\\triangle {''.join(labels)} \\text{{ is isosceles with }} "
                    f"{labels[0]}{labels[1]} = {labels[0]}{labels[2]}.\\ "
                    f"\\text{{The exterior angle at }} {labels[2]} \\text{{ measures }} {ext}{symbol}.\\ "
                    f"\\text{{Find }} m\\angle {labels[0]}."
                )
                answer = f"{vertex_angle}{symbol}"
                fig = triangle_figure(labels, (vertex_angle, base, base), missing=labels[0])
            self._last = {"figure": fig, "labels": labels}
            return prompt, "isosceles vertex angle", answer

        # High D: algebraic isosceles (legs or base/vertex angles).
        if random.choice([True, False]):
            x_val = random.randint(4, 15)
            a_c = random.choice([3, 4, 5])
            c_c = random.choice([1, 2])
            b_c = random.randint(-8, 12)
            leg = a_c * x_val + b_c
            while leg <= 4:
                b_c = random.randint(2, 12)
                leg = a_c * x_val + b_c
            d_c = leg - c_c * x_val
            e1 = format_linear_latex(a_c, b_c)
            e2 = format_linear_latex(c_c, d_c)
            prompt = (
                f"\\triangle {''.join(labels)} \\text{{ is isosceles with }} "
                f"{labels[0]}{labels[1]} = {labels[0]}{labels[2]}.\\ "
                f"\\text{{If }} {labels[0]}{labels[1]} = {e1} \\text{{ and }} "
                f"{labels[0]}{labels[2]} = {e2},\\ \\text{{find }} {labels[0]}{labels[1]}."
            )
            answer = str(leg)
            fig = triangle_figure(labels, (50, 65, 65))
            self._last = {"figure": fig, "labels": labels}
            return prompt, "isosceles algebraic legs", answer

        vertex_angle = random.randrange(24, 112, 4)
        base = (180 - vertex_angle) // 2
        coef = random.choice([2, 3, 4])
        x_val = random.randint(6, 20)
        b_c = base - coef * x_val
        expr = format_linear_latex(coef, b_c)
        prompt = (
            f"\\triangle {''.join(labels)} \\text{{ is isosceles with }} "
            f"{labels[0]}{labels[1]} = {labels[0]}{labels[2]}.\\ "
            f"\\text{{If }} m\\angle {labels[0]} = {vertex_angle}{symbol} \\text{{ and }} "
            f"m\\angle {labels[1]} = ({expr}){symbol},\\ \\text{{find }} x."
        )
        answer = str(x_val)
        fig = triangle_figure(labels, (vertex_angle, base, base), missing=labels[1])
        self._last = {"figure": fig, "labels": labels}
        return prompt, "isosceles algebraic angle", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


def _labeled_diagram_degree(fig: Any) -> int | None:
    """First numeric degree printed on an angle mark, if any."""
    if fig is None:
        return None
    for el in getattr(fig, "elements", ()):
        if not isinstance(el, AngleMark) or not isinstance(el.label, str):
            continue
        if el.label.endswith("°") and el.label[:-1].lstrip("-").isdigit():
            return int(el.label[:-1])
    return None


class ParallelTransversalFramework(GeometryFramework):
    """Parallel lines cut by a transversal — find an angle."""

    def __init__(self) -> None:
        super().__init__(figure_type="composite")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from ..diagrams.figure_families import sample_figure_from_settings

        symbol = _angle_symbol(settings)
        sample = sample_figure_from_settings("parallel_transversal", settings, build=True)
        raw = float(sample.params.get("angle_deg", random.randint(35, 145)))
        # The sentence must name the measure that is drawn, not the pre-clamp sample.
        angle = rendered_transversal_angle(raw)
        relation = str(sample.params.get("relation", "corresponding"))
        reflect = bool(sample.params.get("reflect", False))
        fig = sample.figure
        labeled = _labeled_diagram_degree(fig)
        if fig is None or labeled != angle:
            fig = parallel_lines_transversal_figure(
                float(angle),
                show_measure=True,
                relation=relation,
                reflect=reflect,
            )
            labeled = _labeled_diagram_degree(fig)
            sample.figure = fig
            if isinstance(sample.diagram_spec, dict) and hasattr(fig, "to_diagram_spec"):
                sample.diagram_spec = {**sample.diagram_spec, **fig.to_diagram_spec()}
        if labeled is not None:
            angle = labeled
        sample.params["angle_deg"] = float(angle)
        if isinstance(sample.diagram_spec, dict):
            sample.diagram_spec["angle_deg"] = float(angle)
        if relation == "same-side interior":
            answer_val = 180 - angle
        else:
            answer_val = angle
        prompt = (
            f"\\text{{Two parallel lines are cut by a transversal. "
            f"One angle measures }} {angle}{symbol}.\\ "
            f"\\text{{Find the {relation} angle.}}"
        )
        answer = f"{answer_val}{symbol}"
        self._last = {
            "figure": fig,
            "angle": angle,
            "figure_sample": sample,
        }
        return prompt, f"parallel transversal {relation}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="composite",
            labels=["P"],
            dimensions={"angle_deg": float(last["angle"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None and hasattr(sample, "to_metadata_extras"):
            meta.update(sample.to_metadata_extras())
        return meta


class TriangleInequalityFramework(GeometryFramework):
    """Determine whether three lengths form a triangle."""

    def __init__(self) -> None:
        super().__init__(figure_type="triangle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        a = _random_side(settings)
        b = _random_side(settings)
        if random.choice([True, False]):
            c = random.randint(1, a + b - 1)
            forms = True
        else:
            c = a + b + random.randint(1, 5)
            forms = False
        prompt = (
            f"\\text{{Can sides of lengths }} {a},\\ {b},\\ \\text{{ and }} {c} "
            f"\\text{{ form a triangle?}}"
        )
        answer = "yes" if forms else "no"
        labels = list(_TRIANGLE_LABELS)
        fig = triangle_figure(labels, (50, 60, 70)) if forms else None
        self._last = {"figure": fig, "labels": labels, "forms": forms}
        return prompt, "triangle inequality", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last or not last.get("forms"):
            return {}
        return _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class SpecialRightTriangleFramework(GeometryFramework):
    """45-45-90 and 30-60-90 triangles."""

    def __init__(self) -> None:
        super().__init__(figure_type="triangle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        unit = _measurement_unit(settings)
        labels = list(_TRIANGLE_LABELS)
        kind = random.choice(["45-45-90", "30-60-90"])
        if kind == "45-45-90":
            leg = _random_side(settings)
            prompt = (
                f"\\text{{In a }} 45^\\circ\\text{{-}}45^\\circ\\text{{-}}90^\\circ "
                f"\\text{{ triangle, a leg is }} {leg}\\text{{ {unit}}}.\\ "
                f"\\text{{Find the hypotenuse.}}"
            )
            answer = f"{leg}\\sqrt{{2}}\\text{{ {unit}}}"
            fig = right_triangle_figure(
                float(leg),
                float(leg),
                labels=(labels[0], labels[1], labels[2]),
                side_labels={
                    f"{labels[1]}{labels[2]}": f"{leg} {unit}",
                    f"{labels[0]}{labels[2]}": f"{leg} {unit}",
                    f"{labels[0]}{labels[1]}": "?",
                },
            )
        else:
            short = _random_side(settings)
            prompt = (
                f"\\text{{In a }} 30^\\circ\\text{{-}}60^\\circ\\text{{-}}90^\\circ "
                f"\\text{{ triangle, the shorter leg is }} {short}\\text{{ {unit}}}.\\ "
                f"\\text{{Find the hypotenuse.}}"
            )
            answer = f"{2 * short}\\text{{ {unit}}}"
            fig = right_triangle_figure(
                float(short),
                float(short) * 1.7,
                labels=(labels[0], labels[1], labels[2]),
                side_labels={
                    f"{labels[1]}{labels[2]}": f"{short} {unit}",
                    f"{labels[0]}{labels[1]}": "?",
                },
                angle_labels={labels[0]: "30°", labels[1]: "60°"},
            )
        self._last = {"figure": fig, "labels": labels}
        return prompt, f"special right {kind}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class PolygonInteriorAngleFramework(GeometryFramework):
    """Sum of interior angles or one angle of a regular polygon."""

    def __init__(self) -> None:
        super().__init__(figure_type="composite")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty

        symbol = _angle_symbol(settings)
        d = settings_difficulty(settings, default=6.0)
        if d < 6.0:
            n = random.choice([3, 4, 5, 6])
            total = (n - 2) * 180
            prompt = (
                f"\\text{{Find the sum of the interior angles of a }} "
                f"{n}\\text{{-gon.}}"
            )
            answer = f"{total}{symbol}"
            self._last = {"n": n}
            return prompt, f"polygon interior sum n={n}", answer

        if d < 14.0:
            n = random.choice([5, 6, 8, 9, 10, 12, 15])
            total = (n - 2) * 180
            if random.choice([True, False]):
                each = total // n
                prompt = (
                    f"\\text{{Find the measure of one interior angle of a regular }} "
                    f"{n}\\text{{-gon.}}"
                )
                answer = f"{each}{symbol}"
                label = f"polygon one interior n={n}"
            else:
                ext = 360 // n
                prompt = (
                    f"\\text{{Find the measure of one exterior angle of a regular }} "
                    f"{n}\\text{{-gon.}}"
                )
                answer = f"{ext}{symbol}"
                label = f"polygon one exterior n={n}"
            self._last = {"n": n}
            return prompt, label, answer

        # High D: inverse problem — find the number of sides n from interior sum or one regular angle.
        n = random.choice([8, 9, 10, 12, 15, 18, 20, 24])
        if random.choice([True, False]):
            each = ((n - 2) * 180) // n
            prompt = (
                f"\\text{{Each interior angle of a regular polygon measures }} {each}{symbol}.\\ "
                f"\\text{{How many sides does the polygon have?}}"
            )
            label = f"polygon find n from interior {each}"
        else:
            total = (n - 2) * 180
            prompt = (
                f"\\text{{The sum of the interior angles of a convex polygon is }} {total}{symbol}.\\ "
                f"\\text{{How many sides does the polygon have?}}"
            )
            label = f"polygon find n from sum {total}"
        self._last = {"n": n}
        return prompt, label, str(n)

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        return {}


class ParallelogramAreaFramework(GeometryFramework):
    """Area of a parallelogram.

    Continuous effort: side bounds from D; ``understanding`` topics shift toward
    missing base/height given area (formula inversion), not just larger sides.
    """

    def __init__(self) -> None:
        super().__init__(figure_type="parallelogram")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty

        unit = _measurement_unit(settings)
        topic = str(settings.get("_topic_id") or "")
        understanding = "understanding" in topic or str(
            settings.get("area_task") or ""
        ) in {"understand_formula", "missing_dimension"}
        d = settings_difficulty(settings, default=0.0)
        base, height = _sample_pair_for_half(settings)
        area = base * height

        # Understanding leaf: mid/high D asks for missing dimension via A=bh.
        missing_p = 0.0
        if understanding:
            if d < 5:
                missing_p = 0.15
            elif d < 12:
                missing_p = 0.45
            elif d < 18:
                missing_p = 0.7
            else:
                missing_p = 0.9
        find_missing = understanding and random.random() < missing_p

        if find_missing:
            if random.random() < 0.5:
                prompt = (
                    f"\\text{{A parallelogram has area }} {area}\\text{{ {unit}}}^2"
                    f"\\text{{ and base }} {base}\\text{{ {unit}. "
                    f"Find the height.}}"
                )
                answer = f"{height}\\text{{ {unit}}}"
                tag = f"parallelogram missing height A={area} b={base}"
                mode = "missing_height"
            else:
                prompt = (
                    f"\\text{{A parallelogram has area }} {area}\\text{{ {unit}}}^2"
                    f"\\text{{ and height }} {height}\\text{{ {unit}. "
                    f"Find the base.}}"
                )
                answer = f"{base}\\text{{ {unit}}}"
                tag = f"parallelogram missing base A={area} h={height}"
                mode = "missing_base"
        else:
            prompt = "\\text{Find the area of the parallelogram.}"
            answer = f"{area}\\text{{ {unit}}}^2"
            tag = f"parallelogram area {base}x{height}"
            mode = "find_area"

        self._last = {
            "figure": parallelogram_figure(float(base), float(height), unit=unit),
            "base": base,
            "height": height,
            "mode": mode,
            "area": area,
        }
        return prompt, tag, answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="parallelogram",
            labels=["A", "B", "C", "D"],
            dimensions={
                "base": float(last["base"]),
                "height": float(last["height"]),
                "mode": last.get("mode", "find_area"),
            },
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class TrapezoidAreaFramework(GeometryFramework):
    """Area of a trapezoid."""

    def __init__(self) -> None:
        super().__init__(figure_type="trapezoid")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.form_mix import form_slot

        unit = _measurement_unit(settings)
        b1, b2, h = _sample_trapezoid_dims(settings)
        area = (b1 + b2) * h / 2
        slot = form_slot(settings, 3)
        if slot == 1:
            prompt = (
                f"\\text{{A trapezoid has bases }} {b1}\\text{{ {unit} and }} {b2}"
                f"\\text{{ {unit}, and area }} {area:g}\\text{{ {unit}}}^2. "
                f"\\text{{Find the height.}}"
            )
            answer = f"{h:g}\\text{{ {unit}}}"
            figure = trapezoid_figure(
                float(b1), float(b2), float(h), unit=unit, show_dimensions=False
            )
            tag = f"trapezoid missing height A={area:g}"
        elif slot == 2:
            prompt = (
                f"\\text{{A trapezoid has area }} {area:g}\\text{{ {unit}}}^2, "
                f"\\text{{one base }} {b1}\\text{{ {unit}, and height }} {h}"
                f"\\text{{ {unit}. Find the other base.}}"
            )
            answer = f"{b2:g}\\text{{ {unit}}}"
            figure = trapezoid_figure(
                float(b1), float(b2), float(h), unit=unit, show_dimensions=False
            )
            tag = f"trapezoid missing base A={area:g}"
        else:
            prompt = "\\text{Find the area of the trapezoid.}"
            answer = f"{area:g}\\text{{ {unit}}}^2"
            figure = trapezoid_figure(float(b1), float(b2), float(h), unit=unit)
            tag = f"trapezoid area b1={b1} b2={b2} h={h}"
        self._last = {
            "figure": figure,
            "b1": b1,
            "b2": b2,
            "h": h,
        }
        return prompt, tag, answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="trapezoid",
            labels=["A", "B", "C", "D"],
            dimensions={
                "base1": float(last["b1"]),
                "base2": float(last["b2"]),
                "height": float(last["h"]),
            },
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class KiteAreaFramework(GeometryFramework):
    """Area of a kite from diagonals."""

    def __init__(self) -> None:
        super().__init__(figure_type="composite")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        unit = _measurement_unit(settings)
        d1, d2 = _sample_pair_for_half(settings)
        area = d1 * d2 / 2
        prompt = "\\text{Find the area of the kite.}"
        answer = f"{area:g}\\text{{ {unit}}}^2"
        self._last = {
            "figure": kite_figure(float(d1), float(d2), unit=unit),
            "d1": d1,
            "d2": d2,
        }
        return prompt, f"kite area d1={d1} d2={d2}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="composite",
            labels=["A", "B", "C", "D"],
            dimensions={"d1": float(last["d1"]), "d2": float(last["d2"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class RhombusAreaFramework(GeometryFramework):
    """Area of a rhombus via base×height (low D) or diagonals (higher D)."""

    def __init__(self) -> None:
        super().__init__(figure_type="parallelogram")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.settings.params import apply_geometry_continuous_knobs
        from .difficulty_budget import settings_difficulty

        local = apply_geometry_continuous_knobs(settings)
        unit = _measurement_unit(local)
        d = settings_difficulty(local, default=8.0)
        use_diagonals = d >= 8.0 and (d >= 14.0 or random.random() < min(0.7, (d - 8.0) / 10.0))

        if use_diagonals:
            d1, d2 = _sample_pair_for_half(local)
            # Prefer even product so area is a clean half-integer or int.
            area = d1 * d2 / 2
            prompt = (
                rf"\text{{A rhombus has diagonals of length }}{d1}\text{{ {unit}}}"
                rf"\text{{ and }}{d2}\text{{ {unit}. Find the area.}}"
            )
            answer = f"{area:g}\\text{{ {unit}}}^2"
            # Diagram still uses side/height approximation from diagonal halves.
            half1, half2 = d1 / 2.0, d2 / 2.0
            side = max(1.0, (half1 * half1 + half2 * half2) ** 0.5)
            height = max(1.0, min(side - 0.1, (d1 * d2) / (2.0 * side)))
            self._last = {
                "figure": rhombus_figure(float(side), float(height), unit=unit),
                "mode": "diagonals",
                "d1": d1,
                "d2": d2,
            }
            return prompt, f"rhombus area d1={d1} d2={d2}", answer

        side, height = _sample_pair_for_half(local)
        if height >= side:
            height = max(1, side - 1)
        area = side * height
        prompt = "\\text{Find the area of the rhombus.}"
        answer = f"{area}\\text{{ {unit}}}^2"
        self._last = {
            "figure": rhombus_figure(float(side), float(height), unit=unit),
            "mode": "base_height",
            "side": side,
            "height": height,
        }
        return prompt, f"rhombus area s={side} h={height}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        dims: dict[str, Any] = {"mode": last.get("mode", "base_height")}
        if last.get("mode") == "diagonals":
            dims["d1"] = float(last["d1"])
            dims["d2"] = float(last["d2"])
        else:
            dims["side"] = float(last["side"])
            dims["height"] = float(last["height"])
        return _figure_metadata(
            settings,
            figure_type="parallelogram",
            labels=["A", "B", "C", "D"],
            dimensions=dims,
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class PlaneFiguresAreaFramework(GeometryFramework):
    """Weighted mix of plane-figure area prompts (triangle and/or quads).

    Thin catalog wiring for ``geo_triangles_and_quadrilaterals_area`` and
    ``geo_quadrilateral_area`` — reuses existing figure builders rather than
    new formula families.
    """

    def __init__(self, *, include_triangle: bool = True) -> None:
        super().__init__(figure_type="composite")
        self.include_triangle = include_triangle
        self._last: dict[str, Any] = {}

    def _shape_menu(self, settings: dict) -> list[str]:
        tier = _difficulty_tier(settings)
        quads_easy = ["square", "rectangle", "parallelogram"]
        quads_rich = quads_easy + ["rhombus", "trapezoid", "kite"]
        if self.include_triangle:
            # Weight triangle so mixed worksheets stay ~1/3 triangles.
            if tier == "easy":
                return ["triangle", "triangle"] + quads_easy
            return ["triangle", "triangle", "triangle"] + quads_rich
        if tier == "easy":
            return list(quads_easy)
        return list(quads_rich)

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        unit = _measurement_unit(settings)
        kind = random.choice(self._shape_menu(settings))

        if kind == "triangle":
            from ..diagrams.figure_families import sample_figure_from_settings

            base, height = _sample_pair_for_half(settings)
            area = base * height / 2
            sample = sample_figure_from_settings("triangle_area", settings)
            layout = str(sample.params.get("layout") or "right")
            fig = triangle_base_height_figure(
                float(base),
                float(height),
                layout=layout,  # type: ignore[arg-type]
                unit=unit,
                kind="triangle_area",
                foot_fraction=sample.params.get("foot_fraction"),
            )
            self._last = {
                "figure": fig,
                "figure_type": "triangle",
                "labels": ["A", "B", "C"],
                "figure_sample": sample,
                "dims": {"base": base, "height": height, "layout": layout},
            }
            return (
                r"\text{Find the area of the triangle.}",
                f"triangle area b={base} h={height}",
                f"{area:g}\\text{{ {unit}}}^2",
            )

        if kind == "square":
            side, _ = _sample_pair_for_half(settings)
            area = side * side
            fig = rectangle_figure(float(side), float(side), unit=unit, kind="square")
            self._last = {
                "figure": fig,
                "figure_type": "square",
                "labels": ["A", "B", "C", "D"],
                "dims": {"side": side},
            }
            return (
                r"\text{Find the area of the square.}",
                f"square area s={side}",
                f"{area}\\text{{ {unit}}}^2",
            )

        if kind == "rectangle":
            width, height = _sample_pair_for_half(settings)
            while width == height:
                width, height = _sample_pair_for_half(settings)
            area = width * height
            fig = rectangle_figure(float(width), float(height), unit=unit)
            self._last = {
                "figure": fig,
                "figure_type": "rectangle",
                "labels": ["A", "B", "C", "D"],
                "dims": {"width": width, "height": height},
            }
            return (
                r"\text{Find the area of the rectangle.}",
                f"rectangle area {width}x{height}",
                f"{area}\\text{{ {unit}}}^2",
            )

        if kind == "parallelogram":
            from ..diagrams.figure_families import sample_figure_from_settings

            base, height = _sample_pair_for_half(settings)
            area = base * height
            sample = sample_figure_from_settings("parallelogram", settings)
            fig = parallelogram_figure(
                float(base),
                float(height),
                unit=unit,
                skew_ratio=float(sample.params.get("skew_ratio", 0.35)),
            )
            self._last = {
                "figure": fig,
                "figure_type": "parallelogram",
                "labels": ["A", "B", "C", "D"],
                "figure_sample": sample,
                "dims": {"base": base, "height": height},
            }
            return (
                r"\text{Find the area of the parallelogram.}",
                f"parallelogram area {base}x{height}",
                f"{area}\\text{{ {unit}}}^2",
            )

        if kind == "rhombus":
            side, height = _sample_pair_for_half(settings)
            if height >= side:
                height = max(1, side - 1)
            area = side * height
            fig = rhombus_figure(float(side), float(height), unit=unit)
            self._last = {
                "figure": fig,
                "figure_type": "rhombus",
                "labels": ["A", "B", "C", "D"],
                "dims": {"side": side, "height": height},
            }
            return (
                r"\text{Find the area of the rhombus.}",
                f"rhombus area s={side} h={height}",
                f"{area}\\text{{ {unit}}}^2",
            )

        if kind == "trapezoid":
            from ..diagrams.figure_families import sample_figure_from_settings

            b1, b2, h = _sample_trapezoid_dims(settings)
            area = (b1 + b2) * h / 2
            sample = sample_figure_from_settings("trapezoid", settings)
            fig = trapezoid_figure(float(b1), float(b2), float(h), unit=unit)
            self._last = {
                "figure": fig,
                "figure_type": "trapezoid",
                "labels": ["A", "B", "C", "D"],
                "figure_sample": sample,
                "dims": {"base1": b1, "base2": b2, "height": h},
            }
            return (
                r"\text{Find the area of the trapezoid.}",
                f"trapezoid area b1={b1} b2={b2} h={h}",
                f"{area:g}\\text{{ {unit}}}^2",
            )

        # kite
        d1, d2 = _sample_pair_for_half(settings)
        area = d1 * d2 / 2
        fig = kite_figure(float(d1), float(d2), unit=unit)
        self._last = {
            "figure": fig,
            "figure_type": "kite",
            "labels": ["A", "B", "C", "D"],
            "dims": {"d1": d1, "d2": d2},
        }
        return (
            r"\text{Find the area of the kite.}",
            f"kite area d1={d1} d2={d2}",
            f"{area:g}\\text{{ {unit}}}^2",
        )

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type=str(last.get("figure_type") or "composite"),
            labels=list(last.get("labels") or []),
            dimensions={k: float(v) if isinstance(v, (int, float)) else v for k, v in (last.get("dims") or {}).items()},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None:
            meta.update(sample.to_metadata_extras())
        return meta


class CentralArcAngleFramework(GeometryFramework):
    """Central angle, minor/major arcs, and algebraic arc equations."""

    def __init__(self) -> None:
        super().__init__(figure_type="circle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty
        from ..diagrams import circle_figure

        symbol = _angle_symbol(settings)
        d = settings_difficulty(settings, default=6.0)
        if d < 6.0:
            measure = random.randrange(30, 155, 5)
            prompt = (
                f"\\text{{A central angle measures }} {measure}{symbol}.\\ "
                f"\\text{{Find the measure of its minor intercepted arc.}}"
            )
            answer = f"{measure}{symbol}"
        elif d < 14.0:
            measure = random.randint(35, 165)
            if random.choice([True, False]):
                major = 360 - measure
                prompt = (
                    f"\\text{{In circle }} O,\\ \\text{{central angle }} \\angle AOB \\text{{ measures }} {measure}{symbol}.\\ "
                    f"\\text{{Find the measure of the major arc }} \\widehat{{ACB}}."
                )
                answer = f"{major}{symbol}"
            else:
                supp = 180 - measure
                prompt = (
                    f"\\text{{In circle }} O,\\ \\overline{{AC}} \\text{{ is a diameter and }} "
                    f"m\\angle AOB = {measure}{symbol}.\\ \\text{{Find }} m\\widehat{{BC}}."
                )
                answer = f"{supp}{symbol}"
        else:
            # High D: algebraic adjacent central angles forming a semicircle or full circle.
            a_c, c_c = random.choice([(2, 3), (3, 4), (4, 2), (5, 3)])
            x_val = random.randint(10, 25)
            b_c = random.randint(-12, 18)
            d_c = 180 - (a_c + c_c) * x_val - b_c
            m1 = a_c * x_val + b_c
            m2 = c_c * x_val + d_c
            while m1 <= 20 or m2 <= 20:
                x_val = random.randint(10, 22)
                b_c = random.randint(-8, 15)
                d_c = 180 - (a_c + c_c) * x_val - b_c
                m1 = a_c * x_val + b_c
                m2 = c_c * x_val + d_c
            e1 = format_linear_latex(a_c, b_c)
            e2 = format_linear_latex(c_c, d_c)
            measure = m1
            prompt = (
                f"\\text{{In circle }} O,\\ \\overline{{AC}} \\text{{ is a diameter. "
                f"If }} m\\widehat{{AB}} = ({e1}){symbol} \\text{{ and }} "
                f"m\\widehat{{BC}} = ({e2}){symbol},\\ \\text{{find }} m\\widehat{{AB}}."
            )
            answer = f"{m1}{symbol}"

        self._last = {"figure": circle_figure(5, show_radius_length=False), "m": measure}
        return prompt, "central arc angle", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="circle",
            labels=["O", "A"],
            dimensions={"arc": float(last["m"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class InscribedAngleFramework(GeometryFramework):
    """Inscribed angle theorem, cyclic quadrilaterals, and algebraic inscribed angles."""

    def __init__(self) -> None:
        super().__init__(figure_type="circle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty
        from ..diagrams import circle_figure

        symbol = _angle_symbol(settings)
        d = settings_difficulty(settings, default=6.0)
        if d < 6.0:
            arc = random.choice([40, 60, 80, 100, 120, 140])
            if random.choice([True, False]):
                prompt = (
                    f"\\text{{An inscribed angle intercepts an arc of }} {arc}{symbol}.\\ "
                    f"\\text{{Find the inscribed angle.}}"
                )
                answer = f"{arc // 2}{symbol}"
            else:
                angle = arc // 2
                prompt = (
                    f"\\text{{An inscribed angle measures }} {angle}{symbol}.\\ "
                    f"\\text{{Find the intercepted arc.}}"
                )
                answer = f"{arc}{symbol}"
        elif d < 14.0:
            if random.choice([True, False]):
                opp = random.randint(52, 134)
                arc = 2 * opp
                prompt = (
                    f"\\text{{Quadrilateral }} ABCD \\text{{ is inscribed in a circle. "
                    f"If }} m\\angle A = {opp}{symbol},\\ \\text{{find }} m\\angle C."
                )
                answer = f"{180 - opp}{symbol}"
            else:
                acute = random.randint(24, 68)
                arc = 2 * acute
                prompt = (
                    f"\\text{{Inscribed }} \\triangle ABC \\text{{ has diameter }} \\overline{{AC}}.\\ "
                    f"\\text{{If }} m\\widehat{{BC}} = {arc}{symbol},\\ \\text{{find }} m\\angle C."
                )
                answer = f"{90 - acute}{symbol}"
        else:
            # High D: algebraic inscribed angle (2 * inscribed = intercepted arc).
            a_c = random.choice([2, 3, 4])
            c_c = random.choice([3, 5, 7])
            while 2 * a_c == c_c:
                c_c = random.choice([3, 5, 7])
            x_val = random.randint(8, 22)
            b_c = random.randint(-10, 15)
            inscribed = a_c * x_val + b_c
            while inscribed <= 20 or inscribed >= 85:
                x_val = random.randint(8, 20)
                b_c = random.randint(-8, 12)
                inscribed = a_c * x_val + b_c
            arc = 2 * inscribed
            d_c = arc - c_c * x_val
            e1 = format_linear_latex(a_c, b_c)
            e2 = format_linear_latex(c_c, d_c)
            prompt = (
                f"\\text{{An inscribed angle measures }} ({e1}){symbol} "
                f"\\text{{ and intercepts an arc of }} ({e2}){symbol}.\\ "
                f"\\text{{Find the measure of the inscribed angle.}}"
            )
            answer = f"{inscribed}{symbol}"

        self._last = {"figure": circle_figure(5, show_radius_length=False), "arc": arc}
        return prompt, "inscribed angle", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="circle",
            labels=["O", "A"],
            dimensions={"arc": float(last["arc"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class ArcLengthSectorFramework(GeometryFramework):
    """Arc length or sector area, scaling from basic degrees to radians and inverse problems."""

    def __init__(self) -> None:
        super().__init__(figure_type="circle")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from fractions import Fraction
        from question_engine.frameworks.difficulty_budget import settings_difficulty
        from ..diagrams import circle_figure

        unit = _measurement_unit(settings)
        d = settings_difficulty(settings, default=6.0)

        def _pi_frac(val: Fraction) -> str:
            if val.denominator == 1:
                n = val.numerator
                return r"\pi" if n == 1 else rf"{n}\pi"
            num = r"\pi" if val.numerator == 1 else rf"{val.numerator}\pi"
            return rf"\frac{{{num}}}{{{val.denominator}}}"

        if d < 6.0:
            r = random.randint(2, 8)
            central = random.choice([60, 90, 120, 180])
            prompt = (
                f"\\text{{A circle has radius }} {r}\\text{{ {unit}}} "
                f"\\text{{ and a central angle of }} {central}^\\circ.\\ "
                f"\\text{{Find the exact arc length.}}"
            )
            answer = _pi_frac(Fraction(central * 2 * r, 360))
            self._last = {"figure": circle_figure(float(r), unit=unit), "r": r}
            return prompt, "arc length", answer

        if d < 14.0:
            r = random.randint(4, 14)
            central = random.choice([45, 72, 108, 135, 150, 210, 240])
            if random.choice([True, False]):
                prompt = (
                    f"\\text{{A circle has radius }} {r}\\text{{ {unit}}} "
                    f"\\text{{ and a central angle of }} {central}^\\circ.\\ "
                    f"\\text{{Find the exact sector area.}}"
                )
                answer = _pi_frac(Fraction(central * r * r, 360))
                label = "sector area"
            else:
                prompt = (
                    f"\\text{{A circle has radius }} {r}\\text{{ {unit}}} "
                    f"\\text{{ and a central angle of }} {central}^\\circ.\\ "
                    f"\\text{{Find the exact arc length.}}"
                )
                answer = _pi_frac(Fraction(central * 2 * r, 360))
                label = "arc length"
            self._last = {"figure": circle_figure(float(r), unit=unit), "r": r}
            return prompt, label, answer

        # High D: radian sector area (1/2 r^2 theta) or annular ring sector area, always exact in terms of pi.
        if random.choice([True, False]):
            r = random.choice([5, 7, 9, 10, 11, 13, 14])
            num, den = random.choice([(2, 3), (3, 4), (5, 6), (5, 4), (4, 3), (7, 6), (7, 8)])
            theta_tex = rf"\frac{{{num}\pi}}{{{den}}}"
            ans_val = Fraction(num * r * r, 2 * den)
            prompt = (
                f"\\text{{A circle has radius }} {r}\\text{{ {unit}}} "
                f"\\text{{ and a central angle of }} {theta_tex} \\text{{ radians.}}\\ "
                f"\\text{{Find the exact sector area.}}"
            )
            answer = _pi_frac(ans_val)
            self._last = {"figure": circle_figure(float(r), unit=unit), "r": r}
            return prompt, "radian sector area", answer

        r_in = random.randint(3, 7)
        r_out = r_in + random.randint(2, 6)
        central = random.choice([60, 90, 120, 135, 150, 240])
        annular = Fraction(central * (r_out * r_out - r_in * r_in), 360)
        prompt = (
            f"\\text{{Two concentric circles have radii }} {r_in}\\text{{ {unit}}} "
            f"\\text{{ and }} {r_out}\\text{{ {unit}}}.\\ "
            f"\\text{{Find the exact area of the ring sector with central angle }} {central}^\\circ."
        )
        answer = _pi_frac(annular)
        self._last = {"figure": circle_figure(float(r_out), unit=unit), "r": r_out}
        return prompt, "annular sector area", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="circle",
            labels=["O", "A"],
            dimensions={"radius": float(last["r"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class SolidVolumeSurfaceFramework(GeometryFramework):
    """Volume or surface area of rectangular prism / cube / cylinder (text)."""

    def __init__(self) -> None:
        super().__init__(figure_type="prism")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.settings.params import apply_geometry_continuous_knobs
        from .difficulty_budget import settings_difficulty

        settings = apply_geometry_continuous_knobs(settings)
        unit = _measurement_unit(settings)
        d = settings_difficulty(settings, default=8.0)
        raw_shapes = settings.get("solid_shapes")
        if isinstance(raw_shapes, (list, tuple)) and raw_shapes:
            shape = random.choice([str(s) for s in raw_shapes])
        elif str(settings.get("solid_shape") or "").strip():
            shape = str(settings.get("solid_shape")).strip()
        else:
            shape = random.choice(["cube", "rectangular prism", "cylinder"])

        # Surface area is slightly more steps than volume for cubes/prisms.
        if d < 5:
            ask_volume_p = 0.8
        elif d < 12:
            ask_volume_p = 0.55
        elif d < 18:
            ask_volume_p = 0.4
        else:
            ask_volume_p = 0.3
        ask_volume = random.random() < ask_volume_p

        if shape == "cube":
            lo, hi = _area_side_bounds(settings)
            # Cubes stay classroom-sized; high D grows modestly for arithmetic.
            s = random.randint(lo, min(hi, max(lo + 1, int(6 + 0.55 * d))))
            if ask_volume:
                prompt = (
                    f"\\text{{Find the volume of a cube with side }} "
                    f"{format_with_unit(s, unit)}."
                )
                answer = format_with_unit(s ** 3, unit, power=3)
            else:
                prompt = (
                    f"\\text{{Find the surface area of a cube with side }} "
                    f"{format_with_unit(s, unit)}."
                )
                answer = format_with_unit(6 * s * s, unit, power=2)
        elif shape == "rectangular prism":
            l, w, h = _random_side(settings), _random_side(settings), _random_side(settings)
            if ask_volume:
                prompt = (
                    f"\\text{{Find the volume of a }} {l}\\times{w}\\times{h}"
                    f"{unit_latex(unit)} \\text{{ rectangular prism.}}"
                )
                answer = format_with_unit(l * w * h, unit, power=3)
            else:
                sa = 2 * (l * w + l * h + w * h)
                prompt = (
                    f"\\text{{Find the surface area of a }} {l}\\times{w}\\times{h}"
                    f"{unit_latex(unit)} \\text{{ rectangular prism.}}"
                )
                answer = format_with_unit(sa, unit, power=2)
        else:
            r = random.randint(2, max(3, min(12, int(3 + 0.3 * d))))
            h = _random_side(settings)
            prompt = (
                f"\\text{{Find the volume of a cylinder with radius }} "
                f"{format_with_unit(r, unit)} "
                f"\\text{{ and height }} {format_with_unit(h, unit)}."
            )
            answer = f"{r * r}\\pi \\cdot {h}{unit_latex(unit)}^{{3}}"
        return prompt, f"solid {shape}", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}



# ---------------------------------------------------------------------------
# Geometric transformations on the coordinate plane (shapes, not functions)
# ---------------------------------------------------------------------------

_Point = tuple[int, int]


def _format_vertices_latex(labels: list[str], points: list[_Point]) -> str:
    return ",\\ ".join(f"{lab}({x}, {y})" for lab, (x, y) in zip(labels, points))


def _format_image_vertices_latex(labels: list[str], points: list[_Point]) -> str:
    return ",\\ ".join(f"{lab}'({x}, {y})" for lab, (x, y) in zip(labels, points))


def _translate_points(points: list[_Point], dx: int, dy: int) -> list[_Point]:
    return [(x + dx, y + dy) for x, y in points]


def _reflect_over_x(points: list[_Point]) -> list[_Point]:
    return [(x, -y) for x, y in points]


def _reflect_over_y(points: list[_Point]) -> list[_Point]:
    return [(-x, y) for x, y in points]


def _reflect_over_yx(points: list[_Point]) -> list[_Point]:
    return [(y, x) for x, y in points]


def _rotate_90_ccw(points: list[_Point]) -> list[_Point]:
    return [(-y, x) for x, y in points]


def _rotate_90_cw(points: list[_Point]) -> list[_Point]:
    return [(y, -x) for x, y in points]


def _rotate_180(points: list[_Point]) -> list[_Point]:
    return [(-x, -y) for x, y in points]


def _dilate_from_origin(points: list[_Point], k: int) -> list[_Point]:
    return [(k * x, k * y) for x, y in points]


def _points_in_bounds(points: list[_Point], lo: int, hi: int) -> bool:
    return all(lo <= x <= hi and lo <= y <= hi for x, y in points)


def _translation_action(dx: int, dy: int) -> str:
    parts: list[str] = []
    if dx:
        units = "unit" if abs(dx) == 1 else "units"
        direction = "right" if dx > 0 else "left"
        parts.append(f"{abs(dx)} {units} {direction}")
    if dy:
        units = "unit" if abs(dy) == 1 else "units"
        direction = "up" if dy > 0 else "down"
        parts.append(f"{abs(dy)} {units} {direction}")
    joined = " and ".join(parts) if parts else "0 units"
    return f"\\text{{translated {joined}}}"


def _random_transform_triangle(lo: int, hi: int) -> list[_Point]:
    for _ in range(40):
        pts = [
            (random.randint(lo, hi), random.randint(lo, hi)),
            (random.randint(lo, hi), random.randint(lo, hi)),
            (random.randint(lo, hi), random.randint(lo, hi)),
        ]
        if len(set(pts)) < 3:
            continue
        (x1, y1), (x2, y2), (x3, y3) = pts
        if (x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1) == 0:
            continue
        return pts
    return [(1, 1), (3, 1), (2, 3)]


def _random_transform_rectangle(lo: int, hi: int, *, square: bool = False) -> list[_Point]:
    span = max(2, hi - lo)
    side_cap = min(3, span)
    w = random.randint(1, side_cap)
    h = w if square else random.randint(1, side_cap)
    if not square and w == h and side_cap >= 2:
        h = 1 if w != 1 else 2
    x = random.randint(lo, hi - w)
    y = random.randint(lo, hi - h)
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def _random_transform_parallelogram(lo: int, hi: int) -> list[_Point]:
    for _ in range(40):
        ax = random.randint(lo, hi - 3)
        ay = random.randint(lo, hi - 3)
        w = random.randint(2, 3)
        dx = random.randint(1, 2)
        dy = random.randint(2, 3)
        pts = [(ax, ay), (ax + w, ay), (ax + w + dx, ay + dy), (ax + dx, ay + dy)]
        if _points_in_bounds(pts, lo, hi) and len(set(pts)) == 4:
            return pts
    return [(-2, -1), (1, -1), (2, 2), (-1, 2)]


def _pick_plane_figure(
    lo: int, hi: int, *, tier: str
) -> tuple[str, list[str], list[_Point]]:
    if tier == "easy":
        choices = ("triangle", "triangle", "square", "rectangle")
    elif tier == "hard":
        choices = ("triangle", "parallelogram", "rectangle", "quadrilateral")
    else:
        choices = ("triangle", "square", "rectangle", "parallelogram")
    kind = random.choice(choices)
    if kind == "triangle":
        return "triangle", ["A", "B", "C"], _random_transform_triangle(lo, hi)
    if kind == "square":
        return "square", ["A", "B", "C", "D"], _random_transform_rectangle(lo, hi, square=True)
    if kind == "parallelogram":
        return "parallelogram", ["A", "B", "C", "D"], _random_transform_parallelogram(lo, hi)
    if kind == "quadrilateral":
        return "quadrilateral", ["A", "B", "C", "D"], _random_transform_parallelogram(lo, hi)
    return "rectangle", ["A", "B", "C", "D"], _random_transform_rectangle(lo, hi)


class GeometricTransformationsFramework(QuestionFramework):
    """Graph translations, reflections, rotations, and dilations of plane figures.

    Not function transformations — triangles / squares / quadrilaterals on a
    coordinate plane. Easy: translations. Medium: reflections / rotations.
    Hard: dilations and compositions.
    """

    instruction_latex = r"\text{Graph the transformation.}"
    instruction_text = "Graph the transformation."

    def __init__(self) -> None:
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.settings.params import (
            apply_geometry_continuous_knobs,
            geometry_proof_structure_from_continuous,
        )
        from ..diagrams.grade6_figures import coordinate_transform_svg

        settings = apply_geometry_continuous_knobs(settings)
        structure = geometry_proof_structure_from_continuous(settings)
        tier = _difficulty_tier(settings)
        if structure is not None:
            if structure["allow_composition"] or structure["allow_dilation"]:
                tier = "hard"
            elif structure["difficulty"] >= 4.0:
                tier = "medium"
            else:
                tier = "easy"
        lo, hi = _bounds(settings, "coord_min", "coord_max", -6, 6)
        pre_lo = max(lo, -4)
        pre_hi = min(hi, 4)
        if pre_hi - pre_lo < 3:
            pre_lo, pre_hi = -3, 3

        shape_name, labels, preimage = _pick_plane_figure(pre_lo, pre_hi, tier=tier)
        image: list[_Point] = list(preimage)
        kind = "translation"
        action = r"\text{translated}"

        if tier == "easy":
            kind = "translation"
            for _attempt in range(40):
                dx = random.choice([-4, -3, -2, -1, 1, 2, 3, 4])
                dy = random.choice([-4, -3, -2, -1, 1, 2, 3, 4])
                cand = _translate_points(preimage, dx, dy)
                if _points_in_bounds(cand, lo, hi):
                    image = cand
                    action = _translation_action(dx, dy)
                    break
            else:
                image = _translate_points(preimage, 2, 3)
                action = _translation_action(2, 3)

        elif tier == "medium":
            options: list[tuple[str, str, Any]] = [
                ("reflection_x", r"\text{reflected across the }x\text{-axis}", _reflect_over_x),
                ("reflection_y", r"\text{reflected across the }y\text{-axis}", _reflect_over_y),
                ("reflection_yx", r"\text{reflected across the line }y=x", _reflect_over_yx),
                (
                    "rotation_90",
                    r"\text{rotated }90^\circ\text{ counterclockwise about the origin}",
                    _rotate_90_ccw,
                ),
                (
                    "rotation_90_cw",
                    r"\text{rotated }90^\circ\text{ clockwise about the origin}",
                    _rotate_90_cw,
                ),
                (
                    "rotation_180",
                    r"\text{rotated }180^\circ\text{ about the origin}",
                    _rotate_180,
                ),
            ]
            # Dilations / compositions are hard (grade progression).
            random.shuffle(options)
            for kind, action, fn in options:
                cand = fn(preimage)
                if _points_in_bounds(cand, lo, hi) and cand != preimage:
                    image = cand
                    break
            else:
                kind = "translation"
                image = _translate_points(preimage, 2, -1)
                action = _translation_action(2, -1)

        else:  # hard — dilations and compositions
            if random.random() < 0.45:
                kind = "dilation"
                for _attempt in range(25):
                    k = random.choice([2, 3])
                    shape_name, labels, compact = _pick_plane_figure(-2, 2, tier="hard")
                    if any(p == (0, 0) for p in compact):
                        continue
                    cand = _dilate_from_origin(compact, k)
                    if _points_in_bounds(cand, lo, hi) and cand != compact:
                        preimage = compact
                        image = cand
                        action = (
                            f"\\text{{dilated by a factor of }} {k}"
                            r"\text{ centered at the origin}"
                        )
                        break
                else:
                    preimage = [(1, 1), (2, 1), (1, 2)]
                    labels = ["A", "B", "C"]
                    shape_name = "triangle"
                    image = _dilate_from_origin(preimage, 2)
                    action = r"\text{dilated by a factor of }2\text{ centered at the origin}"
            else:
                kind = "composition"
                dx = random.choice([-3, -2, -1, 1, 2, 3])
                dy = random.choice([-3, -2, -1, 1, 2, 3])
                mid = _translate_points(preimage, dx, dy)
                t_part = _translation_action(dx, dy)
                second = random.choice(["reflect_y", "reflect_x", "rotate_180", "dilate"])
                if second == "reflect_y":
                    image = _reflect_over_y(mid)
                    action = f"{t_part}\\text{{, then reflected across the }}y\\text{{-axis}}"
                elif second == "reflect_x":
                    image = _reflect_over_x(mid)
                    action = f"{t_part}\\text{{, then reflected across the }}x\\text{{-axis}}"
                elif second == "dilate":
                    shape_name, labels, compact = _pick_plane_figure(-2, 2, tier="hard")
                    mid = _dilate_from_origin(compact, 2)
                    image = _translate_points(mid, dx, dy)
                    preimage = compact
                    action = (
                        r"\text{dilated by a factor of }2\text{ centered at the origin, then }"
                        + _translation_action(dx, dy)
                    )
                else:
                    image = _rotate_180(mid)
                    action = (
                        f"{t_part}\\text{{, then rotated }}"
                        r"180^\circ\text{ about the origin}"
                    )

        verts = _format_vertices_latex(labels, preimage)
        image_verts = _format_image_vertices_latex(labels, image)
        image_labels = [f"{lab}'" for lab in labels]
        use_stimulus = bool(settings.get("show_preimage_graph", True)) and random.random() < 0.6

        if use_stimulus:
            if shape_name == "triangle":
                prompt = (
                    rf"\triangle {''.join(labels)}\text{{ shown on the coordinate plane is }} "
                    f"{action}\\text{{. Graph the image.}}"
                )
            else:
                prompt = (
                    f"\\text{{The {shape_name} shown on the coordinate plane is }} {action}"
                    f"\\text{{. Graph the image.}}"
                )
            prompt_mode = "stimulus"
            prompt_svg = coordinate_transform_svg(preimage, labels=labels)
        else:
            if shape_name == "triangle":
                prompt = (
                    rf"\triangle {''.join(labels)}\text{{ has vertices }} {verts}"
                    f"\\text{{. The figure is }} {action}"
                    f"\\text{{. Graph the image.}}"
                )
            else:
                prompt = (
                    f"\\text{{A {shape_name} has vertices }} {verts}"
                    f"\\text{{. The figure is }} {action}"
                    f"\\text{{. Graph the image.}}"
                )
            prompt_mode = "blank"
            prompt_svg = coordinate_transform_svg(preimage, blank=True)

        answer_svg = coordinate_transform_svg(
            preimage,
            image=image,
            labels=labels,
            image_labels=image_labels,
        )
        self._last = {
            "preimage": preimage,
            "image": image,
            "labels": labels,
            "shape": shape_name,
            "kind": kind,
            "prompt_mode": prompt_mode,
            "diagram_svg": prompt_svg,
            "answer_diagram_svg": answer_svg,
        }
        return prompt, f"{kind} of {shape_name}", image_verts

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        from .graphing import (
            CoordinatePlaneSpec,
            blank_graph_spec,
            coordinate_plane_spec_to_graph_spec,
            include_graph_metadata,
            origin_centered_bounds,
        )
        from ..core.metadata import question_metadata

        last = self._last
        if not last:
            return {}
        preimage: list[_Point] = last["preimage"]
        image: list[_Point] = last["image"]
        features = [(float(x), float(y)) for x, y in preimage + image]
        x_min, x_max, y_min, y_max = origin_centered_bounds(features, settings=settings)
        answer_spec = CoordinatePlaneSpec(
            points=[(float(x), float(y)) for x, y in image],
            show_grid=True,
            show_points=True,
            x_min=x_min,
            x_max=x_max,
            y_min=y_min,
            y_max=y_max,
        )
        pre_spec = CoordinatePlaneSpec(
            points=[(float(x), float(y)) for x, y in preimage],
            show_grid=True,
            show_points=True,
            x_min=x_min,
            x_max=x_max,
            y_min=y_min,
            y_max=y_max,
        )
        meta: dict[str, Any] = {
            "kind": "geometric_transformation",
            "diagram_svg": last.get("diagram_svg"),
            "answer_diagram_svg": last.get("answer_diagram_svg"),
            "coordinate_points": [
                {"x": x, "y": y, "label": lab}
                for lab, (x, y) in zip(last["labels"], preimage)
            ],
            "image_points": [
                {"x": x, "y": y, "label": f"{lab}'"}
                for lab, (x, y) in zip(last["labels"], image)
            ],
            "transform_kind": last.get("kind"),
        }
        if not include_graph_metadata(settings):
            return meta
        answer_gs = coordinate_plane_spec_to_graph_spec(answer_spec, settings)
        if last.get("prompt_mode") == "stimulus":
            pre_gs = coordinate_plane_spec_to_graph_spec(pre_spec, settings)
            meta.update(
                question_metadata(
                    graph_spec=pre_gs,
                    answer_graph_spec=answer_gs,
                    graph_role="stimulus",
                )
            )
        else:
            meta.update(
                question_metadata(
                    graph_spec=blank_graph_spec(answer_gs),
                    answer_graph_spec=answer_gs,
                    graph_role="blank",
                )
            )
        return meta


def _circle_equation_latex(h: int, k: int, radius: int) -> str:
    """Standard-form circle equation without ``(x-(-2))`` sign stacks."""

    def shift(var: str, value: int) -> str:
        if value == 0:
            return var
        if value > 0:
            return f"({var}-{value})"
        return f"({var}+{abs(int(value))})"

    return f"{shift('x', int(h))}^2+{shift('y', int(k))}^2={int(radius) * int(radius)}"


class RemainingGeometryFramework(GeometryFramework):
    """Diagram-backed generators for the remaining Geometry catalog topics.

    Each mode deliberately asks one well-scoped, automatically gradable
    question.  Construction modes assess the object produced by standard
    compass-and-straightedge steps rather than requiring an interactive
    construction surface.
    """

    def __init__(self, mode: str) -> None:
        super().__init__(figure_type="composite")
        self.mode = mode
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from fractions import Fraction
        from question_engine.frameworks.difficulty_budget import settings_difficulty
        from question_engine.generators.utils import frac_latex
        from question_engine.settings.params import (
            apply_geometry_continuous_knobs,
            geometry_proof_structure_from_continuous,
        )

        settings = apply_geometry_continuous_knobs(settings)
        d = settings_difficulty(settings, default=6.0)
        unit = _measurement_unit(settings)
        symbol = _angle_symbol(settings)
        labels = ["A", "B", "C"]
        mode = self.mode
        proof_structure = geometry_proof_structure_from_continuous(settings)

        if mode == "notation":
            if d < 6.0:
                a, b = random.sample(_ANGLE_LABELS, 2)
                self._last = {"figure": segment_figure(1, labels=(a, b), show_length=False), "labels": [a, b]}
                return f"\\text{{Name the segment shown.}}", f"segment {a}{b}", f"\\overline{{{a}{b}}}"
            if d < 14.0:
                a, b = random.sample(_ANGLE_LABELS, 2)
                self._last = {"figure": segment_figure(1, labels=(a, b), show_length=False), "labels": [a, b]}
                kind = random.choice(["ray", "line", "segment"])
                if kind == "ray":
                    return (
                        f"\\text{{Write the geometric notation for the ray starting at }} {a} "
                        f"\\text{{ and passing through }} {b}.",
                        f"ray {a}{b}",
                        f"\\overrightarrow{{{a}{b}}}",
                    )
                if kind == "line":
                    return (
                        f"\\text{{Write the geometric notation for the line passing through }} {a} "
                        f"\\text{{ and }} {b}.",
                        f"line {a}{b}",
                        f"\\overleftrightarrow{{{a}{b}}}",
                    )
                return (
                    f"\\text{{Write the geometric notation for the line segment with endpoints }} {a} "
                    f"\\text{{ and }} {b}.",
                    f"segment {a}{b}",
                    f"\\overline{{{a}{b}}}",
                )
            p1, v, p2 = random.sample(_ANGLE_LABELS, 3)
            self._last = {"figure": angle_figure(p1, v, p2, 60, show_measure=False), "labels": [p1, v, p2]}
            if random.choice([True, False]):
                return (
                    f"\\text{{Rays }} \\overrightarrow{{{v}{p1}}} \\text{{ and }} \\overrightarrow{{{v}{p2}}} "
                    f"\\text{{ share endpoint }} {v}.\\ \\text{{Write the three-letter notation for the angle they form.}}",
                    f"angle {p1}{v}{p2}",
                    f"\\angle {p1}{v}{p2}",
                )
            return (
                f"\\text{{Points }} {p1},\\ {v},\\ \\text{{and }} {p2} \\text{{ lie on a line in that order. "
                f"Name the two opposite rays with endpoint }} {v}.",
                f"opposite rays {v}{p1}, {v}{p2}",
                f"\\overrightarrow{{{v}{p1}}},\\ \\overrightarrow{{{v}{p2}}}",
            )
        if mode == "congruence":
            from ..diagrams.figure_families import sample_figure_from_settings

            sample = sample_figure_from_settings("triangle_angles", settings)
            self._last = {
                "figure": triangle_figure(
                    labels,
                    sample.params["angles"],
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                    reflect=bool(sample.params.get("reflect", False)),
                ),
                "labels": labels,
                "figure_sample": sample,
            }
            if d < 6.0:
                sides = random.choice([(5, 6, 7), (4, 4, 6), (3, 4, 5)])
                if random.choice([True, False]):
                    return (
                        f"\\triangle ABC\\text{{ has side lengths }} {sides[0]}, {sides[1]}, {sides[2]}"
                        f"\\text{{ and }}\\triangle DEF\\text{{ has corresponding side lengths }}"
                        f"{sides[0]}, {sides[1]}, {sides[2]}.\\ \\text{{Are the triangles congruent?}}",
                        "congruent triangles by SSS",
                        "yes",
                    )
                alt = (sides[0], sides[1], sides[2] + 1)
                return (
                    f"\\triangle ABC\\text{{ has side lengths }} {sides[0]}, {sides[1]}, {sides[2]}"
                    f"\\text{{ and }}\\triangle DEF\\text{{ has side lengths }}"
                    f"{alt[0]}, {alt[1]}, {alt[2]}.\\ \\text{{Are the triangles congruent?}}",
                    "non-congruent triangles",
                    "no",
                )
            if d < 14.0:
                if random.choice([True, False]):
                    side_len = random.randint(6, 18)
                    pair = random.choice([("AB", "DE"), ("BC", "EF"), ("AC", "DF")])
                    return (
                        f"\\triangle ABC \\cong \\triangle DEF.\\ "
                        f"\\text{{If }} {pair[0]} = {side_len}\\text{{ {unit}, find }} {pair[1]}.",
                        "CPCTC corresponding side",
                        f"{side_len}\\text{{ {unit}}}",
                    )
                a1 = random.randint(35, 75)
                a2 = random.randint(35, 130 - a1)
                a3 = 180 - a1 - a2
                return (
                    f"\\triangle ABC \\cong \\triangle DEF.\\ "
                    f"\\text{{If }} m\\angle A = {a1}{symbol} \\text{{ and }} m\\angle B = {a2}{symbol},\\ "
                    f"\\text{{find }} m\\angle F.",
                    "CPCTC third angle",
                    f"{a3}{symbol}",
                )
            # High D: algebraic CPCTC correspondence.
            x_val = random.randint(4, 14)
            a_c = random.choice([3, 4, 5])
            c_c = random.choice([1, 2])
            b_c = random.randint(-8, 12)
            seg_len = a_c * x_val + b_c
            while seg_len <= 4:
                b_c = random.randint(2, 12)
                seg_len = a_c * x_val + b_c
            d_c = seg_len - c_c * x_val
            e1 = format_linear_latex(a_c, b_c)
            e2 = format_linear_latex(c_c, d_c)
            return (
                f"\\triangle ABC \\cong \\triangle DEF.\\ "
                f"\\text{{If }} AB = {e1} \\text{{ and }} DE = {e2},\\ \\text{{find }} AB.",
                "CPCTC algebraic side",
                str(seg_len),
            )
        if mode == "congruence_proof":
            from ..diagrams.figure_families import sample_figure_from_settings

            sample = sample_figure_from_settings("triangle_angles", settings)
            self._last = {
                "figure": triangle_figure(
                    labels,
                    sample.params["angles"],
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                    reflect=bool(sample.params.get("reflect", False)),
                ),
                "labels": labels,
                "figure_sample": sample,
            }
            theorem_prompts = {
                "SSS": (
                    r"\text{Two triangles have three pairs of corresponding congruent sides. "
                    r"Which congruence theorem proves the triangles congruent?}",
                    "SSS",
                ),
                "SAS": (
                    r"\text{Two triangles have two pairs of congruent sides and the "
                    r"included angles congruent. Which congruence theorem applies?}",
                    "SAS",
                ),
                "ASA": (
                    r"\text{Two triangles have two pairs of congruent angles and the "
                    r"included sides congruent. Which congruence theorem applies?}",
                    "ASA",
                ),
                "AAS": (
                    r"\text{Two triangles have }\angle A\cong\angle D,\ "
                    r"\angle B\cong\angle E,\text{ and }"
                    r"\overline{BC}\cong\overline{EF}.\text{ Which congruence theorem applies?}",
                    "AAS",
                ),
                "HL": (
                    r"\text{In right }\triangle ABC\text{ and right }\triangle DEF,"
                    r"\ \overline{AC}\cong\overline{DF}\text{ (hypotenuses) and }"
                    r"\overline{BC}\cong\overline{EF}\text{ (a leg). "
                    r"Which congruence theorem applies?}",
                    "HL",
                ),
            }
            from question_engine.frameworks.form_mix import form_slot

            if form_slot(settings, 3) == 1:
                decide = [
                    (
                        r"\text{Two triangles have three pairs of corresponding congruent sides. "
                        r"Are the triangles congruent?}",
                        r"\text{yes}",
                    ),
                    (
                        r"\text{Two triangles have two pairs of congruent sides and the "
                        r"included angles congruent. Are the triangles congruent?}",
                        r"\text{yes}",
                    ),
                    (
                        r"\text{Two triangles have two pairs of corresponding congruent sides "
                        r"and a non-included angle congruent. Are the triangles necessarily congruent?}",
                        r"\text{no}",
                    ),
                ]
                if proof_structure is not None and "HL" in proof_structure["theorems"]:
                    decide.append(
                        (
                            r"\text{Two right triangles have congruent hypotenuses and "
                            r"one pair of congruent legs. Are the triangles congruent?}",
                            r"\text{yes}",
                        )
                    )
                prompt, answer = random.choice(decide)
                return prompt, "decide whether congruent", answer
            if proof_structure is not None:
                theorem = random.choice(list(proof_structure["theorems"]))
                prompt, answer = theorem_prompts[theorem]
                return prompt, "congruence theorem", answer
            tier = _difficulty_tier(settings)
            if tier == "hard":
                prompt, answer = random.choice(
                    [theorem_prompts[t] for t in ("ASA", "AAS", "HL")]
                )
                return prompt, "congruence theorem", answer
            if tier == "medium":
                prompt, answer = random.choice(
                    [theorem_prompts[t] for t in ("SAS", "ASA")]
                )
                return prompt, "congruence theorem", answer
            prompt, answer = theorem_prompts["SSS"]
            return prompt, "congruence theorem", answer
        if mode == "midsegment":
            from ..diagrams.figure_families import sample_figure_from_settings

            base = _random_side(settings)
            sample = sample_figure_from_settings("triangle_angles", settings)
            self._last = {
                "figure": triangle_figure(
                    labels,
                    sample.params["angles"],
                    rotation_deg=float(sample.params.get("rotation_deg", 0.0)),
                    reflect=bool(sample.params.get("reflect", False)),
                ),
                "labels": labels,
                "figure_sample": sample,
            }
            return (
                f"\\text{{A midsegment of a triangle is parallel to a side of length }} {base}\\text{{ {unit}}}. "
                "\\text{Find the length of the midsegment.}",
                "triangle midsegment",
                f"{base / 2:g}\\text{{ {unit}}}",
            )
        if mode == "angle_bisector":
            if d < 6.0:
                angle = random.choice([40, 60, 80, 100, 120])
                self._last = {"figure": angle_figure("A", "B", "C", angle, show_measure=True), "labels": ["A", "B", "C"]}
                return (
                    f"\\text{{Ray }} BD\\text{{ bisects }} \\angle ABC,\\text{{ which measures }} {angle}{symbol}.\\ "
                    "\\text{Find }m\\angle ABD.",
                    "angle bisector",
                    f"{angle // 2}{symbol}",
                )
            if d < 14.0:
                half = random.randint(22, 68)
                angle = 2 * half
                self._last = {"figure": angle_figure("A", "B", "C", angle, show_measure=True), "labels": ["A", "B", "C"]}
                if random.choice([True, False]):
                    return (
                        f"\\text{{Ray }} BD\\text{{ bisects }} \\angle ABC.\\ "
                        f"\\text{{If }} m\\angle ABD = {half}{symbol},\\ \\text{{find }} m\\angle ABC.",
                        "angle bisector full angle",
                        f"{angle}{symbol}",
                    )
                coef = random.choice([2, 3, 4])
                x_val = random.randint(5, 18)
                b_c = half - coef * x_val
                expr = format_linear_latex(coef, b_c)
                return (
                    f"\\text{{Ray }} BD\\text{{ bisects }} \\angle ABC.\\ "
                    f"\\text{{If }} m\\angle ABD = ({expr}){symbol} \\text{{ and }} "
                    f"m\\angle DBC = {half}{symbol},\\ \\text{{find }} x.",
                    "angle bisector algebraic one-sided",
                    str(x_val),
                )
            # High D: two algebraic half-angles; solve for x and find full m∠ABC.
            a_c = random.choice([3, 4, 5])
            c_c = random.choice([1, 2])
            x_val = random.randint(6, 18)
            b_c = random.randint(-12, 16)
            half = a_c * x_val + b_c
            while half <= 15 or half >= 80:
                x_val = random.randint(6, 16)
                b_c = random.randint(-8, 14)
                half = a_c * x_val + b_c
            d_c = half - c_c * x_val
            e1 = format_linear_latex(a_c, b_c)
            e2 = format_linear_latex(c_c, d_c)
            self._last = {"figure": angle_figure("A", "B", "C", 2 * half, show_measure=True), "labels": ["A", "B", "C"]}
            return (
                f"\\text{{Ray }} BD\\text{{ bisects }} \\angle ABC.\\ "
                f"\\text{{If }} m\\angle ABD = ({e1}){symbol} \\text{{ and }} "
                f"m\\angle DBC = ({e2}){symbol},\\ \\text{{find }} m\\angle ABC.",
                "angle bisector algebraic full",
                f"{2 * half}{symbol}",
            )
        if mode == "medians":
            self._last = {"figure": triangle_figure(labels, (50, 60, 70)), "labels": labels}
            tier = proof_structure["band"] if proof_structure is not None else _difficulty_tier(settings)
            if tier == "hard":
                # Algebraic centroid 2:1 ratio or full median length
                if random.choice([True, False]):
                    x_val = random.randint(2, 9)
                    b = random.randint(1, 8)
                    # GD = x + b, AG = 2*GD = 2x + 2b; express AG as 3x + (2b - x_val)
                    c_ag = 2 * (x_val + b) - 3 * x_val
                    ag_rhs = f"3x + {c_ag}" if c_ag > 0 else (f"3x - {abs(c_ag)}" if c_ag < 0 else "3x")
                    return (
                        rf"\text{{In }}\triangle ABC,\ G\text{{ is the centroid and }}\overline{{AD}}\text{{ is a median. "
                        rf"If }} AG = {ag_rhs}\text{{ and }} GD = x + {b},\ \text{{find }} x.",
                        "centroid algebraic equation",
                        str(x_val),
                    )
                gd = random.randint(3, 14)
                ag = 2 * gd
                ad = 3 * gd
                if random.choice([True, False]):
                    return (
                        rf"\text{{In }}\triangle ABC,\ G\text{{ is the centroid on median }}\overline{{AD}}. "
                        rf"\text{{If }} AG = {ag}\text{{ {unit}, find }} AD.",
                        "centroid median length from AG",
                        f"{ad}\\text{{ {unit}}}",
                    )
                return (
                    rf"\text{{In }}\triangle ABC,\ G\text{{ is the centroid on median }}\overline{{AD}}. "
                    rf"\text{{If }} AD = {ad}\text{{ {unit}, find }} AG.",
                    "centroid AG from AD",
                    f"{ag}\\text{{ {unit}}}",
                )
            if tier == "medium":
                gd = random.randint(2, 10)
                ag = 2 * gd
                ad = 3 * gd
                variant = random.choice(["ad_to_ag", "ad_to_gd", "gd_to_ag"])
                if variant == "ad_to_ag":
                    return (
                        rf"\text{{In }}\triangle ABC,\ G\text{{ is the centroid on median }}\overline{{AD}}. "
                        rf"\text{{If }} AD = {ad}\text{{ {unit}, find }} AG.",
                        "centroid segment AG",
                        f"{ag}\\text{{ {unit}}}",
                    )
                if variant == "ad_to_gd":
                    return (
                        rf"\text{{In }}\triangle ABC,\ G\text{{ is the centroid on median }}\overline{{AD}}. "
                        rf"\text{{If }} AD = {ad}\text{{ {unit}, find }} GD.",
                        "centroid segment GD",
                        f"{gd}\\text{{ {unit}}}",
                    )
                return (
                    rf"\text{{In }}\triangle ABC,\ G\text{{ is the centroid on median }}\overline{{AD}}. "
                    rf"\text{{If }} GD = {gd}\text{{ {unit}, find }} AG.",
                    "centroid segment AG from GD",
                    f"{ag}\\text{{ {unit}}}",
                )
            # Easy: varied midpoint bisection & median identification
            variant = random.choice(["half_side", "full_side", "name_median"])
            v1, v2, v3 = random.sample(["A", "B", "C"], 3)
            mid = random.choice(["D", "E", "M"])
            if variant == "half_side":
                half = random.randint(3, 12)
                return (
                    rf"\text{{In }}\triangle ABC,\ \overline{{{v1}{mid}}}\text{{ is a median to }}\overline{{{v2}{v3}}}. "
                    rf"\text{{If }} {v2}{v3} = {2 * half}\text{{ {unit}, find }} {v2}{mid}.",
                    "median bisects side",
                    f"{half}\\text{{ {unit}}}",
                )
            if variant == "full_side":
                half = random.randint(3, 12)
                return (
                    rf"\text{{In }}\triangle ABC,\ \overline{{{v1}{mid}}}\text{{ is a median to }}\overline{{{v2}{v3}}}. "
                    rf"\text{{If }} {v2}{mid} = {half}\text{{ {unit}, find }} {v2}{v3}.",
                    "side length from median",
                    f"{2 * half}\\text{{ {unit}}}",
                )
            return (
                rf"\text{{In }}\triangle ABC,\ {mid}\text{{ is the midpoint of }}\overline{{{v2}{v3}}}. "
                rf"\text{{Name the median from }}{v1}.",
                "triangle median",
                rf"\overline{{{v1}{mid}}}",
            )
        if mode == "centroid":
            self._last = {"figure": triangle_figure(labels, (50, 60, 70)), "labels": labels}
            if d < 6.0:
                x1, y1 = random.randint(0, 4), random.randint(0, 4)
                x2, y2 = x1 + random.choice([3, 6]), y1 + random.choice([0, 3])
                x3, y3 = x1 + random.choice([0, 3]), y1 + random.choice([3, 6])
                cx, cy = (x1 + x2 + x3) // 3, (y1 + y2 + y3) // 3
                return (
                    f"\\text{{Find the centroid of a triangle with vertices }} ({x1},{y1}),\\ ({x2},{y2}),\\ ({x3},{y3}).",
                    "triangle centroid",
                    f"({cx}, {cy})",
                )
            if d < 14.0:
                x1, y1 = random.randint(-9, 6), random.randint(-9, 6)
                x2, y2 = random.randint(-9, 9), random.randint(-9, 9)
                x3, y3 = random.randint(-9, 9), random.randint(-9, 9)
                # Ensure non-collinear and at least one fractional centroid coordinate.
                while (x2 - x1) * (y3 - y1) == (y2 - y1) * (x3 - x1) or (
                    (x1 + x2 + x3) % 3 == 0 and (y1 + y2 + y3) % 3 == 0
                ):
                    x2, y2 = random.randint(-9, 9), random.randint(-9, 9)
                    x3, y3 = random.randint(-9, 9), random.randint(-9, 9)
                cx_f = Fraction(x1 + x2 + x3, 3)
                cy_f = Fraction(y1 + y2 + y3, 3)
                return (
                    f"\\text{{Find the exact centroid of a triangle with vertices }} ({x1},{y1}),\\ ({x2},{y2}),\\ ({x3},{y3}).",
                    "triangle centroid fractional",
                    f"\\left({frac_latex(cx_f)}, {frac_latex(cy_f)}\\right)",
                )
            # High D: inverse centroid — given two vertices and centroid G, find the third vertex.
            gx, gy = random.randint(-5, 5), random.randint(-5, 5)
            x1, y1 = random.randint(-8, 8), random.randint(-8, 8)
            while (x1, y1) == (gx, gy):
                x1, y1 = random.randint(-8, 8), random.randint(-8, 8)
            x2, y2 = random.randint(-8, 8), random.randint(-8, 8)
            x3, y3 = 3 * gx - x1 - x2, 3 * gy - y1 - y2
            for _ in range(30):
                if (x2 - x1) * (y3 - y1) != (y2 - y1) * (x3 - x1):
                    break
                x2, y2 = random.randint(-8, 8), random.randint(-8, 8)
                x3, y3 = 3 * gx - x1 - x2, 3 * gy - y1 - y2
            else:
                # Perpendicular offset from (gx - x1, gy - y1) is guaranteed non-collinear since (x1, y1) != (gx, gy).
                x2, y2 = x1 - (gy - y1), y1 + (gx - x1)
                x3, y3 = 3 * gx - x1 - x2, 3 * gy - y1 - y2
            return (
                f"\\text{{A triangle has vertices }} ({x1},{y1}) \\text{{ and }} ({x2},{y2}) "
                f"\\text{{ and centroid }} ({gx},{gy}).\\ \\text{{Find the third vertex.}}",
                "triangle centroid missing vertex",
                f"({x3}, {y3})",
            )
        if mode == "quadrilateral_classifying":
            if d < 6.0:
                cases = [
                    ("square", "four congruent sides and four right angles", parallelogram_figure(6, 6, show_dimensions=False, kind="rectangle")),
                    ("rectangle", "four right angles and opposite sides congruent (adjacent sides not congruent)", parallelogram_figure(8, 4, show_dimensions=False, kind="rectangle")),
                    ("rhombus", "four congruent sides and no right angles", parallelogram_figure(6, 6, show_dimensions=False, kind="rhombus")),
                    ("trapezoid", "exactly one pair of parallel sides", trapezoid_figure(8, 5, 4, show_dimensions=False)),
                    ("parallelogram", "two pairs of parallel sides, no right angles, and adjacent sides not congruent", parallelogram_figure(8, 4, show_dimensions=False, kind="parallelogram")),
                ]
                kind, desc, fig = random.choice(cases)
                self._last = {"figure": fig, "labels": ["A", "B", "C", "D"]}
                return (
                    f"\\text{{A quadrilateral has {desc}. Classify it by its most specific name.}}",
                    f"classify {kind}",
                    kind,
                )
            if d < 14.0:
                asymmetric_kite = polygon_figure(
                    [("A", 0.0, 1.8), ("B", 1.1, 0.5), ("C", 0.0, -1.6), ("D", -1.1, 0.5)],
                    kind="kite",
                    fill="#dbeafe",
                )
                diag_cases = [
                    ("rectangle", "Its diagonals are congruent and bisect each other, but are not perpendicular.", parallelogram_figure(8, 4, show_dimensions=False, kind="rectangle")),
                    ("rhombus", "Its diagonals are perpendicular bisectors of each other, but are not congruent.", parallelogram_figure(6, 6, show_dimensions=False, kind="rhombus")),
                    ("square", "Its diagonals are congruent and are perpendicular bisectors of each other.", parallelogram_figure(6, 6, show_dimensions=False, kind="rectangle")),
                    ("isosceles trapezoid", "It has exactly one pair of parallel sides and congruent diagonals.", trapezoid_figure(8, 4, 4, show_dimensions=False)),
                    ("kite", "It has two pairs of congruent adjacent sides, no opposite sides congruent, and perpendicular diagonals.", asymmetric_kite),
                ]
                kind, desc, fig = random.choice(diag_cases)
                self._last = {"figure": fig, "labels": ["A", "B", "C", "D"]}
                return (
                    f"\\text{{Classify the quadrilateral by its most specific name: {desc}}}",
                    f"classify by diagonals {kind}",
                    kind,
                )
            # High D: classify quadrilateral from 4 coordinate vertices.
            ox, oy = random.randint(-3, 3), random.randint(-3, 3)
            coord_cases = [
                ("square", [(ox, oy), (ox + 4, oy), (ox + 4, oy + 4), (ox, oy + 4)], parallelogram_figure(6, 6, show_dimensions=False, kind="rectangle")),
                ("rectangle", [(ox, oy), (ox + 6, oy), (ox + 6, oy + 3), (ox, oy + 3)], parallelogram_figure(8, 4, show_dimensions=False, kind="rectangle")),
                ("rhombus", [(ox, oy), (ox + 3, oy + 4), (ox + 8, oy + 4), (ox + 5, oy)], parallelogram_figure(6, 6, show_dimensions=False, kind="rhombus")),
                ("parallelogram", [(ox, oy), (ox + 5, oy), (ox + 7, oy + 3), (ox + 2, oy + 3)], parallelogram_figure(8, 4, show_dimensions=False, kind="parallelogram")),
                ("isosceles trapezoid", [(ox, oy), (ox + 6, oy), (ox + 5, oy + 3), (ox + 1, oy + 3)], trapezoid_figure(8, 4, 4, show_dimensions=False)),
                ("trapezoid", [(ox, oy), (ox + 6, oy), (ox + 5, oy + 3), (ox + 2, oy + 3)], trapezoid_figure(8, 5, 4, show_dimensions=False)),
            ]
            kind, pts, fig = random.choice(coord_cases)
            self._last = {"figure": fig, "labels": ["A", "B", "C", "D"]}
            pts_str = ",\\ ".join(f"({x},{y})" for x, y in pts)
            return (
                f"\\text{{A quadrilateral has vertices }} {pts_str}.\\ "
                f"\\text{{Classify it by its most specific name.}}",
                f"classify coordinate {kind}",
                kind,
            )
        if mode == "regular_polygon_area":
            self._last = {"figure": parallelogram_figure(6, 4, show_dimensions=False, kind="regular_polygon"), "labels": ["A", "B", "C", "D"]}
            if d < 6.0:
                # Every pair satisfies P > 2*pi*a (geometric existence bound for any regular polygon).
                apothem, perimeter = random.choice([(3, 22), (4, 28), (5, 34), (5, 36), (6, 40)])
                return (
                    f"\\text{{A regular polygon has apothem }} {apothem}\\text{{ {unit}}}"
                    f"\\text{{ and perimeter }} {perimeter}\\text{{ {unit}}}.\\ \\text{{Find its area.}}",
                    "regular polygon area",
                    f"{(apothem * perimeter) // 2}\\text{{ {unit}}}^2",
                )
            if d < 14.0:
                # Inverse A = (1/2) a P: given area and apothem, find perimeter (always satisfies P > 2*pi*a).
                apothem = random.randint(4, 10)
                min_p = int(math.ceil(2.0 * math.pi * apothem)) + 2
                if min_p % 2 == 1:
                    min_p += 1
                perimeter = random.randrange(min_p, min_p + 20, 2)
                area = (apothem * perimeter) // 2
                return (
                    f"\\text{{A regular polygon has area }} {area}\\text{{ {unit}}}^2"
                    f"\\text{{ and apothem }} {apothem}\\text{{ {unit}}}.\\ \\text{{Find its perimeter.}}",
                    "regular polygon inverse perimeter",
                    f"{perimeter}\\text{{ {unit}}}",
                )
            # High D: exact area of a regular hexagon or equilateral triangle from side length only.
            if random.choice([True, False]):
                s = random.choice([4, 6, 8, 10, 12])
                coef = (3 * s * s) // 2
                return (
                    f"\\text{{Find the exact area of a regular hexagon with side length }} {s}\\text{{ {unit}}}.",
                    "regular hexagon exact area",
                    rf"{coef}\sqrt{{3}}\text{{ {unit}}}^2",
                )
            s = random.choice([4, 6, 8, 10, 12, 14])
            coef = (s * s) // 4
            return (
                f"\\text{{Find the exact area of an equilateral triangle with side length }} {s}\\text{{ {unit}}}.",
                "equilateral triangle exact area",
                rf"{coef}\sqrt{{3}}\text{{ {unit}}}^2",
            )
        if mode == "similar_polygons":
            from ..diagrams import similar_figures_pair_figure

            if proof_structure is not None:
                scale_lo = int(proof_structure["similarity_ratio_min"])
                scale_hi = max(scale_lo, int(proof_structure["similarity_ratio_max"]))
                scale = random.randint(scale_lo, scale_hi)
            else:
                scale = random.choice([2, 3, 4])
            side = _random_side(settings)
            other = _random_side(settings)
            while other == side:
                other = _random_side(settings)
            style = str(settings.get("prompt_style", "diagram")).strip().lower()
            use_diagram = style not in {
                "description_only",
                "description",
                "text",
                "text_only",
            } and _diagram_enabled(settings)
            if "include_figure" in settings:
                use_diagram = bool(settings["include_figure"]) and _diagram_enabled(settings)

            task = random.choice(["scale_factor", "missing_side", "scale_factor"])
            if task == "scale_factor":
                answer = str(scale)
                if use_diagram:
                    fig = similar_figures_pair_figure(
                        shape="rectangle",
                        small_labels=("A", "B", "C", "D"),
                        large_labels=("E", "F", "G", "H"),
                        small_side_labels={
                            "AB": f"{side} {unit}",
                            "AD": f"{other} {unit}",
                        },
                        large_side_labels={
                            "EF": f"{side * scale} {unit}",
                            "EH": f"{other * scale} {unit}",
                        },
                        aspect=(3.0, 2.0),
                        scale_factor=float(scale),
                        kind="similar_polygons",
                    )
                    prompt = (
                        r"ABCD \sim EFGH.\ "
                        r"\text{The polygons are similar. Find the scale factor "
                        r"from }ABCD\text{ to }EFGH."
                    )
                else:
                    fig = None
                    prompt = (
                        f"\\text{{Two polygons have corresponding side lengths }} {side}\\text{{ and }} {side * scale}"
                        f"\\text{{ and all corresponding angles are congruent. Find the scale factor from the first to the second.}}"
                    )
            else:
                answer = f"{other * scale}\\text{{ {unit}}}"
                if use_diagram:
                    fig = similar_figures_pair_figure(
                        shape="rectangle",
                        small_labels=("A", "B", "C", "D"),
                        large_labels=("E", "F", "G", "H"),
                        small_side_labels={
                            "AB": f"{side} {unit}",
                            "AD": f"{other} {unit}",
                        },
                        large_side_labels={
                            "EF": f"{side * scale} {unit}",
                            "EH": "?",
                        },
                        aspect=(3.0, 2.0),
                        scale_factor=float(scale),
                        kind="similar_polygons",
                    )
                    prompt = r"ABCD \sim EFGH.\ \text{Find the length of } EH."
                else:
                    fig = None
                    prompt = (
                        f"\\text{{Two similar polygons have corresponding sides }} {side}\\text{{ {unit} and }} "
                        f"{side * scale}\\text{{ {unit}. A second side of the smaller is }} {other}\\text{{ {unit}. "
                        f"Find the corresponding larger side.}}"
                    )
            self._last = {
                "figure": fig,
                "labels": ["A", "B", "C", "D", "E", "F", "G", "H"],
            }
            return (
                prompt,
                "similar polygons",
                answer,
            )
        if mode == "proportional_parts":
            if proof_structure is not None:
                ratio_lo = int(proof_structure["similarity_ratio_min"])
                ratio_hi = max(ratio_lo, int(proof_structure["similarity_ratio_max"]))
                ratio = random.randint(ratio_lo, ratio_hi)
            else:
                ratio = random.choice([2, 3, 4])
            small = _random_side(settings)
            self._last = {"figure": triangle_figure(labels, (50, 60, 70)), "labels": labels}
            return (
                f"\\text{{A segment parallel to one side of a triangle creates similar triangles. "
                f"If a corresponding small side is }} {small}\\text{{ {unit}}} "
                f"\\text{{and the scale factor is }} {ratio}\\text{{, find the larger side.}}",
                "proportional parts",
                f"{small * ratio}\\text{{ {unit}}}",
            )
        if mode == "circle_chords":
            r = _random_radius(settings)
            self._last = {"figure": circle_figure(r, unit=unit), "labels": ["O", "A"]}
            # Vary by difficulty: conceptual vs numeric chord-distance relations.
            if proof_structure is not None:
                band = proof_structure["band"]
            else:
                band = _difficulty_tier(settings)
            if band == "hard":
                # Perpendicular from center to chord: half-chord / radius → distance
                half = random.choice([3, 4, 5, 6, 8, 9])
                # Choose radius so distance is a Pythagorean integer when possible
                triples = [(3, 4, 5), (5, 12, 13), (6, 8, 10), (9, 12, 15)]
                a, b, c = random.choice(triples)
                # a = half chord, b = distance, c = radius (or swap a/b)
                if random.random() < 0.5:
                    half, dist, rad = a, b, c
                else:
                    half, dist, rad = b, a, c
                return (
                    rf"\text{{A chord of length }}{2 * half}\text{{ {unit} }} "
                    rf"\text{{is in a circle of radius }}{rad}\text{{ {unit}. }} "
                    rf"\text{{How far is the chord from the center?}}",
                    "chord distance from center",
                    f"{dist}\\text{{ {unit}}}",
                )
            if band == "medium":
                variant = random.choice(["bisect", "congruent_arc", "center_dist"])
                if variant == "bisect":
                    half = random.randint(4, 14)
                    return (
                        rf"\text{{A radius is perpendicular to chord }}\overline{{AB}}\text{{ of length }}{2 * half}\text{{ {unit}. "
                        rf"Find the length of each half of the chord.}}",
                        "perpendicular radius bisects chord",
                        f"{half}\\text{{ {unit}}}",
                    )
                if variant == "congruent_arc":
                    arc_deg = random.choice([50, 65, 72, 80, 95, 110, 124])
                    chord_len = random.randint(5, 15)
                    return (
                        rf"\text{{In a circle, chords }}\overline{{AB}}\text{{ and }}\overline{{CD}}\text{{ both have length }}{chord_len}\text{{ {unit}. "
                        rf"If }} m\widehat{{AB}} = {arc_deg}^\circ,\ \text{{find }} m\widehat{{CD}}.",
                        "congruent chords equal arcs",
                        rf"{arc_deg}^\circ",
                    )
                dist = random.randint(3, 9)
                chord_len = random.randint(6, 16)
                return (
                    rf"\text{{Two chords of a circle are each }}{dist}\text{{ {unit} from the center. "
                    rf"If one chord has length }}{chord_len}\text{{ {unit}, find the length of the other chord.}}",
                    "equidistant chords congruent",
                    f"{chord_len}\\text{{ {unit}}}",
                )
            variant = random.choice(["arc_measure", "chord_bisect", "chord_length"])
            if variant == "arc_measure":
                arc_deg = random.choice([40, 55, 60, 75, 85, 100, 120])
                return (
                    rf"\text{{Two congruent chords }}\overline{{AB}}\text{{ and }}\overline{{CD}}\text{{ lie in the same circle. "
                    rf"If }} m\widehat{{AB}} = {arc_deg}^\circ,\ \text{{find }} m\widehat{{CD}}.",
                    "congruent chords arc measure",
                    rf"{arc_deg}^\circ",
                )
            if variant == "chord_bisect":
                half = random.randint(3, 10)
                return (
                    rf"\text{{A diameter is perpendicular to a chord of length }}{2 * half}\text{{ {unit}. "
                    rf"Find the length of each bisected segment of the chord.}}",
                    "diameter bisects chord",
                    f"{half}\\text{{ {unit}}}",
                )
            chord_len = random.randint(4, 14)
            return (
                rf"\text{{In a circle, }} m\widehat{{AB}} = m\widehat{{CD}}.\text{{ If }} AB = {chord_len}\text{{ {unit}, find }} CD.",
                "congruent arcs chord length",
                f"{chord_len}\\text{{ {unit}}}",
            )
        if mode == "tangents":
            r = _random_radius(settings)
            self._last = {"figure": circle_figure(r, unit=unit), "labels": ["O", "A"]}
            if proof_structure is not None:
                band = proof_structure["band"]
            else:
                band = _difficulty_tier(settings)
            if band == "hard":
                variant = random.choice(["pythag", "two_tangents_eq"])
                if variant == "pythag":
                    rad, tang, dist = random.choice([(3, 4, 5), (5, 12, 13), (6, 8, 10), (8, 15, 17), (9, 12, 15)])
                    if random.choice([True, False]):
                        return (
                            rf"\text{{A tangent segment from point }}P\text{{ to a circle of radius }}{rad}\text{{ {unit} has length }}{tang}\text{{ {unit}. "
                            rf"Find the distance from }}P\text{{ to the center of the circle.}}",
                            "tangent pythagorean hypotenuse",
                            f"{dist}\\text{{ {unit}}}",
                        )
                    return (
                        rf"\text{{Point }}P\text{{ is }}{dist}\text{{ {unit} from the center of a circle of radius }}{rad}\text{{ {unit}. "
                        rf"Find the length of the tangent segment from }}P\text{{ to the circle.}}",
                        "tangent pythagorean leg",
                        f"{tang}\\text{{ {unit}}}",
                    )
                x_val = random.randint(3, 12)
                coef = random.choice([2, 3, 4])
                const = random.randint(1, 9)
                rhs = coef * x_val + const
                return (
                    rf"\text{{Two tangent segments from an external point measure }} {coef}x + {const}\text{{ {unit} "
                    rf"and }}{rhs}\text{{ {unit}. Find }} x.",
                    "two tangents equation",
                    str(x_val),
                )
            if band == "medium":
                rad, tang, dist = random.choice([(3, 4, 5), (6, 8, 10), (5, 12, 13)])
                if random.choice([True, False]):
                    return (
                        rf"\text{{A tangent segment from point }}P\text{{ to a circle of radius }}{rad}\text{{ {unit} has length }}{tang}\text{{ {unit}. "
                        rf"Find the distance from }}P\text{{ to the center.}}",
                        "tangent right triangle",
                        f"{dist}\\text{{ {unit}}}",
                    )
                a = random.randint(5, 18)
                return (
                    rf"\text{{Two tangent segments }}\overline{{PA}}\text{{ and }}\overline{{PB}}\text{{ are drawn from external point }}P\text{{ to a circle. "
                    rf"If }} PA = {a}\text{{ {unit}, find }} PB.",
                    "two tangents equal",
                    f"{a}\\text{{ {unit}}}",
                )
            variant = random.choice(["two_tangents", "pythag_easy", "right_angle"])
            if variant == "two_tangents":
                a = random.randint(4, 15)
                return (
                    rf"\text{{Two tangent segments }}\overline{{PA}}\text{{ and }}\overline{{PB}}\text{{ meet a circle from point }}P. "
                    rf"\text{{If }} PA = {a}\text{{ {unit}, find }} PB.",
                    "two tangents equal",
                    f"{a}\\text{{ {unit}}}",
                )
            if variant == "pythag_easy":
                rad, tang, dist = random.choice([(3, 4, 5), (6, 8, 10)])
                return (
                    rf"\text{{A radius of length }}{rad}\text{{ {unit} meets a tangent of length }}{tang}\text{{ {unit} at a right angle. "
                    rf"Find the distance from the center to the external endpoint.}}",
                    "tangent triangle distance",
                    f"{dist}\\text{{ {unit}}}",
                )
            return (
                rf"\text{{A radius of length }}{r}\text{{ {unit} meets a tangent line at the point of tangency. "
                rf"What is the measure of the angle formed?}}",
                "radius tangent angle",
                r"90^\circ",
            )
        if mode == "secant_tangent":
            self._last = {"figure": circle_figure(5, unit=unit), "labels": ["O", "A"]}
            if d < 6.0:
                outside, whole, other_whole, x_ans = random.choice([
                    (3, 12, 9, 4),
                    (4, 15, 10, 6),
                    (5, 16, 10, 8),
                    (4, 18, 12, 6),
                    (6, 15, 18, 5),
                ])
                return (
                    f"\\text{{Two secants from an external point have outside and whole lengths }} {outside}, {whole}"
                    f"\\text{{ and }} x, {other_whole}.\\ \\text{{Find }}x.",
                    "secant segment theorem",
                    str(x_ans),
                )
            if d < 14.0:
                # Tangent-secant theorem: t^2 = outside * whole.
                outside, whole, tang = random.choice([
                    (4, 9, 6),
                    (4, 16, 8),
                    (4, 25, 10),
                    (9, 16, 12),
                    (8, 18, 12),
                    (9, 25, 15),
                ])
                inside = whole - outside
                return (
                    f"\\text{{A tangent and a secant are drawn from an external point to a circle. "
                    f"The secant has external segment }} {outside} \\text{{ and internal chord }} {inside}.\\ "
                    f"\\text{{Find the length of the tangent segment.}}",
                    "tangent-secant theorem",
                    str(tang),
                )
            # High D: tangent-secant solving for internal chord x, or two secants with internal chords.
            if random.choice([True, False]):
                outside, whole, tang = random.choice([
                    (4, 9, 6),
                    (4, 16, 8),
                    (5, 20, 10),
                    (6, 24, 12),
                    (9, 16, 12),
                    (8, 18, 12),
                ])
                x_ans = whole - outside
                return (
                    f"\\text{{A tangent of length }} {tang} \\text{{ and a secant with external segment }} {outside} "
                    f"\\text{{ and internal chord }} x \\text{{ meet outside a circle. Find }} x.",
                    "tangent-secant solve internal chord",
                    str(x_ans),
                )
            a_out, a_in, b_out, b_in = random.choice([
                (4, 11, 5, 7),   # 4*15 = 60 = 5*12
                (6, 10, 4, 20),  # 6*16 = 96 = 4*24
                (5, 13, 6, 9),   # 5*18 = 90 = 6*15
                (4, 14, 6, 6),   # 4*18 = 72 = 6*12
                (6, 14, 8, 7),   # 6*20 = 120 = 8*15
            ])
            return (
                f"\\text{{Two secants meet outside a circle. The first has external segment }} {a_out} "
                f"\\text{{ and internal chord }} {a_in}.\\ \\text{{The second has external segment }} {b_out} "
                f"\\text{{ and internal chord }} x.\\ \\text{{Find }} x.",
                "two secants internal chord",
                str(b_in),
            )
        if mode == "circle_segments":
            self._last = {"figure": circle_figure(5, unit=unit), "labels": ["O", "A"]}
            if d < 6.0:
                a, b, c, x_ans = random.choice([
                    (3, 12, 6, 6),
                    (4, 9, 6, 6),
                    (4, 10, 5, 8),
                    (6, 8, 4, 12),
                    (3, 10, 5, 6),
                ])
                return (
                    f"\\text{{Two chords intersect inside a circle. One chord has segments }} {a}\\text{{ and }} {b}"
                    f"\\text{{; the other has segments }}{c}\\text{{ and }}x.\\ \\text{{Find }}x.",
                    "intersecting chords",
                    str(x_ans),
                )
            if d < 14.0:
                a = random.randint(4, 10)
                b = random.randint(5, 12)
                c = random.choice([3, 5, 7, 8, 9])
                ans_f = Fraction(a * b, c)
                return (
                    f"\\text{{Two chords intersect inside a circle. One chord has segments }} {a}\\text{{ and }} {b}"
                    f"\\text{{; the other has segments }}{c}\\text{{ and }}x.\\ \\text{{Find the exact value of }}x.",
                    "intersecting chords exact fraction",
                    frac_latex(ans_f),
                )
            # High D: algebraic intersecting chords a(x + k) = c * d (always exact integer factorization).
            x_val, k, a, c, d_seg = 6, 4, 3, 5, 6
            for _ in range(50):
                cand_x = random.randint(4, 12)
                cand_k = random.randint(2, 7)
                cand_a = random.choice([3, 4, 5, 6])
                prod = cand_a * (cand_x + cand_k)
                divisors = [
                    div for div in range(2, prod)
                    if prod % div == 0 and div != cand_a and (prod // div) != cand_a and div <= 15
                ]
                if divisors:
                    x_val, k, a = cand_x, cand_k, cand_a
                    c = random.choice(divisors)
                    d_seg = prod // c
                    break
            return (
                f"\\text{{Two chords intersect inside a circle. One chord has segments }} {a} "
                f"\\text{{ and }} x + {k}\\text{{; the other has segments }} {c} \\text{{ and }} {d_seg}.\\ "
                f"\\text{{Find }} x.",
                "intersecting chords algebraic",
                str(x_val),
            )
        if mode == "circle_equation_using":
            h, k, r = random.randint(-5, 5), random.randint(-5, 5), _random_radius(settings)
            self._last = {"figure": circle_figure(r, unit=unit), "labels": ["O", "A"]}
            return (
                f"\\text{{For }} {_circle_equation_latex(h, k, r)},\\text{{ find the radius.}}",
                "circle equation radius",
                str(r),
            )
        if mode == "circle_equation_writing":
            h, k, r = random.randint(-5, 5), random.randint(-5, 5), _random_radius(settings)
            self._last = {"figure": circle_figure(r, unit=unit), "labels": ["O", "A"]}
            return (
                f"\\text{{Write the equation of the circle with center }} ({h},{k}) "
                f"\\text{{and radius }} {r}.",
                "circle standard equation",
                _circle_equation_latex(h, k, r),
            )
        if mode == "transformations":
            raise RuntimeError(
                "geo_transformations uses GeometricTransformationsFramework; "
                "do not call RemainingGeometryFramework('transformations')."
            )

        # Construction modes: figure dimensions climb with continuous geometry knobs.
        angle_lo = int(settings.get("angle_min", 20))
        angle_hi = max(angle_lo + 10, int(settings.get("angle_max", 120)))
        construct_angle = random.randrange(angle_lo, angle_hi + 1, 5) if angle_hi > angle_lo else 60
        if construct_angle <= 0:
            construct_angle = 60
        construct_r = _random_radius(settings)
        side_lo = max(1, int(settings.get("side_min", 3)))
        side_hi = max(side_lo, int(settings.get("side_max", 12)))
        length = random.randint(side_lo, side_hi)
        ang_a = random.randint(35, 70)
        ang_b = random.randint(35, min(80, 145 - ang_a))
        ang_c = 180 - ang_a - ang_b
        tri_angles = (ang_a, ang_b, ang_c)
        verts = random.sample(list("ABCDEFGH"), 3)
        va, vb, vc = verts

        if mode == "construction_segments":
            self._last = {
                "figure": segment_figure(length, labels=("A", "B"), show_length=True, unit=unit),
                "labels": ["A", "B"],
            }
            return (
                rf"\text{{Construct a segment congruent to the given segment of length }}"
                rf"{length}\text{{ {unit}. What is the length of the constructed segment?}}",
                "construction segments",
                rf"{length}\text{{ {unit}}}",
            )
        if mode == "construction_perpendicular":
            self._last = {
                "figure": angle_figure("A", "B", "C", 90, show_measure=True),
                "labels": ["A", "B", "C"],
            }
            return (
                rf"\text{{A perpendicular is constructed to a segment of length }}"
                rf"{length}\text{{ {unit}. What is the measure of the angle formed?}}",
                "construction perpendicular",
                rf"90{symbol}",
            )
        if mode == "construction_angles":
            self._last = {
                "figure": angle_figure("A", "B", "C", construct_angle, show_measure=True),
                "labels": ["A", "B", "C"],
            }
            return (
                rf"\text{{Construct an angle congruent to the given angle of }}"
                rf"{construct_angle}{symbol}\text{{. What is its measure?}}",
                "construction angles",
                rf"{construct_angle}{symbol}",
            )
        if mode == "construction_triangles":
            self._last = {
                "figure": triangle_figure(labels, tri_angles),
                "labels": labels,
            }
            if d < 6.0:
                return (
                    rf"\text{{A triangle congruent to the given triangle has two angles of }}"
                    rf"{ang_a}{symbol}\text{{ and }}{ang_b}{symbol}"
                    rf"\text{{. What is the third angle?}}",
                    "construction triangles",
                    rf"{ang_c}{symbol}",
                )
            if d < 14.0:
                if random.choice([True, False]):
                    s1 = random.randint(4, 10)
                    s2 = random.randint(4, 10)
                    s3 = random.randint(abs(s1 - s2) + 1, s1 + s2 - 1)
                    return (
                        rf"\text{{Can a triangle be constructed with side lengths }}"
                        rf"{s1}\text{{ {unit}, }}{s2}\text{{ {unit}, and }}{s3}\text{{ {unit}?}}",
                        "construction triangle inequality yes",
                        "yes",
                    )
                s1 = random.randint(3, 8)
                s2 = random.randint(3, 8)
                s3 = s1 + s2 + random.randint(0, 4)
                return (
                    rf"\text{{Can a triangle be constructed with side lengths }}"
                    rf"{s1}\text{{ {unit}, }}{s2}\text{{ {unit}, and }}{s3}\text{{ {unit}?}}",
                    "construction triangle inequality no",
                    "no",
                )
            # High D: algebraic angles in a constructed congruent triangle.
            x_val = random.randint(10, 22)
            a_c, b_c = random.choice([(2, 3), (3, 4), (2, 4), (3, 2)])
            ang3 = random.randint(32, 68)
            k1 = random.randint(-8, 12)
            k2 = (180 - ang3) - (a_c + b_c) * x_val - k1
            m1 = a_c * x_val + k1
            m2 = b_c * x_val + k2
            while m1 <= 15 or m2 <= 15:
                x_val = random.randint(10, 18)
                k1 = random.randint(-4, 10)
                k2 = (180 - ang3) - (a_c + b_c) * x_val - k1
                m1 = a_c * x_val + k1
                m2 = b_c * x_val + k2
            e1 = format_linear_latex(a_c, k1)
            e2 = format_linear_latex(b_c, k2)
            return (
                rf"\text{{A constructed triangle has angles }} ({e1}){symbol},\ "
                rf"({e2}){symbol},\ \text{{and }} {ang3}{symbol}.\ \text{{Find }} x.",
                "construction triangles algebraic",
                str(x_val),
            )
        if mode == "construction_medians":
            self._last = {
                "figure": triangle_figure([va, vb, vc], tri_angles),
                "labels": [va, vb, vc],
            }
            if d < 6.0:
                return (
                    rf"\text{{In }}\triangle {va}{vb}{vc},\ M\text{{ is the midpoint of }}"
                    rf"\overline{{{vb}{vc}}}.\ \text{{Name the median from }}{va}.",
                    "construction medians",
                    rf"\overline{{{va}M}}",
                )
            if d < 14.0:
                half = random.randint(4, 14)
                return (
                    rf"\text{{In }}\triangle {va}{vb}{vc},\ \overline{{{va}M}}\text{{ is the constructed median to }}"
                    rf"\overline{{{vb}{vc}}}.\ \text{{If }} {vb}{vc} = {2 * half}\text{{ {unit}, find }} {vb}M.",
                    "construction medians bisected length",
                    rf"{half}\text{{ {unit}}}",
                )
            # High D: constructed centroid 2:1 ratio on median.
            gm = random.randint(3, 12)
            ag = 2 * gm
            am = 3 * gm
            if random.choice([True, False]):
                return (
                    rf"\text{{In }}\triangle {va}{vb}{vc},\ M\text{{ is the midpoint of }}\overline{{{vb}{vc}}}\text{{ and the medians meet at centroid }} G.\ "
                    rf"\text{{If median }} {va}M = {am}\text{{ {unit}, find }} {va}G.",
                    "construction medians centroid AG",
                    rf"{ag}\text{{ {unit}}}",
                )
            return (
                rf"\text{{In }}\triangle {va}{vb}{vc},\ M\text{{ is the midpoint of }}\overline{{{vb}{vc}}}\text{{ and the medians meet at centroid }} G.\ "
                rf"\text{{If }} {va}G = {ag}\text{{ {unit}, find the full median length }} {va}M.",
                "construction medians centroid full",
                rf"{am}\text{{ {unit}}}",
            )
        if mode == "construction_altitudes":
            self._last = {
                "figure": triangle_figure([va, vb, vc], tri_angles),
                "labels": [va, vb, vc],
            }
            if d < 6.0:
                return (
                    rf"\text{{In }}\triangle {va}{vb}{vc},\ H\text{{ is the foot of the altitude from }}"
                    rf"{va}\text{{ to }}\overline{{{vb}{vc}}}.\ \text{{Name that altitude.}}",
                    "construction altitudes",
                    rf"\overline{{{va}H}}",
                )
            if d < 14.0:
                acute = random.randint(24, 68)
                other = 90 - acute
                return (
                    rf"\text{{In }}\triangle {va}{vb}{vc},\ \overline{{{va}H}}\text{{ is the constructed altitude to }}"
                    rf"\overline{{{vb}{vc}}}.\ \text{{If }} m\angle {vb} = {acute}{symbol},\ \text{{find }} m\angle {vb}{va}H.",
                    "construction altitudes right triangle angle",
                    rf"{other}{symbol}",
                )
            # High D: altitude splits into right triangle — use Pythagorean triple or area.
            leg1, leg2, hyp = random.choice([(3, 4, 5), (5, 12, 13), (6, 8, 10), (8, 15, 17), (9, 12, 15)])
            return (
                rf"\text{{In }}\triangle {va}{vb}{vc},\ \overline{{{va}H}}\text{{ is the constructed altitude to }}"
                rf"\overline{{{vb}{vc}}}.\ \text{{If }} {va}H = {leg1}\text{{ {unit} and }} {vb}H = {leg2}\text{{ {unit}, "
                rf"find }} {va}{vb}.",
                "construction altitudes pythagorean",
                rf"{hyp}\text{{ {unit}}}",
            )
        if mode == "construction_bisectors":
            half = construct_angle / 2
            half_s = str(int(half)) if float(half).is_integer() else f"{half:g}"
            self._last = {
                "figure": angle_figure("A", "B", "C", construct_angle, show_measure=True),
                "labels": ["A", "B", "C"],
            }
            return (
                rf"\text{{An angle bisector splits the given }}"
                rf"{construct_angle}{symbol}\text{{ angle into two congruent angles. "
                rf"What is the measure of each angle?}}",
                "construction bisectors",
                rf"{half_s}{symbol}",
            )
        if mode == "construction_circles":
            r = construct_r
            self._last = {"figure": circle_figure(r, unit=unit), "labels": ["O", "A"]}
            if proof_structure is not None:
                band = proof_structure["band"]
            else:
                band = _difficulty_tier(settings)
            if band == "hard":
                return (
                    rf"\text{{Using compass and straightedge, copy a segment of length }}"
                    rf"{r}\text{{ {unit} as a radius from center }}O."
                    rf"\text{{ What is the radius of the circle constructed?}}",
                    "construction circles",
                    rf"{r}\text{{ {unit}}}",
                )
            if band == "medium":
                return (
                    rf"\text{{A compass opened to }}{r}\text{{ {unit} is swung about a center, "
                    rf"creating all points at that fixed distance. What is the radius of the circle?}}",
                    "construction circles",
                    rf"{r}\text{{ {unit}}}",
                )
            return (
                rf"\text{{The construction draws a circle with the given center and radius }}"
                rf"{r}\text{{ {unit}. What is the radius of the circle?}}",
                "construction circles",
                rf"{r}\text{{ {unit}}}",
            )
        raise RuntimeError(f"unknown construction mode: {mode}")

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return {}

    def build_question_metadata(self, settings: dict, **_: Any) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        fig = last.get("figure")
        if fig is None:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="composite",
            labels=last["labels"],
            dimensions={},
            diagram=fig if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None:
            meta.update(sample.to_metadata_extras())
            if sample.diagram_spec.get("diagram_svg") and "diagram_svg" not in meta:
                meta["diagram_svg"] = sample.diagram_spec["diagram_svg"]
        return meta
