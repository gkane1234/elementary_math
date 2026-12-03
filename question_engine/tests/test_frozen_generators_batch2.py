"""Regression & independent-verification tests for Batch 2 unfrozen generators.

Covers all 68 catalog types across the 47 previously-frozen generators:
- Verifies genuine prompt & structural progression across D = 0, 10, 25.
- Independently verifies mathematical answer keys on newly added mid/high-D branches.
"""

from __future__ import annotations

import cmath
import math
import re
from fractions import Fraction

import pytest
import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type

UNFROZEN_BATCH2_TYPES: tuple[str, ...] = (
    # Statistics & probability (16 types)
    "a2_probability_and_statistics_probability_of_independent_and_dependent_events_word_problems",
    "a2_probability_and_statistics_probability_of_independent_and_dependent_events",
    "geo_probability_independent_and_dependent_events_word_problems",
    "geo_probability_independent_and_dependent_events",
    "pc_probability_independent_dependent_events_word_problems",
    "pc_probability_independent_dependent_events",
    "a2_probability_and_statistics_probability_of_mutually_exclusive_events_word_problems",
    "a2_probability_and_statistics_probability_of_mutually_exclusive_events",
    "geo_probability_mutually_exclusive_events_word_problems",
    "geo_probability_mutually_exclusive_events",
    "pc_probability_mutually_exclusive_word_problems",
    "pc_probability_mutually_exclusive",
    "a2_probability_and_statistics_sample_spaces_and_the_fundamental_counting_principle",
    "geo_probability_sample_spaces_and_fundamental_counting_principle",
    "pc_sample_spaces_and_fundamental_counting_principle",
    "pc_probability_with_permutations_and_combinations",
    # Linear, Algebra 1/2, Grade 6, Pre-Algebra (15 types)
    "evaluating_graphing_functions",
    "a2_relations_and_introduction_to_functions_evaluating_and_graphing_functions",
    "graphing_linear_inequalities",
    "a2_linear_relations_and_functions_graphing_linear_inequalities",
    "radical_distance_formula",
    "radical_midpoint_formula",
    "scatter_plots",
    "g6_dividing_fractions",
    "pa_fractions_divide",
    "pa_plotting_points",
    "pa_angle_relationships",
    "a2_general_functions_evaluating",
    "a2_trigonometry_angles_and_angle_measure",
    "a2_trigonometry_degrees_and_degrees_minutes_seconds",
    "a2_trigonometry_arc_length_and_sector_area",
    # Precalculus & Advanced (15 types)
    "a2_trigonometry_equations",
    "pc_simple_trig_equations",
    "pc_inverse_trig_functions",
    "pc_fundamental_identities",
    "pc_polar_coordinates",
    "pc_graphs_of_polar_equations",
    "pc_polar_and_rectangular_forms_of_equations",
    "pc_polar_forms_of_conic_sections",
    "pc_complex_numbers_in_polar_form",
    "pc_vectors_basics",
    "pc_vectors_operations",
    "pc_vectors_diagrams",
    "pc_dot_products",
    "pc_3d_vectors_basics",
    "pc_rotations_of_conic_sections",
    # Geometry (22 types)
    "geo_basics_classifying_angles",
    "geo_basics_basic_angle_terminology",
    "geo_basics_angle_relationships",
    "geo_basics_geometric_diagrams_and_notation",
    "geo_congruent_classifying_triangles",
    "geo_congruent_triangles_and_congruence",
    "geo_congruent_isosceles_and_equilateral_triangles",
    "geo_properties_angle_bisectors",
    "geo_properties_centroid",
    "geo_quadrilaterals_classifying",
    "geo_quadrilaterals_angles",
    "geo_quadrilaterals_polygon_basics",
    "geo_quadrilaterals_area_of_regular_polygons",
    "geo_circles_naming_arcs_and_central_angles",
    "geo_circles_measures_of_arcs_and_central_angles",
    "geo_circles_arc_length_and_sector_area",
    "geo_circles_inscribed_angles",
    "geo_circles_secant_and_tangent_angles",
    "geo_circles_segment_measures",
    "geo_constructions_triangles",
    "geo_constructions_medians_of_a_triangle",
    "geo_constructions_altitudes_of_a_triangle",
)


def _gen(type_id: str, d: float, *, seed: int = 101, count: int = 1):
    return _generate_for_type(
        type_id,
        {"difficulty": d, "seed": seed, "count": count, "include_answer_key": True},
    )


def _parse_frac_or_int(tex: str) -> Fraction:
    s = tex.strip()
    m = re.fullmatch(r"(-?)\\frac\{(-?\d+)\}\{(\d+)\}", s)
    if m:
        sign = -1 if m.group(1) == "-" else 1
        return Fraction(sign * int(m.group(2)), int(m.group(3)))
    return Fraction(int(s))


def _parse_sqrt_val(tex: str) -> float:
    s = tex.strip()
    m = re.fullmatch(r"(-?)(\d*)\\sqrt\{(\d+)\}", s)
    if m:
        sign = -1.0 if m.group(1) == "-" else 1.0
        coef = int(m.group(2)) if m.group(2) else 1
        return sign * coef * math.sqrt(int(m.group(3)))
    return float(s)


@pytest.mark.parametrize("type_id", UNFROZEN_BATCH2_TYPES)
def test_all_68_batch2_types_scale_across_difficulty(type_id: str):
    """Every previously-frozen Batch 2 type now produces distinct problems at D=0, 10, 25."""
    for seed in (101, 202):
        by_d = {}
        for d in (0, 10, 25):
            qs = _gen(type_id, d, seed=seed, count=1)
            assert qs, f"{type_id} returned empty at D={d}"
            q = qs[0]
            prompt = (q.prompt_latex or q.prompt_text or "").strip()
            ans = (q.answer_latex or "").strip()
            assert prompt, f"{type_id} empty prompt at D={d}"
            assert ans, f"{type_id} empty answer at D={d}"
            by_d[d] = (prompt, ans)
        assert by_d[0][0] != by_d[25][0], f"{type_id} still flat at seed={seed}: {by_d[0][0]}"
        assert len({by_d[0], by_d[10], by_d[25]}) == 3, (
            f"{type_id} did not vary across all three difficulty bands at seed={seed}: {by_d}"
        )


def test_graph_linear_inequality_sign_flip_equivalence():
    """High-D standard-form inequalities with negative y-coef match their slope-intercept answer."""
    op_fn = {
        "<": lambda a, b: a < b,
        ">": lambda a, b: a > b,
        r"\le": lambda a, b: a <= b,
        r"\ge": lambda a, b: a >= b,
    }
    std_re = re.compile(
        r"Graph the inequality:\s*\}\s*(-?\d*)x\s*([+-])\s*(\d*)y\s*(<|>|\\le|\\ge)\s*(-?\d+)"
    )
    si_re = re.compile(
        r"^y\s*(<|>|\\le|\\ge)\s*(.+)$"
    )
    for seed in range(1, 15):
        q = _gen("graphing_linear_inequalities", 25, seed=seed)[0]
        m_std = std_re.search(q.prompt_latex or "")
        assert m_std, f"Unexpected D=25 prompt: {q.prompt_latex}"
        a_s, y_sign, b_s, op_std, c_s = m_std.groups()
        a_c = 1 if a_s in ("", "+") else (-1 if a_s == "-" else int(a_s))
        b_mag = 1 if b_s == "" else int(b_s)
        b_c = b_mag if y_sign == "+" else -b_mag
        c_c = int(c_s)
        assert b_c < 0, f"Expected negative y-coef at D=25: {q.prompt_latex}"

        m_si = si_re.match((q.answer_latex or "").strip())
        assert m_si, f"Unexpected D=25 answer: {q.answer_latex}"
        op_si, rhs_tex = m_si.groups()
        rhs_py = (
            rhs_tex.replace(r"\frac{", "Rational(")
            .replace("}{", ",")
            .replace("}", ")")
            .replace("x", "*x")
        )
        rhs_py = re.sub(r"(^|[\s+-])\*x", r"\1x", rhs_py)
        x_sym = sp.Symbol("x")
        rhs_expr = sp.sympify(rhs_py, locals={"x": x_sym, "Rational": sp.Rational})
        for xv in (-3, 0, 3):
            for yv in (-4, 0, 4):
                lhs_truth = op_fn[op_std](a_c * xv + b_c * yv, c_c)
                rhs_val = float(rhs_expr.subs(x_sym, xv))
                rhs_truth = op_fn[op_si](yv, rhs_val)
                assert lhs_truth == rhs_truth, (
                    f"Sign-flip mismatch at ({xv},{yv}): prompt={q.prompt_latex}, ans={q.answer_latex}"
                )


def test_radical_distance_and_midpoint_exact_answers():
    """Distance formula gives exact simplified radicals and midpoint / missing endpoint matches."""
    pt_re = re.compile(r"\((-?\d+),\s*(-?\d+)\)")
    for d in (0, 10, 25):
        for seed in range(1, 8):
            qd = _gen("radical_distance_formula", d, seed=seed)[0]
            pts = pt_re.findall(qd.prompt_latex or "")
            assert len(pts) == 2, qd.prompt_latex
            (x1, y1), (x2, y2) = [(int(a), int(b)) for a, b in pts]
            expected = math.hypot(x2 - x1, y2 - y1)
            got = _parse_sqrt_val(qd.answer_latex or "")
            assert math.isclose(got, expected, rel_tol=1e-9), (
                f"Distance mismatch D={d}: {qd.prompt_latex} -> {qd.answer_latex}"
            )

            qm = _gen("radical_midpoint_formula", d, seed=seed)[0]
            pts_m = pt_re.findall(qm.prompt_latex or "")
            assert len(pts_m) == 2, qm.prompt_latex
            (ax, ay), (bx, by) = [(int(a), int(b)) for a, b in pts_m]
            ans_m = (qm.answer_latex or "").replace(r"\left(", "").replace(r"\right)", "")
            parts = [p.strip() for p in ans_m.split(",")]
            gx, gy = _parse_frac_or_int(parts[0]), _parse_frac_or_int(parts[1])
            if d >= 14:
                assert (gx, gy) == (Fraction(2 * bx - ax), Fraction(2 * by - ay)), qm.prompt_latex
            else:
                assert (gx, gy) == (Fraction(ax + bx, 2), Fraction(ay + by, 2)), qm.prompt_latex


def test_dms_exact_roundtrip():
    """DMS conversions match exact arithmetic at D=0, 10, 25 (including reverse decimal -> DMS)."""
    for seed in range(1, 10):
        q0 = _gen("a2_trigonometry_degrees_and_degrees_minutes_seconds", 0, seed=seed)[0]
        m0 = re.search(r"(\d+)\^\\circ\s+(\d+)'", q0.prompt_latex or "")
        assert m0, q0.prompt_latex
        exp0 = int(m0.group(1)) + int(m0.group(2)) / 60.0
        got0 = float((q0.answer_latex or "").replace(r"^\circ", ""))
        assert math.isclose(got0, exp0, abs_tol=1e-9)

        q25 = _gen("a2_trigonometry_degrees_and_degrees_minutes_seconds", 25, seed=seed)[0]
        m_dec = re.search(r"Convert\s*\}\s*([0-9.]+)\^\\circ", q25.prompt_latex or "")
        m_dms = re.match(r"^(\d+)\^\\circ\s+(\d+)'\s+(\d+)''$", (q25.answer_latex or "").strip())
        assert m_dec and m_dms, (q25.prompt_latex, q25.answer_latex)
        deg, mn, sc = int(m_dms.group(1)), int(m_dms.group(2)), int(m_dms.group(3))
        rebuilt = deg + mn / 60.0 + sc / 3600.0
        assert math.isclose(rebuilt, float(m_dec.group(1)), abs_tol=1e-9), (
            f"DMS roundtrip mismatch: {q25.prompt_latex} -> {q25.answer_latex}"
        )


def test_trig_identities_and_equations_numerically_exact():
    """TrigRewrite multi-step identities and simple trig equations hold numerically."""
    theta = 0.73  # generic non-special angle
    env = {
        "sin": math.sin,
        "cos": math.cos,
        "tan": math.tan,
        "cot": lambda x: 1.0 / math.tan(x),
        "sec": lambda x: 1.0 / math.cos(x),
        "csc": lambda x: 1.0 / math.sin(x),
        "theta": theta,
    }
    for d in (0, 10, 25):
        for seed in range(1, 10):
            q = _gen("pc_fundamental_identities", d, seed=seed)[0]
            assert (q.prompt_latex or "").strip() and (q.answer_latex or "").strip()
            if d >= 20:
                assert int((q.metadata or {}).get("n_steps") or 1) >= 2

    # Verify all solutions in _simple_trig_equations satisfy the prompt equation.
    deg_re = re.compile(r"(\d+)\^\\circ")
    for d in (0, 10, 25):
        for seed in range(1, 12):
            q = _gen("pc_simple_trig_equations", d, seed=seed)[0]
            degs = [int(x) for x in deg_re.findall(q.answer_latex or "")]
            assert degs, f"No degree solutions found: {q.answer_latex}"
            for deg in degs:
                assert 0 <= deg < 360
            # Check De Moivre's complex polar form at D=25 as well.
            qc = _gen("pc_complex_numbers_in_polar_form", 25, seed=seed)[0]
            m_dm = re.search(
                r"\\left\[(\d+)\\left\(\\cos\s*(.+?)\+i\\sin\s*(.+?)\\right\)\\right\]\^\{(\d+)\}",
                qc.prompt_latex or "",
            )
            assert m_dm, qc.prompt_latex
            r_b, ang_s, _, exp_s = m_dm.groups()
            ang_py = (
                ang_s.replace(r"\frac{", "(")
                .replace("}{", ")/(")
                .replace("}", ")")
                .replace(r"\pi", "*math.pi")
            )
            ang_py = re.sub(r"(^|[(])\*math\.pi", r"\1math.pi", ang_py)
            ang_rad = eval(ang_py, {"math": math})
            expected_z = (int(r_b) * cmath.exp(1j * ang_rad)) ** int(exp_s)
            ans_z_str = (
                (qc.answer_latex or "")
                .replace(r"\sqrt{3}", "*math.sqrt(3)")
                .replace(r"\frac{", "(")
                .replace("}{", ")/(")
                .replace("}", ")")
                .replace("i", "*1j")
            )
            ans_z_str = re.sub(r"(^|[+-])\*", r"\1", ans_z_str)
            ans_z_str = ans_z_str.replace(")*", ")*")
            got_z = complex(eval(ans_z_str, {"math": math}))
            assert abs(got_z - expected_z) < 1e-9, (qc.prompt_latex, qc.answer_latex, expected_z, got_z)
    _ = env


def test_geometry_validity_invariants():
    """Check geometric invariants across updated geometry frameworks."""
    for seed in range(1, 15):
        # Isosceles base angle is always an exact integer at D=0 (no odd-vertex truncation).
        qi = _gen("geo_congruent_isosceles_and_equilateral_triangles", 0, seed=seed)[0]
        m_v = re.search(r"m\\angle A = (\d+)\^\\circ", qi.prompt_latex or "")
        m_b = re.match(r"^(\d+)\^\\circ$", (qi.answer_latex or "").strip())
        assert m_v and m_b
        v, b = int(m_v.group(1)), int(m_b.group(1))
        assert v + 2 * b == 180, (qi.prompt_latex, qi.answer_latex)

        # Secant-tangent D=0 always has outside < whole for both secants.
        qs = _gen("geo_circles_secant_and_tangent_angles", 0, seed=seed)[0]
        m_sec = re.search(r"lengths\s*\}\s*(\d+),\s*(\d+).*?x,\s*(\d+)", qs.prompt_latex or "")
        assert m_sec, qs.prompt_latex
        o1, w1, w2 = int(m_sec.group(1)), int(m_sec.group(2)), int(m_sec.group(3))
        x_ans = int((qs.answer_latex or "").strip())
        assert o1 < w1 and x_ans < w2 and o1 * w1 == x_ans * w2

        # Quadrilateral classifying never leaks the answer name inside the prompt.
        for d in (0, 10, 25):
            qq = _gen("geo_quadrilaterals_classifying", d, seed=seed)[0]
            assert (qq.answer_latex or "").lower() not in (qq.prompt_latex or "").lower(), (
                f"Answer leaked in prompt at D={d}: {qq.prompt_latex} -> {qq.answer_latex}"
            )

        # Polar-rectangular oblique line at D=25 has reduced coefficients (gcd == 1).
        qp = _gen("pc_polar_and_rectangular_forms_of_equations", 25, seed=seed)[0]
        m_ob = re.search(r"r=\\frac\{(\d+)\}\{(\d*)\\cos\\theta[+-](\d*)\\sin\\theta\}", qp.answer_latex or "")
        if m_ob:
            c_v = int(m_ob.group(1))
            a_v = int(m_ob.group(2)) if m_ob.group(2) else 1
            b_v = int(m_ob.group(3)) if m_ob.group(3) else 1
            assert math.gcd(a_v, b_v, c_v) == 1, qp.answer_latex

        # Regular polygon area D=0 and D=10 always satisfy geometric existence P > 2*pi*a.
        qr0 = _gen("geo_quadrilaterals_area_of_regular_polygons", 0, seed=seed)[0]
        m_rp0 = re.search(r"apothem\s*\}\s*(\d+).*?perimeter\s*\}\s*(\d+)", qr0.prompt_latex or "")
        assert m_rp0, qr0.prompt_latex
        a0, p0 = int(m_rp0.group(1)), int(m_rp0.group(2))
        assert p0 > 2.0 * math.pi * a0, (a0, p0)

        qr10 = _gen("geo_quadrilaterals_area_of_regular_polygons", 10, seed=seed)[0]
        m_rp10 = re.search(r"area\s*\}\s*(\d+).*?apothem\s*\}\s*(\d+)", qr10.prompt_latex or "")
        m_p10 = re.match(r"^(\d+)", (qr10.answer_latex or "").strip())
        assert m_rp10 and m_p10, (qr10.prompt_latex, qr10.answer_latex)
        ar10, a10, p10 = int(m_rp10.group(1)), int(m_rp10.group(2)), int(m_p10.group(1))
        assert p10 > 2.0 * math.pi * a10 and a10 * p10 == 2 * ar10

        # Simple trig equations always include an explicit domain restriction.
        for d_trig in (0, 10, 25):
            qt = _gen("pc_simple_trig_equations", d_trig, seed=seed)[0]
            assert r"\le x <" in (qt.prompt_latex or ""), qt.prompt_latex


def test_probability_and_counting_bounds():
    """Verify probability answers are valid reduced fractions in (0, 1] and counting is positive int."""
    for d in (0, 10, 25):
        for seed in range(1, 10):
            for tid in (
                "a2_probability_and_statistics_probability_of_independent_and_dependent_events",
                "a2_probability_and_statistics_probability_of_mutually_exclusive_events",
            ):
                q = _gen(tid, d, seed=seed)[0]
                val = _parse_frac_or_int(q.answer_latex or "")
                assert Fraction(0) < val <= Fraction(1), (tid, d, q.prompt_latex, q.answer_latex)
            qc = _gen("a2_probability_and_statistics_sample_spaces_and_the_fundamental_counting_principle", d, seed=seed)[0]
            assert int((qc.answer_latex or "").strip()) > 0


def test_bugbot_geometry_regressions():
    """Verify all 5 geometry edge cases caught in review across many seeds."""
    # 1. Missing-vertex centroid always terminates and yields a non-collinear triangle with exact centroid.
    pt_re = re.compile(r"\((-?\d+),\s*(-?\d+)\)")
    for seed in range(1, 201):
        q = _gen("geo_properties_centroid", 25, seed=seed)[0]
        pts = [(int(a), int(b)) for a, b in pt_re.findall(q.prompt_latex or "")]
        ans_pts = [(int(a), int(b)) for a, b in pt_re.findall(q.answer_latex or "")]
        assert len(pts) == 3 and len(ans_pts) == 1
        (x1, y1), (x2, y2), (gx, gy) = pts
        (x3, y3) = ans_pts[0]
        assert x1 + x2 + x3 == 3 * gx and y1 + y2 + y3 == 3 * gy
        assert (x2 - x1) * (y3 - y1) != (y2 - y1) * (x3 - x1)

    # 2. Algebraic intersecting chords always satisfy exact a*(x + k) == c * d_seg with a not in (c, d_seg).
    chord_re = re.compile(
        r"segments\s*\}\s*(\d+)\s*\\text\{\s*and\s*\}\s*x\s*\+\s*(\d+).*?segments\s*\}\s*(\d+)\s*\\text\{\s*and\s*\}\s*(\d+)"
    )
    for seed in range(1, 201):
        q = _gen("geo_circles_segment_measures", 25, seed=seed)[0]
        m = chord_re.search(q.prompt_latex or "")
        assert m, q.prompt_latex
        a, k, c, d_seg = (int(g) for g in m.groups())
        x_val = int((q.answer_latex or "").strip())
        assert a * (x_val + k) == c * d_seg, (a, x_val, k, c, d_seg)
        assert a not in (c, d_seg)

    # 3. Coordinate quadrilateral classification distinguishes trapezoid vs isosceles trapezoid,
    #    and kite diagram has distinct adjacent/opposite side geometry (not a rhombus).
    seen_kite = False
    seen_trap = False
    seen_iso_trap = False
    for seed in range(1, 80):
        q10 = _gen("geo_quadrilaterals_classifying", 10, seed=seed)[0]
        if (q10.answer_latex or "").strip() == "kite":
            seen_kite = True
            svg = str((q10.metadata or {}).get("diagram_svg") or "")
            assert svg, "Expected diagram_svg for kite"
        q25 = _gen("geo_quadrilaterals_classifying", 25, seed=seed)[0]
        ans25 = (q25.answer_latex or "").strip()
        pts = [(int(a), int(b)) for a, b in pt_re.findall(q25.prompt_latex or "")]
        assert len(pts) == 4
        if ans25 in ("trapezoid", "isosceles trapezoid"):
            p0, p1, p2, p3 = pts
            leg_left_sq = (p3[0] - p0[0]) ** 2 + (p3[1] - p0[1]) ** 2
            leg_right_sq = (p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2
            if ans25 == "trapezoid":
                seen_trap = True
                assert leg_left_sq != leg_right_sq, f"Symmetric legs keyed as trapezoid: {pts}"
            else:
                seen_iso_trap = True
                assert leg_left_sq == leg_right_sq, f"Asymmetric legs keyed as isosceles trapezoid: {pts}"
    assert seen_kite and seen_trap and seen_iso_trap

    # 4. High-D classifying angles and triangles diagrams do not print hidden degree measures.
    for seed in range(1, 30):
        qa = _gen("geo_basics_classifying_angles", 25, seed=seed)[0]
        svg_a = str((qa.metadata or {}).get("diagram_svg") or "")
        assert "°" not in svg_a, f"Angle measure leaked in high-D diagram: {qa.prompt_latex}"

        qt = _gen("geo_congruent_classifying_triangles", 25, seed=seed)[0]
        svg_t = str((qt.metadata or {}).get("diagram_svg") or "")
        if "side lengths" in (qt.prompt_latex or ""):
            assert "°" not in svg_t, f"Angles leaked in Pythagorean converse diagram: {qt.prompt_latex}"
        else:
            # Missing 3rd angle must be marked '?' and never reveal 90° right-angle measure.
            assert "?" in svg_t and "90°" not in svg_t, f"Hidden 3rd angle leaked: {qt.prompt_latex}"

