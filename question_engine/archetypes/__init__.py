"""Question-as-Unit unified Challenge-Graph v2 engine and 5-region dispatcher."""

from __future__ import annotations

from .factoring import (
    FACTORING_ARCHETYPES,
    FACTORING_MODIFIERS,
    FACTORING_TOPIC_SPECS,
    register_factoring_archetypes,
)
from .harness import (
    ArchetypeAuditResult,
    TopicRegionAuditResult,
    audit_archetype,
    audit_cross_topic_region_shift,
    audit_topic_regions,
    validate_latex_basic,
)
from .schema import (
    ACTIVE_REGIONS,
    CHUNKING_DECAY_LAMBDA,
    CHUNKING_FLOOR_DELTA_MIN,
    COUPLING_GAMMA,
    CUE_ENTROPY_BETA_R,
    GLOBAL_ARCHETYPE_REGISTRY,
    RHO_SEQUENTIAL,
    RHO_SIMULTANEOUS,
    STAGE_LABELS,
    ArchetypeRegistry,
    ArchetypeTopicRule,
    ChallengeEdge,
    ChallengeGraph,
    ChallengeNode,
    GraphScoreBreakdown,
    ModifierDef,
    QuestionArchetype,
    QuestionInstance,
    StepTraceBuilder,
    TopicSpec,
    chunking_discount,
    generate_for_topic_from_archetypes,
    resolve_target_region,
    score_challenge_graph,
)

# Register built-in archetype domains on package import.
register_factoring_archetypes(GLOBAL_ARCHETYPE_REGISTRY)


def has_archetypes_for_topic(type_id: str) -> bool:
    return GLOBAL_ARCHETYPE_REGISTRY.has_topic(type_id)


__all__ = [
    "ACTIVE_REGIONS",
    "ArchetypeAuditResult",
    "ArchetypeRegistry",
    "ArchetypeTopicRule",
    "CHUNKING_DECAY_LAMBDA",
    "CHUNKING_FLOOR_DELTA_MIN",
    "COUPLING_GAMMA",
    "CUE_ENTROPY_BETA_R",
    "ChallengeEdge",
    "ChallengeGraph",
    "ChallengeNode",
    "FACTORING_ARCHETYPES",
    "FACTORING_MODIFIERS",
    "FACTORING_TOPIC_SPECS",
    "GLOBAL_ARCHETYPE_REGISTRY",
    "GraphScoreBreakdown",
    "ModifierDef",
    "QuestionArchetype",
    "QuestionInstance",
    "RHO_SEQUENTIAL",
    "RHO_SIMULTANEOUS",
    "STAGE_LABELS",
    "StepTraceBuilder",
    "TopicRegionAuditResult",
    "TopicSpec",
    "audit_archetype",
    "audit_cross_topic_region_shift",
    "audit_topic_regions",
    "chunking_discount",
    "generate_for_topic_from_archetypes",
    "has_archetypes_for_topic",
    "register_factoring_archetypes",
    "resolve_target_region",
    "score_challenge_graph",
    "validate_latex_basic",
]
