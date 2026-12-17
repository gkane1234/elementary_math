"""Unit tests for 3-axis difficulty budgeting, soft-D form selection, overlap policy, and contexts."""

from __future__ import annotations

import random
import unittest

from question_engine.frameworks.form_selector import (
    FormSpec,
    ModifierSpec,
    resolve_rng,
    resolve_skill_policy,
    select_form,
    select_modifiers,
    soft_d_weight,
    split_difficulty_budget,
)
from question_engine.frameworks.primitives.openstax_form_catalogs import (
    live_quality_form_weights,
)
from question_engine.word_problems.contexts import (
    BINARY_TRIAL_CONTEXTS,
    CONTAINER_DRAW_CONTEXTS,
    pick_context,
)


class TestFormSelector(unittest.TestCase):
    def test_soft_d_weight_overlaps_smoothly_without_step_cliffs(self) -> None:
        # Adjacent forms centered at 6 and 12 should both have meaningful weight at D=9.
        w_low = soft_d_weight(9.0, d_cost=6.0, d_spread=5.5, d_min=0.0, d_max=15.0)
        w_mid = soft_d_weight(9.0, d_cost=12.0, d_spread=5.5, d_min=4.0, d_max=20.0)
        self.assertGreater(w_low, 0.3)
        self.assertGreater(w_mid, 0.3)
        # Strictly outside explicit bounds -> 0
        self.assertEqual(soft_d_weight(20.0, d_cost=2.0, d_spread=4.0, d_min=0.0, d_max=10.0), 0.0)
        # Open-ended top-tier form stays active at high D
        self.assertGreaterEqual(soft_d_weight(30.0, d_cost=20.0, d_spread=5.5, d_min=12.0, d_max=None), 0.55)

    def test_constrained_budget_split_prevents_axis_hacking_and_respects_core_cap(self) -> None:
        rng = random.Random(42)
        for _ in range(50):
            sp = split_difficulty_budget(23.0, rng=rng, allow_composition=True)
            self.assertAlmostEqual(sp.core_d + sp.material_d + sp.composition_d, 23.0, places=2)
            # Core must carry a genuine share (cannot fake D=23 with trivial core + huge numbers)
            self.assertGreaterEqual(sp.core_d, 23.0 * 0.44)
            self.assertLessEqual(sp.material_d, 23.0 * 0.36)

        # When composition is disabled, composition_d must be 0
        sp_no_comp = split_difficulty_budget(20.0, rng=random.Random(7), allow_composition=False)
        self.assertEqual(sp_no_comp.composition_d, 0.0)
        self.assertAlmostEqual(sp_no_comp.core_d + sp_no_comp.material_d, 20.0, places=2)

        # When core_cap binds (e.g. cap chain depth), excess flows to composition/material within caps
        sp_capped = split_difficulty_budget(
            24.0,
            rng=random.Random(9),
            allow_composition=True,
            core_cap=10.0,
            composition_cap=10.0,
            material_cap=8.0,
        )
        self.assertLessEqual(sp_capped.core_d, 10.0)
        self.assertGreater(sp_capped.composition_d, 0.0)

    def test_skill_policy_gates_external_overlaps_and_respects_recency_costs(self) -> None:
        forms = [
            FormSpec("core_basic", d_cost=12.0, d_spread=6.0, skill_relation="core"),
            FormSpec(
                "recent_combo",
                d_cost=12.0,
                d_spread=6.0,
                skill_relation="recent_coreq",
                required_skills=frozenset({"complement_rule"}),
            ),
            FormSpec(
                "old_prereq_form",
                d_cost=12.0,
                d_spread=6.0,
                skill_relation="old_prereq",
                required_skills=frozenset({"fractions"}),
            ),
            FormSpec(
                "ext_overlap",
                d_cost=12.0,
                d_spread=6.0,
                skill_relation="external_overlap",
                required_skills=frozenset({"combinatorics"}),
            ),
        ]
        # Recency cost scaling: old_prereq < recent_coreq < core
        self.assertLess(forms[2].effective_cost, forms[1].effective_cost)
        self.assertLess(forms[1].effective_cost, forms[0].effective_cost)

        # Standalone mode: external_overlap is strictly blocked
        standalone = resolve_skill_policy(
            {},
            recent_coreqs=("complement_rule",),
            old_prereqs=("fractions",),
        )
        rng = random.Random(123)
        seen_standalone = {
            select_form(forms, d=12.0, rng=rng, skill_policy=standalone).form_id
            for _ in range(80)
        }
        self.assertNotIn("ext_overlap", seen_standalone)
        self.assertIn("core_basic", seen_standalone)
        self.assertIn("recent_combo", seen_standalone)

        # Opt-in allowed_overlaps unlocks ext_overlap
        opt_in = resolve_skill_policy(
            {"allowed_overlaps": ["combinatorics"]},
            recent_coreqs=("complement_rule",),
            old_prereqs=("fractions",),
        )
        rng_opt = random.Random(123)
        seen_opt_in = {
            select_form(forms, d=12.0, rng=rng_opt, skill_policy=opt_in).form_id
            for _ in range(120)
        }
        self.assertIn("ext_overlap", seen_opt_in)

        # Explicit allow_<skill>=False or prereq_caps=0 denies a skill
        denied = resolve_skill_policy(
            {"allow_complement_rule": False, "prereq_caps": {"fractions": 0}},
            recent_coreqs=("complement_rule",),
            old_prereqs=("fractions",),
        )
        rng_denied = random.Random(123)
        seen_denied = {
            select_form(forms, d=12.0, rng=rng_denied, skill_policy=denied).form_id
            for _ in range(40)
        }
        self.assertEqual(seen_denied, {"core_basic"})

    def test_batch_anti_repetition_and_live_quality_weights(self) -> None:
        forms = [
            FormSpec("f1", d_cost=12.0, d_spread=6.0),
            FormSpec("f2", d_cost=12.0, d_spread=6.0),
            FormSpec("f3", d_cost=12.0, d_spread=6.0),
            FormSpec("f4", d_cost=12.0, d_spread=6.0),
        ]
        used: dict[str, int] = {}
        rng = random.Random(99)
        picks = [select_form(forms, d=12.0, rng=rng, used_form_counts=used).form_id for _ in range(4)]
        # Strong anti-repetition decay should cover at least 3-4 distinct forms in 4 draws
        self.assertGreaterEqual(len(set(picks)), 3)

        # Live quality weights should tilt sampling toward boosted form_id
        with live_quality_form_weights({"f3": 3.5, "f1": -2.5, "f2": -2.5, "f4": -2.5}):
            tilted = [select_form(forms, d=12.0, rng=random.Random(i)).form_id for i in range(60)]
        self.assertGreater(tilted.count("f3"), 40)

    def test_select_modifiers_respects_budget_and_compatibility(self) -> None:
        mods = [
            ModifierSpec("m_cheap", d_cost=4.0, skill_relation="old_prereq"),  # eff=1.0
            ModifierSpec("m_coreq", d_cost=6.0, skill_relation="recent_coreq"),  # eff=4.5
            ModifierSpec(
                "m_ext",
                d_cost=4.0,
                skill_relation="external_overlap",
                required_skills=frozenset({"trig"}),
            ),
        ]
        policy = resolve_skill_policy({})
        picked = select_modifiers(mods, budget=5.0, d=10.0, rng=random.Random(5), skill_policy=policy)
        self.assertTrue(all(m.modifier_id != "m_ext" for m in picked))
        self.assertLessEqual(sum(m.effective_cost for m in picked), 5.0 + 1e-9)

    def test_resolve_rng_and_pick_context_batch_variety(self) -> None:
        r1 = resolve_rng({"seed": 77, "_batch_index": 0}, salt="test")
        r2 = resolve_rng({"seed": 77, "_batch_index": 0}, salt="test")
        r3 = resolve_rng({"seed": 77, "_batch_index": 1}, salt="test")
        self.assertEqual([r1.randint(1, 1000) for _ in range(5)], [r2.randint(1, 1000) for _ in range(5)])
        self.assertNotEqual([r1.randint(1, 1000) for _ in range(5)], [r3.randint(1, 1000) for _ in range(5)])

        settings = {"_batch_used_contexts": {}}
        rng = random.Random(11)
        picked_ids = [
            pick_context(CONTAINER_DRAW_CONTEXTS, rng, settings=settings, pool_key="container").context_id
            for _ in range(len(CONTAINER_DRAW_CONTEXTS))
        ]
        # Exhausting the entire pool in one batch should visit every context without repeating
        self.assertEqual(len(set(picked_ids)), len(CONTAINER_DRAW_CONTEXTS))
        self.assertGreaterEqual(len(BINARY_TRIAL_CONTEXTS), 5)

    def test_compositional_difficulty_metadata_and_effort_hook(self) -> None:
        from question_engine.frameworks.form_selector import (
            build_form_metadata,
            compute_compositional_difficulty,
            compute_math_friction,
        )
        from question_engine.ml.effort import effort_stats_perm_comb, score_effort

        # Equal integer arguments previously triggered tuple - int TypeError
        eff_eq, feats_eq = effort_stats_perm_comb(r"\text{Evaluate } {}_{6}C_{6}.", "1")
        self.assertGreater(eff_eq, 0.0)
        self.assertEqual(feats_eq["n"], 6)

        f_low, _ = compute_math_friction(r"C(5, 2)", "10")
        f_high, _ = compute_math_friction(
            r"\text{A panel of } 6 \text{ is selected from } 12 \text{ juniors and } 14 \text{ seniors.}",
            "12345",
        )
        self.assertLess(f_low, f_high)
        self.assertLessEqual(f_high, 4.0)

        form = FormSpec("panel_constraints", d_cost=14.0, d_spread=4.0)
        mod = ModifierSpec("include_exclude", d_cost=4.0, skill_relation="recent_coreq")  # eff=3.0
        split = split_difficulty_budget(18.0, rng=random.Random(5))
        meta = build_form_metadata(
            form,
            split,
            modifiers=(mod,),
            sub_form="panel_two_group",
            context_id="advisory_panel",
            prompt_latex=r"\text{How many teams of 4 include Maya?}",
            answer_latex="120",
        )
        self.assertEqual(meta["form_id"], "panel_constraints")
        self.assertEqual(meta["sub_form"], "panel_two_group")
        self.assertEqual(meta["context_id"], "advisory_panel")
        self.assertEqual(meta["modifiers"], ["include_exclude"])

        # score_effort recomputes deterministically from prompt/answer friction rather than trusting arbitrary compositional_effort
        spoofed_meta = {**meta, "compositional_effort": 99.0}
        scored, s_feats = score_effort(
            "a2_probability_and_statistics_combinations",
            r"\text{How many teams of 4 include Maya?}",
            "120",
            metadata=spoofed_meta,
        )
        expected, _ = compute_compositional_difficulty(
            form,
            (mod,),
            material_d=split.material_d,
            prompt_latex=r"\text{How many teams of 4 include Maya?}",
            answer_latex="120",
        )
        self.assertEqual(scored, expected)
        self.assertTrue(s_feats["compositional_scored"])


if __name__ == "__main__":
    unittest.main()

