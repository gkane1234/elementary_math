"""Automated empirical Challenge-Graph v2 score profiling and 5-region cutoff calibration."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
import random
from typing import Any

from .schema import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    GraphScoreBreakdown,
    QuestionArchetype,
    QuestionInstance,
    TopicSpec,
    _allowed_modifier_subsets,
    score_challenge_graph,
)


@dataclass(frozen=True)
class ArchetypeScoreProfile:
    archetype_id: str
    learner_stage: int
    sample_count: int
    low_min: float
    low_max: float
    high_min: float
    high_max: float
    low_comp_mean: float
    high_comp_mean: float


@dataclass(frozen=True)
class TopicScoreProfile:
    type_id: str
    learner_stage: int
    prompt_branching_factor: int
    sample_count: int
    s_min: float
    s_max: float
    base0_min: float
    base0_max: float
    quantiles: dict[str, float]
    max_computation_observed: float
    region_prompt_counts: dict[str, dict[str, int]] = field(default_factory=dict)


@dataclass(frozen=True)
class RecommendedCutoffs:
    type_id: str
    cutoffs: tuple[float, float, float, float]
    earlier_topic_id: str | None
    earlier_base_max: float | None
    variant_region_counts: dict[str, dict[str, int]]


def _quantile(sorted_vals: Sequence[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = max(0.0, min(1.0, float(q))) * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac, 2)


def profile_archetype(
    arch: QuestionArchetype,
    *,
    learner_stage: int | None = None,
    intensities: Sequence[float] = (0.0, 0.25, 0.5, 0.75, 1.0),
    seeds: Sequence[int] = tuple(range(101, 113)),
) -> ArchetypeScoreProfile:
    """Profile raw ``S(q; l)`` and computation subscores across intensities for one archetype."""
    assert arch.generator_fn is not None
    low_s: list[float] = []
    high_s: list[float] = []
    low_o: list[float] = []
    high_o: list[float] = []
    count = 0
    resolved_stage = learner_stage

    for inten in intensities:
        for seed in seeds:
            inst = arch.generator_fn(inten, frozenset(), random.Random(seed), {})
            bd = score_challenge_graph(inst.graph, learner_stage=learner_stage)
            resolved_stage = bd.learner_stage
            count += 1
            if inten <= 0.01:
                low_s.append(bd.s_total)
                low_o.append(bd.computation_subscore)
            elif inten >= 0.99:
                high_s.append(bd.s_total)
                high_o.append(bd.computation_subscore)

    return ArchetypeScoreProfile(
        archetype_id=arch.archetype_id,
        learner_stage=int(resolved_stage or 1),
        sample_count=count,
        low_min=round(min(low_s, default=0.0), 2),
        low_max=round(max(low_s, default=0.0), 2),
        high_min=round(min(high_s, default=0.0), 2),
        high_max=round(max(high_s, default=0.0), 2),
        low_comp_mean=round(sum(low_o) / max(1, len(low_o)), 2),
        high_comp_mean=round(sum(high_o) / max(1, len(high_o)), 2),
    )


def _sample_topic_observations(
    type_id: str,
    *,
    registry: ArchetypeRegistry,
    extra_settings: Mapping[str, Any],
    intensities: Sequence[float],
    seeds: Sequence[int],
) -> list[tuple[QuestionInstance, GraphScoreBreakdown, bool, float]]:
    """Return ``(instance, breakdown, is_base0, intensity)`` for valid non-excluded draws."""
    spec = registry.get_topic_spec(type_id)
    eff_excluded = spec.effective_excluded_skills()
    cfg: dict[str, Any] = {
        **dict(extra_settings),
        "_prompt_branching_factor": spec.prompt_branching_factor,
        "_learner_stage": spec.learner_stage,
    }
    obs: list[tuple[QuestionInstance, GraphScoreBreakdown, bool, float]] = []
    for arch in registry.archetypes_for_topic(type_id):
        if arch.generator_fn is None:
            continue
        if arch.required_skills & eff_excluded:
            continue
        for mtuple in _allowed_modifier_subsets(arch, spec, cfg, registry):
            mids = frozenset(m.modifier_id for m in mtuple)
            for inten in intensities:
                for seed in seeds:
                    inst = registry.get_probe_instance(arch, inten, mids, seed, cfg)
                    bd = score_challenge_graph(inst.graph, learner_stage=spec.learner_stage)
                    if spec.classify_instance(inst, bd) == "excluded":
                        continue
                    obs.append((inst, bd, (not mids and inten == 0.0), float(inten)))
    return obs


def _count_prompts_by_region(
    obs: Sequence[tuple[QuestionInstance, GraphScoreBreakdown, bool, float]],
    spec: TopicSpec,
    cutoffs: tuple[float, float, float, float],
) -> dict[str, int]:
    cand_spec = replace(spec, cutoffs=cutoffs)
    buckets: dict[str, set[str]] = {
        "too_easy": set(),
        "easy": set(),
        "medium": set(),
        "hard": set(),
        "too_hard": set(),
    }
    for inst, bd, _b0, _inten in obs:
        reg = cand_spec.classify_instance(inst, bd)
        if reg in buckets:
            buckets[reg].add(inst.prompt_latex)
    return {k: len(v) for k, v in buckets.items()}


def _variant_label(cfg: Mapping[str, Any]) -> str:
    return ",".join(f"{k}={v}" for k, v in sorted(cfg.items())) if cfg else "default"


def profile_topic(
    type_id: str,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    flag_variants: Sequence[Mapping[str, Any]] = ({},),
    intensities: Sequence[float] = (0.0, 0.25, 0.5, 0.75, 1.0),
    seeds: Sequence[int] = (101, 202, 303, 404, 505, 606),
) -> TopicScoreProfile:
    """Profile empirical ``S(q; l)`` distribution and region prompt counts for ``type_id``."""
    spec = registry.get_topic_spec(type_id)
    all_vals: list[float] = []
    base0_vals: list[float] = []
    max_comp = 0.0
    region_counts: dict[str, dict[str, int]] = {}

    for var_cfg in flag_variants:
        obs = _sample_topic_observations(
            type_id,
            registry=registry,
            extra_settings=var_cfg,
            intensities=intensities,
            seeds=seeds,
        )
        region_counts[_variant_label(var_cfg)] = _count_prompts_by_region(obs, spec, spec.cutoffs)
        if not all_vals:
            all_vals = sorted(o[1].s_total for o in obs)
            base0_vals = sorted(o[1].s_total for o in obs if o[2])
            max_comp = max((o[1].computation_subscore for o in obs), default=0.0)

    q_map = {
        label: _quantile(all_vals, q)
        for label, q in (("q0", 0.0), ("q10", 0.10), ("q33", 0.33), ("q67", 0.67), ("q90", 0.90), ("q100", 1.0))
    }
    return TopicScoreProfile(
        type_id=type_id,
        learner_stage=spec.learner_stage,
        prompt_branching_factor=spec.prompt_branching_factor,
        sample_count=len(all_vals),
        s_min=round(min(all_vals, default=0.0), 2),
        s_max=round(max(all_vals, default=0.0), 2),
        base0_min=round(min(base0_vals, default=0.0), 2),
        base0_max=round(max(base0_vals, default=0.0), 2),
        quantiles=q_map,
        max_computation_observed=round(max_comp, 2),
        region_prompt_counts=region_counts,
    )


def recommend_topic_cutoffs(
    type_id: str,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    earlier_topic_id: str | None = None,
    ensure_base0_in_easy: bool = False,
    flag_variants: Sequence[Mapping[str, Any]] = ({},),
    intensities: Sequence[float] = (0.0, 0.25, 0.5, 0.75, 1.0),
    seeds: Sequence[int] = (101, 202, 303, 404, 505, 606),
) -> RecommendedCutoffs:
    """Recommend strictly ordered ``(c1, c2, c3, c4)`` cutoffs ensuring >=5 unique prompts/region."""
    spec = registry.get_topic_spec(type_id)
    variant_obs: dict[str, list[tuple[QuestionInstance, GraphScoreBreakdown, bool, float]]] = {}
    for var_cfg in flag_variants:
        variant_obs[_variant_label(var_cfg)] = _sample_topic_observations(
            type_id,
            registry=registry,
            extra_settings=var_cfg,
            intensities=intensities,
            seeds=seeds,
        )

    primary_obs = next(iter(variant_obs.values()), [])
    s_sorted = sorted(o[1].s_total for o in primary_obs)
    if not s_sorted:
        return RecommendedCutoffs(
            type_id=type_id,
            cutoffs=spec.cutoffs,
            earlier_topic_id=earlier_topic_id,
            earlier_base_max=None,
            variant_region_counts={k: _count_prompts_by_region(v, spec, spec.cutoffs) for k, v in variant_obs.items()},
        )

    c1 = round(max(0.1, s_sorted[0] - 0.15), 2)
    c4 = round(s_sorted[-1] + 0.15, 2)

    earlier_base_max: float | None = None
    if earlier_topic_id is not None:
        early_archs = {a.archetype_id: a for a in registry.archetypes_for_topic(earlier_topic_id)}
        target_archs = {a.archetype_id for a in registry.archetypes_for_topic(type_id)}
        shared_ids = sorted(set(early_archs) & target_archs)
        e_vals: list[float] = []
        for aid in shared_ids:
            arch = early_archs[aid]
            if arch.generator_fn is None:
                continue
            for seed in (101, 202, 303, 31415):
                inst = arch.generator_fn(0.0, frozenset(), random.Random(seed), {"_prompt_branching_factor": spec.prompt_branching_factor})
                e_vals.append(score_challenge_graph(inst.graph, learner_stage=spec.learner_stage).s_total)
        if e_vals:
            earlier_base_max = round(max(e_vals), 2)
            # Lift c1 above earlier baseline so trivial earlier-course items land in too_easy,
            # while leaving room for all 3 active bands.
            max_allowed_c1 = _quantile(s_sorted, 0.45)
            c1 = round(min(max(c1, earlier_base_max + 0.20), max_allowed_c1), 2)

    min_c2_floor: float | None = None
    if ensure_base0_in_easy:
        b0_vals = [o[1].s_total for o in primary_obs if o[2]]
        if b0_vals:
            min_c2_floor = min(round(max(b0_vals) + 0.06, 2), _quantile(s_sorted, 0.72))

    in_band = [v for v in s_sorted if c1 <= v <= c4] or s_sorted
    c2 = _quantile(in_band, 0.34)
    c3 = _quantile(in_band, 0.67)
    if min_c2_floor is not None and c2 < min_c2_floor:
        c2 = min_c2_floor
    if c2 <= c1:
        c2 = round(c1 + max(0.15, (c4 - c1) * 0.33), 2)
    if c3 <= c2:
        c3 = round(c2 + max(0.15, (c4 - c2) * 0.50), 2)
    if c4 <= c3:
        c4 = round(c3 + 0.25, 2)

    # Nudge internal boundaries if any variant has fewer than 5 unique prompts in a region.
    cand = (c1, c2, c3, c4)
    for _ in range(12):
        counts_map = {k: _count_prompts_by_region(v, spec, cand) for k, v in variant_obs.items()}
        ok = all(
            c["easy"] >= 5 and c["medium"] >= 5 and c["hard"] >= 5
            for c in counts_map.values()
        )
        if ok:
            break
        lc1, lc2, lc3, lc4 = cand
        span = max(0.6, lc4 - lc1)
        if any(c["easy"] < 5 for c in counts_map.values()):
            lc1 = round(max(s_sorted[0] - 0.1, lc1 - span * 0.08), 2)
            lc2 = round(min(lc3 - 0.1, lc2 + span * 0.06), 2)
        if any(c["hard"] < 5 for c in counts_map.values()):
            lc3 = round(max(lc2 + 0.1, lc3 - span * 0.06), 2)
            lc4 = round(lc4 + span * 0.08, 2)
        if any(c["medium"] < 5 for c in counts_map.values()):
            lc2_target = round(max(lc1 + 0.1, lc2 - span * 0.05), 2)
            if min_c2_floor is not None:
                lc2_target = max(lc2_target, min_c2_floor)
            lc2 = lc2_target
            lc3 = round(min(lc4 - 0.1, lc3 + span * 0.05), 2)
        cand = (lc1, lc2, lc3, lc4)

    final_counts = {k: _count_prompts_by_region(v, spec, cand) for k, v in variant_obs.items()}
    return RecommendedCutoffs(
        type_id=type_id,
        cutoffs=cand,
        earlier_topic_id=earlier_topic_id,
        earlier_base_max=earlier_base_max,
        variant_region_counts=final_counts,
    )
