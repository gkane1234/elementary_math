"""Unit tests for Track 2: Topic Quality Improver (select_next_target.py & run_improver.py)."""

from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / ".agents" / "skills" / "project-improver" / "scripts"
SELECT_PATH = SCRIPTS_DIR / "select_next_target.py"
IMPROVER_WF_PATH = SCRIPTS_DIR / "run_improver.py"


def _load_select_mod():
    spec = importlib.util.spec_from_file_location("select_next_target", SELECT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestTopicQualityImprover(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sel = _load_select_mod()

    def _sample_queue(self) -> dict:
        return {
            "seed_salt": "abc123",
            "generators": [
                {
                    "generator": "gen_missing_diag",
                    "leverage": 50.0,
                    "total_defect_score": 200,
                    "effort_tier": 4.0,
                    "courses": ["geo"],
                    "defect_counts": {"missing_diagram": 4},
                    "affected_topics": [{"type_id": "geo_t1"}],
                    "backlog_markdown": "- [ ] **Geo**",
                },
                {
                    "generator": "gen_top_prob",
                    "leverage": 15.0,
                    "total_defect_score": 30,
                    "effort_tier": 2.0,
                    "courses": ["a2", "geo"],
                    "defect_counts": {"chapter_collision": 6},
                    "affected_topics": [{"type_id": f"a2_p{i}"} for i in range(6)],
                    "backlog_markdown": "- [ ] **Improve `gen_top_prob`**",
                },
                {
                    "generator": "gen_calc_low",
                    "leverage": 12.0,
                    "total_defect_score": 12,
                    "effort_tier": 1.0,
                    "courses": ["calc"],
                    "defect_counts": {"low_variety": 3, "flat_effort": 1},
                    "affected_topics": [{"type_id": "calc_1"}, {"type_id": "calc_2"}],
                    "backlog_markdown": "- [ ] **Improve `gen_calc_low`**",
                },
            ],
        }

    def test_selects_highest_leverage_skipping_high_effort_and_failed_runs(self) -> None:
        q = self._sample_queue()

        # Default max_effort_tier=2.0 skips effort_tier=4.0 and picks gen_top_prob
        pick1 = self.sel.select_highest_leverage_target(q)
        self.assertIsNotNone(pick1["selected"])
        self.assertEqual(pick1["selected"]["generator"], "gen_top_prob")
        self.assertEqual(pick1["selected"]["branch"], "agent/improve-gen-top-prob")
        self.assertEqual(len(pick1["selected"]["sample_types"]), 5)
        self.assertEqual(len(pick1["selected"]["all_affected_types"]), 6)

        # Course filter selects calc generator directly
        pick_calc = self.sel.select_highest_leverage_target(q, course="calc")
        self.assertEqual(pick_calc["selected"]["generator"], "gen_calc_low")

        # Cooldown skips a generator whose last run failed max rounds
        with tempfile.TemporaryDirectory() as tmp:
            runs_file = Path(tmp) / "improver_runs.jsonl"
            runs_file.write_text(
                json.dumps({"generator": "gen_top_prob", "status": "failed_max_rounds"}) + "\n",
                encoding="utf-8",
            )
            pick_after_fail = self.sel.select_highest_leverage_target(q, runs_path=runs_file)
            self.assertEqual(pick_after_fail["selected"]["generator"], "gen_calc_low")

            # retry_failed=True overrides cooldown
            pick_retry = self.sel.select_highest_leverage_target(
                q, runs_path=runs_file, retry_failed=True
            )
            self.assertEqual(pick_retry["selected"]["generator"], "gen_top_prob")

    def test_skips_open_agent_pr_branch(self) -> None:
        q = self._sample_queue()
        pick = self.sel.select_highest_leverage_target(
            q, open_pr_branches=["agent/improve-gen-top-prob"]
        )
        self.assertEqual(pick["selected"]["generator"], "gen_calc_low")

    def test_compute_leverage_delta_detects_improvement_and_no_improvement(self) -> None:
        before = {
            "generator": "gen_top_prob",
            "before_defect_score": 30,
            "before_defect_counts": {"chapter_collision": 6},
        }
        after_clean = {"generators": []}
        delta_clean = self.sel.compute_leverage_delta(before, after_clean)
        self.assertTrue(delta_clean["improved"])
        self.assertEqual(delta_clean["after_defect_score"], 0)
        self.assertEqual(delta_clean["score_delta"], -30)

        after_same = {
            "generators": [
                {"generator": "gen_top_prob", "total_defect_score": 30, "defect_counts": {"chapter_collision": 6}}
            ]
        }
        delta_same = self.sel.compute_leverage_delta(before, after_same)
        self.assertFalse(delta_same["improved"])

    def test_run_improver_compiles_with_top_level_await(self) -> None:
        src = IMPROVER_WF_PATH.read_text(encoding="utf-8")
        compile(src, str(IMPROVER_WF_PATH), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
        self.assertIn('"run_implementer.py"', src)

    def test_load_sibling_module_sets_dunder_file(self) -> None:
        src = IMPROVER_WF_PATH.read_text(encoding="utf-8")
        marker = "\nasync def _run_topic_quality_improver_workflow"
        helper_src = src[: src.index(marker)]
        ns: dict = {}
        exec(compile(helper_src, str(IMPROVER_WF_PATH), "exec"), ns)
        scripts_dir = IMPROVER_WF_PATH.parent
        ri = ns["_load_sibling_module"](scripts_dir, "run_implementer.py", "_test_ri")
        sel = ns["_load_sibling_module"](scripts_dir, "select_next_target.py", "_test_sel")
        self.assertTrue(hasattr(ri, "_prepare_resume_branch"))
        self.assertTrue(hasattr(sel, "select_highest_leverage_target"))
        self.assertEqual(Path(sel.__file__).name, "select_next_target.py")


if __name__ == "__main__":
    unittest.main()
