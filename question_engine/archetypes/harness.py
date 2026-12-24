"""Deterministic micro-harness for Challenge-Graph v2 archetypes and 5-region TopicSpecs.

Provides automated, repeatable checks that run *without* an LLM:

1. :func:`audit_archetype`:
   - Isolated deterministic seeding (immune to global ``random``).
   - ChallengeGraph integrity (non-empty nodes, positive weights, valid edges).
   - Exact additive identity ``s_total == concept + computation + cross_coupling``.
   - LaTeX brace/delimiter/control-char sanity on prompts & answers.
   - Pool breadth (distinct prompts across draws).
   - Monotonic intensity scaling (``low < high`` for computation subscore and ``S``).
   - Expertise chunking decay: ``S(q; l0) > S(q; l0 + 1) > S(q; l0 + 2)``.
   - Per-modifier compatibility & optional CAS/SymPy oracle verification.
2. :func:`audit_topic_regions`:
   - Active 5-region sampling across ``easy``, ``medium``, and ``hard``.
   - Strict raw-``S`` cutoff compliance and zero excluded-skill/modifier leaks.
   - 100% batch prompt uniqueness and strict cross-region ordering.
3. :func:`audit_cross_topic_region_shift`:
   - Verifies an identical low-intensity instance drops from ``easy`` (earlier topic)
     to ``too_easy`` (later topic), and a later topic's ``hard`` item classifies as
     ``too_hard`` or ``excluded`` in the earlier topic.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
import random
import re
from typing import Any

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
        if verify_fn is not None:
            try:
                verify_fn(inst)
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
                if verify_fn is not None:
                    try:
                        verify_fn(inst)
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
) -> TopicRegionAuditResult:
    """Verify strict 5-region cutoff compliance, uniqueness, and band separation."""
    errors: list[str] = []
    spec = registry.get_topic_spec(type_id)
    archs = registry.archetypes_for_topic(type_id)
    if not archs:
        return TopicRegionAuditResult(
            type_id=type_id,
            learner_stage=spec.learner_stage,
            cutoffs=spec.cutoffs,
            passed=False,
            archetype_count=0,
            errors=[f"no archetypes tagged for {type_id!r}"],
        )

    region_ranges: dict[str, tuple[float, float]] = {}
    seen_archs: set[str] = set()

    for r_idx, reg in enumerate(regions):
        try:
            qs = generate_for_topic_from_archetypes(
                type_id,
                {
                    "region": reg,
                    "count": draws_per_region,
                    "seed": 7000 + r_idx * 97,
                    "include_answer_key": True,
                },
                registry=registry,
            )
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
            excl_hit = skills & set(spec.excluded_skills)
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

    # 1. Baseline low-intensity instance: S(early) > S(late), easy in early -> too_easy in late.
    base_inst = arch.generator_fn(0.0, frozenset(), random.Random(31415), {})
    bd_early = score_challenge_graph(base_inst.graph, learner_stage=early_spec.learner_stage)
    bd_late = score_challenge_graph(base_inst.graph, learner_stage=late_spec.learner_stage)
    reg_base_early = early_spec.classify_instance(base_inst, bd_early)
    reg_base_late = late_spec.classify_instance(base_inst, bd_late)

    # 2. Sample hard questions from late_topic_id and classify them under early_spec.
    late_hard_qs = generate_for_topic_from_archetypes(
        late_topic_id,
        {"region": "hard", "count": 5, "seed": 8801, "include_answer_key": True},
        registry=registry,
    )
    late_hard_in_early: list[dict[str, Any]] = []
    all_hard_blocked_or_too_hard = True
    for q in late_hard_qs:
        meta = q.metadata or {}
        graph = _graph_from_dict(meta["challenge_graph"])
        inst = QuestionInstance(
            archetype_id=str(meta["archetype_id"]),
            prompt_latex=q.prompt_latex,
            prompt_text=q.prompt_text,
            answer_latex=q.answer_latex or "",
            graph=graph,
            modifiers=tuple(meta.get("modifiers") or ()),
            knobs=meta.get("knobs") or {},
            sub_form=str(meta.get("sub_form") or ""),
            context_id=str(meta.get("context_id") or ""),
        )
        bd_e = score_challenge_graph(graph, learner_stage=early_spec.learner_stage)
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
