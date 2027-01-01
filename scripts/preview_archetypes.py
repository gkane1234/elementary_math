"""Unified Challenge-Graph v2 CLI: audit, calibrate, markdown PR reports, and 615-topic roadmap.

Usage:
  PYTHONPATH=. python3 scripts/preview_archetypes.py --domain all --audit
  PYTHONPATH=. python3 scripts/preview_archetypes.py --domain number_theory --calibrate
  PYTHONPATH=. python3 scripts/preview_archetypes.py --domain factoring --markdown-report --out /tmp/report.md
  PYTHONPATH=. python3 scripts/preview_archetypes.py --catalog --domain all --out ARCHETYPE_CATALOG.md
  PYTHONPATH=. python3 scripts/preview_archetypes.py --sync-sources
  PYTHONPATH=. python3 scripts/preview_archetypes.py --roadmap
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import question_engine.types  # noqa: F401
from question_engine.api.handler import QUESTION_TYPES
from question_engine.archetypes import (
    ARCHETYPE_GRAPH_PATH,
    GLOBAL_ARCHETYPE_REGISTRY,
    SOURCE_EXEMPLARS_PATH,
    audit_blueprint_dag,
    audit_domain,
    build_archetype_inventory,
    generate_for_topic_from_archetypes,
    profile_topic,
    recommend_topic_cutoffs,
    render_domain_inventory_markdown,
    render_master_archetype_catalog_markdown,
    summarize_migration_roadmap,
    write_archetype_graph_json,
)
from scripts.ci_pr_samples import render_latex_for_gfm

_BOOK_SHORT_TITLES: dict[str, str] = {
    "prealgebra-2e": "OpenStax Prealgebra 2e",
    "elementary-algebra-2e": "OpenStax Elem. Algebra 2e",
    "intermediate-algebra-2e": "OpenStax Int. Algebra 2e",
    "college-algebra-2e": "OpenStax College Algebra 2e",
    "precalculus-2e": "OpenStax Precalculus 2e",
}

_KIND_LABELS: dict[str, str] = {
    "example": "Example",
    "checkpoint": "Try It",
    "section_exercise": "Exercise",
    "other_exercise": "Exercise",
}

_CURATED_STANDARD_EXEMPLARS: dict[str, dict[str, str]] = {
    "CCSS:6.NS.B.4": {
        "citation": "CCSS 6.NS.B.4 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/B/4/",
        "prompt_markdown": (
            "Find the greatest common factor of two whole numbers less than or equal to 100 "
            "and the least common multiple of two whole numbers less than or equal to 12 "
            "(equal-kit partitioning & synchronized-cycle word problems)."
        ),
    },
    "CCSS:8.EE.A.4": {
        "citation": "CCSS 8.EE.A.4 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/8/EE/A/4/",
        "prompt_markdown": (
            "Perform operations with numbers expressed in scientific notation, including "
            "problems where both decimal and scientific notation are used "
            "(e.g., $(3.2 \\times 10^{5}) + (4.5 \\times 10^{4})$)."
        ),
    },
    "CCSS:6.NS.A.1": {
        "citation": "CCSS 6.NS.A.1 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/A/1/",
        "prompt_markdown": (
            "Interpret and compute quotients of fractions, and solve word problems involving "
            "division of fractions by fractions (e.g., using visual fraction models and equations "
            "to find how much is in each group or what fraction one quantity is of another)."
        ),
    },
    "CCSS:6.NS.B.3": {
        "citation": "CCSS 6.NS.B.3 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/B/3/",
        "prompt_markdown": (
            "Fluently add, subtract, multiply, and divide multi-digit decimals using the standard "
            "algorithm for each operation, relating place-value charts, area models, and power-of-10 "
            "equivalent fractions."
        ),
    },
    "CCSS:6.G.A.1": {
        "citation": "CCSS 6.G.A.1 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/G/A/1/",
        "prompt_markdown": (
            "Find the area of right triangles, other triangles, special quadrilaterals, and polygons "
            "by composing into rectangles or decomposing into triangles and other shapes with "
            "fractional side lengths."
        ),
    },
    "CCSS:6.G.A.2": {
        "citation": "CCSS 6.G.A.2 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/G/A/2/",
        "prompt_markdown": (
            "Find the volume of a right rectangular prism with fractional edge lengths by packing it "
            "with unit cubes of the appropriate unit fraction edge lengths, and show that the volume "
            "is the same as multiplying the edge lengths $V = l w h$."
        ),
    },
    "CCSS:6.RP.A.3c": {
        "citation": "CCSS 6.RP.A.3c (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/RP/A/3/",
        "prompt_markdown": (
            "Find a percent of a quantity as a rate per $100$ (e.g., $30\\%$ of a quantity means "
            "$\\frac{30}{100}$ times the quantity); solve problems involving finding the whole, "
            "given a part and the percent, using $10 \\times 10$ grids, percent bars, and equivalent "
            "fractions."
        ),
    },
    "CCSS:6.RP.A.1": {
        "citation": "CCSS 6.RP.A.1 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/RP/A/1/",
        "prompt_markdown": (
            "Understand the concept of a ratio and use ratio language ($a : b$, $a$ to $b$, "
            "$\\frac{a}{b}$) to describe part-to-part and part-to-whole relationships between two "
            "quantities, including tape diagrams."
        ),
    },
    "CCSS:6.RP.A.2": {
        "citation": "CCSS 6.RP.A.2 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/RP/A/2/",
        "prompt_markdown": (
            "Understand the concept of a unit rate $\\frac{a}{b}$ associated with a ratio $a : b$ "
            "with $b \\neq 0$, and use rate language in the context of a ratio relationship."
        ),
    },
    "CCSS:6.RP.A.3a": {
        "citation": "CCSS 6.RP.A.3a (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/RP/A/3/",
        "prompt_markdown": (
            "Make tables of equivalent ratios relating quantities with whole-number measurements, "
            "find missing values in the tables, use double number line diagrams, and compare ratios."
        ),
    },
    "CCSS:6.RP.A.3b": {
        "citation": "CCSS 6.RP.A.3b (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/RP/A/3/",
        "prompt_markdown": (
            "Solve unit rate problems including those involving unit pricing and constant speed, "
            "and represent constant-rate proportional relationships with equations of the form $y = k x$."
        ),
    },
    "CCSS:6.RP.A.3d": {
        "citation": "CCSS 6.RP.A.3d (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/RP/A/3/",
        "prompt_markdown": (
            "Use ratio reasoning to convert measurement units; manipulate and transform units "
            "appropriately when multiplying or dividing quantities."
        ),
    },
    "CCSS:6.NS.B.2": {
        "citation": "CCSS 6.NS.B.2 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/B/2/",
        "prompt_markdown": (
            "Fluently divide multi-digit numbers using the standard algorithm, expressing "
            "quotients with whole-number remainders when division is not exact."
        ),
    },
    "CCSS:6.NS.C.5": {
        "citation": "CCSS 6.NS.C.5 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/C/5/",
        "prompt_markdown": (
            "Understand that positive and negative numbers describe quantities having opposite "
            "directions or values (e.g., temperature, elevation, credits/debits), using signed "
            "numbers to represent quantities in real-world contexts and explaining the meaning of $0$."
        ),
    },
    "CCSS:6.NS.C.6a": {
        "citation": "CCSS 6.NS.C.6a (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/C/6/",
        "prompt_markdown": (
            "Recognize opposite signs of numbers as indicating locations on opposite sides of $0$ "
            "on the number line; recognize that the opposite of the opposite of a number is the "
            "number itself, e.g., $-(-3) = 3$."
        ),
    },
    "CCSS:6.NS.C.6c": {
        "citation": "CCSS 6.NS.C.6c (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/C/6/",
        "prompt_markdown": (
            "Find and position integers and other rational numbers on a horizontal or vertical "
            "number line diagram, including negative fractions and decimals between consecutive integers."
        ),
    },
    "CCSS:6.NS.C.7a": {
        "citation": "CCSS 6.NS.C.7a (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/C/7/",
        "prompt_markdown": (
            "Interpret statements of inequality as statements about the relative position of two "
            "numbers on a number line diagram (e.g., $-3 > -7$ means $-3$ is located to the right of $-7$)."
        ),
    },
    "CCSS:6.NS.C.7b": {
        "citation": "CCSS 6.NS.C.7b (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/C/7/",
        "prompt_markdown": (
            "Write, interpret, and explain statements of order for rational numbers in real-world "
            "and mathematical contexts, ordering signed integers, fractions, and decimals."
        ),
    },
    "CCSS:6.NS.C.7c": {
        "citation": "CCSS 6.NS.C.7c (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/C/7/",
        "prompt_markdown": (
            "Understand the absolute value of a rational number as its distance from $0$ on the "
            "number line; interpret absolute value as magnitude for a positive or negative quantity."
        ),
    },
    "CCSS:6.NS.C.7d": {
        "citation": "CCSS 6.NS.C.7d (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/NS/C/7/",
        "prompt_markdown": (
            "Distinguish comparisons of absolute value from statements about order "
            "(e.g., compare $-|-5|$ and $-(-5)$, or order signed numbers mixed with absolute values)."
        ),
    },
    "CCSS:6.EE.A.1": {
        "citation": "CCSS 6.EE.A.1 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/EE/A/1/",
        "prompt_markdown": (
            "Write and evaluate numerical expressions involving whole-number exponents "
            "(e.g., $2^{4}$, $3^{2} + 5^{3}$, and multi-power numeric expressions)."
        ),
    },
    "CCSS:6.EE.A.2a": {
        "citation": "CCSS 6.EE.A.2a (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/EE/A/2/",
        "prompt_markdown": (
            "Write expressions that record operations with numbers and with letters standing for "
            "numbers (e.g., express \"subtract $y$ from $5$\" as $5 - y$)."
        ),
    },
    "CCSS:6.EE.A.2c": {
        "citation": "CCSS 6.EE.A.2c (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/EE/A/2/",
        "prompt_markdown": (
            "Evaluate expressions at specific values of their variables, performing arithmetic "
            "operations including whole-number exponents in the conventional order of operations."
        ),
    },
    "CCSS:6.EE.A.3": {
        "citation": "CCSS 6.EE.A.3 (Standard)",
        "kind": "curriculum_standard",
        "source_url": "https://www.thecorestandards.org/Math/Content/6/EE/A/3/",
        "prompt_markdown": (
            "Apply the properties of operations (commutative, associative, distributive, and combining "
            "like terms) to generate equivalent numerical and algebraic expressions."
        ),
    },
}

_INLINE_MATH_SPLIT_RE = re.compile(r"(\$[^$]+\$)")
_EMPTY_FENCE_PAIRS: tuple[tuple[str, str, str, str, str, str], ...] = (
    (r"\left(\right.", r"\left.\right)", r"\left(", r"\right)", "(", ")"),
    (r"\left[\right.", r"\left.\right]", r"\left[", r"\right]", "[", "]"),
    (r"\left|\right.", r"\left.\right|", r"\left|", r"\right|", "|", "|"),
)
_PLAIN_CURRENCY_PCT_RE = re.compile(r"(?:\uff04|\\text\{[^{}]*\}|\\%|[\d.,\s\-])+")


def clean_openstax_prompt_markdown(text: str) -> str:
    """Normalize extracted OpenStax text and inline LaTeX for clean GFM rendering."""
    raw = str(text or "")
    parts = _INLINE_MATH_SPLIT_RE.split(raw)
    out: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            m = part[1:-1].replace("\u2212", "-").replace("\u2013", "-").replace(r"\$", "\uff04")
            for open_tok, close_tok, clean_open, clean_close, plain_open, plain_close in _EMPTY_FENCE_PAIRS:
                n_open = m.count(open_tok)
                n_close = m.count(close_tok)
                if n_open == n_close and n_open > 0:
                    m = m.replace(open_tok, clean_open).replace(close_tok, clean_close)
                elif n_open or n_close:
                    m = m.replace(open_tok, plain_open).replace(close_tok, plain_close)
            m = m.replace(r"\left]\right.", "]").replace(r"\left)\right.", ")")
            m = re.sub(r"\\left\(\(([^()]+)\)\\right\)", r"(\1)", m)
            m = re.sub(r"\\sqrt\{([^{}]+?)\s*([.,;])\s*\}", r"\\sqrt{\1}\2", m)
            m = re.sub(r"\s+", " ", m).strip()
            trailing = ""
            if m and m[-1] in ".,;?":
                trailing = m[-1]
                m = m[:-1].rstrip()
            if (
                ("\uff04" in m or r"\%" in m or r"\text{" in m)
                and _PLAIN_CURRENCY_PCT_RE.fullmatch(m)
                and re.search(r"\d", m)
            ):
                plain = re.sub(r"\\text\{([^{}]*)\}", r"\1", m)
                plain = plain.replace(r"\%", "%")
                plain = re.sub(r"\s+", " ", plain).strip()
                plain = re.sub(r"\uff04\s+", "\uff04", plain)
                plain = re.sub(r"(\d)\s*([.,])\s*(\d)", r"\1\2\3", plain)
                plain = re.sub(r"(\d)\s*%", r"\1%", plain)
                out.append(f"{plain}{trailing}")
                continue
            m = re.sub(r"\b([fghFGH])\s+\(", r"\1(", m)
            m = re.sub(r"\s+,", ",", m)
            m = m.replace("( ", "(").replace(" )", ")")
            m = m.replace(r"\left( ", r"\left(").replace(r" \right)", r"\right)")
            m = re.sub(r"\(\s*-\s+", "(-", m)
            m = re.sub(r",\s*-\s+", ", -", m)
            m = re.sub(r"\s+", " ", m).strip()
            if m:
                out.append(f"${m}${trailing}")
            elif trailing:
                out.append(trailing)
        else:
            prose = part
            prose = re.sub(r"\s+([.,;?])", r"\1", prose)
            out.append(prose)

    cleaned = "".join(out)
    cleaned = re.sub(r"\s+([.,;?])", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if r"\$" in cleaned:
        raise ValueError(f"Unexpected escaped dollar in cleaned prompt: {cleaned!r}")
    return cleaned


def sync_source_exemplars(*, out_path: Path = SOURCE_EXEMPLARS_PATH) -> dict[str, dict[str, str]]:
    """Extract verbatim source questions for all registered archetypes into JSON."""
    from scripts.example_mining.openstax_cnxml_parse import list_book_sections, parse_section_cnxml

    all_refs = sorted({
        ref
        for arch in GLOBAL_ARCHETYPE_REGISTRY.all_archetypes()
        for ref in arch.source_refs
    })
    book_cache: dict[str, list] = {}
    sec_cache: dict[tuple[str, int, int], object] = {}
    payload: dict[str, dict[str, str]] = {}

    for ref in all_refs:
        if ref in _CURATED_STANDARD_EXEMPLARS:
            payload[ref] = dict(_CURATED_STANDARD_EXEMPLARS[ref])
            continue
        parts = ref.split(":")
        if len(parts) != 3:
            raise ValueError(f"Unsupported non-OpenStax source_ref without curated entry: {ref!r}")
        book, chap_sec, item_id = parts
        ch, sc = (int(x) for x in chap_sec.split("-"))
        if book not in book_cache:
            book_cache[book] = list_book_sections(book)
        sec = next((s for s in book_cache[book] if s.chapter == ch and s.section == sc), None)
        if sec is None:
            raise ValueError(f"Could not find section {book} {ch}.{sc} for ref {ref!r}")
        key = (book, ch, sc)
        if key not in sec_cache:
            sec_cache[key] = parse_section_cnxml(
                sec.cnxml_path,
                book=book,
                slug=sec.slug,
                title_override=sec.title,
            )
        inv = sec_cache[key]
        hit = next(
            (it for it in inv.items if it.item_id == item_id or it.source_anchor == item_id),
            None,
        )
        if hit is None:
            raise ValueError(f"Could not resolve OpenStax item {ref!r} inside {sec.slug}")
        prompt_md = clean_openstax_prompt_markdown(hit.prompt_text)
        if not prompt_md:
            raise ValueError(f"Resolved OpenStax item {ref!r} produced empty prompt_markdown")
        book_label = _BOOK_SHORT_TITLES.get(book, book)
        kind_label = _KIND_LABELS.get(hit.kind, hit.kind.title())
        payload[ref] = {
            "citation": f"{book_label} §{ch}.{sc} ({kind_label})",
            "kind": hit.kind,
            "source_url": f"https://openstax.org/books/{book}/pages/{sec.slug}#{item_id}",
            "prompt_markdown": prompt_md,
        }

    out_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return payload


def _resolve_domains(raw: str, *, default_all: bool = False) -> list[str]:
    val = (raw or ("all" if default_all else "factoring")).strip().lower()
    if val == "all":
        return GLOBAL_ARCHETYPE_REGISTRY.all_domains()
    return [d.strip() for d in val.split(",") if d.strip()]


def _fmt_gfm_cell(latex: str, fallback: str = "") -> str:
    return render_latex_for_gfm(latex, fallback_text=fallback).replace("|", r"\|").replace("\n", " ")


def _run_audit(domains: list[str]) -> int:
    failed = 0
    for dom in domains:
        dres = audit_domain(dom, draws_per_region=5)
        if dres.blueprint_errors:
            print(f"=== Domain {dom!r}: Blueprint/DAG errors ({len(dres.blueprint_errors)}) ===")
            for err in dres.blueprint_errors:
                failed += 1
                print(f"  [FAIL] {err}")
        if dres.blueprint_only:
            tag = "PASS" if dres.passed else "FAIL"
            print(f"=== Domain {dom!r} (blueprint_only): [{tag}] ===\n")
            continue
        print(f"=== Domain {dom!r}: {len(dres.archetype_results)} archetypes ===")
        for res in dres.archetype_results:
            status = "PASS" if res.passed else "FAIL"
            print(
                f"  [{status}] {res.archetype_id:42s} unique={res.unique_prompts:2d}/{res.total_draws} "
                f"comp={res.low_comp_mean:.2f}->{res.high_comp_mean:.2f} "
                f"S={res.low_s_mean:.2f}->{res.high_s_mean:.2f} mods={len(res.modifiers_tested)}"
            )
            if not res.passed:
                failed += 1
                for err in res.errors[:5]:
                    print(f"       ERR: {err}")

        print(f"\n=== Domain {dom!r}: {len(dres.topic_results)} topic-variant audits ===")
        for tres in dres.topic_results:
            status = "PASS" if tres.passed else "FAIL"
            rng_str = " ".join(
                f"{r}=[{tres.region_ranges[r][0]:.2f},{tres.region_ranges[r][1]:.2f}]"
                if r in tres.region_ranges
                else f"{r}=EMPTY"
                for r in ("easy", "medium", "hard")
            )
            var_tag = f" [{tres.variant_label}]" if tres.variant_label != "default" else ""
            print(f"  [{status}] {tres.type_id:66s}{var_tag} (l={tres.learner_stage}) {rng_str}")
            if not tres.passed:
                failed += 1
                for err in tres.errors[:5]:
                    print(f"       ERR: {err}")

        for sep in dres.shift_results:
            s_status = "PASS" if sep["passed"] else "FAIL"
            if not sep["passed"]:
                failed += 1
            print(
                f"\n=== Shift Check [{s_status}] ({dom}) ===\n"
                f"  {sep['archetype_id']}: {sep['base_prompt_latex']}\n"
                f"    early ({sep['early_topic']}): S={sep['base_s_early']:.2f} -> {sep['base_region_early']}\n"
                f"    late  ({sep['late_topic']}): S={sep['base_s_late']:.2f} -> {sep['base_region_late']}\n"
                f"    late hard samples in early: "
                + ", ".join(
                    f"{item['archetype_id']}({item['s_late']:.2f}->{item['s_early']:.2f}:{item['region_early']})"
                    for item in sep["late_hard_in_early"]
                )
            )
        print()
    return 1 if failed else 0


def _run_calibrate(domains: list[str]) -> int:
    for dom in domains:
        variants: tuple = ({},)
        shift_earlier: dict[str, str] = {}
        shift_early_set: set[str] = set()
        if GLOBAL_ARCHETYPE_REGISTRY.has_domain_pack(dom):
            pack = GLOBAL_ARCHETYPE_REGISTRY.get_domain_pack(dom)
            if pack.opt_out_flag_variants:
                variants = ({},) + tuple(pack.opt_out_flag_variants)
            for pair in pack.shift_pairs:
                shift_earlier[pair.late_topic_id] = pair.early_topic_id
                shift_early_set.add(pair.early_topic_id)

        print(f"=== Calibration for domain={dom!r} ===")
        for tid in GLOBAL_ARCHETYPE_REGISTRY.all_topics(domain=dom):
            spec = GLOBAL_ARCHETYPE_REGISTRY.get_topic_spec(tid)
            prof = profile_topic(tid, flag_variants=variants)
            rec = recommend_topic_cutoffs(
                tid,
                earlier_topic_id=shift_earlier.get(tid),
                ensure_base0_in_easy=(tid in shift_early_set),
                flag_variants=variants,
            )
            q_str = ", ".join(f"{k}={v:.2f}" for k, v in prof.quantiles.items())
            print(f"  {tid} (l={spec.learner_stage}, B={spec.prompt_branching_factor}, n={prof.sample_count})")
            print(f"    current cutoffs={spec.cutoffs}  recommended cutoffs={rec.cutoffs}")
            print(f"    quantiles: {q_str}  Omax={prof.max_computation_observed:.2f}")
            for vname, counts in prof.region_prompt_counts.items():
                print(f"    current[{vname}]: {counts}")
            if rec.earlier_topic_id is not None:
                print(f"    earlier ({rec.earlier_topic_id}) base0 max @ l={spec.learner_stage}: {rec.earlier_base_max}")
            for vname, counts in rec.variant_region_counts.items():
                print(f"    recommended[{vname}]: {counts}")
        print()
    return 0


def _build_markdown_report(
    domains: list[str],
    type_ids: list[str],
    regions: list[str],
    count: int,
    seed: int,
    no_prime: bool,
    *,
    include_inventory: bool = True,
) -> str:
    lines: list[str] = []
    if not type_ids:
        for dom in domains:
            type_ids.extend(GLOBAL_ARCHETYPE_REGISTRY.all_topics(domain=dom))
    lines.append("## Archetype Engine v2 Report\n")
    lines.append(f"Domains: {', '.join(f'`{d}`' for d in domains)} — {len(type_ids)} topic(s), {count} untruncated draws per region.\n")
    if include_inventory:
        inv_entries = build_archetype_inventory(domains=domains)
        for dom in domains:
            lines.append(render_domain_inventory_markdown(dom, inv_entries, heading_level=3))
    for tid in type_ids:
        spec = GLOBAL_ARCHETYPE_REGISTRY.get_topic_spec(tid)
        lines.append(f"### `{tid}` (stage=`{spec.learner_stage}`, B=`{spec.prompt_branching_factor}`, cutoffs=`{spec.cutoffs}`)\n")
        lines.append("| Region | Archetype | Modifiers | `S(q;l)` | `(C, O, X)` | Peak | Traps / Recog | Prompt | Answer |")
        lines.append("|---|---|---|---:|---|---:|---|---|---|")
        for r_idx, reg in enumerate(regions):
            qs = generate_for_topic_from_archetypes(
                tid,
                {
                    "region": reg,
                    "count": count,
                    "seed": seed + r_idx * 41,
                    "include_answer_key": True,
                    "allow_prime_irreducible": not no_prime,
                },
            )
            for q in qs:
                m = q.metadata or {}
                mods = ", ".join(f"`{x}`" for x in (m.get("modifiers") or [])) or "—"
                tr = ", ".join(
                    f"`{x}`"
                    for x in (list(m.get("active_traps") or []) + list(m.get("active_recognitions") or []))
                ) or "—"
                cox = f"({m['concept_subscore']:.2f}, {m['computation_subscore']:.2f}, {m['cross_coupling_subscore']:.2f})"
                lines.append(
                    f"| `{reg}` | `{m['archetype_id']}` | {mods} | {m['s_difficulty']:.2f} | `{cox}` | "
                    f"{m['peak_step_load']:.2f} | {tr} | {_fmt_gfm_cell(q.prompt_latex, q.prompt_text)} | "
                    f"{_fmt_gfm_cell(q.answer_latex or '')} |"
                )
        lines.append("")
    return "\n".join(lines)


def _run_roadmap() -> int:
    rows = summarize_migration_roadmap(QUESTION_TYPES.keys())
    tot_cat = sum(r["total_catalog_topics"] for r in rows)
    tot_mig = sum(r["migrated_catalog_topics"] for r in rows)
    tot_extra = sum(r["archetype_only_topics"] for r in rows)
    print(f"=== Course-Agnostic Migration Roadmap ({tot_mig}/{tot_cat} catalog topics migrated; +{tot_extra} archetype-only) ===\n")
    print("| Domain | Title | Total | Migrated | Arch-Only | Remaining | Sample Topics |")
    print("|---|---|---:|---:|---:|---:|---|")
    for r in rows:
        samples = ", ".join(f"`{t}`" for t in r["sample_topics"])
        print(
            f"| `{r['domain']}` | {r['title']} | {r['total_catalog_topics']} | "
            f"{r['migrated_catalog_topics']} | {r['archetype_only_topics']} | "
            f"{r['remaining_catalog_topics']} | {samples} |"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--types", default="", help="Comma-separated type_ids to preview.")
    parser.add_argument("--domain", default="", help="Domain(s) separated by commas, or 'all'.")
    parser.add_argument("--regions", default="easy,medium,hard", help="Comma-separated active regions.")
    parser.add_argument("--count", type=int, default=3, help="Questions per region.")
    parser.add_argument("--seed", type=int, default=2026, help="Base seed.")
    parser.add_argument("--no-prime", action="store_true", help="Disable mod_prime_irreducible opt-out.")
    parser.add_argument("--audit", action="store_true", help="Run full DomainPack audit harness.")
    parser.add_argument("--audit-blueprint", action="store_true", help="Run blueprint metadata and global DAG audit.")
    parser.add_argument("--export-dag", action="store_true", help="Export multi-resolution archetype_graph.json.")
    parser.add_argument("--calibrate", action="store_true", help="Profile S(q;l) and recommend cutoffs.")
    parser.add_argument("--catalog", action="store_true", help="Render master Archetype Inventory & Difficulty Placement markdown.")
    parser.add_argument("--sync-sources", action="store_true", help="Extract verbatim OpenStax source questions into source_exemplars.json.")
    parser.add_argument("--no-inventory", action="store_true", help="Omit archetype inventory tables from --markdown-report.")
    parser.add_argument("--markdown-report", action="store_true", help="Render GFM LaTeX PR report.")
    parser.add_argument("--out", default="", help="Optional output file path for --markdown-report, --catalog, --export-dag, or --sync-sources.")
    parser.add_argument("--roadmap", action="store_true", help="Print 615-topic domain migration roadmap.")
    args = parser.parse_args(argv)

    if args.roadmap:
        return _run_roadmap()
    if args.sync_sources:
        out_path = Path(args.out) if args.out else SOURCE_EXEMPLARS_PATH
        synced = sync_source_exemplars(out_path=out_path)
        print(f"Synced {len(synced)} source exemplars to {out_path}")
        return 0
    if args.audit_blueprint:
        doms = _resolve_domains(args.domain, default_all=True) if args.domain else None
        bp = audit_blueprint_dag(domains=doms)
        status = "PASS" if bp.passed else "FAIL"
        print(
            f"=== Blueprint & DAG Audit [{status}]: {bp.archetype_count} archetypes "
            f"(live={bp.live_count}, spec={bp.spec_count}), "
            f"prereq_edges={bp.prereq_edge_count}, coreq_edges={bp.coreq_edge_count} ==="
        )
        for err in bp.errors:
            print(f"  [FAIL] {err}")
        if args.export_dag and bp.passed:
            out_path = Path(args.out) if args.out else ARCHETYPE_GRAPH_PATH
            payload = write_archetype_graph_json(out_path, all_catalog_type_ids=QUESTION_TYPES.keys())
            print(f"Wrote {out_path} (summary={payload['summary']})")
        return 0 if bp.passed else 1
    if args.export_dag:
        out_path = Path(args.out) if args.out else ARCHETYPE_GRAPH_PATH
        payload = write_archetype_graph_json(out_path, all_catalog_type_ids=QUESTION_TYPES.keys())
        print(f"Wrote {out_path} (summary={payload['summary']})")
        return 0
    if args.catalog:
        md = render_master_archetype_catalog_markdown(
            domains=_resolve_domains(args.domain, default_all=True),
            all_catalog_type_ids=QUESTION_TYPES.keys(),
        )
        if args.out:
            Path(args.out).write_text(md, encoding="utf-8")
            print(f"Wrote {args.out} ({len(md)} chars)")
        else:
            print(md)
        return 0
    if args.audit:
        return _run_audit(_resolve_domains(args.domain, default_all=True))
    if args.calibrate:
        return _run_calibrate(_resolve_domains(args.domain, default_all=True))

    regions = [x.strip().lower() for x in args.regions.split(",") if x.strip()]
    type_ids = [t.strip() for t in args.types.split(",") if t.strip()]
    domains = _resolve_domains(args.domain, default_all=False)

    if args.markdown_report:
        md = _build_markdown_report(
            domains,
            type_ids,
            regions,
            args.count,
            args.seed,
            args.no_prime,
            include_inventory=not args.no_inventory,
        )
        if args.out:
            Path(args.out).write_text(md, encoding="utf-8")
            print(f"Wrote {args.out} ({len(md)} chars)")
        else:
            print(md)
        return 0

    if not type_ids:
        for dom in domains:
            type_ids.extend(GLOBAL_ARCHETYPE_REGISTRY.all_topics(domain=dom)[:3])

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
