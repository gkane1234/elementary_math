"""Antigravity run_workflow script to regression-test QUALITY_RUBRIC.md on calibration.jsonl.

Evaluates calibration cases (both human-approved PASS anchors and Mode 3
disagreement cases) using fresh read-only Quality Judge agents
(`type_name="research"`), requiring zero external LLM API keys.

Efficiency features:
- Runs candidate and baseline rubric tasks together in bounded concurrency batches
  (`batch_size`, default 10) instead of running baseline sequentially after candidate.
- Uses a content-addressed cache (`scripts/output/rubric_eval_cache.json`) keyed on
  `(rubric_text, reviewer_model, case)` so unchanged baseline/anchor evaluations do
  not burn repeat LLM calls across rubric-tuning iterations (disable with `no_cache=true`).

Optional Args (passed via run_workflow Args dict):
  - candidate_rubric_path (str, default "QUALITY_RUBRIC.md"): rubric Markdown to test
  - baseline_rubric_path (str, default ""): optional baseline rubric for A/B comparison
  - calibration_path (str, default ".agents/skills/project-improver/calibration.jsonl")
  - reviewer_model (str, default "inherit"): "inherit", "flash", or "pro"
  - split (str, default "all"): "all", "train", or "holdout"
  - batch_size (int, default 10): max concurrent Judge agents per batch
  - no_cache (bool, default False): bypass cached per-case verdicts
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
    batch_size = max(1, min(25, int(wf_args.get("batch_size", 10))))
    use_cache = not bool(wf_args.get("no_cache", False))

    cand_path = (repo_root / cand_rel).resolve() if not Path(cand_rel).is_absolute() else Path(cand_rel)
    cal_path = (repo_root / cal_rel).resolve() if not Path(cal_rel).is_absolute() else Path(cal_rel)

    all_cases = manage_mod.load_calibration_cases(cal_path)
    cases = (
        [c for c in all_cases if c.get("split") == split_filter]
        if split_filter in ("train", "holdout")
        else all_cases
    )

    if not cases:
        print(json.dumps({"status": "empty_calibration", "total": 0}, indent=2))
        return

    cache_path = repo_root / "scripts" / "output" / "rubric_eval_cache.json"
    cache = manage_mod.load_eval_cache(cache_path) if use_cache else {}

    rubric_specs = [("candidate", cand_rel, cand_path.read_text(encoding="utf-8"))]
    if base_rel:
        base_path = (repo_root / base_rel).resolve() if not Path(base_rel).is_absolute() else Path(base_rel)
        rubric_specs.append(("baseline", base_rel, base_path.read_text(encoding="utf-8")))

    # Collect unique uncached (rubric_text, case) tasks across both candidate & baseline
    preds_by_slot = {slot: {} for slot, _, _ in rubric_specs}
    pending_by_key = {}
    cache_hits = 0

    for slot, label, r_text in rubric_specs:
        for case in cases:
            ckey = manage_mod.case_eval_cache_key(r_text, reviewer_model, case)
            if use_cache and ckey in cache:
                preds_by_slot[slot][case["id"]] = cache[ckey]
                cache_hits += 1
            else:
                if ckey not in pending_by_key:
                    pending_by_key[ckey] = {
                        "key": ckey,
                        "label": label,
                        "rubric_text": r_text,
                        "case": case,
                        "targets": [],
                    }
                pending_by_key[ckey]["targets"].append((slot, case["id"]))

    pending_tasks = list(pending_by_key.values())
    phase(
        f"Evaluate rubrics ({len(pending_tasks)} LLM call(s), {cache_hits} cached, batch_size={batch_size})"
    )

    if pending_tasks:
        chunks = [
            pending_tasks[i : i + batch_size]
            for i in range(0, len(pending_tasks), batch_size)
        ]
        chunk_results = await pipeline(
            chunks,
            lambda chunk: parallel(
                chunk,
                lambda task: agent(
                    prompt=_build_case_judge_prompt(task["rubric_text"], task["case"]),
                    schema=CASE_JUDGE_SCHEMA,
                    role=f"Judge {task['case']['id']} ({task['label']})",
                    type_name="research",
                    model=reviewer_model,
                ),
            ),
        )
        flat_verdicts = [v for chunk_out in chunk_results for v in chunk_out]
        for task, verdict in zip(pending_tasks, flat_verdicts):
            cache[task["key"]] = verdict
            for slot, cid in task["targets"]:
                preds_by_slot[slot][cid] = verdict
        if use_cache:
            manage_mod.save_eval_cache(cache, cache_path)

    reports = {}
    for slot, label, r_text in rubric_specs:
        cap_ok, cap_issues = manage_mod.validate_rubric_cap(r_text)
        rep = manage_mod.score_rubric_predictions(cases, preds_by_slot[slot], rubric_label=label)
        rep["rubric_cap_valid"] = cap_ok
        rep["rubric_cap_issues"] = cap_issues
        reports[slot] = rep

    result = {
        "status": "evaluated",
        "split": split_filter,
        "cache_hits": cache_hits,
        "llm_calls": len(pending_tasks),
        "candidate": reports["candidate"],
    }
    if "baseline" in reports:
        result["baseline"] = reports["baseline"]
        result["comparison"] = manage_mod.compare_rubric_evaluations(
            reports["baseline"], reports["candidate"]
        )

    out_path = repo_root / "scripts" / "output" / "rubric_eval_latest.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    cand_rep = reports["candidate"]
    log(
        f"Candidate accuracy: {cand_rep['overall_accuracy']} "
        f"({cand_rep['matched']}/{cand_rep['total']}); llm_calls={len(pending_tasks)}, cache_hits={cache_hits}"
    )
    print(json.dumps(result, indent=2))


if "WORKSPACES" in globals() and "agent" in globals():
    await _run_eval_workflow()
