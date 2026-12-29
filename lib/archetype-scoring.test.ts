import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEFAULT_SCORING_CONSTANTS,
  adjustGraphForBranching,
  areCutoffsStrictlyIncreasing,
  chunkingDiscount,
  classifyQuestionForTopic,
  formatTopicSpecPythonSnippet,
  scoreChallengeGraphDetailed,
  type ChallengeGraph,
  type SkillInfo,
  type TopicSpecInfo,
} from "./archetype-scoring";

const SKILLS: Record<string, SkillInfo> = {
  radicals: { skill_id: "radicals", intro_stage: 4, domain: "exponents_and_radicals" },
  higher_index_roots: {
    skill_id: "higher_index_roots",
    intro_stage: 5,
    domain: "exponents_and_radicals",
  },
  radical_functions: {
    skill_id: "radical_functions",
    intro_stage: 5,
    domain: "exponents_and_radicals",
  },
  distance_midpoint: {
    skill_id: "distance_midpoint",
    intro_stage: 4,
    domain: "exponents_and_radicals",
  },
  linear_equations: {
    skill_id: "linear_equations",
    intro_stage: 3,
    domain: "linear_equations_inequalities",
  },
  radical_equations: {
    skill_id: "radical_equations",
    intro_stage: 4,
    domain: "exponents_and_radicals",
  },
  strategy_selection: { skill_id: "strategy_selection", intro_stage: 1, domain: "general" },
};

function assertClose(actual: number, expected: number, label: string, tol = 1e-4) {
  assert.ok(
    Math.abs(actual - expected) <= tol,
    `${label}: expected ${expected}, got ${actual} (diff=${Math.abs(actual - expected)})`,
  );
}

describe("archetype-scoring parity with Python schema.py", () => {
  it("computes chunkingDiscount matching lambda^gap floored at delta_min", () => {
    assertClose(chunkingDiscount(3, 5), 1.0, "future skill stays 1.0");
    assertClose(chunkingDiscount(4, 4), 1.0, "same stage is 1.0");
    assertClose(chunkingDiscount(5, 4), 0.65, "gap=1");
    assertClose(chunkingDiscount(6, 4), 0.4225, "gap=2");
    assertClose(chunkingDiscount(10, 1), 0.15, "floored at delta_min");
  });

  it("matches Python score_challenge_graph on rad_simplify_nth_root with branching=3", () => {
    const graph: ChallengeGraph = {
      nodes: [
        {
          node_id: "recog:strategy_selection",
          kind: "recognition",
          skill: "strategy_selection",
          weight: 2.7465,
          intro_stage: 4,
          step_index: 0,
        },
        {
          node_id: "concept:simplify_radical",
          kind: "concept",
          skill: "radicals",
          weight: 2.8,
          intro_stage: 4,
          step_index: 0,
        },
        {
          node_id: "concept:higher_index_extraction",
          kind: "concept",
          skill: "higher_index_roots",
          weight: 2.2,
          intro_stage: 5,
          step_index: 0,
        },
        {
          node_id: "op:radical_simplify",
          kind: "computation",
          skill: "radicals",
          weight: 3.1182,
          intro_stage: 4,
          step_index: 0,
        },
      ],
      edges: [
        { u: "recog:strategy_selection", v: "concept:simplify_radical", rho: 1.0 },
        { u: "concept:simplify_radical", v: "concept:higher_index_extraction", rho: 1.0 },
        { u: "concept:simplify_radical", v: "op:radical_simplify", rho: 1.0 },
        { u: "concept:higher_index_extraction", v: "op:radical_simplify", rho: 1.0 },
      ],
    };

    const s4 = scoreChallengeGraphDetailed(graph, 4, DEFAULT_SCORING_CONSTANTS);
    assertClose(s4.s_total, 12.6312, "stage 4 s_total");
    assertClose(s4.s_standalone, 8.7561, "stage 4 s_standalone");
    assertClose(s4.concept_subscore, 8.5775, "stage 4 concept");
    assertClose(s4.computation_subscore, 3.1182, "stage 4 comp");
    assertClose(s4.cross_coupling_subscore, 0.9355, "stage 4 cross");
    assertClose(s4.peak_step_load, 12.6312, "stage 4 peak");

    const s5 = scoreChallengeGraphDetailed(graph, 5, DEFAULT_SCORING_CONSTANTS);
    assertClose(s5.s_total, 8.7561, "stage 5 s_total");
    assertClose(s5.concept_subscore, 6.2404, "stage 5 concept");
    assertClose(s5.computation_subscore, 2.0268, "stage 5 comp");
    assertClose(s5.cross_coupling_subscore, 0.4889, "stage 5 cross");

    const s7 = scoreChallengeGraphDetailed(graph, 7, DEFAULT_SCORING_CONSTANTS);
    assertClose(s7.s_total, 3.474, "stage 7 s_total");
    assertClose(s7.concept_subscore, 2.5304, "stage 7 concept");
    assertClose(s7.computation_subscore, 0.8563, "stage 7 comp");
    assertClose(s7.cross_coupling_subscore, 0.0873, "stage 7 cross");
  });

  it("matches Python score_challenge_graph on fn_graph_radical_function cube root graph", () => {
    const graph: ChallengeGraph = {
      nodes: [
        {
          node_id: "concept:radical_transformations",
          kind: "concept",
          skill: "radical_functions",
          weight: 3.6,
          intro_stage: 5,
          step_index: 0,
        },
        {
          node_id: "concept:higher_index_graph",
          kind: "concept",
          skill: "higher_index_roots",
          weight: 2.0,
          intro_stage: 5,
          step_index: 0,
        },
        {
          node_id: "op:coord_delta_or_avg",
          kind: "computation",
          skill: "distance_midpoint",
          weight: 1.34,
          intro_stage: 4,
          step_index: 0,
        },
        {
          node_id: "op:rearrange_standard_form",
          kind: "computation",
          skill: "linear_equations",
          weight: 1.57,
          intro_stage: 3,
          step_index: 0,
        },
        {
          node_id: "op:domain_check_candidates",
          kind: "computation",
          skill: "radical_equations",
          weight: 0.9,
          intro_stage: 4,
          step_index: 0,
        },
      ],
      edges: [
        { u: "concept:radical_transformations", v: "concept:higher_index_graph", rho: 1.0 },
        { u: "concept:radical_transformations", v: "op:coord_delta_or_avg", rho: 1.0 },
        { u: "concept:radical_transformations", v: "op:rearrange_standard_form", rho: 1.0 },
        { u: "concept:radical_transformations", v: "op:domain_check_candidates", rho: 1.0 },
        { u: "concept:higher_index_graph", v: "op:coord_delta_or_avg", rho: 1.0 },
        { u: "concept:higher_index_graph", v: "op:rearrange_standard_form", rho: 1.0 },
        { u: "concept:higher_index_graph", v: "op:domain_check_candidates", rho: 1.0 },
        { u: "op:coord_delta_or_avg", v: "op:rearrange_standard_form", rho: 0.35 },
        { u: "op:rearrange_standard_form", v: "op:domain_check_candidates", rho: 0.35 },
      ],
    };

    const s4 = scoreChallengeGraphDetailed(graph, 4, DEFAULT_SCORING_CONSTANTS);
    assertClose(s4.s_total, 10.436, "fn_graph s4 s_total");
    assertClose(s4.computation_subscore, 3.3085, "fn_graph s4 comp");
    assertClose(s4.cross_coupling_subscore, 1.0955, "fn_graph s4 cross");

    const s5 = scoreChallengeGraphDetailed(graph, 5, DEFAULT_SCORING_CONSTANTS);
    assertClose(s5.s_total, 8.8837, "fn_graph s5 s_total");
    assertClose(s5.concept_subscore, 6.032, "fn_graph s5 concept");
    assertClose(s5.computation_subscore, 2.1396, "fn_graph s5 comp");
    assertClose(s5.cross_coupling_subscore, 0.7121, "fn_graph s5 cross");
  });

  it("classifies topics with exact branching adjustment and exclusion reasons", () => {
    const graph: ChallengeGraph = {
      nodes: [
        {
          node_id: "concept:simplify_radical",
          kind: "concept",
          skill: "radicals",
          weight: 2.8,
          intro_stage: 4,
          step_index: 0,
        },
        {
          node_id: "concept:higher_index_extraction",
          kind: "concept",
          skill: "higher_index_roots",
          weight: 2.2,
          intro_stage: 5,
          step_index: 0,
        },
        {
          node_id: "op:radical_simplify",
          kind: "computation",
          skill: "radicals",
          weight: 3.1182,
          intro_stage: 4,
          step_index: 0,
        },
      ],
      edges: [
        { u: "concept:simplify_radical", v: "concept:higher_index_extraction", rho: 1.0 },
        { u: "concept:simplify_radical", v: "op:radical_simplify", rho: 1.0 },
        { u: "concept:higher_index_extraction", v: "op:radical_simplify", rho: 1.0 },
      ],
    };

    const alg1: TopicSpecInfo = {
      type_id: "radical_simplification",
      name: "Simplifying radicals",
      category: "Radicals",
      course: "Algebra 1",
      is_archetype_only: false,
      domain: "exponents_and_radicals",
      learner_stage: 4,
      prompt_branching_factor: 1,
      cutoffs: [3.77, 5.74, 6.03, 6.88],
      excluded_skills: [],
      effective_excluded_skills: ["higher_index_roots"],
      allowed_skills: [],
      excluded_modifiers: [],
      max_computation: 3.5,
      max_concept: null,
      max_peak_step: null,
      max_modifiers: 2,
      auto_exclude_future_stages: true,
      default_live: false,
      archetype_rules: {},
    };

    const a2: TopicSpecInfo = {
      ...alg1,
      type_id: "a2_radical_functions_and_rational_exponents_simplifying_radicals",
      course: "Algebra 2",
      learner_stage: 5,
      cutoffs: [3.8, 6.55, 6.88, 7.62],
      effective_excluded_skills: [],
      max_computation: null,
    };

    const cAlg1 = classifyQuestionForTopic(
      { archetype_id: "rad_simplify_nth_root", graph, modifiers: [], cue_intro_stage: 4 },
      alg1,
      DEFAULT_SCORING_CONSTANTS,
      SKILLS,
    );
    assert.equal(cAlg1.region, "excluded");
    assert.ok(cAlg1.exclusion_reasons.some((r) => r.includes("higher_index_roots")));

    const cA2 = classifyQuestionForTopic(
      { archetype_id: "rad_simplify_nth_root", graph, modifiers: [], cue_intro_stage: 4 },
      a2,
      DEFAULT_SCORING_CONSTANTS,
      SKILLS,
    );
    assert.equal(cA2.region, "medium");
    assertClose(cA2.breakdown.s_total, 6.7759, "A2 S total");

    // What-if override tightening max_computation & adding branching B=4
    const cOverride = classifyQuestionForTopic(
      { archetype_id: "rad_simplify_nth_root", graph, modifiers: [], cue_intro_stage: 4 },
      a2,
      DEFAULT_SCORING_CONSTANTS,
      SKILLS,
      { max_computation: 1.5, prompt_branching_factor: 4 },
    );
    assert.equal(cOverride.region, "excluded");
    assert.ok(cOverride.exclusion_reasons.some((r) => r.includes("max_computation")));
    assert.ok(cOverride.breakdown.active_recognitions.includes("recog:strategy_selection"));

    const stripped = adjustGraphForBranching(
      adjustGraphForBranching(graph, 4, 4, 2.5),
      1,
      4,
      2.5,
    );
    assert.ok(!stripped.nodes.some((n) => n.node_id === "recog:strategy_selection"));

    assert.equal(areCutoffsStrictlyIncreasing([1, 2, 3, 4]), true);
    assert.equal(areCutoffsStrictlyIncreasing([1, 3, 3, 4]), false);

    const snippet = formatTopicSpecPythonSnippet(a2, {
      cutoffs: [4.0, 6.0, 7.0, 8.5],
      max_computation: 3.0,
    });
    assert.ok(snippet.includes("TopicSpec("));
    assert.ok(snippet.includes("cutoffs=(4, 6, 7, 8.5)"));
    assert.ok(snippet.includes("max_computation=3"));
  });
});
