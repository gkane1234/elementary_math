"""Independent-solver regression tests for Batch 1 answer-key fixes.

Each test parses the generated prompt independently (using SymPy or direct
arithmetic) and verifies the keyed answer without relying on generator internals.
"""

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

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type

LADDER = (0, 5, 10, 15, 20, 25)
_TRANSFORMS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)


def _gen(type_id: str, difficulty: float, seed: int, **extra):
    settings = {
        "difficulty": difficulty,
        "seed": seed,
        "count": 1,
        "include_answer_key": True,
        **extra,
    }
    return _generate_for_type(type_id, settings)[0]


def _extract_brace_group(text: str, pos: int) -> tuple[str, int]:
    """Read a balanced ``{...}`` group starting at ``pos``."""
    assert pos < len(text) and text[pos] == "{", f"Expected '{{' at {pos} in {text!r}"
    depth = 1
    i = pos + 1
    while i < len(text) and depth > 0:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    return text[pos + 1 : i - 1], i


def _replace_ln_bars(text: str) -> str:
    """Convert ``\\ln|...|`` (including nested ``\\ln|\\ln|...| - k|``) to ``log(...)``.

    For derivative verification, d/dx log|u| == u'/u == d/dx log(u) wherever u != 0.
    """
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text.startswith(r"\ln|", i):
            depth = 1
            j = i + 4
            while j < n and depth > 0:
                if text.startswith(r"\ln|", j):
                    depth += 1
                    j += 4
                    continue
                if text[j] == "|":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            inner = _replace_ln_bars(text[i + 4 : j])
            out.append(f"log({inner})")
            i = j + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _latex_to_sympy_text(latex: str) -> str:
    """Recursively translate standard generator LaTeX to SymPy-parseable text."""
    s = latex.strip()
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\left[", "(").replace(r"\right]", ")")
    s = s.replace(r"\left|", "|").replace(r"\right|", "|")
    s = s.replace(r"\cdot", "*").replace(r"\times", "*")
    s = s.replace(r"\,", " ").replace(r"\;", " ")
    s = _replace_ln_bars(s)

    # Convert \frac{a}{b} and \sqrt{a} recursively from left to right.
    def _expand_commands(src: str) -> str:
        out: list[str] = []
        i = 0
        n = len(src)
        while i < n:
            if src.startswith(r"\frac", i):
                j = i + 5
                while j < n and src[j].isspace():
                    j += 1
                num, j = _extract_brace_group(src, j)
                while j < n and src[j].isspace():
                    j += 1
                den, j = _extract_brace_group(src, j)
                out.append(f"(({_expand_commands(num)})/({_expand_commands(den)}))")
                i = j
            elif src.startswith(r"\sqrt", i):
                j = i + 5
                while j < n and src[j].isspace():
                    j += 1
                inner, j = _extract_brace_group(src, j)
                out.append(f" sqrt({_expand_commands(inner)})")
                i = j
            else:
                out.append(src[i])
                i += 1
        return "".join(out)

    s = _expand_commands(s)
    # Replace LaTeX trig/log/greek tokens (leading space separates e.g. x\sqrt or 2\arctan)
    replacements = [
        (r"\arctan", " atan"),
        (r"\arcsin", " asin"),
        (r"\arccos", " acos"),
        (r"\sin", " sin"),
        (r"\cos", " cos"),
        (r"\tan", " tan"),
        (r"\sec", " sec"),
        (r"\ln", " log"),
        (r"\pi", " pi"),
        (r"\lambda", " lam"),
    ]
    for old, new in replacements:
        s = s.replace(old, new)
    # Any remaining LaTeX greek variable names (\tau, \omega, \theta, \alpha, ...)
    s = re.sub(r"\\([a-zA-Z]+)", r" \1 ", s)

    # Convert ^{...} to **(...)
    def _expand_powers(src: str) -> str:
        out: list[str] = []
        i = 0
        n = len(src)
        while i < n:
            if src[i] == "^" and i + 1 < n and src[i + 1] == "{":
                exp_s, j = _extract_brace_group(src, i + 1)
                out.append(f"**({_expand_powers(exp_s)})")
                i = j
            else:
                out.append(src[i])
                i += 1
        return "".join(out)

    s = _expand_powers(s)
    # Handle Euler's e**(...) including 3e**(...)
    s = re.sub(r"(?<![a-zA-Z])e\*\*", " E**", s)
    # Prevent Python's imaginary literal `3j` / `12j` from being lexed as complex
    s = re.sub(r"(\d)([a-zA-Z])", r"\1*\2", s)
    # Insert explicit multiplication between closing paren / digit / var and function calls or opening paren
    s = re.sub(r"(\))\s*(?=(?:sin|cos|tan|sec|atan|asin|acos|log|sqrt|E)\b)", r"\1*", s)
    s = re.sub(r"(\d)\s*(?=(?:sin|cos|tan|sec|atan|asin|acos|log|sqrt|E)\b)", r"\1*", s)
    s = re.sub(r"(\b[a-zA-Z])\s+(?=(?:sin|cos|tan|sec|atan|asin|acos|log|sqrt|E)\b)", r"\1*", s)
    s = re.sub(r"(\))\s*(\()", r"\1*\2", s)
    s = re.sub(r"(\))\s*([a-zA-Z])", r"\1*\2", s)
    return s


def _parse_latex_sympy(latex: str, var_name: str | None = None) -> sp.Expr:
    text = _latex_to_sympy_text(latex)
    local_dict: dict[str, object] = {
        "E": sp.E,
        "pi": sp.pi,
        "sin": sp.sin,
        "cos": sp.cos,
        "tan": sp.tan,
        "sec": sp.sec,
        "atan": sp.atan,
        "asin": sp.asin,
        "acos": sp.acos,
        "log": sp.log,
        "sqrt": sp.sqrt,
    }
    if var_name:
        local_dict[var_name] = sp.Symbol(var_name, real=True)
    for name in (
        "x", "y", "z", "t", "m", "n", "p", "q", "r", "k", "u", "v", "w",
        "a", "b", "c", "s", "j", "h", "d", "f", "g", "tau", "theta", "omega",
        "alpha", "beta", "gamma", "delta", "lam", "mu", "sigma", "phi", "rho", "eta", "zeta",
    ):
        if name not in local_dict:
            local_dict[name] = sp.Symbol(name, real=True)
    return parse_expr(text, local_dict=local_dict, transformations=_TRANSFORMS)


def test_rational_equations_independent_sympy_solve():
    for tid in (
        "rational_expressions_equations",
        "a2_rational_expressions_equations",
        "pc_rational_equations",
    ):
        for d in LADDER:
            for seed in range(1, 20):
                q = _gen(tid, d, seed)
                prompt = q.prompt_latex or ""
                ans = q.answer_latex or ""
                eq_body = prompt.split(r"\text{Solve: }", 1)[1].strip()
                lhs_s, rhs_s = eq_body.split("=", 1)
                lhs = _parse_latex_sympy(lhs_s)
                rhs = _parse_latex_sympy(rhs_s)
                syms = sorted(lhs.free_symbols | rhs.free_symbols, key=lambda s: s.name)
                assert len(syms) == 1, f"{tid} D={d} seed={seed}: {prompt}"
                v = syms[0]
                sols = sp.solve(sp.Eq(lhs, rhs), v)
                valid = []
                for s_val in sols:
                    diff_val = sp.simplify(lhs.subs(v, s_val) - rhs.subs(v, s_val))
                    if diff_val == 0:
                        valid.append(sp.nsimplify(s_val))

                if ans == r"\emptyset":
                    assert valid == [], f"{tid} D={d} seed={seed}: {prompt} -> {ans}, expected {valid}"
                elif "all real numbers" in ans:
                    assert sp.simplify(lhs - rhs) == 0
                else:
                    main_part = ans.split(r",\;", 1)[0]
                    _, key_rhs = main_part.split("=", 1)
                    key_val = sp.nsimplify(_parse_latex_sympy(key_rhs))
                    assert len(valid) == 1 and sp.simplify(key_val - valid[0]) == 0, (
                        f"{tid} D={d} seed={seed}: {prompt} | key={ans} | sympy={valid}"
                    )


def test_rational_add_subtract_lowest_terms_and_equivalence():
    for tid in (
        "rational_expression_simplification",
        "a2_rational_expressions_adding_and_subtracting",
    ):
        for d in LADDER:
            for seed in range(1, 20):
                q = _gen(tid, d, seed)
                prompt = q.prompt_latex or ""
                ans = q.answer_latex or ""
                body = prompt.split(r"\text{Combine and simplify: }", 1)[1].strip()
                ans_main = ans.split(r",\;", 1)[0].strip()

                p_expr = _parse_latex_sympy(body)
                a_expr = _parse_latex_sympy(ans_main)
                assert sp.simplify(p_expr - a_expr) == 0, (
                    f"{tid} D={d} seed={seed}: {prompt} != {ans}"
                )
                if r"\frac" in ans_main:
                    num, den = sp.fraction(a_expr)
                    syms = sorted((num.free_symbols | den.free_symbols), key=lambda s: s.name)
                    if syms:
                        g = sp.gcd(sp.Poly(num, syms[0]), sp.Poly(den, syms[0]))
                        assert g.degree() == 0, (
                            f"{tid} D={d} seed={seed}: unsimplified answer {ans_main} "
                            f"(common factor {g.as_expr()}) for {prompt}"
                        )


def test_descartes_rule_of_signs_non_negative_counts():
    x = sp.Symbol("x", real=True)
    for d in LADDER:
        for seed in range(1, 20):
            q = _gen("a2_polynomial_functions_descartes_rule_of_signs", d, seed)
            prompt = q.prompt_latex or ""
            ans = q.answer_latex or ""
            assert r"\ldots" not in ans, f"D={d} seed={seed}: {ans}"
            assert "-" not in ans, f"Negative count in Descartes answer: D={d} seed={seed}: {ans}"

            m = re.search(r"f\(x\)=(.+)\.$", prompt)
            assert m, prompt
            poly = sp.Poly(_parse_latex_sympy(m.group(1), var_name="x"), x)
            pos_coeffs = [c for c in poly.all_coeffs() if c != 0]
            neg_poly = sp.Poly(poly.as_expr().subs(x, -x), x)
            neg_coeffs = [c for c in neg_poly.all_coeffs() if c != 0]

            def _sign_changes(cs):
                return sum(1 for a, b in zip(cs, cs[1:]) if a * b < 0)

            exp_pos = ", ".join(str(k) for k in range(_sign_changes(pos_coeffs), -1, -2))
            exp_neg = ", ".join(str(k) for k in range(_sign_changes(neg_coeffs), -1, -2))
            expected = rf"\text{{positive: }} {exp_pos}; \text{{negative: }} {exp_neg}"
            assert ans == expected, f"D={d} seed={seed}: got {ans!r}, expected {expected!r}"


def _assert_antideriv_matches(prompt: str, ans: str, label: str, test_pts: tuple[float, ...]):
    assert "^{2}^{2}" not in prompt and "^{2}^{2}" not in ans, f"Double superscript in {label}: {prompt} / {ans}"
    m = re.match(r"^\\int\s+(.+)\\,d([a-zA-Z])$", prompt)
    assert m, f"Unexpected integral prompt ({label}): {prompt}"
    integrand_tex, var_name = m.group(1), m.group(2)
    v = sp.Symbol(var_name, real=True)
    ans_body = ans[:-2] if ans.endswith("+C") else ans

    integrand = _parse_latex_sympy(integrand_tex, var_name=var_name)
    antideriv = _parse_latex_sympy(ans_body, var_name=var_name)
    deriv = sp.diff(antideriv, v)

    checked = 0
    for pt in test_pts:
        try:
            val_i = complex(integrand.subs(v, pt).evalf())
            val_d = complex(deriv.subs(v, pt).evalf())
        except Exception:
            continue
        if not (math.isfinite(val_i.real) and math.isfinite(val_d.real)):
            continue
        if abs(val_i.imag) > 1e-6 or abs(val_d.imag) > 1e-6:
            continue
        assert abs(val_d.real - val_i.real) <= 1e-5 * max(1.0, abs(val_i.real)), (
            f"{label} x={pt}: F'(x)={val_d.real} != f(x)={val_i.real}\n"
            f"  prompt: {prompt}\n  answer: {ans}"
        )
        checked += 1
    assert checked >= 1, f"No valid numeric test points for {label}: {prompt}"


def test_integral_multi_trick_derivative_matches_integrand():
    saw_quad = False
    for d in LADDER:
        for seed in range(1, 25):
            q = _gen("calc_indef_int_multi_trick", d, seed)
            if (q.metadata or {}).get("has_quadratic"):
                saw_quad = True
            _assert_antideriv_matches(
                q.prompt_latex or "",
                q.answer_latex or "",
                f"multi_trick D={d} seed={seed}",
                (0.37, 0.73, 1.29, 2.13, 4.17, 7.31, 11.17),
            )
    assert saw_quad


def test_integral_trig_substitution_derivative_matches_integrand():
    pts = (-2.63, -1.23, 0.31, 0.71, 1.31, 2.41, 3.37, 5.71, 8.31)
    for d in LADDER:
        for seed in range(1, 25):
            q = _gen("calc_indef_int_trigonometric_with_substitution", d, seed)
            fam = str((q.metadata or {}).get("family") or "")
            _assert_antideriv_matches(
                q.prompt_latex or "",
                q.answer_latex or "",
                f"trig_sub {fam} D={d} seed={seed}",
                pts,
            )

    # Explicitly hit pow_3_2_a2_minus, pow_3_2_a2_plus, pow_5_2_a2_minus via bc_bank
    bc_seen: set[str] = set()
    for seed in range(1, 80):
        q = _gen(
            "calc_indef_int_trigonometric_with_substitution",
            25,
            seed,
            trig_sub_form_preset="bc_bank",
        )
        fam = str((q.metadata or {}).get("family") or "")
        bc_seen.add(fam)
        _assert_antideriv_matches(
            q.prompt_latex or "",
            q.answer_latex or "",
            f"trig_sub bc_bank {fam} seed={seed}",
            pts,
        )
    assert {"pow_3_2_a2_minus", "pow_3_2_a2_plus"} <= bc_seen


def test_absolute_extrema_lists_all_tied_extrema_points():
    x = sp.Symbol("x", real=True)
    saw_tie = False
    for d in LADDER:
        for seed in range(1, 20):
            q = _gen("calc_app_diff_absolute_extrema", d, seed)
            prompt = q.prompt_latex or ""
            ans = q.answer_latex or ""
            m = re.search(r"f\(x\)=(.+)\\text\{ on \}\[(-?\d+),(-?\d+)\]\.$", prompt)
            assert m, prompt
            expr = _parse_latex_sympy(m.group(1), var_name="x")
            lo, hi = int(m.group(2)), int(m.group(3))

            crits = [
                c
                for c in sp.solve(sp.diff(expr, x), x)
                if c.is_real and lo <= float(c) <= hi
            ]
            cands = sorted({sp.Integer(lo), sp.Integer(hi), *crits}, key=lambda v: float(v))
            vals = {int(c): int(expr.subs(x, c)) for c in cands}
            mn, mx = min(vals.values()), max(vals.values())
            xmins = sorted(k for k, v in vals.items() if v == mn)
            xmaxs = sorted(k for k, v in vals.items() if v == mx)
            if len(xmins) > 1 or len(xmaxs) > 1:
                saw_tie = True
            expected = (
                rf"\text{{abs min }}{mn}\text{{ at }}x={', '.join(str(k) for k in xmins)};"
                rf"\text{{ abs max }}{mx}\text{{ at }}x={', '.join(str(k) for k in xmaxs)}"
            )
            assert ans == expected, f"D={d} seed={seed}: got {ans!r}, expected {expected!r}"
    assert saw_tie


def test_g6_interpreting_histograms_half_open_intervals():
    checked_single = 0
    checked_compare = 0
    for d in LADDER:
        for seed in range(1, 35):
            q = _gen("g6_interpreting_histograms", d, seed)
            prompt = q.prompt_latex or ""
            ans = q.answer_latex or ""
            dm = re.search(r"\\text\{Data: \}\s*\\\{([^}]+)\\\}", prompt)
            if not dm:
                continue
            data = [
                float(tok.replace("\\", "").strip())
                for tok in dm.group(1).split(",")
                if tok.replace("\\", "").strip()
            ]

            m_single = re.search(
                r"How many values fall in the interval \}\s*\[(\d+),\\\s*(\d+)\)",
                prompt,
            )
            if m_single:
                lo, hi = int(m_single.group(1)), int(m_single.group(2))
                expected = sum(1 for v in data if lo <= v < hi)
                assert ans == str(expected), (
                    f"D={d} seed={seed}: [{lo}, {hi}) on {data} -> got {ans}, expected {expected}"
                )
                checked_single += 1
                continue

            m_cmp = re.search(
                r"How many more values fall in \}\s*\[(\d+),\\\s*(\d+)\)\\text\{ than in \}\s*\[(\d+),\\\s*(\d+)\)",
                prompt,
            )
            if m_cmp:
                l1, h1, l2, h2 = (int(m_cmp.group(i)) for i in range(1, 5))
                c1 = sum(1 for v in data if l1 <= v < h1)
                c2 = sum(1 for v in data if l2 <= v < h2)
                assert ans == str(abs(c1 - c2)), (
                    f"D={d} seed={seed}: compare [{l1},{h1}) vs [{l2},{h2}) on {data} -> got {ans}, expected {abs(c1 - c2)}"
                )
                checked_compare += 1
    assert checked_single >= 15
    assert checked_compare >= 5


def test_g6_inequalities_word_problems_tablets_uses_le():
    saw_tablets = 0
    for d in (10, 15, 20, 25):
        for seed in range(1, 60):
            q = _gen("g6_inequalities_word_problems", d, seed)
            text = q.prompt_text or ""
            ans = q.answer_latex or ""
            m = re.search(
                r"has \$(\d+) to buy tablets that cost \$(\d+) each, plus a \$(\d+) delivery fee",
                text,
            )
            if not m:
                continue
            saw_tablets += 1
            cap, price, fee = int(m.group(1)), int(m.group(2)), int(m.group(3))
            expected_max = (cap - fee) // price
            assert price * expected_max + fee == cap
            assert ans == rf"x \le {expected_max}", (
                f"D={d} seed={seed}: {text} -> got {ans!r}, expected x <= {expected_max}"
            )
    assert saw_tablets >= 10


def test_consecutive_integers_product_word_problem_unique_positive_solution():
    saw_product = 0
    count_words = {"two": 2, "three": 3, "four": 4, "five": 5}
    for d in (15, 20, 25):
        for seed in range(1, 60):
            q = _gen("consecutive_integers_word_problems", d, seed)
            text = q.prompt_text or ""
            ans = q.answer_latex or ""
            if "product of the first and last" not in text.lower():
                continue
            saw_product += 1
            assert "positive" in text.lower(), f"Missing 'positive' qualifier: {text}"
            m = re.search(
                r"of (two|three|four|five) consecutive positive (even |odd )?integers is (\d+)",
                text,
            )
            assert m, text
            cnt = count_words[m.group(1)]
            step = 2 if m.group(2) else 1
            clue = int(m.group(3))
            start = int(ans)
            assert start > 0
            assert start * (start + (cnt - 1) * step) == clue, (
                f"D={d} seed={seed}: {text} -> {ans}"
            )
    assert saw_product >= 10


def test_g6_coordinate_plane_distances_axis_aligned_and_ramps():
    dists_by_d: dict[int, list[int]] = {d: [] for d in LADDER}
    neg_seen_high = False
    scale_seen_high = False

    for d in LADDER:
        for seed in range(1, 25):
            q = _gen("g6_coordinate_plane_distances_word_problems", d, seed)
            text = q.prompt_text or ""
            ans = q.answer_latex or ""
            pts = re.findall(r"\((-?\d+),\s*(-?\d+)\)", text)
            assert len(pts) == 2, f"D={d} seed={seed}: {text}"
            (x1, y1), (x2, y2) = ((int(a), int(b)) for a, b in pts)

            assert x1 == x2 or y1 == y2, f"Non-axis-aligned at D={d} seed={seed}: {text}"
            assert not (x1 == x2 and y1 == y2), f"Zero distance at D={d} seed={seed}: {text}"

            sm = re.search(r"each grid unit represents (\d+)", text)
            scale = int(sm.group(1)) if sm else 1
            if d >= 20 and scale > 1:
                scale_seen_high = True
            expected = (abs(x2 - x1) + abs(y2 - y1)) * scale
            assert ans == str(expected), f"D={d} seed={seed}: {text} -> {ans}, expected {expected}"
            dists_by_d[d].append(expected)

            if d == 0:
                assert x1 >= 0 and y1 >= 0 and x2 >= 0 and y2 >= 0, (
                    f"D=0 left Quadrant I: {text}"
                )
                assert scale == 1
            if d >= 10 and (min(x1, y1, x2, y2) < 0):
                neg_seen_high = True

    assert neg_seen_high
    assert scale_seen_high
    mean_d0 = sum(dists_by_d[0]) / len(dists_by_d[0])
    mean_d10 = sum(dists_by_d[10]) / len(dists_by_d[10])
    mean_d25 = sum(dists_by_d[25]) / len(dists_by_d[25])
    assert mean_d0 < mean_d10 < mean_d25, (mean_d0, mean_d10, mean_d25)
