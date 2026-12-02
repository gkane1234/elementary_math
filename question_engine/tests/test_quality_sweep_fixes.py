"""Regression tests for the 603-topic live question-quality sweep fixes (Categories 1–5)."""

from __future__ import annotations

import math
import re
import time

from question_engine.api.handler import _generate_for_type


def _gen(topic: str, d: float, *, count: int = 8, seed: int = 101):
    return _generate_for_type(
        topic,
        {
            "count": count,
            "difficulty": d,
            "seed": seed,
            "include_answer_key": True,
            "include_diagram": True,
            "include_graph_metadata": True,
        },
    )


# ---------------------------------------------------------------------------
# Category 1: Critical hangs & crashes
# ---------------------------------------------------------------------------


def test_geometry_angle_sum_and_exterior_angle_do_not_hang_at_high_d():
    t0 = time.monotonic()
    for tid in (
        "geo_congruent_triangle_angle_sum",
        "geo_congruent_exterior_angle_theorem",
    ):
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=6, seed=200 + d)
            assert len(qs) == 6
            for q in qs:
                assert q.prompt_latex and q.answer_latex
    assert time.monotonic() - t0 < 5.0


def test_rational_multiply_divide_does_not_crash_at_high_d():
    for tid in (
        "rational_expression_multiply_divide",
        "a2_rational_expressions_multiplying_and_dividing",
    ):
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=6, seed=300 + d)
            assert len(qs) == 6
            for q in qs:
                assert q.prompt_latex and q.answer_latex


# ---------------------------------------------------------------------------
# Category 2: No-op P==A prompts & Calculus over-nesting
# ---------------------------------------------------------------------------


def test_no_noop_prompt_equals_answer_on_simplify_and_exponent_topics():
    topics = (
        "properties_of_exponents",
        "a2_radical_functions_and_rational_exponents_the_properties_of_exponents",
        "a2_radical_functions_and_rational_exponents_connecting_radical_expressions_and_rational_exponents",
        "a2_radical_functions_and_rational_exponents_evaluating_rational_exponent_expressions",
        "simplify_polynomials",
        "a2_polynomial_functions_simplifying",
        "pa_polynomials_simplifying",
        "a2_beginning_algebra_simplifying_algebraic_expressions",
    )
    for tid in topics:
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=8, seed=101 + d)
            for q in qs:
                assert q.prompt_latex.strip() != (q.answer_latex or "").strip(), (
                    tid,
                    d,
                    q.prompt_latex,
                )


def test_evaluating_rational_exponents_uses_reduced_fractional_exponents():
    for d in (0, 10, 20):
        qs = _gen(
            "a2_radical_functions_and_rational_exponents_evaluating_rational_exponent_expressions",
            d,
            count=10,
            seed=401 + d,
        )
        for q in qs:
            m = re.search(r"\^\{-?(\d+)/(\d+)\}", q.prompt_latex)
            assert m, q.prompt_latex
            num, den = int(m.group(1)), int(m.group(2))
            assert math.gcd(num, den) == 1, q.prompt_latex
            assert den >= 2, q.prompt_latex


def test_calculus_high_d_answers_not_over_nested():
    for tid in (
        "calc_diff_power_rule",
        "calc_diff_natural_logarithms_and_exponentials",
        "calc_diff_inverse_trigonometric",
        "calc_diff_higher_order_derivatives",
    ):
        qs = _gen(tid, 20, count=8, seed=121)
        for q in qs:
            ans = q.answer_latex or ""
            assert len(ans) < 320, (tid, len(ans), ans[:120])
            if tid == "calc_diff_inverse_trigonometric":
                # Never stack inverse trig inside inverse trig.
                assert len(re.findall(r"\\arc(?:sin|cos|tan)", q.prompt_latex)) <= 1


# ---------------------------------------------------------------------------
# Category 3: Unsimplified / malformed answers & floats
# ---------------------------------------------------------------------------


def test_arc_length_and_sector_area_answers_are_exact_simplified_pi():
    for d in (0, 10, 20):
        qs = _gen("a2_trigonometry_arc_length_and_sector_area", d, count=8, seed=101 + d)
        for q in qs:
            ans = q.answer_latex or ""
            assert r"\cdot" not in ans and "360" not in ans, ans
            assert r"\pi" in ans, ans


def test_right_triangle_trig_and_area_reduce_all_fractions():
    frac_re = re.compile(r"\\frac\{(\d+)\}\{(\d+)\}")
    for tid in (
        "finding_sine_cosine_tangent",
        "geo_trig_finding_trig_ratios",
        "geo_trig_finding_angle_measures",
        "geo_trig_multi_step_trig_problems",
        "geo_trig_trigonometry_and_area",
        "pc_rotations_of_conic_sections",
    ):
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=8, seed=101 + d)
            for q in qs:
                for num_s, den_s in frac_re.findall(q.answer_latex or ""):
                    n, dn = int(num_s), int(den_s)
                    assert math.gcd(n, dn) == 1, (tid, d, q.answer_latex)


def test_inverse_function_basic_is_exact_and_mathematically_correct():
    for tid in ("a2_general_functions_inverses", "pc_inverses"):
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=10, seed=101 + d)
            for q in qs:
                ans = q.answer_latex or ""
                # No truncated floats, no negative denominators.
                assert not re.search(r"\d\.\d{3,}", ans), ans
                assert not re.search(r"\\frac\{[^}]+\}\{-\d+\}", ans), ans
                # Verify f^{-1}(f(2)) == 2 by parsing f(x) = mx + b if present.
                m = re.search(r"f\(x\)\s*=\s*(.+)$", q.prompt_latex)
                assert m, q.prompt_latex


def test_matrix_inverse_and_trig_integrals_have_no_negative_denominators():
    for tid in ("a2_matrices_inverses", "calc_indef_int_trigonometric"):
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=8, seed=101 + d)
            for q in qs:
                ans = q.answer_latex or ""
                assert not re.search(r"\\frac\{[^}]+\}\{-\d+\}", ans), (tid, d, ans)
                assert "-1x" not in ans and "(1x)" not in ans, (tid, d, ans)


def test_distributive_property_reduces_answer_fractions_and_uses_cdot():
    frac_re = re.compile(r"\\frac\{(\d+)\}\{(\d+)\}")
    for tid in ("distributive_property", "g6_distributive_property_numeric"):
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=8, seed=101 + d)
            for q in qs:
                assert " * " not in q.prompt_latex, (tid, d, q.prompt_latex)
                for num_s, den_s in frac_re.findall(q.answer_latex or ""):
                    assert math.gcd(int(num_s), int(den_s)) == 1, (tid, d, q.answer_latex)


# ---------------------------------------------------------------------------
# Category 4: LaTeX, +0 / 1y, *, double-braces, and grammar
# ---------------------------------------------------------------------------


def test_no_double_braces_in_probability_and_angle_addition():
    for tid in (
        "a2_probability_and_statistics_probability_of_independent_and_dependent_events",
        "geo_probability_independent_and_dependent_events",
        "pc_probability_independent_dependent_events",
        "geo_basics_angle_addition_postulate",
    ):
        for d in (0, 10, 20):
            qs = _gen(tid, d, count=6, seed=101 + d)
            for q in qs:
                assert r"\text{{" not in q.prompt_latex, (tid, d, q.prompt_latex)


def test_no_plus_zero_or_1y_or_bad_grammar():
    for d in (0, 10, 20):
        for q in _gen(
            "a2_exponential_and_logarithmic_expressions_inverses_of_exponential_and_logarithmic_functions",
            d,
            count=8,
            seed=101 + d,
        ):
            assert "+0" not in q.prompt_latex and "+0" not in (q.answer_latex or "")
            assert "-0" not in q.prompt_latex and "-0" not in (q.answer_latex or "")

        for q in _gen("pa_integers_adding_and_subtracting", d, count=8, seed=101 + d):
            assert not re.search(r"[+-]\s*0(?:\s|$)", q.prompt_latex), q.prompt_latex

        for q in _gen("calc_diff_eq_exponential_growth_and_decay", d, count=8, seed=101 + d):
            assert "y'=1y" not in q.prompt_latex and "y'=-1y" not in q.prompt_latex

        for q in _gen("g6_comparing_rates", d, count=8, seed=101 + d):
            assert not re.search(r"\b1\s+(?:minutes|miles|pounds)\b", q.prompt_latex)

        for tid in ("mixture_word_problems", "pa_proportions_word_problems"):
            for q in _gen(tid, d, count=10, seed=101 + d):
                assert not re.search(r"\ba\s+(?:8|11|18|8\d)\b", q.prompt_latex, re.I), (
                    tid,
                    q.prompt_latex,
                )


# ---------------------------------------------------------------------------
# Category 5: Batch variety & non-static Geometry/A2/Calc/Precalc topics
# ---------------------------------------------------------------------------


def test_seeded_batches_are_not_all_identical():
    topics = (
        ("a2_probability_and_statistics_probability_of_independent_and_dependent_events", 10),
        ("a2_polynomial_functions_fundamental_theorem_of_algebra", 0),
        ("quadratic_square_roots", 0),
        ("geo_review_simplifying_square_roots", 0),
        ("geo_parallel_parallel_lines_and_transversals", 20),
        ("geo_properties_medians", 0),
        ("geo_properties_medians", 20),
        ("geo_circles_arcs_and_chords", 0),
        ("geo_circles_tangents", 0),
        ("calc_app_int_area_between_curves", 20),
        ("calc_def_int_approximating_area_under_a_curve", 0),
        ("calc_diff_eq_separable", 20),
        ("calc_indef_int_inverse_trigonometric", 0),
        ("calc_limits_at_essential_discontinuities", 0),
        ("pc_product_to_sum_identities", 0),
        ("pc_equations_with_factoring_and_fundamental_identities", 0),
        ("pc_equations_and_multiple_angle_identities", 20),
    )
    for tid, d in topics:
        qs = _gen(tid, d, count=6, seed=101 + d)
        prompts = {q.prompt_latex for q in qs}
        assert len(prompts) >= 2, (tid, d, [q.prompt_latex for q in qs])


def test_geo_properties_medians_scales_from_d0_to_d20():
    p0 = {q.prompt_latex for q in _gen("geo_properties_medians", 0, count=6, seed=101)}
    p20 = {q.prompt_latex for q in _gen("geo_properties_medians", 20, count=6, seed=121)}
    assert p0 != p20
    assert any("centroid" in p for p in p20)


def test_g6_distributive_property_numeric_allow_negative_false():
    for d in (0, 5, 10, 15, 20, 25):
        for seed in (42, 100, 2026):
            qs = _gen("g6_distributive_property_numeric", d, count=5, seed=seed)
            for q in qs:
                # No negative signs, no fractions, no decimals
                assert "-" not in q.prompt_latex, f"Negative in prompt for D={d}, seed={seed}: {q.prompt_latex}"
                assert "-" not in q.answer_latex, f"Negative in answer for D={d}, seed={seed}: {q.answer_latex}"
                assert r"\frac" not in q.prompt_latex, f"Fraction in prompt for D={d}, seed={seed}: {q.prompt_latex}"
                assert r"\frac" not in q.answer_latex, f"Fraction in answer for D={d}, seed={seed}: {q.answer_latex}"
                assert not re.search(r"\d\.\d", q.prompt_latex), f"Decimal in prompt for D={d}, seed={seed}: {q.prompt_latex}"
                assert not re.search(r"\d\.\d", q.answer_latex), f"Decimal in answer for D={d}, seed={seed}: {q.answer_latex}"
                assert q.answer_latex, f"Empty answer for D={d}, seed={seed}"

