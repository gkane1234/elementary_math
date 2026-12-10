"""Lightweight SymPy correct-by-construction & verification helpers.

Design principle:
- Generators construct math directly with SymPy objects and render via ``to_latex``.
- Unit tests verify mathematical properties directly on SymPy objects (equivalence,
  solution substitution, derivative/antiderivative checks, limits, factoring,
  reduced rationals, non-common integer roots) — avoiding fragile LaTeX -> SymPy
  re-parsing while guaranteeing mathematical correctness.
- ``expr_complexity`` provides deterministic AST metrics for checking difficulty
  monotonicity across D=0..25 without relying on hand-coded effort heuristics.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Iterable

import sympy as sp


def _as_expr(val: Any) -> sp.Expr:
    if isinstance(val, sp.Basic):
        return val  # type: ignore[return-value]
    return sp.sympify(val)


def to_latex(
    expr: Any,
    *,
    ln_notation: bool = True,
    mul_symbol: str | None = None,
    order: str | None = None,
) -> str:
    """Render a SymPy expression to clean textbook LaTeX."""
    sym_expr = _as_expr(expr)
    kwargs: dict[str, Any] = {"ln_notation": ln_notation}
    if mul_symbol is not None:
        kwargs["mul_symbol"] = mul_symbol
    if order is not None:
        kwargs["order"] = order
    return sp.latex(sym_expr, **kwargs)


def _numerically_equivalent(
    diff_expr: sp.Expr,
    symbols: list[sp.Symbol],
    *,
    samples: int = 5,
    tol: float = 1e-8,
) -> bool:
    """Fallback numeric check across deterministic positive non-integer test points."""
    test_vals = (
        sp.Rational(7, 5),
        sp.Rational(11, 6),
        sp.Rational(13, 7),
        sp.Rational(17, 9),
        sp.Rational(19, 8),
        sp.Rational(23, 10),
        sp.Rational(29, 11),
    )
    checked = 0
    for idx in range(min(max(samples, 1), len(test_vals))):
        subs_map = {
            sym: test_vals[(idx + s_idx) % len(test_vals)] + sp.Rational(s_idx, 13)
            for s_idx, sym in enumerate(symbols)
        }
        try:
            val = complex(diff_expr.subs(subs_map).evalf(20))
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if math.isnan(val.real) or math.isnan(val.imag) or math.isinf(val.real) or math.isinf(val.imag):
            continue
        if abs(val) > tol:
            return False
        checked += 1
    return checked >= min(2, samples)


def is_equivalent(lhs: Any, rhs: Any, *, symbols: Iterable[sp.Symbol] | None = None, samples: int = 5) -> bool:
    """Return True iff SymPy expressions ``lhs`` and ``rhs`` are mathematically equivalent."""
    a = _as_expr(lhs)
    b = _as_expr(rhs)
    diff = a - b
    if diff == 0:
        return True
    try:
        if sp.expand(diff) == 0:
            return True
    except Exception:
        pass
    try:
        simplified = sp.simplify(diff)
        if simplified == 0:
            return True
    except Exception:
        simplified = diff
    try:
        if sp.simplify(sp.powsimp(sp.logcombine(simplified, force=True), force=True)) == 0:
            return True
    except Exception:
        pass

    syms = sorted(list(symbols) if symbols is not None else list(simplified.free_symbols), key=lambda s: s.name)
    if not syms:
        try:
            val = complex(simplified.evalf(25))
            return abs(val) < 1e-10
        except (TypeError, ValueError):
            return False
    return _numerically_equivalent(simplified, syms, samples=samples)


def assert_equivalent(
    lhs: Any,
    rhs: Any,
    *,
    symbols: Iterable[sp.Symbol] | None = None,
    samples: int = 5,
    msg: str = "",
) -> None:
    """Assert two SymPy expressions are mathematically equivalent."""
    if not is_equivalent(lhs, rhs, symbols=symbols, samples=samples):
        prefix = f"{msg}: " if msg else ""
        raise AssertionError(f"{prefix}Expressions are not equivalent: lhs={lhs!r}, rhs={rhs!r}")


def assert_equation_solutions(
    lhs: Any,
    rhs: Any,
    var: sp.Symbol,
    solutions: Iterable[Any],
    *,
    domain_check: Callable[[sp.Expr], bool] | None = None,
    msg: str = "",
) -> None:
    """Assert every claimed solution satisfies ``lhs == rhs`` (and optional domain_check)."""
    a = _as_expr(lhs)
    b = _as_expr(rhs)
    prefix = f"{msg}: " if msg else ""
    sol_list = [_as_expr(s) for s in solutions]
    for sol in sol_list:
        if domain_check is not None and not domain_check(sol):
            raise AssertionError(f"{prefix}Solution {sol!r} violates domain constraint for {a!r} = {b!r}")
        residual = a.subs(var, sol) - b.subs(var, sol)
        if not is_equivalent(residual, 0):
            raise AssertionError(
                f"{prefix}Solution {var}={sol!r} does not satisfy {a!r} = {b!r} (residual={residual!r})"
            )


def assert_derivative(
    deriv: Any,
    expr: Any,
    var: sp.Symbol,
    *,
    order: int = 1,
    msg: str = "",
) -> None:
    """Assert ``deriv`` equals ``d^order/d(var)^order (expr)``."""
    expected = sp.diff(_as_expr(expr), var, order)
    assert_equivalent(deriv, expected, msg=msg or f"Derivative order {order} mismatch for {expr!r}")


def assert_antiderivative(
    antideriv: Any,
    integrand: Any,
    var: sp.Symbol,
    *,
    msg: str = "",
) -> None:
    """Assert ``d/d(var) (antideriv)`` is equivalent to ``integrand``."""
    actual_integrand = sp.diff(_as_expr(antideriv), var)
    assert_equivalent(
        actual_integrand,
        _as_expr(integrand),
        msg=msg or f"Antiderivative check failed: d/d{var}({antideriv!r}) != {integrand!r}",
    )


def assert_limit(
    result: Any,
    expr: Any,
    var: sp.Symbol,
    point: Any,
    *,
    direction: str = "+-",
    msg: str = "",
) -> None:
    """Assert ``sp.limit(expr, var, point, dir=direction)`` equals ``result``."""
    expected = sp.limit(_as_expr(expr), var, _as_expr(point), dir=direction)
    res_expr = _as_expr(result)
    if expected == res_expr:
        return
    if expected in (sp.oo, -sp.oo, sp.zoo) or res_expr in (sp.oo, -sp.oo, sp.zoo):
        prefix = f"{msg}: " if msg else ""
        raise AssertionError(f"{prefix}Limit mismatch: expected {expected!r}, got {res_expr!r}")
    assert_equivalent(res_expr, expected, msg=msg or f"Limit mismatch at {var}->{point}")


def assert_factored_form(factored: Any, original: Any, *, msg: str = "") -> None:
    """Assert ``factored`` expands to ``original`` and is a product/power when non-atomic."""
    f_expr = _as_expr(factored)
    o_expr = _as_expr(original)
    prefix = f"{msg}: " if msg else ""
    assert_equivalent(sp.expand(f_expr), sp.expand(o_expr), msg=f"{prefix}Factored form does not match original")
    if isinstance(f_expr, sp.Add) and sp.factor(o_expr) != o_expr:
        raise AssertionError(f"{prefix}Expected factored form, got unfactored sum {f_expr!r}")


def assert_reduced_rational(num: int, den: int, *, msg: str = "") -> None:
    """Assert integer fraction ``num / den`` has positive denominator and gcd == 1."""
    prefix = f"{msg}: " if msg else ""
    if den <= 0:
        raise AssertionError(f"{prefix}Denominator must be positive, got {num}/{den}")
    if math.gcd(abs(int(num)), int(den)) != 1:
        raise AssertionError(f"{prefix}Fraction {num}/{den} is not reduced (gcd={math.gcd(abs(int(num)), int(den))})")


def _integer_root_base(n: int) -> int | None:
    """Return smallest integer g >= 2 such that n == g**k for some integer k >= 1, else None."""
    if n < 2:
        return None
    for k in range(int(math.log2(n)), 0, -1):
        g = round(n ** (1.0 / k))
        for cand in (g - 1, g, g + 1):
            if cand >= 2 and cand ** k == n:
                return cand
    return n


def assert_no_common_integer_root(a: int, b: int, *, msg: str = "") -> None:
    """Assert integers a >= 2 and b >= 2 are NOT powers of the same integer g >= 2 (e.g. 9 and 27)."""
    prefix = f"{msg}: " if msg else ""
    if a < 2 or b < 2:
        raise AssertionError(f"{prefix}Expected integers >= 2, got a={a}, b={b}")
    ra = _integer_root_base(int(a))
    rb = _integer_root_base(int(b))
    if ra is not None and ra == rb:
        raise AssertionError(
            f"{prefix}Integers {a} and {b} share common integer root {ra} (log_{a}({b}) simplifies to a rational)"
        )


def _ast_depth(expr: sp.Basic) -> int:
    if not expr.args:
        return 0
    return 1 + max(_ast_depth(arg) for arg in expr.args)


def expr_complexity(expr: Any) -> dict[str, Any]:
    """Return deterministic SymPy AST complexity metrics for difficulty monotonicity checks."""
    e = _as_expr(expr)
    ops = int(sp.count_ops(e))
    depth = _ast_depth(e)
    free_syms = sorted(s.name for s in e.free_symbols)
    has_fraction = any(
        (isinstance(node, sp.Rational) and node.q != 1)
        or (isinstance(node, sp.Pow) and isinstance(node.exp, sp.Number) and node.exp < 0)
        for node in sp.preorder_traversal(e)
    )
    has_radical = any(
        isinstance(node, sp.Pow) and isinstance(node.exp, sp.Rational) and node.exp.q != 1
        for node in sp.preorder_traversal(e)
    )
    has_transcendental = any(
        isinstance(node, (sp.log, sp.exp, sp.sin, sp.cos, sp.tan, sp.cot, sp.sec, sp.csc, sp.asin, sp.acos, sp.atan))
        for node in sp.preorder_traversal(e)
    )
    return {
        "ops": ops,
        "depth": depth,
        "atoms": len(e.atoms()),
        "free_symbols": free_syms,
        "has_fraction": has_fraction,
        "has_radical": has_radical,
        "has_transcendental": has_transcendental,
    }
