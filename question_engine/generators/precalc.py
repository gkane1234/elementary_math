"""Precalculus generators: trigonometry, logarithms, exponentials, sequences."""

from __future__ import annotations

import math
import random
from fractions import Fraction
from typing import Any, Callable

from ..core.metadata import question_metadata
from ..core.models import Question
from ..frameworks.graphing import include_graph_metadata, origin_centered_bounds
from ..settings.params import (
    exponential_params_from_settings,
    logarithm_params_from_settings,
    sequence_params_from_settings,
    trigonometry_params_from_settings,
)
from .utils import (
    _make_questions,
    format_linear_latex,
    format_monomial_latex,
    frac_latex,
    random_int_range,
)

# Standard unit-circle angles (degrees) and exact values
_UNIT_CIRCLE_DEG: dict[int, tuple[str, str, str]] = {
    0: (r"0", r"1", r"0"),
    30: (r"\frac{1}{2}", r"\frac{\sqrt{3}}{2}", r"\frac{\sqrt{3}}{3}"),
    45: (r"\frac{\sqrt{2}}{2}", r"\frac{\sqrt{2}}{2}", "1"),
    60: (r"\frac{\sqrt{3}}{2}", r"\frac{1}{2}", r"\sqrt{3}"),
    90: (r"1", r"0", r"\infty"),
    120: (r"\frac{\sqrt{3}}{2}", r"-\frac{1}{2}", r"-\sqrt{3}"),
    135: (r"\frac{\sqrt{2}}{2}", r"-\frac{\sqrt{2}}{2}", "-1"),
    150: (r"\frac{1}{2}", r"-\frac{\sqrt{3}}{2}", r"-\frac{\sqrt{3}}{3}"),
    180: (r"0", r"-1", r"0"),
    210: (r"-\frac{1}{2}", r"-\frac{\sqrt{3}}{2}", r"\frac{\sqrt{3}}{3}"),
    225: (r"-\frac{\sqrt{2}}{2}", r"-\frac{\sqrt{2}}{2}", "1"),
    240: (r"-\frac{\sqrt{3}}{2}", r"-\frac{1}{2}", r"\sqrt{3}"),
    270: (r"-1", r"0", r"\infty"),
    300: (r"-\frac{\sqrt{3}}{2}", r"\frac{1}{2}", r"-\sqrt{3}"),
    315: (r"-\frac{\sqrt{2}}{2}", r"\frac{\sqrt{2}}{2}", "-1"),
    330: (r"-\frac{1}{2}", r"\frac{\sqrt{3}}{2}", r"-\frac{\sqrt{3}}{3}"),
    360: (r"0", r"1", r"0"),
}

_RADIAN_LABELS: dict[int, str] = {
    0: "0",
    30: r"\frac{\pi}{6}",
    45: r"\frac{\pi}{4}",
    60: r"\frac{\pi}{3}",
    90: r"\frac{\pi}{2}",
    120: r"\frac{2\pi}{3}",
    135: r"\frac{3\pi}{4}",
    150: r"\frac{5\pi}{6}",
    180: r"\pi",
    210: r"\frac{7\pi}{6}",
    225: r"\frac{5\pi}{4}",
    240: r"\frac{4\pi}{3}",
    270: r"\frac{3\pi}{2}",
    300: r"\frac{5\pi}{3}",
    315: r"\frac{7\pi}{4}",
    330: r"\frac{11\pi}{6}",
    360: r"2\pi",
}


def _pick_unit_circle_angle(params) -> tuple[int, str]:
    candidates = [deg for deg in _UNIT_CIRCLE_DEG if params.angle_min <= deg <= params.angle_max]
    if not candidates:
        candidates = list(_UNIT_CIRCLE_DEG)
    deg = random.choice(candidates)
    if params.angle_unit == "radians":
        return deg, _RADIAN_LABELS[deg]
    if params.angle_unit == "both" and random.choice([True, False]):
        return deg, _RADIAN_LABELS[deg]
    return deg, rf"{deg}^\circ"


def _trig_fn_latex(fn: str, angle_latex: str) -> str:
    return f"\\{fn}\\left({angle_latex}\\right)"


def _trig_evaluate(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = trigonometry_params_from_settings(settings)

    def build() -> tuple[str, str, str | None]:
        deg, angle_latex = _pick_unit_circle_angle(params)
        fn = random.choice(params.functions)
        sin_v, cos_v, tan_v = _UNIT_CIRCLE_DEG[deg]
        values = {"sin": sin_v, "cos": cos_v, "tan": tan_v, "cot": tan_v}
        if fn == "cot" and tan_v in ("0", r"\infty"):
            fn = random.choice(["sin", "cos"])
        prompt = _trig_fn_latex(fn, angle_latex)
        answer = values[fn] if include_answer_key else None
        return prompt, f"{fn}({deg}°)", answer

    return _make_questions(topic, count, include_answer_key, build)


def _simple_trig_equations(topic: str, settings: dict) -> list[Question]:
    """Solve unit-circle trig equations scaling from basic to linear/multiple-angle."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = trigonometry_params_from_settings(settings)
    use_pc = str(topic).startswith("pc_")
    difficulty = settings_difficulty(settings, default=6.0)
    last: dict[str, Any] = {"meta": {}}

    # Exact unit-circle solutions in [0, 360) for common RHS values.
    easy_solutions: dict[tuple[str, str], list[int]] = {
        ("sin", r"0"): [0, 180],
        ("sin", r"\frac{1}{2}"): [30, 150],
        ("sin", r"\frac{\sqrt{2}}{2}"): [45, 135],
        ("sin", r"\frac{\sqrt{3}}{2}"): [60, 120],
        ("sin", r"1"): [90],
        ("cos", r"0"): [90, 270],
        ("cos", r"1"): [0],
        ("cos", r"\frac{1}{2}"): [60, 300],
        ("cos", r"\frac{\sqrt{2}}{2}"): [45, 315],
        ("cos", r"\frac{\sqrt{3}}{2}"): [30, 330],
    }
    mid_linear: list[tuple[str, str, list[int]]] = [
        ("sin", r"2\sin(x) + 1 = 0", [210, 330]),
        ("sin", r"2\sin(x) - \sqrt{3} = 0", [60, 120]),
        ("sin", r"2\sin(x) + \sqrt{3} = 0", [240, 300]),
        ("sin", r"\sqrt{2}\sin(x) + 1 = 0", [225, 315]),
        ("sin", r"2\sin(x) - 1 = 0", [30, 150]),
        ("cos", r"2\cos(x) + 1 = 0", [120, 240]),
        ("cos", r"2\cos(x) + \sqrt{3} = 0", [150, 210]),
        ("cos", r"\sqrt{2}\cos(x) + 1 = 0", [135, 225]),
        ("cos", r"2\cos(x) - \sqrt{3} = 0", [30, 330]),
        ("cos", r"2\cos(x) - 1 = 0", [60, 300]),
    ]
    hard_equations: list[tuple[str, str, list[int]]] = [
        ("sin", r"\sin(2x) = \frac{1}{2}", [15, 75, 195, 255]),
        ("sin", r"\sin(2x) = \frac{\sqrt{3}}{2}", [30, 60, 210, 240]),
        ("sin", r"\sin(2x) = -\frac{1}{2}", [105, 165, 285, 345]),
        ("cos", r"\cos(2x) = \frac{1}{2}", [30, 150, 210, 330]),
        ("cos", r"\cos(2x) = -\frac{1}{2}", [60, 120, 240, 300]),
        ("cos", r"\cos(2x) = 0", [45, 135, 225, 315]),
        ("tan", r"\sqrt{3}\tan(x) + 1 = 0", [150, 330]),
        ("tan", r"\tan(x) + \sqrt{3} = 0", [120, 300]),
        ("tan", r"2\tan(x) - 2 = 0", [45, 225]),
        ("sin", r"4\sin(x) - 1 = 2\sin(x) - 2", [210, 330]),
        ("cos", r"3\cos(x) + 1 = \cos(x)", [120, 240]),
    ]
    allowed_fns = [fn for fn in params.functions if fn in ("sin", "cos")]
    if not allowed_fns:
        allowed_fns = ["sin", "cos"]
    easy_keys = [key for key in easy_solutions if key[0] in allowed_fns]
    mid_pool = [row for row in mid_linear if row[0] in allowed_fns] or mid_linear
    hard_pool = [
        row for row in hard_equations if row[0] in allowed_fns or row[0] == "tan"
    ] or hard_equations

    def _angle_latex(deg: int) -> str:
        if params.angle_unit == "radians":
            f = Fraction(deg, 180)
            if f.numerator == 0:
                return "0"
            n_s = r"\pi" if f.numerator == 1 else rf"{f.numerator}\pi"
            return n_s if f.denominator == 1 else rf"\frac{{{n_s}}}{{{f.denominator}}}"
        if params.angle_unit == "both" and random.choice([True, False]):
            return _RADIAN_LABELS.get(deg, rf"{deg}^\circ")
        return rf"{deg}^\circ"

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        if use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import select_pc_form

            _form, form_stamp = select_pc_form(
                "precalculus_trig_equations",
                d=difficulty,
                leaf_id=str(topic or ""),
            )
        domain_tex = (
            r"0 \le x < 2\pi"
            if params.angle_unit == "radians"
            else r"0^\circ \le x < 360^\circ"
        )
        if difficulty < 6.0:
            fn, rhs = random.choice(easy_keys)
            degs = easy_solutions[(fn, rhs)]
            eq_tex = f"\\{fn}(x) = {rhs}"
            mode_tag = "unit_circle_basic"
        elif difficulty < 14.0:
            _fn, eq_tex, degs = random.choice(mid_pool)
            mode_tag = "linear_trig"
        else:
            _fn, eq_tex, degs = random.choice(hard_pool)
            mode_tag = "multiple_angle_or_linear"
        prompt = rf"\text{{Solve }} {eq_tex} \text{{ for }} {domain_tex}."
        if include_answer_key:
            answers = ", ".join(_angle_latex(deg) for deg in degs)
            answer = rf"x = {answers}"
        else:
            answer = None
        last["meta"] = {
            "primitive_engine": "simple_trig_equations",
            "mode": mode_tag,
            "function_classes": ["trig", "algebraic"],
            "methods_used": ["trig_equation"],
            **form_stamp,
        }
        return prompt, "trig equation", answer

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_trig_equation",
            generator="simple_trig_equations",
            methods_used=["trig_equation"],
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder if use_pc else None,
        settings=settings,
    )


def _trig_unit_circle(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = trigonometry_params_from_settings(settings)

    def build() -> tuple[str, str, str | None]:
        deg, angle_latex = _pick_unit_circle_angle(params)
        fn = random.choice([f for f in ("sin", "cos") if f in params.functions] or ["sin", "cos"])
        sin_v, cos_v, _ = _UNIT_CIRCLE_DEG[deg]
        value = sin_v if fn == "sin" else cos_v
        if random.choice([True, False]):
            prompt = (
                f"\\text{{Find }} {_trig_fn_latex(fn, angle_latex)} "
                f"\\text{{ on the unit circle.}}"
            )
            answer = value if include_answer_key else None
            label = f"unit circle {fn} at {deg}°"
        else:
            prompt = (
                f"\\text{{An angle on the unit circle has }} \\{fn} = {value}. "
                f"\\text{{Which standard angle (in degrees) has this value?}}"
            )
            answer = str(deg) if include_answer_key else None
            label = f"unit circle angle for {fn}={value}"
        return prompt, label, answer

    return _make_questions(topic, count, include_answer_key, build)


def _trig_basic_identities(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = trigonometry_params_from_settings(settings)
    use_pc = str(topic).startswith("pc_")
    d = float(settings["difficulty"] if settings.get("difficulty") is not None else 6)
    last: dict[str, Any] = {"meta": {}}

    pythagorean = [
        (r"\sin^2 \theta + \cos^2 \theta", "1"),
        (r"\sec^2 \theta - \tan^2 \theta", "1"),
        (r"1 + \cot^2 \theta", r"\csc^2 \theta"),
    ]
    reciprocal = [
        (r"\tan \theta", r"\frac{\sin \theta}{\cos \theta}"),
        (r"\cot \theta", r"\frac{\cos \theta}{\sin \theta}"),
        (r"\sec \theta", r"\frac{1}{\cos \theta}"),
        (r"\csc \theta", r"\frac{1}{\sin \theta}"),
    ]

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        family = "pythagorean"
        if use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import (
                pc_form_constraints,
                select_pc_form,
            )

            form, form_stamp = select_pc_form(
                "precalculus_trig_identities",
                d=d,
                leaf_id=str(topic or ""),
            )
            family = str(pc_form_constraints(form).get("family") or "pythagorean")
        elif params.allow_pythagorean_identities and params.allow_reciprocal_identities:
            family = random.choice(["pythagorean", "reciprocal"])
        elif params.allow_reciprocal_identities:
            family = "reciprocal"

        if family == "reciprocal" and (
            params.allow_reciprocal_identities or use_pc
        ):
            pool = reciprocal
        elif params.allow_pythagorean_identities or use_pc:
            pool = pythagorean
        else:
            pool = pythagorean
        lhs, rhs = random.choice(pool)
        if random.choice([True, False]):
            prompt = f"\\text{{Simplify: }} {lhs}"
            answer = rhs if include_answer_key else None
        else:
            prompt = f"\\text{{Rewrite using a fundamental identity: }} {lhs} = {rhs}"
            answer = lhs if include_answer_key else None
        last["meta"] = {
            "primitive_engine": "trig_basic_identities",
            "mode": family,
            "function_classes": ["trig", "algebraic"],
            "methods_used": ["trig_identity", family],
            **form_stamp,
        }
        return prompt, "trig identity", answer

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_trig_identity",
            generator="trig_basic_identities",
            methods_used=["trig_identity"],
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder if use_pc else None,
        settings=settings,
    )


def _random_log_base(params) -> tuple[int | str, str]:
    choices: list[tuple[int | str, str]] = []
    lo, hi = params.base_min, params.base_max
    for base in range(lo, hi + 1):
        choices.append((base, str(base)))
    if params.allow_common_log:
        choices.append(("10", r"10"))
    if params.allow_natural_log:
        choices.append(("e", "e"))
    return random.choice(choices or [(2, "2")])


def _log_base_latex(base_key: int | str, base_label: str) -> str:
    if base_key == "e":
        return r"\ln"
    if base_key == "10":
        return r"\log"
    return rf"\log_{{{base_label}}}"


def _log_evaluate(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = logarithm_params_from_settings(settings)

    def build() -> tuple[str, str, str | None]:
        base_key, base_label = _random_log_base(params)
        if params.require_integer_result:
            exponent = random.randint(1, 6)
            if isinstance(base_key, int):
                argument = base_key**exponent
            elif base_key == "e":
                argument = round(math.e**exponent, 4)
                exponent = exponent
            else:
                argument = 10**exponent
            answer_value = str(exponent)
        else:
            argument = random.randint(params.argument_min, params.argument_max)
            if isinstance(base_key, int):
                answer_value = f"{math.log(argument, base_key):.3g}"
            elif base_key == "e":
                answer_value = f"{math.log(argument):.3g}"
            else:
                answer_value = f"{math.log10(argument):.3g}"
        log_latex = _log_base_latex(base_key, base_label)
        prompt = f"{log_latex}\\left({argument}\\right)"
        answer = answer_value if include_answer_key else None
        return prompt, f"log eval base={base_label}", answer

    return _make_questions(topic, count, include_answer_key, build)


def _log_change_of_base(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = logarithm_params_from_settings(settings)
    use_pc = str(topic).startswith("pc_")
    use_a2 = str(topic).startswith("a2_")
    d = float(settings["difficulty"] if settings.get("difficulty") is not None else 6)
    last: dict[str, Any] = {"meta": {}}

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        rule = "change_of_base"
        if use_a2:
            from question_engine.frameworks.primitives.openstax_a2 import (
                a2_form_constraints,
                select_a2_form,
            )

            form, form_stamp = select_a2_form(
                "algebra2_exp_log",
                d=d,
                leaf_id=str(topic or ""),
            )
            kind = str(a2_form_constraints(form).get("kind") or "properties")
            if kind == "change_of_base":
                rule = "change_of_base"
            else:
                rule = random.choice(["product", "quotient", "power"])
        elif use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import (
                pc_form_constraints,
                select_pc_form,
            )

            form, form_stamp = select_pc_form(
                "precalculus_exp_log",
                d=d,
                leaf_id=str(topic or ""),
            )
            rule = str(pc_form_constraints(form).get("rule") or "change_of_base")

        base = random.randint(params.base_min, params.base_max)
        if rule == "product":
            m = random.randint(2, 9)
            n = random.randint(2, 9)
            prompt = (
                f"\\text{{Expand: }} \\log_{{{base}}}\\left({m * n}\\right)"
            )
            answer = (
                rf"\log_{{{base}}}({m})+\log_{{{base}}}({n})"
                if include_answer_key
                else None
            )
            mode = "product"
            methods = ["log_product"]
        elif rule == "quotient":
            n = random.randint(2, 8)
            m = n * random.randint(2, 6)
            prompt = (
                f"\\text{{Expand: }} \\log_{{{base}}}\\left(\\frac{{{m}}}{{{n}}}\\right)"
            )
            answer = (
                rf"\log_{{{base}}}({m})-\log_{{{base}}}({n})"
                if include_answer_key
                else None
            )
            mode = "quotient"
            methods = ["log_quotient"]
        elif rule == "power":
            arg = random.randint(2, 9)
            p = random.randint(2, 5)
            prompt = (
                f"\\text{{Expand: }} \\log_{{{base}}}\\left({arg}^{{{p}}}\\right)"
            )
            answer = (
                rf"{p}\log_{{{base}}}({arg})" if include_answer_key else None
            )
            mode = "power"
            methods = ["log_power"]
        else:
            exponent = random.randint(2, 5)
            argument = base**exponent
            new_base = random.randint(params.base_min, params.base_max)
            while new_base == base:
                new_base = random.randint(params.base_min, params.base_max)
            prompt = (
                f"\\text{{Rewrite using change of base: }} "
                f"\\log_{{{base}}}({argument})"
            )
            answer = (
                rf"\frac{{\log_{{{new_base}}}({argument})}}{{\log_{{{new_base}}}({base})}}"
                if include_answer_key
                else None
            )
            mode = "change_of_base"
            methods = ["change_of_base"]
        last["meta"] = {
            "primitive_engine": "log_change_of_base",
            "mode": mode,
            "log_base_min": params.base_min,
            "log_base_max": params.base_max,
            "function_classes": ["log", "algebraic"],
            "methods_used": methods,
            **form_stamp,
        }
        return prompt, mode, answer

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_log_props",
            generator="log_change_of_base",
            methods_used=["log_props"],
            knobs={
                "log_base_min": params.base_min,
                "log_base_max": params.base_max,
                "allow_natural_log": getattr(params, "allow_natural_log", False),
                "allow_common_log": getattr(params, "allow_common_log", False),
            },
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder,
        settings=settings,
    )


def _int_log_base(params) -> tuple[int, str]:
    """Prefer integer bases for clean equation answers (OpenStax §4.6 / IA §10.5)."""
    lo, hi = int(params.base_min), int(params.base_max)
    candidates = [b for b in range(max(2, lo), max(hi, 2) + 1) if b != 1]
    if not candidates:
        candidates = [2, 3, 4, 5, 10]
    base = random.choice(candidates)
    return base, str(base)


def _format_log_eq_answer(
    valid: list[int],
    extraneous: list[int] | None = None,
    *,
    include_answer_key: bool,
) -> str | None:
    if not include_answer_key:
        return None
    extra = [e for e in (extraneous or []) if e not in valid]
    valid_parts = [f"x = {v}" for v in sorted(set(valid))]
    extra_parts = [f"x = {e}" for e in sorted(set(extra))]
    if not valid_parts:
        if extra_parts:
            discarded = r" \text{ or } ".join(extra_parts)
            return rf"\text{{no solution}};\ {discarded} \text{{ (extraneous)}}"
        return r"\text{no solution}"
    body = r" \text{ or } ".join(valid_parts)
    if extra_parts:
        discarded = r" \text{ or } ".join(extra_parts)
        return rf"{body};\ {discarded} \text{{ (extraneous)}}"
    return body


def _build_log_definition(params, include_answer_key: bool) -> tuple[str, str, str | None, str]:
    base_key, base_label = _int_log_base(params)
    # Keep modest exponents so D=0 stays textbook-easy.
    exponent = random.randint(1, 4)
    solution = base_key**exponent
    log_latex = _log_base_latex(base_key, base_label)
    prompt = f"{log_latex}(x) = {exponent}"
    answer = _format_log_eq_answer([solution], include_answer_key=include_answer_key)
    return prompt, "log equation", answer, "definition"


def _build_log_linear_argument(
    params, include_answer_key: bool, *, d: float
) -> tuple[str, str, str | None, str]:
    """OpenStax §4.6: log_b(ax + c) = k."""
    base, base_label = _int_log_base(params)
    k = random.randint(1, 3 if d < 12 else 4)
    a = random.choice([1, 2, 3, 4, 5, 7])
    rhs = base**k
    sol = random.randint(1, 8)
    c = rhs - a * sol
    if c == 0:
        c = -a
        sol = (rhs - c) // a
    log_latex = _log_base_latex(base, base_label)
    arg = format_linear_latex(a, c, variable="x")
    prompt = f"{log_latex}\\left({arg}\\right) = {k}"
    answer = _format_log_eq_answer([sol], include_answer_key=include_answer_key)
    return prompt, "log equation", answer, "linear_argument"


def _build_log_algebra_coeff(
    params, include_answer_key: bool
) -> tuple[str, str, str | None, str]:
    """OpenStax §4.6 Ex. 9: a log_b(x) + c = d."""
    base, base_label = _int_log_base(params)
    a = random.choice([2, 3, 4, 5, 6])
    expo = random.randint(1, 3)
    c = random.randint(1, 6)
    d_val = a * expo + c
    sol = base**expo
    log_latex = _log_base_latex(base, base_label)
    prompt = f"{a} {log_latex}(x) + {c} = {d_val}"
    answer = _format_log_eq_answer([sol], include_answer_key=include_answer_key)
    return prompt, "log equation", answer, "algebra_coeff"


def _build_log_product_sum(
    params, include_answer_key: bool, *, d: float
) -> tuple[str, str, str | None, str]:
    """OpenStax IA §10.5 Ex. 10.39: log_b(x) + log_b(x − p) = k; discard extraneous."""
    base, base_label = _int_log_base(params)
    p = random.randint(2, 6 if d < 12 else 9)
    for _ in range(40):
        expo = random.randint(1, 3 if d < 14 else 4)
        product = base**expo
        disc = p * p + 4 * product
        root = int(round(disc**0.5))
        if root * root != disc or (p + root) % 2 != 0:
            continue
        r = (p + root) // 2
        if r <= p:
            continue
        extra = (p - root) // 2
        log_latex = _log_base_latex(base, base_label)
        prompt = f"{log_latex}(x) + {log_latex}(x - {p}) = {expo}"
        answer = _format_log_eq_answer(
            [r],
            [extra] if extra != r else None,
            include_answer_key=include_answer_key,
        )
        return prompt, "log equation", answer, "product_sum"
    # Fallback: log_2(x) + log_2(x − 2) = 3 → x=4; x=-2 extraneous
    log_latex = _log_base_latex(2, "2")
    prompt = f"{log_latex}(x) + {log_latex}(x - 2) = 3"
    answer = _format_log_eq_answer([4], [-2], include_answer_key=include_answer_key)
    return prompt, "log equation", answer, "product_sum"


def _build_log_one_to_one(
    params, include_answer_key: bool, *, d: float
) -> tuple[str, str, str | None, str]:
    """log_b(ax+c) = log_b(dx+e) — equate linear arguments; check domain."""
    _ = d
    base, base_label = _int_log_base(params)
    log_latex = _log_base_latex(base, base_label)
    # Plant a valid root; choose slopes so algebra is one-step.
    sol = random.randint(2, 8)
    a = random.choice([1, 2, 3])
    d_coef = random.choice([1, 2, 3])
    while d_coef == a:
        d_coef = random.choice([1, 2, 3, 4])
    c = random.randint(1, 10)
    # a*sol + c = d_coef*sol + e  ⇒  e = a*sol + c - d_coef*sol
    e = a * sol + c - d_coef * sol
    left = format_linear_latex(a, c, variable="x")
    right = format_linear_latex(d_coef, e, variable="x")
    prompt = f"{log_latex}\\left({left}\\right) = {log_latex}\\left({right}\\right)"
    # Domain: both linear args > 0 at sol (by construction equal and positive if we force).
    left_val = a * sol + c
    if left_val <= 0:
        # Flip constants to keep positive argument.
        c = abs(c) + 1
        e = a * sol + c - d_coef * sol
        left = format_linear_latex(a, c, variable="x")
        right = format_linear_latex(d_coef, e, variable="x")
        prompt = f"{log_latex}\\left({left}\\right) = {log_latex}\\left({right}\\right)"
    answer = _format_log_eq_answer([sol], include_answer_key=include_answer_key)
    return prompt, "log equation", answer, "one_to_one"


def _build_log_one_to_one_quadratic(
    params, include_answer_key: bool
) -> tuple[str, str, str | None, str]:
    """OpenStax §4.6 Ex. 12: log_b(x^2 − p) = log_b(q x); one root fails domain."""
    base, base_label = _int_log_base(params)
    log_latex = _log_base_latex(base, base_label)
    # Roots r > 0 and s < 0 of x^2 − q x + p = 0 with p = r*s < 0:
    # log(x^2 − |p|) wait: x^2 + p = q x with p = r s < 0 ⇒ log(x^2 − |p|) = log(q x).
    r = random.randint(3, 8)
    s = -random.randint(1, 4)
    if r + s == 0:
        s = -1 if r != 1 else -2
    q = r + s
    p = r * s  # negative
    left = rf"x^{{2}} - {abs(p)}"
    right = format_linear_latex(q, 0, variable="x")
    prompt = f"{log_latex}\\left({left}\\right) = {log_latex}\\left({right}\\right)"
    valid: list[int] = []
    extraneous: list[int] = []
    for cand in (r, s):
        left_val = cand * cand + p
        right_val = q * cand
        if left_val > 0 and right_val > 0:
            valid.append(cand)
        else:
            extraneous.append(cand)
    if not valid:
        # Guaranteed fallback: log(x^2 - 6) = log(x) → roots of x^2 - x - 6 = 0 → 3, -2
        prompt = f"{log_latex}\\left(x^{{2}} - 6\\right) = {log_latex}(x)"
        valid, extraneous = [3], [-2]
    answer = _format_log_eq_answer(
        valid, extraneous, include_answer_key=include_answer_key
    )
    return prompt, "log equation", answer, "one_to_one_quadratic"


def _build_log_quotient_diff(
    params, include_answer_key: bool
) -> tuple[str, str, str | None, str]:
    """OpenStax exercises: log_b(x + a) − log_b(x) = log_b(k)."""
    base, base_label = _int_log_base(params)
    k = random.choice([2, 3, 4, 5])
    a = random.randint(2, 12) * (k - 1)
    sol = a // (k - 1)
    log_latex = _log_base_latex(base, base_label)
    prompt = (
        f"{log_latex}\\left(x + {a}\\right) - {log_latex}(x) = {log_latex}({k})"
    )
    answer = _format_log_eq_answer([sol], include_answer_key=include_answer_key)
    return prompt, "log equation", answer, "quotient_diff"


def _log_equation_simple(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = logarithm_params_from_settings(settings)
    use_a2 = str(topic).startswith("a2_")
    use_pc = str(topic).startswith("pc_")
    # Do not use `or 6` — difficulty 0 is valid and must stay 0.
    _raw_d = settings.get("difficulty")
    d = float(6 if _raw_d is None else _raw_d)
    leaf = str(topic or "")
    hard_leaf = leaf.endswith("logarithmic_equations_hard") or leaf.endswith(
        "_logarithmic_equations_hard"
    )
    last: dict[str, Any] = {"meta": {}}

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        kind = "definition"
        if use_a2:
            from question_engine.frameworks.primitives.openstax_a2 import (
                a2_form_constraints,
                select_a2_form,
            )

            form, form_stamp = select_a2_form(
                "algebra2_exp_log",
                d=d,
                leaf_id=leaf,
                rng=random,
            )
            kind = str(a2_form_constraints(form).get("kind") or "definition")
        elif use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import (
                pc_form_constraints,
                select_pc_form,
            )

            form, form_stamp = select_pc_form(
                "precalculus_exp_log",
                d=d,
                leaf_id=leaf,
                rng=random,
            )
            kind = str(pc_form_constraints(form).get("kind") or "definition")
        elif hard_leaf:
            # Non-catalog hard leaf: still avoid definition-only stamps.
            kind = "product_sum" if d < 8 else ("one_to_one" if d < 14 else "quotient_diff")

        kind_aliases = {
            "basic_log_eq": "definition",
            "linear_arg": "linear_argument",
            "algebra_steps": "algebra_coeff",
            "product_equation": "product_sum",
            "log_eq_properties": "product_sum",
        }
        kind = kind_aliases.get(kind, kind)
        builders = {
            "definition": lambda: _build_log_definition(params, include_answer_key),
            "linear_argument": lambda: _build_log_linear_argument(
                params, include_answer_key, d=d
            ),
            "algebra_coeff": lambda: _build_log_algebra_coeff(
                params, include_answer_key
            ),
            "product_sum": lambda: _build_log_product_sum(
                params, include_answer_key, d=d
            ),
            "one_to_one": lambda: _build_log_one_to_one(
                params, include_answer_key, d=d
            ),
            "one_to_one_quadratic": lambda: _build_log_one_to_one_quadratic(
                params, include_answer_key
            ),
            "quotient_diff": lambda: _build_log_quotient_diff(
                params, include_answer_key
            ),
        }
        builder = builders.get(kind) or builders["definition"]
        prompt, topic_label, answer, mode = builder()
        methods = ["log_equation"]
        if mode in {"product_sum", "quotient_diff"}:
            methods.append("log_properties")
        if mode in {"one_to_one", "one_to_one_quadratic"}:
            methods.append("log_1to1")
        if answer and "extraneous" in answer:
            methods.append("extraneous_check")
        last["meta"] = {
            "primitive_engine": "log_equation_simple",
            "mode": mode,
            "methods_used": methods,
            **form_stamp,
        }
        return prompt, topic_label, answer

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_log_equation",
            generator="log_equation_simple",
            methods_used=list(last.get("meta", {}).get("methods_used") or ["log_equation"]),
            answer=answer,
            course_tag="a2" if use_a2 else ("pc" if use_pc else None),
        )

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder if (use_a2 or use_pc) else None,
        settings=settings,
    )


def _exponential_equation_simple(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = exponential_params_from_settings(settings)
    use_pc = str(topic).startswith("pc_")
    use_a2 = str(topic).startswith("a2_")
    d = float(settings["difficulty"] if settings.get("difficulty") is not None else 6)
    last: dict[str, Any] = {"meta": {}}

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        kind = "same_base"
        if use_a2:
            from question_engine.frameworks.primitives.openstax_a2 import (
                a2_form_constraints,
                select_a2_form,
            )

            form, form_stamp = select_a2_form(
                "algebra2_exp_log",
                d=d,
                leaf_id=str(topic or ""),
            )
            kind = str(a2_form_constraints(form).get("kind") or "same_base")
        elif use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import (
                pc_form_constraints,
                select_pc_form,
            )

            form, form_stamp = select_pc_form(
                "precalculus_exp_log",
                d=d,
                leaf_id=str(topic or ""),
            )
            kind = str(pc_form_constraints(form).get("kind") or "same_base")

        if kind == "rewrite_common_base":
            # Textbook-style rewrite-to-common-base (OpenStax §4.6 Ex. 2)
            pair = random.choice(
                [
                    ("4^{x} = 8^{x - 1}", 3),
                    ("8^{x + 2} = 16^{x + 1}", 2),
                    ("9^{x} = 27^{x - 1}", 3),
                    ("25^{x} = 5^{x + 2}", 1),
                ]
            )
            prompt, sol = pair
            answer = f"x = {sol}" if include_answer_key else None
            mode = "rewrite_common_base"
            methods = ["rewrite_common_base"]
        else:
            base = random.randint(params.base_min, params.base_max)
            exponent = random.randint(params.exponent_min, params.exponent_max)
            rhs = base**exponent
            prompt = f"{base}^{{x}} = {rhs}"
            answer = f"x = {exponent}" if include_answer_key else None
            mode = "same_base"
            methods = ["same_base"]
        last["meta"] = {
            "primitive_engine": "exponential_equation_simple",
            "mode": mode,
            "base_min": params.base_min,
            "base_max": params.base_max,
            "exponent_min": params.exponent_min,
            "exponent_max": params.exponent_max,
            "function_classes": ["exp", "algebraic"],
            "methods_used": methods,
            **form_stamp,
        }
        return prompt, "exponential equation", answer

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_exp_equation",
            generator="exponential_equation_simple",
            methods_used=["exp_equation"],
            knobs={
                "base_min": params.base_min,
                "base_max": params.base_max,
                "exponent_min": params.exponent_min,
                "exponent_max": params.exponent_max,
            },
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder,
        settings=settings,
    )


def _exponential_equation_with_log(topic: str, settings: dict) -> list[Question]:
    """OpenStax §4.6 — exponential equations that need logarithms (bases differ)."""
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = exponential_params_from_settings(settings)
    use_pc = str(topic).startswith("pc_")
    use_a2 = str(topic).startswith("a2_")
    d = float(settings["difficulty"] if settings.get("difficulty") is not None else 6)
    last: dict[str, Any] = {"meta": {}}

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        if use_a2:
            from question_engine.frameworks.primitives.openstax_a2 import select_a2_form

            _, form_stamp = select_a2_form(
                "algebra2_exp_log",
                d=d,
                leaf_id=str(topic or ""),
            )
        elif use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import select_pc_form

            _form, form_stamp = select_pc_form(
                "precalculus_exp_log",
                d=d,
                leaf_id=str(topic or ""),
            )

        # Honest "needs log": RHS is not a pure power of the same base.
        # OpenStax shapes: b^{cx} = k, or a^{x+c} = b^{x}, or A e^{kt} = B.
        mode = "needs_log"
        if d < 8:
            base = random.randint(max(2, params.base_min), max(params.base_max, 5))
            coef = random.choice([1, 2, 3]) if d >= 4 else 1
            # Pick k that is NOT a pure power of base.
            k = random.choice([3, 5, 6, 7, 10, 12, 15, 20, 24, 30])
            while k > 1:
                # reject if k is base^n for small n
                pure = False
                pwr = base
                for _ in range(1, 8):
                    if pwr == k:
                        pure = True
                        break
                    if pwr > k:
                        break
                    pwr *= base
                if not pure:
                    break
                k += 1
            expo_tex = format_monomial_latex(coef) or "x"
            prompt = f"{base}^{{{expo_tex}}} = {k}"
            if include_answer_key:
                if coef == 1:
                    answer = rf"x = \log_{{{base}}}({k})"
                else:
                    answer = rf"x = \dfrac{{\log_{{{base}}}({k})}}{{{coef}}}"
            else:
                answer = None
        elif d < 16:
            # Different bases: a^{x+c} = b^{x} (OpenStax Ex. 5 style)
            a = random.choice([2, 3, 4, 5])
            b = random.choice([2, 3, 4, 5, 6, 7])
            while b == a:
                b = random.choice([2, 3, 4, 5, 6, 7, 10])
            c = random.randint(1, 3)
            prompt = f"{a}^{{x + {c}}} = {b}^{{x}}"
            if include_answer_key:
                if c == 1:
                    answer = rf"x = \dfrac{{\ln({a})}}{{\ln({b}) - \ln({a})}}"
                else:
                    answer = rf"x = \dfrac{{{c}\ln({a})}}{{\ln({b}) - \ln({a})}}"
            else:
                answer = None
            mode = "different_bases"
        else:
            # Continuous form: A e^{kt} = B (OpenStax Ex. 6)
            A = random.choice([2, 3, 4, 5, 10, 20])
            B = random.choice([6, 11, 12, 15, 20, 50, 100])
            while B == A:
                B = random.choice([7, 11, 15, 25, 50])
            k = random.choice([1, 2, 3, 5])
            # Prefer variable x for leaf consistency (catalog says solve for x).
            prompt = f"{A} e^{{{k} x}} = {B}"
            if include_answer_key:
                if A == 1:
                    answer = rf"x = \dfrac{{\ln({B})}}{{{k}}}"
                else:
                    answer = rf"x = \dfrac{{\ln\!\left(\dfrac{{{B}}}{{{A}}}\right)}}{{{k}}}"
            else:
                answer = None
            mode = "exp_ae_kt"

        last["meta"] = {
            "primitive_engine": "exponential_equation_with_log",
            "mode": mode,
            "function_classes": ["exp", "log", "algebraic"],
            "methods_used": ["take_log"],
            **form_stamp,
        }
        return prompt, "exponential equation with log", answer

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_exp_equation",
            generator="exponential_equation_with_log",
            methods_used=["take_log"],
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder if (use_pc or use_a2) else None,
        settings=settings,
    )


def _seq_d(settings: dict) -> float:
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    return settings_difficulty(settings, default=6.0)


def _arith_explicit_latex(a1: int, d: int) -> str:
    c = a1 - d
    if d == 1:
        lead = "n"
    elif d == -1:
        lead = "-n"
    else:
        lead = f"{d}n"
    if c == 0:
        return f"a_n = {lead}"
    return f"a_n = {lead} + {c}" if c > 0 else f"a_n = {lead} - {abs(c)}"


def _geom_explicit_latex(a1: int, r: int) -> str:
    r_tex = f"({r})" if r < 0 else str(r)
    if a1 == 1:
        return f"a_n = {r_tex}^{{n-1}}"
    if a1 == -1:
        return f"a_n = -{r_tex}^{{n-1}}"
    return f"a_n = {a1} \\cdot {r_tex}^{{n-1}}"


def _sum_terms_latex(terms: list[int]) -> str:
    parts: list[str] = []
    for idx, t in enumerate(terms):
        if idx == 0:
            parts.append(str(t))
        elif t < 0:
            parts.append(f"- {abs(t)}")
        else:
            parts.append(f"+ {t}")
    return " ".join(parts)


def _sequence_arithmetic_nth_term(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = sequence_params_from_settings(settings)
    d_val = _seq_d(settings)
    is_general = "general" in str(topic or "").lower()

    def build() -> tuple[str, str, str | None]:
        a1 = random.randint(params.first_term_min, params.first_term_max)
        step = random.randint(params.common_diff_min, params.common_diff_max)
        while step == 0:
            step = random.randint(params.common_diff_min, params.common_diff_max)
        n = random.randint(params.nth_min, params.nth_max)
        an = a1 + (n - 1) * step

        modes = ["find_nth_params", "find_nth_list"]
        if d_val >= 4.0:
            modes.append("explicit_formula")
        if d_val >= 6.0:
            modes.append("recursive_formula")
        if d_val >= 8.0:
            modes.append("find_nth_from_ak")
        if is_general and d_val >= 6.0:
            modes.append("general_pattern")
        mode = random.choice(modes)

        if mode == "find_nth_list":
            terms = ", ".join(str(a1 + i * step) for i in range(4))
            prompt = (
                rf"\text{{Find the }} {n}^{{\text{{th}}}} \text{{ term of the arithmetic sequence: }} "
                rf"{terms}, \dots"
            )
            answer = str(an)
        elif mode == "explicit_formula":
            terms = ", ".join(str(a1 + i * step) for i in range(4))
            prompt = (
                rf"\text{{Write an explicit formula for the }} n^{{\text{{th}}}} \text{{ term of the sequence: }} "
                rf"{terms}, \dots"
            )
            answer = _arith_explicit_latex(a1, step)
        elif mode == "recursive_formula":
            terms = ", ".join(str(a1 + i * step) for i in range(4))
            prompt = (
                rf"\text{{Write a recursive formula for the arithmetic sequence: }} "
                rf"{terms}, \dots"
            )
            op_s = f"+ {step}" if step > 0 else f"- {abs(step)}"
            answer = rf"a_1 = {a1},\ a_n = a_{{n-1}} {op_s}"
        elif mode == "find_nth_from_ak":
            k = random.randint(2, max(2, min(6, n - 1))) if n > 2 else 2
            if n <= k:
                n = k + random.randint(2, 6)
                an = a1 + (n - 1) * step
            ak = a1 + (k - 1) * step
            if d_val >= 14.0 and random.random() < 0.5:
                j = k + random.randint(2, 4)
                if j == n:
                    j += 1
                aj = a1 + (j - 1) * step
                prompt = (
                    rf"\text{{In an arithmetic sequence, }} a_{{{k}}} = {ak} \text{{ and }} "
                    rf"a_{{{j}}} = {aj}. \text{{ Find }} a_{{{n}}}."
                )
            else:
                prompt = (
                    rf"\text{{In an arithmetic sequence, }} a_{{{k}}} = {ak} \text{{ and }} "
                    rf"d = {step}. \text{{ Find the }} {n}^{{\text{{th}}}} \text{{ term}}."
                )
            answer = str(an)
        elif mode == "general_pattern":
            c = random.randint(-4, 6)
            listed = ", ".join(str(i * i + c) for i in range(1, 5))
            prompt = (
                rf"\text{{Find the }} {n}^{{\text{{th}}}} \text{{ term of the sequence: }} "
                rf"{listed}, \dots"
            )
            answer = str(n * n + c)
        else:
            prompt = (
                f"\\text{{Find the }} {n}^{{\\text{{th}}}} \\text{{ term of the arithmetic sequence "
                f"with }} a_1 = {a1} \\text{{ and }} d = {step}."
            )
            answer = str(an)

        return prompt, f"arithmetic a_{n}", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _sequence_geometric_nth_term(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = sequence_params_from_settings(settings)
    d_val = _seq_d(settings)

    def build() -> tuple[str, str, str | None]:
        a1 = random.randint(params.first_term_min, params.first_term_max)
        if a1 == 0:
            a1 = 1
        lo, hi = params.common_ratio_min, params.common_ratio_max
        if not params.allow_negative_ratio:
            lo, hi = max(1, lo), max(1, hi)
        r = random.randint(lo, hi)
        while r in (0, 1, -1):
            r = random.randint(lo, hi)
        n = random.randint(params.nth_min, params.nth_max)
        an = a1 * (r ** (n - 1))

        modes = ["find_nth_params", "find_nth_list"]
        if d_val >= 4.0:
            modes.append("explicit_formula")
        if d_val >= 6.0:
            modes.append("recursive_formula")
        if d_val >= 8.0:
            modes.append("find_nth_from_ak")
        mode = random.choice(modes)

        if mode == "find_nth_list":
            terms = ", ".join(str(a1 * (r ** i)) for i in range(4))
            prompt = (
                rf"\text{{Find the }} {n}^{{\text{{th}}}} \text{{ term of the geometric sequence: }} "
                rf"{terms}, \dots"
            )
            answer = str(an)
        elif mode == "explicit_formula":
            terms = ", ".join(str(a1 * (r ** i)) for i in range(4))
            prompt = (
                rf"\text{{Write an explicit formula for the }} n^{{\text{{th}}}} \text{{ term of the geometric sequence: }} "
                rf"{terms}, \dots"
            )
            answer = _geom_explicit_latex(a1, r)
        elif mode == "recursive_formula":
            terms = ", ".join(str(a1 * (r ** i)) for i in range(4))
            prompt = (
                rf"\text{{Write a recursive formula for the geometric sequence: }} "
                rf"{terms}, \dots"
            )
            r_tex = f"({r})" if r < 0 else str(r)
            answer = rf"a_1 = {a1},\ a_n = {r_tex} \cdot a_{{n-1}}"
        elif mode == "find_nth_from_ak":
            k = random.randint(2, max(2, min(4, n - 1))) if n > 2 else 2
            if n <= k:
                n = k + random.randint(2, 4)
                an = a1 * (r ** (n - 1))
            ak = a1 * (r ** (k - 1))
            prompt = (
                rf"\text{{In a geometric sequence, }} a_{{{k}}} = {ak} \text{{ and }} "
                rf"r = {r}. \text{{ Find the }} {n}^{{\text{{th}}}} \text{{ term}}."
            )
            answer = str(an)
        else:
            prompt = (
                f"\\text{{Find the }} {n}^{{\\text{{th}}}} \\text{{ term of the geometric sequence "
                f"with }} a_1 = {a1} \\text{{ and }} r = {r}."
            )
            answer = str(an)

        return prompt, f"geometric a_{n}", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _sequence_arithmetic_geometric_mean(topic: str, settings: dict) -> list[Question]:
    """Find arithmetic/geometric means or insert missing sequence terms."""
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = sequence_params_from_settings(settings)
    d_val = _seq_d(settings)

    def build() -> tuple[str, str, str | None]:
        modes = ["arith_mean", "geo_mean"]
        if d_val >= 6.0:
            modes.append("insert_arith_means")
        if d_val >= 8.0:
            modes.append("insert_geo_means")
        mode = random.choice(modes)

        if mode == "geo_mean":
            a = random.randint(1, max(2, abs(params.first_term_max)))
            lo, hi = params.common_ratio_min, params.common_ratio_max
            if not params.allow_negative_ratio:
                lo, hi = max(2, lo), max(2, hi)
            r = random.randint(lo, hi)
            while r in (0, 1, -1):
                r = random.randint(lo, hi)
            c = a * r * r
            prompt = rf"\text{{Find the geometric mean of }} {a} \text{{ and }} {c}."
            answer = str(abs(a * r))
        elif mode == "insert_arith_means":
            a1 = random.randint(params.first_term_min, params.first_term_max)
            step = random.randint(params.common_diff_min, params.common_diff_max)
            while step == 0:
                step = random.randint(params.common_diff_min, params.common_diff_max)
            n_means = 2 if d_val >= 10.0 and random.random() < 0.6 else 1
            if n_means == 1:
                a3 = a1 + 2 * step
                prompt = rf"\text{{Find the missing term in the arithmetic sequence: }} {a1},\ \text{{\_\_\_}},\ {a3}."
                answer = str(a1 + step)
            else:
                a4 = a1 + 3 * step
                prompt = (
                    rf"\text{{Find the two arithmetic means between }} {a1} \text{{ and }} {a4}."
                )
                answer = f"{a1 + step},\\ {a1 + 2 * step}"
        elif mode == "insert_geo_means":
            a1 = random.randint(1, max(2, min(6, abs(params.first_term_max))))
            r = random.randint(2, max(2, min(4, params.common_ratio_max)))
            n_means = 2 if d_val >= 12.0 and random.random() < 0.6 else 1
            if n_means == 1:
                a3 = a1 * r * r
                prompt = rf"\text{{Find the positive missing term in the geometric sequence: }} {a1},\ \text{{\_\_\_}},\ {a3}."
                answer = str(a1 * r)
            else:
                a4 = a1 * (r ** 3)
                prompt = (
                    rf"\text{{Find the two geometric means between }} {a1} \text{{ and }} {a4}."
                )
                answer = f"{a1 * r},\\ {a1 * r * r}"
        else:
            a = random.randint(params.first_term_min, params.first_term_max)
            c = random.randint(params.first_term_min, params.first_term_max)
            while c == a:
                c = random.randint(params.first_term_min, params.first_term_max)
            prompt = rf"\text{{Find the arithmetic mean of }} {a} \text{{ and }} {c}."
            mean = Fraction(a + c, 2)
            answer = frac_latex(mean) if mean.denominator != 1 else str(mean.numerator)
        return prompt, "arithmetic or geometric mean", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _sequence_arithmetic_series(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = sequence_params_from_settings(settings)
    d_val = _seq_d(settings)

    def build() -> tuple[str, str, str | None]:
        a1 = random.randint(params.first_term_min, params.first_term_max)
        step = random.randint(params.common_diff_min, params.common_diff_max)
        while step == 0:
            step = random.randint(params.common_diff_min, params.common_diff_max)
        n = random.randint(max(3, params.nth_min), max(4, params.nth_max))
        an = a1 + (n - 1) * step
        total = n * (a1 + an) // 2

        modes = ["from_a1_d"]
        if d_val >= 4.0:
            modes.append("from_a1_an")
        if d_val >= 6.0:
            modes.append("listed_series")
        if d_val >= 8.0:
            modes.append("sigma")
        if d_val >= 12.0:
            modes.append("find_a1")
        mode = random.choice(modes)

        if mode == "from_a1_an":
            prompt = (
                rf"\text{{Find }} S_{{{n}}} \text{{ for the arithmetic series with }} "
                rf"a_1 = {a1},\ a_{{{n}}} = {an}, \text{{ and }} n = {n}."
            )
            answer = str(total)
        elif mode == "listed_series":
            shown = [a1, a1 + step, a1 + 2 * step]
            end_s = f"+ ({an})" if an < 0 else f"+ {an}"
            prompt = (
                rf"\text{{Evaluate the arithmetic series: }} "
                rf"{_sum_terms_latex(shown)} + \dots {end_s}."
            )
            answer = str(total)
        elif mode == "sigma":
            c = a1 - step
            if step == 1:
                body = "k"
            elif step == -1:
                body = "-k"
            else:
                body = f"{step}k"
            if c > 0:
                body = f"{body} + {c}"
            elif c < 0:
                body = f"{body} - {abs(c)}"
            prompt = rf"\text{{Evaluate: }} \sum_{{k=1}}^{{{n}}} \left({body}\right)"
            answer = str(total)
        elif mode == "find_a1":
            prompt = (
                rf"\text{{An arithmetic series has }} S_{{{n}}} = {total},\ "
                rf"d = {step}, \text{{ and }} n = {n}. \text{{ Find }} a_1."
            )
            answer = str(a1)
        else:
            prompt = (
                rf"\text{{Find the sum of the first }} {n} \text{{ terms of the arithmetic "
                rf"sequence with }} a_1 = {a1} \text{{ and }} d = {step}."
            )
            answer = str(total)
        return prompt, f"arithmetic series S_{n}", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _sequence_geometric_series(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d_val = _seq_d(settings)

    def build() -> tuple[str, str, str | None]:
        a1 = random.randint(1, 5)
        r = random.choice([2, 3, -2, -3])
        n = random.randint(3, 6 if d_val < 12.0 else 7)
        total = n * a1 if r == 1 else a1 * (r**n - 1) // (r - 1)

        modes = ["from_a1_r"]
        if d_val >= 4.0:
            modes.append("listed_series")
        if d_val >= 8.0:
            modes.append("sigma")
        if d_val >= 10.0:
            modes.append("infinite")
        mode = random.choice(modes)

        if mode == "listed_series":
            terms = [a1 * (r**i) for i in range(3)]
            last = a1 * (r ** (n - 1))
            end_s = f"+ ({last})" if last < 0 else f"+ {last}"
            prompt = (
                rf"\text{{Evaluate the geometric series: }} "
                rf"{_sum_terms_latex(terms)} + \dots {end_s}."
            )
            answer = str(total)
        elif mode == "sigma":
            r_tex = f"({r})" if r < 0 else str(r)
            term_tex = f"{r_tex}^{{k-1}}" if a1 == 1 else f"{a1}\\cdot {r_tex}^{{k-1}}"
            prompt = rf"\text{{Evaluate: }} \sum_{{k=1}}^{{{n}}} {term_tex}"
            answer = str(total)
        elif mode == "infinite":
            a_inf = random.randint(2, 9)
            den = random.choice([2, 3, 4, 5])
            sign = random.choice([1, -1]) if d_val >= 14.0 else 1
            r_frac = Fraction(sign, den)
            s_inf = Fraction(a_inf) / (1 - r_frac)
            r_disp = frac_latex(r_frac)
            if sign < 0:
                r_disp = rf"\left({r_disp}\right)"
            prompt = rf"\text{{Find the sum of the infinite geometric series: }} \sum_{{k=0}}^{{\infty}} {a_inf}\left({frac_latex(r_frac)}\right)^{{k}}"
            answer = frac_latex(s_inf)
        else:
            prompt = (
                rf"\text{{Find the sum of the first }} {n} \text{{ terms of the geometric "
                rf"sequence with }} a_1 = {a1} \text{{ and }} r = {r}."
            )
            answer = str(total)
        return prompt, f"geometric series S_{n}", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _trig_sum_difference(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta
    from question_engine.settings.params import apply_trigonometry_continuous_knobs

    local = apply_trigonometry_continuous_knobs(settings)
    use_pc = str(topic).startswith("pc_")
    difficulty = float(
        local["difficulty"]
        if local.get("difficulty") is not None
        else (settings["difficulty"] if settings.get("difficulty") is not None else 6)
    )
    last: dict[str, Any] = {"meta": {}}
    pool = [
        (r"\sin(\alpha+\beta)", r"\sin\alpha\cos\beta+\cos\alpha\sin\beta"),
        (r"\sin(\alpha-\beta)", r"\sin\alpha\cos\beta-\cos\alpha\sin\beta"),
        (r"\cos(\alpha+\beta)", r"\cos\alpha\cos\beta-\sin\alpha\sin\beta"),
        (r"\cos(\alpha-\beta)", r"\cos\alpha\cos\beta+\sin\alpha\sin\beta"),
    ]
    if bool(local.get("allow_tan", False)) or _continuous_d_absent(settings):
        pool.append(
            (
                r"\tan(\alpha+\beta)",
                r"\frac{\tan\alpha+\tan\beta}{1-\tan\alpha\tan\beta}",
            )
        )

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        if use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import select_pc_form

            _form, form_stamp = select_pc_form(
                "precalculus_trig_identities",
                d=difficulty,
                leaf_id=str(topic or ""),
            )
        choice = random.choice(pool)
        prompt = rf"\text{{Expand }}{choice[0]}."
        last["meta"] = {
            "primitive_engine": "trig_sum_difference",
            "mode": "sum_difference",
            "function_classes": ["trig", "algebraic"],
            "methods_used": ["sum_difference"],
            **form_stamp,
        }
        return prompt, "sum/difference identity", choice[1] if keyed else None

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_trig_identity",
            generator="trig_sum_difference",
            methods_used=["sum_difference"],
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        keyed,
        build,
        metadata_builder=metadata_builder if use_pc else None,
        settings=settings,
    )


def _continuous_d_absent(settings: dict) -> bool:
    return "difficulty" not in settings or settings["difficulty"] is None


def _trig_multiple_angle(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta
    from question_engine.settings.params import apply_trigonometry_continuous_knobs

    local = apply_trigonometry_continuous_knobs(settings)
    use_pc = str(topic).startswith("pc_")
    difficulty = float(
        local["difficulty"]
        if local.get("difficulty") is not None
        else (settings["difficulty"] if settings.get("difficulty") is not None else 6)
    )
    last: dict[str, Any] = {"meta": {}}
    pool = [
        (r"\sin(2\theta)", r"2\sin\theta\cos\theta"),
        (r"\cos(2\theta)", r"\cos^2\theta-\sin^2\theta"),
    ]
    if bool(local.get("allow_tan", False)) or _continuous_d_absent(settings):
        pool.append(
            (r"\tan(2\theta)", r"\frac{2\tan\theta}{1-\tan^2\theta}")
        )
    if bool(local.get("allow_double_angle_identities", True)) or _continuous_d_absent(
        settings
    ):
        pool.append((r"\sin\theta\cos\theta", r"\frac{1}{2}\sin(2\theta)"))

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        if use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import select_pc_form

            _form, form_stamp = select_pc_form(
                "precalculus_trig_identities",
                d=difficulty,
                leaf_id=str(topic or ""),
            )
        choice = random.choice(pool)
        prompt = rf"\text{{Rewrite }}{choice[0]}\text{{ using a double-angle identity.}}"
        last["meta"] = {
            "primitive_engine": "trig_multiple_angle",
            "mode": "double_angle",
            "function_classes": ["trig", "algebraic"],
            "methods_used": ["double_angle"],
            **form_stamp,
        }
        return prompt, "multiple-angle identity", choice[1] if keyed else None

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_trig_identity",
            generator="trig_multiple_angle",
            methods_used=["double_angle"],
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        keyed,
        build,
        metadata_builder=metadata_builder if use_pc else None,
        settings=settings,
    )


def _trig_product_to_sum(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta
    from question_engine.settings.params import apply_trigonometry_continuous_knobs

    local = apply_trigonometry_continuous_knobs(settings)
    use_pc = str(topic).startswith("pc_")
    difficulty = float(
        local["difficulty"]
        if local.get("difficulty") is not None
        else (settings["difficulty"] if settings.get("difficulty") is not None else 6)
    )
    last: dict[str, Any] = {"meta": {}}
    # At low continuous D, product-to-sum is locked; fall back to a single
    # sin·cos identity so the generator still produces valid prompts.
    full_pool = [
        (
            r"\sin A\cos B",
            r"\frac{1}{2}\left[\sin(A+B)+\sin(A-B)\right]",
        ),
        (
            r"\cos A\cos B",
            r"\frac{1}{2}\left[\cos(A+B)+\cos(A-B)\right]",
        ),
        (
            r"\sin A\sin B",
            r"\frac{1}{2}\left[\cos(A-B)-\cos(A+B)\right]",
        ),
    ]
    if _continuous_d_absent(settings) or bool(
        local.get("allow_product_to_sum_identities", True)
    ):
        pool = full_pool
    else:
        pool = [full_pool[0]]

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        if use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import select_pc_form

            _form, form_stamp = select_pc_form(
                "precalculus_trig_identities",
                d=difficulty,
                leaf_id=str(topic or ""),
            )
        choice = random.choice(pool)
        prompt = rf"\text{{Rewrite }}{choice[0]}\text{{ as a sum.}}"
        last["meta"] = {
            "primitive_engine": "trig_product_to_sum",
            "mode": "product_to_sum",
            "function_classes": ["trig", "algebraic"],
            "methods_used": ["product_to_sum"],
            **form_stamp,
        }
        return prompt, "product-to-sum", choice[1] if keyed else None

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_trig_identity",
            generator="trig_product_to_sum",
            methods_used=["product_to_sum"],
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        keyed,
        build,
        metadata_builder=metadata_builder if use_pc else None,
        settings=settings,
    )


def _trig_factoring_equations(topic: str, settings: dict) -> list[Question]:
    """Simple trig equations that factor with fundamental identities."""
    from question_engine.frameworks.primitives.algebraic_ml import enrich_algebraic_meta

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    use_pc = str(topic).startswith("pc_")
    difficulty = float(settings["difficulty"] if settings.get("difficulty") is not None else 6)
    last: dict[str, Any] = {"meta": {}}

    templates: dict[str, list[tuple[str, str, str]]] = {
        "sin2": [
            (
                r"\text{Solve }2\sin\theta\cos\theta=0\text{ for }0\le\theta<2\pi.",
                r"\theta=0,\frac{\pi}{2},\pi,\frac{3\pi}{2}",
                "factor_fundamental",
            ),
            (
                r"\text{Solve }\cos\theta(2\sin\theta-1)=0\text{ for }0\le\theta<2\pi.",
                r"\theta=\frac{\pi}{6},\frac{\pi}{2},\frac{5\pi}{6},\frac{3\pi}{2}",
                "factor_fundamental",
            ),
            (
                r"\text{Solve }\sin\theta(2\cos\theta-1)=0\text{ for }0\le\theta<2\pi.",
                r"\theta=0,\frac{\pi}{3},\pi,\frac{5\pi}{3}",
                "factor_fundamental",
            ),
        ],
        "cos2": [
            (
                r"\text{Solve }\cos(2\theta)=0\text{ for }0\le\theta<\pi.",
                r"\theta=\frac{\pi}{4},\frac{3\pi}{4}",
                "double_angle_equation",
            ),
            (
                r"\text{Solve }\sin(2\theta)=0\text{ for }0\le\theta<\pi.",
                r"\theta=0,\frac{\pi}{2}",
                "double_angle_equation",
            ),
            (
                r"\text{Solve }\sin(2\theta)=1\text{ for }0\le\theta<\pi.",
                r"\theta=\frac{\pi}{4}",
                "double_angle_equation",
            ),
            (
                r"\text{Solve }\cos(2\theta)=\frac{1}{2}\text{ for }0\le\theta<\pi.",
                r"\theta=\frac{\pi}{6},\frac{5\pi}{6}",
                "double_angle_equation",
            ),
            (
                r"\text{Solve }\sin(3\theta)=0\text{ for }0\le\theta<\pi.",
                r"\theta=0,\frac{\pi}{3},\frac{2\pi}{3}",
                "double_angle_equation",
            ),
        ],
        "factor": [
            (
                r"\text{Solve }2\sin^2\theta-\sin\theta=0\text{ for }0\le\theta<2\pi.",
                r"\theta=0,\frac{\pi}{6},\pi,\frac{5\pi}{6}",
                "quadratic_in_trig",
            ),
            (
                r"\text{Solve }2\cos^2\theta-\cos\theta=0\text{ for }0\le\theta<2\pi.",
                r"\theta=\frac{\pi}{3},\frac{\pi}{2},\frac{3\pi}{2},\frac{5\pi}{3}",
                "quadratic_in_trig",
            ),
            (
                r"\text{Solve }2\cos^2\theta-1=0\text{ for }0\le\theta<2\pi.",
                r"\theta=\frac{\pi}{4},\frac{3\pi}{4},\frac{5\pi}{4},\frac{7\pi}{4}",
                "quadratic_in_trig",
            ),
            (
                r"\text{Solve }\tan^2\theta-1=0\text{ for }0\le\theta<2\pi.",
                r"\theta=\frac{\pi}{4},\frac{3\pi}{4},\frac{5\pi}{4},\frac{7\pi}{4}",
                "quadratic_in_trig",
            ),
        ],
    }

    def build() -> tuple[str, str, str | None]:
        form_stamp: dict[str, Any] = {}
        choice = "factor"
        if use_pc:
            from question_engine.frameworks.primitives.openstax_precalc import (
                pc_form_constraints,
                select_pc_form,
            )

            form, form_stamp = select_pc_form(
                "precalculus_trig_equations",
                d=difficulty,
                leaf_id=str(topic or ""),
            )
            cons = pc_form_constraints(form)
            choice = str(cons.get("choice") or form.get("form_id") or "factor")
            if choice not in templates:
                # Map form_id → template key
                fid = str(form.get("form_id") or "")
                if "double" in fid:
                    choice = "cos2"
                elif "quadratic" in fid:
                    choice = "factor"
                elif "factor" in fid:
                    choice = "sin2"
                else:
                    choice = random.choice(list(templates))
        else:
            choice = random.choice(list(templates))
        prompt, answer, mode = random.choice(templates[choice])
        last["meta"] = {
            "primitive_engine": "trig_factoring_equations",
            "mode": mode,
            "function_classes": ["trig", "algebraic"],
            "methods_used": ["trig_equation", mode],
            **form_stamp,
        }
        return prompt, "trig factoring equation", answer if keyed else None

    def metadata_builder(_p: str, _t: str, answer: str | None) -> dict[str, Any]:
        return enrich_algebraic_meta(
            last.get("meta"),
            pack="structured_trig_equation",
            generator="trig_factoring_equations",
            methods_used=["trig_equation"],
            answer=answer,
            course_tag="pc" if use_pc else "a2",
        )

    return _make_questions(
        topic,
        count,
        keyed,
        build,
        metadata_builder=metadata_builder if use_pc else None,
        settings=settings,
    )


def _vector_3d_basics(topic: str, settings: dict) -> list[Question]:
    """3D vectors: magnitude, unit vectors, linear combinations, and 3D distance."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty
    from .utils import simplified_sqrt_latex

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            x, y, z = random.choice([(3, 4, 0), (0, 3, 4), (1, 2, 2), (2, 1, 2), (2, 3, 6)])
            mag = int(math.isqrt(x * x + y * y + z * z))
            prompt = rf"\text{{Find the magnitude of }}\langle {x},{y},{z}\rangle."
            return prompt, "3d vector magnitude", str(mag) if keyed else None

        if d < 14.0:
            if random.choice([True, False]):
                bx, by, bz = random.choice([(1, 2, 2), (2, 3, 6), (4, 4, 7), (1, 4, 8), (2, 6, 9)])
                x = bx * random.choice([-1, 1])
                y = by * random.choice([-1, 1])
                z = bz * random.choice([-1, 1])
                if x > 0 and y > 0 and z > 0:
                    x = -x
                root = int(math.isqrt(x * x + y * y + z * z))
                prompt = rf"\text{{Find a unit vector in the direction of }}\langle {x},{y},{z}\rangle."
                ux = frac_latex(Fraction(x, root))
                uy = frac_latex(Fraction(y, root))
                uz = frac_latex(Fraction(z, root))
                answer = rf"\left\langle {ux}, {uy}, {uz}\right\rangle"
                return prompt, "3d unit vector", answer if keyed else None
            u = tuple(random.randint(-5, 5) for _ in range(3))
            v = tuple(random.randint(-5, 5) for _ in range(3))
            c1 = random.choice([2, 3])
            c2 = random.choice([-3, -2, 2, 3])
            res = tuple(c1 * u[i] + c2 * v[i] for i in range(3))
            sign = "+" if c2 > 0 else "-"
            prompt = (
                rf"\text{{Find }} {c1}\langle {u[0]},{u[1]},{u[2]}\rangle "
                rf"{sign} {abs(c2)}\langle {v[0]},{v[1]},{v[2]}\rangle."
            )
            answer = rf"\langle {res[0]}, {res[1]}, {res[2]}\rangle"
            return prompt, "3d linear combination", answer if keyed else None

        # High D: magnitude of a 3D linear combination or distance between 3D points (exact radical).
        if random.choice([True, False]):
            u = tuple(random.randint(-4, 4) for _ in range(3))
            v = tuple(random.randint(-4, 4) for _ in range(3))
            c1 = random.choice([2, 3])
            c2 = random.choice([-3, -2, 2])
            res = tuple(c1 * u[i] + c2 * v[i] for i in range(3))
            while res == (0, 0, 0):
                u = (1, -2, 3)
                res = tuple(c1 * u[i] + c2 * v[i] for i in range(3))
            mag_sq = sum(k * k for k in res)
            sign = "+" if c2 > 0 else "-"
            prompt = (
                rf"\text{{Find }} \left\lVert {c1}\langle {u[0]},{u[1]},{u[2]}\rangle "
                rf"{sign} {abs(c2)}\langle {v[0]},{v[1]},{v[2]}\rangle \right\rVert."
            )
            return prompt, "3d combination magnitude", simplified_sqrt_latex(mag_sq) if keyed else None
        p = tuple(random.randint(-6, 6) for _ in range(3))
        q = tuple(random.randint(-6, 6) for _ in range(3))
        while p == q:
            q = tuple(random.randint(-6, 6) for _ in range(3))
        dist_sq = sum((q[i] - p[i]) ** 2 for i in range(3))
        prompt = (
            rf"\text{{Find the exact distance between }} ({p[0]},{p[1]},{p[2]}) "
            rf"\text{{ and }} ({q[0]},{q[1]},{q[2]})."
        )
        return prompt, "3d distance", simplified_sqrt_latex(dist_sq) if keyed else None

    return _make_questions(topic, count, keyed, build, settings=settings)


def _conic_rotation_identify(topic: str, settings: dict) -> list[Question]:
    """Axis rotation: detect xy term (low), compute cot(2θ) (mid), angle/discriminant (high)."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def _quad_form(a: int, b: int, c: int) -> str:
        terms: list[str] = []
        ax2 = format_monomial_latex(a, degree=2)
        if ax2:
            terms.append(ax2)
        if b != 0:
            bxy = format_monomial_latex(abs(b), variable="xy", degree=1)
            terms.append((f"+ {bxy}" if b > 0 else f"- {bxy}") if terms else (bxy if b > 0 else f"-{bxy}"))
        if c != 0:
            cy2 = format_monomial_latex(abs(c), variable="y", degree=2)
            terms.append((f"+ {cy2}" if c > 0 else f"- {cy2}") if terms else (cy2 if c > 0 else f"-{cy2}"))
        return " ".join(terms)

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            a = random.randint(1, 5)
            c = random.randint(1, 5)
            has_xy = random.choice([True, False])
            b = random.choice([2, 4, 6]) if has_xy else 0
            expr = _quad_form(a, b, c)
            prompt = (
                f"\\text{{Does }} {expr} = 1 "
                f"\\text{{ require a rotation of axes to eliminate an }} xy "
                f"\\text{{ term?}}"
            )
            answer = "yes" if has_xy else "no"
            return prompt, "conic rotation detect", answer if include_answer_key else None

        if d < 14.0:
            a = random.randint(1, 8)
            c = random.randint(1, 8)
            b = random.choice([-6, -4, -2, 2, 4, 6])
            expr = _quad_form(a, b, c)
            prompt = (
                f"\\text{{For }} {expr} = 1,\\ "
                f"\\text{{find }} \\cot 2\\theta \\text{{ used to eliminate the }} xy "
                f"\\text{{ term.}}"
            )
            answer = frac_latex(Fraction(a - c, b))
            return prompt, "conic rotation cot2theta", answer if include_answer_key else None

        # High D: classify via discriminant B^2 - 4AC or find exact rotation angle θ in (0°, 90°).
        if random.choice([True, False]):
            # Exact θ from (A - C)/B in {0, 1, -1} -> θ = 45°, 22.5°, 67.5°.
            case = random.choice(["45", "22.5", "67.5"])
            b = random.choice([2, 4, 6])
            if case == "45":
                a = random.randint(2, 7)
                c = a
                ans = r"45^\circ"
            elif case == "22.5":
                c = random.randint(1, 5)
                a = c + b
                ans = r"22.5^\circ"
            else:
                a = random.randint(1, 5)
                c = a + b
                ans = r"67.5^\circ"
            expr = _quad_form(a, b, c)
            prompt = (
                f"\\text{{Find the acute rotation angle }} \\theta \\in (0^\\circ, 90^\\circ) "
                f"\\text{{ that eliminates the }} xy \\text{{ term in }} {expr} = 1."
            )
            return prompt, "conic rotation angle", ans if include_answer_key else None

        # Classify non-degenerate rotated conic using discriminant B^2 - 4AC.
        kind = random.choice(["ellipse", "parabola", "hyperbola"])
        if kind == "parabola":
            p = random.choice([1, 2, 3])
            q = random.choice([1, 2, 3])
            a, b, c = p * p, 2 * p * q, q * q
            ans = r"\text{parabola}"
        elif kind == "ellipse":
            a = random.randint(2, 6)
            c = random.randint(2, 6)
            max_b = max(1, int(math.isqrt(4 * a * c - 1)))
            b = random.randint(1, max_b)
            ans = r"\text{ellipse}"
        else:
            a = random.randint(1, 4)
            c = random.randint(1, 4)
            min_b = int(math.isqrt(4 * a * c)) + 1
            b = random.randint(min_b, min_b + 4)
            ans = r"\text{hyperbola}"
        expr = _quad_form(a, b, c)
        prompt = (
            f"\\text{{Use the discriminant }} B^{{2}} - 4AC \\text{{ to classify the conic }} "
            f"{expr} + 4x - 2y = 1."
        )
        return prompt, "conic rotation classify", ans if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _polar_graph_meta(
    settings: dict, *, curve: str, features: list[tuple[float, float]]
) -> dict[str, Any]:
    if not include_graph_metadata(settings):
        return {}
    x_min, x_max, y_min, y_max = origin_centered_bounds(features, settings=settings)
    answer_gs = {
        "x_min": x_min,
        "x_max": x_max,
        "y_min": y_min,
        "y_max": y_max,
        "functions": [curve] if curve else [],
        "points": [],
        "show_grid": bool(settings.get("show_grid", True)),
        "show_points": False,
    }
    return question_metadata(
        graph_spec={
            **answer_gs,
            "functions": [],
            "points": [],
            "show_points": False,
        },
        answer_graph_spec=answer_gs,
        graph_role="blank",
    )


def _polar_graphs(topic: str, settings: dict) -> list[Question]:
    """Graph / identify polar curves scaling from circles/lines to roses and limaçon subtypes."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)
    last: dict[str, Any] = {"meta": {}}

    def build() -> tuple[str, str, str | None]:
        last["meta"] = {}
        a = random.randint(2, 5)
        if d < 6.0:
            kind = random.choice(["circle_cos", "circle_sin", "line_theta"])
        elif d < 14.0:
            kind = random.choice(["cardioid", "rose"])
        else:
            kind = random.choice(["limacon_loop", "limacon_dimpled", "limacon_convex", "lemniscate"])

        if kind == "circle_cos":
            prompt = rf"\text{{Identify the graph of }} r={2 * a}\cos\theta."
            answer = rf"\text{{circle, center }}({a},0),\ \text{{radius }}{a}"
            last["meta"] = _polar_graph_meta(
                settings,
                curve=f"circle({a},0,{a})",
                features=[(0, 0), (2 * a, 0), (a, a), (a, -a)],
            )
        elif kind == "circle_sin":
            prompt = rf"\text{{Identify the graph of }} r={2 * a}\sin\theta."
            answer = rf"\text{{circle, center }}(0,{a}),\ \text{{radius }}{a}"
            last["meta"] = _polar_graph_meta(
                settings,
                curve=f"circle(0,{a},{a})",
                features=[(0, 0), (0, 2 * a), (a, a), (-a, a)],
            )
        elif kind == "cardioid":
            sign = random.choice(["+", "-"])
            fn = random.choice([r"\cos", r"\sin"])
            prompt = rf"\text{{Identify the graph of }} r={a}(1{sign}{fn}\theta)."
            answer = r"\text{cardioid}"
            last["meta"] = _polar_graph_meta(
                settings, curve="", features=[(0, 0), (2 * a, 0), (0, a), (0, -a)]
            )
        elif kind == "rose":
            n = random.choice([2, 3, 4, 5])
            fn = random.choice(["cos", "sin"])
            eq_rose = rf"r={a}\cos({n}\theta)" if fn == "cos" else rf"r={a}\sin({n}\theta)"
            prompt = rf"\text{{Identify the graph of }} {eq_rose}."
            petals = 2 * n if n % 2 == 0 else n
            answer = rf"\text{{rose with }}{petals}\text{{ petals}}"
            last["meta"] = _polar_graph_meta(
                settings, curve="", features=[(a, 0), (-a, 0), (0, a), (0, -a)]
            )
        elif kind == "limacon_loop":
            b = random.randint(a + 1, a + 4)
            sign = random.choice(["+", "-"])
            fn = random.choice([r"\cos", r"\sin"])
            prompt = rf"\text{{Classify the polar curve }} r={a}{sign}{b}{fn}\theta."
            answer = r"\text{limaçon with an inner loop}"
            last["meta"] = _polar_graph_meta(
                settings, curve="", features=[(a + b, 0), (-(a + b), 0), (0, a), (0, -a)]
            )
        elif kind == "limacon_dimpled":
            b = random.randint(2, 4)
            a_val = random.randint(b + 1, 2 * b - 1)
            sign = random.choice(["+", "-"])
            fn = random.choice([r"\cos", r"\sin"])
            prompt = rf"\text{{Classify the polar curve }} r={a_val}{sign}{b}{fn}\theta."
            answer = r"\text{dimpled limaçon}"
            last["meta"] = _polar_graph_meta(
                settings, curve="", features=[(a_val + b, 0), (-(a_val + b), 0), (0, a_val), (0, -a_val)]
            )
        elif kind == "limacon_convex":
            b = random.randint(2, 3)
            a_val = random.randint(2 * b, 2 * b + 3)
            sign = random.choice(["+", "-"])
            fn = random.choice([r"\cos", r"\sin"])
            prompt = rf"\text{{Classify the polar curve }} r={a_val}{sign}{b}{fn}\theta."
            answer = r"\text{convex limaçon}"
            last["meta"] = _polar_graph_meta(
                settings, curve="", features=[(a_val + b, 0), (-(a_val + b), 0), (0, a_val), (0, -a_val)]
            )
        elif kind == "lemniscate":
            fn = random.choice([r"\cos", r"\sin"])
            prompt = rf"\text{{Classify the polar curve }} r^{{2}}={a * a}{fn}(2\theta)."
            answer = r"\text{lemniscate}"
            last["meta"] = _polar_graph_meta(
                settings, curve="", features=[(a, 0), (-a, 0), (0, a), (0, -a)]
            )
        else:
            k = random.choice([2, 3, 4, 6])
            prompt = rf"\text{{Identify the graph of }} \theta=\frac{{\pi}}{{{k}}}."
            answer = r"\text{line through the origin}"
            last["meta"] = _polar_graph_meta(
                settings, curve="", features=[(0, 0), (4, 4), (-4, -4)]
            )
        return prompt, "polar graph", answer if keyed else None

    def metadata_builder(_p: str, _t: str, _a: str | None) -> dict[str, Any]:
        return dict(last.get("meta") or {})

    return _make_questions(
        topic, count, keyed, build, metadata_builder=metadata_builder, settings=settings
    )


def _polar_rectangular_forms(topic: str, settings: dict) -> list[Question]:
    """Convert equations between polar and rectangular form with continuous D."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        a = random.randint(2, 6)
        if d < 6.0:
            mode = random.choice(["r_to_rect_line_x", "r_to_rect_line_y", "rect_to_polar_circle"])
            if mode == "r_to_rect_line_x":
                prompt = rf"\text{{Convert }}r\cos\theta={a}\text{{ to rectangular form.}}"
                answer = rf"x={a}"
            elif mode == "r_to_rect_line_y":
                prompt = rf"\text{{Convert }}r\sin\theta={a}\text{{ to rectangular form.}}"
                answer = rf"y={a}"
            else:
                prompt = rf"\text{{Convert }}x^2+y^2={a * a}\text{{ to polar form.}}"
                answer = rf"r={a}"
            return prompt, "polar rectangular forms", answer if keyed else None

        if d < 14.0:
            mode = random.choice(["r_to_rect_circle_cos", "r_to_rect_circle_sin", "theta_to_rect_line"])
            if mode == "r_to_rect_circle_cos":
                prompt = rf"\text{{Convert }}r={2 * a}\cos\theta\text{{ to rectangular form.}}"
                answer = rf"(x-{a})^2+y^2={a * a}"
            elif mode == "r_to_rect_circle_sin":
                prompt = rf"\text{{Convert }}r={2 * a}\sin\theta\text{{ to rectangular form.}}"
                answer = rf"x^2+(y-{a})^2={a * a}"
            else:
                angle_tex, slope_tex = random.choice([
                    (r"\frac{\pi}{4}", "x"),
                    (r"\frac{\pi}{3}", r"\sqrt{3}x"),
                    (r"\frac{3\pi}{4}", "-x"),
                ])
                prompt = rf"\text{{Convert }}\theta={angle_tex}\text{{ to rectangular form.}}"
                answer = rf"y={slope_tex}"
            return prompt, "polar rectangular forms", answer if keyed else None

        # High D: oblique lines and reverse shifted-circle conversions.
        mode = random.choice(["oblique_to_polar", "polar_frac_to_rect", "shifted_circle_to_polar"])
        if mode == "oblique_to_polar":
            b = random.randint(2, 6)
            c = random.randint(3, 12)
            g = math.gcd(a, b, c)
            a, b, c = a // g, b // g, c // g
            a_s = "" if a == 1 else str(a)
            b_s = "" if b == 1 else str(b)
            sign = random.choice(["+", "-"])
            prompt = rf"\text{{Convert }}{a_s}x{sign}{b_s}y={c}\text{{ to polar form (solve for }}r\text{{).}}"
            answer = rf"r=\frac{{{c}}}{{{a_s}\cos\theta{sign}{b_s}\sin\theta}}"
        elif mode == "polar_frac_to_rect":
            b = random.randint(2, 6)
            c = random.randint(3, 12)
            g = math.gcd(a, b, c)
            a, b, c = a // g, b // g, c // g
            a_s = "" if a == 1 else str(a)
            b_s = "" if b == 1 else str(b)
            sign = random.choice(["+", "-"])
            prompt = rf"\text{{Convert }}r=\frac{{{c}}}{{{a_s}\cos\theta{sign}{b_s}\sin\theta}}\text{{ to rectangular form.}}"
            answer = rf"{a_s}x{sign}{b_s}y={c}"
        else:
            if random.choice([True, False]):
                prompt = rf"\text{{Convert }}(x-{a})^2+y^2={a * a}\text{{ to polar form.}}"
                answer = rf"r={2 * a}\cos\theta"
            else:
                prompt = rf"\text{{Convert }}x^2+(y+{a})^2={a * a}\text{{ to polar form.}}"
                answer = rf"r=-{2 * a}\sin\theta"
        return prompt, "polar rectangular forms", answer if keyed else None

    return _make_questions(topic, count, keyed, build, settings=settings)


def _polar_conic_forms(topic: str, settings: dict) -> list[Question]:
    """Identify conic type, eccentricity, and directrix from polar form r = ed / (1 ± e cos/sin θ)."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    d_diff = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        kind = random.choice(["ellipse", "parabola", "hyperbola"])
        directrix_dist = random.randint(2, 6)
        trig = random.choice(["\\cos", "\\sin"])
        sign = random.choice(["+", "-"])
        axis_var = "x" if trig == "\\cos" else "y"
        dir_val = directrix_dist if sign == "+" else -directrix_dist

        if d_diff < 6.0:
            # Already normalized denominator 1 ± e trig(θ).
            if kind == "parabola":
                prompt = rf"\text{{Identify the conic and eccentricity: }} r=\frac{{{directrix_dist}}}{{1{sign}{trig}\theta}}"
                answer = r"\text{parabola}, e=1"
            elif kind == "hyperbola":
                e_int = random.choice([2, 3])
                prompt = rf"\text{{Identify the conic and eccentricity: }} r=\frac{{{e_int * directrix_dist}}}{{1{sign}{e_int}{trig}\theta}}"
                answer = rf"\text{{hyperbola}}, e={e_int}"
            else:
                prompt = rf"\text{{Identify the conic and eccentricity: }} r=\frac{{{directrix_dist}}}{{1{sign}\frac{{1}}{{2}}{trig}\theta}}"
                answer = r"\text{ellipse}, e=\frac{1}{2}"
            return prompt, "polar conic", answer if keyed else None

        if kind == "ellipse":
            p, q = random.choice([(1, 2), (1, 3), (2, 3), (1, 4), (3, 4)])
            e_latex = rf"\frac{{{p}}}{{{q}}}"
            num = p * directrix_dist
            den = q
            eq = rf"r=\frac{{{num}}}{{{den}{sign}{p}{trig}\theta}}"
            kind_lbl = "ellipse"
        elif kind == "parabola":
            q = random.choice([2, 3, 4])
            e_latex = "1"
            eq = rf"r=\frac{{{q * directrix_dist}}}{{{q}{sign}{q}{trig}\theta}}"
            kind_lbl = "parabola"
        else:
            p, q = random.choice([(3, 2), (4, 3), (5, 2), (5, 3), (5, 4)])
            e_latex = rf"\frac{{{p}}}{{{q}}}"
            eq = rf"r=\frac{{{p * directrix_dist}}}{{{q}{sign}{p}{trig}\theta}}"
            kind_lbl = "hyperbola"

        if d_diff < 14.0:
            prompt = rf"\text{{Identify the conic and eccentricity: }} {eq}"
            answer = rf"\text{{{kind_lbl}}}, e={e_latex}"
        else:
            prompt = rf"\text{{Identify the conic, eccentricity, and directrix: }} {eq}"
            answer = rf"\text{{{kind_lbl}}}, e={e_latex}, {axis_var}={dir_val}"
        return prompt, "polar conic", answer if keyed else None

    return _make_questions(topic, count, keyed, build, settings=settings)


def _complex_polar_form(topic: str, settings: dict) -> list[Question]:
    """Convert complex numbers between rectangular/polar form and apply De Moivre's Theorem."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    keyed = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    easy_exact: list[tuple[str, str]] = [
        ("1", r"\cos 0+i\sin 0"),
        ("i", r"\cos\frac{\pi}{2}+i\sin\frac{\pi}{2}"),
        ("-1", r"\cos\pi+i\sin\pi"),
        ("-i", r"\cos\frac{3\pi}{2}+i\sin\frac{3\pi}{2}"),
        ("1+i", r"\sqrt{2}\left(\cos\frac{\pi}{4}+i\sin\frac{\pi}{4}\right)"),
    ]
    mid_exact: list[tuple[str, str]] = [
        (r"-1+i", r"\sqrt{2}\left(\cos\frac{3\pi}{4}+i\sin\frac{3\pi}{4}\right)"),
        (r"-1-i", r"\sqrt{2}\left(\cos\frac{5\pi}{4}+i\sin\frac{5\pi}{4}\right)"),
        (r"1-i", r"\sqrt{2}\left(\cos\frac{7\pi}{4}+i\sin\frac{7\pi}{4}\right)"),
        (r"\sqrt{3}+i", r"2\left(\cos\frac{\pi}{6}+i\sin\frac{\pi}{6}\right)"),
        (r"1+\sqrt{3}i", r"2\left(\cos\frac{\pi}{3}+i\sin\frac{\pi}{3}\right)"),
        (r"-\sqrt{3}+i", r"2\left(\cos\frac{5\pi}{6}+i\sin\frac{5\pi}{6}\right)"),
        (r"-1-\sqrt{3}i", r"2\left(\cos\frac{4\pi}{3}+i\sin\frac{4\pi}{3}\right)"),
        (r"2-2i", r"2\sqrt{2}\left(\cos\frac{7\pi}{4}+i\sin\frac{7\pi}{4}\right)"),
    ]
    # (r, theta_deg, n) -> exact rectangular result of [r cis(theta)]^n
    demoivre_cases: list[tuple[int, int, int]] = [
        (2, 30, 3),
        (2, 45, 4),
        (2, 60, 3),
        (3, 30, 2),
        (2, 120, 3),
        (2, 135, 2),
        (3, 45, 2),
        (2, 30, 4),
    ]

    def _angle_rad_tex(deg: int) -> str:
        f = Fraction(deg, 180)
        if f.numerator == 0:
            return "0"
        n_s = r"\pi" if f.numerator == 1 else rf"{f.numerator}\pi"
        return n_s if f.denominator == 1 else rf"\frac{{{n_s}}}{{{f.denominator}}}"

    def _cis_to_rect(r_val: int, deg: int) -> str:
        rem = deg % 360
        cos_sin: dict[int, tuple[str, str]] = {
            0: (str(r_val), "0"),
            90: ("0", f"{r_val}i"),
            180: (str(-r_val), "0"),
            270: ("0", f"-{r_val}i"),
            60: (frac_latex(Fraction(r_val, 2)), rf"{frac_latex(Fraction(r_val, 2))}\sqrt{{3}}i" if r_val % 2 else rf"{r_val // 2}\sqrt{{3}}i"),
            120: (frac_latex(Fraction(-r_val, 2)), rf"{frac_latex(Fraction(r_val, 2))}\sqrt{{3}}i" if r_val % 2 else rf"{r_val // 2}\sqrt{{3}}i"),
            240: (frac_latex(Fraction(-r_val, 2)), rf"-{frac_latex(Fraction(r_val, 2))}\sqrt{{3}}i" if r_val % 2 else rf"-{r_val // 2}\sqrt{{3}}i"),
            300: (frac_latex(Fraction(r_val, 2)), rf"-{frac_latex(Fraction(r_val, 2))}\sqrt{{3}}i" if r_val % 2 else rf"-{r_val // 2}\sqrt{{3}}i"),
        }
        re_s, im_s = cos_sin[rem]
        if im_s == "0":
            return re_s
        if re_s == "0":
            return im_s
        return f"{re_s}{im_s}" if im_s.startswith("-") else f"{re_s}+{im_s}"

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            rect, polar = random.choice(easy_exact)
            if random.choice([True, False]):
                prompt = rf"\text{{Write }}{rect}\text{{ in polar form.}}"
                answer = polar
            else:
                prompt = rf"\text{{Write }}{polar}\text{{ in rectangular form.}}"
                answer = rect
            return prompt, "complex polar", answer if keyed else None

        if d < 14.0:
            rect, polar = random.choice(mid_exact)
            if random.choice([True, False]):
                prompt = rf"\text{{Write }}{rect}\text{{ in polar form.}}"
                answer = polar
            else:
                prompt = rf"\text{{Write }}{polar}\text{{ in rectangular form.}}"
                answer = rect
            return prompt, "complex polar", answer if keyed else None

        # High D: De Moivre's Theorem [r(cos θ + i sin θ)]^n in rectangular form.
        r_base, theta_deg, exp_n = random.choice(demoivre_cases)
        ang_tex = _angle_rad_tex(theta_deg)
        r_out = r_base ** exp_n
        deg_out = (theta_deg * exp_n) % 360
        prompt = (
            rf"\text{{Evaluate }}\left[{r_base}\left(\cos {ang_tex}+i\sin {ang_tex}\right)\right]^{{{exp_n}}}"
            rf"\text{{ and write the result in rectangular form.}}"
        )
        answer = _cis_to_rect(r_out, deg_out)
        return prompt, "complex demoivre", answer if keyed else None

    return _make_questions(topic, count, keyed, build, settings=settings)


GENERATORS: dict[str, Callable[[str, dict], list[Question]]] = {
    "trig_evaluate": _trig_evaluate,
    "simple_trig_equations": _simple_trig_equations,
    "trig_unit_circle": _trig_unit_circle,
    "trig_basic_identities": _trig_basic_identities,
    "log_evaluate": _log_evaluate,
    "log_change_of_base": _log_change_of_base,
    "log_equation_simple": _log_equation_simple,
    "exponential_equation_simple": _exponential_equation_simple,
    "exponential_equation_with_log": _exponential_equation_with_log,
    "sequence_arithmetic_nth_term": _sequence_arithmetic_nth_term,
    "sequence_geometric_nth_term": _sequence_geometric_nth_term,
    "sequence_arithmetic_geometric_mean": _sequence_arithmetic_geometric_mean,
    "sequence_arithmetic_series": _sequence_arithmetic_series,
    "sequence_geometric_series": _sequence_geometric_series,
    "trig_sum_difference": _trig_sum_difference,
    "trig_multiple_angle": _trig_multiple_angle,
    "trig_product_to_sum": _trig_product_to_sum,
    "trig_factoring_equations": _trig_factoring_equations,
    "vector_3d_basics": _vector_3d_basics,
    "conic_rotation_identify": _conic_rotation_identify,
    "polar_graphs": _polar_graphs,
    "polar_rectangular_forms": _polar_rectangular_forms,
    "polar_conic_forms": _polar_conic_forms,
    "complex_polar_form": _complex_polar_form,
}
