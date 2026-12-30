"""Tests for Domain #4: fractions_decimals_percents Challenge-Graph v2 pack."""

from __future__ import annotations

import json
import random

import question_engine.types  # noqa: F401
from question_engine.api.handler import handle_generate
from question_engine.archetypes import (
    FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK,
    audit_domain,
    generate_for_topic_from_archetypes,
)

_DIAGRAM_ARCHETYPES = (
    "frac_geometry_rectangle_area",
    "frac_geometry_triangle_area",
    "frac_geometry_prism_volume",
    "dec_add_visual_model",
    "dec_subtract_visual_model",
    "dec_multiply_area_model",
    "pct_visual_grid_and_bar_model",
)


def test_fdp_domain_pack_audit_passes() -> None:
    res = audit_domain("fractions_decimals_percents")
    assert res.passed, (
        [a.errors for a in res.archetype_results if not a.passed],
        [t.errors for t in res.topic_results if not t.passed],
        [s for s in res.shift_results if not s["passed"]],
    )
    assert len(res.archetype_results) == 33
    assert len(res.topic_results) == 36
    assert len(res.shift_results) == 5
    assert all(s["passed"] for s in res.shift_results)


def test_fdp_mined_sections_and_deferred_objectives() -> None:
    pack = FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK
    assert len(pack.mined_sections) == 21
    assert len(pack.deferred_textbook_objectives) >= 1
    assert all(not ts.default_live for ts in pack.topic_specs)


def test_fdp_visual_archetypes_emit_svg() -> None:
    by_id = {a.archetype_id: a for a in FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK.archetypes}
    for aid in _DIAGRAM_ARCHETYPES:
        arch = by_id[aid]
        assert arch.generator_fn is not None
        for idx, intensity in enumerate((0.0, 0.5, 1.0)):
            inst = arch.generator_fn(intensity, frozenset(), random.Random(300 + idx), {})
            svg = str(inst.extra_metadata.get("diagram_svg") or "")
            assert "<svg" in svg, f"{aid} at i={intensity} missing diagram_svg"
            if arch.verify_fn is not None:
                arch.verify_fn(inst)


def test_fdp_prompts_avoid_literal_dollar_signs() -> None:
    for arch in FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK.archetypes:
        assert arch.generator_fn is not None
        for idx, intensity in enumerate((0.0, 0.5, 1.0)):
            inst = arch.generator_fn(intensity, frozenset(), random.Random(900 + idx), {})
            for field_name, text in (
                ("prompt_latex", inst.prompt_latex),
                ("prompt_text", inst.prompt_text),
                ("answer_latex", inst.answer_latex),
            ):
                assert "$" not in text and r"\$" not in text, (
                    f"{arch.archetype_id} {field_name} contains literal dollar sign: {text!r}"
                )


def test_pa_complex_fractions_archetype_only_topic_generates() -> None:
    status, _headers, raw = handle_generate({
        "type_id": "pa_complex_fractions",
        "settings": {"region": "medium", "count": 3, "seed": 412},
    })
    assert status == 200
    payload = json.loads(raw)
    assert len(payload["questions"]) == 3
    for q in payload["questions"]:
        assert q["metadata"]["archetype_id"] == "frac_simplify_complex_numeric"

    qs = generate_for_topic_from_archetypes(
        "pa_complex_fractions", {"region": "hard", "count": 2, "seed": 512}
    )
    assert len(qs) == 2
