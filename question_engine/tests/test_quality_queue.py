"""Unit tests for leverage-ranked quality_queue.py scanner."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import unittest

from scripts import quality_queue


@dataclass
class _Entry:
    id: str
    name: str
    generator: str
    category: str = "equations"


@dataclass
class _FakeQ:
    prompt_latex: str = ""
    prompt_text: str = ""
    answer_latex: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class _FakeTF:
    status: str = "PASS"
    hard_fails: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class TestQualityQueueScanner(unittest.TestCase):
    def test_shared_generator_fanout_ranks_above_single_leaf_and_formats_backlog(self) -> None:
        entries = [
            _Entry("a1_shared_1", "Shared 1", "shared_gen", "ch1"),
            _Entry("a1_shared_2", "Shared 2", "shared_gen", "ch1"),
            _Entry("a1_shared_3", "Shared 3", "shared_gen", "ch2"),
            _Entry("geo_missing_fig", "Missing Fig", "fig_gen", "geo_ch"),
            _Entry("g6_healthy", "Healthy", "clean_gen", "g6_ch"),
        ]

        def fake_gen(tid: str, settings: dict[str, Any]) -> list[_FakeQ]:
            d = int(settings["difficulty"])
            seed = int(settings["seed"])
            if tid.startswith("a1_shared_"):
                # Stuck pool + chapter collision between a1_shared_1 and a1_shared_2
                return [_FakeQ(prompt_latex="2x + 1 = 5", answer_latex="x = 2")]
            if tid == "geo_missing_fig":
                return [_FakeQ(prompt_latex=f"r = {d + seed}", answer_latex=f"{2 * (d + seed)}")]
            return [_FakeQ(prompt_latex=f"{seed}x + {d} = 10", answer_latex=f"{10 - d}")]

        def fake_effort(_tid: str, prompt: str, _ans: str) -> tuple[float, dict[str, Any]]:
            return (float(len(prompt)), {})

        report = quality_queue.run_quality_scan(
            entries=entries,
            difficulties=(0, 6, 15, 25),
            num_seeds=4,
            seed_salt="unit-test-salt",
            generate_fn=fake_gen,
            effort_fn=fake_effort,
            topic_fit_fn=lambda *_a, **_kw: _FakeTF("PASS"),
            visual_sig_fn=lambda _m: "",
            requires_diagram_ids={"geo_missing_fig"},
            catalog_backed_ids={"shared_gen"},
        )

        self.assertEqual(report["total_ready_types_scanned"], 5)
        self.assertEqual(report["healthy_types_count"], 1)
        self.assertEqual(report["flagged_types_count"], 4)
        self.assertEqual(len(report["generators"]), 2)

        top = report["generators"][0]
        second = report["generators"][1]
        self.assertEqual(top["generator"], "shared_gen")
        self.assertEqual(top["effort_tier"], 1.0)
        self.assertEqual(top["affected_topic_count"], 3)
        self.assertIn("stuck_pool", top["defect_counts"])
        self.assertIn("chapter_collision", top["defect_counts"])
        self.assertIn("<!-- sample-types: a1_shared_1, a1_shared_2, a1_shared_3 -->", top["backlog_markdown"])

        # Missing required diagram gets EffortTier 4.0 so quick high-fanout wins rank first
        self.assertEqual(second["generator"], "fig_gen")
        self.assertEqual(second["effort_tier"], 4.0)
        self.assertGreater(top["leverage"], second["leverage"])

    def test_crashing_effort_scorer_is_recorded_without_aborting_scan(self) -> None:
        entries = [_Entry("a2_perm", "Permutations", "perm_gen", "prob")]

        def boom_effort(_tid: str, _p: str, _a: str) -> tuple[float, dict[str, Any]]:
            raise TypeError("tuple - int")

        report = quality_queue.run_quality_scan(
            entries=entries,
            difficulties=(0, 6),
            num_seeds=2,
            seed_salt="boom-salt",
            generate_fn=lambda _t, s: [_FakeQ(prompt_latex=f"P({s['seed']},2)", answer_latex="6")],
            effort_fn=boom_effort,
            topic_fit_fn=lambda *_a, **_kw: _FakeTF("PASS"),
            visual_sig_fn=lambda _m: "",
        )
        self.assertEqual(report["flagged_types_count"], 1)
        self.assertIn("crash_or_invalid", report["topics"][0]["defects"])
        self.assertTrue(
            any("effort scorer raised TypeError" in d for d in report["topics"][0]["defect_details"])
        )


if __name__ == "__main__":
    unittest.main()
