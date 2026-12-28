"""Shared symbolic, numeric, and prompt formatting utilities for all archetype domains."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import random
from typing import Any

import sympy as sp

DEFAULT_SINGLE_VARS: tuple[str, ...] = ("x", "y", "t", "n", "m", "p", "u", "a")
DEFAULT_VAR_PAIRS: tuple[tuple[str, str], ...] = (
    ("x", "y"),
    ("a", "b"),
    ("u", "v"),
    ("m", "n"),
    ("r", "s"),
    ("p", "q"),
)


def clamp_intensity(val: float) -> float:
    """Clamp an arithmetic intensity knob to ``[0.0, 1.0]``."""
    return max(0.0, min(1.0, float(val)))


def pick_var(
    rng: random.Random,
    settings: Mapping[str, Any] | None = None,
    pool: Sequence[str] = DEFAULT_SINGLE_VARS,
) -> str:
    """Choose a single variable name, honoring ``settings['only_x']``."""
    if settings and settings.get("only_x"):
        return "x"
    return rng.choice(list(pool))


def pick_var_pair(
    rng: random.Random,
    settings: Mapping[str, Any] | None = None,
    pool: Sequence[tuple[str, str]] = DEFAULT_VAR_PAIRS,
) -> tuple[str, str]:
    """Choose a distinct variable pair, honoring ``settings['only_x']``."""
    if settings and settings.get("only_x"):
        return ("x", "y")
    return rng.choice(list(pool))


def fmt_plain(expr: sp.Expr) -> str:
    """Format a SymPy expression into clean plain-text algebra."""
    return str(expr).replace("**", "^").replace("*", "")


def fmt_tex(expr: sp.Expr) -> str:
    """Format a SymPy expression into LaTeX."""
    return sp.latex(expr)


def fmt_term_tex(term: sp.Expr, first: bool) -> str:
    """Render one polynomial term in LaTeX with clean leading/binary sign spacing."""
    t = sp.latex(term)
    if first:
        return t
    if t.startswith("-"):
        return f" - {t[1:].lstrip()}"
    return f" + {t}"


def fmt_term_plain(term: sp.Expr, first: bool) -> str:
    """Render one polynomial term in plain text with clean sign spacing."""
    t = fmt_plain(term)
    if first:
        return t
    if t.startswith("-"):
        return f" - {t[1:].lstrip()}"
    return f" + {t}"


def _monomial_degree_pair(t: sp.Expr, primary_var: sp.Symbol) -> tuple[int, int]:
    _, factors = t.as_coeff_mul()
    p_deg = 0
    tot_deg = 0
    for f in factors:
        if f.is_Symbol:
            tot_deg += 1
            if f == primary_var:
                p_deg += 1
        elif f.is_Pow and f.base.is_Symbol and f.exp.is_Integer:
            e = int(f.exp)
            tot_deg += e
            if f.base == primary_var:
                p_deg += e
        elif f.free_symbols:
            return (
                int(sp.Poly(t, primary_var).degree()) if t.has(primary_var) else 0,
                sum(sp.Poly(t, *t.free_symbols).monoms()[0]),
            )
    return (p_deg, tot_deg)


def render_poly_terms(terms: Sequence[sp.Expr]) -> tuple[str, str]:
    """Render an ordered sequence of polynomial terms as ``(latex, plain_text)``."""
    nonzero = [t for t in terms if t != 0 and sp.expand(t) != 0]
    if not nonzero:
        return "0", "0"
    tex = "".join(fmt_term_tex(t, i == 0) for i, t in enumerate(nonzero))
    txt = "".join(fmt_term_plain(t, i == 0) for i, t in enumerate(nonzero))
    return tex, txt


def sort_poly_terms_descending(expr: sp.Expr, primary_var: sp.Symbol) -> list[sp.Expr]:
    """Expand ``expr`` and sort additive terms descending by degree in ``primary_var``."""
    expanded = sp.expand(expr)
    terms = list(sp.Add.make_args(expanded))
    terms.sort(key=lambda t: _monomial_degree_pair(t, primary_var), reverse=True)
    return terms


def scramble_terms(terms: Sequence[sp.Expr], rng: random.Random) -> tuple[list[sp.Expr], bool]:
    """Return ``(reordered_terms, changed)`` attempting a non-identity permutation."""
    out = list(terms)
    if len(out) < 2:
        return out, False
    orig = list(out)
    if len(out) == 2:
        out = [out[1], out[0]]
    else:
        for _ in range(6):
            rng.shuffle(out)
            if out != orig:
                break
    return out, (out != orig)


def fmt_monomial_factor(lead: sp.Expr) -> tuple[str, str]:
    """Render a leading scalar/monomial coefficient, omitting ``1`` and keeping ``-``."""
    if lead == 1:
        return "", ""
    if lead == -1:
        return "-", "-"
    return fmt_tex(lead), fmt_plain(lead)


def fmt_factored_product(
    lead: sp.Expr, factors: Sequence[tuple[sp.Expr, int]]
) -> tuple[str, str]:
    """Render ``lead * prod(fac**exp)`` cleanly in textbook factored form."""
    lead_tex, lead_txt = fmt_monomial_factor(lead)
    tex_parts: list[str] = [lead_tex] if lead_tex else []
    txt_parts: list[str] = [lead_txt] if lead_txt else []
    for fac, exp in factors:
        ft = fmt_tex(fac)
        fp = fmt_plain(fac)
        if exp == 1:
            tex_parts.append(f"({ft})")
            txt_parts.append(f"({fp})")
        else:
            tex_parts.append(f"({ft})^{{{exp}}}")
            txt_parts.append(f"({fp})^{exp}")
    if not tex_parts:
        return "1", "1"
    return "".join(tex_parts), "".join(txt_parts)


def fmt_root_tex(r: sp.Expr) -> str:
    return sp.latex(sp.nsimplify(r))


def fmt_roots(var: str, roots: Sequence[sp.Expr]) -> str:
    """Sort and deduplicate roots (real first, then complex) as ``x = r_1, x = r_2``."""

    def _sort_key(v: sp.Expr) -> tuple[int, float, float, str]:
        cv = complex(sp.N(v))
        is_cplx = 0 if abs(cv.imag) < 1e-12 else 1
        return (is_cplx, round(cv.real, 8), round(cv.imag, 8), str(v))

    uniq: list[sp.Expr] = []
    for r in roots:
        rs = sp.simplify(r)
        if not any(sp.simplify(rs - u) == 0 for u in uniq):
            uniq.append(rs)
    uniq.sort(key=_sort_key)
    return ", ".join(f"{var} = {fmt_root_tex(r)}" for r in uniq)


def fmt_equation(lhs: sp.Expr, rhs: sp.Expr) -> tuple[str, str]:
    """Format an equation ``lhs = rhs`` as ``(latex, plain_text)``."""
    return f"{fmt_tex(lhs)} = {fmt_tex(rhs)}", f"{fmt_plain(lhs)} = {fmt_plain(rhs)}"


def fmt_prime_factorization(pf: Mapping[int, int]) -> str:
    """Render a prime-power map ``{p: exp}`` as LaTeX ``2^{3} \\cdot 5``."""
    parts = [f"{p}^{{{pf[p]}}}" if pf[p] > 1 else str(p) for p in sorted(pf)]
    return r" \cdot ".join(parts)


def fmt_english_list(items: Sequence[Any], conjunction: str = "and") -> str:
    """Join items in prose: ``'a and b'`` or ``'a, b, and c'``."""
    strs = [str(x) for x in items]
    if not strs:
        return ""
    if len(strs) == 1:
        return strs[0]
    if len(strs) == 2:
        return f"{strs[0]} {conjunction} {strs[1]}"
    return ", ".join(strs[:-1]) + f", {conjunction} {strs[-1]}"


def wrap_text_prompt(sentence: str) -> tuple[str, str]:
    """Wrap a plain-text prompt sentence into ``(latex_prompt, plain_text)``."""
    return rf"\text{{{sentence}}}", sentence


def poly_int_coeffs(expr: sp.Expr) -> list[int]:
    """Extract integer coefficients from additive terms of ``expr`` (default ``[1]``)."""
    coeffs: list[int] = []
    for term in sp.Add.make_args(sp.expand(expr)):
        c = term.as_coeff_Mul()[0]
        if c.is_integer:
            coeffs.append(int(c))
    return coeffs or [1]


def has_unit_term(expr: sp.Expr) -> bool:
    """Return True if any expanded additive term equals ``+1`` or ``-1``."""
    for term in sp.Add.make_args(sp.expand(expr)):
        if term in (sp.Integer(1), sp.Integer(-1)):
            return True
    return False


def fmt_nth_root_tex(index: int, inner_tex: str) -> str:
    """Render an ``index``-th root in LaTeX (omitting index ``2``)."""
    return rf"\sqrt{{{inner_tex}}}" if int(index) == 2 else rf"\sqrt[{int(index)}]{{{inner_tex}}}"


def fmt_nth_root_plain(index: int, inner_txt: str) -> str:
    """Render an ``index``-th root in plain text."""
    return f"sqrt({inner_txt})" if int(index) == 2 else f"root({int(index)}, {inner_txt})"


def fmt_scientific_notation(mantissa: str, exponent: int) -> tuple[str, str]:
    """Render normalized scientific notation as ``(latex, plain_text)``."""
    return rf"{mantissa} \times 10^{{{int(exponent)}}}", f"{mantissa} * 10^{int(exponent)}"


def build_function_graph_metadata(
    functions: Sequence[str],
    *,
    points: Sequence[tuple[float, float]] = (),
    x_range: tuple[float, float] = (-10.0, 10.0),
    y_range: tuple[float, float] = (-10.0, 10.0),
    show_grid: bool = True,
    show_points: bool = False,
) -> dict[str, Any]:
    """Build standard blank-prompt / keyed-answer graph metadata for graphing topics."""
    pts = [{"x": float(px), "y": float(py)} for px, py in points]
    answer_gs = {
        "x_min": float(x_range[0]),
        "x_max": float(x_range[1]),
        "y_min": float(y_range[0]),
        "y_max": float(y_range[1]),
        "functions": list(functions),
        "points": pts if show_points else [],
        "show_grid": bool(show_grid),
        "show_points": bool(show_points),
    }
    blank_gs = {
        **answer_gs,
        "functions": [],
        "points": [],
        "show_points": False,
        "regions": [],
    }
    return {
        "graph_role": "blank",
        "graph_spec": blank_gs,
        "answer_graph_spec": answer_gs,
        "coordinate_plane": {
            "show_grid": bool(show_grid),
            "show_points": bool(show_points),
            "quadrant": "all",
            "slope": None,
            "y_intercept": None,
            "x_intercept": None,
            "points": [],
        },
    }
