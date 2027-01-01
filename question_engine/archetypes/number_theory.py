"""Domain #2 (Grade 6 -> Pre-Algebra): **Number Theory** on the Challenge-Graph v2 toolkit.

Homes the 5 integer number-theory archetypes extracted from Factoring (divisibility,
prime factorization, GCF, LCM, and GCF/LCM word problems) using shared helpers from
``formatting.py``, ``primitives.py``, and ``verifiers.py`` — zero duplicated boilerplate.
"""

from __future__ import annotations

from collections.abc import Mapping
import math
import random
from typing import Any

import sympy as sp

from .formatting import (
    clamp_intensity,
    fmt_english_list,
    fmt_prime_factorization,
    wrap_text_prompt,
)
from .primitives import (
    MOD_THREE_OPERANDS,
    TRAP_GCF_VS_LCM_CONFUSION,
    TRAP_PAIRWISE_PRODUCT_FOR_LCM,
    TRAP_PSEUDO_PRIME_ODD_COMPOSITE,
    NodeSpec,
    op_divisibility_scan,
    op_int_gcd,
    op_int_lcm,
    op_prime_factor_tree,
    start_trace,
)
from .schema import (
    GLOBAL_ARCHETYPE_REGISTRY,
    ArchetypeRegistry,
    CrossTopicShiftPair,
    DomainPack,
    ModifierDef,
    QuestionArchetype,
    QuestionInstance,
    TopicSpec,
)
from .verifiers import (
    verify_divisibility_and_factors,
    verify_gcf_lcm_word_problem,
    verify_int_gcf,
    verify_int_lcm,
    verify_prime_factorization,
)

_GCF_WP_CTX: tuple[tuple[str, str], ...] = (
    ("snack_packs", "A teacher has {a} apples and {b} granola bars to pack into identical snack bags with none left over. What is the greatest number of snack bags that can be made?"),
    ("gift_baskets", "A florist has {a} roses and {b} tulips to arrange into identical bouquets with no flowers left over. What is the greatest number of identical bouquets she can make?"),
    ("tile_grid", "A patio measuring {a} feet by {b} feet is tiled using the largest possible identical square tiles with no cutting. What is the side length, in feet, of each square tile?"),
    ("band_rows", "A marching band has {a} brass players and {b} woodwind players. Each row must have the same number of players and contain only one section. What is the greatest number of players per row?"),
    ("craft_kits", "An art club has {a} markers and {b} glue sticks to split evenly into identical supply kits with nothing left over. What is the greatest number of kits that can be assembled?"),
    ("garden_beds", "A landscaper has {a} lavender plants and {b} rosemary plants to plant in identical rows with one type per row. What is the greatest number of plants in each row?"),
)

_LCM_WP_CTX: tuple[tuple[str, str], ...] = (
    ("bus_routes", "Bus A stops at Central Station every {a} minutes and Bus B stops there every {b} minutes. Both buses are at Central Station now. In how many minutes will both buses next arrive together?"),
    ("beacons", "Two lighthouse beacons flash together at midnight. One flashes every {a} seconds and the other flashes every {b} seconds. After how many seconds will they next flash together?"),
    ("hotdogs_buns", "Hot dogs are sold in packs of {a} and buns are sold in packs of {b}. What is the smallest equal number of hot dogs and buns you can buy with no leftovers?"),
    ("runners_track", "Two runners start together on a circular track. One completes a lap every {a} minutes and the other every {b} minutes. In how many minutes will both cross the starting line together again?"),
    ("maintenance", "A machine needs an oil check every {a} days and a filter replacement every {b} days. Both were completed today. In how many days will both tasks next fall on the same day?"),
    ("gears", "Two meshing gears have {a} teeth and {b} teeth. Two marked teeth touch right now. After how many teeth pass the contact point will the same two marked teeth touch again?"),
)


def _gen_num_divisibility_and_factor_pairs(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        mode = rng.choice(["factor_pairs", "prime_or_composite"])
    elif frac < 0.72:
        mode = rng.choice(["factor_pairs", "prime_or_composite", "divisibility_tests"])
    else:
        mode = rng.choice(["prime_or_composite", "divisibility_tests"])

    traps: list[NodeSpec] = []
    if mode == "factor_pairs":
        if frac < 0.35:
            pool = [12, 16, 18, 20, 24, 28, 30, 32]
        elif frac < 0.72:
            pool = [36, 40, 42, 45, 48, 54, 56, 60, 64]
        else:
            pool = [72, 84, 90, 96, 108, 120, 144, 168]
        n = rng.choice(pool)
        divs = sp.divisors(n)
        ans = ", ".join(str(d) for d in divs)
        s = f"List all positive factors of {n}."
        builder.add_step(
            concepts=[("concept:factor_pairs", "divisibility", 2.0, 2)],
            operations=[op_divisibility_scan(n, max(2, math.isqrt(n)))],
        )
        p_tex, p_txt = wrap_text_prompt(s)
        return QuestionInstance(
            archetype_id="num_divisibility_and_factor_pairs",
            prompt_latex=p_tex,
            prompt_text=p_txt,
            answer_latex=ans,
            graph=builder.build(),
            modifiers=tuple(sorted(modifiers)),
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
        if (not is_p) and n % 2 != 0 and n % 3 != 0 and n % 5 != 0:
            traps.append(TRAP_PSEUDO_PRIME_ODD_COMPOSITE)
        ans = r"\text{Prime}" if is_p else r"\text{Composite}"
        s = f"Classify {n} as prime or composite."
        builder.add_step(
            concepts=[("concept:prime_composite_classification", "divisibility", 2.1, 2)],
            traps=traps,
            operations=[op_divisibility_scan(n, max(3, math.isqrt(n)))],
        )
        p_tex, p_txt = wrap_text_prompt(s)
        return QuestionInstance(
            archetype_id="num_divisibility_and_factor_pairs",
            prompt_latex=p_tex,
            prompt_text=p_txt,
            answer_latex=ans,
            graph=builder.build(),
            modifiers=tuple(sorted(modifiers)),
            knobs={"mode": mode, "n": n, "is_prime": is_p},
            sub_form="prime_or_composite",
            context_id=f"classify_{n}",
        )

    tests = [2, 3, 5, 10] if frac < 0.5 else [2, 3, 5, 6, 9, 10]
    lo_n, hi_n = (120, 990) if frac < 0.5 else (1050, 9990)
    n = rng.randint(lo_n, hi_n)
    hits = [d for d in tests if n % d == 0]
    if not hits:
        n += rng.choice([2, 3, 5]) - (n % 2)
        hits = [d for d in tests if n % d == 0]
    ans = ", ".join(str(d) for d in hits) if hits else r"\text{None}"
    s = f"Which of {fmt_english_list(tests)} divide {n} evenly?"
    builder.add_step(
        concepts=[("concept:divisibility_rules", "divisibility", 2.2, 2)],
        operations=[op_divisibility_scan(n, len(tests))],
    )
    p_tex, p_txt = wrap_text_prompt(s)
    return QuestionInstance(
        archetype_id="num_divisibility_and_factor_pairs",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=ans,
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"mode": mode, "n": n, "tests": tests},
        sub_form="divisibility_tests",
        context_id=f"div_{n}",
    )


def _gen_num_prime_factorization(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)

    if frac < 0.35:
        primes, k, cap = [2, 3, 5], rng.randint(2, 3), 90
    elif frac < 0.7:
        primes, k, cap = [2, 3, 5, 7], rng.randint(3, 5), 360
    else:
        primes, k, cap = [2, 3, 5, 7, 11, 13], rng.randint(4, 6), 2400

    n = 1
    for _ in range(k):
        p = rng.choice(primes)
        if n * p <= cap:
            n *= p
    if sp.isprime(n) or n < 12:
        n *= rng.choice([2, 3])
    pf = dict(sp.factorint(n))
    max_p = max(pf, default=2)
    traps: list[NodeSpec] = []
    if max_p >= 7 and all(p not in (2, 3, 5) for p in pf):
        traps.append(TRAP_PSEUDO_PRIME_ODD_COMPOSITE)

    builder.add_step(
        concepts=[("concept:prime_factorization", "prime_factorization", 2.5, 2)],
        traps=traps,
        operations=[op_prime_factor_tree(n, pf)],
    )
    p_tex, p_txt = wrap_text_prompt(f"Write the prime factorization of {n} using exponents.")
    return QuestionInstance(
        archetype_id="num_prime_factorization",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=fmt_prime_factorization(pf),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"n": n, "total_prime_factors": sum(pf.values()), "max_prime": max_p},
        sub_form="prime_factorization",
        context_id=f"pf_{n}",
    )


def _gen_num_gcf_integers(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)
    three = ("mod_three_operands" in modifiers)

    if frac < 0.35:
        g = rng.choice([2, 3, 4, 6])
        mult_hi = 5
    elif frac < 0.7:
        g = rng.choice([6, 8, 9, 12, 14, 15, 18])
        mult_hi = 8
    else:
        g = rng.choice([12, 15, 16, 18, 21, 24, 28, 36])
        mult_hi = 11

    count = 3 if three else 2
    while True:
        ms = rng.sample(range(2, mult_hi + 1), count)
        if math.gcd(*ms) == 1:
            break
    nums = [g * m for m in ms]
    rng.shuffle(nums)
    ans = math.gcd(*nums)

    builder.add_step(
        concepts=[("concept:int_gcf", "gcf_lcm", 2.8, 2)],
        operations=[op_int_gcd(nums, ans)],
    )
    p_tex, p_txt = wrap_text_prompt(
        f"Find the greatest common factor (GCF) of {fmt_english_list(nums)}."
    )
    return QuestionInstance(
        archetype_id="num_gcf_integers",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=str(ans),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"nums": nums, "count": count, "gcf": ans},
        sub_form="gcf_3" if three else "gcf_2",
        context_id=f"gcf_{count}",
    )


def _gen_num_lcm_integers(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)
    three = ("mod_three_operands" in modifiers)

    if frac < 0.35:
        pool, cap_hi = list(range(4, 13)), 90
    elif frac < 0.7:
        pool, cap_hi = list(range(8, 24)), 360
    else:
        pool, cap_hi = list(range(12, 42)), 1600

    count = 3 if three else 2
    nums = [6, 8] if not three else [6, 8, 12]
    lcm_val = math.lcm(*nums)
    for _ in range(40):
        cand = rng.sample(pool, count)
        cl = math.lcm(*cand)
        if cl > max(cand) and cl <= cap_hi:
            nums, lcm_val = cand, cl
            break

    traps: list[NodeSpec] = []
    pairwise_prod = math.prod(nums)
    if lcm_val < pairwise_prod:
        traps.append(TRAP_PAIRWISE_PRODUCT_FOR_LCM)

    builder.add_step(
        concepts=[("concept:int_lcm", "gcf_lcm", 3.2, 2)],
        traps=traps,
        operations=[op_int_lcm(nums, lcm_val)],
    )
    p_tex, p_txt = wrap_text_prompt(
        f"Find the least common multiple (LCM) of {fmt_english_list(nums)}."
    )
    return QuestionInstance(
        archetype_id="num_lcm_integers",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=str(lcm_val),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"nums": nums, "count": count, "lcm": lcm_val},
        sub_form="lcm_3" if three else "lcm_2",
        context_id=f"lcm_{count}",
    )


def _gen_num_gcf_lcm_word_problem(
    arith_intensity: float,
    modifiers: frozenset[str],
    rng: random.Random,
    settings: Mapping[str, Any],
) -> QuestionInstance:
    frac = clamp_intensity(arith_intensity)
    builder, _ = start_trace(settings, cue_intro_stage=2)
    three = ("mod_three_operands" in modifiers)
    kind = rng.choice(["gcf", "lcm"])

    if three:
        if kind == "gcf":
            g = rng.choice([4, 6, 8] if frac < 0.5 else [10, 12, 14, 15, 18])
            while True:
                ms = rng.sample(range(2, 7 if frac < 0.5 else 10), 3)
                if math.gcd(*ms) == 1:
                    break
            a, b, c = g * ms[0], g * ms[1], g * ms[2]
            ans = math.gcd(a, b, c)
            s = rng.choice([
                f"A pantry has {a} apples, {b} oranges, and {c} granola bars to pack into identical care kits with none left over. What is the greatest number of kits that can be made?",
                f"A florist has {a} roses, {b} lilies, and {c} tulips to arrange into identical centerpieces with no flowers left over. What is the greatest number of centerpieces possible?",
                f"An art teacher has {a} pencils, {b} markers, and {c} erasers to divide evenly into identical supply boxes with nothing left over. What is the greatest number of boxes possible?",
            ])
            nums = [a, b, c]
            ctx_id = "wp_gcf_3"
        else:
            pool = list(range(4, 14) if frac < 0.5 else range(8, 22))
            nums = [6, 8, 10]
            ans = 120
            for _ in range(50):
                cand = rng.sample(pool, 3)
                cl = math.lcm(*cand)
                if cl > max(cand) and 48 <= cl <= (240 if frac < 0.5 else 900):
                    nums, ans = cand, cl
                    break
            a, b, c = nums
            s = rng.choice([
                f"Three shuttle buses leave a terminal together now. Bus A returns every {a} minutes, Bus B every {b} minutes, and Bus C every {c} minutes. In how many minutes will all three next meet at the terminal?",
                f"Three warning beacons flash together at noon. They flash every {a} seconds, every {b} seconds, and every {c} seconds. After how many seconds will all three next flash together?",
                f"Three runners start together on a track with lap times of {a} minutes, {b} minutes, and {c} minutes. After how many minutes will all three next cross the start line together?",
            ])
            ctx_id = "wp_lcm_3"
    elif kind == "gcf":
        ctx_id, tmpl = rng.choice(_GCF_WP_CTX)
        if frac < 0.35:
            g, m_hi = rng.choice([2, 3, 4, 5]), 5
        elif frac < 0.7:
            g, m_hi = rng.choice([6, 8, 9, 10]), 7
        else:
            g, m_hi = rng.choice([12, 14, 15, 16, 18]), 9
        while True:
            m1, m2 = rng.sample(range(2, m_hi + 1), 2)
            if math.gcd(m1, m2) == 1:
                break
        a, b = g * m1, g * m2
        nums = [a, b]
        ans = math.gcd(a, b)
        s = tmpl.format(a=a, b=b)
    else:
        ctx_id, tmpl = rng.choice(_LCM_WP_CTX)
        if frac < 0.35:
            pool, cap_lo, cap_hi = list(range(3, 10)), 12, 42
        elif frac < 0.7:
            pool, cap_lo, cap_hi = list(range(8, 18)), 40, 120
        else:
            pool, cap_lo, cap_hi = list(range(12, 30)), 120, 360
        nums = [6, 8]
        ans = 24
        for _ in range(40):
            cand = rng.sample(pool, 2)
            cl = math.lcm(*cand)
            if cl > max(cand) and cap_lo <= cl <= cap_hi:
                nums, ans = cand, cl
                break
        s = tmpl.format(a=nums[0], b=nums[1])

    # Step 1: Word-problem modeling & GCF-vs-LCM selection.
    builder.add_step(
        concepts=[("concept:model_gcf_or_lcm", "word_problem", 3.0, 2)],
        traps=[TRAP_GCF_VS_LCM_CONFUSION],
        operations=[("op:parse_context_constraints", "word_problem", 0.75 + 0.25 * (len(nums) - 2), 2)],
    )
    # Step 2: Execute integer GCF or LCM computation (paper-offloaded from Step 1).
    step2_traps: list[NodeSpec] = []
    if kind == "gcf":
        builder.add_step(
            concepts=[("concept:int_gcf", "gcf_lcm", 2.2, 2)],
            operations=[op_int_gcd(nums, ans)],
        )
    else:
        if ans < math.prod(nums):
            step2_traps.append(TRAP_PAIRWISE_PRODUCT_FOR_LCM)
        builder.add_step(
            concepts=[("concept:int_lcm", "gcf_lcm", 2.4, 2)],
            traps=step2_traps,
            operations=[op_int_lcm(nums, ans)],
        )

    p_tex, p_txt = wrap_text_prompt(s)
    return QuestionInstance(
        archetype_id="num_gcf_lcm_word_problem",
        prompt_latex=p_tex,
        prompt_text=p_txt,
        answer_latex=str(ans),
        graph=builder.build(),
        modifiers=tuple(sorted(modifiers)),
        knobs={"kind": kind, "nums": nums, "ans": ans},
        sub_form=f"word_{kind}_{len(nums)}",
        context_id=ctx_id,
    )


NUMBER_THEORY_MODIFIERS: tuple[ModifierDef, ...] = (MOD_THREE_OPERANDS,)

NUMBER_THEORY_ARCHETYPES: tuple[QuestionArchetype, ...] = (
    QuestionArchetype(
        archetype_id="num_divisibility_and_factor_pairs",
        domain="number_theory",
        title="Divisibility, Prime/Composite & Factor Pairs",
        solving_strategy="Apply divisibility rules, classify prime/composite, or list all factor pairs.",
        disjointness_rule="Pure integer divisibility and factor-listing; no prime-power tree.",
        required_skills=frozenset({"number_theory", "divisibility"}),
        topics=frozenset({"pa_divisibility", "g6_factoring", "pa_factoring"}),
        source_refs=("prealgebra-2e:2-4:fs-id1842375", "prealgebra-2e:2-4:fs-id1756650"),
        generator_fn=_gen_num_divisibility_and_factor_pairs,
        verify_fn=verify_divisibility_and_factors,
        prereq_archetypes=("whole_long_division_quotient_remainder",),
    ),
    QuestionArchetype(
        archetype_id="num_prime_factorization",
        domain="number_theory",
        title="Prime Factorization (Exponents)",
        solving_strategy="Decompose a composite integer into prime powers via factor tree or ladder.",
        disjointness_rule="Composite integer >= 12 expressed as sorted prime-power product.",
        required_skills=frozenset({"number_theory", "prime_factorization"}),
        topics=frozenset({"g6_factoring", "pa_factoring"}),
        source_refs=("prealgebra-2e:2-5:fs-id1528968", "prealgebra-2e:2-5:fs-id1222143"),
        generator_fn=_gen_num_prime_factorization,
        verify_fn=verify_prime_factorization,
        prereq_archetypes=("num_divisibility_and_factor_pairs", "expr_numeric_whole_exponents"),
    ),
    QuestionArchetype(
        archetype_id="num_gcf_integers",
        domain="number_theory",
        title="Greatest Common Factor of Integers",
        solving_strategy="Find the GCF of 2 or 3 integers via prime factorization or Euclidean reduction.",
        disjointness_rule="Integer GCF only (no variable exponents).",
        compatible_modifiers=frozenset({"mod_three_operands"}),
        required_skills=frozenset({"number_theory", "gcf_lcm"}),
        topics=frozenset({"g6_greatest_common_factor", "pa_greatest_common_factor"}),
        source_refs=("prealgebra-2e:10-6:fs-id1595627", "elementary-algebra-2e:7-1:fs-id1168345255661"),
        generator_fn=_gen_num_gcf_integers,
        verify_fn=verify_int_gcf,
        prereq_archetypes=("num_prime_factorization",),
    ),
    QuestionArchetype(
        archetype_id="num_lcm_integers",
        domain="number_theory",
        title="Least Common Multiple of Integers",
        solving_strategy="Find the LCM of 2 or 3 integers using prime powers or multiple listing.",
        disjointness_rule="Integer LCM strictly greater than max input.",
        compatible_modifiers=frozenset({"mod_three_operands"}),
        required_skills=frozenset({"number_theory", "gcf_lcm"}),
        topics=frozenset({"g6_least_common_multiple", "pa_least_common_multiple"}),
        source_refs=("prealgebra-2e:2-5:fs-id1385343", "prealgebra-2e:2-5:fs-id1168927"),
        generator_fn=_gen_num_lcm_integers,
        verify_fn=verify_int_lcm,
        prereq_archetypes=("num_prime_factorization",),
        coreq_archetypes=("num_gcf_integers",),
    ),
    QuestionArchetype(
        archetype_id="num_gcf_lcm_word_problem",
        domain="number_theory",
        title="GCF & LCM Contextual Word Problems",
        solving_strategy="Model equal-kit partitioning (GCF) or synchronized cycles (LCM) from context.",
        disjointness_rule="Word-problem modeling requiring choice between GCF and LCM.",
        compatible_modifiers=frozenset({"mod_three_operands"}),
        required_skills=frozenset({"number_theory", "gcf_lcm", "word_problem"}),
        topics=frozenset({"g6_gcf_and_lcm_word_problems"}),
        source_refs=(
            "prealgebra-2e:2-5:fs-id2202169",
            "prealgebra-2e:2-5:fs-id1577444",
            "CCSS:6.NS.B.4",
        ),
        generator_fn=_gen_num_gcf_lcm_word_problem,
        verify_fn=verify_gcf_lcm_word_problem,
        prereq_archetypes=("num_gcf_integers", "num_lcm_integers"),
    ),
)

# Empirically calibrated 5-region cutoffs (c1, c2, c3, c4) via calibration.py.
NUMBER_THEORY_TOPIC_SPECS: tuple[TopicSpec, ...] = (
    TopicSpec("pa_divisibility", learner_stage=3, cutoffs=(2.77, 3.32, 4.49, 6.34)),
    TopicSpec("g6_factoring", learner_stage=2, cutoffs=(4.35, 5.47, 7.31, 9.73)),
    TopicSpec("pa_factoring", learner_stage=3, cutoffs=(2.72, 3.47, 4.61, 6.08)),
    TopicSpec("g6_greatest_common_factor", learner_stage=2, cutoffs=(4.33, 4.88, 5.08, 5.82), max_computation=2.6),
    TopicSpec("pa_greatest_common_factor", learner_stage=3, cutoffs=(3.38, 3.90, 4.08, 4.42)),
    TopicSpec("g6_least_common_multiple", learner_stage=2, cutoffs=(5.40, 8.60, 9.45, 9.98), max_computation=3.38),
    TopicSpec("pa_least_common_multiple", learner_stage=3, cutoffs=(5.25, 5.75, 6.20, 6.90)),
    TopicSpec("g6_gcf_and_lcm_word_problems", learner_stage=2, cutoffs=(10.54, 12.04, 13.01, 17.00)),
)

NUMBER_THEORY_DOMAIN_PACK = DomainPack(
    domain="number_theory",
    title="Number Theory (Divisibility, Primes, GCF & LCM)",
    modifiers=NUMBER_THEORY_MODIFIERS,
    archetypes=NUMBER_THEORY_ARCHETYPES,
    topic_specs=NUMBER_THEORY_TOPIC_SPECS,
    shift_pairs=(
        CrossTopicShiftPair(
            early_topic_id="g6_greatest_common_factor",
            late_topic_id="pa_greatest_common_factor",
            archetype_id="num_gcf_integers",
        ),
        CrossTopicShiftPair(
            early_topic_id="g6_least_common_multiple",
            late_topic_id="pa_least_common_multiple",
            archetype_id="num_lcm_integers",
        ),
    ),
    mined_sections=(
        "prealgebra-2e:2-4",
        "prealgebra-2e:2-5",
        "prealgebra-2e:10-6",
        "elementary-algebra-2e:7-1",
    ),
)


def register_number_theory_archetypes(registry: ArchetypeRegistry = GLOBAL_ARCHETYPE_REGISTRY) -> None:
    """Register the Number Theory DomainPack (1 modifier, 5 archetypes, 8 TopicSpecs)."""
    registry.register_domain_pack(NUMBER_THEORY_DOMAIN_PACK)
