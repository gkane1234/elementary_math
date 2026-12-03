"""Geometry figure framework — angles, triangles, circles, and measurement prompts."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Literal

from .base import QuestionFramework
from ..core.metadata import DiagramSpec, question_metadata
from ..diagrams import (
    GeometryFigure,
    angle_figure,
    circle_figure,
    parallelogram_figure,
    right_triangle_figure,
    segment_figure,
    starter_ray_figure,
    trapezoid_figure,
    triangle_base_height_figure,
    triangle_figure,
)
from ..generators.utils import format_measurement_text, format_with_unit, random_int_range, unit_latex

FigureType = Literal[
    "triangle",
    "square",
    "rectangle",
    "rhombus",
    "parallelogram",
    "trapezoid",
    "kite",
    "circle",
    "prism",
    "cylinder",
    "sphere",
    "composite",
]

_ANGLE_LABELS = ["A", "B", "C", "D", "E", "F", "G", "H"]
_TRIANGLE_LABELS = ["A", "B", "C"]


def _piece_degree_label(degrees: int) -> str:
    return f"{int(degrees)}°"


def _random_adjacent_pieces(
    settings: dict,
    *,
    n: int,
    total_cap: int = 170,
    min_piece: int = 12,
) -> list[int]:
    """Split a random total into ``n`` positive integer pieces."""
    lo, hi = _bounds(settings, "angle_min", "angle_max", 10, 170)
    lo = max(min_piece * n, min(lo, total_cap))
    hi = max(lo, min(hi, total_cap))
    total = random.randint(lo, hi)
    # Leave a small buffer so each piece stays classroom-readable.
    remaining = total
    pieces: list[int] = []
    for i in range(n - 1):
        left = n - i
        max_here = remaining - min_piece * (left - 1)
        min_here = min_piece
        # Bias mid-size pieces so later ones are not tiny leftovers.
        prefer_hi = max(min_here, min(max_here, remaining // left + 8))
        pieces.append(random.randint(min_here, prefer_hi))
        remaining -= pieces[-1]
    pieces.append(remaining)
    random.shuffle(pieces)
    return pieces


def _split_fixed_total(total: int, n: int, *, min_piece: int = 12) -> list[int]:
    """Split ``total`` into ``n`` integers each at least ``min_piece``."""
    if n < 1:
        raise ValueError("n must be positive")
    if total < min_piece * n:
        # Fallback: shrink piece floor just enough to fit.
        min_piece = max(1, total // n)
    pieces: list[int] = []
    remaining = total
    for i in range(n - 1):
        left = n - i
        hi = remaining - min_piece * (left - 1)
        lo = min_piece
        pieces.append(random.randint(lo, max(lo, hi)))
        remaining -= pieces[-1]
    pieces.append(remaining)
    random.shuffle(pieces)
    return pieces


def _geo_local(settings: dict) -> dict:
    """Apply continuous geometry knobs when ``difficulty`` is set."""
    from question_engine.settings.params import apply_geometry_continuous_knobs

    return apply_geometry_continuous_knobs(settings)


def _find_measure_from_diagram(
    settings: dict,
) -> tuple[str, str, str, dict[str, Any]]:
    """Build a multi-ray labeled figure where the target requires combining pieces.

    Returns ``(prompt_latex, topic_tag, answer, last_state)``.
    """
    from ..diagrams import adjacent_angles_figure
    from question_engine.settings.params import geometry_angle_structure_from_continuous

    settings = _geo_local(settings)
    structure = geometry_angle_structure_from_continuous(settings)
    tier = _difficulty_tier(settings)
    symbol = _angle_symbol(settings)

    if structure is not None:
        n_pieces = random.randint(structure["piece_min"], structure["piece_max"])
        mode = random.choice(list(structure["modes"]))
        total_cap = int(structure["total_cap"])
        hardish = structure["difficulty"] >= 10.0
        easyish = structure["difficulty"] < 4.0
    elif tier == "easy":
        n_pieces = 2
        mode = random.choice(["sum", "sum", "subtract"])
        total_cap = 165
        hardish = False
        easyish = True
    elif tier == "medium":
        n_pieces = random.choice([2, 3, 3])
        mode = random.choice(["sum", "subtract", "sum_span"])
        total_cap = 165
        hardish = False
        easyish = False
    else:
        n_pieces = random.choice([3, 4, 4])
        mode = random.choice(["sum_span", "subtract_span", "sum_span", "crowded_sum"])
        total_cap = 175
        hardish = True
        easyish = False

    # Straight / right totals for subtract variants.
    shell = None
    if mode in {"subtract", "subtract_span"} and random.random() < (
        0.45 if not easyish else 0.35
    ):
        shell = random.choice(["straight", "right"])
        if shell == "right":
            n_pieces = min(n_pieces, 3)

    if shell == "straight":
        pieces = _split_fixed_total(180, n_pieces, min_piece=15)
    elif shell == "right":
        pieces = _split_fixed_total(90, n_pieces, min_piece=12)
    else:
        pieces = _random_adjacent_pieces(settings, n=n_pieces, total_cap=total_cap)

    n_pieces = len(pieces)
    tip_count = n_pieces + 1
    needed = tip_count + 1  # tips + vertex
    pool = random.sample(_ANGLE_LABELS, needed)
    vertex = pool[0]
    tips = pool[1:]

    def _pick_span(min_width: int = 2) -> tuple[int, int]:
        width = min_width
        if n_pieces > min_width and random.random() < 0.55:
            width = random.randint(min_width, n_pieces)
        start = random.randint(0, n_pieces - width)
        return start, start + width

    # Decide the asked span [start, end) over piece indices.
    if mode in {"sum", "crowded_sum"} and n_pieces == 2:
        ask_start, ask_end = 0, n_pieces
        answer_val = sum(pieces)
        piece_marks: list[str | None] = [_piece_degree_label(p) for p in pieces]
        span_marks: list[tuple[int, int, str]] = [(0, n_pieces, "?")]
    elif mode == "sum" and n_pieces >= 3:
        ask_start, ask_end = 0, n_pieces
        answer_val = sum(pieces)
        piece_marks = [_piece_degree_label(p) for p in pieces]
        span_marks = [(0, n_pieces, "?")]
    elif mode in {"sum_span", "crowded_sum"}:
        # Hard always combines 2+ pieces; prefer a proper sub-span when denser.
        min_w = 2 if n_pieces >= 2 else 1
        if hardish and n_pieces >= 3 and random.random() < 0.7:
            ask_start, ask_end = _pick_span(2)
            if ask_end - ask_start == n_pieces:
                ask_start, ask_end = 0, n_pieces - 1  # leave one distractor piece
                if ask_end - ask_start < 2:
                    ask_start, ask_end = 0, n_pieces
        else:
            ask_start, ask_end = _pick_span(min_w)
        answer_val = sum(pieces[ask_start:ask_end])
        piece_marks = [_piece_degree_label(p) for p in pieces]
        span_marks = [(ask_start, ask_end, "?")]
        if hardish and ask_end - ask_start < n_pieces and random.random() < 0.55:
            span_marks.append((0, n_pieces, _piece_degree_label(sum(pieces))))
    else:
        # subtract / subtract_span: hide one piece (or a proper sub-span);
        # complementary pieces stay labeled so the figure is solvable.
        if hardish or (
            mode == "subtract_span" and n_pieces >= 3 and random.random() < 0.6
        ):
            # Leave at least one labeled piece outside the ask.
            max_width = max(1, n_pieces - 1)
            width = 2 if n_pieces >= 3 else 1
            if max_width >= 2 and hardish:
                width = random.randint(2, max_width)
            elif max_width >= 2 and random.random() < 0.5:
                width = random.randint(2, max_width)
            ask_start = random.randint(0, n_pieces - width)
            ask_end = ask_start + width
        else:
            miss = random.randrange(n_pieces)
            ask_start, ask_end = miss, miss + 1
        answer_val = sum(pieces[ask_start:ask_end])
        piece_marks = []
        for i, p in enumerate(pieces):
            if ask_start <= i < ask_end:
                piece_marks.append("?" if ask_end - ask_start == 1 else None)
            else:
                piece_marks.append(_piece_degree_label(p))
        span_marks = []
        if ask_end - ask_start > 1:
            span_marks.append((ask_start, ask_end, "?"))
        if shell is None:
            span_marks.append((0, n_pieces, _piece_degree_label(sum(pieces))))
        # Straight / right shells: complementary pieces are labeled; if somehow
        # none were (should not happen), fall back to numeric outer total.
        if shell is not None and not any(
            m is not None and m.endswith("°") for m in piece_marks
        ):
            span_marks.append((0, n_pieces, _piece_degree_label(sum(pieces))))

    use_line = shell == "straight"
    right_tips = (0, n_pieces) if shell == "right" else None
    if "?" not in piece_marks and not any(m[2] == "?" for m in span_marks):
        if ask_end - ask_start == 1:
            piece_marks[ask_start] = "?"
        else:
            span_marks.append((ask_start, ask_end, "?"))

    fig = adjacent_angles_figure(
        [float(p) for p in pieces],
        tip_labels=tips,
        vertex_label=vertex,
        piece_labels=piece_marks,
        span_marks=span_marks,
        use_line_through=use_line,
        right_angle_tips=right_tips,
        kind="adjacent_angles",
    )

    t0, t1 = tips[ask_start], tips[ask_end]
    prompt = (
        f"\\text{{Find }} m\\angle {t0}{vertex}{t1}"
        f"\\text{{ using the diagram.}}"
    )
    answer = f"{answer_val}{symbol}"
    last = {
        "mode": "measure",
        "angle": answer_val,
        "vertex": vertex,
        "p1": t0,
        "p2": t1,
        "labels": [t0, vertex, t1, *tips],
        "figure": fig,
        "pieces": pieces,
        "ask_span": (ask_start, ask_end),
        "combine": ask_end - ask_start >= 2,
    }
    tag = f"find measure from diagram ({mode}, {n_pieces} pieces)"
    return prompt, tag, answer, last


@dataclass
class GeometryFigureSpec:
    """Labeled figure with dimensions for area/volume/measurement items."""

    figure_type: FigureType
    labels: list[str] = field(default_factory=list)
    dimensions: dict[str, float] = field(default_factory=dict)
    unit: str = "cm"

    def to_diagram_spec(self) -> DiagramSpec:
        """Convert to generic ``DiagramSpec`` for client renderers."""
        segments = [
            (self.labels[i], self.labels[i + 1])
            for i in range(len(self.labels) - 1)
        ]
        return DiagramSpec(
            kind=self.figure_type,
            labels=self.labels,
            segments=segments,
            angles=[],
        )


def _bounds(
    settings: dict,
    min_key: str,
    max_key: str,
    default_min: int,
    default_max: int,
) -> tuple[int, int]:
    lo = int(settings.get(min_key, default_min))
    hi = int(settings.get(max_key, default_max))
    if lo > hi:
        lo, hi = hi, lo
    return lo, hi


def _random_in_bounds(
    settings: dict,
    min_key: str,
    max_key: str,
    default_min: int,
    default_max: int,
    *,
    exclude: set[int] | None = None,
) -> int:
    lo, hi = _bounds(settings, min_key, max_key, default_min, default_max)
    return random_int_range(lo, hi, exclude=exclude)


def _measurement_unit(settings: dict) -> str:
    return str(settings.get("measurement_unit", "cm"))


def _angle_unit(settings: dict) -> str:
    return str(settings.get("angle_unit", "degrees"))


def _format_angle(value: float, settings: dict) -> str:
    if _angle_unit(settings) == "radians":
        radians = math.radians(value) if value > 2 * math.pi else value
        return f"{radians:.2f}"
    return str(int(round(value)))


def _angle_symbol(settings: dict) -> str:
    return "rad" if _angle_unit(settings) == "radians" else "^\\circ"


def _random_angle(settings: dict) -> int:
    return _random_in_bounds(_geo_local(settings), "angle_min", "angle_max", 10, 170)


def _difficulty_tier(settings: dict) -> str:
    """EMH band from continuous ``difficulty`` when present, else legacy tier."""
    from .difficulty_budget import settings_difficulty_band

    return settings_difficulty_band(settings, default=8.0)


def _area_side_bounds(settings: dict) -> tuple[int, int]:
    """Modest continuous side bounds for area formulas (effort ≠ magnitude).

    Explicit ``side_min`` / ``side_max`` still win when continuous difficulty is
    absent; with continuous D we interpolate a classroom-readable range.
    """
    from .difficulty_budget import settings_difficulty

    if "difficulty" in settings and settings["difficulty"] is not None:
        try:
            d = float(settings["difficulty"])
        except (TypeError, ValueError):
            d = None
        if d is not None:
            from .difficulty_budget import slide_window

            # Same width, higher floor and ceiling. A capped polynomial stalled
            # and a ceiling-only bump does not change a seeded draw.
            return slide_window(2, 8, d, anchor=0.0, lo_floor=2)
    return _bounds(settings, "side_min", "side_max", 3, 20)


def _want_half_product_area(settings: dict) -> bool:
    """Whether area should be a half-integer (bh odd / (b1+b2)h odd)."""
    from .difficulty_budget import settings_difficulty

    d = settings_difficulty(settings, default=8.0)
    if d < 4:
        p = 0.05
    elif d < 8:
        p = 0.25
    elif d < 12:
        p = 0.45
    elif d < 18:
        p = 0.7
    else:
        p = 0.9
    return random.random() < p


def _sample_pair_for_half(
    settings: dict,
    *,
    want_half: bool | None = None,
) -> tuple[int, int]:
    """Two positive integers whose product is odd iff ``want_half``."""
    if want_half is None:
        want_half = _want_half_product_area(settings)
    lo, hi = _area_side_bounds(settings)
    for _ in range(60):
        a = random.randint(lo, hi)
        b = random.randint(lo, hi)
        odd = (a * b) % 2 == 1
        if odd == want_half:
            return a, b
    return random.randint(lo, hi), random.randint(lo, hi)


def _angle_task_mode(settings: dict) -> str:
    """Draw vs measure for ``geo_angles``; both appear regularly.

    Easy slightly favors draw; hard slightly favors measure. Override with
    ``angle_task_mode`` = ``draw`` | ``measure``.
    """
    override = settings.get("angle_task_mode") or settings.get("task_mode")
    if override in {"draw", "measure"}:
        return str(override)
    draw_p = {"easy": 0.55, "medium": 0.48, "hard": 0.40}.get(
        _difficulty_tier(settings), 0.48
    )
    return "draw" if random.random() < draw_p else "measure"


def _random_draw_angle(settings: dict) -> int:
    """Protractor-friendly measures; continuous D sets step, else EMH tier."""
    from question_engine.settings.params import geometry_angle_structure_from_continuous

    settings = _geo_local(settings)
    structure = geometry_angle_structure_from_continuous(settings)
    if structure is not None:
        step = max(1, int(structure.get("protractor_step", 1)))
        lo, hi = structure["angle_min"], structure["angle_max"]
        if step <= 1:
            return random.randint(max(1, lo), min(179, hi))
        start = ((lo + step - 1) // step) * step
        candidates = [n for n in range(start, hi + 1, step) if 1 <= n <= 179]
        if not candidates:
            return _random_angle(settings)
        return random.choice(candidates)
    tier = _difficulty_tier(settings)
    if tier == "hard":
        return _random_angle(settings)
    lo, hi = _bounds(settings, "angle_min", "angle_max", 10, 170)
    step = 10 if tier == "easy" else 5
    start = ((lo + step - 1) // step) * step
    candidates = [n for n in range(start, hi + 1, step) if 1 <= n <= 179]
    if not candidates:
        return _random_angle(settings)
    return random.choice(candidates)


def _random_side(settings: dict) -> int:
    return _random_in_bounds(_geo_local(settings), "side_min", "side_max", 3, 20)


def _random_radius(settings: dict) -> int:
    return _random_in_bounds(_geo_local(settings), "radius_min", "radius_max", 2, 15)


def _random_similarity_ratio(settings: dict) -> int:
    return _random_in_bounds(
        _geo_local(settings), "similarity_ratio_min", "similarity_ratio_max", 2, 5
    )


def _random_coord(settings: dict) -> int:
    return _random_in_bounds(_geo_local(settings), "coord_min", "coord_max", -8, 8)


def _pythagorean_triple(max_leg: int) -> tuple[int, int, int]:
    triples = [
        (3, 4, 5),
        (5, 12, 13),
        (8, 15, 17),
        (7, 24, 25),
        (9, 40, 41),
        (6, 8, 10),
        (9, 12, 15),
        (12, 16, 20),
        (15, 20, 25),
    ]
    valid = [triple for triple in triples if max(triple[:2]) <= max_leg]
    if not valid:
        a = random.randint(3, max(3, max_leg // 2))
        b = random.randint(a + 1, max_leg)
        c = int(math.sqrt(a * a + b * b))
        while c * c != a * a + b * b:
            a = random.randint(3, max(3, max_leg // 2))
            b = random.randint(a + 1, max_leg)
            c = int(math.sqrt(a * a + b * b))
        return a, b, c
    return random.choice(valid)


def _classify_angle(degrees: int) -> str:
    if degrees == 90:
        return "right"
    if degrees < 90:
        return "acute"
    if degrees < 180:
        return "obtuse"
    return "straight"


def _figure_metadata(
    settings: dict,
    *,
    figure_type: FigureType,
    labels: list[str],
    dimensions: dict[str, float],
    diagram: GeometryFigure | None = None,
) -> dict[str, Any]:
    figure = GeometryFigureSpec(
        figure_type=figure_type,
        labels=labels,
        dimensions=dimensions,
        unit=_measurement_unit(settings),
    )
    meta: dict[str, Any] = {
        "figure_spec": {
            "figure_type": figure.figure_type,
            "labels": figure.labels,
            "dimensions": figure.dimensions,
            "unit": figure.unit,
        },
    }
    include = bool(settings.get("include_diagram", True))
    if include and diagram is not None:
        meta.update(diagram.to_metadata())
    elif include:
        meta["diagram_spec"] = figure.to_diagram_spec()
    return question_metadata(**meta)


def _diagram_enabled(settings: dict) -> bool:
    return bool(settings.get("include_diagram", True))


class GeometryFramework(QuestionFramework):
    """Shared batch generation for geometry measurement types."""

    quantity: str = "area"

    def __init__(self, *, figure_type: FigureType = "rectangle", quantity: str = "area"):
        self.figure_type = figure_type
        self.quantity = quantity

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return _figure_metadata(
            settings,
            figure_type=self.figure_type,
            labels=["A", "B", "C", "D"],
            dimensions={"length": 8.0, "width": 5.0},
        )

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        raise NotImplementedError(
            "GeometryFramework.build_prompt is a skeleton. "
            f"Implement formula for {self.figure_type} {self.quantity}."
        )


class AnglesFramework(GeometryFramework):
    """Draw an angle of a given measure, or find a measure from a labeled diagram."""

    def __init__(self, *, figure_type: FigureType = "composite", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        mode = _angle_task_mode(settings)
        vertex, p1, p2 = random.sample(_ANGLE_LABELS, 3)
        symbol = _angle_symbol(settings)

        if mode == "draw":
            angle = _random_draw_angle(settings)
            formatted = _format_angle(angle, settings)
            answer = f"{formatted}{symbol}"
            # Text-only, labeled prompt, or starter ray (never a completed °-labeled angle).
            variant = random.choice(("text", "named", "ray"))
            if variant == "text":
                prompt = (
                    f"\\text{{Draw an angle that measures }} {formatted}{symbol}."
                )
                figure = None
                labels = []
            elif variant == "named":
                prompt = (
                    f"\\text{{Draw }} \\angle {p1}{vertex}{p2}"
                    f"\\text{{ so that }} m\\angle {p1}{vertex}{p2} = {formatted}{symbol}."
                )
                figure = None
                labels = [p1, vertex, p2]
            else:
                prompt = (
                    f"\\text{{Ray }} {vertex}{p1}\\text{{ is drawn. Draw ray }} "
                    f"{vertex}{p2}\\text{{ so that }} "
                    f"m\\angle {p1}{vertex}{p2} = {formatted}{symbol}."
                )
                figure = starter_ray_figure(vertex, p1)
                labels = [vertex, p1, p2]
            self._last = {
                "mode": "draw",
                "angle": angle,
                "vertex": vertex,
                "p1": p1,
                "p2": p2,
                "labels": labels,
                "figure": figure,
            }
            return prompt, f"draw angle {angle}", answer

        # Measure-from-diagram: labeled multi-ray figure (sum / subtract), not a lone unmarked angle.
        prompt, tag, answer, last = _find_measure_from_diagram(settings)
        self._last = last
        return prompt, tag, answer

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
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="composite",
            labels=list(last.get("labels") or [last["p1"], last["vertex"], last["p2"]]),
            dimensions={"angle_deg": float(last["angle"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class ClassifyingAnglesFramework(GeometryFramework):
    """Classify an angle as acute, right, obtuse, or straight."""

    def __init__(self, *, figure_type: FigureType = "composite", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty
        from ..diagrams.figure_families import sample_figure_from_settings

        settings = _geo_local(settings)
        d = settings_difficulty(settings, default=6.0)
        vertex, p1, p2 = random.sample(_ANGLE_LABELS, 3)
        symbol = _angle_symbol(settings)

        if d < 6.0:
            choices = [25, 30, 40, 45, 55, 60, 75, 115, 120, 135, 145, 150, 160]
            if bool(settings.get("allow_right", True)):
                choices.extend([90, 90])
            angle = random.choice(choices)
            sample = sample_figure_from_settings(
                "angle_rays", settings, measure_deg=float(angle), show_measure=True
            )
            base_deg = float(sample.params.get("base_deg", 15.0))
            prompt = (
                f"\\text{{Classify }} \\angle {p1}{vertex}{p2}"
                f"\\text{{ as acute, right, obtuse, or straight.}}"
            )
            answer = _classify_angle(angle)
        elif d < 14.0:
            # Near-boundary measures (81-99, 171-180) testing precise angle classification.
            choices = [82, 85, 88, 89, 91, 92, 95, 98, 172, 175, 179, 180]
            if bool(settings.get("allow_right", True)):
                choices.extend([90, 90])
            angle = random.choice(choices)
            sample = sample_figure_from_settings(
                "angle_rays", settings, measure_deg=float(angle), show_measure=True
            )
            base_deg = float(sample.params.get("base_deg", 15.0))
            prompt = (
                f"\\text{{An angle }} \\angle {p1}{vertex}{p2} \\text{{ measures }} "
                f"{angle}{symbol}.\\ \\text{{Classify }} \\angle {p1}{vertex}{p2}"
                f"\\text{{ as acute, right, obtuse, or straight.}}"
            )
            answer = _classify_angle(angle)
        else:
            # High D: classify a combined angle or algebraic angle measure after evaluating.
            if random.choice([True, False]):
                part_a = random.randint(24, 95)
                part_b = random.randint(24, min(95, 180 - part_a))
                angle = part_a + part_b
                prompt = (
                    f"\\text{{Two adjacent angles measuring }} {part_a}{symbol} "
                    f"\\text{{ and }} {part_b}{symbol} \\text{{ form }} \\angle {p1}{vertex}{p2}.\\ "
                    f"\\text{{Classify }} \\angle {p1}{vertex}{p2} "
                    f"\\text{{ as acute, right, obtuse, or straight.}}"
                )
            else:
                angle = random.choice([54, 68, 84, 90, 96, 114, 138, 162, 180])
                coef = random.choice([2, 3, 4, 5])
                x_val = random.randint(6, 20)
                const = angle - coef * x_val
                expr = (
                    f"{coef}x + {const}"
                    if const > 0
                    else (f"{coef}x - {abs(const)}" if const < 0 else f"{coef}x")
                )
                prompt = (
                    f"\\text{{If }} m\\angle {p1}{vertex}{p2} = ({expr}){symbol} "
                    f"\\text{{ and }} x = {x_val},\\ \\text{{classify }} \\angle {p1}{vertex}{p2} "
                    f"\\text{{ as acute, right, obtuse, or straight.}}"
                )
            sample = sample_figure_from_settings(
                "angle_rays", settings, measure_deg=float(angle), show_measure=False
            )
            base_deg = float(sample.params.get("base_deg", 15.0))
            answer = _classify_angle(angle)

        self._last = {
            "angle": angle,
            "vertex": vertex,
            "p1": p1,
            "p2": p2,
            "figure": angle_figure(
                p1,
                vertex,
                p2,
                float(angle),
                show_measure=(d < 14.0),
                kind="classifying_angle",
                base_deg=base_deg,
            ),
            "figure_sample": sample,
        }
        return prompt, f"classify angle {angle}", answer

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
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="composite",
            labels=[last["p1"], last["vertex"], last["p2"]],
            dimensions={"angle_deg": float(last["angle"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None:
            meta.update(sample.to_metadata_extras())
        return meta


class SegmentLengthFramework(GeometryFramework):
    """Find the length of a line segment."""

    def __init__(self, *, figure_type: FigureType = "composite", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        unit = _measurement_unit(settings)
        length = _random_side(settings)
        a, b = random.sample(_ANGLE_LABELS, 2)
        prompt = (
            f"\\text{{Find the length of }} \\overline{{{a}{b}}} "
            f"\\text{{ using the diagram.}}"
        )
        answer = format_with_unit(length, unit)
        self._last = {
            "length": length,
            "a": a,
            "b": b,
            "unit": unit,
            "figure": segment_figure(
                float(length), labels=(a, b), unit=unit, show_length=True
            ),
        }
        return prompt, f"segment {a}{b} = {length} {unit}", answer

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
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="composite",
            labels=[last["a"], last["b"]],
            dimensions={"length": float(last["length"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class TriangleAngleSumFramework(GeometryFramework):
    """Use the triangle angle sum to find a missing angle."""

    def __init__(self, *, figure_type: FigureType = "triangle", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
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
        missing = 180 - a - b
        labels = list(_TRIANGLE_LABELS)
        known = random.sample(labels, 2)
        unknown = next(label for label in labels if label not in known)
        angle_map = {known[0]: a, known[1]: b, unknown: missing}
        angles = (angle_map["A"], angle_map["B"], angle_map["C"])
        prompt = (
            f"\\text{{In }} \\triangle {''.join(labels)},\\ "
            f"m\\angle {known[0]} = {a}{symbol}\\text{{ and }} "
            f"m\\angle {known[1]} = {b}{symbol}.\\ "
            f"\\text{{Find }} m\\angle {unknown}."
        )
        answer = f"{missing}{symbol}"
        self._last = {
            "angles": angle_map,
            "unknown": unknown,
            "labels": labels,
            "figure": triangle_figure(labels, angles, missing=unknown),
        }
        return prompt, f"triangle angle sum; find {unknown}", answer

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
        last = self._last
        if not last:
            return {}
        angles = last["angles"]
        return _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={
                "angle_a": float(angles["A"]),
                "angle_b": float(angles["B"]),
                "angle_c": float(angles["C"]),
            },
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


def _triangle_area_layout(settings: dict) -> str:
    """Pick right / interior-altitude / exterior-altitude by continuous difficulty.

    Effort ladder (not side magnitude):
    - low D: classic right triangles (legs = base/height)
    - mid: interior altitude on an acute/oblique triangle
    - high: exterior altitude to a base-line extension (obtuse)
    """
    forced = str(settings.get("triangle_layout") or "").strip().lower()
    if forced in {"right", "interior", "exterior"}:
        return forced

    from .difficulty_budget import settings_difficulty

    d = settings_difficulty(settings, default=8.0)
    if d < 4:
        choices, weights = ("right", "interior"), (0.92, 0.08)
    elif d < 8:
        choices, weights = ("right", "interior", "exterior"), (0.7, 0.25, 0.05)
    elif d < 13:
        choices, weights = ("right", "interior", "exterior"), (0.35, 0.5, 0.15)
    elif d < 18:
        choices, weights = ("right", "interior", "exterior"), (0.18, 0.42, 0.4)
    else:
        choices, weights = ("right", "interior", "exterior"), (0.08, 0.32, 0.6)
    return random.choices(choices, weights=weights, k=1)[0]


class TriangleAreaFramework(GeometryFramework):
    """Find the area of a triangle from base and height.

    Diagrams vary by difficulty: right triangles (legs as base/height),
    oblique triangles with an interior altitude, and obtuse triangles with
    an exterior altitude to the base-line extension.
    """

    def __init__(self, *, figure_type: FigureType = "triangle", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from question_engine.frameworks.difficulty_budget import settings_difficulty

        unit = _measurement_unit(settings)
        base, height = _sample_pair_for_half(settings)
        area = base * height / 2
        labels = list(_TRIANGLE_LABELS)
        from ..diagrams.figure_families import sample_figure_from_settings

        sample = sample_figure_from_settings("triangle_area", settings)
        layout = str(sample.params.get("layout") or _triangle_area_layout(settings))
        topic = str(settings.get("_topic_id") or "")
        understanding = "understanding" in topic or str(
            settings.get("area_task") or ""
        ) in {"understand_formula", "missing_dimension"}
        d = settings_difficulty(settings, default=0.0)

        missing_p = 0.0
        if understanding:
            if d < 5:
                missing_p = 0.2
            elif d < 12:
                missing_p = 0.5
            elif d < 18:
                missing_p = 0.75
            else:
                missing_p = 0.92
        from question_engine.frameworks.form_mix import form_slot

        if understanding and settings.get("seed") is not None:
            find_missing = form_slot(settings, 2) == 1
        else:
            find_missing = understanding and random.random() < missing_p

        fig = triangle_base_height_figure(
            float(base),
            float(height),
            labels=(labels[0], labels[1], labels[2]),
            layout=layout,  # type: ignore[arg-type]
            unit=unit,
            kind="triangle_area",
            foot_fraction=sample.params.get("foot_fraction"),
        )
        if find_missing:
            # Prefer integer answers: area may be half-integer — ask for the
            # dimension that keeps the answer whole when possible.
            area_g = f"{area:g}"
            if random.random() < 0.5:
                prompt = (
                    f"\\text{{A triangle has area }} {area_g}\\text{{ {unit}}}^2"
                    f"\\text{{ and base }} {base}\\text{{ {unit}. "
                    f"Find the height.}}"
                )
                answer = format_with_unit(str(height), unit)
                mode = "missing_height"
            else:
                prompt = (
                    f"\\text{{A triangle has area }} {area_g}\\text{{ {unit}}}^2"
                    f"\\text{{ and height }} {height}\\text{{ {unit}. "
                    f"Find the base.}}"
                )
                answer = format_with_unit(str(base), unit)
                mode = "missing_base"
            tag = f"triangle {mode} A={area_g} layout={layout}"
        else:
            prompt = (
                f"\\text{{Find the area of }} \\triangle {''.join(labels)}."
            )
            answer = format_with_unit(f"{area:g}", unit, power=2)
            mode = "find_area"
            tag = f"triangle area b={base} h={height} layout={layout}"

        self._last = {
            "base": base,
            "height": height,
            "labels": labels,
            "layout": layout,
            "figure": fig,
            "mode": mode,
            "area": area,
            "figure_sample": sample,
        }
        return prompt, tag, answer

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
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={
                "base": float(last["base"]),
                "height": float(last["height"]),
                "layout": last["layout"],
                "mode": last.get("mode", "find_area"),
            },
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None:
            meta.update(sample.to_metadata_extras())
        return meta


class TrianglePerimeterFramework(GeometryFramework):
    """Find the perimeter of a triangle with three given sides."""

    def __init__(self, *, figure_type: FigureType = "triangle", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        unit = _measurement_unit(settings)
        a = _random_side(settings)
        b = _random_side(settings)
        c = _random_side(settings)
        while a + b <= c or a + c <= b or b + c <= a:
            c = _random_side(settings)
        perimeter = a + b + c
        labels = list(_TRIANGLE_LABELS)
        # Approximate angles via law of cosines for a drawable triangle
        ang_a = math.degrees(math.acos(max(-1, min(1, (b * b + c * c - a * a) / (2 * b * c)))))
        ang_b = math.degrees(math.acos(max(-1, min(1, (a * a + c * c - b * b) / (2 * a * c)))))
        ang_c = 180 - ang_a - ang_b
        prompt = f"\\text{{Find the perimeter of }} \\triangle {''.join(labels)}."
        answer = format_with_unit(perimeter, unit)
        fig = triangle_figure(
            labels,
            (ang_a, ang_b, ang_c),
            side_labels={
                f"{labels[1]}{labels[2]}": format_measurement_text(a, unit),
                f"{labels[0]}{labels[2]}": format_measurement_text(b, unit),
                f"{labels[0]}{labels[1]}": format_measurement_text(c, unit),
            },
            kind="triangle_perimeter",
        )
        self._last = {
            "a": a,
            "b": b,
            "c": c,
            "labels": labels,
            "figure": fig,
        }
        return prompt, f"triangle perimeter {a}+{b}+{c}", answer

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
        last = self._last
        if not last:
            return {}
        return _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={
                "side_a": float(last["a"]),
                "side_b": float(last["b"]),
                "side_c": float(last["c"]),
            },
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )


class PythagoreanTheoremFramework(GeometryFramework):
    """Find a missing side of a right triangle."""

    def __init__(self, *, figure_type: FigureType = "triangle", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from ..diagrams.figure_families import sample_figure_from_settings

        unit = _measurement_unit(settings)
        _, side_max = _bounds(settings, "side_min", "side_max", 3, 20)
        a, b, c = _pythagorean_triple(side_max)
        labels = list(_TRIANGLE_LABELS)
        sample = sample_figure_from_settings("right_triangle", settings)
        missing = str(sample.params.get("missing") or random.choice(["leg_a", "leg_b", "hypotenuse"]))
        if missing == "leg_a":
            prompt = (
                f"\\text{{In right }} \\triangle {''.join(labels)},\\ "
                f"\\text{{find }} {labels[0]}{labels[1]}."
            )
            answer = format_with_unit(a, unit)
            side_labels = {
                f"{labels[1]}{labels[2]}": format_measurement_text(b, unit),
                f"{labels[0]}{labels[2]}": format_measurement_text(c, unit),
                f"{labels[0]}{labels[1]}": "?",
            }
        elif missing == "leg_b":
            prompt = (
                f"\\text{{In right }} \\triangle {''.join(labels)},\\ "
                f"\\text{{find }} {labels[1]}{labels[2]}."
            )
            answer = format_with_unit(b, unit)
            side_labels = {
                f"{labels[0]}{labels[1]}": format_measurement_text(a, unit),
                f"{labels[0]}{labels[2]}": format_measurement_text(c, unit),
                f"{labels[1]}{labels[2]}": "?",
            }
        else:
            prompt = (
                f"\\text{{In right }} \\triangle {''.join(labels)},\\ "
                f"\\text{{find }} {labels[0]}{labels[2]}."
            )
            answer = format_with_unit(c, unit)
            side_labels = {
                f"{labels[0]}{labels[1]}": format_measurement_text(a, unit),
                f"{labels[1]}{labels[2]}": format_measurement_text(b, unit),
                f"{labels[0]}{labels[2]}": "?",
            }
        fig = right_triangle_figure(
            float(a),
            float(b),
            labels=(labels[0], labels[1], labels[2]),
            right_angle_at=labels[2],
            side_labels=side_labels,
            kind="pythagorean",
            orientation_deg=float(sample.params.get("orientation_deg", 0.0)),
            reflect=bool(sample.params.get("reflect", False)),
        )
        self._last = {
            "a": a,
            "b": b,
            "c": c,
            "labels": labels,
            "figure": fig,
            "figure_sample": sample,
        }
        return prompt, "pythagorean theorem", answer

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
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={
                "leg_a": float(last["a"]),
                "leg_b": float(last["b"]),
                "hypotenuse": float(last["c"]),
            },
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None:
            meta.update(sample.to_metadata_extras())
        return meta


class SimilarTrianglesFramework(GeometryFramework):
    """Use similarity ratios to find a missing side or scale factor."""

    def __init__(self, *, figure_type: FigureType = "triangle", quantity: str = "area"):
        super().__init__(figure_type=figure_type, quantity=quantity)
        self._last: dict[str, Any] = {}

    @staticmethod
    def _use_diagram(settings: dict) -> bool:
        style = str(settings.get("prompt_style", "diagram")).strip().lower()
        if style in {"description_only", "description", "text", "text_only"}:
            return False
        if "include_figure" in settings:
            return bool(settings["include_figure"])
        return _diagram_enabled(settings)

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from ..diagrams import similar_figures_pair_figure

        unit = _measurement_unit(settings)
        ratio = _random_similarity_ratio(settings)
        side_a = _random_side(settings)
        side_b = _random_side(settings)
        while side_b == side_a:
            side_b = _random_side(settings)
        large_a = side_a * ratio
        large_b = side_b * ratio
        labels = list(_TRIANGLE_LABELS)
        large_labels = ["D", "E", "F"]
        angles = random.choice([(50, 60, 70), (40, 70, 70), (45, 55, 80)])
        task = random.choice(["missing_side", "missing_side", "scale_factor"])
        use_diagram = self._use_diagram(settings)

        if task == "scale_factor":
            answer = str(ratio)
            if use_diagram:
                small_side_labels = {
                    f"{labels[0]}{labels[1]}": f"{side_a} {unit}",
                    f"{labels[1]}{labels[2]}": f"{side_b} {unit}",
                }
                large_side_labels = {
                    "DE": f"{large_a} {unit}",
                    "EF": f"{large_b} {unit}",
                }
                prompt = (
                    f"\\triangle {''.join(labels)} \\sim \\triangle DEF.\\ "
                    f"\\text{{Find the scale factor from }} \\triangle {''.join(labels)}"
                    f"\\text{{ to }} \\triangle DEF."
                )
            else:
                small_side_labels = None
                large_side_labels = None
                prompt = (
                    f"\\triangle {''.join(labels)} \\sim \\triangle DEF.\\ "
                    f"{labels[0]}{labels[1]} = {format_with_unit(side_a, unit)},\\ "
                    f"DE = {format_with_unit(large_a, unit)}.\\ "
                    f"\\text{{Find the scale factor from }} \\triangle {''.join(labels)}"
                    f"\\text{{ to }} \\triangle DEF."
                )
        else:
            answer = format_with_unit(large_b, unit)
            if use_diagram:
                small_side_labels = {
                    f"{labels[0]}{labels[1]}": f"{side_a} {unit}",
                    f"{labels[1]}{labels[2]}": f"{side_b} {unit}",
                }
                large_side_labels = {
                    "DE": f"{large_a} {unit}",
                    "EF": "?",
                }
                prompt = (
                    f"\\triangle {''.join(labels)} \\sim \\triangle DEF.\\ "
                    f"\\text{{Find }} EF."
                )
            else:
                small_side_labels = None
                large_side_labels = None
                prompt = (
                    f"\\triangle {''.join(labels)} \\sim \\triangle DEF.\\ "
                    f"{labels[0]}{labels[1]} = {format_with_unit(side_a, unit)},\\ "
                    f"{labels[1]}{labels[2]} = {format_with_unit(side_b, unit)},\\ "
                    f"DE = {format_with_unit(large_a, unit)}.\\ "
                    f"\\text{{Find }} EF."
                )

        fig = None
        if use_diagram:
            fig = similar_figures_pair_figure(
                shape="triangle",
                small_labels=labels,
                large_labels=large_labels,
                small_side_labels=small_side_labels,
                large_side_labels=large_side_labels,
                angles=angles,
                scale_factor=float(ratio),
                kind="similar_triangles",
            )
        self._last = {
            "ratio": ratio,
            "labels": labels + large_labels,
            "figure": fig,
            "task": task,
        }
        return prompt, f"similar triangles ratio {ratio} task={task}", answer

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
        last = self._last
        if not last:
            return {}
        meta_settings = dict(settings)
        if not self._use_diagram(settings):
            meta_settings["include_diagram"] = False
        return _figure_metadata(
            meta_settings,
            figure_type="triangle",
            labels=last["labels"],
            dimensions={"similarity_ratio": float(last["ratio"])},
            diagram=last.get("figure") if self._use_diagram(settings) else None,
        )


class CircleMeasureFramework(GeometryFramework):
    """Find circumference or area of a circle."""

    def __init__(self, *, quantity: Literal["circumference", "area", "either"] = "either"):
        super().__init__(figure_type="circle")
        self.circle_quantity = quantity
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        from ..diagrams.figure_families import sample_figure_from_settings

        unit = _measurement_unit(settings)
        radius = _random_radius(settings)
        quantity = self.circle_quantity
        if quantity == "either":
            quantity = random.choice(["circumference", "area"])
        sample = sample_figure_from_settings("circle_radius", settings)
        if quantity == "circumference":
            prompt = (
                f"\\text{{Find the circumference of a circle with radius }} "
                f"{format_with_unit(radius, unit)}."
            )
            answer = f"{2 * radius}\\pi{unit_latex(unit)}"
        else:
            prompt = (
                f"\\text{{Find the area of a circle with radius }} "
                f"{format_with_unit(radius, unit)}."
            )
            answer = f"{radius * radius}\\pi{unit_latex(unit)}^{{2}}"
        self._last = {
            "radius": radius,
            "unit": unit,
            "quantity": quantity,
            "figure": circle_figure(
                float(radius),
                unit=unit,
                radius_angle_deg=float(sample.params.get("radius_angle_deg", 0.0)),
                show_diameter=bool(sample.params.get("show_diameter", False)),
            ),
            "figure_sample": sample,
        }
        return prompt, f"circle {quantity} r={radius}", answer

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
        last = self._last
        if not last:
            return {}
        meta = _figure_metadata(
            settings,
            figure_type="circle",
            labels=["O", "A"],
            dimensions={"radius": float(last["radius"])},
            diagram=last.get("figure") if _diagram_enabled(settings) else None,
        )
        sample = last.get("figure_sample")
        if sample is not None:
            meta.update(sample.to_metadata_extras())
        return meta


class CoordinateDistanceFramework(GeometryFramework):
    """Find the distance between two coordinate-plane points."""

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        integer_only = bool(settings.get("integer_coordinates", True))
        axis_aligned = bool(settings.get("axis_aligned_only", False))
        x1, y1 = _random_coord(settings), _random_coord(settings)
        if axis_aligned:
            if random.choice([True, False]):
                x2, y2 = x1, _random_coord(settings)
                while y2 == y1:
                    y2 = _random_coord(settings)
            else:
                x2, y2 = _random_coord(settings), y1
                while x2 == x1:
                    x2 = _random_coord(settings)
        else:
            x2, y2 = _random_coord(settings), _random_coord(settings)
            while x1 == x2 and y1 == y2:
                x2, y2 = _random_coord(settings), _random_coord(settings)
        dist = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
        prompt = (
            f"\\text{{Find the distance between }} ({x1}, {y1}) "
            f"\\text{{ and }} ({x2}, {y2})."
        )
        if integer_only and dist == int(dist):
            answer = str(int(dist))
        else:
            answer = f"{dist:.3g}"
        return prompt, f"distance ({x1},{y1}) to ({x2},{y2})", answer

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return question_metadata(
            coordinate_points=[
                {"x": _random_coord(settings), "y": _random_coord(settings)},
                {"x": _random_coord(settings), "y": _random_coord(settings)},
            ]
        )


def _axis_aligned_perimeter(points: list[tuple[int, int]]) -> int:
    total = 0
    n = len(points)
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        total += abs(x2 - x1) + abs(y2 - y1)
    return total


def _random_axis_aligned_rectangle(settings: dict) -> list[tuple[int, int]]:
    lo, hi = _bounds(settings, "coord_min", "coord_max", 0, 8)
    max_side = max(2, min(6, int(settings.get("max_side", 5))))
    span = max(2, hi - lo)
    width = random.randint(2, min(max_side, span))
    height = random.randint(2, min(max_side, span))
    # Prefer non-square rectangles for "shapes on the coordinate plane".
    if width == height and min(max_side, span) >= 3:
        candidates = [s for s in range(2, min(max_side, span) + 1) if s != width]
        if candidates:
            height = random.choice(candidates)
    x = random.randint(lo, hi - width)
    y = random.randint(lo, hi - height)
    return [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]


def _random_axis_aligned_l_shape(settings: dict) -> list[tuple[int, int]]:
    """Six-vertex L polygon with all sides parallel to the axes."""
    lo, hi = _bounds(settings, "coord_min", "coord_max", 0, 8)
    max_side = max(3, min(7, int(settings.get("max_side", 6))))
    span = max(3, hi - lo)
    outer_w = random.randint(3, min(max_side, span))
    outer_h = random.randint(3, min(max_side, span))
    cut_w = random.randint(1, outer_w - 1)
    cut_h = random.randint(1, outer_h - 1)
    x = random.randint(lo, hi - outer_w)
    y = random.randint(lo, hi - outer_h)
    # Cut from the top-right corner → staircase L.
    return [
        (x, y),
        (x + outer_w, y),
        (x + outer_w, y + cut_h),
        (x + cut_w, y + cut_h),
        (x + cut_w, y + outer_h),
        (x, y + outer_h),
    ]


class CoordinatePerimeterFramework(GeometryFramework):
    """Perimeter of an axis-aligned polygon on the coordinate plane (Grade 6)."""

    instruction_latex = r"\text{Find the perimeter.}"
    instruction_text = "Find the perimeter."

    def __init__(self) -> None:
        super().__init__(figure_type="rectangle", quantity="perimeter")
        self._last: dict[str, Any] = {}

    def build_prompt(self, settings: dict) -> tuple[str, str, str | None]:
        raw_diff = settings.get("difficulty")
        allow_l = bool(settings.get("allow_l_shape", False))
        if raw_diff is not None:
            try:
                diff = float(raw_diff)
                if diff <= 5.0:
                    allow_l = False
                    if "coord_min" in settings and int(settings["coord_min"]) < 0:
                        settings = dict(settings)
                        settings["coord_min"] = 0
            except (TypeError, ValueError):
                pass

        if allow_l and random.random() < 0.55:
            points = _random_axis_aligned_l_shape(settings)
            shape = "L-shaped polygon"
            article = "An"
        else:
            points = _random_axis_aligned_rectangle(settings)
            shape = "rectangle" if len(points) == 4 else "polygon"
            article = "A"
        labels = list("ABCDEF")[: len(points)]
        perimeter = _axis_aligned_perimeter(points)
        verts = ",\\ ".join(
            f"{lab}({x}, {y})" for lab, (x, y) in zip(labels, points)
        )
        prompt = (
            f"\\text{{{article} {shape} on the coordinate plane has vertices }} "
            f"{verts}\\text{{. Find the perimeter.}}"
        )
        from ..diagrams.grade6_figures import coordinate_polygon_svg

        self._last = {
            "points": points,
            "labels": labels,
            "perimeter": perimeter,
            "diagram_svg": coordinate_polygon_svg(points, labels=labels),
        }
        return prompt, f"perimeter of {shape} {points}", str(perimeter)

    def build_metadata(self, settings: dict) -> dict[str, Any]:
        return question_metadata(kind="coordinate_perimeter")

    def build_question_metadata(
        self,
        settings: dict,
        *,
        prompt_latex: str,
        prompt_text: str,
        answer: str | None,
    ) -> dict[str, Any]:
        last = self._last
        if not last:
            return {}
        return {
            "diagram_svg": last.get("diagram_svg"),
            "coordinate_points": [{"x": x, "y": y} for x, y in last.get("points", [])],
        }
