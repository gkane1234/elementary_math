"""Automated live quality scanner and leverage-ranked backlog builder.

Scans Ready continuous-D catalog topics across a salted difficulty/seed grid,
combines mechanical checks (crashes, blanks, LaTeX validity, seed determinism,
stuck pools, cross-topic chapter collisions, flat effort scores) with
``question_engine.qa.topic_fit.evaluate_topic_fit``, and groups defects by
shared ``generator`` key:

    Leverage(g) = sum_{t in T_g} DefectScore(t) / EffortTier(g)

Outputs:
- ``scripts/output/quality_queue.json`` (read by the Project Improver dashboard)
- Human-readable leaderboard or ready-to-paste ``BACKLOG.md`` blocks (``--markdown``)
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_OUT_PATH = ROOT / "scripts" / "output" / "quality_queue.json"
DEFAULT_DIFFICULTIES: tuple[int, ...] = (0, 6, 15, 25)
STRATIFIED_D_BANDS: tuple[tuple[int, int], ...] = (
    (0, 2),
    (5, 8),
    (12, 16),
    (22, 25),
)
DEFAULT_NUM_SEEDS = 4

DEFECT_WEIGHTS: dict[str, int] = {
    "crash_or_invalid": 10,
    "stuck_pool": 6,
    "chapter_collision": 5,
    "topic_fit_fail": 5,
    "missing_diagram": 5,
    "madlib_collapse": 4,
    "cross_d_skeleton_overlap": 3,
    "low_variety": 3,
    "flat_effort": 3,
    "nondeterministic_seed": 3,
}

_CTRL_CHARS = ("\t", "\x08", "\x0c", "\r")
_LEFT_RE = re.compile(r"\\left(?![A-Za-z])")
_RIGHT_RE = re.compile(r"\\right(?![A-Za-z])")
_WORD_RE = re.compile(r"[A-Za-z]{2,}")


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_seed_salt(seed_salt: str = "", *, cwd: Path | None = None) -> str:
    raw = (seed_salt or "").strip()
    if raw.lower() == "random":
        return f"rand-{uuid.uuid4().hex[:12]}"
    if raw:
        return raw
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
    return "queue-default"


def derive_difficulties(
    seed_salt: str,
    bands: tuple[tuple[int, int], ...] = STRATIFIED_D_BANDS,
) -> tuple[int, ...]:
    """Derive a deterministic stratified jittered D ladder from ``seed_salt``."""
    if not seed_salt:
        return DEFAULT_DIFFICULTIES
    out: list[int] = []
    for idx, (lo, hi) in enumerate(bands):
        span = max(1, hi - lo + 1)
        digest = hashlib.sha256(f"{seed_salt}:queue_d_band:{idx}".encode("utf-8")).digest()
        out.append(lo + (int.from_bytes(digest[:4], "big") % span))
    return tuple(out)


def _is_prose_prompt(prompt: str) -> bool:
    """Return True when a prompt contains narrative/prose wording (not pure symbolic math)."""
    if r"\text{" in prompt or r"\textrm{" in prompt:
        # Exclude tiny connectors like \text{ and } or \text{ or } inside symbolic expressions
        text_blocks = re.findall(r"\\text(?:rm)?\{([^}]*)\}", prompt)
        words = _WORD_RE.findall(" ".join(text_blocks))
        return len(words) >= 6
    return len(_WORD_RE.findall(prompt)) >= 6


def derive_seeds(seed_salt: str, type_id: str, difficulty: int, count: int) -> tuple[int, ...]:
    out: list[int] = []
    seen: set[int] = set()
    idx = 0
    while len(out) < count:
        digest = hashlib.sha256(f"{seed_salt}:{type_id}:{difficulty}:{idx}".encode("utf-8")).digest()
        cand = 1_000 + (int.from_bytes(digest[:4], "big") % 2_000_000_000)
        if cand not in seen:
            seen.add(cand)
            out.append(cand)
        idx += 1
    return tuple(out)


def _check_latex_basic(latex: str) -> str | None:
    if not latex:
        return None
    for ch in _CTRL_CHARS:
        if ch in latex:
            return f"raw control character {ch!r}"
    s = latex.strip()
    if s in ("None", "nan", "NaN") or "Traceback (most recent call last)" in s:
        return f"runtime leak {s[:24]!r}"
    depth = 0
    i = 0
    while i < len(latex):
        ch = latex[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return "unbalanced '}'"
        i += 1
    if depth != 0:
        return "unclosed '{'"
    if len(_LEFT_RE.findall(latex)) != len(_RIGHT_RE.findall(latex)):
        return "mismatched \\left/\\right"
    return None


def _course_prefix(type_id: str) -> str:
    m = re.match(r"^(g6|pa|a1|a2|geo|pc|calc)_", type_id)
    return m.group(1) if m else "a1"


def _load_form_catalog_members(repo_root: Path = ROOT) -> set[str]:
    """Return generator keys / leaf IDs backed by OpenStax form catalog JSONs."""
    cat_dir = repo_root / "question_engine" / "frameworks" / "primitives" / "openstax_form_catalogs"
    members: set[str] = set()
    if not cat_dir.is_dir():
        return members
    for jf in cat_dir.glob("*.json"):
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for form in data.get("forms", []) if isinstance(data, dict) else []:
            if not isinstance(form, dict):
                continue
            for key in ("generator_keys", "leaves"):
                vals = form.get(key)
                if isinstance(vals, list):
                    members.update(str(v) for v in vals if v)
    return members


def _sig_digest(prompt: str, answer: str, vis: str) -> bytes:
    """Compact 16-byte digest for cross-topic collision tracking without holding full prompt strings."""
    h = hashlib.blake2b(digest_size=16)
    h.update(prompt.encode("utf-8"))
    h.update(b"\x00")
    h.update(answer.encode("utf-8"))
    h.update(b"\x00")
    h.update(vis.encode("utf-8"))
    return h.digest()


def _format_backlog_snippet(gen_entry: dict[str, Any]) -> str:
    gen_key = gen_entry["generator"]
    affected = [t["type_id"] for t in gen_entry["affected_topics"]]
    sample_types = affected[:5]
    sample_str = ", ".join(sample_types)
    defect_summary = ", ".join(
        f"{code} ({cnt})" for code, cnt in gen_entry["defect_counts"].items()
    )
    details = []
    for t in gen_entry["affected_topics"][:6]:
        reasons = "; ".join(t["defect_details"][:2])
        details.append(f"`{t['type_id']}` ({reasons})")
    if len(affected) > 6:
        details.append(f"+{len(affected) - 6} more")

    return "\n".join(
        [
            f"- [ ] **Improve `{gen_key}` quality across {len(affected)} topic(s) ({defect_summary})**",
            f"  - **Problem:** Live quality scan flagged `{gen_key}` (leverage `{gen_entry['leverage']}`, score `{gen_entry['total_defect_score']}` / effort `{gen_entry['effort_tier']}`): {', '.join(details)}.",
            f"  - **Scope:** Generator `{gen_key}` and its preset/catalog wiring ({', '.join(f'`{t}`' for t in sample_types)}). Keep changes small and localized; do not wholesale-rewrite unrelated generators.",
            "  - **Acceptance criteria:**",
            f"    - Resolve the flagged defects ({defect_summary}) across arbitrary continuous D (`0..25`) and rotating seeds (avoiding brittle step cutoffs or madlib templates).",
            "    - Add a targeted regression test under `question_engine/tests/`.",
            f"    - Verify cleanly with `scripts/ci_pr_samples.py --types {sample_str} --strict`.",
            f"    - Include `<!-- sample-types: {sample_str} -->` in the draft PR description.",
            f"  <!-- kind: generation --> <!-- sample-types: {sample_str} -->",
        ]
    )


def compute_effort_tier(
    generator_key: str,
    affected_topics: list[dict[str, Any]],
    catalog_backed_ids: set[str],
) -> float:
    all_codes = {code for t in affected_topics for code in t["defects"]}
    if "missing_diagram" in all_codes or generator_key in ("precalc_foundations", "calculus_foundations"):
        return 4.0
    mechanical_only = all_codes <= {"crash_or_invalid", "nondeterministic_seed", "flat_effort"}
    is_catalog_backed = (generator_key in catalog_backed_ids) or any(
        t["type_id"] in catalog_backed_ids for t in affected_topics
    )
    if mechanical_only or is_catalog_backed:
        return 1.0
    return 2.0


def run_quality_scan(
    *,
    entries: list[Any] | None = None,
    difficulties: tuple[int, ...] | None = None,
    jitter_d: bool = True,
    num_seeds: int = DEFAULT_NUM_SEEDS,
    seed_salt: str = "",
    generate_fn: Any | None = None,
    effort_fn: Any | None = None,
    topic_fit_fn: Any | None = None,
    visual_sig_fn: Any | None = None,
    requires_diagram_ids: set[str] | frozenset[str] | None = None,
    catalog_backed_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Scan catalog entries, detect defects, and rank shared generators by leverage."""
    from scripts.ci_pr_samples import prompt_skeleton

    if (
        entries is None
        or generate_fn is None
        or effort_fn is None
        or topic_fit_fn is None
        or visual_sig_fn is None
    ):
        import question_engine.types  # noqa: F401
        from question_engine.api.handler import _generate_for_type
        from question_engine.core.base import QUESTION_TYPES
        from question_engine.core.registry import TYPE_CATALOG
        from question_engine.diagram_readiness import REQUIRES_DIAGRAM_TYPE_IDS
        from question_engine.ml.effort import score_effort
        from question_engine.ml.knob_introspect import has_continuous_difficulty
        from question_engine.qa.topic_fit import evaluate_topic_fit, visual_sig
        from question_engine.type_readiness import type_not_ready

        generate_fn = _generate_for_type if generate_fn is None else generate_fn
        effort_fn = score_effort if effort_fn is None else effort_fn
        topic_fit_fn = evaluate_topic_fit if topic_fit_fn is None else topic_fit_fn
        visual_sig_fn = visual_sig if visual_sig_fn is None else visual_sig_fn
        if requires_diagram_ids is None:
            requires_diagram_ids = REQUIRES_DIAGRAM_TYPE_IDS

        if entries is None:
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

    req_diag = set(requires_diagram_ids or ())
    cat_backed = _load_form_catalog_members() if catalog_backed_ids is None else set(catalog_backed_ids)
    salt = resolve_seed_salt(seed_salt)

    if difficulties is None:
        resolved_diffs = derive_difficulties(salt) if jitter_d else DEFAULT_DIFFICULTIES
    else:
        resolved_diffs = tuple(int(d) for d in difficulties)

    d_low = min(resolved_diffs)
    d_high = max(resolved_diffs)
    repro_target_d = resolved_diffs[1] if len(resolved_diffs) > 1 else resolved_diffs[0]

    topic_records: dict[str, dict[str, Any]] = {}
    chapter_sig_owners: dict[tuple[str, str], dict[bytes, set[str]]] = defaultdict(
        lambda: defaultdict(set)
    )

    # Silence QE_LOG_GENERATED once for the entire sweep (avoids ~10k throwaway debug log builds)
    prev_log = os.environ.get("QE_LOG_GENERATED")
    os.environ["QE_LOG_GENERATED"] = "0"
    null_out = io.StringIO()
    null_err = io.StringIO()

    try:
        with contextlib.redirect_stdout(null_out), contextlib.redirect_stderr(null_err):
            for entry in entries:
                tid = str(entry.id)
                gen_key = str(getattr(entry, "generator", "") or tid)
                category = str(getattr(entry, "category", "") or "uncategorized")
                course = _course_prefix(tid)

                defects: list[str] = []
                details: list[str] = []
                repro_checked = False

                prompts_by_tier: dict[str, list[str]] = {"easy": [], "medium": [], "hard": []}
                answers_by_tier: dict[str, list[str]] = {"easy": [], "medium": [], "hard": []}
                visuals_by_tier: dict[str, list[str]] = {"easy": [], "medium": [], "hard": []}
                errors_by_tier: dict[str, list[str]] = {"easy": [], "medium": [], "hard": []}

                has_crash_or_invalid = False
                has_stuck_pool = False
                has_low_variety = False
                has_madlib_collapse = False
                has_cross_d_overlap = False
                any_visual = False
                efforts: list[float] = []
                efforts_d_seen: set[int] = set()
                skeletons_by_d: dict[int, set[str]] = {}
                visual_varied_by_d: dict[int, bool] = {}

                for d in resolved_diffs:
                    tier = "easy" if d == d_low else ("hard" if d == d_high else "medium")
                    seeds = derive_seeds(salt, tid, d, num_seeds)
                    d_sigs: set[bytes] = set()
                    d_skeletons: set[str] = set()
                    d_visuals: set[str] = set()
                    d_prose_count = 0
                    d_valid = 0

                    for s_idx, seed in enumerate(seeds):
                        settings = {"difficulty": d, "seed": seed, "count": 1, "include_answer_key": True}
                        try:
                            qs = generate_fn(tid, settings)
                        except Exception as exc:  # noqa: BLE001
                            has_crash_or_invalid = True
                            details.append(f"D={d} raised {type(exc).__name__}: {exc}")
                            prompts_by_tier[tier].append("")
                            answers_by_tier[tier].append("")
                            visuals_by_tier[tier].append("")
                            errors_by_tier[tier].append(str(exc))
                            continue

                        if not qs:
                            has_crash_or_invalid = True
                            details.append(f"D={d} returned 0 questions")
                            continue

                        q = qs[0]
                        prompt = (q.prompt_latex or q.prompt_text or "").strip()
                        answer = (q.answer_latex or "").strip()
                        vis = visual_sig_fn(getattr(q, "metadata", None))
                        if vis:
                            any_visual = True
                            d_visuals.add(vis)
                        sig_hash = _sig_digest(prompt, answer, vis)

                        # Re-run the first salted draw at repro_target_d once (saves 600+ draws vs fixed pair)
                        if not repro_checked and d == repro_target_d and s_idx == 0:
                            repro_checked = True
                            try:
                                qs_rep = generate_fn(tid, dict(settings))
                                if qs_rep:
                                    q_rep = qs_rep[0]
                                    rep_hash = _sig_digest(
                                        (q_rep.prompt_latex or q_rep.prompt_text or "").strip(),
                                        (q_rep.answer_latex or "").strip(),
                                        visual_sig_fn(getattr(q_rep, "metadata", None)),
                                    )
                                    if rep_hash != sig_hash:
                                        defects.append("nondeterministic_seed")
                                        details.append(f"non-deterministic at (D={d}, seed={seed})")
                            except Exception:  # noqa: BLE001
                                pass

                        if not prompt or not answer:
                            has_crash_or_invalid = True
                            details.append(f"D={d} empty prompt or missing answer")
                        else:
                            l_err = _check_latex_basic(q.prompt_latex or "") or _check_latex_basic(answer)
                            if l_err:
                                has_crash_or_invalid = True
                                details.append(f"D={d} LaTeX error ({l_err})")

                        prompts_by_tier[tier].append(prompt)
                        answers_by_tier[tier].append(answer)
                        visuals_by_tier[tier].append(vis)
                        errors_by_tier[tier].append("")

                        if prompt:
                            d_sigs.add(sig_hash)
                            d_skeletons.add(prompt_skeleton(prompt))
                            if _is_prose_prompt(prompt):
                                d_prose_count += 1
                            d_valid += 1
                            if d >= 5:
                                chapter_sig_owners[(course, category)][sig_hash].add(tid)

                        try:
                            eff_val, _ = effort_fn(
                                tid,
                                prompt,
                                answer,
                                metadata=getattr(q, "metadata", None),
                            )
                        except TypeError:
                            try:
                                eff_val, _ = effort_fn(tid, prompt, answer)
                            except Exception as exc:  # noqa: BLE001
                                has_crash_or_invalid = True
                                details.append(f"D={d} effort scorer raised {type(exc).__name__}: {exc}")
                                eff_val = None
                        except Exception as exc:  # noqa: BLE001
                            has_crash_or_invalid = True
                            details.append(f"D={d} effort scorer raised {type(exc).__name__}: {exc}")
                            eff_val = None
                        if eff_val is not None:
                            efforts.append(float(eff_val))
                            efforts_d_seen.add(int(d))

                    is_visual_varied = len(d_visuals) >= max(2, d_valid - 1) if d_valid >= 2 else False
                    if d_valid > 0:
                        skeletons_by_d[d] = d_skeletons
                        visual_varied_by_d[d] = is_visual_varied

                    if d_valid >= 3 and d >= 5 and len(d_sigs) == 1:
                        has_stuck_pool = True
                        details.append(f"D={d} stuck on 1 identical draw across {d_valid} seeds")
                    elif d_valid >= 4 and d >= 12 and len(d_sigs) < 3:
                        has_low_variety = True
                        details.append(f"D={d} low variety ({len(d_sigs)}/{d_valid} distinct draws)")

                    if (
                        not is_visual_varied
                        and d >= 10
                        and d_valid >= 4
                        and len(d_sigs) > 1
                        and len(d_skeletons) == 1
                        and d_prose_count >= max(2, d_valid // 2)
                    ):
                        has_madlib_collapse = True
                        details.append(
                            f"D={d} madlib skeleton collapse (1/{d_valid} distinct prose templates)"
                        )

                # Cross-D identical single-skeleton check (catches numbers-only scaling across adjacent D)
                for d_prev, d_curr in zip(resolved_diffs, resolved_diffs[1:]):
                    if d_prev < 5:
                        continue
                    if visual_varied_by_d.get(d_prev) or visual_varied_by_d.get(d_curr):
                        continue
                    sk_prev = skeletons_by_d.get(d_prev)
                    sk_curr = skeletons_by_d.get(d_curr)
                    if sk_prev and sk_curr and sk_prev == sk_curr and len(sk_curr) == 1:
                        has_cross_d_overlap = True
                        details.append(
                            f"D={d_prev} and D={d_curr} collapse to identical single prompt skeleton"
                        )

                if has_crash_or_invalid:
                    defects.append("crash_or_invalid")
                if has_stuck_pool:
                    defects.append("stuck_pool")

                # Topic-fit evaluation
                try:
                    tf_res = topic_fit_fn(
                        entry,
                        prompts_by_tier,
                        errors_by_tier=errors_by_tier,
                        answers_by_tier=answers_by_tier,
                        visuals_by_tier=visuals_by_tier,
                    )
                    if tf_res.status == "FAIL" and not has_crash_or_invalid:
                        defects.append("topic_fit_fail")
                        details.extend(tf_res.hard_fails[:2])
                    if any("weak diversity" in n for n in tf_res.notes):
                        has_low_variety = True
                        details.append("weak template diversity across D ladder")
                except Exception as exc:  # noqa: BLE001
                    has_crash_or_invalid = True
                    if "crash_or_invalid" not in defects:
                        defects.append("crash_or_invalid")
                    details.append(f"topic_fit raised {type(exc).__name__}: {exc}")

                if has_madlib_collapse and "stuck_pool" not in defects:
                    defects.append("madlib_collapse")
                if has_cross_d_overlap and "stuck_pool" not in defects:
                    defects.append("cross_d_skeleton_overlap")
                if has_low_variety and "stuck_pool" not in defects:
                    defects.append("low_variety")

                if tid in req_diag and not any_visual:
                    defects.append("missing_diagram")
                    details.append("listed in REQUIRES_DIAGRAM_TYPE_IDS with no rendered visual")

                if len(efforts_d_seen) >= 2 and efforts and max(efforts) <= min(efforts):
                    defects.append("flat_effort")
                    details.append(f"flat score_effort ({min(efforts):.2f}..{max(efforts):.2f})")

                topic_records[tid] = {
                    "type_id": tid,
                    "name": getattr(entry, "name", tid) or tid,
                    "course": course,
                    "category": category,
                    "generator": gen_key,
                    "defects": defects,
                    "defect_details": list(dict.fromkeys(details)),
                    "defect_score": 0,  # computed after chapter collision pass
                }
    finally:
        if prev_log is None:
            os.environ.pop("QE_LOG_GENERATED", None)
        else:
            os.environ["QE_LOG_GENERATED"] = prev_log

    # Cross-topic chapter collision pass
    collisions_by_tid: dict[str, set[str]] = defaultdict(set)
    for (_course, _cat), sig_map in chapter_sig_owners.items():
        for _sig, owners in sig_map.items():
            if len(owners) > 1:
                for tid in owners:
                    collisions_by_tid[tid].update(owners - {tid})

    for tid, peers in collisions_by_tid.items():
        rec = topic_records[tid]
        if "chapter_collision" not in rec["defects"]:
            rec["defects"].append("chapter_collision")
        peer_list = ", ".join(sorted(peers)[:3])
        rec["defect_details"].append(f"collides in chapter with {peer_list}")

    # Finalize per-topic scores and group by generator
    by_generator: dict[str, list[dict[str, Any]]] = defaultdict(list)
    all_gen_totals: Counter[str] = Counter()
    defect_counter: Counter[str] = Counter()
    healthy_count = 0

    for rec in topic_records.values():
        unique_defects = list(dict.fromkeys(rec["defects"]))
        rec["defects"] = unique_defects
        score = sum(DEFECT_WEIGHTS.get(code, 1) for code in unique_defects)
        rec["defect_score"] = score
        all_gen_totals[rec["generator"]] += 1
        if score == 0:
            healthy_count += 1
        else:
            for code in unique_defects:
                defect_counter[code] += 1
            by_generator[rec["generator"]].append(rec)

    ranked_generators: list[dict[str, Any]] = []
    for gen_key, affected in by_generator.items():
        affected_sorted = sorted(affected, key=lambda r: (-r["defect_score"], r["type_id"]))
        total_score = sum(r["defect_score"] for r in affected_sorted)
        effort_tier = compute_effort_tier(gen_key, affected_sorted, cat_backed)
        leverage = round(total_score / effort_tier, 2)
        g_defects: Counter[str] = Counter()
        courses: set[str] = set()
        for r in affected_sorted:
            courses.add(r["course"])
            for c in r["defects"]:
                g_defects[c] += 1

        gen_item: dict[str, Any] = {
            "generator": gen_key,
            "leverage": leverage,
            "total_defect_score": total_score,
            "effort_tier": effort_tier,
            "affected_topic_count": len(affected_sorted),
            "total_generator_topics": all_gen_totals[gen_key],
            "courses": sorted(courses),
            "defect_counts": dict(g_defects.most_common()),
            "affected_topics": affected_sorted,
        }
        gen_item["backlog_markdown"] = _format_backlog_snippet(gen_item)
        ranked_generators.append(gen_item)

    ranked_generators.sort(
        key=lambda g: (-g["leverage"], -g["affected_topic_count"], g["generator"])
    )

    total_scanned = len(topic_records)
    flagged_count = total_scanned - healthy_count
    health_pct = round((100.0 * healthy_count / total_scanned), 1) if total_scanned else 100.0

    return {
        "generated_at": _utc_iso(),
        "seed_salt": salt,
        "difficulties": list(resolved_diffs),
        "num_seeds": num_seeds,
        "total_ready_types_scanned": total_scanned,
        "healthy_types_count": healthy_count,
        "flagged_types_count": flagged_count,
        "health_pct": health_pct,
        "total_generators_scanned": len(all_gen_totals),
        "flagged_generators_count": len(ranked_generators),
        "defect_counts": dict(defect_counter.most_common()),
        "generators": ranked_generators,
        "topics": sorted(
            topic_records.values(),
            key=lambda r: (-r["defect_score"], r["type_id"]),
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--types", default="", help="Optional comma-separated type_ids.")
    parser.add_argument("--prefix", default="", help="Optional type_id prefix filter (e.g. g6_, calc_).")
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on number of types scanned.")
    parser.add_argument(
        "--difficulties",
        default="",
        help="Optional explicit comma-separated D values (default: stratified jittered D derived from --seed-salt).",
    )
    parser.add_argument(
        "--fixed-d",
        action="store_true",
        help="Disable stratified D jitter and use legacy fixed D = 0,6,15,25.",
    )
    parser.add_argument("--num-seeds", type=int, default=DEFAULT_NUM_SEEDS)
    parser.add_argument("--seed-salt", default="")
    parser.add_argument("--top", type=int, default=15, help="Top generators to print.")
    parser.add_argument("--markdown", action="store_true", help="Print ready-to-paste BACKLOG.md blocks.")
    parser.add_argument("--out", default=str(DEFAULT_OUT_PATH), help="Output JSON path.")
    args = parser.parse_args(argv)

    import question_engine.types  # noqa: F401
    from question_engine.core.base import QUESTION_TYPES
    from question_engine.core.registry import TYPE_CATALOG
    from question_engine.ml.knob_introspect import has_continuous_difficulty
    from question_engine.type_readiness import type_not_ready

    requested = {t.strip() for t in re.split(r"[,\s]+", args.types) if t.strip()} if args.types else set()
    by_id: dict[str, Any] = {}
    for e in TYPE_CATALOG:
        if (
            e.generator == "scaffold"
            or type_not_ready(e.id)
            or e.id not in QUESTION_TYPES
            or not has_continuous_difficulty(e.id)
        ):
            continue
        if requested and e.id not in requested:
            continue
        if args.prefix and not e.id.startswith(args.prefix):
            continue
        by_id[e.id] = e

    selected = [by_id[k] for k in sorted(by_id)]
    if args.limit > 0:
        selected = selected[: args.limit]

    diffs: tuple[int, ...] | None
    if args.difficulties.strip():
        diffs = tuple(int(x.strip()) for x in args.difficulties.split(",") if x.strip())
        use_jitter = False
    elif args.fixed_d:
        diffs = DEFAULT_DIFFICULTIES
        use_jitter = False
    else:
        diffs = None
        use_jitter = True

    report = run_quality_scan(
        entries=selected,
        difficulties=diffs,
        jitter_d=use_jitter,
        num_seeds=max(2, args.num_seeds),
        seed_salt=args.seed_salt,
    )

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    top_gens = report["generators"][: max(1, args.top)]
    if args.markdown:
        for g in top_gens:
            print(g["backlog_markdown"])
            print()
    else:
        print(
            f"Scanned {report['total_ready_types_scanned']} Ready types across "
            f"{report['total_generators_scanned']} generators "
            f"(salt={report['seed_salt']}, D={report['difficulties']}): "
            f"{report['healthy_types_count']} clean ({report['health_pct']}%), "
            f"{report['flagged_types_count']} flagged."
        )
        if report["defect_counts"]:
            print("Defects:", ", ".join(f"{k}={v}" for k, v in report["defect_counts"].items()))
        print(f"\nTop {len(top_gens)} generators by leverage:")
        for idx, g in enumerate(top_gens, start=1):
            defects_s = ", ".join(f"{k}:{v}" for k, v in g["defect_counts"].items())
            print(
                f"  {idx:>2}. {g['generator']} — leverage={g['leverage']} "
                f"(score={g['total_defect_score']} / effort={g['effort_tier']}, "
                f"topics={g['affected_topic_count']}/{g['total_generator_topics']}) [{defects_s}]"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
