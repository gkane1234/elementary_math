"""Print a focused, read-only project briefing from the working tree."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import question_engine.types  # noqa: F401 - register legacy catalog
from question_engine.archetypes import GLOBAL_ARCHETYPE_REGISTRY as registry
from question_engine.archetypes import load_source_exemplars
from question_engine.archetypes.roadmap import CANONICAL_DOMAINS, classify_topic_domain
from question_engine.core.base import QUESTION_TYPES


def overview() -> dict:
    archetypes = registry.all_archetypes()
    mapped = set(registry.all_topics())
    legacy = set(QUESTION_TYPES)
    return {
        "handoff": json.loads((ROOT / "docs/work/next.json").read_text(encoding="utf-8")),
        "registry": {
            "catalog_ids": len(legacy),
            "catalog_ids_with_archetypes": len(mapped & legacy),
            "archetype_only_ids": len(mapped - legacy),
            "registered_domains": registry.all_domains(),
            "live_archetypes": sum(a.is_live for a in archetypes),
            "spec_archetypes": sum(not a.is_live for a in archetypes),
        },
    }


def domain_context(domain: str) -> dict:
    if domain not in dict(CANONICAL_DOMAINS) and not registry.has_domain_pack(domain):
        raise ValueError(f"Unknown domain: {domain}")
    assigned = {tid for tid in QUESTION_TYPES if classify_topic_domain(tid) == domain}
    return {
        "domain": domain,
        "archetypes": sorted(a.archetype_id for a in registry.all_archetypes(domain=domain)),
        "mapped_topics": registry.all_topics(domain=domain),
        # The roadmap falls back to keyword rules, which need human review.
        "provisional_unmapped_catalog_ids": sorted(assigned - set(registry.all_topics())),
    }


def topic_context(topic: str) -> dict:
    arches = registry.archetypes_for_topic(topic)
    if topic not in QUESTION_TYPES and not arches and not registry.has_topic_spec(topic):
        raise ValueError(f"Unknown topic: {topic}")
    spec = registry.get_topic_spec(topic) if registry.has_topic_spec(topic) else None
    return {
        "type_id": topic,
        "in_catalog": topic in QUESTION_TYPES,
        "roadmap_domain": classify_topic_domain(topic),
        "archetypes": {a.archetype_id: a.status for a in sorted(arches, key=lambda a: a.archetype_id)},
        "topic_spec": None if spec is None else {
            "default_live": spec.default_live,
            "learner_stage": spec.learner_stage,
            "cutoffs": spec.cutoffs,
            "excluded_skills": sorted(spec.effective_excluded_skills()),
            "excluded_modifiers": sorted(spec.excluded_modifiers),
        },
    }


def archetype_context(aid: str) -> dict:
    try:
        arch = registry.get_archetype(aid)
    except KeyError as error:
        raise ValueError(f"Unknown archetype: {aid}") from error
    sources = load_source_exemplars()
    return {
        "archetype_id": aid,
        "domain": arch.domain,
        "status": arch.status,
        "has_verifier": arch.verify_fn is not None,
        "strategy": arch.solving_strategy,
        "partition": arch.disjointness_rule,
        "skills": sorted(arch.required_skills),
        "modifiers": sorted(arch.compatible_modifiers),
        "topics": sorted(arch.topics),
        "prerequisites": sorted(registry.prereq_archetypes(aid)),
        "corequisites": registry.coreq_archetypes(aid),
        "postrequisites": registry.postreq_archetypes(aid),
        "source_refs": arch.source_refs,
        "missing_exemplars": [ref for ref in arch.source_refs if ref not in sources],
        "example": next((sources[ref].prompt_markdown for ref in arch.source_refs if ref in sources), None),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--domain")
    group.add_argument("--topic", help="catalog or archetype-only type_id")
    group.add_argument("--archetype")
    args = parser.parse_args()
    try:
        if args.domain is not None:
            report = domain_context(args.domain)
        elif args.topic is not None:
            report = topic_context(args.topic)
        elif args.archetype is not None:
            report = archetype_context(args.archetype)
        else:
            report = overview()
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
