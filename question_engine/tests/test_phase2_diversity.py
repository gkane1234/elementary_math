"""Regression tests for Phase 2 shared-family upgrades and course unlocks."""

from __future__ import annotations

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.qa.topic_fit import norm_prompt


def _distinct_templates(type_id: str, *, d_values: tuple[float, ...] = (2, 10, 18)) -> int:
    seen: set[str] = set()
    for d in d_values:
        for seed in (101, 202, 303):
            q = _generate_for_type(
                type_id,
                {"difficulty": d, "seed": seed, "count": 1, "include_answer_key": True},
            )[0]
            assert q.prompt_latex
            assert q.answer_latex
            seen.add(norm_prompt(q.prompt_latex or q.prompt_text or ""))
    return len(seen)


def test_a2_trig_uses_trig_skeleton_and_sum_diff_modes():
    for tid in (
        "a2_trigonometry_angle_sum_difference_identities",
        "pc_sum_and_difference_identities",
    ):
        qs = _generate_for_type(
            tid,
            {"difficulty": 14, "seed": 7, "count": 12, "include_answer_key": True},
        )
        methods = {m for q in qs for m in ((q.metadata or {}).get("methods_used") or [])}
        assert all((q.metadata or {}).get("skeleton_pattern") == "TrigSumDiff" for q in qs)
        assert "reverse_collapse" in methods or "two_angle_triangle" in methods or "exact_eval" in methods
        assert _distinct_templates(tid) >= 4

    qs_da = _generate_for_type(
        "a2_trigonometry_double_angle_half_angle_identities",
        {"difficulty": 14, "seed": 7, "count": 8, "include_answer_key": True},
    )
    assert all((q.metadata or {}).get("skeleton_pattern") == "TrigDoubleAngle" for q in qs_da)
    assert len({norm_prompt(q.prompt_latex or "") for q in qs_da}) >= 3


def test_conic_sections_multi_mode_and_clean_format():
    for tid in (
        "a2_conic_sections_circles_writing_equations",
        "a2_conic_sections_ellipses_writing_equations",
        "a2_conic_sections_hyperbolas_writing_equations",
        "a2_conic_sections_classifying",
        "pc_parabolas_writing_equations",
    ):
        assert _distinct_templates(tid) >= 3
        qs = _generate_for_type(
            tid,
            {"difficulty": 14, "seed": 11, "count": 6, "include_answer_key": True},
        )
        for q in qs:
            assert "-(-" not in (q.prompt_latex or "")
            assert "-(-" not in (q.answer_latex or "")


def test_sequences_and_series_multi_mode():
    for tid in (
        "a2_sequences_and_series_arithmetic_sequences",
        "a2_sequences_and_series_geometric_sequences",
        "a2_sequences_and_series_arithmetic_and_geometric_mean",
        "a2_sequences_and_series_arithmetic_series",
        "a2_sequences_and_series_geometric_series",
    ):
        assert _distinct_templates(tid) >= 3


def test_wp_diversity_across_shared_families():
    assert _distinct_templates("coin_word_problems") >= 5
    assert _distinct_templates("mixture_word_problems") >= 5
    assert _distinct_templates("a2_equations_and_inequalities_mixture_word_problems") >= 5
    assert _distinct_templates("systems_word_problems") >= 4
    assert _distinct_templates("pa_equations_two_step_word_problems") >= 5


def test_lhopital_and_area_between_curves_batch_diversity():
    qs_lh = _generate_for_type(
        "calc_app_diff_lhopitals_rule",
        {"difficulty": 14, "seed": 13, "count": 6, "include_answer_key": True},
    )
    assert len({q.prompt_latex for q in qs_lh}) >= 4
    assert _distinct_templates("calc_app_diff_lhopitals_rule") >= 6
    assert _distinct_templates("calc_app_int_area_between_curves") >= 4
