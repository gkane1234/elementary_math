"""Read-only JSON API handlers for the /dev/archetypes explorer & difficulty workbench."""

from __future__ import annotations

from collections.abc import Mapping
import dataclasses
from fractions import Fraction
import json
import math
import random
from typing import Any

from ..archetypes import (
    CANONICAL_DOMAINS,
    CHUNKING_DECAY_LAMBDA,
    CHUNKING_FLOOR_DELTA_MIN,
    COUPLING_GAMMA,
    CUE_ENTROPY_BETA_R,
    GLOBAL_ARCHETYPE_REGISTRY,
    RHO_SEQUENTIAL,
    RHO_SIMULTANEOUS,
    SKILL_CATALOG,
    STAGE_LABELS,
    ChallengeEdge,
    ChallengeGraph,
    ChallengeNode,
    QuestionArchetype,
    QuestionInstance,
    TopicSpec,
    build_multi_resolution_dag,
    infer_learner_stage_from_type_id,
    load_source_exemplars,
    profile_archetype_inventory_entry,
    score_challenge_graph,
    summarize_migration_roadmap,
)
from ..core.base import QUESTION_TYPES

_STAGE_DISPLAY_LABELS: dict[int, str] = {
    1: "Arithmetic",
    2: "Grade 6",
    3: "Pre-Algebra",
    4: "Algebra 1",
    5: "Algebra 2 / Geometry",
    6: "Precalculus",
    7: "Calculus",
}

_COURSE_PREFIXES: tuple[tuple[str, str], ...] = (
    ("g6_", "Grade 6"),
    ("pa_", "Pre-Algebra"),
    ("geo_", "Geometry"),
    ("a2_", "Algebra 2"),
    ("pc_", "Precalculus"),
    ("calc_", "Calculus"),
)

_PROFILE_CACHE: dict[str, dict[str, Any]] = {}
_CUE_STAGE_CACHE: dict[str, int] = {}
_DAG_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _json_response(status: int, body: dict[str, Any]) -> tuple[int, dict[str, str], str]:
    return status, {"Content-Type": "application/json"}, json.dumps(body)


def _clamp_float(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(lo, min(hi, num))


def _clamp_int(value: Any, default: int, lo: int, hi: int) -> int:
    try:
        num = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, num))


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, str):
        return value
    if isinstance(value, Fraction):
        return str(value)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _json_safe(dataclasses.asdict(value))
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted((_json_safe(v) for v in value), key=lambda x: str(x))
    # SymPy numbers/expressions without requiring a hard import here.
    if getattr(value, "is_Integer", False) is True:
        try:
            return int(value)
        except (TypeError, ValueError):
            pass
    if getattr(value, "is_Float", False) is True:
        try:
            fval = float(value)
            return fval if math.isfinite(fval) else str(value)
        except (TypeError, ValueError):
            pass
    return str(value)


def _serialize_graph(graph: ChallengeGraph) -> dict[str, Any]:
    """Serialize ChallengeGraph preserving 4-decimal precision for exact client parity."""
    return {
        "nodes": [
            {
                "node_id": n.node_id,
                "kind": n.kind,
                "skill": n.skill,
                "weight": round(float(n.weight), 4),
                "intro_stage": int(n.intro_stage),
                "step_index": int(n.step_index),
            }
            for n in graph.nodes
        ],
        "edges": [
            {
                "u": e.u,
                "v": e.v,
                "rho": round(float(e.rho), 4),
            }
            for e in graph.edges
        ],
    }


def _infer_course_info(type_id: str, learner_stage: int) -> tuple[str, str, str, bool]:
    """Return ``(course, name, category, is_archetype_only)`` for ``type_id``."""
    course = "Algebra 1"
    stripped = type_id
    for prefix, label in _COURSE_PREFIXES:
        if type_id.startswith(prefix):
            course = label
            stripped = type_id[len(prefix) :]
            break
    else:
        if learner_stage <= 2:
            course = "Grade 6"
        elif learner_stage == 3:
            course = "Pre-Algebra"
        elif learner_stage == 5:
            course = "Algebra 2"
        elif learner_stage == 6:
            course = "Precalculus"
        elif learner_stage >= 7:
            course = "Calculus"

    qt = QUESTION_TYPES.get(type_id)
    if qt is not None:
        return course, str(qt.name), str(qt.category), False

    fallback_name = stripped.replace("_", " ").strip().title() or type_id
    return course, fallback_name, f"{course} (Archetype-only)", True


def _infer_cue_intro_stage(arch: QuestionArchetype) -> int:
    cached = _CUE_STAGE_CACHE.get(arch.archetype_id)
    if cached is not None:
        return cached
    stage = 4
    if arch.generator_fn is not None:
        inst = arch.generator_fn(
            0.5,
            frozenset(),
            random.Random(101),
            {"_prompt_branching_factor": 2},
        )
        for node in inst.graph.nodes:
            if node.node_id == "recog:strategy_selection":
                stage = int(node.intro_stage)
                break
    _CUE_STAGE_CACHE[arch.archetype_id] = stage
    return stage


def adjust_graph_for_branching(
    graph: ChallengeGraph,
    branching_factor: int,
    cue_intro_stage: int,
    beta_r: float,
) -> ChallengeGraph:
    """Replace ``recog:strategy_selection`` load to match ``(branching_factor, beta_r)``."""
    remaining_nodes = [n for n in graph.nodes if n.node_id != "recog:strategy_selection"]
    remaining_edges = [
        e for e in graph.edges if e.u != "recog:strategy_selection" and e.v != "recog:strategy_selection"
    ]

    b = max(1, int(branching_factor))
    beta = float(beta_r)
    if b <= 1 or beta <= 0.0 or not remaining_nodes:
        return ChallengeGraph(nodes=tuple(remaining_nodes), edges=tuple(remaining_edges))

    # Match StepTraceBuilder anchor precedence on step 0 (concept -> trap -> computation -> first node).
    step0 = [n for n in remaining_nodes if n.step_index == 0]
    pool = step0 if step0 else remaining_nodes
    anchor = (
        next((n for n in pool if n.kind == "concept"), None)
        or next((n for n in pool if n.kind == "trap"), None)
        or next((n for n in pool if n.kind == "computation"), None)
        or pool[0]
    )

    recog_node = ChallengeNode(
        node_id="recog:strategy_selection",
        kind="recognition",
        skill="strategy_selection",
        weight=round(beta * math.log(b), 4),
        intro_stage=int(cue_intro_stage),
        step_index=0,
    )
    recog_edge = ChallengeEdge(
        u="recog:strategy_selection",
        v=anchor.node_id,
        rho=RHO_SIMULTANEOUS,
    )
    return ChallengeGraph(
        nodes=(recog_node, *remaining_nodes),
        edges=(recog_edge, *remaining_edges),
    )


def classify_instance_with_reasons(
    inst: QuestionInstance,
    spec: TopicSpec,
    *,
    gamma: float = COUPLING_GAMMA,
    decay_lambda: float = CHUNKING_DECAY_LAMBDA,
    delta_min: float = CHUNKING_FLOOR_DELTA_MIN,
    beta_r: float = CUE_ENTROPY_BETA_R,
    cue_intro_stage: int = 4,
) -> dict[str, Any]:
    """Score and classify ``inst`` against ``spec``, including exact exclusion reasons."""
    adj_graph = adjust_graph_for_branching(
        inst.graph,
        spec.prompt_branching_factor,
        cue_intro_stage,
        beta_r,
    )
    bd = score_challenge_graph(
        adj_graph,
        learner_stage=spec.learner_stage,
        gamma=gamma,
        decay_lambda=decay_lambda,
        delta_min=delta_min,
    )
    rule = spec.archetype_rules.get(inst.archetype_id)
    exclusion_reasons: list[str] = []

    blocked_skills = sorted(bd.skills_used & spec.effective_excluded_skills())
    if blocked_skills:
        exclusion_reasons.append(f"excluded skills: {', '.join(blocked_skills)}")

    mod_set = set(inst.modifiers)
    blocked_mods = sorted(mod_set & spec.excluded_modifiers)
    if blocked_mods:
        exclusion_reasons.append(f"excluded modifiers: {', '.join(blocked_mods)}")

    if rule is not None:
        rule_blocked_mods = sorted(mod_set & rule.excluded_modifiers)
        if rule_blocked_mods:
            exclusion_reasons.append(f"rule excluded modifiers: {', '.join(rule_blocked_mods)}")

    if len(inst.modifiers) > spec.max_modifiers:
        exclusion_reasons.append(f"modifiers ({len(inst.modifiers)}) > max_modifiers ({spec.max_modifiers})")

    if spec.max_computation is not None and bd.computation_subscore > spec.max_computation + 1e-9:
        exclusion_reasons.append(
            f"computation ({bd.computation_subscore:.2f}) > max_computation ({spec.max_computation:.2f})"
        )

    if rule is not None and rule.max_computation is not None and bd.computation_subscore > rule.max_computation + 1e-9:
        exclusion_reasons.append(
            f"computation ({bd.computation_subscore:.2f}) > rule max_computation ({rule.max_computation:.2f})"
        )

    if spec.max_concept is not None and bd.concept_subscore > spec.max_concept + 1e-9:
        exclusion_reasons.append(
            f"concept ({bd.concept_subscore:.2f}) > max_concept ({spec.max_concept:.2f})"
        )

    if spec.max_peak_step is not None and bd.peak_step_load > spec.max_peak_step + 1e-9:
        exclusion_reasons.append(
            f"peak step ({bd.peak_step_load:.2f}) > max_peak_step ({spec.max_peak_step:.2f})"
        )

    cutoffs = spec.effective_cutoffs(inst.archetype_id)
    if exclusion_reasons:
        region = "excluded"
    elif rule is not None and rule.s_min is not None and bd.s_total < rule.s_min - 1e-9:
        region = "too_easy"
    elif rule is not None and rule.s_max is not None and bd.s_total > rule.s_max + 1e-9:
        region = "too_hard"
    else:
        c1, c2, c3, c4 = cutoffs
        if bd.s_total < c1 - 1e-9:
            region = "too_easy"
        elif bd.s_total < c2 - 1e-9:
            region = "easy"
        elif bd.s_total < c3 - 1e-9:
            region = "medium"
        elif bd.s_total <= c4 + 1e-9:
            region = "hard"
        else:
            region = "too_hard"

    return {
        "type_id": spec.type_id,
        "learner_stage": spec.learner_stage,
        "prompt_branching_factor": spec.prompt_branching_factor,
        "region": region,
        "cutoffs": [round(float(c), 4) for c in cutoffs],
        "breakdown": bd.to_dict(),
        "exclusion_reasons": exclusion_reasons,
    }


def _parse_scoring_constants(raw: Any) -> dict[str, float]:
    cfg = raw if isinstance(raw, Mapping) else {}
    return {
        "decay_lambda": _clamp_float(cfg.get("decay_lambda"), CHUNKING_DECAY_LAMBDA, 0.1, 1.0),
        "delta_min": _clamp_float(cfg.get("delta_min"), CHUNKING_FLOOR_DELTA_MIN, 0.0, 1.0),
        "gamma": _clamp_float(cfg.get("gamma"), COUPLING_GAMMA, 0.0, 0.5),
        "beta_r": _clamp_float(cfg.get("beta_r"), CUE_ENTROPY_BETA_R, 0.0, 10.0),
        "rho_sequential": RHO_SEQUENTIAL,
        "rho_simultaneous": RHO_SIMULTANEOUS,
    }


def _serialize_cached_profile(arch: QuestionArchetype) -> dict[str, Any]:
    cached = _PROFILE_CACHE.get(arch.archetype_id)
    if cached is not None:
        return cached
    entry = profile_archetype_inventory_entry(
        arch,
        registry=GLOBAL_ARCHETYPE_REGISTRY,
        intensities=(0.0, 0.25, 0.5, 0.75, 1.0),
        seeds=(101, 202, 303),
        exemplars={},
    )
    payload = {
        "standalone_stage": entry.standalone_stage,
        "standalone_s_range": [entry.standalone_s_range[0], entry.standalone_s_range[1]],
        "topic_placements": [
            {
                "type_id": p.type_id,
                "learner_stage": p.learner_stage,
                "prompt_branching_factor": p.prompt_branching_factor,
                "topic_cutoffs": list(p.topic_cutoffs),
                "region_ranges": {k: [v[0], v[1]] for k, v in p.region_ranges.items()},
                "region_counts": dict(p.region_counts),
                "active_regions": list(p.active_regions),
                "allowed_modifiers": list(p.allowed_modifiers),
                "excluded_reason": p.excluded_reason,
            }
            for p in entry.topic_placements
        ],
    }
    _PROFILE_CACHE[arch.archetype_id] = payload
    return payload


def handle_archetype_catalog() -> tuple[int, dict[str, str], str]:
    """Return fast, probe-free metadata for all registered archetypes, topics, and knobs."""
    reg = GLOBAL_ARCHETYPE_REGISTRY
    exemplars = load_source_exemplars()

    canon_rank = {dom_id: idx for idx, (dom_id, _title) in enumerate(CANONICAL_DOMAINS)}
    ordered_domains = sorted(reg.all_domains(), key=lambda d: (canon_rank.get(d, len(canon_rank)), d))

    domains_out: list[dict[str, Any]] = []
    for dom in ordered_domains:
        title = dict(CANONICAL_DOMAINS).get(dom, dom)
        mined_sections: list[str] = []
        deferred: list[str] = []
        mod_count = 0
        shift_count = 0
        if reg.has_domain_pack(dom):
            pack = reg.get_domain_pack(dom)
            title = pack.title
            mined_sections = list(pack.mined_sections)
            deferred = list(pack.deferred_textbook_objectives)
            mod_count = len(pack.modifiers)
            shift_count = len(pack.shift_pairs)
        domains_out.append({
            "domain": dom,
            "title": title,
            "archetype_count": len(reg.all_archetypes(domain=dom)),
            "topic_count": len(reg.all_topics(domain=dom)),
            "modifier_count": mod_count,
            "shift_pair_count": shift_count,
            "mined_sections": mined_sections,
            "deferred_textbook_objectives": deferred,
        })

    topic_domain_map: dict[str, str] = {}
    for arch in reg.all_archetypes():
        for tid in arch.topics:
            topic_domain_map.setdefault(tid, arch.domain)

    topics_out: dict[str, dict[str, Any]] = {}
    for tid in sorted(reg.all_topics()):
        if not reg.has_topic_spec(tid):
            linked_archs = reg.archetypes_for_topic(tid)
            inferred_stage = infer_learner_stage_from_type_id(tid)
            course, name, category, is_archetype_only = _infer_course_info(tid, inferred_stage)
            topics_out[tid] = {
                "type_id": tid,
                "name": name,
                "category": category,
                "course": course,
                "is_archetype_only": is_archetype_only,
                "domain": topic_domain_map.get(tid, linked_archs[0].domain if linked_archs else ""),
                "learner_stage": inferred_stage,
                "prompt_branching_factor": 1,
                "cutoffs": [0.0, 0.0, 0.0, 0.0],
                "excluded_skills": [],
                "effective_excluded_skills": [],
                "allowed_skills": [],
                "excluded_modifiers": [],
                "max_computation": None,
                "max_concept": None,
                "max_peak_step": None,
                "max_modifiers": 2,
                "auto_exclude_future_stages": True,
                "default_live": False,
                "status": "spec",
                "archetype_rules": {},
            }
            continue
        spec = reg.get_topic_spec(tid)
        linked_archs = reg.archetypes_for_topic(tid)
        course, name, category, is_archetype_only = _infer_course_info(tid, spec.learner_stage)
        rules_out: dict[str, dict[str, Any]] = {}
        for arch_id, rule in spec.archetype_rules.items():
            rules_out[arch_id] = {
                "s_min": rule.s_min,
                "s_max": rule.s_max,
                "cutoffs_override": list(rule.cutoffs_override) if rule.cutoffs_override is not None else None,
                "excluded_modifiers": sorted(rule.excluded_modifiers),
                "max_computation": rule.max_computation,
                "weight": rule.weight,
            }
        topics_out[tid] = {
            "type_id": tid,
            "name": name,
            "category": category,
            "course": course,
            "is_archetype_only": is_archetype_only,
            "domain": topic_domain_map.get(tid, ""),
            "learner_stage": spec.learner_stage,
            "prompt_branching_factor": spec.prompt_branching_factor,
            "cutoffs": [round(float(c), 4) for c in spec.cutoffs],
            "excluded_skills": sorted(spec.excluded_skills),
            "effective_excluded_skills": sorted(spec.effective_excluded_skills()),
            "allowed_skills": sorted(spec.allowed_skills),
            "excluded_modifiers": sorted(spec.excluded_modifiers),
            "max_computation": spec.max_computation,
            "max_concept": spec.max_concept,
            "max_peak_step": spec.max_peak_step,
            "max_modifiers": spec.max_modifiers,
            "auto_exclude_future_stages": spec.auto_exclude_future_stages,
            "default_live": spec.default_live,
            "status": "live" if any(a.is_live for a in linked_archs) else "spec",
            "archetype_rules": rules_out,
        }

    modifiers_out: dict[str, dict[str, Any]] = {}
    for mod in sorted(reg.all_modifiers(), key=lambda m: m.modifier_id):
        modifiers_out[mod.modifier_id] = {
            "modifier_id": mod.modifier_id,
            "description": mod.description,
            "skills_added": sorted(mod.skills_added),
            "opt_out_flag": mod.opt_out_flag,
            "default_enabled": mod.default_enabled,
            "prereq_archetypes": list(mod.prereq_archetypes),
        }

    skills_out: dict[str, dict[str, Any]] = {
        sid: {
            "skill_id": info.skill_id,
            "intro_stage": info.intro_stage,
            "domain": info.domain,
        }
        for sid, info in sorted(SKILL_CATALOG.items())
    }

    archetypes_out: list[dict[str, Any]] = []
    for dom in ordered_domains:
        for arch in reg.all_archetypes(domain=dom):
            tids = sorted(
                (t for t in arch.topics if t in topics_out),
                key=lambda t: (topics_out[t]["learner_stage"], t),
            )
            courses: list[str] = []
            for tid in tids:
                c = topics_out[tid]["course"]
                if c not in courses:
                    courses.append(c)
            stages = [topics_out[t]["learner_stage"] for t in tids]
            min_stage = min(stages) if stages else 1
            max_stage = max(stages) if stages else 1
            src_exemplars = []
            for ref in arch.source_refs:
                ex = exemplars.get(ref)
                if ex is not None:
                    src_exemplars.append({
                        "ref": ex.ref,
                        "citation": ex.citation,
                        "prompt_markdown": ex.prompt_markdown,
                        "source_url": ex.source_url,
                        "kind": ex.kind,
                    })
                else:
                    src_exemplars.append({
                        "ref": ref,
                        "citation": ref,
                        "prompt_markdown": "",
                        "source_url": "",
                        "kind": "",
                    })
            archetypes_out.append({
                "archetype_id": arch.archetype_id,
                "domain": arch.domain,
                "title": arch.title,
                "solving_strategy": arch.solving_strategy,
                "disjointness_rule": arch.disjointness_rule,
                "compatible_modifiers": sorted(arch.compatible_modifiers),
                "required_skills": sorted(arch.required_skills),
                "topics": tids,
                "courses": courses,
                "min_stage": min_stage,
                "max_stage": max_stage,
                "base_weight": arch.base_weight,
                "source_refs": list(arch.source_refs),
                "source_exemplars": src_exemplars,
                "supports_only_x": arch.domain == "factoring",
                "status": arch.status,
                "has_generator": arch.is_live,
                "prereq_archetypes": list(arch.prereq_archetypes),
                "coreq_archetypes": list(reg.coreq_archetypes(arch.archetype_id)),
                "postreq_archetypes": list(reg.postreq_archetypes(arch.archetype_id)),
            })

    roadmap = summarize_migration_roadmap(QUESTION_TYPES.keys(), registry=reg)
    dag_cache_key = (
        len(archetypes_out),
        len(topics_out),
        tuple(ordered_domains),
        sum(len(a["prereq_archetypes"]) + len(a["coreq_archetypes"]) for a in archetypes_out),
    )
    dag_payload = _DAG_CACHE.get(dag_cache_key)
    if dag_payload is None:
        dag_payload = build_multi_resolution_dag(
            registry=reg,
            all_catalog_type_ids=QUESTION_TYPES.keys(),
        )
        _DAG_CACHE[dag_cache_key] = dag_payload

    stages_out = [
        {
            "stage": s,
            "id": STAGE_LABELS[s],
            "label": _STAGE_DISPLAY_LABELS.get(s, STAGE_LABELS[s]),
        }
        for s in sorted(STAGE_LABELS.keys())
    ]

    return _json_response(
        200,
        {
            "totals": {
                "archetypes": len(archetypes_out),
                "live_archetypes": sum(1 for a in archetypes_out if a["has_generator"]),
                "spec_archetypes": sum(1 for a in archetypes_out if not a["has_generator"]),
                "domains": len(domains_out),
                "topics": len(topics_out),
                "modifiers": len(modifiers_out),
                "source_exemplars": len(exemplars),
            },
            "constants": {
                "decay_lambda": CHUNKING_DECAY_LAMBDA,
                "delta_min": CHUNKING_FLOOR_DELTA_MIN,
                "gamma": COUPLING_GAMMA,
                "beta_r": CUE_ENTROPY_BETA_R,
                "rho_sequential": RHO_SEQUENTIAL,
                "rho_simultaneous": RHO_SIMULTANEOUS,
            },
            "stages": stages_out,
            "domains": domains_out,
            "roadmap": roadmap,
            "modifiers": modifiers_out,
            "skills": skills_out,
            "topics": topics_out,
            "archetypes": archetypes_out,
            "dag": dag_payload,
        },
    )


def handle_archetype_generate(body: Mapping[str, Any]) -> tuple[int, dict[str, str], str]:
    """Generate live questions and cross-course scores for a single archetype."""
    if not isinstance(body, Mapping):
        return _json_response(400, {"error": "Request body must be a JSON object"})

    archetype_id = str(body.get("archetype_id") or "").strip()
    if not archetype_id:
        return _json_response(400, {"error": "archetype_id is required"})

    reg = GLOBAL_ARCHETYPE_REGISTRY
    try:
        arch = reg.get_archetype(archetype_id)
    except KeyError:
        return _json_response(404, {"error": f"Unknown archetype_id: {archetype_id}"})

    if arch.generator_fn is None:
        return _json_response(400, {"error": f"Archetype {archetype_id!r} has no generator"})

    intensity = _clamp_float(body.get("intensity"), 0.5, 0.0, 1.0)
    raw_mode = str(body.get("intensity_mode") or "single").strip().lower()
    intensity_mode = "sweep" if raw_mode == "sweep" else "single"
    count = _clamp_int(body.get("count"), 5, 1, 20)

    raw_seed = body.get("seed")
    if raw_seed is None or str(raw_seed).strip() == "":
        base_seed = random.SystemRandom().randint(1, 999_999)
    else:
        try:
            base_seed = int(raw_seed)
        except (TypeError, ValueError):
            base_seed = random.SystemRandom().randint(1, 999_999)

    only_x = bool(body.get("only_x", False))
    branching_factor = _clamp_int(body.get("prompt_branching_factor"), 1, 1, 12)
    scoring_constants = _parse_scoring_constants(body.get("scoring_constants"))
    include_profile = bool(body.get("include_profile", True))

    raw_mods = body.get("modifiers")
    if isinstance(raw_mods, (list, tuple, set)):
        requested_mods = {str(m).strip() for m in raw_mods if m}
    else:
        requested_mods = set()
    mod_ids = frozenset(requested_mods & arch.compatible_modifiers)

    if intensity_mode == "sweep":
        if count == 1:
            intensities = [0.5]
        else:
            intensities = [round(i / (count - 1), 4) for i in range(count)]
    else:
        intensities = [intensity] * count

    cue_intro_stage = _infer_cue_intro_stage(arch)
    linked_specs = sorted(
        (reg.get_topic_spec(tid) for tid in arch.topics if reg.has_topic_spec(tid)),
        key=lambda s: (s.learner_stage, s.type_id),
    )

    gen_cfg = {
        "only_x": only_x,
        "_prompt_branching_factor": branching_factor,
    }
    questions_out: list[dict[str, Any]] = []
    for idx, item_intensity in enumerate(intensities):
        item_seed = base_seed + idx * 1009
        inst = arch.generator_fn(item_intensity, mod_ids, random.Random(item_seed), gen_cfg)

        adj_graph = adjust_graph_for_branching(
            inst.graph,
            branching_factor,
            cue_intro_stage,
            scoring_constants["beta_r"],
        )
        stage_scores = {
            str(stage): score_challenge_graph(
                adj_graph,
                learner_stage=stage,
                gamma=scoring_constants["gamma"],
                decay_lambda=scoring_constants["decay_lambda"],
                delta_min=scoring_constants["delta_min"],
            ).to_dict()
            for stage in range(1, 8)
        }

        topic_classifications = [
            classify_instance_with_reasons(
                inst,
                spec,
                gamma=scoring_constants["gamma"],
                decay_lambda=scoring_constants["decay_lambda"],
                delta_min=scoring_constants["delta_min"],
                beta_r=scoring_constants["beta_r"],
                cue_intro_stage=cue_intro_stage,
            )
            for spec in linked_specs
        ]

        questions_out.append({
            "index": idx,
            "intensity": round(float(item_intensity), 4),
            "seed": item_seed,
            "prompt_latex": inst.prompt_latex,
            "prompt_text": inst.prompt_text,
            "answer_latex": inst.answer_latex,
            "modifiers": sorted(inst.modifiers),
            "sub_form": inst.sub_form,
            "context_id": inst.context_id,
            "knobs": _json_safe(inst.knobs),
            "extra_metadata": _json_safe(inst.extra_metadata),
            "graph": _serialize_graph(inst.graph),
            "standalone_stage": inst.graph.standalone_stage,
            "cue_intro_stage": cue_intro_stage,
            "stage_scores": stage_scores,
            "topic_classifications": topic_classifications,
        })

    profile = _serialize_cached_profile(arch) if include_profile else None

    return _json_response(
        200,
        {
            "archetype_id": arch.archetype_id,
            "seed": base_seed,
            "intensity": intensity,
            "intensity_mode": intensity_mode,
            "modifiers": sorted(mod_ids),
            "prompt_branching_factor": branching_factor,
            "only_x": only_x,
            "scoring_constants": scoring_constants,
            "cue_intro_stage": cue_intro_stage,
            "questions": questions_out,
            "profile": profile,
        },
    )
