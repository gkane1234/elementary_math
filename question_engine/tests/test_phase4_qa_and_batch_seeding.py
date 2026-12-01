"""Phase 4 regression tests: visual diversity QA heuristic, batch seeding, and frontend mirror sync."""

from __future__ import annotations

import re
from pathlib import Path

from question_engine.api.handler import _generate_for_type
from question_engine.catalogs.base import TypeCatalogEntry
from question_engine.diagram_readiness import REQUIRES_DIAGRAM_TYPE_IDS
from question_engine.qa.topic_fit import evaluate_topic_fit, visual_sig
from question_engine.settings.presets import PROFILE_DIFFICULTY_PRESETS

_ROOT = Path(__file__).resolve().parents[2]


def test_visual_sig_and_topic_fit_count_svg_variation_as_diversity() -> None:
    entry = TypeCatalogEntry(
        id="geo_quadrilaterals_parallelograms",
        name="Parallelograms",
        category="Geometry",
        generator="geo_quadrilaterals_parallelograms",
        instruction_text="Find the area.",
    )
    fixed_prompt = r"\text{Find the area of the parallelogram.}"
    prompts = {"easy": [fixed_prompt, fixed_prompt], "hard": [fixed_prompt, fixed_prompt]}

    # Without visuals, identical Easy=Hard text triggers a hard fail.
    no_vis = evaluate_topic_fit(entry, prompts)
    assert no_vis.status == "FAIL"
    assert any("identical Easy=Hard" in f for f in no_vis.hard_fails)

    # With identical visuals, still flags identical Easy=Hard.
    same_sig = visual_sig({"diagram_svg": "<svg>same</svg>"})
    same_vis = evaluate_topic_fit(
        entry,
        prompts,
        visuals_by_tier={"easy": [same_sig, same_sig], "hard": [same_sig, same_sig]},
    )
    assert same_vis.status == "FAIL"

    # With varying SVGs across samples and tiers, visual diversity clears the false positive.
    e1 = visual_sig({"diagram_svg": "<svg>b=4,h=3</svg>"})
    e2 = visual_sig({"diagram_svg": "<svg>b=5,h=2</svg>"})
    h1 = visual_sig({"diagram_svg": "<svg>b=12,h=7</svg>"})
    h2 = visual_sig({"diagram_svg": "<svg>b=15,h=9</svg>"})
    varying_vis = evaluate_topic_fit(
        entry,
        prompts,
        visuals_by_tier={"easy": [e1, e2], "hard": [h1, h2]},
    )
    assert not varying_vis.hard_fails
    assert not any("same normalized template" in n for n in varying_vis.notes)
    assert not any("weak E/H diversity" in n for n in varying_vis.notes)


def test_live_fixed_text_diagram_topics_emit_distinct_visual_sigs() -> None:
    for tid in (
        "g6_triangles",
        "geo_quadrilaterals_parallelograms",
        "pc_right_triangle_trig_finding_ratios",
    ):
        qs = _generate_for_type(
            tid,
            {
                "count": 4,
                "difficulty": 8,
                "seed": 101,
                "include_answer_key": True,
                "include_diagram": True,
            },
        )
        sigs = {visual_sig(q.metadata) for q in qs}
        sigs.discard("")
        assert len(sigs) >= 2, f"{tid} expected distinct visual_sig values, got {sigs}"


def test_seeded_batches_vary_across_polynomial_g6_and_linear_primitives() -> None:
    topics = (
        "quadratic_factoring",
        "quadratic_factoring_equations",
        "polynomial_factoring_common_factor",
        "polynomial_factoring_special_cases",
        "polynomial_factoring_grouping",
        "polynomial_factoring_general_strategy",
        "polynomial_multiply",
        "polynomial_multiply_special",
        "polynomial_add_subtract",
        "polynomial_naming",
        "simplify_polynomials",
        "solving_proportions",
        "a2_polynomial_functions_factoring_sum_difference_of_cubes",
        "a2_polynomial_functions_factoring_quadratic_form",
        "a2_polynomial_functions_factoring_all_techniques",
        "g6_distributive_property_algebraic",
        "g6_combining_like_terms",
        "g6_evaluating_algebraic_expressions",
        "g6_equations_for_other_relationships",
        "compound_inequalities",
    )
    for tid in topics:
        qs = _generate_for_type(
            tid,
            {"count": 4, "difficulty": 10, "seed": 101, "include_answer_key": True},
        )
        assert len(qs) == 4, tid
        unique_pairs = {(q.prompt_latex, q.answer_latex) for q in qs}
        assert len(unique_pairs) >= 2, (
            f"{tid} repeated identical question across seeded batch: {qs[0].prompt_latex}"
        )


def test_frontend_diagram_readiness_and_profile_presets_in_sync() -> None:
    ts_diag = (_ROOT / "lib" / "diagram-readiness.ts").read_text(encoding="utf-8")
    block = re.search(
        r"REQUIRES_DIAGRAM_TYPE_IDS[^=]*=\s*new Set\(\[([\s\S]*?)\]\)",
        ts_diag,
    )
    ts_ids = set(re.findall(r'"([^"]+)"', block.group(1) if block else ""))
    assert ts_ids == set(REQUIRES_DIAGRAM_TYPE_IDS)

    ts_presets = (_ROOT / "lib" / "difficulty-presets.ts").read_text(encoding="utf-8")
    m_prof = re.search(
        r"export const PROFILE_DIFFICULTY_PRESETS[^=]*=\s*\{([\s\S]*?)^\};",
        ts_presets,
        re.M,
    )
    ts_prof_keys = {
        k.strip('"')
        for k in re.findall(
            r'^  ([a-zA-Z0-9_]+|"[^"]+"):\s*(?:\{|COMMON_TERMS)',
            m_prof.group(1) if m_prof else "",
            re.M,
        )
    }
    assert ts_prof_keys == set(PROFILE_DIFFICULTY_PRESETS.keys())
