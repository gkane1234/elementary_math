"""Multi-resolution Archetype & Curriculum DAG builder, validator, and JSON exporter.

Unifies the Challenge-Graph v2 ``QuestionArchetype`` graph (``prereq_archetypes``,
``coreq_archetypes``, and derived ``postreq_archetypes``) with the curated textbook
section/unit prerequisite DAG under ``scripts/example_mining/prerequisites/``.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any

from .primitives import SKILL_CATALOG, get_skill_stage, infer_learner_stage_from_type_id
from .roadmap import CANONICAL_DOMAINS, classify_topic_domain
from .schema import GLOBAL_ARCHETYPE_REGISTRY, ArchetypeRegistry, QuestionArchetype

ROOT = Path(__file__).resolve().parents[2]
PREREQUISITES_DIR: Path = ROOT / "scripts" / "example_mining" / "prerequisites"
ARCHETYPE_GRAPH_PATH: Path = Path(__file__).resolve().parent / "archetype_graph.json"

# Explicit curriculum entry points allowed to have empty prereq_archetypes.
DEFAULT_ROOT_ARCHETYPES: frozenset[str] = frozenset({
    "whole_word_and_standard_form",
    "numline_read_and_locate_points",
})

_OPENSTAX_SEC_RE = re.compile(r"^([a-z0-9-]+):c(\d+)s(\d+)$")
_OPENSTAX_REF_RE = re.compile(r"^([a-z0-9-]+):(\d+)-(\d+)$")
_ITEM_REF_RE = re.compile(r"^[a-z0-9-]+:\d+-\d+:.+$")

_BOOK_STAGE: dict[str, int] = {
    "foundations_math": 1,
    "grade_6_math": 2,
    "prealgebra-2e": 3,
    "elementary-algebra-2e": 4,
    "geometry": 5,
    "intermediate-algebra-2e": 5,
    "precalculus-2e": 6,
    "calculus-volume-1": 7,
    "calculus-volume-2": 7,
    "calculus-volume-3": 7,
}

_BOOK_COURSE: dict[str, str] = {
    "foundations_math": "Foundations",
    "grade_6_math": "Grade 6",
    "prealgebra-2e": "Pre-Algebra",
    "elementary-algebra-2e": "Algebra 1",
    "geometry": "Geometry",
    "intermediate-algebra-2e": "Algebra 2",
    "precalculus-2e": "Precalculus",
    "calculus-volume-1": "Calculus I",
    "calculus-volume-2": "Calculus II",
    "calculus-volume-3": "Calculus III",
}

_BOOK_CHAPTER_DOMAIN: dict[tuple[str, int], str] = {
    ("prealgebra-2e", 1): "arithmetic_and_expressions",
    ("prealgebra-2e", 2): "arithmetic_and_expressions",
    ("prealgebra-2e", 3): "arithmetic_and_expressions",
    ("prealgebra-2e", 4): "fractions_decimals_percents",
    ("prealgebra-2e", 5): "fractions_decimals_percents",
    ("prealgebra-2e", 6): "ratios_proportions_rates",
    ("prealgebra-2e", 7): "arithmetic_and_expressions",
    ("prealgebra-2e", 8): "linear_equations_inequalities",
    ("prealgebra-2e", 9): "geometry",
    ("prealgebra-2e", 10): "polynomials_and_rationals",
    ("prealgebra-2e", 11): "linear_functions_graphing",
    ("elementary-algebra-2e", 1): "arithmetic_and_expressions",
    ("elementary-algebra-2e", 2): "linear_equations_inequalities",
    ("elementary-algebra-2e", 3): "linear_equations_inequalities",
    ("elementary-algebra-2e", 4): "linear_functions_graphing",
    ("elementary-algebra-2e", 5): "systems_and_matrices",
    ("elementary-algebra-2e", 6): "polynomials_and_rationals",
    ("elementary-algebra-2e", 7): "factoring",
    ("elementary-algebra-2e", 8): "polynomials_and_rationals",
    ("elementary-algebra-2e", 9): "exponents_and_radicals",
    ("elementary-algebra-2e", 10): "quadratics_and_complex",
    ("intermediate-algebra-2e", 1): "arithmetic_and_expressions",
    ("intermediate-algebra-2e", 2): "linear_equations_inequalities",
    ("intermediate-algebra-2e", 3): "functions_and_conics",
    ("intermediate-algebra-2e", 4): "systems_and_matrices",
    ("intermediate-algebra-2e", 5): "polynomials_and_rationals",
    ("intermediate-algebra-2e", 6): "factoring",
    ("intermediate-algebra-2e", 7): "polynomials_and_rationals",
    ("intermediate-algebra-2e", 8): "exponents_and_radicals",
    ("intermediate-algebra-2e", 9): "quadratics_and_complex",
    ("intermediate-algebra-2e", 10): "exponentials_logs_sequences",
    ("intermediate-algebra-2e", 11): "functions_and_conics",
    ("intermediate-algebra-2e", 12): "exponentials_logs_sequences",
    ("precalculus-2e", 1): "functions_and_conics",
    ("precalculus-2e", 2): "linear_functions_graphing",
    ("precalculus-2e", 3): "polynomials_and_rationals",
    ("precalculus-2e", 4): "exponentials_logs_sequences",
    ("precalculus-2e", 5): "trigonometry_and_vectors",
    ("precalculus-2e", 6): "trigonometry_and_vectors",
    ("precalculus-2e", 7): "trigonometry_and_vectors",
    ("precalculus-2e", 8): "trigonometry_and_vectors",
    ("precalculus-2e", 9): "systems_and_matrices",
    ("precalculus-2e", 10): "functions_and_conics",
    ("precalculus-2e", 11): "exponentials_logs_sequences",
    ("precalculus-2e", 12): "calculus",
    ("calculus-volume-1", 1): "functions_and_conics",
    ("calculus-volume-1", 2): "calculus",
    ("calculus-volume-1", 3): "calculus",
    ("calculus-volume-1", 4): "calculus",
    ("calculus-volume-1", 5): "calculus",
    ("calculus-volume-1", 6): "calculus",
    ("calculus-volume-2", 1): "calculus",
    ("calculus-volume-2", 2): "calculus",
    ("calculus-volume-2", 3): "calculus",
    ("calculus-volume-2", 4): "calculus",
    ("calculus-volume-2", 5): "exponentials_logs_sequences",
    ("calculus-volume-2", 6): "exponentials_logs_sequences",
    ("calculus-volume-2", 7): "trigonometry_and_vectors",
    ("calculus-volume-3", 1): "trigonometry_and_vectors",
    ("calculus-volume-3", 2): "trigonometry_and_vectors",
    ("calculus-volume-3", 3): "calculus",
    ("calculus-volume-3", 4): "calculus",
    ("calculus-volume-3", 5): "calculus",
    ("calculus-volume-3", 6): "calculus",
    ("calculus-volume-3", 7): "calculus",
}

_UNIT_DOMAIN: dict[str, str] = {
    "foundations_math:whole_numbers": "arithmetic_and_expressions",
    "foundations_math:addition_subtraction_multiplication_division": "arithmetic_and_expressions",
    "foundations_math:number_line": "arithmetic_and_expressions",
    "foundations_math:fractions_meaning": "fractions_decimals_percents",
    "foundations_math:equivalent_fractions": "fractions_decimals_percents",
    "foundations_math:fraction_operations": "fractions_decimals_percents",
    "foundations_math:decimal_place_value": "fractions_decimals_percents",
    "grade_6_math:ratios": "ratios_proportions_rates",
    "grade_6_math:rates": "ratios_proportions_rates",
    "grade_6_math:dividing_fractions": "fractions_decimals_percents",
    "grade_6_math:decimal_arithmetic": "fractions_decimals_percents",
    "grade_6_math:percents": "fractions_decimals_percents",
    "grade_6_math:common_factors_and_common_multiples": "number_theory",
    "grade_6_math:negative_numbers_and_absolute_value": "arithmetic_and_expressions",
    "grade_6_math:coordinate_plane": "linear_functions_graphing",
    "grade_6_math:numeric_expressions_exponents_and_order_of_operations": "arithmetic_and_expressions",
    "grade_6_math:variables_and_algebraic_expressions": "arithmetic_and_expressions",
    "grade_6_math:equations": "linear_equations_inequalities",
    "grade_6_math:inequalities": "linear_equations_inequalities",
    "grade_6_math:polygons": "geometry",
    "grade_6_math:polyhedra": "geometry",
    "grade_6_math:data_sets_and_distributions": "probability_combinatorics_stats",
    "geometry:review_of_algebra": "linear_equations_inequalities",
    "geometry:basics_of_geometry": "geometry",
    "geometry:parallel_lines_and_the_coordinate_plane": "geometry",
    "geometry:congruent_triangles": "geometry",
    "geometry:properties_of_triangles": "geometry",
    "geometry:quadrilaterals_and_polygons": "geometry",
    "geometry:similarity": "geometry",
    "geometry:right_triangles": "geometry",
    "geometry:trigonometry": "trigonometry_and_vectors",
    "geometry:surface_area_and_volume": "geometry",
    "geometry:circles": "geometry",
    "geometry:transformations": "geometry",
    "geometry:constructions": "geometry",
    "geometry:probability_and_statistics": "probability_combinatorics_stats",
}


def normalize_section_id_to_ref(section_id: str) -> str | None:
    """Convert ``book:c{ch}s{sec}`` to ``book:{ch}-{sec}`` (None for non-OpenStax units)."""
    m = _OPENSTAX_SEC_RE.match(section_id)
    if not m:
        return None
    return f"{m.group(1)}:{int(m.group(2))}-{int(m.group(3))}"


def normalize_section_ref_to_id(section_ref: str) -> str | None:
    """Convert ``book:{ch}-{sec}`` to ``book:c{ch}s{sec}`` (None if not OpenStax ``ch-sec``)."""
    m = _OPENSTAX_REF_RE.match(section_ref)
    if not m:
        return None
    return f"{m.group(1)}:c{int(m.group(2))}s{int(m.group(3))}"


def _section_label(node_id: str) -> str:
    m = _OPENSTAX_SEC_RE.match(node_id)
    if m:
        book = m.group(1).replace("-2e", "").replace("-", " ").title()
        return f"{book} {int(m.group(2))}.{int(m.group(3))}"
    if ":" in node_id:
        _book, slug = node_id.split(":", 1)
        return slug.replace("_", " ").strip().title()
    return node_id


def _load_curated_prereqs(
    prereq_dir: Path = PREREQUISITES_DIR,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Load section DAG entries and topic_leaves overrides without external deps."""
    section_entries: dict[str, dict[str, Any]] = {}
    topic_leaves: dict[str, dict[str, Any]] = {}
    if not prereq_dir.is_dir():
        return section_entries, topic_leaves
    for path in sorted(prereq_dir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            continue
        if path.name == "topic_leaves.json":
            for tid, payload in raw.items():
                if tid.startswith("_") or not isinstance(payload, dict):
                    continue
                topic_leaves[tid] = {
                    "requires": [str(r) for r in payload.get("requires", ())],
                    "reason": str(payload.get("reason") or ""),
                }
            continue
        for sec_id, payload in raw.items():
            if sec_id.startswith("_") or not isinstance(payload, dict):
                continue
            section_entries[sec_id] = {
                "requires": [str(r) for r in payload.get("requires", ())],
                "reason": str(payload.get("reason") or ""),
            }
    return section_entries, topic_leaves


def _infer_stage_span(arch: QuestionArchetype, registry: ArchetypeRegistry) -> tuple[int, int]:
    stages: list[int] = []
    for tid in arch.topics:
        if registry.has_topic_spec(tid):
            stages.append(registry.get_topic_spec(tid).learner_stage)
        else:
            stages.append(infer_learner_stage_from_type_id(tid))
    skill_stages = [get_skill_stage(s, 1) for s in arch.required_skills]
    skill_stage = max(skill_stages) if skill_stages else 1
    if not stages:
        return skill_stage, skill_stage
    return min(min(stages), skill_stage), max(stages)


def _infer_topic_course_label(type_id: str, stage: int) -> str:
    if type_id.startswith("g6_"):
        return "Grade 6"
    if type_id.startswith("pa_"):
        return "Pre-Algebra"
    if type_id.startswith("geo_"):
        return "Geometry"
    if type_id.startswith("a2_"):
        return "Algebra 2"
    if type_id.startswith("pc_"):
        return "Precalculus"
    if type_id.startswith("calc_"):
        return "Calculus"
    return {
        1: "Foundations",
        2: "Grade 6",
        3: "Pre-Algebra",
        4: "Algebra 1",
        5: "Algebra 2",
        6: "Precalculus",
        7: "Calculus",
    }.get(stage, "Algebra 1")


def _find_cycle(adj: Mapping[str, Sequence[str]]) -> list[str] | None:
    """Return a concrete directed cycle path if ``adj`` has a cycle, else None."""
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []

    def dfs(node: str) -> list[str] | None:
        state[node] = 1
        stack.append(node)
        for nxt in adj.get(node, ()):
            st = state.get(nxt, 0)
            if st == 1:
                idx = stack.index(nxt)
                return stack[idx:] + [nxt]
            if st == 0:
                found = dfs(nxt)
                if found:
                    return found
        stack.pop()
        state[node] = 2
        return None

    for n in sorted(adj.keys()):
        if state.get(n, 0) == 0:
            found = dfs(n)
            if found:
                return found
    return None


def _compute_topo_layers(
    node_ids: Sequence[str],
    prereqs: Mapping[str, Sequence[str]],
) -> dict[str, int]:
    """Longest-path topological layer (0 for roots) for a DAG."""
    id_set = set(node_ids)
    indeg: dict[str, int] = {nid: 0 for nid in node_ids}
    children: dict[str, list[str]] = defaultdict(list)
    for v in node_ids:
        for u in prereqs.get(v, ()):
            if u in id_set and u != v:
                children[u].append(v)
                indeg[v] += 1
    q: deque[str] = deque(sorted(nid for nid, d in indeg.items() if d == 0))
    layers: dict[str, int] = {nid: 0 for nid in node_ids}
    while q:
        u = q.popleft()
        for v in sorted(children.get(u, ())):
            if layers[u] + 1 > layers[v]:
                layers[v] = layers[u] + 1
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    return layers


def _compute_ancestors(
    node_ids: Sequence[str],
    prereqs: Mapping[str, Sequence[str]],
) -> dict[str, set[str]]:
    memo: dict[str, set[str]] = {}
    visiting: set[str] = set()

    def anc(nid: str) -> set[str]:
        if nid in memo:
            return memo[nid]
        if nid in visiting:
            return set()
        visiting.add(nid)
        out: set[str] = set()
        for u in prereqs.get(nid, ()):
            out.add(u)
            out.update(anc(u))
        visiting.discard(nid)
        memo[nid] = out
        return out

    for nid in node_ids:
        anc(nid)
    return memo


def _section_to_domain(sec_id: str, sec_archs: Sequence[QuestionArchetype]) -> str | None:
    if sec_archs:
        counts: dict[str, int] = defaultdict(int)
        for a in sec_archs:
            counts[a.domain] += 1
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    if sec_id in _UNIT_DOMAIN:
        return _UNIT_DOMAIN[sec_id]
    m = _OPENSTAX_SEC_RE.match(sec_id)
    if m:
        return _BOOK_CHAPTER_DOMAIN.get((m.group(1), int(m.group(2))))
    return None


@dataclass
class BlueprintAuditResult:
    passed: bool
    archetype_count: int
    live_count: int
    spec_count: int
    prereq_edge_count: int
    coreq_edge_count: int
    domains_checked: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def audit_blueprint_dag(
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    domains: Sequence[str] | None = None,
    root_archetypes: Iterable[str] = DEFAULT_ROOT_ARCHETYPES,
    check_exemplars: bool = True,
) -> BlueprintAuditResult:
    """Validate blueprint metadata, source_refs, and global prereq/coreq DAG invariants."""
    from .catalog import load_source_exemplars

    errors: list[str] = []
    all_archs = {a.archetype_id: a for a in registry.all_archetypes()}
    if domains is not None:
        dom_set = set(domains)
        checked_archs = [a for a in all_archs.values() if a.domain in dom_set]
        domains_checked = list(domains)
    else:
        checked_archs = list(all_archs.values())
        domains_checked = registry.all_domains()

    checked_archs.sort(key=lambda a: (a.domain, a.archetype_id))
    root_set = frozenset(root_archetypes)
    exemplars = load_source_exemplars() if check_exemplars else {}

    # 1. Per-archetype metadata & source_ref validation
    for arch in checked_archs:
        aid = arch.archetype_id
        if not str(arch.title or "").strip():
            errors.append(f"{aid}: empty title")
        if not str(arch.solving_strategy or "").strip():
            errors.append(f"{aid}: empty solving_strategy")
        if not str(arch.disjointness_rule or "").strip():
            errors.append(f"{aid}: empty disjointness_rule")
        if not arch.required_skills:
            errors.append(f"{aid}: empty required_skills")
        else:
            bad_skills = sorted(s for s in arch.required_skills if s not in SKILL_CATALOG)
            if bad_skills:
                errors.append(f"{aid}: unregistered required_skills: {bad_skills}")
        for mid in sorted(arch.compatible_modifiers):
            if mid not in registry._modifiers:
                errors.append(f"{aid}: unregistered compatible modifier {mid!r}")
        if not arch.topics:
            errors.append(f"{aid}: empty topics")
        if not arch.source_refs:
            errors.append(f"{aid}: empty source_refs")
        else:
            pack = registry._domain_packs.get(arch.domain)
            mined = set(pack.mined_sections) if pack is not None else set()
            for ref in arch.source_refs:
                is_ccss = ref.startswith("CCSS:")
                if not is_ccss:
                    if not _ITEM_REF_RE.match(ref):
                        errors.append(f"{aid}: malformed source_ref {ref!r}")
                    else:
                        book, ch_sec, _item = ref.split(":", 2)
                        sec_ref = f"{book}:{ch_sec}"
                        if mined and sec_ref not in mined:
                            errors.append(f"{aid}: source_ref {ref!r} not in {arch.domain}.mined_sections")
                if check_exemplars:
                    ex = exemplars.get(ref)
                    if ex is None:
                        errors.append(f"{aid}: missing source_exemplars.json entry for {ref!r}")
                    else:
                        if not ex.citation.strip() or not ex.prompt_markdown.strip():
                            errors.append(f"{aid}: empty citation/prompt_markdown for {ref!r}")
                        if r"\$" in ex.prompt_markdown:
                            errors.append(f"{aid}: escaped dollar in source exemplar {ref!r}")
                        for tok in (r"\left(\right.", r"\left.\right)", r"\left]\right.", r"\left)\right."):
                            if tok in ex.prompt_markdown:
                                errors.append(f"{aid}: broken fence {tok!r} in source exemplar {ref!r}")

        # 2. Direct prereq / coreq field integrity
        prereq_set = set(arch.prereq_archetypes)
        coreq_set = set(arch.coreq_archetypes)
        if aid in prereq_set:
            errors.append(f"{aid}: self-loop in prereq_archetypes")
        if aid in coreq_set:
            errors.append(f"{aid}: self-loop in coreq_archetypes")
        overlap = sorted(prereq_set & coreq_set)
        if overlap:
            errors.append(f"{aid}: archetypes in both prereq and coreq: {overlap}")
        missing_pre = sorted(p for p in prereq_set if p not in all_archs)
        if missing_pre:
            errors.append(f"{aid}: unknown prereq_archetypes: {missing_pre}")
        missing_co = sorted(c for c in coreq_set if c not in all_archs)
        if missing_co:
            errors.append(f"{aid}: unknown coreq_archetypes: {missing_co}")

        min_stage, _max_stage = _infer_stage_span(arch, registry)
        if min_stage > 1 and aid not in root_set and not arch.prereq_archetypes:
            errors.append(f"{aid}: orphan non-root archetype (min_stage={min_stage}) has no prereq_archetypes")

    # 3. Modifier prereq_archetypes validation
    for mod in registry.all_modifiers():
        for pid in mod.prereq_archetypes:
            if pid not in all_archs:
                errors.append(f"modifier {mod.modifier_id!r}: unknown prereq_archetype {pid!r}")

    # 4. Global acyclicity (prereq edges: u -> v where u in v.prereq_archetypes)
    all_ids = sorted(all_archs.keys())
    children_adj: dict[str, list[str]] = {aid: [] for aid in all_ids}
    prereq_map: dict[str, list[str]] = {aid: [] for aid in all_ids}
    prereq_edge_count = 0
    for aid, arch in sorted(all_archs.items()):
        for pid in arch.prereq_archetypes:
            if pid in all_archs and pid != aid:
                children_adj[pid].append(aid)
                prereq_map[aid].append(pid)
                prereq_edge_count += 1
    for pid in children_adj:
        children_adj[pid].sort()

    cycle = _find_cycle(children_adj)
    if cycle is not None:
        errors.append(f"prereq DAG cycle detected: {' -> '.join(cycle)}")

    # 5. Stage monotonicity & coreq/ancestry conflict checks
    ancestors = _compute_ancestors(all_ids, prereq_map)
    coreq_pairs: set[tuple[str, str]] = set()
    for aid, arch in all_archs.items():
        _a_min, a_max = _infer_stage_span(arch, registry)
        for pid in arch.prereq_archetypes:
            if pid not in all_archs or pid == aid:
                continue
            p_min, _p_max = _infer_stage_span(all_archs[pid], registry)
            if domains is None or arch.domain in domains or all_archs[pid].domain in domains:
                if p_min > a_max:
                    errors.append(
                        f"stage inversion: {pid} (min_stage={p_min}) -> {aid} (max_stage={a_max})"
                    )
        for cid in arch.coreq_archetypes:
            if cid in all_archs and cid != aid:
                pair = (aid, cid) if aid < cid else (cid, aid)
                coreq_pairs.add(pair)

    for u, v in sorted(coreq_pairs):
        if u in ancestors.get(v, set()) or v in ancestors.get(u, set()):
            if domains is None or all_archs[u].domain in domains or all_archs[v].domain in domains:
                errors.append(f"coreq/prereq conflict: {u} <-> {v} also has directed prereq ancestry")

    live_count = sum(1 for a in checked_archs if a.is_live)
    spec_count = len(checked_archs) - live_count
    return BlueprintAuditResult(
        passed=len(errors) == 0,
        archetype_count=len(checked_archs),
        live_count=live_count,
        spec_count=spec_count,
        prereq_edge_count=prereq_edge_count,
        coreq_edge_count=len(coreq_pairs),
        domains_checked=domains_checked,
        errors=errors,
    )


def build_multi_resolution_dag(
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    all_catalog_type_ids: Iterable[str] | None = None,
    prereq_dir: Path = PREREQUISITES_DIR,
) -> dict[str, Any]:
    """Build the 4-view DAG payload (archetype, topic, domain, section) with edge->archetype links."""
    section_entries, topic_leaves = _load_curated_prereqs(prereq_dir)
    all_archs = {a.archetype_id: a for a in sorted(registry.all_archetypes(), key=lambda x: (x.domain, x.archetype_id))}
    all_ids = sorted(all_archs.keys())

    # Symmetric coreqs and inverted postreqs
    coreqs_by_arch: dict[str, set[str]] = {aid: set() for aid in all_ids}
    postreqs_by_arch: dict[str, list[str]] = {aid: [] for aid in all_ids}
    prereq_map: dict[str, list[str]] = {aid: [] for aid in all_ids}
    coreq_pairs: set[tuple[str, str]] = set()
    mods_by_prereq: dict[str, list[str]] = defaultdict(list)

    for mod in registry.all_modifiers():
        for pid in mod.prereq_archetypes:
            mods_by_prereq[pid].append(mod.modifier_id)

    for aid in all_ids:
        arch = all_archs[aid]
        for pid in arch.prereq_archetypes:
            if pid in all_archs and pid != aid:
                prereq_map[aid].append(pid)
                postreqs_by_arch[pid].append(aid)
        for cid in arch.coreq_archetypes:
            if cid in all_archs and cid != aid:
                coreqs_by_arch[aid].add(cid)
                coreqs_by_arch[cid].add(aid)
                coreq_pairs.add((aid, cid) if aid < cid else (cid, aid))

    for aid in all_ids:
        postreqs_by_arch[aid].sort()

    topo_layers = _compute_topo_layers(all_ids, prereq_map)
    ancestors = _compute_ancestors(all_ids, prereq_map)
    stage_spans = {aid: _infer_stage_span(all_archs[aid], registry) for aid in all_ids}

    # 1. Archetype-level DAG
    arch_nodes: list[dict[str, Any]] = []
    for aid in all_ids:
        arch = all_archs[aid]
        min_st, max_st = stage_spans[aid]
        arch_nodes.append({
            "id": aid,
            "title": arch.title,
            "domain": arch.domain,
            "status": arch.status,
            "min_stage": min_st,
            "max_stage": max_st,
            "topo_layer": topo_layers.get(aid, 0),
            "topics": sorted(arch.topics),
            "required_skills": sorted(arch.required_skills),
            "compatible_modifiers": sorted(arch.compatible_modifiers),
            "source_refs": list(arch.source_refs),
            "prereq_count": len(prereq_map[aid]),
            "coreq_count": len(coreqs_by_arch[aid]),
            "postreq_count": len(postreqs_by_arch[aid]),
        })

    arch_edges: list[dict[str, Any]] = []
    for v in all_ids:
        v_arch = all_archs[v]
        for u in prereq_map[v]:
            u_arch = all_archs[u]
            shared_skills = sorted(u_arch.required_skills & v_arch.required_skills)
            bridging_skills = shared_skills or sorted(u_arch.required_skills)
            bridging_mods = sorted(
                mid for mid in v_arch.compatible_modifiers if mid in mods_by_prereq.get(u, ())
            )
            arch_edges.append({
                "id": f"arch:pre:{u}->{v}",
                "source": u,
                "target": v,
                "kind": "prereq",
                "bridging_skills": bridging_skills,
                "bridging_modifiers": bridging_mods,
                "link_count": 1,
                "archetype_links": [{"source_id": u, "target_id": v, "relation": "prereq"}],
            })

    for u, v in sorted(coreq_pairs):
        u_arch = all_archs[u]
        v_arch = all_archs[v]
        shared_skills = sorted(u_arch.required_skills & v_arch.required_skills)
        arch_edges.append({
            "id": f"arch:co:{u}<->{v}",
            "source": u,
            "target": v,
            "kind": "coreq",
            "bridging_skills": shared_skills,
            "bridging_modifiers": [],
            "link_count": 1,
            "archetype_links": [{"source_id": u, "target_id": v, "relation": "coreq"}],
        })

    # 2. Topic-level DAG
    reg_topics = set(registry.all_topics())
    topic_ids = set(reg_topics)
    topic_ids.update(topic_leaves.keys())
    for info in topic_leaves.values():
        topic_ids.update(info["requires"])

    topic_archs: dict[str, list[str]] = defaultdict(list)
    for aid in all_ids:
        for tid in all_archs[aid].topics:
            topic_archs[tid].append(aid)

    def _topic_stage(tid: str) -> int:
        if registry.has_topic_spec(tid):
            return registry.get_topic_spec(tid).learner_stage
        return infer_learner_stage_from_type_id(tid)

    def _topic_status(tid: str) -> str:
        archs = [all_archs[a] for a in topic_archs.get(tid, ())]
        if not archs:
            return "unmigrated"
        if any(a.is_live for a in archs) and registry.has_topic_spec(tid):
            return "live"
        return "spec"

    topic_stages = {tid: _topic_stage(tid) for tid in topic_ids}
    topic_max_layer = {
        tid: max((topo_layers.get(a, 0) for a in topic_archs.get(tid, ())), default=0)
        for tid in topic_ids
    }
    topic_domains = {
        tid: (
            all_archs[topic_archs[tid][0]].domain
            if topic_archs.get(tid)
            else classify_topic_domain(tid, registry=registry)
        )
        for tid in topic_ids
    }

    topic_nodes: list[dict[str, Any]] = []
    for tid in sorted(topic_ids):
        st = topic_stages[tid]
        topic_nodes.append({
            "id": tid,
            "title": tid.replace("_", " ").strip().title(),
            "course": _infer_topic_course_label(tid, st),
            "domain": topic_domains[tid],
            "stage": st,
            "status": _topic_status(tid),
            "archetype_ids": sorted(topic_archs.get(tid, ())),
            "archetype_count": len(topic_archs.get(tid, ())),
        })

    topic_edge_links: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    topic_edge_seen: dict[tuple[str, str, str], set[tuple[str, str, str]]] = defaultdict(set)
    topic_edge_reasons: dict[tuple[str, str, str], str] = {}

    def _add_topic_link(u: str, v: str, kind: str, src_a: str, dst_a: str, relation: str, reason: str = "") -> None:
        if u == v or u not in topic_ids or v not in topic_ids:
            return
        if kind == "coreq" and u > v:
            u, v = v, u
            src_a, dst_a = dst_a, src_a
        key = (u, v, kind)
        sig = (src_a, dst_a, relation)
        if sig not in topic_edge_seen[key]:
            topic_edge_seen[key].add(sig)
            topic_edge_links[key].append({"source_id": src_a, "target_id": dst_a, "relation": relation})
        if reason and key not in topic_edge_reasons:
            topic_edge_reasons[key] = reason

    # 2a. Induced from cross-archetype prereqs
    for v_aid in all_ids:
        for u_aid in prereq_map[v_aid]:
            for t_u in all_archs[u_aid].topics:
                for t_v in all_archs[v_aid].topics:
                    if t_u == t_v:
                        continue
                    su, sv = topic_stages[t_u], topic_stages[t_v]
                    if su < sv:
                        _add_topic_link(t_u, t_v, "prereq", u_aid, v_aid, "prereq")
                    elif su == sv:
                        lu, lv = topic_max_layer[t_u], topic_max_layer[t_v]
                        if lu < lv:
                            _add_topic_link(t_u, t_v, "prereq", u_aid, v_aid, "prereq")
                        elif lu == lv:
                            _add_topic_link(t_u, t_v, "coreq", u_aid, v_aid, "coreq")

    # 2b. Induced from same-archetype cross-stage progression (consecutive stages only)
    for aid in all_ids:
        by_stage: dict[int, list[str]] = defaultdict(list)
        for tid in sorted(all_archs[aid].topics):
            by_stage[topic_stages[tid]].append(tid)
        ordered_stages = sorted(by_stage.keys())
        for idx in range(len(ordered_stages) - 1):
            st_a, st_b = ordered_stages[idx], ordered_stages[idx + 1]
            for t_u in by_stage[st_a]:
                for t_v in by_stage[st_b]:
                    _add_topic_link(t_u, t_v, "progression", aid, aid, "same_archetype_progression")

    # 2c. Explicit topic_leaves.json edges
    for dep_tid, info in sorted(topic_leaves.items()):
        for req_tid in info["requires"]:
            key = (req_tid, dep_tid, "prereq")
            if info["reason"]:
                topic_edge_reasons[key] = info["reason"]
            if key not in topic_edge_links:
                topic_edge_links[key] = []
            # Attach any archetype pairs if both topics are migrated
            for ua in topic_archs.get(req_tid, ()):
                for va in topic_archs.get(dep_tid, ()):
                    if ua in ancestors.get(va, set()) or ua == va:
                        _add_topic_link(req_tid, dep_tid, "prereq", ua, va, "prereq", info["reason"])

    topic_edges: list[dict[str, Any]] = []
    for (u, v, kind), links in sorted(topic_edge_links.items()):
        links_sorted = sorted(links, key=lambda x: (x["source_id"], x["target_id"], x["relation"]))
        sep = "<->" if kind == "coreq" else "->"
        topic_edges.append({
            "id": f"topic:{kind}:{u}{sep}{v}",
            "source": u,
            "target": v,
            "kind": kind,
            "reason": topic_edge_reasons.get((u, v, kind), ""),
            "link_count": len(links_sorted),
            "archetype_links": links_sorted,
        })

    # 3. Section / Textbook Unit DAG (enriched with archetype mappings)
    sec_to_archs: dict[str, list[str]] = defaultdict(list)
    for aid in all_ids:
        for ref in all_archs[aid].source_refs:
            if ref.startswith("CCSS:") or ":" not in ref:
                continue
            book, ch_sec, _item = ref.split(":", 2)
            sec_id = normalize_section_ref_to_id(f"{book}:{ch_sec}")
            if sec_id:
                if aid not in sec_to_archs[sec_id]:
                    sec_to_archs[sec_id].append(aid)

    all_sec_ids = set(section_entries.keys())
    for info in section_entries.values():
        all_sec_ids.update(info["requires"])
    all_sec_ids.update(sec_to_archs.keys())

    sec_domain_map: dict[str, str] = {}
    sec_nodes: list[dict[str, Any]] = []
    for sec_id in sorted(all_sec_ids):
        book = sec_id.split(":", 1)[0] if ":" in sec_id else sec_id
        archs_here = sorted(sec_to_archs.get(sec_id, ()))
        dom = _section_to_domain(sec_id, [all_archs[a] for a in archs_here]) or "arithmetic_and_expressions"
        sec_domain_map[sec_id] = dom
        sec_nodes.append({
            "id": sec_id,
            "title": _section_label(sec_id),
            "book": book,
            "course": _BOOK_COURSE.get(book, book),
            "section_ref": normalize_section_id_to_ref(sec_id) or "",
            "domain": dom,
            "stage": _BOOK_STAGE.get(book, 3),
            "archetype_ids": archs_here,
            "archetype_count": len(archs_here),
        })

    sec_edges: list[dict[str, Any]] = []
    dom_section_edge_counts: dict[tuple[str, str], int] = defaultdict(int)
    for dep_sec, info in sorted(section_entries.items()):
        dst_archs = sorted(sec_to_archs.get(dep_sec, ()))
        for req_sec in info["requires"]:
            if req_sec == dep_sec:
                continue
            src_archs = sorted(sec_to_archs.get(req_sec, ()))
            links: list[dict[str, str]] = []
            seen_sig: set[tuple[str, str, str]] = set()
            for ua in src_archs:
                for va in dst_archs:
                    if ua == va:
                        sig = (ua, va, "same_archetype_progression")
                        if sig not in seen_sig:
                            seen_sig.add(sig)
                            links.append({"source_id": ua, "target_id": va, "relation": "same_archetype_progression"})
                    elif ua in prereq_map.get(va, ()) or ua in ancestors.get(va, set()):
                        rel = "prereq" if ua in prereq_map.get(va, ()) else "transitive_prereq"
                        sig = (ua, va, rel)
                        if sig not in seen_sig:
                            seen_sig.add(sig)
                            links.append({"source_id": ua, "target_id": va, "relation": rel})
            links.sort(key=lambda x: (x["relation"] != "prereq", x["source_id"], x["target_id"]))
            sec_edges.append({
                "id": f"sec:{req_sec}->{dep_sec}",
                "source": req_sec,
                "target": dep_sec,
                "kind": "prereq",
                "reason": info["reason"],
                "source_archetype_ids": src_archs,
                "target_archetype_ids": dst_archs,
                "link_count": len(links),
                "archetype_links": links,
            })
            du = sec_domain_map.get(req_sec, "")
            dv = sec_domain_map.get(dep_sec, "")
            if du and dv and du != dv:
                dom_section_edge_counts[(du, dv)] += 1

    # 4. Domain Overview DAG (all 17 canonical domains)
    cat_totals: dict[str, int] = defaultdict(int)
    cat_migrated: dict[str, int] = defaultdict(int)
    if all_catalog_type_ids is not None:
        for tid in sorted(all_catalog_type_ids):
            dom = classify_topic_domain(tid, registry=registry)
            cat_totals[dom] += 1
            if tid in reg_topics:
                cat_migrated[dom] += 1

    dom_nodes: list[dict[str, Any]] = []
    for order_idx, (dom_id, dom_title) in enumerate(CANONICAL_DOMAINS):
        dom_archs = [all_archs[a] for a in all_ids if all_archs[a].domain == dom_id]
        live_n = sum(1 for a in dom_archs if a.is_live)
        spec_n = len(dom_archs) - live_n
        dom_nodes.append({
            "id": dom_id,
            "title": dom_title,
            "order_index": order_idx,
            "archetype_count": len(dom_archs),
            "live_archetype_count": live_n,
            "spec_archetype_count": spec_n,
            "migrated_topics": cat_migrated.get(dom_id, 0),
            "total_topics": cat_totals.get(dom_id, 0),
            "status": (
                "live" if dom_archs and spec_n == 0 else ("spec" if dom_archs else "unmigrated")
            ),
            "min_stage": min((stage_spans[a.archetype_id][0] for a in dom_archs), default=max(1, min(7, 1 + order_idx // 3))),
            "archetype_ids": [a.archetype_id for a in dom_archs],
        })

    dom_arch_links: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for v in all_ids:
        dv = all_archs[v].domain
        for u in prereq_map[v]:
            du = all_archs[u].domain
            if du != dv:
                dom_arch_links[(du, dv, "prereq")].append({
                    "source_id": u,
                    "target_id": v,
                    "relation": "prereq",
                })
    for u, v in sorted(coreq_pairs):
        du, dv = all_archs[u].domain, all_archs[v].domain
        if du != dv:
            key_u, key_v, src_a, dst_a = (du, dv, u, v) if du < dv else (dv, du, v, u)
            dom_arch_links[(key_u, key_v, "coreq")].append({
                "source_id": src_a,
                "target_id": dst_a,
                "relation": "coreq",
            })

    dom_edges: list[dict[str, Any]] = []
    emitted_dom_pairs: set[tuple[str, str]] = set()
    for (du, dv, kind), links in sorted(dom_arch_links.items()):
        links_sorted = sorted(links, key=lambda x: (x["source_id"], x["target_id"]))
        sec_n = dom_section_edge_counts.get((du, dv), 0) if kind == "prereq" else 0
        sep = "<->" if kind == "coreq" else "->"
        dom_edges.append({
            "id": f"dom:{kind}:{du}{sep}{dv}",
            "source": du,
            "target": dv,
            "kind": kind,
            "section_links_count": sec_n,
            "link_count": len(links_sorted),
            "archetype_links": links_sorted,
        })
        if kind == "prereq":
            emitted_dom_pairs.add((du, dv))

    # Add curated section-level cross-domain skeleton edges for unmigrated domains
    for (du, dv), sec_n in sorted(dom_section_edge_counts.items()):
        if (du, dv) not in emitted_dom_pairs:
            dom_edges.append({
                "id": f"dom:prereq:{du}->{dv}",
                "source": du,
                "target": dv,
                "kind": "prereq",
                "section_links_count": sec_n,
                "link_count": 0,
                "archetype_links": [],
            })

    return {
        "version": 1,
        "summary": {
            "archetypes": len(arch_nodes),
            "live_archetypes": sum(1 for n in arch_nodes if n["status"] == "live"),
            "spec_archetypes": sum(1 for n in arch_nodes if n["status"] == "spec"),
            "archetype_prereq_edges": sum(1 for e in arch_edges if e["kind"] == "prereq"),
            "archetype_coreq_edges": sum(1 for e in arch_edges if e["kind"] == "coreq"),
            "topics": len(topic_nodes),
            "topic_edges": len(topic_edges),
            "domains": len(dom_nodes),
            "domain_edges": len(dom_edges),
            "sections": len(sec_nodes),
            "section_edges": len(sec_edges),
        },
        "postreqs_by_archetype": postreqs_by_arch,
        "coreqs_by_archetype": {aid: sorted(s) for aid, s in sorted(coreqs_by_arch.items())},
        "archetype_graph": {"nodes": arch_nodes, "edges": arch_edges},
        "topic_graph": {"nodes": topic_nodes, "edges": topic_edges},
        "domain_graph": {"nodes": dom_nodes, "edges": dom_edges},
        "section_graph": {"nodes": sec_nodes, "edges": sec_edges},
    }


def write_archetype_graph_json(
    path: Path = ARCHETYPE_GRAPH_PATH,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    all_catalog_type_ids: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Export the deterministic multi-resolution DAG JSON artifact to disk."""
    payload = build_multi_resolution_dag(
        registry=registry,
        all_catalog_type_ids=all_catalog_type_ids,
    )
    path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return payload
