"""Question-as-Unit archetype engine and Course-Lens dispatcher."""

from __future__ import annotations

from .factoring import (
    FACTORING_ARCHETYPES,
    FACTORING_MODIFIERS,
    FACTORING_TOPIC_VIEWS,
    register_factoring_archetypes,
)
from .harness import (
    ArchetypeAuditResult,
    TopicCoverageAuditResult,
    audit_archetype,
    audit_course_lens_separation,
    audit_topic_coverage,
    validate_latex_basic,
)
from .schema import (
    COURSE_LENSES,
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    CourseLens,
    IntrinsicDifficulty,
    ModifierDef,
    QuestionArchetype,
    QuestionInstance,
    TopicView,
    enumerate_topic_candidates,
    generate_for_topic_from_archetypes,
    infer_course_lens_id,
)

# Register built-in archetype domains on package import.
register_factoring_archetypes(GLOBAL_ARCHETYPE_REGISTRY)


def has_archetypes_for_topic(type_id: str) -> bool:
    return GLOBAL_ARCHETYPE_REGISTRY.has_topic(type_id)


__all__ = [
    "ArchetypeAuditResult",
    "ArchetypeRegistry",
    "COURSE_LENSES",
    "CourseLens",
    "FACTORING_ARCHETYPES",
    "FACTORING_MODIFIERS",
    "FACTORING_TOPIC_VIEWS",
    "GLOBAL_ARCHETYPE_REGISTRY",
    "IntrinsicDifficulty",
    "ModifierDef",
    "QuestionArchetype",
    "QuestionInstance",
    "TopicCoverageAuditResult",
    "TopicView",
    "audit_archetype",
    "audit_course_lens_separation",
    "audit_topic_coverage",
    "enumerate_topic_candidates",
    "generate_for_topic_from_archetypes",
    "has_archetypes_for_topic",
    "infer_course_lens_id",
    "register_factoring_archetypes",
    "validate_latex_basic",
]
