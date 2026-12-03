"""Trig identity / equation skeletons — OpenStax Precalc §7.1–7.5.

Species
-------
- **TrigRewrite** — fundamental identities (§7.1): simplify / verify.
- **TrigSumDiff** — sum/difference expand + exact eval unlock (§7.2).
- **TrigDoubleAngle** — double-angle rewrite (§7.3; half-angle deferred).
- **TrigProductToSum** — product→sum rewrite (§7.4; sum→product stub).
- **TrigFactorEq** — factor / quadratic / double-angle equations (§7.5).

Pipeline
--------
1. Select ``form_id`` from PC trig catalogs for PC leaves.
2. Map continuous D → numeric/format tiers (structure unlocks lag numeric).
3. Sample a rule / template from the D-gated pool.
4. Package as Expand / Rewrite / Simplify / Solve / Verify.

Opt-out
-------
Identities: ``use_sample_trig_identities=True``, ``use_trig_identity_skeleton=False``,
or ``skeleton_pattern`` matching the old generator name / ``hand`` / ``precalc``.
Equations: ``use_sample_trig_equations=True``, ``use_trig_equation_skeleton=False``,
or ``skeleton_pattern`` = ``trig_factoring_equations``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from question_engine.frameworks.primitives.registry import PrimitiveContext
from question_engine.frameworks.primitives.skeleton_difficulty import (
    SkeletonDifficultyBands,
)

Mode = Literal["simplify", "rewrite", "verify"]
Family = Literal[
    "pythagorean",
    "reciprocal",
    "product",
    "verify",
    "sum_difference",
    "double_angle",
    "product_to_sum",
    "quadratic_in_trig",
    "factor_fundamental",
    "double_angle_equation",
]

CATALOG_NAME = "precalculus_trig_identities"

# form_id → construction knobs
_FORM_KNOBS: dict[str, dict[str, Any]] = {
    "pythagorean_basic": {"family": "pythagorean", "min_steps": 1, "max_steps": 3},
    "reciprocal_quotient": {"family": "reciprocal", "min_steps": 1, "max_steps": 3},
    "verify_fundamental": {"family": "verify", "min_steps": 1, "max_steps": 3},
}

_LEGACY_PATTERNS = {
    "trig_basic_identities",
    "trig_sum_difference",
    "trig_multiple_angle",
    "trig_product_to_sum",
    "trig_factoring_equations",
    "simple_trig_equations",
    "hand",
    "precalc",
    "constructive",
    "legacy",
}


@dataclass(frozen=True)
class TrigRule:
    """One identity step: prompt expression simplifies to answer."""

    prompt: str
    answer: str
    family: Family
    rule_id: str
    steps: int = 1


# Single-step fundamental identities (D=0 box).
_PYTHAGOREAN: tuple[TrigRule, ...] = (
    TrigRule(r"\sin^2 \theta + \cos^2 \theta", "1", "pythagorean", "sin2_cos2"),
    TrigRule(r"\sec^2 \theta - \tan^2 \theta", "1", "pythagorean", "sec2_tan2"),
    TrigRule(r"1 + \cot^2 \theta", r"\csc^2 \theta", "pythagorean", "1_cot2"),
    TrigRule(r"1 - \cos^2 \theta", r"\sin^2 \theta", "pythagorean", "1_minus_cos2"),
    TrigRule(r"\sec^2 \theta - 1", r"\tan^2 \theta", "pythagorean", "sec2_minus_1"),
    TrigRule(r"\csc^2 \theta - 1", r"\cot^2 \theta", "pythagorean", "csc2_minus_1"),
)

_RECIPROCAL: tuple[TrigRule, ...] = (
    TrigRule(r"\tan \theta", r"\frac{\sin \theta}{\cos \theta}", "reciprocal", "tan_quotient"),
    TrigRule(r"\cot \theta", r"\frac{\cos \theta}{\sin \theta}", "reciprocal", "cot_quotient"),
    TrigRule(r"\sec \theta", r"\frac{1}{\cos \theta}", "reciprocal", "sec_recip"),
    TrigRule(r"\csc \theta", r"\frac{1}{\sin \theta}", "reciprocal", "csc_recip"),
)

_PRODUCT: tuple[TrigRule, ...] = (
    TrigRule(r"\tan \theta \cot \theta", "1", "product", "tan_cot"),
    TrigRule(r"\sec \theta \cos \theta", "1", "product", "sec_cos"),
    TrigRule(r"\csc \theta \sin \theta", "1", "product", "csc_sin"),
)

# Multi-step compound shapes (format tier ≥ 1).
_COMPOUND: tuple[TrigRule, ...] = (
    TrigRule(
        r"(1 - \cos^2 \theta)(1 + \cot^2 \theta)",
        "1",
        "pythagorean",
        "sin2_times_csc2",
        steps=2,
    ),
    TrigRule(
        r"\frac{\sec^2 \theta - 1}{\sec^2 \theta}",
        r"\sin^2 \theta",
        "pythagorean",
        "sec_frac_sin2",
        steps=2,
    ),
    TrigRule(
        r"\frac{\cot \theta}{\csc \theta}",
        r"\cos \theta",
        "reciprocal",
        "cot_over_csc",
        steps=2,
    ),
    TrigRule(
        r"\frac{\tan \theta}{\sec \theta}",
        r"\sin \theta",
        "reciprocal",
        "tan_over_sec",
        steps=2,
    ),
    TrigRule(
        r"\frac{\sec \theta}{\csc \theta}",
        r"\tan \theta",
        "reciprocal",
        "sec_over_csc",
        steps=2,
    ),
    TrigRule(
        r"\frac{\tan \theta + \cot \theta}{\sec \theta \csc \theta}",
        "1",
        "reciprocal",
        "tan_plus_cot_over_sec_csc",
        steps=3,
    ),
    TrigRule(
        r"\frac{\csc \theta}{\cot \theta + \tan \theta}",
        r"\cos \theta",
        "reciprocal",
        "csc_over_cot_plus_tan",
        steps=3,
    ),
    TrigRule(
        r"\csc \theta \cos \theta \tan \theta",
        "1",
        "product",
        "csc_cos_tan",
        steps=2,
    ),
    TrigRule(
        r"\sin^2 \theta \sec^2 \theta",
        r"\tan^2 \theta",
        "pythagorean",
        "sin2_sec2",
        steps=2,
    ),
    TrigRule(
        r"\cos^2 \theta \csc^2 \theta",
        r"\cot^2 \theta",
        "pythagorean",
        "cos2_csc2",
        steps=2,
    ),
    TrigRule(
        r"\sec^2 \theta - \sin^2 \theta \sec^2 \theta",
        "1",
        "pythagorean",
        "sec2_minus_sin2_sec2",
        steps=3,
    ),
    TrigRule(
        r"\frac{\sin \theta}{1 + \cos \theta} + \frac{1 + \cos \theta}{\sin \theta}",
        r"2\csc \theta",
        "pythagorean",
        "pyth_sum_two_csc",
        steps=3,
    ),
)

_VERIFY: tuple[TrigRule, ...] = (
    TrigRule(
        r"\tan \theta \cos \theta",
        r"\sin \theta",
        "verify",
        "tan_cos_sin",
    ),
    TrigRule(
        r"\csc \theta \cos \theta \tan \theta",
        "1",
        "verify",
        "csc_cos_tan_one",
        steps=2,
    ),
    TrigRule(
        r"\frac{\cot \theta}{\csc \theta}",
        r"\cos \theta",
        "verify",
        "cot_over_csc",
    ),
    TrigRule(
        r"\sec \theta \cos \theta",
        "1",
        "verify",
        "sec_cos_one",
    ),
)


@dataclass(frozen=True)
class TrigRewriteResult:
    prompt_latex: str
    prompt_text: str
    answer_latex: str
    answer_text: str
    mode: Mode
    family: str
    n_steps: int
    rule_id: str
    form_id: str | None
    effective_d: float
    metadata: dict[str, Any]

    def debug_dict(self) -> dict[str, Any]:
        return {
            "pattern": self.metadata.get("skeleton_pattern") or "TrigRewrite",
            "mode": self.mode,
            "family": self.family,
            "n_steps": self.n_steps,
            "rule_id": self.rule_id,
            "form_id": self.form_id,
            **self.metadata,
        }


def _opt_out_identity(settings: dict[str, Any] | None) -> bool:
    """True when caller wants the old precalc identity path."""
    s = dict(settings or {})
    if bool(s.get("use_sample_trig_identities")):
        return True
    pat = str(s.get("skeleton_pattern", "")).strip()
    if pat in _LEGACY_PATTERNS:
        return True
    if "use_trig_identity_skeleton" in s and not bool(s.get("use_trig_identity_skeleton")):
        return True
    return False


def use_trig_identity_skeleton(settings: dict[str, Any] | None) -> bool:
    """TrigRewrite is the live default for ``trig_basic_identities`` PC leaves."""
    if _opt_out_identity(settings):
        return False
    pat = str((settings or {}).get("skeleton_pattern", "")).strip()
    if pat in {"TrigRewrite", "trig_rewrite"}:
        return True
    return True


def use_trig_sum_diff_skeleton(settings: dict[str, Any] | None) -> bool:
    if _opt_out_identity(settings):
        return False
    pat = str((settings or {}).get("skeleton_pattern", "")).strip()
    if pat in {"TrigSumDiff", "trig_sum_diff"}:
        return True
    return True


def use_trig_double_angle_skeleton(settings: dict[str, Any] | None) -> bool:
    if _opt_out_identity(settings):
        return False
    pat = str((settings or {}).get("skeleton_pattern", "")).strip()
    if pat in {"TrigDoubleAngle", "trig_double_angle"}:
        return True
    return True


def use_trig_product_to_sum_skeleton(settings: dict[str, Any] | None) -> bool:
    if _opt_out_identity(settings):
        return False
    pat = str((settings or {}).get("skeleton_pattern", "")).strip()
    if pat in {"TrigProductToSum", "trig_product_to_sum_skel"}:
        return True
    return True


def use_trig_factor_eq_skeleton(settings: dict[str, Any] | None) -> bool:
    """TrigFactorEq live default for ``trig_factoring_equations`` PC leaves."""
    s = dict(settings or {})
    if bool(s.get("use_sample_trig_equations")):
        return False
    if bool(s.get("use_sample_trig_identities")):
        return False
    pat = str(s.get("skeleton_pattern", "")).strip()
    if pat in _LEGACY_PATTERNS:
        return False
    if "use_trig_equation_skeleton" in s:
        return bool(s.get("use_trig_equation_skeleton"))
    if pat in {"TrigFactorEq", "trig_factor_eq"}:
        return True
    return True


def knobs_from_form_id(form_id: str) -> dict[str, Any]:
    return dict(_FORM_KNOBS.get(str(form_id or ""), {}))


def _rules_for_family(family: str, *, format_tier: int) -> tuple[TrigRule, ...]:
    fam = str(family or "pythagorean")
    if fam == "verify":
        return _VERIFY
    if fam == "reciprocal":
        pool: list[TrigRule] = list(_RECIPROCAL)
        if format_tier >= 1:
            pool.extend(r for r in _COMPOUND if r.family == "reciprocal")
        return tuple(pool)
    if fam == "product":
        return _PRODUCT + (
            tuple(r for r in _COMPOUND if r.family == "product") if format_tier >= 1 else ()
        )
    pool = list(_PYTHAGOREAN)
    if format_tier >= 1:
        pool.extend(r for r in _COMPOUND if r.family == "pythagorean")
    if format_tier >= 2:
        pool.extend(r for r in _PRODUCT)
    return tuple(pool)


def _max_steps_for_d(format_tier: int, *, min_steps: int, max_steps: int) -> int:
    cap = max(min_steps, max_steps)
    if format_tier <= 0:
        return min(1, cap)
    if format_tier == 1:
        return min(2, cap)
    return cap


def _scale_expr(expr: str, coeff: int) -> tuple[str, str]:
    if coeff == 1:
        return expr, expr.replace(r"\theta", "theta").replace("\\", "")
    wrapped = rf"{coeff}\left({expr}\right)"
    plain_expr = expr.replace("\\", "").replace(" ", "")
    text = f"{coeff}({plain_expr})"
    return wrapped, text


def _scale_answer(expr: str, coeff: int) -> tuple[str, str]:
    """Scale a simplified trig answer cleanly without leaving unsimplified ``3(1)`` or ``2(2\\csc\\theta)``."""
    if coeff == 1:
        return _scale_expr(expr, 1)
    stripped = expr.strip()
    if stripped.isdigit():
        val = str(int(stripped) * coeff)
        return val, val
    lead_num = re.fullmatch(r"(\d+)\s*(\\[a-zA-Z].*)", stripped)
    if lead_num:
        prod = int(lead_num.group(1)) * coeff
        tail = lead_num.group(2)
        tex = f"{prod}{tail}"
        return tex, tex.replace(r"\theta", "theta").replace("\\", "")
    if stripped.startswith("\\") and "+" not in stripped and "-" not in stripped and not stripped.startswith(r"\frac"):
        tex = f"{coeff}{stripped}"
        return tex, tex.replace(r"\theta", "theta").replace("\\", "")
    return _scale_expr(expr, coeff)


def _package_prompt(mode: Mode, expr: str, *, rhs: str | None = None) -> tuple[str, str]:
    plain = (
        expr.replace(r"\sin", "sin")
        .replace(r"\cos", "cos")
        .replace(r"\tan", "tan")
        .replace(r"\cot", "cot")
        .replace(r"\sec", "sec")
        .replace(r"\csc", "csc")
        .replace(r"\theta", "θ")
        .replace(r"\frac", "frac")
        .replace("\\", "")
    )
    if mode == "verify" and rhs is not None:
        return (
            rf"\text{{Verify: }} {expr} = {rhs}",
            f"Verify: {plain} = {rhs.replace(chr(92), '')}",
        )
    if mode == "rewrite":
        return (
            rf"\text{{Rewrite using a fundamental identity: }} {expr} = {rhs}",
            f"Rewrite: {plain} = {rhs}",
        )
    return rf"\text{{Simplify: }} {expr}", f"Simplify: {plain}"


_A2_TO_PC_TRIG_LEAF: dict[str, str] = {
    "a2_trigonometry_angle_sum_difference_identities": "pc_sum_and_difference_identities",
    "a2_trigonometry_double_angle_half_angle_identities": "pc_multiple_angle_identities",
}


def _catalog_leaf_id(leaf_id: str) -> str:
    lid = str(leaf_id or "")
    if lid.startswith("pc_"):
        return lid
    return _A2_TO_PC_TRIG_LEAF.get(lid, "")


def _select_form(ctx: PrimitiveContext, leaf_id: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    mapped = _catalog_leaf_id(leaf_id)
    if not mapped:
        return None, {}
    from question_engine.frameworks.primitives.openstax_precalc import select_pc_form

    form, meta = select_pc_form(
        CATALOG_NAME,
        d=float(getattr(ctx, "topic_d", 0.0) or 0.0),
        rng=ctx.rng,
        leaf_id=mapped,
    )
    return form, meta


def sample_trig_rewrite_item(
    ctx: PrimitiveContext,
    *,
    leaf_id: str | None = None,
) -> TrigRewriteResult:
    """Generate one TrigRewrite item (form → rule pool → package)."""
    settings = dict(getattr(ctx, "settings", None) or {})
    leaf = leaf_id or str(getattr(ctx, "leaf_id", "") or "")
    d = float(getattr(ctx, "topic_d", 0.0) or settings.get("difficulty") or 0.0)
    bands = SkeletonDifficultyBands.from_d(d)
    nt, ft = bands.numeric_tier, bands.format_tier

    form, form_meta = _select_form(ctx, leaf)
    form_id = str(form.get("form_id") or "") if form else None
    constraints = dict((form or {}).get("constraints") or {})
    family = str(constraints.get("family") or "pythagorean")
    fk = knobs_from_form_id(form_id or "")
    min_steps = int(fk.get("min_steps") or 1)
    max_steps = int(fk.get("max_steps") or 1)
    max_steps = _max_steps_for_d(ft, min_steps=min_steps, max_steps=max_steps)

    pool = _rules_for_family(family, format_tier=ft)
    eligible = [r for r in pool if r.steps <= max_steps]
    if ft >= 2:
        harder = [r for r in eligible if r.steps >= 3]
        if not harder:
            harder = [r for r in eligible if r.steps >= 2]
        if harder:
            eligible = harder
    elif ft == 1:
        harder = [r for r in eligible if r.steps >= 2]
        if harder:
            eligible = harder
    if not eligible:
        eligible = list(pool) or list(_PYTHAGOREAN)
    rule = ctx.rng.choice(eligible)

    coeff = 1
    if nt >= 2 and family != "verify" and ctx.rng.random() < 0.35:
        coeff = ctx.rng.choice([2, 3])

    prompt_expr, prompt_plain = _scale_expr(rule.prompt, coeff)
    answer_expr, answer_plain = _scale_answer(rule.answer, coeff)

    mode: Mode = "simplify"
    if family == "verify" or (form_id == "verify_fundamental" and d >= 8.0):
        mode = "verify"
    elif ctx.rng.random() < 0.12 and ft == 0 and family != "verify":
        mode = "rewrite"

    if mode == "rewrite":
        pl, pt = _package_prompt("rewrite", answer_expr, rhs=prompt_expr)
        ans_l, ans_t = prompt_expr, prompt_plain
    elif mode == "verify":
        pl, pt = _package_prompt("verify", rule.prompt, rhs=rule.answer)
        ans_l, ans_t = _scale_answer(rule.answer, 1)
    else:
        pl, pt = _package_prompt("simplify", prompt_expr)
        ans_l, ans_t = answer_expr, answer_plain

    meta: dict[str, Any] = {
        "skeleton_pattern": "TrigRewrite",
        "primitive_engine": "trig_skeleton",
        "mode": mode,
        "family": rule.family,
        "n_steps": rule.steps,
        "rule_id": rule.rule_id,
        "effective_d": d,
        "numeric_tier": nt,
        "format_tier": ft,
        "coeff": coeff,
        "function_classes": ["trig", "algebraic"],
        "methods_used": ["trig_identity", rule.family],
        **form_meta,
    }
    if form_id:
        meta.setdefault("form_id", form_id)

    return TrigRewriteResult(
        prompt_latex=pl,
        prompt_text=pt,
        answer_latex=ans_l,
        answer_text=ans_t,
        mode=mode,
        family=rule.family,
        n_steps=rule.steps,
        rule_id=rule.rule_id,
        form_id=form_id,
        effective_d=d,
        metadata=meta,
    )


# ---------------------------------------------------------------------------
# TrigSumDiff — §7.2 expand (D=0 sin/cos; tan + exact-eval unlock)
# ---------------------------------------------------------------------------

_SUM_DIFF_EXPAND: tuple[TrigRule, ...] = (
    TrigRule(
        r"\sin(\alpha+\beta)",
        r"\sin\alpha\cos\beta+\cos\alpha\sin\beta",
        "sum_difference",
        "sin_plus",
    ),
    TrigRule(
        r"\sin(\alpha-\beta)",
        r"\sin\alpha\cos\beta-\cos\alpha\sin\beta",
        "sum_difference",
        "sin_minus",
    ),
    TrigRule(
        r"\cos(\alpha+\beta)",
        r"\cos\alpha\cos\beta-\sin\alpha\sin\beta",
        "sum_difference",
        "cos_plus",
    ),
    TrigRule(
        r"\cos(\alpha-\beta)",
        r"\cos\alpha\cos\beta+\sin\alpha\sin\beta",
        "sum_difference",
        "cos_minus",
    ),
)

_SUM_DIFF_TAN: tuple[TrigRule, ...] = (
    TrigRule(
        r"\tan(\alpha+\beta)",
        r"\frac{\tan\alpha+\tan\beta}{1-\tan\alpha\tan\beta}",
        "sum_difference",
        "tan_plus",
    ),
    TrigRule(
        r"\tan(\alpha-\beta)",
        r"\frac{\tan\alpha-\tan\beta}{1+\tan\alpha\tan\beta}",
        "sum_difference",
        "tan_minus",
    ),
)

# OpenStax §7.2 exact-value shapes (format unlock).
_SUM_DIFF_EXACT: tuple[TrigRule, ...] = (
    TrigRule(
        r"\cos\left(\frac{\pi}{3}-\frac{\pi}{4}\right)",
        r"\frac{\sqrt{6}+\sqrt{2}}{4}",
        "sum_difference",
        "cos_pi3_minus_pi4",
        steps=2,
    ),
    TrigRule(
        r"\cos 75^\circ",
        r"\frac{\sqrt{6}-\sqrt{2}}{4}",
        "sum_difference",
        "cos_75",
        steps=2,
    ),
    TrigRule(
        r"\sin 75^\circ",
        r"\frac{\sqrt{6}+\sqrt{2}}{4}",
        "sum_difference",
        "sin_75",
        steps=2,
    ),
    TrigRule(
        r"\sin\left(45^\circ+30^\circ\right)",
        r"\frac{\sqrt{6}+\sqrt{2}}{4}",
        "sum_difference",
        "sin_45_plus_30",
        steps=2,
    ),
    TrigRule(
        r"\sin 15^\circ",
        r"\frac{\sqrt{6}-\sqrt{2}}{4}",
        "sum_difference",
        "sin_15",
        steps=2,
    ),
    TrigRule(
        r"\cos 15^\circ",
        r"\frac{\sqrt{6}+\sqrt{2}}{4}",
        "sum_difference",
        "cos_15",
        steps=2,
    ),
    TrigRule(
        r"\sin 105^\circ",
        r"\frac{\sqrt{6}+\sqrt{2}}{4}",
        "sum_difference",
        "sin_105",
        steps=2,
    ),
    TrigRule(
        r"\cos 105^\circ",
        r"\frac{\sqrt{2}-\sqrt{6}}{4}",
        "sum_difference",
        "cos_105",
        steps=2,
    ),
    TrigRule(
        r"\cos\frac{5\pi}{12}",
        r"\frac{\sqrt{6}-\sqrt{2}}{4}",
        "sum_difference",
        "cos_5pi_12",
        steps=2,
    ),
    TrigRule(
        r"\sin\frac{5\pi}{12}",
        r"\frac{\sqrt{6}+\sqrt{2}}{4}",
        "sum_difference",
        "sin_5pi_12",
        steps=2,
    ),
    TrigRule(
        r"\sin\frac{\pi}{12}",
        r"\frac{\sqrt{6}-\sqrt{2}}{4}",
        "sum_difference",
        "sin_pi_12",
        steps=2,
    ),
    TrigRule(
        r"\cos\frac{\pi}{12}",
        r"\frac{\sqrt{6}+\sqrt{2}}{4}",
        "sum_difference",
        "cos_pi_12",
        steps=2,
    ),
    TrigRule(
        r"\tan 75^\circ",
        r"2+\sqrt{3}",
        "sum_difference",
        "tan_75",
        steps=3,
    ),
    TrigRule(
        r"\tan 15^\circ",
        r"2-\sqrt{3}",
        "sum_difference",
        "tan_15",
        steps=3,
    ),
)

_SPECIAL_TRIG_EXACT: dict[int, tuple[str, str, str | None]] = {
    30: (r"\frac{1}{2}", r"\frac{\sqrt{3}}{2}", r"\frac{\sqrt{3}}{3}"),
    45: (r"\frac{\sqrt{2}}{2}", r"\frac{\sqrt{2}}{2}", "1"),
    60: (r"\frac{\sqrt{3}}{2}", r"\frac{1}{2}", r"\sqrt{3}"),
    90: ("1", "0", None),
    120: (r"\frac{\sqrt{3}}{2}", r"-\frac{1}{2}", r"-\sqrt{3}"),
    135: (r"\frac{\sqrt{2}}{2}", r"-\frac{\sqrt{2}}{2}", "-1"),
    150: (r"\frac{1}{2}", r"-\frac{\sqrt{3}}{2}", r"-\frac{\sqrt{3}}{3}"),
}

_COLLAPSE_DEG_PAIRS: tuple[tuple[int, int, str], ...] = (
    (20, 40, "+"),
    (10, 35, "+"),
    (25, 20, "+"),
    (50, 10, "+"),
    (80, 20, "-"),
    (75, 30, "-"),
    (85, 40, "-"),
    (100, 40, "-"),
    (70, 50, "+"),
    (110, 25, "+"),
)

_COLLAPSE_RAD_PAIRS: tuple[tuple[str, str, int, int, str], ...] = (
    (r"\frac{\pi}{12}", r"\frac{\pi}{4}", 15, 45, "+"),
    (r"\frac{5\pi}{12}", r"\frac{\pi}{12}", 75, 15, "-"),
    (r"\frac{7\pi}{12}", r"\frac{\pi}{4}", 105, 45, "-"),
    (r"\frac{2\pi}{9}", r"\frac{\pi}{9}", 40, 20, "+"),
    (r"\frac{7\pi}{18}", r"\frac{\pi}{18}", 70, 10, "-"),
    (r"\frac{5\pi}{18}", r"\frac{\pi}{18}", 50, 10, "+"),
)

_PYTHAG_TRIPLES: tuple[tuple[int, int, int], ...] = (
    (3, 4, 5),
    (5, 12, 13),
    (8, 15, 17),
    (7, 24, 25),
)

_QUAD_SIGNS: dict[int, tuple[int, int, str]] = {
    1: (1, 1, r"\text{I}"),
    2: (1, -1, r"\text{II}"),
    3: (-1, -1, r"\text{III}"),
    4: (-1, 1, r"\text{IV}"),
}


def _frac_tex(f: Any) -> str:
    if f.denominator == 1:
        return str(f.numerator)
    if f.numerator < 0:
        return rf"-\frac{{{abs(f.numerator)}}}{{{f.denominator}}}"
    return rf"\frac{{{f.numerator}}}{{{f.denominator}}}"


def _sample_sum_diff_collapse(ctx: PrimitiveContext, *, d: float) -> tuple[str, str, str, str, int]:
    """Reverse sum/difference collapse → exact value (degrees or radians)."""
    use_rad = d >= 10.0 and ctx.rng.random() < 0.45
    if use_rad:
        a_s, b_s, a_deg, b_deg, op = ctx.rng.choice(_COLLAPSE_RAD_PAIRS)
    else:
        a_deg, b_deg, op = ctx.rng.choice(_COLLAPSE_DEG_PAIRS)
        a_s = rf"{a_deg}^\circ"
        b_s = rf"{b_deg}^\circ"

    target_deg = a_deg + b_deg if op == "+" else a_deg - b_deg
    sin_v, cos_v, tan_v = _SPECIAL_TRIG_EXACT[target_deg]
    kinds = ["sin", "cos"]
    if tan_v is not None and d >= 8.0:
        kinds.append("tan")
    kind = ctx.rng.choice(kinds)

    if kind == "sin":
        expr = rf"\sin\left({a_s}\right)\cos\left({b_s}\right) {op} \cos\left({a_s}\right)\sin\left({b_s}\right)" if use_rad else rf"\sin {a_s}\cos {b_s} {op} \cos {a_s}\sin {b_s}"
        ans = sin_v
        rule_id = f"collapse_sin_{'plus' if op == '+' else 'minus'}"
    elif kind == "cos":
        mid_op = "-" if op == "+" else "+"
        expr = rf"\cos\left({a_s}\right)\cos\left({b_s}\right) {mid_op} \sin\left({a_s}\right)\sin\left({b_s}\right)" if use_rad else rf"\cos {a_s}\cos {b_s} {mid_op} \sin {a_s}\sin {b_s}"
        ans = cos_v
        rule_id = f"collapse_cos_{'plus' if op == '+' else 'minus'}"
    else:
        den_op = "-" if op == "+" else "+"
        if use_rad:
            expr = rf"\frac{{\tan\left({a_s}\right) {op} \tan\left({b_s}\right)}}{{1 {den_op} \tan\left({a_s}\right)\tan\left({b_s}\right)}}"
        else:
            expr = rf"\frac{{\tan {a_s} {op} \tan {b_s}}}{{1 {den_op} \tan {a_s}\tan {b_s}}}"
        ans = str(tan_v)
        rule_id = f"collapse_tan_{'plus' if op == '+' else 'minus'}"

    pl = rf"\text{{Simplify and find the exact value of }} {expr}."
    pt = f"Simplify and find the exact value of {_plain_trig(expr)}."
    return pl, pt, ans, rule_id, 2


def _sample_sum_diff_triangle_eval(ctx: PrimitiveContext, *, d: float) -> tuple[str, str, str, str, int]:
    """Two-angle Pythagorean-triple evaluation (given sin/cos in quadrants)."""
    from fractions import Fraction

    rng = ctx.rng
    t_pool = _PYTHAG_TRIPLES[:2] if d < 14.0 else _PYTHAG_TRIPLES
    a1, b1, c1 = rng.choice(t_pool)
    a2, b2, c2 = rng.choice(t_pool)
    if rng.random() < 0.5:
        a1, b1 = b1, a1
    if rng.random() < 0.5:
        a2, b2 = b2, a2

    qa = rng.choice((1, 2, 3, 4))
    qb = rng.choice((1, 2, 3, 4))
    sa_sign, ca_sign, qa_tex = _QUAD_SIGNS[qa]
    sb_sign, cb_sign, qb_tex = _QUAD_SIGNS[qb]

    sin_a, cos_a = Fraction(sa_sign * a1, c1), Fraction(ca_sign * b1, c1)
    sin_b, cos_b = Fraction(sb_sign * a2, c2), Fraction(cb_sign * b2, c2)

    give_a_sin = rng.random() < 0.5
    give_b_sin = rng.random() < 0.5
    clue_a = rf"\sin\alpha = {_frac_tex(sin_a)}" if give_a_sin else rf"\cos\alpha = {_frac_tex(cos_a)}"
    clue_b = rf"\sin\beta = {_frac_tex(sin_b)}" if give_b_sin else rf"\cos\beta = {_frac_tex(cos_b)}"

    op = rng.choice(("+", "-"))
    ask_kinds = ["sin", "cos"]
    if d >= 14.0:
        ask_kinds.append("tan")
    ask = rng.choice(ask_kinds)

    if ask == "sin":
        val = sin_a * cos_b + cos_a * sin_b if op == "+" else sin_a * cos_b - cos_a * sin_b
    elif ask == "cos":
        val = cos_a * cos_b - sin_a * sin_b if op == "+" else cos_a * cos_b + sin_a * sin_b
    else:
        tan_a = sin_a / cos_a
        tan_b = sin_b / cos_b
        denom = (1 - tan_a * tan_b) if op == "+" else (1 + tan_a * tan_b)
        if denom == 0:
            ask = "sin"
            val = sin_a * cos_b + cos_a * sin_b if op == "+" else sin_a * cos_b - cos_a * sin_b
        else:
            val = (tan_a + tan_b) / denom if op == "+" else (tan_a - tan_b) / denom

    target_tex = rf"\{ask}(\alpha {op} \beta)"
    pl = (
        rf"\text{{Given }} {clue_a} \text{{ with }} \alpha \text{{ in Quadrant }} {qa_tex} "
        rf"\text{{ and }} {clue_b} \text{{ with }} \beta \text{{ in Quadrant }} {qb_tex}, "
        rf"\text{{ find }} {target_tex}."
    )
    pt = (
        f"Given {_plain_trig(clue_a)} with alpha in Q{qa} and "
        f"{_plain_trig(clue_b)} with beta in Q{qb}, find {_plain_trig(target_tex)}."
    )
    rule_id = f"tri_{ask}_{'plus' if op == '+' else 'minus'}"
    return pl, pt, _frac_tex(val), rule_id, 3


def _select_form_catalog(
    ctx: PrimitiveContext,
    leaf_id: str,
    catalog: str,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    mapped = _catalog_leaf_id(leaf_id)
    if not mapped:
        return None, {}
    from question_engine.frameworks.primitives.openstax_precalc import select_pc_form

    form, meta = select_pc_form(
        catalog,
        d=float(getattr(ctx, "topic_d", 0.0) or 0.0),
        rng=ctx.rng,
        leaf_id=mapped,
    )
    return form, meta


def _plain_trig(expr: str) -> str:
    return (
        expr.replace(r"\sin", "sin")
        .replace(r"\cos", "cos")
        .replace(r"\tan", "tan")
        .replace(r"\cot", "cot")
        .replace(r"\sec", "sec")
        .replace(r"\csc", "csc")
        .replace(r"\theta", "θ")
        .replace(r"\alpha", "α")
        .replace(r"\beta", "β")
        .replace(r"\pi", "π")
        .replace(r"\frac", "frac")
        .replace(r"\left", "")
        .replace(r"\right", "")
        .replace(r"\sqrt", "sqrt")
        .replace("\\", "")
    )


def _pack_result(
    *,
    pattern: str,
    prompt_latex: str,
    prompt_text: str,
    answer_latex: str,
    answer_text: str,
    mode: Mode,
    family: str,
    n_steps: int,
    rule_id: str,
    form_id: str | None,
    effective_d: float,
    meta: dict[str, Any],
) -> TrigRewriteResult:
    meta = {
        "skeleton_pattern": pattern,
        "primitive_engine": "trig_skeleton",
        "mode": mode,
        "family": family,
        "n_steps": n_steps,
        "rule_id": rule_id,
        "effective_d": effective_d,
        "function_classes": ["trig", "algebraic"],
        **meta,
    }
    if form_id:
        meta.setdefault("form_id", form_id)
    return TrigRewriteResult(
        prompt_latex=prompt_latex,
        prompt_text=prompt_text,
        answer_latex=answer_latex,
        answer_text=answer_text,
        mode=mode,
        family=family,
        n_steps=n_steps,
        rule_id=rule_id,
        form_id=form_id,
        effective_d=effective_d,
        metadata=meta,
    )


def sample_trig_sum_diff_item(
    ctx: PrimitiveContext,
    *,
    leaf_id: str | None = None,
) -> TrigRewriteResult:
    """§7.2 sum/difference — Expand at D=0; tan, reverse collapse, exact eval, and triangle eval unlock."""
    settings = dict(getattr(ctx, "settings", None) or {})
    leaf = leaf_id or str(getattr(ctx, "leaf_id", "") or "")
    d = float(getattr(ctx, "topic_d", 0.0) or settings.get("difficulty") or 0.0)
    bands = SkeletonDifficultyBands.from_d(d)
    nt, ft = bands.numeric_tier, bands.format_tier

    form, form_meta = _select_form_catalog(ctx, leaf, CATALOG_NAME)
    form_id = str(form.get("form_id") or "") if form else "sum_difference_expand"

    # Unlock modes progressively while keeping D=0 on sin/cos expansion.
    modes: list[str] = ["expand"]
    if nt >= 1 or d >= 4.0:
        modes.append("collapse")
    if ft >= 1 or d >= 8.0:
        modes.append("exact")
    if ft >= 1 or d >= 10.0:
        modes.append("triangle")
    chosen_mode = ctx.rng.choice(modes)

    if chosen_mode == "collapse":
        pl, pt, ans_l, rule_id, steps = _sample_sum_diff_collapse(ctx, d=d)
        return _pack_result(
            pattern="TrigSumDiff",
            prompt_latex=pl,
            prompt_text=pt,
            answer_latex=ans_l,
            answer_text=_plain_trig(ans_l),
            mode="simplify",
            family="sum_difference",
            n_steps=steps,
            rule_id=rule_id,
            form_id=form_id,
            effective_d=d,
            meta={
                "numeric_tier": nt,
                "format_tier": ft,
                "methods_used": ["sum_difference", "reverse_collapse"],
                **form_meta,
            },
        )

    if chosen_mode == "triangle":
        pl, pt, ans_l, rule_id, steps = _sample_sum_diff_triangle_eval(ctx, d=d)
        return _pack_result(
            pattern="TrigSumDiff",
            prompt_latex=pl,
            prompt_text=pt,
            answer_latex=ans_l,
            answer_text=_plain_trig(ans_l),
            mode="simplify",
            family="sum_difference",
            n_steps=steps,
            rule_id=rule_id,
            form_id=form_id,
            effective_d=d,
            meta={
                "numeric_tier": nt,
                "format_tier": ft,
                "methods_used": ["sum_difference", "two_angle_triangle"],
                **form_meta,
            },
        )

    if chosen_mode == "exact":
        exact_pool = [
            r for r in _SUM_DIFF_EXACT if d >= 12.0 or not r.rule_id.startswith("tan_")
        ]
        rule = ctx.rng.choice(exact_pool or list(_SUM_DIFF_EXACT))
        pl = rf"\text{{Find the exact value of }}{rule.prompt}."
        pt = f"Find the exact value of {_plain_trig(rule.prompt)}."
        return _pack_result(
            pattern="TrigSumDiff",
            prompt_latex=pl,
            prompt_text=pt,
            answer_latex=rule.answer,
            answer_text=_plain_trig(rule.answer),
            mode="simplify",
            family="sum_difference",
            n_steps=rule.steps,
            rule_id=rule.rule_id,
            form_id=form_id,
            effective_d=d,
            meta={
                "numeric_tier": nt,
                "format_tier": ft,
                "methods_used": ["sum_difference", "exact_eval"],
                **form_meta,
            },
        )

    pool: list[TrigRule] = list(_SUM_DIFF_EXPAND)
    # Tan unlocks with numeric hardness (matches old allow_tan around D≥4).
    if nt >= 1 or d >= 4.0:
        pool.extend(_SUM_DIFF_TAN)

    rule = ctx.rng.choice(pool)
    pl = rf"\text{{Expand }}{rule.prompt}."
    pt = f"Expand {_plain_trig(rule.prompt)}."
    return _pack_result(
        pattern="TrigSumDiff",
        prompt_latex=pl,
        prompt_text=pt,
        answer_latex=rule.answer,
        answer_text=_plain_trig(rule.answer),
        mode="rewrite",
        family="sum_difference",
        n_steps=rule.steps,
        rule_id=rule.rule_id,
        form_id=form_id,
        effective_d=d,
        meta={
            "numeric_tier": nt,
            "format_tier": ft,
            "methods_used": ["sum_difference"],
            **form_meta,
        },
    )


# ---------------------------------------------------------------------------
# TrigDoubleAngle — §7.3 double-angle rewrite (half-angle deferred)
# ---------------------------------------------------------------------------

_DOUBLE_BASIC: tuple[TrigRule, ...] = (
    TrigRule(r"\sin(2\theta)", r"2\sin\theta\cos\theta", "double_angle", "sin_2"),
    TrigRule(
        r"\cos(2\theta)",
        r"\cos^2\theta-\sin^2\theta",
        "double_angle",
        "cos_2_diff",
    ),
)

_DOUBLE_EXTRA: tuple[TrigRule, ...] = (
    TrigRule(
        r"\tan(2\theta)",
        r"\frac{2\tan\theta}{1-\tan^2\theta}",
        "double_angle",
        "tan_2",
    ),
    TrigRule(
        r"\sin\theta\cos\theta",
        r"\frac{1}{2}\sin(2\theta)",
        "double_angle",
        "half_sin_2",
    ),
    TrigRule(
        r"\cos(2\theta)",
        r"2\cos^2\theta-1",
        "double_angle",
        "cos_2_cos",
    ),
    TrigRule(
        r"\cos(2\theta)",
        r"1-2\sin^2\theta",
        "double_angle",
        "cos_2_sin",
    ),
)


def _sample_double_angle_eval(ctx: PrimitiveContext, *, d: float) -> tuple[str, str, str, str, int]:
    """Given sin/cos(theta) in a quadrant, find sin(2theta), cos(2theta), or tan(2theta)."""
    from fractions import Fraction

    rng = ctx.rng
    t_pool = _PYTHAG_TRIPLES[:2] if d < 14.0 else _PYTHAG_TRIPLES
    a, b, c = rng.choice(t_pool)
    if rng.random() < 0.5:
        a, b = b, a
    q = rng.choice((1, 2, 3, 4))
    s_sign, c_sign, q_tex = _QUAD_SIGNS[q]
    sin_t = Fraction(s_sign * a, c)
    cos_t = Fraction(c_sign * b, c)
    give_sin = rng.random() < 0.5
    clue = rf"\sin\theta = {_frac_tex(sin_t)}" if give_sin else rf"\cos\theta = {_frac_tex(cos_t)}"

    asks = ["sin", "cos"]
    if d >= 12.0:
        asks.append("tan")
    ask = rng.choice(asks)
    if ask == "sin":
        val = 2 * sin_t * cos_t
    elif ask == "cos":
        val = cos_t * cos_t - sin_t * sin_t
    else:
        tan_t = sin_t / cos_t
        denom = 1 - tan_t * tan_t
        if denom == 0:
            ask = "cos"
            val = cos_t * cos_t - sin_t * sin_t
        else:
            val = (2 * tan_t) / denom

    target = rf"\{ask}(2\theta)"
    pl = rf"\text{{Given }} {clue} \text{{ with }} \theta \text{{ in Quadrant }} {q_tex}, \text{{ find }} {target}."
    pt = f"Given {_plain_trig(clue)} with theta in Q{q}, find {_plain_trig(target)}."
    return pl, pt, _frac_tex(val), f"double_{ask}_eval", 2


def sample_trig_double_angle_item(
    ctx: PrimitiveContext,
    *,
    leaf_id: str | None = None,
) -> TrigRewriteResult:
    """§7.3 double-angle rewrite — D=0 sin/cos(2θ); tan / alt forms / ratio eval unlock."""
    settings = dict(getattr(ctx, "settings", None) or {})
    leaf = leaf_id or str(getattr(ctx, "leaf_id", "") or "")
    d = float(getattr(ctx, "topic_d", 0.0) or settings.get("difficulty") or 0.0)
    bands = SkeletonDifficultyBands.from_d(d)
    nt, ft = bands.numeric_tier, bands.format_tier

    form, form_meta = _select_form_catalog(ctx, leaf, CATALOG_NAME)
    form_id = str(form.get("form_id") or "") if form else "double_angle"

    if (ft >= 1 or d >= 8.0) and ctx.rng.random() < 0.45:
        pl, pt, ans_l, rule_id, steps = _sample_double_angle_eval(ctx, d=d)
        return _pack_result(
            pattern="TrigDoubleAngle",
            prompt_latex=pl,
            prompt_text=pt,
            answer_latex=ans_l,
            answer_text=_plain_trig(ans_l),
            mode="simplify",
            family="double_angle",
            n_steps=steps,
            rule_id=rule_id,
            form_id=form_id,
            effective_d=d,
            meta={
                "numeric_tier": nt,
                "format_tier": ft,
                "methods_used": ["double_angle", "triangle_eval"],
                **form_meta,
            },
        )

    pool: list[TrigRule] = list(_DOUBLE_BASIC)
    if nt >= 1 or d >= 4.0:
        pool.append(_DOUBLE_EXTRA[0])  # tan(2θ)
    if ft >= 1 or d >= 10.0:
        pool.extend(_DOUBLE_EXTRA[1:])

    rule = ctx.rng.choice(pool)
    pl = rf"\text{{Rewrite }}{rule.prompt}\text{{ using a double-angle identity.}}"
    pt = f"Rewrite {_plain_trig(rule.prompt)} using a double-angle identity."

    return _pack_result(
        pattern="TrigDoubleAngle",
        prompt_latex=pl,
        prompt_text=pt,
        answer_latex=rule.answer,
        answer_text=_plain_trig(rule.answer),
        mode="rewrite",
        family="double_angle",
        n_steps=rule.steps,
        rule_id=rule.rule_id,
        form_id=form_id,
        effective_d=d,
        meta={
            "numeric_tier": nt,
            "format_tier": ft,
            "methods_used": ["double_angle"],
            **form_meta,
        },
    )


# ---------------------------------------------------------------------------
# TrigProductToSum — §7.4 product→sum (sum→product remains stub)
# ---------------------------------------------------------------------------

_PTS_EASY: tuple[TrigRule, ...] = (
    TrigRule(
        r"\sin A\cos B",
        r"\frac{1}{2}\left[\sin(A+B)+\sin(A-B)\right]",
        "product_to_sum",
        "sin_cos",
    ),
    TrigRule(
        r"\sin(3x)\cos(x)",
        r"\frac{1}{2}\left[\sin(4x)+\sin(2x)\right]",
        "product_to_sum",
        "sin_cos",
    ),
    TrigRule(
        r"\sin(4x)\cos(2x)",
        r"\frac{1}{2}\left[\sin(6x)+\sin(2x)\right]",
        "product_to_sum",
        "sin_cos",
    ),
    TrigRule(
        r"\sin(5x)\cos(x)",
        r"\frac{1}{2}\left[\sin(6x)+\sin(4x)\right]",
        "product_to_sum",
        "sin_cos",
    ),
    TrigRule(
        r"\sin(5x)\cos(3x)",
        r"\frac{1}{2}\left[\sin(8x)+\sin(2x)\right]",
        "product_to_sum",
        "sin_cos",
    ),
)

_PTS_FULL: tuple[TrigRule, ...] = (
    TrigRule(
        r"\cos A\cos B",
        r"\frac{1}{2}\left[\cos(A+B)+\cos(A-B)\right]",
        "product_to_sum",
        "cos_cos",
    ),
    TrigRule(
        r"\sin A\sin B",
        r"\frac{1}{2}\left[\cos(A-B)-\cos(A+B)\right]",
        "product_to_sum",
        "sin_sin",
    ),
    TrigRule(
        r"\cos A\sin B",
        r"\frac{1}{2}\left[\sin(A+B)-\sin(A-B)\right]",
        "product_to_sum",
        "cos_sin",
    ),
)


def sample_trig_product_to_sum_item(
    ctx: PrimitiveContext,
    *,
    leaf_id: str | None = None,
) -> TrigRewriteResult:
    """§7.4 product→sum — D=0 sin A cos B; fuller product pool at higher D."""
    settings = dict(getattr(ctx, "settings", None) or {})
    leaf = leaf_id or str(getattr(ctx, "leaf_id", "") or "")
    d = float(getattr(ctx, "topic_d", 0.0) or settings.get("difficulty") or 0.0)
    bands = SkeletonDifficultyBands.from_d(d)
    nt, ft = bands.numeric_tier, bands.format_tier

    form, form_meta = _select_form_catalog(ctx, leaf, CATALOG_NAME)
    form_id = str(form.get("form_id") or "") if form else "product_to_sum"

    pool: list[TrigRule] = list(_PTS_EASY)
    # Old path unlocked fuller pool around D≥12 via allow_product_to_sum.
    if nt >= 2 or d >= 12.0 or ft >= 1:
        pool.extend(_PTS_FULL)

    rule = ctx.rng.choice(pool)
    pl = rf"\text{{Rewrite }}{rule.prompt}\text{{ as a sum.}}"
    pt = f"Rewrite {_plain_trig(rule.prompt)} as a sum."

    return _pack_result(
        pattern="TrigProductToSum",
        prompt_latex=pl,
        prompt_text=pt,
        answer_latex=rule.answer,
        answer_text=_plain_trig(rule.answer),
        mode="rewrite",
        family="product_to_sum",
        n_steps=rule.steps,
        rule_id=rule.rule_id,
        form_id=form_id,
        effective_d=d,
        meta={
            "numeric_tier": nt,
            "format_tier": ft,
            "methods_used": ["product_to_sum"],
            **form_meta,
        },
    )


# ---------------------------------------------------------------------------
# TrigFactorEq — §7.5 factor / quadratic / double-angle equations
# ---------------------------------------------------------------------------

EQ_CATALOG = "precalculus_trig_equations"

_FACTOR_EQ_TEMPLATES: dict[str, tuple[str, str, str, int]] = {
    # key → (prompt, answer, mode, min_format_tier)
    "quadratic_in_trig": (
        r"\text{Solve }2\sin^2\theta-\sin\theta=0\text{ for }0\le\theta<2\pi.",
        r"\theta=0,\frac{\pi}{6},\pi,\frac{5\pi}{6}",
        "quadratic_in_trig",
        0,
    ),
    "quadratic_cos": (
        r"\text{Solve }2\cos^2\theta-1=0\text{ for }0\le\theta<2\pi.",
        r"\theta=\frac{\pi}{4},\frac{3\pi}{4},\frac{5\pi}{4},\frac{7\pi}{4}",
        "quadratic_in_trig",
        0,
    ),
    "quadratic_cos_fact": (
        r"\text{Solve }2\cos^2\theta-\cos\theta=0\text{ for }0\le\theta<2\pi.",
        r"\theta=\frac{\pi}{3},\frac{\pi}{2},\frac{3\pi}{2},\frac{5\pi}{3}",
        "quadratic_in_trig",
        0,
    ),
    "quadratic_sin_plus": (
        r"\text{Solve }2\sin^2\theta+\sin\theta=0\text{ for }0\le\theta<2\pi.",
        r"\theta=0,\pi,\frac{7\pi}{6},\frac{11\pi}{6}",
        "quadratic_in_trig",
        0,
    ),
    "quadratic_tan": (
        r"\text{Solve }\tan^2\theta-1=0\text{ for }0\le\theta<2\pi.",
        r"\theta=\frac{\pi}{4},\frac{3\pi}{4},\frac{5\pi}{4},\frac{7\pi}{4}",
        "quadratic_in_trig",
        0,
    ),
    "factor_fundamental": (
        r"\text{Solve }2\sin\theta\cos\theta=0\text{ for }0\le\theta<2\pi.",
        r"\theta=0,\frac{\pi}{2},\pi,\frac{3\pi}{2}",
        "factor_fundamental",
        0,
    ),
    "factor_cos_sin": (
        r"\text{Solve }\cos\theta(2\sin\theta-1)=0\text{ for }0\le\theta<2\pi.",
        r"\theta=\frac{\pi}{6},\frac{\pi}{2},\frac{5\pi}{6},\frac{3\pi}{2}",
        "factor_fundamental",
        0,
    ),
    "double_angle_equation": (
        r"\text{Solve }\cos(2\theta)=0\text{ for }0\le\theta<\pi.",
        r"\theta=\frac{\pi}{4},\frac{3\pi}{4}",
        "double_angle_equation",
        0,
    ),
    "double_angle_sin": (
        r"\text{Solve }\sin(2\theta)=0\text{ for }0\le\theta<\pi.",
        r"\theta=0,\frac{\pi}{2}",
        "double_angle_equation",
        0,
    ),
    "double_angle_sin_one": (
        r"\text{Solve }\sin(2\theta)=1\text{ for }0\le\theta<\pi.",
        r"\theta=\frac{\pi}{4}",
        "double_angle_equation",
        0,
    ),
    "double_angle_cos_half": (
        r"\text{Solve }\cos(2\theta)=\frac{1}{2}\text{ for }0\le\theta<\pi.",
        r"\theta=\frac{\pi}{6},\frac{5\pi}{6}",
        "double_angle_equation",
        0,
    ),
}


def sample_trig_factor_eq_item(
    ctx: PrimitiveContext,
    *,
    leaf_id: str | None = None,
) -> TrigRewriteResult:
    """§7.5 factoring / multiple-angle equations — D=0 quadratic; unlocks later."""
    settings = dict(getattr(ctx, "settings", None) or {})
    leaf = leaf_id or str(getattr(ctx, "leaf_id", "") or "")
    d = float(getattr(ctx, "topic_d", 0.0) or settings.get("difficulty") or 0.0)
    bands = SkeletonDifficultyBands.from_d(d)
    nt, ft = bands.numeric_tier, bands.format_tier

    form, form_meta = _select_form_catalog(ctx, leaf, EQ_CATALOG)
    form_id = str(form.get("form_id") or "") if form else None
    constraints = dict((form or {}).get("constraints") or {})
    choice = str(constraints.get("choice") or "")

    # Prefer form_id over ambiguous constraint ``choice`` (quadratic also uses choice=factor).
    if form_id == "double_angle_equation" or choice == "cos2":
        keys = [
            "double_angle_equation",
            "double_angle_sin",
            "double_angle_sin_one",
            "double_angle_cos_half",
        ]
    elif form_id == "factor_fundamental" or choice == "sin2":
        keys = ["factor_fundamental", "factor_cos_sin"]
    elif form_id == "quadratic_in_trig":
        keys = [
            "quadratic_in_trig",
            "quadratic_cos",
            "quadratic_cos_fact",
            "quadratic_sin_plus",
            "quadratic_tan",
        ]
    else:
        # D-gated default pool when form is ambiguous / missing.
        keys = [
            "quadratic_in_trig",
            "quadratic_cos",
            "quadratic_cos_fact",
            "quadratic_sin_plus",
            "quadratic_tan",
        ]
        if d >= 8.0:
            keys.extend([
                "factor_fundamental",
                "factor_cos_sin",
                "double_angle_equation",
                "double_angle_sin",
                "double_angle_sin_one",
                "double_angle_cos_half",
            ])

    eligible = [
        k
        for k in keys
        if k in _FACTOR_EQ_TEMPLATES and _FACTOR_EQ_TEMPLATES[k][3] <= ft
    ]
    if not eligible:
        eligible = ["quadratic_in_trig"]
    key = ctx.rng.choice(eligible)
    prompt, answer, mode, _min_ft = _FACTOR_EQ_TEMPLATES[key]
    pt = _plain_trig(prompt.replace(r"\text{", "").replace("}", ""))

    return _pack_result(
        pattern="TrigFactorEq",
        prompt_latex=prompt,
        prompt_text=pt,
        answer_latex=answer,
        answer_text=_plain_trig(answer),
        mode="simplify",
        family=mode,  # type: ignore[arg-type]
        n_steps=1 if key.startswith("quadratic") else 2,
        rule_id=key,
        form_id=form_id or key,
        effective_d=d,
        meta={
            "numeric_tier": nt,
            "format_tier": ft,
            "mode": mode,
            "methods_used": ["trig_equation", mode],
            **form_meta,
        },
    )
