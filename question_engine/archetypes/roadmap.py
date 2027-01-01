"""Course-agnostic domain taxonomy and migration roadmap for all repository topics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from .schema import GLOBAL_ARCHETYPE_REGISTRY, ArchetypeRegistry

CANONICAL_DOMAINS: tuple[tuple[str, str], ...] = (
    ("number_theory", "Divisibility, Primes, Factors, GCF & LCM"),
    ("factoring", "Polynomial & Algebraic Factoring"),
    ("fractions_decimals_percents", "Fractions, Decimals & Percents"),
    ("ratios_proportions_rates", "Ratios, Proportions, Rates & Variation"),
    ("arithmetic_and_expressions", "Arithmetic, Integers, Order of Ops & Expressions"),
    ("linear_equations_inequalities", "Linear & Absolute-Value Equations/Inequalities"),
    ("linear_functions_graphing", "Slope, Coordinate Plane & Linear Graphing"),
    ("systems_and_matrices", "Systems of Equations/Inequalities & Matrices"),
    ("exponents_and_radicals", "Exponents, Scientific Notation & Radicals"),
    ("polynomials_and_rationals", "Polynomial & Rational Operations/Equations"),
    ("quadratics_and_complex", "Quadratics, Discriminant & Complex Numbers"),
    ("functions_and_conics", "General Functions, Relations & Conic Sections"),
    ("exponentials_logs_sequences", "Exponentials, Logarithms, Sequences & Series"),
    ("trigonometry_and_vectors", "Trigonometry, Identities, Polar & Vectors"),
    ("probability_combinatorics_stats", "Probability, Combinatorics & Statistics"),
    ("geometry", "Euclidean & Coordinate Geometry"),
    ("calculus", "Limits, Continuity, Derivatives & Integrals"),
)

import re

_KEYWORD_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("number_theory", ("divisibility", "prime_factor", "greatest_common_factor", "least_common_multiple", "gcf", "lcm")),
    ("trigonometry_and_vectors", ("trigonometry", "trig", "radian", "coterminal", "law_of_sines", "law_of_cosines", "laws_of_sines", "polar", "parametric", "vector", "fundamental_identities", "identities", "angle", "dot_product", "cross_product", "3d_points", "sine_cosine_tangent", "missing_sides_of_triangles")),
    ("factoring", ("factoring",)),
    ("calculus", ("calc_", "limit", "deriv", "integr", "continuity", "differentiation", "area_under_a_curve", "instantaneous_rate", "extrema", "motion_along_a_line")),
    ("exponentials_logs_sequences", ("exponential", "logarithm", "sequence", "series", "writing_logs", "compound_interest", "mathematical_induction")),
    ("quadratics_and_complex", ("quadratic", "completing_the_square", "discriminant", "complex_number", "projectile_motion")),
    ("exponents_and_radicals", ("radical", "rational_exponent", "scientific_notation", "properties_of_exponents", "squares_and_square_roots", "square_root")),
    ("geometry", ("geo_", "parallelogram", "trapezoid", "kite", "polygon", "classifying_and_naming", "plane_figures", "quadrilateral", "pa_transformations", "pythagorean_theorem", "area_of_triangles", "g6_triangles", "volume_and_surface_area", "surface_area_of_a_cube", "shapes_and_perimeter")),
    ("probability_combinatorics_stats", ("probabilit", "combination", "permutation", "sample_space", "statistic", "mean", "median", "box_plot", "dot_plot", "histogram", "center_and_spread", "scatter_plot", "visualizing_data")),
    ("systems_and_matrices", ("system", "matric", "determinant")),
    ("polynomials_and_rationals", ("rational_expression", "rational_function", "rational_simplification", "pc_rational_equations", "pc_rational_inequalities", "polynomial", "binomial_theorem", "remainder_theorem", "fundamental_theorem_of_algebra", "partial_fraction")),
    ("functions_and_conics", ("conic", "circle", "ellipse", "hyperbola", "parabola", "general_functions", "relations", "functions_operations", "evaluating_graphing_functions", "piecewise_function", "power_function", "transformations_of_graphs", "inverses", "average_rates_of_change")),
    ("ratios_proportions_rates", ("ratio", "proportion", "rate", "variation", "converting_units", "similar_figures")),
    ("fractions_decimals_percents", ("fraction", "decimal", "percent", "markup", "discount")),
    ("linear_functions_graphing", ("slope", "graphing_linear", "writing_linear", "coordinate_plane", "plotting_points")),
    ("linear_equations_inequalities", ("equation", "inequalit", "age_word_problems", "coin_word_problems", "consecutive_integers_word_problems", "mixture_word_problems", "work_word_problems")),
)

_TOKEN_BOUNDARY_KEYWORDS = frozenset({"ratio", "rate", "gcf", "lcm", "mean", "median", "polar", "trig", "limit", "series", "slope", "angle"})


def _keyword_matches(low: str, kw: str) -> bool:
    if kw in _TOKEN_BOUNDARY_KEYWORDS:
        return bool(re.search(rf"(?:^|_){re.escape(kw)}s?(?:$|_)", low))
    return kw in low


def classify_topic_domain(
    type_id: str,
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> str:
    """Map a ``type_id`` to its canonical course-agnostic migration domain."""
    archs = registry.archetypes_for_topic(type_id)
    if archs:
        return archs[0].domain
    low = str(type_id or "").lower()
    for domain_id, keywords in _KEYWORD_RULES:
        if any(_keyword_matches(low, kw) for kw in keywords):
            return domain_id
    return "arithmetic_and_expressions"


def summarize_migration_roadmap(
    all_type_ids: Iterable[str],
    registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY,
) -> list[dict[str, Any]]:
    """Summarize total vs. migrated topics per canonical domain."""
    grouped: dict[str, list[str]] = defaultdict(list)
    migrated: dict[str, int] = defaultdict(int)
    seen: set[str] = set()

    for tid in sorted(all_type_ids):
        seen.add(tid)
        dom = classify_topic_domain(tid, registry=registry)
        grouped[dom].append(tid)
        if registry.has_topic(tid):
            migrated[dom] += 1

    # Include archetype-only topics (e.g. pc_factoring_fractional_exponents).
    archetype_only: dict[str, int] = defaultdict(int)
    for dom in registry.all_domains():
        for tid in registry.all_topics(domain=dom):
            if tid not in seen:
                archetype_only[dom] += 1

    titles = dict(CANONICAL_DOMAINS)
    rows: list[dict[str, Any]] = []
    for dom_id, title in CANONICAL_DOMAINS:
        total = len(grouped.get(dom_id, ()))
        mig = migrated.get(dom_id, 0)
        extra = archetype_only.get(dom_id, 0)
        if total == 0 and extra == 0:
            continue
        rows.append({
            "domain": dom_id,
            "title": titles.get(dom_id, title),
            "total_catalog_topics": total,
            "migrated_catalog_topics": mig,
            "archetype_only_topics": extra,
            "remaining_catalog_topics": total - mig,
            "sample_topics": grouped.get(dom_id, ())[:3],
        })
    return rows
