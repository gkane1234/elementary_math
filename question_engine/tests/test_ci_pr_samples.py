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
            self.assertIn("D ladder:", rendered)
            self.assertTrue(
                "Structural check: **PASS**" in rendered or "Structural check: **WARN**" in rendered
            )
            # Every D in the 6-band ladder should display all 5 draws (30 rows per type -> 60 rows total).
            table_rows = [ln for ln in rendered.splitlines() if ln.startswith("| ") and not ln.startswith("| D |")]
            self.assertEqual(len(table_rows), 60)

    def test_derive_audit_difficulties_rotates_within_stratified_bands(self) -> None:
        d1 = ci_pr_samples.derive_audit_difficulties("salt_a", "quadratic_factoring")
        d1_again = ci_pr_samples.derive_audit_difficulties("salt_a", "quadratic_factoring")
        d2 = ci_pr_samples.derive_audit_difficulties("salt_b", "quadratic_factoring")
        self.assertEqual(d1, d1_again)
        self.assertEqual(len(d1), len(ci_pr_samples.STRATIFIED_D_BANDS))
        for val, (lo, hi) in zip(d1, ci_pr_samples.STRATIFIED_D_BANDS):
            self.assertGreaterEqual(val, lo)
            self.assertLessEqual(val, hi)
        self.assertNotEqual(d1, d2)

    def test_render_latex_for_gfm_renders_math_unwraps_text_and_never_truncates(self) -> None:
        pure = ci_pr_samples.render_latex_for_gfm(r"\frac{175}{429}")
        self.assertEqual(pure, r"$\frac{175}{429}$")

        mixed = ci_pr_samples.render_latex_for_gfm(
            r"\text{Given } P(A) = \frac{1}{2} \text{ and } P(B \mid A) = \frac{2}{3}\text{, find } P(A \text{ and } B)."
        )
        self.assertIn(r"$P(A) = \frac{1}{2}$", mixed)
        self.assertIn(r"$P(B \mid A) = \frac{2}{3}$", mixed)
        self.assertIn(r"$P(A \text{ and } B)$.", mixed)
        self.assertNotIn(r"\text{Given", mixed)

        pipe_math = ci_pr_samples.render_latex_for_gfm(r"|x - 3| \le 5")
        self.assertNotIn("|", pipe_math)
        self.assertIn(r"\vert", pipe_math)

        long_text = (
            r"\text{A very long word problem statement with many details that previously exceeded "
            r"one hundred sixty characters by a wide margin so we must be completely certain that "
            r"zero characters are ever truncated with an ellipsis when rendering the PR report.}"
        )
        rendered_long = ci_pr_samples.render_latex_for_gfm(long_text)
        self.assertNotIn("…", rendered_long)
        self.assertIn("rendering the PR report.", rendered_long)

    def test_madlib_skeleton_collapse_is_soft_warning_never_hard_failure(self) -> None:
        # Different numbers each seed -> passes exact uniqueness, but collapses to 1 skeleton -> soft warning ONLY.
        def gen_madlib(_tid: str, settings: dict[str, Any]) -> list[_FakeQuestion]:
            d = int(settings["difficulty"])
            seed = int(settings["seed"])
            a = 2 + (seed % 7)
            b = 3 + ((seed // 7) % 5)
            return [
                _FakeQuestion(
                    prompt_latex=rf"\text{{A bag has {a} gold and {b} silver coins. Find the probability.}}",
                    answer_latex=rf"\frac{{{a}}}{{{a + b}}}",
                )
            ]

        res = ci_pr_samples.audit_type_report(
            "fake_madlib",
            difficulties=(1, 6, 11, 15),
            seeds=(10, 11, 12, 13, 14),
            seed_salt="madlib-salt",
            generate_fn=gen_madlib,
            registered_types={"fake_madlib": object()},
            effort_fn=lambda _t, p, _a: (float(len(p)), {}),
        )
        self.assertEqual(res.hard_issues, [])
        self.assertTrue(any("madlib skeleton collapse" in w for w in res.soft_warnings))
        self.assertTrue(any("share identical prompt skeleton set" in w for w in res.soft_warnings))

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

    def test_compositional_gates_catch_duplicates_form_concentration_and_narrow_pool(self) -> None:
        # 1) Same-D duplicate + form concentration collapse on compositional metadata
        def gen_collapsed(_tid: str, settings: dict[str, Any]) -> list[_FakeQuestion]:
            d = int(settings["difficulty"])
            seed = int(settings["seed"])
            # Always same form_id ("madlib_form") for 4/5 or 5/5 draws, and only 2 numeric choices at D>=10
            val = seed % 2
            return [
                _FakeQuestion(
                    prompt_latex=rf"\text{{How many ways to pick from {d + val}?}}",
                    answer_latex=str(d + val),
                    metadata={
                        "form_id": "madlib_form" if seed % 7 != 0 else "other_form",
                        "sub_form": "narrow_sub",
                        "form_d_cost": float(d),
                        "compositional_effort": float(d + 1),
                    },
                )
            ]

        res = ci_pr_samples.audit_type_report(
            "fake_comp_bad",
            difficulties=(1, 6, 12, 23),
            seeds=None,
            seed_salt="comp-gate-salt",
            num_seeds=5,
            generate_fn=gen_collapsed,
            registered_types={"fake_comp_bad": object()},
            effort_fn=lambda _t, p, _a, metadata=None: (float((metadata or {}).get("compositional_effort", 5.0)), {}),
        )
        self.assertTrue(any("verbatim duplicate draw(s)" in h for h in res.hard_issues))
        self.assertTrue(any("form concentration collapse" in h for h in res.hard_issues))
        self.assertTrue(any("16-draw probe" in h for h in res.hard_issues))

        # 2) Properly varied compositional generator with >=15 items across multiple forms passes
        def gen_healthy(_tid: str, settings: dict[str, Any]) -> list[_FakeQuestion]:
            d = int(settings["difficulty"])
            seed = int(settings["seed"])
            used = settings.get("_batch_used_forms")
            forms = [f"f{i}" for i in range(4)]
            fid = forms[seed % 4]
            if isinstance(used, dict):
                fid = min(forms, key=lambda f: (used.get(f, 0), f))
                used[fid] = used.get(fid, 0) + 1
            n = 5 + (seed % 11)
            k = 2 + ((seed // 11) % 3)
            return [
                _FakeQuestion(
                    prompt_latex=rf"\text{{[{fid}] Choose {k} from {n + d}?}}",
                    answer_latex=str(n * k + d),
                    metadata={
                        "form_id": fid,
                        "sub_form": f"{fid}_sub{seed % 3}",
                        "form_d_cost": float(d),
                        "compositional_effort": float(d + 1),
                    },
                )
            ]

        res_ok = ci_pr_samples.audit_type_report(
            "fake_comp_good",
            difficulties=(1, 6, 12, 23),
            seeds=None,
            seed_salt="comp-gate-good",
            num_seeds=5,
            generate_fn=gen_healthy,
            registered_types={"fake_comp_good": object()},
            effort_fn=lambda _t, _p, _a, metadata=None: (float((metadata or {}).get("compositional_effort", 5.0)), {}),
        )
        self.assertEqual(res_ok.hard_issues, [])

    def test_blind_review_packet_strips_labels_and_verify_ranking_catches_inversions(self) -> None:
        def gen_ordered(_tid: str, settings: dict[str, Any]) -> list[_FakeQuestion]:
            d = int(settings["difficulty"])
            seed = int(settings["seed"])
            return [
                _FakeQuestion(
                    prompt_latex=rf"\text{{Solve problem of difficulty tier {(seed % 5) + d * 10}.}}",
                    answer_latex=str(d),
                    metadata={"form_id": f"secret_form_d{d}", "compositional_effort": float(d)},
                )
            ]

        packet_md, key = ci_pr_samples.build_blind_review_packet(
            ["fake_ordered"],
            seed_salt="blind-packet-salt",
            num_seeds=3,
            difficulties=(1, 6, 11, 16, 20, 25),
            generate_fn=gen_ordered,
            registered_types={"fake_ordered": object()},
        )
        self.assertNotIn("| Effort |", packet_md)
        self.assertNotIn("| D | Seed |", packet_md)
        self.assertNotIn("secret_form_", packet_md)
        self.assertIn("| # | Prompt | Answer |", packet_md)
        for lbl in ("Slice A", "Slice B", "Slice C", "Slice D", "Slice E", "Slice F"):
            self.assertIn(f"### {lbl}", packet_md)

        expected = key["fake_ordered"]["expected_order"]
        slice_to_d = key["fake_ordered"]["slice_to_d"]
        # Ensure packet actually shuffled order
        self.assertNotEqual(expected, ["Slice A", "Slice B", "Slice C", "Slice D", "Slice E", "Slice F"])

        chk_pass = ci_pr_samples.verify_blind_slice_ranking(expected, expected, slice_to_d)
        self.assertTrue(chk_pass["passed"])
        self.assertEqual(chk_pass["tau"], 1.0)
        self.assertEqual(chk_pass["inversions"], [])

        # Inverted high-D vs low-D slices must fail deterministically
        bad_order = list(expected)
        bad_order[0], bad_order[-1] = bad_order[-1], bad_order[0]
        chk_fail = ci_pr_samples.verify_blind_slice_ranking(bad_order, expected, slice_to_d)
        self.assertFalse(chk_fail["passed"])
        self.assertGreaterEqual(len(chk_fail["inversions"]), 1)


if __name__ == "__main__":
    unittest.main()

