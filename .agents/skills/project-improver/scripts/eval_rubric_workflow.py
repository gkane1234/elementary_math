"""Antigravity run_workflow script to regression-test QUALITY_RUBRIC.md on calibration.jsonl.

Evaluates every calibration case (both human-approved PASS anchors and Mode 3
disagreement cases) in parallel using fresh read-only Quality Judge agents
(`type_name="research"`), requiring zero external LLM API keys.

Optional Args (passed via run_workflow Args dict):
  - candidate_rubric_path (str, default "QUALITY_RUBRIC.md"): rubric Markdown to test
  - baseline_rubric_path (str, default ""): optional baseline rubric for A/B comparison
  - calibration_path (str, default ".agents/skills/project-improver/calibration.jsonl")
  - reviewer_model (str, default "inherit"): "inherit", "flash", or "pro"
  - split (str, default "all"): "all", "train", or "holdout"
"""

import json
from pathlib import Path
import sys

CASE_JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "FAIL"]},
        "reason": {"type": "string"},
        "failed_criteria": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["verdict", "reason", "failed_criteria"],
}


def _build_case_judge_prompt(rubric_text, case):
    return f"""You are an INDEPENDENT math question Quality Judge for elementary_math.
Grade the single generated sample question below strictly against QUALITY_RUBRIC.md.
Do NOT look up git history, DISAGREEMENT_LOG.md, or calibration.jsonl — judge ONLY the sample below using the rubric criteria and your mathematical knowledge of the target course/topic.

== QUALITY RUBRIC ==
{rubric_text}

== GENERATED SAMPLE ==
- Topic (`type_id`): `{case.get('type_id')}`
- Stated difficulty (`D`, 0-25 scale): `{case.get('difficulty')}`
- Prompt (LaTeX): `{case.get('prompt_latex')}`
- Answer key (LaTeX): `{case.get('answer_latex')}`

Check cold answerability, difficulty match for `D={case.get('difficulty')}`, textbook familiarity, prerequisite boundaries, and every criterion in the rubric above.
Return `verdict` ("PASS" or "FAIL"), a concise one-sentence `reason`, and `failed_criteria` via `finish`."""


async def _evaluate_one_rubric(label, rubric_path, cases, reviewer_model, manage_mod):
    rubric_text = Path(rubric_path).read_text(encoding="utf-8")
    cap_ok, cap_issues = manage_mod.validate_rubric_cap(rubric_text)

    phase(f"Evaluate {label} ({len(cases)} calibration cases)")
    if not cap_ok:
        log(f"WARNING: {label} failed rubric cap/citation check: {cap_issues}")

    verdicts = await parallel(
        cases,
        lambda c: agent(
            prompt=_build_case_judge_prompt(rubric_text, c),
            schema=CASE_JUDGE_SCHEMA,
            role=f"Judge {c['id']} ({c['type_id']} D={c['difficulty']})",
            type_name="research",
            model=reviewer_model,
        ),
    )
    preds = {c["id"]: v for c, v in zip(cases, verdicts)}
    report = manage_mod.score_rubric_predictions(cases, preds, rubric_label=label)
    report["rubric_cap_valid"] = cap_ok
    report["rubric_cap_issues"] = cap_issues
    return report


async def _run_eval_workflow():
    repo_root = Path(WORKSPACES[0]).resolve() if WORKSPACES else Path.cwd().resolve()
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    scripts_dir = repo_root / ".agents" / "skills" / "project-improver" / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    import manage_calibration as manage_mod

    wf_args = args if isinstance(args, dict) else {}
    cand_rel = str(wf_args.get("candidate_rubric_path") or "QUALITY_RUBRIC.md")
    base_rel = str(wf_args.get("baseline_rubric_path") or "").strip()
    cal_rel = str(
        wf_args.get("calibration_path") or ".agents/skills/project-improver/calibration.jsonl"
    )
    reviewer_model = str(wf_args.get("reviewer_model") or "inherit")
    split_filter = str(wf_args.get("split") or "all").lower()

    cand_path = (repo_root / cand_rel).resolve() if not Path(cand_rel).is_absolute() else Path(cand_rel)
    cal_path = (repo_root / cal_rel).resolve() if not Path(cal_rel).is_absolute() else Path(cal_rel)

    all_cases = manage_mod.load_calibration_cases(cal_path)
    if split_filter in ("train", "holdout"):
        cases = [c for c in all_cases if c.get("split") == split_filter]
    else:
        cases = all_cases

    if not cases:
        out = {"status": "empty_calibration", "total": 0}
        print(json.dumps(out, indent=2))
        return

    cand_report = await _evaluate_one_rubric(cand_rel, cand_path, cases, reviewer_model, manage_mod)
    result = {
        "status": "evaluated",
        "split": split_filter,
        "candidate": cand_report,
    }

    if base_rel:
        base_path = (repo_root / base_rel).resolve() if not Path(base_rel).is_absolute() else Path(base_rel)
        base_report = await _evaluate_one_rubric(base_rel, base_path, cases, reviewer_model, manage_mod)
        result["baseline"] = base_report
        result["comparison"] = manage_mod.compare_rubric_evaluations(base_report, cand_report)

    out_path = repo_root / "scripts" / "output" / "rubric_eval_latest.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    log(
        f"Candidate accuracy: {cand_report['overall_accuracy']} "
        f"({cand_report['matched']}/{cand_report['total']}); saved {out_path}"
    )
    print(json.dumps(result, indent=2))


if "WORKSPACES" in globals() and "agent" in globals():
    await _run_eval_workflow()
