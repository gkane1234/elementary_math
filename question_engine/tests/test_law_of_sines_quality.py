"""Targeted quality, CAS verification, and continuous-D regression tests for law_of_sines."""

from __future__ import annotations

import math
import random
import re

import pytest
import sympy as sp

import question_engine.types  # noqa: F401
from question_engine.api.handler import _generate_for_type
from question_engine.core.registry import get_catalog_entry
from question_engine.generators.law_of_sines import (
    AREA_AND_LAWS_FORMS,
    LAW_OF_SINES_FORMS,
    _EXACT_SIN_DEG,
)
from question_engine.ml.effort import score_effort
from question_engine.verification.cas import assert_equivalent
from scripts.ci_pr_samples import prompt_skeleton, validate_latex_python
from scripts.quality_queue import run_quality_scan

ALL_LAW_OF_SINES_TOPICS = (
    "a2_trigonometry_the_law_of_sines",
    "pc_law_of_sines",
    "a2_trigonometry_area_and_laws_of_sines_and_cosines",
    "pc_area_and_laws_of_sines_and_cosines",
)

LOS_ONLY_TOPICS = (
    "a2_trigonometry_the_law_of_sines",
    "pc_law_of_sines",
)

AREA_LAWS_TOPICS = (
    "a2_trigonometry_area_and_laws_of_sines_and_cosines",
    "pc_area_and_laws_of_sines_and_cosines",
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


def _parse_answer_expr(answer_latex: str) -> sp.Expr:
    """Parse exact SymPy radical/integer/fraction LaTeX strings cleanly."""
    s = answer_latex.strip()
    # Replace \sqrt{N} first so \frac{...}{...} sees no nested braces.
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", s)
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
    # Implicit multiplication like 10 sqrt(2) or 6 sqrt(105)
    s = re.sub(r"(\d)\s*sqrt\(", r"\1*sqrt(", s)
    return sp.sympify(s)


def _extract_first_float(s: str) -> float:
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    assert m, f"Expected numeric value in {s!r}"
    return float(m.group(0))


@pytest.mark.parametrize("type_id", ALL_LAW_OF_SINES_TOPICS)
def test_deterministic_seeding_isolated_from_global_random(type_id: str) -> None:
    for d in (0.0, 7.3, 15.6, 23.4):
        for seed in (101, 4099, 98765):
            random.seed(111)
            q1 = _gen_one(type_id, d, seed)
            # Scramble global random between calls
            random.seed(999999)
            _ = [random.random() for _ in range(25)]
            q2 = _gen_one(type_id, d, seed)

            assert q1.prompt_latex == q2.prompt_latex
            assert q1.prompt_text == q2.prompt_text
            assert q1.answer_latex == q2.answer_latex
            assert q1.metadata["form_id"] == q2.metadata["form_id"]


@pytest.mark.parametrize("type_id", ALL_LAW_OF_SINES_TOPICS)
def test_latex_valid_and_plain_prompt_text_clean(type_id: str) -> None:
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
            assert "cost_pad" not in (q.metadata or {})
            if type_id == "a2_trigonometry_the_law_of_sines":
                assert q.metadata.get("skeleton_pattern") == "LawOfSines"


def test_cas_exact_forms_verified_with_sympy() -> None:
    """Verify every exact-radical / exact-Heron / cosine-ratio problem via SymPy."""
    exact_hits = 0
    for type_id in ALL_LAW_OF_SINES_TOPICS:
        for d in (1.5, 3.0, 5.5, 13.5, 19.5, 24.0):
            for seed in range(100, 125):
                q = _gen_one(type_id, d, seed)
                meta = q.metadata or {}
                if not meta.get("exact"):
                    continue
                exact_hits += 1
                case = meta.get("case")
                ans_expr = _parse_answer_expr(q.answer_latex or "")
                prompt = q.prompt_latex or ""

                if case == "AAS_exact":
                    angs = [int(x) for x in re.findall(r"m\\angle\s+[A-Z]\s*=\s*(\d+)\^\\circ", prompt)]
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    assert len(angs) == 2 and len(sides) == 1
                    expected = sp.Integer(sides[0]) * _EXACT_SIN_DEG[angs[1]] / _EXACT_SIN_DEG[angs[0]]
                    assert_equivalent(ans_expr, expected)
                elif case == "ASA_exact_15deg":
                    angs = [int(x) for x in re.findall(r"m\\angle\s+[A-Z]\s*=\s*(\d+)\^\\circ", prompt)]
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    assert len(angs) == 2 and len(sides) == 1
                    ang3 = 180 - angs[0] - angs[1]
                    expected = sp.Integer(sides[0]) * _EXACT_SIN_DEG[angs[0]] / _EXACT_SIN_DEG[ang3]
                    assert_equivalent(ans_expr, expected)
                elif case == "area_SAS_exact":
                    angs = [int(x) for x in re.findall(r"m\\angle\s+[A-Z]\s*=\s*(\d+)\^\\circ", prompt)]
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    assert len(angs) == 1 and len(sides) == 2
                    expected = sp.Rational(1, 2) * sides[0] * sides[1] * _EXACT_SIN_DEG[angs[0]]
                    assert_equivalent(ans_expr, expected)
                elif case == "area_Heron_exact":
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    assert len(sides) == 3
                    a, b, c = sides
                    assert a + b > c and a + c > b and b + c > a
                    s = sp.Rational(a + b + c, 2)
                    expected = sp.sqrt(s * (s - a) * (s - b) * (s - c))
                    assert_equivalent(ans_expr, expected)
                elif case == "area_exact_cos_ratio":
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    m_cos = re.search(r"\\cos\s+[A-Z]\s*=\s*(-?)\s*\\frac\{(\d+)\}\{(\d+)\}", prompt)
                    assert len(sides) == 2 and m_cos, f"Failed to parse cos ratio from {prompt!r}"
                    sign = -1 if m_cos.group(1) == "-" else 1
                    cos_v = sp.Rational(sign * int(m_cos.group(2)), int(m_cos.group(3)))
                    expected = sp.Rational(1, 2) * sides[0] * sides[1] * sp.sqrt(1 - cos_v**2)
                    assert_equivalent(ans_expr, expected)

    assert exact_hits >= 40, f"Expected broad exact-form coverage, got {exact_hits}"


def test_numeric_mathematical_consistency_across_forms() -> None:
    """Verify SSA ambiguity, perimeter, quadrilateral, and inverse-area math."""
    seen_forms: set[str] = set()
    for type_id in ALL_LAW_OF_SINES_TOPICS:
        for d in (1.2, 6.4, 11.8, 16.5, 22.7):
            for seed in range(200, 226):
                q = _gen_one(type_id, d, seed)
                meta = q.metadata or {}
                fid = meta.get("form_id", "")
                seen_forms.add(fid)
                case = meta.get("case", "")
                prompt = q.prompt_latex or ""
                ans = q.answer_latex or ""

                if case == "SSA_ambiguous_count":
                    angs = [int(x) for x in re.findall(r"m\\angle\s+[A-Z]\s*=\s*(\d+)\^\\circ", prompt)]
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    ang1, side1, side2 = angs[0], sides[0], sides[1]
                    h = side2 * math.sin(math.radians(ang1))
                    if ang1 >= 90:
                        expected_n = 1 if side1 > side2 else 0
                    elif side1 < h:
                        expected_n = 0
                    elif side1 >= side2:
                        expected_n = 1
                    else:
                        expected_n = 2
                    assert int(ans) == expected_n
                elif case == "SSA_ambiguous_two_angles":
                    angs = [int(x) for x in re.findall(r"m\\angle\s+[A-Z]\s*=\s*(\d+)\^\\circ", prompt)]
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    b1, b2 = [float(x) for x in re.findall(r"\d+\.\d+", ans)]
                    assert abs((b1 + b2) - 180.0) <= 0.25
                    expected_b1 = math.degrees(math.asin(sides[1] * math.sin(math.radians(angs[0])) / sides[0]))
                    assert abs(b1 - expected_b1) <= 0.1
                    assert angs[0] + b2 < 178.0
                elif case == "SSA_ambiguous_two_sides":
                    vals = [float(x) for x in re.findall(r"\d+\.\d+", ans)]
                    assert len(vals) == 2 and vals[0] < vals[1]
                elif case == "solve_perimeter":
                    angs = [int(x) for x in re.findall(r"m\\angle\s+[A-Z]\s*=\s*(\d+)\^\\circ", prompt)]
                    sides = [int(x) for x in re.findall(r"(?<![A-Za-z])[a-z]\s*=\s*(\d+)", prompt)]
                    ang3 = 180 - angs[0] - angs[1]
                    s3 = sides[0]
                    expected_p = s3 * (
                        1.0
                        + math.sin(math.radians(angs[0])) / math.sin(math.radians(ang3))
                        + math.sin(math.radians(angs[1])) / math.sin(math.radians(ang3))
                    )
                    assert abs(_extract_first_float(ans) - expected_p) <= 0.1
                elif case == "pc_area_to_law_of_cosines_side":
                    nums = [int(x) for x in re.findall(r"\b\d+\b", prompt)]
                    area_k, a_s, b_s = nums[0], nums[1], nums[2]
                    sin_c = (2.0 * area_k) / (a_s * b_s)
                    cos_c = math.sqrt(1.0 - sin_c**2)
                    if meta.get("obtuse"):
                        cos_c = -cos_c
                    expected_c = math.sqrt(a_s**2 + b_s**2 - 2.0 * a_s * b_s * cos_c)
                    assert abs(_extract_first_float(ans) - expected_c) <= 0.1

    # Ensure both families exercise broad form coverage
    expected_los = {f.form_id for f in LAW_OF_SINES_FORMS}
    expected_area = {f.form_id for f in AREA_AND_LAWS_FORMS}
    assert expected_los.issubset(seen_forms), f"Missing LoS forms: {expected_los - seen_forms}"
    assert expected_area.issubset(seen_forms), f"Missing Area forms: {expected_area - seen_forms}"


def test_quadrant_bearings_valid_and_navigation_speeds_realistic() -> None:
    """Every quadrant bearing angle must lie strictly in (0, 90) and speeds must fit craft."""
    bearing_re = re.compile(r"\b([NS])\s+(\d+)°\s+([EW])\b")
    nav_hits = 0
    for tid in ("a2_trigonometry_area_and_laws_of_sines_and_cosines", "pc_area_and_laws_of_sines_and_cosines", "a2_trigonometry_the_law_of_sines", "pc_law_of_sines"):
        for d in (15.0, 21.0, 24.5):
            for seed in range(500, 560):
                q = _gen_one(tid, d, seed)
                txt = q.prompt_text or ""
                meta = q.metadata or {}
                if "bearing" not in txt.lower():
                    continue
                bearings = bearing_re.findall(txt)
                assert bearings, f"Expected quadrant bearing in {txt!r}"
                for ns, deg_s, ew in bearings:
                    deg = int(deg_s)
                    assert 0 < deg < 90, f"Invalid quadrant bearing {ns} {deg}° {ew} in {txt!r}"
                if meta.get("case") == "area_word_navigation":
                    nav_hits += 1
                    speeds = [int(x) for x in re.findall(r"travels at (\d+) (?:km|mi)/h", txt)]
                    assert len(speeds) == 2
                    cid = meta.get("context_id")
                    if cid == "hikers_trailhead":
                        assert all(2 <= v <= 5 for v in speeds), speeds
                    elif cid == "planes_airfield":
                        assert all(100 <= v <= 230 for v in speeds), speeds
                    elif cid == "ships_harbor":
                        assert all(12 <= v <= 36 for v in speeds), speeds
    assert nav_hits >= 10


def test_a2_law_of_sines_never_emits_15deg_sum_diff_identities() -> None:
    """A2 Law of Sines precedes sum/difference identities and must never emit 15/75/105/165 exact prompts."""
    forbidden_angles = {"15", "75", "105", "165"}
    for d in (1.0, 7.0, 13.5, 19.0, 24.5):
        for seed in range(600, 640):
            q = _gen_one("a2_trigonometry_the_law_of_sines", d, seed)
            meta = q.metadata or {}
            assert meta.get("form_id") != "los_exact_obtuse_15deg"
            assert meta.get("case") != "ASA_exact_15deg"
            if meta.get("exact"):
                angs = re.findall(r"m\\angle\s+[A-Z]\s*=\s*(\d+)\^\\circ", q.prompt_latex or "")
                assert not (set(angs) & forbidden_angles), f"Forbidden A2 exact angle in {q.prompt_latex!r}"

    # Meanwhile PC does support los_exact_obtuse_15deg with positive-first radical numerators
    pc_15_hits = 0
    for seed in range(600, 670):
        q = _gen_one("pc_law_of_sines", 21.0, seed)
        if (q.metadata or {}).get("case") == "ASA_exact_15deg":
            pc_15_hits += 1
            ans = q.answer_latex or ""
            assert not ans.startswith("-") and not ans.startswith(r"\frac{-"), f"Leading negative in {ans!r}"
    assert pc_15_hits >= 3


def test_quadrilaterals_are_strictly_convex() -> None:
    """Both quadrilateral area variants must produce strictly convex quadrilaterals (all angles < 166 deg)."""
    quad_hits = 0
    for tid in AREA_LAWS_TOPICS:
        for d in (16.0, 21.5, 24.5):
            for seed in range(700, 780):
                q = _gen_one(tid, d, seed)
                meta = q.metadata or {}
                case = meta.get("case")
                txt = q.prompt_text or ""
                if case == "area_quadrilateral_cosines_heron":
                    quad_hits += 1
                    m = re.search(r"AB = (\d+), BC = (\d+), CD = (\d+), DA = (\d+), and m∠B = (\d+)°", txt)
                    assert m, txt
                    ab, bc, cd, da, ang_b = (int(m.group(i)) for i in range(1, 6))
                    ac = math.sqrt(ab * ab + bc * bc - 2.0 * ab * bc * math.cos(math.radians(ang_b)))
                    assert cd + da > ac and abs(cd - da) < ac
                    ang_bac = math.degrees(math.acos(max(-1.0, min(1.0, (ab * ab + ac * ac - bc * bc) / (2 * ab * ac)))))
                    ang_bca = math.degrees(math.acos(max(-1.0, min(1.0, (bc * bc + ac * ac - ab * ab) / (2 * bc * ac)))))
                    ang_dac = math.degrees(math.acos(max(-1.0, min(1.0, (da * da + ac * ac - cd * cd) / (2 * da * ac)))))
                    ang_dca = math.degrees(math.acos(max(-1.0, min(1.0, (cd * cd + ac * ac - da * da) / (2 * cd * ac)))))
                    ang_d = 180.0 - ang_dac - ang_dca
                    assert ang_bac + ang_dac <= 166.0
                    assert ang_bca + ang_dca <= 166.0
                    assert 14.0 <= ang_b <= 166.0 and 14.0 <= ang_d <= 166.0
                elif case == "area_quadrilateral_sas_asa":
                    quad_hits += 1
                    m = re.search(
                        r"AC = (\d+).*AB = (\d+), m∠BAC = (\d+)°, m∠DAC = (\d+)°, and m∠ACD = (\d+)°",
                        txt,
                    )
                    assert m, txt
                    ac, ab, ang_bac, ang_dac, ang_acd = (int(m.group(i)) for i in range(1, 6))
                    bc = math.sqrt(ac * ac + ab * ab - 2.0 * ac * ab * math.cos(math.radians(ang_bac)))
                    ang_bca = math.degrees(math.acos(max(-1.0, min(1.0, (bc * bc + ac * ac - ab * ab) / (2 * bc * ac)))))
                    ang_b = 180.0 - ang_bac - ang_bca
                    ang_d = 180.0 - ang_dac - ang_acd
                    assert ang_bac + ang_dac <= 166.0
                    assert ang_bca + ang_acd <= 166.0
                    assert 14.0 <= ang_b <= 166.0 and 14.0 <= ang_d <= 166.0
    assert quad_hits >= 20


def test_hillside_and_bearing_wording_and_d_gating() -> None:
    """Verify hillside excludes cliffs/canyons, bearings introduce target cleanly, and low/high D bounds hold."""
    hillside_hits = 0
    bearing_los_hits = 0
    for tid in LOS_ONLY_TOPICS:
        for d in (4.5, 6.0, 8.5):
            for seed in range(900, 945):
                q = _gen_one(tid, d, seed)
                assert (q.metadata or {}).get("case") != "word_perpendicular_width"

        for d in (15.0, 21.0, 24.5):
            for seed in range(900, 950):
                q = _gen_one(tid, d, seed)
                meta = q.metadata or {}
                txt = q.prompt_text or ""
                if meta.get("case") == "word_hillside_elevation":
                    hillside_hits += 1
                    assert "cliff" not in txt.lower() and "canyon" not in txt.lower()
                elif meta.get("case") == "word_bearing_los":
                    bearing_los_hits += 1
                    assert "surveyor travels" not in txt.lower()
                    assert not re.search(r"\.\s+The (?:wildfire|cargo ship|sailboat|aircraft)\b", txt)
    assert hillside_hits >= 5 and bearing_los_hits >= 5

    for tid in AREA_LAWS_TOPICS:
        for d in (18.5, 21.5, 24.5):
            for seed in range(900, 945):
                q = _gen_one(tid, d, seed)
                assert (q.metadata or {}).get("case") != "area_parallelogram_heron"


def test_effort_heuristics_and_40seed_monotonic_progression() -> None:
    """Verify solve_angle on real SSA_unique_angle, obtuse guard, ASA_exact_15deg, and 40-seed monotonic effort."""
    from question_engine.ml.effort import effort_law_of_sines_cosines
    from question_engine.ml.effort_calc import effort_law_of_sines_cosines_pc

    # AAS direct side must NOT set solve_angle=True
    aas_p = r"\text{In } \triangle ABC\text{, } m\angle A = 40^\circ\text{, } m\angle B = 60^\circ\text{, and } a = 10\text{. Find } b \text{ to the nearest tenth.}"
    _, fa2 = effort_law_of_sines_cosines(aas_p, "13.5")
    _, fpc = effort_law_of_sines_cosines_pc(aas_p, "13.5")
    assert not fa2.get("solve_angle")
    assert not fpc.get("solve_angle")

    # Real generated SSA_unique_angle prompt_latex AND prompt_text MUST set solve_angle=True
    ssa_q = None
    for seed in range(200, 260):
        cand = _gen_one("a2_trigonometry_the_law_of_sines", 9.0, seed)
        if (cand.metadata or {}).get("case") == "SSA_unique_angle":
            ssa_q = cand
            break
    assert ssa_q is not None
    for text_variant in (ssa_q.prompt_latex or "", ssa_q.prompt_text or ""):
        _, fa_ssa = effort_law_of_sines_cosines(text_variant, ssa_q.answer_latex or "")
        _, fpc_ssa = effort_law_of_sines_cosines_pc(text_variant, ssa_q.answer_latex or "")
        assert fa_ssa.get("solve_angle") is True, text_variant
        assert fpc_ssa.get("solve_angle") is True, text_variant

    # Distances like 115 m / 138 m must NOT trigger obtuse=True
    dist_p = r"\text{Two markers are } 115\text{ m apart with sightlines } 42^\circ \text{ and } 58^\circ\text{, distance } 138\text{ m.}"
    _, f_a2_dist = effort_law_of_sines_cosines(dist_p, "85.2")
    _, f_pc_dist = effort_law_of_sines_cosines_pc(dist_p, "85.2")
    assert not f_a2_dist.get("obtuse")
    assert not f_pc_dist.get("obtuse")

    # Perpendicular distance must get multi_step credit
    perp_p = r"\text{From two buoys placed 100 m apart, sightlines form angles of } 45^\circ \text{ and } 60^\circ\text{. Find the perpendicular distance to the baseline.}"
    ep, fp = effort_law_of_sines_cosines(perp_p, "63.4")
    epc, fppc = effort_law_of_sines_cosines_pc(perp_p, "63.4")
    assert fp.get("multi_step") is True and fppc.get("multi_step") is True
    assert ep >= 9.0 and epc >= 9.0

    # ASA_exact_15deg in PC must credit third_angle + sum_diff_exact and score >= 12.0
    exact15_q = None
    for seed in range(600, 670):
        cand = _gen_one("pc_law_of_sines", 21.0, seed)
        if (cand.metadata or {}).get("case") == "ASA_exact_15deg":
            exact15_q = cand
            break
    assert exact15_q is not None
    e15, f15 = effort_law_of_sines_cosines_pc(exact15_q.prompt_latex or "", exact15_q.answer_latex or "")
    assert f15.get("third_angle") is True and f15.get("sum_diff_exact") is True
    assert e15 >= 12.0

    # 40-seed monotonic effort check across D ladder for all 4 topics
    d_ladder = (0, 5, 10, 14, 18, 20, 22, 25)
    for tid in ALL_LAW_OF_SINES_TOPICS:
        means: list[float] = []
        for d in d_ladder:
            vals: list[float] = []
            for seed in range(1000, 1040):
                q = _gen_one(tid, float(d), seed)
                e, _ = score_effort(tid, q.prompt_latex or "", q.answer_latex or "")
                assert e is not None
                vals.append(e)
            means.append(sum(vals) / len(vals))
        for prev, curr in zip(means, means[1:]):
            assert curr >= prev - 0.15, f"{tid} effort inversion across {d_ladder}: {means}"
        assert means[2] > means[0] + 2.0, f"{tid} weak D=0->10 climb: {means}"
        assert means[4] > means[2] + 3.0, f"{tid} weak D=10->18 climb: {means}"
        assert means[7] >= means[4], f"{tid} D=18->25 drop: {means}"


@pytest.mark.parametrize("type_id", ALL_LAW_OF_SINES_TOPICS)
def test_continuous_d_scaling_and_no_low_d_leak_at_high_d(type_id: str) -> None:
    low_only_forms = {
        "los_aas_direct_side",
        "los_aas_special_exact",
        "area_sas_direct",
        "area_sas_exact_special",
        "area_heron_integer_semi",
    }

    low_efforts: list[float] = []
    high_efforts: list[float] = []

    for d in (0.4, 1.8):
        for seed in range(300, 308):
            q = _gen_one(type_id, d, seed)
            e, _ = score_effort(type_id, q.prompt_latex or "", q.answer_latex or "")
            assert e is not None
            low_efforts.append(e)

    for d in (13.4, 17.8, 22.6, 24.5):
        skels: set[str] = set()
        for seed in range(310, 318):
            q = _gen_one(type_id, d, seed)
            fid = (q.metadata or {}).get("form_id")
            assert fid not in low_only_forms, f"Low-D 1-step form {fid!r} leaked at D={d}"
            skels.add(prompt_skeleton(q.prompt_latex or ""))
            e, _ = score_effort(type_id, q.prompt_latex or "", q.answer_latex or "")
            assert e is not None
            high_efforts.append(e)
        assert len(skels) >= 4 if d >= 20.0 else len(skels) >= 3, f"{type_id} at D={d} collapsed to {len(skels)} skeletons"

    assert sum(high_efforts) / len(high_efforts) > sum(low_efforts) / len(low_efforts) + 2.0


def test_chapter_collision_partition_between_los_and_area_topics() -> None:
    for d in (0.0, 5.5, 10.2, 15.7, 20.1, 24.8):
        for seed in (101, 202, 303, 404, 505):
            for tid in LOS_ONLY_TOPICS:
                q = _gen_one(tid, d, seed)
                pl = (q.prompt_latex or "").lower()
                assert "area" not in pl
                assert "quadrilateral" not in pl
                assert "parallelogram" not in pl
                assert "cosine" not in pl

            for tid in AREA_LAWS_TOPICS:
                q = _gen_one(tid, d, seed)
                pl = (q.prompt_latex or "").lower()
                assert "area" in pl
                if tid == "a2_trigonometry_area_and_laws_of_sines_and_cosines":
                    # Matches A2 catalog instruction_text="Find the area."
                    assert ("find" in pl or "compute" in pl) and "area" in pl


def test_batch_anti_repetition_on_worksheet_count() -> None:
    for type_id in ALL_LAW_OF_SINES_TOPICS:
        for d in (2.0, 10.0, 18.0):
            qs = _generate_for_type(
                type_id,
                {"difficulty": d, "seed": 777, "count": 5, "include_answer_key": True},
            )
            prompts = {q.prompt_latex for q in qs}
            forms = {(q.metadata or {}).get("form_id") for q in qs}
            assert len(prompts) == 5
            assert len(forms) >= 2


def test_quality_queue_scan_zero_defects_for_law_of_sines_and_no_chapter_collisions() -> None:
    type_ids = (
        "pc_area_and_laws_of_sines_and_cosines",
        "pc_law_of_sines",
        "pc_law_of_cosines",
        "a2_trigonometry_area_and_laws_of_sines_and_cosines",
        "a2_trigonometry_the_law_of_sines",
        "a2_trigonometry_the_law_of_cosines",
    )
    entries = [get_catalog_entry(tid) for tid in type_ids]
    report = run_quality_scan(entries=entries, seed_salt="5a6d01bf76b6")
    by_tid = {rec["type_id"]: rec for rec in report["topics"]}
    for tid in ALL_LAW_OF_SINES_TOPICS:
        assert by_tid[tid]["defects"] == [], f"{tid} flagged: {by_tid[tid]}"
