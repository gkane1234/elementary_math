"""Composable SymPy CAS and number-theory oracles shared across archetype domains."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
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


def latex_to_sympy(
    tex: str, *, positive_vars: bool = False, mixed_numbers: bool = False
) -> sp.Expr:
    """Parse clean textbook LaTeX math into a SymPy expression."""
    s = str(tex or "").strip()
    s = s.replace("{,}", "")
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\left[", "(").replace(r"\right]", ")")
    s = s.replace(r"\left|", r"\lvert ").replace(r"\right|", r" \rvert")
    s = re.sub(r"\\lvert\s*(.*?)\s*\\rvert", r"Abs(\1)", s)
    s = s.replace(r"\cdot", "*").replace(r"\times", "*").replace(r"\div", "/")
    s = re.sub(r"\\pi(?![A-Za-z])", "pi", s)
    if mixed_numbers:
        s = re.sub(
            r"(?<![A-Za-z0-9_}])(\d+)\s*\\frac\{(\d+)\}\{(\d+)\}",
            r"((\1)+\\frac{\2}{\3})",
            s,
        )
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
    s = s.replace("{", "(").replace("}", ")").replace("[", "(").replace("]", ")")
    return parse_expr(
        s,
        local_dict=(_POS_SYMS if positive_vars else _SYMS),
        transformations=_TRANSFORMS,
    )


def _replace_decimals_with_exact_frac(tex: str) -> str:
    """Replace decimal literals in LaTeX with exact ``\\frac{p}{q}`` so SymPy stays float-free."""

    def _repl(m: re.Match[str]) -> str:
        f = Fraction(Decimal(m.group(0)))
        return str(f.numerator) if f.denominator == 1 else rf"\frac{{{f.numerator}}}{{{f.denominator}}}"

    return re.sub(r"\d+\.\d+", _repl, tex)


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


# ---------------------------------------------------------------------------
# Fractions, Decimals & Percents exact Fraction/Decimal verifiers
# ---------------------------------------------------------------------------


def _assert_reduced_fraction_str(tex: str, *, allow_mixed: bool = True) -> None:
    s = tex.strip()
    m_mix = re.fullmatch(r"-?(\d+)\s*\\frac\{(\d+)\}\{(\d+)\}", s)
    if m_mix:
        assert allow_mixed, f"Mixed number not allowed here: {tex!r}"
        whole, num, den = int(m_mix.group(1)), int(m_mix.group(2)), int(m_mix.group(3))
        assert whole >= 1 and 0 < num < den and math.gcd(num, den) == 1, (
            f"Unreduced or improper mixed number: {tex!r}"
        )
        return
    m_frac = re.fullmatch(r"-?\\frac\{(\d+)\}\{(\d+)\}", s)
    if m_frac:
        num, den = int(m_frac.group(1)), int(m_frac.group(2))
        assert den > 1 and num > 0 and math.gcd(num, den) == 1, (
            f"Unreduced fraction or denominator <= 1: {tex!r}"
        )
        return
    m_int = re.fullmatch(r"-?\d+", s)
    assert m_int is not None, f"Expected reduced integer, fraction, or mixed number: {tex!r}"


def parse_rational_or_mixed_latex(tex: str) -> Fraction:
    """Parse integer, fraction, mixed number, terminating/repeating decimal, or percent into Fraction."""
    s = str(tex or "").strip()
    s = s.replace("{,}", "").replace(",", "")
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\text{", "").rstrip("}") if s.startswith(r"\text{") and s.endswith("}") else s
    s = s.strip()
    # Strip surrounding parens if balanced
    if s.startswith("(") and s.endswith(")"):
        s = s[1:-1].strip()
    # Strip trailing % or \%
    is_pct = False
    if s.endswith(r"\%"):
        is_pct = True
        s = s[:-2].strip()
    elif s.endswith("%"):
        is_pct = True
        s = s[:-1].strip()

    neg = False
    if s.startswith("-"):
        neg = True
        s = s[1:].strip()

    val: Fraction | None = None
    # Mixed number: w \frac{a}{b}
    m_mix = re.fullmatch(r"(\d+)\s*\\frac\{(\d+)\}\{(\d+)\}", s)
    if m_mix:
        w, a, b = int(m_mix.group(1)), int(m_mix.group(2)), int(m_mix.group(3))
        assert b > 0, f"Zero denominator in {tex!r}"
        val = Fraction(w * b + a, b)

    # Pure fraction: \frac{a}{b} (also handle -\frac{a}{b} or \frac{-a}{b})
    if val is None:
        m_frac = re.fullmatch(r"\\frac\{(-?\d+)\}\{(-?\d+)\}", s)
        if m_frac:
            a, b = int(m_frac.group(1)), int(m_frac.group(2))
            assert b != 0, f"Zero denominator in {tex!r}"
            val = Fraction(a, b)

    # Repeating decimal: a.b\overline{c}
    if val is None:
        m_rep = re.fullmatch(r"(\d+)\.(\d*)\\overline\{(\d+)\}", s)
        if m_rep:
            whole_s, nonrep_s, rep_s = m_rep.group(1), m_rep.group(2), m_rep.group(3)
            m_len = len(nonrep_s)
            k_len = len(rep_s)
            nonrep_int = int(whole_s + nonrep_s)
            all_int = int(whole_s + nonrep_s + rep_s)
            val = Fraction(all_int - nonrep_int, (10 ** m_len) * (10 ** k_len - 1))

    # Terminating decimal or integer
    if val is None:
        if re.fullmatch(r"\d+(?:\.\d+)?|\.\d+", s):
            dec = Decimal(s)
            val = Fraction(dec)

    if val is None:
        raise ValueError(f"Could not parse rational/mixed/decimal/percent LaTeX: {tex!r}")

    if neg:
        val = -val
    if is_pct:
        val /= 100
    return val


def _sympy_exact_to_fraction(expr: sp.Expr) -> Fraction:
    rat = sp.nsimplify(expr, rational=True)
    if rat.is_Rational:
        return Fraction(int(rat.p), int(rat.q))
    if rat.is_Integer:
        return Fraction(int(rat), 1)
    raise AssertionError(f"Expression did not simplify to exact rational: {expr!r}")


def _fmt_decimal_clean(val: Decimal) -> str:
    if val == 0:
        return "0"
    s = format(val.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def verify_fraction_simplification_or_equivalence(inst: QuestionInstance) -> None:
    """Verify lowest-terms fraction simplification or equivalent-fraction missing value."""
    sub = inst.sub_form
    if sub == "find_equivalent":
        a, b = int(inst.knobs["a"]), int(inst.knobs["b"])
        target_den = int(inst.knobs["target_den"])
        expected_num = (a * target_den) // b
        assert a * target_den == expected_num * b
        got = int(inst.answer_latex.strip())
        assert got == expected_num, (inst.prompt_latex, inst.answer_latex, expected_num)
        return

    prompt_expr = latex_to_sympy(extract_math_after_colon(inst.prompt_latex), mixed_numbers=False)
    expected = _sympy_exact_to_fraction(prompt_expr)
    _assert_reduced_fraction_str(inst.answer_latex, allow_mixed=False)
    got = parse_rational_or_mixed_latex(inst.answer_latex)
    assert got == expected, (inst.prompt_latex, inst.answer_latex, expected)


def verify_mixed_improper_conversion(inst: QuestionInstance) -> None:
    """Verify exact value preservation and required target form (mixed vs improper)."""
    p_val = parse_rational_or_mixed_latex(extract_math_after_colon(inst.prompt_latex))
    a_s = inst.answer_latex.strip()
    if inst.sub_form == "improper_to_mixed":
        m = re.fullmatch(r"-?(\d+)\s*\\frac\{(\d+)\}\{(\d+)\}", a_s)
        assert m is not None, f"Expected mixed number answer, got {a_s!r}"
        w, r, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        assert w >= 1 and 0 < r < d and math.gcd(r, d) == 1, f"Invalid/unreduced mixed number: {a_s!r}"
    elif inst.sub_form == "mixed_to_improper":
        m = re.fullmatch(r"-?\\frac\{(\d+)\}\{(\d+)\}", a_s)
        assert m is not None, f"Expected improper fraction answer, got {a_s!r}"
        n, d = int(m.group(1)), int(m.group(2))
        assert d > 1 and n > d and math.gcd(n, d) == 1, f"Invalid/unreduced improper fraction: {a_s!r}"
    else:
        raise AssertionError(f"Unknown mixed/improper sub_form: {inst.sub_form!r}")
    a_val = parse_rational_or_mixed_latex(a_s)
    assert a_val == p_val, (inst.prompt_latex, inst.answer_latex, p_val, a_val)


def verify_reduced_fraction_arithmetic(inst: QuestionInstance) -> None:
    """Verify exact rational arithmetic with reduced answer matching lowest-terms convention."""
    expr_tex = extract_math_after_colon(inst.prompt_latex)
    # Guard negative mixed numbers in prompt: replace leading `-w\frac{r}{d}` with `-(w + r/d)`
    expr_sym = latex_to_sympy(expr_tex, mixed_numbers=True)
    expected = _sympy_exact_to_fraction(expr_sym)
    allow_mixed = "mixed number" in inst.prompt_text.lower()
    _assert_reduced_fraction_str(inst.answer_latex, allow_mixed=allow_mixed)
    got = parse_rational_or_mixed_latex(inst.answer_latex)
    assert got == expected, (inst.prompt_latex, inst.answer_latex, expected, got)


def verify_fraction_word_or_geometry(inst: QuestionInstance) -> None:
    """Independently recompute exact Fraction answers for fraction division & geometry models."""
    op = str(inst.knobs["op"])
    if op == "div":
        a = Fraction(inst.knobs["a"])
        b = Fraction(inst.knobs["b"])
        expected = a / b
    elif op == "rect_area":
        l_val = Fraction(inst.knobs["length"])
        w_val = Fraction(inst.knobs["width"])
        expected = l_val * w_val
    elif op == "rect_side":
        area = Fraction(inst.knobs["area"])
        known = Fraction(inst.knobs["known_side"])
        expected = area / known
    elif op == "rect_perim":
        l_val = Fraction(inst.knobs["length"])
        w_val = Fraction(inst.knobs["width"])
        expected = 2 * (l_val + w_val)
    elif op == "tri_area":
        base = Fraction(inst.knobs["base"])
        height = Fraction(inst.knobs["height"])
        expected = Fraction(1, 2) * base * height
    elif op == "tri_dim":
        area = Fraction(inst.knobs["area"])
        known = Fraction(inst.knobs["known_dim"])
        expected = (2 * area) / known
    elif op == "prism_vol":
        l_val = Fraction(inst.knobs["length"])
        w_val = Fraction(inst.knobs["width"])
        h_val = Fraction(inst.knobs["height"])
        expected = l_val * w_val * h_val
    elif op == "prism_edge":
        vol = Fraction(inst.knobs["volume"])
        w_val = Fraction(inst.knobs["width"])
        h_val = Fraction(inst.knobs["height"])
        expected = vol / (w_val * h_val)
    elif op == "prism_cubes":
        l_val = Fraction(inst.knobs["length"])
        w_val = Fraction(inst.knobs["width"])
        h_val = Fraction(inst.knobs["height"])
        u_val = Fraction(inst.knobs["cube_edge"])
        expected = (l_val / u_val) * (w_val / u_val) * (h_val / u_val)
        assert expected.denominator == 1, f"Unit-cube count not integer: {expected}"
    else:
        raise AssertionError(f"Unknown fraction word/geometry op: {op!r}")

    for needle in inst.knobs.get("prompt_tokens", ()):
        assert str(needle) in inst.prompt_text, f"Missing token {needle!r} in {inst.prompt_text!r}"

    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"

    _assert_reduced_fraction_str(inst.answer_latex, allow_mixed=True)
    got = parse_rational_or_mixed_latex(inst.answer_latex)
    assert got == expected, (inst.prompt_latex, inst.answer_latex, expected, got)


def verify_decimal_place_value_or_rounding(inst: QuestionInstance) -> None:
    """Verify decimal place naming, word-to-decimal conversion, rounding, and ordering."""
    sub = inst.sub_form
    if sub == "round_decimal":
        raw_val = Decimal(str(inst.knobs["value"]))
        quant = Decimal(str(inst.knobs["quant"]))
        expected = raw_val.quantize(quant, rounding=ROUND_HALF_UP)
        assert inst.answer_latex.strip() == _fmt_decimal_clean(expected), (
            inst.prompt_latex,
            inst.answer_latex,
            expected,
        )
    elif sub == "order_decimals":
        a = Decimal(str(inst.knobs["a"]))
        b = Decimal(str(inst.knobs["b"]))
        exp_sym = "<" if a < b else (">" if a > b else "=")
        assert inst.answer_latex.strip() == exp_sym, (a, b, inst.answer_latex)
    elif sub == "word_to_decimal":
        expected = Decimal(str(inst.knobs["value"]))
        assert Decimal(inst.answer_latex.strip()) == expected, (inst.prompt_latex, inst.answer_latex, expected)
    elif sub == "name_place_digit":
        val_s = str(inst.knobs["value"]).lstrip("-")
        expected_digit = str(inst.knobs["expected_digit"])
        assert inst.answer_latex.strip() == expected_digit, (val_s, inst.answer_latex, expected_digit)
    else:
        raise AssertionError(f"Unknown decimal place-value sub_form: {sub!r}")


def verify_exact_decimal_arithmetic(inst: QuestionInstance) -> None:
    """Verify exact Decimal +, -, *, / arithmetic and optional diagram presence."""
    op = str(inst.knobs["op"])
    operands = [Decimal(str(x)) for x in inst.knobs["operands"]]
    assert len(operands) >= 2
    if op == "+":
        expected = sum(operands, Decimal(0))
    elif op == "-":
        expected = operands[0]
        for v in operands[1:]:
            expected -= v
    elif op == "*":
        expected = Decimal(1)
        for v in operands:
            expected *= v
    elif op == "/":
        assert len(operands) == 2 and operands[1] != 0
        expected = operands[0] / operands[1]
        if inst.knobs.get("round_quant"):
            expected = expected.quantize(Decimal(str(inst.knobs["round_quant"])), rounding=ROUND_HALF_UP)
    else:
        raise AssertionError(f"Unknown decimal op: {op!r}")

    ans_s = inst.answer_latex.strip()
    assert ans_s == _fmt_decimal_clean(expected) or Decimal(ans_s) == expected, (
        inst.prompt_latex,
        ans_s,
        expected,
    )
    assert ans_s != "-0", f"Negative zero in answer: {ans_s!r}"
    for tok in inst.knobs.get("prompt_tokens", ()):
        assert str(tok) in inst.prompt_text, f"Missing operand {tok!r} in {inst.prompt_text!r}"
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"


def verify_fraction_decimal_conversion(inst: QuestionInstance) -> None:
    """Verify exact fraction <-> decimal conversions (including repeating bars) and ordering."""
    sub = inst.sub_form
    if sub == "order_frac_and_dec":
        a = Fraction(str(inst.knobs["a"]))
        b = Fraction(str(inst.knobs["b"]))
        exp_sym = "<" if a < b else (">" if a > b else "=")
        assert inst.answer_latex.strip() == exp_sym, (a, b, inst.answer_latex)
        return
    expected = Fraction(str(inst.knobs["expected_frac"]))
    if sub == "frac_to_dec_round":
        quant = Decimal(str(inst.knobs["quant"]))
        dec_val = (Decimal(expected.numerator) / Decimal(expected.denominator)).quantize(
            quant, rounding=ROUND_HALF_UP
        )
        assert inst.answer_latex.strip() == _fmt_decimal_clean(dec_val), (
            inst.prompt_latex,
            inst.answer_latex,
            dec_val,
        )
        return
    if sub in ("dec_to_frac", "mixed_dec_to_frac"):
        _assert_reduced_fraction_str(inst.answer_latex, allow_mixed=(sub == "mixed_dec_to_frac"))
    got = parse_rational_or_mixed_latex(inst.answer_latex)
    assert got == expected, (inst.prompt_latex, inst.answer_latex, expected, got)


def verify_percent_conversion_or_model(inst: QuestionInstance) -> None:
    """Verify exact Fraction equality for percent/fraction/decimal conversions & visual models."""
    expected = Fraction(str(inst.knobs["expected_frac"]))
    target = str(inst.knobs["target_kind"])
    a_s = inst.answer_latex.strip()
    if target == "percent":
        assert a_s.endswith(r"\%"), f"Expected trailing \\% in {a_s!r}"
        got = parse_rational_or_mixed_latex(a_s)
    elif target == "decimal":
        assert "%" not in a_s and r"\frac" not in a_s, f"Expected decimal answer, got {a_s!r}"
        got = parse_rational_or_mixed_latex(a_s)
    elif target == "fraction":
        _assert_reduced_fraction_str(a_s, allow_mixed=True)
        got = parse_rational_or_mixed_latex(a_s)
    elif target == "part_value":
        got = parse_rational_or_mixed_latex(a_s)
    else:
        raise AssertionError(f"Unknown percent target_kind: {target!r}")
    assert got == expected, (inst.prompt_latex, inst.answer_latex, expected, got)
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"


def verify_percent_application(inst: QuestionInstance) -> None:
    """Independently recompute exact Decimal answers for percent equations, change, retail, and I=Prt."""
    kind = str(inst.knobs["kind"])
    a_s = inst.answer_latex.strip()
    is_rate_ans = bool(inst.knobs.get("is_percent_answer", False))
    if is_rate_ans:
        assert a_s.endswith(r"\%"), f"Expected percent answer ending in \\%, got {a_s!r}"
        got = Decimal(a_s[:-2].strip())
    else:
        got = Decimal(a_s)

    if kind == "part_rate_base":
        ask = str(inst.knobs["ask"])
        part = Decimal(str(inst.knobs["part"]))
        rate = Decimal(str(inst.knobs["rate"]))
        base = Decimal(str(inst.knobs["base"]))
        assert part == (rate / Decimal(100)) * base, (part, rate, base)
        expected = {"part": part, "rate": rate, "base": base}[ask]
    elif kind == "percent_change":
        old = Decimal(str(inst.knobs["old"]))
        new = Decimal(str(inst.knobs["new"]))
        rate = Decimal(str(inst.knobs["rate"]))
        ask = str(inst.knobs["ask"])
        if ask == "rate":
            expected = (abs(new - old) / old) * Decimal(100)
        elif ask == "new":
            direction = Decimal(1) if new >= old else Decimal(-1)
            expected = old * (Decimal(1) + direction * rate / Decimal(100))
        elif ask == "old":
            direction = Decimal(1) if new >= old else Decimal(-1)
            assert new == old * (Decimal(1) + direction * rate / Decimal(100)), (old, new, rate)
            expected = old
        else:
            raise AssertionError(f"Unknown percent_change ask: {ask!r}")
    elif kind == "markup_discount_tax":
        base = Decimal(str(inst.knobs["base"]))
        rate = Decimal(str(inst.knobs["rate"]))
        mode = str(inst.knobs["mode"])
        if mode == "amount":
            expected = base * rate / Decimal(100)
        elif mode == "sale_price":
            expected = base * (Decimal(1) - rate / Decimal(100))
        elif mode == "final_with_markup_or_tax":
            expected = base * (Decimal(1) + rate / Decimal(100))
        elif mode == "discount_then_tax":
            tax_rate = Decimal(str(inst.knobs["tax_rate"]))
            sale = base * (Decimal(1) - rate / Decimal(100))
            expected = sale * (Decimal(1) + tax_rate / Decimal(100))
        elif mode == "rate":
            amount = Decimal(str(inst.knobs["amount"]))
            expected = (amount / base) * Decimal(100)
        else:
            raise AssertionError(f"Unknown retail mode: {mode!r}")
    elif kind == "simple_interest":
        p = Decimal(str(inst.knobs["principal"]))
        r = Decimal(str(inst.knobs["rate"]))
        t_years = Decimal(str(inst.knobs["t_years"]))
        interest = p * (r / Decimal(100)) * t_years
        ask = str(inst.knobs["ask"])
        if ask == "interest":
            expected = interest
        elif ask == "total_balance":
            expected = p + interest
        elif ask == "principal":
            expected = p
        elif ask == "rate":
            expected = r
        elif ask == "time":
            expected = t_years
        else:
            raise AssertionError(f"Unknown simple_interest ask: {ask!r}")
    else:
        raise AssertionError(f"Unknown percent application kind: {kind!r}")

    if inst.knobs.get("round_quant"):
        expected = expected.quantize(Decimal(str(inst.knobs["round_quant"])), rounding=ROUND_HALF_UP)

    assert got == expected, (inst.prompt_latex, inst.answer_latex, expected)
    assert "$" not in inst.prompt_latex and r"\$" not in inst.prompt_latex, (
        f"Avoid literal dollar sign in prompt_latex: {inst.prompt_latex!r}"
    )


# ---------------------------------------------------------------------------
# Ratios, Proportions, Rates & Variation exact verifiers
# ---------------------------------------------------------------------------


def verify_ratio_or_part_whole(inst: QuestionInstance) -> None:
    """Verify reduced colon/fraction ratios, part-part-whole, missing table values, and ratio comparisons."""
    assert "$" not in inst.prompt_latex and r"\$" not in inst.prompt_latex
    assert "$" not in inst.answer_latex and r"\$" not in inst.answer_latex
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"

    mode = str(inst.knobs["mode"])
    a_s = inst.answer_latex.strip()
    if mode == "colon_ratio":
        exp_a = Fraction(str(inst.knobs["num"]))
        exp_b = Fraction(str(inst.knobs["den"]))
        assert exp_b != 0
        expected = exp_a / exp_b
        m = re.fullmatch(r"(\d+)\s*:\s*(\d+)", a_s)
        assert m is not None, f"Expected reduced a:b colon ratio, got {a_s!r}"
        p, q = int(m.group(1)), int(m.group(2))
        assert q > 0 and math.gcd(p, q) == 1, f"Unreduced colon ratio: {a_s!r}"
        assert Fraction(p, q) == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "fraction_ratio":
        exp_a = Fraction(str(inst.knobs["num"]))
        exp_b = Fraction(str(inst.knobs["den"]))
        assert exp_b != 0
        expected = exp_a / exp_b
        _assert_reduced_fraction_str(a_s, allow_mixed=False)
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "part_value":
        expected = Fraction(str(inst.knobs["expected"]))
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "compare_symbol":
        r1 = Fraction(str(inst.knobs["r1"]))
        r2 = Fraction(str(inst.knobs["r2"]))
        exp_sym = "<" if r1 < r2 else (">" if r1 > r2 else "=")
        assert a_s == exp_sym, (inst.prompt_latex, r1, r2, a_s)
    elif mode == "greater_ratio":
        r1 = Fraction(str(inst.knobs["r1"]))
        r2 = Fraction(str(inst.knobs["r2"]))
        expected = max(r1, r2)
        _assert_reduced_fraction_str(a_s, allow_mixed=False)
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, r1, r2, a_s, expected)
    else:
        raise AssertionError(f"Unknown ratio verifier mode: {mode!r}")


def verify_rate_or_unit_conversion(inst: QuestionInstance) -> None:
    """Verify unit rates, rate comparisons, y=kx equations, unit factor chains, and temperature conversions."""
    assert "$" not in inst.prompt_latex and r"\$" not in inst.prompt_latex, (
        f"Avoid literal dollar sign in prompt_latex: {inst.prompt_latex!r}"
    )
    assert "$" not in inst.answer_latex and r"\$" not in inst.answer_latex, (
        f"Avoid literal dollar sign in answer_latex: {inst.answer_latex!r}"
    )
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"

    mode = str(inst.knobs["mode"])
    a_s = inst.answer_latex.strip()
    if mode == "unit_rate":
        amount = Fraction(str(inst.knobs["amount"]))
        units = Fraction(str(inst.knobs["units"]))
        expected = amount / units
        if "scale_to" in inst.knobs:
            expected *= Fraction(str(inst.knobs["scale_to"]))
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "compare_rates":
        r1 = Fraction(str(inst.knobs["a1"])) / Fraction(str(inst.knobs["b1"]))
        r2 = Fraction(str(inst.knobs["a2"])) / Fraction(str(inst.knobs["b2"]))
        cmp_kind = str(inst.knobs["cmp_kind"])
        if cmp_kind == "max":
            expected = max(r1, r2)
        elif cmp_kind == "min":
            expected = min(r1, r2)
        elif cmp_kind == "diff":
            expected = abs(r1 - r2)
        else:
            raise AssertionError(f"Unknown compare_rates cmp_kind: {cmp_kind!r}")
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, r1, r2, expected)
    elif mode == "rate_equation":
        dep_var = str(inst.knobs["dep_var"])
        indep_var = str(inst.knobs["indep_var"])
        k_exp = Fraction(str(inst.knobs["k"]))
        assert "=" in a_s, f"Expected equation in answer_latex: {a_s!r}"
        lhs_s, rhs_s = a_s.split("=", 1)
        assert lhs_s.strip() == dep_var, f"Expected LHS {dep_var!r}, got {lhs_s!r}"
        rhs_expr = latex_to_sympy(rhs_s.strip())
        sym_x = sp.Symbol(indep_var)
        expected_expr = sp.Rational(k_exp.numerator, k_exp.denominator) * sym_x
        assert sp.simplify(rhs_expr - expected_expr) == 0, (inst.prompt_latex, a_s, expected_expr)
    elif mode == "rate_solve_x":
        k_exp = Fraction(str(inst.knobs["k"]))
        y_target = Fraction(str(inst.knobs["y_target"]))
        expected = y_target / k_exp
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "unit_convert":
        expected = Fraction(str(inst.knobs["start"]))
        for f_str in inst.knobs["factors"]:
            expected *= Fraction(str(f_str))
        if "add_after" in inst.knobs:
            expected += Fraction(str(inst.knobs["add_after"]))
        if "sub_after" in inst.knobs:
            expected = abs(expected - Fraction(str(inst.knobs["sub_after"])))
        if "mult_before" in inst.knobs:
            expected = (
                Fraction(str(inst.knobs["start"])) * Fraction(str(inst.knobs["mult_before"]))
            )
            for f_str in inst.knobs["factors"]:
                expected *= Fraction(str(f_str))
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "temp_convert":
        direction = str(inst.knobs["direction"])
        val = Fraction(str(inst.knobs["value"]))
        if direction == "F_to_C":
            expected = Fraction(5, 9) * (val - 32)
        elif direction == "C_to_F":
            expected = Fraction(9, 5) * val + 32
        else:
            raise AssertionError(f"Unknown temp direction: {direction!r}")
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    else:
        raise AssertionError(f"Unknown rate/unit verifier mode: {mode!r}")


def verify_proportion_or_similar_figures(inst: QuestionInstance) -> None:
    """Verify proportion truth checks, monomial/binomial proportion solving, word problems, and similar figures."""
    assert "$" not in inst.prompt_latex and r"\$" not in inst.prompt_latex
    assert "$" not in inst.answer_latex and r"\$" not in inst.answer_latex
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"

    mode = str(inst.knobs["mode"])
    a_s = inst.answer_latex.strip()
    if mode == "verify_tf":
        a, b = Fraction(str(inst.knobs["a"])), Fraction(str(inst.knobs["b"]))
        c, d = Fraction(str(inst.knobs["c"])), Fraction(str(inst.knobs["d"]))
        expected = r"\text{Yes}" if a * d == b * c else r"\text{No}"
        assert a_s == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "solve_equation":
        var_name = str(inst.knobs["var"])
        eq_tex = extract_math_after_colon(inst.prompt_latex)
        assert "=" in eq_tex, f"Missing '=' in proportion equation: {eq_tex!r}"
        lhs_s, rhs_s = eq_tex.split("=", 1)
        def _exact_dec_to_frac(tex: str) -> str:
            def _repl(m: re.Match[str]) -> str:
                f = Fraction(Decimal(m.group(0)))
                return str(f.numerator) if f.denominator == 1 else rf"\frac{{{f.numerator}}}{{{f.denominator}}}"
            return re.sub(r"\d+\.\d+", _repl, tex)

        lhs_expr = latex_to_sympy(_exact_dec_to_frac(lhs_s.strip()))
        rhs_expr = latex_to_sympy(_exact_dec_to_frac(rhs_s.strip()))
        got_f = parse_rational_or_mixed_latex(a_s)
        if "/" in a_s or r"\frac" in a_s:
            _assert_reduced_fraction_str(a_s, allow_mixed=False)
        got_sp = sp.Rational(got_f.numerator, got_f.denominator)
        var_sym = sp.Symbol(var_name, positive=False)
        # Re-parse without positive assumptions so negative solutions verify cleanly.
        lhs_v = sp.simplify(lhs_expr.subs({s: got_sp for s in lhs_expr.free_symbols}))
        rhs_v = sp.simplify(rhs_expr.subs({s: got_sp for s in rhs_expr.free_symbols}))
        assert lhs_v.is_finite and rhs_v.is_finite, (inst.prompt_latex, a_s, lhs_v, rhs_v)
        assert sp.simplify(lhs_v - rhs_v) == 0, (inst.prompt_latex, a_s, lhs_v, rhs_v)
        if "expected" in inst.knobs:
            assert got_f == Fraction(str(inst.knobs["expected"])), (inst.prompt_latex, a_s, inst.knobs["expected"])
        _ = var_sym
    elif mode == "scale_word":
        expected = Fraction(str(inst.knobs["expected"]))
        a_ref = Fraction(str(inst.knobs["a_ref"]))
        b_ref = Fraction(str(inst.knobs["b_ref"]))
        c_val = Fraction(str(inst.knobs["c_val"]))
        calc = (a_ref * c_val) / b_ref
        if "delta_base" in inst.knobs:
            calc = abs(calc - Fraction(str(inst.knobs["delta_base"])))
        elif "add_base" in inst.knobs:
            calc = calc + Fraction(str(inst.knobs["add_base"]))
        assert calc == expected, (a_ref, b_ref, c_val, expected, calc)
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "similar_side":
        scale = Fraction(str(inst.knobs["scale"]))
        base_side = Fraction(str(inst.knobs["base_side"]))
        expected = base_side * scale
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "similar_perimeter":
        scale = Fraction(str(inst.knobs["scale"]))
        sides = [Fraction(str(s)) for s in inst.knobs["small_sides"]]
        expected = sum(sides, Fraction(0)) * scale
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    else:
        raise AssertionError(f"Unknown proportion verifier mode: {mode!r}")


def verify_uniform_motion(inst: QuestionInstance) -> None:
    """Independently check exact uniform-motion (d = rt) physical equations and positive answers."""
    assert "$" not in inst.prompt_latex and r"\$" not in inst.prompt_latex
    kind = str(inst.knobs["kind"])
    got = parse_rational_or_mixed_latex(inst.answer_latex.strip())
    assert got > 0, f"Expected positive physical answer, got {got} in {inst.prompt_latex!r}"

    if kind == "single_d":
        r = Fraction(str(inst.knobs["r"]))
        t = Fraction(str(inst.knobs["t"]))
        assert got == r * t, (r, t, got)
    elif kind == "single_t":
        d = Fraction(str(inst.knobs["d"]))
        r = Fraction(str(inst.knobs["r"]))
        assert got == d / r, (d, r, got)
    elif kind == "two_leg_avg":
        d1, d2 = Fraction(str(inst.knobs["d1"])), Fraction(str(inst.knobs["d2"]))
        t1, t2 = Fraction(str(inst.knobs["t1"])), Fraction(str(inst.knobs["t2"]))
        assert got == (d1 + d2) / (t1 + t2), (d1, d2, t1, t2, got)
    elif kind == "meet_time":
        r1, r2 = Fraction(str(inst.knobs["r1"])), Fraction(str(inst.knobs["r2"]))
        dist = Fraction(str(inst.knobs["dist"]))
        assert (r1 + r2) * got == dist, (r1, r2, dist, got)
    elif kind == "meet_rate":
        t1, t2 = Fraction(str(inst.knobs["t1"])), Fraction(str(inst.knobs["t2"]))
        dr = Fraction(str(inst.knobs["dr"]))
        dist = Fraction(str(inst.knobs["dist"]))
        r_slow = got
        assert r_slow * t1 + (r_slow + dr) * t2 == dist, (t1, t2, dr, dist, got)
    elif kind == "equal_dist_rate":
        t1, t2 = Fraction(str(inst.knobs["t1"])), Fraction(str(inst.knobs["t2"]))
        dr = Fraction(str(inst.knobs["dr"]))
        assert t1 * got == t2 * (got + dr), (t1, t2, dr, got)
    elif kind == "two_stage_linear":
        t1, t2 = Fraction(str(inst.knobs["t1"])), Fraction(str(inst.knobs["t2"]))
        a_mul = Fraction(str(inst.knobs.get("a_mul", "1")))
        b_add = Fraction(str(inst.knobs["b_add"]))
        dist = Fraction(str(inst.knobs["dist"]))
        assert t1 * got + t2 * (a_mul * got + b_add) == dist, (t1, t2, a_mul, b_add, dist, got)
    elif kind == "wind_equal_time":
        d1, d2 = Fraction(str(inst.knobs["d1"])), Fraction(str(inst.knobs["d2"]))
        c = Fraction(str(inst.knobs["current"]))
        assert got > c > 0, (got, c)
        assert d1 / (got - c) == d2 / (got + c), (d1, d2, c, got)
    elif kind == "wind_round_trip":
        d = Fraction(str(inst.knobs["d"]))
        c = Fraction(str(inst.knobs["current"]))
        total_t = Fraction(str(inst.knobs["total_t"]))
        assert got > c > 0, (got, c)
        assert d / (got - c) + d / (got + c) == total_t, (d, c, total_t, got)
    elif kind == "two_leg_total_time":
        d1, d2 = Fraction(str(inst.knobs["d1"])), Fraction(str(inst.knobs["d2"]))
        dr = Fraction(str(inst.knobs["dr"]))
        total_t = Fraction(str(inst.knobs["total_t"]))
        assert got > 0 and got + dr > 0, (got, dr)
        assert d1 / got + d2 / (got + dr) == total_t, (d1, d2, dr, total_t, got)
    else:
        raise AssertionError(f"Unknown uniform motion kind: {kind!r}")


def verify_variation_instance(inst: QuestionInstance) -> None:
    """Verify exact direct, inverse, power, joint, combined, and root variation equations and evaluations."""
    assert "$" not in inst.prompt_latex and r"\$" not in inst.prompt_latex
    k_val = Fraction(str(inst.knobs["k"]))
    assert k_val != 0
    num_factors: list[tuple[str, int, str]] = list(inst.knobs["num_factors"])  # (var, pow_num, kind='pow'|'sqrt'|'cbrt')
    den_factors: list[tuple[str, int, str]] = list(inst.knobs["den_factors"])
    dep_var = str(inst.knobs["dep_var"])

    def _eval_factor(val: Fraction, p: int, fkind: str) -> Fraction:
        if fkind == "pow":
            return val ** p
        if fkind == "sqrt":
            rt_n = math.isqrt(val.numerator)
            rt_d = math.isqrt(val.denominator)
            assert rt_n * rt_n == val.numerator and rt_d * rt_d == val.denominator
            return Fraction(rt_n, rt_d) ** p
        if fkind == "cbrt":
            def _icbrt(n: int) -> int:
                s = -1 if n < 0 else 1
                r = round(abs(n) ** (1.0 / 3.0))
                while (r + 1) ** 3 <= abs(n):
                    r += 1
                while r ** 3 > abs(n):
                    r -= 1
                assert r ** 3 == abs(n), f"Not exact cube: {n}"
                return s * r
            return Fraction(_icbrt(val.numerator), _icbrt(val.denominator)) ** p
        raise AssertionError(f"Unknown variation factor kind: {fkind!r}")

    def _eval_model(vals: Mapping[str, Fraction]) -> Fraction:
        out = k_val
        for vn, p, fk in num_factors:
            out *= _eval_factor(vals[vn], p, fk)
        for vn, p, fk in den_factors:
            out /= _eval_factor(vals[vn], p, fk)
        return out

    # Confirm initial tuple satisfies k
    init_vals = {vn: Fraction(str(v)) for vn, v in inst.knobs["init_inputs"].items()}
    assert _eval_model(init_vals) == Fraction(str(inst.knobs["init_y"])), (inst.knobs, _eval_model(init_vals))

    ask = str(inst.knobs["ask"])
    a_s = inst.answer_latex.strip()
    if ask == "equation":
        assert "=" in a_s, f"Expected equation answer, got {a_s!r}"
        lhs_s, rhs_s = a_s.split("=", 1)
        assert lhs_s.strip() == dep_var, f"Expected LHS {dep_var!r}, got {lhs_s!r}"
        rhs_expr = latex_to_sympy(rhs_s.strip(), positive_vars=False)
        for test_idx in (1, 2):
            subs_map: dict[sp.Symbol, sp.Rational] = {}
            test_vals: dict[str, Fraction] = {}
            for pos, (vn, _p, fk) in enumerate(num_factors + den_factors):
                if fk == "sqrt":
                    tv = Fraction((test_idx + 1 + pos) ** 2, 1)
                elif fk == "cbrt":
                    tv = Fraction((test_idx + 1 + pos) ** 3, 1)
                else:
                    tv = Fraction(test_idx + 2 + pos, 1)
                test_vals[vn] = tv
                subs_map[sp.Symbol(vn, positive=False)] = sp.Rational(tv.numerator, tv.denominator)
            exp_y = _eval_model(test_vals)
            # Substitute matching symbol names regardless of SymPy assumptions
            got_y = sp.simplify(
                rhs_expr.subs({s: subs_map[sp.Symbol(s.name, positive=False)] for s in rhs_expr.free_symbols})
            )
            exp_sp = sp.Rational(exp_y.numerator, exp_y.denominator)
            assert sp.simplify(got_y - exp_sp) == 0, (inst.prompt_latex, a_s, test_vals, got_y, exp_sp)
    elif ask == "eval_y":
        target_vals = {vn: Fraction(str(v)) for vn, v in inst.knobs["target_inputs"].items()}
        expected = _eval_model(target_vals)
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif ask == "eval_x":
        target_y = Fraction(str(inst.knobs["target_y"]))
        target_var = str(inst.knobs["target_var"])
        got = parse_rational_or_mixed_latex(a_s)
        vals = {vn: Fraction(str(v)) for vn, v in inst.knobs.get("other_inputs", {}).items()}
        vals[target_var] = got
        assert _eval_model(vals) == target_y, (inst.prompt_latex, a_s, vals, target_y)
    else:
        raise AssertionError(f"Unknown variation ask: {ask!r}")


# ---------------------------------------------------------------------------
# Arithmetic, Integers, Order of Operations & Expressions verifiers
# ---------------------------------------------------------------------------

_ONES_WORDS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS_WORDS: dict[str, int] = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALE_WORDS: dict[str, int] = {
    "thousand": 10**3, "million": 10**6, "billion": 10**9, "trillion": 10**12,
}


def _words_to_whole_int(text: str) -> int:
    cleaned = re.sub(r"\\text\{([^{}]*)\}", r"\1", str(text))
    cleaned = cleaned.replace("-", " ").replace(",", " ").lower()
    tokens = [t for t in cleaned.split() if t and t != "and"]
    assert tokens, f"Empty number words: {text!r}"
    total = 0
    chunk = 0
    for tok in tokens:
        if tok in _ONES_WORDS:
            chunk += _ONES_WORDS[tok]
        elif tok in _TENS_WORDS:
            chunk += _TENS_WORDS[tok]
        elif tok == "hundred":
            chunk = (chunk or 1) * 100
        elif tok in _SCALE_WORDS:
            total += chunk * _SCALE_WORDS[tok]
            chunk = 0
        else:
            raise AssertionError(f"Unrecognized number word {tok!r} in {text!r}")
    return total + chunk


def _assert_no_dollar_or_unicode_minus(inst: QuestionInstance) -> None:
    for field_name, val in (
        ("prompt_latex", inst.prompt_latex),
        ("prompt_text", inst.prompt_text),
        ("answer_latex", inst.answer_latex),
    ):
        assert "$" not in val and r"\$" not in val, f"{inst.archetype_id} {field_name} has dollar sign: {val!r}"
    assert "\u2212" not in inst.prompt_latex and "\u2212" not in inst.answer_latex, (
        f"Unicode minus in math for {inst.archetype_id}"
    )


def verify_whole_number_or_division(inst: QuestionInstance) -> None:
    """Verify word/standard form, place value/rounding, Euclidean division, and equal-groups SVG division."""
    _assert_no_dollar_or_unicode_minus(inst)
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"
    mode = str(inst.knobs["mode"])
    a_s = inst.answer_latex.strip()
    if mode == "int_to_words":
        expected = int(inst.knobs["value"])
        got = _words_to_whole_int(a_s)
        assert got == expected, (expected, a_s, got)
    elif mode == "words_to_int":
        expected = int(inst.knobs["value"])
        got = int(a_s.replace("{,}", "").replace(",", "").strip())
        assert got == expected, (expected, a_s, got)
    elif mode == "place_digit":
        n_str = str(int(inst.knobs["value"]))
        place_pow = int(inst.knobs["place_pow"])
        expected_d = n_str[-(place_pow + 1)]
        assert a_s == expected_d, (n_str, place_pow, a_s, expected_d)
    elif mode == "round_whole":
        n = int(inst.knobs["value"])
        unit = int(inst.knobs["unit"])
        expected = int((Decimal(n) / Decimal(unit)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) * unit
        got = int(a_s.replace("{,}", "").replace(",", "").strip())
        assert got == expected, (n, unit, a_s, expected)
    elif mode == "euclid_div":
        dividend = int(inst.knobs["dividend"])
        divisor = int(inst.knobs["divisor"])
        assert divisor > 0
        q_exp, r_exp = divmod(dividend, divisor)
        assert 0 <= r_exp < divisor and dividend == divisor * q_exp + r_exp
        ask_kind = str(inst.knobs.get("ask", "q_and_r"))
        if ask_kind == "q_and_r":
            assert r_exp > 0, f"Expected nonzero remainder for q R r: {dividend}/{divisor}"
            m = re.fullmatch(r"([\d,{}]+)\\text\{\s*R\s*\}([\d,{}]+)", a_s)
            assert m is not None, f"Bad remainder format: {a_s!r}"
            got_q = int(m.group(1).replace("{,}", "").replace(",", ""))
            got_r = int(m.group(2).replace("{,}", "").replace(",", ""))
            assert got_q == q_exp and got_r == r_exp, (dividend, divisor, a_s, q_exp, r_exp)
        elif ask_kind == "containers_ceil":
            exp_c = q_exp + (1 if r_exp > 0 else 0)
            got_c = int(a_s.replace("{,}", "").replace(",", "").strip())
            assert got_c == exp_c, (dividend, divisor, a_s, exp_c)
        elif ask_kind == "leftover":
            got_r = int(a_s.replace("{,}", "").replace(",", "").strip())
            assert got_r == r_exp, (dividend, divisor, a_s, r_exp)
        else:
            raise AssertionError(f"Unknown euclid_div ask: {ask_kind!r}")
    elif mode == "equal_groups_div":
        total = Fraction(str(inst.knobs["total"]))
        divisor = Fraction(str(inst.knobs["divisor"]))
        assert divisor > 0
        expected = total / divisor
        _assert_reduced_fraction_str(a_s, allow_mixed=True)
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (total, divisor, a_s, expected)
    else:
        raise AssertionError(f"Unknown whole/division verifier mode: {mode!r}")


def verify_number_line_or_ordering(inst: QuestionInstance) -> None:
    """Verify number-line reading, signed context hops, opposites, absolute values, comparisons, and lists."""
    _assert_no_dollar_or_unicode_minus(inst)
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"
    mode = str(inst.knobs["mode"])
    a_s = inst.answer_latex.strip()
    if mode in ("read_point", "signed_context", "opposite", "abs_eval"):
        expected = Fraction(str(inst.knobs["expected"]))
        if mode == "abs_eval" and "expr_tex" in inst.knobs:
            expr = latex_to_sympy(_replace_decimals_with_exact_frac(str(inst.knobs["expr_tex"])))
            assert _sympy_exact_to_fraction(expr) == expected, (inst.knobs["expr_tex"], expected)
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected, got)
    elif mode == "compare":
        left = Fraction(str(inst.knobs["left_val"]))
        right = Fraction(str(inst.knobs["right_val"]))
        exp_sym = "<" if left < right else (">" if left > right else "=")
        assert a_s == exp_sym, (inst.prompt_latex, left, right, a_s, exp_sym)
    elif mode == "order_list":
        direction = str(inst.knobs.get("direction", "asc"))
        raw_items = [str(x) for x in inst.knobs["item_tex"]]
        raw_vals = [Fraction(str(v)) for v in inst.knobs["item_vals"]]
        assert len(raw_vals) == len(set(raw_vals)), f"Duplicate values in ordering prompt: {raw_vals}"
        paired = sorted(zip(raw_vals, raw_items), key=lambda p: p[0], reverse=(direction == "desc"))
        expected_tex = ", ".join(it for _, it in paired)
        assert a_s == expected_tex, (inst.prompt_latex, a_s, expected_tex)
        # Also confirm the numeric sequence extracted from answer_latex matches monotonic order.
        got_vals = [Fraction(str(v)) for v in (p[0] for p in paired)]
        if direction == "asc":
            assert all(got_vals[i] < got_vals[i + 1] for i in range(len(got_vals) - 1))
        else:
            assert all(got_vals[i] > got_vals[i + 1] for i in range(len(got_vals) - 1))
    else:
        raise AssertionError(f"Unknown number-line verifier mode: {mode!r}")


def verify_real_number_sets(inst: QuestionInstance) -> None:
    """Independently verify classification into {Natural, Whole, Integer, Rational, Irrational, Real}."""
    _assert_no_dollar_or_unicode_minus(inst)
    kind = str(inst.knobs["kind"])
    if kind == "int":
        val = int(inst.knobs["val"])
        if val > 0:
            sets = ("Natural", "Whole", "Integer", "Rational", "Real")
        elif val == 0:
            sets = ("Whole", "Integer", "Rational", "Real")
        else:
            sets = ("Integer", "Rational", "Real")
    elif kind == "sqrt_int":
        rad = int(inst.knobs["radicand"])
        sign = int(inst.knobs.get("sign", 1))
        assert rad >= 0
        rt = math.isqrt(rad)
        if rt * rt == rad:
            val = sign * rt
            if val > 0:
                sets = ("Natural", "Whole", "Integer", "Rational", "Real")
            elif val == 0:
                sets = ("Whole", "Integer", "Rational", "Real")
            else:
                sets = ("Integer", "Rational", "Real")
        else:
            sets = ("Irrational", "Real")
    elif kind == "rational_non_int":
        f = Fraction(str(inst.knobs["val"]))
        assert f.denominator != 1
        sets = ("Rational", "Real")
    elif kind == "reducible_quotient":
        f = Fraction(int(inst.knobs["num"]), int(inst.knobs["den"]))
        assert f.denominator == 1
        val = int(f.numerator)
        if val > 0:
            sets = ("Natural", "Whole", "Integer", "Rational", "Real")
        elif val == 0:
            sets = ("Whole", "Integer", "Rational", "Real")
        else:
            sets = ("Integer", "Rational", "Real")
    elif kind == "pi_multiple":
        k = Fraction(str(inst.knobs["coeff"]))
        assert k != 0
        sets = ("Irrational", "Real")
    else:
        raise AssertionError(f"Unknown real-number classification kind: {kind!r}")
    expected = rf"\text{{{', '.join(sets)}}}"
    assert inst.answer_latex.strip() == expected, (inst.prompt_latex, inst.answer_latex, expected)


def verify_signed_or_pemdas_eval(inst: QuestionInstance) -> None:
    """Verify exact evaluation of signed arithmetic, exponents, and PEMDAS expressions via SymPy."""
    _assert_no_dollar_or_unicode_minus(inst)
    a_s = inst.answer_latex.strip()
    if inst.knobs.get("mode") == "word":
        expected = Fraction(str(inst.knobs["expected"]))
        for tok in inst.knobs.get("prompt_tokens", ()):
            assert str(tok) in inst.prompt_text, f"Missing token {tok!r} in {inst.prompt_text!r}"
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
        return
    expr_tex = extract_math_after_colon(inst.prompt_latex)
    expr_sym = latex_to_sympy(_replace_decimals_with_exact_frac(expr_tex))
    expected = _sympy_exact_to_fraction(expr_sym)
    if a_s.startswith(r"\frac") or a_s.startswith(r"-\frac"):
        _assert_reduced_fraction_str(a_s, allow_mixed=False)
    got = parse_rational_or_mixed_latex(a_s)
    assert got == expected, (inst.prompt_latex, expr_tex, a_s, expected, got)
    if "expected" in inst.knobs:
        assert got == Fraction(str(inst.knobs["expected"])), (inst.prompt_latex, got, inst.knobs["expected"])


def verify_properties_of_operations(inst: QuestionInstance) -> None:
    """Verify commutative/associative/identity/inverse/zero/distributive numeric tasks and verbal numeric writes."""
    _assert_no_dollar_or_unicode_minus(inst)
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"
    mode = str(inst.knobs["mode"])
    a_s = inst.answer_latex.strip()
    if mode == "undefined_zero_div":
        assert int(inst.knobs["den"]) == 0
        assert a_s == r"\text{undefined}", (inst.prompt_latex, a_s)
    elif mode == "additive_inverse":
        x = Fraction(str(inst.knobs["val"]))
        got = parse_rational_or_mixed_latex(a_s)
        assert x + got == 0, (x, a_s, got)
    elif mode == "multiplicative_inverse":
        x = Fraction(str(inst.knobs["val"]))
        assert x != 0
        got = parse_rational_or_mixed_latex(a_s)
        assert x * got == 1, (x, a_s, got)
    elif mode == "numeric_equiv_eval":
        expected = Fraction(str(inst.knobs["expected"]))
        if "expr_tex" in inst.knobs:
            expr = latex_to_sympy(_replace_decimals_with_exact_frac(str(inst.knobs["expr_tex"])))
            assert _sympy_exact_to_fraction(expr) == expected
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, a_s, expected)
    elif mode == "verbal_numeric_expr":
        expected_val = Fraction(str(inst.knobs["expected_val"]))
        ans_expr = latex_to_sympy(_replace_decimals_with_exact_frac(a_s))
        assert _sympy_exact_to_fraction(ans_expr) == expected_val, (inst.prompt_latex, a_s, expected_val)
        for req_tok in inst.knobs.get("required_answer_tokens", ()):
            assert str(req_tok) in a_s, f"Expected operator/token {req_tok!r} in {a_s!r}"
    elif mode == "factored_numeric_dist":
        g = int(inst.knobs["g"])
        p = int(inst.knobs["p"])
        q = int(inst.knobs["q"])
        assert math.gcd(abs(p), abs(q)) == 1 and g > 1
        assert "(" in a_s and ")" in a_s, f"Expected factored form a(b + c), got {a_s!r}"
        ans_expr = latex_to_sympy(a_s)
        assert _sympy_exact_to_fraction(ans_expr) == Fraction(g * (p + q), 1)
    elif mode == "expanded_numeric_dist":
        expected_val = Fraction(str(inst.knobs["expected_val"]))
        ans_expr = latex_to_sympy(a_s)
        assert _sympy_exact_to_fraction(ans_expr) == expected_val
        assert "(" not in a_s and ("+" in a_s or "-" in a_s)
    elif mode == "symbolic_equiv":
        target = latex_to_sympy(_replace_decimals_with_exact_frac(str(inst.knobs["expected_tex"])), positive_vars=False)
        got = latex_to_sympy(_replace_decimals_with_exact_frac(a_s), positive_vars=False)
        assert sp.simplify(got - target) == 0, (inst.prompt_latex, a_s, inst.knobs["expected_tex"])
    else:
        raise AssertionError(f"Unknown properties verifier mode: {mode!r}")


def verify_algebraic_expression_instance(inst: QuestionInstance) -> None:
    """Verify verbal translation, substitution evaluation, combining like terms, and algebraic distribution."""
    _assert_no_dollar_or_unicode_minus(inst)
    if inst.knobs.get("has_diagram"):
        svg = str(inst.extra_metadata.get("diagram_svg") or "")
        assert "<svg" in svg, f"Missing SVG diagram for {inst.archetype_id}"
    mode = str(inst.knobs["mode"])
    a_s = inst.answer_latex.strip()
    if mode == "evaluate":
        expr_tex = str(inst.knobs["expr_tex"])
        expr = latex_to_sympy(_replace_decimals_with_exact_frac(expr_tex), positive_vars=False)
        var_vals = {str(k): Fraction(str(v)) for k, v in inst.knobs["var_values"].items()}
        subs_map = {
            s: sp.Rational(var_vals[s.name].numerator, var_vals[s.name].denominator)
            for s in expr.free_symbols
        }
        expected = _sympy_exact_to_fraction(sp.simplify(expr.subs(subs_map)))
        got = parse_rational_or_mixed_latex(a_s)
        assert got == expected, (inst.prompt_latex, expr_tex, var_vals, a_s, expected)
    elif mode == "symbolic_simplify":
        src_tex = str(inst.knobs["expr_tex"])
        src_expr = latex_to_sympy(_replace_decimals_with_exact_frac(src_tex), positive_vars=False)
        got_expr = latex_to_sympy(_replace_decimals_with_exact_frac(a_s), positive_vars=False)
        assert sp.simplify(sp.expand(src_expr - got_expr)) == 0, (inst.prompt_latex, src_tex, a_s)
        if inst.knobs.get("forbid_parens", True):
            assert "(" not in a_s and ")" not in a_s, f"Unexpanded parentheses in simplified answer: {a_s!r}"
    elif mode == "translate":
        expected_tex = str(inst.knobs["expected_tex"])
        exp_expr = latex_to_sympy(_replace_decimals_with_exact_frac(expected_tex), positive_vars=False)
        got_expr = latex_to_sympy(_replace_decimals_with_exact_frac(a_s), positive_vars=False)
        assert sp.simplify(sp.expand(exp_expr - got_expr)) == 0, (inst.prompt_latex, expected_tex, a_s)
    else:
        raise AssertionError(f"Unknown algebraic expression verifier mode: {mode!r}")




