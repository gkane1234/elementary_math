"""Simple generators for high-value scaffold types."""

from __future__ import annotations

import random
from typing import Callable

from packages.polynomial_core import Polynomial, format_monomial_latex

from ..core.models import Question
from ..settings.enrichment import random_term_count
from ..settings.params import (
    allowed_rational_operations,
    misc_expression_params_from_settings,
    polynomial_params_from_settings,
)
from .utils import _make_questions, format_slash_fraction

def _verbal_constant(params, *, variable: str = "x") -> tuple[str, str, str]:
    """Return (latex, plain_text, ax_latex) for one constant."""
    if params.allow_fraction_constants and random.random() < 0.35:
        a_num = random.randint(params.constant_min, params.constant_max)
        a_den = random.randint(2, max(2, params.constant_max // 2))
        a = f"\\frac{{{a_num}}}{{{a_den}}}"
        return a, format_slash_fraction(a_num, a_den), f"{a}{variable}"
    a_val = random.randint(params.constant_min, params.constant_max)
    return (
        str(a_val),
        str(a_val),
        format_monomial_latex(a_val, variable=variable) or "0",
    )


def _verbal_complexity_from_continuous(settings: dict) -> tuple[str, int] | None:
    """Map continuous difficulty → (phrase_complexity, max_ops) for effort ramps.

    Returns None when continuous ``difficulty`` is absent so EMH presets win.
    """
    if "difficulty" not in settings or settings["difficulty"] is None:
        return None
    try:
        d = float(settings["difficulty"])
    except (TypeError, ValueError):
        return None
    # Effort: one-op → grouping/parens → nested / consecutive / products of binomials.
    if d < 3.0:
        return "simple", 1
    if d < 8.0:
        # Mostly simple with a light mix of standard (sum/product phrasing).
        return ("simple", 1) if random.random() < 0.55 else ("standard", 2)
    if d < 14.0:
        return "standard", 2
    if d < 20.0:
        return ("standard", 2) if random.random() < 0.45 else ("advanced", 3)
    return "advanced", 3


def _exponent_bounds_from_continuous(settings: dict) -> tuple[int, int] | None:
    """Map continuous difficulty → (exponent_min, exponent_max) for exponent laws.

    Returns None when continuous ``difficulty`` is absent so EMH / explicit
    exponent knobs win.
    """
    if "difficulty" not in settings or settings["difficulty"] is None:
        return None
    try:
        d = float(settings["difficulty"])
    except (TypeError, ValueError):
        return None
    # Small positive exponents → wider range + negatives at higher D.
    if d < 4.0:
        return 1, 3
    if d < 10.0:
        return 1, 5
    if d < 16.0:
        return 1, 7
    if d < 22.0:
        return 1, 9
    return 1, max(10, int(6 + d / 3))


def _verbal_expressions(topic: str, settings: dict) -> list[Question]:
    """Translate verbal phrases into algebraic expressions.

    Tiered like writing numeric expressions:
    - simple: one operation (sum/product/quotient with a variable)
    - standard: multi-step / parentheses (quantity, times the sum/difference)
    - advanced: consecutive integers, products of binomials, squared quantities
    Medium uses standard forms only (not diluted with Easy); Hard weights advanced.
    Continuous ``difficulty`` overrides EMH phrase_complexity for finer ramps.
    """
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = dict(settings)
    mapped = _verbal_complexity_from_continuous(local)
    if mapped is not None:
        complexity, max_ops = mapped
        local["phrase_complexity"] = complexity
        local["max_phrase_operations"] = max_ops
        # Grow constant awkwardness with D (not magnitude-as-hardness alone).
        try:
            d = float(local["difficulty"])
        except (TypeError, ValueError):
            d = 0.0
        local.setdefault("constant_min", 2)
        local.setdefault(
            "constant_max",
            9 if d < 8 else (12 if d < 15 else (15 if d < 22 else 20)),
        )
    params = misc_expression_params_from_settings(local)
    var = params.variable
    complexity = params.phrase_complexity
    max_ops = params.max_phrase_operations

    def _c() -> tuple[str, str, str]:
        return _verbal_constant(params, variable=var)

    def _second() -> tuple[str, str]:
        b_val = random.randint(params.constant_min, params.constant_max)
        if b_val == 0:
            b_val = max(2, params.constant_min)
        return str(b_val), str(b_val)

    def simple_forms() -> list[tuple[str, str, str]]:
        a, a_text, ax = _c()
        return [
            (
                f"\\text{{the sum of }} {a} \\text{{ and a number}}",
                f"the sum of {a_text} and a number",
                f"{a} + {var}",
            ),
            (
                f"\\text{{}} {a} \\text{{ more than a number}}",
                f"{a_text} more than a number",
                f"{var} + {a}",
            ),
            (
                f"\\text{{}} {a} \\text{{ less than a number}}",
                f"{a_text} less than a number",
                f"{var} - {a}",
            ),
            (
                f"\\text{{the product of }} {a} \\text{{ and a number}}",
                f"the product of {a_text} and a number",
                ax,
            ),
            (
                f"\\text{{}} {a} \\text{{ times a number}}",
                f"{a_text} times a number",
                ax,
            ),
            (
                f"\\text{{a number increased by }} {a}",
                f"a number increased by {a_text}",
                f"{var} + {a}",
            ),
            (
                f"\\text{{a number decreased by }} {a}",
                f"a number decreased by {a_text}",
                f"{var} - {a}",
            ),
            (
                f"\\text{{a number divided by }} {a}",
                f"a number divided by {a_text}",
                f"\\frac{{{var}}}{{{a}}}",
            ),
            (
                f"\\text{{the quotient of a number and }} {a}",
                f"the quotient of a number and {a_text}",
                f"\\frac{{{var}}}{{{a}}}",
            ),
            (
                f"\\text{{the difference of a number and }} {a}",
                f"the difference of a number and {a_text}",
                f"{var} - {a}",
            ),
            (
                f"\\text{{twice a number}}",
                "twice a number",
                f"2{var}",
            ),
            (
                f"\\text{{}} {a} \\text{{ fewer than a number}}",
                f"{a_text} fewer than a number",
                f"{var} - {a}",
            ),
        ]

    def standard_forms() -> list[tuple[str, str, str]]:
        a, a_text, _ax = _c()
        b, b_text = _second()
        bx = format_monomial_latex(int(b), variable=var) if b.isdigit() else f"{b}{var}"
        if not bx:
            bx = f"{b}{var}"
        return [
            (
                f"\\text{{}} {a} \\text{{ less than twice a number}}",
                f"{a_text} less than twice a number",
                f"2{var} - {a}",
            ),
            (
                f"\\text{{}} {a} \\text{{ more than twice a number}}",
                f"{a_text} more than twice a number",
                f"2{var} + {a}",
            ),
            (
                f"\\text{{}} {a} \\text{{ times the sum of a number and }} {b}",
                f"{a_text} times the sum of a number and {b_text}",
                f"{a}({var} + {b})",
            ),
            (
                f"\\text{{}} {a} \\text{{ times the difference of a number and }} {b}",
                f"{a_text} times the difference of a number and {b_text}",
                f"{a}({var} - {b})",
            ),
            (
                f"\\text{{the product of }} {a} \\text{{ and the sum of a number and }} {b}",
                f"the product of {a_text} and the sum of a number and {b_text}",
                f"{a}({var} + {b})",
            ),
            (
                f"\\text{{the sum of a number and }} {a} \\text{{, divided by }} {b}",
                f"the sum of a number and {a_text}, divided by {b_text}",
                f"\\frac{{{var} + {a}}}{{{b}}}",
            ),
            (
                f"\\text{{the quotient of the sum of a number and }} {a}\\text{{, and }} {b}",
                f"the quotient of the sum of a number and {a_text}, and {b_text}",
                f"\\frac{{{var} + {a}}}{{{b}}}",
            ),
            (
                f"\\text{{}} {a} \\text{{ more than the product of }} {b} \\text{{ and a number}}",
                f"{a_text} more than the product of {b_text} and a number",
                f"{bx} + {a}",
            ),
            (
                f"\\text{{}} {a} \\text{{ less than the product of }} {b} \\text{{ and a number}}",
                f"{a_text} less than the product of {b_text} and a number",
                f"{bx} - {a}",
            ),
            (
                f"\\text{{}} {a} \\text{{ times the quantity of a number plus }} {b}",
                f"{a_text} times the quantity of a number plus {b_text}",
                f"{a}({var} + {b})",
            ),
            (
                f"\\text{{}} {a} \\text{{ times the quantity of a number minus }} {b}",
                f"{a_text} times the quantity of a number minus {b_text}",
                f"{a}({var} - {b})",
            ),
            (
                f"\\text{{the difference of }} {a} \\text{{ and the product of }} {b} "
                f"\\text{{ and a number}}",
                f"the difference of {a_text} and the product of {b_text} and a number",
                f"{a} - {bx}",
            ),
            (
                f"\\text{{}} {b} \\text{{ groups of the sum of a number and }} {a}",
                f"{b_text} groups of the sum of a number and {a_text}",
                f"{b}({var} + {a})",
            ),
            (
                f"\\text{{the sum of }} {a} \\text{{ and the product of }} {b} "
                f"\\text{{ and a number}}",
                f"the sum of {a_text} and the product of {b_text} and a number",
                f"{a} + {bx}",
            ),
            (
                f"\\text{{}} {a} \\text{{ times the quantity of twice a number plus }} {b}",
                f"{a_text} times the quantity of twice a number plus {b_text}",
                f"{a}(2{var} + {b})",
            ),
            (
                f"\\text{{the sum of a number and }} {a}\\text{{, multiplied by }} {b}",
                f"the sum of a number and {a_text}, multiplied by {b_text}",
                f"{b}({var} + {a})",
            ),
            (
                f"\\text{{twice the quantity of a number decreased by }} {a}",
                f"twice the quantity of a number decreased by {a_text}",
                f"2({var} - {a})",
            ),
            (
                f"\\text{{}} {a} \\text{{ less than twice the quantity of a number plus }} {b}",
                f"{a_text} less than twice the quantity of a number plus {b_text}",
                f"2({var} + {b}) - {a}",
            ),
        ]

    def advanced_forms() -> list[tuple[str, str, str]]:
        a, a_text, _ax = _c()
        b, b_text = _second()
        # Keep a,b distinct for binomial products / consecutive phrasing clarity.
        if a == b:
            b_val = int(b) + 1 if b.isdigit() else params.constant_max
            b, b_text = str(b_val), str(b_val)
        return [
            (
                f"\\text{{the product of a number plus }} {a} \\text{{ and a number plus }} {b}",
                f"the product of a number plus {a_text} and a number plus {b_text}",
                f"({var} + {a})({var} + {b})",
            ),
            (
                f"\\text{{the product of a number minus }} {a} \\text{{ and a number plus }} {b}",
                f"the product of a number minus {a_text} and a number plus {b_text}",
                f"({var} - {a})({var} + {b})",
            ),
            (
                f"\\text{{the product of the quantity a number plus }} {a} "
                f"\\text{{ and the quantity a number minus }} {b}",
                f"the product of the quantity a number plus {a_text} "
                f"and the quantity a number minus {b_text}",
                f"({var} + {a})({var} - {b})",
            ),
            (
                f"\\text{{the square of the sum of a number and }} {a}",
                f"the square of the sum of a number and {a_text}",
                f"({var} + {a})^{{2}}",
            ),
            (
                f"\\text{{the square of the difference of a number and }} {a}",
                f"the square of the difference of a number and {a_text}",
                f"({var} - {a})^{{2}}",
            ),
            (
                f"\\text{{a number squared plus }} {a}",
                f"a number squared plus {a_text}",
                f"{var}^{{2}} + {a}",
            ),
            (
                f"\\text{{}} {a} \\text{{ times the quantity of a number squared plus }} {b}",
                f"{a_text} times the quantity of a number squared plus {b_text}",
                f"{a}({var}^{{2}} + {b})",
            ),
            (
                f"\\text{{twice the quantity of a number increased by }} {a}",
                f"twice the quantity of a number increased by {a_text}",
                f"2({var} + {a})",
            ),
            (
                f"\\text{{the sum of the squares of a number and }} {a}",
                f"the sum of the squares of a number and {a_text}",
                f"{var}^{{2}} + {a}^{{2}}",
            ),
            (
                f"\\text{{the sum of three consecutive integers starting with a number}}",
                "the sum of three consecutive integers starting with a number",
                f"{var} + ({var} + 1) + ({var} + 2)",
            ),
            (
                f"\\text{{the sum of two consecutive integers starting with a number}}",
                "the sum of two consecutive integers starting with a number",
                f"{var} + ({var} + 1)",
            ),
            (
                f"\\text{{the sum of three consecutive even integers starting with a number}}",
                "the sum of three consecutive even integers starting with a number",
                f"{var} + ({var} + 2) + ({var} + 4)",
            ),
            (
                f"\\text{{the sum of three consecutive odd integers starting with a number}}",
                "the sum of three consecutive odd integers starting with a number",
                f"{var} + ({var} + 2) + ({var} + 4)",
            ),
            (
                f"\\text{{}} {a} \\text{{ less than the square of a number}}",
                f"{a_text} less than the square of a number",
                f"{var}^{{2}} - {a}",
            ),
            (
                f"\\text{{the product of }} {a} \\text{{ and the square of the sum of a number "
                f"and }} {b}",
                f"the product of {a_text} and the square of the sum of a number and {b_text}",
                f"{a}({var} + {b})^{{2}}",
            ),
            (
                f"\\text{{the cube of a number increased by }} {a}",
                f"the cube of a number increased by {a_text}",
                f"{var}^{{3}} + {a}",
            ),
            (
                f"\\text{{the quotient of }} {a} \\text{{ times a number and the quantity of a "
                f"number plus }} {b}",
                f"the quotient of {a_text} times a number and the quantity of a number plus {b_text}",
                f"\\frac{{{_ax}}}{{{var} + {b}}}",
            ),
        ]

    if complexity == "simple" or max_ops <= 1:
        pool_builders = [simple_forms]
    elif complexity == "advanced" or max_ops >= 3:
        # Continuous high-D: advanced-only. EMH hard still mixes some standard.
        try:
            d_cont = float(settings["difficulty"]) if settings.get("difficulty") is not None else None
        except (TypeError, ValueError):
            d_cont = None
        if d_cont is not None and d_cont >= 18.0:
            pool_builders = [advanced_forms]
        else:
            # Hard EMH: nested / exponent / consecutive, with some medium variety.
            pool_builders = [standard_forms, advanced_forms, advanced_forms]
    else:
        # Medium: multi-op / grouping only — do not dilute with Easy one-ops.
        pool_builders = [standard_forms]

    def build() -> tuple[str, str, str | None]:
        forms: list[tuple[str, str, str]] = []
        for builder in pool_builders:
            forms.extend(builder())
        prompt_latex, prompt_text, answer_expr = random.choice(forms)
        answer = answer_expr if include_answer_key else None
        return prompt_latex, prompt_text, answer

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _polynomial_naming(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = polynomial_params_from_settings(settings)

    def build() -> tuple[str, str, str | None]:
        degree = random.randint(params.min_degree, params.max_degree)
        poly = Polynomial.random_polynomial(
            degree,
            params.coef_min,
            params.coef_max,
            positive_leading=params.positive_leading,
        )
        names = {
            0: r"\text{constant}",
            1: r"\text{linear}",
            2: r"\text{quadratic}",
            3: r"\text{cubic}",
            4: r"\text{quartic}",
        }
        answer = names.get(degree, rf"\text{{degree-{degree}}}") if include_answer_key else None
        return poly.to_latex(), str(poly), answer

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _combining_like_terms(topic: str, settings: dict) -> list[Question]:
    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    params = misc_expression_params_from_settings(settings)
    variable = params.variable

    def build() -> tuple[str, str, str | None]:
        term_count = max(2, random_term_count(settings, default=params.term_count))
        like_pairs = max(1, term_count // 2)
        terms: list[str] = []
        total_coeff = 0
        total_const = 0

        for _ in range(like_pairs):
            coeff = random.randint(max(1, params.coef_min), max(2, params.coef_max))
            terms.append(f"{coeff}{variable}")
            total_coeff += coeff
            repeat = random.randint(1, max(1, term_count - len(terms)))
            for _ in range(repeat):
                if len(terms) >= term_count:
                    break
                delta = random.randint(1, max(1, params.coef_max // 2))
                terms.append(f"{delta}{variable}")
                total_coeff += delta

        while len(terms) < term_count:
            const = random.randint(params.coef_min, params.coef_max)
            terms.append(str(const))
            total_const += const

        random.shuffle(terms)
        prompt = " + ".join(terms).replace("+ -", "- ")
        if total_const == 0:
            answer = f"{total_coeff}{variable}" if include_answer_key else None
        elif total_const > 0:
            answer = f"{total_coeff}{variable} + {total_const}" if include_answer_key else None
        else:
            answer = f"{total_coeff}{variable} - {abs(total_const)}" if include_answer_key else None
        return prompt, prompt, answer

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


def _properties_of_exponents(topic: str, settings: dict) -> list[Question]:
    from fractions import Fraction
    from .utils import frac_latex

    count = int(settings.get("count", 10))
    include_answer_key = bool(settings.get("include_answer_key", False))
    local = dict(settings)
    bounds = _exponent_bounds_from_continuous(local)
    if bounds is not None:
        local["exponent_min"], local["exponent_max"] = bounds
    params = misc_expression_params_from_settings(local)
    d_cont = None
    if "difficulty" in local and local["difficulty"] is not None:
        try:
            d_cont = float(local["difficulty"])
        except (TypeError, ValueError):
            d_cont = None
    topic_l = (topic or "").lower()
    is_connect_rad = "connecting_radical" in topic_l
    is_eval_rat_exp = "evaluating_rational_exponent" in topic_l

    def build() -> tuple[str, str, str | None]:
        base = random.choice([params.variable, "y", "a"])
        exp_lo, exp_hi = params.exponent_min, params.exponent_max

        if is_connect_rad:
            n = random.choice([2, 3, 4] if (d_cont or 0) < 12 else [2, 3, 4, 5])
            m = random.choice([k for k in range(1, n + 4) if k != n and (k % n != 0)])
            frac = Fraction(m, n)
            rad_idx = "" if frac.denominator == 2 else f"[{frac.denominator}]"
            inner = base if frac.numerator == 1 else f"{base}^{{{frac.numerator}}}"
            rad_tex = rf"\sqrt{rad_idx}{{{inner}}}"
            exp_tex = rf"{base}^{{{frac.numerator}/{frac.denominator}}}"
            if random.random() < 0.5:
                prompt = rf"\text{{Write }}{rad_tex}\text{{ using a rational exponent.}}"
                answer = exp_tex
            else:
                prompt = rf"\text{{Write }}{exp_tex}\text{{ in radical form.}}"
                answer = rad_tex
            return prompt, prompt.replace("\\", ""), answer if include_answer_key else None

        if is_eval_rat_exp:
            import math

            choices = [(2, 2), (2, 3), (3, 2), (3, 3), (4, 2), (5, 2)]
            if (d_cont or 0) >= 10:
                choices += [(2, 4), (3, 4), (4, 3), (6, 2), (7, 2)]
            root_val, n = random.choice(choices)
            b_val = root_val**n
            m_cap = 3 if root_val <= 4 else 2
            m_pool = [k for k in range(1, m_cap + 1) if math.gcd(k, n) == 1]
            if not m_pool:
                m_pool = [1]
            m = random.choice(m_pool)
            neg = (d_cont or 0) >= 12 and random.random() < 0.4
            exp_str = f"-{m}/{n}" if neg else f"{m}/{n}"
            val = root_val**m
            prompt = rf"\text{{Evaluate }}{b_val}^{{{exp_str}}}."
            answer = frac_latex(Fraction(1, val)) if neg else str(val)
            return prompt, prompt.replace("\\", ""), answer if include_answer_key else None

        # Continuous D unlocks pattern ladder; EMH keeps the full pool.
        if d_cont is None:
            patterns = ["product", "quotient", "power", "negative", "combined"]
        elif d_cont < 5.0:
            patterns = ["product", "quotient"]
        elif d_cont < 12.0:
            patterns = ["product", "quotient", "power"]
        elif d_cont < 18.0:
            patterns = ["product", "quotient", "power", "negative", "product_power"]
        else:
            patterns = ["product", "quotient", "power", "negative", "product_power", "combined"]
        pattern = random.choice(patterns)

        def power_latex(exponent: int) -> str:
            if exponent == 0:
                return "1"
            if exponent == 1:
                return base
            if exponent < 0:
                return f"\\frac{{1}}{{{base}^{{{abs(exponent)}}}}}" if abs(exponent) > 1 else f"\\frac{{1}}{{{base}}}"
            return f"{base}^{{{exponent}}}"

        if pattern == "product":
            m, n = random.randint(exp_lo, exp_hi), random.randint(exp_lo, exp_hi)
            prompt = f"{power_latex(m)} \\cdot {power_latex(n)}"
            answer = power_latex(m + n) if include_answer_key else None
        elif pattern == "quotient":
            m, n = random.randint(exp_lo + 1, exp_hi + 2), random.randint(exp_lo, exp_hi)
            prompt = f"\\frac{{{power_latex(m)}}}{{{power_latex(n)}}}"
            answer = power_latex(m - n) if include_answer_key else None
        elif pattern == "power":
            m, n = random.randint(max(2, exp_lo), max(2, exp_hi)), random.randint(max(2, exp_lo), max(2, min(exp_hi, 4)))
            prompt = f"\\left({power_latex(m)}\\right)^{{{n}}}"
            answer = power_latex(m * n) if include_answer_key else None
        elif pattern == "product_power":
            c = random.choice([2, 3, 4, 5])
            m = random.randint(max(2, exp_lo), min(exp_hi, 5))
            n = random.choice([2, 3])
            prompt = rf"\left({c}{base}^{{{m}}}\right)^{{{n}}}"
            answer = rf"{c**n}{base}^{{{m * n}}}" if include_answer_key else None
        elif pattern == "combined":
            m = random.randint(max(2, exp_lo), exp_hi)
            n = random.randint(max(2, exp_lo), exp_hi)
            p = random.randint(max(2, exp_lo), m + n + 2)
            prompt = rf"\frac{{{power_latex(m)} \cdot {power_latex(n)}}}{{{power_latex(p)}}}"
            answer = power_latex(m + n - p) if include_answer_key else None
        else:
            n = random.randint(max(2, exp_lo), exp_hi)
            prompt = f"{base}^{{-{n}}}"
            answer = f"\\frac{{1}}{{{base}^{{{n}}}}}" if include_answer_key else None
        return prompt, prompt.replace("\\", ""), answer

    return _make_questions(topic, count, include_answer_key, build, settings=settings)


GENERATORS: dict[str, Callable[[str, dict], list[Question]]] = {
    "verbal_expressions": _verbal_expressions,
    "pa_verbal_expressions": _verbal_expressions,
    "g6_writing_algebraic_expressions": _verbal_expressions,
    "polynomial_naming": _polynomial_naming,
    "combining_like_terms": _combining_like_terms,
    "g6_combining_like_terms": _combining_like_terms,
    "properties_of_exponents": _properties_of_exponents,
}
