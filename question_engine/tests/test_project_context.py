"""Read-only project briefings must distinguish registration and activation."""

import pytest

from question_engine.archetypes import GLOBAL_ARCHETYPE_REGISTRY as registry
from question_engine.core.base import QUESTION_TYPES
from scripts.project_context import archetype_context, domain_context, overview, topic_context


def test_overview_counts_placements_even_without_a_topic_spec():
    counts = overview()["registry"]
    placed = set().union(*(a.topics for a in registry.all_archetypes()))
    assert counts["catalog_ids_with_archetypes"] == len(placed.intersection(QUESTION_TYPES))
    assert counts["archetype_only_ids"] == len(placed.difference(QUESTION_TYPES))
    assert counts["spec_archetypes"] + counts["live_archetypes"] == len(registry.all_archetypes())


def test_drill_down_from_domain_to_sources_and_topic():
    domain = domain_context("factoring")
    aid = "poly_factor_monomial_gcf"
    assert aid in domain["archetypes"]
    arch = archetype_context(aid)
    assert arch["example"] and not arch["missing_exemplars"]
    assert set(arch["postrequisites"]) == {
        a.archetype_id for a in registry.all_archetypes() if aid in a.prereq_archetypes
    }
    for tid in arch["topics"]:
        topic = topic_context(tid)
        assert topic["archetypes"][aid] == arch["status"]
        if topic["topic_spec"] is not None:
            assert topic["topic_spec"]["default_live"] == registry.is_topic_default_live(tid)


@pytest.mark.parametrize("lookup", [archetype_context, domain_context, topic_context])
def test_unknown_identifiers_do_not_fall_back_to_roadmap_defaults(lookup):
    with pytest.raises(ValueError, match="Unknown"):
        lookup("nonexistent_identifier")
