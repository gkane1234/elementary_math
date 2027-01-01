"""Tests for the generalized Challenge-Graph v2 multi-domain toolkit."""

from __future__ import annotations

import json
from pathlib import Path
import random

import pytest

import question_engine.types  # noqa: F401
from question_engine.api.handler import QUESTION_TYPES, handle_generate
from question_engine.archetypes import (
    GLOBAL_ARCHETYPE_REGISTRY,
    NUMBER_THEORY_DOMAIN_PACK,
    ArchetypeRegistry,
    ChallengeGraph,
    ChallengeNode,
    TopicSpec,
    audit_domain,
    build_archetype_inventory,
    classify_topic_domain,
    generate_for_topic_from_archetypes,
    load_source_exemplars,
    profile_topic,
    recommend_topic_cutoffs,
    skills_above_stage,
    summarize_migration_roadmap,
)
from question_engine.archetypes.harness import _validate_graph
from scripts import preview_archetypes


@pytest.mark.parametrize("domain", GLOBAL_ARCHETYPE_REGISTRY.all_domains())
def test_every_registered_domain_pack_passes_full_audit(domain: str) -> None:
    dres = audit_domain(domain, draws_per_region=5)
    arch_errs = {r.archetype_id: r.errors for r in dres.archetype_results if not r.passed}
    topic_errs = {
        f"{r.type_id}[{r.variant_label}]": r.errors for r in dres.topic_results if not r.passed
    }
    shift_errs = [s for s in dres.shift_results if not s["passed"]]
    assert dres.passed, f"{domain} audit failed: arch={arch_errs} topic={topic_errs} shift={shift_errs}"


def test_auto_future_stage_skill_exclusion_across_stages() -> None:
    stage2_excl = skills_above_stage(2)
    stage4_excl = skills_above_stage(4)
    assert "number_theory" not in stage2_excl
    assert "polynomials" in stage2_excl
    assert "sum_diff_cubes" in stage2_excl
    assert "derivatives" in stage2_excl

    assert "polynomials" not in stage4_excl
    assert "quadratics" not in stage4_excl
    assert "sum_diff_cubes" in stage4_excl
    assert "fractional_exponents" in stage4_excl
    assert "derivatives" in stage4_excl

    spec_default = TopicSpec("test_alg1_auto", learner_stage=4, cutoffs=(1.0, 2.0, 3.0, 4.0))
    assert "complex_numbers" in spec_default.effective_excluded_skills()
    assert "fractional_exponents" in spec_default.effective_excluded_skills()

    spec_override = TopicSpec(
        "test_alg1_override",
        learner_stage=4,
        cutoffs=(1.0, 2.0, 3.0, 4.0),
        allowed_skills=frozenset({"complex_numbers"}),
    )
    assert "complex_numbers" not in spec_override.effective_excluded_skills()
    assert "fractional_exponents" in spec_override.effective_excluded_skills()

    spec_off = TopicSpec(
        "test_alg1_off",
        learner_stage=4,
        cutoffs=(1.0, 2.0, 3.0, 4.0),
        auto_exclude_future_stages=False,
    )
    assert spec_off.effective_excluded_skills() == frozenset()


def test_calibration_profiler_and_cutoff_recommender() -> None:
    prof = profile_topic("pa_greatest_common_factor")
    assert prof.sample_count > 0
    assert prof.s_min < prof.s_max
    assert set(prof.quantiles) == {"q0", "q10", "q33", "q67", "q90", "q100"}

    rec = recommend_topic_cutoffs(
        "pa_greatest_common_factor",
        earlier_topic_id="g6_greatest_common_factor",
    )
    c1, c2, c3, c4 = rec.cutoffs
    assert c1 < c2 < c3 < c4
    assert rec.earlier_base_max is not None
    assert c1 > rec.earlier_base_max
    counts = rec.variant_region_counts["default"]
    assert counts["easy"] >= 5 and counts["medium"] >= 5 and counts["hard"] >= 5


def test_roadmap_classifies_all_catalog_topics() -> None:
    rows = summarize_migration_roadmap(QUESTION_TYPES.keys())
    tot_cat = sum(r["total_catalog_topics"] for r in rows)
    assert tot_cat == len(QUESTION_TYPES)

    by_dom = {r["domain"]: r for r in rows}
    assert by_dom["factoring"]["migrated_catalog_topics"] == 16
    assert by_dom["factoring"]["archetype_only_topics"] == 1  # pc_factoring_fractional_exponents
    assert by_dom["factoring"]["remaining_catalog_topics"] == 0
    assert by_dom["number_theory"]["migrated_catalog_topics"] == 8
    assert by_dom["number_theory"]["remaining_catalog_topics"] == 0
    assert by_dom["exponents_and_radicals"]["migrated_catalog_topics"] == 27
    assert by_dom["exponents_and_radicals"]["remaining_catalog_topics"] == 0
    assert by_dom["fractions_decimals_percents"]["migrated_catalog_topics"] == 35
    assert by_dom["fractions_decimals_percents"]["archetype_only_topics"] == 1  # pa_complex_fractions
    assert by_dom["fractions_decimals_percents"]["remaining_catalog_topics"] == 0
    assert by_dom["ratios_proportions_rates"]["migrated_catalog_topics"] == 18
    assert by_dom["ratios_proportions_rates"]["archetype_only_topics"] == 2  # pa_systems_of_measurement, pc_joint_and_combined_variation
    assert by_dom["ratios_proportions_rates"]["remaining_catalog_topics"] == 0
    assert by_dom["arithmetic_and_expressions"]["migrated_catalog_topics"] == 35
    assert by_dom["arithmetic_and_expressions"]["archetype_only_topics"] == 2  # pa_whole_number_place_value_and_rounding, pa_properties_of_identity_inverses_and_zero
    assert by_dom["arithmetic_and_expressions"]["remaining_catalog_topics"] == 0
    assert classify_topic_domain("g6_least_common_multiple") == "number_theory"
    assert classify_topic_domain("quadratic_factoring") == "factoring"
    assert classify_topic_domain("pc_limits_at_infinity") == "calculus"
    assert classify_topic_domain("pc_angles_and_angle_measure") == "trigonometry_and_vectors"
    assert classify_topic_domain("pc_binomial_theorem") == "polynomials_and_rationals"
    assert classify_topic_domain("pc_partial_fraction_decomposition") == "polynomials_and_rationals"
    assert classify_topic_domain("pa_markup_discount_and_tax") == "fractions_decimals_percents"
    assert classify_topic_domain("g6_converting_units") == "ratios_proportions_rates"
    assert classify_topic_domain("pa_similar_figures") == "ratios_proportions_rates"
    assert classify_topic_domain("age_word_problems") == "linear_equations_inequalities"
    assert classify_topic_domain("g6_points_on_the_coordinate_plane") == "linear_functions_graphing"
    assert classify_topic_domain("g6_drawing_box_plots") == "probability_combinatorics_stats"
    assert classify_topic_domain("g6_parallelograms") == "geometry"
    assert classify_topic_domain("rational_simplification") == "polynomials_and_rationals"
    assert classify_topic_domain("a2_beginning_algebra_order_of_operations") == "arithmetic_and_expressions"
    assert classify_topic_domain("a2_sequences_and_series_arithmetic_and_geometric_mean") == "exponentials_logs_sequences"
    assert classify_topic_domain("geo_review_simplifying_square_roots") == "exponents_and_radicals"
    assert classify_topic_domain("pa_angle_relationships") == "geometry"
    assert classify_topic_domain("pa_drawing_and_measuring_angles") == "geometry"
    assert classify_topic_domain("pa_circles") == "geometry"
    assert classify_topic_domain("geo_probability_combinations") == "probability_combinatorics_stats"
    assert classify_topic_domain("geo_review_multi_step_equations") == "linear_equations_inequalities"
    assert classify_topic_domain("geo_parallel_slope_and_lines") == "linear_functions_graphing"
    assert classify_topic_domain("pc_projectile_motion") == "trigonometry_and_vectors"
    assert classify_topic_domain("pc_extrema_intervals_of_increase_and_decrease") == "functions_and_conics"


def test_single_type_id_handle_generate_supports_archetype_only_topics() -> None:
    status, _headers, raw = handle_generate({
        "type_id": "pc_factoring_fractional_exponents",
        "settings": {"region": "easy", "count": 2, "seed": 77},
    })
    assert status == 200
    payload = json.loads(raw)
    assert len(payload["questions"]) == 2
    assert payload["instruction_latex"]
    for q in payload["questions"]:
        assert q["metadata"]["archetype_id"] == "expr_factor_fractional_negative_exponents"

    bad_status, _headers, _raw = handle_generate({"type_id": "nonexistent_xyz_topic"})
    assert bad_status == 404


def test_stage2_branching_factor_does_not_self_exclude_strategy_selection() -> None:
    reg = ArchetypeRegistry()
    reg.register_domain_pack(NUMBER_THEORY_DOMAIN_PACK)
    reg.register_topic_spec(
        TopicSpec(
            "g6_factoring",
            learner_stage=2,
            cutoffs=(5.2, 6.8, 8.8, 12.0),
            prompt_branching_factor=2,
        )
    )
    qs = generate_for_topic_from_archetypes(
        "g6_factoring",
        {"region": "easy", "count": 3, "seed": 42},
        registry=reg,
    )
    assert len(qs) == 3
    for q in qs:
        assert "recog:strategy_selection" in q.metadata["active_recognitions"]


def test_harness_rejects_unregistered_skill_in_challenge_graph() -> None:
    graph = ChallengeGraph(
        nodes=(
            ChallengeNode(
                node_id="concept:typo",
                kind="concept",
                skill="typo_unregistered_skill",
                weight=1.0,
                intro_stage=2,
                step_index=0,
            ),
        ),
        edges=(),
    )
    err = _validate_graph(graph)
    assert err is not None and "unregistered skill" in err


def test_preview_cli_modes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert preview_archetypes.main(["--roadmap"]) == 0
    assert "Migration Roadmap" in capsys.readouterr().out

    assert preview_archetypes.main(["--domain", "number_theory", "--calibrate"]) == 0
    assert "recommended cutoffs=" in capsys.readouterr().out

    out_md = tmp_path / "nt_report.md"
    assert (
        preview_archetypes.main([
            "--domain", "number_theory",
            "--types", "g6_greatest_common_factor",
            "--count", "2",
            "--markdown-report",
            "--out", str(out_md),
        ])
        == 0
    )
    text = out_md.read_text(encoding="utf-8")
    assert "g6_greatest_common_factor" in text
    assert "| `easy` |" in text
    assert "| `hard` |" in text

    assert preview_archetypes.main(["--domain", "number_theory", "--audit"]) == 0
    assert "Shift Check [PASS]" in capsys.readouterr().out


def test_archetype_inventory_profiles_topic_difficulty_placements(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    entries = build_archetype_inventory(domains=["exponents_and_radicals"])
    assert len(entries) == 23
    by_id = {e.archetype_id: e for e in entries}
    for entry in entries:
        assert entry.source_refs
        assert all(
            ("fs-id" in ref) or (":Example_" in ref) or ref.startswith("CCSS:")
            for ref in entry.source_refs
        ), f"Expected item-level provenance on {entry.archetype_id}: {entry.source_refs}"
        assert len(entry.topic_placements) >= 1

    exp_entry = by_id["exp_product_quotient_power_laws"]
    placements = {p.type_id: p for p in exp_entry.topic_placements}
    early = placements["properties_of_exponents"]
    late = placements["a2_radical_functions_and_rational_exponents_the_properties_of_exponents"]
    assert early.active_regions == ("easy", "medium", "hard")
    assert "too_easy" in late.region_ranges
    assert "hard" not in late.active_regions

    out_cat = tmp_path / "nt_catalog.md"
    assert (
        preview_archetypes.main([
            "--catalog",
            "--domain", "number_theory",
            "--out", str(out_cat),
        ])
        == 0
    )
    capsys.readouterr()
    nt_text = out_cat.read_text(encoding="utf-8")
    assert "Archetype × Topic Difficulty Placement" in nt_text
    assert "num_gcf_integers" in nt_text

    repo_catalog = Path(__file__).resolve().parents[2] / "ARCHETYPE_CATALOG.md"
    assert repo_catalog.is_file()
    cat_text = repo_catalog.read_text(encoding="utf-8")
    for dom in GLOBAL_ARCHETYPE_REGISTRY.all_domains():
        assert f"`{dom}`" in cat_text
    all_archs = GLOBAL_ARCHETYPE_REGISTRY.all_archetypes()
    assert len(all_archs) == 131
    for arch in all_archs:
        assert f"`{arch.archetype_id}`" in cat_text


def test_all_archetypes_have_verified_source_exemplars() -> None:
    import re

    exemplars = load_source_exemplars()
    for dom in GLOBAL_ARCHETYPE_REGISTRY.all_domains():
        pack = GLOBAL_ARCHETYPE_REGISTRY.get_domain_pack(dom)
        assert pack.mined_sections, f"{dom} must declare mined_sections"
        for sec in pack.mined_sections:
            assert re.fullmatch(r"[a-z0-9-]+:\d+-\d+", sec), f"Bad mined_sections entry: {sec!r}"
        for arch in pack.archetypes:
            for ref in arch.source_refs:
                if ref.startswith("CCSS:"):
                    continue
                book, ch_sec, _item_id = ref.split(":")
                assert f"{book}:{ch_sec}" in pack.mined_sections, (
                    f"{arch.archetype_id}: ref {ref!r} not in {dom}.mined_sections"
                )

    all_archs = GLOBAL_ARCHETYPE_REGISTRY.all_archetypes()
    assert len(all_archs) == 131
    for arch in all_archs:
        assert arch.source_refs, f"{arch.archetype_id} missing source_refs"
        for ref in arch.source_refs:
            assert ref in exemplars, f"Missing source exemplar for {arch.archetype_id}: {ref}"
            ex = exemplars[ref]
            assert ex.citation.strip(), f"Empty citation for {ref}"
            assert ex.prompt_markdown.strip(), f"Empty prompt_markdown for {ref}"
            assert r"\left(\right." not in ex.prompt_markdown, f"Empty fence in {ref}"
            assert r"\left.\right)" not in ex.prompt_markdown, f"Empty fence in {ref}"
            assert r"\$" not in ex.prompt_markdown, f"Escaped dollar in {ref}"
            for idx, part in enumerate(re.split(r"(\$[^$]+\$)", ex.prompt_markdown)):
                if idx % 2 == 1:
                    assert "\u2212" not in part, f"Unicode minus inside math in {ref}: {part}"

    repo_catalog = Path(__file__).resolve().parents[2] / "ARCHETYPE_CATALOG.md"
    cat_text = repo_catalog.read_text(encoding="utf-8")
    assert "Exact Source Question(s) Emulated" in cat_text
    assert "Mined OpenStax sections" in cat_text
    assert r"\$" not in cat_text
    assert r"\left(\right." not in cat_text
    assert "Hot dogs are sold in packages of ten" in cat_text
    assert "9 x^{2} - 12 x y + 4 y^{2} - 49" in cat_text
    assert r"\sqrt{q - 2} + 3 = \sqrt{4 q + 1}" in cat_text
    assert "Estimate each root between two consecutive whole numbers" in cat_text
    assert r"For the function $f(x) = \sqrt{2 x - 1}$" in cat_text


