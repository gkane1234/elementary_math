"""Deterministic micro-harness for QuestionArchetypes and Topic/Course-Lens coverage.

Provides automated, repeatable checks that run *without* an LLM so both the
Architect (catalog/taxonomy design) and the atomic Coder (per-archetype
implementation) are verified before review:

1. :func:`audit_archetype`:
   - Isolated deterministic seeding (immune to global ``random``).
   - LaTeX brace/delimiter/control-char sanity on prompts & answers.
   - Pool breadth (distinct prompts across draws, catching singleton traps).
   - Monotonic ``intrinsic.c_num`` scaling from ``c_num_range[0]`` to ``c_num_range[1]``.
   - Per-modifier compatibility & optional CAS/SymPy oracle verification.
2. :func:`audit_topic_coverage`:
   - Full ``D = 0..25`` candidate coverage under the topic's CourseLens.
   - Strict prerequisite / ``max_c_num`` ceiling enforcement.
   - Monotonic projected difficulty climb across the D ladder.
   - Same-D batch uniqueness and structural spread.
3. :func:`audit_course_lens_separation`:
   - Verifies that an identical course-agnostic instance projects strictly
     harder in an earlier course (e.g. Algebra 1) than in a later course
     (e.g. Algebra 2 or Precalculus).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
import random
import re
from typing import Any

from .schema import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    QuestionArchetype,
    QuestionInstance,
    enumerate_topic_candidates,
    generate_for_topic_from_archetypes,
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


@dataclass
class ArchetypeAuditResult:
    archetype_id: str
    passed: bool
    unique_prompts: int
    total_draws: int
    low_c_num_mean: float
    high_c_num_mean: float
    modifiers_tested: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class TopicCoverageAuditResult:
    type_id: str
    course_lens: str
    passed: bool
    archetype_count: int
    d_ladder_means: dict[int, float] = field(default_factory=dict)
    seen_archetypes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def audit_archetype(
    arch: QuestionArchetype,
    *,
    verify_fn: Callable[[QuestionInstance], None] | None = None,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    num_draws: int = 20,
    min_unique: int = 12,
    test_modifiers: bool = True,
) -> ArchetypeAuditResult:
    """Run the deterministic micro-harness on a single QuestionArchetype."""
    errors: list[str] = []
    if arch.generator_fn is None:
        return ArchetypeAuditResult(
            archetype_id=arch.archetype_id,
            passed=False,
            unique_prompts=0,
            total_draws=0,
            low_c_num_mean=0.0,
            high_c_num_mean=0.0,
            errors=["generator_fn is None"],
        )

    lo_num, hi_num = arch.c_num_range
    mid_num = 0.5 * (lo_num + hi_num)

    # 1. Deterministic seeding isolated from global random.
    random.seed(1111)
    inst_a = arch.generator_fn(mid_num, frozenset(), random.Random(4242), {})
    random.seed(999999)
    _ = [random.random() for _ in range(17)]
    inst_b = arch.generator_fn(mid_num, frozenset(), random.Random(4242), {})
    if (
        inst_a.prompt_latex != inst_b.prompt_latex
        or inst_a.answer_latex != inst_b.answer_latex
        or inst_a.intrinsic != inst_b.intrinsic
    ):
        errors.append("non-deterministic output for identical RNG seed")

    # 2. Sweep low, mid, and high c_num targets for breadth, LaTeX, CAS, and monotonicity.
    low_vals: list[float] = []
    high_vals: list[float] = []
    prompts: set[str] = set()
    for idx in range(num_draws):
        if idx < num_draws // 3:
            target = lo_num
            bucket = low_vals
        elif idx >= (2 * num_draws) // 3:
            target = hi_num
            bucket = high_vals
        else:
            target = mid_num
            bucket = None
        inst = arch.generator_fn(target, frozenset(), random.Random(1000 + idx), {})
        prompts.add(inst.prompt_latex)
        if bucket is not None:
            bucket.append(float(inst.intrinsic.c_num))
        if not inst.prompt_text.strip():
            errors.append(f"empty prompt_text at draw {idx}")
        if "\\" in inst.prompt_text:
            errors.append(f"raw backslash in prompt_text at draw {idx}: {inst.prompt_text!r}")
        for label, tex in (("prompt_latex", inst.prompt_latex), ("answer_latex", inst.answer_latex)):
            err = validate_latex_basic(tex)
            if err:
                errors.append(f"{label} invalid at draw {idx}: {err}")
        if abs(float(inst.intrinsic.c_core) - float(arch.c_core)) > 1e-6:
            errors.append(
                f"c_core mismatch: instance={inst.intrinsic.c_core} vs arch={arch.c_core}"
            )
        if verify_fn is not None:
            try:
                verify_fn(inst)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"verify_fn failed at draw {idx} ({inst.prompt_text!r}): {exc}")

    if len(prompts) < min_unique:
        errors.append(f"narrow pool: only {len(prompts)}/{num_draws} unique prompts (< {min_unique})")

    low_mean = sum(low_vals) / max(1, len(low_vals))
    high_mean = sum(high_vals) / max(1, len(high_vals))
    if hi_num > lo_num + 0.5 and high_mean <= low_mean + 0.25:
        errors.append(
            f"flat c_num scaling: low_mean={low_mean:.2f} vs high_mean={high_mean:.2f}"
        )

    # 3. Test every compatible modifier individually.
    mods_tested: list[str] = []
    if test_modifiers:
        for mid in sorted(arch.compatible_modifiers):
            if mid not in registry._modifiers:
                errors.append(f"unregistered compatible modifier {mid!r}")
                continue
            mods_tested.append(mid)
            for s_idx in range(3):
                inst = arch.generator_fn(mid_num, frozenset({mid}), random.Random(5000 + s_idx), {})
                if mid not in inst.modifiers:
                    errors.append(f"modifier {mid!r} requested but omitted from inst.modifiers")
                if inst.intrinsic.c_extra <= 0.0:
                    errors.append(f"modifier {mid!r} did not contribute positive c_extra")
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
        low_c_num_mean=round(low_mean, 2),
        high_c_num_mean=round(high_mean, 2),
        modifiers_tested=mods_tested,
        errors=errors,
    )


def audit_topic_coverage(
    type_id: str,
    *,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
    d_ladder: Sequence[int] = (0, 5, 10, 15, 20, 25),
    draws_per_d: int = 5,
    verify_fn: Callable[[QuestionInstance], None] | None = None,
) -> TopicCoverageAuditResult:
    """Verify full D=0..25 coverage, course ceilings, and monotonic climb for ``type_id``."""
    errors: list[str] = []
    view = registry.get_topic_view(type_id)
    lens = view.effective_lens(registry.get_lens(view.course_lens_id))
    archs = registry.archetypes_for_topic(type_id)
    if not archs:
        return TopicCoverageAuditResult(
            type_id=type_id,
            course_lens=lens.lens_id,
            passed=False,
            archetype_count=0,
            errors=[f"no archetypes tagged for {type_id!r}"],
        )

    # 1. Every integer D in 0..25 must have >=1 candidate.
    for d_int in range(26):
        cands = enumerate_topic_candidates(type_id, float(d_int), registry=registry)
        if not cands:
            errors.append(f"dead difficulty band: D={d_int} has 0 eligible candidates")

    # 2. Sample batches across d_ladder and verify ceilings, uniqueness, and climb.
    d_means: dict[int, float] = {}
    seen_archs: set[str] = set()
    for d_val in d_ladder:
        qs = generate_for_topic_from_archetypes(
            type_id,
            {
                "difficulty": d_val,
                "count": draws_per_d,
                "seed": 7000 + int(d_val) * 31,
                "include_answer_key": True,
            },
            registry=registry,
        )
        if len(qs) != draws_per_d:
            errors.append(f"D={d_val}: expected {draws_per_d} questions, got {len(qs)}")
            continue
        unique_p = {q.prompt_latex for q in qs}
        if len(unique_p) < draws_per_d:
            errors.append(f"D={d_val}: duplicate prompts in batch ({len(unique_p)}/{draws_per_d})")

        proj_vals: list[float] = []
        for q in qs:
            meta = q.metadata or {}
            seen_archs.add(str(meta.get("archetype_id") or ""))
            intr = meta.get("intrinsic_difficulty") or {}
            c_num = float(intr.get("c_num", 0.0))
            if c_num > lens.max_c_num + 0.75:
                errors.append(
                    f"D={d_val}: c_num={c_num:.2f} exceeded lens max_c_num={lens.max_c_num}"
                )
            skills = set(meta.get("skills_used") or [])
            forbidden_hit = skills & set(lens.forbidden_skills)
            if forbidden_hit:
                errors.append(
                    f"D={d_val}: forbidden skills {sorted(forbidden_hit)} leaked into {type_id}"
                )
            proj_vals.append(float(meta.get("topic_projected_d", 0.0)))
            for label, tex in (("prompt_latex", q.prompt_latex), ("answer_latex", q.answer_latex or "")):
                err = validate_latex_basic(tex)
                if err:
                    errors.append(f"D={d_val} {label} invalid: {err}")
        d_means[int(d_val)] = round(sum(proj_vals) / max(1, len(proj_vals)), 2)

    ladder_vals = [d_means[int(d)] for d in d_ladder if int(d) in d_means]
    if len(ladder_vals) >= 2:
        if ladder_vals[-1] <= ladder_vals[0] + 4.0:
            errors.append(
                f"weak D climb: D={d_ladder[0]} ({ladder_vals[0]}) -> D={d_ladder[-1]} ({ladder_vals[-1]})"
            )
        for idx in range(len(ladder_vals) - 1):
            if ladder_vals[idx + 1] < ladder_vals[idx] - 1.5:
                errors.append(
                    f"difficulty inversion: D={d_ladder[idx]} ({ladder_vals[idx]}) > "
                    f"D={d_ladder[idx + 1]} ({ladder_vals[idx + 1]})"
                )

    return TopicCoverageAuditResult(
        type_id=type_id,
        course_lens=lens.lens_id,
        passed=len(errors) == 0,
        archetype_count=len(archs),
        d_ladder_means=d_means,
        seen_archetypes=sorted(seen_archs),
        errors=errors,
    )


def audit_course_lens_separation(
    easier_course_lens_id: str,
    harder_course_lens_id: str,
    *,
    archetype_id: str,
    c_num: float = 2.0,
    modifiers: frozenset[str] = frozenset(),
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> dict[str, Any]:
    """Verify an identical QuestionInstance projects higher D in the earlier course."""
    arch = registry.get_archetype(archetype_id)
    assert arch.generator_fn is not None
    inst = arch.generator_fn(c_num, modifiers, random.Random(31415), {})
    lens_early = registry.get_lens(easier_course_lens_id)
    lens_late = registry.get_lens(harder_course_lens_id)
    d_early = lens_early.project_raw(inst.intrinsic)
    d_late = lens_late.project_raw(inst.intrinsic)
    return {
        "archetype_id": archetype_id,
        "prompt_latex": inst.prompt_latex,
        "intrinsic": inst.intrinsic.to_dict(),
        "early_lens": easier_course_lens_id,
        "early_d": round(d_early, 2),
        "late_lens": harder_course_lens_id,
        "late_d": round(d_late, 2),
        "delta": round(d_early - d_late, 2),
        "passed": d_early > d_late + 0.5,
    }
