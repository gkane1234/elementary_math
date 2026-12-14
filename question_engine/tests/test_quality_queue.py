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
            # Genuinely varied healthy topic across D bands
            if d < 5:
                return [_FakeQ(prompt_latex=f"x + {seed % 9 + 1} = {10 + d}", answer_latex=f"{10 + d - (seed % 9 + 1)}")]
            if d < 12:
                return [_FakeQ(prompt_latex=f"{seed % 5 + 2}x - {d} = {seed % 7 + 3}", answer_latex=f"{d}")]
            if d < 20:
                return [_FakeQ(prompt_latex=f"{seed % 4 + 2}(x + {d}) = {seed % 9 + 1}", answer_latex=f"{d}")]
            return [_FakeQ(prompt_latex=rf"\frac{{x + {d}}}{{{seed % 5 + 2}}} = {seed % 7 + 1}", answer_latex=f"{d}")]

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

    def test_madlib_collapse_and_cross_d_overlap_flagged_while_visual_topics_exempt(self) -> None:
        entries = [
            _Entry("a2_madlib", "Madlib Prob", "madlib_gen", "prob"),
            _Entry("geo_visual", "Visual Area", "vis_gen", "geo"),
        ]

        def fake_gen(tid: str, settings: dict[str, Any]) -> list[_FakeQ]:
            d = int(settings["difficulty"])
            seed = int(settings["seed"])
            if tid == "a2_madlib":
                a = 2 + (seed % 7) + (d // 10)
                b = 3 + ((seed // 7) % 5)
                return [
                    _FakeQ(
                        prompt_latex=rf"\text{{A bag contains {a} gold coins and {b} silver coins. Find the probability.}}",
                        answer_latex=rf"\frac{{{a}}}{{{a + b}}}",
                    )
                ]
            return [
                _FakeQ(
                    prompt_latex=r"\text{Find the area of the shaded triangle shown in the diagram.}",
                    answer_latex=f"{(seed % 10) + d}",
                    metadata={"diagram_svg": f"<svg data-d='{d}' data-s='{seed}'/>"},
                )
            ]

        report = quality_queue.run_quality_scan(
            entries=entries,
            difficulties=None,
            jitter_d=True,
            num_seeds=4,
            seed_salt="madlib-test-salt",
            generate_fn=fake_gen,
            effort_fn=lambda _t, _p, a: (float(len(a)), {}),
            topic_fit_fn=lambda *_a, **_kw: _FakeTF("PASS"),
            visual_sig_fn=lambda m: (m or {}).get("diagram_svg", ""),
        )

        # Stratified jittered D ladder matches STRATIFIED_D_BANDS
        self.assertEqual(len(report["difficulties"]), len(quality_queue.STRATIFIED_D_BANDS))
        for val, (lo, hi) in zip(report["difficulties"], quality_queue.STRATIFIED_D_BANDS):
            self.assertGreaterEqual(val, lo)
            self.assertLessEqual(val, hi)

        by_tid = {t["type_id"]: t for t in report["topics"]}
        self.assertIn("madlib_collapse", by_tid["a2_madlib"]["defects"])
        self.assertIn("cross_d_skeleton_overlap", by_tid["a2_madlib"]["defects"])
        # Visual diagram topic with varying SVG must NOT be flagged as madlib_collapse
        self.assertNotIn("madlib_collapse", by_tid["geo_visual"]["defects"])
        self.assertNotIn("cross_d_skeleton_overlap", by_tid["geo_visual"]["defects"])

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
