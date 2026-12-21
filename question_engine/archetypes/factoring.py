"""Pilot Question-as-Unit implementation for the **Factoring** domain (Grade 6 -> Precalculus).

Implements all 24 atomic solving-strategy archetypes and 7 composable modifiers
from the mined OpenStax + JMAP Factoring Master Catalog, wired across all 21
existing factoring ``type_id``s (plus a Precalculus fractional-exponent view)
through Course-Lens scaling.
"""

from __future__ import annotations

from collections.abc import Mapping
from fractions import Fraction
import math
import random
from typing import Any

import sympy as sp

from .schema import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    IntrinsicDifficulty,
    ModifierDef,
    QuestionArchetype,
    QuestionInstance,
    TopicView,
)

_VARS_SINGLE = ("x", "y", "t", "n", "m", "p", "u", "a")
_VAR_PAIRS = (("x", "y"), ("a", "b"), ("u", "v"), ("m", "n"), ("r", "s"), ("p", "q"))


# ---------------------------------------------------------------------------
# Deterministic parameter-driven formatting & numeric friction helpers
# ---------------------------------------------------------------------------


def _pick_var(rng: random.Random, settings: Mapping[str, Any]) -> str:
    if settings.get("only_x"):
        return "x"
    return rng.choice(_VARS_SINGLE)


def _pick_var_pair(rng: random.Random, settings: Mapping[str, Any]) -> tuple[str, str]:
    if settings.get("only_x"):
        return ("x", "y")
    return rng.choice(_VAR_PAIRS)


def _pick_batch_item(items: list[Any], rng: random.Random, settings: Mapping[str, Any], key: str) -> Any:
    used = settings.get("_batch_used_contexts")
    if isinstance(used, dict):
        seen = used.setdefault(key, set())
        fresh = [it for it in items if str(it[0] if isinstance(it, tuple) else it) not in seen]
        pick = rng.choice(fresh or items)
        seen.add(str(pick[0] if isinstance(pick, tuple) else pick))
        return pick
    return rng.choice(items)


def _clamp_c_num(val: float, lo: float, hi: float) -> float:
    return round(max(lo, min(hi, float(val))), 2)


def _tier_frac(c_num_target: float, lo: float, hi: float) -> float:
    if hi <= lo + 1e-9:
        return 0.5
    return max(0.0, min(1.0, (float(c_num_target) - lo) / (hi - lo)))


def _fmt_plain(expr: sp.Expr) -> str:
    s = str(expr).replace("**", "^").replace("*", "")
    return s


def _fmt_tex(expr: sp.Expr) -> str:
    return sp.latex(expr)


def _fmt_term_tex(term: sp.Expr, first: bool) -> str:
    t = sp.latex(term)
    if first:
        return t
    if t.startswith("-"):
        return f" - {t[1:].lstrip()}"
    return f" + {t}"


def _fmt_term_plain(term: sp.Expr, first: bool) -> str:
    t = _fmt_plain(term)
    if first:
        return t
    if t.startswith("-"):
        return f" - {t[1:].lstrip()}"
    return f" + {t}"


def _render_terms(terms: list[sp.Expr]) -> tuple[str, str]:
    nonzero = [t for t in terms if sp.simplify(t) != 0]
    if not nonzero:
        return "0", "0"
    tex = "".join(_fmt_term_tex(t, i == 0) for i, t in enumerate(nonzero))
    txt = "".join(_fmt_term_plain(t, i == 0) for i, t in enumerate(nonzero))
    return tex, txt


def _fmt_monomial_factor(lead: sp.Expr) -> tuple[str, str]:
    if lead == 1:
        return "", ""
    if lead == -1:
        return "-", "-"
    return _fmt_tex(lead), _fmt_plain(lead)


def _fmt_factored_product(lead: sp.Expr, factors: list[tuple[sp.Expr, int]]) -> tuple[str, str]:
    """Render ``lead * prod(fac**exp)`` cleanly in textbook factored form."""
    lead_tex, lead_txt = _fmt_monomial_factor(lead)
    tex_parts: list[str] = [lead_tex] if lead_tex else []
    txt_parts: list[str] = [lead_txt] if lead_txt else []
    for fac, exp in factors:
        ft = _fmt_tex(fac)
        fp = _fmt_plain(fac)
        if exp == 1:
            tex_parts.append(f"({ft})")
            txt_parts.append(f"({fp})")
        else:
            tex_parts.append(f"({ft})^{{{exp}}}")
            txt_parts.append(f"({fp})^{exp}")
    if not tex_parts:
        return "1", "1"
    return "".join(tex_parts), "".join(txt_parts)


def _fmt_root_tex(r: sp.Expr) -> str:
    return sp.latex(sp.nsimplify(r))


def _fmt_roots(var: str, roots: list[sp.Expr]) -> str:
    # Sort real roots numerically, then complex roots deterministically.
    def _sort_key(v: sp.Expr) -> tuple[int, float, float, str]:
        cv = complex(sp.N(v))
        is_cplx = 0 if abs(cv.imag) < 1e-12 else 1
        return (is_cplx, round(cv.real, 8), round(cv.imag, 8), str(v))

    uniq: list[sp.Expr] = []
    for r in roots:
        rs = sp.simplify(r)
        if not any(sp.simplify(rs - u) == 0 for u in uniq):
            uniq.append(rs)
    uniq.sort(key=_sort_key)
    return ", ".join(f"{var} = {_fmt_root_tex(r)}" for r in uniq)


def _apply_poly_modifiers(
    core_expr: sp.Expr,
    lead: sp.Expr,
    factors: list[tuple[sp.Expr, int]],
    *,
    x: sp.Symbol,
    y: sp.Symbol | None,
    modifiers: frozenset[str],
    c_num_target: float,
    rng: random.Random,
    is_prime_core: bool = False,
) -> tuple[str, str, str, float, set[str], dict[str, Any]]:
    """Apply GCF, negative-lead, and reorder modifiers consistently to ``core_expr``."""
    extra_cost = 0.0
    skills: set[str] = set()
    knobs: dict[str, Any] = {}

    if "mod_two_variable_homogeneous" in modifiers:
        extra_cost += 2.5
        skills.add("two_variable_factoring")
        knobs["two_variable"] = True
    if "mod_iterated_factoring" in modifiers:
        extra_cost += 4.0
        knobs["iterated"] = True
    if is_prime_core:
        extra_cost += 3.0
        knobs["prime_irreducible"] = True

    if "mod_pull_monomial_gcf" in modifiers:
        if c_num_target >= 4.0:
            g_coeff = rng.choice([2, 3, 4, 5, 6])
            g_xpow = rng.choice([1, 2])
            g_ypow = rng.choice([0, 1]) if y is not None else 0
            extra_cost += 4.0
        else:
            g_coeff = rng.choice([2, 3, 4, 5, 6, 7])
            g_xpow = rng.choice([0, 1])
            g_ypow = 0
            extra_cost += 2.5 if g_xpow == 0 else 4.0
        gcf_expr = sp.Integer(g_coeff) * (x ** g_xpow) * ((y ** g_ypow) if (y is not None and g_ypow) else 1)
        core_expr = sp.expand(gcf_expr * core_expr)
        lead = sp.simplify(lead * gcf_expr)
        knobs["gcf"] = str(gcf_expr)

    if "mod_negative_leading_coeff" in modifiers:
        core_expr = sp.expand(-core_expr)
        lead = -lead
        extra_cost += 2.0
        knobs["negative_lead"] = True

    # Render prompt terms (preserving scrambled order if mod_reorder_terms is active).
    expanded = sp.expand(core_expr)
    terms = list(sp.Add.make_args(expanded))
    # Standard descending sort by degree in x, then total degree.
    terms.sort(
        key=lambda t: (
            int(sp.Poly(t, x).degree()) if t.has(x) else 0,
            sum(sp.Poly(t, *t.free_symbols).monoms()[0]) if t.free_symbols else 0,
        ),
        reverse=True,
    )
    if "mod_reorder_terms" in modifiers and len(terms) >= 2:
        extra_cost += 1.5
        knobs["reordered"] = True
        if len(terms) == 2:
            terms = [terms[1], terms[0]]
        else:
            orig = list(terms)
            for _ in range(6):
                rng.shuffle(terms)
                if terms != orig:
                    break

    prompt_body_tex, prompt_body_txt = _render_terms(terms)

    if is_prime_core and lead == 1:
        ans_tex = r"\text{Prime}"
    elif is_prime_core and lead == -1:
        ans_tex = r"\text{Prime}"
    elif is_prime_core:
        # GCF pulled out, residual is irreducible over Z.
        ans_tex, _ = _fmt_factored_product(lead, [(sp.expand(expanded / lead), 1)])
    else:
        ans_tex, _ = _fmt_factored_product(lead, factors)

    return prompt_body_tex, prompt_body_txt, ans_tex, round(extra_cost, 2), skills, knobs


def _prime_factor_dict(n: int) -> dict[int, int]:
    return dict(sp.factorint(n))


def _fmt_prime_factorization(pf: dict[int, int]) -> str:
    parts = []
    for p in sorted(pf):
        e = pf[p]
        parts.append(f"{p}^{{{e}}}" if e > 1 else str(p))
    return r" \cdot ".join(parts)


# ---------------------------------------------------------------------------
# Tier A — Number & Integer Factoring (5 Archetypes)
# ---------------------------------------------------------------------------


def _gen_num_divisibility_and_factor_pairs(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 5.5)
    mode = _pick_batch_item(
        ["factor_pairs", "prime_or_composite", "divisibility_multi"],
        rng,
        settings,
        "num_div_mode",
    )
    if mode == "factor_pairs":
        pool = (
            [12, 16, 18, 20, 24, 28, 30, 32]
            if frac < 0.4
            else ([36, 40, 42, 45, 48, 54, 56, 60, 64] if frac < 0.75 else [72, 84, 90, 96, 108, 120, 144, 168])
        )
        n = rng.choice(pool)
        divs = sp.divisors(n)
        c_num = _clamp_c_num(0.6 + 0.28 * len(divs) + 0.015 * n, 0.5, 5.5)
        ans = ", ".join(str(d) for d in divs)
        s = f"List all positive factors of {n}."
        return QuestionInstance(
            archetype_id="num_divisibility_and_factor_pairs",
            prompt_latex=rf"\text{{{s}}}",
            prompt_text=s,
            answer_latex=ans,
            intrinsic=IntrinsicDifficulty(1.5, c_num, 0.0, frozenset({"number_theory"})),
            knobs={"mode": mode, "n": n, "divisor_count": len(divs)},
            sub_form="factor_pairs",
            context_id=f"factors_{n}",
        )

    if mode == "prime_or_composite":
        if frac < 0.45:
            cand_p = [13, 17, 19, 23, 29, 31, 37, 41, 43]
            cand_c = [15, 21, 25, 27, 33, 35, 39, 45, 49]
        else:
            cand_p = [53, 59, 61, 67, 71, 73, 79, 83, 89, 97, 101, 107, 113, 127, 131]
            cand_c = [51, 57, 63, 69, 77, 87, 91, 93, 111, 119, 121, 133, 143, 161, 169]
        is_p = rng.choice([True, False])
        n = rng.choice(cand_p if is_p else cand_c)
        c_num = _clamp_c_num(0.8 + 0.025 * n + (0.6 if (not is_p and n % 2 != 0 and n % 3 != 0 and n % 5 != 0) else 0.0), 0.5, 5.5)
        ans = r"\text{Prime}" if is_p else r"\text{Composite}"
        s = f"Classify {n} as prime or composite."
        return QuestionInstance(
            archetype_id="num_divisibility_and_factor_pairs",
            prompt_latex=rf"\text{{{s}}}",
            prompt_text=s,
            answer_latex=ans,
            intrinsic=IntrinsicDifficulty(1.5, c_num, 0.0, frozenset({"number_theory"})),
            knobs={"mode": mode, "n": n, "is_prime": is_p},
            sub_form="prime_or_composite",
            context_id=f"classify_{n}",
        )

    # Divisibility tests across {2, 3, 5, 6, 9, 10}
    tests = [2, 3, 5, 10] if frac < 0.5 else [2, 3, 5, 6, 9, 10]
    lo_n, hi_n = (120, 990) if frac < 0.45 else (1050, 9990)
    n = rng.randint(lo_n, hi_n)
    hits = [d for d in tests if n % d == 0]
    if not hits:
        n += rng.choice([2, 3, 5]) - (n % 2)
        hits = [d for d in tests if n % d == 0]
    ans = ", ".join(str(d) for d in hits) if hits else r"\text{None}"
    test_str = ", ".join(str(d) for d in tests[:-1]) + f", and {tests[-1]}"
    s = f"Which of {test_str} divide {n} evenly?"
    c_num = _clamp_c_num(1.0 + 0.45 * len(tests) + (1.2 if n >= 1000 else 0.3), 0.5, 5.5)
    return QuestionInstance(
        archetype_id="num_divisibility_and_factor_pairs",
        prompt_latex=rf"\text{{{s}}}",
        prompt_text=s,
        answer_latex=ans,
        intrinsic=IntrinsicDifficulty(1.5, c_num, 0.0, frozenset({"number_theory"})),
        knobs={"mode": mode, "n": n, "tests": tests},
        sub_form="divisibility_tests",
        context_id=f"div_{n}",
    )


def _gen_num_prime_factorization(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 5.5)
    if frac < 0.35:
        primes = [2, 3, 5]
        k = rng.randint(2, 3)
    elif frac < 0.7:
        primes = [2, 3, 5, 7]
        k = rng.randint(3, 5)
    else:
        primes = [2, 3, 5, 7, 11, 13]
        k = rng.randint(4, 6)
    chosen = [rng.choice(primes) for _ in range(k)]
    n = 1
    for p in chosen:
        if n * p <= (90 if frac < 0.35 else (360 if frac < 0.7 else 2400)):
            n *= p
    if sp.isprime(n) or n < 12:
        n *= rng.choice([2, 3])
    pf = _prime_factor_dict(n)
    total_exp = sum(pf.values())
    max_p = max(pf)
    c_num = _clamp_c_num(0.5 + 0.55 * total_exp + (0.9 if max_p >= 7 else 0.0) + (0.8 if max_p >= 11 else 0.0), 0.5, 5.5)
    s = f"Write the prime factorization of {n} using exponents."
    return QuestionInstance(
        archetype_id="num_prime_factorization",
        prompt_latex=rf"\text{{{s}}}",
        prompt_text=s,
        answer_latex=_fmt_prime_factorization(pf),
        intrinsic=IntrinsicDifficulty(2.5, c_num, 0.0, frozenset({"number_theory"})),
        knobs={"n": n, "total_prime_factors": total_exp, "max_prime": max_p},
        sub_form="prime_factorization",
        context_id=f"pf_{n}",
    )


def _gen_num_gcf_integers(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 5.5)
    three = frac >= 0.6
    g = rng.choice([2, 3, 4, 6]) if frac < 0.35 else (rng.choice([6, 8, 9, 12, 14, 15, 18]) if frac < 0.7 else rng.choice([12, 15, 16, 18, 21, 24, 28, 36]))
    mult_hi = 5 if frac < 0.35 else (8 if frac < 0.7 else 11)
    while True:
        ms = rng.sample(range(2, mult_hi + 1), 3 if three else 2)
        if math.gcd(*ms) == 1:
            break
    nums = [g * m for m in ms]
    rng.shuffle(nums)
    ans = math.gcd(*nums)
    c_num = _clamp_c_num(0.6 + (1.3 if three else 0.0) + 0.015 * max(nums) + (0.6 if g >= 12 else 0.0), 0.5, 5.5)
    num_list = ", ".join(str(v) for v in nums[:-1]) + f", and {nums[-1]}" if three else f"{nums[0]} and {nums[1]}"
    s = f"Find the greatest common factor (GCF) of {num_list}."
    return QuestionInstance(
        archetype_id="num_gcf_integers",
        prompt_latex=rf"\text{{{s}}}",
        prompt_text=s,
        answer_latex=str(ans),
        intrinsic=IntrinsicDifficulty(3.0, c_num, 0.0, frozenset({"number_theory"})),
        knobs={"nums": nums, "count": len(nums), "gcf": ans},
        sub_form="gcf_3" if three else "gcf_2",
        context_id=f"gcf_{'_'.join(map(str, nums))}",
    )


def _gen_num_lcm_integers(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 5.5)
    three = frac >= 0.65
    pool = range(4, 15) if frac < 0.4 else (range(8, 28) if frac < 0.75 else range(12, 46))
    for _ in range(25):
        nums = rng.sample(list(pool), 3 if three else 2)
        lcm_val = math.lcm(*nums)
        if lcm_val <= (120 if frac < 0.4 else (420 if frac < 0.75 else 1800)) and lcm_val > max(nums):
            break
    c_num = _clamp_c_num(0.7 + (1.4 if three else 0.0) + 0.75 * math.log10(max(10, lcm_val)), 0.5, 5.5)
    num_list = ", ".join(str(v) for v in nums[:-1]) + f", and {nums[-1]}" if three else f"{nums[0]} and {nums[1]}"
    s = f"Find the least common multiple (LCM) of {num_list}."
    return QuestionInstance(
        archetype_id="num_lcm_integers",
        prompt_latex=rf"\text{{{s}}}",
        prompt_text=s,
        answer_latex=str(lcm_val),
        intrinsic=IntrinsicDifficulty(3.5, c_num, 0.0, frozenset({"number_theory"})),
        knobs={"nums": nums, "count": len(nums), "lcm": lcm_val},
        sub_form="lcm_3" if three else "lcm_2",
        context_id=f"lcm_{'_'.join(map(str, nums))}",
    )


_GCF_WP_CTX = [
    ("snack_packs", "A teacher has {a} apples and {b} granola bars to pack into identical snack bags with none left over. What is the greatest number of snack bags that can be made?"),
    ("gift_baskets", "A florist has {a} roses and {b} tulips to arrange into identical bouquets with no flowers left over. What is the greatest number of identical bouquets she can make?"),
    ("tile_grid", "A patio measuring {a} feet by {b} feet is tiled using the largest possible identical square tiles with no cutting. What is the side length, in feet, of each square tile?"),
    ("band_rows", "A marching band has {a} brass players and {b} woodwind players. Each row must have the same number of players and contain only one section. What is the greatest number of players per row?"),
    ("craft_kits", "An art club has {a} markers and {b} glue sticks to split evenly into identical supply kits with nothing left over. What is the greatest number of kits that can be assembled?"),
    ("garden_beds", "A landscaper has {a} lavender plants and {b} rosemary plants to plant in identical rows with one type per row. What is the greatest number of plants in each row?"),
]

_LCM_WP_CTX = [
    ("bus_routes", "Bus A stops at Central Station every {a} minutes and Bus B stops there every {b} minutes. Both buses are at Central Station now. In how many minutes will both buses next arrive together?"),
    ("beacons", "Two lighthouse beacons flash together at midnight. One flashes every {a} seconds and the other flashes every {b} seconds. After how many seconds will they next flash together?"),
    ("hotdogs_buns", "Hot dogs are sold in packs of {a} and buns are sold in packs of {b}. What is the smallest equal number of hot dogs and buns you can buy with no leftovers?"),
    ("runners_track", "Two runners start together on a circular track. One completes a lap every {a} minutes and the other every {b} minutes. In how many minutes will both cross the starting line together again?"),
    ("maintenance", "A machine needs an oil check every {a} days and a filter replacement every {b} days. Both were completed today. In how many days will both tasks next fall on the same day?"),
    ("gears", "Two meshing gears have {a} teeth and {b} teeth. Two marked teeth touch right now. After how many teeth pass the contact point will the same two marked teeth touch again?"),
]


def _gen_num_gcf_lcm_word_problem(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 5.5)
    kind = _pick_batch_item(["gcf", "lcm"], rng, settings, "wp_gcf_lcm_kind")
    if frac >= 0.82:
        # 3-quantity GCF / LCM word problems for top D
        if kind == "gcf":
            g = rng.choice([6, 8, 9, 12, 14, 15, 18])
            while True:
                m1, m2, m3 = rng.sample(range(2, 9), 3)
                if math.gcd(math.gcd(m1, m2), m3) == 1:
                    break
            a, b, c = g * m1, g * m2, g * m3
            ans = math.gcd(math.gcd(a, b), c)
            s = rng.choice([
                f"A pantry has {a} apples, {b} oranges, and {c} granola bars to pack into identical care kits with none left over. What is the greatest number of kits that can be made?",
                f"A florist has {a} roses, {b} lilies, and {c} tulips to arrange into identical centerpieces with no flowers left over. What is the greatest number of centerpieces possible?",
                f"An art teacher has {a} pencils, {b} markers, and {c} erasers to divide evenly into identical supply boxes with nothing left over. What is the greatest number of boxes possible?",
            ])
            c_num = _clamp_c_num(4.3 + 0.008 * max(a, b, c), 0.5, 5.5)
            return QuestionInstance(
                archetype_id="num_gcf_lcm_word_problem",
                prompt_latex=rf"\text{{{s}}}",
                prompt_text=s,
                answer_latex=str(ans),
                intrinsic=IntrinsicDifficulty(5.0, c_num, 0.0, frozenset({"number_theory", "word_problem"})),
                knobs={"kind": "gcf_3", "nums": [a, b, c], "ans": ans},
                sub_form="word_gcf_3",
                context_id="wp_gcf_3",
            )
        pool = list(range(6, 22))
        a, b, c, ans = 6, 8, 10, 120
        for _ in range(50):
            ca, cb, cc = rng.sample(pool, 3)
            cl = math.lcm(ca, cb, cc)
            if cl > max(ca, cb, cc) and 120 <= cl <= 900:
                a, b, c, ans = ca, cb, cc, cl
                break
        s = rng.choice([
            f"Three shuttle buses leave a terminal together now. Bus A returns every {a} minutes, Bus B every {b} minutes, and Bus C every {c} minutes. In how many minutes will all three next meet at the terminal?",
            f"Three warning beacons flash together at noon. They flash every {a} seconds, every {b} seconds, and every {c} seconds. After how many seconds will all three next flash together?",
            f"Three runners start together on a track with lap times of {a} minutes, {b} minutes, and {c} minutes. After how many minutes will all three next cross the start line together?",
        ])
        c_num = _clamp_c_num(4.5 + 0.35 * (math.log10(max(100, ans)) - 2.0), 0.5, 5.5)
        return QuestionInstance(
            archetype_id="num_gcf_lcm_word_problem",
            prompt_latex=rf"\text{{{s}}}",
            prompt_text=s,
            answer_latex=str(ans),
            intrinsic=IntrinsicDifficulty(5.0, c_num, 0.0, frozenset({"number_theory", "word_problem"})),
            knobs={"kind": "lcm_3", "nums": [a, b, c], "ans": ans},
            sub_form="word_lcm_3",
            context_id="wp_lcm_3",
        )

    if kind == "gcf":
        ctx_id, tmpl = _pick_batch_item(_GCF_WP_CTX, rng, settings, "wp_gcf_ctx")
        if frac < 0.35:
            g = rng.choice([2, 3, 4, 5])
            m_hi = 5
        elif frac < 0.65:
            g = rng.choice([6, 8, 9, 10])
            m_hi = 7
        else:
            g = rng.choice([12, 14, 15, 16, 18])
            m_hi = 9
        while True:
            m1, m2 = rng.sample(range(2, m_hi + 1), 2)
            if math.gcd(m1, m2) == 1:
                break
        a, b = g * m1, g * m2
        ans = math.gcd(a, b)
        c_num = _clamp_c_num(0.5 + 0.022 * max(a, b) + (0.45 if g >= 12 else 0.0), 0.5, 4.1)
        s = tmpl.format(a=a, b=b)
    else:
        ctx_id, tmpl = _pick_batch_item(_LCM_WP_CTX, rng, settings, "wp_lcm_ctx")
        if frac < 0.35:
            pool, cap_lo, cap_hi = range(3, 10), 12, 42
        elif frac < 0.65:
            pool, cap_lo, cap_hi = range(8, 18), 40, 120
        else:
            pool, cap_lo, cap_hi = range(12, 30), 120, 360
        a, b, ans = 6, 8, 24
        for _ in range(40):
            ca, cb = rng.sample(list(pool), 2)
            cl = math.lcm(ca, cb)
            if cl > max(ca, cb) and cap_lo <= cl <= cap_hi:
                a, b, ans = ca, cb, cl
                break
        c_num = _clamp_c_num(0.5 + 1.6 * (math.log10(max(10, ans)) - 0.8), 0.5, 4.1)
        s = tmpl.format(a=a, b=b)
    return QuestionInstance(
        archetype_id="num_gcf_lcm_word_problem",
        prompt_latex=rf"\text{{{s}}}",
        prompt_text=s,
        answer_latex=str(ans),
        intrinsic=IntrinsicDifficulty(5.0, c_num, 0.0, frozenset({"number_theory", "word_problem"})),
        knobs={"kind": kind, "a": a, "b": b, "ans": ans},
        sub_form=f"word_{kind}",
        context_id=ctx_id,
    )


# ---------------------------------------------------------------------------
# Tier B — Monomial GCF & Grouping (5 Archetypes)
# ---------------------------------------------------------------------------


def _gen_poly_gcf_monomial_list(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 6.0)
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    n_terms = 3 if frac >= 0.55 else 2
    two_var = frac >= 0.45 and not settings.get("only_x")
    g = rng.choice([2, 3, 4, 5, 6]) if frac < 0.45 else rng.choice([6, 8, 9, 12, 14, 15, 18])
    while True:
        ms = rng.sample(range(2, 7 if frac < 0.5 else 10), n_terms)
        if math.gcd(*ms) == 1:
            break
    ex_min = rng.randint(1, 3)
    ex_deltas = [0] + [rng.randint(0, 3) for _ in range(n_terms - 1)]
    rng.shuffle(ex_deltas)
    if two_var:
        ey_min = rng.randint(1, 2)
        ey_deltas = [0] + [rng.randint(0, 3) for _ in range(n_terms - 1)]
        rng.shuffle(ey_deltas)
    else:
        ey_min = 0
        ey_deltas = [0] * n_terms

    monos = [sp.Integer(g * ms[i]) * (x ** (ex_min + ex_deltas[i])) * (y ** (ey_min + ey_deltas[i])) for i in range(n_terms)]
    gcf_expr = sp.Integer(g) * (x ** ex_min) * (y ** ey_min)
    c_num = _clamp_c_num(0.6 + (1.2 if n_terms == 3 else 0.0) + (1.3 if two_var else 0.0) + 0.14 * g + 0.25 * max(ex_deltas), 0.5, 6.0)
    tex_list = ", ".join(_fmt_tex(m) for m in monos)
    txt_list = ", ".join(_fmt_plain(m) for m in monos)
    return QuestionInstance(
        archetype_id="poly_gcf_monomial_list",
        prompt_latex=rf"\text{{Find the greatest common factor of }} {tex_list}.",
        prompt_text=f"Find the greatest common factor of {txt_list}.",
        answer_latex=_fmt_tex(gcf_expr),
        intrinsic=IntrinsicDifficulty(3.0, c_num, 0.0, frozenset({"polynomials"})),
        knobs={"n_terms": n_terms, "two_var": two_var, "g": g, "ex_min": ex_min, "ey_min": ey_min},
        sub_form="gcf_monomials_2var" if two_var else "gcf_monomials_1var",
        context_id=f"gcf_mono_{n_terms}_{int(two_var)}",
    )


def _gen_poly_factor_monomial_gcf(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 6.5)
    two_var = ("mod_two_variable_homogeneous" in modifiers) or (frac >= 0.72 and not settings.get("only_x"))
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)

    n_terms = 3 if frac >= 0.45 else 2
    g = rng.choice([2, 3, 4, 5, 6]) if frac < 0.45 else rng.choice([4, 6, 7, 8, 9, 12, 14])
    gx = rng.randint(0, 1) if frac < 0.35 else rng.randint(1, 3)
    gy = rng.randint(1, 2) if two_var else 0
    gcf_expr = sp.Integer(g) * (x ** gx) * (y ** gy)

    # Construct an irreducible residual polynomial (cannot factor further over Z).
    for _ in range(30):
        if n_terms == 2:
            c1 = rng.choice([1, 2, 3, 5, 7])
            c2 = rng.choice([-7, -5, -3, -2, -1, 1, 2, 3, 5, 7])
            if math.gcd(abs(c1), abs(c2)) != 1:
                continue
            deg_gap = 1 if frac < 0.6 else rng.choice([1, 2])
            res = sp.Integer(c1) * (x ** deg_gap) + (sp.Integer(c2) * y if two_var else sp.Integer(c2))
        else:
            c1 = rng.choice([2, 3, 4, 5])
            c2 = rng.choice([-7, -5, -3, -2, 2, 3, 5, 7])
            c3 = rng.choice([-5, -3, -1, 1, 3, 5, 7])
            if math.gcd(math.gcd(abs(c1), abs(c2)), abs(c3)) != 1:
                continue
            res = (
                sp.Integer(c1) * (x ** 2) + sp.Integer(c2) * x * y + sp.Integer(c3) * (y ** 2)
                if two_var
                else sp.Integer(c1) * (x ** 2) + sp.Integer(c2) * x + sp.Integer(c3)
            )
        # Ensure residual is strictly irreducible over Z.
        _, fac_list = sp.factor_list(res)
        if len(fac_list) == 1 and fac_list[0][1] == 1:
            break

    full = sp.expand(gcf_expr * res)
    lead = gcf_expr
    extra_cost = 0.0
    skills = {"polynomials"}
    if "mod_two_variable_homogeneous" in modifiers:
        extra_cost += 2.5
        skills.add("two_variable_factoring")
    if "mod_negative_leading_coeff" in modifiers:
        full = sp.expand(-full)
        lead = -lead
        extra_cost += 2.0

    terms = list(sp.Add.make_args(full))
    terms.sort(key=lambda t: int(sp.Poly(t, x).degree()) if t.has(x) else 0, reverse=True)
    if "mod_reorder_terms" in modifiers and len(terms) >= 2:
        terms = list(reversed(terms))
        extra_cost += 1.5

    p_tex, p_txt = _render_terms(terms)
    ans_tex, _ = _fmt_factored_product(lead, [(res, 1)])
    c_num = _clamp_c_num(0.6 + (1.2 if n_terms == 3 else 0.0) + (1.4 if two_var else 0.0) + 0.55 * gx + 0.14 * g, 0.5, 6.5)
    return QuestionInstance(
        archetype_id="poly_factor_monomial_gcf",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(4.0, c_num, round(extra_cost, 2), frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={"g": g, "gx": gx, "gy": gy, "n_terms": n_terms, "two_var": two_var},
        sub_form="monomial_gcf_3term" if n_terms == 3 else "monomial_gcf_2term",
        context_id=f"mgcf_{n_terms}_{int(two_var)}",
    )


def _gen_poly_factor_common_binomial(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 7.0)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    a = 1 if frac < 0.45 else rng.choice([1, 2, 3, 4])
    b = rng.choice([v for v in range(-9, 10) if v != 0 and math.gcd(a, abs(v)) == 1])
    p = rng.choice([2, 3, 4, 5, 6, 7])
    q = rng.choice([v for v in range(-8, 9) if v != 0 and math.gcd(p, abs(v)) == 1])
    sign_flip = frac >= 0.65 and rng.random() < 0.55

    binom = sp.Integer(a) * x + sp.Integer(b)
    outer = sp.Integer(p) * x + sp.Integer(q)
    extra_cost = 0.0
    if "mod_negative_leading_coeff" in modifiers:
        extra_cost += 2.0
        p_disp = -p
        q_disp = -q
        lead = sp.Integer(-1)
    else:
        p_disp, q_disp = p, q
        lead = sp.Integer(1)

    t1 = sp.Integer(p_disp) * x
    if sign_flip:
        # Rewrite + q*(ax+b) as -q*(-ax-b) -> clean (-q)*(b_rev)
        q_shown = -q_disp
        binom_shown = sp.expand(-binom)
    else:
        q_shown = q_disp
        binom_shown = binom

    sign_str = " + " if q_shown > 0 else " - "
    q_abs = abs(q_shown)
    q_coeff_tex = "" if q_abs == 1 else str(q_abs)
    p_tex = f"{_fmt_tex(t1)}({_fmt_tex(binom)}){sign_str}{q_coeff_tex}({_fmt_tex(binom_shown)})"
    p_txt = f"{_fmt_plain(t1)}({_fmt_plain(binom)}){sign_str}{q_coeff_tex}({_fmt_plain(binom_shown)})"

    ans_tex, _ = _fmt_factored_product(lead, [(binom, 1), (outer, 1)])
    c_num = _clamp_c_num(0.8 + (1.6 if sign_flip else 0.0) + (1.0 if a > 1 else 0.0) + 0.18 * (abs(b) + abs(q)), 0.5, 7.0)
    return QuestionInstance(
        archetype_id="poly_factor_common_binomial",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(5.5, c_num, extra_cost, frozenset({"polynomials"})),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": b, "p": p, "q": q, "sign_flip": sign_flip},
        sub_form="common_binom_sign_flip" if sign_flip else "common_binom_direct",
        context_id="common_binom",
    )


def _gen_poly_factor_grouping_2x2(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 8.0)
    two_var = ("mod_two_variable_homogeneous" in modifiers) or (frac < 0.45 and not settings.get("only_x") and rng.random() < 0.45)
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    iterated = "mod_iterated_factoring" in modifiers

    if iterated:
        # (a*x + b)*(x^2 - k^2) = a*x^3 + b*x^2 - a*k^2*x - b*k^2 -> factors into 3 linear factors!
        a = rng.choice([1, 2, 3, 4])
        b = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(a, abs(v)) == 1])
        k = rng.choice([2, 3, 4, 5])
        f1 = sp.Integer(a) * x + sp.Integer(b)
        f2 = x - sp.Integer(k)
        f3 = x + sp.Integer(k)
        core = sp.expand(f1 * (x ** 2 - sp.Integer(k ** 2)))
        factors = [(f1, 1), (f2, 1), (f3, 1)]
        sub = "grouping_cubic_diff_squares"
        c_num = _clamp_c_num(2.0 + 0.5 * a + 0.35 * abs(b) + 0.4 * k, 0.5, 8.0)
    elif two_var:
        # (a*x + b)*(c*y + d)
        a = 1 if frac < 0.5 else rng.choice([1, 2, 3])
        c = 1 if frac < 0.5 else rng.choice([1, 2, 3])
        b = rng.choice([v for v in range(-8, 9) if v != 0 and math.gcd(a, abs(v)) == 1])
        d = rng.choice([v for v in range(-8, 9) if v != 0 and math.gcd(c, abs(v)) == 1])
        f1 = sp.Integer(a) * x + sp.Integer(b)
        f2 = sp.Integer(c) * y + sp.Integer(d)
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        sub = "grouping_two_var"
        c_num = _clamp_c_num(0.9 + 0.45 * (a + c) + 0.22 * (abs(b) + abs(d)) + (0.8 if (b < 0 or d < 0) else 0.0), 0.5, 8.0)
    else:
        # (a*x + b)*(c*x^2 + d) with c*x^2 + d irreducible over Z (c > 0, d > 0 or non-square negative)
        a = 1 if frac < 0.45 else rng.choice([1, 2, 3, 4])
        c = 1 if frac < 0.55 else rng.choice([1, 2, 3])
        b = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(a, abs(v)) == 1])
        d_choices = [2, 3, 5, 7] if frac < 0.5 else [-7, -5, -3, -2, 2, 3, 5, 7, 11]
        d = rng.choice([v for v in d_choices if math.gcd(c, abs(v)) == 1])
        f1 = sp.Integer(a) * x + sp.Integer(b)
        f2 = sp.Integer(c) * (x ** 2) + sp.Integer(d)
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        sub = "grouping_cubic"
        c_num = _clamp_c_num(1.2 + 0.55 * (a + c) + 0.28 * (abs(b) + abs(d)) + (0.9 if d < 0 else 0.0), 0.5, 8.0)

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
        modifiers=modifiers, c_num_target=c_num_target, rng=rng,
    )
    skills.update({"polynomials", "grouping"})
    return QuestionInstance(
        archetype_id="poly_factor_grouping_2x2",
        prompt_latex=rf"\text{{Factor completely by grouping: }} {p_tex}",
        prompt_text=f"Factor completely by grouping: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(8.5, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


def _gen_poly_factor_grouping_3x1_diff_squares(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 8.5)
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5])
    b = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(a, abs(v)) == 1])
    c = rng.choice([1, 2, 3, 4, 5, 6, 7])
    use_y_in_pst = frac >= 0.5 and rng.choice([True, False])
    negated_pst = frac >= 0.6 and rng.choice([True, False])

    if use_y_in_pst:
        # (ax + by)^2 - c^2  or  c^2 - (ax + by)^2
        u_expr = sp.Integer(a) * x + sp.Integer(b) * y
        v_expr = sp.Integer(c)
    else:
        # (ax + b)^2 - (cy)^2  or  (cy)^2 - (ax + b)^2
        u_expr = sp.Integer(a) * x + sp.Integer(b)
        v_expr = sp.Integer(c) * y

    if negated_pst:
        core = sp.expand(v_expr ** 2 - u_expr ** 2)
        f1 = sp.expand(v_expr - u_expr)
        f2 = sp.expand(v_expr + u_expr)
        sub = "grouping_3x1_negated_pst"
    else:
        core = sp.expand(u_expr ** 2 - v_expr ** 2)
        f1 = sp.expand(u_expr - v_expr)
        f2 = sp.expand(u_expr + v_expr)
        sub = "grouping_3x1_pst_minus_sq"

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, sp.Integer(1), [(f1, 1), (f2, 1)], x=x, y=y,
        modifiers=modifiers, c_num_target=c_num_target, rng=rng,
    )
    skills.update({"polynomials", "grouping", "grouping_3x1", "two_variable_factoring"})
    c_num = _clamp_c_num(1.2 + 0.6 * a + 0.25 * abs(b) + 0.35 * c + (1.2 if negated_pst else 0.0), 0.5, 8.5)
    return QuestionInstance(
        archetype_id="poly_factor_grouping_3x1_diff_squares",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(14.5, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": b, "c": c, "negated_pst": negated_pst, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Tier C — Quadratic & Special-Product Factoring (6 Archetypes)
# ---------------------------------------------------------------------------


def _gen_poly_factor_trinomial_monic(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 7.5)
    two_var = "mod_two_variable_homogeneous" in modifiers
    is_prime = "mod_prime_irreducible" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if is_prime:
        for _ in range(40):
            b = rng.choice([v for v in range(-11, 12) if v != 0])
            c = rng.choice([v for v in range(-18, 25) if v != 0])
            disc = b * b - 4 * c
            if disc < 0 or (disc > 0 and math.isqrt(disc) ** 2 != disc):
                core = sp.expand(x ** 2 + sp.Integer(b) * x * y_sym + sp.Integer(c) * (y_sym ** 2))
                break
        factors: list[tuple[sp.Expr, int]] = []
        c_num = _clamp_c_num(1.5 + 0.22 * (abs(b) + abs(c)), 0.5, 7.5)
        knobs: dict[str, Any] = {"b": b, "c": c, "prime": True}
    else:
        lo_r, hi_r = (1, 6) if frac < 0.35 else ((2, 10) if frac < 0.7 else (3, 14))
        for _ in range(40):
            r1 = rng.randint(lo_r, hi_r)
            r2 = rng.randint(lo_r, hi_r)
            if frac >= 0.3:
                r1 *= rng.choice([-1, 1])
                r2 *= rng.choice([-1, 1])
            # Strict disjointness: exclude perfect squares (r1 == r2) and diff of squares (r1 == -r2).
            if r1 == r2 or r1 == -r2:
                continue
            break
        f1 = x + sp.Integer(r1) * y_sym
        f2 = x + sp.Integer(r2) * y_sym
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        c_val = abs(r1 * r2)
        div_cnt = len(sp.divisors(c_val))
        neg_pen = (0.7 if r1 < 0 else 0.0) + (0.7 if r2 < 0 else 0.0)
        c_num = _clamp_c_num(0.4 + 0.32 * div_cnt + neg_pen + 0.02 * c_val, 0.5, 7.5)
        knobs = {"r1": r1, "r2": r2, "c_divisors": div_cnt}

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
        modifiers=modifiers, c_num_target=c_num_target, rng=rng, is_prime_core=is_prime,
    )
    skills.update({"polynomials", "quadratics"})
    return QuestionInstance(
        archetype_id="poly_factor_trinomial_monic",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(6.0, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={**knobs, **mknobs},
        sub_form="monic_prime" if is_prime else ("monic_2var" if two_var else "monic_trinomial"),
        context_id="monic_trinomial",
    )


def _gen_poly_factor_trinomial_nonmonic(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 9.0)
    two_var = "mod_two_variable_homogeneous" in modifiers
    is_prime = "mod_prime_irreducible" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if is_prime:
        for _ in range(50):
            a = rng.choice([2, 3, 4, 5, 6])
            b = rng.choice([v for v in range(-11, 12) if v != 0])
            c = rng.choice([v for v in range(-12, 13) if v != 0])
            if math.gcd(math.gcd(a, abs(b)), abs(c)) != 1:
                continue
            disc = b * b - 4 * a * c
            if disc < 0 or (disc > 0 and math.isqrt(disc) ** 2 != disc):
                core = sp.expand(sp.Integer(a) * (x ** 2) + sp.Integer(b) * x * y_sym + sp.Integer(c) * (y_sym ** 2))
                break
        factors: list[tuple[sp.Expr, int]] = []
        c_num = _clamp_c_num(1.8 + 0.45 * a + 0.15 * abs(a * c), 0.5, 9.0)
        knobs: dict[str, Any] = {"a": a, "b": b, "c": c, "prime": True}
    else:
        # Strict disjointness: a = p1 * p2 >= 2, gcd(a,b,c) == 1, not a perfect square.
        for _ in range(60):
            if frac < 0.4:
                p1, p2 = rng.choice([(2, 1), (3, 1), (5, 1)])
                q_lim = 5
            elif frac < 0.72:
                p1, p2 = rng.choice([(2, 2), (2, 3), (3, 2), (4, 1), (5, 1), (7, 1)])
                q_lim = 7
            else:
                p1, p2 = rng.choice([(2, 3), (3, 4), (2, 5), (3, 5), (4, 3), (2, 6), (3, 6)])
                q_lim = 9
            q1 = rng.choice([v for v in range(-q_lim, q_lim + 1) if v != 0 and math.gcd(p1, abs(v)) == 1])
            q2 = rng.choice([v for v in range(-q_lim, q_lim + 1) if v != 0 and math.gcd(p2, abs(v)) == 1])
            if p1 == p2 and (q1 == q2 or q1 == -q2):
                continue
            a_val = p1 * p2
            b_val = p1 * q2 + p2 * q1
            c_val = q1 * q2
            if b_val == 0 or math.gcd(math.gcd(a_val, abs(b_val)), abs(c_val)) != 1:
                continue
            break
        f1 = sp.Integer(p1) * x + sp.Integer(q1) * y_sym
        f2 = sp.Integer(p2) * x + sp.Integer(q2) * y_sym
        core = sp.expand(f1 * f2)
        factors = [(f1, 1), (f2, 1)]
        ac_abs = abs(a_val * c_val)
        c_num = _clamp_c_num(
            0.7 + (1.4 if (p1 > 1 and p2 > 1) else 0.0) + 0.35 * len(sp.divisors(ac_abs)) + (0.6 if c_val < 0 else 0.0),
            0.5,
            9.0,
        )
        knobs = {"a": a_val, "p1": p1, "p2": p2, "q1": q1, "q2": q2, "ac": ac_abs}

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
        modifiers=modifiers, c_num_target=c_num_target, rng=rng, is_prime_core=is_prime,
    )
    skills.update({"polynomials", "quadratics"})
    return QuestionInstance(
        archetype_id="poly_factor_trinomial_nonmonic",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(10.5, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={**knobs, **mknobs},
        sub_form="nonmonic_prime" if is_prime else ("nonmonic_composite_a" if knobs.get("p1", 1) > 1 and knobs.get("p2", 1) > 1 else "nonmonic_prime_a"),
        context_id="nonmonic_trinomial",
    )


def _gen_poly_factor_diff_squares(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 8.5)
    two_var = "mod_two_variable_homogeneous" in modifiers
    iterated = "mod_iterated_factoring" in modifiers
    is_prime = "mod_prime_irreducible" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if is_prime:
        # Sum of squares a^2*x^2 + b^2 is irreducible over Z!
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5])
        b = rng.choice([v for v in range(2, 11) if math.gcd(a, v) == 1])
        core = sp.expand((sp.Integer(a) * x) ** 2 + (sp.Integer(b) * y_sym) ** 2)
        p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
            core, sp.Integer(1), [], x=x, y=(y if two_var else None),
            modifiers=modifiers, c_num_target=c_num_target, rng=rng, is_prime_core=True,
        )
        skills.update({"polynomials", "special_products"})
        c_num = _clamp_c_num(1.0 + 0.4 * a + 0.25 * b, 0.5, 8.5)
        return QuestionInstance(
            archetype_id="poly_factor_diff_squares",
            prompt_latex=rf"\text{{Factor completely over the integers: }} {p_tex}",
            prompt_text=f"Factor completely over the integers: {p_txt}",
            answer_latex=ans_tex,
            intrinsic=IntrinsicDifficulty(6.5, c_num, extra, frozenset(skills)),
            modifiers=tuple(sorted(modifiers)),
            knobs={"a": a, "b": b, "sum_of_squares_prime": True, **mknobs},
            sub_form="sum_squares_prime",
            context_id="diff_squares_prime",
        )

    if iterated:
        # A^4 - B^4 = (A^2 + B^2)(A - B)(A + B)
        a = 1 if frac < 0.5 else rng.choice([2, 3])
        b = rng.choice([v for v in (1, 2, 3, 4, 5) if math.gcd(a, v) == 1])
        u = sp.Integer(a) * x
        v = sp.Integer(b) * y_sym
        core = sp.expand(u ** 4 - v ** 4)
        factors = [(u ** 2 + v ** 2, 1), (u - v, 1), (u + v, 1)]
        sub = "diff_fourth_powers"
        c_num = _clamp_c_num(2.2 + 0.9 * a + 0.5 * b, 0.5, 8.5)
    elif frac >= 0.72 and not modifiers and rng.random() < 0.35:
        # Fractional squares: (p/q)^2 x^2 - (r/s)^2
        p_num, p_den = rng.choice([(1, 2), (1, 3), (2, 3), (3, 4), (2, 5), (3, 5)])
        q_num, q_den = rng.choice([(1, 4), (1, 5), (3, 5), (4, 5), (1, 6), (5, 6)])
        A = sp.Rational(p_num, p_den) * x
        B = sp.Rational(q_num, q_den)
        core = sp.expand(A ** 2 - B ** 2)
        ans_tex = rf"\left({_fmt_tex(A - B)}\right)\left({_fmt_tex(A + B)}\right)"
        c_num = _clamp_c_num(4.2 + 0.35 * (p_den + q_den), 0.5, 8.5)
        return QuestionInstance(
            archetype_id="poly_factor_diff_squares",
            prompt_latex=rf"\text{{Factor completely: }} {_fmt_tex(core)}",
            prompt_text=f"Factor completely: {_fmt_plain(core)}",
            answer_latex=ans_tex,
            intrinsic=IntrinsicDifficulty(6.5, c_num, 0.0, frozenset({"polynomials", "special_products", "fractions"})),
            knobs={"fraction_squares": True, "A": str(A), "B": str(B)},
            sub_form="diff_squares_fractional",
            context_id="diff_squares_frac",
        )
    else:
        a = 1 if frac < 0.35 else rng.choice([2, 3, 4, 5, 6, 7, 8, 9, 11, 12])
        b_pool = [v for v in range(1, 13) if math.gcd(a, v) == 1 and (a > 1 or v >= 2)]
        b = rng.choice(b_pool)
        u = sp.Integer(a) * x
        v = sp.Integer(b) * y_sym
        core = sp.expand(u ** 2 - v ** 2)
        factors = [(u - v, 1), (u + v, 1)]
        sub = "diff_squares_nonmonic" if a > 1 else "diff_squares_monic"
        c_num = _clamp_c_num(0.6 + 0.35 * a + 0.25 * b, 0.5, 8.5)

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
        modifiers=modifiers, c_num_target=c_num_target, rng=rng,
    )
    skills.update({"polynomials", "special_products"})
    return QuestionInstance(
        archetype_id="poly_factor_diff_squares",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(6.5, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, "a": a, "b": b, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


def _gen_poly_factor_perfect_square_trinomial(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 8.5)
    two_var = "mod_two_variable_homogeneous" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    a = 1 if frac < 0.35 else rng.choice([2, 3, 4, 5, 6, 7, 9])
    b_mag = rng.choice([v for v in range(1, 10) if math.gcd(a, v) == 1 and (a > 1 or v >= 2)])
    sign = -1 if (frac >= 0.3 and rng.choice([True, False])) else 1
    fac = sp.Integer(a) * x + sp.Integer(sign * b_mag) * y_sym
    core = sp.expand(fac ** 2)

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, sp.Integer(1), [(fac, 2)], x=x, y=(y if two_var else None),
        modifiers=modifiers, c_num_target=c_num_target, rng=rng,
    )
    skills.update({"polynomials", "special_products"})
    c_num = _clamp_c_num(0.6 + 0.45 * a + 0.28 * b_mag + (0.6 if sign < 0 else 0.0), 0.5, 8.5)
    return QuestionInstance(
        archetype_id="poly_factor_perfect_square_trinomial",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(7.5, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={"a": a, "b": sign * b_mag, **mknobs},
        sub_form="pst_nonmonic" if a > 1 else "pst_monic",
        context_id="perfect_square_trinomial",
    )


def _gen_poly_factor_sum_diff_cubes(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 9.0)
    two_var = "mod_two_variable_homogeneous" in modifiers
    iterated = "mod_iterated_factoring" in modifiers
    vx, vy = _pick_var_pair(rng, settings)
    x, y = sp.Symbol(vx), sp.Symbol(vy)
    y_sym = y if two_var else sp.Integer(1)

    if iterated:
        # x^6 - b^6 = (x - b)(x + b)(x^2 + bx + b^2)(x^2 - bx + b^2)
        b = rng.choice([1, 2, 3])
        v = sp.Integer(b) * y_sym
        core = sp.expand(x ** 6 - v ** 6)
        factors = [
            (x - v, 1),
            (x + v, 1),
            (sp.expand(x ** 2 + x * v + v ** 2), 1),
            (sp.expand(x ** 2 - x * v + v ** 2), 1),
        ]
        sub = "diff_sixth_powers"
        c_num = _clamp_c_num(3.2 + 1.4 * b, 0.5, 9.0)
        knobs: dict[str, Any] = {"b": b, "sixth_power": True}
    elif frac >= 0.78 and not modifiers and rng.random() < 0.4:
        # Binomial base: (x + k)^3 ± c^3 * x^3  (OpenStax Interm Alg §6.3)
        k = rng.choice([-5, -4, -3, -2, 2, 3, 4, 5])
        c = rng.choice([2, 3, 4])
        is_sum = rng.choice([True, False])
        A = x + sp.Integer(k)
        B = sp.Integer(c) * x
        if is_sum:
            f1 = sp.expand(A + B)
            f2 = sp.expand(A ** 2 - A * B + B ** 2)
            p_tex = rf"({_fmt_tex(A)})^{{3}} + {c**3}{vx}^{{3}}"
            p_txt = f"({_fmt_plain(A)})^3 + {c**3}{vx}^3"
        else:
            f1 = sp.expand(A - B)
            f2 = sp.expand(A ** 2 + A * B + B ** 2)
            p_tex = rf"({_fmt_tex(A)})^{{3}} - {c**3}{vx}^{{3}}"
            p_txt = f"({_fmt_plain(A)})^3 - {c**3}{vx}^3"
        # Pull any integer GCF out of f1 or f2 so answer is fully factored.
        expr_full = sp.expand((A ** 3 + B ** 3) if is_sum else (A ** 3 - B ** 3))
        lead, flist = sp.factor_list(expr_full)
        ans_tex, _ = _fmt_factored_product(lead, flist)
        c_num = _clamp_c_num(5.5 + 0.4 * abs(k) + 0.5 * c, 0.5, 9.0)
        return QuestionInstance(
            archetype_id="poly_factor_sum_diff_cubes",
            prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
            prompt_text=f"Factor completely: {p_txt}",
            answer_latex=ans_tex,
            intrinsic=IntrinsicDifficulty(12.0, c_num, 0.0, frozenset({"polynomials", "sum_diff_cubes"})),
            knobs={"k": k, "c": c, "is_sum": is_sum, "binomial_base": True},
            sub_form="cubes_binomial_base",
            context_id="cubes_binomial_base",
        )
    else:
        a = 1 if frac < 0.4 else rng.choice([2, 3, 4, 5])
        b = rng.choice([v for v in range(1, 8) if math.gcd(a, v) == 1 and (a > 1 or v >= 2)])
        is_sum = rng.choice([True, False])
        u = sp.Integer(a) * x
        v = sp.Integer(b) * y_sym
        if is_sum:
            core = sp.expand(u ** 3 + v ** 3)
            factors = [(u + v, 1), (sp.expand(u ** 2 - u * v + v ** 2), 1)]
        else:
            core = sp.expand(u ** 3 - v ** 3)
            factors = [(u - v, 1), (sp.expand(u ** 2 + u * v + v ** 2), 1)]
        sub = "sum_cubes" if is_sum else "diff_cubes"
        c_num = _clamp_c_num(0.8 + 0.75 * a + 0.45 * b, 0.5, 9.0)
        knobs = {"a": a, "b": b, "is_sum": is_sum}

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, sp.Integer(1), factors, x=x, y=(y if two_var else None),
        modifiers=modifiers, c_num_target=c_num_target, rng=rng,
    )
    skills.update({"polynomials", "sum_diff_cubes"})
    return QuestionInstance(
        archetype_id="poly_factor_sum_diff_cubes",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(12.0, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={**knobs, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


def _gen_poly_factor_quadratic_form_sub(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 9.0)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    iterated = "mod_iterated_factoring" in modifiers

    if not iterated and frac >= 0.45 and not modifiers and rng.random() < 0.4:
        # Binomial base substitution: (x + k)^2 + b(x + k) + c  (OpenStax Interm Alg §6.2)
        k = rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
        r1, r2 = rng.sample([v for v in range(-6, 7) if v != 0], 2)
        b_u = r1 + r2
        c_u = r1 * r2
        base = x + sp.Integer(k)
        b_sign = " + " if b_u > 0 else " - "
        c_sign = " + " if c_u > 0 else " - "
        b_str = "" if abs(b_u) == 1 else str(abs(b_u))
        p_tex = rf"({_fmt_tex(base)})^{{2}}{b_sign}{b_str}({_fmt_tex(base)}){c_sign}{abs(c_u)}"
        p_txt = f"({_fmt_plain(base)})^2{b_sign}{b_str}({_fmt_plain(base)}){c_sign}{abs(c_u)}"
        f1 = sp.expand(base + sp.Integer(r1))
        f2 = sp.expand(base + sp.Integer(r2))
        lead, flist = sp.factor_list(sp.expand(f1 * f2))
        ans_tex, _ = _fmt_factored_product(lead, flist)
        c_num = _clamp_c_num(2.4 + 0.35 * abs(k) + 0.25 * (abs(r1) + abs(r2)), 0.5, 9.0)
        return QuestionInstance(
            archetype_id="poly_factor_quadratic_form_sub",
            prompt_latex=rf"\text{{Factor completely by substitution: }} {p_tex}",
            prompt_text=f"Factor completely by substitution: {p_txt}",
            answer_latex=ans_tex,
            intrinsic=IntrinsicDifficulty(13.5, c_num, 0.0, frozenset({"polynomials", "quadratic_form"})),
            knobs={"kind": "binomial_sub", "k": k, "r1": r1, "r2": r2},
            sub_form="quad_form_binomial_sub",
            context_id="quad_form_binomial_sub",
        )

    # Biquadratic a*x^4 + b*x^2 + c (or x^6 + b*x^3 + c)
    use_sixth = frac >= 0.72 and not iterated and rng.random() < 0.35
    lead: sp.Expr = sp.Integer(1)
    if iterated:
        # Both roots of u=x^2 are positive squares -> factors into 4 linear factors!
        s1, s2 = rng.sample([1, 2, 3, 4], 2)
        core = sp.expand((x ** 2 - sp.Integer(s1 ** 2)) * (x ** 2 - sp.Integer(s2 ** 2)))
        factors = [(x - sp.Integer(s1), 1), (x + sp.Integer(s1), 1), (x - sp.Integer(s2), 1), (x + sp.Integer(s2), 1)]
        sub = "quad_form_4_linear"
        c_num = _clamp_c_num(2.6 + 0.7 * (s1 + s2), 0.5, 9.0)
        knobs = {"s1": s1, "s2": s2}
    elif use_sixth:
        # (x^3 + r1)(x^3 + r2) where r1, r2 are non-cubes so x^3 + r_i doesn't collapse unless cube
        r1 = rng.choice([-7, -5, -3, -2, 2, 3, 5, 7])
        r2 = rng.choice([v for v in (-6, -5, -3, -2, 2, 3, 5, 6) if v != r1 and v != -r1])
        core = sp.expand((x ** 3 + sp.Integer(r1)) * (x ** 3 + sp.Integer(r2)))
        lead, factors = sp.factor_list(core)
        sub = "quad_form_sixth"
        c_num = _clamp_c_num(4.2 + 0.35 * (abs(r1) + abs(r2)), 0.5, 9.0)
        knobs = {"r1": r1, "r2": r2, "deg": 6}
    else:
        a = 1 if frac < 0.55 else rng.choice([2, 3])
        r1 = rng.choice([v for v in (-9, -7, -5, -4, -3, -2, -1, 2, 3, 5, 7) if math.gcd(a, abs(v)) == 1])
        r2 = rng.choice([v for v in (2, 3, 5, 7, 11) if v != abs(r1)])
        core = sp.expand((sp.Integer(a) * (x ** 2) + sp.Integer(r1)) * (x ** 2 + sp.Integer(r2)))
        lead, factors = sp.factor_list(core)
        sub = "quad_form_biquadratic"
        c_num = _clamp_c_num(1.1 + 1.2 * (a - 1) + 0.25 * (abs(r1) + abs(r2)), 0.5, 9.0)
        knobs = {"a": a, "r1": r1, "r2": r2}

    p_tex, p_txt, ans_tex, extra, skills, mknobs = _apply_poly_modifiers(
        core, lead, factors, x=x, y=None,
        modifiers=modifiers, c_num_target=c_num_target, rng=rng,
    )
    skills.update({"polynomials", "quadratic_form"})
    return QuestionInstance(
        archetype_id="poly_factor_quadratic_form_sub",
        prompt_latex=rf"\text{{Factor completely: }} {p_tex}",
        prompt_text=f"Factor completely: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(13.5, c_num, extra, frozenset(skills)),
        modifiers=tuple(sorted(modifiers)),
        knobs={**knobs, **mknobs},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Tier D — Higher-Degree, Complex & Fractional-Exponent Factoring (4 Archetypes)
# ---------------------------------------------------------------------------


def _gen_poly_factor_over_complex_conjugates(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 9.0)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    mode = _pick_batch_item(
        ["sum_of_squares_C", "quartic_over_C", "cubic_with_complex_pair"],
        rng,
        settings,
        "complex_fac_mode",
    )
    if mode == "sum_of_squares_C":
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5])
        b = rng.choice([v for v in range(1, 11) if math.gcd(a, v) == 1])
        core = sp.expand((sp.Integer(a) * x) ** 2 + sp.Integer(b ** 2))
        a_s = "" if a == 1 else str(a)
        b_i = "i" if b == 1 else f"{b}i"
        ans_tex = f"({a_s}{vx} - {b_i})({a_s}{vx} + {b_i})"
        c_num = _clamp_c_num(0.9 + 0.6 * a + 0.3 * b, 0.5, 9.0)
        knobs = {"mode": mode, "a": a, "b": b}
    elif mode == "quartic_over_C":
        k = rng.choice([1, 2, 3, 4]) if frac < 0.6 else rng.choice([2, 3, 4, 5])
        core = sp.expand(x ** 4 - sp.Integer(k ** 4))
        ki = "i" if k == 1 else f"{k}i"
        ans_tex = f"({vx} - {k})({vx} + {k})({vx} - {ki})({vx} + {ki})"
        c_num = _clamp_c_num(2.6 + 0.9 * k, 0.5, 9.0)
        knobs = {"mode": mode, "k": k}
    else:
        # (x - r)(x^2 + b^2) -> expanded cubic factored over C
        r = rng.choice([-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6])
        b = rng.choice([1, 2, 3, 4, 5])
        core = sp.expand((x - sp.Integer(r)) * (x ** 2 + sp.Integer(b ** 2)))
        lin_tex = _fmt_tex(x - sp.Integer(r))
        bi = "i" if b == 1 else f"{b}i"
        ans_tex = f"({lin_tex})({vx} - {bi})({vx} + {bi})"
        c_num = _clamp_c_num(3.4 + 0.35 * abs(r) + 0.6 * b, 0.5, 9.0)
        knobs = {"mode": mode, "r": r, "b": b}

    extra_cost = 0.0
    if "mod_pull_monomial_gcf" in modifiers:
        g = rng.choice([2, 3, 4, 5])
        core = sp.expand(g * core)
        ans_tex = f"{g}{ans_tex}"
        extra_cost += 2.5

    return QuestionInstance(
        archetype_id="poly_factor_over_complex_conjugates",
        prompt_latex=rf"\text{{Factor completely over the complex numbers: }} {_fmt_tex(core)}",
        prompt_text=f"Factor completely over the complex numbers: {_fmt_plain(core)}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(14.0, c_num, extra_cost, frozenset({"polynomials", "complex_numbers"})),
        modifiers=tuple(sorted(modifiers)),
        knobs=knobs,
        sub_form=mode,
        context_id=mode,
    )


def _gen_poly_factor_given_factor_theorem(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 9.0)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    r0 = rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
    a = 1 if frac < 0.5 else rng.choice([2, 3])
    q1 = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a, abs(v)) == 1])
    q2 = rng.choice([v for v in range(-6, 7) if v != 0 and v != r0])

    given_fac = x - sp.Integer(r0)
    f2 = sp.Integer(a) * x + sp.Integer(q1)
    f3 = x + sp.Integer(q2)
    core = sp.expand(given_fac * f2 * f3)
    lead, flist = sp.factor_list(core)
    ans_tex, _ = _fmt_factored_product(lead, flist)
    c_num = _clamp_c_num(1.1 + 1.3 * (a - 1) + 0.28 * (abs(r0) + abs(q1) + abs(q2)), 0.5, 9.0)
    return QuestionInstance(
        archetype_id="poly_factor_given_factor_theorem",
        prompt_latex=rf"\text{{Given that }} ({_fmt_tex(given_fac)}) \text{{ is a factor of }} {_fmt_tex(core)}\text{{, factor the polynomial completely.}}",
        prompt_text=f"Given that ({_fmt_plain(given_fac)}) is a factor of {_fmt_plain(core)}, factor the polynomial completely.",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(13.0, c_num, 0.0, frozenset({"polynomials", "factor_theorem"})),
        knobs={"r0": r0, "a": a, "q1": q1, "q2": q2},
        sub_form="given_factor_nonmonic" if a > 1 else "given_factor_monic",
        context_id="factor_theorem",
    )


def _gen_poly_factor_rational_zero_synthetic(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 9.5)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    deg4 = frac >= 0.72 and rng.random() < 0.45

    for _ in range(80):
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4])
        r1 = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        q2 = rng.choice([v for v in range(-5, 6) if v != 0 and math.gcd(a, abs(v)) == 1])
        r3 = rng.choice([v for v in (-5, -4, -3, -2, -1, 1, 2, 3, 4, 5) if v != r1])
        expr = (x - sp.Integer(r1)) * (sp.Integer(a) * x + sp.Integer(q2)) * (x - sp.Integer(r3))
        if deg4:
            r4 = rng.choice([-3, -2, -1, 1, 2, 3])
            expr = expr * (x - sp.Integer(r4))
        core = sp.expand(expr)
        # Disjointness rule: for degree 3, reject 2+2 groupable cubics (c3*c0 == c2*c1)!
        poly = sp.Poly(core, x)
        coeffs = poly.all_coeffs()
        if len(coeffs) == 4 and coeffs[0] * coeffs[3] == coeffs[1] * coeffs[2]:
            continue
        break

    lead, flist = sp.factor_list(core)
    ans_tex, _ = _fmt_factored_product(lead, flist)
    c_num = _clamp_c_num(1.5 + (2.0 if deg4 else 0.0) + 1.1 * (a - 1) + 0.25 * (abs(r1) + abs(q2) + abs(r3)), 0.5, 9.5)
    return QuestionInstance(
        archetype_id="poly_factor_rational_zero_synthetic",
        prompt_latex=rf"\text{{Use the Rational Zero Theorem to factor completely: }} {_fmt_tex(core)}",
        prompt_text=f"Use the Rational Zero Theorem to factor completely: {_fmt_plain(core)}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(16.5, c_num, 0.0, frozenset({"polynomials", "rational_zero_theorem"})),
        knobs={"deg": 4 if deg4 else 3, "a": a, "r1": r1, "q2": q2, "r3": r3},
        sub_form="rzt_quartic" if deg4 else "rzt_cubic",
        context_id="rzt_synthetic",
    )


def _gen_expr_factor_fractional_negative_exponents(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    """OpenStax College Algebra §1.5 Example 1.5.8: factor out lowest negative/fractional power."""
    frac = _tier_frac(c_num_target, 0.5, 10.0)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)

    if frac < 0.34:
        # Tier 1: negative integer powers on (x + k)
        a_b = 1
        k = rng.choice([-4, -3, -2, -1, 1, 2, 3, 4])
        c1 = rng.choice([1, 2, 3])
        c2 = rng.choice([-3, -2, -1, 1, 2, 3])
        low_exp = sp.Integer(rng.choice([-2, -3]))
        hi_exp = low_exp + 1
        sub = "negative_int_exp"
        c_num = _clamp_c_num(1.0 + 0.35 * (c1 + abs(c2)) + 0.25 * abs(k), 0.5, 10.0)
    elif frac < 0.68:
        # Tier 2: unit fractional negative exponent (-1/2, -1/3, -1/4) with gap 1
        a_b = 1
        k = rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
        c1 = rng.choice([1, 2, 3, 4, 5])
        c2 = rng.choice([-5, -4, -3, -2, -1, 1, 2, 3, 4, 5])
        den = rng.choice([2, 3, 4])
        low_exp = sp.Rational(-1, den)
        hi_exp = low_exp + 1
        sub = "fractional_unit_exp"
        c_num = _clamp_c_num(3.6 + 0.45 * den + 0.22 * (c1 + abs(c2) + abs(k)), 0.5, 10.0)
    else:
        # Tier 3: non-monic base (ax + k) and/or deeper negative fractional exponent (-2/3, -3/4, -3/2)
        a_b = rng.choice([2, 3, 4])
        k = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a_b, abs(v)) == 1])
        c1 = rng.choice([2, 3, 4, 5, 6])
        c2 = rng.choice([-6, -5, -4, -3, -2, 2, 3, 4, 5, 6])
        low_exp = rng.choice([sp.Rational(-2, 3), sp.Rational(-3, 4), sp.Rational(-3, 2), sp.Rational(-4, 3)])
        hi_exp = low_exp + 1
        sub = "fractional_nonmonic_exp"
        c_num = _clamp_c_num(6.2 + 0.45 * a_b + 0.22 * (c1 + abs(c2) + abs(k)), 0.5, 10.0)

    base = sp.Integer(a_b) * x + sp.Integer(k)
    residual = sp.expand(sp.Integer(c1) * x + sp.Integer(c2) * base)
    if residual == 0:
        c2 = -c2
        residual = sp.expand(sp.Integer(c1) * x + sp.Integer(c2) * base)

    c1_tex = f"{c1}{vx}" if c1 > 1 else vx
    sign_s = " + " if c2 > 0 else " - "
    c2_abs = "" if abs(c2) == 1 else str(abs(c2))
    low_tex = _fmt_tex(low_exp)
    hi_tex = _fmt_tex(hi_exp)
    base_tex = _fmt_tex(base)
    base_txt = _fmt_plain(base)

    p_tex = rf"{c1_tex}({base_tex})^{{{low_tex}}}{sign_s}{c2_abs}({base_tex})^{{{hi_tex}}}"
    p_txt = f"{c1_tex}({base_txt})^({low_exp}){sign_s}{c2_abs}({base_txt})^({hi_exp})"

    res_lead, res_flist = sp.factor_list(residual)
    lead_tex, _ = _fmt_monomial_factor(res_lead)
    if res_flist:
        fac_tex, _ = _fmt_factored_product(sp.Integer(1), res_flist)
        ans_tex = rf"{lead_tex}({base_tex})^{{{low_tex}}}{fac_tex}"
    else:
        ans_tex = rf"{lead_tex}({base_tex})^{{{low_tex}}}"

    return QuestionInstance(
        archetype_id="expr_factor_fractional_negative_exponents",
        prompt_latex=rf"\text{{Factor out the lowest power and simplify: }} {p_tex}",
        prompt_text=f"Factor out the lowest power and simplify: {p_txt}",
        answer_latex=ans_tex,
        intrinsic=IntrinsicDifficulty(17.0, c_num, 0.0, frozenset({"polynomials", "fractional_exponents"})),
        knobs={"a_b": a_b, "k": k, "c1": c1, "c2": c2, "low_exp": str(low_exp), "hi_exp": str(hi_exp)},
        sub_form=sub,
        context_id=sub,
    )


# ---------------------------------------------------------------------------
# Tier E — Solving Equations & Word Problems via Factoring (4 Archetypes)
# ---------------------------------------------------------------------------


def _gen_eq_zero_product_already_factored(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 6.5)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    mode = _pick_batch_item(["two_linear", "monomial_and_linear", "repeated_square", "three_factors"], rng, settings, "zpp_mode")

    if mode == "repeated_square":
        a = 1 if frac < 0.5 else rng.choice([2, 3, 4])
        b = rng.choice([v for v in range(-9, 10) if v != 0 and math.gcd(a, abs(v)) == 1])
        fac = sp.Integer(a) * x + sp.Integer(b)
        p_tex, p_txt = _fmt_factored_product(sp.Integer(1), [(fac, 2)])
        roots = [sp.Rational(-b, a)]
        c_num = _clamp_c_num(0.7 + 0.7 * a + 0.15 * abs(b), 0.5, 6.5)
    elif mode == "monomial_and_linear":
        lead = sp.Integer(rng.choice([2, 3, 4, 5])) * x
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5])
        b = rng.choice([v for v in range(-9, 10) if v != 0 and math.gcd(a, abs(v)) == 1])
        fac = sp.Integer(a) * x + sp.Integer(b)
        p_tex, p_txt = _fmt_factored_product(lead, [(fac, 1)])
        roots = [sp.Integer(0), sp.Rational(-b, a)]
        c_num = _clamp_c_num(1.0 + 0.6 * a + 0.18 * abs(b), 0.5, 6.5)
    elif mode == "three_factors":
        a1 = 1
        a2 = 1 if frac < 0.5 else rng.choice([2, 3])
        r1 = rng.choice([-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6])
        q2 = rng.choice([v for v in range(-7, 8) if v != 0 and math.gcd(a2, abs(v)) == 1 and sp.Rational(-v, a2) != r1])
        p_tex, p_txt = _fmt_factored_product(x, [(x - sp.Integer(r1), 1), (sp.Integer(a2) * x + sp.Integer(q2), 1)])
        roots = [sp.Integer(0), sp.Integer(r1), sp.Rational(-q2, a2)]
        c_num = _clamp_c_num(2.2 + 0.7 * a2 + 0.2 * (abs(r1) + abs(q2)), 0.5, 6.5)
    else:
        a1 = 1 if frac < 0.4 else rng.choice([2, 3, 4, 5])
        a2 = 1 if frac < 0.55 else rng.choice([2, 3, 5, 6])
        b1 = rng.choice([v for v in range(-9, 10) if v != 0 and math.gcd(a1, abs(v)) == 1])
        b2 = rng.choice([v for v in range(-9, 10) if v != 0 and math.gcd(a2, abs(v)) == 1 and sp.Rational(-v, a2) != sp.Rational(-b1, a1)])
        p_tex, p_txt = _fmt_factored_product(sp.Integer(1), [(sp.Integer(a1) * x + sp.Integer(b1), 1), (sp.Integer(a2) * x + sp.Integer(b2), 1)])
        roots = [sp.Rational(-b1, a1), sp.Rational(-b2, a2)]
        c_num = _clamp_c_num(0.6 + 0.55 * (a1 + a2 - 2) + 0.15 * (abs(b1) + abs(b2)), 0.5, 6.5)

    return QuestionInstance(
        archetype_id="eq_zero_product_already_factored",
        prompt_latex=rf"\text{{Solve: }} {p_tex} = 0",
        prompt_text=f"Solve: {p_txt} = 0",
        answer_latex=_fmt_roots(vx, roots),
        intrinsic=IntrinsicDifficulty(4.5, c_num, 0.0, frozenset({"polynomials", "quadratics", "zero_product"})),
        knobs={"mode": mode, "roots": [str(r) for r in roots]},
        sub_form=f"zpp_{mode}",
        context_id=f"zpp_{mode}",
    )


def _gen_eq_solve_quadratic_by_factoring(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 8.5)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    nonstd = "mod_nonstandard_equation_lhs_rhs" in modifiers
    with_gcf = "mod_pull_monomial_gcf" in modifiers
    neg_lead = "mod_negative_leading_coeff" in modifiers

    sub_pool = (
        ["eq_monic", "eq_diff_squares", "eq_function_zeros"]
        if frac < 0.4
        else ["eq_monic", "eq_nonmonic", "eq_diff_squares", "eq_function_zeros"]
    )
    sub = _pick_batch_item(sub_pool, rng, settings, "quad_eq_sub")
    if sub == "eq_diff_squares":
        a = 1 if frac < 0.45 else rng.choice([2, 3, 4, 5, 7, 12])
        b_pool = [v for v in range(1, 7 if frac < 0.45 else 11) if math.gcd(a, v) == 1]
        b = rng.choice(b_pool)
        core = sp.expand((sp.Integer(a) * x) ** 2 - sp.Integer(b ** 2))
        roots = [sp.Rational(-b, a), sp.Rational(b, a)]
        c_num = _clamp_c_num(0.9 + 0.45 * a + 0.25 * b, 0.5, 8.5)
    elif sub == "eq_nonmonic":
        p1, p2 = rng.choice([(2, 1), (3, 1), (2, 3), (3, 2), (4, 1), (5, 1)]) if frac < 0.65 else rng.choice([(2, 3), (3, 4), (2, 5), (3, 5)])
        q_hi = 5 if frac < 0.65 else 8
        q1 = rng.choice([v for v in range(-q_hi, q_hi + 1) if v != 0 and math.gcd(p1, abs(v)) == 1])
        q2 = rng.choice([v for v in range(-q_hi, q_hi + 1) if v != 0 and math.gcd(p2, abs(v)) == 1])
        core = sp.expand((sp.Integer(p1) * x + sp.Integer(q1)) * (sp.Integer(p2) * x + sp.Integer(q2)))
        roots = [sp.Rational(-q1, p1), sp.Rational(-q2, p2)]
        c_num = _clamp_c_num(2.0 + 0.75 * (p1 + p2) + 0.22 * (abs(q1) + abs(q2)), 0.5, 8.5)
    else:
        r_hi = 5 if frac < 0.4 else (8 if frac < 0.75 else 12)
        r_lo = 1 if frac < 0.4 else 3
        r_pool = [s * v for v in range(r_lo, r_hi + 1) for s in (-1, 1)]
        r1 = rng.choice(r_pool)
        r2 = rng.choice([v for v in r_pool if v != r1])
        core = sp.expand((x - sp.Integer(r1)) * (x - sp.Integer(r2)))
        roots = [sp.Integer(r1), sp.Integer(r2)]
        c_num = _clamp_c_num(0.7 + 0.30 * (abs(r1) + abs(r2)), 0.5, 8.5)

    extra_cost = 0.0
    if with_gcf:
        g = rng.choice([2, 3, 4, 5])
        core = sp.expand(g * core)
        extra_cost += 2.5
    if neg_lead:
        core = sp.expand(-core)
        extra_cost += 2.0

    if sub == "eq_function_zeros" and not nonstd:
        p_tex = rf"\text{{Find the zeros of }} f({vx}) = {_fmt_tex(core)}."
        p_txt = f"Find the zeros of f({vx}) = {_fmt_plain(core)}."
    elif nonstd:
        extra_cost += 3.0
        poly = sp.Poly(core, x)
        a_c, b_c, c_c = poly.all_coeffs()
        if rng.choice([True, False]) and sub != "eq_diff_squares":
            # Move bx + c to RHS: ax^2 = -bx - c
            lhs = a_c * (x ** 2)
            rhs = sp.expand(-b_c * x - c_c)
            p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(lhs)} = {_fmt_tex(rhs)}"
            p_txt = f"Solve by factoring: {_fmt_plain(lhs)} = {_fmt_plain(rhs)}"
        else:
            # Unexpanded product = linear shift: (x - u)(x - v) = shift
            shift = rng.choice([-6, -4, -3, 3, 4, 6])
            lhs = sp.expand(core + shift * x)
            rhs = sp.Integer(shift) * x
            p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(lhs)} = {_fmt_tex(rhs)}"
            p_txt = f"Solve by factoring: {_fmt_plain(lhs)} = {_fmt_plain(rhs)}"
    else:
        p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(core)} = 0"
        p_txt = f"Solve by factoring: {_fmt_plain(core)} = 0"

    return QuestionInstance(
        archetype_id="eq_solve_quadratic_by_factoring",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=_fmt_roots(vx, roots),
        intrinsic=IntrinsicDifficulty(9.5, c_num, extra_cost, frozenset({"polynomials", "quadratics", "zero_product"})),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, "roots": [str(r) for r in roots]},
        sub_form=sub,
        context_id=sub,
    )


def _gen_eq_solve_higher_degree_by_factoring(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 9.5)
    vx = _pick_var(rng, settings)
    x = sp.Symbol(vx)
    nonstd = "mod_nonstandard_equation_lhs_rhs" in modifiers
    sub = _pick_batch_item(["cubic_gcf_quad", "cubic_grouping_roots", "quartic_biquadratic"], rng, settings, "hi_eq_sub")

    if sub == "cubic_gcf_quad":
        a = 1 if frac < 0.45 else rng.choice([2, 3])
        q1 = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a, abs(v)) == 1])
        q2 = rng.choice([v for v in range(-6, 7) if v != 0])
        core = sp.expand(x * (sp.Integer(a) * x + sp.Integer(q1)) * (x + sp.Integer(q2)))
        roots = [sp.Integer(0), sp.Rational(-q1, a), sp.Integer(-q2)]
        c_num = _clamp_c_num(1.1 + 1.2 * (a - 1) + 0.25 * (abs(q1) + abs(q2)), 0.5, 9.5)
    elif sub == "cubic_grouping_roots":
        a = 1 if frac < 0.5 else rng.choice([2, 3])
        b = rng.choice([v for v in range(-6, 7) if v != 0 and math.gcd(a, abs(v)) == 1])
        k = rng.choice([1, 2, 3, 4])
        core = sp.expand((sp.Integer(a) * x + sp.Integer(b)) * (x ** 2 - sp.Integer(k ** 2)))
        roots = [sp.Rational(-b, a), sp.Integer(-k), sp.Integer(k)]
        c_num = _clamp_c_num(2.0 + 0.9 * a + 0.35 * abs(b) + 0.5 * k, 0.5, 9.5)
    else:
        s1, s2 = rng.sample([1, 2, 3, 4], 2)
        core = sp.expand((x ** 2 - sp.Integer(s1 ** 2)) * (x ** 2 - sp.Integer(s2 ** 2)))
        roots = [sp.Integer(-s1), sp.Integer(s1), sp.Integer(-s2), sp.Integer(s2)]
        c_num = _clamp_c_num(2.8 + 0.8 * (s1 + s2), 0.5, 9.5)

    extra_cost = 0.0
    if nonstd:
        extra_cost += 3.0
        terms = list(sp.Add.make_args(core))
        mid = max(1, len(terms) // 2)
        lhs = sp.Add(*terms[:mid])
        rhs = sp.expand(-sp.Add(*terms[mid:]))
        p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(lhs)} = {_fmt_tex(rhs)}"
        p_txt = f"Solve by factoring: {_fmt_plain(lhs)} = {_fmt_plain(rhs)}"
    else:
        p_tex = rf"\text{{Solve by factoring: }} {_fmt_tex(core)} = 0"
        p_txt = f"Solve by factoring: {_fmt_plain(core)} = 0"

    return QuestionInstance(
        archetype_id="eq_solve_higher_degree_by_factoring",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=_fmt_roots(vx, roots),
        intrinsic=IntrinsicDifficulty(14.5, c_num, extra_cost, frozenset({"polynomials", "higher_degree_equations", "zero_product"})),
        modifiers=tuple(sorted(modifiers)),
        knobs={"sub": sub, "roots": [str(r) for r in roots]},
        sub_form=sub,
        context_id=sub,
    )


_RECT_CTX = [
    ("garden", "rectangular garden", "feet"),
    ("rug", "rectangular area rug", "feet"),
    ("poster", "rectangular poster", "inches"),
    ("patio", "rectangular stone patio", "meters"),
    ("placemat", "rectangular placemat", "inches"),
    ("courtyard", "rectangular courtyard", "meters"),
]

_PYTH_TRIPLES = [(3, 4, 5), (5, 12, 13), (6, 8, 10), (8, 15, 17), (9, 12, 15), (7, 24, 25), (10, 24, 26), (12, 16, 20)]


def _gen_eq_factoring_word_problem(
    c_num_target: float, modifiers: frozenset[str], rng: random.Random, settings: Mapping[str, Any]
) -> QuestionInstance:
    frac = _tier_frac(c_num_target, 0.5, 8.5)
    mode = _pick_batch_item(["consecutive_int", "rectangle_area", "right_triangle", "projectile_height"], rng, settings, "fac_wp_mode")

    if mode == "consecutive_int":
        parity = rng.choice(["positive consecutive", "positive consecutive even", "positive consecutive odd"])
        step = 1 if parity == "positive consecutive" else 2
        if parity == "positive consecutive even":
            n = 2 * rng.randint(3 if frac < 0.5 else 6, 8 if frac < 0.5 else 14)
        elif parity == "positive consecutive odd":
            n = 2 * rng.randint(2 if frac < 0.5 else 5, 7 if frac < 0.5 else 13) + 1
        else:
            n = rng.randint(5 if frac < 0.5 else 10, 14 if frac < 0.5 else 24)
        prod = n * (n + step)
        s = f"The product of two {parity} integers is {prod}. Find the two integers."
        ans = f"{n}, {n + step}"
        c_num = _clamp_c_num(0.9 + 0.12 * n + (0.6 if step == 2 else 0.0), 0.5, 8.5)
        ctx_id = f"consec_{step}"
    elif mode == "rectangle_area":
        ctx_id, noun, unit = _pick_batch_item(_RECT_CTX, rng, settings, "fac_wp_rect")
        w = rng.randint(4 if frac < 0.5 else 7, 10 if frac < 0.5 else 16)
        diff = rng.randint(2, 7)
        l_val = w + diff
        area = w * l_val
        s = f"A {noun} has an area of {area} square {unit}. Its length is {diff} {unit} longer than its width. Find the width (in {unit})."
        ans = str(w)
        c_num = _clamp_c_num(1.1 + 0.16 * w + 0.18 * diff, 0.5, 8.5)
    elif mode == "right_triangle":
        a, b, c = rng.choice(_PYTH_TRIPLES[:4] if frac < 0.5 else _PYTH_TRIPLES[3:])
        diff = b - a
        s = f"A right-triangular sail has a hypotenuse of {c} feet. One leg is {diff} feet longer than the other leg. Find the length of the shorter leg (in feet)."
        ans = str(a)
        c_num = _clamp_c_num(2.0 + 0.22 * c, 0.5, 8.5)
        ctx_id = f"pyth_{a}_{b}_{c}"
    else:
        # h(t) = -16t^2 + v0*t + h0 = 0  -> -16(t - t_hit)(t + t_neg) = 0
        t_hit = rng.randint(2, 5 if frac < 0.5 else 7)
        t_neg = rng.choice([1, 2]) if frac < 0.5 else rng.choice([1, 2, 3])
        # -16(t - t_hit)(t + t_neg) = -16t^2 + 16(t_hit - t_neg)t + 16*t_hit*t_neg
        if t_hit <= t_neg:
            t_hit = t_neg + rng.randint(1, 3)
        v0 = 16 * (t_hit - t_neg)
        h0 = 16 * t_hit * t_neg
        s = f"A ball is thrown upward from a roof {h0} feet high so its height after t seconds is h(t) = -16t^2 + {v0}t + {h0}. After how many seconds does the ball hit the ground?"
        p_tex = rf"\text{{A ball is thrown upward from a roof {h0} feet high so its height after }} t \text{{ seconds is }} h(t) = -16t^{{2}} + {v0}t + {h0}\text{{. After how many seconds does the ball hit the ground?}}"
        ans = str(t_hit)
        c_num = _clamp_c_num(2.4 + 0.5 * t_hit + 0.4 * t_neg, 0.5, 8.5)
        return QuestionInstance(
            archetype_id="eq_factoring_word_problem",
            prompt_latex=p_tex,
            prompt_text=s,
            answer_latex=ans,
            intrinsic=IntrinsicDifficulty(14.0, c_num, 0.0, frozenset({"polynomials", "quadratics", "zero_product", "word_problem"})),
            knobs={"mode": mode, "t_hit": t_hit, "v0": v0, "h0": h0},
            sub_form="wp_projectile",
            context_id="wp_projectile",
        )

    return QuestionInstance(
        archetype_id="eq_factoring_word_problem",
        prompt_latex=rf"\text{{{s}}}",
        prompt_text=s,
        answer_latex=ans,
        intrinsic=IntrinsicDifficulty(14.0, c_num, 0.0, frozenset({"polynomials", "quadratics", "zero_product", "word_problem"})),
        knobs={"mode": mode, "ans": ans},
        sub_form=f"wp_{mode}",
        context_id=ctx_id,
    )


# ---------------------------------------------------------------------------
# Registration of all 7 Modifiers, 24 Core Archetypes, and 22 TopicViews
# ---------------------------------------------------------------------------

FACTORING_MODIFIERS: tuple[ModifierDef, ...] = (
    ModifierDef(
        "mod_pull_monomial_gcf",
        delta_c_extra=3.0,
        description="Multiply core by a numeric or monomial GCF so student factors GCF first.",
    ),
    ModifierDef(
        "mod_negative_leading_coeff",
        delta_c_extra=2.0,
        description="Negate leading coefficient so student factors out -1 first.",
    ),
    ModifierDef(
        "mod_reorder_terms",
        delta_c_extra=1.5,
        description="Present terms out of descending standard order.",
    ),
    ModifierDef(
        "mod_two_variable_homogeneous",
        delta_c_extra=2.5,
        description="Homogenize polynomial in two variables (e.g. x^2 + bxy + cy^2).",
        skills_added=frozenset({"two_variable_factoring"}),
    ),
    ModifierDef(
        "mod_iterated_factoring",
        delta_c_extra=4.0,
        description="One resulting factor factors again (e.g. A^4 - B^4 or 4 linear factors).",
    ),
    ModifierDef(
        "mod_prime_irreducible",
        delta_c_extra=3.0,
        description="Irreducible polynomial over the integers (Prime or GCF-only sum of squares).",
        opt_out_flag="allow_prime_irreducible",
        default_enabled=True,
    ),
    ModifierDef(
        "mod_nonstandard_equation_lhs_rhs",
        delta_c_extra=3.0,
        description="Present polynomial equation with non-zero RHS requiring rearrangement first.",
    ),
)


FACTORING_ARCHETYPES: tuple[QuestionArchetype, ...] = (
    # --- Tier A: Number Factoring ---
    QuestionArchetype(
        archetype_id="num_divisibility_and_factor_pairs",
        domain="factoring",
        title="Divisibility, Prime/Composite & Factor Pairs",
        solving_strategy="Apply divisibility rules, classify prime/composite, or list all factor pairs.",
        disjointness_rule="Pure integer divisibility and factor-listing; no prime-power tree.",
        c_core=1.5,
        c_num_range=(0.5, 5.5),
        required_skills=frozenset({"number_theory"}),
        topics=frozenset({"pa_divisibility", "g6_factoring", "pa_factoring"}),
        source_refs=("prealgebra-2e:2-4:fs-id1842375", "prealgebra-2e:2-4:fs-id1756650"),
        generator_fn=_gen_num_divisibility_and_factor_pairs,
    ),
    QuestionArchetype(
        archetype_id="num_prime_factorization",
        domain="factoring",
        title="Prime Factorization (Exponents)",
        solving_strategy="Decompose a composite integer into prime powers via factor tree or ladder.",
        disjointness_rule="Composite integer >= 12 expressed as prime-power product.",
        c_core=2.5,
        c_num_range=(0.5, 5.5),
        required_skills=frozenset({"number_theory"}),
        topics=frozenset({"g6_factoring", "pa_factoring"}),
        source_refs=("prealgebra-2e:2-5:fs-id1528968", "prealgebra-2e:2-5:fs-id1222143"),
        generator_fn=_gen_num_prime_factorization,
    ),
    QuestionArchetype(
        archetype_id="num_gcf_integers",
        domain="factoring",
        title="Greatest Common Factor of Integers",
        solving_strategy="Find the GCF of 2 or 3 integers via prime factorization or Euclidean reduction.",
        disjointness_rule="Integer GCF only (no variable exponents).",
        c_core=3.0,
        c_num_range=(0.5, 5.5),
        required_skills=frozenset({"number_theory"}),
        topics=frozenset({"g6_greatest_common_factor", "pa_greatest_common_factor"}),
        source_refs=("prealgebra-2e:10-6:fs-id1595627", "elementary-algebra-2e:7-1:fs-id1168345255661"),
        generator_fn=_gen_num_gcf_integers,
    ),
    QuestionArchetype(
        archetype_id="num_lcm_integers",
        domain="factoring",
        title="Least Common Multiple of Integers",
        solving_strategy="Find the LCM of 2 or 3 integers using prime powers or multiple listing.",
        disjointness_rule="Integer LCM strictly greater than max input.",
        c_core=3.5,
        c_num_range=(0.5, 5.5),
        required_skills=frozenset({"number_theory"}),
        topics=frozenset({"g6_least_common_multiple"}),
        source_refs=("prealgebra-2e:2-5:fs-id1385343", "prealgebra-2e:2-5:fs-id1168927"),
        generator_fn=_gen_num_lcm_integers,
    ),
    QuestionArchetype(
        archetype_id="num_gcf_lcm_word_problem",
        domain="factoring",
        title="GCF & LCM Contextual Word Problems",
        solving_strategy="Model equal-kit partitioning (GCF) or synchronized cycles (LCM) from context.",
        disjointness_rule="Word-problem modeling requiring choice between GCF and LCM.",
        c_core=5.0,
        c_num_range=(0.5, 5.5),
        required_skills=frozenset({"number_theory", "word_problem"}),
        topics=frozenset({"g6_gcf_and_lcm_word_problems"}),
        source_refs=("IM-G6-U7", "CCSS:6.NS.B.4"),
        generator_fn=_gen_num_gcf_lcm_word_problem,
    ),
    # --- Tier B: Monomial GCF & Grouping ---
    QuestionArchetype(
        archetype_id="poly_gcf_monomial_list",
        domain="factoring",
        title="GCF of Monomials",
        solving_strategy="Combine integer GCF with lowest exponent of each shared variable.",
        disjointness_rule="Returns a single monomial GCF from a list of 2-3 monomials.",
        c_core=3.0,
        c_num_range=(0.5, 6.0),
        required_skills=frozenset({"polynomials"}),
        topics=frozenset({"polynomial_factoring_common_factor"}),
        source_refs=("prealgebra-2e:10-6:fs-id2108364", "elementary-algebra-2e:7-1:fs-id1168341863655"),
        generator_fn=_gen_poly_gcf_monomial_list,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_monomial_gcf",
        domain="factoring",
        title="Factor Out Monomial GCF Only",
        solving_strategy="Extract the greatest common monomial factor leaving an irreducible residual.",
        disjointness_rule="Residual polynomial is strictly irreducible over Z.",
        c_core=4.0,
        c_num_range=(0.5, 6.5),
        compatible_modifiers=frozenset({"mod_negative_leading_coeff", "mod_reorder_terms", "mod_two_variable_homogeneous"}),
        required_skills=frozenset({"polynomials"}),
        topics=frozenset({
            "polynomial_factoring_common_factor",
            "polynomial_factoring_general_strategy",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("prealgebra-2e:10-6:fs-id1508203", "elementary-algebra-2e:7-1:fs-id1168345669988"),
        generator_fn=_gen_poly_factor_monomial_gcf,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_common_binomial",
        domain="factoring",
        title="Factor Out Common Binomial Factor",
        solving_strategy="Factor out a shared binomial expression, including opposite-sign flips.",
        disjointness_rule="Binomial factor appears explicitly in two grouped terms.",
        c_core=5.5,
        c_num_range=(0.5, 7.0),
        compatible_modifiers=frozenset({"mod_negative_leading_coeff"}),
        required_skills=frozenset({"polynomials"}),
        topics=frozenset({
            "polynomial_factoring_common_factor",
            "polynomial_factoring_grouping",
            "a2_polynomial_functions_factoring_by_grouping",
        }),
        source_refs=("elementary-algebra-2e:7-1:fs-id1168345414768", "intermediate-algebra-2e:6-1:fs-id1167834308954"),
        generator_fn=_gen_poly_factor_common_binomial,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_grouping_2x2",
        domain="factoring",
        title="Factor Four-Term Polynomial by 2+2 Grouping",
        solving_strategy="Group four terms into two pairs, extract pair GCFs, then factor shared binomial.",
        disjointness_rule="Expanded 4-term polynomial with two distinct binomial factors.",
        c_core=8.5,
        c_num_range=(0.5, 8.0),
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_iterated_factoring",
        }),
        required_skills=frozenset({"polynomials", "grouping"}),
        topics=frozenset({
            "polynomial_factoring_grouping",
            "polynomial_factoring_general_strategy",
            "a2_polynomial_functions_factoring_by_grouping",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-1:fs-id1168345423458", "intermediate-algebra-2e:6-1:fs-id1167835321886"),
        generator_fn=_gen_poly_factor_grouping_2x2,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_grouping_3x1_diff_squares",
        domain="factoring",
        title="Factor Four-Term Polynomial by 3+1 Grouping (PST - Square)",
        solving_strategy="Group three terms as a perfect-square trinomial and apply difference of squares.",
        disjointness_rule="3+1 structure (A ± B)^2 - C^2; not solvable by 2+2 grouping.",
        c_core=14.5,
        c_num_range=(0.5, 8.5),
        compatible_modifiers=frozenset({"mod_pull_monomial_gcf", "mod_reorder_terms"}),
        required_skills=frozenset({"polynomials", "grouping", "grouping_3x1", "two_variable_factoring"}),
        topics=frozenset({
            "a2_polynomial_functions_factoring_by_grouping",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("intermediate-algebra-2e:6-3:fs-id1167835377553", "intermediate-algebra-2e:6-4:fs-id1167833369923"),
        generator_fn=_gen_poly_factor_grouping_3x1_diff_squares,
    ),
    # --- Tier C: Quadratic & Special-Product Factoring ---
    QuestionArchetype(
        archetype_id="poly_factor_trinomial_monic",
        domain="factoring",
        title="Factor Monic Trinomial x^2 + bx + c",
        solving_strategy="Find factor pair of c whose sum equals b.",
        disjointness_rule="Strictly a = 1, r1 != r2, and r1 + r2 != 0 (excludes PST and diff of squares).",
        c_core=6.0,
        c_num_range=(0.5, 7.5),
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_prime_irreducible",
        }),
        required_skills=frozenset({"polynomials", "quadratics"}),
        topics=frozenset({
            "quadratic_factoring",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-2:fs-id1168344333319", "intermediate-algebra-2e:6-2:fs-id1167836732680"),
        generator_fn=_gen_poly_factor_trinomial_monic,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_trinomial_nonmonic",
        domain="factoring",
        title="Factor Non-Monic Trinomial ax^2 + bx + c (a >= 2)",
        solving_strategy="Apply ac-method / grouping or trial factors of a and c.",
        disjointness_rule="Strictly a >= 2, gcd(a,b,c) = 1, excludes perfect squares.",
        c_core=10.5,
        c_num_range=(0.5, 9.0),
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_prime_irreducible",
        }),
        required_skills=frozenset({"polynomials", "quadratics"}),
        topics=frozenset({
            "quadratic_factoring",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-3:fs-id1168345473320", "intermediate-algebra-2e:6-2:fs-id1167829812485"),
        generator_fn=_gen_poly_factor_trinomial_nonmonic,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_diff_squares",
        domain="factoring",
        title="Factor Difference of Squares A^2 - B^2",
        solving_strategy="Recognize A^2 - B^2 = (A - B)(A + B), including fractional and iterated A^4 - B^4.",
        disjointness_rule="Binomial difference (or irreducible sum under mod_prime_irreducible) of squares.",
        c_core=6.5,
        c_num_range=(0.5, 8.5),
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_iterated_factoring",
            "mod_prime_irreducible",
        }),
        required_skills=frozenset({"polynomials", "special_products"}),
        topics=frozenset({
            "polynomial_factoring_special_cases",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_special_case_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-4:fs-id1168341852477", "intermediate-algebra-2e:6-3:fs-id1167832042561"),
        generator_fn=_gen_poly_factor_diff_squares,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_perfect_square_trinomial",
        domain="factoring",
        title="Factor Perfect-Square Trinomial A^2 ± 2AB + B^2",
        solving_strategy="Identify square endpoints and 2AB middle term to factor as (A ± B)^2.",
        disjointness_rule="Repeated linear factor (A ± B)^2.",
        c_core=7.5,
        c_num_range=(0.5, 8.5),
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_two_variable_homogeneous",
        }),
        required_skills=frozenset({"polynomials", "special_products"}),
        topics=frozenset({
            "polynomial_factoring_special_cases",
            "polynomial_factoring_general_strategy",
            "a2_quadratic_functions_and_inequalities_factoring_special_case_quadratic_expressions",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("elementary-algebra-2e:7-4:fs-id1168345414926", "intermediate-algebra-2e:6-3:fs-id1167832056529"),
        generator_fn=_gen_poly_factor_perfect_square_trinomial,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_sum_diff_cubes",
        domain="factoring",
        title="Factor Sum or Difference of Cubes A^3 ± B^3",
        solving_strategy="Apply A^3 ± B^3 = (A ± B)(A^2 ∓ AB + B^2), including binomial bases and A^6 - B^6.",
        disjointness_rule="Cubic (or sixth-power) binomial sum/difference of cubes.",
        c_core=12.0,
        c_num_range=(0.5, 9.0),
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_reorder_terms",
            "mod_two_variable_homogeneous",
            "mod_iterated_factoring",
        }),
        required_skills=frozenset({"polynomials", "sum_diff_cubes"}),
        topics=frozenset({
            "a2_polynomial_functions_factoring_sum_difference_of_cubes",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("intermediate-algebra-2e:6-3:fs-id1167830963362", "intermediate-algebra-2e:6-3:fs-id1167835417027"),
        generator_fn=_gen_poly_factor_sum_diff_cubes,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_quadratic_form_sub",
        domain="factoring",
        title="Factor Quadratic Form via u-Substitution",
        solving_strategy="Substitute u = x^2, x^3, or (x + k) to factor au^2 + bu + c, then back-substitute.",
        disjointness_rule="Degree 4/6 quadratic form or explicit binomial-base substitution.",
        c_core=13.5,
        c_num_range=(0.5, 9.0),
        compatible_modifiers=frozenset({"mod_pull_monomial_gcf", "mod_iterated_factoring"}),
        required_skills=frozenset({"polynomials", "quadratic_form"}),
        topics=frozenset({
            "a2_polynomial_functions_factoring_quadratic_form",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("intermediate-algebra-2e:6-2:fs-id1167829908071", "intermediate-algebra-2e:6-2:fs-id1167836320647"),
        generator_fn=_gen_poly_factor_quadratic_form_sub,
    ),
    # --- Tier D: Higher-Degree, Complex & Fractional-Exponent ---
    QuestionArchetype(
        archetype_id="poly_factor_over_complex_conjugates",
        domain="factoring",
        title="Factor Over Complex Numbers (Conjugate Pairs)",
        solving_strategy="Factor sums of squares and higher-degree polynomials into linear complex conjugate factors.",
        disjointness_rule="Requires complex imaginary unit i (factoring over C).",
        c_core=14.0,
        c_num_range=(0.5, 9.0),
        compatible_modifiers=frozenset({"mod_pull_monomial_gcf"}),
        required_skills=frozenset({"polynomials", "complex_numbers"}),
        topics=frozenset({"a2_polynomial_functions_conjugate_roots_and_factoring"}),
        source_refs=("precalculus-2e:3-6:Example_03_06_07",),
        generator_fn=_gen_poly_factor_over_complex_conjugates,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_given_factor_theorem",
        domain="factoring",
        title="Factor Completely Given One Linear Factor (Factor Theorem)",
        solving_strategy="Divide out the given linear factor via synthetic/long division, then factor residual quadratic.",
        disjointness_rule="Provides one explicit linear factor (x - c).",
        c_core=13.0,
        c_num_range=(0.5, 9.0),
        required_skills=frozenset({"polynomials", "factor_theorem"}),
        topics=frozenset({
            "a2_polynomial_functions_rational_zero_root_theorem",
            "a2_polynomial_functions_factoring_all_techniques",
        }),
        source_refs=("precalculus-2e:3-6:Example_03_06_02",),
        generator_fn=_gen_poly_factor_given_factor_theorem,
    ),
    QuestionArchetype(
        archetype_id="poly_factor_rational_zero_synthetic",
        domain="factoring",
        title="Factor Degree >= 3 via Rational Zero Theorem & Synthetic Division",
        solving_strategy="Test rational candidates ±p/q, deflate with synthetic division, and factor completely.",
        disjointness_rule="Degree 3-4 polynomial explicitly non-groupable by 2+2.",
        c_core=16.5,
        c_num_range=(0.5, 9.5),
        required_skills=frozenset({"polynomials", "rational_zero_theorem"}),
        topics=frozenset({
            "a2_polynomial_functions_rational_zero_root_theorem",
            "a2_polynomial_functions_solving_polynomial_equations",
        }),
        source_refs=("precalculus-2e:3-6:Example_03_06_03", "precalculus-2e:3-6:Example_03_06_05"),
        generator_fn=_gen_poly_factor_rational_zero_synthetic,
    ),
    QuestionArchetype(
        archetype_id="expr_factor_fractional_negative_exponents",
        domain="factoring",
        title="Factor Expressions with Fractional or Negative Exponents",
        solving_strategy="Extract the lowest negative/fractional power of a shared binomial base and simplify.",
        disjointness_rule="Contains negative or rational exponents (Precalc/Calc algebra skill).",
        c_core=17.0,
        c_num_range=(0.5, 10.0),
        required_skills=frozenset({"polynomials", "fractional_exponents"}),
        topics=frozenset({"pc_factoring_fractional_exponents"}),
        source_refs=("college-algebra-2e:1-5:Example_01_05_08",),
        generator_fn=_gen_expr_factor_fractional_negative_exponents,
    ),
    # --- Tier E: Equations & Word Problems ---
    QuestionArchetype(
        archetype_id="eq_zero_product_already_factored",
        domain="factoring",
        title="Zero Product Property (Already Factored)",
        solving_strategy="Set each linear or monomial factor equal to zero and solve.",
        disjointness_rule="Equation is already given in factored product = 0 form.",
        c_core=4.5,
        c_num_range=(0.5, 6.5),
        required_skills=frozenset({"polynomials", "quadratics", "zero_product"}),
        topics=frozenset({
            "quadratic_factoring_equations",
            "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        }),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168341961578", "intermediate-algebra-2e:6-5:fs-id1167836619617"),
        generator_fn=_gen_eq_zero_product_already_factored,
    ),
    QuestionArchetype(
        archetype_id="eq_solve_quadratic_by_factoring",
        domain="factoring",
        title="Solve Quadratic Equation by Factoring",
        solving_strategy="Rearrange to standard form if needed, factor quadratic, and apply Zero Product Property.",
        disjointness_rule="Degree-2 equation requiring factoring before Zero Product Property.",
        c_core=9.5,
        c_num_range=(0.5, 8.5),
        compatible_modifiers=frozenset({
            "mod_pull_monomial_gcf",
            "mod_negative_leading_coeff",
            "mod_nonstandard_equation_lhs_rhs",
        }),
        required_skills=frozenset({"polynomials", "quadratics", "zero_product"}),
        topics=frozenset({
            "quadratic_factoring_equations",
            "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        }),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168345251303", "intermediate-algebra-2e:6-5:fs-id1167836625705"),
        generator_fn=_gen_eq_solve_quadratic_by_factoring,
    ),
    QuestionArchetype(
        archetype_id="eq_solve_higher_degree_by_factoring",
        domain="factoring",
        title="Solve Higher-Degree Polynomial Equation by Factoring",
        solving_strategy="Factor degree 3-4 polynomial via GCF, grouping, or quadratic form and solve all roots.",
        disjointness_rule="Degree >= 3 polynomial equation.",
        c_core=14.5,
        c_num_range=(0.5, 9.5),
        compatible_modifiers=frozenset({"mod_nonstandard_equation_lhs_rhs"}),
        required_skills=frozenset({"polynomials", "higher_degree_equations", "zero_product"}),
        topics=frozenset({"a2_polynomial_functions_solving_polynomial_equations"}),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168345633340", "intermediate-algebra-2e:6-5:fs-id1167829644842"),
        generator_fn=_gen_eq_solve_higher_degree_by_factoring,
    ),
    QuestionArchetype(
        archetype_id="eq_factoring_word_problem",
        domain="factoring",
        title="Modeling Word Problems Solved by Factoring",
        solving_strategy="Translate context into quadratic equation, solve by factoring, and keep valid physical root.",
        disjointness_rule="Contextual modeling (consecutive integers, area, Pythagorean, projectile).",
        c_core=14.0,
        c_num_range=(0.5, 8.5),
        required_skills=frozenset({"polynomials", "quadratics", "zero_product", "word_problem"}),
        topics=frozenset({
            "quadratic_factoring_equations",
            "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        }),
        source_refs=("elementary-algebra-2e:7-6:fs-id1168345374678", "intermediate-algebra-2e:6-5:fs-id1167833022018"),
        generator_fn=_gen_eq_factoring_word_problem,
    ),
)


# TopicViews: broad topics use d_scale=1.0 directly; narrow single-skill leaves
# linearly stretch their natural CourseLens band onto the 0..25 worksheet slider
# while strictly preserving course max_c_num and forbidden_skills.
FACTORING_TOPIC_VIEWS: tuple[TopicView, ...] = (
    # Grade 6 & Pre-Algebra
    TopicView("pa_divisibility", "pre_algebra", d_scale=2.2, d_shift=-6.0),
    TopicView("g6_factoring", "grade_6", d_scale=1.9, d_shift=-6.0),
    TopicView("pa_factoring", "pre_algebra", d_scale=2.1, d_shift=-5.5),
    TopicView("g6_greatest_common_factor", "grade_6", d_scale=2.4, d_shift=-14.5),
    TopicView("pa_greatest_common_factor", "pre_algebra", d_scale=2.5, d_shift=-12.5),
    TopicView("g6_least_common_multiple", "grade_6", d_scale=2.4, d_shift=-16.5),
    TopicView("g6_gcf_and_lcm_word_problems", "grade_6", d_scale=2.4, d_shift=-22.0),
    # Algebra 1
    TopicView("polynomial_factoring_common_factor", "algebra_1", d_scale=1.8, d_shift=-7.0),
    TopicView("polynomial_factoring_grouping", "algebra_1", d_scale=1.35, d_shift=-9.0),
    TopicView("quadratic_factoring", "algebra_1", d_scale=1.25, d_shift=-8.0),
    TopicView("polynomial_factoring_special_cases", "algebra_1", d_scale=1.35, d_shift=-10.0),
    TopicView("polynomial_factoring_general_strategy", "algebra_1", d_scale=1.0, d_shift=-3.0),
    TopicView("quadratic_factoring_equations", "algebra_1", d_scale=1.05, d_shift=-5.0),
    # Algebra 2
    TopicView(
        "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
        "algebra_2",
        d_scale=1.15,
        d_shift=-4.0,
    ),
    TopicView(
        "a2_quadratic_functions_and_inequalities_factoring_special_case_quadratic_expressions",
        "algebra_2",
        d_scale=1.3,
        d_shift=-5.5,
    ),
    TopicView(
        "a2_quadratic_functions_and_inequalities_solving_equations_by_factoring",
        "algebra_2",
        d_scale=1.15,
        d_shift=-2.5,
    ),
    TopicView(
        "a2_polynomial_functions_factoring_by_grouping",
        "algebra_2",
        d_scale=1.15,
        d_shift=-3.5,
    ),
    TopicView(
        "a2_polynomial_functions_factoring_sum_difference_of_cubes",
        "algebra_2",
        d_scale=1.45,
        d_shift=-13.5,
    ),
    TopicView(
        "a2_polynomial_functions_factoring_quadratic_form",
        "algebra_2",
        d_scale=1.55,
        d_shift=-17.0,
    ),
    TopicView(
        "a2_polynomial_functions_factoring_all_techniques",
        "algebra_2",
        d_scale=1.0,
        d_shift=-1.5,
    ),
    TopicView(
        "a2_polynomial_functions_conjugate_roots_and_factoring",
        "algebra_2",
        d_scale=2.2,
        d_shift=-26.0,
    ),
    TopicView(
        "a2_polynomial_functions_rational_zero_root_theorem",
        "algebra_2",
        d_scale=1.85,
        d_shift=-19.5,
    ),
    TopicView(
        "a2_polynomial_functions_solving_polynomial_equations",
        "algebra_2",
        d_scale=1.75,
        d_shift=-21.5,
    ),
    # Precalculus
    TopicView(
        "pc_factoring_fractional_exponents",
        "precalculus",
        d_scale=2.9,
        d_shift=-31.5,
    ),
)


def register_factoring_archetypes(registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY) -> None:
    """Register all Factoring modifiers, 24 core archetypes, and 24 topic views."""
    for mod in FACTORING_MODIFIERS:
        registry.register_modifier(mod)
    for arch in FACTORING_ARCHETYPES:
        registry.register_archetype(arch)
    for view in FACTORING_TOPIC_VIEWS:
        registry.register_topic_view(view)
