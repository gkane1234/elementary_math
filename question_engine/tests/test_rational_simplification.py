"""Tests for rational simplification cancel-factor settings."""

from __future__ import annotations

import question_engine.types  # noqa: F401 — register types
from question_engine.core.base import QUESTION_TYPES
from question_engine.settings.generator_profiles import schema_for_generator
from question_engine.settings.presets import apply_difficulty_presets, lookup_difficulty_preset


def test_schema_exposes_cancel_factor_count():
    keys = {field.key for field in schema_for_generator("rational_simplification")}
    assert "cancel_factor_count" in keys
    field = next(
        f for f in schema_for_generator("rational_simplification") if f.key == "cancel_factor_count"
    )
    assert field.type == "select"
    assert field.label == "Canceling factors"
    assert field.default == "1"
    assert field.options == ["0", "1", "2", "3", "4", "auto"]
    # Sits with the difficulty control in the topic options modal.
    assert field.group == "difficulty"
    # Shared with add/subtract catalog aliases.
    a2 = next(
        f
        for f in schema_for_generator("a2_rational_expressions_simplifying")
        if f.key == "cancel_factor_count"
    )
    assert a2.options == field.options
    add = next(
        f
        for f in schema_for_generator("a2_rational_expressions_adding_and_subtracting")
        if f.key == "cancel_factor_count"
    )
    assert add.options == field.options
    mul = next(
        f
        for f in schema_for_generator("rational_expression_multiply_divide")
        if f.key == "cancel_factor_count"
    )
    assert mul.label == "Canceling factors"
    assert mul.options == field.options


def test_presets_use_cancel_factor_count():
    easy = lookup_difficulty_preset("easy", type_id="rational_simplification")
    medium = lookup_difficulty_preset("medium", type_id="rational_simplification")
    hard = lookup_difficulty_preset("hard", type_id="rational_simplification")

    assert easy["cancel_factor_count"] == 1
    assert medium["cancel_factor_count"] == 1
    assert hard["cancel_factor_count"] == 2
    assert "max_cancel_factors" not in easy
    assert "max_cancel_factors" not in hard


def test_exact_cancel_factor_count_respected():
    qt = QUESTION_TYPES["rational_simplification"]
    for n, diff in ((0, 10), (1, 0), (2, 10), (3, 20)):
        settings = {
            "difficulty": diff,
            "cancel_factor_count": n,
            "count": 4,
            "include_answer_key": True,
            "seed": 1000 + n * 50,
        }
        questions = qt.generate(settings)
        assert len(questions) == 4
        for q in questions:
            assert q.metadata["cancel_factor_count"] == n
            assert q.prompt_latex
            assert q.answer_latex


def test_auto_cancel_factor_count_generates_valid_questions():
    qt = QUESTION_TYPES["rational_simplification"]
    for diff in (0, 10, 20):
        questions = qt.generate(
            {
                "difficulty": diff,
                "cancel_factor_count": "auto",
                "count": 4,
                "include_answer_key": True,
                "seed": 2000 + diff,
            }
        )
        assert len(questions) == 4
        for q in questions:
            assert q.metadata["cancel_factor_count"] >= 0
            assert q.prompt_latex
            assert q.answer_latex


def test_generate_metadata_includes_cancel_count():
    qt = QUESTION_TYPES["rational_simplification"]
    settings = apply_difficulty_presets(
        {
            "difficulty_tier": "hard",
            "count": 5,
            "include_answer_key": True,
            "cancel_factor_count": 2,
        },
        type_id="rational_simplification",
    )
    questions = qt.generate(settings)
    assert len(questions) == 5
    for q in questions:
        assert q.metadata["cancel_factor_count"] == 2
        assert q.prompt_latex
        assert q.answer_latex
