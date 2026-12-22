"""Preview unified Challenge-Graph v2 archetypes & 5-region topic classification.

Usage:
  PYTHONPATH=. python3 scripts/preview_archetypes.py --types quadratic_factoring,a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions
  PYTHONPATH=. python3 scripts/preview_archetypes.py --domain factoring --audit
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import question_engine.types  # noqa: F401
from question_engine.archetypes import (
    GLOBAL_ARCHETYPE_REGISTRY,
    audit_archetype,
    audit_cross_topic_region_shift,
    audit_topic_regions,
    generate_for_topic_from_archetypes,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--types", default="", help="Comma-separated type_ids to preview.")
    parser.add_argument("--domain", default="factoring", help="Archetype domain to audit.")
    parser.add_argument("--regions", default="easy,medium,hard", help="Comma-separated active regions.")
    parser.add_argument("--count", type=int, default=3, help="Questions per region.")
    parser.add_argument("--seed", type=int, default=2026, help="Base seed.")
    parser.add_argument("--no-prime", action="store_true", help="Disable mod_prime_irreducible opt-out.")
    parser.add_argument("--audit", action="store_true", help="Run full archetype + 5-region topic harness.")
    args = parser.parse_args(argv)

    regions = [x.strip().lower() for x in args.regions.split(",") if x.strip()]

    if args.audit:
        archs = GLOBAL_ARCHETYPE_REGISTRY.all_archetypes(domain=args.domain)
        print(f"=== Auditing {len(archs)} archetypes in domain={args.domain!r} ===")
        failed = 0
        for arch in archs:
            res = audit_archetype(arch)
            status = "PASS" if res.passed else "FAIL"
            print(
                f"  [{status}] {arch.archetype_id:42s} unique={res.unique_prompts:2d}/{res.total_draws} "
                f"comp={res.low_comp_mean:.2f}->{res.high_comp_mean:.2f} "
                f"S={res.low_s_mean:.2f}->{res.high_s_mean:.2f} mods={len(res.modifiers_tested)}"
            )
            if not res.passed:
                failed += 1
                for err in res.errors[:5]:
                    print(f"       ERR: {err}")

        tids = GLOBAL_ARCHETYPE_REGISTRY.all_topics(domain=args.domain)
        print(f"\n=== Auditing {len(tids)} topics (5-region specs) in domain={args.domain!r} ===")
        for tid in tids:
            tres = audit_topic_regions(tid, draws_per_region=5)
            status = "PASS" if tres.passed else "FAIL"
            rng_str = " ".join(
                f"{r}=[{tres.region_ranges[r][0]:.2f},{tres.region_ranges[r][1]:.2f}]"
                if r in tres.region_ranges
                else f"{r}=EMPTY"
                for r in ("easy", "medium", "hard")
            )
            print(f"  [{status}] {tid:66s} (l={tres.learner_stage}) {rng_str}")
            if not tres.passed:
                failed += 1
                for err in tres.errors[:5]:
                    print(f"       ERR: {err}")

        sep = audit_cross_topic_region_shift(
            "quadratic_factoring",
            "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
            archetype_id="poly_factor_trinomial_monic",
        )
        sep_status = "PASS" if sep["passed"] else "FAIL"
        if not sep["passed"]:
            failed += 1
        print(
            f"\n=== Cross-Topic Region Shift Check [{sep_status}] ===\n"
            f"  {sep['archetype_id']}: {sep['base_prompt_latex']}\n"
            f"    early ({sep['early_topic']}): S={sep['base_s_early']:.2f} -> {sep['base_region_early']}\n"
            f"    late  ({sep['late_topic']}): S={sep['base_s_late']:.2f} -> {sep['base_region_late']}\n"
            f"    late hard samples in early: "
            + ", ".join(
                f"{item['archetype_id']}({item['s_late']:.2f}->{item['s_early']:.2f}:{item['region_early']})"
                for item in sep["late_hard_in_early"]
            )
        )
        return 1 if failed else 0

    type_ids = [t.strip() for t in args.types.split(",") if t.strip()]
    if not type_ids:
        type_ids = [
            "polynomial_factoring_common_factor",
            "quadratic_factoring",
            "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
            "polynomial_factoring_general_strategy",
            "a2_polynomial_functions_factoring_all_techniques",
            "a2_polynomial_functions_conjugate_roots_and_factoring",
            "pc_factoring_fractional_exponents",
        ]

    for tid in type_ids:
        spec = GLOBAL_ARCHETYPE_REGISTRY.get_topic_spec(tid)
        print(f"\n## `{tid}` (stage={spec.learner_stage}, B={spec.prompt_branching_factor}, cutoffs={spec.cutoffs})\n")
        print("| Region | Cutoffs | Archetype | Modifiers | S(q;l) | Standalone | (C, O, X) | Peak | Traps / Recog | Prompt | Answer |")
        print("|---|---|---|---|---:|---:|---|---:|---|---|---|")
        for r_idx, reg in enumerate(regions):
            qs = generate_for_topic_from_archetypes(
                tid,
                {
                    "region": reg,
                    "count": args.count,
                    "seed": args.seed + r_idx * 41,
                    "include_answer_key": True,
                    "allow_prime_irreducible": not args.no_prime,
                },
            )
            for q in qs:
                m = q.metadata or {}
                mods = ", ".join(m.get("modifiers") or []) or "—"
                traps_recog = ", ".join(
                    list(m.get("active_traps") or []) + list(m.get("active_recognitions") or [])
                ) or "—"
                cox = f"({m.get('concept_subscore')}, {m.get('computation_subscore')}, {m.get('cross_coupling_subscore')})"
                print(
                    f"| {reg} | `{m.get('topic_cutoffs')}` | `{m.get('archetype_id')}` | {mods} | "
                    f"{m.get('s_difficulty')} | {m.get('s_standalone')} | `{cox}` | "
                    f"{m.get('peak_step_load')} | {traps_recog} | ${q.prompt_latex}$ | ${q.answer_latex}$ |"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
