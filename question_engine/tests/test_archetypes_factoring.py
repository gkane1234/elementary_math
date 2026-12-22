"""Comprehensive SymPy CAS, unified Challenge-Graph v2, 5-region, and research-property tests."""

from __future__ import annotations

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
    FACTORING_ARCHETYPES,
    FACTORING_MODIFIERS,
    FACTORING_TOPIC_SPECS,
    GLOBAL_ARCHETYPE_REGISTRY,
    audit_archetype,
    audit_cross_topic_region_shift,
    audit_topic_regions,
    generate_for_topic_from_archetypes,
    score_challenge_graph,
)
from question_engine.archetypes.factoring import build_monomial_gcf_instance
from question_engine.archetypes.schema import QuestionInstance

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_SYMS = {name: sp.Symbol(name) for name in ("x", "y", "t", "n", "m", "p", "q", "u", "v", "a", "b", "r", "s")}
_SYMS["i"] = sp.I

_REMOVED_NUM_ARCHETYPES = frozenset({
    "num_divisibility_and_factor_pairs",
    "num_prime_factorization",
    "num_gcf_integers",
    "num_lcm_integers",
    "num_gcf_lcm_word_problem",
})
_REMOVED_NUM_TOPICS = frozenset({
    "pa_divisibility",
    "g6_factoring",
    "pa_factoring",
    "g6_greatest_common_factor",
    "pa_greatest_common_factor",
    "g6_least_common_multiple",
    "g6_gcf_and_lcm_word_problems",
})


def _latex_to_sympy(tex: str) -> sp.Expr:
    """Convert clean textbook LaTeX math from factoring archetypes to a SymPy Expr."""
    s = str(tex or "").strip()
    s = s.replace(r"\left(", "(").replace(r"\right)", ")")
    s = s.replace(r"\cdot", "*")
    # Convert ^{...} -> ^(...) first so \frac numerators have no nested braces.
    s = re.sub(r"\^\{([^{}]+)\}", r"^(\1)", s)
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
    """Independent SymPy mathematical oracle for all 19 Factoring archetypes."""
    aid = inst.archetype_id
    p_txt = inst.prompt_text
    p_tex = inst.prompt_latex
    a_tex = inst.answer_latex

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
        content, flist = sp.factor_list(prompt_expr)
        assert abs(int(content)) == 1 and len(flist) == 1 and flist[0][1] == 1, (
            f"Claimed Prime but factors as {sp.factor(prompt_expr)}: {p_tex}"
        )
        return
    ans_expr = _latex_to_sympy(a_tex)
    assert sp.expand(prompt_expr - ans_expr) == 0, f"Expansion mismatch: {p_tex} != {a_tex}"


def test_registry_has_19_factoring_archetypes_7_modifiers_17_topics_and_no_num_items() -> None:
    arch_ids = {a.archetype_id for a in FACTORING_ARCHETYPES}
    topic_ids = {s.type_id for s in FACTORING_TOPIC_SPECS}
    assert len(FACTORING_ARCHETYPES) == 19
    assert len(FACTORING_MODIFIERS) == 7
    assert len(FACTORING_TOPIC_SPECS) == 17
    assert len(GLOBAL_ARCHETYPE_REGISTRY.all_archetypes(domain="factoring")) == 19
    assert not (arch_ids & _REMOVED_NUM_ARCHETYPES)
    assert not (topic_ids & _REMOVED_NUM_TOPICS)
    for tid in _REMOVED_NUM_TOPICS:
        assert not GLOBAL_ARCHETYPE_REGISTRY.has_topic(tid)
    for mod in FACTORING_MODIFIERS:
        assert GLOBAL_ARCHETYPE_REGISTRY.get_modifier(mod.modifier_id) == mod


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


@pytest.mark.parametrize("type_id", GLOBAL_ARCHETYPE_REGISTRY.all_topics(domain="factoring"))
def test_every_factoring_topic_passes_5_region_harness(type_id: str) -> None:
    res = audit_topic_regions(type_id, draws_per_region=5)
    assert res.passed, f"{type_id} failed 5-region audit: {res.errors}"


def test_property_1_cue_opacity_strips_hint_and_raises_score() -> None:
    arch = GLOBAL_ARCHETYPE_REGISTRY.get_archetype("poly_factor_grouping_2x2")
    assert arch.generator_fn is not None
    cued = arch.generator_fn(0.4, frozenset(), random.Random(2026), {"_prompt_branching_factor": 1})
    mixed = arch.generator_fn(0.4, frozenset(), random.Random(2026), {"_prompt_branching_factor": 5})

    assert "by grouping" in cued.prompt_text.lower()
    assert "by grouping" not in mixed.prompt_text.lower()
    bd_cued = score_challenge_graph(cued.graph, learner_stage=4)
    bd_mixed = score_challenge_graph(mixed.graph, learner_stage=4)
    assert "recog:strategy_selection" not in bd_cued.active_recognitions
    assert "recog:strategy_selection" in bd_mixed.active_recognitions
    assert bd_mixed.s_total > bd_cued.s_total + 3.0


def test_property_2_unit_gcf_remainder_misconception_trap() -> None:
    x = sp.Symbol("x")
    inst_trap = build_monomial_gcf_instance(x + 1, sp.Integer(3), x=x, branching_factor=1)
    inst_clean = build_monomial_gcf_instance(x + 4, sp.Integer(3), x=x, branching_factor=1)
    bd_trap = score_challenge_graph(inst_trap.graph, learner_stage=4)
    bd_clean = score_challenge_graph(inst_clean.graph, learner_stage=4)

    assert "trap:unit_gcf_remainder" in bd_trap.active_traps
    assert "trap:unit_gcf_remainder" not in bd_clean.active_traps
    assert bd_trap.s_total > bd_clean.s_total + 2.0


def test_property_3_chunking_decay_and_cross_topic_region_shift() -> None:
    arch_monic = GLOBAL_ARCHETYPE_REGISTRY.get_archetype("poly_factor_trinomial_monic")
    assert arch_monic.generator_fn is not None
    inst = arch_monic.generator_fn(0.5, frozenset(), random.Random(99), {})
    s4 = score_challenge_graph(inst.graph, learner_stage=4).s_total
    s5 = score_challenge_graph(inst.graph, learner_stage=5).s_total
    s6 = score_challenge_graph(inst.graph, learner_stage=6).s_total
    assert s4 > s5 > s6

    shift = audit_cross_topic_region_shift(
        "quadratic_factoring",
        "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
        archetype_id="poly_factor_trinomial_monic",
    )
    assert shift["passed"], shift

    # Alg 1 easy monomial GCF drops to too_easy inside Algebra 2 all-techniques.
    arch_gcf = GLOBAL_ARCHETYPE_REGISTRY.get_archetype("poly_factor_monomial_gcf")
    assert arch_gcf.generator_fn is not None
    a2_all = GLOBAL_ARCHETYPE_REGISTRY.get_topic_spec("a2_polynomial_functions_factoring_all_techniques")
    gcf_inst = arch_gcf.generator_fn(
        0.0, frozenset(), random.Random(7), {"_prompt_branching_factor": a2_all.prompt_branching_factor}
    )
    assert a2_all.classify_instance(gcf_inst) == "too_easy"


def test_property_4_step_local_paper_offloading_no_long_range_edges() -> None:
    arch = GLOBAL_ARCHETYPE_REGISTRY.get_archetype("poly_factor_trinomial_nonmonic")
    assert arch.generator_fn is not None
    inst = arch.generator_fn(
        0.6, frozenset({"mod_pull_monomial_gcf"}), random.Random(1234), {}
    )
    nodes_by_id = {n.node_id: n for n in inst.graph.nodes}
    step0_ids = {n.node_id for n in inst.graph.nodes if n.step_index == 0}
    step1_ids = {n.node_id for n in inst.graph.nodes if n.step_index == 1}
    step1_comp_ids = {nid for nid in step1_ids if nodes_by_id[nid].kind == "computation"}

    assert "concept:factor_out_gcf" in step0_ids
    assert "concept:nonmonic_trinomial" in step1_ids
    assert "op:ac_product" in step1_comp_ids
    assert "op:factor_pair_search" in step1_comp_ids

    cross_edges = [
        e for e in inst.graph.edges
        if (e.u in step0_ids and e.v in step1_ids) or (e.u in step1_ids and e.v in step0_ids)
    ]
    assert len(cross_edges) == 1
    assert abs(cross_edges[0].rho - 0.35) < 1e-6
    for e in cross_edges:
        assert e.u not in step1_comp_ids and e.v not in step1_comp_ids


def test_prime_irreducible_enabled_by_default_and_cleanly_opt_out() -> None:
    default_prime_hits = 0
    for seed in range(100, 170):
        qs = generate_for_topic_from_archetypes(
            "quadratic_factoring",
            {"region": "hard", "count": 3, "seed": seed, "include_answer_key": True},
        )
        for q in qs:
            if "mod_prime_irreducible" in (q.metadata or {}).get("modifiers", []):
                default_prime_hits += 1
    assert default_prime_hits >= 1, "Expected mod_prime_irreducible to appear by default"

    for reg in ("easy", "medium", "hard"):
        for seed in range(100, 130):
            qs = generate_for_topic_from_archetypes(
                "quadratic_factoring",
                {
                    "region": reg,
                    "count": 3,
                    "seed": seed,
                    "include_answer_key": True,
                    "allow_prime_irreducible": False,
                },
            )
            assert len(qs) == 3
            for q in qs:
                assert "mod_prime_irreducible" not in (q.metadata or {}).get("modifiers", [])
                assert q.answer_latex != r"\text{Prime}"


def test_live_api_opt_in_dispatch_works_for_regions_and_legacy_difficulty() -> None:
    for tid in (
        "quadratic_factoring",
        "polynomial_factoring_general_strategy",
        "a2_polynomial_functions_conjugate_roots_and_factoring",
        "a2_polynomial_functions_factoring_all_techniques",
    ):
        for reg in ("easy", "medium", "hard"):
            qs = _generate_for_type(
                tid,
                {
                    "region": reg,
                    "count": 4,
                    "seed": 4242,
                    "include_answer_key": True,
                    "use_archetype_engine": True,
                },
            )
            assert len(qs) == 4
            assert len({q.prompt_latex for q in qs}) == 4
            for q in qs:
                meta = q.metadata or {}
                assert meta.get("engine") == "challenge_graph_v2"
                assert meta.get("region") == reg
                assert "s_difficulty" in meta
                assert "challenge_graph" in meta
                if tid == "a2_polynomial_functions_conjugate_roots_and_factoring":
                    assert "i" in (q.answer_latex or "")

    # Precalculus fractional-exponent view is registered in the archetype engine (not legacy QUESTION_TYPES).
    for reg in ("easy", "medium", "hard"):
        qs = generate_for_topic_from_archetypes(
            "pc_factoring_fractional_exponents",
            {
                "region": reg,
                "count": 4,
                "seed": 4242,
                "include_answer_key": True,
            },
        )
        assert len(qs) == 4
        assert len({q.prompt_latex for q in qs}) == 4
        for q in qs:
            meta = q.metadata or {}
            assert meta.get("engine") == "challenge_graph_v2"
            assert meta.get("region") == reg
            assert "s_difficulty" in meta
            assert "challenge_graph" in meta

    # Legacy difficulty slider mapping (0..25 -> easy | medium | hard).
    for d_val, expected_reg in ((3, "easy"), (12, "medium"), (22, "hard")):
        qs = _generate_for_type(
            "quadratic_factoring",
            {
                "difficulty": d_val,
                "count": 3,
                "seed": 5150,
                "include_answer_key": True,
                "use_archetype_engine": True,
            },
        )
        assert len(qs) == 3
        for q in qs:
            assert (q.metadata or {}).get("region") == expected_reg
