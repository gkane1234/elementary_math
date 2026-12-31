"""Tests for Domain #5: ratios_proportions_rates Challenge-Graph v2 pack."""

from __future__ import annotations

import json
import random

import question_engine.types  # noqa: F401
from question_engine.api.handler import handle_generate
from question_engine.archetypes import (
    RATIOS_PROPORTIONS_RATES_DOMAIN_PACK,
    audit_domain,
    generate_for_topic_from_archetypes,
)

_DIAGRAM_ARCHETYPES = (
    "ratio_part_part_whole_tape_model",
    "ratio_equivalent_table_and_double_number_line",
    "rate_compare_unit_rates_visual_and_verbal",
    "prop_similar_figures_missing_side",
)


def test_rpr_domain_pack_audit_passes() -> None:
    res = audit_domain("ratios_proportions_rates")
    assert res.passed, (
        [a.errors for a in res.archetype_results if not a.passed],
        [t.errors for t in res.topic_results if not t.passed],
        [s for s in res.shift_results if not s["passed"]],
    )
    assert len(res.archetype_results) == 22
    assert len(res.topic_results) == 20
    assert len(res.shift_results) == 6
    assert all(s["passed"] for s in res.shift_results)


def test_rpr_mined_sections_and_deferred_objectives() -> None:
    pack = RATIOS_PROPORTIONS_RATES_DOMAIN_PACK
    assert len(pack.mined_sections) == 16
    assert len(pack.deferred_textbook_objectives) >= 1
    assert all(not ts.default_live for ts in pack.topic_specs)


def test_rpr_visual_archetypes_emit_svg() -> None:
    by_id = {a.archetype_id: a for a in RATIOS_PROPORTIONS_RATES_DOMAIN_PACK.archetypes}
    for aid in _DIAGRAM_ARCHETYPES:
        arch = by_id[aid]
        assert arch.generator_fn is not None
        for idx, intensity in enumerate((0.0, 0.5, 1.0)):
            inst = arch.generator_fn(intensity, frozenset(), random.Random(400 + idx), {})
            svg = str(inst.extra_metadata.get("diagram_svg") or "")
            assert "<svg" in svg, f"{aid} at i={intensity} missing diagram_svg"
            if arch.verify_fn is not None:
                arch.verify_fn(inst)


def test_rpr_prompts_avoid_literal_dollar_signs() -> None:
    for arch in RATIOS_PROPORTIONS_RATES_DOMAIN_PACK.archetypes:
        assert arch.generator_fn is not None
        for idx, intensity in enumerate((0.0, 0.5, 1.0)):
            inst = arch.generator_fn(intensity, frozenset(), random.Random(1000 + idx), {})
            for field_name, text in (
                ("prompt_latex", inst.prompt_latex),
                ("prompt_text", inst.prompt_text),
                ("answer_latex", inst.answer_latex),
            ):
                assert "$" not in text and r"\$" not in text, (
                    f"{arch.archetype_id} {field_name} contains literal dollar sign: {text!r}"
                )


def test_rpr_archetype_only_topics_generate() -> None:
    for tid, expected_arch_ids in (
        (
            "pa_systems_of_measurement",
            {"unit_convert_single_step_customary_and_metric", "unit_convert_multi_step_rates_and_temperature"},
        ),
        (
            "pc_joint_and_combined_variation",
            {"var_power_joint_and_combined"},
        ),
    ):
        status, _headers, raw = handle_generate({
            "type_id": tid,
            "settings": {"region": "medium", "count": 3, "seed": 612},
        })
        assert status == 200
        payload = json.loads(raw)
        assert len(payload["questions"]) == 3
        for q in payload["questions"]:
            assert q["metadata"]["archetype_id"] in expected_arch_ids

        qs = generate_for_topic_from_archetypes(
            tid, {"region": "hard", "count": 2, "seed": 712}
        )
        assert len(qs) == 2
