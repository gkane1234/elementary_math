"""Calibration dataset manager and deterministic rubric scorecard for Project Improver.

Supports:
- Mode 2 (`--record-pass`): append approved generation samples as PASS anchors to
  `.agents/skills/project-improver/calibration.jsonl` so rubric tightening cannot
  silently reject previously approved good questions.
- Mode 3 (`--record-disagreement`): append a human override simultaneously to
  `DISAGREEMENT_LOG.md` and `.agents/skills/project-improver/calibration.jsonl`.
- `--validate-rubric`: verify `QUALITY_RUBRIC.md` obeys the <= 10 criteria hard cap
  and that non-seed criteria cite a logged disagreement case.
- `--summary`: print calibration set counts (PASS anchors vs FAIL disagreements,
  train vs holdout split) and current rubric status.
- `--score-predictions`: deterministically score Judge predictions JSON against
  `calibration.jsonl` (overall, train, holdout, FAIL recall, PASS precision).
"""

from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_CALIBRATION_PATH = REPO_ROOT / ".agents" / "skills" / "project-improver" / "calibration.jsonl"
DEFAULT_DISAGREEMENT_LOG_PATH = REPO_ROOT / "DISAGREEMENT_LOG.md"
DEFAULT_RUBRIC_PATH = REPO_ROOT / "QUALITY_RUBRIC.md"
DEFAULT_EVAL_OUT_PATH = REPO_ROOT / "scripts" / "output" / "rubric_eval_latest.json"
DEFAULT_EVAL_CACHE_PATH = REPO_ROOT / "scripts" / "output" / "rubric_eval_cache.json"

MAX_RUBRIC_CRITERIA = 10
VALID_VERDICTS = ("PASS", "FAIL")
VALID_SPLITS = ("train", "holdout")

_CRITERION_LINE_RE = re.compile(r"^\s*(\d+)\.\s+\*\*(.+?)\*\*(.*)$")
_DATE_OR_CASE_CITE_RE = re.compile(r"(\d{4}-\d{2}-\d{2}|cal_\d{4}|\*\(Seed criterion\)\*)", re.IGNORECASE)


def _today_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def load_calibration_cases(path: Path = DEFAULT_CALIBRATION_PATH) -> list[dict[str, Any]]:
    """Load and validate rows from calibration.jsonl."""
    p = Path(path)
    if not p.is_file():
        return []
    cases: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for line_no, raw in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        row = json.loads(stripped)
        if not isinstance(row, dict):
            raise ValueError(f"{p}:{line_no}: expected JSON object")
        cid = str(row.get("id") or "").strip()
        if not cid:
            raise ValueError(f"{p}:{line_no}: missing 'id'")
        if cid in seen_ids:
            raise ValueError(f"{p}:{line_no}: duplicate id {cid!r}")
        seen_ids.add(cid)
        hv = str(row.get("human_verdict") or "").upper()
        if hv not in VALID_VERDICTS:
            raise ValueError(f"{p}:{line_no}: invalid human_verdict {hv!r}")
        row["human_verdict"] = hv
        split = str(row.get("split") or "train").lower()
        if split not in VALID_SPLITS:
            raise ValueError(f"{p}:{line_no}: invalid split {split!r}")
        row["split"] = split
        cases.append(row)
    return cases


def _next_calibration_num(existing: list[dict[str, Any]]) -> int:
    max_num = 0
    for row in existing:
        m = re.match(r"^cal_(\d+)$", str(row.get("id") or ""))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def _next_calibration_id(existing: list[dict[str, Any]]) -> str:
    return f"cal_{_next_calibration_num(existing):04d}"


def case_eval_cache_key(rubric_text: str, reviewer_model: str, case: dict[str, Any]) -> str:
    """Content-addressed cache key for a single (rubric, model, calibration case) verdict."""
    payload = json.dumps(
        {
            "rubric": rubric_text,
            "model": str(reviewer_model or "inherit"),
            "type_id": case.get("type_id"),
            "difficulty": case.get("difficulty"),
            "prompt_latex": case.get("prompt_latex"),
            "answer_latex": case.get("answer_latex"),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def load_eval_cache(path: Path = DEFAULT_EVAL_CACHE_PATH) -> dict[str, dict[str, Any]]:
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_eval_cache(cache: dict[str, dict[str, Any]], path: Path = DEFAULT_EVAL_CACHE_PATH) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.parent / f".{p.name}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(p))


def choose_split(existing: list[dict[str, Any]], explicit: str = "") -> str:
    """Assign every 4th case to holdout (~75% train / 25% holdout) unless specified."""
    if explicit and explicit.lower() in VALID_SPLITS:
        return explicit.lower()
    return "holdout" if ((len(existing) + 1) % 4 == 0) else "train"


def _append_calibration_rows(path: Path, new_rows: list[dict[str, Any]]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    prefix = ""
    if p.is_file():
        content = p.read_text(encoding="utf-8")
        if content and not content.endswith("\n"):
            prefix = "\n"
    with p.open("a", encoding="utf-8") as fh:
        if prefix:
            fh.write(prefix)
        for row in new_rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def parse_rubric_criteria(rubric_text: str) -> list[dict[str, Any]]:
    """Extract numbered criteria under `## Criteria` from a rubric Markdown document."""
    in_criteria = False
    criteria: list[dict[str, Any]] = []
    for line in (rubric_text or "").splitlines():
        if re.match(r"^##\s+Criteria\b", line.strip(), re.IGNORECASE):
            in_criteria = True
            continue
        if in_criteria and line.strip().startswith("## "):
            break
        if not in_criteria:
            continue
        m = _CRITERION_LINE_RE.match(line)
        if m:
            num = int(m.group(1))
            title = m.group(2).strip().rstrip(":")
            body = m.group(3).strip()
            full_line = line.strip()
            is_seed = "*(seed criterion)*" in full_line.lower()
            has_cite = bool(_DATE_OR_CASE_CITE_RE.search(full_line))
            criteria.append(
                {
                    "number": num,
                    "title": title,
                    "body": body,
                    "is_seed": is_seed,
                    "has_citation": has_cite,
                }
            )
    return criteria


def validate_rubric_cap(
    rubric_text: str,
    *,
    max_criteria: int = MAX_RUBRIC_CRITERIA,
) -> tuple[bool, list[str]]:
    """Enforce the <= 10 criteria hard cap and disagreement citation requirement."""
    issues: list[str] = []
    criteria = parse_rubric_criteria(rubric_text)
    if not criteria:
        issues.append("No numbered criteria found under `## Criteria`.")
        return False, issues
    if len(criteria) > max_criteria:
        issues.append(
            f"Rubric has {len(criteria)} criteria, exceeding hard cap of {max_criteria}. Merge, generalize, or replace instead of appending."
        )
    for c in criteria:
        if not c["is_seed"] and not c["has_citation"]:
            issues.append(
                f"Criterion #{c['number']} ({c['title']}) is not a seed criterion and lacks a disagreement citation (YYYY-MM-DD or cal_XXXX)."
            )
    return len(issues) == 0, issues


def record_pass_anchors(
    type_id: str,
    *,
    pr_number: int | None = None,
    difficulties: tuple[int, ...] = (0, 10, 25),
    seed: int = 101,
    human_reason: str = "",
    tags: tuple[str, ...] = (),
    calibration_path: Path = DEFAULT_CALIBRATION_PATH,
    generate_fn: Any | None = None,
    date_str: str | None = None,
) -> list[dict[str, Any]]:
    """Generate and append approved PASS anchors for Mode 2 PR approvals."""
    if generate_fn is None:
        import question_engine.types  # noqa: F401
        from question_engine.api.handler import _generate_for_type

        generate_fn = _generate_for_type

    existing = load_calibration_cases(calibration_path)
    existing_keys = {
        (str(r.get("type_id")), int(r.get("difficulty", -1)), str(r.get("prompt_latex", "")))
        for r in existing
    }

    new_rows: list[dict[str, Any]] = []
    today = date_str or _today_iso()
    auto_tags = list(dict.fromkeys([type_id.split("_")[0], *tags]))
    next_num = _next_calibration_num(existing)
    total_count = len(existing)
    prev_log = os.environ.get("QE_LOG_GENERATED")
    os.environ["QE_LOG_GENERATED"] = "0"

    try:
        for d in difficulties:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                qs = generate_fn(
                    type_id,
                    {
                        "difficulty": int(d),
                        "seed": int(seed),
                        "count": 1,
                        "include_answer_key": True,
                    },
                )
            if not qs:
                continue
            q = qs[0]
            prompt = (q.prompt_latex or q.prompt_text or "").strip()
            answer = (q.answer_latex or "").strip()
            dedup_key = (type_id, int(d), prompt)
            if not prompt or dedup_key in existing_keys:
                continue
            existing_keys.add(dedup_key)

            cid = f"cal_{next_num:04d}"
            next_num += 1
            total_count += 1
            split = "holdout" if (total_count % 4 == 0) else "train"
            pr_label = f" in PR #{pr_number}" if pr_number is not None else ""
            reason = human_reason.strip() or f"Human-approved{pr_label} sample for {type_id} at D={d}."

            row: dict[str, Any] = {
                "id": cid,
                "date": today,
                "source": "pr_approval",
                "pr_number": pr_number,
                "type_id": type_id,
                "difficulty": int(d),
                "seed": int(seed),
                "prompt_latex": prompt,
                "answer_latex": answer,
                "agent_verdict": "PASS",
                "agent_reason": f"Passed Project Improver verification{pr_label}.",
                "human_verdict": "PASS",
                "human_reason": reason,
                "tags": auto_tags,
                "split": split,
            }
            new_rows.append(row)
    finally:
        if prev_log is None:
            os.environ.pop("QE_LOG_GENERATED", None)
        else:
            os.environ["QE_LOG_GENERATED"] = prev_log

    if new_rows:
        _append_calibration_rows(calibration_path, new_rows)
    return new_rows


def record_disagreement(
    *,
    type_id: str,
    difficulty: int | float,
    prompt_latex: str,
    answer_latex: str,
    agent_verdict: str,
    human_verdict: str,
    human_reason: str,
    agent_reason: str = "",
    rubric_update: str = "pending",
    seed: int | None = None,
    pr_number: int | None = None,
    tags: tuple[str, ...] = (),
    split: str = "",
    date_str: str | None = None,
    calibration_path: Path = DEFAULT_CALIBRATION_PATH,
    disagreement_log_path: Path = DEFAULT_DISAGREEMENT_LOG_PATH,
) -> dict[str, Any]:
    """Record a Mode 3 human override into both calibration.jsonl and DISAGREEMENT_LOG.md."""
    av = agent_verdict.strip().upper()
    hv = human_verdict.strip().upper()
    if av not in VALID_VERDICTS or hv not in VALID_VERDICTS:
        raise ValueError(f"Verdicts must be PASS or FAIL (got agent={av!r}, human={hv!r})")
    if not human_reason.strip():
        raise ValueError("human_reason is required when logging a disagreement")

    existing = load_calibration_cases(calibration_path)
    cid = _next_calibration_id(existing)
    chosen_split = choose_split(existing, explicit=split)
    today = date_str or _today_iso()
    d_val: int | float = int(difficulty) if float(difficulty).is_integer() else float(difficulty)
    auto_tags = list(dict.fromkeys([type_id.split("_")[0], "disagreement", *tags]))

    row: dict[str, Any] = {
        "id": cid,
        "date": today,
        "source": "disagreement",
        "pr_number": pr_number,
        "type_id": type_id,
        "difficulty": d_val,
        "seed": seed,
        "prompt_latex": prompt_latex.strip(),
        "answer_latex": answer_latex.strip(),
        "agent_verdict": av,
        "agent_reason": agent_reason.strip(),
        "human_verdict": hv,
        "human_reason": human_reason.strip(),
        "rubric_update": rubric_update.strip() or "pending",
        "tags": auto_tags,
        "split": chosen_split,
    }
    _append_calibration_rows(calibration_path, [row])

    # Keep DISAGREEMENT_LOG.md in sync for human skimming and rubric citations.
    dlog = Path(disagreement_log_path)
    dlog.parent.mkdir(parents=True, exist_ok=True)
    agent_note = f" ({agent_reason.strip()})" if agent_reason.strip() else ""
    entry_md = "\n".join(
        [
            "",
            f"## {today} — `{type_id}` (D={d_val}) [`{cid}`]",
            f"- **Question:** `{prompt_latex.strip()}` → Answer: `{answer_latex.strip()}`",
            f"- **Agent verdict:** {av}{agent_note}",
            f"- **Human verdict:** {hv}",
            f"- **Human reason:** {human_reason.strip()}",
            f"- **Rubric update:** {rubric_update.strip() or 'pending'}",
            "",
        ]
    )
    if dlog.is_file():
        current = dlog.read_text(encoding="utf-8").rstrip() + "\n"
        dlog.write_text(current + entry_md, encoding="utf-8")
    else:
        header = (
            "# Disagreement Log\n\n"
            "Log of cases where the human overrode Project Improver's quality verdict.\n"
        )
        dlog.write_text(header + entry_md, encoding="utf-8")

    return row


def score_rubric_predictions(
    cases: list[dict[str, Any]],
    predictions_by_id: dict[str, dict[str, Any] | str],
    *,
    rubric_label: str = "QUALITY_RUBRIC.md",
) -> dict[str, Any]:
    """Deterministically score Judge verdicts against human calibration verdicts."""
    total = 0
    matched = 0
    train_total = 0
    train_matched = 0
    holdout_total = 0
    holdout_matched = 0
    fail_cases = 0
    fail_caught = 0
    pass_cases = 0
    pass_preserved = 0
    false_passes: list[str] = []
    false_fails: list[str] = []
    missing_ids: list[str] = []
    mismatches: list[dict[str, Any]] = []

    for case in cases:
        cid = str(case["id"])
        hv = str(case["human_verdict"]).upper()
        split = str(case.get("split") or "train").lower()
        pred_entry = predictions_by_id.get(cid)
        if pred_entry is None:
            missing_ids.append(cid)
            continue

        if isinstance(pred_entry, dict):
            pv = str(pred_entry.get("verdict") or "").upper()
            p_reason = str(pred_entry.get("reason") or "")
        else:
            pv = str(pred_entry).upper()
            p_reason = ""

        total += 1
        ok = pv == hv
        if ok:
            matched += 1
        if split == "holdout":
            holdout_total += 1
            if ok:
                holdout_matched += 1
        else:
            train_total += 1
            if ok:
                train_matched += 1

        if hv == "FAIL":
            fail_cases += 1
            if pv == "FAIL":
                fail_caught += 1
            else:
                false_passes.append(cid)
        else:
            pass_cases += 1
            if pv == "PASS":
                pass_preserved += 1
            else:
                false_fails.append(cid)

        if not ok:
            mismatches.append(
                {
                    "id": cid,
                    "type_id": case.get("type_id"),
                    "difficulty": case.get("difficulty"),
                    "split": split,
                    "human_verdict": hv,
                    "predicted_verdict": pv,
                    "human_reason": case.get("human_reason"),
                    "predicted_reason": p_reason,
                }
            )

    def _rate(num: int, den: int) -> float | None:
        return round(num / den, 4) if den > 0 else None

    return {
        "rubric_label": rubric_label,
        "evaluated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total": total,
        "matched": matched,
        "overall_accuracy": _rate(matched, total),
        "train_total": train_total,
        "train_matched": train_matched,
        "train_accuracy": _rate(train_matched, train_total),
        "holdout_total": holdout_total,
        "holdout_matched": holdout_matched,
        "holdout_accuracy": _rate(holdout_matched, holdout_total),
        "fail_cases": fail_cases,
        "fail_caught": fail_caught,
        "fail_recall": _rate(fail_caught, fail_cases),
        "pass_cases": pass_cases,
        "pass_preserved": pass_preserved,
        "pass_recall": _rate(pass_preserved, pass_cases),
        "false_passes": false_passes,
        "false_fails": false_fails,
        "missing_ids": missing_ids,
        "mismatches": mismatches,
        "perfect_agreement": (total > 0 and matched == total and not missing_ids),
    }


def compare_rubric_evaluations(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    """Compare baseline vs candidate rubric scorecards to gate Mode 3 rubric edits."""
    base_acc = baseline.get("overall_accuracy") or 0.0
    cand_acc = candidate.get("overall_accuracy") or 0.0
    base_mismatches = {m["id"] for m in baseline.get("mismatches", [])}
    cand_mismatches = {m["id"] for m in candidate.get("mismatches", [])}

    regressions = sorted(cand_mismatches - base_mismatches)
    improvements = sorted(base_mismatches - cand_mismatches)

    # Mode 3 rule: candidate must have 0 regressions, 0 false passes/fails if 100% possible,
    # and strictly >= baseline accuracy.
    adopt_recommended = (
        not regressions
        and cand_acc >= base_acc
        and not candidate.get("missing_ids")
    )
    return {
        "baseline_label": baseline.get("rubric_label"),
        "candidate_label": candidate.get("rubric_label"),
        "baseline_accuracy": baseline.get("overall_accuracy"),
        "candidate_accuracy": candidate.get("overall_accuracy"),
        "delta_accuracy": round(cand_acc - base_acc, 4),
        "improvements": improvements,
        "regressions": regressions,
        "adopt_recommended": adopt_recommended,
    }


def calibration_summary(
    calibration_path: Path = DEFAULT_CALIBRATION_PATH,
    rubric_path: Path = DEFAULT_RUBRIC_PATH,
) -> dict[str, Any]:
    cases = load_calibration_cases(calibration_path)
    rubric_text = Path(rubric_path).read_text(encoding="utf-8") if Path(rubric_path).is_file() else ""
    criteria = parse_rubric_criteria(rubric_text) if rubric_text else []
    rubric_ok, rubric_issues = validate_rubric_cap(rubric_text) if rubric_text else (False, ["Missing rubric"])

    n_pass = sum(1 for c in cases if c["human_verdict"] == "PASS")
    n_fail = sum(1 for c in cases if c["human_verdict"] == "FAIL")
    n_disagree = sum(1 for c in cases if c.get("source") == "disagreement")
    n_train = sum(1 for c in cases if c.get("split") == "train")
    n_holdout = sum(1 for c in cases if c.get("split") == "holdout")

    return {
        "calibration_path": str(calibration_path),
        "total_cases": len(cases),
        "pass_cases": n_pass,
        "fail_cases": n_fail,
        "disagreement_cases": n_disagree,
        "distillation_due": (n_disagree > 0 and n_disagree % 10 == 0),
        "train_cases": n_train,
        "holdout_cases": n_holdout,
        "rubric_criteria_count": len(criteria),
        "rubric_criteria_cap": MAX_RUBRIC_CRITERIA,
        "rubric_valid": rubric_ok,
        "rubric_issues": rubric_issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration-file", default=str(DEFAULT_CALIBRATION_PATH))
    parser.add_argument("--disagreement-log", default=str(DEFAULT_DISAGREEMENT_LOG_PATH))
    parser.add_argument("--rubric", default=str(DEFAULT_RUBRIC_PATH))

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("summary", help="Print calibration dataset and rubric status JSON.")
    sub.add_parser("validate-rubric", help="Check <= 10 criteria hard cap and citations.")

    p_pass = sub.add_parser("record-pass", help="Record approved PR PASS anchors (Mode 2).")
    p_pass.add_argument("--type-id", required=True)
    p_pass.add_argument("--pr", type=int, default=None)
    p_pass.add_argument("--difficulties", default="0,10,25")
    p_pass.add_argument("--seed", type=int, default=101)
    p_pass.add_argument("--reason", default="")

    p_dis = sub.add_parser("record-disagreement", help="Log a Mode 3 disagreement.")
    p_dis.add_argument("--type-id", required=True)
    p_dis.add_argument("--difficulty", type=float, required=True)
    p_dis.add_argument("--prompt-latex", required=True)
    p_dis.add_argument("--answer-latex", required=True)
    p_dis.add_argument("--agent-verdict", required=True, choices=["PASS", "FAIL", "pass", "fail"])
    p_dis.add_argument("--agent-reason", default="")
    p_dis.add_argument("--human-verdict", required=True, choices=["PASS", "FAIL", "pass", "fail"])
    p_dis.add_argument("--human-reason", required=True)
    p_dis.add_argument("--rubric-update", default="pending")
    p_dis.add_argument("--pr", type=int, default=None)
    p_dis.add_argument("--split", default="", choices=["", "train", "holdout"])

    p_score = sub.add_parser("score-predictions", help="Score a predictions JSON file against calibration.jsonl.")
    p_score.add_argument("--predictions", required=True, help="JSON mapping case id -> verdict or {verdict, reason}.")
    p_score.add_argument("--out", default=str(DEFAULT_EVAL_OUT_PATH))

    args = parser.parse_args(argv)
    cal_path = Path(args.calibration_file)
    rubric_path = Path(args.rubric)

    if args.command == "summary":
        print(json.dumps(calibration_summary(cal_path, rubric_path), indent=2))
        return 0

    if args.command == "validate-rubric":
        text = rubric_path.read_text(encoding="utf-8")
        ok, issues = validate_rubric_cap(text)
        print(json.dumps({"ok": ok, "issues": issues, "criteria": parse_rubric_criteria(text)}, indent=2))
        return 0 if ok else 1

    if args.command == "record-pass":
        diffs = tuple(int(x.strip()) for x in args.difficulties.split(",") if x.strip())
        added = record_pass_anchors(
            args.type_id,
            pr_number=args.pr,
            difficulties=diffs,
            seed=args.seed,
            human_reason=args.reason,
            calibration_path=cal_path,
        )
        print(json.dumps({"added_count": len(added), "added": added}, indent=2))
        return 0

    if args.command == "record-disagreement":
        row = record_disagreement(
            type_id=args.type_id,
            difficulty=args.difficulty,
            prompt_latex=args.prompt_latex,
            answer_latex=args.answer_latex,
            agent_verdict=args.agent_verdict,
            agent_reason=args.agent_reason,
            human_verdict=args.human_verdict,
            human_reason=args.human_reason,
            rubric_update=args.rubric_update,
            pr_number=args.pr,
            split=args.split,
            calibration_path=cal_path,
            disagreement_log_path=Path(args.disagreement_log),
        )
        print(json.dumps(row, indent=2))
        return 0

    if args.command == "score-predictions":
        cases = load_calibration_cases(cal_path)
        preds = json.loads(Path(args.predictions).read_text(encoding="utf-8"))
        report = score_rubric_predictions(cases, preds, rubric_label=str(rubric_path.name))
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0 if report["perfect_agreement"] else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
