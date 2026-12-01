"""Stage 1: mine OpenStax GitHub CNXML bundles into JSON + Markdown inventories.

Replaces slow HTML page-by-page scraping when the official OpenStax GitHub
bundles are cloned under ``textbooks/openstax/repos/``.

Usage:
  PYTHONPATH=. python scripts/mine_openstax_cnxml.py --all
  PYTHONPATH=. python scripts/mine_openstax_cnxml.py --book prealgebra-2e
  PYTHONPATH=. python scripts/mine_openstax_cnxml.py --book calculus-volume-1 --chapter 2 --sections 1-3
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.example_mining.openstax_cnxml_parse import (  # noqa: E402
    CURRICULUM_BOOKS,
    DEFAULT_REPOS_ROOT,
    BookSection,
    list_book_sections,
    parse_section_cnxml,
)
from scripts.example_mining.openstax_html_parse import inventory_to_markdown  # noqa: E402

DEFAULT_OUT = ROOT / "scripts" / "output" / "example_mining"


def _parse_section_range(spec: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", spec.strip())
    if not m:
        raise ValueError("--sections must look like 1-3 or 2")
    lo = int(m.group(1))
    hi = int(m.group(2)) if m.group(2) else lo
    return (min(lo, hi), max(lo, hi))


def _mine_one_section(args: tuple[BookSection, Path]) -> dict:
    sec, out_dir = args
    inv = parse_section_cnxml(
        sec.cnxml_path,
        book=sec.book,
        slug=sec.slug,
        title_override=sec.title,
    )
    json_path = out_dir / f"{sec.slug}.json"
    md_path = out_dir / f"{sec.slug}.md"
    json_path.write_text(json.dumps(inv.to_dict(), indent=2) + "\n", encoding="utf-8")
    md_path.write_text(inventory_to_markdown(inv), encoding="utf-8")

    counts: dict[str, int] = {}
    for it in inv.items:
        counts[it.kind] = counts.get(it.kind, 0) + 1
    return {
        "chapter": sec.chapter,
        "section": sec.section,
        "slug": sec.slug,
        "title": inv.title,
        "document_id": sec.document_id,
        "items": len(inv.items),
        "counts": counts,
        "md": md_path.name,
    }


def mine_book(
    book: str,
    *,
    repos_root: Path = DEFAULT_REPOS_ROOT,
    out_root: Path = DEFAULT_OUT,
    chapter: int | None = None,
    sections_spec: str | None = None,
    include_intros: bool = False,
    workers: int = 1,
) -> dict:
    book_sections = list_book_sections(
        book,
        repos_root=repos_root,
        include_intros=include_intros,
    )
    if chapter is not None:
        book_sections = [s for s in book_sections if s.chapter == chapter]
    if sections_spec:
        lo, hi = _parse_section_range(sections_spec)
        book_sections = [s for s in book_sections if lo <= s.section <= hi]

    out_dir = out_root / book / "stage1"
    out_dir.mkdir(parents=True, exist_ok=True)

    tasks = [(sec, out_dir) for sec in book_sections]
    if workers > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            index_rows = list(pool.map(_mine_one_section, tasks))
    else:
        index_rows = [_mine_one_section(t) for t in tasks]

    total_items = 0
    total_counts: dict[str, int] = {}
    for row in index_rows:
        total_items += row["items"]
        for k, v in row["counts"].items():
            total_counts[k] = total_counts.get(k, 0) + v

    index_path = out_dir / "INDEX.md"
    lines = [
        f"# Stage 1 inventories — `{book}`",
        "",
        f"Mined from local OpenStax CNXML repo (`{len(index_rows)}` sections, `{total_items}` items).",
        "",
        "| Section | Title | Items | Breakdown | Markdown |",
        "|---------|-------|------:|-----------|----------|",
    ]
    for row in index_rows:
        breakdown = ", ".join(f"{k}={v}" for k, v in sorted(row["counts"].items()))
        title_clean = row["title"].replace("|", "\\|")
        lines.append(
            f"| `{row['slug']}` | {title_clean} | {row['items']} | {breakdown} | [{row['md']}]({row['md']}) |"
        )
    lines.append("")
    index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "book": book,
        "sections": len(index_rows),
        "items": total_items,
        "counts": total_counts,
        "index": str(index_path.relative_to(ROOT)).replace("\\", "/"),
    }


def main(argv: list[str] | None = None) -> int:
    default_workers = max(1, min(8, os.cpu_count() or 1))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--book", default=None, help="Single OpenStax book slug (e.g. calculus-volume-1)")
    p.add_argument("--all", action="store_true", help="Mine all 7 curriculum books")
    p.add_argument("--chapter", type=int, default=None, help="Optional chapter number filter")
    p.add_argument("--sections", default=None, help="Optional section range like 1-3 (with --chapter)")
    p.add_argument("--include-intros", action="store_true", help="Include chapter introduction modules")
    p.add_argument("--workers", type=int, default=default_workers, help=f"Parallel worker processes (default: {default_workers})")
    p.add_argument("--repos-root", type=Path, default=DEFAULT_REPOS_ROOT)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = p.parse_args(argv)

    if args.all:
        books = list(CURRICULUM_BOOKS)
    elif args.book:
        books = [args.book.strip()]
    else:
        print("Provide --all or --book <slug>", file=sys.stderr)
        return 1

    grand_sections = 0
    grand_items = 0
    for book in books:
        print(f"Mining {book} …", flush=True)
        summary = mine_book(
            book,
            repos_root=args.repos_root,
            out_root=args.out,
            chapter=args.chapter,
            sections_spec=args.sections,
            include_intros=args.include_intros,
            workers=max(1, args.workers),
        )
        grand_sections += summary["sections"]
        grand_items += summary["items"]
        breakdown = ", ".join(f"{k}={v}" for k, v in sorted(summary["counts"].items()))
        print(
            f"  -> {summary['sections']} sections, {summary['items']} items ({breakdown}) -> {summary['index']}",
            flush=True,
        )

    print(f"Total: {len(books)} books, {grand_sections} sections, {grand_items} items.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
