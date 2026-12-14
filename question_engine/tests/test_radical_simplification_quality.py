"""Regression and SymPy CAS verification tests for radical_simplification across Geo, A1, and A2."""

from __future__ import annotations

import math
import re

import pytest
import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.core.base import QUESTION_TYPES
from question_engine.ml.effort import score_effort
from question_engine.types.algebra_1.radical_expressions.radical_simplification import (
    RadicalSpec,
    _factor_nth_power,
    simplify_radical_spec,
)
from question_engine.verification.cas import assert_equivalent, assert_reduced_rational
from scripts.ci_pr_samples import prompt_skeleton, validate_latex_python
from scripts.quality_queue import run_quality_scan

ALL_RADICAL_SIMP_TYPES = (
    "geo_review_simplifying_square_roots",
    "radical_simplification",
    "a2_radical_functions_and_rational_exponents_simplifying_radicals",
)


def _spec_to_sympy(spec: RadicalSpec) -> sp.Expr:
    idx = spec.index
    if idx % 2 == 0:
        x = sp.Symbol("x", positive=True)
        y = sp.Symbol("y", positive=True)
        rad_inner = sp.Rational(spec.a, spec.b) * (x**spec.px) * (y**spec.py) / (y**spec.qy)
        rad_expr = sp.root(rad_inner, idx)
    else:
        x = sp.Symbol("x", real=True)
        y = sp.Symbol("y", positive=True) if spec.qy > 0 else sp.Symbol("y", real=True)
        num_part = sp.Integer(spec.a) * (x**spec.px) * (y**spec.py)
        den_part = sp.Integer(spec.b) * (y**spec.qy)
        rad_expr = sp.real_root(num_part / den_part, idx)
    return sp.Rational(spec.c_num, spec.c_den) * rad_expr


def _simplified_to_sympy(spec: RadicalSpec) -> sp.Expr:
    simp = simplify_radical_spec(spec)
    idx = simp.index
    if idx % 2 == 0:
        x = sp.Symbol("x", positive=True)
        y = sp.Symbol("y", positive=True)
        rad_expr = sp.root(sp.Integer(simp.a_in) * (x**simp.x_in) * (y**simp.y_in), idx)
    else:
        x = sp.Symbol("x", real=True)
        y = sp.Symbol("y", positive=True) if spec.qy > 0 else sp.Symbol("y", real=True)
        rad_expr = sp.real_root(sp.Integer(simp.a_in) * (x**simp.x_in) * (y**simp.y_in), idx)
    outer_vars = (x**simp.x_out) * (y**simp.y_out) / (y**simp.y_den_out)
    return sp.Rational(simp.out_num, simp.out_den) * outer_vars * rad_expr


def _answer_latex_to_sympy(answer_latex: str, *, even_index: bool, has_qy: bool) -> sp.Expr:
    """Parse canonical answer_latex independently to verify rendered string matches SymPy."""
    s = answer_latex.strip()
    sign = -1 if s.startswith("-") else 1
    if sign == -1:
        s = s[1:].strip()

    if even_index:
        x = sp.Symbol("x", positive=True)
        y = sp.Symbol("y", positive=True)
    else:
        x = sp.Symbol("x", real=True)
        y = sp.Symbol("y", positive=True) if has_qy else sp.Symbol("y", real=True)

    def _parse_mono(tok: str) -> sp.Expr:
        t = tok.strip()
        if not t:
            return sp.Integer(1)
        m_num = re.match(r"^(\d+)", t)
        coef = sp.Integer(int(m_num.group(1))) if m_num else sp.Integer(1)
        rest = t[m_num.end() :] if m_num else t
        val = coef
        for var_name, sym in (("x", x), ("y", y)):
            vm = re.search(rf"{var_name}(?:\^\{{(\d+)\}})?", rest)
            if vm:
                exp = int(vm.group(1)) if vm.group(1) else 1
                val *= sym**exp
        return val

    def _parse_num_side(part: str) -> sp.Expr:
        rad_idx = part.find(r"\sqrt")
        if rad_idx == -1:
            return _parse_mono(part)
        prefix = part[:rad_idx]
        rad_part = part[rad_idx:]
        m_rad = re.match(r"^\\sqrt(?:\[(\d+)\])?\{(.+)\}$", rad_part)
        assert m_rad, f"Unexpected radical syntax in answer: {answer_latex!r}"
        idx = int(m_rad.group(1)) if m_rad.group(1) else 2
        inner = _parse_mono(m_rad.group(2))
        rad_expr = sp.root(inner, idx) if idx % 2 == 0 else sp.real_root(inner, idx)
        return _parse_mono(prefix) * rad_expr

    if s.startswith(r"\frac{"):
        # Extract top-level \frac{num}{den} using brace matching.
        depth = 0
        split_idx = -1
        for i in range(len(r"\frac"), len(s)):
            if s[i] == "{":
                depth += 1
            elif s[i] == "}":
                depth -= 1
                if depth == 0:
                    split_idx = i
                    break
        assert split_idx != -1, f"Unbalanced frac in {answer_latex!r}"
        num_str = s[len(r"\frac{") : split_idx]
        den_str = s[split_idx + 2 : -1]
        expr = _parse_num_side(num_str) / _parse_mono(den_str)
    else:
        expr = _parse_num_side(s)

    return sign * expr


@pytest.mark.parametrize("type_id", ALL_RADICAL_SIMP_TYPES)
def test_sympy_correctness_and_simplification_across_non_grid_d(type_id: str) -> None:
    d_values = (0.0, 2.3, 6.7, 11.4, 15.8, 19.2, 23.9, 25.0)
    for d in d_values:
        for seed in (17, 202, 919):
            qs = _generate_for_type(
                type_id,
                {"difficulty": d, "seed": seed, "count": 1, "include_answer_key": True},
            )
            assert len(qs) == 1
            q = qs[0]
            assert q.prompt_latex and q.answer_latex
            assert validate_latex_python(q.prompt_latex) is None
            assert validate_latex_python(q.answer_latex) is None
            assert r"\sqrt" in q.prompt_latex
            assert "cost_pad" not in (q.metadata or {})

            raw_spec = (q.metadata or {}).get("radical_spec")
            assert isinstance(raw_spec, dict)
            spec = RadicalSpec(**raw_spec)
            simp = simplify_radical_spec(spec)

            # Simplified form checks: no unextracted nth power, reduced fraction, no radical in den.
            outer_rem, _ = _factor_nth_power(simp.a_in, simp.index)
            assert outer_rem == 1, (type_id, d, spec, simp)
            assert simp.x_in < simp.index and simp.y_in < simp.index
            assert_reduced_rational(simp.out_num, simp.out_den)
            if r"\frac" in q.answer_latex:
                den_part = q.answer_latex.rsplit("{", 1)[-1]
                assert r"\sqrt" not in den_part, q.answer_latex

            prompt_sym = _spec_to_sympy(spec)
            simp_sym = _simplified_to_sympy(spec)
            ans_sym = _answer_latex_to_sympy(
                q.answer_latex,
                even_index=(spec.index % 2 == 0),
                has_qy=(spec.qy > 0),
            )
            assert_equivalent(prompt_sym, simp_sym, msg=f"{type_id} D={d} seed={seed}")
            assert_equivalent(prompt_sym, ans_sym, msg=f"{type_id} D={d} seed={seed} rendered")


def test_prerequisite_and_course_scope_boundaries() -> None:
    # Geometry review: square roots only, numeric only (no variables, no higher indices).
    for d in (0.5, 6.2, 12.8, 18.4, 24.5):
        qs = _generate_for_type(
            "geo_review_simplifying_square_roots",
            {"difficulty": d, "seed": 500 + int(d * 10), "count": 8, "include_answer_key": True},
        )
        for q in qs:
            assert r"\sqrt[" not in q.prompt_latex
            assert "x" not in q.prompt_latex and "y" not in q.prompt_latex
            assert (q.metadata or {}).get("radical_index") == 2

    # Algebra 1: square roots only (no cube/nth roots), introduces variables at mid/high D.
    a1_vars_seen = False
    for d in (0.5, 6.2, 12.8, 18.4, 24.5):
        qs = _generate_for_type(
            "radical_simplification",
            {"difficulty": d, "seed": 600 + int(d * 10), "count": 8, "include_answer_key": True},
        )
        for q in qs:
            assert r"\sqrt[" not in q.prompt_latex
            assert (q.metadata or {}).get("radical_index") == 2
            if d >= 10.0 and ("x" in q.prompt_latex or "y" in q.prompt_latex):
                a1_vars_seen = True
    assert a1_vars_seen

    # Algebra 2: spans square roots AND higher-index radicals (cube/4th/5th roots), no rational exponents.
    a2_indices: set[int] = set()
    for d in (1.0, 7.5, 14.0, 21.5):
        qs = _generate_for_type(
            "a2_radical_functions_and_rational_exponents_simplifying_radicals",
            {"difficulty": d, "seed": 700 + int(d * 10), "count": 10, "include_answer_key": True},
        )
        for q in qs:
            a2_indices.add(int((q.metadata or {}).get("radical_index", 2)))
            assert "^{1/" not in q.prompt_latex
    assert 2 in a2_indices and 3 in a2_indices and any(i >= 4 for i in a2_indices), a2_indices


@pytest.mark.parametrize("type_id", ALL_RADICAL_SIMP_TYPES)
def test_smooth_d_progression_and_no_trivial_high_d(type_id: str) -> None:
    low_efforts: list[float] = []
    high_efforts: list[float] = []
    for seed in range(10, 22):
        q_lo = _generate_for_type(
            type_id, {"difficulty": 1.0, "seed": seed, "count": 1, "include_answer_key": True}
        )[0]
        q_hi = _generate_for_type(
            type_id, {"difficulty": 21.0, "seed": seed, "count": 1, "include_answer_key": True}
        )[0]
        e_lo, _ = score_effort(type_id, q_lo.prompt_latex, q_lo.answer_latex or "")
        e_hi, _ = score_effort(type_id, q_hi.prompt_latex, q_hi.answer_latex or "")
        assert e_lo is not None and e_hi is not None
        low_efforts.append(float(e_lo))
        high_efforts.append(float(e_hi))

        # At D >= 15, must never emit a trivial single-step numeric \sqrt{n}.
        spec_hi = RadicalSpec(**(q_hi.metadata or {})["radical_spec"])
        is_trivial_sqrt = (
            spec_hi.index == 2
            and spec_hi.b == 1
            and spec_hi.c_num == 1
            and spec_hi.c_den == 1
            and spec_hi.px == 0
            and spec_hi.py == 0
            and spec_hi.qy == 0
        )
        assert not is_trivial_sqrt, (type_id, q_hi.prompt_latex)

    assert sum(high_efforts) / len(high_efforts) > sum(low_efforts) / len(low_efforts) + 2.5


@pytest.mark.parametrize("type_id", ALL_RADICAL_SIMP_TYPES)
def test_batch_variety_and_determinism(type_id: str) -> None:
    for d in (0, 7, 13, 21):
        qs1 = _generate_for_type(
            type_id, {"difficulty": d, "seed": 4242, "count": 6, "include_answer_key": True}
        )
        qs2 = _generate_for_type(
            type_id, {"difficulty": d, "seed": 4242, "count": 6, "include_answer_key": True}
        )
        assert [(q.prompt_latex, q.answer_latex, q.metadata.get("form_id")) for q in qs1] == [
            (q.prompt_latex, q.answer_latex, q.metadata.get("form_id")) for q in qs2
        ]
        prompts = {q.prompt_latex for q in qs1}
        assert len(prompts) >= 5, (type_id, d, prompts)
        if d >= 7:
            skels = {prompt_skeleton(q.prompt_latex) for q in qs1}
            assert len(skels) >= 3, (type_id, d, skels)


def test_explicit_settings_compatibility() -> None:
    # Irreducible radicals when require_simplifiable=False.
    qs_irr = QUESTION_TYPES["radical_simplification"].generate(
        {"difficulty": 0, "seed": 77, "count": 4, "require_simplifiable": False, "include_answer_key": True}
    )
    assert len(qs_irr) == 4
    for q in qs_irr:
        assert q.answer_latex == q.prompt_latex

    # Explicit radical_index=3 on A2 stays on cube roots.
    qs_cube = _generate_for_type(
        "a2_radical_functions_and_rational_exponents_simplifying_radicals",
        {"difficulty": 12, "seed": 88, "count": 5, "radical_index": 3, "include_answer_key": True},
    )
    for q in qs_cube:
        assert (q.metadata or {}).get("radical_index") == 3
        assert r"\sqrt[3]" in q.prompt_latex


def test_zero_quality_queue_defects_across_salts() -> None:
    from question_engine.core.registry import TYPE_CATALOG

    entries = [e for e in TYPE_CATALOG if e.id in set(ALL_RADICAL_SIMP_TYPES)]
    for salt in ("reg-test-salt-a", "reg-test-salt-b"):
        report = run_quality_scan(entries=entries, seed_salt=salt, num_seeds=4)
        assert report["flagged_types_count"] == 0, report
        assert math.isclose(report["health_pct"], 100.0)
