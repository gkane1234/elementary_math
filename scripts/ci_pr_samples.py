"""Generate and strictly verify sample questions for PR and Project Improver checks.

Reads affected ``type_id`` values either from ``--types`` or from an HTML
comment in a PR body file:

    <!-- sample-types: g6_distributive_property_numeric, quadratic_factoring -->

Modes:
- Default (legacy): samples ``seeds = (101, 102)`` across ``D = 0, 5, 10, 15, 20, 25``
  and exits ``0`` so informational runs never break callers.
- ``--strict``:
  1. Verifies fixed-seed reproducibility at the second sampled D twice (catches
     unseeded global ``random`` leaks).
  2. Derives a stratified jittered D ladder (one D per band across ``0..25``)
     and ``--num-seeds`` (default 5) rotating seeds per ``(type_id, D)`` from
     ``--seed-salt`` (commit SHA, explicit salt, or ``random`` nonce) so
     generators cannot overfit hardcoded D cutoffs or seeds while failures
     remain 100% replayable.
  3. Validates LaTeX syntax (real KaTeX parse via ``node_modules/katex`` when
     installed, plus pure-Python brace / delimiter / control-char checks).
  4. Renders all sampled draws in full (no prompt truncation) with GitHub-ready
     inline LaTeX math.
  5. Distinguishes hard mechanical failures (exit ``1``: crashes, empty prompts,
     missing answers, seed leaks, KaTeX errors, ``cost_pad`` metric padding, or a
     completely stuck pool ``1/5`` unique at ``D >= 5``) from soft warnings (exit
     ``0``: madlib skeleton collapse, cross-D skeleton overlap, low-D coincidences,
     or flat heuristic effort scorers).
"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping
import contextlib
from dataclasses import dataclass, field
import hashlib
import io
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
from typing import Any
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLE_MARKER_RE = re.compile(
    r"<!--\s*sample-types\s*:\s*([^>]+?)\s*-->",
    re.IGNORECASE,
)
DEFAULT_DIFFICULTIES: tuple[int, ...] = (0, 5, 10, 15, 20, 25)
STRATIFIED_D_BANDS: tuple[tuple[int, int], ...] = (
    (0, 2),
    (4, 7),
    (8, 12),
    (13, 17),
    (18, 21),
    (22, 25),
)
DEFAULT_SEEDS: tuple[int, ...] = (101, 102)
STRICT_NUM_SEEDS = 5
STRICT_DISPLAY_SEEDS = 5
MAX_TYPES = 5

_CTRL_CORRUPTION_CHARS = ("\t", "\x08", "\x0c", "\r")
_LEFT_DELIM_RE = re.compile(r"\\left(?![A-Za-z])")
_RIGHT_DELIM_RE = re.compile(r"\\right(?![A-Za-z])")
_SKEL_FRAC_RE = re.compile(r"\\frac\{\s*-?\d+(?:\.\d+)?\s*\}\{\s*-?\d+(?:\.\d+)?\s*\}")
_SKEL_NUM_RE = re.compile(r"(?<![A-Za-z\\])-?\d+(?:\.\d+)?%?")
_SKEL_WS_RE = re.compile(r"\s+")
_PURE_PUNCT_RE = re.compile(r"^[\s.,;:!?()\-–—]+$")


@dataclass
class TypeAuditResult:
    type_id: str
    markdown: str
    hard_issues: list[str] = field(default_factory=list)
    soft_warnings: list[str] = field(default_factory=list)
    seed_salt: str = ""
    difficulties: tuple[int, ...] = ()
    katex_checked: bool = False

    @property
    def all_issues(self) -> list[str]:
        return [*self.hard_issues, *self.soft_warnings]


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


def resolve_seed_salt(
    seed_salt: str = "",
    *,
    strict: bool = False,
    cwd: Path | None = None,
) -> str:
    """Resolve seed salt: explicit string, fresh random nonce, or current git HEAD SHA."""
    raw = (seed_salt or "").strip()
    if raw.lower() == "random":
        return f"rand-{uuid.uuid4().hex[:12]}"
    if raw:
        return raw
    if not strict:
        return ""
    env_sha = (os.environ.get("GITHUB_SHA") or "").strip()
    if env_sha:
        return env_sha[:12]
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=str(cwd or ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "strict-default"


def derive_audit_difficulties(
    seed_salt: str,
    type_id: str,
    bands: tuple[tuple[int, int], ...] = STRATIFIED_D_BANDS,
) -> tuple[int, ...]:
    """Derive one deterministic jittered integer D per stratified band from a salt."""
    if not seed_salt:
        return DEFAULT_DIFFICULTIES
    out: list[int] = []
    for idx, (lo, hi) in enumerate(bands):
        span = max(1, hi - lo + 1)
        payload = f"{seed_salt}:{type_id}:d_band:{idx}".encode("utf-8")
        digest = hashlib.sha256(payload).digest()
        out.append(lo + (int.from_bytes(digest[:4], "big") % span))
    return tuple(out)


def derive_audit_seeds(
    seed_salt: str,
    type_id: str,
    difficulty: int | float,
    count: int = STRICT_NUM_SEEDS,
) -> tuple[int, ...]:
    """Derive ``count`` deterministic, distinct positive 31-bit seeds from a salt."""
    if count <= 0:
        return ()
    out: list[int] = []
    seen: set[int] = set()
    idx = 0
    while len(out) < count:
        payload = f"{seed_salt}:{type_id}:{difficulty}:{idx}".encode("utf-8")
        digest = hashlib.sha256(payload).digest()
        candidate = 1_000 + (int.from_bytes(digest[:4], "big") % 2_000_000_000)
        if candidate not in seen:
            seen.add(candidate)
            out.append(candidate)
        idx += 1
    return tuple(out)


def validate_latex_python(latex: str) -> str | None:
    """Fast pure-Python structural check matching QuestionPrompt math-mode rules."""
    if not latex:
        return None
    for ch in _CTRL_CORRUPTION_CHARS:
        if ch in latex:
            return f"contains raw control character {ch!r} (likely unescaped \\text or \\frac)"
    stripped = latex.strip()
    if stripped in ("None", "nan", "NaN") or "Traceback (most recent call last)" in stripped:
        return f"leaked Python runtime token ({stripped[:32]!r})"

    # Check balanced unescaped curly braces
    depth = 0
    i = 0
    n = len(latex)
    while i < n:
        ch = latex[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return "unbalanced closing '}'"
        i += 1
    if depth != 0:
        return f"unclosed '{{' (depth={depth})"

    n_left = len(_LEFT_DELIM_RE.findall(latex))
    n_right = len(_RIGHT_DELIM_RE.findall(latex))
    if n_left != n_right:
        return f"mismatched \\left ({n_left}) vs \\right ({n_right})"
    return None


def validate_latex_katex_batch(
    snippets: list[str],
    *,
    repo_root: Path | None = None,
) -> tuple[dict[str, str], bool]:
    """Validate unique LaTeX strings against real KaTeX if node + node_modules/katex exist."""
    root = Path(repo_root) if repo_root is not None else ROOT
    katex_dir = root / "node_modules" / "katex"
    if not snippets or not katex_dir.is_dir():
        return {}, False
    node_bin = shutil.which("node")
    if not node_bin:
        return {}, False

    unique = list(dict.fromkeys(s for s in snippets if s))
    if not unique:
        return {}, True

    js = (
        'const fs = require("fs");'
        'const katex = require("./node_modules/katex");'
        'const items = JSON.parse(fs.readFileSync(0, "utf8"));'
        "const errs = {};"
        "for (const s of items) {"
        "  try { katex.renderToString(s, { throwOnError: true, displayMode: false, strict: false }); }"
        "  catch (e) { errs[s] = String(e && e.message ? e.message : e).slice(0, 180); }"
        "}"
        "process.stdout.write(JSON.stringify(errs));"
    )
    try:
        proc = subprocess.run(
            [node_bin, "-e", js],
            input=json.dumps(unique),
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parsed = json.loads(proc.stdout)
            if isinstance(parsed, dict):
                return {str(k): str(v) for k, v in parsed.items()}, True
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass
    return {}, False


def _escape_cell(value: str, limit: int | None = None) -> str:
    cleaned = " ".join((value or "").splitlines()).strip()
    if limit is not None and len(cleaned) > limit:
        cleaned = cleaned[: limit - 1] + "…"
    return cleaned.replace("|", "\\|").replace("`", "'")


def _escape_gfm_prose(text: str) -> str:
    """Convert LaTeX text-mode content into GFM table-safe prose."""
    out = text
    out = out.replace(r"\%", "%").replace(r"\&", "&").replace(r"\#", "#")
    out = out.replace(r"\_", "_").replace(r"\{", "{").replace(r"\}", "}")
    out = re.sub(r"\\[,;:! ]", " ", out)
    out = out.replace(r"\$", "__ESCAPED_DOLLAR__")
    out = out.replace("$", r"\$")
    out = out.replace("__ESCAPED_DOLLAR__", r"\$")
    out = out.replace("|", r"\|").replace("<", "&lt;").replace(">", "&gt;")
    out = out.replace("`", "'")
    return out


def _clean_gfm_math(math_expr: str) -> str:
    """Make a LaTeX math expression safe for GitHub GFM ``$...$`` inside a table cell."""
    expr = math_expr.strip()
    if not expr:
        return ""
    # Replace pipe tokens with LaTeX commands so Markdown table parsing never splits the cell.
    expr = expr.replace(r"\|", r"\Vert ")
    expr = re.sub(r"(?<!\\)\|", r"\\vert ", expr)
    # Collapse consecutive spaces introduced by replacements.
    expr = re.sub(r" {2,}", " ", expr).strip()
    return expr


def _find_matching_brace(s: str, open_idx: int) -> int:
    """Return index of '}' matching s[open_idx] == '{', or -1 if unbalanced."""
    if open_idx >= len(s) or s[open_idx] != "{":
        return -1
    depth = 0
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def render_latex_for_gfm(latex: str, *, fallback_text: str = "") -> str:
    """Render LaTeX as GitHub-flavored Markdown with live inline ``$...$`` math.

    Top-level ``\\text{...}`` / ``\\textrm{...}`` blocks are unwrapped into normal
    prose so long word problems wrap naturally inside PR comment tables, while
    all mathematical expressions render with GitHub's native LaTeX renderer.
    Never truncates the prompt or answer.
    """
    cleaned = " ".join((latex or "").splitlines()).strip()
    if not cleaned:
        return _escape_gfm_prose(" ".join((fallback_text or "").splitlines()).strip())

    # If the LaTeX itself is structurally broken, show it raw instead of corrupting the table.
    if validate_latex_python(cleaned) is not None:
        return f"`{_escape_cell(cleaned)}`"

    chunks: list[tuple[str, str]] = []  # ("text" | "math", content)
    buf: list[str] = []
    i = 0
    n = len(cleaned)
    brace_depth = 0
    paren_depth = 0
    bracket_depth = 0
    env_depth = 0

    def _flush_math() -> None:
        if buf:
            chunks.append(("math", "".join(buf)))
            buf.clear()

    while i < n:
        ch = cleaned[i]
        if ch == "\\":
            # Track \begin{...} and \end{...} so text inside environments stays in math mode.
            if cleaned.startswith(r"\begin{", i):
                end_b = _find_matching_brace(cleaned, i + 6)
                if end_b != -1:
                    env_depth += 1
                    buf.append(cleaned[i : end_b + 1])
                    i = end_b + 1
                    continue
            if cleaned.startswith(r"\end{", i):
                end_b = _find_matching_brace(cleaned, i + 4)
                if end_b != -1:
                    env_depth = max(0, env_depth - 1)
                    buf.append(cleaned[i : end_b + 1])
                    i = end_b + 1
                    continue

            # Unwrap top-level \text{...} / \textrm{...} into prose so GitHub wraps lines cleanly.
            if brace_depth == 0 and paren_depth == 0 and bracket_depth == 0 and env_depth == 0:
                for cmd in (r"\text", r"\textrm"):
                    if cleaned.startswith(cmd, i):
                        after = i + len(cmd)
                        while after < n and cleaned[after] == " ":
                            after += 1
                        if after < n and cleaned[after] == "{":
                            close_idx = _find_matching_brace(cleaned, after)
                            if close_idx != -1:
                                _flush_math()
                                chunks.append(("text", cleaned[after + 1 : close_idx]))
                                i = close_idx + 1
                                break
                else:
                    buf.append(cleaned[i : i + 2])
                    i += 2
                continue

            buf.append(cleaned[i : i + 2])
            i += 2
            continue

        if ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth = max(0, brace_depth - 1)
        elif ch == "(":
            paren_depth += 1
        elif ch == ")":
            paren_depth = max(0, paren_depth - 1)
        elif ch == "[":
            bracket_depth += 1
        elif ch == "]":
            bracket_depth = max(0, bracket_depth - 1)

        buf.append(ch)
        i += 1

    _flush_math()

    rendered_parts: list[str] = []
    for kind, content in chunks:
        if kind == "text":
            rendered_parts.append(_escape_gfm_prose(content))
            continue
        if not content.strip():
            rendered_parts.append(" " if content else "")
            continue
        if _PURE_PUNCT_RE.match(content):
            rendered_parts.append(_escape_gfm_prose(content))
            continue
        lead_space = " " if content[0].isspace() else ""
        trail_space = " " if content[-1].isspace() else ""
        math_body = _clean_gfm_math(content)
        if not math_body:
            rendered_parts.append(" ")
            continue
        # Separate trailing sentence punctuation outside $...$ so prose flows naturally.
        trailing_punct = ""
        if len(math_body) > 1 and math_body[-1] in ".?!," and not math_body.endswith(r"\."):
            trailing_punct = math_body[-1]
            math_body = math_body[:-1].rstrip()
        if math_body:
            rendered_parts.append(f"{lead_space}${math_body}${trailing_punct}{trail_space}")
        else:
            rendered_parts.append(f"{lead_space}{trailing_punct}{trail_space}")

    joined = "".join(rendered_parts)
    joined = re.sub(r" {2,}", " ", joined).strip()
    return joined


def prompt_skeleton(prompt: str) -> str:
    """Normalize numeric literals/fractions in a prompt into ``#`` to spot madlib collapse."""
    s = _SKEL_FRAC_RE.sub(r"\\frac{#}{#}", prompt or "")
    s = _SKEL_NUM_RE.sub("#", s)
    s = _SKEL_WS_RE.sub(" ", s).strip().lower()
    return s


def _question_visual_fingerprint(question: Any) -> str:
    """Include diagram/graph metadata so distinct visual problems with identical stems count as distinct."""
    meta = getattr(question, "metadata", None)
    if not isinstance(meta, dict):
        return ""
    hasher = None
    for key in (
        "diagram_svg",
        "diagram_spec",
        "graph_spec",
        "answer_graph_spec",
        "number_line_spec",
        "answer_number_line_spec",
        "svg",
        "diagram",
        "graph",
        "chart",
        "number_line",
    ):
        val = meta.get(key)
        if not val:
            continue
        if hasher is None:
            hasher = hashlib.sha256()
        hasher.update(key.encode("utf-8"))
        hasher.update(b"=")
        if isinstance(val, str):
            hasher.update(val.encode("utf-8"))
        else:
            hasher.update(json.dumps(val, sort_keys=True, default=str).encode("utf-8"))
        hasher.update(b"\x00")
    return hasher.hexdigest()[:12] if hasher is not None else ""


def _has_fake_metric_padding(question: Any) -> bool:
    meta = getattr(question, "metadata", None)
    if not isinstance(meta, dict):
        return False
    if "cost_pad" in meta:
        return True
    spend = meta.get("cost_spend")
    return isinstance(spend, dict) and "cost_pad" in spend


def _quiet_generate(generate_fn: Any, type_id: str, settings: dict[str, Any]) -> list[Any]:
    prev = os.environ.get("QE_LOG_GENERATED")
    os.environ["QE_LOG_GENERATED"] = "0"
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return generate_fn(type_id, settings)
    finally:
        if prev is None:
            os.environ.pop("QE_LOG_GENERATED", None)
        else:
            os.environ["QE_LOG_GENERATED"] = prev


def _render_type_markdown(
    type_id: str,
    rows: list[str],
    hard_issues: list[str],
    soft_warnings: list[str],
    *,
    seed_salt: str,
    difficulties: tuple[int, ...],
    num_seeds: int,
    katex_checked: bool,
    skeleton_summary: str = "",
) -> str:
    if hard_issues:
        status_line = "Structural check: **FAIL** — " + "; ".join(hard_issues)
        if soft_warnings:
            status_line += " *(Warnings: " + "; ".join(soft_warnings) + ")*"
    elif soft_warnings:
        status_line = "Structural check: **WARN** — " + "; ".join(soft_warnings)
    else:
        status_line = "Structural check: **PASS** (all prompts/answers valid, deterministic, and varied)."

    d_list = ", ".join(str(d) for d in difficulties)
    meta_parts: list[str] = []
    if seed_salt:
        meta_parts.append(f"Audit seed salt: `{seed_salt}`")
    if d_list:
        meta_parts.append(f"D ladder: `{d_list}`")
    if seed_salt:
        meta_parts.append(f"{num_seeds} rotating seeds/D")
        meta_parts.append(f"KaTeX={'yes' if katex_checked else 'python-fallback'}")
    if skeleton_summary:
        meta_parts.append(f"Skeleton diversity: {skeleton_summary}")
    salt_note = f"_{' | '.join(meta_parts)}_\n\n" if meta_parts else ""
    return "\n".join(
        [
            f"#### `{type_id}`",
            "",
            salt_note + status_line,
            "",
            "| D | Seed | Prompt | Answer | Effort |",
            "|---:|---:|---|---|---:|",
            *rows,
            "",
        ]
    )


def _audit_type_core(
    type_id: str,
    difficulties: tuple[int, ...] | None = DEFAULT_DIFFICULTIES,
    seeds: tuple[int, ...] | None = None,
    *,
    seed_salt: str = "",
    jitter_d: bool = False,
    num_seeds: int = STRICT_NUM_SEEDS,
    display_seeds: int = STRICT_DISPLAY_SEEDS,
    fail_on_flat_effort: bool = False,
    generate_fn: Any,
    registered_types: Any,
    effort_fn: Any,
) -> dict[str, Any]:
    hard_issues: list[str] = []
    soft_warnings: list[str] = []

    if difficulties is None:
        resolved_diffs = (
            derive_audit_difficulties(seed_salt, type_id)
            if (jitter_d and seed_salt)
            else DEFAULT_DIFFICULTIES
        )
    else:
        resolved_diffs = tuple(int(d) for d in difficulties)

    if type_id not in registered_types:
        hard_issues.append(f"Unknown `type_id`: `{type_id}`")
        md = f"#### `{type_id}`\n\n> Unknown `type_id` (not registered in `QUESTION_TYPES`).\n"
        return {
            "unknown": True,
            "result": TypeAuditResult(
                type_id=type_id,
                markdown=md,
                hard_issues=hard_issues,
                seed_salt=seed_salt,
                difficulties=resolved_diffs,
            ),
        }

    repro_target_d = resolved_diffs[1] if len(resolved_diffs) > 1 else resolved_diffs[0]
    repro_checked = False

    import inspect

    try:
        _eff_params = inspect.signature(effort_fn).parameters
        _effort_takes_meta = ("metadata" in _eff_params) or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in _eff_params.values()
        )
    except (TypeError, ValueError):
        _effort_takes_meta = False

    rows: list[str] = []
    empty_prompt_count = 0
    missing_answer_count = 0
    cost_pad_count = 0
    latex_snippets: list[str] = []
    latex_owners: dict[str, str] = {}
    efforts_by_d: dict[int, list[float]] = {}
    skeletons_by_d: dict[int, set[str]] = {}
    skeleton_counts_summary: list[str] = []
    topic_seen_forms: set[str] = set()
    deferred_probe_conc: list[tuple[int, str, int, int]] = []

    for d in resolved_diffs:
        d_seeds = (
            seeds
            if seeds is not None
            else (
                derive_audit_seeds(seed_salt, type_id, d, count=num_seeds)
                if seed_salt
                else DEFAULT_SEEDS
            )
        )
        d_signatures: set[tuple[str, str, str]] = set()
        d_skeletons: set[str] = set()
        d_visual_fps: set[str] = set()
        d_used_forms: dict[str, int] = {}
        d_used_contexts: dict[str, set[str]] = {}
        d_form_ids: list[str] = []
        d_compositional_count = 0
        d_valid = 0

        for s_idx, seed in enumerate(d_seeds):
            settings: dict[str, Any] = {
                "difficulty": d,
                "seed": seed,
                "count": 1,
                "include_answer_key": True,
                "_batch_used_forms": d_used_forms,
                "_batch_used_contexts": d_used_contexts,
            }
            show_row = (seeds is not None) or (not seed_salt) or (s_idx < display_seeds)

            if not repro_checked and d == repro_target_d and s_idx == 0:
                settings_for_repro = {
                    "difficulty": d,
                    "seed": seed,
                    "count": 1,
                    "include_answer_key": True,
                    "_batch_used_forms": {},
                    "_batch_used_contexts": {},
                }
            else:
                settings_for_repro = None

            try:
                qs = _quiet_generate(generate_fn, type_id, settings)
            except Exception as exc:  # noqa: BLE001
                hard_issues.append(f"`{type_id}` D={d} seed={seed} raised `{type(exc).__name__}: {exc}`")
                rows.append(f"| {d} | {seed} | ERROR: `{_escape_cell(str(exc))}` | — | — |")
                continue

            if not qs:
                hard_issues.append(f"`{type_id}` D={d} seed={seed} returned 0 questions")
                rows.append(f"| {d} | {seed} | *(empty)* | — | — |")
                continue

            q = qs[0]
            prompt_latex = (q.prompt_latex or "").strip()
            prompt_text = (q.prompt_text or "").strip()
            prompt = prompt_latex or prompt_text
            answer_latex = (q.answer_latex or "").strip()
            vis_fp = _question_visual_fingerprint(q)
            sig = (prompt, answer_latex, vis_fp)
            meta = getattr(q, "metadata", None)
            if isinstance(meta, dict):
                fid = str(meta.get("form_id") or "").strip()
                if fid:
                    d_form_ids.append(fid)
                    topic_seen_forms.add(fid)
                    if "compositional_effort" in meta:
                        d_compositional_count += 1

            # Re-run the first draw at repro_target_d once to verify seed determinism (1 extra draw, not 2)
            if not repro_checked and d == repro_target_d and s_idx == 0 and settings_for_repro is not None:
                repro_checked = True
                try:
                    qs_rep = _quiet_generate(generate_fn, type_id, settings_for_repro)
                    if qs_rep:
                        q_rep = qs_rep[0]
                        sig_rep = (
                            (q_rep.prompt_latex or q_rep.prompt_text or "").strip(),
                            (q_rep.answer_latex or "").strip(),
                            _question_visual_fingerprint(q_rep),
                        )
                        if sig_rep != sig:
                            hard_issues.append(
                                f"`{type_id}` is non-deterministic for `(D={d}, seed={seed})` (unseeded global `random` leak)"
                            )
                except Exception:  # noqa: BLE001
                    pass

            row_errored = False
            if not prompt:
                empty_prompt_count += 1
                row_errored = True
            if not answer_latex:
                missing_answer_count += 1
                row_errored = True
            if _has_fake_metric_padding(q):
                cost_pad_count += 1
                row_errored = True

            if prompt_latex:
                latex_snippets.append(prompt_latex)
                latex_owners.setdefault(prompt_latex, f"D={d} seed={seed} prompt")
            if answer_latex:
                latex_snippets.append(answer_latex)
                latex_owners.setdefault(answer_latex, f"D={d} seed={seed} answer")

            if prompt:
                d_valid += 1
                d_signatures.add(sig)
                d_skeletons.add(prompt_skeleton(prompt))
                if vis_fp:
                    d_visual_fps.add(vis_fp)

            try:
                if _effort_takes_meta:
                    effort_val, _ = effort_fn(type_id, prompt, answer_latex, metadata=meta)
                else:
                    effort_val, _ = effort_fn(type_id, prompt, answer_latex)
            except Exception as exc:  # noqa: BLE001
                hard_issues.append(
                    f"`{type_id}` D={d} seed={seed} effort scorer raised `{type(exc).__name__}: {exc}`"
                )
                effort_val = None
                row_errored = True
            if effort_val is not None:
                efforts_by_d.setdefault(int(d), []).append(float(effort_val))
            effort_str = f"{effort_val:.2f}" if effort_val is not None else "n/a"

            if show_row or row_errored:
                prompt_cell = render_latex_for_gfm(prompt_latex, fallback_text=prompt_text)
                answer_cell = render_latex_for_gfm(answer_latex)
                rows.append(
                    f"| {d} | {seed} | {prompt_cell} | {answer_cell} | {effort_str} |"
                )

        # Coincidence-tolerant variety checks per D (+ strict compositional checks)
        n_unique = len(d_signatures)
        n_skel = len(d_skeletons)
        is_visual_varied = len(d_visual_fps) >= max(2, d_valid - 1)
        is_compositional = d_compositional_count > 0
        if d_valid > 0:
            skeletons_by_d[d] = d_skeletons
            skeleton_counts_summary.append(f"D={d}:{n_skel}/{d_valid}")

        if d_valid >= 4:
            if d >= 5 and n_unique == 1:
                hard_issues.append(
                    f"`{type_id}` D={d} stuck on 1 identical question across all {d_valid} seeds"
                )
            elif is_compositional and d >= 4 and not is_visual_varied and n_unique < d_valid:
                hard_issues.append(
                    f"`{type_id}` D={d} produced {d_valid - n_unique} verbatim duplicate draw(s) across {d_valid} seeds (narrow parameter pool)"
                )
            elif d >= 10 and n_unique < 3:
                soft_warnings.append(
                    f"`{type_id}` D={d} low variety ({n_unique}/{d_valid} distinct draws)"
                )
            elif d == 0 and n_unique == 1:
                soft_warnings.append(
                    f"`{type_id}` D=0 produced 1 distinct draw across {d_valid} seeds"
                )

            if is_compositional and d >= 5 and d_valid >= 5 and len(d_form_ids) == d_valid:
                top_form, top_count = Counter(d_form_ids).most_common(1)[0]
                if top_count >= 4:
                    hard_issues.append(
                        f"`{type_id}` D={d} form concentration collapse: form `{top_form}` took {top_count}/{d_valid} draws"
                    )

            # Soft-only skeleton collapse diagnostic for the Reviewer (never a hard CI failure).
            if not is_visual_varied and n_unique > 1:
                if d >= 5 and n_skel == 1:
                    soft_warnings.append(
                        f"`{type_id}` D={d} madlib skeleton collapse (1/{d_valid} distinct prompt skeletons — numbers-only variation)"
                    )
                elif d >= 10 and d_valid >= 5 and n_skel <= 2:
                    soft_warnings.append(
                        f"`{type_id}` D={d} low structural skeleton diversity ({n_skel}/{d_valid} distinct prompt skeletons)"
                    )
        elif d_valid >= 2 and n_unique < d_valid:
            soft_warnings.append(
                f"`{type_id}` D={d} had {d_valid - n_unique} duplicate draw(s) across {d_valid} seeds"
            )

        # 16-draw independent probe for compositional generators at D >= 5
        if is_compositional and d >= 5 and seed_salt:
            probe_seeds = derive_audit_seeds(f"{seed_salt}:probe", type_id, d, count=16)
            probe_pairs: list[tuple[str, str, str]] = []
            probe_fids: list[str] = []
            probe_sub_pairs: dict[str, list[tuple[str, str, str]]] = {}
            for p_seed in probe_seeds:
                try:
                    p_qs = _quiet_generate(
                        generate_fn,
                        type_id,
                        {"difficulty": d, "seed": p_seed, "count": 1, "include_answer_key": True},
                    )
                except Exception:  # noqa: BLE001
                    continue
                if not p_qs:
                    continue
                pq = p_qs[0]
                pp = (pq.prompt_latex or pq.prompt_text or "").strip()
                pa = (pq.answer_latex or "").strip()
                pv = _question_visual_fingerprint(pq)
                p_sig = (pp, pa, pv)
                probe_pairs.append(p_sig)
                p_meta = getattr(pq, "metadata", None)
                if isinstance(p_meta, dict):
                    pfid = str(p_meta.get("form_id") or "").strip()
                    psub = str(p_meta.get("sub_form") or pfid).strip()
                    if pfid:
                        probe_fids.append(pfid)
                        topic_seen_forms.add(pfid)
                    if psub:
                        probe_sub_pairs.setdefault(psub, []).append(p_sig)
            if len(probe_fids) == 16:
                p_top_f, p_top_c = Counter(probe_fids).most_common(1)[0]
                if p_top_c > 10:
                    deferred_probe_conc.append((d, p_top_f, p_top_c, len(probe_fids)))
            if d >= 10 and len(probe_pairs) == 16:
                if len(set(probe_pairs)) < 11 and not is_visual_varied:
                    hard_issues.append(
                        f"`{type_id}` D={d} narrow parameter pool in 16-draw probe (only {len(set(probe_pairs))}/16 distinct questions)"
                    )
                for psub, pairs in probe_sub_pairs.items():
                    if len(pairs) >= 4 and len(set(pairs)) <= 2 and not is_visual_varied:
                        hard_issues.append(
                            f"`{type_id}` D={d} sub-form `{psub}` collapsed in 16-draw probe ({len(set(pairs))}/{len(pairs)} distinct questions)"
                        )

    if len(topic_seen_forms) > 1:
        for pd, pfid, pcnt, ptot in deferred_probe_conc:
            hard_issues.append(
                f"`{type_id}` D={pd} form concentration > 62.5% over {ptot} independent draws (`{pfid}`: {pcnt}/{ptot})"
            )

    # Cross-D adjacent skeleton overlap diagnostic (soft warning only).
    for d_prev, d_curr in zip(resolved_diffs, resolved_diffs[1:]):
        if d_prev < 5:
            continue
        sk_prev = skeletons_by_d.get(d_prev)
        sk_curr = skeletons_by_d.get(d_curr)
        if sk_prev and sk_curr and sk_prev == sk_curr and len(sk_curr) <= 2:
            soft_warnings.append(
                f"`{type_id}` adjacent D={d_prev} and D={d_curr} share identical prompt skeleton set ({len(sk_curr)} template(s))"
            )

    if empty_prompt_count:
        hard_issues.append(f"`{type_id}` had {empty_prompt_count} empty prompt(s)")
    if missing_answer_count:
        hard_issues.append(f"`{type_id}` had {missing_answer_count} missing answer key(s)")
    if cost_pad_count:
        hard_issues.append(f"`{type_id}` used prohibited `cost_pad` metadata on {cost_pad_count} draw(s)")

    seen_py_err: set[str] = set()
    unique_snippets = list(dict.fromkeys(latex_snippets))
    for snip in unique_snippets:
        py_err = validate_latex_python(snip)
        if py_err and snip not in seen_py_err:
            seen_py_err.add(snip)
            hard_issues.append(f"`{type_id}` invalid LaTeX at {latex_owners.get(snip, '?')}: {py_err}")

    all_efforts = [v for vals in efforts_by_d.values() for v in vals]
    if len(efforts_by_d) >= 2 and all_efforts and max(all_efforts) <= min(all_efforts):
        msg = f"`{type_id}` effort score is flat ({min(all_efforts):.2f} → {max(all_efforts):.2f}) across D ladder"
        if fail_on_flat_effort:
            hard_issues.append(msg)
        else:
            soft_warnings.append(msg)

    return {
        "unknown": False,
        "type_id": type_id,
        "rows": rows,
        "hard_issues": hard_issues,
        "soft_warnings": soft_warnings,
        "latex_snippets": [s for s in unique_snippets if s not in seen_py_err],
        "latex_owners": latex_owners,
        "seed_salt": seed_salt,
        "difficulties": resolved_diffs,
        "num_seeds": num_seeds,
        "skeleton_summary": ", ".join(skeleton_counts_summary),
    }


def _finalize_core(core: dict[str, Any], katex_errs: dict[str, str], katex_checked: bool) -> TypeAuditResult:
    if core.get("unknown"):
        return core["result"]
    type_id = core["type_id"]
    hard_issues = list(core["hard_issues"])
    soft_warnings = list(core["soft_warnings"])
    latex_owners = core["latex_owners"]
    for snip in core["latex_snippets"]:
        k_err = katex_errs.get(snip)
        if k_err:
            hard_issues.append(
                f"`{type_id}` KaTeX parse error at {latex_owners.get(snip, '?')}: {k_err}"
            )
    md = _render_type_markdown(
        type_id,
        core["rows"],
        hard_issues,
        soft_warnings,
        seed_salt=core["seed_salt"],
        difficulties=core["difficulties"],
        num_seeds=core["num_seeds"],
        katex_checked=katex_checked,
        skeleton_summary=core.get("skeleton_summary", ""),
    )
    return TypeAuditResult(
        type_id=type_id,
        markdown=md,
        hard_issues=hard_issues,
        soft_warnings=soft_warnings,
        seed_salt=core["seed_salt"],
        difficulties=core["difficulties"],
        katex_checked=katex_checked,
    )


def audit_types_batch(
    type_ids: list[str],
    *,
    difficulties: tuple[int, ...] | None = DEFAULT_DIFFICULTIES,
    seeds: tuple[int, ...] | None = None,
    seed_salt: str = "",
    jitter_d: bool = False,
    num_seeds: int = STRICT_NUM_SEEDS,
    display_seeds: int = STRICT_DISPLAY_SEEDS,
    fail_on_flat_effort: bool = False,
    repo_root: Path | None = None,
    generate_fn: Any | None = None,
    registered_types: Any | None = None,
    effort_fn: Any | None = None,
    katex_batch_fn: Any | None = None,
) -> list[TypeAuditResult]:
    """Audit multiple types using ONE shared Node/KaTeX validation subprocess."""
    if generate_fn is None or registered_types is None or effort_fn is None:
        import question_engine.types  # noqa: F401
        from question_engine.api.handler import _generate_for_type
        from question_engine.core.base import QUESTION_TYPES
        from question_engine.ml.effort import score_effort

        generate_fn = _generate_for_type if generate_fn is None else generate_fn
        registered_types = QUESTION_TYPES if registered_types is None else registered_types
        effort_fn = score_effort if effort_fn is None else effort_fn

    cores = [
        _audit_type_core(
            tid,
            difficulties=difficulties,
            seeds=seeds,
            seed_salt=seed_salt,
            jitter_d=jitter_d,
            num_seeds=num_seeds,
            display_seeds=display_seeds,
            fail_on_flat_effort=fail_on_flat_effort,
            generate_fn=generate_fn,
            registered_types=registered_types,
            effort_fn=effort_fn,
        )
        for tid in type_ids
    ]

    all_snippets: list[str] = []
    for c in cores:
        if not c.get("unknown"):
            all_snippets.extend(c["latex_snippets"])

    if katex_batch_fn is not None:
        katex_errs, katex_checked = katex_batch_fn(all_snippets, repo_root=repo_root)
    else:
        katex_errs, katex_checked = validate_latex_katex_batch(all_snippets, repo_root=repo_root)

    return [_finalize_core(c, katex_errs, katex_checked) for c in cores]


def audit_type_report(
    type_id: str,
    difficulties: tuple[int, ...] | None = DEFAULT_DIFFICULTIES,
    seeds: tuple[int, ...] | None = None,
    *,
    seed_salt: str = "",
    jitter_d: bool = False,
    num_seeds: int = STRICT_NUM_SEEDS,
    display_seeds: int = STRICT_DISPLAY_SEEDS,
    fail_on_flat_effort: bool = False,
    repo_root: Path | None = None,
    generate_fn: Any | None = None,
    registered_types: Any | None = None,
    effort_fn: Any | None = None,
) -> TypeAuditResult:
    """Audit one ``type_id`` across difficulties and fixed or rotating seeds."""
    return audit_types_batch(
        [type_id],
        difficulties=difficulties,
        seeds=seeds,
        seed_salt=seed_salt,
        jitter_d=jitter_d,
        num_seeds=num_seeds,
        display_seeds=display_seeds,
        fail_on_flat_effort=fail_on_flat_effort,
        repo_root=repo_root,
        generate_fn=generate_fn,
        registered_types=registered_types,
        effort_fn=effort_fn,
    )[0]


def render_type_report(
    type_id: str,
    difficulties: tuple[int, ...] = DEFAULT_DIFFICULTIES,
    seeds: tuple[int, ...] = DEFAULT_SEEDS,
) -> tuple[str, list[str]]:
    """Backwards-compatible 2-seed report renderer returning (markdown, issues)."""
    res = audit_type_report(type_id, difficulties=difficulties, seeds=seeds)
    return res.markdown, res.all_issues


def _slice_label(idx: int) -> str:
    if idx < 26:
        return f"Slice {chr(ord('A') + idx)}"
    return f"Slice {idx + 1}"


def _normalize_slice_name(raw: str, valid_labels: set[str]) -> str:
    s = str(raw or "").strip()
    if s in valid_labels:
        return s
    upper = s.upper()
    for lbl in valid_labels:
        if lbl.upper() == upper:
            return lbl
        suffix = lbl.replace("Slice ", "").strip().upper()
        if upper == suffix or upper == f"SLICE_{suffix}" or upper == f"SLICE{suffix}":
            return lbl
    return s


def build_blind_review_packet(
    type_ids: list[str],
    *,
    seed_salt: str,
    num_seeds: int = STRICT_NUM_SEEDS,
    difficulties: tuple[int, ...] | None = None,
    generate_fn: Any | None = None,
    registered_types: Any | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build an unlabeled, randomly shuffled Comparative Judgment packet for Reviewers.

    Strips all ``D`` values, ``Effort`` scores, ``Seed`` IDs, and ``form_id`` labels
    so the Reviewer cannot anchor on difficulty labels when ranking slices easiest -> hardest.
    Returns ``(blind_markdown, answer_key)``.
    """
    if generate_fn is None or registered_types is None:
        import question_engine.types  # noqa: F401
        from question_engine.api.handler import _generate_for_type
        from question_engine.core.base import QUESTION_TYPES

        generate_fn = _generate_for_type if generate_fn is None else generate_fn
        registered_types = QUESTION_TYPES if registered_types is None else registered_types

    md_parts: list[str] = [
        "# Blind Comparative Judgment Sample Packet",
        "",
        "All `D` labels, `Effort` scores, seeds, and internal `form_id` names have been stripped and slice order has been randomly shuffled.",
        "For each topic below, solve the questions cold and rank the slices strictly from **easiest to hardest**.",
        "",
    ]
    answer_key: dict[str, Any] = {}

    for tid in type_ids:
        if tid not in registered_types:
            md_parts.append(f"## Topic: `{tid}`\n\n> Unknown `type_id`.\n")
            continue

        diffs = (
            tuple(sorted(int(x) for x in difficulties))
            if difficulties is not None
            else derive_audit_difficulties(seed_salt, tid)
        )
        n_slices = len(diffs)
        labels = [_slice_label(i) for i in range(n_slices)]
        perm = list(range(n_slices))
        shuffle_digest = hashlib.sha256(f"{seed_salt}:{tid}:blind_order".encode("utf-8")).digest()
        shuffle_rng = random.Random(int.from_bytes(shuffle_digest[:8], "big"))
        if n_slices >= 2:
            for _ in range(8):
                shuffle_rng.shuffle(perm)
                if perm != list(range(n_slices)):
                    break
            if perm == list(range(n_slices)):
                perm[0], perm[1] = perm[1], perm[0]

        slice_to_d: dict[str, int] = {}
        md_parts.append(f"## Topic: `{tid}`")
        md_parts.append("")
        md_parts.append(f"Rank these {n_slices} shuffled slices from easiest to hardest: `{'`, `'.join(labels)}`.")
        md_parts.append("")

        for lbl, d_idx in zip(labels, perm):
            d = int(diffs[d_idx])
            slice_to_d[lbl] = d
            seeds = derive_audit_seeds(seed_salt, tid, d, count=num_seeds)
            used_forms: dict[str, int] = {}
            used_contexts: dict[str, set[str]] = {}
            md_parts.append(f"### {lbl}")
            md_parts.append("")
            md_parts.append("| # | Prompt | Answer |")
            md_parts.append("|---:|---|---|")
            for idx, seed in enumerate(seeds, start=1):
                settings = {
                    "difficulty": d,
                    "seed": seed,
                    "count": 1,
                    "include_answer_key": True,
                    "_batch_used_forms": used_forms,
                    "_batch_used_contexts": used_contexts,
                }
                try:
                    qs = _quiet_generate(generate_fn, tid, settings)
                except Exception as exc:  # noqa: BLE001
                    md_parts.append(f"| {idx} | ERROR: `{_escape_cell(str(exc))}` | — |")
                    continue
                if not qs:
                    md_parts.append(f"| {idx} | *(empty)* | — |")
                    continue
                q = qs[0]
                p_cell = render_latex_for_gfm(q.prompt_latex or "", fallback_text=q.prompt_text or "")
                a_cell = render_latex_for_gfm(q.answer_latex or "")
                md_parts.append(f"| {idx} | {p_cell} | {a_cell} |")
            md_parts.append("")

        expected_order = sorted(labels, key=lambda l: (slice_to_d[l], l))
        answer_key[tid] = {
            "slice_to_d": slice_to_d,
            "expected_order": expected_order,
            "difficulties": list(diffs),
        }

    return "\n".join(md_parts).strip() + "\n", answer_key


def verify_blind_slice_ranking(
    predicted_order: list[str],
    expected_order: list[str],
    slice_to_d: Mapping[str, int],
    *,
    min_inversion_delta_d: int = 4,
) -> dict[str, Any]:
    """Deterministically verify Reviewer blind ranking against hidden true D order."""
    valid_labels = set(expected_order)
    pred_norm = [_normalize_slice_name(x, valid_labels) for x in (predicted_order or [])]
    if len(pred_norm) != len(expected_order) or set(pred_norm) != valid_labels:
        return {
            "passed": False,
            "tau": -1.0,
            "inversions": [
                {
                    "error": f"predicted_order {pred_norm!r} is not a valid permutation of {list(expected_order)!r}"
                }
            ],
            "expected_order": list(expected_order),
            "predicted_order": pred_norm,
        }

    concordant = 0
    discordant = 0
    inversions: list[dict[str, Any]] = []
    n = len(pred_norm)
    for i in range(n):
        for j in range(i + 1, n):
            s_easier = pred_norm[i]
            s_harder = pred_norm[j]
            d_easier = int(slice_to_d[s_easier])
            d_harder = int(slice_to_d[s_harder])
            if d_easier < d_harder:
                concordant += 1
            elif d_easier > d_harder:
                discordant += 1
                if d_easier - d_harder >= min_inversion_delta_d:
                    inversions.append(
                        {
                            "ranked_easier": s_easier,
                            "ranked_harder": s_harder,
                            "easier_true_d": d_easier,
                            "harder_true_d": d_harder,
                            "delta_d": d_easier - d_harder,
                        }
                    )
    total_pairs = concordant + discordant
    tau = ((concordant - discordant) / total_pairs) if total_pairs > 0 else 1.0
    return {
        "passed": len(inversions) == 0 and tau >= 0.6,
        "tau": round(tau, 3),
        "inversions": inversions,
        "expected_order": list(expected_order),
        "predicted_order": pred_norm,
    }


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
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Use stratified jittered D + rotating audit seeds, check determinism/LaTeX/variety, and exit 1 on hard issues.",
    )
    parser.add_argument(
        "--seed-salt",
        default="",
        help="Salt for deriving rotating seeds and jittered D values (commit SHA, custom string, or 'random').",
    )
    parser.add_argument(
        "--difficulties",
        default="",
        help="Explicit comma-separated D values (overrides stratified jittered D).",
    )
    parser.add_argument(
        "--fixed-d",
        action="store_true",
        help="Disable stratified D jitter under --strict and use fixed D = 0,5,10,15,20,25.",
    )
    parser.add_argument(
        "--num-seeds",
        type=int,
        default=0,
        help=f"Seeds evaluated and displayed per D when rotating seeds are active (default {STRICT_NUM_SEEDS}).",
    )
    parser.add_argument(
        "--fail-on-flat-effort",
        action="store_true",
        help="Treat flat score_effort across the D ladder as a hard failure under --strict.",
    )
    parser.add_argument(
        "--blind-review",
        action="store_true",
        help="Generate an unlabeled, randomly shuffled Slice A..F packet (no D/Effort/form_id) for Comparative Judgment.",
    )
    parser.add_argument(
        "--blind-key-out",
        default="",
        help="Optional JSON output path storing the hidden slice-to-D mapping when --blind-review is active.",
    )
    args = parser.parse_args(argv)

    type_ids: list[str] = []
    if args.types:
        type_ids.extend(t.strip() for t in re.split(r"[,\s]+", args.types) if t.strip())
    if args.pr_body_file:
        body_path = Path(args.pr_body_file)
        if body_path.exists():
            type_ids.extend(parse_sample_types(body_path.read_text(encoding="utf-8")))

    deduped: list[str] = []
    seen: set[str] = set()
    for tid in type_ids:
        if tid not in seen:
            seen.add(tid)
            deduped.append(tid)

    all_hard_issues: list[str] = []

    if not deduped:
        md = (
            "No `<!-- sample-types: ... -->` tag found in the PR description.\n"
            "For question-generation changes, add `<!-- sample-types: <type_id> -->` "
            "to the PR body to auto-generate samples across a stratified D ladder.\n"
        )
    elif args.blind_review:
        salt = resolve_seed_salt(args.seed_salt, strict=True)
        n_seeds = args.num_seeds if args.num_seeds > 0 else STRICT_NUM_SEEDS
        explicit_diffs: tuple[int, ...] | None
        if args.difficulties.strip():
            explicit_diffs = tuple(
                int(x.strip()) for x in re.split(r"[,\s]+", args.difficulties.strip()) if x.strip()
            )
        elif args.fixed_d:
            explicit_diffs = DEFAULT_DIFFICULTIES
        else:
            explicit_diffs = None
        if len(deduped) > MAX_TYPES:
            deduped = deduped[:MAX_TYPES]
        md, answer_key = build_blind_review_packet(
            deduped,
            seed_salt=salt,
            num_seeds=n_seeds,
            difficulties=explicit_diffs,
        )
        if args.blind_key_out:
            Path(args.blind_key_out).write_text(json.dumps(answer_key, indent=2) + "\n", encoding="utf-8")
    else:
        salt = resolve_seed_salt(args.seed_salt, strict=args.strict)
        n_seeds = args.num_seeds if args.num_seeds > 0 else (STRICT_NUM_SEEDS if salt else len(DEFAULT_SEEDS))
        explicit_seeds = None if (salt or args.num_seeds > 0) else DEFAULT_SEEDS
        if not salt and args.num_seeds > 0:
            salt = "custom-count"

        explicit_diffs: tuple[int, ...] | None
        if args.difficulties.strip():
            explicit_diffs = tuple(
                int(x.strip()) for x in re.split(r"[,\s]+", args.difficulties.strip()) if x.strip()
            )
            use_jitter = False
        elif args.fixed_d or not (args.strict or salt):
            explicit_diffs = DEFAULT_DIFFICULTIES
            use_jitter = False
        else:
            explicit_diffs = None
            use_jitter = True

        truncated_note = ""
        if len(deduped) > MAX_TYPES:
            truncated_note = f"\n_Showing first {MAX_TYPES} of {len(deduped)} requested types._\n"
            deduped = deduped[:MAX_TYPES]
        results = audit_types_batch(
            deduped,
            difficulties=explicit_diffs,
            seeds=explicit_seeds,
            seed_salt=salt,
            jitter_d=use_jitter,
            num_seeds=n_seeds,
            display_seeds=n_seeds,
            fail_on_flat_effort=args.fail_on_flat_effort,
        )
        sections = [r.markdown for r in results]
        for r in results:
            all_hard_issues.extend(r.hard_issues)
        md = "\n".join(sections) + truncated_note

    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    else:
        sys.stdout.write(md)

    if args.strict and not args.blind_review and all_hard_issues:
        sys.stderr.write("ci_pr_samples --strict FAILED with hard issues:\n")
        for issue in all_hard_issues:
            sys.stderr.write(f"  - {issue}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
