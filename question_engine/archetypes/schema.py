"""Question-as-Unit unified Challenge-Graph schema and 5-region topic dispatcher.

Architecture overview
---------------------
Instead of fitting every topic onto an artificial ``0..25`` ruler, every
generated :class:`QuestionInstance` emits a **course-agnostic, step-local
cognitive trace** (:class:`ChallengeGraph`) composed of:

- **Nodes** ``v in V`` with ``kind in {"concept", "recognition", "trap", "computation"}``,
  intrinsic weight ``x_v > 0``, curriculum introduction stage ``tau_v in {1..7}``,
  and ``step_index >= 0``.
- **Sparse edges** ``(u, v, rho_uv) in E`` capturing element interactivity:
  - ``RHO_SIMULTANEOUS = 1.00`` for elements co-active in working memory within
    the *same* step (including operations and the concept/trap governing that step).
  - ``RHO_SEQUENTIAL = 0.35`` for the single carry-over link across written steps
    ``t -> t + 1`` (externalizing completed steps onto paper: zero long-range edges
    from step ``t + 1`` operations back to completed earlier concepts).

Evaluated at learner stage ``l`` (defaulting to ``max(tau_v)`` for a standalone
intrinsic score), every node compresses via expertise/chunking decay:

    x_tilde_v(l) = max(delta_min, lambda ** max(0, l - tau_v)) * x_v

and the **single unified, unbounded** difficulty score is:

    S(q; l) = sum_{v in V} x_tilde_v(l)
              + gamma * sum_{(u, v, rho) in E} rho * x_tilde_u(l) * x_tilde_v(l)

Topics (:class:`TopicSpec`) never rescale or distort ``S(q; l)``. Instead, each
topic declares:
1. Its ``learner_stage`` ``l`` and ``prompt_branching_factor`` ``B`` (driving
   cue-opacity recognition load ``beta_r * ln(B)`` on mixed prompts).
2. Hard eligibility exclusions (``excluded_skills``, ``excluded_modifiers``,
   ``max_computation``, ``max_concept``, ``max_peak_step``).
3. Four raw-``S`` cutoffs ``(c1 < c2 < c3 < c4)`` partitioning valid questions into
   five regions: ``too_easy | easy | medium | hard | too_hard``, with optional
   per-``(topic, archetype)`` overrides (:class:`ArchetypeTopicRule`).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import math
import random
from typing import Any, Literal

from question_engine.core.models import Question
from question_engine.frameworks.form_selector import resolve_rng

# ---------------------------------------------------------------------------
# Global Cognitive-Load Constants (fixed globally, never tuned per topic)
# ---------------------------------------------------------------------------

CHUNKING_DECAY_LAMBDA: float = 0.65
CHUNKING_FLOOR_DELTA_MIN: float = 0.15
COUPLING_GAMMA: float = 0.06
CUE_ENTROPY_BETA_R: float = 2.50
RHO_SEQUENTIAL: float = 0.35
RHO_SIMULTANEOUS: float = 1.00

NodeKind = Literal["concept", "recognition", "trap", "computation"]
DifficultyRegion = Literal["excluded", "too_easy", "easy", "medium", "hard", "too_hard"]
ActiveRegion = Literal["easy", "medium", "hard"]
ACTIVE_REGIONS: tuple[ActiveRegion, ...] = ("easy", "medium", "hard")

STAGE_LABELS: dict[int, str] = {
    1: "arithmetic",
    2: "grade_6",
    3: "pre_algebra",
    4: "algebra_1",
    5: "algebra_2",
    6: "precalculus",
    7: "calculus",
}


# ---------------------------------------------------------------------------
# Challenge Graph & Step-Local Trace Builder
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChallengeNode:
    """One atomic element (concept, cue recognition, trap, or operation) in a trace."""

    node_id: str
    kind: NodeKind
    skill: str
    weight: float
    intro_stage: int
    step_index: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "kind": self.kind,
            "skill": self.skill,
            "weight": round(float(self.weight), 3),
            "intro_stage": int(self.intro_stage),
            "step_index": int(self.step_index),
        }


@dataclass(frozen=True)
class ChallengeEdge:
    """Sparse interaction edge between two challenge nodes."""

    u: str
    v: str
    rho: float

    def to_dict(self) -> dict[str, Any]:
        return {"u": self.u, "v": self.v, "rho": round(float(self.rho), 3)}


@dataclass(frozen=True)
class ChallengeGraph:
    """Course-agnostic step-local cognitive trace emitted by one QuestionInstance."""

    nodes: tuple[ChallengeNode, ...]
    edges: tuple[ChallengeEdge, ...] = ()

    @property
    def standalone_stage(self) -> int:
        return max((int(n.intro_stage) for n in self.nodes), default=1)

    def skills(self) -> frozenset[str]:
        return frozenset(n.skill for n in self.nodes if n.skill)

    def to_dict(self) -> dict[str, Any]:
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }


class StepTraceBuilder:
    """Constructs a sparse, step-local :class:`ChallengeGraph` with paper offloading.

    Rules enforced by construction:
    - Elements inside the same step share simultaneous working-memory edges
      (``RHO_SIMULTANEOUS``) between concepts/traps and the operations of *that* step.
    - Sequential operations within a step connect in a chain (``RHO_SEQUENTIAL``),
      unless ``nested_ops=True`` (simultaneous ``RHO_SIMULTANEOUS``).
    - Across steps ``t -> t + 1``, only a single sequential carry-over edge
      (``RHO_SEQUENTIAL``) connects step ``t``'s anchor to step ``t + 1``'s anchor,
      modelling externalization of completed work onto paper.
    """

    def __init__(self) -> None:
        self._nodes: list[ChallengeNode] = []
        self._edges: list[ChallengeEdge] = []
        self._seen_ids: set[str] = set()
        self._edge_keys: set[tuple[str, str]] = set()
        self._next_step: int = 0
        self._last_anchor_id: str | None = None
        self._pending_recognitions: list[str] = []

    def _unique_id(self, base: str) -> str:
        if base not in self._seen_ids:
            self._seen_ids.add(base)
            return base
        idx = 2
        while f"{base}#{idx}" in self._seen_ids:
            idx += 1
        uid = f"{base}#{idx}"
        self._seen_ids.add(uid)
        return uid

    def _add_edge(self, u: str, v: str, rho: float) -> None:
        if u == v or rho <= 0.0:
            return
        key = (u, v) if u < v else (v, u)
        if key in self._edge_keys:
            return
        self._edge_keys.add(key)
        self._edges.append(ChallengeEdge(u=u, v=v, rho=float(rho)))

    def add_recognition(
        self,
        node_id: str,
        weight: float,
        *,
        skill: str = "strategy_selection",
        intro_stage: int = 4,
    ) -> str:
        """Queue a recognition/cue-opacity node to couple simultaneously to the next step."""
        if float(weight) <= 1e-9:
            return ""
        uid = self._unique_id(node_id)
        self._nodes.append(
            ChallengeNode(
                node_id=uid,
                kind="recognition",
                skill=skill,
                weight=round(float(weight), 4),
                intro_stage=int(intro_stage),
                step_index=self._next_step,
            )
        )
        self._pending_recognitions.append(uid)
        return uid

    def add_strategy_selection(
        self,
        branching_factor: int,
        *,
        intro_stage: int = 4,
    ) -> str:
        """Add ``recog:strategy_selection`` weighted by ``beta_r * ln(B)`` when ``B > 1``."""
        b = max(1, int(branching_factor))
        if b <= 1:
            return ""
        weight = CUE_ENTROPY_BETA_R * math.log(b)
        return self.add_recognition(
            "recog:strategy_selection",
            weight,
            skill="strategy_selection",
            intro_stage=intro_stage,
        )

    def add_step(
        self,
        *,
        concepts: Sequence[tuple[str, str, float, int]] = (),
        operations: Sequence[tuple[str, str, float, int]] = (),
        traps: Sequence[tuple[str, str, float, int]] = (),
        nested_ops: bool = False,
    ) -> int:
        """Record one working-memory step and wire step-local sparse edges.

        Each tuple is ``(node_id, skill, weight, intro_stage)``.
        """
        step_idx = self._next_step
        self._next_step += 1

        concept_ids: list[str] = []
        for nid, skill, w, stage in concepts:
            if float(w) <= 1e-9:
                continue
            uid = self._unique_id(nid)
            self._nodes.append(ChallengeNode(uid, "concept", skill, round(float(w), 4), int(stage), step_idx))
            concept_ids.append(uid)

        trap_ids: list[str] = []
        for nid, skill, w, stage in traps:
            if float(w) <= 1e-9:
                continue
            uid = self._unique_id(nid)
            self._nodes.append(ChallengeNode(uid, "trap", skill, round(float(w), 4), int(stage), step_idx))
            trap_ids.append(uid)

        op_ids: list[str] = []
        for nid, skill, w, stage in operations:
            if float(w) <= 1e-9:
                continue
            uid = self._unique_id(nid)
            self._nodes.append(ChallengeNode(uid, "computation", skill, round(float(w), 4), int(stage), step_idx))
            op_ids.append(uid)

        cog_ids = concept_ids + trap_ids
        all_step_ids = cog_ids + op_ids
        if not all_step_ids:
            return step_idx

        # Primary anchor for cross-step carry-over and recognition attachment.
        anchor = concept_ids[0] if concept_ids else (trap_ids[0] if trap_ids else op_ids[0])

        # Couple queued recognition nodes simultaneously to this step's primary anchor.
        for rid in self._pending_recognitions:
            self._add_edge(rid, anchor, RHO_SIMULTANEOUS)
        self._pending_recognitions.clear()

        # Within-step simultaneous coupling among concepts/traps.
        for i in range(len(cog_ids)):
            for j in range(i + 1, len(cog_ids)):
                self._add_edge(cog_ids[i], cog_ids[j], RHO_SIMULTANEOUS)

        # Within-step cross-aisle simultaneous coupling: operations <-> concepts/traps of THIS step.
        for cid in cog_ids:
            for oid in op_ids:
                self._add_edge(cid, oid, RHO_SIMULTANEOUS)

        # Within-step operation coupling: nested clique vs. sequential chain.
        if nested_ops:
            for i in range(len(op_ids)):
                for j in range(i + 1, len(op_ids)):
                    self._add_edge(op_ids[i], op_ids[j], RHO_SIMULTANEOUS)
        else:
            for i in range(len(op_ids) - 1):
                self._add_edge(op_ids[i], op_ids[i + 1], RHO_SEQUENTIAL)

        # Single sequential carry-over edge from previous step's anchor (paper offloading).
        if self._last_anchor_id is not None:
            self._add_edge(self._last_anchor_id, anchor, RHO_SEQUENTIAL)
        self._last_anchor_id = anchor
        return step_idx

    def build(self) -> ChallengeGraph:
        return ChallengeGraph(nodes=tuple(self._nodes), edges=tuple(self._edges))


# ---------------------------------------------------------------------------
# Unified Single-Graph Evaluation
# ---------------------------------------------------------------------------


def chunking_discount(
    learner_stage: int,
    intro_stage: int,
    *,
    decay_lambda: float = CHUNKING_DECAY_LAMBDA,
    delta_min: float = CHUNKING_FLOOR_DELTA_MIN,
) -> float:
    """Compute expertise compression ``delta(l, tau) in [delta_min, 1.0]``."""
    gap = max(0, int(learner_stage) - int(intro_stage))
    return max(float(delta_min), float(decay_lambda) ** gap)


@dataclass(frozen=True)
class GraphScoreBreakdown:
    """Exact additive decomposition of unified ChallengeGraph score ``S(q; l)``."""

    learner_stage: int
    s_total: float
    s_standalone: float
    concept_subscore: float
    computation_subscore: float
    cross_coupling_subscore: float
    peak_step_load: float
    skills_used: frozenset[str]
    active_traps: tuple[str, ...]
    active_recognitions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "learner_stage": self.learner_stage,
            "s_total": self.s_total,
            "s_standalone": self.s_standalone,
            "concept_subscore": self.concept_subscore,
            "computation_subscore": self.computation_subscore,
            "cross_coupling_subscore": self.cross_coupling_subscore,
            "peak_step_load": self.peak_step_load,
            "skills_used": sorted(self.skills_used),
            "active_traps": list(self.active_traps),
            "active_recognitions": list(self.active_recognitions),
        }


def _compute_raw_breakdown(
    graph: ChallengeGraph,
    learner_stage: int,
    *,
    gamma: float = COUPLING_GAMMA,
    decay_lambda: float = CHUNKING_DECAY_LAMBDA,
    delta_min: float = CHUNKING_FLOOR_DELTA_MIN,
) -> tuple[float, float, float, float]:
    node_map: dict[str, ChallengeNode] = {n.node_id: n for n in graph.nodes}
    eff: dict[str, float] = {
        n.node_id: chunking_discount(
            learner_stage, n.intro_stage, decay_lambda=decay_lambda, delta_min=delta_min
        )
        * float(n.weight)
        for n in graph.nodes
    }

    concept_sum = 0.0
    comp_sum = 0.0
    cross_sum = 0.0
    step_loads: dict[int, float] = {}

    for n in graph.nodes:
        w_eff = eff[n.node_id]
        if n.kind == "computation":
            comp_sum += w_eff
        else:
            concept_sum += w_eff
        step_loads[n.step_index] = step_loads.get(n.step_index, 0.0) + w_eff

    for e in graph.edges:
        nu = node_map.get(e.u)
        nv = node_map.get(e.v)
        if nu is None or nv is None:
            continue
        term = float(gamma) * float(e.rho) * eff[e.u] * eff[e.v]
        u_comp = nu.kind == "computation"
        v_comp = nv.kind == "computation"
        if u_comp and v_comp:
            comp_sum += term
        elif (not u_comp) and (not v_comp):
            concept_sum += term
        else:
            cross_sum += term
        if nu.step_index == nv.step_index:
            step_loads[nu.step_index] = step_loads.get(nu.step_index, 0.0) + term

    peak = max(step_loads.values(), default=0.0)
    return concept_sum, comp_sum, cross_sum, peak


def score_challenge_graph(
    graph: ChallengeGraph,
    *,
    learner_stage: int | None = None,
    gamma: float = COUPLING_GAMMA,
    decay_lambda: float = CHUNKING_DECAY_LAMBDA,
    delta_min: float = CHUNKING_FLOOR_DELTA_MIN,
) -> GraphScoreBreakdown:
    """Evaluate a :class:`ChallengeGraph` at ``learner_stage`` (unbounded ``S(q; l)``)."""
    standalone_l = graph.standalone_stage
    eff_l = standalone_l if learner_stage is None else int(learner_stage)

    c_sum, o_sum, x_sum, peak = _compute_raw_breakdown(
        graph, eff_l, gamma=gamma, decay_lambda=decay_lambda, delta_min=delta_min
    )
    if eff_l == standalone_l:
        s_standalone = round(round(c_sum, 4) + round(o_sum, 4) + round(x_sum, 4), 4)
    else:
        sc, so, sx, _ = _compute_raw_breakdown(
            graph, standalone_l, gamma=gamma, decay_lambda=decay_lambda, delta_min=delta_min
        )
        s_standalone = round(round(sc, 4) + round(so, 4) + round(sx, 4), 4)

    c_r = round(c_sum, 4)
    o_r = round(o_sum, 4)
    x_r = round(x_sum, 4)
    # Exact additive identity holds after rounding.
    s_total = round(c_r + o_r + x_r, 4)

    return GraphScoreBreakdown(
        learner_stage=eff_l,
        s_total=s_total,
        s_standalone=s_standalone,
        concept_subscore=c_r,
        computation_subscore=o_r,
        cross_coupling_subscore=x_r,
        peak_step_load=round(peak, 4),
        skills_used=graph.skills(),
        active_traps=tuple(n.node_id for n in graph.nodes if n.kind == "trap"),
        active_recognitions=tuple(n.node_id for n in graph.nodes if n.kind == "recognition"),
    )


# ---------------------------------------------------------------------------
# Modifiers, Archetypes & 5-Region Topic Specs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ModifierDef:
    """Orthogonal prep/wrapper twist composable across compatible archetypes."""

    modifier_id: str
    description: str
    skills_added: frozenset[str] = frozenset()
    opt_out_flag: str | None = None
    default_enabled: bool = True
    prereq_archetypes: tuple[str, ...] = ()

    def is_enabled(self, settings: Mapping[str, Any] | None = None) -> bool:
        cfg = settings or {}
        if self.opt_out_flag and self.opt_out_flag in cfg:
            return bool(cfg[self.opt_out_flag])
        explicit_allow = cfg.get(f"allow_{self.modifier_id}")
        if isinstance(explicit_allow, bool):
            return explicit_allow
        return bool(self.default_enabled)


@dataclass(frozen=True)
class ArchetypeTopicRule:
    """Optional per-(topic, archetype) bounds, exclusions, and cutoff overrides."""

    s_min: float | None = None
    s_max: float | None = None
    cutoffs_override: tuple[float, float, float, float] | None = None
    excluded_modifiers: frozenset[str] = frozenset()
    max_computation: float | None = None
    weight: float = 1.0


@dataclass(frozen=True)
class TopicSpec:
    """5-region topic specification over disconnected raw difficulty ``S(q; l)``."""

    type_id: str
    learner_stage: int
    cutoffs: tuple[float, float, float, float]  # (c1, c2, c3, c4)
    prompt_branching_factor: int = 1
    excluded_skills: frozenset[str] = frozenset()
    excluded_modifiers: frozenset[str] = frozenset()
    max_computation: float | None = None
    max_concept: float | None = None
    max_peak_step: float | None = None
    max_modifiers: int = 2
    archetype_rules: Mapping[str, ArchetypeTopicRule] = field(default_factory=dict)
    auto_exclude_future_stages: bool = True
    allowed_skills: frozenset[str] = frozenset()
    instruction_latex: str = ""
    default_live: bool = False

    def __post_init__(self) -> None:
        c1, c2, c3, c4 = self.cutoffs
        if not (c1 < c2 < c3 < c4):
            raise ValueError(f"{self.type_id}: cutoffs must strictly increase, got {self.cutoffs}")

    def effective_excluded_skills(self) -> frozenset[str]:
        base = set(self.excluded_skills)
        if self.auto_exclude_future_stages:
            from .primitives import skills_above_stage

            base |= skills_above_stage(self.learner_stage)
        base -= set(self.allowed_skills)
        return frozenset(base)

    def effective_cutoffs(self, archetype_id: str) -> tuple[float, float, float, float]:
        rule = self.archetype_rules.get(archetype_id)
        if rule is not None and rule.cutoffs_override is not None:
            return rule.cutoffs_override
        return self.cutoffs

    def classify_instance(
        self,
        inst: QuestionInstance,
        breakdown: GraphScoreBreakdown | None = None,
    ) -> DifficultyRegion:
        """Assign ``too_easy | easy | medium | hard | too_hard`` or ``excluded``."""
        bd = breakdown or score_challenge_graph(inst.graph, learner_stage=self.learner_stage)
        rule = self.archetype_rules.get(inst.archetype_id)

        if bd.skills_used & self.effective_excluded_skills():
            return "excluded"
        mod_set = set(inst.modifiers)
        if mod_set & self.excluded_modifiers:
            return "excluded"
        if rule is not None and (mod_set & rule.excluded_modifiers):
            return "excluded"
        if len(inst.modifiers) > self.max_modifiers:
            return "excluded"
        if self.max_computation is not None and bd.computation_subscore > self.max_computation + 1e-9:
            return "excluded"
        if rule is not None and rule.max_computation is not None and bd.computation_subscore > rule.max_computation + 1e-9:
            return "excluded"
        if self.max_concept is not None and bd.concept_subscore > self.max_concept + 1e-9:
            return "excluded"
        if self.max_peak_step is not None and bd.peak_step_load > self.max_peak_step + 1e-9:
            return "excluded"

        s = bd.s_total
        if rule is not None:
            if rule.s_min is not None and s < rule.s_min - 1e-9:
                return "too_easy"
            if rule.s_max is not None and s > rule.s_max + 1e-9:
                return "too_hard"

        c1, c2, c3, c4 = self.effective_cutoffs(inst.archetype_id)
        if s < c1 - 1e-9:
            return "too_easy"
        if s < c2 - 1e-9:
            return "easy"
        if s < c3 - 1e-9:
            return "medium"
        if s <= c4 + 1e-9:
            return "hard"
        return "too_hard"


@dataclass(frozen=True)
class QuestionInstance:
    """Concrete course-agnostic question emitted by one atomic QuestionArchetype."""

    archetype_id: str
    prompt_latex: str
    prompt_text: str
    answer_latex: str
    graph: ChallengeGraph
    modifiers: tuple[str, ...] = ()
    knobs: Mapping[str, Any] = field(default_factory=dict)
    sub_form: str = ""
    context_id: str = ""
    extra_metadata: Mapping[str, Any] = field(default_factory=dict)


ArchetypeGeneratorFn = Callable[
    [float, frozenset[str], random.Random, Mapping[str, Any]],
    QuestionInstance,
]


@dataclass(frozen=True)
class QuestionArchetype:
    """Atomic, course-agnostic question unit keyed to one solving strategy."""

    archetype_id: str
    domain: str
    title: str
    solving_strategy: str
    disjointness_rule: str
    compatible_modifiers: frozenset[str] = frozenset()
    required_skills: frozenset[str] = frozenset()
    topics: frozenset[str] = frozenset()
    source_refs: tuple[str, ...] = ()
    base_weight: float = 1.0
    prereq_archetypes: tuple[str, ...] = ()
    coreq_archetypes: tuple[str, ...] = ()
    generator_fn: ArchetypeGeneratorFn | None = None
    verify_fn: Callable[[QuestionInstance], None] | None = None

    @property
    def is_live(self) -> bool:
        return self.generator_fn is not None

    @property
    def status(self) -> str:
        return "live" if self.generator_fn is not None else "spec"


@dataclass(frozen=True)
class CrossTopicShiftPair:
    """Paired earlier/later topic assertion sharing an archetype."""

    early_topic_id: str
    late_topic_id: str
    archetype_id: str


@dataclass(frozen=True)
class DomainPack:
    """Self-contained registration bundle for one course-agnostic math domain."""

    domain: str
    title: str
    modifiers: tuple[ModifierDef, ...]
    archetypes: tuple[QuestionArchetype, ...]
    topic_specs: tuple[TopicSpec, ...]
    shift_pairs: tuple[CrossTopicShiftPair, ...] = ()
    opt_out_flag_variants: tuple[Mapping[str, Any], ...] = ()
    mined_sections: tuple[str, ...] = ()
    deferred_textbook_objectives: tuple[str, ...] = ()
    blueprint_only: bool = False


# ---------------------------------------------------------------------------
# Central Registry
# ---------------------------------------------------------------------------


class ArchetypeRegistry:
    """In-memory registry of atomic archetypes, modifiers, topic specs, and domain packs."""

    def __init__(self) -> None:
        self._archetypes: dict[str, QuestionArchetype] = {}
        self._modifiers: dict[str, ModifierDef] = {}
        self._topic_specs: dict[str, TopicSpec] = {}
        self._domain_packs: dict[str, DomainPack] = {}
        self._profile_cache: dict[tuple[Any, ...], dict[ActiveRegion, list[tuple[QuestionArchetype, tuple[ModifierDef, ...], float]]]] = {}
        self._probe_cache: dict[tuple[Any, ...], QuestionInstance] = {}

    def register_modifier(self, mod: ModifierDef) -> None:
        self._modifiers[mod.modifier_id] = mod
        self._profile_cache.clear()
        self._probe_cache.clear()

    def register_archetype(self, arch: QuestionArchetype) -> None:
        self._archetypes[arch.archetype_id] = arch
        self._profile_cache.clear()
        self._probe_cache.clear()

    def register_topic_spec(self, spec: TopicSpec) -> None:
        self._topic_specs[spec.type_id] = spec
        self._profile_cache.clear()

    def register_domain_pack(self, pack: DomainPack) -> None:
        for mod in pack.modifiers:
            self.register_modifier(mod)
        for arch in pack.archetypes:
            self.register_archetype(arch)
        for spec in pack.topic_specs:
            self.register_topic_spec(spec)
        self._domain_packs[pack.domain] = pack
        self._profile_cache.clear()
        self._probe_cache.clear()

    def get_probe_instance(
        self,
        arch: QuestionArchetype,
        intensity: float,
        mod_ids: frozenset[str],
        seed: int,
        probe_cfg: Mapping[str, Any],
    ) -> QuestionInstance:
        assert arch.generator_fn is not None
        key = (
            arch.archetype_id,
            mod_ids,
            float(intensity),
            int(seed),
            int(probe_cfg.get("_prompt_branching_factor", 1)),
            bool(probe_cfg.get("only_x", False)),
        )
        cached = self._probe_cache.get(key)
        if cached is not None:
            return cached
        inst = arch.generator_fn(intensity, mod_ids, random.Random(seed), probe_cfg)
        self._probe_cache[key] = inst
        return inst

    def get_archetype(self, archetype_id: str) -> QuestionArchetype:
        return self._archetypes[archetype_id]

    def get_modifier(self, modifier_id: str) -> ModifierDef:
        return self._modifiers[modifier_id]

    def get_topic_spec(self, type_id: str) -> TopicSpec:
        return self._topic_specs[type_id]

    def get_domain_pack(self, domain: str) -> DomainPack:
        return self._domain_packs[domain]

    def has_domain_pack(self, domain: str) -> bool:
        return domain in self._domain_packs

    def all_domains(self) -> list[str]:
        domains = set(self._domain_packs.keys())
        domains.update(a.domain for a in self._archetypes.values())
        return sorted(domains)

    def has_topic_spec(self, type_id: str) -> bool:
        return type_id in self._topic_specs

    def is_topic_default_live(self, type_id: str) -> bool:
        spec = self._topic_specs.get(type_id)
        return bool(spec and spec.default_live)

    def all_archetypes(self, *, domain: str | None = None) -> list[QuestionArchetype]:
        out = list(self._archetypes.values())
        if domain is not None:
            out = [a for a in out if a.domain == domain]
        return out

    def all_modifiers(self) -> list[ModifierDef]:
        return list(self._modifiers.values())

    def all_topics(self, *, domain: str | None = None) -> list[str]:
        tids: set[str] = set()
        for arch in self.all_archetypes(domain=domain):
            tids.update(arch.topics)
        return sorted(tids)

    def archetypes_for_topic(self, type_id: str) -> list[QuestionArchetype]:
        return [a for a in self._archetypes.values() if type_id in a.topics]

    def has_topic(self, type_id: str) -> bool:
        return type_id in self._topic_specs and any(type_id in a.topics for a in self._archetypes.values())

    def prereq_archetypes(self, archetype_id: str) -> tuple[str, ...]:
        arch = self._archetypes.get(archetype_id)
        if arch is None:
            return ()
        return tuple(arch.prereq_archetypes)

    def coreq_archetypes(self, archetype_id: str) -> tuple[str, ...]:
        peers: set[str] = set()
        arch = self._archetypes.get(archetype_id)
        if arch is not None:
            peers.update(arch.coreq_archetypes)
        for other in self._archetypes.values():
            if archetype_id in other.coreq_archetypes and other.archetype_id != archetype_id:
                peers.add(other.archetype_id)
        peers.discard(archetype_id)
        return tuple(sorted(peers))

    def postreq_archetypes(self, archetype_id: str) -> tuple[str, ...]:
        return tuple(
            sorted(
                other.archetype_id
                for other in self._archetypes.values()
                if archetype_id in other.prereq_archetypes and other.archetype_id != archetype_id
            )
        )


GLOBAL_ARCHETYPE_REGISTRY = ArchetypeRegistry()


# ---------------------------------------------------------------------------
# Region Resolution & Central Calibration/Sampling Dispatcher
# ---------------------------------------------------------------------------


def resolve_target_region(settings: Mapping[str, Any] | None) -> tuple[ActiveRegion, float]:
    """Map explicit ``region``/``difficulty_tier`` or legacy ``difficulty`` (0..25) to ``(region, pos)``."""
    cfg = settings or {}
    raw_reg = cfg.get("region")
    if raw_reg is not None and str(raw_reg).strip().lower() in ACTIVE_REGIONS:
        return str(raw_reg).strip().lower(), 0.5  # type: ignore[return-value]

    raw_d = cfg.get("difficulty")
    if raw_d is not None and str(raw_d).strip() != "":
        try:
            d = max(0.0, min(25.0, float(raw_d)))
            if d < 8.5:
                return "easy", d / 8.5
            if d < 17.0:
                return "medium", (d - 8.5) / 8.5
            return "hard", (d - 17.0) / 8.0
        except (TypeError, ValueError):
            pass

    tier = str(cfg.get("difficulty_tier", "medium")).strip().lower()
    if tier in ACTIVE_REGIONS:
        return tier, 0.5  # type: ignore[return-value]
    return "medium", 0.5


def _parse_skill_flags(settings: Mapping[str, Any]) -> tuple[frozenset[str], frozenset[str]]:
    allowed: set[str] = set()
    denied: set[str] = set()
    for key, val in settings.items():
        if not isinstance(key, str) or not key.startswith("allow_") or not isinstance(val, bool):
            continue
        sk = key[len("allow_") :].strip()
        if not sk:
            continue
        if val:
            allowed.add(sk)
        else:
            denied.add(sk)
    return frozenset(allowed), frozenset(denied)


def _allowed_modifier_subsets(
    arch: QuestionArchetype,
    spec: TopicSpec,
    settings: Mapping[str, Any],
    registry: ArchetypeRegistry,
) -> list[tuple[ModifierDef, ...]]:
    rule = spec.archetype_rules.get(arch.archetype_id)
    rule_excl = rule.excluded_modifiers if rule is not None else frozenset()
    explicit_allowed, explicit_denied = _parse_skill_flags(settings)

    compat: list[ModifierDef] = []
    for mid in sorted(arch.compatible_modifiers):
        if mid not in registry._modifiers:
            continue
        if mid in spec.excluded_modifiers or mid in rule_excl:
            continue
        mod = registry.get_modifier(mid)
        if not mod.is_enabled(settings):
            continue
        if (mod.skills_added & spec.effective_excluded_skills()) and not (mod.skills_added <= explicit_allowed):
            continue
        if mod.skills_added & explicit_denied:
            continue
        compat.append(mod)

    subsets: list[tuple[ModifierDef, ...]] = [()]
    if spec.max_modifiers >= 1:
        for m in compat:
            subsets.append((m,))
    if spec.max_modifiers >= 2 and len(compat) >= 2:
        for i in range(len(compat)):
            for j in range(i + 1, len(compat)):
                m1, m2 = compat[i], compat[j]
                pair = {m1.modifier_id, m2.modifier_id}
                if "mod_prime_irreducible" in pair and "mod_iterated_factoring" in pair:
                    continue
                subsets.append((m1, m2))
    return subsets


def _get_topic_region_profile(
    type_id: str,
    settings: Mapping[str, Any],
    registry: ArchetypeRegistry,
) -> dict[ActiveRegion, list[tuple[QuestionArchetype, tuple[ModifierDef, ...], float]]]:
    """Deterministically profile which ``(archetype, modifiers, intensity)`` hit each region."""
    spec = registry.get_topic_spec(type_id)
    # Key cache on boolean allow_* flags so opt-outs (e.g. allow_prime_irreducible=False)
    # get their own exact region map.
    flag_key = tuple(
        sorted((k, bool(v)) for k, v in settings.items() if isinstance(k, str) and (k.startswith("allow_") or k == "only_x"))
    )
    cache_key = (type_id, flag_key)
    cached = registry._profile_cache.get(cache_key)
    if cached is not None:
        return cached

    region_map: dict[ActiveRegion, list[tuple[QuestionArchetype, tuple[ModifierDef, ...], float]]] = {
        "easy": [],
        "medium": [],
        "hard": [],
    }
    probe_cfg: dict[str, Any] = {
        **dict(flag_key),
        "_prompt_branching_factor": spec.prompt_branching_factor,
        "_learner_stage": spec.learner_stage,
    }
    explicit_allowed, explicit_denied = _parse_skill_flags(probe_cfg)
    intensities = (0.0, 0.25, 0.5, 0.75, 1.0)
    probe_seeds = (101, 202, 303, 404, 505, 606)

    for arch in registry.archetypes_for_topic(type_id):
        if arch.generator_fn is None:
            continue
        if (arch.required_skills & spec.effective_excluded_skills()) and not (arch.required_skills <= explicit_allowed):
            continue
        if arch.required_skills & explicit_denied:
            continue
        for mod_tuple in _allowed_modifier_subsets(arch, spec, probe_cfg, registry):
            mod_ids = frozenset(m.modifier_id for m in mod_tuple)
            seen_for_combo: set[tuple[ActiveRegion, float]] = set()
            for intensity in intensities:
                for pseed in probe_seeds:
                    inst = registry.get_probe_instance(arch, intensity, mod_ids, pseed, probe_cfg)
                    bd = score_challenge_graph(inst.graph, learner_stage=spec.learner_stage)
                    reg = spec.classify_instance(inst, bd)
                    if reg in ACTIVE_REGIONS:
                        r_key: tuple[ActiveRegion, float] = (reg, intensity)  # type: ignore[assignment]
                        if r_key not in seen_for_combo:
                            seen_for_combo.add(r_key)
                            region_map[reg].append((arch, mod_tuple, intensity))  # type: ignore[index]

    registry._profile_cache[cache_key] = region_map
    return region_map


def _pick_weighted_plan(
    entries: Sequence[tuple[QuestionArchetype, tuple[ModifierDef, ...], float]],
    spec: TopicSpec,
    used_archetypes: Mapping[str, int],
    target_region: ActiveRegion,
    rng: random.Random,
) -> tuple[QuestionArchetype, tuple[ModifierDef, ...], float]:
    """Choose a plan balancing archetype variety and modifier restraint."""
    by_arch_mod: dict[tuple[str, tuple[str, ...]], list[tuple[QuestionArchetype, tuple[ModifierDef, ...], float]]] = {}
    for entry in entries:
        arch, mods, _ = entry
        key = (arch.archetype_id, tuple(m.modifier_id for m in mods))
        by_arch_mod.setdefault(key, []).append(entry)

    # First weight across distinct archetypes so modifier-rich archetypes don't crowd out simpler ones.
    by_arch: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    arch_objs: dict[str, QuestionArchetype] = {}
    for key, grp in by_arch_mod.items():
        aid = key[0]
        by_arch.setdefault(aid, []).append(key)
        arch_objs[aid] = grp[0][0]

    arch_ids = sorted(by_arch.keys())
    arch_weights: list[float] = []
    for aid in arch_ids:
        arch = arch_objs[aid]
        rule = spec.archetype_rules.get(aid)
        w = float(rule.weight if rule is not None else arch.base_weight)
        rep = int(used_archetypes.get(aid, 0))
        w *= 1.0 if rep == 0 else (0.18 ** rep)
        arch_weights.append(max(1e-6, w))

    pick_a = rng.random() * sum(arch_weights)
    acc = 0.0
    chosen_aid = arch_ids[-1]
    for aid, w in zip(arch_ids, arch_weights):
        acc += w
        if pick_a <= acc:
            chosen_aid = aid
            break

    mod_keys = by_arch[chosen_aid]
    mod_weights: list[float] = []
    for mk in mod_keys:
        m_ids = mk[1]
        mw = 1.0
        if "mod_prime_irreducible" in m_ids:
            mw *= 0.25 if target_region != "easy" else 0.05
        if len(m_ids) == 0 and target_region == "easy":
            mw *= 1.8
        mod_weights.append(max(1e-6, mw))

    pick_m = rng.random() * sum(mod_weights)
    acc = 0.0
    chosen_mk = mod_keys[-1]
    for mk, w in zip(mod_keys, mod_weights):
        acc += w
        if pick_m <= acc:
            chosen_mk = mk
            break

    return rng.choice(by_arch_mod[chosen_mk])


def generate_for_topic_from_archetypes(
    type_id: str,
    settings: Mapping[str, Any] | None = None,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> list[Question]:
    """Generate questions strictly inside the requested 5-region band (``easy|medium|hard``)."""
    cfg = dict(settings or {})
    count = max(1, int(cfg.get("count", 10)))
    include_answer_key = bool(cfg.get("include_answer_key", False))
    target_region, region_pos = resolve_target_region(cfg)

    spec = registry.get_topic_spec(type_id)
    profile = _get_topic_region_profile(type_id, cfg, registry)
    region_entries = profile.get(target_region, [])
    if not region_entries:
        raise RuntimeError(
            f"No eligible QuestionArchetypes hit region={target_region!r} for topic {type_id!r} "
            f"(cutoffs={spec.cutoffs})"
        )

    used_archetypes: dict[str, int] = dict(cfg.get("_batch_used_forms") or {})
    seen_sub_forms: set[str] = set()
    seen_contexts: set[str] = set()
    seen_prompts: set[str] = set()

    questions: list[Question] = []
    for idx in range(count):
        item_cfg = dict(cfg)
        item_cfg.pop("_batch_used_contexts", None)
        item_cfg["_batch_index"] = int(cfg.get("_batch_index", 0)) + idx
        item_cfg["_prompt_branching_factor"] = spec.prompt_branching_factor
        item_cfg["_learner_stage"] = spec.learner_stage
        rng = resolve_rng(item_cfg, salt=f"archetype_v2:{type_id}:reg={target_region}")

        chosen_inst: QuestionInstance | None = None
        chosen_bd: GraphScoreBreakdown | None = None
        chosen_arch: QuestionArchetype | None = None
        fallback_hit: tuple[QuestionInstance, GraphScoreBreakdown, QuestionArchetype] | None = None

        # First try strict in-region, non-duplicate draw across profiled plans.
        for attempt in range(48):
            arch, mod_tuple, base_intensity = _pick_weighted_plan(
                region_entries, spec, used_archetypes, target_region, rng
            )
            mod_ids = frozenset(m.modifier_id for m in mod_tuple)
            intensity = max(0.0, min(1.0, base_intensity + rng.uniform(-0.12, 0.12)))
            assert arch.generator_fn is not None

            # Gently nudge intensity up/down if a draw lands just outside target_region.
            for step in range(4):
                cand = arch.generator_fn(intensity, mod_ids, rng, item_cfg)
                bd = score_challenge_graph(cand.graph, learner_stage=spec.learner_stage)
                reg = spec.classify_instance(cand, bd)
                if reg == target_region and cand.prompt_latex not in seen_prompts:
                    is_fresh_sub = (
                        cand.sub_form not in seen_sub_forms
                        or cand.context_id not in seen_contexts
                    )
                    if attempt >= 10 or is_fresh_sub:
                        chosen_inst, chosen_bd, chosen_arch = cand, bd, arch
                        break
                    if fallback_hit is None:
                        fallback_hit = (cand, bd, arch)
                    continue
                if reg == "too_easy" or (target_region == "medium" and reg == "easy") or (target_region == "hard" and reg in ("easy", "medium")):
                    intensity = min(1.0, intensity + 0.18)
                elif reg in ("too_hard", "excluded") or (target_region == "easy" and reg in ("medium", "hard")) or (target_region == "medium" and reg == "hard"):
                    intensity = max(0.0, intensity - 0.18)
                else:
                    # Duplicate prompt inside target_region: re-roll same intensity
                    continue
            if chosen_inst is not None:
                break

        if chosen_inst is None and fallback_hit is not None:
            chosen_inst, chosen_bd, chosen_arch = fallback_hit

        if chosen_inst is None or chosen_bd is None or chosen_arch is None:
            # Allow duplicate only as last resort while still strictly honoring target_region.
            for arch, mod_tuple, base_intensity in region_entries:
                mod_ids = frozenset(m.modifier_id for m in mod_tuple)
                assert arch.generator_fn is not None
                cand = arch.generator_fn(base_intensity, mod_ids, rng, item_cfg)
                bd = score_challenge_graph(cand.graph, learner_stage=spec.learner_stage)
                if spec.classify_instance(cand, bd) == target_region:
                    chosen_inst, chosen_bd, chosen_arch = cand, bd, arch
                    break

        if chosen_inst is None or chosen_bd is None or chosen_arch is None:
            raise RuntimeError(
                f"Failed to draw an in-region ({target_region}) question for {type_id!r}"
            )

        seen_prompts.add(chosen_inst.prompt_latex)
        seen_sub_forms.add(chosen_inst.sub_form)
        seen_contexts.add(chosen_inst.context_id)
        used_archetypes[chosen_inst.archetype_id] = used_archetypes.get(chosen_inst.archetype_id, 0) + 1
        eff_cutoffs = spec.effective_cutoffs(chosen_inst.archetype_id)

        meta: dict[str, Any] = {
            **dict(chosen_inst.extra_metadata),
            "engine": "challenge_graph_v2",
            "archetype_id": chosen_inst.archetype_id,
            "form_id": chosen_inst.archetype_id,
            "sub_form": chosen_inst.sub_form or chosen_inst.archetype_id,
            "context_id": chosen_inst.context_id or chosen_inst.archetype_id,
            "modifiers": list(chosen_inst.modifiers),
            "knobs": dict(chosen_inst.knobs),
            "region": target_region,
            "region_pos": round(region_pos, 3),
            "learner_stage": spec.learner_stage,
            "prompt_branching_factor": spec.prompt_branching_factor,
            "topic_cutoffs": list(eff_cutoffs),
            "s_difficulty": chosen_bd.s_total,
            "s_standalone": chosen_bd.s_standalone,
            "concept_subscore": chosen_bd.concept_subscore,
            "computation_subscore": chosen_bd.computation_subscore,
            "cross_coupling_subscore": chosen_bd.cross_coupling_subscore,
            "peak_step_load": chosen_bd.peak_step_load,
            "active_traps": list(chosen_bd.active_traps),
            "active_recognitions": list(chosen_bd.active_recognitions),
            "skills_used": sorted(chosen_bd.skills_used),
            "source_refs": list(chosen_arch.source_refs),
            "challenge_graph": chosen_inst.graph.to_dict(),
        }
        questions.append(
            Question(
                id=f"{type_id}_{idx + 1}",
                topic=type_id,
                prompt_latex=chosen_inst.prompt_latex,
                prompt_text=chosen_inst.prompt_text,
                answer_latex=(chosen_inst.answer_latex if include_answer_key else None),
                metadata=meta,
            )
        )

    if isinstance(cfg.get("_batch_used_forms"), dict):
        cfg["_batch_used_forms"].update(used_archetypes)

    return questions
