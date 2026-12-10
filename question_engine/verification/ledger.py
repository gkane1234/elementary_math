"""Machine-readable SymPy migration ledger for shared question generators.

Tracks every shared generator in the Ready catalog with:
  - ``verification_mode``: ``cas_exact`` | ``cas_plus_llm`` | ``llm_only``
  - ``status``: ``cas_verified`` | ``needs_migration`` | ``llm_only``
  - ``uses_sympy_in_source``: auto-detected whether the generator module imports sympy
  - ``topic_count``, ``courses``, ``sample_types``, ``notes``

Usage:
    python -m question_engine.verification.ledger --sync
    python -m question_engine.verification.ledger --summary
    python -m question_engine.verification.ledger --next
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import inspect
import json
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_LEDGER_PATH = Path(__file__).resolve().parent / "sympy_ledger.json"

VALID_VERIFICATION_MODES = frozenset({"cas_exact", "cas_plus_llm", "llm_only"})
VALID_STATUSES = frozenset({"cas_verified", "needs_migration", "llm_only"})

_WORD_PROBLEM_MARKERS = ("word_problem", "application", "modeling", "real_world", "interpret")
_LLM_ONLY_MARKERS = ("vocabulary", "conceptual", "identify_graph", "read_graph", "classify_by_graph")


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def infer_verification_mode(
    generator_key: str,
    type_ids: list[str],
    *,
    requires_diagram_ids: set[str] | frozenset[str] = frozenset(),
) -> str:
    """Infer default verification_mode for a generator (preserved if manually edited later)."""
    gk = generator_key.lower()
    tids_l = [t.lower() for t in type_ids]
    if any(m in gk for m in _LLM_ONLY_MARKERS) or (tids_l and all(any(m in t for m in _LLM_ONLY_MARKERS) for t in tids_l)):
        return "llm_only"
    has_word_or_diag = (
        any(m in gk for m in _WORD_PROBLEM_MARKERS)
        or any(any(m in t for m in _WORD_PROBLEM_MARKERS) for t in tids_l)
        or any(t in requires_diagram_ids for t in type_ids)
    )
    if has_word_or_diag:
        return "cas_plus_llm"
    return "cas_exact"


def _module_info(obj: Any) -> tuple[str, bool]:
    """Return (module_rel_path, uses_sympy) for the module defining ``obj``."""
    try:
        unwrapped = inspect.unwrap(obj)
    except Exception:
        unwrapped = obj
    try:
        mod = inspect.getmodule(unwrapped) or inspect.getmodule(obj)
        src_file = getattr(mod, "__file__", None)
        if not src_file:
            return "", False
        p = Path(src_file).resolve()
        try:
            rel = str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        except ValueError:
            rel = p.name
        text = p.read_text(encoding="utf-8", errors="ignore")
        uses_sympy = ("import sympy" in text) or ("from sympy" in text)
        return rel, uses_sympy
    except OSError:
        return "", False


def _entry_course(entry: Any) -> str:
    course = getattr(entry, "course", None)
    if course:
        return str(course).strip()
    cat = str(getattr(entry, "category", "") or "")
    if "—" in cat:
        return cat.split("—", 1)[0].strip()
    if " - " in cat:
        return cat.split(" - ", 1)[0].strip()
    return cat.strip() or "unknown"


def build_ledger_from_entries(
    entries: list[Any],
    *,
    existing_ledger: dict[str, Any] | None = None,
    question_types: dict[str, Any] | None = None,
    generators_map: dict[str, Any] | None = None,
    requires_diagram_ids: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Build or refresh a SymPy migration ledger from catalog entries, preserving curated fields."""
    prev_by_gen: dict[str, dict[str, Any]] = {}
    if isinstance(existing_ledger, dict):
        for row in existing_ledger.get("generators") or []:
            if isinstance(row, dict) and row.get("generator"):
                prev_by_gen[str(row["generator"])] = row

    grouped: dict[str, list[Any]] = defaultdict(list)
    for e in entries:
        grouped[str(e.generator)].append(e)

    rows: list[dict[str, Any]] = []
    for gen_key, gen_entries in grouped.items():
        type_ids = sorted(str(e.id) for e in gen_entries)
        courses = sorted({_entry_course(e) for e in gen_entries})
        prev = prev_by_gen.get(gen_key, {})

        gen_mod = ""
        uses_sympy = False
        if generators_map and gen_key in generators_map:
            gen_mod, uses_sympy = _module_info(generators_map[gen_key])
        elif question_types:
            for tid in type_ids[:3]:
                qt = question_types.get(tid)
                if qt is not None:
                    gen_mod, uses_sympy = _module_info(qt)
                    if gen_mod:
                        break

        mode = str(prev.get("verification_mode") or "")
        if mode not in VALID_VERIFICATION_MODES:
            mode = infer_verification_mode(gen_key, type_ids, requires_diagram_ids=requires_diagram_ids)

        status = str(prev.get("status") or "")
        if status not in VALID_STATUSES:
            status = "llm_only" if mode == "llm_only" else "needs_migration"

        rows.append(
            {
                "generator": gen_key,
                "generator_module": gen_mod,
                "topic_count": len(type_ids),
                "courses": courses,
                "sample_types": type_ids[:5],
                "verification_mode": mode,
                "status": status,
                "uses_sympy_in_source": uses_sympy,
                "notes": str(prev.get("notes") or ""),
            }
        )

    rows.sort(key=lambda r: (-r["topic_count"], r["generator"]))
    return {
        "schema_version": 1,
        "updated_at": _utc_iso(),
        "total_generators": len(rows),
        "total_topics": sum(r["topic_count"] for r in rows),
        "generators": rows,
    }


def summarize_ledger(ledger: dict[str, Any]) -> dict[str, Any]:
    """Compute generator and topic coverage counts by status and verification_mode."""
    gens = ledger.get("generators") or []
    gen_by_status: Counter[str] = Counter()
    topics_by_status: Counter[str] = Counter()
    gen_by_mode: Counter[str] = Counter()
    topics_by_mode: Counter[str] = Counter()
    sympy_source_gens = 0

    for g in gens:
        st = str(g.get("status") or "needs_migration")
        md = str(g.get("verification_mode") or "cas_exact")
        tc = int(g.get("topic_count") or 0)
        gen_by_status[st] += 1
        topics_by_status[st] += tc
        gen_by_mode[md] += 1
        topics_by_mode[md] += tc
        if g.get("uses_sympy_in_source"):
            sympy_source_gens += 1

    return {
        "total_generators": len(gens),
        "total_topics": sum(int(g.get("topic_count") or 0) for g in gens),
        "uses_sympy_in_source_generators": sympy_source_gens,
        "generators_by_status": dict(gen_by_status),
        "topics_by_status": dict(topics_by_status),
        "generators_by_mode": dict(gen_by_mode),
        "topics_by_mode": dict(topics_by_mode),
    }


def select_next_migration_target(
    ledger: dict[str, Any],
    *,
    course: str = "",
    mode: str = "",
) -> dict[str, Any] | None:
    """Return the highest-topic-count generator still marked ``needs_migration``."""
    course_f = course.strip().lower()
    mode_f = mode.strip().lower()
    candidates = []
    for g in ledger.get("generators") or []:
        if g.get("status") != "needs_migration":
            continue
        if course_f and course_f not in [c.lower() for c in (g.get("courses") or [])]:
            continue
        if mode_f and str(g.get("verification_mode") or "").lower() != mode_f:
            continue
        candidates.append(g)
    if not candidates:
        return None
    candidates.sort(key=lambda r: (-int(r.get("topic_count") or 0), str(r.get("generator") or "")))
    return candidates[0]


def sync_live_ledger(ledger_path: Path = DEFAULT_LEDGER_PATH) -> dict[str, Any]:
    """Load the live Ready catalog and sync ``sympy_ledger.json`` in place."""
    import question_engine.types  # noqa: F401
    from question_engine.core.base import QUESTION_TYPES
    from question_engine.core.registry import TYPE_CATALOG
    from question_engine.diagram_readiness import REQUIRES_DIAGRAM_TYPE_IDS
    from question_engine.generators import GENERATORS
    from question_engine.ml.knob_introspect import has_continuous_difficulty
    from question_engine.type_readiness import type_not_ready

    by_id: dict[str, Any] = {}
    for e in TYPE_CATALOG:
        if (
            e.generator != "scaffold"
            and not type_not_ready(e.id)
            and e.id in QUESTION_TYPES
            and has_continuous_difficulty(e.id)
        ):
            by_id[e.id] = e
    entries = [by_id[k] for k in sorted(by_id)]

    existing = None
    if ledger_path.is_file():
        try:
            existing = json.loads(ledger_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = None

    ledger = build_ledger_from_entries(
        entries,
        existing_ledger=existing,
        question_types=QUESTION_TYPES,
        generators_map=GENERATORS,
        requires_diagram_ids=REQUIRES_DIAGRAM_TYPE_IDS,
    )
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    return ledger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage the SymPy CAS generator migration ledger.")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER_PATH)
    parser.add_argument("--sync", action="store_true", help="Refresh sympy_ledger.json from live catalog")
    parser.add_argument("--summary", action="store_true", help="Print JSON summary of migration coverage")
    parser.add_argument("--next", action="store_true", help="Print highest-impact generator needing migration")
    parser.add_argument("--course", default="", help="Optional course filter for --next")
    parser.add_argument("--mode", default="", help="Optional verification_mode filter for --next")
    args = parser.parse_args(argv)

    if args.sync or not args.ledger.is_file():
        ledger = sync_live_ledger(args.ledger)
    else:
        ledger = json.loads(args.ledger.read_text(encoding="utf-8"))

    if args.next:
        nxt = select_next_migration_target(ledger, course=args.course, mode=args.mode)
        print(json.dumps(nxt, indent=2))
        return 0

    print(json.dumps(summarize_ledger(ledger), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
