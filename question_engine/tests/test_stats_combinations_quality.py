"""Targeted quality, SymPy CAS verification, effort parity, and continuous-D regression tests for stats_combinations."""

from __future__ import annotations

import random
import re

import pytest
import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.core.registry import get_catalog_entry
from question_engine.frameworks.statistics import _COMBINATION_FORMS
from question_engine.ml.effort import effort_stats_perm_comb, score_effort
from scripts.ci_pr_samples import prompt_skeleton, validate_latex_python
from scripts.quality_queue import run_quality_scan

COMB_TOPICS = (
    "a2_probability_and_statistics_combinations",
    "geo_probability_combinations",
)

LOW_ONLY_FORMS = frozenset(
    {
        "comb_eval_direct",
        "comb_eval_symmetry_small",
        "comb_wp_single_group",
        "comb_wp_handshake_or_pair",
    }
)

GEO_ONLY_FORMS = frozenset(
    {
        "comb_geo_points_and_diagonals",
        "comb_geo_collinear_points",
        "comb_geo_parallel_grid_and_lines",
        "comb_geo_multi_constraint",
    }
)

A2_ONLY_FORMS = frozenset(
    {
        "comb_a2_symmetry_chain",
        "comb_a2_solve_n_then_eval",
        "comb_a2_ratio_chain",
        "comb_a2_poly_comb_identity",
    }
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


def _recompute_comb_cas(form_id: str, prompt_text: str) -> sp.Integer:
    """Independently recompute the exact integer answer via SymPy from prompt_text."""
    nums = [int(x) for x in re.findall(r"\d+", prompt_text)]
    b = sp.binomial

    if form_id in ("comb_eval_direct", "comb_eval_symmetry_small"):
        assert len(nums) == 2, prompt_text
        return sp.Integer(b(nums[0], nums[1]))

    if form_id == "comb_wp_single_group":
        if prompt_text.startswith("From "):
            n, r = nums[0], nums[1]
        else:
            r, n = nums[0], nums[1]
        return sp.Integer(b(n, r))

    if form_id == "comb_wp_handshake_or_pair":
        assert len(nums) == 1, prompt_text
        return sp.Integer(b(nums[0], 2))

    if form_id == "comb_eval_arith_combo":
        assert len(nums) == 4, prompt_text
        c1 = b(nums[0], nums[1])
        c2 = b(nums[2], nums[3])
        if " * " in prompt_text:
            return sp.Integer(c1 * c2)
        if " + " in prompt_text:
            return sp.Integer(c1 + c2)
        if " - " in prompt_text:
            return sp.Integer(c1 - c2)
        if " / " in prompt_text:
            return sp.Integer(sp.Rational(c1, c2))
        raise AssertionError(f"Unknown arith op: {prompt_text}")

    if form_id == "comb_wp_two_group_product":
        if prompt_text.startswith("From "):
            n1, n2, r1, r2 = nums
        else:
            _, n1, n2, r1, r2 = nums
        return sp.Integer(b(n1, r1) * b(n2, r2))

    if form_id == "comb_wp_must_include_exclude":
        if prompt_text.startswith("From "):
            n, r = nums[0], nums[1]
        else:
            r, n = nums[0], nums[1]
        if "include both" in prompt_text and "do not include" in prompt_text:
            ans_expr = sp.Integer(b(n - 3, r - 2))
        elif "include " in prompt_text and "exclude " in prompt_text:
            ans_expr = sp.Integer(b(n - 2, r - 1))
        elif "include both" in prompt_text:
            ans_expr = sp.Integer(b(n - 2, r - 2))
        elif "neither" in prompt_text:
            ans_expr = sp.Integer(b(n - 2, r))
        elif re.search(r"include [A-Za-z]+\?", prompt_text):
            ans_expr = sp.Integer(b(n - 1, r - 1))
        else:
            raise AssertionError(f"Unrecognized include/exclude prompt: {prompt_text}")
        assert int(ans_expr) >= 3, f"Degenerate comb_wp_must_include_exclude answer {ans_expr}: {prompt_text}"
        return ans_expr

    if form_id == "comb_wp_cards_subset":
        r_tot = nums[0]
        assert r_tot in (3, 4), f"Mid-D cards_subset must stay 3- or 4-card: {prompt_text}"
        if "same suit" in prompt_text:
            return sp.Integer(4 * b(13, r_tot))
        if "face card" in prompt_text:
            k, rem = nums[2], nums[3]
            return sp.Integer(b(12, k) * b(40, rem))
        if "non-" in prompt_text:
            k, rem = nums[2], nums[3]
            return sp.Integer(b(4, k) * b(48, rem))
        r1, r2 = nums[2], nums[3]
        return sp.Integer(b(13, r1) * b(13, r2))

    if form_id == "comb_geo_points_and_diagonals":
        n = nums[0]
        if "diagonals" in prompt_text:
            return sp.Integer(b(n, 2) - n)
        if "triangles" in prompt_text:
            return sp.Integer(b(n, 3))
        if "quadrilaterals" in prompt_text:
            return sp.Integer(b(n, 4))
        raise AssertionError(f"Unrecognized geo prompt: {prompt_text}")

    if form_id == "comb_a2_symmetry_chain":
        # If C(n, a) = C(n, b) for an integer n >= b, find C(n, c). -> nums = [a, b, b, c]
        assert "for an integer n >=" in prompt_text, prompt_text
        a, b_val, b_bound, c = nums[0], nums[1], nums[2], nums[3]
        assert b_val == b_bound
        n = a + b_val
        return sp.Integer(b(n, c))

    if form_id == "comb_wp_three_group_product":
        n1, n2, n3, r1, r2, r3 = nums
        return sp.Integer(b(n1, r1) * b(n2, r2) * b(n3, r3))

    if form_id == "comb_wp_at_least_at_most_casework":
        if "at most" in prompt_text and any(w in prompt_text for w in ("working", "passing", "active")):
            good, bad, r, k_bad = nums
            terms = [
                b(bad, j) * b(good, r - j)
                for j in range(0, min(k_bad, bad) + 1)
                if 0 <= r - j <= good
            ]
            assert len([t for t in terms if t > 0]) >= 2, f"Collapsed casework: {prompt_text}"
            return sp.Integer(sum(terms))
        r, n1, n2, k = nums
        if "at least" in prompt_text:
            terms = [
                b(n1, j) * b(n2, r - j)
                for j in range(k, min(r, n1) + 1)
                if 0 <= r - j <= n2
            ]
        else:
            terms = [
                b(n1, j) * b(n2, r - j)
                for j in range(0, min(k, n1) + 1)
                if 0 <= r - j <= n2
            ]
        assert len([t for t in terms if t > 0]) >= 2, f"Collapsed casework: {prompt_text}"
        return sp.Integer(sum(terms))

    if form_id == "comb_wp_complement_counting":
        if "at least two different types" in prompt_text:
            r, n1, n2, n3 = nums
            return sp.Integer(b(n1 + n2 + n3, r) - b(n1, r) - b(n2, r) - b(n3, r))
        if "so that at least 1" in prompt_text:
            good, bad, r, _ = nums
            return sp.Integer(b(good + bad, r) - b(good, r))
        r, n1, n2 = nums[0], nums[1], nums[2]
        return sp.Integer(b(n1 + n2, r) - b(n1, r) - b(n2, r))

    if form_id == "comb_wp_never_together":
        if "consisting of" in prompt_text:
            r1, r2, n1, n2 = nums
            return sp.Integer((b(n1, r1) - b(n1 - 2, r1 - 2)) * b(n2, r2))
        r, n = nums
        return sp.Integer(b(n, r) - b(n - 2, r - 2))

    if form_id == "comb_wp_partition_and_distribution":
        assert "seats" not in prompt_text, f"Ambiguous 'seats' wording: {prompt_text}"
        if "three unlabeled teams" in prompt_text:
            n, k = nums
            return sp.Integer((b(n, k) * b(n - k, k)) // 6)
        if "two unlabeled teams" in prompt_text and "reserve squad" in prompt_text:
            n, a, c = nums
            return sp.Integer((b(n, c) * b(2 * a, a)) // 2)
        if "two unlabeled teams" in prompt_text:
            n, k = nums
            assert k >= 4, f"Expected k >= 4 for 2-unlabeled partition: {prompt_text}"
            return sp.Integer(b(n, k) // 2)
        if "Project A" in prompt_text:
            n, a, b_val, _ = nums
        else:
            n, _, a, _, b_val, _, _ = nums
        return sp.Integer(b(n, a) * b(n - a, b_val))

    if form_id == "comb_wp_cards_at_least":
        r_tot = nums[0]
        if "at least 1 red" in prompt_text and "at least 1 black" in prompt_text:
            return sp.Integer(b(52, r_tot) - 2 * b(26, r_tot))
        if "at least 1 " in prompt_text and " and at least 1 " in prompt_text:
            return sp.Integer(b(52, r_tot) - 2 * b(39, r_tot) + b(26, r_tot))
        if "at least 2 face cards" in prompt_text:
            return sp.Integer(b(52, r_tot) - b(40, r_tot) - 12 * b(40, r_tot - 1))
        if "at most 1 " in prompt_text:
            return sp.Integer(b(39, r_tot) + 13 * b(39, r_tot - 1))
        if "at least 2 " in prompt_text:
            return sp.Integer(b(52, r_tot) - b(48, r_tot) - 4 * b(48, r_tot - 1))
        if "at least 1 " in prompt_text:
            return sp.Integer(b(52, r_tot) - b(48, r_tot))
        raise AssertionError(f"Unrecognized cards_at_least: {prompt_text}")

    if form_id == "comb_wp_two_constraint_committee":
        if prompt_text.count("at least 2") >= 2:
            r, n1, n2, n3 = nums[0], nums[1], nums[2], nums[3]
            return sp.Integer(
                sum(
                    b(n1, i) * b(n2, j) * b(n3, r - i - j)
                    for i in range(2, min(n1, r - 3) + 1)
                    for j in range(2, min(n2, r - i - 1) + 1)
                    if 1 <= r - i - j <= n3
                )
            )
        if "do not include both" in prompt_text:
            r, n1, n2, k = nums
            return sp.Integer(
                sum(
                    (b(n1, j) - (b(n1 - 2, j - 2) if j >= 2 else 0)) * b(n2, r - j)
                    for j in range(0, min(n1, r - k) + 1)
                    if k <= r - j <= n2
                )
            )
        r, n1, n2, k = nums
        return sp.Integer(
            sum(
                b(n2 - 1, s) * b(n1 - 1, r - 1 - s)
                for s in range(k, min(r - 1, n2 - 1) + 1)
                if 0 <= r - 1 - s <= n1 - 1
            )
        )

    if form_id == "comb_geo_collinear_points":
        n, k = nums[0], nums[1]
        if "triangles" in prompt_text:
            return sp.Integer(b(n, 3) - b(k, 3))
        return sp.Integer(b(n, 2) - b(k, 2) + 1)

    if form_id == "comb_geo_parallel_grid_and_lines":
        a, b_val = nums[0], nums[1]
        if "parallelograms" in prompt_text:
            return sp.Integer(b(a, 2) * b(b_val, 2))
        return sp.Integer(b(a + b_val, 3) - b(a, 3) - b(b_val, 3))

    if form_id == "comb_geo_multi_constraint":
        if "share no sides" in prompt_text:
            n = nums[0]
            return sp.Integer(b(n, 3) - n * (n - 3))
        if "three parallel lines" in prompt_text.lower():
            a, b_val, c = nums
            return sp.Integer(b(a + b_val + c, 3) - b(a, 3) - b(b_val, 3) - b(c, 3))
        n, a, b_val, _ = nums
        return sp.Integer(b(n, 3) - b(a, 3) - b(b_val, 3))

    if form_id == "comb_a2_solve_n_then_eval":
        n_sym = sp.Symbol("n", positive=True, integer=True)
        if "round-robin" in prompt_text:
            k, r = nums[0], nums[1]
            sols = [s for s in sp.solve(n_sym * (n_sym - 1) / 2 - k, n_sym) if s > 0]
        elif " * " in prompt_text:
            # If C(n, 2) = mult * C(n, 1) for n >= 2, find C(n, r). -> nums = [2, mult, 1, 2, r]
            _, mult, _, _, r = nums
            sols = [s for s in sp.solve(b(n_sym, 2) - mult * b(n_sym, 1), n_sym) if s >= 2]
        else:
            _, k, r = nums
            sols = [s for s in sp.solve(n_sym * (n_sym - 1) / 2 - k, n_sym) if s > 0]
        assert len(sols) == 1, (prompt_text, sols)
        return sp.Integer(b(int(sols[0]), r))

    if form_id == "comb_a2_ratio_chain":
        n_sym = sp.Symbol("n", positive=True, integer=True)
        r_hi, mult, r_lo, bound, r_target = nums
        sols = [s for s in sp.solve(b(n_sym, r_hi) - mult * b(n_sym, r_lo), n_sym) if s >= bound]
        assert len(sols) == 1, (prompt_text, sols)
        return sp.Integer(b(int(sols[0]), r_target))

    if form_id == "comb_a2_poly_comb_identity":
        n_sym = sp.Symbol("n", positive=True, integer=True)
        if re.search(r"=\s*\d+\s+for", prompt_text):
            # If C(n, 2) + C(n, 3) = k for n >= 3, find C(n, r). -> nums = [2, 3, k, 3, r]
            _, _, k, bound, r_target = nums
            sols = [s for s in sp.solve(b(n_sym, 2) + b(n_sym, 3) - k, n_sym) if s >= bound]
        else:
            # If C(n + 1, 3) = mult * C(n, 2) for n >= 3, find C(n, r). -> nums = [1, 3, mult, 2, 3, r]
            _, _, mult, _, bound, r_target = nums
            sols = [s for s in sp.solve(b(n_sym + 1, 3) - mult * b(n_sym, 2), n_sym) if s >= bound]
        assert len(sols) == 1, (prompt_text, sols)
        return sp.Integer(b(int(sols[0]), r_target))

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


@pytest.mark.parametrize("type_id", COMB_TOPICS)
def test_latex_valid_plain_text_clean_and_no_order_ambiguity(type_id: str) -> None:
    forbidden_order_words = (
        "lined up",
        "arranged in a row",
        "president",
        "vice president",
        "first place",
        "second place",
        "third place",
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
            assert "cost_pad" not in (q.metadata or {})
            low_txt = q.prompt_text.lower()
            for bad in forbidden_order_words:
                assert bad not in low_txt, f"Order-ambiguous phrase {bad!r} in {q.prompt_text!r}"
            assert not re.search(r"\bA [aeiou]", q.prompt_text), f"Article typo in {q.prompt_text!r}"


def test_cas_exact_all_forms_verified_with_sympy() -> None:
    seen_forms: set[str] = set()
    for type_id in COMB_TOPICS:
        for d in (0.5, 3.2, 6.8, 10.4, 14.5, 18.7, 22.0, 24.6):
            for seed in range(100, 165):
                q = _gen_one(type_id, d, seed)
                fid = (q.metadata or {}).get("form_id", "")
                seen_forms.add(fid)
                expected = _recompute_comb_cas(fid, q.prompt_text or "")
                assert int(q.answer_latex or "-1") == int(expected), (
                    f"{type_id} D={d} seed={seed} form={fid}: got {q.answer_latex}, "
                    f"expected {expected} for {q.prompt_text!r}"
                )

    expected_all = {f.form_id for f in _COMBINATION_FORMS}
    assert expected_all == seen_forms, f"Missing forms: {expected_all - seen_forms}"


def test_course_prerequisite_boundaries_geo_vs_a2() -> None:
    geo_seen: set[str] = set()
    a2_seen: set[str] = set()
    for d in (1.0, 6.5, 11.5, 16.5, 22.0, 24.5):
        for seed in range(200, 270):
            qg = _gen_one("geo_probability_combinations", d, seed)
            fg = (qg.metadata or {}).get("form_id", "")
            geo_seen.add(fg)
            assert fg not in A2_ONLY_FORMS, f"A2 form {fg!r} leaked into Geometry at D={d}"

            qa = _gen_one("a2_probability_and_statistics_combinations", d, seed)
            fa = (qa.metadata or {}).get("form_id", "")
            a2_seen.add(fa)
            assert fa not in GEO_ONLY_FORMS, f"Geo form {fa!r} leaked into Algebra 2 at D={d}"

    assert GEO_ONLY_FORMS.issubset(geo_seen), f"Geo missing own forms: {GEO_ONLY_FORMS - geo_seen}"
    assert A2_ONLY_FORMS.issubset(a2_seen), f"A2 missing own forms: {A2_ONLY_FORMS - a2_seen}"


@pytest.mark.parametrize("type_id", COMB_TOPICS)
def test_continuous_d_bounds_and_structural_variety(type_id: str) -> None:
    # Low-D (< 5.5) must never emit arith_combo or two_group_product, and arith_combo quotients stay bounded
    for d in (0.5, 2.5, 4.5):
        for seed in range(500, 540):
            q = _gen_one(type_id, d, seed)
            fid = (q.metadata or {}).get("form_id")
            assert fid not in ("comb_eval_arith_combo", "comb_wp_two_group_product"), f"{fid} leaked at D={d}"

    # Mid/high-D (>= 12.0) must never emit 1-step low-D forms
    for d in (12.2, 15.6, 19.1, 23.7, 25.0):
        skels: set[str] = set()
        for seed in range(300, 312):
            q = _gen_one(type_id, d, seed)
            fid = (q.metadata or {}).get("form_id")
            assert fid not in LOW_ONLY_FORMS, f"Low-D 1-step form {fid!r} leaked at D={d}"
            if fid == "comb_geo_points_and_diagonals":
                nums = [int(x) for x in re.findall(r"\d+", q.prompt_text or "")]
                assert nums[0] >= 7
            skels.add(prompt_skeleton(q.prompt_latex or ""))
        assert len(skels) >= 4, f"{type_id} at D={d} had only {len(skels)} skeletons"

    # Batch anti-repetition across low, mid, and high D
    for d in (2.0, 10.0, 20.0, 25.0):
        qs = _generate_for_type(
            type_id,
            {"difficulty": d, "seed": 777, "count": 5, "include_answer_key": True},
        )
        assert len({q.prompt_latex for q in qs}) == 5
        assert len({(q.metadata or {}).get("form_id") for q in qs}) >= 2 if d <= 2.0 else len({(q.metadata or {}).get("form_id") for q in qs}) >= 3


def test_effort_scorer_no_crash_latex_text_parity_and_50seed_monotonic_climb() -> None:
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

    # Exact parity between prompt_latex and prompt_text across all D bands
    for tid in COMB_TOPICS:
        for d in (0.5, 4.8, 9.5, 14.2, 18.9, 22.4, 24.8):
            for seed in range(400, 425):
                q = _gen_one(tid, d, seed)
                e_tex, f_tex = score_effort(tid, q.prompt_latex or "", q.answer_latex or "")
                e_txt, f_txt = score_effort(tid, q.prompt_text or "", q.answer_latex or "")
                assert e_tex is not None and e_txt is not None
                assert f_tex.get("mode") == f_txt.get("mode"), (
                    f"Mode mismatch latex={f_tex} vs text={f_txt} for {q.prompt_text!r}"
                )
                assert e_tex == e_txt, (
                    f"Effort mismatch latex={e_tex} vs text={e_txt} for {q.prompt_text!r}"
                )

    # 50-seed monotonic effort climb across full D=0..25 grid (including D=20..25)
    d_ladder = (0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 23, 24, 25)
    for tid in COMB_TOPICS:
        means: list[float] = []
        for d in d_ladder:
            vals: list[float] = []
            for seed in range(2000, 2050):
                q = _gen_one(tid, float(d), seed)
                e, _ = score_effort(tid, q.prompt_latex or "", q.answer_latex or "")
                assert e is not None
                vals.append(e)
            means.append(sum(vals) / len(vals))
        for prev, curr in zip(means, means[1:]):
            assert curr >= prev - 0.15, f"{tid} effort inversion across {d_ladder}: {means}"
        assert means[-1] >= 23.0, f"{tid} D=25 mean effort too low: {means[-1]:.2f}"
        assert means[-1] > means[10] + 2.5, f"{tid} weak D=20->25 climb: {means[10]:.2f} -> {means[-1]:.2f}"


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


def test_exhaustive_forms_subvariants_never_mixed_and_exact_parity() -> None:
    """Directly exercise every FormSpec across d_min/d_cost/midpoint/d_max and verify zero 'mixed' fallbacks."""
    from question_engine.frameworks.statistics import CombinationsFramework

    fw = CombinationsFramework()
    seen_contexts: set[str] = set()
    for form in _COMBINATION_FORMS:
        d_lo = float(form.d_min if form.d_min is not None else 0.0)
        d_hi = float(form.d_max if form.d_max is not None else 25.0)
        d_points = sorted({d_lo, float(form.d_cost), round(0.5 * (d_lo + d_hi), 2), d_hi})
        course = (
            "geo"
            if "geo_counting" in form.required_skills
            else ("a2" if "a2_algebra_comb" in form.required_skills else "a2")
        )
        tid = (
            "geo_probability_combinations"
            if course == "geo"
            else "a2_probability_and_statistics_combinations"
        )
        for d_val in d_points:
            for seed in range(3000, 3030):
                rng = random.Random(seed)
                core_d = round(d_val * 0.65, 2)
                mat_d = round(d_val * 0.25, 2)
                p_tex, p_txt, ans_int, ctx_id = fw._build_form(
                    form.form_id,
                    d=d_val,
                    core_d=core_d,
                    material_d=mat_d,
                    course=course,
                    rng=rng,
                    settings={},
                )
                seen_contexts.add(f"{form.form_id}:{ctx_id}")
                assert "\\" not in p_txt, f"Backslash in prompt_text for {form.form_id}: {p_txt!r}"
                assert ans_int > 0
                if form.form_id == "comb_wp_must_include_exclude":
                    assert ans_int >= 3, f"Degenerate answer {ans_int} for {p_txt!r}"
                if "bouquet" in p_txt:
                    assert "varieties" in p_txt, f"Missing 'varieties' in bouquet wording: {p_txt!r}"

                e_tex, f_tex = score_effort(tid, p_tex, str(ans_int))
                e_txt, f_txt = score_effort(tid, p_txt, str(ans_int))
                assert e_tex is not None and e_txt is not None
                assert f_tex.get("mode") != "mixed", f"{form.form_id} ({ctx_id}) fell to mixed: {p_txt!r}"
                assert f_tex.get("mode") == f_txt.get("mode"), (
                    f"Mode mismatch {f_tex} vs {f_txt} on {form.form_id}: {p_txt!r}"
                )
                assert e_tex == e_txt, f"Effort mismatch {e_tex} vs {e_txt} on {form.form_id}: {p_txt!r}"

    # Ensure all 3 partition_labeled_* variants including vans were covered without falling to mixed
    assert "comb_wp_partition_and_distribution:partition_labeled_vans" in seen_contexts


def test_two_constraint_committee_verified_by_bruteforce_enumeration() -> None:
    """Verify all three comb_wp_two_constraint_committee subvariants via itertools.combinations."""
    import itertools
    from question_engine.frameworks.statistics import CombinationsFramework

    fw = CombinationsFramework()
    seen_subs: set[str] = set()
    for seed in range(4000, 4050):
        rng = random.Random(seed)
        _, p_txt, ans_int, ctx_id = fw._build_form(
            "comb_wp_two_constraint_committee",
            d=24.0,
            core_d=15.0,
            material_d=6.0,
            course="a2",
            rng=rng,
            settings={},
        )
        nums = [int(x) for x in re.findall(r"\d+", p_txt)]
        if ctx_id.startswith("two_const_3group_min_"):
            seen_subs.add("3group_min")
            r, n1, n2, n3 = nums[0], nums[1], nums[2], nums[3]
            pool = [("A", i) for i in range(n1)] + [("B", i) for i in range(n2)] + [("C", i) for i in range(n3)]
            brute = sum(
                1
                for comb in itertools.combinations(pool, r)
                if sum(1 for g, _ in comb if g == "A") >= 2
                and sum(1 for g, _ in comb if g == "B") >= 2
                and sum(1 for g, _ in comb if g == "C") >= 1
            )
            assert ans_int == brute, (p_txt, ans_int, brute)
        elif ctx_id.startswith("two_const_rival_"):
            seen_subs.add("rival")
            r, n1, n2, k = nums
            pool = [("A", i) for i in range(n1)] + [("B", i) for i in range(n2)]
            brute = sum(
                1
                for comb in itertools.combinations(pool, r)
                if sum(1 for g, _ in comb if g == "B") >= k
                and not (("A", 0) in comb and ("A", 1) in comb)
            )
            assert ans_int == brute, (p_txt, ans_int, brute)
        else:
            seen_subs.add("inc_exc")
            r, n1, n2, k = nums
            pool = [("A", i) for i in range(n1)] + [("B", i) for i in range(n2)]
            brute = sum(
                1
                for comb in itertools.combinations(pool, r)
                if ("A", 0) in comb and ("B", 0) not in comb and sum(1 for g, _ in comb if g == "B") >= k
            )
            assert ans_int == brute, (p_txt, ans_int, brute)
    assert seen_subs == {"3group_min", "rival", "inc_exc"}

