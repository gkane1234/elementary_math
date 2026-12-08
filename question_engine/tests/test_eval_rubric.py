"""Unit tests for Mode 2/3 calibration store and rubric scorecard."""

from __future__ import annotations

import ast
from dataclasses import dataclass
import importlib.util
from pathlib import Path
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".agents" / "skills" / "project-improver" / "scripts"
MANAGE_PATH = SCRIPTS_DIR / "manage_calibration.py"
WORKFLOW_PATH = SCRIPTS_DIR / "eval_rubric_workflow.py"


def _load_manage_module():
    spec = importlib.util.spec_from_file_location("manage_calibration", MANAGE_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@dataclass
class _StubQ:
    prompt_latex: str
    prompt_text: str = ""
    answer_latex: str = ""


class TestEvalRubricAndCalibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_manage_module()

    def test_committed_calibration_jsonl_and_rubric_are_valid(self) -> None:
        summary = self.mod.calibration_summary()
        self.assertGreaterEqual(summary["total_cases"], 3)
        self.assertGreaterEqual(summary["pass_cases"], 3)
        self.assertGreaterEqual(summary["train_cases"], 2)
        self.assertGreaterEqual(summary["holdout_cases"], 1)
        self.assertTrue(summary["rubric_valid"])
        self.assertLessEqual(summary["rubric_criteria_count"], 10)

    def test_eval_rubric_workflow_compiles_with_top_level_await(self) -> None:
        src = WORKFLOW_PATH.read_text(encoding="utf-8")
        compile(src, str(WORKFLOW_PATH), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)

    def test_validate_rubric_cap_enforces_ten_limit_and_citations(self) -> None:
        good = (
            "# Quality Rubric\n\n## Criteria\n\n"
            "1. **One:** First rule. *(Seed criterion)*\n"
            "2. **Two:** Second rule motivated by 2026-12-08 (`cal_0004`).\n"
        )
        ok, issues = self.mod.validate_rubric_cap(good)
        self.assertTrue(ok, msg=str(issues))

        uncited = (
            "# Quality Rubric\n\n## Criteria\n\n"
            "1. **One:** First rule. *(Seed criterion)*\n"
            "2. **Uncited:** Added without citing a logged disagreement.\n"
        )
        ok2, issues2 = self.mod.validate_rubric_cap(uncited)
        self.assertFalse(ok2)
        self.assertTrue(any("lacks a disagreement citation" in i for i in issues2))

        eleven = "# Quality Rubric\n\n## Criteria\n\n" + "\n".join(
            f"{i}. **Rule {i}:** Body. *(Seed criterion)*" for i in range(1, 12)
        )
        ok3, issues3 = self.mod.validate_rubric_cap(eleven)
        self.assertFalse(ok3)
        self.assertTrue(any("exceeding hard cap of 10" in i for i in issues3))

    def test_record_pass_and_disagreement_sync_files_and_scorecard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cal_path = Path(tmp) / "calibration.jsonl"
            dlog_path = Path(tmp) / "DISAGREEMENT_LOG.md"

            added = self.mod.record_pass_anchors(
                "fake_topic",
                pr_number=42,
                difficulties=(0, 10, 25),
                calibration_path=cal_path,
                generate_fn=lambda _t, s: [_StubQ(f"x+{s['difficulty']}", answer_latex=str(s["difficulty"]))],
                date_str="2026-12-08",
            )
            self.assertEqual(len(added), 3)

            dis = self.mod.record_disagreement(
                type_id="fake_topic",
                difficulty=5,
                prompt_latex="-\\frac{3}{7}x = 2",
                answer_latex="-\\frac{14}{3}",
                agent_verdict="PASS",
                agent_reason="Equation is solvable.",
                human_verdict="FAIL",
                human_reason="D=5 should not introduce negative fractional coefficients.",
                calibration_path=cal_path,
                disagreement_log_path=dlog_path,
                date_str="2026-12-08",
            )
            self.assertEqual(dis["id"], "cal_0004")
            self.assertEqual(dis["split"], "holdout")
            self.assertIn("cal_0004", dlog_path.read_text(encoding="utf-8"))

            cases = self.mod.load_calibration_cases(cal_path)
            self.assertEqual(len(cases), 4)

            baseline_preds = {
                "cal_0001": "PASS",
                "cal_0002": "PASS",
                "cal_0003": "PASS",
                "cal_0004": "PASS",  # Baseline missed the disagreement (false pass)
            }
            cand_preds = {
                "cal_0001": {"verdict": "PASS", "reason": "ok"},
                "cal_0002": {"verdict": "PASS", "reason": "ok"},
                "cal_0003": {"verdict": "PASS", "reason": "ok"},
                "cal_0004": {"verdict": "FAIL", "reason": "negative fraction at D=5"},
            }
            base_rep = self.mod.score_rubric_predictions(cases, baseline_preds, rubric_label="v1")
            cand_rep = self.mod.score_rubric_predictions(cases, cand_preds, rubric_label="v2")
            self.assertEqual(base_rep["false_passes"], ["cal_0004"])
            self.assertTrue(cand_rep["perfect_agreement"])

            comp = self.mod.compare_rubric_evaluations(base_rep, cand_rep)
            self.assertTrue(comp["adopt_recommended"])
            self.assertEqual(comp["improvements"], ["cal_0004"])
            self.assertEqual(comp["regressions"], [])

    def test_case_eval_cache_key_invalidates_on_rubric_or_model_change(self) -> None:
        case = {"type_id": "g6_ratios", "difficulty": 5, "prompt_latex": "2:4", "answer_latex": "1:2"}
        k1 = self.mod.case_eval_cache_key("rubric v1", "inherit", case)
        k1_same = self.mod.case_eval_cache_key("rubric v1", "inherit", case)
        k_rubric = self.mod.case_eval_cache_key("rubric v2", "inherit", case)
        k_model = self.mod.case_eval_cache_key("rubric v1", "pro", case)
        self.assertEqual(k1, k1_same)
        self.assertNotEqual(k1, k_rubric)
        self.assertNotEqual(k1, k_model)

        with tempfile.TemporaryDirectory() as tmp:
            cpath = Path(tmp) / "cache.json"
            self.mod.save_eval_cache({k1: {"verdict": "PASS", "reason": "ok"}}, cpath)
            loaded = self.mod.load_eval_cache(cpath)
            self.assertEqual(loaded[k1]["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
