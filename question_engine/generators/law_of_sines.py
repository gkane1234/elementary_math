"""Law of Sines and Triangle Area & Laws generators (Algebra 2 & Precalculus).

Cleanly partitions the 4 catalog topics routed through ``law_of_sines``:
- ``a2_trigonometry_the_law_of_sines`` / ``pc_law_of_sines``:
  Strictly Law of Sines (AAS, ASA, special-angle exact radicals, unambiguous SSA,
  0/1/2-triangle ambiguous SSA, multi-step perimeter/altitude, double-elevation &
  surveying/navigation word problems).
- ``a2_trigonometry_area_and_laws_of_sines_and_cosines`` / ``pc_area_and_laws_of_sines_and_cosines``:
  Strictly Triangle Area & Mixed Laws (SAS area, exact special-angle SAS area,
  Heron's formula, AAS/ASA -> Law of Sines -> Area, SSA -> Area, exact cosine-ratio
  area, two-triangle quadrilateral area via Law of Cosines + Heron/Law of Sines,
  applied area word problems, and Precalculus inverse-area -> angle / Law of Cosines).

Uses ``question_engine.frameworks.form_selector`` for 3-axis difficulty budgeting,
smooth overlapping soft-D curves with finite upper bounds on low-D 1-step forms,
skill gating, and ``pick_context`` for decoupled word-problem settings.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Any

import sympy as sp

from question_engine.core.models import Question
from question_engine.frameworks.difficulty_budget import (
    clamp_difficulty,
    settings_difficulty_band,
)
from question_engine.frameworks.form_selector import (
    DifficultySplit,
    FormSpec,
    resolve_rng,
    resolve_skill_policy,
    select_form,
    split_difficulty_budget,
)
from question_engine.generators.utils import make_questions
from question_engine.settings.params import apply_triangle_laws_continuous_knobs
from question_engine.word_problems.contexts import pick_context

# Exact sines for special angles (degrees) used for SymPy-exact radical answers.
_EXACT_SIN_DEG: dict[int, sp.Expr] = {
    15: (sp.sqrt(6) - sp.sqrt(2)) / 4,
    30: sp.Rational(1, 2),
    45: sp.sqrt(2) / 2,
    60: sp.sqrt(3) / 2,
    75: (sp.sqrt(6) + sp.sqrt(2)) / 4,
    105: (sp.sqrt(6) + sp.sqrt(2)) / 4,
    120: sp.sqrt(3) / 2,
    135: sp.sqrt(2) / 2,
    150: sp.Rational(1, 2),
}

_TRIANGLE_VERTICES: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("A", "B", "C", "a", "b", "c"),
    ("P", "Q", "R", "p", "q", "r"),
    ("D", "E", "F", "d", "e", "f"),
    ("X", "Y", "Z", "x", "y", "z"),
    ("L", "M", "N", "l", "m", "n"),
)


@dataclass(frozen=True)
class SightingContext:
    """Decoupled context for two-station / indirect Law of Sines measurement."""

    context_id: str
    station_plural: str
    station_a: str
    station_b: str
    target_indef: str
    target_def: str
    unit: str


_SIGHTING_CONTEXTS: tuple[SightingContext, ...] = (
    SightingContext("ranger_lookout", "ranger towers", "Tower A", "Tower B", "a wildfire", "the wildfire", "km"),
    SightingContext("coastal_lighthouse", "lighthouses", "Lighthouse A", "Lighthouse B", "a cargo ship", "the cargo ship", "km"),
    SightingContext("river_survey", "survey stakes", "Point A", "Point B", "a tree on the opposite bank", "the tree", "m"),
    SightingContext("drone_tracking", "tracking antennas", "Station P", "Station Q", "a weather balloon", "the weather balloon", "m"),
    SightingContext("canyon_bridge", "markers", "Marker R", "Marker S", "a rock spire across a gorge", "the rock spire", "m"),
    SightingContext("buoy_harbor", "harbor buoys", "Buoy X", "Buoy Y", "a sailboat", "the sailboat", "m"),
)


@dataclass(frozen=True)
class LeaningContext:
    """Decoupled context for leaning-object / hillside AAS Law of Sines."""

    context_id: str
    object_phrase: str
    object_def: str
    tilt_desc: str
    unit: str
    unit_full: str


_LEANING_CONTEXTS: tuple[LeaningContext, ...] = (
    LeaningContext("utility_pole", "A utility pole", "the pole", "leans", "ft", "foot"),
    LeaningContext("palm_tree", "A palm tree", "the tree", "tilts", "m", "meter"),
    LeaningContext("clock_tower", "A historic tower", "the tower", "leans", "m", "meter"),
    LeaningContext("radio_mast", "A temporary radio mast", "the mast", "tilts", "ft", "foot"),
    LeaningContext("pine_tree", "A pine tree on a ridge", "the tree", "leans", "ft", "foot"),
)


@dataclass(frozen=True)
class ElevationContext:
    """Decoupled context for double-angle-of-elevation tower/cliff height."""

    context_id: str
    structure_phrase: str
    structure_def: str
    unit: str
    unit_full: str


_ELEVATION_CONTEXTS: tuple[ElevationContext, ...] = (
    ElevationContext("radio_tower", "a radio transmission tower", "the tower", "m", "meter"),
    ElevationContext("sea_cliff", "a coastal cliff", "the cliff", "m", "meter"),
    ElevationContext("observation_spire", "an observation spire", "the spire", "ft", "foot"),
    ElevationContext("canyon_rim", "a vertical canyon wall", "the canyon wall", "m", "meter"),
    ElevationContext("redwood_tree", "a tall redwood tree", "the tree", "ft", "foot"),
    ElevationContext("lighthouse_beacon", "a stone lighthouse", "the lighthouse", "m", "meter"),
)


@dataclass(frozen=True)
class AreaParcelContext:
    """Decoupled context for triangular area word problems."""

    context_id: str
    region_noun: str
    unit: str
    area_unit_latex: str
    area_unit_text: str


_AREA_PARCEL_CONTEXTS: tuple[AreaParcelContext, ...] = (
    AreaParcelContext("botanical_garden", "a triangular botanical garden", "m", "\\text{ m}^2", " m^2"),
    AreaParcelContext("yacht_sail", "a triangular racing sail", "ft", "\\text{ ft}^2", " ft^2"),
    AreaParcelContext("wildlife_preserve", "a triangular wildlife reserve", "km", "\\text{ km}^2", " km^2"),
    AreaParcelContext("courtyard_patio", "a triangular stone patio", "ft", "\\text{ ft}^2", " ft^2"),
    AreaParcelContext("solar_lot", "a triangular solar-panel parcel", "m", "\\text{ m}^2", " m^2"),
    AreaParcelContext("park_meadow", "a triangular park meadow", "yd", "\\text{ yd}^2", " yd^2"),
)


@dataclass(frozen=True)
class NavigationContext:
    """Decoupled context for two-craft bearing/navigation area problems."""

    context_id: str
    craft_plural: str
    origin_intro: str
    origin_ref: str
    unit: str
    area_unit_latex: str
    area_unit_text: str
    speed_min: int
    speed_max: int
    hours_choices: tuple[float, ...]


_NAVIGATION_CONTEXTS: tuple[NavigationContext, ...] = (
    NavigationContext("ships_harbor", "ships", "a harbor", "the harbor", "km", "\\text{ km}^2", " km^2", 14, 32, (1.5, 2, 2.5, 3)),
    NavigationContext("planes_airfield", "small planes", "an airfield", "the airfield", "mi", "\\text{ mi}^2", " mi^2", 110, 210, (1, 1.5, 2)),
    NavigationContext("drones_base", "survey drones", "a launch station", "the launch station", "km", "\\text{ km}^2", " km^2", 28, 64, (0.5, 1, 1.5, 2)),
    NavigationContext("hikers_trailhead", "hiking teams", "a trailhead", "the trailhead", "mi", "\\text{ mi}^2", " mi^2", 2, 4, (2, 3, 4)),
)


# ---------------------------------------------------------------------------
# Form Specifications (smooth overlapping curves + finite low-D ceilings)
# ---------------------------------------------------------------------------

LAW_OF_SINES_FORMS: tuple[FormSpec, ...] = (
    FormSpec(
        form_id="los_aas_direct_side",
        d_cost=1.5,
        d_spread=4.5,
        d_min=0.0,
        d_max=9.0,
        base_weight=1.25,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"law_of_sines"}),
    ),
    FormSpec(
        form_id="los_aas_special_exact",
        d_cost=2.5,
        d_spread=4.5,
        d_min=0.0,
        d_max=10.5,
        base_weight=1.1,
        axis="core",
        skill_relation="old_prereq",
        required_skills=frozenset({"law_of_sines", "special_angles", "radicals"}),
    ),
    FormSpec(
        form_id="los_asa_third_angle_side",
        d_cost=7.0,
        d_spread=5.0,
        d_min=2.0,
        d_max=16.5,
        base_weight=1.15,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"law_of_sines", "angle_sum"}),
    ),
    FormSpec(
        form_id="los_ssa_unique_angle",
        d_cost=9.5,
        d_spread=5.0,
        d_min=3.5,
        d_max=17.5,
        base_weight=1.1,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"law_of_sines"}),
    ),
    FormSpec(
        form_id="los_word_applied_sighting",
        d_cost=11.0,
        d_spread=5.0,
        d_min=4.0,
        d_max=17.5,
        base_weight=1.05,
        axis="composition",
        skill_relation="recent_coreq",
        required_skills=frozenset({"law_of_sines", "word_problems"}),
    ),
    FormSpec(
        form_id="los_ssa_ambiguous_case",
        d_cost=15.0,
        d_spread=5.0,
        d_min=7.5,
        d_max=21.5,
        base_weight=1.15,
        axis="core",
        skill_relation="recent_coreq",
        required_skills=frozenset({"law_of_sines", "ambiguous_ssa"}),
    ),
    FormSpec(
        form_id="los_solve_perimeter_or_altitude",
        d_cost=18.0,
        d_spread=5.5,
        d_min=9.0,
        d_max=None,
        base_weight=1.1,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"law_of_sines", "angle_sum"}),
    ),
    FormSpec(
        form_id="los_bearing_or_hillside_word",
        d_cost=20.0,
        d_spread=5.5,
        d_min=10.5,
        d_max=None,
        base_weight=1.15,
        axis="composition",
        skill_relation="recent_coreq",
        required_skills=frozenset({"law_of_sines", "word_problems"}),
    ),
    FormSpec(
        form_id="los_exact_obtuse_15deg",
        d_cost=20.0,
        d_spread=5.5,
        d_min=11.0,
        d_max=None,
        base_weight=1.05,
        axis="material",
        skill_relation="recent_coreq",
        required_skills=frozenset({"law_of_sines", "special_angles", "radicals", "sum_diff_identities"}),
    ),
    FormSpec(
        form_id="los_double_elevation_word",
        d_cost=22.5,
        d_spread=5.5,
        d_min=12.0,
        d_max=None,
        base_weight=1.3,
        axis="composition",
        skill_relation="recent_coreq",
        required_skills=frozenset({"law_of_sines", "right_triangle_elevation", "word_problems"}),
    ),
)


AREA_AND_LAWS_FORMS: tuple[FormSpec, ...] = (
    FormSpec(
        form_id="area_sas_direct",
        d_cost=1.5,
        d_spread=4.5,
        d_min=0.0,
        d_max=9.0,
        base_weight=1.25,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"triangle_area_sas"}),
    ),
    FormSpec(
        form_id="area_sas_exact_special",
        d_cost=2.5,
        d_spread=4.5,
        d_min=0.0,
        d_max=10.0,
        base_weight=1.15,
        axis="core",
        skill_relation="old_prereq",
        required_skills=frozenset({"triangle_area_sas", "radicals"}),
    ),
    FormSpec(
        form_id="area_heron_integer_semi",
        d_cost=5.0,
        d_spread=4.5,
        d_min=1.0,
        d_max=11.5,
        base_weight=1.1,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"heron_area", "radicals"}),
    ),
    FormSpec(
        form_id="area_asa_law_of_sines",
        d_cost=8.5,
        d_spread=5.0,
        d_min=2.5,
        d_max=17.5,
        base_weight=1.15,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"triangle_area_sas", "law_of_sines"}),
    ),
    FormSpec(
        form_id="area_heron_general",
        d_cost=10.5,
        d_spread=5.0,
        d_min=4.0,
        d_max=17.5,
        base_weight=1.05,
        axis="core",
        skill_relation="core",
        required_skills=frozenset({"heron_area"}),
    ),
    FormSpec(
        form_id="area_word_applied",
        d_cost=11.5,
        d_spread=5.0,
        d_min=4.0,
        d_max=17.5,
        base_weight=1.1,
        axis="composition",
        skill_relation="recent_coreq",
        required_skills=frozenset({"triangle_area_sas", "word_problems"}),
    ),
    FormSpec(
        form_id="area_inverse_pc_laws",
        d_cost=14.5,
        d_spread=5.5,
        d_min=6.0,
        d_max=21.5,
        base_weight=1.1,
        axis="core",
        skill_relation="recent_coreq",
        required_skills=frozenset({"triangle_area_sas", "law_of_cosines", "pc_mixed_laws"}),
    ),
    FormSpec(
        form_id="area_ssa_or_cosine_ratio",
        d_cost=16.5,
        d_spread=5.0,
        d_min=8.5,
        d_max=21.5,
        base_weight=1.05,
        axis="core",
        skill_relation="recent_coreq",
        required_skills=frozenset({"triangle_area_sas", "law_of_sines", "law_of_cosines"}),
    ),
    FormSpec(
        form_id="area_quadrilateral_two_triangles",
        d_cost=19.5,
        d_spread=5.5,
        d_min=10.5,
        d_max=None,
        base_weight=1.15,
        axis="core",
        skill_relation="recent_coreq",
        required_skills=frozenset({"triangle_area_sas", "law_of_cosines", "quadrilateral_area"}),
    ),
    FormSpec(
        form_id="area_two_step_perimeter_or_composite",
        d_cost=21.0,
        d_spread=5.5,
        d_min=12.0,
        d_max=None,
        base_weight=1.2,
        axis="core",
        skill_relation="recent_coreq",
        required_skills=frozenset({"triangle_area_sas", "law_of_sines", "heron_area"}),
    ),
    FormSpec(
        form_id="area_navigation_word",
        d_cost=22.5,
        d_spread=5.5,
        d_min=12.0,
        d_max=None,
        base_weight=1.3,
        axis="composition",
        skill_relation="recent_coreq",
        required_skills=frozenset({"triangle_area_sas", "word_problems"}),
    ),
)


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------


def _resolve_difficulty_scalar(settings: dict[str, Any]) -> float:
    raw_d = settings.get("difficulty")
    if raw_d is not None:
        try:
            return clamp_difficulty(float(raw_d))
        except (TypeError, ValueError):
            pass
    band = settings_difficulty_band(settings, default=8.0)
    return {"easy": 3.0, "medium": 9.0, "hard": 16.0}.get(band, 8.0)


def _resolve_topic_mode(topic: str) -> tuple[str, bool]:
    t = (topic or "").lower()
    is_pc = t.startswith("pc_")
    if "area_and_laws" in t or t in {
        "pc_area_and_laws_of_sines_and_cosines",
        "a2_trigonometry_area_and_laws_of_sines_and_cosines",
    }:
        return "area_and_laws", is_pc
    return "law_of_sines", is_pc


def _away_from_rounding_tie(val: float, decimals: int = 1, margin: float = 0.04) -> bool:
    scaled = val * (10**decimals)
    frac = scaled - math.floor(scaled)
    return abs(frac - 0.5) >= margin


def _round_str(val: float, decimals: int = 1) -> str:
    return f"{round(val, decimals):.{decimals}f}"


def _pick_side_bounds(local: dict[str, Any], d: float) -> tuple[int, int]:
    lo = int(local.get("triangle_side_min", 5))
    hi = int(local.get("triangle_side_max", 20))
    lo = max(3, lo)
    hi = max(lo + 4, hi)
    # Material axis smooth scaling for high D if caller didn't override tightly
    if "side_max" not in local and "triangle_side_max" not in local:
        hi = max(hi, int(round(12 + 0.7 * d)))
    return lo, min(hi, 45)


def _pick_triangle_labels(rng: random.Random) -> tuple[str, str, str, str, str, str]:
    return _TRIANGLE_VERTICES[rng.randrange(len(_TRIANGLE_VERTICES))]


def _simplify_exact_expr(expr: sp.Expr) -> sp.Expr:
    return sp.radsimp(sp.simplify(expr))


def _format_exact_latex(expr: sp.Expr) -> str:
    """Render simplified SymPy radical expressions with positive terms first."""
    simp = _simplify_exact_expr(expr)
    num, den = sp.fraction(sp.together(simp))
    if isinstance(num, sp.Add):
        terms = list(num.as_ordered_terms())
        pos = [t for t in terms if float(t.evalf()) > 0]
        neg = [t for t in terms if float(t.evalf()) <= 0]
        if pos and neg:
            ordered = pos + neg
            parts = [sp.latex(ordered[0])]
            for t in ordered[1:]:
                lt = sp.latex(t)
                if lt.startswith("-"):
                    parts.append("- " + lt[1:].lstrip())
                else:
                    parts.append("+ " + lt)
            num_tex = " ".join(parts)
            if den == 1:
                return num_tex
            return f"\\frac{{{num_tex}}}{{{sp.latex(den)}}}"
    return sp.latex(simp)


def _format_quadrant_bearing(azimuth_deg: int) -> tuple[str, str]:
    """Convert true azimuth in (0, 360) \\ {90, 180, 270} to a valid quadrant bearing."""
    az = azimuth_deg % 360
    if 0 < az < 90:
        ns, ew, theta = "N", "E", az
    elif 90 < az < 180:
        ns, ew, theta = "S", "E", 180 - az
    elif 180 < az < 270:
        ns, ew, theta = "S", "W", az - 180
    elif 270 < az < 360:
        ns, ew, theta = "N", "W", 360 - az
    else:
        raise ValueError(f"Cardinal azimuth {azimuth_deg} has no strict quadrant bearing")
    return f"{ns}\\,{theta}^\\circ\\,{ew}", f"{ns} {theta}° {ew}"


# ---------------------------------------------------------------------------
# Law of Sines builders
# ---------------------------------------------------------------------------


def _build_los_aas_direct_side(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, _ = _pick_triangle_labels(rng)
    acute_pool = (25, 32, 35, 38, 42, 48, 52, 55, 58, 62, 65, 68, 72, 75, 78, 82)
    obtuse_pool = (96, 102, 108, 112, 118, 124)
    for _ in range(40):
        use_obtuse = allow_obtuse and d >= 5.0 and rng.random() < 0.35
        ang1 = rng.choice(obtuse_pool if use_obtuse else acute_pool)
        ang2 = rng.choice(acute_pool)
        if ang1 == ang2 or ang1 + ang2 >= 166:
            continue
        side1 = rng.randint(side_lo, side_hi)
        val = side1 * math.sin(math.radians(ang2)) / math.sin(math.radians(ang1))
        if _away_from_rounding_tie(val, 1):
            break
    else:
        ang1, ang2, side1 = 42, 65, 11
        val = side1 * math.sin(math.radians(ang2)) / math.sin(math.radians(ang1))

    style = rng.randrange(3)
    if style == 0:
        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V2} = {ang2}^\\circ\\text{{, and }} "
            f"{s1} = {side1}\\text{{. Find }} {s2} \\text{{ to the nearest tenth.}}"
        )
        text = f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, m∠{V2} = {ang2}°, and {s1} = {side1}. Find {s2} to the nearest tenth."
    elif style == 1:
        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, given }} "
            f"{s1} = {side1}\\text{{, }} m\\angle {V1} = {ang1}^\\circ\\text{{, and }} "
            f"m\\angle {V2} = {ang2}^\\circ\\text{{, calculate }} {s2} \\text{{ (round to the nearest tenth).}}"
        )
        text = f"In triangle {V1}{V2}{V3}, given {s1} = {side1}, m∠{V1} = {ang1}°, and m∠{V2} = {ang2}°, calculate {s2} (round to the nearest tenth)."
    else:
        latex = (
            f"\\text{{Given }} \\triangle {V1}{V2}{V3} \\text{{ with }} "
            f"m\\angle {V2} = {ang2}^\\circ\\text{{, }} m\\angle {V1} = {ang1}^\\circ\\text{{, and side }} "
            f"{s1} = {side1}\\text{{, find side }} {s2} \\text{{ to the nearest tenth.}}"
        )
        text = f"Given triangle {V1}{V2}{V3} with m∠{V2} = {ang2}°, m∠{V1} = {ang1}°, and side {s1} = {side1}, find side {s2} to the nearest tenth."

    ans = _round_str(val, 1)
    return latex, text, ans, {"case": "AAS_direct", "angles": [ang1, ang2], "exact": False}


def _build_los_aas_special_exact(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, _ = _pick_triangle_labels(rng)
    specials = [30, 45, 60]
    if allow_obtuse and d >= 4.0:
        specials.extend([120, 135, 150])
    pairs = [
        (a1, a2)
        for a1 in specials
        for a2 in specials
        if a1 != a2 and a1 + a2 <= 165 and _EXACT_SIN_DEG[a1] != _EXACT_SIN_DEG[a2]
    ]
    ang1, ang2 = rng.choice(pairs)
    side1 = rng.randint(max(4, side_lo), min(24, side_hi))
    expr = _simplify_exact_expr(sp.Integer(side1) * _EXACT_SIN_DEG[ang2] / _EXACT_SIN_DEG[ang1])
    ans = sp.latex(expr)

    latex = (
        f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
        f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V2} = {ang2}^\\circ\\text{{, and }} "
        f"{s1} = {side1}\\text{{. Find the exact value of }} {s2}\\text{{.}}"
    )
    text = f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, m∠{V2} = {ang2}°, and {s1} = {side1}. Find the exact value of {s2}."
    return latex, text, ans, {"case": "AAS_exact", "angles": [ang1, ang2], "exact": True, "verified_cas": True}


def _build_los_asa_third_angle_side(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    ang_pool = [28, 34, 38, 42, 46, 52, 56, 62, 68, 74, 78, 84]
    if allow_obtuse and d >= 7.0:
        ang_pool.extend([96, 104, 112, 118])
    for _ in range(40):
        ang1 = rng.choice(ang_pool)
        ang2 = rng.choice([a for a in ang_pool if a < 90])
        ang3 = 180 - ang1 - ang2
        if ang3 < 18 or ang1 == ang2 or ang2 == ang3:
            continue
        side3 = rng.randint(side_lo, side_hi)
        ask_first = rng.random() < 0.5
        target_ang = ang1 if ask_first else ang2
        target_side = s1 if ask_first else s2
        val = side3 * math.sin(math.radians(target_ang)) / math.sin(math.radians(ang3))
        if _away_from_rounding_tie(val, 1):
            break
    else:
        ang1, ang2, ang3, side3 = 46, 68, 66, 14
        target_side = s1
        val = side3 * math.sin(math.radians(ang1)) / math.sin(math.radians(ang3))

    style = rng.randrange(2)
    if style == 0:
        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V2} = {ang2}^\\circ\\text{{, and the included side }} "
            f"{s3} = {side3}\\text{{. Find }} {target_side} \\text{{ to the nearest tenth.}}"
        )
        text = f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, m∠{V2} = {ang2}°, and the included side {s3} = {side3}. Find {target_side} to the nearest tenth."
    else:
        latex = (
            f"\\text{{For }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"{s3} = {side3}\\text{{, }} m\\angle {V1} = {ang1}^\\circ\\text{{, and }} "
            f"m\\angle {V2} = {ang2}^\\circ\\text{{. Determine the length of }} {target_side} \\text{{ to the nearest tenth.}}"
        )
        text = f"For triangle {V1}{V2}{V3}, {s3} = {side3}, m∠{V1} = {ang1}°, and m∠{V2} = {ang2}°. Determine the length of {target_side} to the nearest tenth."

    ans = _round_str(val, 1)
    return latex, text, ans, {"case": "ASA_third_angle", "angles": [ang1, ang2, ang3], "exact": False}


def _build_los_ssa_unique_angle(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, _ = _pick_triangle_labels(rng)
    ang_pool = [28, 34, 38, 44, 48, 54, 58, 64, 68, 74]
    if allow_obtuse and d >= 8.0:
        ang_pool.extend([98, 105, 114, 122])
    for _ in range(50):
        ang1 = rng.choice(ang_pool)
        side2 = rng.randint(side_lo, max(side_lo + 3, side_hi - 4))
        side1 = rng.randint(side2 + 2, side_hi + 4)
        sin_b = side2 * math.sin(math.radians(ang1)) / side1
        if not (0.18 <= sin_b <= 0.94):
            continue
        ang2 = math.degrees(math.asin(sin_b))
        if ang2 >= 12.0 and ang1 + ang2 <= 168.0 and _away_from_rounding_tie(ang2, 1):
            break
    else:
        ang1, side1, side2 = 54, 15, 10
        ang2 = math.degrees(math.asin(side2 * math.sin(math.radians(ang1)) / side1))

    latex = (
        f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
        f"{s1} = {side1}\\text{{, }} {s2} = {side2}\\text{{, and }} "
        f"m\\angle {V1} = {ang1}^\\circ\\text{{. Find }} m\\angle {V2} \\text{{ to the nearest tenth of a degree.}}"
    )
    text = f"In triangle {V1}{V2}{V3}, {s1} = {side1}, {s2} = {side2}, and m∠{V1} = {ang1}°. Find m∠{V2} to the nearest tenth of a degree."
    ans = f"{_round_str(ang2, 1)}^\\circ"
    return latex, text, ans, {"case": "SSA_unique_angle", "given_angle": ang1, "exact": False}


def _build_los_word_applied_sighting(
    rng: random.Random,
    d: float,
    settings: dict[str, Any],
) -> tuple[str, str, str, dict[str, Any]]:
    if d < 10.0:
        variant = rng.randrange(2)
    elif d < 13.0:
        variant = rng.randrange(3)
    else:
        variant = rng.choice((1, 2))
    if variant == 0:
        # Two stations baseline ASA -> distance to target
        ctx = pick_context(_SIGHTING_CONTEXTS, rng, settings=settings, pool_key="los_sighting")
        for _ in range(40):
            base = rng.randint(6, 35) if ctx.unit == "km" else rng.randint(40, 220)
            alpha = rng.randint(32, 74)
            beta = rng.randint(34, 76)
            gamma = 180 - alpha - beta
            if gamma < 22:
                continue
            ask_a = rng.random() < 0.5
            opp_ang = beta if ask_a else alpha
            station_asked = ctx.station_a if ask_a else ctx.station_b
            dist = base * math.sin(math.radians(opp_ang)) / math.sin(math.radians(gamma))
            if _away_from_rounding_tie(dist, 1):
                break
        else:
            base, alpha, beta, gamma = 18, 48, 64, 68
            station_asked = ctx.station_a
            dist = base * math.sin(math.radians(beta)) / math.sin(math.radians(gamma))

        latex = (
            f"\\text{{Two {ctx.station_plural}, }} \\text{{{ctx.station_a}}} \\text{{ and }} \\text{{{ctx.station_b}}}\\text{{, are }} "
            f"{base}\\text{{ {ctx.unit} apart along a straight line. Both sight {ctx.target_indef}: the line of sight makes an angle of }} "
            f"{alpha}^\\circ \\text{{ at }} \\text{{{ctx.station_a}}} \\text{{ and }} {beta}^\\circ \\text{{ at }} \\text{{{ctx.station_b}}} "
            f"\\text{{ with the baseline. How far is {ctx.target_def} from }} \\text{{{station_asked}}} \\text{{ (nearest tenth)?}}"
        )
        text = (
            f"Two {ctx.station_plural}, {ctx.station_a} and {ctx.station_b}, are {base} {ctx.unit} apart along a straight line. "
            f"Both sight {ctx.target_indef}: the line of sight makes an angle of {alpha}° at {ctx.station_a} and {beta}° at {ctx.station_b} "
            f"with the baseline. How far is {ctx.target_def} from {station_asked} (nearest tenth)?"
        )
        ans = f"{_round_str(dist, 1)}\\text{{ {ctx.unit}}}"
        return latex, text, ans, {"case": "word_sighting_asa", "context_id": ctx.context_id}

    if variant == 1:
        # Leaning pole / tree AAS (angle with ground = 90 + tilt or 90 - tilt)
        ctx = pick_context(_LEANING_CONTEXTS, rng, settings=settings, pool_key="los_leaning")
        for _ in range(40):
            tilt = rng.randint(6, 16)
            away = rng.random() < 0.5
            ground_ang = (90 + tilt) if away else (90 - tilt)
            elev = rng.randint(24, 52)
            top_ang = 180 - ground_ang - elev
            if top_ang < 18:
                continue
            ground_dist = rng.randint(25, 110)
            length = ground_dist * math.sin(math.radians(elev)) / math.sin(math.radians(top_ang))
            if _away_from_rounding_tie(length, 1):
                break
        else:
            tilt, away, ground_ang, elev, top_ang, ground_dist = 9, True, 99, 36, 45, 50
            length = ground_dist * math.sin(math.radians(elev)) / math.sin(math.radians(top_ang))

        dir_word = "away from" if away else "toward"
        latex = (
            f"\\text{{{ctx.object_phrase} {ctx.tilt_desc} }} {tilt}^\\circ \\text{{ from the vertical {dir_word} an observer standing }} "
            f"{ground_dist}\\text{{ {ctx.unit} from its base on level ground. The observer measures the angle of elevation to the top as }} "
            f"{elev}^\\circ\\text{{. Find the length of {ctx.object_def} to the nearest tenth of a {ctx.unit_full}.}}"
        )
        text = (
            f"{ctx.object_phrase} {ctx.tilt_desc} {tilt}° from the vertical {dir_word} an observer standing {ground_dist} {ctx.unit} "
            f"from its base on level ground. The observer measures the angle of elevation to the top as {elev}°. "
            f"Find the length of {ctx.object_def} to the nearest tenth of a {ctx.unit_full}."
        )
        ans = f"{_round_str(length, 1)}\\text{{ {ctx.unit}}}"
        return latex, text, ans, {"case": "word_leaning_aas", "context_id": ctx.context_id}

    # Variant 2: River / canyon perpendicular width via baseline + two sightline angles (ASA + right-triangle sin)
    ctx = pick_context(_SIGHTING_CONTEXTS, rng, settings=settings, pool_key="los_sighting")
    for _ in range(40):
        base = rng.randint(35, 160)
        alpha = rng.randint(35, 72)
        beta = rng.randint(35, 74)
        gamma = 180 - alpha - beta
        if gamma < 24:
            continue
        # Perpendicular distance from target to baseline AB
        width = base * math.sin(math.radians(alpha)) * math.sin(math.radians(beta)) / math.sin(math.radians(gamma))
        if _away_from_rounding_tie(width, 1):
            break
    else:
        base, alpha, beta, gamma = 80, 52, 64, 64
        width = base * math.sin(math.radians(alpha)) * math.sin(math.radians(beta)) / math.sin(math.radians(gamma))

    latex = (
        f"\\text{{From two {ctx.station_plural}, }} \\text{{{ctx.station_a}}} \\text{{ and }} \\text{{{ctx.station_b}}}\\text{{, placed }} "
        f"{base}\\text{{ {ctx.unit} apart along a straight baseline, sightlines to {ctx.target_indef} form angles of }} "
        f"{alpha}^\\circ \\text{{ and }} {beta}^\\circ \\text{{ with the baseline. Find the perpendicular distance from {ctx.target_def} to the baseline (nearest tenth).}}"
    )
    text = (
        f"From two {ctx.station_plural}, {ctx.station_a} and {ctx.station_b}, placed {base} {ctx.unit} apart along a straight baseline, "
        f"sightlines to {ctx.target_indef} form angles of {alpha}° and {beta}° with the baseline. "
        f"Find the perpendicular distance from {ctx.target_def} to the baseline (nearest tenth)."
    )
    ans = f"{_round_str(width, 1)}\\text{{ {ctx.unit}}}"
    return latex, text, ans, {"case": "word_perpendicular_width", "context_id": ctx.context_id}


def _build_los_ssa_ambiguous_case(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)

    # Choose between: count (0/1/2), solve both angles (2-triangle), or solve both c (high D)
    sub_roll = rng.random()
    if d < 10.5 or (d < 17.5 and sub_roll < 0.35):
        # Count distinct triangles: 0, 1, or 2
        outcome = rng.choice((0, 1, 2))
        if outcome == 0:
            for _ in range(40):
                ang1 = rng.randint(34, 68)
                side2 = rng.randint(max(10, side_lo + 4), max(16, side_hi))
                h = side2 * math.sin(math.radians(ang1))
                max_a = int(math.floor(h - 0.9))
                if max_a >= 3:
                    side1 = rng.randint(3, max_a)
                    if h / side1 >= 1.08:
                        break
            else:
                ang1, side1, side2 = 50, 6, 14
        elif outcome == 1:
            ang1 = rng.choice([32, 44, 58, 72, 105, 118])
            side2 = rng.randint(side_lo, max(side_lo + 4, side_hi - 4))
            side1 = rng.randint(side2 + 2, side_hi + 4)
        else:
            for _ in range(50):
                ang1 = rng.randint(24, 54)
                side2 = rng.randint(max(11, side_lo + 5), max(18, side_hi))
                h = side2 * math.sin(math.radians(ang1))
                lo_a = int(math.ceil(h + 0.8))
                hi_a = side2 - 2
                if lo_a <= hi_a:
                    side1 = rng.randint(lo_a, hi_a)
                    if (side1 - h) / side2 >= 0.06 and (side2 - side1) / side2 >= 0.06:
                        break
            else:
                ang1, side1, side2, outcome = 30, 8, 12, 2

        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} {s1} = {side1}\\text{{, and }} {s2} = {side2}\\text{{. "
            f"How many distinct triangles satisfy these conditions (ambiguous SSA case)?}}"
        )
        text = (
            f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, {s1} = {side1}, and {s2} = {side2}. "
            f"How many distinct triangles satisfy these conditions (ambiguous SSA case)?"
        )
        ans = str(outcome)
        return latex, text, ans, {"case": "SSA_ambiguous_count", "n_triangles": outcome}

    # Construct guaranteed 2-triangle SSA configuration
    for _ in range(60):
        ang1 = rng.randint(24, 52)
        side2 = rng.randint(max(12, side_lo + 6), max(20, side_hi))
        h = side2 * math.sin(math.radians(ang1))
        lo_a = int(math.ceil(h + 0.9))
        hi_a = side2 - 2
        if lo_a > hi_a:
            continue
        side1 = rng.randint(lo_a, hi_a)
        sin_b = side2 * math.sin(math.radians(ang1)) / side1
        if not (0.45 <= sin_b <= 0.93):
            continue
        b1 = math.degrees(math.asin(sin_b))
        b2 = 180.0 - b1
        c1 = 180.0 - ang1 - b1
        c2 = 180.0 - ang1 - b2
        if c2 < 6.0 or b1 - ang1 < 5.0:
            continue
        len_c1 = side1 * math.sin(math.radians(c1)) / math.sin(math.radians(ang1))
        len_c2 = side1 * math.sin(math.radians(c2)) / math.sin(math.radians(ang1))
        if (
            _away_from_rounding_tie(b1, 1)
            and _away_from_rounding_tie(b2, 1)
            and _away_from_rounding_tie(len_c1, 1)
            and _away_from_rounding_tie(len_c2, 1)
        ):
            break
    else:
        ang1, side1, side2 = 30, 8, 12
        b1 = math.degrees(math.asin(side2 * math.sin(math.radians(ang1)) / side1))
        b2 = 180.0 - b1
        c1 = 180.0 - ang1 - b1
        c2 = 180.0 - ang1 - b2
        len_c1 = side1 * math.sin(math.radians(c1)) / math.sin(math.radians(ang1))
        len_c2 = side1 * math.sin(math.radians(c2)) / math.sin(math.radians(ang1))

    if d >= 14.5 and rng.random() < 0.6:
        # Full 2-triangle solve for both possible third side lengths c
        c_lo, c_hi = min(len_c1, len_c2), max(len_c1, len_c2)
        latex = (
            f"\\text{{In the ambiguous case for }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} {s1} = {side1}\\text{{, and }} {s2} = {side2}\\text{{. "
            f"Find both possible lengths of side }} {s3} \\text{{ to the nearest tenth.}}"
        )
        text = (
            f"In the ambiguous case for triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, {s1} = {side1}, and {s2} = {side2}. "
            f"Find both possible lengths of side {s3} to the nearest tenth."
        )
        ans = f"{_round_str(c_lo, 1)} \\text{{ or }} {_round_str(c_hi, 1)}"
        return latex, text, ans, {"case": "SSA_ambiguous_two_sides", "n_triangles": 2}

    latex = (
        f"\\text{{In the ambiguous case for }} \\triangle {V1}{V2}{V3}\\text{{, }} "
        f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} {s1} = {side1}\\text{{, and }} {s2} = {side2}\\text{{. "
        f"Two triangles are possible. Find both possible measures of }} \\angle {V2} \\text{{ to the nearest tenth of a degree.}}"
    )
    text = (
        f"In the ambiguous case for triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, {s1} = {side1}, and {s2} = {side2}. "
        f"Two triangles are possible. Find both possible measures of angle {V2} to the nearest tenth of a degree."
    )
    ans = f"{_round_str(b1, 1)}^\\circ \\text{{ or }} {_round_str(b2, 1)}^\\circ"
    return latex, text, ans, {"case": "SSA_ambiguous_two_angles", "n_triangles": 2}


def _build_los_solve_perimeter_or_altitude(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    acute_pool = [28, 34, 38, 44, 48, 54, 58, 64, 68, 74, 78]
    obtuse_pool = [98, 105, 112, 118, 124]
    use_altitude = rng.random() < 0.45

    for _ in range(50):
        use_obtuse = allow_obtuse and (d >= 12.0 or rng.random() < 0.5)
        ang1 = rng.choice(obtuse_pool if use_obtuse else acute_pool)
        ang2 = rng.choice(acute_pool)
        ang3 = 180 - ang1 - ang2
        if ang3 < 18 or ang1 == ang2:
            continue
        side3 = rng.randint(side_lo, side_hi)
        side1 = side3 * math.sin(math.radians(ang1)) / math.sin(math.radians(ang3))
        side2 = side3 * math.sin(math.radians(ang2)) / math.sin(math.radians(ang3))
        perim = side1 + side2 + side3
        alt_to_c = side1 * math.sin(math.radians(ang2))
        target = alt_to_c if use_altitude else perim
        if _away_from_rounding_tie(target, 1):
            break
    else:
        ang1, ang2, ang3, side3 = 105, 38, 37, 16
        side1 = side3 * math.sin(math.radians(ang1)) / math.sin(math.radians(ang3))
        side2 = side3 * math.sin(math.radians(ang2)) / math.sin(math.radians(ang3))
        perim = side1 + side2 + side3
        alt_to_c = side1 * math.sin(math.radians(ang2))

    if use_altitude:
        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V2} = {ang2}^\\circ\\text{{, and }} "
            f"{s3} = {side3}\\text{{. Find the length of the altitude from }} {V3} \\text{{ to side }} {V1}{V2} \\text{{ (nearest tenth).}}"
        )
        text = (
            f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, m∠{V2} = {ang2}°, and {s3} = {side3}. "
            f"Find the length of the altitude from {V3} to side {V1}{V2} (nearest tenth)."
        )
        ans = _round_str(alt_to_c, 1)
        return latex, text, ans, {"case": "solve_altitude", "angles": [ang1, ang2, ang3]}

    latex = (
        f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
        f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V2} = {ang2}^\\circ\\text{{, and }} "
        f"{s3} = {side3}\\text{{. Use the Law of Sines to find the perimeter of }} \\triangle {V1}{V2}{V3} \\text{{ to the nearest tenth.}}"
    )
    text = (
        f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, m∠{V2} = {ang2}°, and {s3} = {side3}. "
        f"Use the Law of Sines to find the perimeter of triangle {V1}{V2}{V3} to the nearest tenth."
    )
    ans = _round_str(perim, 1)
    return latex, text, ans, {"case": "solve_perimeter", "angles": [ang1, ang2, ang3]}


def _build_los_exact_obtuse_15deg(
    rng: random.Random,
    side_lo: int,
    side_hi: int,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    # Triples (A, B, C) summing to 180 with at least one 15/75/105 angle and one 30/45/60/120/135/150
    triples = [
        (105, 45, 30),
        (105, 30, 45),
        (75, 60, 45),
        (75, 45, 60),
        (120, 45, 15),
        (135, 30, 15),
        (15, 45, 120),
        (15, 105, 60),
    ]
    ang1, ang2, ang3 = rng.choice(triples)
    side3 = rng.randint(max(5, side_lo), min(30, side_hi))
    # Give A, B, and c -> must first find C = 180 - A - B, then exact side a
    expr = _simplify_exact_expr(sp.Integer(side3) * _EXACT_SIN_DEG[ang1] / _EXACT_SIN_DEG[ang3])
    ans = _format_exact_latex(expr)

    latex = (
        f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
        f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V2} = {ang2}^\\circ\\text{{, and }} "
        f"{s3} = {side3}\\text{{. Find the exact length of side }} {s1} \\text{{ in simplest radical form.}}"
    )
    text = (
        f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, m∠{V2} = {ang2}°, and {s3} = {side3}. "
        f"Find the exact length of side {s1} in simplest radical form."
    )
    return latex, text, ans, {"case": "ASA_exact_15deg", "angles": [ang1, ang2, ang3], "exact": True, "verified_cas": True}


@dataclass(frozen=True)
class BearingSightingContext:
    """Decoupled context for bearing-based Law of Sines navigation/surveying."""

    context_id: str
    station_a: str
    station_b: str
    target_indef: str
    target_def: str
    unit: str
    leg_min: int
    leg_max: int


_BEARING_SIGHTING_CASES: tuple[BearingSightingContext, ...] = (
    BearingSightingContext("lookout_towers", "Lookout Tower A", "Lookout Tower B", "a wildfire", "the wildfire", "km", 10, 35),
    BearingSightingContext("lighthouses", "Lighthouse A", "Lighthouse B", "a cargo ship", "the cargo ship", "km", 12, 42),
    BearingSightingContext("harbor_buoys", "Harbor Buoy X", "Harbor Buoy Y", "a sailboat", "the sailboat", "km", 4, 14),
    BearingSightingContext("radar_stations", "Radar Station P", "Radar Station Q", "an aircraft", "the aircraft", "km", 15, 48),
)


def _build_los_bearing_or_hillside_word(
    rng: random.Random,
    settings: dict[str, Any],
) -> tuple[str, str, str, dict[str, Any]]:
    """A2-legal high-D Law of Sines applied word problems:
    - Bearing navigation sighting (two valid quadrant bearings from a due-N or due-E leg)
    - Hillside tower height (hill incline + angle of elevation from horizontal)
    """
    if rng.random() < 0.5:
        bctx = pick_context(_BEARING_SIGHTING_CASES, rng, settings=settings, pool_key="los_bearing")
        due_north = rng.random() < 0.5
        for _ in range(40):
            leg = rng.randint(bctx.leg_min, bctx.leg_max)
            alpha = rng.randint(18, 66)
            beta = rng.randint(18, 66)
            if due_north:
                if alpha + beta >= 158:
                    continue
                # Leg runs due North from A to B; C is East of AB:
                # From A: N alpha E -> interior angle at A = alpha
                # From B: S beta E -> interior angle at B = beta
                ang_a, ang_b = alpha, beta
                b1_tex, b1_txt = _format_quadrant_bearing(alpha)
                b2_tex, b2_txt = _format_quadrant_bearing(180 - beta)
                dir_phrase = "due north"
            else:
                # Leg runs due East from A to B; C is North of AB:
                # From A: N alpha E -> interior angle at A = 90 - alpha
                # From B: N beta W -> interior angle at B = 90 - beta
                ang_a, ang_b = 90 - alpha, 90 - beta
                b1_tex, b1_txt = _format_quadrant_bearing(alpha)
                b2_tex, b2_txt = _format_quadrant_bearing(360 - beta)
                dir_phrase = "due east"
            ang_c = 180 - ang_a - ang_b
            if ang_c < 22:
                continue
            ask_from_b = rng.random() < 0.5
            opp_ang = ang_a if ask_from_b else ang_b
            station_asked = bctx.station_b if ask_from_b else bctx.station_a
            dist = leg * math.sin(math.radians(opp_ang)) / math.sin(math.radians(ang_c))
            if _away_from_rounding_tie(dist, 1):
                break
        else:
            leg, ang_a, ang_b, ang_c = (bctx.leg_min + bctx.leg_max) // 2, 34, 48, 98
            b1_tex, b1_txt = _format_quadrant_bearing(34)
            b2_tex, b2_txt = _format_quadrant_bearing(180 - 48)
            dir_phrase = "due north"
            station_asked = bctx.station_b
            dist = leg * math.sin(math.radians(ang_a)) / math.sin(math.radians(ang_c))

        latex = (
            f"\\text{{{bctx.station_b} is }} {leg}\\text{{ {bctx.unit} {dir_phrase} of {bctx.station_a}. {bctx.target_indef.capitalize()} has a bearing of }} "
            f"{b1_tex} \\text{{ from {bctx.station_a} and }} {b2_tex} \\text{{ from {bctx.station_b}. "
            f"Find the distance from {station_asked} to {bctx.target_def} to the nearest tenth of a kilometer.}}"
        )
        text = (
            f"{bctx.station_b} is {leg} {bctx.unit} {dir_phrase} of {bctx.station_a}. {bctx.target_indef.capitalize()} has a bearing of {b1_txt} "
            f"from {bctx.station_a} and {b2_txt} from {bctx.station_b}. Find the distance from {station_asked} to {bctx.target_def} "
            f"to the nearest tenth of a kilometer."
        )
        ans = f"{_round_str(dist, 1)}\\text{{ {bctx.unit}}}"
        return latex, text, ans, {"case": "word_bearing_los", "context_id": bctx.context_id}

    # Hillside tower/tree problem: only structures/trees that stand atop a hill
    hillside_pool = (
        _ELEVATION_CONTEXTS[0],
        _ELEVATION_CONTEXTS[2],
        _ELEVATION_CONTEXTS[4],
        _ELEVATION_CONTEXTS[5],
    )
    ctx_e = pick_context(hillside_pool, rng, settings=settings, pool_key="los_hillside")
    for _ in range(40):
        theta = rng.randint(10, 24)
        phi = rng.randint(theta + 14, 66)
        slope_dist = rng.randint(35, 140)
        h = slope_dist * math.sin(math.radians(phi - theta)) / math.cos(math.radians(phi))
        if _away_from_rounding_tie(h, 1):
            break
    else:
        theta, phi, slope_dist = 15, 42, 80
        h = slope_dist * math.sin(math.radians(phi - theta)) / math.cos(math.radians(phi))

    latex = (
        f"\\text{{At the top of a hill inclined at }} {theta}^\\circ \\text{{ to the horizontal stands {ctx_e.structure_phrase}. "
        f"From a point }} {slope_dist}\\text{{ {ctx_e.unit} directly down the hill, the angle of elevation from the horizontal to the top is }} "
        f"{phi}^\\circ\\text{{. Find the height of {ctx_e.structure_def} to the nearest tenth of a {ctx_e.unit_full}.}}"
    )
    text = (
        f"At the top of a hill inclined at {theta}° to the horizontal stands {ctx_e.structure_phrase}. "
        f"From a point {slope_dist} {ctx_e.unit} directly down the hill, the angle of elevation from the horizontal to the top is {phi}°. "
        f"Find the height of {ctx_e.structure_def} to the nearest tenth of a {ctx_e.unit_full}."
    )
    ans = f"{_round_str(h, 1)}\\text{{ {ctx_e.unit}}}"
    return latex, text, ans, {"case": "word_hillside_elevation", "context_id": ctx_e.context_id}


def _build_los_double_elevation_word(
    rng: random.Random,
    settings: dict[str, Any],
) -> tuple[str, str, str, dict[str, Any]]:
    ctx = pick_context(_ELEVATION_CONTEXTS, rng, settings=settings, pool_key="los_elevation")
    for _ in range(40):
        alpha = rng.randint(18, 38)
        beta = rng.randint(alpha + 14, 68)
        dist = rng.randint(25, 160)
        h = dist * math.sin(math.radians(alpha)) * math.sin(math.radians(beta)) / math.sin(math.radians(beta - alpha))
        if _away_from_rounding_tie(h, 1):
            break
    else:
        alpha, beta, dist = 24, 48, 60
        h = dist * math.sin(math.radians(alpha)) * math.sin(math.radians(beta)) / math.sin(math.radians(beta - alpha))

    latex = (
        f"\\text{{From a point on level ground, the angle of elevation to the top of {ctx.structure_phrase} is }} "
        f"{alpha}^\\circ\\text{{. Walking }} {dist}\\text{{ {ctx.unit} directly toward its base, the angle of elevation increases to }} "
        f"{beta}^\\circ\\text{{. Find the height of {ctx.structure_def} to the nearest tenth of a {ctx.unit_full}.}}"
    )
    text = (
        f"From a point on level ground, the angle of elevation to the top of {ctx.structure_phrase} is {alpha}°. "
        f"Walking {dist} {ctx.unit} directly toward its base, the angle of elevation increases to {beta}°. "
        f"Find the height of {ctx.structure_def} to the nearest tenth of a {ctx.unit_full}."
    )
    ans = f"{_round_str(h, 1)}\\text{{ {ctx.unit}}}"
    return latex, text, ans, {"case": "word_double_elevation", "context_id": ctx.context_id}


# ---------------------------------------------------------------------------
# Area & Laws builders
# ---------------------------------------------------------------------------


def _build_area_sas_direct(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    acute_pool = (25, 32, 36, 40, 44, 48, 52, 56, 62, 68, 72, 78, 82)
    obtuse_pool = (96, 104, 112, 118, 126)
    for _ in range(40):
        use_obtuse = allow_obtuse and d >= 5.0 and rng.random() < 0.35
        ang = rng.choice(obtuse_pool if use_obtuse else acute_pool)
        a = rng.randint(side_lo, side_hi)
        b = rng.randint(side_lo, side_hi)
        area = 0.5 * a * b * math.sin(math.radians(ang))
        if _away_from_rounding_tie(area, 1):
            break
    else:
        a, b, ang = 8, 11, 52
        area = 0.5 * a * b * math.sin(math.radians(ang))

    # Rotate which two sides + included angle are shown
    rot = rng.randrange(3)
    if rot == 0:
        sa, sb, vc = s1, s2, V3
    elif rot == 1:
        sa, sb, vc = s2, s3, V1
    else:
        sa, sb, vc = s1, s3, V2

    style = rng.randrange(2)
    if style == 0:
        latex = (
            f"\\text{{Find the area of }} \\triangle {V1}{V2}{V3} \\text{{ with }} "
            f"{sa} = {a}\\text{{, }} {sb} = {b}\\text{{, and }} m\\angle {vc} = {ang}^\\circ "
            f"\\text{{ (round to the nearest tenth).}}"
        )
        text = f"Find the area of triangle {V1}{V2}{V3} with {sa} = {a}, {sb} = {b}, and m∠{vc} = {ang}° (round to the nearest tenth)."
    else:
        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"{sa} = {a}\\text{{, }} {sb} = {b}\\text{{, and included angle }} m\\angle {vc} = {ang}^\\circ\\text{{. "
            f"Compute the area to the nearest tenth.}}"
        )
        text = f"In triangle {V1}{V2}{V3}, {sa} = {a}, {sb} = {b}, and included angle m∠{vc} = {ang}°. Compute the area to the nearest tenth."

    ans = _round_str(area, 1)
    return latex, text, ans, {"case": "area_SAS_direct", "angle": ang, "exact": False}


def _build_area_sas_exact_special(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    pool = [30, 45, 60]
    if allow_obtuse and d >= 4.0:
        pool.extend([120, 135, 150])
    ang = rng.choice(pool)
    a = rng.randint(max(4, side_lo), min(24, side_hi))
    b = rng.randint(max(4, side_lo), min(24, side_hi))
    expr = _simplify_exact_expr(sp.Rational(1, 2) * sp.Integer(a) * sp.Integer(b) * _EXACT_SIN_DEG[ang])
    ans = sp.latex(expr)

    rot = rng.randrange(3)
    if rot == 0:
        sa, sb, vc = s1, s2, V3
    elif rot == 1:
        sa, sb, vc = s2, s3, V1
    else:
        sa, sb, vc = s1, s3, V2

    latex = (
        f"\\text{{Find the exact area of }} \\triangle {V1}{V2}{V3} \\text{{ if }} "
        f"{sa} = {a}\\text{{, }} {sb} = {b}\\text{{, and }} m\\angle {vc} = {ang}^\\circ\\text{{.}}"
    )
    text = f"Find the exact area of triangle {V1}{V2}{V3} if {sa} = {a}, {sb} = {b}, and m∠{vc} = {ang}°."
    return latex, text, ans, {"case": "area_SAS_exact", "angle": ang, "exact": True, "verified_cas": True}


def _build_area_heron_integer_semi(
    rng: random.Random,
    side_lo: int,
    side_hi: int,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    for _ in range(60):
        a = rng.randint(max(4, side_lo), min(20, side_hi))
        b = rng.randint(max(4, side_lo), min(20, side_hi))
        c_lo = abs(a - b) + 2
        c_hi = a + b - 2
        evens = [c for c in range(c_lo, c_hi + 1) if (a + b + c) % 2 == 0 and c >= 4]
        if not evens:
            continue
        c = rng.choice(evens)
        if a == b == c:
            continue
        break
    else:
        a, b, c = 7, 8, 9

    s = sp.Integer((a + b + c) // 2)
    expr = _simplify_exact_expr(sp.sqrt(s * (s - a) * (s - b) * (s - c)))
    ans = sp.latex(expr)

    latex = (
        f"\\text{{Use Heron's formula to find the exact area of }} \\triangle {V1}{V2}{V3} \\text{{ with side lengths }} "
        f"{s1} = {a}\\text{{, }} {s2} = {b}\\text{{, and }} {s3} = {c}\\text{{.}}"
    )
    text = f"Use Heron's formula to find the exact area of triangle {V1}{V2}{V3} with side lengths {s1} = {a}, {s2} = {b}, and {s3} = {c}."
    return latex, text, ans, {"case": "area_Heron_exact", "sides": [a, b, c], "exact": True, "verified_cas": True}


def _build_area_asa_law_of_sines(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    ang_pool = [28, 34, 38, 44, 48, 54, 58, 64, 68, 74, 78]
    if allow_obtuse and d >= 7.0:
        ang_pool.extend([96, 104, 112])
    for _ in range(45):
        ang1 = rng.choice(ang_pool)
        ang2 = rng.choice([a for a in ang_pool if a < 90])
        ang3 = 180 - ang1 - ang2
        if ang3 < 20 or ang1 == ang2:
            continue
        side3 = rng.randint(side_lo, side_hi)
        area = (side3 ** 2) * math.sin(math.radians(ang1)) * math.sin(math.radians(ang2)) / (2.0 * math.sin(math.radians(ang3)))
        if _away_from_rounding_tie(area, 1):
            break
    else:
        ang1, ang2, ang3, side3 = 48, 64, 68, 14
        area = (side3 ** 2) * math.sin(math.radians(ang1)) * math.sin(math.radians(ang2)) / (2.0 * math.sin(math.radians(ang3)))

    give_included = rng.random() < 0.6
    if give_included:
        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V2} = {ang2}^\\circ\\text{{, and side }} "
            f"{s3} = {side3}\\text{{. Use the Law of Sines to find the area of }} \\triangle {V1}{V2}{V3} \\text{{ to the nearest tenth.}}"
        )
        text = (
            f"In triangle {V1}{V2}{V3}, m∠{V1} = {ang1}°, m∠{V2} = {ang2}°, and side {s3} = {side3}. "
            f"Use the Law of Sines to find the area of triangle {V1}{V2}{V3} to the nearest tenth."
        )
    else:
        latex = (
            f"\\text{{Find the area of }} \\triangle {V1}{V2}{V3} \\text{{ given }} "
            f"m\\angle {V1} = {ang1}^\\circ\\text{{, }} m\\angle {V3} = {ang3}^\\circ\\text{{, and }} "
            f"{s3} = {side3} \\text{{ (round to the nearest tenth).}}"
        )
        text = (
            f"Find the area of triangle {V1}{V2}{V3} given m∠{V1} = {ang1}°, m∠{V3} = {ang3}°, and {s3} = {side3} (round to the nearest tenth)."
        )

    ans = _round_str(area, 1)
    return latex, text, ans, {"case": "area_ASA_law_of_sines", "angles": [ang1, ang2, ang3]}


def _build_area_heron_general(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    use_perimeter = d >= 10.0 and rng.random() < 0.45
    for _ in range(50):
        a = rng.randint(max(5, side_lo), side_hi)
        b = rng.randint(max(5, side_lo), side_hi)
        c_lo = abs(a - b) + 2
        c_hi = min(side_hi + 6, a + b - 2)
        cands = [c for c in range(c_lo, c_hi + 1) if (a + b + c) % 2 == 1 and c >= 5]
        if not cands:
            cands = list(range(c_lo, c_hi + 1))
        if not cands:
            continue
        c = rng.choice(cands)
        s = 0.5 * (a + b + c)
        area = math.sqrt(s * (s - a) * (s - b) * (s - c))
        if _away_from_rounding_tie(area, 1):
            break
    else:
        a, b, c = 9, 12, 14
        s = 0.5 * (a + b + c)
        area = math.sqrt(s * (s - a) * (s - b) * (s - c))

    if use_perimeter:
        perim = a + b + c
        latex = (
            f"\\text{{The perimeter of }} \\triangle {V1}{V2}{V3} \\text{{ is }} {perim}\\text{{, with }} "
            f"{s1} = {a} \\text{{ and }} {s2} = {b}\\text{{. Find the area of }} \\triangle {V1}{V2}{V3} \\text{{ to the nearest tenth.}}"
        )
        text = (
            f"The perimeter of triangle {V1}{V2}{V3} is {perim}, with {s1} = {a} and {s2} = {b}. "
            f"Find the area of triangle {V1}{V2}{V3} to the nearest tenth."
        )
    else:
        latex = (
            f"\\text{{Find the area of }} \\triangle {V1}{V2}{V3} \\text{{ with sides }} "
            f"{s1} = {a}\\text{{, }} {s2} = {b}\\text{{, and }} {s3} = {c} \\text{{ (round to the nearest tenth).}}"
        )
        text = (
            f"Find the area of triangle {V1}{V2}{V3} with sides {s1} = {a}, {s2} = {b}, and {s3} = {c} (round to the nearest tenth)."
        )

    ans = _round_str(area, 1)
    return latex, text, ans, {"case": "area_Heron_perimeter" if use_perimeter else "area_Heron_general"}


def _build_area_word_applied(
    rng: random.Random,
    d: float,
    settings: dict[str, Any],
) -> tuple[str, str, str, dict[str, Any]]:
    ctx = pick_context(_AREA_PARCEL_CONTEXTS, rng, settings=settings, pool_key="area_parcel")
    shape_pick = rng.choice((1, 2)) if d >= 13.0 else rng.randrange(3)
    if shape_pick == 0:
        # SAS parcel
        for _ in range(40):
            a = rng.randint(12, 65)
            b = rng.randint(12, 65)
            ang = rng.randint(32, 118)
            if ang == 90:
                ang = 84
            area = 0.5 * a * b * math.sin(math.radians(ang))
            if _away_from_rounding_tie(area, 1):
                break
        else:
            a, b, ang = 24, 35, 58
            area = 0.5 * a * b * math.sin(math.radians(ang))

        latex = (
            f"\\text{{Two sides of {ctx.region_noun} measure }} {a}\\text{{ {ctx.unit} and }} {b}\\text{{ {ctx.unit}, "
            f"meeting at an angle of }} {ang}^\\circ\\text{{. Find the area of the region to the nearest tenth.}}"
        )
        text = (
            f"Two sides of {ctx.region_noun} measure {a} {ctx.unit} and {b} {ctx.unit}, meeting at an angle of {ang}°. "
            f"Find the area of the region to the nearest tenth."
        )
        ans = f"{_round_str(area, 1)}{ctx.area_unit_latex}"
        return latex, text, ans, {"case": "area_word_sas", "context_id": ctx.context_id}

    if shape_pick == 1:
        # SSS fenced parcel (Heron's)
        for _ in range(45):
            a = rng.randint(18, 60)
            b = rng.randint(18, 60)
            c = rng.randint(abs(a - b) + 4, a + b - 4)
            s = 0.5 * (a + b + c)
            area = math.sqrt(s * (s - a) * (s - b) * (s - c))
            if _away_from_rounding_tie(area, 1):
                break
        else:
            a, b, c = 25, 34, 41
            s = 0.5 * (a + b + c)
            area = math.sqrt(s * (s - a) * (s - b) * (s - c))

        latex = (
            f"\\text{{The boundary sides of {ctx.region_noun} have lengths }} {a}\\text{{ {ctx.unit}, }} "
            f"{b}\\text{{ {ctx.unit}, and }} {c}\\text{{ {ctx.unit}. Find the area to the nearest tenth.}}"
        )
        text = (
            f"The boundary sides of {ctx.region_noun} have lengths {a} {ctx.unit}, {b} {ctx.unit}, and {c} {ctx.unit}. "
            f"Find the area to the nearest tenth."
        )
        ans = f"{_round_str(area, 1)}{ctx.area_unit_latex}"
        return latex, text, ans, {"case": "area_word_heron", "context_id": ctx.context_id}

    # ASA parcel (Law of Sines -> Area)
    for _ in range(45):
        base = rng.randint(20, 90)
        alpha = rng.randint(32, 74)
        beta = rng.randint(34, 76)
        gamma = 180 - alpha - beta
        if gamma < 22:
            continue
        area = (base ** 2) * math.sin(math.radians(alpha)) * math.sin(math.radians(beta)) / (2.0 * math.sin(math.radians(gamma)))
        if _away_from_rounding_tie(area, 1):
            break
    else:
        base, alpha, beta, gamma = 45, 42, 68, 70
        area = (base ** 2) * math.sin(math.radians(alpha)) * math.sin(math.radians(beta)) / (2.0 * math.sin(math.radians(gamma)))

    latex = (
        f"\\text{{One edge of {ctx.region_noun} is }} {base}\\text{{ {ctx.unit} long, and the two adjacent interior angles measure }} "
        f"{alpha}^\\circ \\text{{ and }} {beta}^\\circ\\text{{. Find the area of the region to the nearest tenth.}}"
    )
    text = (
        f"One edge of {ctx.region_noun} is {base} {ctx.unit} long, and the two adjacent interior angles measure {alpha}° and {beta}°. "
        f"Find the area of the region to the nearest tenth."
    )
    ans = f"{_round_str(area, 1)}{ctx.area_unit_latex}"
    return latex, text, ans, {"case": "area_word_asa", "context_id": ctx.context_id}


def _build_area_inverse_pc_laws(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
) -> tuple[str, str, str, dict[str, Any]]:
    """Precalculus only: given integer area K and two sides a, b (acute or obtuse angle C),
    find either angle C or the third side c (Area + Law of Cosines).
    """
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    ask_third_side = (d >= 17.5) or (d >= 11.0 and rng.random() < 0.65)
    is_obtuse = d >= 9.0 and rng.random() < 0.45

    for _ in range(50):
        a = rng.randint(max(7, side_lo), min(20, side_hi))
        b = rng.randint(max(7, side_lo), min(20, side_hi))
        k_lo = int(math.ceil(0.18 * a * b))
        k_hi = int(math.floor(0.42 * a * b))
        if k_lo > k_hi:
            continue
        area_k = rng.randint(k_lo, k_hi)
        sin_c = (2.0 * area_k) / (a * b)
        ang_acute = math.degrees(math.asin(sin_c))
        ang_c = (180.0 - ang_acute) if is_obtuse else ang_acute
        cos_c = math.cos(math.radians(ang_c))
        c_val = math.sqrt(max(0.01, a * a + b * b - 2.0 * a * b * cos_c))
        target = c_val if ask_third_side else ang_c
        if _away_from_rounding_tie(target, 1):
            break
    else:
        a, b, area_k, is_obtuse = 10, 12, 36, False
        sin_c = 0.6
        ang_c = math.degrees(math.asin(sin_c))
        c_val = math.sqrt(a * a + b * b - 2.0 * a * b * math.cos(math.radians(ang_c)))

    angle_kind = "obtuse" if is_obtuse else "acute"
    if ask_third_side:
        latex = (
            f"\\text{{The area of }} \\triangle {V1}{V2}{V3} \\text{{ is }} {area_k}\\text{{, with }} "
            f"{s1} = {a}\\text{{, }} {s2} = {b}\\text{{, and }} \\angle {V3} \\text{{ {angle_kind}. "
            f"Find the third side }} {s3} \\text{{ to the nearest tenth.}}"
        )
        text = (
            f"The area of triangle {V1}{V2}{V3} is {area_k}, with {s1} = {a}, {s2} = {b}, and angle {V3} {angle_kind}. "
            f"Find the third side {s3} to the nearest tenth."
        )
        ans = _round_str(c_val, 1)
        return latex, text, ans, {"case": "pc_area_to_law_of_cosines_side", "obtuse": is_obtuse}

    latex = (
        f"\\text{{A triangle }} \\triangle {V1}{V2}{V3} \\text{{ has area }} {area_k}\\text{{, }} "
        f"{s1} = {a}\\text{{, and }} {s2} = {b}\\text{{. Given that }} \\angle {V3} \\text{{ is {angle_kind}, "
        f"find }} m\\angle {V3} \\text{{ to the nearest tenth of a degree.}}"
    )
    text = (
        f"A triangle {V1}{V2}{V3} has area {area_k}, {s1} = {a}, and {s2} = {b}. "
        f"Given that angle {V3} is {angle_kind}, find m∠{V3} to the nearest tenth of a degree."
    )
    ans = f"{_round_str(ang_c, 1)}^\\circ"
    return latex, text, ans, {"case": "pc_area_to_angle", "obtuse": is_obtuse}


def _build_area_ssa_or_cosine_ratio(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    V1, V2, V3, s1, s2, s3 = _pick_triangle_labels(rng)
    mode_pick = rng.randrange(2) if d >= 18.0 else rng.randrange(3)

    if mode_pick == 0:
        # SSA (unique: a >= b + 2) -> Law of Sines -> angle sum -> Area
        ang_pool = [28, 34, 42, 48, 54, 62, 68]
        if allow_obtuse and d >= 10.0:
            ang_pool.extend([98, 108, 118])
        for _ in range(50):
            ang1 = rng.choice(ang_pool)
            b = rng.randint(side_lo, max(side_lo + 4, side_hi - 4))
            a = rng.randint(b + 2, side_hi + 5)
            sin_b = b * math.sin(math.radians(ang1)) / a
            if not (0.20 <= sin_b <= 0.92):
                continue
            ang2 = math.degrees(math.asin(sin_b))
            ang3 = 180.0 - ang1 - ang2
            if ang3 < 15.0:
                continue
            area = 0.5 * a * b * math.sin(math.radians(ang3))
            if _away_from_rounding_tie(area, 1):
                break
        else:
            ang1, a, b = 48, 16, 11
            ang2 = math.degrees(math.asin(b * math.sin(math.radians(ang1)) / a))
            ang3 = 180.0 - ang1 - ang2
            area = 0.5 * a * b * math.sin(math.radians(ang3))

        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"{s1} = {a}\\text{{, }} {s2} = {b}\\text{{, and }} m\\angle {V1} = {ang1}^\\circ\\text{{. "
            f"Find the area of }} \\triangle {V1}{V2}{V3} \\text{{ to the nearest tenth.}}"
        )
        text = (
            f"In triangle {V1}{V2}{V3}, {s1} = {a}, {s2} = {b}, and m∠{V1} = {ang1}°. "
            f"Find the area of triangle {V1}{V2}{V3} to the nearest tenth."
        )
        ans = _round_str(area, 1)
        return latex, text, ans, {"case": "area_SSA_unique"}

    if mode_pick == 1:
        # Exact cosine ratio (Pythagorean triple) -> exact sin -> exact area (exact trig identity + area)
        pyth = [(3, 5), (4, 5), (5, 13), (12, 13), (8, 17), (15, 17), (7, 25)]
        num_c, den_c = rng.choice(pyth)
        sign_c = -1 if (allow_obtuse and rng.random() < 0.4) else 1
        a = rng.randint(max(4, side_lo), min(20, side_hi))
        b = rng.randint(max(4, side_lo), min(20, side_hi))
        cos_val = sp.Rational(sign_c * num_c, den_c)
        sin_val = sp.sqrt(1 - cos_val**2)
        expr = _simplify_exact_expr(sp.Rational(1, 2) * sp.Integer(a) * sp.Integer(b) * sin_val)
        ans = sp.latex(expr)
        cos_tex = sp.latex(cos_val)

        latex = (
            f"\\text{{In }} \\triangle {V1}{V2}{V3}\\text{{, }} "
            f"{s1} = {a}\\text{{, }} {s2} = {b}\\text{{, and }} \\cos {V3} = {cos_tex}\\text{{. "
            f"Find the exact area of }} \\triangle {V1}{V2}{V3}\\text{{.}}"
        )
        text = (
            f"In triangle {V1}{V2}{V3}, {s1} = {a}, {s2} = {b}, and cos({V3}) = {sign_c * num_c}/{den_c}. "
            f"Find the exact area of triangle {V1}{V2}{V3}."
        )
        return latex, text, ans, {"case": "area_exact_cos_ratio", "exact": True, "verified_cas": True}

    # Parallelogram area given adjacent sides and diagonal (2 * Heron's)
    for _ in range(50):
        a = rng.randint(max(5, side_lo), min(20, side_hi))
        b = rng.randint(max(5, side_lo), min(20, side_hi))
        diag_lo = abs(a - b) + 2
        diag_hi = a + b - 2
        if diag_lo > diag_hi:
            continue
        diag = rng.randint(diag_lo, diag_hi)
        s = 0.5 * (a + b + diag)
        area = 2.0 * math.sqrt(s * (s - a) * (s - b) * (s - diag))
        if _away_from_rounding_tie(area, 1):
            break
    else:
        a, b, diag = 9, 12, 15
        area = 108.0

    latex = (
        f"\\text{{A parallelogram has adjacent sides of lengths }} {a} \\text{{ and }} {b} "
        f"\\text{{ and a diagonal of length }} {diag}\\text{{. Find the area of the parallelogram to the nearest tenth.}}"
    )
    text = (
        f"A parallelogram has adjacent sides of lengths {a} and {b} and a diagonal of length {diag}. "
        f"Find the area of the parallelogram to the nearest tenth."
    )
    ans = _round_str(area, 1)
    return latex, text, ans, {"case": "area_parallelogram_heron"}


def _build_area_quadrilateral_two_triangles(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    variant = rng.randrange(2)
    if variant == 0:
        # Quadrilateral ABCD with AB, BC, CD, DA and angle B -> Law of Cosines (AC) + SAS + Heron
        ang_pool = [42, 48, 54, 62, 68, 74, 82]
        if allow_obtuse and d >= 10.0:
            ang_pool.extend([98, 106, 114])
        for _ in range(80):
            ab = rng.randint(max(6, side_lo), min(18, side_hi))
            bc = rng.randint(max(6, side_lo), min(18, side_hi))
            ang_b = rng.choice(ang_pool)
            diag_ac = math.sqrt(ab * ab + bc * bc - 2.0 * ab * bc * math.cos(math.radians(ang_b)))
            lo3 = max(5, int(math.ceil(0.55 * diag_ac)) + 1)
            hi3 = max(lo3 + 2, int(math.floor(1.15 * diag_ac)) + 1)
            cd = rng.randint(lo3, hi3)
            da = rng.randint(lo3, hi3)
            if cd + da <= diag_ac + 2.0 or abs(cd - da) >= diag_ac - 2.0:
                continue
            cos_bac = max(-1.0, min(1.0, (ab * ab + diag_ac * diag_ac - bc * bc) / (2.0 * ab * diag_ac)))
            cos_bca = max(-1.0, min(1.0, (bc * bc + diag_ac * diag_ac - ab * ab) / (2.0 * bc * diag_ac)))
            cos_dac = max(-1.0, min(1.0, (da * da + diag_ac * diag_ac - cd * cd) / (2.0 * da * diag_ac)))
            cos_dca = max(-1.0, min(1.0, (cd * cd + diag_ac * diag_ac - da * da) / (2.0 * cd * diag_ac)))
            ang_bac = math.degrees(math.acos(cos_bac))
            ang_bca = math.degrees(math.acos(cos_bca))
            ang_dac = math.degrees(math.acos(cos_dac))
            ang_dca = math.degrees(math.acos(cos_dca))
            ang_d = 180.0 - ang_dac - ang_dca
            if (
                ang_bac + ang_dac > 165.0
                or ang_bca + ang_dca > 165.0
                or ang_b > 165.0
                or ang_d > 165.0
                or min(ang_bac, ang_bca, ang_dac, ang_dca, ang_d) < 15.0
            ):
                continue
            area1 = 0.5 * ab * bc * math.sin(math.radians(ang_b))
            s = 0.5 * (cd + da + diag_ac)
            area2 = math.sqrt(s * (s - cd) * (s - da) * (s - diag_ac))
            total = area1 + area2
            if _away_from_rounding_tie(total, 1):
                break
        else:
            ab, bc, ang_b, cd, da = 8, 10, 62, 7, 9
            diag_ac = math.sqrt(ab * ab + bc * bc - 2.0 * ab * bc * math.cos(math.radians(ang_b)))
            area1 = 0.5 * ab * bc * math.sin(math.radians(ang_b))
            s = 0.5 * (cd + da + diag_ac)
            area2 = math.sqrt(s * (s - cd) * (s - da) * (s - diag_ac))
            total = area1 + area2

        latex = (
            f"\\text{{In convex quadrilateral }} ABCD\\text{{, }} "
            f"AB = {ab}\\text{{, }} BC = {bc}\\text{{, }} CD = {cd}\\text{{, }} DA = {da}\\text{{, and }} "
            f"m\\angle B = {ang_b}^\\circ\\text{{. Find the total area of quadrilateral }} ABCD \\text{{ to the nearest tenth.}}"
        )
        text = (
            f"In convex quadrilateral ABCD, AB = {ab}, BC = {bc}, CD = {cd}, DA = {da}, and m∠B = {ang_b}°. "
            f"Find the total area of quadrilateral ABCD to the nearest tenth."
        )
        ans = _round_str(total, 1)
        return latex, text, ans, {"case": "area_quadrilateral_cosines_heron", "obtuse": ang_b > 90}

    # Variant 1: Diagonal AC splits quadrilateral ABCD: triangle ABC (SAS) + triangle ADC (ASA via Law of Sines)
    for _ in range(80):
        ac = rng.randint(max(8, side_lo + 2), min(24, side_hi + 2))
        ab = rng.randint(max(6, side_lo), min(18, side_hi))
        ang_bac = rng.randint(36, 104)
        if ang_bac == 90:
            ang_bac = 82
        ang_dac = rng.randint(30, 72)
        ang_acd = rng.randint(30, 72)
        ang_d = 180 - ang_dac - ang_acd
        if ang_d < 24 or ang_bac + ang_dac > 165:
            continue
        bc = math.sqrt(ac * ac + ab * ab - 2.0 * ac * ab * math.cos(math.radians(ang_bac)))
        cos_bca = max(-1.0, min(1.0, (bc * bc + ac * ac - ab * ab) / (2.0 * bc * ac)))
        ang_bca = math.degrees(math.acos(cos_bca))
        ang_b = 180.0 - ang_bac - ang_bca
        if ang_bca + ang_acd > 165.0 or ang_b < 15.0 or ang_b > 165.0 or ang_d > 165.0:
            continue
        area1 = 0.5 * ac * ab * math.sin(math.radians(ang_bac))
        area2 = (ac ** 2) * math.sin(math.radians(ang_dac)) * math.sin(math.radians(ang_acd)) / (2.0 * math.sin(math.radians(ang_d)))
        total = area1 + area2
        if _away_from_rounding_tie(total, 1):
            break
    else:
        ac, ab, ang_bac, ang_dac, ang_acd = 14, 10, 58, 42, 64
        ang_d = 180 - ang_dac - ang_acd
        total = 0.5 * ac * ab * math.sin(math.radians(ang_bac)) + (
            (ac ** 2) * math.sin(math.radians(ang_dac)) * math.sin(math.radians(ang_acd)) / (2.0 * math.sin(math.radians(ang_d)))
        )

    latex = (
        f"\\text{{Diagonal }} AC = {ac} \\text{{ divides convex quadrilateral }} ABCD \\text{{ into }} "
        f"\\triangle ABC \\text{{ and }} \\triangle ADC\\text{{. Given }} AB = {ab}\\text{{, }} "
        f"m\\angle BAC = {ang_bac}^\\circ\\text{{, }} m\\angle DAC = {ang_dac}^\\circ\\text{{, and }} "
        f"m\\angle ACD = {ang_acd}^\\circ\\text{{, find the area of quadrilateral }} ABCD \\text{{ to the nearest tenth.}}"
    )
    text = (
        f"Diagonal AC = {ac} divides convex quadrilateral ABCD into triangle ABC and triangle ADC. "
        f"Given AB = {ab}, m∠BAC = {ang_bac}°, m∠DAC = {ang_dac}°, and m∠ACD = {ang_acd}°, "
        f"find the area of quadrilateral ABCD to the nearest tenth."
    )
    ans = _round_str(total, 1)
    return latex, text, ans, {"case": "area_quadrilateral_sas_asa"}


def _build_area_two_step_perimeter_or_composite(
    rng: random.Random,
    d: float,
    side_lo: int,
    side_hi: int,
    allow_obtuse: bool,
) -> tuple[str, str, str, dict[str, Any]]:
    """Multi-step A2+PC Area & Laws problems:
    - Perimeter + two interior angles -> Law of Sines proportion -> Area
    - Two-triangle parcel sharing a diagonal BD: triangle ABD (SSS Heron) + triangle BCD (ASA Law of Sines -> Area)
    """
    if rng.random() < 0.5:
        V1, V2, V3, _, _, _ = _pick_triangle_labels(rng)
        ang_pool = [32, 38, 44, 48, 54, 58, 64, 68, 74]
        if allow_obtuse and d >= 12.0:
            ang_pool.extend([98, 106, 114])
        for _ in range(45):
            ang1 = rng.choice(ang_pool)
            ang2 = rng.choice([a for a in ang_pool if a < 90])
            ang3 = 180 - ang1 - ang2
            if ang3 < 22 or ang1 == ang2:
                continue
            perim = rng.randint(max(24, side_lo * 3), min(120, side_hi * 4))
            sin_sum = math.sin(math.radians(ang1)) + math.sin(math.radians(ang2)) + math.sin(math.radians(ang3))
            side1 = perim * math.sin(math.radians(ang1)) / sin_sum
            side2 = perim * math.sin(math.radians(ang2)) / sin_sum
            area = 0.5 * side1 * side2 * math.sin(math.radians(ang3))
            if _away_from_rounding_tie(area, 1):
                break
        else:
            ang1, ang2, ang3, perim = 54, 68, 58, 60
            sin_sum = math.sin(math.radians(ang1)) + math.sin(math.radians(ang2)) + math.sin(math.radians(ang3))
            area = 0.5 * (perim ** 2) * math.sin(math.radians(ang1)) * math.sin(math.radians(ang2)) * math.sin(math.radians(ang3)) / (sin_sum ** 2)

        latex = (
            f"\\text{{The perimeter of }} \\triangle {V1}{V2}{V3} \\text{{ is }} {perim}\\text{{, and two of its angles are }} "
            f"m\\angle {V1} = {ang1}^\\circ \\text{{ and }} m\\angle {V2} = {ang2}^\\circ\\text{{. "
            f"Find the area of }} \\triangle {V1}{V2}{V3} \\text{{ to the nearest tenth.}}"
        )
        text = (
            f"The perimeter of triangle {V1}{V2}{V3} is {perim}, and two of its angles are m∠{V1} = {ang1}° and m∠{V2} = {ang2}°. "
            f"Find the area of triangle {V1}{V2}{V3} to the nearest tenth."
        )
        ans = _round_str(area, 1)
        return latex, text, ans, {"case": "area_perimeter_two_angles", "angles": [ang1, ang2, ang3]}

    # Two-triangle parcel sharing side BD: ABD via Heron's (AB, AD, BD), BCD via ASA (BD, angle CBD, angle CDB)
    for _ in range(60):
        bd = rng.randint(max(8, side_lo + 2), min(22, side_hi + 2))
        ab = rng.randint(max(6, side_lo), min(18, side_hi))
        ad = rng.randint(max(6, side_lo), min(18, side_hi))
        if ab + ad <= bd + 2 or abs(ab - ad) >= bd - 2:
            continue
        ang_cbd = rng.randint(34, 72)
        ang_cdb = rng.randint(34, 72)
        ang_c = 180 - ang_cbd - ang_cdb
        if ang_c < 24:
            continue
        s = 0.5 * (ab + ad + bd)
        area1 = math.sqrt(s * (s - ab) * (s - ad) * (s - bd))
        area2 = (bd ** 2) * math.sin(math.radians(ang_cbd)) * math.sin(math.radians(ang_cdb)) / (2.0 * math.sin(math.radians(ang_c)))
        total = area1 + area2
        if _away_from_rounding_tie(total, 1):
            break
    else:
        bd, ab, ad, ang_cbd, ang_cdb = 14, 10, 12, 46, 62
        ang_c = 180 - ang_cbd - ang_cdb
        s = 0.5 * (ab + ad + bd)
        total = math.sqrt(s * (s - ab) * (s - ad) * (s - bd)) + (
            (bd ** 2) * math.sin(math.radians(ang_cbd)) * math.sin(math.radians(ang_cdb)) / (2.0 * math.sin(math.radians(ang_c)))
        )

    latex = (
        f"\\text{{Two adjacent triangular plots, }} \\triangle ABD \\text{{ and }} \\triangle BCD\\text{{, share side }} BD = {bd}\\text{{. "
        f"In }} \\triangle ABD\\text{{, }} AB = {ab} \\text{{ and }} AD = {ad}\\text{{; in }} \\triangle BCD\\text{{, }} "
        f"m\\angle CBD = {ang_cbd}^\\circ \\text{{ and }} m\\angle CDB = {ang_cdb}^\\circ\\text{{. "
        f"Find the combined area of the two plots to the nearest tenth.}}"
    )
    text = (
        f"Two adjacent triangular plots, triangle ABD and triangle BCD, share side BD = {bd}. "
        f"In triangle ABD, AB = {ab} and AD = {ad}; in triangle BCD, m∠CBD = {ang_cbd}° and m∠CDB = {ang_cdb}°. "
        f"Find the combined area of the two plots to the nearest tenth."
    )
    ans = _round_str(total, 1)
    return latex, text, ans, {"case": "area_composite_heron_asa"}


def _build_area_navigation_word(
    rng: random.Random,
    settings: dict[str, Any],
) -> tuple[str, str, str, dict[str, Any]]:
    ctx = pick_context(_NAVIGATION_CONTEXTS, rng, settings=settings, pool_key="area_navigation")
    valid_azimuths = [
        az
        for az in range(12, 349)
        if az % 90 not in (0,) and 12 <= (az % 90) <= 78
    ]
    for _ in range(60):
        v1 = rng.randint(ctx.speed_min, ctx.speed_max)
        v2 = rng.randint(ctx.speed_min, ctx.speed_max)
        hours = rng.choice(ctx.hours_choices)
        az1 = rng.choice(valid_azimuths)
        az2 = rng.choice(valid_azimuths)
        if (az1 // 90) == (az2 // 90):
            # Prefer cross-quadrant bearings so finding the included angle is a genuine trig step
            continue
        raw_diff = abs(az2 - az1)
        diff = min(raw_diff, 360 - raw_diff)
        if not (34 <= diff <= 145) or diff == 90:
            continue
        d1 = v1 * hours
        d2 = v2 * hours
        area = 0.5 * d1 * d2 * math.sin(math.radians(diff))
        if _away_from_rounding_tie(area, 1):
            break
    else:
        v1 = (ctx.speed_min + ctx.speed_max) // 2
        v2 = max(ctx.speed_min, v1 - 1 if ctx.speed_max <= 5 else v1 + 4)
        hours = ctx.hours_choices[1] if len(ctx.hours_choices) > 1 else ctx.hours_choices[0]
        az1, az2 = 34, 128
        diff = 94
        area = 0.5 * (v1 * hours) * (v2 * hours) * math.sin(math.radians(diff))

    b1_tex, b1_txt = _format_quadrant_bearing(az1)
    b2_tex, b2_txt = _format_quadrant_bearing(az2)
    hr_str = str(int(hours)) if float(hours).is_integer() else str(hours)
    hr_unit = "hour" if hours == 1 else "hours"
    latex = (
        f"\\text{{Two {ctx.craft_plural} leave {ctx.origin_intro} at the same time. The first travels at }} "
        f"{v1}\\text{{ {ctx.unit}/h on a bearing of }} {b1_tex}\\text{{, and the second travels at }} "
        f"{v2}\\text{{ {ctx.unit}/h on a bearing of }} {b2_tex}\\text{{. "
        f"Find the area of the triangle formed by {ctx.origin_ref} and their positions after }} {hr_str} \\text{{ {hr_unit} (nearest tenth).}}"
    )
    text = (
        f"Two {ctx.craft_plural} leave {ctx.origin_intro} at the same time. The first travels at {v1} {ctx.unit}/h "
        f"on a bearing of {b1_txt}, and the second travels at {v2} {ctx.unit}/h on a bearing of {b2_txt}. "
        f"Find the area of the triangle formed by {ctx.origin_ref} and their positions after {hr_str} {hr_unit} (nearest tenth)."
    )
    ans = f"{_round_str(area, 1)}{ctx.area_unit_latex}"
    return latex, text, ans, {"case": "area_word_navigation", "context_id": ctx.context_id, "azimuths": [az1, az2]}


# ---------------------------------------------------------------------------
# Public generator entry point
# ---------------------------------------------------------------------------


def generate_law_of_sines_family(topic: str, settings: dict[str, Any]) -> list[Question]:
    """Generate questions for ``law_of_sines`` and its 4 Algebra 2 / Precalculus topics."""
    local_settings = dict(settings or {})
    local_settings.setdefault("_batch_used_forms", {})
    local_settings.setdefault("_batch_used_contexts", {})

    count = int(local_settings.get("count", 10))
    include_answer_key = bool(local_settings.get("include_answer_key", False))

    knobs = apply_triangle_laws_continuous_knobs(local_settings)
    d = _resolve_difficulty_scalar(local_settings)
    mode, is_pc = _resolve_topic_mode(topic)

    side_lo, side_hi = _pick_side_bounds(knobs, d)
    allow_obtuse = bool(knobs.get("allow_obtuse", d >= 5.0))

    if mode == "area_and_laws":
        forms = AREA_AND_LAWS_FORMS
        recent = ["law_of_cosines", "quadrilateral_area", "word_problems"]
        if is_pc:
            recent.append("pc_mixed_laws")
        skill_policy = resolve_skill_policy(
            local_settings,
            default_skills=("triangle_area_sas", "heron_area", "law_of_sines"),
            recent_coreqs=recent,
            old_prereqs=("radicals",),
        )
    else:
        forms = LAW_OF_SINES_FORMS
        recent = ["ambiguous_ssa", "right_triangle_elevation", "word_problems"]
        if is_pc:
            recent.append("sum_diff_identities")
        skill_policy = resolve_skill_policy(
            local_settings,
            default_skills=("law_of_sines", "angle_sum", "special_angles"),
            recent_coreqs=recent,
            old_prereqs=("radicals",),
        )

    last_meta: dict[str, Any] = {}

    def build() -> tuple[str, str, str | None]:
        rng = resolve_rng(local_settings, salt=f"{topic or 'law_of_sines'}:{mode}")
        split: DifficultySplit = split_difficulty_budget(
            d,
            rng=rng,
            allow_composition=True,
            core_share_bounds=(0.45, 0.80),
            material_share_bounds=(0.12, 0.35),
            composition_share_bounds=(0.0, 0.35),
        )
        form = select_form(
            forms,
            d=d,
            rng=rng,
            skill_policy=skill_policy,
            settings=local_settings,
        )

        fid = form.form_id
        if fid == "los_aas_direct_side":
            latex, text, ans, extra = _build_los_aas_direct_side(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "los_aas_special_exact":
            latex, text, ans, extra = _build_los_aas_special_exact(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "los_asa_third_angle_side":
            latex, text, ans, extra = _build_los_asa_third_angle_side(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "los_ssa_unique_angle":
            latex, text, ans, extra = _build_los_ssa_unique_angle(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "los_word_applied_sighting":
            latex, text, ans, extra = _build_los_word_applied_sighting(rng, d, local_settings)
        elif fid == "los_ssa_ambiguous_case":
            latex, text, ans, extra = _build_los_ssa_ambiguous_case(rng, d, side_lo, side_hi)
        elif fid == "los_solve_perimeter_or_altitude":
            latex, text, ans, extra = _build_los_solve_perimeter_or_altitude(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "los_bearing_or_hillside_word":
            latex, text, ans, extra = _build_los_bearing_or_hillside_word(rng, local_settings)
        elif fid == "los_exact_obtuse_15deg":
            latex, text, ans, extra = _build_los_exact_obtuse_15deg(rng, side_lo, side_hi)
        elif fid == "los_double_elevation_word":
            latex, text, ans, extra = _build_los_double_elevation_word(rng, local_settings)
        elif fid == "area_sas_direct":
            latex, text, ans, extra = _build_area_sas_direct(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "area_sas_exact_special":
            latex, text, ans, extra = _build_area_sas_exact_special(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "area_heron_integer_semi":
            latex, text, ans, extra = _build_area_heron_integer_semi(rng, side_lo, side_hi)
        elif fid == "area_asa_law_of_sines":
            latex, text, ans, extra = _build_area_asa_law_of_sines(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "area_heron_general":
            latex, text, ans, extra = _build_area_heron_general(rng, d, side_lo, side_hi)
        elif fid == "area_word_applied":
            latex, text, ans, extra = _build_area_word_applied(rng, d, local_settings)
        elif fid == "area_inverse_pc_laws":
            latex, text, ans, extra = _build_area_inverse_pc_laws(rng, d, side_lo, side_hi)
        elif fid == "area_ssa_or_cosine_ratio":
            latex, text, ans, extra = _build_area_ssa_or_cosine_ratio(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "area_quadrilateral_two_triangles":
            latex, text, ans, extra = _build_area_quadrilateral_two_triangles(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "area_two_step_perimeter_or_composite":
            latex, text, ans, extra = _build_area_two_step_perimeter_or_composite(rng, d, side_lo, side_hi, allow_obtuse)
        elif fid == "area_navigation_word":
            latex, text, ans, extra = _build_area_navigation_word(rng, local_settings)
        else:  # pragma: no cover - defensive fallback
            latex, text, ans, extra = _build_los_aas_direct_side(rng, d, side_lo, side_hi, allow_obtuse)

        last_meta.clear()
        last_meta.update(extra)
        last_meta["form_id"] = fid
        last_meta["topic_mode"] = mode
        last_meta["difficulty_split"] = split.to_metadata()
        return latex, text, ans if include_answer_key else None

    def metadata_builder(_p: str, _t: str, _a: str | None) -> dict[str, Any]:
        return dict(last_meta)

    return make_questions(
        topic,
        count,
        include_answer_key,
        build,
        metadata_builder=metadata_builder,
        settings=local_settings,
    )
