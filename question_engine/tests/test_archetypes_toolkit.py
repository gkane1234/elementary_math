"""Tests for the generalized Challenge-Graph v2 multi-domain toolkit."""

from __future__ import annotations

from pathlib import Path
import random

import pytest

import question_engine.types  # noqa: F401
from question_engine.api.handler import QUESTION_TYPES
from question_engine.archetypes import (
    GLOBAL_ARCHETYPE_REGISTRY,
    TopicSpec,
    audit_domain,
    classify_topic_domain,
    profile_topic,
    recommend_topic_cutoffs,
    skills_above_stage,
    summarize_migration_roadmap,
)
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
    assert by_dom["number_theory"]["migrated_catalog_topics"] == 7
    assert classify_topic_domain("g6_least_common_multiple") == "number_theory"
    assert classify_topic_domain("quadratic_factoring") == "factoring"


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
