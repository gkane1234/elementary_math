"""Tests for Domain #6: arithmetic_and_expressions Challenge-Graph v2 pack."""

from __future__ import annotations

import json
import random

import question_engine.types  # noqa: F401
from question_engine.api.handler import handle_generate
from question_engine.archetypes import (
    ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK,
    audit_domain,
    generate_for_topic_from_archetypes,
)

_DIAGRAM_ARCHETYPES = (
    "arith_equal_groups_how_many_groups",
    "arith_equal_groups_amount_per_group",
    "numline_read_and_locate_points",
    "numline_signed_context_and_hops",
    "prop_distributive_numeric_area_model",
    "prop_distributive_algebraic_area_model",
)


def test_ae_domain_pack_audit_passes() -> None:
    res = audit_domain("arithmetic_and_expressions")
    assert res.passed, (
        [a.errors for a in res.archetype_results if not a.passed],
        [t.errors for t in res.topic_results if not t.passed],
        [s for s in res.shift_results if not s["passed"]],
    )
    assert len(res.archetype_results) == 29
    assert len(res.topic_results) == 37
    assert len(res.shift_results) == 9
    assert all(s["passed"] for s in res.shift_results)


def test_ae_mined_sections_and_deferred_objectives() -> None:
    pack = ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK
    assert len(pack.mined_sections) == 25
    assert len(pack.deferred_textbook_objectives) >= 1
    assert all(not ts.default_live for ts in pack.topic_specs)


def test_ae_visual_archetypes_emit_svg() -> None:
    by_id = {a.archetype_id: a for a in ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK.archetypes}
    for aid in _DIAGRAM_ARCHETYPES:
        arch = by_id[aid]
        assert arch.generator_fn is not None
        for idx, intensity in enumerate((0.0, 0.5, 1.0)):
            inst = arch.generator_fn(intensity, frozenset(), random.Random(500 + idx), {})
            svg = str(inst.extra_metadata.get("diagram_svg") or "")
            assert "<svg" in svg, f"{aid} at i={intensity} missing diagram_svg"
            if arch.verify_fn is not None:
                arch.verify_fn(inst)


def test_ae_prompts_avoid_literal_dollar_signs() -> None:
    for arch in ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK.archetypes:
        assert arch.generator_fn is not None
        for idx, intensity in enumerate((0.0, 0.5, 1.0)):
            inst = arch.generator_fn(intensity, frozenset(), random.Random(1100 + idx), {})
            for field_name, text in (
                ("prompt_latex", inst.prompt_latex),
                ("prompt_text", inst.prompt_text),
                ("answer_latex", inst.answer_latex),
            ):
                assert "$" not in text and r"\$" not in text, (
                    f"{arch.archetype_id} {field_name} contains literal dollar sign: {text!r}"
                )


def test_ae_archetype_only_topics_generate() -> None:
    for tid, expected_arch_ids in (
        (
            "pa_whole_number_place_value_and_rounding",
            {"whole_place_value_and_rounding"},
        ),
        (
            "pa_properties_of_identity_inverses_and_zero",
            {
                "num_opposites_and_double_negation",
                "prop_commutative_and_associative_regroup",
                "prop_identity_inverses_and_zero",
            },
        ),
    ):
        status, _headers, raw = handle_generate({
            "type_id": tid,
            "settings": {"region": "medium", "count": 3, "seed": 812},
        })
        assert status == 200
        payload = json.loads(raw)
        assert len(payload["questions"]) == 3
        for q in payload["questions"]:
            assert q["metadata"]["archetype_id"] in expected_arch_ids

        qs = generate_for_topic_from_archetypes(
            tid, {"region": "hard", "count": 2, "seed": 912}
        )
        assert len(qs) == 2
