"""Tests for the multi-resolution Archetype & Curriculum DAG, blueprint audit, and spec-only packs."""

from __future__ import annotations

import json

import question_engine.types  # noqa: F401
from question_engine.api.archetypes_handler import handle_archetype_catalog
from question_engine.api.handler import QUESTION_TYPES
from question_engine.archetypes import (
    ARCHETYPE_GRAPH_PATH,
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    DomainPack,
    QuestionArchetype,
    audit_blueprint_dag,
    audit_domain,
    build_archetype_inventory,
    build_multi_resolution_dag,
)


def test_global_blueprint_dag_audit_passes() -> None:
    res = audit_blueprint_dag()
    assert res.passed, f"Blueprint DAG errors: {res.errors}"
    assert res.archetype_count == 131
    assert res.live_count == 131
    assert res.spec_count == 0
    assert res.prereq_edge_count >= 180
    assert res.coreq_edge_count >= 10


def test_cycle_detection_catches_prereq_cycle() -> None:
    reg = ArchetypeRegistry()
    reg.register_domain_pack(
        DomainPack(
            domain="factoring",
            title="Test Cycle",
            modifiers=(),
            archetypes=(
                QuestionArchetype(
                    archetype_id="cyc_a",
                    domain="factoring",
                    title="A",
                    solving_strategy="Strat A",
                    disjointness_rule="Rule A",
                    required_skills=frozenset({"polynomials"}),
                    topics=frozenset({"quadratic_factoring"}),
                    source_refs=("CCSS:6.NS.B.2",),
                    prereq_archetypes=("cyc_b",),
                ),
                QuestionArchetype(
                    archetype_id="cyc_b",
                    domain="factoring",
                    title="B",
                    solving_strategy="Strat B",
                    disjointness_rule="Rule B",
                    required_skills=frozenset({"polynomials"}),
                    topics=frozenset({"quadratic_factoring"}),
                    source_refs=("CCSS:6.NS.B.2",),
                    prereq_archetypes=("cyc_a",),
                ),
            ),
            topic_specs=(),
            blueprint_only=True,
        )
    )
    res = audit_blueprint_dag(registry=reg, root_archetypes=(), check_exemplars=False)
    assert not res.passed
    assert any("cycle" in err.lower() for err in res.errors)


def test_spec_only_blueprint_pack_audits_and_inventories_cleanly() -> None:
    reg = ArchetypeRegistry()
    reg.register_domain_pack(
        DomainPack(
            domain="linear_equations_inequalities",
            title="Test Blueprint Only",
            modifiers=(),
            archetypes=(
                QuestionArchetype(
                    archetype_id="bp_root",
                    domain="linear_equations_inequalities",
                    title="One-Step Add/Sub",
                    solving_strategy="Apply additive inverse to isolate variable.",
                    disjointness_rule="Single additive step, integer coefficients.",
                    required_skills=frozenset({"linear_equations"}),
                    topics=frozenset({"one_step_equations"}),
                    source_refs=("CCSS:6.EE.A.2c",),
                ),
                QuestionArchetype(
                    archetype_id="bp_child",
                    domain="linear_equations_inequalities",
                    title="Two-Step Linear",
                    solving_strategy="Undo constant term then divide coefficient.",
                    disjointness_rule="Exactly two inverse steps, no parentheses.",
                    required_skills=frozenset({"linear_equations"}),
                    topics=frozenset({"two_step_equations"}),
                    source_refs=("CCSS:6.EE.A.2c",),
                    prereq_archetypes=("bp_root",),
                ),
            ),
            topic_specs=(),
            blueprint_only=True,
        )
    )
    dres = audit_domain("linear_equations_inequalities", registry=reg)
    # bp_root is not in DEFAULT_ROOT_ARCHETYPES, so call audit_blueprint_dag with root allowed directly.
    bp_res = audit_blueprint_dag(registry=reg, root_archetypes={"bp_root"}, check_exemplars=False)
    assert bp_res.passed, bp_res.errors
    assert bp_res.spec_count == 2
    assert dres.blueprint_only is True
    assert not dres.archetype_results

    inv = build_archetype_inventory(domains=["linear_equations_inequalities"], registry=reg, exemplars={})
    assert len(inv) == 2
    by_id = {e.archetype_id: e for e in inv}
    assert by_id["bp_root"].status == "spec"
    assert by_id["bp_root"].postreq_archetypes == ("bp_child",)
    assert by_id["bp_child"].prereq_archetypes == ("bp_root",)
    assert by_id["bp_child"].topic_placements[0].type_id == "two_step_equations"


def test_multi_resolution_dag_and_exported_json_match() -> None:
    payload = build_multi_resolution_dag(all_catalog_type_ids=QUESTION_TYPES.keys())
    for key in ("archetype_graph", "topic_graph", "domain_graph", "section_graph"):
        assert payload[key]["nodes"]
        assert payload[key]["edges"]

    # Every domain edge's link_count matches archetype_links; migrated pairs without skeleton fallback carry archetype_links.
    migrated = set(GLOBAL_ARCHETYPE_REGISTRY.all_domains())
    linked_dom_edges = 0
    for e in payload["domain_graph"]["edges"]:
        assert e["link_count"] == len(e["archetype_links"])
        if e["source"] in migrated and e["target"] in migrated and e["kind"] == "prereq":
            if e["archetype_links"]:
                linked_dom_edges += 1
            else:
                assert e.get("section_links_count", 0) > 0, f"Empty domain edge {e['id']}"
    assert linked_dom_edges >= 12, f"Expected >= 12 linked cross-domain edges, got {linked_dom_edges}"

    assert ARCHETYPE_GRAPH_PATH.is_file()
    committed = json.loads(ARCHETYPE_GRAPH_PATH.read_text(encoding="utf-8"))
    assert committed["summary"] == payload["summary"]
    assert len(committed["archetype_graph"]["edges"]) == len(payload["archetype_graph"]["edges"])


def test_catalog_api_exposes_dag_and_status() -> None:
    status, _headers, raw = handle_archetype_catalog()
    assert status == 200
    data = json.loads(raw)
    assert data["totals"]["archetypes"] == 131
    assert data["totals"]["live_archetypes"] == 131
    assert data["totals"]["spec_archetypes"] == 0
    assert "dag" in data
    assert data["dag"]["summary"]["archetypes"] == 131
    sample = {a["archetype_id"]: a for a in data["archetypes"]}["poly_factor_trinomial_monic"]
    assert sample["status"] == "live"
    assert sample["has_generator"] is True
    assert "poly_factor_monomial_gcf" in sample["prereq_archetypes"]
    assert "poly_factor_trinomial_nonmonic" in sample["postreq_archetypes"]
