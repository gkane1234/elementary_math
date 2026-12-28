"""Composable SymPy CAS and number-theory oracles shared across archetype domains."""

from __future__ import annotations

from decimal import Decimal
import math
import re
from typing import Any

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from .schema import QuestionInstance

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_VAR_NAMES = (
    "a", "b", "c", "d", "f", "g", "h", "k", "m", "n",
    "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
)
_SYMS: dict[str, sp.Expr] = {name: sp.Symbol(name) for name in _VAR_NAMES}
_SYMS["i"] = sp.I
_SYMS["pi"] = sp.pi
_SYMS["Abs"] = sp.Abs
_POS_SYMS: dict[str, sp.Expr] = {name: sp.Symbol(name, positive=True) for name in _VAR_NAMES}
_POS_SYMS["i"] = sp.I
_POS_SYMS["pi"] = sp.pi
_POS_SYMS["Abs"] = sp.Abs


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


def latex_to_sympy(tex: str, *, positive_vars: bool = False) -> sp.Expr:
    """Parse clean textbook LaTeX math into a SymPy expression."""
    s = str(tex or "").strip()
    s = s.replace("{,}", "")
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\left[", "(").replace(r"\right]", ")")
    s = s.replace(r"\left|", r"\lvert ").replace(r"\right|", r" \rvert")
    s = re.sub(r"\\lvert\s*(.*?)\s*\\rvert", r"Abs(\1)", s)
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
    return parse_expr(
        s,
        local_dict=(_POS_SYMS if positive_vars else _SYMS),
        transformations=_TRANSFORMS,
    )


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


# ---------------------------------------------------------------------------
# Exponents, scientific notation, radicals, equations & coordinate verifiers
# ---------------------------------------------------------------------------


def _assert_simplified_radicand(inner_tex: str, index: int, full_tex: str) -> None:
    expr = latex_to_sympy(inner_tex, positive_vars=True)
    coeff, rest = expr.as_coeff_Mul()
    if coeff.is_Integer:
        n_abs = abs(int(coeff))
        if n_abs > 1:
            for prime, exp in sp.factorint(n_abs).items():
                assert exp < index, (
                    f"Un-simplified factor {prime}^{exp} inside index-{index} radical: {full_tex}"
                )
    elif coeff.is_Rational:
        for part in (abs(int(coeff.p)), abs(int(coeff.q))):
            if part > 1:
                for prime, exp in sp.factorint(part).items():
                    assert exp < index, (
                        f"Un-simplified rational factor {prime}^{exp} inside index-{index} radical: {full_tex}"
                    )
    for fac in sp.Mul.make_args(rest):
        if fac.is_Symbol:
            assert 1 < index, f"Invalid radical index {index}: {full_tex}"
        elif fac.is_Pow and fac.base.is_Symbol and fac.exp.is_Integer:
            assert abs(int(fac.exp)) < index, (
                f"Un-simplified variable power {fac} inside index-{index} radical: {full_tex}"
            )


def _extract_balanced_brace_groups(s: str, cmd: str, nargs: int) -> list[list[str]]:
    token = f"\\{cmd}"
    found: list[list[str]] = []
    start_search = 0
    while True:
        idx = s.find(token, start_search)
        if idx == -1:
            break
        pos = idx + len(token)
        if cmd == "sqrt":
            while pos < len(s) and s[pos].isspace():
                pos += 1
            if pos < len(s) and s[pos] == "[":
                end_br = s.find("]", pos + 1)
                if end_br != -1:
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
            a_start = pos + 1
            while pos < len(s):
                if s[pos] == "{":
                    depth += 1
                elif s[pos] == "}":
                    depth -= 1
                    if depth == 0:
                        args.append(s[a_start:pos])
                        pos += 1
                        break
                pos += 1
            else:
                ok = False
                break
        if ok:
            found.append(args)
        start_search = idx + len(token)
    return found


def _iter_radicals(tex: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    s = tex
    start = 0
    while True:
        idx = s.find(r"\sqrt", start)
        if idx == -1:
            break
        pos = idx + 5
        while pos < len(s) and s[pos].isspace():
            pos += 1
        n = 2
        if pos < len(s) and s[pos] == "[":
            end_br = s.find("]", pos + 1)
            if end_br != -1:
                n = int(s[pos + 1 : end_br].strip())
                pos = end_br + 1
        while pos < len(s) and s[pos].isspace():
            pos += 1
        if pos < len(s) and s[pos] == "{":
            depth = 0
            a_start = pos + 1
            while pos < len(s):
                if s[pos] == "{":
                    depth += 1
                elif s[pos] == "}":
                    depth -= 1
                    if depth == 0:
                        out.append((n, s[a_start:pos]))
                        break
                pos += 1
        start = idx + 5
    return out


def verify_positive_var_symbolic_equivalence(inst: QuestionInstance) -> None:
    """Verify positive-variable symbolic equivalence and positive-exponent answer form."""
    p_expr = latex_to_sympy(extract_math_after_colon(inst.prompt_latex), positive_vars=True)
    a_expr = latex_to_sympy(inst.answer_latex, positive_vars=True)
    assert sp.simplify(p_expr - a_expr) == 0, (inst.prompt_latex, inst.answer_latex)
    assert "^{-" not in inst.answer_latex, f"Negative exponent left in answer: {inst.answer_latex}"


def verify_radical_rational_conversion(inst: QuestionInstance) -> None:
    """Verify equivalence and target syntax for radical <-> rational-exponent conversion."""
    p_expr = latex_to_sympy(extract_math_after_colon(inst.prompt_latex), positive_vars=True)
    a_expr = latex_to_sympy(inst.answer_latex, positive_vars=True)
    assert sp.simplify(p_expr - a_expr) == 0, (inst.prompt_latex, inst.answer_latex)
    wants_rad = "radical form" in inst.prompt_text.lower()
    has_rad = r"\sqrt" in inst.answer_latex
    assert has_rad == wants_rad, (inst.prompt_text, inst.answer_latex)


def verify_exact_numeric_evaluation(inst: QuestionInstance) -> None:
    """Verify exact real numeric equivalence (or non-real even root) with no free symbols."""
    p_expr = latex_to_sympy(extract_math_after_colon(inst.prompt_latex))
    p_val = _eval_real_expr(p_expr, sp.Symbol("_unused"), sp.Integer(0))
    if p_val is None:
        assert inst.answer_latex == r"\text{Not a real number}", (
            f"Expected Not a real number for {inst.prompt_latex}, got {inst.answer_latex}"
        )
        return
    a_expr = latex_to_sympy(inst.answer_latex)
    assert not a_expr.free_symbols, f"Unexpected free symbols in numeric answer: {a_expr}"
    assert sp.simplify(p_val - a_expr) == 0, (inst.prompt_latex, inst.answer_latex, p_val)


def verify_scientific_notation_value(inst: QuestionInstance) -> None:
    """Verify exact value and normalized scientific or standard decimal form."""
    from fractions import Fraction

    def _parse_exact(tex: str) -> sp.Expr:
        exact_tex = re.sub(
            r"\d+\.\d+",
            lambda m: rf"\frac{{{Fraction(m.group(0)).numerator}}}{{{Fraction(m.group(0)).denominator}}}",
            tex.replace("{,}", ""),
        )
        return latex_to_sympy(exact_tex)

    p_expr = _parse_exact(extract_math_after_colon(inst.prompt_latex))
    a_expr = _parse_exact(inst.answer_latex)
    assert sp.simplify(p_expr - a_expr) == 0, (inst.prompt_latex, inst.answer_latex)
    if "standard" in inst.prompt_text.lower():
        assert r"\times 10" not in inst.answer_latex, f"Expected standard decimal: {inst.answer_latex}"
    else:
        m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*\\times\s*10\^\{(-?\d+)\}", inst.answer_latex.strip())
        assert m is not None, f"Not normalized scientific notation: {inst.answer_latex!r}"
        mant = abs(Decimal(m.group(1)))
        assert Decimal(1) <= mant < Decimal(10), f"Mantissa {mant} out of [1, 10): {inst.answer_latex}"


def verify_radical_expression_equivalence(inst: QuestionInstance) -> None:
    """Verify positive-var radical equivalence and simplified radicands."""
    p_expr = latex_to_sympy(extract_math_after_colon(inst.prompt_latex), positive_vars=True)
    a_expr = latex_to_sympy(inst.answer_latex, positive_vars=True)
    assert sp.simplify(p_expr - a_expr) == 0, (inst.prompt_latex, inst.answer_latex)
    for n, inner in _iter_radicals(inst.answer_latex):
        _assert_simplified_radicand(inner, n, inst.answer_latex)


def verify_rationalized_radical_quotient(inst: QuestionInstance) -> None:
    """Verify radical equivalence, simplified radicands, and radical-free denominators."""
    verify_radical_expression_equivalence(inst)
    for _num, den in _extract_balanced_brace_groups(inst.answer_latex, "frac", 2):
        assert r"\sqrt" not in den, f"Un-rationalized denominator {den!r} in {inst.answer_latex!r}"


def _eval_real_expr_subs(expr: sp.Expr, subs_map: dict[sp.Symbol, sp.Expr]) -> sp.Expr | None:
    """Evaluate a radical/rational-exponent/Abs expression strictly over real principal branches."""
    if expr == sp.I:
        return None
    if expr.is_Number:
        return expr
    if expr in subs_map:
        return subs_map[expr]
    if expr.func == sp.Abs:
        inner = _eval_real_expr_subs(expr.args[0], subs_map)
        return None if inner is None else sp.Abs(inner)
    if expr.is_Add:
        acc = sp.Integer(0)
        for arg in expr.args:
            sub = _eval_real_expr_subs(arg, subs_map)
            if sub is None:
                return None
            acc = acc + sub
        return sp.simplify(acc)
    if expr.is_Mul:
        acc = sp.Integer(1)
        for arg in expr.args:
            sub = _eval_real_expr_subs(arg, subs_map)
            if sub is None:
                return None
            acc = acc * sub
        return sp.simplify(acc)
    if expr.is_Pow:
        base_v = _eval_real_expr_subs(expr.base, subs_map)
        exp_v = _eval_real_expr_subs(expr.exp, subs_map)
        if base_v is None or exp_v is None:
            return None
        if exp_v.is_Integer:
            e = int(exp_v)
            if base_v == 0 and e < 0:
                return None
            return sp.simplify(base_v ** e)
        if exp_v.is_Rational:
            p, q = int(exp_v.p), int(exp_v.q)
            if base_v == 0 and p < 0:
                return None
            if q % 2 == 0:
                if base_v.is_real is False or float(sp.N(base_v)) < -1e-12:
                    return None
                if float(sp.N(base_v)) == 0.0 and p < 0:
                    return None
                root_v = sp.root(base_v, q)
            else:
                root_v = sp.real_root(base_v, q)
            return sp.simplify(root_v ** p)
        return None
    val_sub = sp.simplify(expr.subs(subs_map))
    return val_sub if val_sub.is_real else None


def _eval_real_expr(expr: sp.Expr, var: sp.Symbol, val: sp.Expr) -> sp.Expr | None:
    """Evaluate a univariate expression strictly over real principal branches."""
    return _eval_real_expr_subs(expr, {var: val})


def verify_real_radical_equation_roots(inst: QuestionInstance) -> None:
    """Verify real-branch radical/rational-exponent equation solution sets."""
    body = extract_math_after_colon(inst.prompt_latex)
    lhs_s, rhs_s = body.split("=", 1)
    lhs_expr = latex_to_sympy(lhs_s)
    rhs_expr = latex_to_sympy(rhs_s)
    free = sorted((lhs_expr.free_symbols | rhs_expr.free_symbols), key=str)
    assert len(free) == 1, (inst.prompt_latex, free)
    var = free[0]

    a_tex = inst.answer_latex.strip()
    if a_tex == r"\text{No solution}":
        parsed_roots: set[sp.Expr] = set()
    else:
        parsed_roots = set()
        for part in a_tex.split(","):
            _, rhs_r = part.split("=", 1)
            parsed_roots.add(sp.simplify(latex_to_sympy(rhs_r)))

    def _is_valid_sol(cand: sp.Expr) -> bool:
        lv = _eval_real_expr(lhs_expr, var, cand)
        rv = _eval_real_expr(rhs_expr, var, cand)
        if lv is None or rv is None:
            return False
        return sp.simplify(lv - rv) == 0

    for r in parsed_roots:
        assert _is_valid_sol(r), f"Invalid/extraneous root {r} reported for {inst.prompt_latex}"

    candidates = [sp.sympify(c) for c in inst.knobs["algebraic_candidates"]]
    expected_roots = {sp.simplify(c) for c in candidates if _is_valid_sol(c)}
    assert parsed_roots == expected_roots, (
        f"Root set mismatch for {inst.prompt_latex}: got {parsed_roots}, expected {expected_roots}"
    )


def verify_radical_domain_range(inst: QuestionInstance) -> None:
    """Verify exact interval domain and range for ``f(x) = a * root_n(b(x - h)) + k``."""
    a = int(inst.knobs["a"])
    b = int(inst.knobs["b"])
    h = int(inst.knobs["h"])
    k = int(inst.knobs["k"])
    index = int(inst.knobs["index"])

    m = re.search(r"f\(x\)\s*=\s*(.+)$", inst.prompt_latex)
    assert m is not None, inst.prompt_latex
    fn_expr = latex_to_sympy(m.group(1).strip().rstrip("."))
    x_sym = _SYMS["x"]
    x_test = sp.Rational(h) + sp.Rational(16 if b > 0 else -16, abs(b))
    lhs_v = _eval_real_expr(fn_expr, x_sym, x_test)
    inner_v = sp.Integer(b) * (x_test - sp.Integer(h))
    expected_v = sp.simplify(
        sp.Integer(a) * (sp.root(inner_v, index) if index % 2 == 0 else sp.real_root(inner_v, index))
        + sp.Integer(k)
    )
    assert lhs_v is not None and sp.simplify(lhs_v - expected_v) == 0, (inst.prompt_latex, lhs_v, expected_v)

    if index % 2 == 1:
        dom_tex = r"(-\infty, \infty)"
        rng_tex = r"(-\infty, \infty)"
    else:
        dom_tex = rf"[{h}, \infty)" if b > 0 else rf"(-\infty, {h}]"
        rng_tex = rf"[{k}, \infty)" if a > 0 else rf"(-\infty, {k}]"
    expected = rf"\text{{Domain: }} {dom_tex}\text{{; Range: }} {rng_tex}"
    assert inst.answer_latex == expected, (inst.prompt_latex, inst.answer_latex, expected)


def verify_radical_graph_instance(inst: QuestionInstance) -> None:
    """Verify graph metadata contract and guide-point accuracy for radical graph items."""
    for key in ("graph_spec", "answer_graph_spec", "coordinate_plane", "graph_role"):
        assert key in inst.extra_metadata, f"Missing graph metadata key {key!r}"
    assert inst.extra_metadata["graph_role"] == "blank"
    assert inst.extra_metadata["answer_graph_spec"]["functions"], "Empty answer_graph_spec.functions"

    body = extract_math_after_colon(inst.prompt_latex)
    _, rhs_s = body.split("=", 1)
    fn_expr = latex_to_sympy(rhs_s)
    x_sym = _SYMS["x"]
    for px, py in inst.knobs["guide_points"]:
        val = _eval_real_expr(fn_expr, x_sym, sp.sympify(px))
        assert val is not None and sp.simplify(val - sp.sympify(py)) == 0, (
            f"Guide point ({px}, {py}) does not satisfy {inst.prompt_latex}"
        )


def verify_coordinate_distance(inst: QuestionInstance) -> None:
    """Verify exact simplified distance between two points in ``knobs['p1'], knobs['p2']``."""
    x1, y1 = (sp.sympify(v) for v in inst.knobs["p1"])
    x2, y2 = (sp.sympify(v) for v in inst.knobs["p2"])
    expected = sp.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
    got = latex_to_sympy(inst.answer_latex)
    assert sp.simplify(expected - got) == 0, (inst.prompt_latex, inst.answer_latex, expected)
    for n, inner in _iter_radicals(inst.answer_latex):
        _assert_simplified_radicand(inner, n, inst.answer_latex)


def verify_coordinate_midpoint(inst: QuestionInstance) -> None:
    """Verify exact rational midpoint or missing endpoint coordinates."""
    x1, y1 = (sp.Rational(v) for v in inst.knobs["p1"])
    x2, y2 = (sp.Rational(v) for v in inst.knobs["p2"])
    mx, my = (sp.Rational(v) for v in inst.knobs["mid"])
    assert (x1 + x2) / 2 == mx and (y1 + y2) / 2 == my, (x1, y1, x2, y2, mx, my)

    cleaned = inst.answer_latex.replace(r"\left(", "(").replace(r"\right)", ")").strip()
    m = re.fullmatch(r"\(([^,]+),\s*([^)]+)\)", cleaned)
    assert m is not None, f"Could not parse ordered pair: {inst.answer_latex!r}"
    ax = sp.simplify(latex_to_sympy(m.group(1)))
    ay = sp.simplify(latex_to_sympy(m.group(2)))
    if inst.sub_form == "find_missing_endpoint":
        assert ax == x2 and ay == y2, (inst.answer_latex, (x2, y2))
    else:
        assert ax == mx and ay == my, (inst.answer_latex, (mx, my))


def verify_consecutive_integer_root_bound(inst: QuestionInstance) -> None:
    """Verify strict consecutive-integer bounding inequality m < n-th root(k) < m + 1."""
    rads = _iter_radicals(inst.prompt_latex)
    assert len(rads) == 1, f"Expected single radical in {inst.prompt_latex!r}"
    n, inner = rads[0]
    k = int(inner)
    m = re.fullmatch(r"(\d+)\s*<\s*\\sqrt(?:\[(\d+)\])?\{(\d+)\}\s*<\s*(\d+)", inst.answer_latex.strip())
    assert m is not None, f"Unexpected bound format: {inst.answer_latex!r}"
    m_lo = int(m.group(1))
    n_ans = int(m.group(2)) if m.group(2) else 2
    k_ans = int(m.group(3))
    m_hi = int(m.group(4))
    assert m_lo + 1 == m_hi, (m_lo, m_hi)
    assert n_ans == n and k_ans == k, (n_ans, n, k_ans, k)
    assert (m_lo ** n) < k < (m_hi ** n), (m_lo, n, k, m_hi)


def verify_real_variable_root_abs_value(inst: QuestionInstance) -> None:
    """Verify real-domain nth-root simplification with exact \\lvert...\\rvert placement."""
    assert r"\sqrt" not in inst.answer_latex, f"Residual radical left in {inst.answer_latex!r}"
    assert "|" not in inst.answer_latex, f"Use \\lvert/\\rvert instead of raw pipe in {inst.answer_latex!r}"
    if "abs_required" in inst.knobs:
        if inst.knobs["abs_required"]:
            assert r"\lvert" in inst.answer_latex, f"Missing absolute value bars in {inst.answer_latex!r}"
        else:
            assert r"\lvert" not in inst.answer_latex, f"Redundant absolute value bars in {inst.answer_latex!r}"

    p_expr = latex_to_sympy(extract_math_after_colon(inst.prompt_latex), positive_vars=False)
    a_expr = latex_to_sympy(inst.answer_latex, positive_vars=False)
    syms = sorted(p_expr.free_symbols | a_expr.free_symbols, key=lambda s: s.name)
    assert 1 <= len(syms) <= 2, f"Expected 1-2 variables, got {syms}"
    if len(syms) == 1:
        grid = [{syms[0]: sp.Integer(v)} for v in (-3, -2, 2, 3)]
    else:
        grid = [
            {syms[0]: sp.Integer(v0), syms[1]: sp.Integer(v1)}
            for v0 in (-2, 2)
            for v1 in (-3, 3)
        ]
    for subs_map in grid:
        pv = _eval_real_expr_subs(p_expr, subs_map)
        av = _eval_real_expr_subs(a_expr, subs_map)
        assert pv is not None and av is not None and sp.simplify(pv - av) == 0, (
            f"Sign-branch mismatch at {subs_map}: {inst.prompt_latex} -> {pv} vs {inst.answer_latex} -> {av}"
        )


def verify_radical_word_problem(inst: QuestionInstance) -> None:
    """Verify exact formula identity and positive physical answer for radical word problems."""
    assert inst.answer_latex == inst.knobs["expected_latex"], (inst.answer_latex, inst.knobs["expected_latex"])
    val = latex_to_sympy(inst.knobs["expected_num_latex"])
    assert float(sp.N(val)) > 0, f"Expected positive physical quantity, got {val}"
    for n, inner in _iter_radicals(inst.knobs["expected_num_latex"]):
        _assert_simplified_radicand(inner, n, inst.knobs["expected_num_latex"])

    formula = inst.knobs["formula"]
    if formula == "free_fall":
        h = sp.sympify(inst.knobs["h"])
        t = sp.sympify(inst.knobs["t"])
        assert sp.simplify(t - sp.sqrt(h) / 4) == 0, (h, t)
    elif formula == "skid_mark":
        d = sp.sympify(inst.knobs["d"])
        s = sp.sympify(inst.knobs["s"])
        assert sp.simplify(s - sp.sqrt(24 * d)) == 0, (d, s)
    elif formula == "horizon":
        h = sp.sympify(inst.knobs["h"])
        d = sp.sympify(inst.knobs["d"])
        assert sp.simplify(d - sp.sqrt(sp.Rational(3, 2) * h)) == 0, (h, d)
    elif formula == "square_area":
        area = sp.sympify(inst.knobs["area"])
        side = latex_to_sympy(inst.knobs["expected_num_latex"])
        assert sp.simplify(side ** 2 - area) == 0, (area, side)
    else:
        raise AssertionError(f"Unknown radical word-problem formula: {formula!r}")


def verify_radical_function_evaluation(inst: QuestionInstance) -> None:
    """Verify exact real-branch evaluation f(a) of a radical function."""
    m = re.search(r"[fgh]\(x\)\s*=\s*(.+?)(?:\\text\{|,\s*\\text\{|$)", inst.prompt_latex)
    assert m is not None, f"Could not parse radical function in {inst.prompt_latex!r}"
    rhs_s = m.group(1).strip().rstrip(",")
    fn_expr = latex_to_sympy(rhs_s)
    x_val = sp.sympify(inst.knobs["x_val"])
    expected = _eval_real_expr(fn_expr, _SYMS["x"], x_val)
    if expected is None:
        assert inst.answer_latex == r"\text{Not a real number}", (
            f"Expected Not a real number for {inst.prompt_latex} at x={x_val}, got {inst.answer_latex}"
        )
        return
    got = latex_to_sympy(inst.answer_latex)
    assert sp.simplify(expected - got) == 0, (inst.prompt_latex, x_val, expected, inst.answer_latex)
    for n, inner in _iter_radicals(inst.answer_latex):
        _assert_simplified_radicand(inner, n, inst.answer_latex)

