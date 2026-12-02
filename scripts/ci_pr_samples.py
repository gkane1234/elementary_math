"""Generate deterministic sample questions for GitHub Actions PR verification.

Reads affected ``type_id`` values either from ``--types`` or from an HTML
comment in a PR body file:

    <!-- sample-types: g6_distributive_property_numeric, quadratic_factoring -->

Prints a concise Markdown report containing samples across the difficulty ladder
(D = 0, 5, 10, 15, 20, 25), answer keys, effort scores, and structural sanity
checks (missing prompts, missing answers, duplicates).
"""

from __future__ import annotations

import argparse
import contextlib
import io
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLE_MARKER_RE = re.compile(
    r"<!--\s*sample-types\s*:\s*([^>]+?)\s*-->",
    re.IGNORECASE,
)
DEFAULT_DIFFICULTIES = (0, 5, 10, 15, 20, 25)
DEFAULT_SEEDS = (101, 102)
MAX_TYPES = 5


def parse_sample_types(text: str) -> list[str]:
    """Extract unique ``type_id`` entries from ``<!-- sample-types: ... -->``."""
    found: list[str] = []
    seen: set[str] = set()
    for match in SAMPLE_MARKER_RE.finditer(text or ""):
        raw = match.group(1)
        for part in re.split(r"[,\s]+", raw.strip()):
            tid = part.strip("`'\" ")
            if tid and tid not in seen:
                seen.add(tid)
                found.append(tid)
    return found


def _escape_cell(value: str, limit: int = 160) -> str:
    cleaned = " ".join((value or "").splitlines()).strip()
    if len(cleaned) > limit:
        cleaned = cleaned[: limit - 1] + "…"
    return cleaned.replace("|", "\\|").replace("`", "'")


def render_type_report(
    type_id: str,
    difficulties: tuple[int, ...] = DEFAULT_DIFFICULTIES,
    seeds: tuple[int, ...] = DEFAULT_SEEDS,
) -> tuple[str, list[str]]:
    """Generate samples for one ``type_id`` and return (markdown, issues)."""
    import question_engine.types  # noqa: F401
    from question_engine.api.handler import _generate_for_type
    from question_engine.core.base import QUESTION_TYPES
    from question_engine.ml.effort import score_effort

    issues: list[str] = []
    if type_id not in QUESTION_TYPES:
        issues.append(f"Unknown `type_id`: `{type_id}`")
        return f"#### `{type_id}`\n\n> Unknown `type_id` (not registered in `QUESTION_TYPES`).\n", issues

    rows: list[str] = []
    seen_prompts: set[str] = set()
    duplicate_count = 0
    missing_answer_count = 0
    empty_prompt_count = 0

    for d in difficulties:
        for seed in seeds:
            settings: dict[str, Any] = {
                "difficulty": d,
                "seed": seed,
                "count": 1,
                "include_answer_key": True,
            }
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    qs = _generate_for_type(type_id, settings)
            except Exception as exc:  # noqa: BLE001
                issues.append(f"`{type_id}` D={d} seed={seed} raised `{type(exc).__name__}: {exc}`")
                rows.append(f"| {d} | {seed} | ERROR: `{_escape_cell(str(exc))}` | — | — |")
                continue

            if not qs:
                issues.append(f"`{type_id}` D={d} seed={seed} returned 0 questions")
                rows.append(f"| {d} | {seed} | *(empty)* | — | — |")
                continue

            q = qs[0]
            prompt = (q.prompt_latex or q.prompt_text or "").strip()
            answer = (q.answer_latex or "").strip()
            if not prompt:
                empty_prompt_count += 1
            if not answer:
                missing_answer_count += 1
            prompt_key = f"D={d}|{prompt}"
            if prompt_key in seen_prompts:
                duplicate_count += 1
            else:
                seen_prompts.add(prompt_key)

            effort_val, _ = score_effort(type_id, prompt, answer)
            effort_str = f"{effort_val:.2f}" if effort_val is not None else "n/a"
            rows.append(
                f"| {d} | {seed} | `{_escape_cell(prompt)}` | `{_escape_cell(answer)}` | {effort_str} |"
            )

    if empty_prompt_count:
        issues.append(f"`{type_id}` had {empty_prompt_count} empty prompt(s)")
    if missing_answer_count:
        issues.append(f"`{type_id}` had {missing_answer_count} missing answer key(s)")
    if duplicate_count:
        issues.append(f"`{type_id}` had {duplicate_count} duplicate prompt(s) at the same D")

    status_line = (
        "Structural check: **PASS** (all prompts/answers present, no same-D duplicates)."
        if not issues
        else "Structural check: **WARN** — " + "; ".join(issues)
    )
    table = "\n".join(
        [
            f"#### `{type_id}`",
            "",
            status_line,
            "",
            "| D | Seed | Prompt (LaTeX/text) | Answer | Effort |",
            "|---:|---:|---|---|---:|",
            *rows,
            "",
        ]
    )
    return table, issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--types",
        default="",
        help="Comma-separated list of type_ids to sample.",
    )
    parser.add_argument(
        "--pr-body-file",
        default="",
        help="Path to a text file containing the PR body to scan for <!-- sample-types: ... -->.",
    )
    parser.add_argument(
        "--out",
        default="",
        help="Optional output Markdown path (prints to stdout if omitted).",
    )
    args = parser.parse_args(argv)

    type_ids: list[str] = []
    if args.types:
        type_ids.extend(t.strip() for t in re.split(r"[,\s]+", args.types) if t.strip())
    if args.pr_body_file:
        body_path = Path(args.pr_body_file)
        if body_path.exists():
            type_ids.extend(parse_sample_types(body_path.read_text(encoding="utf-8")))

    # Deduplicate while preserving order.
    deduped: list[str] = []
    seen: set[str] = set()
    for tid in type_ids:
        if tid not in seen:
            seen.add(tid)
            deduped.append(tid)

    if not deduped:
        md = (
            "No `<!-- sample-types: ... -->` tag found in the PR description.\n"
            "For question-generation changes, add `<!-- sample-types: <type_id> -->` "
            "to the PR body to auto-generate samples across `D = 0, 5, 10, 15, 20, 25`.\n"
        )
    else:
        sections: list[str] = []
        truncated_note = ""
        if len(deduped) > MAX_TYPES:
            truncated_note = (
                f"\n_Showing first {MAX_TYPES} of {len(deduped)} requested types._\n"
            )
            deduped = deduped[:MAX_TYPES]
        for tid in deduped:
            section_md, _ = render_type_report(tid)
            sections.append(section_md)
        md = "\n".join(sections) + truncated_note

    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    else:
        sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
