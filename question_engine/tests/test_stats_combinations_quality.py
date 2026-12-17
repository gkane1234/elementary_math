"""Targeted quality, SymPy CAS verification, effort parity, and continuous-D regression tests for stats_combinations."""

from __future__ import annotations

import itertools
import random
import re

import pytest
import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.core.registry import get_catalog_entry
from question_engine.frameworks.statistics import CombinationsFramework, _COMBINATION_FORMS
from question_engine.ml.effort import effort_stats_perm_comb, score_effort
from scripts.ci_pr_samples import prompt_skeleton, validate_latex_python
from scripts.quality_queue import run_quality_scan

COMB_TOPICS = (
    "a2_probability_and_statistics_combinations",
    "geo_probability_combinations",
)

LOW_ONLY_FORMS = frozenset({"comb_symbolic_eval", "comb_single_pool_select"})

REQUIRED_META_FIELDS = (
    "form_id",
    "sub_form",
    "context_id",
    "compositional_effort",
    "form_d_cost",
    "math_friction",
)


def _gen_one(type_id: str, d: float, seed: int):
    qs = _generate_for_type(
        type_id,
        {
            "difficulty": d,
            "seed": seed,
            "count": 1,
            "include_answer_key": True,
        },
    )
    assert len(qs) == 1
    return qs[0]


def _recompute_comb_cas(form_id: str, sub_form: str, prompt_text: str) -> sp.Integer:
    """Independently recompute the exact integer answer via SymPy from prompt_text."""
    nums = [int(x) for x in re.findall(r"\d+", prompt_text)]
    b = sp.binomial

    if form_id == "comb_symbolic_eval":
        assert len(nums) == 2, prompt_text
        return sp.Integer(b(nums[0], nums[1]))

    if form_id == "comb_single_pool_select":
        if sub_form == "pair_counting":
            assert len(nums) == 1, prompt_text
            return sp.Integer(b(nums[0], 2))
        n, r = (nums[0], nums[1]) if prompt_text.startswith("From ") else (nums[1], nums[0])
        return sp.Integer(b(n, r))

    if form_id == "comb_multi_term_or_product":
        if sub_form == "arith_combo":
            assert len(nums) == 4, prompt_text
            c1, c2 = b(nums[0], nums[1]), b(nums[2], nums[3])
            if " * " in prompt_text:
                return sp.Integer(c1 * c2)
            if " + " in prompt_text:
                return sp.Integer(c1 + c2)
            if " - " in prompt_text:
                return sp.Integer(c1 - c2)
            if " / " in prompt_text:
                return sp.Integer(sp.Rational(c1, c2))
            raise AssertionError(f"Unknown arith op: {prompt_text}")
        if sub_form == "two_group_product":
            n1, n2, r1, r2 = nums if prompt_text.startswith("From ") else nums[1:]
            return sp.Integer(b(n1, r1) * b(n2, r2))
        if sub_form == "three_group_product":
            n1, n2, n3, r1, r2, r3 = nums
            return sp.Integer(b(n1, r1) * b(n2, r2) * b(n3, r3))
        if sub_form == "cards_product":
            r_tot = nums[0]
            assert r_tot in (3, 4), prompt_text
            if "same suit" in prompt_text:
                return sp.Integer(4 * b(13, r_tot))
            if "consist entirely of " in prompt_text:
                return sp.Integer(b(13, r_tot))
            if "face card" in prompt_text:
                return sp.Integer(b(12, nums[2]) * b(40, nums[3]))
            if "non-" in prompt_text:
                return sp.Integer(b(4, nums[2]) * b(48, nums[3]))
            return sp.Integer(b(13, nums[2]) * b(13, nums[3]))
        raise AssertionError(f"Unknown multi_term sub_form {sub_form!r}: {prompt_text}")

    if form_id == "comb_constrained_selection":
        assert "must include" not in prompt_text.lower(), prompt_text
        if sub_form.startswith("constrained_two_group_"):
            r1, r2, n1, n2 = nums
            if sub_form.endswith("_include"):
                ans_expr = sp.Integer(b(n1 - 1, r1 - 1) * b(n2, r2))
            elif sub_form.endswith("_exclude"):
                ans_expr = sp.Integer(b(n1 - 1, r1) * b(n2, r2))
            elif sub_form.endswith("_inc_exc"):
                ans_expr = sp.Integer(b(n1 - 2, r1 - 1) * b(n2, r2))
            else:
                ans_expr = sp.Integer((b(n1, r1) - b(n1 - 2, r1 - 2)) * b(n2, r2))
            assert int(ans_expr) >= 3
            return ans_expr
        n, r = (nums[0], nums[1]) if prompt_text.startswith("From ") else (nums[1], nums[0])
        if "include both" in prompt_text and "exclude " in prompt_text:
            ans_expr = sp.Integer(b(n - 3, r - 2))
        elif "include " in prompt_text and "exclude " in prompt_text:
            ans_expr = sp.Integer(b(n - 2, r - 1))
        elif "include both" in prompt_text:
            ans_expr = sp.Integer(b(n - 2, r - 2))
        elif "neither" in prompt_text:
            ans_expr = sp.Integer(b(n - 2, r))
        elif "cannot both" in prompt_text:
            ans_expr = sp.Integer(b(n, r) - b(n - 2, r - 2))
        elif "exclude " in prompt_text:
            ans_expr = sp.Integer(b(n - 1, r))
        else:
            ans_expr = sp.Integer(b(n - 1, r - 1))
        assert int(ans_expr) >= 3, f"Degenerate constrained answer {ans_expr}: {prompt_text}"
        return ans_expr

    if form_id == "comb_course_bridge":
        if sub_form == "comb_geo_polygon_circle":
            n = nums[0]
            if "diagonals" in prompt_text:
                return sp.Integer(b(n, 2) - n)
            if "chords connect" in prompt_text:
                return sp.Integer(b(n, 2))
            if "triangles" in prompt_text:
                return sp.Integer(b(n, 3))
            return sp.Integer(b(n, 4))
        if sub_form == "comb_geo_collinear":
            n, k = nums[0], nums[1]
            return sp.Integer(b(n, 3) - b(k, 3) if "triangles" in prompt_text else b(n, 2) - b(k, 2) + 1)
        if sub_form == "comb_geo_parallel":
            a, b_val = nums[0], nums[1]
            return sp.Integer(b(a, 2) * b(b_val, 2) if "parallelograms" in prompt_text else b(a + b_val, 3) - b(a, 3) - b(b_val, 3))
        if sub_form == "comb_a2_symmetry_chain":
            a, b_val, b_bound, c = nums
            assert b_val == b_bound
            return sp.Integer(b(a + b_val, c))
        n_sym = sp.Symbol("n", positive=True, integer=True)
        if sub_form == "comb_a2_quad_inverse":
            if "for an integer n >=" in prompt_text:
                _, k, _, r = nums
            else:
                k, r = nums[0], nums[1]
            sols = [s for s in sp.solve(b(n_sym, 2) - k, n_sym) if s >= 2]
            assert len(sols) == 1, (prompt_text, sols)
            return sp.Integer(b(int(sols[0]), r))
        if sub_form == "comb_a2_ratio_chain":
            if " / " in prompt_text:
                _, _, _, mult, bound, r_target = nums
                sols = [s for s in sp.solve(b(n_sym + 1, 2) - mult * b(n_sym, 1), n_sym) if s >= bound]
            else:
                r_hi, mult, r_lo, bound, r_target = nums
                sols = [s for s in sp.solve(b(n_sym, r_hi) - mult * b(n_sym, r_lo), n_sym) if s >= bound]
            assert len(sols) == 1, (prompt_text, sols)
            return sp.Integer(b(int(sols[0]), r_target))
        raise AssertionError(f"Unknown bridge sub_form {sub_form!r}: {prompt_text}")

    if form_id == "comb_casework_or_complement":
        if sub_form == "casework_sum":
            if "at most" in prompt_text and any(w in prompt_text for w in ("working", "passing", "active")):
                good, bad, r, k_bad = nums
                terms = [b(bad, j) * b(good, r - j) for j in range(0, min(k_bad, bad) + 1) if 0 <= r - j <= good]
            else:
                r, n1, n2, k = nums
                rng_j = range(k, min(r, n1) + 1) if "at least" in prompt_text else range(0, min(k, n1) + 1)
                terms = [b(n1, j) * b(n2, r - j) for j in rng_j if 0 <= r - j <= n2]
            assert len([t for t in terms if t > 0]) >= 2, f"Collapsed casework: {prompt_text}"
            return sp.Integer(sum(terms))
        if sub_form == "complement_counting":
            if "at least two different types" in prompt_text:
                r, n1, n2, n3 = nums
                return sp.Integer(b(n1 + n2 + n3, r) - b(n1, r) - b(n2, r) - b(n3, r))
            if "so that at least 1" in prompt_text:
                good, bad, r, _ = nums
                return sp.Integer(b(good + bad, r) - b(good, r))
            r, n1, n2 = nums[0], nums[1], nums[2]
            return sp.Integer(b(n1 + n2, r) - b(n1, r) - b(n2, r))
        if sub_form == "cards_complement":
            r_tot = nums[0]
            if "honor card" in prompt_text:
                c_sz = 20
            elif "face card" in prompt_text:
                c_sz = 12
            elif any(s in prompt_text for s in ("heart", "diamond", "club", "spade")):
                c_sz = 13
            else:
                c_sz = 4
            if "at most 1 " in prompt_text:
                return sp.Integer(b(52 - c_sz, r_tot) + c_sz * b(52 - c_sz, r_tot - 1))
            if "at least 2 " in prompt_text:
                return sp.Integer(b(52, r_tot) - b(52 - c_sz, r_tot) - c_sz * b(52 - c_sz, r_tot - 1))
            return sp.Integer(b(52, r_tot) - b(52 - c_sz, r_tot))
        raise AssertionError(f"Unknown casework/comp sub_form {sub_form!r}: {prompt_text}")

    if form_id == "comb_partition_groups":
        assert "seats" not in prompt_text, f"Ambiguous 'seats' wording: {prompt_text}"
        if sub_form == "partition_unlabeled_three":
            n, k = nums
            return sp.Integer((b(n, k) * b(n - k, k)) // 6)
        if sub_form == "partition_unlabeled_mixed":
            n, a, c = nums
            return sp.Integer((b(n, c) * b(2 * a, a)) // 2)
        if sub_form == "partition_unlabeled_two":
            n, k = nums
            assert k >= 4, prompt_text
            return sp.Integer(b(n, k) // 2)
        n = nums[0]
        a, b_val, _ = [int(x) for x in re.findall(r"\((\d+) [a-z]+\)", prompt_text)]
        return sp.Integer(b(n, a) * b(n - a, b_val))

    if form_id == "comb_high_d_multi_constraint":
        if sub_form == "multi_const_3group":
            r, n1, n2, n3 = nums[:4]
            return sp.Integer(
                sum(
                    b(n1, i) * b(n2, j) * b(n3, r - i - j)
                    for i in range(2, min(n1, r - 3) + 1)
                    for j in range(2, min(n2, r - i - 1) + 1)
                    if 1 <= r - i - j <= n3
                )
            )
        if sub_form == "multi_const_named_min":
            r, n1, n2, k = nums
            if "do not include both" in prompt_text:
                return sp.Integer(
                    sum(
                        (b(n1, j) - (b(n1 - 2, j - 2) if j >= 2 else 0)) * b(n2, r - j)
                        for j in range(0, min(n1, r - k) + 1)
                        if k <= r - j <= n2
                    )
                )
            return sp.Integer(
                sum(
                    b(n2 - 1, s) * b(n1 - 1, r - 1 - s)
                    for s in range(k, min(r - 1, n2 - 1) + 1)
                    if 0 <= r - 1 - s <= n1 - 1
                )
            )
        if sub_form == "multi_const_cards_ie":
            r_tot = nums[0]
            suits = ("heart", "diamond", "club", "spade")
            ranks = ("ace", "king", "queen", "jack")
            suit_hits = sum(1 for w in suits if f" 1 {w}" in prompt_text)
            rank_hits = sum(1 for w in ranks if f" 1 {w}" in prompt_text)
            if "red card" in prompt_text:
                c_min = nums[2]
                if c_min == 1:
                    return sp.Integer(b(52, r_tot) - 2 * b(26, r_tot))
                return sp.Integer(b(52, r_tot) - 2 * (b(26, r_tot) + 26 * b(26, r_tot - 1)))
            if suit_hits == 2:
                return sp.Integer(b(52, r_tot) - 2 * b(39, r_tot) + b(26, r_tot))
            if suit_hits == 1 and "face card" in prompt_text:
                return sp.Integer(b(52, r_tot) - b(39, r_tot) - b(40, r_tot) + b(30, r_tot))
            if suit_hits == 1 and "even-numbered card" in prompt_text:
                return sp.Integer(b(52, r_tot) - b(39, r_tot) - b(32, r_tot) + b(24, r_tot))
            if suit_hits == 1 and rank_hits == 1:
                return sp.Integer(b(52, r_tot) - b(39, r_tot) - b(48, r_tot) + b(36, r_tot))
            if rank_hits == 2:
                return sp.Integer(b(52, r_tot) - 2 * b(48, r_tot) + b(44, r_tot))
            raise AssertionError(f"Unrecognized cards_ie: {prompt_text}")
        raise AssertionError(f"Unknown high_d_multi sub_form {sub_form!r}: {prompt_text}")

    if form_id == "comb_high_d_course_synthesis":
        if sub_form == "comb_geo_ngon_no_sides":
            n = nums[0]
            return sp.Integer(b(n, 3) - n * (n - 3))
        if sub_form == "comb_geo_ngon_one_side":
            n = nums[0]
            return sp.Integer(n * (n - 4))
        if sub_form == "comb_geo_one_collinear":
            n, k = nums[0], nums[1]
            return sp.Integer(b(n, 3) - b(k, 3))
        if sub_form == "comb_geo_two_parallel":
            a, b_val = nums[0], nums[1]
            return sp.Integer(b(a + b_val, 3) - b(a, 3) - b(b_val, 3))
        if sub_form == "comb_geo_three_parallel":
            a, b_val, c = nums
            return sp.Integer(b(a + b_val + c, 3) - b(a, 3) - b(b_val, 3) - b(c, 3))
        if sub_form == "comb_geo_two_collinear":
            n, a, b_val, _ = nums
            return sp.Integer(b(n, 3) - b(a, 3) - b(b_val, 3))
        n_sym = sp.Symbol("n", positive=True, integer=True)
        if sub_form == "comb_a2_adj_sum_sq":
            k, bound, r_ask = nums[-3], nums[-2], nums[-1]
            sols = [s for s in sp.solve(b(n_sym, 2) + b(n_sym - 1, 2) - k, n_sym) if s >= bound]
            assert len(sols) == 1, (prompt_text, sols)
            return sp.Integer(b(int(sols[0]), r_ask))
        if sub_form == "comb_a2_quad_linear":
            m_coeff = re.search(r"\+\s*(\d*)n\s*=\s*(\d+)", prompt_text)
            assert m_coeff is not None, prompt_text
            c_val = int(m_coeff.group(1) or "1")
            k = int(m_coeff.group(2))
            bound, r_ask = nums[-2], nums[-1]
            sols = [s for s in sp.solve(b(n_sym, 2) + c_val * n_sym - k, n_sym) if s >= bound]
            assert len(sols) == 1, (prompt_text, sols)
            return sp.Integer(b(int(sols[0]), r_ask))
        if sub_form == "comb_a2_pascal_diff":
            k, bound, r_ask = nums[-3], nums[-2], nums[-1]
            sols = [s for s in sp.solve(b(n_sym + 1, 3) - b(n_sym, 3) - k, n_sym) if s >= bound]
            assert len(sols) == 1, (prompt_text, sols)
            return sp.Integer(b(int(sols[0]), r_ask))
        if sub_form == "comb_a2_pascal_sum":
            k, bound, r_ask = nums[-3], nums[-2], nums[-1]
            sols = [s for s in sp.solve(b(n_sym, 2) + b(n_sym, 3) - k, n_sym) if s >= bound]
            assert len(sols) == 1, (prompt_text, sols)
            return sp.Integer(b(int(sols[0]), r_ask))
        raise AssertionError(f"Unknown high_d_synth sub_form {sub_form!r}: {prompt_text}")

    raise AssertionError(f"Unhandled form_id: {form_id}")


@pytest.mark.parametrize("type_id", COMB_TOPICS)
def test_deterministic_seeding_isolated_from_global_random(type_id: str) -> None:
    for d in (0.0, 5.4, 13.7, 23.2):
        for seed in (101, 4099, 98765):
            random.seed(111)
            q1 = _gen_one(type_id, d, seed)
            random.seed(999999)
            _ = [random.random() for _ in range(25)]
            q2 = _gen_one(type_id, d, seed)

            assert q1.prompt_latex == q2.prompt_latex
            assert q1.prompt_text == q2.prompt_text
            assert q1.answer_latex == q2.answer_latex
            assert q1.metadata["form_id"] == q2.metadata["form_id"]
            assert q1.metadata["sub_form"] == q2.metadata["sub_form"]


@pytest.mark.parametrize("type_id", COMB_TOPICS)
def test_latex_valid_plain_text_clean_and_metadata_fields(type_id: str) -> None:
    forbidden_order_words = (
        "lined up",
        "arranged in a row",
        "president",
        "vice president",
        "first place",
        "second place",
        "third place",
        "must include",
        "seats",
    )
    for d in (0.5, 4.2, 9.7, 14.8, 19.3, 24.6):
        qs = _generate_for_type(
            type_id,
            {"difficulty": d, "seed": 2026 + int(d * 10), "count": 6, "include_answer_key": True},
        )
        assert len(qs) == 6
        for q in qs:
            assert q.prompt_latex
            assert q.prompt_text
            assert q.answer_latex
            assert "\\" not in q.prompt_text, f"Raw backslash in prompt_text: {q.prompt_text!r}"
            assert validate_latex_python(q.prompt_latex) is None
            assert validate_latex_python(q.answer_latex) is None
            assert re.fullmatch(r"\d+", q.answer_latex.strip()), f"Expected integer answer: {q.answer_latex!r}"
            assert int(q.answer_latex) > 0
            meta = q.metadata or {}
            assert "cost_pad" not in meta
            for field in REQUIRED_META_FIELDS:
                assert field in meta, f"Missing {field} in metadata: {meta}"
            low_txt = q.prompt_text.lower()
            for bad in forbidden_order_words:
                assert bad not in low_txt, f"Forbidden phrase {bad!r} in {q.prompt_text!r}"
            assert not re.search(r"\bA [aeiou]", q.prompt_text), f"Article typo in {q.prompt_text!r}"


def test_cas_exact_all_forms_verified_with_sympy() -> None:
    seen_forms: set[str] = set()
    for type_id in COMB_TOPICS:
        for d in (0.5, 3.2, 6.8, 10.4, 14.5, 18.7, 22.0, 24.6):
            for seed in range(100, 175):
                q = _gen_one(type_id, d, seed)
                meta = q.metadata or {}
                fid = meta.get("form_id", "")
                sub = meta.get("sub_form", "")
                seen_forms.add(fid)
                expected = _recompute_comb_cas(fid, sub, q.prompt_text or "")
                assert int(q.answer_latex or "-1") == int(expected), (
                    f"{type_id} D={d} seed={seed} form={fid} sub={sub}: got {q.answer_latex}, "
                    f"expected {expected} for {q.prompt_text!r}"
                )

    expected_all = {f.form_id for f in _COMBINATION_FORMS}
    assert expected_all == seen_forms, f"Missing forms: {expected_all - seen_forms}"


def test_course_prerequisite_boundaries_geo_vs_a2() -> None:
    geo_subs: set[str] = set()
    a2_subs: set[str] = set()
    for d in (1.0, 6.5, 11.5, 16.5, 22.0, 24.5):
        for seed in range(200, 280):
            qg = _gen_one("geo_probability_combinations", d, seed)
            mg = qg.metadata or {}
            sg = str(mg.get("sub_form", ""))
            tg = set(mg.get("skill_tags", []))
            geo_subs.add(sg)
            assert not sg.startswith("comb_a2_"), f"A2 sub_form {sg!r} leaked into Geo at D={d}"
            assert "a2_algebra_comb" not in tg, f"a2_algebra_comb tag leaked into Geo at D={d}"

            qa = _gen_one("a2_probability_and_statistics_combinations", d, seed)
            ma = qa.metadata or {}
            sa = str(ma.get("sub_form", ""))
            ta = set(ma.get("skill_tags", []))
            a2_subs.add(sa)
            assert not sa.startswith("comb_geo_"), f"Geo sub_form {sa!r} leaked into A2 at D={d}"
            assert "geo_counting" not in ta, f"geo_counting tag leaked into A2 at D={d}"

    assert any(s.startswith("comb_geo_") for s in geo_subs)
    assert any(s.startswith("comb_a2_") for s in a2_subs)


@pytest.mark.parametrize("type_id", COMB_TOPICS)
def test_continuous_d_bounds_and_structural_variety(type_id: str) -> None:
    for d in (0.5, 2.5):
        for seed in range(500, 540):
            q = _gen_one(type_id, d, seed)
            fid = (q.metadata or {}).get("form_id")
            assert fid in LOW_ONLY_FORMS, f"{fid} leaked at low D={d}"

    for d in (12.2, 15.6, 19.1, 23.7, 25.0):
        skels: set[str] = set()
        for seed in range(300, 312):
            q = _gen_one(type_id, d, seed)
            fid = (q.metadata or {}).get("form_id")
            assert fid not in LOW_ONLY_FORMS, f"Low-D form {fid!r} leaked at D={d}"
            skels.add(prompt_skeleton(q.prompt_latex or ""))
        assert len(skels) >= 4, f"{type_id} at D={d} had only {len(skels)} skeletons"

    for d in (2.0, 9.0, 10.0, 20.0, 25.0):
        qs = _generate_for_type(
            type_id,
            {"difficulty": d, "seed": 777, "count": 5, "include_answer_key": True},
        )
        assert len({q.prompt_latex for q in qs}) == 5
        fids = [(q.metadata or {}).get("form_id") for q in qs]
        assert max(fids.count(f) for f in set(fids)) <= 3, f"{type_id} D={d} concentrated forms: {fids}"
        if d == 9.0:
            subs = [(q.metadata or {}).get("sub_form") for q in qs]
            assert subs.count("two_group_product") < 4, f"2-group took {subs.count('two_group_product')}/5 at D=9"


def test_constrained_no_unused_names_and_soft_d_max_share_bounded() -> None:
    from question_engine.frameworks.form_selector import soft_d_weight
    from question_engine.frameworks.statistics import _COMBINATION_FORMS_BY_COURSE
    from question_engine.word_problems.contexts import NAMED_SELECTION_CONTEXTS

    all_names = {nm for ctx in NAMED_SELECTION_CONTEXTS for nm in ctx.names}
    for tid in COMB_TOPICS:
        for d in (8.5, 11.5, 14.5, 21.5, 24.5):
            for seed in range(700, 740):
                q = _gen_one(tid, d, seed)
                txt = q.prompt_text or ""
                for paren_grp in re.finditer(r"\(including ([^)]+)\)", txt):
                    tail = txt[paren_grp.end() :]
                    for nm in all_names:
                        if nm in paren_grp.group(1):
                            assert nm in tail, f"Unused person name {nm!r} in {txt!r}"

    for course in ("geo", "a2"):
        forms = _COMBINATION_FORMS_BY_COURSE[course]
        for d in range(4, 26):
            ws = [
                soft_d_weight(d, f.d_cost, f.d_spread, d_min=f.d_min, d_max=f.d_max) * f.base_weight
                for f in forms
            ]
            tot = sum(ws)
            assert tot > 0.0
            if d == 4:
                assert max(ws) / tot <= 0.45, f"{course} D={d} max share={max(ws)/tot:.3f} > 0.45"
            else:
                active = sum(1 for w in ws if w > 0.0)
                assert active >= 4, f"{course} D={d} only {active} active forms"
                assert max(ws) / tot <= 0.315, f"{course} D={d} max share={max(ws)/tot:.3f} > 0.315"


def test_every_mid_high_d_form_produces_at_least_12_distinct_pairs_in_15_draws() -> None:
    fw = CombinationsFramework()
    mid_high = [f for f in _COMBINATION_FORMS if f.form_id not in LOW_ONLY_FORMS]
    for form in mid_high:
        courses = ("geo", "a2") if form.form_id in ("comb_course_bridge", "comb_high_d_course_synthesis") else ("a2",)
        for c in courses:
            d_val = float(form.d_cost)
            pairs: set[tuple[str, int]] = set()
            for seed in range(6000, 6015):
                rng = random.Random(seed)
                _, p_txt, ans_int, _, _ = fw._build_form(
                    form.form_id,
                    d=d_val,
                    core_d=d_val * 0.65,
                    material_d=d_val * 0.25,
                    course=c,
                    rng=rng,
                    settings={},
                )
                pairs.add((p_txt, ans_int))
            assert len(pairs) >= 12, f"{form.form_id} ({c}) only had {len(pairs)}/15 distinct pairs"


def test_effort_scorer_compositional_metadata_parity_and_monotonic_climb() -> None:
    edge_cases = [
        (r"\text{Evaluate } {}_{4}C_{4}.", "1"),
        (r"\text{Evaluate } {}_{8}P_{8}.", "40320"),
        (r"\text{Evaluate } {}_{5}C_{0}.", "1"),
        (r"\text{Evaluate } {}_{5}C_{1}.", "5"),
        (r"\text{Evaluate } \binom{7}{7}.", "1"),
        ("Evaluate C(6, 6).", "1"),
        ("Evaluate 7C7.", "1"),
        ("", ""),
    ]
    for prompt, ans in edge_cases:
        val, feats = effort_stats_perm_comb(prompt, ans)
        assert isinstance(val, float) and val > 0.0
        assert isinstance(feats, dict)

    for tid in COMB_TOPICS:
        for d in (0.5, 4.8, 9.5, 14.2, 18.9, 22.4, 24.8):
            for seed in range(400, 425):
                q = _gen_one(tid, d, seed)
                meta = q.metadata or {}
                e_tex, f_tex = score_effort(tid, q.prompt_latex or "", q.answer_latex or "", metadata=meta)
                e_txt, f_txt = score_effort(tid, q.prompt_text or "", q.answer_latex or "", metadata=meta)
                assert e_tex == meta["compositional_effort"], (
                    f"{tid} D={d} seed={seed}: score_effort={e_tex} != compositional_effort={meta['compositional_effort']}"
                )
                assert f_tex.get("mode") == f_txt.get("mode")
                assert e_tex == e_txt, f"Effort mismatch latex={e_tex} vs text={e_txt} for {q.prompt_text!r}"

    d_ladder = (0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 25)
    for tid in COMB_TOPICS:
        means: list[float] = []
        for d in d_ladder:
            vals: list[float] = []
            for seed in range(2000, 2240):
                q = _gen_one(tid, float(d), seed)
                e, _ = score_effort(tid, q.prompt_latex or "", q.answer_latex or "", metadata=q.metadata)
                assert e is not None
                vals.append(e)
            means.append(sum(vals) / len(vals))
        for prev, curr in zip(means, means[1:]):
            assert curr >= prev - 0.15, f"{tid} effort inversion across {d_ladder}: {means}"
        assert means[-1] >= 22.0, f"{tid} D=25 mean effort too low: {means[-1]:.2f}"
        assert means[-1] > means[0] + 15.0, f"{tid} weak D=0->25 climb: {means[0]:.2f} -> {means[-1]:.2f}"
        d20_idx = d_ladder.index(20)
        assert means[-1] - means[d20_idx] >= 2.5, (
            f"{tid} weak D=20->25 separation: {means[d20_idx]:.2f} -> {means[-1]:.2f}"
        )


def test_ci_pr_samples_strict_passes_across_60_salts() -> None:
    from scripts.ci_pr_samples import audit_types_batch

    salts = ["4b79a475cc5d", *(f"probe_{i}" for i in range(30)), *(f"s_{i}" for i in range(29))]
    for salt in salts:
        results = audit_types_batch(
            list(COMB_TOPICS),
            difficulties=None,
            seeds=None,
            seed_salt=salt,
            jitter_d=True,
            num_seeds=5,
            katex_batch_fn=lambda snips, repo_root=None: ({}, False),
        )
        for res in results:
            assert res.hard_issues == [], f"salt={salt} {res.type_id}: {res.hard_issues}"


def test_quality_queue_zero_defects_and_no_chapter_collisions() -> None:
    type_ids = (
        "a2_probability_and_statistics_combinations",
        "geo_probability_combinations",
        "a2_probability_and_statistics_permutations_vs_combinations",
        "geo_probability_permutations_vs_combinations",
        "a2_probability_and_statistics_probability_with_permutations_and_combinations",
        "geo_probability_with_permutations_and_combinations",
        "a2_probability_and_statistics_sample_spaces_and_the_fundamental_counting_principle",
        "geo_probability_sample_spaces_and_fundamental_counting_principle",
    )
    entries = [get_catalog_entry(tid) for tid in type_ids]
    report = run_quality_scan(entries=entries, seed_salt="4b79a475cc5d")
    by_tid = {rec["type_id"]: rec for rec in report["topics"]}
    for tid in type_ids:
        assert by_tid[tid]["defects"] == [], f"{tid} flagged: {by_tid[tid]}"


def test_multi_constraint_committee_and_constrained_verified_by_bruteforce() -> None:
    fw = CombinationsFramework()
    seen_high: set[str] = set()
    for seed in range(4000, 4060):
        rng = random.Random(seed)
        _, p_txt, ans_int, sub, _ = fw._build_form(
            "comb_high_d_multi_constraint", d=24.0, core_d=15.0, material_d=6.0, course="a2", rng=rng, settings={}
        )
        nums = [int(x) for x in re.findall(r"\d+", p_txt)]
        if sub == "multi_const_3group":
            seen_high.add("3group")
            r, n1, n2, n3 = nums[:4]
            pool = [("A", i) for i in range(n1)] + [("B", i) for i in range(n2)] + [("C", i) for i in range(n3)]
            brute = sum(
                1 for comb in itertools.combinations(pool, r)
                if sum(1 for g, _ in comb if g == "A") >= 2
                and sum(1 for g, _ in comb if g == "B") >= 2
                and sum(1 for g, _ in comb if g == "C") >= 1
            )
            assert ans_int == brute, (p_txt, ans_int, brute)
        elif sub == "multi_const_named_min":
            r, n1, n2, k = nums
            pool = [("A", i) for i in range(n1)] + [("B", i) for i in range(n2)]
            if "do not include both" in p_txt:
                seen_high.add("rival")
                brute = sum(
                    1 for comb in itertools.combinations(pool, r)
                    if sum(1 for g, _ in comb if g == "B") >= k and not (("A", 0) in comb and ("A", 1) in comb)
                )
            else:
                seen_high.add("inc_exc")
                brute = sum(
                    1 for comb in itertools.combinations(pool, r)
                    if ("A", 0) in comb and ("B", 0) not in comb and sum(1 for g, _ in comb if g == "B") >= k
                )
            assert ans_int == brute, (p_txt, ans_int, brute)
    assert seen_high == {"3group", "rival", "inc_exc"}

    seen_single: set[str] = set()
    for seed in range(4100, 4160):
        rng = random.Random(seed)
        _, p_txt, ans_int, sub, _ = fw._build_form(
            "comb_constrained_selection", d=12.0, core_d=8.0, material_d=3.0, course="a2", rng=rng, settings={}
        )
        assert ans_int >= 3
        if not sub.startswith("constrained_two_group_"):
            seen_single.add(sub)
            nums = [int(x) for x in re.findall(r"\d+", p_txt)]
            n, r = (nums[0], nums[1]) if p_txt.startswith("From ") else (nums[1], nums[0])
            pool = list(range(n))
            if sub == "constrained_include":
                brute = sum(1 for c in itertools.combinations(pool, r) if 0 in c)
            elif sub == "constrained_exclude":
                brute = sum(1 for c in itertools.combinations(pool, r) if 0 not in c)
            elif sub == "constrained_both":
                brute = sum(1 for c in itertools.combinations(pool, r) if 0 in c and 1 in c)
            elif sub == "constrained_neither":
                brute = sum(1 for c in itertools.combinations(pool, r) if 0 not in c and 1 not in c)
            elif sub == "constrained_inc_exc":
                if "include both" in p_txt:
                    brute = sum(1 for c in itertools.combinations(pool, r) if 0 in c and 1 in c and 2 not in c)
                else:
                    brute = sum(1 for c in itertools.combinations(pool, r) if 0 in c and 1 not in c)
            else:
                brute = sum(1 for c in itertools.combinations(pool, r) if not (0 in c and 1 in c))
            assert ans_int == brute, (sub, p_txt, ans_int, brute)
    assert len(seen_single) >= 5
