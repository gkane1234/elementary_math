"""Composable SymPy CAS and number-theory oracles shared across archetype domains."""

from __future__ import annotations

import math
import re

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from .schema import QuestionInstance

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_SYMS: dict[str, sp.Expr] = {
    name: sp.Symbol(name)
    for name in (
        "a", "b", "c", "d", "f", "g", "h", "k", "m", "n",
        "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
    )
}
_SYMS["i"] = sp.I
_SYMS["pi"] = sp.pi


def _expand_nested_command(s: str, cmd: str, nargs: int, replacer) -> str:
    """Expand balanced LaTeX commands such as ``\\frac{A}{B}`` even when nested."""
    token = f"\\{cmd}"
    while token in s:
        idx = s.find(token)
        pos = idx + len(token)
        # Skip optional whitespace.
        while pos < len(s) and s[pos].isspace():
            pos += 1
        opt_arg = None
        if cmd == "sqrt" and pos < len(s) and s[pos] == "[":
            end_br = s.find("]", pos + 1)
            if end_br == -1:
                break
            opt_arg = s[pos + 1 : end_br]
            pos = end_br + 1
        args: list[str] = []
        ok = True
        for _ in range(nargs):
            while pos < len(s) and s[pos].isspace():
                pos += 1
            if pos >= len(s) or s[pos] != "{":
                ok = False
                break
            depth = 0
            start = pos + 1
            while pos < len(s):
                if s[pos] == "{":
                    depth += 1
                elif s[pos] == "}":
                    depth -= 1
                    if depth == 0:
                        args.append(s[start:pos])
                        pos += 1
                        break
                pos += 1
            else:
                ok = False
                break
        if not ok:
            break
        s = s[:idx] + replacer(args, opt_arg) + s[pos:]
    return s


def latex_to_sympy(tex: str) -> sp.Expr:
    """Parse clean textbook LaTeX math into a SymPy expression."""
    s = str(tex or "").strip()
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\left[", "(").replace(r"\right]", ")")
    s = s.replace(r"\cdot", "*").replace(r"\times", "*").replace(r"\div", "/")
    s = re.sub(r"\\pi(?![A-Za-z])", "pi", s)
    # Convert ^{...} -> ^(...) before expanding \frac / \sqrt.
    while re.search(r"\^\{[^{}]*\}", s):
        s = re.sub(r"\^\{([^{}]+)\}", r"^(\1)", s)
    s = _expand_nested_command(s, "frac", 2, lambda args, _opt: f"(({args[0]})/({args[1]}))")
    s = _expand_nested_command(
        s,
        "sqrt",
        1,
        lambda args, opt: f"(({args[0]})**(1/({opt})))" if opt else f"sqrt({args[0]})",
    )
    s = s.replace("{", "(").replace("}", ")")
    return parse_expr(s, local_dict=_SYMS, transformations=_TRANSFORMS)


def extract_math_after_colon(prompt_latex: str) -> str:
    """Extract trailing math expression after ``\\text{...: }``."""
    m = re.search(r"\\text\{[^}]*:\s*\}\s*(.+)$", prompt_latex)
    assert m is not None, f"Could not extract expression from: {prompt_latex!r}"
    return m.group(1).strip()


# ---------------------------------------------------------------------------
# Algebraic & equation verifiers
# ---------------------------------------------------------------------------


def verify_polynomial_factoring(inst: QuestionInstance) -> None:
    """Verify factored expansion equivalence or genuine irreducibility over Z."""
    p_tex = inst.prompt_latex
    a_tex = inst.answer_latex
    prompt_expr = latex_to_sympy(extract_math_after_colon(p_tex))
    if a_tex == r"\text{Prime}":
        content, flist = sp.factor_list(prompt_expr)
        assert abs(int(content)) == 1 and len(flist) == 1 and flist[0][1] == 1, (
            f"Claimed Prime but factors as {sp.factor(prompt_expr)}: {p_tex}"
        )
        return
    ans_expr = latex_to_sympy(a_tex)
    assert sp.expand(prompt_expr - ans_expr) == 0, f"Expansion mismatch: {p_tex} != {a_tex}"


def verify_complex_factoring(inst: QuestionInstance) -> None:
    """Verify polynomial factoring equivalence over C with imaginary unit ``i``."""
    p_tex = inst.prompt_latex
    a_tex = inst.answer_latex
    prompt_expr = latex_to_sympy(extract_math_after_colon(p_tex))
    ans_expr = latex_to_sympy(a_tex)
    assert sp.expand(prompt_expr - ans_expr) == 0, (p_tex, a_tex)
    assert "i" in a_tex, f"Expected complex factors in {a_tex!r}"


def verify_numeric_point_equivalence(
    inst: QuestionInstance,
    *,
    test_point: sp.Expr = sp.Rational(17, 3),
    tol: float = 1e-9,
) -> None:
    """Verify univariate symbolic equivalence numerically away from poles."""
    prompt_expr = latex_to_sympy(extract_math_after_colon(inst.prompt_latex))
    ans_expr = latex_to_sympy(inst.answer_latex)
    free = sorted(prompt_expr.free_symbols, key=str)
    assert len(free) == 1, (inst.prompt_latex, free)
    val_diff = complex(sp.N((prompt_expr - ans_expr).subs(free[0], test_point)))
    assert abs(val_diff) < tol, (inst.prompt_latex, inst.answer_latex, val_diff)


def verify_univariate_equation_roots(inst: QuestionInstance) -> None:
    """Verify ``Solve: LHS = RHS`` or ``Find the zeros of f(v) = ...`` root sets."""
    p_tex = inst.prompt_latex
    a_tex = inst.answer_latex
    if "Find the zeros of" in p_tex:
        m = re.search(r"f\(([a-z])\)\s*=\s*(.+)\.$", p_tex)
        assert m is not None, p_tex
        var = _SYMS[m.group(1)]
        eq_expr = latex_to_sympy(m.group(2))
    else:
        body = extract_math_after_colon(p_tex)
        lhs_s, rhs_s = body.split("=", 1)
        eq_expr = sp.expand(latex_to_sympy(lhs_s) - latex_to_sympy(rhs_s))
        vars_in = sorted(eq_expr.free_symbols, key=str)
        assert len(vars_in) == 1, (p_tex, vars_in)
        var = vars_in[0]
    expected_roots = {sp.simplify(r) for r in sp.solve(eq_expr, var)}
    parsed_roots = set()
    for part in a_tex.split(","):
        _, rhs = part.split("=", 1)
        parsed_roots.add(sp.simplify(latex_to_sympy(rhs)))
    assert parsed_roots == expected_roots, (p_tex, a_tex, expected_roots)


def verify_monomial_list_gcf(inst: QuestionInstance) -> None:
    """Verify GCF of a comma-separated list of monomials."""
    body = re.sub(r"^\\text\{Find the greatest common factor of \}\s*", "", inst.prompt_latex).rstrip(".")
    monos = [latex_to_sympy(part.strip()) for part in body.split(",")]
    expected = monos[0]
    for m in monos[1:]:
        expected = sp.gcd(expected, m)
    got = latex_to_sympy(inst.answer_latex)
    assert sp.simplify(got - expected) == 0, (inst.prompt_latex, inst.answer_latex, expected)


def verify_given_factor_theorem(inst: QuestionInstance) -> None:
    """Verify factoring equivalence for prompts giving one linear factor."""
    m = re.search(r"is a factor of \}\s*(.+?)\\text\{,", inst.prompt_latex)
    assert m is not None, inst.prompt_latex
    prompt_expr = latex_to_sympy(m.group(1))
    ans_expr = latex_to_sympy(inst.answer_latex)
    assert sp.expand(prompt_expr - ans_expr) == 0, (inst.prompt_latex, inst.answer_latex)


def verify_factoring_word_problem(inst: QuestionInstance) -> None:
    """Verify quantitative consistency for factoring quadratic word problems."""
    p_txt = inst.prompt_text
    a_tex = inst.answer_latex
    nums = [int(x) for x in re.findall(r"\d+", p_txt)]
    if inst.sub_form == "wp_consecutive_int":
        a_v, b_v = [int(x.strip()) for x in a_tex.split(",")]
        assert a_v * b_v == nums[0] and b_v - a_v in (1, 2), (p_txt, a_tex)
    elif inst.sub_form == "wp_rectangle_area":
        w = int(a_tex)
        area, diff = nums[0], nums[1]
        assert w * (w + diff) == area, (p_txt, a_tex)
    elif inst.sub_form == "wp_right_triangle":
        a_v = int(a_tex)
        hyp, diff = nums[0], nums[1]
        assert a_v ** 2 + (a_v + diff) ** 2 == hyp ** 2, (p_txt, a_tex)
    else:
        t_hit = int(a_tex)
        h0 = int(inst.knobs["h0"])
        v0 = int(inst.knobs["v0"])
        assert -16 * (t_hit ** 2) + v0 * t_hit + h0 == 0 and t_hit > 0, (p_txt, a_tex)


# ---------------------------------------------------------------------------
# Number-theory verifiers
# ---------------------------------------------------------------------------


def verify_divisibility_and_factors(inst: QuestionInstance) -> None:
    """Verify factor pairs, prime/composite classification, and divisibility scans."""
    p_txt = inst.prompt_text
    a_tex = inst.answer_latex
    nums = [int(x) for x in re.findall(r"\d+", p_txt)]
    if inst.sub_form == "factor_pairs":
        expected = ", ".join(str(d) for d in sp.divisors(nums[0]))
        assert a_tex == expected, (p_txt, a_tex, expected)
    elif inst.sub_form == "prime_or_composite":
        expected = r"\text{Prime}" if sp.isprime(nums[0]) else r"\text{Composite}"
        assert a_tex == expected, (p_txt, a_tex, expected)
    else:
        n = nums[-1]
        tests = nums[:-1]
        hits = [d for d in tests if n % d == 0]
        expected = ", ".join(str(d) for d in hits) if hits else r"\text{None}"
        assert a_tex == expected, (p_txt, a_tex, expected)


def verify_prime_factorization(inst: QuestionInstance) -> None:
    """Verify prime-power product equals ``n`` AND every factor base is prime."""
    n = int(re.findall(r"\d+", inst.prompt_text)[0])
    parts = [part.strip() for part in inst.answer_latex.split(r"\cdot")]
    prod = 1
    bases: list[int] = []
    for part in parts:
        m = re.fullmatch(r"(\d+)(?:\^\{(\d+)\})?", part)
        assert m is not None, f"Bad prime-factorization term {part!r} in {inst.answer_latex!r}"
        base = int(m.group(1))
        exp = int(m.group(2) or "1")
        assert sp.isprime(base), f"Non-prime base {base} in {inst.answer_latex!r}"
        assert exp >= 1, (inst.answer_latex, exp)
        bases.append(base)
        prod *= base ** exp
    assert bases == sorted(bases), f"Prime bases not sorted: {bases}"
    assert prod == n, (inst.prompt_text, inst.answer_latex, prod)


def verify_int_gcf(inst: QuestionInstance) -> None:
    nums = [int(x) for x in re.findall(r"\d+", inst.prompt_text)]
    assert int(inst.answer_latex) == math.gcd(*nums), (inst.prompt_text, inst.answer_latex)


def verify_int_lcm(inst: QuestionInstance) -> None:
    nums = [int(x) for x in re.findall(r"\d+", inst.prompt_text)]
    assert int(inst.answer_latex) == math.lcm(*nums), (inst.prompt_text, inst.answer_latex)


def verify_gcf_lcm_word_problem(inst: QuestionInstance) -> None:
    nums = [int(x) for x in re.findall(r"\d+", inst.prompt_text)]
    if "gcf" in inst.sub_form:
        assert int(inst.answer_latex) == math.gcd(*nums), (inst.prompt_text, inst.answer_latex)
    else:
        assert int(inst.answer_latex) == math.lcm(*nums), (inst.prompt_text, inst.answer_latex)
