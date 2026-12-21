"""Comprehensive SymPy CAS, Course-Lens, modifier, and coverage tests for the Factoring archetype pilot."""

from __future__ import annotations

import math
import random
import re

import pytest
import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.archetypes import (
    COURSE_LENSES,
    FACTORING_ARCHETYPES,
    FACTORING_MODIFIERS,
    GLOBAL_ARCHETYPE_REGISTRY,
    audit_archetype,
    audit_course_lens_separation,
    audit_topic_coverage,
    generate_for_topic_from_archetypes,
)
from question_engine.archetypes.schema import QuestionInstance

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_SYMS = {name: sp.Symbol(name) for name in ("x", "y", "t", "n", "m", "p", "q", "u", "v", "a", "b", "r", "s")}
_SYMS["i"] = sp.I


def _latex_to_sympy(tex: str) -> sp.Expr:
    """Convert clean textbook LaTeX math from factoring archetypes to a SymPy Expr."""
    s = str(tex or "").strip()
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\cdot", "*")
    # Convert ^{...} -> ^(...) first so \frac numerators have no nested braces.
    s = re.sub(r"\^\{([^{}]+)\}", r"^(\1)", s)
    # Convert \frac{A}{B} -> ((A)/(B))
    while r"\frac{" in s:
        m = re.search(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", s)
        if not m:
            break
        s = s[: m.start()] + f"(({m.group(1)})/({m.group(2)}))" + s[m.end() :]
    s = s.replace("{", "(").replace("}", ")")
    return parse_expr(s, local_dict=_SYMS, transformations=_TRANSFORMS)


def _extract_poly_after_colon(prompt_latex: str) -> str:
    m = re.search(r"\\text\{[^}]*:\s*\}\s*(.+)$", prompt_latex)
    assert m is not None, f"Could not extract expression from: {prompt_latex!r}"
    return m.group(1).strip()


def _verify_factoring_instance_cas(inst: QuestionInstance) -> None:
    """Independent SymPy/number-theory mathematical oracle for all 24 Factoring archetypes."""
    aid = inst.archetype_id
    p_txt = inst.prompt_text
    p_tex = inst.prompt_latex
    a_tex = inst.answer_latex

    if aid == "num_divisibility_and_factor_pairs":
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
        return

    if aid == "num_prime_factorization":
        n = int(re.findall(r"\d+", p_txt)[0])
        val = int(sp.simplify(_latex_to_sympy(a_tex)))
        assert val == n, (p_txt, a_tex, val)
        return

    if aid == "num_gcf_integers":
        nums = [int(x) for x in re.findall(r"\d+", p_txt)]
        assert int(a_tex) == math.gcd(*nums), (p_txt, a_tex)
        return

    if aid == "num_lcm_integers":
        nums = [int(x) for x in re.findall(r"\d+", p_txt)]
        assert int(a_tex) == math.lcm(*nums), (p_txt, a_tex)
        return

    if aid == "num_gcf_lcm_word_problem":
        nums = [int(x) for x in re.findall(r"\d+", p_txt)]
        if "gcf" in inst.sub_form:
            assert int(a_tex) == math.gcd(*nums), (p_txt, a_tex)
        else:
            assert int(a_tex) == math.lcm(*nums), (p_txt, a_tex)
        return

    if aid == "poly_gcf_monomial_list":
        body = re.sub(r"^\\text\{Find the greatest common factor of \}\s*", "", p_tex).rstrip(".")
        monos = [_latex_to_sympy(part.strip()) for part in body.split(",")]
        expected = monos[0]
        for m in monos[1:]:
            expected = sp.gcd(expected, m)
        got = _latex_to_sympy(a_tex)
        assert sp.simplify(got - expected) == 0, (p_tex, a_tex, expected)
        return

    if aid == "poly_factor_given_factor_theorem":
        m = re.search(r"is a factor of \}\s*(.+?)\\text\{,", p_tex)
        assert m is not None, p_tex
        prompt_expr = _latex_to_sympy(m.group(1))
        ans_expr = _latex_to_sympy(a_tex)
        assert sp.expand(prompt_expr - ans_expr) == 0, (p_tex, a_tex)
        return

    if aid == "poly_factor_over_complex_conjugates":
        prompt_expr = _latex_to_sympy(_extract_poly_after_colon(p_tex))
        ans_expr = _latex_to_sympy(a_tex)
        assert sp.expand(prompt_expr - ans_expr) == 0, (p_tex, a_tex)
        assert "i" in a_tex, f"Expected complex factors in {a_tex!r}"
        return

    if aid == "expr_factor_fractional_negative_exponents":
        prompt_expr = _latex_to_sympy(_extract_poly_after_colon(p_tex))
        ans_expr = _latex_to_sympy(a_tex)
        # Verify symbolic equality at a positive test point away from poles.
        free = sorted(prompt_expr.free_symbols, key=str)
        assert len(free) == 1
        val_diff = complex(sp.N((prompt_expr - ans_expr).subs(free[0], sp.Rational(17, 3))))
        assert abs(val_diff) < 1e-9, (p_tex, a_tex, val_diff)
        return

    if aid in (
        "eq_zero_product_already_factored",
        "eq_solve_quadratic_by_factoring",
        "eq_solve_higher_degree_by_factoring",
    ):
        if "Find the zeros of" in p_tex:
            m = re.search(r"f\(([a-z])\)\s*=\s*(.+)\.$", p_tex)
            assert m is not None, p_tex
            var = _SYMS[m.group(1)]
            eq_expr = _latex_to_sympy(m.group(2))
        else:
            body = _extract_poly_after_colon(p_tex)
            lhs_s, rhs_s = body.split("=", 1)
            eq_expr = sp.expand(_latex_to_sympy(lhs_s) - _latex_to_sympy(rhs_s))
            vars_in = sorted(eq_expr.free_symbols, key=str)
            assert len(vars_in) == 1
            var = vars_in[0]
        expected_roots = {sp.simplify(r) for r in sp.solve(eq_expr, var)}
        parsed_roots = set()
        for part in a_tex.split(","):
            _, rhs = part.split("=", 1)
            parsed_roots.add(sp.simplify(_latex_to_sympy(rhs)))
        assert parsed_roots == expected_roots, (p_tex, a_tex, expected_roots)
        return

    if aid == "eq_factoring_word_problem":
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
        return

    # All standard polynomial factoring archetypes (Tier B, C, D)
    prompt_expr = _latex_to_sympy(_extract_poly_after_colon(p_tex))
    if a_tex == r"\text{Prime}":
        # Verify genuinely irreducible over Z (single factor of multiplicity 1, unit content).
        content, flist = sp.factor_list(prompt_expr)
        assert abs(int(content)) == 1 and len(flist) == 1 and flist[0][1] == 1, (
            f"Claimed Prime but factors as {sp.factor(prompt_expr)}: {p_tex}"
        )
        return
    ans_expr = _latex_to_sympy(a_tex)
    assert sp.expand(prompt_expr - ans_expr) == 0, f"Expansion mismatch: {p_tex} != {a_tex}"


@pytest.mark.parametrize("arch", FACTORING_ARCHETYPES, ids=lambda a: a.archetype_id)
def test_every_factoring_archetype_passes_micro_harness_and_sympy_cas(arch) -> None:
    res = audit_archetype(
        arch,
        verify_fn=_verify_factoring_instance_cas,
        num_draws=18,
        min_unique=12,
        test_modifiers=True,
    )
    assert res.passed, f"{arch.archetype_id} failed micro-harness: {res.errors}"


def test_all_24_archetypes_and_7_modifiers_registered() -> None:
    assert len(FACTORING_ARCHETYPES) == 24
    assert len(FACTORING_MODIFIERS) == 7
    assert len(GLOBAL_ARCHETYPE_REGISTRY.all_archetypes(domain="factoring")) == 24
    for mod in FACTORING_MODIFIERS:
        assert GLOBAL_ARCHETYPE_REGISTRY.get_modifier(mod.modifier_id) == mod


@pytest.mark.parametrize("type_id", GLOBAL_ARCHETYPE_REGISTRY.all_topics(domain="factoring"))
def test_every_factoring_topic_passes_coverage_harness(type_id: str) -> None:
    res = audit_topic_coverage(type_id, d_ladder=(0, 5, 10, 15, 20, 25), draws_per_d=5)
    assert res.passed, f"{type_id} failed coverage audit: {res.errors}"


def test_course_lens_scales_same_archetype_across_courses_and_enforces_ceilings() -> None:
    # 1. Exact same monic quadratic projects strictly harder in Algebra 1 than Algebra 2,
    #    and strictly harder in Algebra 2 than Precalculus.
    sep_a1_a2 = audit_course_lens_separation(
        "algebra_1", "algebra_2", archetype_id="poly_factor_trinomial_monic", c_num=2.0
    )
    sep_a2_pc = audit_course_lens_separation(
        "algebra_2", "precalculus", archetype_id="poly_factor_trinomial_monic", c_num=2.0
    )
    assert sep_a1_a2["passed"], sep_a1_a2
    assert sep_a2_pc["passed"], sep_a2_pc

    # 2. Algebra 1 rejects numbers exceeding its max_c_num=6.5 ceiling and blocks A2/Precalc skills.
    alg1_lens = COURSE_LENSES["algebra_1"]
    for d in (15, 20, 25):
        qs = generate_for_topic_from_archetypes(
            "polynomial_factoring_general_strategy",
            {"difficulty": d, "count": 8, "seed": 900 + d, "include_answer_key": True},
        )
        for q in qs:
            meta = q.metadata or {}
            c_num = float(meta["intrinsic_difficulty"]["c_num"])
            assert c_num <= alg1_lens.max_c_num + 0.5, (d, c_num, q.prompt_latex)
            assert not (set(meta["skills_used"]) & set(alg1_lens.forbidden_skills)), meta["skills_used"]


def test_prime_irreducible_enabled_by_default_and_cleanly_opt_out() -> None:
    # Default: mod_prime_irreducible is enabled and appears naturally in high-D general strategy.
    default_prime_hits = 0
    for seed in range(100, 160):
        qs = generate_for_topic_from_archetypes(
            "quadratic_factoring",
            {"difficulty": 18, "count": 3, "seed": seed, "include_answer_key": True},
        )
        for q in qs:
            if "mod_prime_irreducible" in (q.metadata or {}).get("modifiers", []):
                default_prime_hits += 1
    assert default_prime_hits >= 1, "Expected mod_prime_irreducible to appear by default"

    # Opt-out: allow_prime_irreducible=False must emit zero prime/irreducible items.
    for seed in range(100, 160):
        qs = generate_for_topic_from_archetypes(
            "quadratic_factoring",
            {
                "difficulty": 18,
                "count": 3,
                "seed": seed,
                "include_answer_key": True,
                "allow_prime_irreducible": False,
            },
        )
        for q in qs:
            assert "mod_prime_irreducible" not in (q.metadata or {}).get("modifiers", [])
            assert q.answer_latex != r"\text{Prime}"


def test_live_api_opt_in_dispatch_works_for_catalog_factoring_topics() -> None:
    for tid in (
        "g6_gcf_and_lcm_word_problems",
        "quadratic_factoring",
        "polynomial_factoring_general_strategy",
        "a2_polynomial_functions_conjugate_roots_and_factoring",
        "a2_polynomial_functions_factoring_all_techniques",
    ):
        qs = _generate_for_type(
            tid,
            {
                "difficulty": 15,
                "count": 5,
                "seed": 4242,
                "include_answer_key": True,
                "use_archetype_engine": True,
            },
        )
        assert len(qs) == 5
        assert len({q.prompt_latex for q in qs}) == 5
        for q in qs:
            meta = q.metadata or {}
            assert meta.get("engine") == "question_archetype_v1"
            assert "intrinsic_difficulty" in meta
            assert "course_projected_d" in meta
            assert "topic_projected_d" in meta
            if tid == "a2_polynomial_functions_conjugate_roots_and_factoring":
                assert "i" in (q.answer_latex or "")
