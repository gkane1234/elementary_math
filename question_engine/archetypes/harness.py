"""Deterministic micro-harness for Challenge-Graph v2 archetypes, 5-region TopicSpecs, and DomainPacks."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
import random
import re
from typing import Any

from .primitives import SKILL_CATALOG
from .schema import (
    ACTIVE_REGIONS,
    GLOBAL_ARCHETYPE_REGISTRY,
    ActiveRegion,
    ArchetypeRegistry,
    ChallengeEdge,
    ChallengeGraph,
    ChallengeNode,
    QuestionArchetype,
    QuestionInstance,
    generate_for_topic_from_archetypes,
    score_challenge_graph,
)

_CTRL_RE = re.compile(r"[\t\x08\x0c\r]")
_LEFT_RE = re.compile(r"\\left(?![A-Za-z])")
_RIGHT_RE = re.compile(r"\\right(?![A-Za-z])")


def validate_latex_basic(tex: str) -> str | None:
    """Lightweight self-contained LaTeX structural check (None if valid)."""
    s = str(tex or "")
    if not s.strip():
        return "empty LaTeX string"
    if _CTRL_RE.search(s):
        return f"raw control char in LaTeX: {s!r}"
    depth = 0
    escaped = False
    for ch in s:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return f"unbalanced closing brace in: {s!r}"
    if depth != 0:
        return f"unbalanced braces (depth={depth}) in: {s!r}"
    n_left = len(_LEFT_RE.findall(s))
    n_right = len(_RIGHT_RE.findall(s))
    if n_left != n_right:
        return f"mismatched \\left ({n_left}) vs \\right ({n_right}) in: {s!r}"
    return None


def _validate_graph(graph: ChallengeGraph) -> str | None:
    if not graph.nodes:
        return "empty ChallengeGraph.nodes"
    ids: set[str] = set()
    for n in graph.nodes:
        if n.node_id in ids:
            return f"duplicate node_id {n.node_id!r}"
        ids.add(n.node_id)
        if n.weight <= 0.0:
            return f"non-positive weight {n.weight} on {n.node_id!r}"
        if n.skill not in SKILL_CATALOG:
            return f"unregistered skill {n.skill!r} on {n.node_id!r} (register in primitives.SKILL_CATALOG)"
    for e in graph.edges:
        if e.u not in ids or e.v not in ids:
            return f"edge references missing node: {e}"
        if e.rho <= 0.0:
            return f"non-positive edge rho on {e}"
    return None


def _graph_from_dict(data: dict[str, Any]) -> ChallengeGraph:
    nodes = tuple(
        ChallengeNode(
            node_id=str(n["node_id"]),
            kind=n["kind"],
            skill=str(n["skill"]),
            weight=float(n["weight"]),
            intro_stage=int(n["intro_stage"]),
            step_index=int(n.get("step_index", 0)),
        )
        for n in data.get("nodes", ())
    )
    edges = tuple(
        ChallengeEdge(u=str(e["u"]), v=str(e["v"]), rho=float(e["rho"]))
        for e in data.get("edges", ())
    )
    return ChallengeGraph(nodes=nodes, edges=edges)


def _instance_from_question(q) -> QuestionInstance:
    meta = q.metadata or {}
    return QuestionInstance(
        archetype_id=str(meta["archetype_id"]),
        prompt_latex=q.prompt_latex,
        prompt_text=q.prompt_text,
        answer_latex=q.answer_latex or "",
        graph=_graph_from_dict(meta["challenge_graph"]),
        modifiers=tuple(meta.get("modifiers") or ()),
        knobs=meta.get("knobs") or {},
        sub_form=str(meta.get("sub_form") or ""),
        context_id=str(meta.get("context_id") or ""),
        extra_metadata={
            k: meta[k]
            for k in (
                "graph_spec",
                "answer_graph_spec",
                "graph_role",
                "coordinate_plane",
                "diagram_svg",
                "answer_diagram_svg",
                "diagram_spec",
            )
            if k in meta
        },
    )


@dataclass
class ArchetypeAuditResult:
    archetype_id: str
    passed: bool
    unique_prompts: int
    total_draws: int
    low_s_mean: float
    high_s_mean: float
    low_comp_mean: float
    high_comp_mean: float
    modifiers_tested: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class TopicRegionAuditResult:
    type_id: str
    learner_stage: int
    cutoffs: tuple[float, float, float, float]
    passed: bool
    archetype_count: int
    region_ranges: dict[str, tuple[float, float]] = field(default_factory=dict)
    seen_archetypes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    variant_label: str = "default"


@dataclass
class DomainAuditResult:
    domain: str
    passed: bool
    archetype_results: list[ArchetypeAuditResult] = field(default_factory=list)
    topic_results: list[TopicRegionAuditResult] = field(default_factory=list)
    shift_results: list[dict[str, Any]] = field(default_factory=list)
    blueprint_only: bool = False
    blueprint_errors: list[str] = field(default_factory=list)


def audit_archetype(
    arch: QuestionArchetype,
    *,
    verify_fn: Callable[[QuestionInstance], None] | None = None,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    num_draws: int = 18,
    min_unique: int = 12,
    test_modifiers: bool = True,
) -> ArchetypeAuditResult:
    """Run the deterministic Challenge-Graph v2 micro-harness on one QuestionArchetype."""
    errors: list[str] = []
    eff_verify = verify_fn or arch.verify_fn
    if arch.generator_fn is None:
        return ArchetypeAuditResult(
            archetype_id=arch.archetype_id,
            passed=False,
            unique_prompts=0,
            total_draws=0,
            low_s_mean=0.0,
            high_s_mean=0.0,
            low_comp_mean=0.0,
            high_comp_mean=0.0,
            errors=["generator_fn is None"],
        )

    unknown_req = sorted(s for s in arch.required_skills if s not in SKILL_CATALOG)
    if unknown_req:
        errors.append(f"unregistered required_skills: {unknown_req}")
    for mid in sorted(arch.compatible_modifiers):
        if mid in registry._modifiers:
            mod = registry.get_modifier(mid)
            unknown_mod = sorted(s for s in mod.skills_added if s not in SKILL_CATALOG)
            if unknown_mod:
                errors.append(f"modifier {mid!r} has unregistered skills_added: {unknown_mod}")

    # 1. Deterministic seeding isolated from global random.
    random.seed(1111)
    inst_a = arch.generator_fn(0.5, frozenset(), random.Random(4242), {})
    random.seed(999999)
    _ = [random.random() for _ in range(17)]
    inst_b = arch.generator_fn(0.5, frozenset(), random.Random(4242), {})
    if (
        inst_a.prompt_latex != inst_b.prompt_latex
        or inst_a.answer_latex != inst_b.answer_latex
        or inst_a.graph != inst_b.graph
    ):
        errors.append("non-deterministic output for identical RNG seed")

    # 2. Chunking decay check on a concrete trace: S(q; l0) > S(q; l0+1) > S(q; l0+2).
    l0 = inst_a.graph.standalone_stage
    s0 = score_challenge_graph(inst_a.graph, learner_stage=l0).s_total
    s1 = score_challenge_graph(inst_a.graph, learner_stage=l0 + 1).s_total
    s2 = score_challenge_graph(inst_a.graph, learner_stage=l0 + 2).s_total
    if not (s0 > s1 > s2):
        errors.append(f"chunking decay violated: S(l={l0})={s0}, S(l={l0+1})={s1}, S(l={l0+2})={s2}")

    # 3. Sweep low (0.0), mid (0.5), and high (1.0) intensities.
    low_s: list[float] = []
    high_s: list[float] = []
    low_comp: list[float] = []
    high_comp: list[float] = []
    prompts: set[str] = set()
    for idx in range(num_draws):
        if idx < num_draws // 3:
            intensity = 0.0
            s_bucket, c_bucket = low_s, low_comp
        elif idx >= (2 * num_draws) // 3:
            intensity = 1.0
            s_bucket, c_bucket = high_s, high_comp
        else:
            intensity = 0.5
            s_bucket, c_bucket = None, None
        inst = arch.generator_fn(intensity, frozenset(), random.Random(1000 + idx), {})
        prompts.add(inst.prompt_latex)

        g_err = _validate_graph(inst.graph)
        if g_err:
            errors.append(f"graph invalid at draw {idx}: {g_err}")
            continue
        bd = score_challenge_graph(inst.graph)
        add_err = abs(bd.s_total - (bd.concept_subscore + bd.computation_subscore + bd.cross_coupling_subscore))
        if add_err > 1e-6:
            errors.append(f"additive identity broken at draw {idx}: err={add_err}")
        if s_bucket is not None and c_bucket is not None:
            s_bucket.append(bd.s_total)
            c_bucket.append(bd.computation_subscore)

        if not inst.prompt_text.strip():
            errors.append(f"empty prompt_text at draw {idx}")
        if "\\" in inst.prompt_text:
            errors.append(f"raw backslash in prompt_text at draw {idx}: {inst.prompt_text!r}")
        for label, tex in (("prompt_latex", inst.prompt_latex), ("answer_latex", inst.answer_latex)):
            err = validate_latex_basic(tex)
            if err:
                errors.append(f"{label} invalid at draw {idx}: {err}")
        if eff_verify is not None:
            try:
                eff_verify(inst)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"verify_fn failed at draw {idx} ({inst.prompt_text!r}): {exc}")

    if len(prompts) < min_unique:
        errors.append(f"narrow pool: only {len(prompts)}/{num_draws} unique prompts (< {min_unique})")

    low_s_mean = sum(low_s) / max(1, len(low_s))
    high_s_mean = sum(high_s) / max(1, len(high_s))
    low_comp_mean = sum(low_comp) / max(1, len(low_comp))
    high_comp_mean = sum(high_comp) / max(1, len(high_comp))

    if high_comp_mean <= low_comp_mean + 0.15:
        errors.append(
            f"flat computation scaling: low_comp={low_comp_mean:.2f} vs high_comp={high_comp_mean:.2f}"
        )
    if high_s_mean <= low_s_mean + 0.25:
        errors.append(f"flat S scaling: low_S={low_s_mean:.2f} vs high_S={high_s_mean:.2f}")

    # 4. Test every compatible modifier individually.
    mods_tested: list[str] = []
    if test_modifiers:
        for mid in sorted(arch.compatible_modifiers):
            if mid not in registry._modifiers:
                errors.append(f"unregistered compatible modifier {mid!r}")
                continue
            mods_tested.append(mid)
            for s_idx in range(3):
                inst = arch.generator_fn(0.5, frozenset({mid}), random.Random(5000 + s_idx), {})
                if mid not in inst.modifiers:
                    errors.append(f"modifier {mid!r} requested but omitted from inst.modifiers")
                g_err = _validate_graph(inst.graph)
                if g_err:
                    errors.append(f"graph invalid with modifier {mid}: {g_err}")
                for label, tex in (("prompt_latex", inst.prompt_latex), ("answer_latex", inst.answer_latex)):
                    err = validate_latex_basic(tex)
                    if err:
                        errors.append(f"{label} invalid with modifier {mid}: {err}")
                if eff_verify is not None:
                    try:
                        eff_verify(inst)
                    except Exception as exc:  # noqa: BLE001
                        errors.append(
                            f"verify_fn failed with modifier {mid} ({inst.prompt_text!r}): {exc}"
                        )

    return ArchetypeAuditResult(
        archetype_id=arch.archetype_id,
        passed=len(errors) == 0,
        unique_prompts=len(prompts),
        total_draws=num_draws,
        low_s_mean=round(low_s_mean, 2),
        high_s_mean=round(high_s_mean, 2),
        low_comp_mean=round(low_comp_mean, 2),
        high_comp_mean=round(high_comp_mean, 2),
        modifiers_tested=mods_tested,
        errors=errors,
    )


def audit_topic_regions(
    type_id: str,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    draws_per_region: int = 5,
    regions: Sequence[ActiveRegion] = ACTIVE_REGIONS,
    verify_fn: Callable[[QuestionInstance], None] | None = None,
    extra_settings: Mapping[str, Any] | None = None,
) -> TopicRegionAuditResult:
    """Verify strict 5-region cutoff compliance, uniqueness, CAS, and band separation."""
    errors: list[str] = []
    spec = registry.get_topic_spec(type_id)
    archs = registry.archetypes_for_topic(type_id)
    eff_excluded = spec.effective_excluded_skills()
    variant_label = (
        ",".join(f"{k}={v}" for k, v in sorted(extra_settings.items()))
        if extra_settings
        else "default"
    )
    if not archs:
        return TopicRegionAuditResult(
            type_id=type_id,
            learner_stage=spec.learner_stage,
            cutoffs=spec.cutoffs,
            passed=False,
            archetype_count=0,
            errors=[f"no archetypes tagged for {type_id!r}"],
            variant_label=variant_label,
        )

    region_ranges: dict[str, tuple[float, float]] = {}
    seen_archs: set[str] = set()

    for r_idx, reg in enumerate(regions):
        cfg: dict[str, Any] = {
            "region": reg,
            "count": draws_per_region,
            "seed": 7000 + r_idx * 97,
            "include_answer_key": True,
        }
        if extra_settings:
            cfg.update(extra_settings)
        try:
            qs = generate_for_topic_from_archetypes(type_id, cfg, registry=registry)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"region={reg}: failed to generate ({exc})")
            continue

        if len(qs) != draws_per_region:
            errors.append(f"region={reg}: expected {draws_per_region} questions, got {len(qs)}")
            continue

        unique_p = {q.prompt_latex for q in qs}
        if len(unique_p) < draws_per_region:
            errors.append(
                f"region={reg}: duplicate prompts in batch ({len(unique_p)}/{draws_per_region})"
            )

        s_vals: list[float] = []
        for q in qs:
            meta = q.metadata or {}
            if meta.get("engine") != "challenge_graph_v2":
                errors.append(f"region={reg}: unexpected engine {meta.get('engine')!r}")
            if meta.get("region") != reg:
                errors.append(f"region={reg}: meta.region={meta.get('region')!r}")
            aid = str(meta.get("archetype_id") or "")
            seen_archs.add(aid)

            s = float(meta.get("s_difficulty", 0.0))
            s_vals.append(s)
            c1, c2, c3, c4 = spec.effective_cutoffs(aid)
            if reg == "easy" and not (c1 - 1e-6 <= s < c2 - 1e-6):
                errors.append(f"region=easy out of [{c1}, {c2}): S={s} ({aid})")
            elif reg == "medium" and not (c2 - 1e-6 <= s < c3 - 1e-6):
                errors.append(f"region=medium out of [{c2}, {c3}): S={s} ({aid})")
            elif reg == "hard" and not (c3 - 1e-6 <= s <= c4 + 1e-6):
                errors.append(f"region=hard out of [{c3}, {c4}]: S={s} ({aid})")

            skills = set(meta.get("skills_used") or [])
            excl_hit = skills & set(eff_excluded)
            if excl_hit:
                errors.append(f"region={reg}: excluded skills {sorted(excl_hit)} leaked into {type_id}")
            mods = set(meta.get("modifiers") or [])
            mod_hit = mods & set(spec.excluded_modifiers)
            if mod_hit:
                errors.append(f"region={reg}: excluded modifiers {sorted(mod_hit)} leaked into {type_id}")
            if spec.max_computation is not None and float(meta.get("computation_subscore", 0.0)) > spec.max_computation + 1e-6:
                errors.append(
                    f"region={reg}: computation_subscore {meta.get('computation_subscore')} > max {spec.max_computation}"
                )

            for label, tex in (("prompt_latex", q.prompt_latex), ("answer_latex", q.answer_latex or "")):
                err = validate_latex_basic(tex)
                if err:
                    errors.append(f"region={reg} {label} invalid: {err}")

            arch_obj = registry._archetypes.get(aid)
            eff_verify = verify_fn or (arch_obj.verify_fn if arch_obj is not None else None)
            if eff_verify is not None:
                try:
                    eff_verify(_instance_from_question(q))
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"region={reg} verify_fn failed ({aid}, {q.prompt_text!r}): {exc}")

        if s_vals:
            region_ranges[reg] = (round(min(s_vals), 2), round(max(s_vals), 2))

    if "easy" in region_ranges and "medium" in region_ranges:
        if region_ranges["easy"][1] >= region_ranges["medium"][0]:
            errors.append(
                f"easy/medium overlap: easy={region_ranges['easy']} vs medium={region_ranges['medium']}"
            )
    if "medium" in region_ranges and "hard" in region_ranges:
        if region_ranges["medium"][1] >= region_ranges["hard"][0]:
            errors.append(
                f"medium/hard overlap: medium={region_ranges['medium']} vs hard={region_ranges['hard']}"
            )

    return TopicRegionAuditResult(
        type_id=type_id,
        learner_stage=spec.learner_stage,
        cutoffs=spec.cutoffs,
        passed=len(errors) == 0,
        archetype_count=len(archs),
        region_ranges=region_ranges,
        seen_archetypes=sorted(seen_archs),
        errors=errors,
        variant_label=variant_label,
    )


def audit_cross_topic_region_shift(
    early_topic_id: str,
    late_topic_id: str,
    *,
    archetype_id: str,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> dict[str, Any]:
    """Verify cross-topic 5-region shifting between an earlier and later course topic."""
    early_spec = registry.get_topic_spec(early_topic_id)
    late_spec = registry.get_topic_spec(late_topic_id)
    arch = registry.get_archetype(archetype_id)
    assert arch.generator_fn is not None

    base_inst = arch.generator_fn(0.0, frozenset(), random.Random(31415), {})
    bd_early = score_challenge_graph(base_inst.graph, learner_stage=early_spec.learner_stage)
    bd_late = score_challenge_graph(base_inst.graph, learner_stage=late_spec.learner_stage)
    reg_base_early = early_spec.classify_instance(base_inst, bd_early)
    reg_base_late = late_spec.classify_instance(base_inst, bd_late)

    late_hard_qs = generate_for_topic_from_archetypes(
        late_topic_id,
        {"region": "hard", "count": 5, "seed": 8801, "include_answer_key": True},
        registry=registry,
    )
    late_hard_in_early: list[dict[str, Any]] = []
    all_hard_blocked_or_too_hard = True
    for q in late_hard_qs:
        inst = _instance_from_question(q)
        meta = q.metadata or {}
        bd_e = score_challenge_graph(inst.graph, learner_stage=early_spec.learner_stage)
        reg_e = early_spec.classify_instance(inst, bd_e)
        late_hard_in_early.append({
            "archetype_id": inst.archetype_id,
            "prompt_latex": inst.prompt_latex,
            "s_late": meta["s_difficulty"],
            "s_early": bd_e.s_total,
            "region_early": reg_e,
        })
        if reg_e not in ("too_hard", "excluded"):
            all_hard_blocked_or_too_hard = False

    passed = (
        bd_early.s_total > bd_late.s_total
        and reg_base_early == "easy"
        and reg_base_late == "too_easy"
        and all_hard_blocked_or_too_hard
    )
    return {
        "early_topic": early_topic_id,
        "late_topic": late_topic_id,
        "archetype_id": archetype_id,
        "base_prompt_latex": base_inst.prompt_latex,
        "base_s_early": bd_early.s_total,
        "base_s_late": bd_late.s_total,
        "base_region_early": reg_base_early,
        "base_region_late": reg_base_late,
        "late_hard_in_early": late_hard_in_early,
        "passed": passed,
    }


def audit_domain(
    domain: str,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    draws_per_region: int = 5,
) -> DomainAuditResult:
    """Audit all archetypes, topics (plus opt-out variants), shift pairs, and DAG invariants in ``domain``."""
    from .dag import audit_blueprint_dag

    pack = registry.get_domain_pack(domain) if registry.has_domain_pack(domain) else None
    bp_res = audit_blueprint_dag(registry=registry, domains=[domain])
    if pack is not None and pack.blueprint_only:
        return DomainAuditResult(
            domain=domain,
            passed=bp_res.passed,
            blueprint_only=True,
            blueprint_errors=list(bp_res.errors),
        )

    arch_results = [
        audit_archetype(arch, registry=registry)
        for arch in registry.all_archetypes(domain=domain)
    ]
    topic_results: list[TopicRegionAuditResult] = []
    shift_results: list[dict[str, Any]] = []

    variants: tuple[Mapping[str, Any], ...] = pack.opt_out_flag_variants if pack is not None else ()
    shift_pairs = pack.shift_pairs if pack is not None else ()

    for tid in registry.all_topics(domain=domain):
        topic_results.append(
            audit_topic_regions(tid, registry=registry, draws_per_region=draws_per_region)
        )
        for var_cfg in variants:
            topic_results.append(
                audit_topic_regions(
                    tid,
                    registry=registry,
                    draws_per_region=draws_per_region,
                    extra_settings=var_cfg,
                )
            )

    for pair in shift_pairs:
        shift_results.append(
            audit_cross_topic_region_shift(
                pair.early_topic_id,
                pair.late_topic_id,
                archetype_id=pair.archetype_id,
                registry=registry,
            )
        )

    passed = (
        bp_res.passed
        and all(r.passed for r in arch_results)
        and all(r.passed for r in topic_results)
        and all(bool(r["passed"]) for r in shift_results)
    )
    return DomainAuditResult(
        domain=domain,
        passed=passed,
        archetype_results=arch_results,
        topic_results=topic_results,
        shift_results=shift_results,
        blueprint_only=False,
        blueprint_errors=list(bp_res.errors),
    )
