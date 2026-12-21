"""Preview Question-as-Unit archetypes & Course-Lens scaling across topics.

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
    audit_course_lens_separation,
    audit_topic_coverage,
    generate_for_topic_from_archetypes,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--types", default="", help="Comma-separated type_ids to preview.")
    parser.add_argument("--domain", default="factoring", help="Archetype domain to audit.")
    parser.add_argument("--difficulties", default="0,5,10,15,20,25", help="Comma-separated D ladder.")
    parser.add_argument("--count", type=int, default=3, help="Questions per D.")
    parser.add_argument("--seed", type=int, default=2026, help="Base seed.")
    parser.add_argument("--no-prime", action="store_true", help="Disable mod_prime_irreducible opt-out.")
    parser.add_argument("--audit", action="store_true", help="Run full archetype + topic coverage harness.")
    args = parser.parse_args(argv)

    d_vals = [int(x.strip()) for x in args.difficulties.split(",") if x.strip()]

    if args.audit:
        archs = GLOBAL_ARCHETYPE_REGISTRY.all_archetypes(domain=args.domain)
        print(f"=== Auditing {len(archs)} archetypes in domain={args.domain!r} ===")
        failed = 0
        for arch in archs:
            res = audit_archetype(arch)
            status = "PASS" if res.passed else "FAIL"
            print(
                f"  [{status}] {arch.archetype_id:42s} unique={res.unique_prompts:2d}/{res.total_draws} "
                f"c_num={res.low_c_num_mean:.2f}->{res.high_c_num_mean:.2f} mods={len(res.modifiers_tested)}"
            )
            if not res.passed:
                failed += 1
                for err in res.errors[:5]:
                    print(f"       ERR: {err}")

        tids = GLOBAL_ARCHETYPE_REGISTRY.all_topics(domain=args.domain)
        print(f"\n=== Auditing {len(tids)} topics in domain={args.domain!r} ===")
        for tid in tids:
            tres = audit_topic_coverage(tid, d_ladder=d_vals)
            status = "PASS" if tres.passed else "FAIL"
            ladder_str = " ".join(f"D{k}={v:.1f}" for k, v in sorted(tres.d_ladder_means.items()))
            print(f"  [{status}] {tid:58s} ({tres.course_lens:11s}) {ladder_str}")
            if not tres.passed:
                failed += 1
                for err in tres.errors[:5]:
                    print(f"       ERR: {err}")

        sep = audit_course_lens_separation(
            "algebra_1", "algebra_2", archetype_id="poly_factor_trinomial_monic", c_num=2.0
        )
        print(
            f"\n=== Course-Lens Separation Check ===\n"
            f"  {sep['archetype_id']}: {sep['prompt_latex']} | "
            f"{sep['early_lens']}={sep['early_d']} vs {sep['late_lens']}={sep['late_d']} (delta=+{sep['delta']})"
        )
        return 1 if failed else 0

    type_ids = [t.strip() for t in args.types.split(",") if t.strip()]
    if not type_ids:
        type_ids = [
            "quadratic_factoring",
            "a2_quadratic_functions_and_inequalities_factoring_quadratic_expressions",
            "polynomial_factoring_general_strategy",
            "a2_polynomial_functions_factoring_all_techniques",
        ]

    for tid in type_ids:
        print(f"\n## `{tid}`\n")
        print("| D | Archetype | Modifiers | Intrinsic `(core, num, extra)` | Course D | Topic D | Prompt | Answer |")
        print("|---:|---|---|---|---:|---:|---|---|")
        for d in d_vals:
            qs = generate_for_topic_from_archetypes(
                tid,
                {
                    "difficulty": d,
                    "count": args.count,
                    "seed": args.seed + d * 17,
                    "include_answer_key": True,
                    "allow_prime_irreducible": not args.no_prime,
                },
            )
            for q in qs:
                m = q.metadata or {}
                iv = m.get("intrinsic_difficulty") or {}
                mods = ", ".join(m.get("modifiers") or []) or "—"
                ivec = f"({iv.get('c_core')}, {iv.get('c_num')}, {iv.get('c_extra')})"
                print(
                    f"| {d} | `{m.get('archetype_id')}` | {mods} | `{ivec}` | "
                    f"{m.get('course_projected_d')} | {m.get('topic_projected_d')} | "
                    f"${q.prompt_latex}$ | ${q.answer_latex}$ |"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
