"""Unit tests for rotating seeds and strict verification in scripts/ci_pr_samples.py."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import tempfile
from typing import Any
import unittest

from scripts import ci_pr_samples


@dataclass
class _FakeQuestion:
    prompt_latex: str = ""
    prompt_text: str = ""
    answer_latex: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class TestCiPrSamplesStrict(unittest.TestCase):
    def test_derive_audit_seeds_rotates_with_salt_and_is_reproducible(self) -> None:
        s1 = ci_pr_samples.derive_audit_seeds("commit_aaa", "quadratic_factoring", 10, count=5)
        s1_again = ci_pr_samples.derive_audit_seeds("commit_aaa", "quadratic_factoring", 10, count=5)
        s2 = ci_pr_samples.derive_audit_seeds("commit_bbb", "quadratic_factoring", 10, count=5)
        s_other_d = ci_pr_samples.derive_audit_seeds("commit_aaa", "quadratic_factoring", 15, count=5)

        self.assertEqual(len(s1), 5)
        self.assertEqual(len(set(s1)), 5)
        self.assertEqual(s1, s1_again)
        self.assertNotEqual(s1, s2)
        self.assertNotEqual(s1, s_other_d)

    def test_resolve_seed_salt_random_produces_fresh_nonces(self) -> None:
        a = ci_pr_samples.resolve_seed_salt("random", strict=True)
        b = ci_pr_samples.resolve_seed_salt("random", strict=True)
        self.assertTrue(a.startswith("rand-"))
        self.assertNotEqual(a, b)
        self.assertEqual(ci_pr_samples.resolve_seed_salt("", strict=False), "")

    def test_validate_latex_python_catches_real_syntax_bugs(self) -> None:
        self.assertIsNone(
            ci_pr_samples.validate_latex_python(
                r"\text{Write the ratio } 15:6 \text{ as } \frac{5}{2} \left(x + 1\right)."
            )
        )
        self.assertIsNotNone(ci_pr_samples.validate_latex_python("\text{tab corrupted}"))
        self.assertIsNotNone(ci_pr_samples.validate_latex_python(r"\frac{1}{2"))
        self.assertIsNotNone(ci_pr_samples.validate_latex_python(r"\left(x + 1"))
        self.assertIsNotNone(ci_pr_samples.validate_latex_python("None"))
        # Legitimate English "None of the above" inside \text{...} must NOT fail
        self.assertIsNone(ci_pr_samples.validate_latex_python(r"\text{None of the above}"))

    def test_coincidence_tolerant_variety_allows_rare_collision_but_fails_stuck_pool(self) -> None:
        # 4 distinct out of 5 draws (one rare coincidence) -> 0 hard issues
        def gen_with_one_coincidence(_tid: str, settings: dict[str, Any]) -> list[_FakeQuestion]:
            d = int(settings["difficulty"])
            seed = int(settings["seed"])
            bucket = seed % 4  # across 5 seeds, at least 1 collision, >=3 distinct
            return [
                _FakeQuestion(
                    prompt_latex=f"x + {d + bucket} = {2 * d + bucket}",
                    answer_latex=f"x = {d}",
                )
            ]

        res_ok = ci_pr_samples.audit_type_report(
            "fake_linear",
            difficulties=(0, 5, 10, 15),
            seeds=(10, 11, 12, 13, 14),
            seed_salt="test-salt",
            generate_fn=gen_with_one_coincidence,
            registered_types={"fake_linear": object()},
            effort_fn=lambda _t, _p, _a: (float(len(_p)), {}),
        )
        self.assertEqual(res_ok.hard_issues, [])

        # Completely stuck pool (1 distinct draw across all 5 seeds at D >= 5) -> hard fail
        def gen_stuck(_tid: str, settings: dict[str, Any]) -> list[_FakeQuestion]:
            d = int(settings["difficulty"])
            return [_FakeQuestion(prompt_latex=f"x + 1 = {d}", answer_latex=f"{d - 1}")]

        res_stuck = ci_pr_samples.audit_type_report(
            "fake_stuck",
            difficulties=(0, 5, 10),
            seeds=(10, 11, 12, 13, 14),
            seed_salt="test-salt",
            generate_fn=gen_stuck,
            registered_types={"fake_stuck": object()},
            effort_fn=lambda _t, _p, _a: (5.0, {}),
        )
        self.assertTrue(any("stuck on 1 identical question" in h for h in res_stuck.hard_issues))

    def test_visual_diagrams_prevent_false_duplicate_flag_on_shared_stem(self) -> None:
        def gen_diagram(_tid: str, settings: dict[str, Any]) -> list[_FakeQuestion]:
            seed = int(settings["seed"])
            d = int(settings["difficulty"])
            return [
                _FakeQuestion(
                    prompt_latex=r"\text{Find the area of the triangle shown.}",
                    answer_latex=r"12\text{ cm}^{2}",
                    metadata={"diagram_svg": f"<svg data-seed='{seed}' data-d='{d}'/>"},
                )
            ]

        res = ci_pr_samples.audit_type_report(
            "fake_geo",
            difficulties=(0, 5, 10),
            seeds=(1, 2, 3, 4, 5),
            seed_salt="geo-salt",
            generate_fn=gen_diagram,
            registered_types={"fake_geo": object()},
            effort_fn=lambda _t, _p, _a: (4.0, {}),
        )
        self.assertEqual(res.hard_issues, [])

    def test_nondeterministic_global_rng_and_cost_pad_are_hard_failures(self) -> None:
        counter = {"n": 0}

        def gen_leaky(_tid: str, _settings: dict[str, Any]) -> list[_FakeQuestion]:
            counter["n"] += 1
            return [
                _FakeQuestion(
                    prompt_latex=f"x = {counter['n']}",
                    answer_latex=f"{counter['n']}",
                    metadata={"cost_spend": {"cost_pad": 4.0}},
                )
            ]

        res = ci_pr_samples.audit_type_report(
            "fake_leaky",
            difficulties=(0, 5),
            seeds=(1, 2, 3, 4, 5),
            seed_salt="leak-salt",
            generate_fn=gen_leaky,
            registered_types={"fake_leaky": object()},
            effort_fn=lambda _t, _p, _a: (1.0, {}),
        )
        self.assertTrue(any("non-deterministic" in h for h in res.hard_issues))
        self.assertTrue(any("cost_pad" in h for h in res.hard_issues))

    def test_strict_cli_passes_real_topic_and_skips_cleanly_without_marker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            body_no_tag = Path(tmp) / "pr_body.md"
            out_md = Path(tmp) / "out.md"
            body_no_tag.write_text("Web-only PR with no sample-types marker.\n", encoding="utf-8")
            rc_empty = ci_pr_samples.main(
                ["--pr-body-file", str(body_no_tag), "--strict", "--seed-salt", "abc1234", "--out", str(out_md)]
            )
            self.assertEqual(rc_empty, 0)

            rc_real = ci_pr_samples.main(
                [
                    "--types",
                    "g6_distributive_property_numeric,quadratic_factoring",
                    "--strict",
                    "--seed-salt",
                    "abc1234",
                    "--out",
                    str(out_md),
                ]
            )
            self.assertEqual(rc_real, 0)
            rendered = out_md.read_text(encoding="utf-8")
            self.assertIn("Audit seed salt: `abc1234`", rendered)
            self.assertIn("Structural check: **PASS**", rendered)

    def test_audit_types_batch_invokes_katex_once_across_all_types(self) -> None:
        calls = {"n": 0}

        def fake_katex(snippets: list[str], *, repo_root: Path | None = None):
            calls["n"] += 1
            return {}, True

        results = ci_pr_samples.audit_types_batch(
            ["t1", "t2", "t3"],
            difficulties=(0, 5),
            seeds=(1, 2, 3, 4),
            seed_salt="batch-salt",
            generate_fn=lambda t, s: [_FakeQuestion(prompt_latex=f"{t}+{s['seed']}", answer_latex=str(s["seed"]))],
            registered_types={"t1": object(), "t2": object(), "t3": object()},
            effort_fn=lambda _t, _p, _a: (float(len(_p)), {}),
            katex_batch_fn=fake_katex,
        )
        self.assertEqual(len(results), 3)
        self.assertEqual(calls["n"], 1)
        self.assertTrue(all(r.katex_checked and not r.hard_issues for r in results))


if __name__ == "__main__":
    unittest.main()
