"""Unit tests for question_engine.verification.cas and ledger."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import tempfile
import unittest

import sympy as sp

from question_engine.verification.cas import (
    assert_antiderivative,
    assert_derivative,
    assert_equation_solutions,
    assert_equivalent,
    assert_factored_form,
    assert_limit,
    assert_no_common_integer_root,
    assert_reduced_rational,
    expr_complexity,
    to_latex,
)
from question_engine.verification.ledger import (
    DEFAULT_LEDGER_PATH,
    build_ledger_from_entries,
    infer_verification_mode,
    select_next_migration_target,
    summarize_ledger,
)


@dataclass
class _FakeEntry:
    id: str
    generator: str
    category: str


class TestCasVerification(unittest.TestCase):
    def test_to_latex_renders_clean_textbook_notation(self) -> None:
        x = sp.Symbol("x")
        self.assertEqual(to_latex(sp.log(x)), r"\ln{\left(x \right)}")
        self.assertEqual(to_latex(sp.Rational(3, 4) * x**2), r"\frac{3 x^{2}}{4}")

    def test_assert_equivalent_symbolic_and_numeric(self) -> None:
        x, y = sp.symbols("x y", positive=True)
        assert_equivalent((x + 1) ** 2, x**2 + 2 * x + 1)
        assert_equivalent(sp.log(x**2 * y), 2 * sp.log(x) + sp.log(y))
        with self.assertRaises(AssertionError):
            assert_equivalent(x**2 + 1, x**2 + 2)

    def test_assert_equation_solutions_with_domain_check(self) -> None:
        x = sp.Symbol("x")
        assert_equation_solutions(x**2 - 5 * x + 6, 0, x, [2, 3])
        with self.assertRaises(AssertionError):
            assert_equation_solutions(x**2 - 5 * x + 6, 0, x, [2, 4])
        # Domain check rejects extraneous root x = -2 when x > 0 required
        with self.assertRaises(AssertionError):
            assert_equation_solutions(x**2, 4, x, [2, -2], domain_check=lambda s: s > 0)

    def test_derivative_antiderivative_and_limit(self) -> None:
        x = sp.Symbol("x")
        assert_derivative(3 * x**2 + sp.cos(x), x**3 + sp.sin(x), x)
        assert_derivative(6 * x - sp.sin(x), x**3 + sp.sin(x), x, order=2)
        assert_antiderivative(sp.Rational(1, 3) * x**3 - sp.cos(x), x**2 + sp.sin(x), x)
        assert_limit(1, sp.sin(x) / x, x, 0)
        assert_limit(sp.oo, 1 / x, x, 0, direction="+")
        with self.assertRaises(AssertionError):
            assert_antiderivative(x**3, x**2, x)

    def test_factored_form_reduced_rational_and_common_root(self) -> None:
        x = sp.Symbol("x")
        assert_factored_form((x - 2) * (x + 3), x**2 + x - 6)
        with self.assertRaises(AssertionError):
            assert_factored_form(x**2 + x - 6, x**2 + x - 6)

        assert_reduced_rational(-3, 7)
        with self.assertRaises(AssertionError):
            assert_reduced_rational(48, 8)
        with self.assertRaises(AssertionError):
            assert_reduced_rational(3, -5)

        assert_no_common_integer_root(2, 5)
        assert_no_common_integer_root(6, 15)
        with self.assertRaises(AssertionError):
            assert_no_common_integer_root(9, 27)
        with self.assertRaises(AssertionError):
            assert_no_common_integer_root(2, 8)

    def test_expr_complexity_grows_with_structure(self) -> None:
        x = sp.Symbol("x")
        simple = expr_complexity(2 * x + 1)
        harder = expr_complexity(sp.log(sp.sqrt(x**2 + 1) / (x - 3)))
        self.assertLess(simple["ops"], harder["ops"])
        self.assertLess(simple["depth"], harder["depth"])
        self.assertFalse(simple["has_transcendental"])
        self.assertTrue(harder["has_transcendental"])
        self.assertTrue(harder["has_radical"])
        self.assertTrue(harder["has_fraction"])


class TestSympyLedger(unittest.TestCase):
    def test_build_preserves_curated_fields_and_ranks_next_target(self) -> None:
        entries = [
            _FakeEntry("a2_logs_1", "log_change_of_base", "Algebra 2 — Exp & Log"),
            _FakeEntry("pc_logs_1", "log_change_of_base", "Precalculus — Exp & Log"),
            _FakeEntry("g6_ratio_word_problems", "ratio_wp", "Grade 6 — Ratios"),
            _FakeEntry("geo_vocab_1", "geo_vocabulary", "Geometry — Basics"),
        ]
        existing = {
            "generators": [
                {
                    "generator": "ratio_wp",
                    "verification_mode": "cas_plus_llm",
                    "status": "cas_verified",
                    "notes": "Migrated in PR #99",
                }
            ]
        }
        ledger = build_ledger_from_entries(entries, existing_ledger=existing)
        by_gen = {g["generator"]: g for g in ledger["generators"]}
        self.assertEqual(by_gen["ratio_wp"]["status"], "cas_verified")
        self.assertEqual(by_gen["ratio_wp"]["notes"], "Migrated in PR #99")
        self.assertEqual(by_gen["log_change_of_base"]["verification_mode"], "cas_exact")
        self.assertEqual(by_gen["log_change_of_base"]["status"], "needs_migration")
        self.assertEqual(by_gen["geo_vocabulary"]["verification_mode"], "llm_only")
        self.assertEqual(by_gen["geo_vocabulary"]["status"], "llm_only")

        summary = summarize_ledger(ledger)
        self.assertEqual(summary["total_generators"], 3)
        self.assertEqual(summary["total_topics"], 4)
        self.assertEqual(summary["generators_by_status"]["cas_verified"], 1)

        nxt = select_next_migration_target(ledger)
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt["generator"], "log_change_of_base")

    def test_committed_sympy_ledger_is_valid_json(self) -> None:
        self.assertTrue(DEFAULT_LEDGER_PATH.is_file())
        data = json.loads(DEFAULT_LEDGER_PATH.read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        self.assertGreater(data["total_generators"], 100)
        self.assertGreater(data["total_topics"], 500)
        self.assertEqual(infer_verification_mode("basic_linear", ["a1_linear"]), "cas_exact")


if __name__ == "__main__":
    unittest.main()
