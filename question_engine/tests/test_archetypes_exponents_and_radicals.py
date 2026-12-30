"""Tests for Domain #3 (exponents_and_radicals): scoping, API graph metadata, and verifiers."""

from __future__ import annotations

import json

import pytest

import question_engine.types  # noqa: F401
from question_engine.api.handler import handle_generate
from question_engine.archetypes import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ChallengeGraph,
    ChallengeNode,
    QuestionInstance,
    generate_for_topic_from_archetypes,
)
from question_engine.archetypes.verifiers import (
    verify_consecutive_integer_root_bound,
    verify_exact_numeric_evaluation,
    verify_radical_function_evaluation,
    verify_radical_graph_instance,
    verify_rationalized_radical_quotient,
    verify_real_radical_equation_roots,
    verify_real_variable_root_abs_value,
)


def _dummy_graph() -> ChallengeGraph:
    return ChallengeGraph(
        nodes=(ChallengeNode("c:1", "concept", "radicals", 1.0, 4, 0),),
        edges=(),
    )


def test_stage_and_explicit_topic_exclusions() -> None:
    # Algebra 1 radical_simplification (learner_stage=4) must never emit cube/4th roots.
    for reg in ("easy", "medium", "hard"):
        qs = generate_for_topic_from_archetypes(
            "radical_simplification",
            {"region": reg, "count": 10, "seed": 300},
        )
        for q in qs:
            assert r"\sqrt[3]" not in q.prompt_latex, q.prompt_latex
            assert r"\sqrt[4]" not in q.prompt_latex, q.prompt_latex

    # Geometry Review (learner_stage=5, explicit exclusions) must omit higher indices and variables.
    for reg in ("easy", "medium", "hard"):
        qs = generate_for_topic_from_archetypes(
            "geo_review_simplifying_square_roots",
            {"region": reg, "count": 10, "seed": 400},
        )
        for q in qs:
            assert r"\sqrt[3]" not in q.prompt_latex, q.prompt_latex
            assert r"\sqrt[4]" not in q.prompt_latex, q.prompt_latex
            assert "mod_variable_radicand" not in (q.metadata.get("modifiers") or [])
            assert "mod_higher_index_radical" not in (q.metadata.get("modifiers") or [])

    # Algebra 2 simplifying_radicals (learner_stage=5) should emit higher-index roots at medium/hard.
    seen_higher = False
    for reg in ("medium", "hard"):
        qs = generate_for_topic_from_archetypes(
            "a2_radical_functions_and_rational_exponents_simplifying_radicals",
            {"region": reg, "count": 16, "seed": 500},
        )
        if any(r"\sqrt[3]" in q.prompt_latex or r"\sqrt[4]" in q.prompt_latex for q in qs):
            seen_higher = True
    assert seen_higher, "Expected Algebra 2 simplifying_radicals to emit cube/4th roots"


def test_opt_in_api_dispatch_and_graph_metadata() -> None:
    for tid in (
        "pa_squares_and_square_roots",
        "properties_of_exponents",
        "scientific_notation_operations",
        "radical_distance_formula",
        "radical_midpoint_formula",
        "a2_radical_functions_and_rational_exponents_rational_exponent_equations",
        "a2_radical_functions_and_rational_exponents_domain_and_range_of_radical_functions",
    ):
        status, _headers, raw = handle_generate({
            "type_id": tid,
            "settings": {"use_archetype_engine": True, "region": "medium", "count": 2, "seed": 91},
        })
        assert status == 200, (tid, raw)
        payload = json.loads(raw)
        assert len(payload["questions"]) == 2
        for q in payload["questions"]:
            assert q["metadata"]["engine"] == "challenge_graph_v2"

    # Graphing radical functions must emit blank prompt graph_spec + keyed answer_graph_spec.
    status, _headers, raw = handle_generate({
        "type_id": "a2_radical_functions_and_rational_exponents_graphing_radical_equations",
        "settings": {"use_archetype_engine": True, "region": "hard", "count": 2, "seed": 99},
    })
    assert status == 200, raw
    payload = json.loads(raw)
    assert len(payload["questions"]) == 2
    for q in payload["questions"]:
        meta = q["metadata"]
        assert meta["graph_role"] == "blank"
        assert "graph_spec" in meta
        assert "answer_graph_spec" in meta
        assert "coordinate_plane" in meta
        assert meta["graph_spec"]["functions"] == []
        assert meta["answer_graph_spec"]["functions"]


def test_verifier_invariants_reject_bad_forms_and_accept_odd_roots() -> None:
    unrationalized = QuestionInstance(
        archetype_id="rad_divide_and_rationalize",
        prompt_latex=r"\text{Simplify: } \frac{1}{\sqrt{2}}",
        prompt_text="Simplify: 1/sqrt(2)",
        answer_latex=r"\frac{1}{\sqrt{2}}",
        graph=_dummy_graph(),
    )
    with pytest.raises(AssertionError, match="Un-rationalized denominator"):
        verify_rationalized_radical_quotient(unrationalized)

    bad_extraneous = QuestionInstance(
        archetype_id="eq_solve_single_radical",
        prompt_latex=r"\text{Solve for } x\text{: } \sqrt{2x + 15} = x",
        prompt_text="Solve for x: sqrt(2x + 15) = x",
        answer_latex=r"x = -3, x = 5",
        graph=_dummy_graph(),
        knobs={"algebraic_candidates": ["-3", "5"]},
    )
    with pytest.raises(AssertionError, match="extraneous"):
        verify_real_radical_equation_roots(bad_extraneous)

    good_odd_root = QuestionInstance(
        archetype_id="eq_solve_single_radical",
        prompt_latex=r"\text{Solve for } x\text{: } \sqrt[3]{x + 1} = -2",
        prompt_text="Solve for x: root(3, x + 1) = -2",
        answer_latex=r"x = -9",
        graph=_dummy_graph(),
        knobs={"algebraic_candidates": ["-9"]},
    )
    verify_real_radical_equation_roots(good_odd_root)


def test_new_textbook_mined_verifiers_and_cbrt_graph_metadata() -> None:
    import random

    # verify_exact_numeric_evaluation accepts odd negative roots and non-real even roots.
    verify_exact_numeric_evaluation(QuestionInstance(
        archetype_id="rad_evaluate_perfect_squares_and_roots",
        prompt_latex=r"\text{Evaluate: } \sqrt[5]{-32}",
        prompt_text="Evaluate: root(5, -32)",
        answer_latex="-2",
        graph=_dummy_graph(),
    ))
    verify_exact_numeric_evaluation(QuestionInstance(
        archetype_id="rad_evaluate_perfect_squares_and_roots",
        prompt_latex=r"\text{Evaluate: } \sqrt[4]{-16}",
        prompt_text="Evaluate: root(4, -16)",
        answer_latex=r"\text{Not a real number}",
        graph=_dummy_graph(),
    ))

    # verify_consecutive_integer_root_bound
    good_bound = QuestionInstance(
        archetype_id="rad_estimate_between_consecutive_integers",
        prompt_latex=r"\text{Estimate between two consecutive whole numbers: } \sqrt{60}",
        prompt_text="Estimate between two consecutive whole numbers: sqrt(60)",
        answer_latex=r"7 < \sqrt{60} < 8",
        graph=_dummy_graph(),
    )
    verify_consecutive_integer_root_bound(good_bound)
    bad_bound = QuestionInstance(
        archetype_id="rad_estimate_between_consecutive_integers",
        prompt_latex=r"\text{Estimate between two consecutive whole numbers: } \sqrt{60}",
        prompt_text="Estimate between two consecutive whole numbers: sqrt(60)",
        answer_latex=r"6 < \sqrt{60} < 8",
        graph=_dummy_graph(),
    )
    with pytest.raises(AssertionError):
        verify_consecutive_integer_root_bound(bad_bound)

    # verify_real_variable_root_abs_value rejects missing \lvert...\rvert bars.
    missing_abs = QuestionInstance(
        archetype_id="rad_simplify_variable_root_abs_value",
        prompt_latex=r"\text{Simplify (variables may represent any real number): } \sqrt{16 x^{2}}",
        prompt_text="Simplify: sqrt(16 x^2)",
        answer_latex=r"4 x",
        graph=_dummy_graph(),
        knobs={"abs_required": True},
    )
    with pytest.raises(AssertionError, match="Missing absolute value bars"):
        verify_real_variable_root_abs_value(missing_abs)

    good_abs = QuestionInstance(
        archetype_id="rad_simplify_variable_root_abs_value",
        prompt_latex=r"\text{Simplify (variables may represent any real number): } \sqrt{16 x^{2}}",
        prompt_text="Simplify: sqrt(16 x^2)",
        answer_latex=r"4 \lvert x \rvert",
        graph=_dummy_graph(),
        knobs={"abs_required": True},
    )
    verify_real_variable_root_abs_value(good_abs)

    # verify_radical_function_evaluation handles non-real domain evaluation.
    nonreal_eval = QuestionInstance(
        archetype_id="fn_evaluate_radical_function",
        prompt_latex=r"\text{For } f(x) = \sqrt{2x - 1}\text{, find } f(-2).",
        prompt_text="For f(x) = sqrt(2x - 1), find f(-2).",
        answer_latex=r"\text{Not a real number}",
        graph=_dummy_graph(),
        knobs={"x_val": -2},
    )
    verify_radical_function_evaluation(nonreal_eval)

    # Cube-root graphing emits cbrt(...) in answer_graph_spec.functions and satisfies guide points.
    graph_arch = GLOBAL_ARCHETYPE_REGISTRY.get_archetype("fn_graph_radical_function")
    cbrt_inst = graph_arch.generator_fn(0.85, frozenset({"mod_higher_index_radical"}), random.Random(17), {})
    verify_radical_graph_instance(cbrt_inst)
    fns = cbrt_inst.extra_metadata["answer_graph_spec"]["functions"]
    assert any("cbrt(" in fn for fn in fns), f"Expected cbrt(...) in {fns}"

