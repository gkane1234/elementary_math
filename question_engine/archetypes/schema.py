"""Question-as-Unit core schema, Course-Lens difficulty projection, and central dispatcher.

Architecture overview
---------------------
Instead of embedding monolithic per-topic generators with hand-tuned branching
tables, the atomic unit is a course-agnostic :class:`QuestionArchetype`
representing **one distinct mathematical solving strategy** (e.g.
``poly_factor_trinomial_monic`` vs. ``poly_factor_trinomial_nonmonic``).

Every generated :class:`QuestionInstance` carries a deterministic 3-component
:class:`IntrinsicDifficulty` vector computed directly from its archetype and
chosen knob values:

    v(q) = (c_core, c_num, c_extra)

A :class:`CourseLens` (optionally refined by a :class:`TopicView`) projects
that course-agnostic vector onto the topic's ``0..25`` difficulty slider:

    D_course(q) = w_core * c_core + w_num * c_num + w_extra * c_extra - mastery_offset

and enforces course-level ceilings (``max_c_num``) and prerequisite boundaries
(``forbidden_skills``). Thus the exact same archetype automatically feels like
core mid-level work in Algebra 1, a quick warm-up in Algebra 2, and rejects
instances whose numbers or required skills exceed a course's ceiling.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import math
import random
from typing import Any

from question_engine.core.models import Question
from question_engine.frameworks.form_selector import (
    compute_math_friction,
    resolve_rng,
    soft_d_weight,
)


@dataclass(frozen=True)
class IntrinsicDifficulty:
    """Course-agnostic deterministic difficulty vector for one question instance."""

    c_core: float
    c_num: float
    c_extra: float = 0.0
    skills_used: frozenset[str] = frozenset()

    def to_dict(self) -> dict[str, Any]:
        return {
            "c_core": round(float(self.c_core), 3),
            "c_num": round(float(self.c_num), 3),
            "c_extra": round(float(self.c_extra), 3),
            "skills_used": sorted(self.skills_used),
        }


@dataclass(frozen=True)
class ModifierDef:
    """Orthogonal prep/wrapper twist composable across compatible archetypes."""

    modifier_id: str
    delta_c_extra: float
    description: str
    skills_added: frozenset[str] = frozenset()
    opt_out_flag: str | None = None
    default_enabled: bool = True

    def is_enabled(self, settings: Mapping[str, Any] | None = None) -> bool:
        """Return True iff this modifier is enabled under ``settings``."""
        cfg = settings or {}
        if self.opt_out_flag and self.opt_out_flag in cfg:
            return bool(cfg[self.opt_out_flag])
        explicit_allow = cfg.get(f"allow_{self.modifier_id}")
        if isinstance(explicit_allow, bool):
            return explicit_allow
        return bool(self.default_enabled)


@dataclass(frozen=True)
class CourseLens:
    """Projects intrinsic difficulty onto a course's 0..25 scale and enforces caps."""

    lens_id: str
    w_core: float = 1.0
    w_num: float = 1.0
    w_extra: float = 1.0
    mastery_offset: float = 0.0
    max_c_num: float = 10.0
    forbidden_skills: frozenset[str] = frozenset()
    max_raw_d: float = 26.5

    def project_raw(self, intrinsic: IntrinsicDifficulty) -> float:
        return (
            self.w_core * float(intrinsic.c_core)
            + self.w_num * float(intrinsic.c_num)
            + self.w_extra * float(intrinsic.c_extra)
            - self.mastery_offset
        )

    def project(self, intrinsic: IntrinsicDifficulty) -> float:
        return round(max(0.0, min(25.0, self.project_raw(intrinsic))), 2)

    def permits_skills(
        self,
        skills: Iterable[str],
        *,
        explicit_allowed: frozenset[str] = frozenset(),
        explicit_denied: frozenset[str] = frozenset(),
    ) -> bool:
        for sk in skills:
            if sk in explicit_denied:
                return False
            if sk in self.forbidden_skills and sk not in explicit_allowed:
                return False
        return True

    def is_within_ceiling(self, intrinsic: IntrinsicDifficulty) -> bool:
        if float(intrinsic.c_num) > self.max_c_num + 1e-9:
            return False
        if self.project_raw(intrinsic) > self.max_raw_d + 1e-9:
            return False
        return True

    def target_c_num(
        self,
        target_d: float,
        *,
        c_core: float,
        c_extra: float,
        c_num_range: tuple[float, float],
    ) -> float:
        """Invert the lens equation to find the exact numeric knob target ``c_num*``."""
        lo, hi = float(c_num_range[0]), min(float(c_num_range[1]), float(self.max_c_num))
        if hi < lo:
            return lo
        if self.w_num <= 1e-9:
            return lo
        raw = (
            float(target_d)
            + self.mastery_offset
            - self.w_core * float(c_core)
            - self.w_extra * float(c_extra)
        ) / self.w_num
        return max(lo, min(hi, raw))


@dataclass(frozen=True)
class TopicView:
    """Optional thin view mapping a specific catalog topic onto a CourseLens.

    Broad topics use their CourseLens directly (``d_scale=1.0, d_shift=0.0``).
    Narrow single-skill leaves (e.g. GCF-only) can rescale their natural
    course-D band onto the full ``0..25`` worksheet slider while still obeying
    the CourseLens's ``max_c_num`` ceiling and prerequisite boundaries.
    """

    type_id: str
    course_lens_id: str
    d_scale: float = 1.0
    d_shift: float = 0.0
    max_c_num_override: float | None = None
    extra_forbidden_skills: frozenset[str] = frozenset()
    allowed_modifiers: frozenset[str] | None = None
    disallowed_modifiers: frozenset[str] = frozenset()
    max_modifiers: int = 2
    archetype_weights: Mapping[str, float] = field(default_factory=dict)

    def effective_lens(self, base: CourseLens) -> CourseLens:
        return CourseLens(
            lens_id=base.lens_id,
            w_core=base.w_core,
            w_num=base.w_num,
            w_extra=base.w_extra,
            mastery_offset=base.mastery_offset,
            max_c_num=(
                min(base.max_c_num, float(self.max_c_num_override))
                if self.max_c_num_override is not None
                else base.max_c_num
            ),
            forbidden_skills=base.forbidden_skills | self.extra_forbidden_skills,
            max_raw_d=base.max_raw_d,
        )

    def to_topic_d(self, course_d: float) -> float:
        return round(max(0.0, min(25.0, float(course_d) * self.d_scale + self.d_shift)), 2)

    def to_course_d(self, topic_d: float) -> float:
        if abs(self.d_scale) <= 1e-9:
            return float(topic_d)
        return (float(topic_d) - self.d_shift) / self.d_scale


@dataclass(frozen=True)
class QuestionInstance:
    """Concrete question emitted by an atomic QuestionArchetype."""

    archetype_id: str
    prompt_latex: str
    prompt_text: str
    answer_latex: str
    intrinsic: IntrinsicDifficulty
    modifiers: tuple[str, ...] = ()
    knobs: Mapping[str, Any] = field(default_factory=dict)
    sub_form: str = ""
    context_id: str = ""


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
    c_core: float
    c_num_range: tuple[float, float]
    compatible_modifiers: frozenset[str] = frozenset()
    required_skills: frozenset[str] = frozenset()
    topics: frozenset[str] = frozenset()
    source_refs: tuple[str, ...] = ()
    base_weight: float = 1.0
    generator_fn: ArchetypeGeneratorFn | None = None

    def achievable_course_d(
        self,
        lens: CourseLens,
        modifiers: Sequence[ModifierDef] = (),
    ) -> tuple[float, float] | None:
        """Return ``(d_lo, d_hi)`` achievable under ``lens`` for this archetype+modifiers."""
        lo_num = float(self.c_num_range[0])
        hi_num = min(float(self.c_num_range[1]), float(lens.max_c_num))
        if hi_num < lo_num - 1e-9:
            return None
        extra = sum(float(m.delta_c_extra) for m in modifiers)
        skills = set(self.required_skills)
        for m in modifiers:
            skills.update(m.skills_added)
        v_lo = IntrinsicDifficulty(self.c_core, lo_num, extra, frozenset(skills))
        v_hi = IntrinsicDifficulty(self.c_core, hi_num, extra, frozenset(skills))
        d_lo = lens.project_raw(v_lo)
        d_hi = lens.project_raw(v_hi)
        if d_lo > lens.max_raw_d + 1e-9:
            return None
        return (max(0.0, d_lo), min(25.0, max(d_lo, d_hi)))


# ---------------------------------------------------------------------------
# Default course lenses across the 7 courses
# ---------------------------------------------------------------------------

COURSE_LENSES: dict[str, CourseLens] = {
    "grade_6": CourseLens(
        lens_id="grade_6",
        w_core=1.80,
        w_num=2.00,
        w_extra=1.40,
        mastery_offset=0.0,
        max_c_num=5.5,
        forbidden_skills=frozenset(
            {
                "polynomials",
                "quadratics",
                "grouping",
                "sum_diff_cubes",
                "quadratic_form",
                "complex_numbers",
                "rational_zero_theorem",
                "factor_theorem",
                "fractional_exponents",
                "two_variable_factoring",
            }
        ),
    ),
    "pre_algebra": CourseLens(
        lens_id="pre_algebra",
        w_core=1.60,
        w_num=1.70,
        w_extra=1.30,
        mastery_offset=0.5,
        max_c_num=6.0,
        forbidden_skills=frozenset(
            {
                "quadratics",
                "grouping",
                "sum_diff_cubes",
                "quadratic_form",
                "complex_numbers",
                "rational_zero_theorem",
                "factor_theorem",
                "fractional_exponents",
                "two_variable_factoring",
            }
        ),
    ),
    "algebra_1": CourseLens(
        lens_id="algebra_1",
        w_core=1.15,
        w_num=1.35,
        w_extra=1.15,
        mastery_offset=0.0,
        max_c_num=6.5,
        forbidden_skills=frozenset(
            {
                "sum_diff_cubes",
                "quadratic_form",
                "complex_numbers",
                "rational_zero_theorem",
                "factor_theorem",
                "fractional_exponents",
                "grouping_3x1",
                "higher_degree_equations",
            }
        ),
    ),
    "geometry": CourseLens(
        lens_id="geometry",
        w_core=1.05,
        w_num=1.10,
        w_extra=1.05,
        mastery_offset=1.5,
        max_c_num=7.5,
        forbidden_skills=frozenset(
            {
                "complex_numbers",
                "rational_zero_theorem",
                "fractional_exponents",
            }
        ),
    ),
    "algebra_2": CourseLens(
        lens_id="algebra_2",
        w_core=1.00,
        w_num=0.95,
        w_extra=1.00,
        mastery_offset=2.5,
        max_c_num=9.5,
        forbidden_skills=frozenset({"fractional_exponents"}),
    ),
    "precalculus": CourseLens(
        lens_id="precalculus",
        w_core=0.90,
        w_num=0.80,
        w_extra=0.90,
        mastery_offset=4.5,
        max_c_num=12.0,
        forbidden_skills=frozenset(),
    ),
    "calculus": CourseLens(
        lens_id="calculus",
        w_core=0.85,
        w_num=0.75,
        w_extra=0.85,
        mastery_offset=6.0,
        max_c_num=14.0,
        forbidden_skills=frozenset(),
    ),
}


def infer_course_lens_id(type_id: str) -> str:
    tid = str(type_id or "").strip().lower()
    if tid.startswith("g6_"):
        return "grade_6"
    if tid.startswith("pa_"):
        return "pre_algebra"
    if tid.startswith("geo_"):
        return "geometry"
    if tid.startswith("a2_"):
        return "algebra_2"
    if tid.startswith("pc_"):
        return "precalculus"
    if tid.startswith("calc_"):
        return "calculus"
    return "algebra_1"


# ---------------------------------------------------------------------------
# Central Registry
# ---------------------------------------------------------------------------


class ArchetypeRegistry:
    """In-memory registry of atomic archetypes, modifiers, lenses, and topic views."""

    def __init__(self) -> None:
        self._archetypes: dict[str, QuestionArchetype] = {}
        self._modifiers: dict[str, ModifierDef] = {}
        self._lenses: dict[str, CourseLens] = dict(COURSE_LENSES)
        self._topic_views: dict[str, TopicView] = {}

    def register_modifier(self, mod: ModifierDef) -> None:
        self._modifiers[mod.modifier_id] = mod

    def register_archetype(self, arch: QuestionArchetype) -> None:
        self._archetypes[arch.archetype_id] = arch

    def register_topic_view(self, view: TopicView) -> None:
        self._topic_views[view.type_id] = view

    def register_lens(self, lens: CourseLens) -> None:
        self._lenses[lens.lens_id] = lens

    def get_archetype(self, archetype_id: str) -> QuestionArchetype:
        return self._archetypes[archetype_id]

    def get_modifier(self, modifier_id: str) -> ModifierDef:
        return self._modifiers[modifier_id]

    def get_lens(self, lens_id: str) -> CourseLens:
        return self._lenses[lens_id]

    def get_topic_view(self, type_id: str) -> TopicView:
        existing = self._topic_views.get(type_id)
        if existing is not None:
            return existing
        return TopicView(type_id=type_id, course_lens_id=infer_course_lens_id(type_id))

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
        return any(type_id in a.topics for a in self._archetypes.values())


GLOBAL_ARCHETYPE_REGISTRY = ArchetypeRegistry()


# ---------------------------------------------------------------------------
# Central Course-Lens Dispatcher
# ---------------------------------------------------------------------------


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


def _resolve_target_d(settings: Mapping[str, Any]) -> float:
    raw_d = settings.get("difficulty")
    if raw_d is not None and str(raw_d).strip() != "":
        try:
            return max(0.0, min(25.0, float(raw_d)))
        except (TypeError, ValueError):
            pass
    tier = str(settings.get("difficulty_tier", "medium")).strip().lower()
    return {"easy": 3.0, "medium": 12.0, "hard": 21.0}.get(tier, 10.0)


@dataclass(frozen=True)
class _CandidatePlan:
    archetype: QuestionArchetype
    modifiers: tuple[ModifierDef, ...]
    topic_d_lo: float
    topic_d_hi: float
    course_d_lo: float
    course_d_hi: float
    weight: float


def enumerate_topic_candidates(
    type_id: str,
    target_d: float,
    *,
    settings: Mapping[str, Any] | None = None,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    used_archetypes: Mapping[str, int] | None = None,
) -> list[_CandidatePlan]:
    """Enumerate valid ``(archetype, modifier_subset)`` plans and smooth weights."""
    cfg = settings or {}
    view = registry.get_topic_view(type_id)
    base_lens = registry.get_lens(view.course_lens_id)
    lens = view.effective_lens(base_lens)
    explicit_allowed, explicit_denied = _parse_skill_flags(cfg)

    eligible_archs = [
        a
        for a in registry.archetypes_for_topic(type_id)
        if a.generator_fn is not None
        and lens.permits_skills(
            a.required_skills,
            explicit_allowed=explicit_allowed,
            explicit_denied=explicit_denied,
        )
    ]
    if not eligible_archs:
        return []

    plans: list[_CandidatePlan] = []
    used_counts = used_archetypes or {}

    for arch in eligible_archs:
        # Collect permitted modifiers for this archetype under this topic + settings.
        compat_mods: list[ModifierDef] = []
        for mid in sorted(arch.compatible_modifiers):
            if mid not in registry._modifiers:
                continue
            if view.allowed_modifiers is not None and mid not in view.allowed_modifiers:
                continue
            if mid in view.disallowed_modifiers:
                continue
            mod = registry.get_modifier(mid)
            if not mod.is_enabled(cfg):
                continue
            if not lens.permits_skills(
                mod.skills_added,
                explicit_allowed=explicit_allowed,
                explicit_denied=explicit_denied,
            ):
                continue
            compat_mods.append(mod)

        # Build modifier subsets: empty, singles, and (when max_modifiers >= 2) pairs.
        subsets: list[tuple[ModifierDef, ...]] = [()]
        if view.max_modifiers >= 1:
            for m in compat_mods:
                subsets.append((m,))
        if view.max_modifiers >= 2 and len(compat_mods) >= 2:
            for i in range(len(compat_mods)):
                for j in range(i + 1, len(compat_mods)):
                    m1, m2 = compat_mods[i], compat_mods[j]
                    # Prime irreducible cannot combine with iterated factoring.
                    pair_ids = {m1.modifier_id, m2.modifier_id}
                    if "mod_prime_irreducible" in pair_ids and "mod_iterated_factoring" in pair_ids:
                        continue
                    subsets.append((m1, m2))

        arch_weight = float(view.archetype_weights.get(arch.archetype_id, arch.base_weight))
        # Batch anti-repetition penalty for already-picked archetypes.
        rep = int(used_counts.get(arch.archetype_id, 0))
        rep_mult = 1.0 if rep == 0 else (0.18 ** rep)

        # Track per-archetype plans so modifier explosion cannot drown out simpler archetypes.
        arch_plans: list[_CandidatePlan] = []
        for mod_tuple in subsets:
            span = arch.achievable_course_d(lens, mod_tuple)
            if span is None:
                continue
            c_lo, c_hi = span
            t_lo = view.to_topic_d(c_lo)
            t_hi = view.to_topic_d(c_hi)
            # Distance from target_d to the achievable [t_lo, t_hi] interval.
            if t_lo <= target_d <= t_hi:
                dist = 0.0
                # Mild preference for target_d near the sweet spot of the interval
                # so low D stays clean (0 modifiers) and high D pulls in modifiers.
                mid = 0.5 * (t_lo + t_hi)
                spread = max(3.2, 0.55 * (t_hi - t_lo) + 2.2)
                w = math.exp(-0.5 * ((target_d - mid) / spread) ** 2)
            else:
                dist = min(abs(target_d - t_lo), abs(target_d - t_hi))
                # Hard-reject plans that are way outside the target band (prevents
                # trivial forms leaking to D=25 or hard forms leaking to D=0).
                if dist > 6.5:
                    continue
                w = math.exp(-0.5 * (dist / 2.2) ** 2) * 0.45

            # At very low D (< 4), strongly discourage extra modifiers unless needed.
            if target_d < 4.0 and mod_tuple:
                w *= 0.08
            # Prime irreducible should stay a realistic minority (~12-18%), never dominating.
            if any(m.modifier_id == "mod_prime_irreducible" for m in mod_tuple):
                w *= 0.25 if target_d >= 7.0 else 0.0
            if w <= 1e-6:
                continue
            arch_plans.append(
                _CandidatePlan(
                    archetype=arch,
                    modifiers=mod_tuple,
                    topic_d_lo=t_lo,
                    topic_d_hi=t_hi,
                    course_d_lo=c_lo,
                    course_d_hi=c_hi,
                    weight=w,
                )
            )

        if not arch_plans:
            continue
        # Normalize within the archetype so adding 6 modifiers doesn't give one
        # archetype 7x the selection share of a clean 0-modifier archetype.
        sub_tot = sum(p.weight for p in arch_plans)
        max_sub = max(p.weight for p in arch_plans)
        norm_scale = (arch_weight * rep_mult * max_sub) / sub_tot
        for p in arch_plans:
            plans.append(
                _CandidatePlan(
                    archetype=p.archetype,
                    modifiers=p.modifiers,
                    topic_d_lo=p.topic_d_lo,
                    topic_d_hi=p.topic_d_hi,
                    course_d_lo=p.course_d_lo,
                    course_d_hi=p.course_d_hi,
                    weight=p.weight * norm_scale,
                )
            )

    # Graceful fallback: if strict 6.5-unit distance window excluded everything
    # (e.g., an ultra-narrow topic at D=0 or D=25), pick the closest achievable plans.
    if not plans:
        fallback: list[tuple[float, _CandidatePlan]] = []
        for arch in eligible_archs:
            span = arch.achievable_course_d(lens, ())
            if span is None:
                continue
            c_lo, c_hi = span
            t_lo, t_hi = view.to_topic_d(c_lo), view.to_topic_d(c_hi)
            dist = 0.0 if t_lo <= target_d <= t_hi else min(abs(target_d - t_lo), abs(target_d - t_hi))
            fallback.append(
                (
                    dist,
                    _CandidatePlan(
                        archetype=arch,
                        modifiers=(),
                        topic_d_lo=t_lo,
                        topic_d_hi=t_hi,
                        course_d_lo=c_lo,
                        course_d_hi=c_hi,
                        weight=1.0 / (1.0 + dist),
                    ),
                )
            )
        fallback.sort(key=lambda pair: pair[0])
        if fallback:
            min_dist = fallback[0][0]
            plans = [p for d, p in fallback if d <= min_dist + 3.0]

    return plans


def _weighted_choice(plans: Sequence[_CandidatePlan], rng: random.Random) -> _CandidatePlan:
    total = sum(max(0.0, p.weight) for p in plans)
    if total <= 0.0:
        return plans[0]
    pick = rng.random() * total
    acc = 0.0
    for p in plans:
        acc += max(0.0, p.weight)
        if pick <= acc:
            return p
    return plans[-1]


def generate_for_topic_from_archetypes(
    type_id: str,
    settings: Mapping[str, Any] | None = None,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> list[Question]:
    """Generate a batch of :class:`Question` objects for ``type_id`` via Course-Lens."""
    cfg = dict(settings or {})
    count = max(1, int(cfg.get("count", 10)))
    include_answer_key = bool(cfg.get("include_answer_key", False))
    target_d = _resolve_target_d(cfg)

    view = registry.get_topic_view(type_id)
    base_lens = registry.get_lens(view.course_lens_id)
    lens = view.effective_lens(base_lens)
    target_course_d = view.to_course_d(target_d)

    used_archetypes: dict[str, int] = dict(cfg.get("_batch_used_forms") or {})
    used_contexts: dict[str, set[str]] = (
        cfg["_batch_used_contexts"]
        if isinstance(cfg.get("_batch_used_contexts"), dict)
        else {}
    )
    seen_prompts: set[str] = set()

    questions: list[Question] = []
    for idx in range(count):
        item_cfg = dict(cfg)
        item_cfg["_batch_index"] = int(cfg.get("_batch_index", 0)) + idx
        item_cfg["_batch_used_contexts"] = used_contexts
        rng = resolve_rng(item_cfg, salt=f"archetype:{type_id}:d={target_d:.3f}")

        inst: QuestionInstance | None = None
        chosen_plan: _CandidatePlan | None = None
        best_fallback: tuple[float, QuestionInstance, _CandidatePlan] | None = None
        for attempt in range(16):
            plans = enumerate_topic_candidates(
                type_id,
                target_d,
                settings=item_cfg,
                registry=registry,
                used_archetypes=used_archetypes,
            )
            if not plans:
                raise RuntimeError(
                    f"No eligible QuestionArchetypes registered for topic {type_id!r}"
                )
            plan = _weighted_choice(plans, rng)
            mod_ids = frozenset(m.modifier_id for m in plan.modifiers)
            extra_cost = sum(float(m.delta_c_extra) for m in plan.modifiers)
            c_num_target = lens.target_c_num(
                target_course_d,
                c_core=plan.archetype.c_core,
                c_extra=extra_cost,
                c_num_range=plan.archetype.c_num_range,
            )
            # If earlier draws overshot max_c_num, tighten c_num_target downward.
            if attempt >= 3:
                shrink = 0.85 ** (attempt - 2)
                lo_n = float(plan.archetype.c_num_range[0])
                c_num_target = lo_n + (c_num_target - lo_n) * shrink
            assert plan.archetype.generator_fn is not None
            cand = plan.archetype.generator_fn(c_num_target, mod_ids, rng, item_cfg)

            overshoot = max(0.0, float(cand.intrinsic.c_num) - float(lens.max_c_num))
            dup_pen = 5.0 if cand.prompt_latex in seen_prompts else 0.0
            score = overshoot * 10.0 + dup_pen
            if best_fallback is None or score < best_fallback[0]:
                best_fallback = (score, cand, plan)

            if lens.is_within_ceiling(cand.intrinsic) and cand.prompt_latex not in seen_prompts:
                chosen_plan = plan
                inst = cand
                break

        if inst is None and best_fallback is not None:
            _, inst, chosen_plan = best_fallback

        assert inst is not None and chosen_plan is not None
        seen_prompts.add(inst.prompt_latex)
        used_archetypes[inst.archetype_id] = used_archetypes.get(inst.archetype_id, 0) + 1

        course_d = lens.project(inst.intrinsic)
        topic_d = view.to_topic_d(course_d)
        friction, _ = compute_math_friction(inst.prompt_latex, inst.answer_latex)

        # Populate both archetype-native metadata and compositional effort parity fields.
        meta: dict[str, Any] = {
            "engine": "question_archetype_v1",
            "archetype_id": inst.archetype_id,
            "form_id": inst.archetype_id,
            "sub_form": inst.sub_form or inst.archetype_id,
            "context_id": inst.context_id or inst.archetype_id,
            "modifiers": list(inst.modifiers),
            "knobs": dict(inst.knobs),
            "intrinsic_difficulty": inst.intrinsic.to_dict(),
            "course_lens": lens.lens_id,
            "course_projected_d": course_d,
            "topic_projected_d": topic_d,
            "target_d": round(target_d, 3),
            "form_d_cost": round(float(inst.intrinsic.c_core), 3),
            "modifier_cost": round(float(inst.intrinsic.c_extra), 3),
            "material_d": round(float(inst.intrinsic.c_num), 3),
            "math_friction": friction,
            "compositional_effort": topic_d,
            "skills_used": sorted(inst.intrinsic.skills_used),
            "source_refs": list(chosen_plan.archetype.source_refs),
        }
        questions.append(
            Question(
                id=f"{type_id}_{idx + 1}",
                topic=type_id,
                prompt_latex=inst.prompt_latex,
                prompt_text=inst.prompt_text,
                answer_latex=(inst.answer_latex if include_answer_key else None),
                metadata=meta,
            )
        )

    if isinstance(cfg.get("_batch_used_forms"), dict):
        cfg["_batch_used_forms"].update(used_archetypes)

    return questions
