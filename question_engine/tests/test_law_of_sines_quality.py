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
            for seed in range(200, 218):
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
        assert len(skels) >= 3, f"{type_id} at D={d} collapsed to {len(skels)} skeletons"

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
