"""Question-as-Unit unified Challenge-Graph v2 engine, toolkit, and domain packs."""

from __future__ import annotations

from .arithmetic_and_expressions import (
    ARITHMETIC_AND_EXPRESSIONS_ARCHETYPES,
    ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK,
    ARITHMETIC_AND_EXPRESSIONS_MODIFIERS,
    ARITHMETIC_AND_EXPRESSIONS_TOPIC_SPECS,
    register_arithmetic_and_expressions_archetypes,
)
from .calibration import (
    ArchetypeScoreProfile,
    RecommendedCutoffs,
    TopicScoreProfile,
    profile_archetype,
    profile_topic,
    recommend_topic_cutoffs,
)
from .catalog import (
    SOURCE_EXEMPLARS_PATH,
    ArchetypeInventoryEntry,
    SourceExemplar,
    TopicArchetypePlacement,
    build_archetype_inventory,
    load_source_exemplars,
    profile_archetype_inventory_entry,
    render_domain_inventory_markdown,
    render_master_archetype_catalog_markdown,
    resolve_source_exemplars,
)
from .exponents_and_radicals import (
    EXPONENTS_RADICALS_ARCHETYPES,
    EXPONENTS_RADICALS_DOMAIN_PACK,
    EXPONENTS_RADICALS_MODIFIERS,
    EXPONENTS_RADICALS_TOPIC_SPECS,
    register_exponents_and_radicals_archetypes,
)
from .factoring import (
    FACTORING_ARCHETYPES,
    FACTORING_DOMAIN_PACK,
    FACTORING_MODIFIERS,
    FACTORING_TOPIC_SPECS,
    register_factoring_archetypes,
)
from .fractions_decimals_percents import (
    FRACTIONS_DECIMALS_PERCENTS_ARCHETYPES,
    FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK,
    FRACTIONS_DECIMALS_PERCENTS_MODIFIERS,
    FRACTIONS_DECIMALS_PERCENTS_TOPIC_SPECS,
    register_fractions_decimals_percents_archetypes,
)
from .harness import (
    ArchetypeAuditResult,
    DomainAuditResult,
    TopicRegionAuditResult,
    audit_archetype,
    audit_cross_topic_region_shift,
    audit_domain,
    audit_topic_regions,
    validate_latex_basic,
)
from .number_theory import (
    NUMBER_THEORY_ARCHETYPES,
    NUMBER_THEORY_DOMAIN_PACK,
    NUMBER_THEORY_MODIFIERS,
    NUMBER_THEORY_TOPIC_SPECS,
    register_number_theory_archetypes,
)
from .primitives import (
    SKILL_CATALOG,
    SkillDef,
    get_skill_stage,
    infer_learner_stage_from_type_id,
    skills_above_stage,
)
from .ratios_proportions_rates import (
    RATIOS_PROPORTIONS_RATES_ARCHETYPES,
    RATIOS_PROPORTIONS_RATES_DOMAIN_PACK,
    RATIOS_PROPORTIONS_RATES_MODIFIERS,
    RATIOS_PROPORTIONS_RATES_TOPIC_SPECS,
    register_ratios_proportions_rates_archetypes,
)
from .roadmap import (
    CANONICAL_DOMAINS,
    classify_topic_domain,
    summarize_migration_roadmap,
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
    CrossTopicShiftPair,
    DomainPack,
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

# Register built-in domain packs on package import.
register_factoring_archetypes(GLOBAL_ARCHETYPE_REGISTRY)
register_number_theory_archetypes(GLOBAL_ARCHETYPE_REGISTRY)
register_exponents_and_radicals_archetypes(GLOBAL_ARCHETYPE_REGISTRY)
register_fractions_decimals_percents_archetypes(GLOBAL_ARCHETYPE_REGISTRY)
register_ratios_proportions_rates_archetypes(GLOBAL_ARCHETYPE_REGISTRY)
register_arithmetic_and_expressions_archetypes(GLOBAL_ARCHETYPE_REGISTRY)


def has_archetypes_for_topic(type_id: str) -> bool:
    return GLOBAL_ARCHETYPE_REGISTRY.has_topic(type_id)


__all__ = [
    "ACTIVE_REGIONS",
    "ARITHMETIC_AND_EXPRESSIONS_ARCHETYPES",
    "ARITHMETIC_AND_EXPRESSIONS_DOMAIN_PACK",
    "ARITHMETIC_AND_EXPRESSIONS_MODIFIERS",
    "ARITHMETIC_AND_EXPRESSIONS_TOPIC_SPECS",
    "ArchetypeAuditResult",
    "ArchetypeInventoryEntry",
    "ArchetypeRegistry",
    "ArchetypeScoreProfile",
    "ArchetypeTopicRule",
    "CANONICAL_DOMAINS",
    "CHUNKING_DECAY_LAMBDA",
    "CHUNKING_FLOOR_DELTA_MIN",
    "COUPLING_GAMMA",
    "CUE_ENTROPY_BETA_R",
    "ChallengeEdge",
    "ChallengeGraph",
    "ChallengeNode",
    "CrossTopicShiftPair",
    "DomainAuditResult",
    "DomainPack",
    "EXPONENTS_RADICALS_ARCHETYPES",
    "EXPONENTS_RADICALS_DOMAIN_PACK",
    "EXPONENTS_RADICALS_MODIFIERS",
    "EXPONENTS_RADICALS_TOPIC_SPECS",
    "FACTORING_ARCHETYPES",
    "FACTORING_DOMAIN_PACK",
    "FACTORING_MODIFIERS",
    "FACTORING_TOPIC_SPECS",
    "FRACTIONS_DECIMALS_PERCENTS_ARCHETYPES",
    "FRACTIONS_DECIMALS_PERCENTS_DOMAIN_PACK",
    "FRACTIONS_DECIMALS_PERCENTS_MODIFIERS",
    "FRACTIONS_DECIMALS_PERCENTS_TOPIC_SPECS",
    "GLOBAL_ARCHETYPE_REGISTRY",
    "GraphScoreBreakdown",
    "ModifierDef",
    "NUMBER_THEORY_ARCHETYPES",
    "NUMBER_THEORY_DOMAIN_PACK",
    "NUMBER_THEORY_MODIFIERS",
    "NUMBER_THEORY_TOPIC_SPECS",
    "QuestionArchetype",
    "QuestionInstance",
    "RATIOS_PROPORTIONS_RATES_ARCHETYPES",
    "RATIOS_PROPORTIONS_RATES_DOMAIN_PACK",
    "RATIOS_PROPORTIONS_RATES_MODIFIERS",
    "RATIOS_PROPORTIONS_RATES_TOPIC_SPECS",
    "RHO_SEQUENTIAL",
    "RHO_SIMULTANEOUS",
    "RecommendedCutoffs",
    "SKILL_CATALOG",
    "SOURCE_EXEMPLARS_PATH",
    "STAGE_LABELS",
    "SkillDef",
    "SourceExemplar",
    "StepTraceBuilder",
    "TopicArchetypePlacement",
    "TopicRegionAuditResult",
    "TopicScoreProfile",
    "TopicSpec",
    "audit_archetype",
    "audit_cross_topic_region_shift",
    "audit_domain",
    "audit_topic_regions",
    "build_archetype_inventory",
    "chunking_discount",
    "classify_topic_domain",
    "generate_for_topic_from_archetypes",
    "get_skill_stage",
    "has_archetypes_for_topic",
    "infer_learner_stage_from_type_id",
    "load_source_exemplars",
    "profile_archetype",
    "profile_archetype_inventory_entry",
    "profile_topic",
    "recommend_topic_cutoffs",
    "register_arithmetic_and_expressions_archetypes",
    "register_exponents_and_radicals_archetypes",
    "register_factoring_archetypes",
    "register_fractions_decimals_percents_archetypes",
    "register_number_theory_archetypes",
    "register_ratios_proportions_rates_archetypes",
    "render_domain_inventory_markdown",
    "render_master_archetype_catalog_markdown",
    "resolve_source_exemplars",
    "resolve_target_region",
    "score_challenge_graph",
    "skills_above_stage",
    "summarize_migration_roadmap",
    "validate_latex_basic",
]
