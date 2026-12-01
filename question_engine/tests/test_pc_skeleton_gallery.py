"""Precalc catalog wiring — live reuse engines and former deferred leaves."""

from __future__ import annotations

import pytest

from question_engine.api.handler import _generate_for_type
from question_engine.catalogs.precalculus import CATALOG as PC_CATALOG
from question_engine.generators import GENERATORS


def test_all_pc_catalog_leaves_have_live_generators():
    """No Precalc catalog leaf falls back to precalc_foundations or scaffold."""
    assert len(PC_CATALOG) == 94
    for entry in PC_CATALOG:
        assert entry.generator not in ("scaffold", "precalc_foundations"), entry.id
        assert entry.generator in GENERATORS, (entry.id, entry.generator)


@pytest.mark.parametrize(
    "type_id,pattern,engine",
    [
        ("pc_rational_equations", "EqCancel", "rational_skeleton"),
        ("pc_partial_fraction_decomposition", None, "constructive_pfd"),
        ("pc_functions_operations", None, "function_operations"),
        ("pc_dividing_polynomial_functions", "PolyLongDiv", "poly_long_division"),
        ("pc_exponential_equations_not_requiring_logarithms", None, "exponential_equation_simple"),
        ("pc_3d_vectors_operations", None, "vector_3d_operations"),
        ("pc_cross_products", None, "cross_products"),
        ("pc_average_rates_of_change", None, "average_rate_of_change"),
        ("pc_limits_at_essential_discontinuities", None, "limit_essential"),
        ("pc_continuity", None, "pc_continuity"),
    ],
)
def test_priority_pc_leaves_live(type_id: str, pattern: str | None, engine: str):
    qs = _generate_for_type(
        type_id,
        {"difficulty": 0, "seed": 101, "count": 1, "include_answer_key": True},
    )
    assert qs and qs[0].prompt_latex
    meta = qs[0].metadata or {}
    if pattern:
        assert meta.get("skeleton_pattern") == pattern
    if engine:
        assert meta.get("primitive_engine") == engine or meta.get("generator") == engine


def test_former_deferred_pc_leaves_live():
    for tid in (
        "pc_3d_vectors_operations",
        "pc_piecewise_functions",
        "pc_polynomial_inequalities",
        "pc_limits_at_kinks_and_jumps",
    ):
        qs = _generate_for_type(tid, {"difficulty": 0, "seed": 101, "count": 1})
        assert qs and qs[0].prompt_latex
