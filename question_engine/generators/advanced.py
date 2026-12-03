"""Advanced generators: law of sines/cosines, binomial, remainder, vectors, limits extras."""

from __future__ import annotations

import math
import random
from typing import Callable

from ..core.models import Question
from .utils import (
    _make_questions,
    format_monomial_latex,
    format_polynomial_latex,
    random_int_range,
)


def _law_of_sines(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_triangle_laws_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_triangle_laws_continuous_knobs(settings)
    side_min = int(local.get("triangle_side_min", 5))
    side_max = int(local.get("triangle_side_max", 20))
    angle_choices = tuple(local.get("triangle_angle_choices", (30, 40, 45, 50, 60, 70)))

    def build() -> tuple[str, str, str | None]:
        angle_a = random.choice(angle_choices)
        angle_b = random.choice(angle_choices)
        while angle_a + angle_b >= 170:
            angle_b = random.choice(angle_choices)
        side_a = random.randint(side_min, side_max)
        # sin B / b = sin A / a  => b = a * sin B / sin A
        b = side_a * math.sin(math.radians(angle_b)) / math.sin(math.radians(angle_a))
        prompt = (
            f"\\text{{In }} \\triangle ABC,\\ m\\angle A = {angle_a}^\\circ,\\ "
            f"m\\angle B = {angle_b}^\\circ,\\ a = {side_a}.\\ "
            f"\\text{{Find }} b \\text{{ (Law of Sines).}}"
        )
        answer = f"{b:.2f}" if include_answer_key else None
        return prompt, "law of sines", answer

    return _make_questions(topic, count, include_answer_key, build)


def _law_of_cosines(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_triangle_laws_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_triangle_laws_continuous_knobs(settings)
    side_min = int(local.get("triangle_side_min", 5))
    side_max = int(local.get("triangle_side_max", 15))
    angle_choices = list(local.get("triangle_angle_choices", (40, 50, 60, 70, 80, 100, 120)))
    if not bool(local.get("allow_obtuse", True)):
        angle_choices = [a for a in angle_choices if a < 90] or [40, 50, 60, 70]

    def build() -> tuple[str, str, str | None]:
        a = random.randint(side_min, side_max)
        b = random.randint(side_min, side_max)
        angle_c = random.choice(angle_choices)
        c2 = a * a + b * b - 2 * a * b * math.cos(math.radians(angle_c))
        c = math.sqrt(max(c2, 0.01))
        prompt = (
            f"\\text{{In }} \\triangle ABC,\\ a = {a},\\ b = {b},\\ "
            f"m\\angle C = {angle_c}^\\circ.\\ \\text{{Find }} c \\text{{ (Law of Cosines).}}"
        )
        answer = f"{c:.2f}" if include_answer_key else None
        return prompt, "law of cosines", answer

    return _make_questions(topic, count, include_answer_key, build)


def _binomial_theorem(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    n_lo = int(local.get("binomial_n_min", 3))
    n_hi = int(local.get("binomial_n_max", 6))
    a_max = int(local.get("binomial_a_max", 4))

    def build() -> tuple[str, str, str | None]:
        n = random.randint(max(3, n_lo), max(3, n_hi))
        a = random.randint(1, max(1, a_max))
        k = random.randint(1, n - 1)
        # Coefficient of x^k in (a+x)^n is C(n,k) * a^(n-k)
        from math import comb

        coef = comb(n, k) * (a ** (n - k))
        prompt = (
            f"\\text{{Find the coefficient of }} x^{{{k}}} "
            f"\\text{{ in }} ({a} + x)^{{{n}}}."
        )
        answer = str(coef) if include_answer_key else None
        return prompt, "binomial theorem", answer

    return _make_questions(topic, count, include_answer_key, build)


def _remainder_theorem(topic: str, settings: dict) -> list[Question]:
    from question_engine.settings.params import apply_polynomial_theory_continuous_knobs

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = apply_polynomial_theory_continuous_knobs(settings)
    coef_lo = int(local.get("poly_theory_coef_min", -6))
    coef_hi = int(local.get("poly_theory_coef_max", 6))
    span = int(local.get("root_span", 5))

    def build() -> tuple[str, str, str | None]:
        # p(x) = x^2 + bx + c, divide by (x - a), remainder p(a)
        b = random_int_range(coef_lo, coef_hi, exclude={0})
        c = random_int_range(coef_lo, coef_hi, exclude={0})
        a = random_int_range(-span, span, exclude={0})
        rem = a * a + b * a + c
        prompt = (
            f"\\text{{Find the remainder when }} {format_polynomial_latex([1, b, c])} "
            f"\\text{{ is divided by }} (x - {a})."
        )
        answer = str(rem) if include_answer_key else None
        return prompt, "remainder theorem", answer

    return _make_questions(topic, count, include_answer_key, build)


def _compound_interest(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    from question_engine.frameworks.difficulty_budget import settings_difficulty_band
    from question_engine.settings.params import compound_interest_structure_from_continuous

    structure = compound_interest_structure_from_continuous(settings)
    if structure is None:
        band = settings_difficulty_band(settings, default=8.0)
        structure = {
            "band": band,
            "principals": {
                "easy": (500, 1000, 1500, 2000),
                "medium": (1000, 1500, 2000, 2500),
                "hard": (1000, 2000, 2500, 5000, 8000),
            }[band],
            "rates": {
                "easy": (3, 4, 5, 6, 8),
                "medium": (3, 4, 5, 6, 8),
                "hard": (3, 4, 5, 6, 7, 8, 9, 12),
            }[band],
            "t_min": {"easy": 2, "medium": 2, "hard": 4}[band],
            "t_max": {"easy": 4, "medium": 6, "hard": 10}[band],
            "n_choices": {
                "easy": (1,),
                "medium": (1, 2, 4),
                "hard": (2, 4, 12),
            }[band],
            "allow_interest_question": band != "easy",
        }

    def build() -> tuple[str, str, str | None]:
        p = random.choice(structure["principals"])
        r = random.choice(structure["rates"])
        t = random.randint(int(structure["t_min"]), int(structure["t_max"]))
        n = random.choice(structure["n_choices"])

        amount = p * (1 + r / (100 * n)) ** (n * t)
        interest = amount - p
        years = "year" if t == 1 else "years"
        freq = {1: "annually", 2: "semiannually", 4: "quarterly", 12: "monthly"}[n]
        find_interest = bool(structure.get("allow_interest_question")) and random.random() < 0.4

        if n == 1:
            core = (
                f"\\text{{An account starts with }} \\${p} \\text{{ and earns }} "
                f"{r}\\% \\text{{ interest compounded annually for }} {t} "
                f"\\text{{ {years}.}}"
            )
        else:
            core = (
                f"\\text{{An account starts with }} \\${p} \\text{{ at }} {r}\\% "
                f"\\text{{ interest compounded {freq} for }} {t} "
                f"\\text{{ {years}.}}"
            )

        if find_interest:
            prompt = core + " \\text{ How much interest is earned?}"
            answer_val = interest
        else:
            prompt = core + " \\text{ What is the ending balance?}"
            answer_val = amount

        answer = f"{answer_val:.2f}" if include_answer_key else None
        if answer is not None:
            answer = f"\\${answer}"
        return prompt, "compound interest", answer

    return _make_questions(topic, count, include_answer_key, build)


def _writing_numeric_complexity_from_continuous(settings: dict) -> tuple[str, int] | None:
    """Map continuous difficulty → (expression_complexity, num_max).

    Returns None when continuous ``difficulty`` is absent so EMH presets win.
    """
    if "difficulty" not in settings or settings["difficulty"] is None:
        return None
    try:
        d = float(settings["difficulty"])
    except (TypeError, ValueError):
        return None
    if d < 3.0:
        return "simple", 10
    if d < 8.0:
        return "simple" if random.random() < 0.5 else "standard", 12
    if d < 14.0:
        return "standard", 15
    if d < 20.0:
        return "standard" if random.random() < 0.4 else "advanced", 18
    return "advanced", 20


def _writing_numeric_expressions(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = dict(settings)
    mapped = _writing_numeric_complexity_from_continuous(local)
    if mapped is not None:
        complexity, num_hi = mapped
        local["expression_complexity"] = complexity
        local.setdefault("num_min", 2)
        local["num_max"] = max(int(local.get("num_min", 2)), num_hi)
    complexity = str(local.get("expression_complexity", "standard"))
    lo = max(1, int(local.get("num_min", 2)))
    hi = max(lo, int(local.get("num_max", 20)))

    def _n(cap: int | None = None) -> int:
        upper = min(hi, cap) if cap is not None else hi
        return random.randint(lo, max(lo, upper))

    def simple_forms() -> list[tuple[str, str]]:
        a, b = _n(), _n()
        return [
            (
                f"\\text{{Write an expression for }} {a} \\text{{ more than }} {b}.",
                f"{b} + {a}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ less than }} {b}.",
                f"{b} - {a}",
            ),
            (
                f"\\text{{Write an expression for the sum of }} {a} \\text{{ and }} {b}.",
                f"{a} + {b}",
            ),
            (
                f"\\text{{Write an expression for the difference of }} {a} \\text{{ and }} {b}.",
                f"{a} - {b}",
            ),
            (
                f"\\text{{Write an expression for the product of }} {a} \\text{{ and }} {b}.",
                f"{a} \\cdot {b}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ times }} {b}.",
                f"{a} \\cdot {b}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ increased by }} {b}.",
                f"{a} + {b}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ decreased by }} {b}.",
                f"{a} - {b}",
            ),
            (
                f"\\text{{Write an expression for twice }} {a}.",
                f"2 \\cdot {a}",
            ),
            (
                f"\\text{{Write an expression for the quotient of }} {a} \\text{{ and }} {b}.",
                f"{a} \\div {b}",
            ),
        ]

    def standard_forms() -> list[tuple[str, str]]:
        a, b, c = _n(12), _n(12), _n(9)
        return [
            (
                f"\\text{{Write an expression for }} {a} \\text{{ times the sum of }} {b} "
                f"\\text{{ and }} {c}.",
                f"{a}({b} + {c})",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ times the difference of }} {b} "
                f"\\text{{ and }} {c}.",
                f"{a}({b} - {c})",
            ),
            (
                f"\\text{{Write an expression for the sum of }} {a} \\text{{ and the product of }} "
                f"{b} \\text{{ and }} {c}.",
                f"{a} + {b} \\cdot {c}",
            ),
            (
                f"\\text{{Write an expression for the product of }} {a} \\text{{ and the sum of }} "
                f"{b} \\text{{ and }} {c}.",
                f"{a}({b} + {c})",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ more than the product of }} "
                f"{b} \\text{{ and }} {c}.",
                f"{b} \\cdot {c} + {a}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ less than the product of }} "
                f"{b} \\text{{ and }} {c}.",
                f"{b} \\cdot {c} - {a}",
            ),
            (
                f"\\text{{Write an expression for the quotient of the sum of }} {a} \\text{{ and }} "
                f"{b}\\text{{, and }} {c}.",
                f"({a} + {b}) \\div {c}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ times the quantity of }} {b} "
                f"\\text{{ plus }} {c}.",
                f"{a}({b} + {c})",
            ),
            (
                f"\\text{{Write an expression for the difference of }} {a} \\text{{ and the "
                f"product of }} {b} \\text{{ and }} {c}.",
                f"{a} - {b} \\cdot {c}",
            ),
            (
                f"\\text{{Write an expression for }} {c} \\text{{ groups of the sum of }} {a} "
                f"\\text{{ and }} {b}.",
                f"{c}({a} + {b})",
            ),
        ]

    def advanced_forms() -> list[tuple[str, str]]:
        a, b, c = _n(10), _n(10), _n(8)
        return [
            (
                f"\\text{{Write an expression for the square of }} {a}.",
                f"{a}^{{2}}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ squared plus }} {b}.",
                f"{a}^{{2}} + {b}",
            ),
            (
                f"\\text{{Write an expression for the product of }} {a} \\text{{ squared and }} {b}.",
                f"{a}^{{2}} \\cdot {b}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ times the square of }} {b}.",
                f"{a} \\cdot {b}^{{2}}",
            ),
            (
                f"\\text{{Write an expression for the sum of }} {a} \\text{{ squared and }} "
                f"{b} \\text{{ squared.}}",
                f"{a}^{{2}} + {b}^{{2}}",
            ),
            (
                f"\\text{{Write an expression for the square of the sum of }} {a} \\text{{ and }} {b}.",
                f"({a} + {b})^{{2}}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ times the quantity }} {b} "
                f"\\text{{ squared plus }} {c}.",
                f"{a}({b}^{{2}} + {c})",
            ),
            (
                f"\\text{{Write an expression for the sum of }} {a} \\text{{ cubed and }} {b}.",
                f"{a}^{{3}} + {b}",
            ),
            (
                f"\\text{{Write an expression for }} {a} \\text{{ more than }} {b} \\text{{ squared.}}",
                f"{b}^{{2}} + {a}",
            ),
            (
                f"\\text{{Write an expression for the product of the sum of }} {a} \\text{{ and }} "
                f"{b}\\text{{, and }} {c} \\text{{ squared.}}",
                f"({a} + {b}) \\cdot {c}^{{2}}",
            ),
        ]

    if complexity == "simple":
        pool_builders = [simple_forms]
    elif complexity == "advanced":
        # Prefer multi-operation and exponent phrase shapes on hard.
        pool_builders = [standard_forms, advanced_forms, advanced_forms]
    else:
        pool_builders = [simple_forms, standard_forms]

    def build() -> tuple[str, str, str | None]:
        forms: list[tuple[str, str]] = []
        for builder in pool_builders:
            forms.extend(builder())
        prompt, expr = random.choice(forms)
        answer = expr if include_answer_key else None
        return prompt, "writing numeric expression", answer

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata={"skeleton_pattern": "WriteNumeric", "primitive_engine": "number"},
        settings=local,
    )


def _decimal_divide(topic: str, settings: dict) -> list[Question]:
    from ..frameworks.number import DecimalDivideByDecimalFramework

    return DecimalDivideByDecimalFramework().generate_batch(topic, settings)


def _vector_basics(topic: str, settings: dict) -> list[Question]:
    from fractions import Fraction
    from question_engine.frameworks.difficulty_budget import settings_difficulty
    from .utils import frac_latex, simplified_sqrt_latex

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            a1, a2 = random.randint(-5, 5), random.randint(-5, 5)
            b1, b2 = random.randint(-5, 5), random.randint(-5, 5)
            op = random.choice(["add", "subtract"])
            if op == "add":
                prompt = f"\\text{{Find }} \\langle {a1}, {a2} \\rangle + \\langle {b1}, {b2} \\rangle."
                answer = f"\\langle {a1 + b1}, {a2 + b2} \\rangle"
            else:
                prompt = f"\\text{{Find }} \\langle {a1}, {a2} \\rangle - \\langle {b1}, {b2} \\rangle."
                answer = f"\\langle {a1 - b1}, {a2 - b2} \\rangle"
            return prompt, f"vector {op}", answer if include_answer_key else None

        if d < 14.0:
            if random.choice([True, False]):
                a1, a2 = random.randint(-6, 6), random.randint(-6, 6)
                b1, b2 = random.randint(-6, 6), random.randint(-6, 6)
                c1 = random.choice([2, 3, 4])
                c2 = random.choice([-4, -3, -2, 2, 3])
                sign = "+" if c2 > 0 else "-"
                prompt = (
                    f"\\text{{Find }} {c1}\\langle {a1}, {a2} \\rangle {sign} "
                    f"{abs(c2)}\\langle {b1}, {b2} \\rangle."
                )
                answer = f"\\langle {c1 * a1 + c2 * b1}, {c1 * a2 + c2 * b2} \\rangle"
                return prompt, "vector linear combination", answer if include_answer_key else None
            a1, a2 = random_int_range(-8, 8, exclude={0}), random_int_range(-8, 8, exclude={0})
            prompt = f"\\text{{Find the exact magnitude }} \\lVert \\langle {a1}, {a2} \\rangle \\rVert."
            answer = simplified_sqrt_latex(a1 * a1 + a2 * a2)
            return prompt, "vector magnitude", answer if include_answer_key else None

        # High D: unit vector (Pythagorean triple) or magnitude of linear combination.
        if random.choice([True, False]):
            tx, ty, tr = random.choice([(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (6, 8, 10)])
            if random.choice([True, False]):
                tx, ty = ty, tx
            vx = tx * random.choice([-1, 1])
            vy = ty * random.choice([-1, 1])
            prompt = f"\\text{{Find the unit vector in the direction of }} \\langle {vx}, {vy} \\rangle."
            ux = frac_latex(Fraction(vx, tr))
            uy = frac_latex(Fraction(vy, tr))
            answer = rf"\left\langle {ux}, {uy} \right\rangle"
            return prompt, "vector unit", answer if include_answer_key else None
        a1, a2 = random.randint(-6, 6), random.randint(-6, 6)
        b1, b2 = random.randint(-6, 6), random.randint(-6, 6)
        c1 = random.choice([2, 3])
        c2 = random.choice([-3, -2, 2, 3])
        rx, ry = c1 * a1 + c2 * b1, c1 * a2 + c2 * b2
        while rx == 0 and ry == 0:
            a1 += 1
            rx, ry = c1 * a1 + c2 * b1, c1 * a2 + c2 * b2
        sign = "+" if c2 > 0 else "-"
        prompt = (
            f"\\text{{Find }} \\left\\lVert {c1}\\langle {a1}, {a2} \\rangle {sign} "
            f"{abs(c2)}\\langle {b1}, {b2} \\rangle \\right\\rVert."
        )
        answer = simplified_sqrt_latex(rx * rx + ry * ry)
        return prompt, "vector combination magnitude", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build)


def _vector_diagrams(topic: str, settings: dict) -> list[Question]:
    """Tip-to-tail / resultant from described vector diagrams scaling with D."""
    from question_engine.frameworks.difficulty_budget import settings_difficulty
    from .utils import simplified_sqrt_latex

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            a1, a2 = random.randint(1, 5), random.randint(1, 5)
            b1, b2 = random.randint(1, 5), random.randint(1, 5)
            if random.choice([True, False]):
                prompt = (
                    f"\\text{{The diagram shows }} \\langle {a1}, {a2} \\rangle "
                    f"\\text{{ tip-to-tail with }} \\langle {b1}, {b2} \\rangle. "
                    f"\\text{{Find the resultant vector.}}"
                )
                answer = f"\\langle {a1 + b1}, {a2 + b2} \\rangle"
                topic_key = "vector diagram resultant"
            else:
                prompt = (
                    f"\\text{{The diagram shows vector }} \\mathbf{{u}} = "
                    f"\\langle {a1}, {a2} \\rangle.\\ "
                    f"\\text{{Find the opposite vector }} -\\mathbf{{u}}."
                )
                answer = f"\\langle {-a1}, {-a2} \\rangle"
                topic_key = "vector diagram opposite"
            return prompt, topic_key, answer if include_answer_key else None

        if d < 14.0:
            a1, a2 = random_int_range(-7, 7, exclude={0}), random_int_range(-7, 7, exclude={0})
            b1, b2 = random_int_range(-7, 7, exclude={0}), random_int_range(-7, 7, exclude={0})
            rx, ry = a1 + b1, a2 + b2
            while rx == 0 and ry == 0:
                b1 = random_int_range(-7, 7, exclude={0, -a1})
                rx, ry = a1 + b1, a2 + b2
            prompt = (
                f"\\text{{On the tip-to-tail diagram, }} \\langle {a1}, {a2} \\rangle "
                f"\\text{{ is followed by }} \\langle {b1}, {b2} \\rangle.\\ "
                f"\\text{{Find the exact magnitude of the resultant.}}"
            )
            answer = simplified_sqrt_latex(rx * rx + ry * ry)
            return prompt, "vector diagram magnitude", answer if include_answer_key else None

        # High D: three-vector tip-to-tail chain exact magnitude or scaled difference resultant magnitude.
        if random.choice([True, False]):
            u = (random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0}))
            v = (random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0}))
            w = (random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0}))
            rx, ry = u[0] + v[0] + w[0], u[1] + v[1] + w[1]
            while rx == 0 and ry == 0:
                w = (random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0}))
                rx, ry = u[0] + v[0] + w[0], u[1] + v[1] + w[1]
            prompt = (
                f"\\text{{On a tip-to-tail diagram, }} \\langle {u[0]}, {u[1]} \\rangle,\\ "
                f"\\langle {v[0]}, {v[1]} \\rangle, \\text{{ and }} \\langle {w[0]}, {w[1]} \\rangle "
                f"\\text{{ are placed head-to-tail. Find the exact magnitude of the resultant vector.}}"
            )
            answer = simplified_sqrt_latex(rx * rx + ry * ry)
            return prompt, "vector diagram 3-chain magnitude", answer if include_answer_key else None
        a1, a2 = random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0})
        b1, b2 = random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0})
        c1, c2 = random.choice([2, 3]), random.choice([2, 3])
        rx, ry = c1 * a1 - c2 * b1, c1 * a2 - c2 * b2
        while rx == 0 and ry == 0:
            a1 += 1
            rx, ry = c1 * a1 - c2 * b1, c1 * a2 - c2 * b2
        prompt = (
            f"\\text{{In a vector diagram, }} \\mathbf{{u}} = \\langle {a1}, {a2} \\rangle "
            f"\\text{{ and }} \\mathbf{{v}} = \\langle {b1}, {b2} \\rangle. "
            f"\\text{{Find the exact magnitude of }} {c1}\\mathbf{{u}} - {c2}\\mathbf{{v}}."
        )
        answer = simplified_sqrt_latex(rx * rx + ry * ry)
        return prompt, "vector diagram scaled diff magnitude", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build)


def _dot_product(topic: str, settings: dict) -> list[Question]:
    from fractions import Fraction
    from question_engine.frameworks.difficulty_budget import settings_difficulty
    from .utils import frac_latex

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            a1, a2 = random.randint(-5, 5), random.randint(-5, 5)
            b1, b2 = random.randint(-5, 5), random.randint(-5, 5)
            prompt = f"\\text{{Find }} \\langle {a1}, {a2} \\rangle \\cdot \\langle {b1}, {b2} \\rangle."
            answer = str(a1 * b1 + a2 * b2) if include_answer_key else None
            return prompt, "dot product", answer

        if d < 14.0:
            if random.choice([True, False]):
                u = tuple(random.randint(-6, 6) for _ in range(3))
                v = tuple(random.randint(-6, 6) for _ in range(3))
                val = sum(u[i] * v[i] for i in range(3))
                prompt = (
                    f"\\text{{Find }} \\langle {u[0]}, {u[1]}, {u[2]} \\rangle \\cdot "
                    f"\\langle {v[0]}, {v[1]}, {v[2]} \\rangle."
                )
                return prompt, "3d dot product", str(val) if include_answer_key else None
            # Orthogonal check.
            if random.choice([True, False]):
                p, q = random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0})
                s = random.choice([-2, -1, 1, 2])
                b1, b2 = -s * q, s * p
                ans = "yes"
            else:
                p, q = random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0})
                b1, b2 = random_int_range(-6, 6, exclude={0}), random_int_range(-6, 6, exclude={0})
                if p * b1 + q * b2 == 0:
                    b2 += 1
                ans = "no"
            prompt = (
                f"\\text{{Are the vectors }} \\langle {p}, {q} \\rangle \\text{{ and }} "
                f"\\langle {b1}, {b2} \\rangle \\text{{ orthogonal?}}"
            )
            return prompt, "dot product orthogonal", ans if include_answer_key else None

        # High D: solve for k so vectors are orthogonal, or find exact angle between vectors.
        if random.choice([True, False]):
            b2 = random_int_range(-6, 6, exclude={0})
            k_sol = random_int_range(-6, 6, exclude={0})
            a1 = random_int_range(-6, 6, exclude={0})
            # a1 * b1 + k_sol * b2 = 0 => pick b1 cleanly or allow fraction k = -a1*b1 / b2
            b1 = random_int_range(-6, 6, exclude={0})
            k_frac = Fraction(-a1 * b1, b2)
            prompt = (
                f"\\text{{Find }} k \\text{{ so that }} \\langle {a1}, k \\rangle "
                f"\\text{{ and }} \\langle {b1}, {b2} \\rangle \\text{{ are orthogonal.}}"
            )
            return prompt, "dot product solve k", frac_latex(k_frac) if include_answer_key else None

        # Exact angle between two vectors: (u, v, deg).
        angle_pairs: list[tuple[tuple[int, int], tuple[int, int], int]] = [
            ((1, 0), (1, 1), 45),
            ((1, 0), (-1, 1), 135),
            ((2, 0), (0, 5), 90),
            ((1, 1), (-1, 1), 90),
            ((2, 2), (2, 0), 45),
            ((3, -3), (0, 4), 135),
            ((-2, 2), (2, 2), 90),
            ((1, 1), (-3, 0), 135),
        ]
        u, v, deg = random.choice(angle_pairs)
        prompt = (
            f"\\text{{Find the angle between }} \\mathbf{{u}} = \\langle {u[0]}, {u[1]} \\rangle "
            f"\\text{{ and }} \\mathbf{{v}} = \\langle {v[0]}, {v[1]} \\rangle."
        )
        return prompt, "dot product angle", rf"{deg}^\circ" if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build)


def _polar_coordinates(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    def _exact_rect(r: int, deg: int) -> str:
        # Exact (r cos deg, r sin deg) for standard angles with even r when needed.
        rem = deg % 360
        if r < 0:
            r = -r
            rem = (rem + 180) % 360
        half = r // 2
        s2 = r"\sqrt{2}" if half == 1 else rf"{half}\sqrt{{2}}"
        s3 = r"\sqrt{3}" if half == 1 else rf"{half}\sqrt{{3}}"
        table: dict[int, tuple[str, str]] = {
            0: (str(r), "0"),
            30: (s3, str(half)),
            45: (s2, s2),
            60: (str(half), s3),
            90: ("0", str(r)),
            120: (str(-half), s3),
            135: (f"-{s2}", s2),
            150: (f"-{s3}", str(half)),
            180: (str(-r), "0"),
            210: (f"-{s3}", str(-half)),
            225: (f"-{s2}", f"-{s2}"),
            240: (str(-half), f"-{s3}"),
            270: ("0", str(-r)),
            300: (str(half), f"-{s3}"),
            315: (s2, f"-{s2}"),
            330: (s3, str(-half)),
        }
        x_s, y_s = table[rem]
        return rf"\left({x_s}, {y_s}\right)"

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            r = random.choice([2, 4, 6, 8])
            theta = random.choice([0, 30, 60, 90, 180, 270])
            prompt = (
                f"\\text{{Convert }} ({r}, {theta}^\\circ) "
                f"\\text{{ from polar to rectangular coordinates.}}"
            )
            answer = _exact_rect(r, theta) if include_answer_key else None
            return prompt, "polar to rectangular", answer

        if d < 14.0:
            r = random.choice([2, 4, 6, 8, 10])
            deg, rad_tex = random.choice([
                (120, r"\frac{2\pi}{3}"),
                (135, r"\frac{3\pi}{4}"),
                (150, r"\frac{5\pi}{6}"),
                (210, r"\frac{7\pi}{6}"),
                (225, r"\frac{5\pi}{4}"),
                (240, r"\frac{4\pi}{3}"),
                (300, r"\frac{5\pi}{3}"),
                (315, r"\frac{7\pi}{4}"),
                (330, r"\frac{11\pi}{6}"),
            ])
            prompt = (
                f"\\text{{Convert }} \\left({r}, {rad_tex}\\right) "
                f"\\text{{ from polar to rectangular coordinates.}}"
            )
            answer = _exact_rect(r, deg) if include_answer_key else None
            return prompt, "polar radians to rectangular", answer

        # High D: negative radius polar-to-rectangular OR rectangular-to-polar (r > 0, 0 <= θ < 2π).
        if random.choice([True, False]):
            r_neg = -random.choice([2, 4, 6, 8])
            deg, rad_tex = random.choice([
                (30, r"\frac{\pi}{6}"),
                (45, r"\frac{\pi}{4}"),
                (60, r"\frac{\pi}{3}"),
                (120, r"\frac{2\pi}{3}"),
                (135, r"\frac{3\pi}{4}"),
                (150, r"\frac{5\pi}{6}"),
            ])
            prompt = (
                f"\\text{{Convert }} \\left({r_neg}, {rad_tex}\\right) "
                f"\\text{{ from polar to rectangular coordinates.}}"
            )
            answer = _exact_rect(r_neg, deg) if include_answer_key else None
            return prompt, "polar negative r to rectangular", answer

        # Rectangular to polar with exact r > 0 and θ in [0, 2π).
        rect_to_polar_cases: list[tuple[str, str]] = [
            (r"(-3, 3)", r"\left(3\sqrt{2}, \frac{3\pi}{4}\right)"),
            (r"(-4, -4)", r"\left(4\sqrt{2}, \frac{5\pi}{4}\right)"),
            (r"(5, -5)", r"\left(5\sqrt{2}, \frac{7\pi}{4}\right)"),
            (r"(-\sqrt{3}, 1)", r"\left(2, \frac{5\pi}{6}\right)"),
            (r"(-1, -\sqrt{3})", r"\left(2, \frac{4\pi}{3}\right)"),
            (r"(2\sqrt{3}, -2)", r"\left(4, \frac{11\pi}{6}\right)"),
            (r"(-2, 2\sqrt{3})", r"\left(4, \frac{2\pi}{3}\right)"),
        ]
        pt_tex, pol_tex = random.choice(rect_to_polar_cases)
        prompt = (
            rf"\text{{Convert }} {pt_tex} \text{{ from rectangular to polar coordinates with }} "
            rf"r > 0 \text{{ and }} 0 \le \theta < 2\pi."
        )
        return prompt, "rectangular to polar", pol_tex if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build)


def _limit_removable(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        a = random.randint(1, 6)
        # lim x->a of (x^2 - a^2)/(x - a) = 2a
        prompt = (
            f"\\lim_{{x \\to {a}}} \\frac{{x^{{2}} - {a * a}}}{{x - {a}}}"
        )
        answer = str(2 * a) if include_answer_key else None
        return prompt, "removable discontinuity limit", answer

    return _make_questions(topic, count, include_answer_key, build)


def _related_rates_simple(topic: str, settings: dict) -> list[Question]:
    """Delegate to calculus_app_diff (live form_id / generator stamps)."""
    from question_engine.generators.calculus_app_diff import GENERATORS as APP

    return APP["related_rates_simple"](topic, settings)


def _derivative_ln_exp(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        if random.choice([True, False]):
            n = random.randint(2, 5)
            prompt = f"\\frac{{d}}{{dx}}\\left[\\ln(x^{{{n}}})\\right]"
            answer = f"\\frac{{{n}}}{{x}}"
        else:
            k = random.randint(2, 5)
            prompt = f"\\frac{{d}}{{dx}}\\left[e^{{{k}x}}\\right]"
            answer = f"{k}e^{{{k}x}}"
        return prompt, "ln/exp derivative", answer if include_answer_key else None

    return _make_questions(topic, count, include_answer_key, build)


def _intervals_increase_decrease(topic: str, settings: dict) -> list[Question]:
    """Delegate to calculus_app_diff (live form_id / generator stamps)."""
    from question_engine.generators.calculus_app_diff import GENERATORS as APP

    return APP["intervals_increase_decrease"](topic, settings)


def _lhopitals_rule(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        a = random.randint(2, 6)
        # lim x->0 (sin(ax))/x = a
        arg = format_monomial_latex(a) or "0"
        prompt = f"\\lim_{{x \\to 0}} \\frac{{\\sin({arg})}}{{x}}"
        answer = str(a) if include_answer_key else None
        return prompt, "lhopital / standard limit", answer

    return _make_questions(topic, count, include_answer_key, build)


def _area_between_curves(topic: str, settings: dict) -> list[Question]:
    """∫(top−bottom); leftover lockout of D=0 triangle (y=x vs 0, y=k-x vs 0)."""
    from question_engine.frameworks.primitives.calc_app_diff import (
        AREA_BETWEEN_CURVES_GENERATOR,
        sample_app_diff,
    )

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))

    def build() -> tuple[str, str, str | None]:
        item = sample_app_diff("area_between_curves", settings, rng=random)
        fid = item.form_id
        snap = item.metadata.get("spec_snapshot")
        build._last_meta = {  # type: ignore[attr-defined]
            **item.metadata,
            "form_id": fid,
            "family": fid,
            "generator": AREA_BETWEEN_CURVES_GENERATOR,
            "spec_snapshot": {
                **(snap if isinstance(snap, dict) else {}),
                "form_id": fid,
                "family": fid,
                "generator": AREA_BETWEEN_CURVES_GENERATOR,
            },
        }
        answer = item.answer_latex if include_answer_key else None
        return item.prompt_latex, item.label, answer

    def metadata_builder(_p: str, _t: str, _a: str | None) -> dict:
        return dict(getattr(build, "_last_meta", {}) or {})

    return _make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder,
        settings=settings,
    )


def _inverse_trig_functions(topic: str, settings: dict) -> list[Question]:
    from question_engine.frameworks.difficulty_budget import settings_difficulty

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    d = settings_difficulty(settings, default=6.0)

    easy_values = [
        (r"\arcsin\left(0\right)", "0"),
        (r"\arcsin\left(\frac{1}{2}\right)", r"\frac{\pi}{6}"),
        (r"\arcsin\left(\frac{\sqrt{2}}{2}\right)", r"\frac{\pi}{4}"),
        (r"\arcsin\left(\frac{\sqrt{3}}{2}\right)", r"\frac{\pi}{3}"),
        (r"\arcsin\left(1\right)", r"\frac{\pi}{2}"),
        (r"\arccos\left(0\right)", r"\frac{\pi}{2}"),
        (r"\arccos\left(\frac{1}{2}\right)", r"\frac{\pi}{3}"),
        (r"\arccos\left(\frac{\sqrt{2}}{2}\right)", r"\frac{\pi}{4}"),
        (r"\arccos\left(1\right)", "0"),
        (r"\arctan\left(0\right)", "0"),
        (r"\arctan\left(1\right)", r"\frac{\pi}{4}"),
    ]
    mid_values = [
        (r"\arcsin\left(-\frac{1}{2}\right)", r"-\frac{\pi}{6}"),
        (r"\arcsin\left(-\frac{\sqrt{2}}{2}\right)", r"-\frac{\pi}{4}"),
        (r"\arcsin\left(-\frac{\sqrt{3}}{2}\right)", r"-\frac{\pi}{3}"),
        (r"\arcsin\left(-1\right)", r"-\frac{\pi}{2}"),
        (r"\arccos\left(-\frac{1}{2}\right)", r"\frac{2\pi}{3}"),
        (r"\arccos\left(-\frac{\sqrt{2}}{2}\right)", r"\frac{3\pi}{4}"),
        (r"\arccos\left(-\frac{\sqrt{3}}{2}\right)", r"\frac{5\pi}{6}"),
        (r"\arccos\left(-1\right)", r"\pi"),
        (r"\arctan\left(-1\right)", r"-\frac{\pi}{4}"),
        (r"\arctan\left(-\sqrt{3}\right)", r"-\frac{\pi}{3}"),
        (r"\arctan\left(-\frac{\sqrt{3}}{3}\right)", r"-\frac{\pi}{6}"),
    ]
    hard_values = [
        (r"\sin\left(\arccos\left(\frac{3}{5}\right)\right)", r"\frac{4}{5}"),
        (r"\cos\left(\arcsin\left(\frac{5}{13}\right)\right)", r"\frac{12}{13}"),
        (r"\tan\left(\arcsin\left(\frac{3}{5}\right)\right)", r"\frac{3}{4}"),
        (r"\sin\left(\arctan\left(\frac{3}{4}\right)\right)", r"\frac{3}{5}"),
        (r"\cos\left(\arctan\left(\frac{5}{12}\right)\right)", r"\frac{12}{13}"),
        (r"\tan\left(\arccos\left(-\frac{3}{5}\right)\right)", r"-\frac{4}{3}"),
        (r"\arcsin\left(\sin\left(\frac{5\pi}{6}\right)\right)", r"\frac{\pi}{6}"),
        (r"\arccos\left(\cos\left(\frac{4\pi}{3}\right)\right)", r"\frac{2\pi}{3}"),
        (r"\arctan\left(\tan\left(\frac{3\pi}{4}\right)\right)", r"-\frac{\pi}{4}"),
        (r"\arcsin\left(\sin\left(\frac{4\pi}{3}\right)\right)", r"-\frac{\pi}{3}"),
    ]

    def build() -> tuple[str, str, str | None]:
        if d < 6.0:
            prompt, val = random.choice(easy_values)
        elif d < 14.0:
            prompt, val = random.choice(mid_values)
        else:
            prompt, val = random.choice(hard_values)
        answer = val if include_answer_key else None
        return prompt, "inverse trig", answer

    return _make_questions(topic, count, include_answer_key, build)


GENERATORS: dict[str, Callable[[str, dict], list[Question]]] = {
    "law_of_sines": _law_of_sines,
    "law_of_cosines": _law_of_cosines,
    "binomial_theorem": _binomial_theorem,
    "remainder_theorem": _remainder_theorem,
    "compound_interest": _compound_interest,
    "writing_numeric_expressions": _writing_numeric_expressions,
    "g6_decimal_divide": _decimal_divide,
    "vector_basics": _vector_basics,
    "vector_diagrams": _vector_diagrams,
    "dot_product": _dot_product,
    "polar_coordinates": _polar_coordinates,
    "limit_removable": _limit_removable,
    "related_rates_simple": _related_rates_simple,
    "derivative_ln_exp": _derivative_ln_exp,
    "intervals_increase_decrease": _intervals_increase_decrease,
    "lhopitals_rule": _lhopitals_rule,
    "area_between_curves": _area_between_curves,
    "inverse_trig_functions": _inverse_trig_functions,
}
