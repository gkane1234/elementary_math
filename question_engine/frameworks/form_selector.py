"""Decoupled 3-axis difficulty budgeting, soft-D form selection, and overlap policy.

Provides a reusable, deterministic selection layer for all question frameworks:

1. **Three orthogonal axes** with constrained random budget splits:
   - ``core``: in-topic conceptual/structural depth (bounded so one gimmick cannot
     hijack high D, e.g. avoiding 5-nested chain rules).
   - ``material``: numeric messiness or taught function/vocabulary palette
     (capped so a trivial concept cannot fake high D with absurd numbers).
   - ``composition``: curriculum-relative prerequisite/corequisite/overlap twists
     (old prereqs cheap, recent same-chapter coreqs meaningful, external overlaps
     strictly opt-in).
2. **Smooth overlapping soft-D curves** (Gaussian bell around ``d_cost`` with
   ``d_spread``) instead of brittle ``if d < 5 / 10 / 15`` step cutoffs.
3. **Explicit skill / overlap gating** via ``resolve_skill_policy`` so standalone
   topics stay clean while callers can opt into specific prereq/coreq/overlap
   skills (``allowed_overlaps``, ``allow_<skill>``, ``prereq_caps``, ``hybrid``).
4. **Live quality-weight integration & batch anti-repetition** so worksheets at
   a fixed D spread across distinct eligible forms before repeating.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import hashlib
import math
import random
import re
from typing import Any, Literal

from question_engine.frameworks.difficulty_budget import (
    clamp_difficulty,
    parse_optional_prereq_cap,
)

AxisName = Literal["core", "material", "composition"]
SkillRelation = Literal["core", "recent_coreq", "old_prereq", "external_overlap"]

SKILL_RELATION_COST_MULTIPLIERS: dict[SkillRelation, float] = {
    "core": 1.0,
    "recent_coreq": 0.75,
    "old_prereq": 0.25,
    "external_overlap": 1.0,
}

_LIVE_QUALITY_BETA = 0.65


@dataclass(frozen=True)
class FormSpec:
    """Declarative mathematical structure with a smooth soft-D weight curve."""

    form_id: str
    d_cost: float
    d_spread: float = 5.5
    d_min: float | None = None
    d_max: float | None = None
    base_weight: float = 1.0
    axis: AxisName = "core"
    skill_relation: SkillRelation = "core"
    required_skills: frozenset[str] = frozenset()
    tags: frozenset[str] = frozenset()

    @property
    def effective_cost(self) -> float:
        mult = SKILL_RELATION_COST_MULTIPLIERS.get(self.skill_relation, 1.0)
        return round(max(0.0, float(self.d_cost)) * mult, 3)


@dataclass(frozen=True)
class ModifierSpec:
    """Composable optional twist or prereq/coreq/overlap add-on."""

    modifier_id: str
    d_cost: float
    d_spread: float = 5.0
    d_min: float = 0.0
    d_max: float | None = None
    base_weight: float = 1.0
    axis: AxisName = "composition"
    skill_relation: SkillRelation = "recent_coreq"
    required_skills: frozenset[str] = frozenset()
    compatible_forms: frozenset[str] | None = None
    tags: frozenset[str] = frozenset()

    @property
    def effective_cost(self) -> float:
        mult = SKILL_RELATION_COST_MULTIPLIERS.get(self.skill_relation, 1.0)
        return round(max(0.0, float(self.d_cost)) * mult, 3)


@dataclass(frozen=True)
class SkillPolicy:
    """Resolved skill/overlap permissions for a single generation call."""

    allowed_skills: frozenset[str] = frozenset()
    denied_skills: frozenset[str] = frozenset()
    explicit_overlaps: frozenset[str] = frozenset()
    prereq_caps: dict[str, float] = field(default_factory=dict)
    allow_external_overlaps: bool = False

    def permits(
        self,
        *,
        skill_relation: SkillRelation,
        required_skills: frozenset[str],
        d_cost: float = 0.0,
    ) -> bool:
        """Return True iff a form or modifier is permitted under this policy."""
        if skill_relation == "external_overlap":
            if not self.allow_external_overlaps:
                return False
            # If caller named explicit overlaps (and did not set global hybrid=True),
            # require at least one required skill to be explicitly opted in.
            if required_skills and self.explicit_overlaps:
                if not required_skills.issubset(self.allowed_skills):
                    return False

        for skill in required_skills:
            if skill in self.denied_skills:
                return False
            cap = self.prereq_caps.get(skill)
            if cap is not None:
                if cap <= 0.0 or (d_cost > 0.0 and d_cost > cap + 1e-9):
                    return False
            if skill not in self.allowed_skills:
                return False
        return True


@dataclass(frozen=True)
class DifficultySplit:
    """Constrained random decomposition of target D across 3 orthogonal axes."""

    target_d: float
    core_d: float
    material_d: float
    composition_d: float

    def to_metadata(self) -> dict[str, float]:
        return {
            "target_d": round(self.target_d, 3),
            "core_d": round(self.core_d, 3),
            "material_d": round(self.material_d, 3),
            "composition_d": round(self.composition_d, 3),
        }


def _parse_skill_collection(raw: Any) -> set[str]:
    if not raw:
        return set()
    if isinstance(raw, str):
        return {part.strip() for part in raw.replace(";", ",").split(",") if part.strip()}
    if isinstance(raw, Iterable):
        return {str(item).strip() for item in raw if str(item).strip()}
    return set()


def resolve_skill_policy(
    settings: Mapping[str, Any] | None = None,
    *,
    default_skills: Iterable[str] = (),
    recent_coreqs: Iterable[str] = (),
    old_prereqs: Iterable[str] = (),
) -> SkillPolicy:
    """Build a ``SkillPolicy`` from topic defaults and explicit caller settings.

    Standalone topic mode (default) allows ``default_skills``, ``recent_coreqs``,
    and ``old_prereqs`` declared by the topic, while blocking ``external_overlap``
    forms unless the caller opts in via ``hybrid=True``, ``allowed_overlaps``,
    or ``include_overlaps``. Explicit ``allow_<skill>=False`` or
    ``prereq_caps[skill] == 0`` always excludes that skill.
    """
    cfg = settings or {}
    allowed: set[str] = set()
    for group in (default_skills, recent_coreqs, old_prereqs):
        for s in group:
            s_clean = str(s).strip()
            if s_clean:
                allowed.add(s_clean)

    denied: set[str] = set()
    explicit_overlaps: set[str] = set()

    for key in ("allowed_prereqs", "allowed_coreqs"):
        allowed.update(_parse_skill_collection(cfg.get(key)))

    for key in ("allowed_overlaps", "include_overlaps"):
        overlaps = _parse_skill_collection(cfg.get(key))
        explicit_overlaps.update(overlaps)
        allowed.update(overlaps)

    for key in ("excluded_skills", "disallowed_skills"):
        denied.update(_parse_skill_collection(cfg.get(key)))

    # Support boolean allow_<skill> toggles (matches derivatives.py convention).
    for key, val in cfg.items():
        if not isinstance(key, str) or not key.startswith("allow_") or not isinstance(val, bool):
            continue
        skill = key[len("allow_") :].strip()
        if not skill:
            continue
        if val:
            allowed.add(skill)
            explicit_overlaps.add(skill)
        else:
            denied.add(skill)

    raw_caps = cfg.get("prereq_caps")
    caps: dict[str, float] = {}
    if isinstance(raw_caps, Mapping):
        for k, v in raw_caps.items():
            parsed = parse_optional_prereq_cap(v)
            if parsed is not None:
                caps[str(k).strip()] = parsed

    hybrid_flag = bool(cfg.get("hybrid", False))
    allow_external = hybrid_flag or bool(explicit_overlaps)

    allowed.difference_update(denied)
    return SkillPolicy(
        allowed_skills=frozenset(allowed),
        denied_skills=frozenset(denied),
        explicit_overlaps=frozenset(explicit_overlaps),
        prereq_caps=caps,
        allow_external_overlaps=allow_external,
    )


def resolve_rng(
    settings: Mapping[str, Any] | None = None,
    *,
    salt: str = "",
) -> random.Random:
    """Return an isolated deterministic ``random.Random`` for a generation call.

    When ``settings["seed"]`` is set, derives a reproducible stream from
    ``(seed, _batch_index, salt)`` without touching module-level ``random``.
    When unseeded, forks from ``random.getrandbits(64)`` so callers that
    seeded global ``random`` externally remain reproducible.
    """
    cfg = settings or {}
    raw_seed = cfg.get("seed")
    if raw_seed is not None:
        batch_idx = cfg.get("_batch_index", 0)
        payload = f"{raw_seed}:{batch_idx}:{salt}".encode("utf-8")
        digest = hashlib.sha256(payload).digest()
        return random.Random(int.from_bytes(digest[:8], "big"))
    return random.Random(random.getrandbits(64))


def split_difficulty_budget(
    target_d: float,
    *,
    rng: random.Random,
    allow_composition: bool = True,
    core_share_bounds: tuple[float, float] = (0.45, 0.80),
    material_share_bounds: tuple[float, float] = (0.12, 0.35),
    composition_share_bounds: tuple[float, float] = (0.0, 0.35),
    core_cap: float | None = None,
    material_cap: float | None = None,
    composition_cap: float | None = None,
) -> DifficultySplit:
    """Draw a constrained random 3-axis budget split summing near ``target_d``.

    Prevents axis-substitution hacking:
    - ``core`` always receives at least ``core_share_bounds[0] * target_d``
      (unless ``core_cap`` is explicitly lower, in which case overflow goes
      into ``composition`` and ``material`` within their caps).
    - ``material`` is capped by ``material_share_bounds[1] * target_d`` (and
      optional ``material_cap``) so trivial concepts cannot fake high D via
      absurdly large numbers.
    - ``composition`` receives ``0`` when ``allow_composition`` is False.
    """
    d = clamp_difficulty(target_d)
    if d <= 0.0:
        return DifficultySplit(target_d=0.0, core_d=0.0, material_d=0.0, composition_d=0.0)

    c_lo, c_hi = max(0.0, core_share_bounds[0]), min(1.0, core_share_bounds[1])
    m_lo, m_hi = max(0.0, material_share_bounds[0]), min(1.0, material_share_bounds[1])
    comp_lo, comp_hi = (
        (max(0.0, composition_share_bounds[0]), min(1.0, composition_share_bounds[1]))
        if allow_composition
        else (0.0, 0.0)
    )

    # Sample composition share first (bounded so core+material remain feasible),
    # then material share, then core receives the remainder within [c_lo, c_hi].
    comp_hi_eff = min(comp_hi, max(0.0, 1.0 - c_lo - m_lo))
    comp_lo_eff = min(comp_lo, comp_hi_eff)
    comp_share = rng.uniform(comp_lo_eff, comp_hi_eff) if comp_hi_eff > comp_lo_eff else comp_lo_eff

    rem_after_comp = max(0.0, 1.0 - comp_share)
    m_lo_eff = max(m_lo, rem_after_comp - c_hi)
    m_hi_eff = min(m_hi, rem_after_comp - c_lo)
    if m_lo_eff > m_hi_eff:
        m_share = min(m_hi, max(m_lo, rem_after_comp * 0.3))
    else:
        m_share = rng.uniform(m_lo_eff, m_hi_eff)

    c_share = max(0.0, 1.0 - comp_share - m_share)

    core_d = d * c_share
    material_d = d * m_share
    comp_d = d * comp_share

    # Apply explicit per-axis caps (e.g. capping core nesting depth) and spill
    # excess into composition first, then material (still respecting their caps).
    if core_cap is not None and core_d > core_cap:
        spill = core_d - core_cap
        core_d = max(0.0, float(core_cap))
        if allow_composition:
            comp_room = max(0.0, (composition_cap if composition_cap is not None else d * comp_hi) - comp_d)
            take = min(spill, comp_room)
            comp_d += take
            spill -= take
        mat_room = max(0.0, (material_cap if material_cap is not None else d * m_hi) - material_d)
        material_d += min(spill, mat_room)

    if material_cap is not None and material_d > material_cap:
        material_d = max(0.0, float(material_cap))
    if composition_cap is not None and comp_d > composition_cap:
        comp_d = max(0.0, float(composition_cap))

    return DifficultySplit(
        target_d=d,
        core_d=round(core_d, 3),
        material_d=round(material_d, 3),
        composition_d=round(comp_d, 3),
    )


def soft_d_weight(
    d: float,
    d_cost: float,
    d_spread: float = 5.5,
    *,
    d_min: float | None = None,
    d_max: float | None = None,
) -> float:
    """Compute a smooth overlapping bell weight for ``d`` around ``d_cost``.

    - Returns ``0.0`` strictly outside ``[d_min, d_max]`` when those bounds are set.
    - Uses a Gaussian bell ``exp(-0.5 * ((d - d_cost) / sigma)^2)`` where
      ``sigma = max(1.0, d_spread / 1.5)``.
    - For open-ended top-tier forms (``d_max is None``) when ``d >= d_cost``,
      decays gently toward a floor of ``0.55`` so top-D never collapses to a
      single form.
    """
    val = max(0.0, float(d))
    if d_min is not None and val < float(d_min) - 1e-9:
        return 0.0
    if d_max is not None and val > float(d_max) + 1e-9:
        return 0.0
    sigma = max(1.0, float(d_spread) / 1.5)
    delta = val - float(d_cost)
    if d_max is None and delta >= 0.0:
        return max(0.55, math.exp(-0.5 * (delta / (sigma * 2.0)) ** 2))
    return math.exp(-0.5 * (delta / sigma) ** 2)


def _live_quality_multiplier(
    form_id: str,
    quality_weights: Mapping[str, float] | None,
) -> float:
    qw = quality_weights
    if qw is None:
        try:
            from question_engine.frameworks.primitives.openstax_form_catalogs import (
                current_live_quality_form_weights,
            )

            qw = current_live_quality_form_weights()
        except Exception:  # noqa: BLE001
            qw = None
    if not qw or form_id not in qw:
        return 1.0
    try:
        score = max(-4.0, min(4.0, float(qw[form_id])))
        return math.exp(_LIVE_QUALITY_BETA * score)
    except (TypeError, ValueError):
        return 1.0


def _weighted_choice(items: Sequence[Any], weights: Sequence[float], rng: random.Random) -> Any:
    total = sum(weights)
    if total <= 0.0:
        return items[rng.randrange(len(items))]
    pick = rng.random() * total
    acc = 0.0
    for item, w in zip(items, weights):
        acc += w
        if pick <= acc:
            return item
    return items[-1]


def select_form(
    forms: Sequence[FormSpec],
    *,
    d: float,
    rng: random.Random,
    skill_policy: SkillPolicy | None = None,
    used_form_counts: dict[str, int] | None = None,
    settings: Mapping[str, Any] | None = None,
    quality_weights: Mapping[str, float] | None = None,
    repeat_decay: float = 0.22,
) -> FormSpec:
    """Select one ``FormSpec`` using smooth overlapping soft-D weights.

    Respects ``skill_policy`` gating, live quality-rating weights, and optional
    batch anti-repetition (either via ``used_form_counts`` or via
    ``settings["_batch_used_forms"]`` populated by ``QuestionFramework``).
    """
    if not forms:
        raise ValueError("select_form requires at least one FormSpec")

    policy = skill_policy
    eligible = [
        f
        for f in forms
        if policy is None
        or policy.permits(
            skill_relation=f.skill_relation,
            required_skills=f.required_skills,
            d_cost=f.effective_cost,
        )
    ]
    if not eligible:
        # Never crash: fall back to pure core forms, then all forms.
        eligible = [f for f in forms if f.skill_relation == "core" and not f.required_skills] or list(forms)

    tracker = used_form_counts
    if tracker is None and isinstance(settings, dict):
        raw_tracker = settings.get("_batch_used_forms")
        if isinstance(raw_tracker, dict):
            tracker = raw_tracker

    weights: list[float] = []
    for f in eligible:
        w = soft_d_weight(d, f.d_cost, f.d_spread, d_min=f.d_min, d_max=f.d_max) * max(0.01, float(f.base_weight))
        if w > 0.0:
            w *= _live_quality_multiplier(f.form_id, quality_weights)
            if tracker:
                used = int(tracker.get(f.form_id, 0))
                if used > 0:
                    w *= max(0.02, float(repeat_decay)) ** used
        weights.append(w)

    if sum(weights) <= 0.0:
        # Closest eligible forms by distance to target d.
        ranked = sorted(eligible, key=lambda f: abs(f.d_cost - d))
        top = ranked[: min(3, len(ranked))]
        weights_fb = [1.0 / (1.0 + abs(f.d_cost - d)) for f in top]
        chosen = _weighted_choice(top, weights_fb, rng)
    else:
        chosen = _weighted_choice(eligible, weights, rng)

    if tracker is not None:
        tracker[chosen.form_id] = int(tracker.get(chosen.form_id, 0)) + 1
    return chosen


def select_modifiers(
    modifiers: Sequence[ModifierSpec],
    *,
    budget: float,
    d: float,
    rng: random.Random,
    form_id: str | None = None,
    skill_policy: SkillPolicy | None = None,
    max_modifiers: int = 2,
) -> list[ModifierSpec]:
    """Select ``0..max_modifiers`` compatible modifiers fitting within ``budget``."""
    if not modifiers or budget <= 0.0 or max_modifiers <= 0:
        return []

    policy = skill_policy
    pool = [
        m
        for m in modifiers
        if (m.compatible_forms is None or (form_id is not None and form_id in m.compatible_forms))
        and (
            policy is None
            or policy.permits(
                skill_relation=m.skill_relation,
                required_skills=m.required_skills,
                d_cost=m.effective_cost,
            )
        )
    ]

    remaining = float(budget)
    chosen: list[ModifierSpec] = []
    available = list(pool)

    while available and len(chosen) < max_modifiers:
        fitting = [
            m
            for m in available
            if m.effective_cost <= remaining + 1e-9
            and soft_d_weight(d, m.d_cost, m.d_spread, d_min=m.d_min, d_max=m.d_max) > 0.0
        ]
        if not fitting:
            break
        weights = [
            soft_d_weight(d, m.d_cost, m.d_spread, d_min=m.d_min, d_max=m.d_max)
            * max(0.01, float(m.base_weight))
            for m in fitting
        ]
        pick = _weighted_choice(fitting, weights, rng)
        chosen.append(pick)
        remaining = max(0.0, remaining - pick.effective_cost)
        available = [m for m in available if m.modifier_id != pick.modifier_id]
        # Stop probabilistically once we've spent most of the composition budget.
        if remaining < 1.0 or (len(chosen) >= 1 and rng.random() < 0.45):
            break

    return chosen


_LATEX_CMD_RE = re.compile(r"\\[A-Za-z]+")
_INT_TOKEN_RE = re.compile(r"-?\d+")
_ALPHA_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_MULTI_OP_RE = re.compile(r"(?:\+|\-|\\cdot|\\times|\\div)")


def compute_math_friction(
    prompt_latex: str = "",
    answer_latex: str = "",
) -> tuple[float, dict[str, Any]]:
    """Compute universal, deterministic mathematical friction in ``[0.0, 4.0]``.

    Purely derived from rendered prompt/answer tokens (integer magnitudes,
    operand count, fractions, radicals, negatives, operator count, and prose
    reading load) without any per-topic English keyword hacking.
    """
    p = str(prompt_latex or "")
    a = str(answer_latex or "")
    combined = f"{p} {a}"

    raw_nums = [int(x) for x in _INT_TOKEN_RE.findall(combined)]
    abs_nums = [abs(n) for n in raw_nums]
    max_abs = max(abs_nums) if abs_nums else 0
    num_count = len(raw_nums)
    distinct_nums = len(set(abs_nums))

    has_frac = (r"\frac" in combined) or ("/" in combined)
    has_radical = r"\sqrt" in combined
    has_negative = any(n < 0 for n in raw_nums)
    op_count = len(_MULTI_OP_RE.findall(combined))

    stripped_prose = _LATEX_CMD_RE.sub(" ", p)
    word_count = len(_ALPHA_WORD_RE.findall(stripped_prose))
    is_prose = (r"\text" in p) or word_count >= 5

    friction = 0.0
    if max_abs >= 10:
        friction += 0.25
    if max_abs >= 25:
        friction += 0.35
    if max_abs >= 100:
        friction += 0.45
    if max_abs >= 1000:
        friction += 0.45
    if max_abs >= 10000:
        friction += 0.30

    if num_count >= 4:
        friction += 0.30
    if distinct_nums >= 4:
        friction += 0.25
    if num_count >= 7:
        friction += 0.25

    if has_frac:
        friction += 0.45
    if has_radical:
        friction += 0.45
    if has_negative:
        friction += 0.25
    if op_count >= 2:
        friction += 0.35
    if is_prose:
        friction += 0.35 if word_count >= 12 else 0.20

    clamped = round(min(4.0, friction), 2)
    feats: dict[str, Any] = {
        "max_abs": max_abs,
        "num_count": num_count,
        "has_frac": has_frac,
        "has_radical": has_radical,
        "has_negative": has_negative,
        "op_count": op_count,
        "word_count": word_count,
        "is_prose": is_prose,
    }
    return clamped, feats


def compute_compositional_difficulty(
    form: FormSpec,
    modifiers: Sequence[ModifierSpec] = (),
    *,
    material_d: float = 0.0,
    prompt_latex: str = "",
    answer_latex: str = "",
) -> tuple[float, dict[str, Any]]:
    """Compute LLTM-style compositional difficulty from structural knobs + friction."""
    base = float(form.effective_cost)
    mod_cost = sum(float(m.effective_cost) for m in modifiers)
    friction, f_feats = compute_math_friction(prompt_latex, answer_latex)
    mat_bonus = min(2.0, 0.08 * max(0.0, float(material_d)))
    total = round(max(0.5, min(25.0, base + mod_cost + 0.65 * friction + mat_bonus)), 2)
    return total, {
        "form_id": form.form_id,
        "form_d_cost": round(base, 3),
        "modifier_cost": round(mod_cost, 3),
        "math_friction": friction,
        **f_feats,
    }


def build_form_metadata(
    form: FormSpec,
    split: DifficultySplit,
    *,
    modifiers: Sequence[ModifierSpec] = (),
    sub_form: str = "",
    context_id: str = "",
    prompt_latex: str = "",
    answer_latex: str = "",
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build standardized ``Question.metadata`` for compositional form generators."""
    comp_effort, feats = compute_compositional_difficulty(
        form,
        modifiers,
        material_d=split.material_d,
        prompt_latex=prompt_latex,
        answer_latex=answer_latex,
    )
    meta: dict[str, Any] = {
        "form_id": form.form_id,
        "sub_form": sub_form or form.form_id,
        "context_id": context_id,
        "modifiers": [m.modifier_id for m in modifiers],
        "form_d_cost": round(form.effective_cost, 3),
        "modifier_cost": feats["modifier_cost"],
        "compositional_effort": comp_effort,
        "math_friction": feats["math_friction"],
        **split.to_metadata(),
    }
    if extra:
        for k, v in extra.items():
            if k not in meta:
                meta[k] = v
    return meta

