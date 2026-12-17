"""Unit tests for Windows binary discovery, strict sample wiring, and telemetry in run_implementer.py."""

from __future__ import annotations

import ast
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN_IMPLEMENTER_PATH = REPO_ROOT / ".agents" / "skills" / "project-improver" / "scripts" / "run_implementer.py"


def _load_run_implementer_helpers():
    """Compile run_implementer.py stripping only the trailing top-level workflow await guard."""
    source = RUN_IMPLEMENTER_PATH.read_text(encoding="utf-8")
    # Ensure top-level await is syntactically valid in run_workflow (PyCF_ALLOW_TOP_LEVEL_AWAIT).
    compile(source, str(RUN_IMPLEMENTER_PATH), "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)

    marker = '\nif "WORKSPACES" in globals() and "agent" in globals():'
    idx = source.rfind(marker)
    assert idx != -1, "Expected workflow runtime guard at bottom of run_implementer.py"
    importable_src = source[:idx] + "\n"

    spec = importlib.util.spec_from_loader("run_implementer_helpers", loader=None)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    exec(compile(importable_src, str(RUN_IMPLEMENTER_PATH), "exec"), module.__dict__)
    return module


class TestImplementerWindowsAndTelemetry(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_run_implementer_helpers()

    def test_windows_store_stub_is_rejected(self) -> None:
        self.assertTrue(
            self.mod._is_windows_store_stub(
                r"C:\Users\alice\AppData\Local\Microsoft\WindowsApps\python.exe"
            )
        )
        self.assertFalse(
            self.mod._is_windows_store_stub(
                r"C:\Users\alice\AppData\Local\Python\bin\python.exe"
            )
        )

    def test_find_env_bin_windows_skips_store_stub_and_extensionless_npm(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            lad = home / "AppData" / "Local"
            node_dir = lad / "nodejs-portable" / "node-v22.23.4-win-x64"
            node_dir.mkdir(parents=True)
            # Extensionless /bin/sh wrapper (must NOT be picked on Windows)
            (node_dir / "npm").write_text("#!/bin/sh\n", encoding="utf-8")
            npm_cmd = node_dir / "npm.cmd"
            npm_cmd.write_text("@echo off\r\n", encoding="utf-8")

            py_bin = lad / "Python" / "bin" / "python.exe"
            py_bin.parent.mkdir(parents=True)
            py_bin.write_bytes(b"MZ-fake-pe")

            stub_py = lad / "Microsoft" / "WindowsApps" / "python.exe"
            stub_py.parent.mkdir(parents=True)
            stub_py.write_bytes(b"stub")

            def fake_which(cmd: str, path: str | None = None) -> str | None:
                if cmd.startswith("python"):
                    return str(stub_py)
                return None

            found_npm = self.mod._find_env_bin(
                "npm",
                repo_root=root,
                is_windows=True,
                env={"LOCALAPPDATA": str(lad), "PATH": ""},
                home=home,
                which_fn=fake_which,
            )
            self.assertEqual(Path(found_npm), npm_cmd)

            found_py = self.mod._find_env_bin(
                "python",
                repo_root=root,
                is_windows=True,
                env={"LOCALAPPDATA": str(lad), "PATH": str(stub_py.parent)},
                home=home,
                which_fn=fake_which,
            )
            # Either sys.executable (real running Python) or lad/Python/bin/python.exe, never WindowsApps stub
            self.assertTrue(found_py)
            self.assertFalse(self.mod._is_windows_store_stub(found_py))

            # Single-pass PATH scan must find a custom dir even when WindowsApps comes FIRST in PATH
            custom_dir = root / "custom_python"
            custom_dir.mkdir()
            custom_py = custom_dir / "python.exe"
            custom_py.write_bytes(b"MZ-custom")
            found_after_stub = self.mod._find_env_bin(
                "python",
                repo_root=root,
                is_windows=True,
                env={
                    "LOCALAPPDATA": str(lad),
                    "PATH": f"{stub_py.parent}{os.pathsep}{custom_dir}",
                },
                home=home,
            )
            self.assertEqual(Path(found_after_stub), custom_py)

    def test_find_env_bin_windows_prefers_conda_math312_and_venv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            conda_py = home / "miniconda3" / "envs" / "math312" / "python.exe"
            conda_py.parent.mkdir(parents=True)
            conda_py.write_bytes(b"MZ-conda")

            found = self.mod._find_env_bin(
                "python",
                repo_root=root,
                is_windows=True,
                env={"PATH": ""},
                home=home,
                which_fn=lambda *_a, **_kw: None,
            )
            self.assertEqual(Path(found), conda_py)

    def test_build_ci_samples_cmd_detects_strict_and_seed_salt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            scripts = ws / "scripts"
            scripts.mkdir()
            ci_script = scripts / "ci_pr_samples.py"

            # Legacy script without --strict
            ci_script.write_text("def main(): pass\n", encoding="utf-8")
            cmd, uses_strict = self.mod._build_ci_samples_cmd(
                "python", ws, ["g6_ratios", "quadratic_factoring"], commit_sha="abcdef1234567890"
            )
            self.assertFalse(uses_strict)
            self.assertEqual(cmd, ["python", "scripts/ci_pr_samples.py", "--types", "g6_ratios,quadratic_factoring"])

            # Upgraded script supporting --strict and --seed-salt
            ci_script.write_text('parser.add_argument("--strict")\nparser.add_argument("--seed-salt")\n', encoding="utf-8")
            cmd2, uses_strict2 = self.mod._build_ci_samples_cmd(
                "python", ws, ["g6_ratios"], commit_sha="abcdef1234567890"
            )
            self.assertTrue(uses_strict2)
            self.assertEqual(
                cmd2,
                [
                    "python",
                    "scripts/ci_pr_samples.py",
                    "--types",
                    "g6_ratios",
                    "--strict",
                    "--seed-salt",
                    "abcdef123456",
                ],
            )

            # Blind per-round reviewer salt overrides commit_sha without truncation
            blind1 = self.mod._make_blind_reviewer_salt(1)
            blind2 = self.mod._make_blind_reviewer_salt(2)
            self.assertTrue(blind1.startswith("rev-r1-"))
            self.assertTrue(blind2.startswith("rev-r2-"))
            self.assertNotEqual(blind1, blind2)
            cmd3, uses_strict3 = self.mod._build_ci_samples_cmd(
                "python", ws, ["g6_ratios"], commit_sha="abcdef1234567890", seed_salt=blind1
            )
            self.assertTrue(uses_strict3)
            self.assertEqual(cmd3[-2:], ["--seed-salt", blind1])

    def test_telemetry_state_and_runs_jsonl_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            state_path = self.mod._write_improver_state(
                repo,
                {"active": True, "phase": "Round 1/3 — Implement", "item_title": "Test item"},
            )
            self.assertTrue(state_path.is_file())
            loaded_state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertTrue(loaded_state["active"])
            self.assertEqual(loaded_state["item_title"], "Test item")
            self.assertIn("updated_at", loaded_state)

            runs_path = self.mod._append_improver_run(
                repo,
                {"status": "draft_pr_opened", "item_title": "Test item", "duration_sec": 42.5},
            )
            self.mod._append_improver_run(
                repo,
                {"status": "failed_max_rounds", "item_title": "Second item", "duration_sec": 95.1},
            )
            lines = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0]["status"], "draft_pr_opened")
            self.assertEqual(lines[1]["item_title"], "Second item")
            self.assertIn("finished_at", lines[0])

    def test_find_prior_failed_run_resumes_criticisms_until_pr_opened(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.mod._append_improver_run(
                repo,
                {
                    "status": "failed_max_rounds",
                    "branch": "agent/improve-foo",
                    "generator": "foo_gen",
                    "final_criticisms": ["Fix high-D scaling", "Avoid trivial powers"],
                    "rounds": [{"round": 3, "commit_sha": "abc1234567890"}],
                },
            )
            prior = self.mod._find_prior_failed_run(repo, "agent/improve-foo", generator="foo_gen")
            self.assertIsNotNone(prior)
            self.assertEqual(prior["status"], "failed_max_rounds")
            self.assertEqual(prior["criticisms"], ["Fix high-D scaling", "Avoid trivial powers"])
            self.assertEqual(prior["last_commit"], "abc1234567890")

            # Once a later run opens a PR, prior failed run is no longer returned
            self.mod._append_improver_run(
                repo,
                {
                    "status": "draft_pr_opened",
                    "branch": "agent/improve-foo",
                    "generator": "foo_gen",
                },
            )
            self.assertIsNone(self.mod._find_prior_failed_run(repo, "agent/improve-foo", generator="foo_gen"))

    def test_detect_and_prepare_resume_branch_in_temp_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.mod._run(["git", "init", "-b", "main"], repo)
            self.mod._run(["git", "config", "user.email", "test@example.com"], repo)
            self.mod._run(["git", "config", "user.name", "Test User"], repo)
            (repo / "a.txt").write_text("base\n", encoding="utf-8")
            self.mod._run(["git", "add", "a.txt"], repo)
            self.mod._run(["git", "commit", "-m", "base"], repo)

            # No feature branch yet
            sha0, ahead0 = self.mod._detect_resume_branch(repo, "agent/improve-foo", base_ref="main")
            self.assertIsNone(sha0)
            self.assertEqual(ahead0, 0)

            # Create branch with 1 commit ahead of main
            self.mod._run(["git", "checkout", "-b", "agent/improve-foo"], repo)
            (repo / "a.txt").write_text("round 1\n", encoding="utf-8")
            self.mod._run(["git", "add", "a.txt"], repo)
            self.mod._run(["git", "commit", "-m", "round 1"], repo)
            _, tip, _ = self.mod._run(["git", "rev-parse", "HEAD"], repo)
            self.mod._run(["git", "checkout", "main"], repo)

            self.mod._append_improver_run(
                repo,
                {
                    "status": "failed_max_rounds",
                    "branch": "agent/improve-foo",
                    "generator": "foo_gen",
                    "final_criticisms": ["Fix D=25 tier"],
                },
            )
            info = self.mod._prepare_resume_branch(repo, "agent/improve-foo", generator="foo_gen", base_ref="main")
            self.assertTrue(info["resumed"])
            self.assertEqual(info["commit_sha"], tip.strip())
            self.assertEqual(info["commits_ahead"], 1)
            self.assertEqual(info["prior_criticisms"], ["Fix D=25 tier"])

    def test_build_fix_playbook_index_is_compact_and_prioritizes_matches(self) -> None:
        index_text = self.mod._build_fix_playbook_index(
            REPO_ROOT, defect_keys=["nondeterministic_seed", "chapter_collision"]
        )
        lines = index_text.splitlines()
        self.assertGreaterEqual(len(lines), 4)
        self.assertIn("FIX_PLAYBOOK.md", lines[0])
        # Matching defects appear immediately after header with [match] tag
        self.assertIn("[match]", lines[1])
        self.assertIn("[match]", lines[2])
        # Prompt injection stays compact (only 1-line summaries, never full **Root cause:** body)
        self.assertNotIn("**Root cause:**", index_text)
        self.assertLess(len(index_text), 2000)

        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.mod._build_fix_playbook_index(Path(tmp)), "")

    def test_load_pr_disagreement_feedback_matches_pr_number(self) -> None:
        notes = self.mod._load_pr_disagreement_feedback(REPO_ROOT, pr_number=48)
        self.assertTrue(any("cal_0004" in n and "PR #48" in n for n in notes))
        self.assertEqual(self.mod._load_pr_disagreement_feedback(REPO_ROOT, pr_number=999999), [])

    def test_check_forbidden_effort_edits_and_review_schema_blind_rankings(self) -> None:
        self.assertIn("blind_rankings", self.mod.REVIEW_SCHEMA["properties"])

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.mod._run(["git", "init", "-b", "main"], repo)
            self.mod._run(["git", "config", "user.email", "test@example.com"], repo)
            self.mod._run(["git", "config", "user.name", "Test User"], repo)
            effort_dir = repo / "question_engine" / "ml"
            gen_dir = repo / "question_engine" / "generators"
            effort_dir.mkdir(parents=True)
            gen_dir.mkdir(parents=True)
            (effort_dir / "effort.py").write_text("# locked\n", encoding="utf-8")
            (gen_dir / "foo.py").write_text("x = 1\n", encoding="utf-8")
            self.mod._run(["git", "add", "."], repo)
            self.mod._run(["git", "commit", "-m", "base"], repo)

            self.mod._run(["git", "checkout", "-b", "agent/improve-foo"], repo)
            (gen_dir / "foo.py").write_text("x = 2\n", encoding="utf-8")
            self.mod._run(["git", "add", "question_engine/generators/foo.py"], repo)
            self.mod._run(["git", "commit", "-m", "safe edit"], repo)
            self.assertEqual(self.mod._check_forbidden_effort_edits(repo, base_ref="main"), [])

            (effort_dir / "effort.py").write_text("# hacked\n", encoding="utf-8")
            self.mod._run(["git", "add", "question_engine/ml/effort.py"], repo)
            self.mod._run(["git", "commit", "-m", "forbidden edit"], repo)
            self.assertEqual(
                self.mod._check_forbidden_effort_edits(repo, base_ref="main"),
                ["question_engine/ml/effort.py"],
            )
            self.assertEqual(
                self.mod._check_forbidden_effort_edits(repo, base_ref="main", allow_effort_edit=True),
                [],
            )


if __name__ == "__main__":
    unittest.main()

