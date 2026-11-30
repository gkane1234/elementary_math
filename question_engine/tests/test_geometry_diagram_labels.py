"""Prompt degrees match drawn wedges, and angle-addition labels stay apart."""

from __future__ import annotations

import math
import re

from question_engine.diagrams.builders import (
    adjacent_angles_figure,
    parallel_lines_transversal_figure,
    rendered_transversal_angle,
)
from question_engine.diagrams.figure import _angle_of
from question_engine.diagrams.primitives import AngleMark
from question_engine.generators.geometry import GENERATORS

_TRANSVERSAL = "geo_parallel_parallel_lines_and_transversals"
_ADDITION = "geo_basics_angle_addition_postulate"
_TEXT = re.compile(r"<text\b([^>]*)>([^<]*)</text>")
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')
_PROMPT_DEG = re.compile(r"(\d+)\s*\^\\circ")


def _wedge_degrees(fig, mark: AngleMark) -> float:
    vertex, ray_a, ray_b = fig.pt(mark.vertex), fig.pt(mark.ray1), fig.pt(mark.ray2)
    start = _angle_of(ray_a.x - vertex.x, ray_a.y - vertex.y)
    end = _angle_of(ray_b.x - vertex.x, ray_b.y - vertex.y)
    sweep = (end - start) % 360.0
    return min(sweep, 360.0 - sweep)


def _point_wedge(points: dict, vertex: str, ray_a: str, ray_b: str) -> float:
    origin = points[vertex]
    first = points[ray_a]
    second = points[ray_b]
    start = math.degrees(math.atan2(first["y"] - origin["y"], first["x"] - origin["x"]))
    end = math.degrees(math.atan2(second["y"] - origin["y"], second["x"] - origin["x"]))
    sweep = (end - start) % 360.0
    return min(sweep, 360.0 - sweep)


def _svg_text_boxes(svg: str) -> list[tuple[str, float, float, float, float, float]]:
    """(text, cx, cy, width, height, font_px) using a UI-sans advance.

    The width is a realistic 12px sans (about 7px per glyph), independent of
    the placer's own estimate. Boxes that intersect are labels sitting on
    each other.
    """
    boxes = []
    for raw_attrs, body in _TEXT.findall(svg):
        attrs = dict(_ATTR.findall(raw_attrs))
        if "x" not in attrs or "y" not in attrs:
            continue
        font_px = float(attrs.get("font-size", "12"))
        width = font_px * (0.58 * max(len(body), 1) + 0.15)
        height = font_px * 1.05
        boxes.append((body, float(attrs["x"]), float(attrs["y"]), width, height, font_px))
    return boxes


def _overlapping_pairs(boxes: list[tuple[str, float, float, float, float, float]]) -> list[tuple[str, str]]:
    hits = []
    for i, left in enumerate(boxes):
        for right in boxes[i + 1 :]:
            gap_x = min(left[1] + left[3] / 2, right[1] + right[3] / 2) - max(
                left[1] - left[3] / 2, right[1] - right[3] / 2
            )
            gap_y = min(left[2] + left[4] / 2, right[2] + right[4] / 2) - max(
                left[2] - left[4] / 2, right[2] - right[4] / 2
            )
            if gap_x > 0.5 and gap_y > 0.5:
                hits.append((left[0], right[0]))
    return hits


def test_rendered_transversal_angle_keeps_near_vertical_measures():
    """81° used to be redrawn as 55°; the labeled wedge must stay 81°."""
    assert rendered_transversal_angle(81) == 81
    assert rendered_transversal_angle(90) == 90
    assert rendered_transversal_angle(102) == 102
    # Shallow slants still clamp, and the label uses that same clamped degree.
    assert rendered_transversal_angle(20) == 25
    assert rendered_transversal_angle(160) == 155

    for requested in (81, 89, 90, 91, 102, 40, 140):
        figure = parallel_lines_transversal_figure(
            requested, relation="corresponding", reflect=requested == 81
        )
        given = next(
            mark
            for mark in figure.elements
            if isinstance(mark, AngleMark) and mark.label and mark.label.endswith("°")
        )
        assert given.label == f"{requested}°"
        assert abs(_wedge_degrees(figure, given) - requested) < 0.6


def test_parallel_prompt_degree_is_the_drawn_wedge():
    """Seeds that used to print 81° beside a 55° arc now name the drawn angle."""
    # seed 6 / D=8 was the reproduced mismatch (prompt 81, diagram 55).
    cases = [(6, 8), (6, 16), (9, 8), (10, 22), (0, 0), (3, 16), (15, 22)]
    for seed, difficulty in cases:
        questions = GENERATORS["geo_parallel_transversal"](
            _TRANSVERSAL,
            {
                "count": 4,
                "seed": seed,
                "difficulty": difficulty,
                "include_answer_key": True,
            },
        )
        assert questions
        for question in questions:
            prompt = question.prompt_latex or ""
            stated = [int(value) for value in _PROMPT_DEG.findall(prompt)]
            assert len(stated) == 1, prompt
            degree = stated[0]
            svg = (question.metadata or {}).get("diagram_svg") or ""
            assert f"{degree}°" in svg
            drawn = [int(value) for value in re.findall(r"(\d+)\s*°", svg)]
            assert drawn == [degree], (degree, drawn, prompt)
            points = ((question.metadata or {}).get("diagram_spec") or {}).get("points") or {}
            assert abs(_point_wedge(points, "P", "L1b", "T2") - degree) < 1.0
            params = (question.metadata or {}).get("figure_params") or {}
            assert int(params.get("angle_deg", -1)) == degree
            answer = question.answer_latex or ""
            if "same-side" in prompt:
                assert answer.startswith(str(180 - degree))
            else:
                assert answer.startswith(str(degree))
            for _text, _x, _y, _w, _h, font_px in _svg_text_boxes(svg):
                if "°" in _text:
                    assert font_px >= 11


def test_angle_addition_large_measures_do_not_overlap():
    """Large degree labels stay readable and off of neighboring labels."""
    crowded = adjacent_angles_figure(
        [24, 18, 13, 43],
        tip_labels=["A", "B", "C", "D", "E"],
        vertex_label="O",
        piece_labels=["24°", "18°", "13°", "43°"],
        span_marks=[(1, 4, "?"), (0, 4, "98°")],
    )
    wide = adjacent_angles_figure(
        [27, 148],
        tip_labels=["A", "B", "C"],
        vertex_label="O",
        piece_labels=["27°", "148°"],
        span_marks=[(1, 2, "?"), (0, 2, "175°")],
    )
    narrow = adjacent_angles_figure(
        [12, 12, 12, 140],
        tip_labels=["A", "B", "C", "D", "E"],
        vertex_label="O",
        piece_labels=["12°", "12°", "12°", "140°"],
        span_marks=[(0, 3, "?"), (0, 4, "176°")],
    )
    for figure in (crowded, wide, narrow):
        boxes = _svg_text_boxes(figure.to_svg())
        assert not _overlapping_pairs(boxes), _overlapping_pairs(boxes)
        measure_fonts = [box[5] for box in boxes if "°" in box[0] or box[0] == "?"]
        assert measure_fonts
        assert min(measure_fonts) >= 11

    # seed 3 / D=16 used to stack 13° on 98°. seed 0 / D=16 stacked 19° on 18°.
    for seed, difficulty in ((3, 16), (0, 16), (4, 16), (2, 22), (11, 16), (1, 0), (8, 22)):
        questions = GENERATORS["geo_angle_addition"](
            _ADDITION,
            {
                "count": 3,
                "seed": seed,
                "difficulty": difficulty,
                "include_answer_key": True,
            },
        )
        for question in questions:
            svg = (question.metadata or {}).get("diagram_svg") or ""
            assert svg
            boxes = _svg_text_boxes(svg)
            assert not _overlapping_pairs(boxes), (seed, difficulty, _overlapping_pairs(boxes))
            stated = [int(value) for value in _PROMPT_DEG.findall(question.prompt_latex or "")]
            drawn = [int(value) for value in re.findall(r"(\d+)\s*°", svg)]
            for degree in stated:
                assert degree in drawn
            for box in boxes:
                if "°" in box[0] or box[0] == "?":
                    assert box[5] >= 11
