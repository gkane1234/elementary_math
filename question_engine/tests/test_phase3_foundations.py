"""Phase 3 regression tests for Precalc deferred upgrades, rewiring, and retirement."""

from __future__ import annotations

import re
from pathlib import Path

from question_engine.api.handler import _generate_for_type
from question_engine.catalog import TYPE_CATALOG
from question_engine.generators.pc_deferred import _solve_sign_chart
from question_engine.qa.topic_fit import norm_prompt
from question_engine.type_readiness import (
    INCORRECT_IMPLEMENTATION_TYPE_IDS,
    type_not_ready,
)

_ROOT = Path(__file__).resolve().parents[2]

_UPGRADED_PC_TOPICS: tuple[str, ...] = (
    "pc_continuity",
    "pc_extrema_intervals_of_increase_and_decrease",
    "pc_power_functions",
    "pc_piecewise_functions",
    "pc_complex_zeros_and_fundamental_theorem_of_algebra",
    "pc_polynomial_inequalities",
    "pc_rational_inequalities",
    "pc_angles_and_angle_measure",
    "pc_parametric_equations",
    "pc_projectile_motion",
    "pc_3d_points_in_three_dimensions",
    "pc_3d_vectors_operations",
    "pc_cross_products",
    "pc_multivariable_linear_systems_and_row_operations",
    "pc_power_series",
)

_BAD_LATEX = (
    re.compile(r"\+-"),
    re.compile(r"--"),
    re.compile(r">="),
    re.compile(r"<="),
    re.compile(r"\(1x\)"),
)


def test_sign_chart_solver_boundary_cases() -> None:
    # (x + 2)(x - 3) > 0  => (-inf, -2) U (3, inf)
    assert _solve_sign_chart([(-2, 1), (3, 1)], [], 1, ">") == r"(-\infty,-2)\cup (3,\infty)"
    # (x + 2)(x - 3) <= 0 => [-2, 3]
    assert _solve_sign_chart([(-2, 1), (3, 1)], [], 1, "<=") == "[-2,3]"
    # -(x - 1)(x - 4) > 0 => (1, 4)
    assert _solve_sign_chart([(1, 1), (4, 1)], [], -1, ">") == "(1,4)"
    # (x - 2)/(x + 3) >= 0 => (-inf, -3) U [2, inf)  (asymptote -3 stays open!)
    assert _solve_sign_chart([(2, 1)], [(-3, 1)], 1, ">=") == r"(-\infty,-3)\cup [2,\infty)"
    # (x - 2)/(x + 3) <= 0 => (-3, 2]
    assert _solve_sign_chart([(2, 1)], [(-3, 1)], 1, "<=") == "(-3,2]"
    # Repeated root: (x - 1)^2 (x - 4) >= 0 => {1} U [4, inf)
    assert _solve_sign_chart([(1, 2), (4, 1)], [], 1, ">=") == r"\{1\}\cup [4,\infty)"
    # Repeated root strict: (x - 1)^2 (x - 4) > 0 => (4, inf)
    assert _solve_sign_chart([(1, 2), (4, 1)], [], 1, ">") == r"(4,\infty)"
    # Repeated root <= 0: (x - 1)^2 (x - 4) <= 0 => (-inf, 4] (1 merged into interval!)
    assert _solve_sign_chart([(1, 2), (4, 1)], [], 1, "<=") == r"(-\infty,4]"
    # Squared asymptote: (x - 4) / (x - 1)^2 <= 0 => (-inf, 1) U (1, 4]
    assert _solve_sign_chart([(4, 1)], [(1, 2)], 1, "<=") == r"(-\infty,1)\cup (1,4]"


def test_upgraded_pc_topics_have_multi_mode_diversity_and_clean_latex() -> None:
    for tid in _UPGRADED_PC_TOPICS:
        norms: set[str] = set()
        modes: set[str] = set()
        for d in (0, 10, 18):
            qs = _generate_for_type(
                tid,
                {"count": 6, "difficulty": d, "seed": 201 + d, "include_answer_key": True},
            )
            assert len(qs) == 6, (tid, d)
            for q in qs:
                p = q.prompt_latex or ""
                a = q.answer_latex or ""
                assert p.strip() and a.strip(), (tid, d, p, a)
                norms.add(norm_prompt(p))
                m = (q.metadata or {}).get("mode")
                if m:
                    modes.add(str(m))
                for pat in _BAD_LATEX:
                    assert not pat.search(p), f"{tid} prompt bad latex ({pat.pattern}): {p}"
                    assert not pat.search(a), f"{tid} answer bad latex ({pat.pattern}): {a}"
        assert len(norms) >= 4, f"{tid} low template diversity: {len(norms)}/18"
        assert len(modes) >= 3, f"{tid} too few modes: {modes}"


def test_pc_piecewise_branches_are_distinct() -> None:
    for d in (0, 8, 16):
        qs = _generate_for_type(
            "pc_piecewise_functions",
            {"count": 12, "difficulty": d, "seed": 77 + d, "include_answer_key": True},
        )
        for q in qs:
            p = q.prompt_latex or ""
            m = re.search(r"\\begin\{cases\}(.*?)\\end\{cases\}", p)
            assert m, p
            rows = [r.split(",&")[0].strip() for r in m.group(1).split(r"\\")]
            if len(rows) == 2:
                assert rows[0] != rows[1], f"identical piecewise branches: {p}"


def test_pc_motion_along_a_line_shares_calculus_generator() -> None:
    entry = next(e for e in TYPE_CATALOG if e.id == "pc_motion_along_a_line")
    assert entry.generator == "motion_along_a_line"

    forms: set[str] = set()
    for d in (0, 10, 18, 22):
        qs = _generate_for_type(
            "pc_motion_along_a_line",
            {"count": 4, "difficulty": d, "seed": 301 + d, "include_answer_key": True},
        )
        for q in qs:
            meta = q.metadata or {}
            assert meta.get("generator") == "motion_along_a_line"
            forms.add(str(meta.get("form_id")))
    assert {"eval_velocity", "particle_at_rest", "cubic_at_rest"} <= forms


def test_pc_mathematical_induction_is_retired_in_py_and_ts() -> None:
    assert "pc_mathematical_induction" in INCORRECT_IMPLEMENTATION_TYPE_IDS
    assert type_not_ready("pc_mathematical_induction")

    ts_readiness = (_ROOT / "lib" / "diagram-readiness.ts").read_text(encoding="utf-8")
    assert '"pc_mathematical_induction"' in ts_readiness

    ts_curriculum = (_ROOT / "lib" / "curriculum.ts").read_text(encoding="utf-8")
    assert 'type_id: "pc_mathematical_induction"' not in ts_curriculum
