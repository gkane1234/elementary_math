/**
 * Exact TypeScript mirror of `question_engine/archetypes/schema.py` Challenge-Graph v2
 * scoring and 5-region topic classification, enabling 0ms client-side what-if knob tuning.
 */

export type NodeKind = "concept" | "recognition" | "trap" | "computation";
export type DifficultyRegion =
  | "excluded"
  | "too_easy"
  | "easy"
  | "medium"
  | "hard"
  | "too_hard";

export type ScoringConstants = {
  decay_lambda: number;
  delta_min: number;
  gamma: number;
  beta_r: number;
  rho_sequential: number;
  rho_simultaneous: number;
};

export const DEFAULT_SCORING_CONSTANTS: ScoringConstants = {
  decay_lambda: 0.65,
  delta_min: 0.15,
  gamma: 0.06,
  beta_r: 2.5,
  rho_sequential: 0.35,
  rho_simultaneous: 1.0,
};

export type ChallengeNode = {
  node_id: string;
  kind: NodeKind;
  skill: string;
  weight: number;
  intro_stage: number;
  step_index: number;
};

export type ChallengeEdge = {
  u: string;
  v: string;
  rho: number;
};

export type ChallengeGraph = {
  nodes: ChallengeNode[];
  edges: ChallengeEdge[];
};

export type GraphScoreBreakdown = {
  learner_stage: number;
  s_total: number;
  s_standalone: number;
  concept_subscore: number;
  computation_subscore: number;
  cross_coupling_subscore: number;
  peak_step_load: number;
  skills_used: string[];
  active_traps: string[];
  active_recognitions: string[];
};

export type NodeScoreDetail = ChallengeNode & {
  delta: number;
  effective_weight: number;
};

export type EdgeScoreDetail = ChallengeEdge & {
  coupling_term: number;
  category: "concept" | "computation" | "cross";
  same_step: boolean;
};

export type DetailedScoreResult = GraphScoreBreakdown & {
  node_details: NodeScoreDetail[];
  edge_details: EdgeScoreDetail[];
};

export type StageInfo = {
  stage: number;
  id: string;
  label: string;
};

export type DomainInfo = {
  domain: string;
  title: string;
  archetype_count: number;
  topic_count: number;
  modifier_count: number;
  shift_pair_count: number;
  mined_sections: string[];
  deferred_textbook_objectives: string[];
};

export type RoadmapRow = {
  domain: string;
  title: string;
  total_catalog_topics: number;
  migrated_catalog_topics: number;
  archetype_only_topics: number;
  remaining_catalog_topics: number;
  sample_topics: string[];
};

export type ModifierInfo = {
  modifier_id: string;
  description: string;
  skills_added: string[];
  opt_out_flag: string | null;
  default_enabled: boolean;
  prereq_archetypes?: string[];
};

export type SkillInfo = {
  skill_id: string;
  intro_stage: number;
  domain: string;
};

export type ArchetypeTopicRuleInfo = {
  s_min: number | null;
  s_max: number | null;
  cutoffs_override: [number, number, number, number] | null;
  excluded_modifiers: string[];
  max_computation: number | null;
  weight: number;
};

export type TopicSpecInfo = {
  type_id: string;
  name: string;
  category: string;
  course: string;
  is_archetype_only: boolean;
  domain: string;
  learner_stage: number;
  prompt_branching_factor: number;
  cutoffs: [number, number, number, number];
  excluded_skills: string[];
  effective_excluded_skills: string[];
  allowed_skills: string[];
  excluded_modifiers: string[];
  max_computation: number | null;
  max_concept: number | null;
  max_peak_step: number | null;
  max_modifiers: number;
  auto_exclude_future_stages: boolean;
  default_live: boolean;
  status?: "live" | "spec";
  archetype_rules: Record<string, ArchetypeTopicRuleInfo>;
};

export type SourceExemplarInfo = {
  ref: string;
  citation: string;
  prompt_markdown: string;
  source_url: string;
  kind: string;
};

export type ArchetypeLinkPair = {
  source_id: string;
  target_id: string;
  relation: "prereq" | "coreq" | "same_archetype_progression" | "transitive_prereq";
};

export type DagArchetypeNode = {
  id: string;
  title: string;
  domain: string;
  status: "live" | "spec";
  min_stage: number;
  max_stage: number;
  topo_layer: number;
  topics: string[];
  required_skills: string[];
  compatible_modifiers: string[];
  source_refs: string[];
  prereq_count: number;
  coreq_count: number;
  postreq_count: number;
};

export type DagTopicNode = {
  id: string;
  title: string;
  course: string;
  domain: string;
  stage: number;
  status: "live" | "spec" | "unmigrated";
  archetype_ids: string[];
  archetype_count: number;
};

export type DagDomainNode = {
  id: string;
  title: string;
  order_index: number;
  archetype_count: number;
  live_archetype_count: number;
  spec_archetype_count: number;
  migrated_topics: number;
  total_topics: number;
  status: "live" | "spec" | "unmigrated";
  min_stage: number;
  archetype_ids: string[];
};

export type DagSectionNode = {
  id: string;
  title: string;
  book: string;
  course: string;
  section_ref: string;
  domain: string;
  stage: number;
  archetype_ids: string[];
  archetype_count: number;
};

export type DagNodeBase = {
  id: string;
  title: string;
  domain?: string;
  status?: "live" | "spec" | "unmigrated";
  stage?: number;
  min_stage?: number;
  max_stage?: number;
  order_index?: number;
  topo_layer?: number;
  course?: string;
  book?: string;
  section_ref?: string;
  archetype_ids?: string[];
  archetype_count?: number;
  live_archetype_count?: number;
  spec_archetype_count?: number;
  migrated_topics?: number;
  total_topics?: number;
  topics?: string[];
  required_skills?: string[];
  compatible_modifiers?: string[];
  source_refs?: string[];
  prereq_count?: number;
  coreq_count?: number;
  postreq_count?: number;
};

export type DagEdge = {
  id: string;
  source: string;
  target: string;
  kind: "prereq" | "coreq" | "progression";
  reason?: string;
  bridging_skills?: string[];
  bridging_modifiers?: string[];
  section_links_count?: number;
  source_archetype_ids?: string[];
  target_archetype_ids?: string[];
  link_count: number;
  archetype_links: ArchetypeLinkPair[];
};

export type DagGraph<TNode extends DagNodeBase = DagNodeBase> = {
  nodes: TNode[];
  edges: DagEdge[];
};

export type DagPayload = {
  version: number;
  summary: {
    archetypes: number;
    live_archetypes: number;
    spec_archetypes: number;
    archetype_prereq_edges: number;
    archetype_coreq_edges: number;
    topics: number;
    topic_edges: number;
    domains: number;
    domain_edges: number;
    sections: number;
    section_edges: number;
  };
  postreqs_by_archetype: Record<string, string[]>;
  coreqs_by_archetype: Record<string, string[]>;
  archetype_graph: DagGraph<DagArchetypeNode>;
  topic_graph: DagGraph<DagTopicNode>;
  domain_graph: DagGraph<DagDomainNode>;
  section_graph: DagGraph<DagSectionNode>;
};

export type ArchetypeCatalogItem = {
  archetype_id: string;
  domain: string;
  title: string;
  solving_strategy: string;
  disjointness_rule: string;
  compatible_modifiers: string[];
  required_skills: string[];
  topics: string[];
  courses: string[];
  min_stage: number;
  max_stage: number;
  base_weight: number;
  source_refs: string[];
  source_exemplars: SourceExemplarInfo[];
  supports_only_x: boolean;
  status?: "live" | "spec";
  has_generator?: boolean;
  prereq_archetypes?: string[];
  coreq_archetypes?: string[];
  postreq_archetypes?: string[];
};

export type ArchetypeCatalogResponse = {
  totals: {
    archetypes: number;
    live_archetypes?: number;
    spec_archetypes?: number;
    domains: number;
    topics: number;
    modifiers: number;
    source_exemplars: number;
  };
  constants: ScoringConstants;
  stages: StageInfo[];
  domains: DomainInfo[];
  roadmap: RoadmapRow[];
  modifiers: Record<string, ModifierInfo>;
  skills: Record<string, SkillInfo>;
  topics: Record<string, TopicSpecInfo>;
  archetypes: ArchetypeCatalogItem[];
  dag?: DagPayload;
};

export type TopicClassification = {
  type_id: string;
  learner_stage: number;
  prompt_branching_factor?: number;
  region: DifficultyRegion;
  cutoffs: [number, number, number, number];
  breakdown: GraphScoreBreakdown;
  exclusion_reasons: string[];
};

export type ArchetypeQuestionItem = {
  index: number;
  intensity: number;
  seed: number;
  prompt_latex: string;
  prompt_text: string;
  answer_latex: string;
  modifiers: string[];
  sub_form: string;
  context_id: string;
  knobs: Record<string, unknown>;
  extra_metadata: Record<string, unknown>;
  graph: ChallengeGraph;
  standalone_stage: number;
  cue_intro_stage: number;
  stage_scores: Record<string, GraphScoreBreakdown>;
  topic_classifications: TopicClassification[];
};

export type TopicProfilePlacement = {
  type_id: string;
  learner_stage: number;
  prompt_branching_factor: number;
  topic_cutoffs: [number, number, number, number];
  region_ranges: Record<string, [number, number]>;
  region_counts: Record<string, number>;
  active_regions: string[];
  allowed_modifiers: string[];
  excluded_reason: string;
};

export type ArchetypeProfileSummary = {
  standalone_stage: number;
  standalone_s_range: [number, number];
  topic_placements: TopicProfilePlacement[];
};

export type ArchetypeGenerateRequest = {
  archetype_id: string;
  intensity?: number;
  intensity_mode?: "single" | "sweep";
  modifiers?: string[];
  count?: number;
  seed?: number | null;
  only_x?: boolean;
  prompt_branching_factor?: number;
  scoring_constants?: Partial<ScoringConstants>;
  include_profile?: boolean;
};

export type ArchetypeGenerateResponse = {
  archetype_id: string;
  seed: number;
  intensity: number;
  intensity_mode: "single" | "sweep";
  modifiers: string[];
  prompt_branching_factor: number;
  only_x: boolean;
  scoring_constants: ScoringConstants;
  cue_intro_stage: number;
  questions: ArchetypeQuestionItem[];
  profile: ArchetypeProfileSummary | null;
};

export type TopicWhatIfOverride = {
  learner_stage?: number;
  prompt_branching_factor?: number;
  cutoffs?: [number, number, number, number];
  max_computation?: number | null;
  max_concept?: number | null;
  max_peak_step?: number | null;
  max_modifiers?: number;
};

const EPS = 1e-9;

export function round4(value: number): number {
  return Math.round((value + Number.EPSILON) * 1e4) / 1e4;
}

export function chunkingDiscount(
  learnerStage: number,
  introStage: number,
  constants: Pick<ScoringConstants, "decay_lambda" | "delta_min"> = DEFAULT_SCORING_CONSTANTS,
): number {
  const gap = Math.max(0, Math.trunc(learnerStage) - Math.trunc(introStage));
  return Math.max(constants.delta_min, Math.pow(constants.decay_lambda, gap));
}

export function adjustGraphForBranching(
  graph: ChallengeGraph,
  branchingFactor: number,
  cueIntroStage: number,
  betaR: number,
  rhoSimultaneous = DEFAULT_SCORING_CONSTANTS.rho_simultaneous,
): ChallengeGraph {
  const remainingNodes = graph.nodes.filter((n) => n.node_id !== "recog:strategy_selection");
  const remainingEdges = graph.edges.filter(
    (e) => e.u !== "recog:strategy_selection" && e.v !== "recog:strategy_selection",
  );
  const b = Math.max(1, Math.trunc(branchingFactor));
  if (b <= 1 || betaR <= 0 || remainingNodes.length === 0) {
    return { nodes: remainingNodes, edges: remainingEdges };
  }

  const step0 = remainingNodes.filter((n) => n.step_index === 0);
  const pool = step0.length > 0 ? step0 : remainingNodes;
  const anchor =
    pool.find((n) => n.kind === "concept") ??
    pool.find((n) => n.kind === "trap") ??
    pool.find((n) => n.kind === "computation") ??
    pool[0];

  const recogNode: ChallengeNode = {
    node_id: "recog:strategy_selection",
    kind: "recognition",
    skill: "strategy_selection",
    weight: round4(betaR * Math.log(b)),
    intro_stage: Math.trunc(cueIntroStage),
    step_index: 0,
  };
  const recogEdge: ChallengeEdge = {
    u: "recog:strategy_selection",
    v: anchor.node_id,
    rho: rhoSimultaneous,
  };
  return {
    nodes: [recogNode, ...remainingNodes],
    edges: [recogEdge, ...remainingEdges],
  };
}

function computeRawBreakdown(
  graph: ChallengeGraph,
  learnerStage: number,
  constants: ScoringConstants,
): {
  conceptSum: number;
  compSum: number;
  crossSum: number;
  peak: number;
  nodeDetails: NodeScoreDetail[];
  edgeDetails: EdgeScoreDetail[];
} {
  const nodeMap = new Map<string, ChallengeNode>();
  const eff = new Map<string, number>();
  const nodeDetails: NodeScoreDetail[] = [];

  let conceptSum = 0;
  let compSum = 0;
  let crossSum = 0;
  const stepLoads = new Map<number, number>();

  for (const node of graph.nodes) {
    nodeMap.set(node.node_id, node);
    const delta = chunkingDiscount(learnerStage, node.intro_stage, constants);
    const wEff = delta * node.weight;
    eff.set(node.node_id, wEff);
    if (node.kind === "computation") {
      compSum += wEff;
    } else {
      conceptSum += wEff;
    }
    stepLoads.set(node.step_index, (stepLoads.get(node.step_index) ?? 0) + wEff);
    nodeDetails.push({ ...node, delta, effective_weight: round4(wEff) });
  }

  const edgeDetails: EdgeScoreDetail[] = [];
  for (const edge of graph.edges) {
    const nu = nodeMap.get(edge.u);
    const nv = nodeMap.get(edge.v);
    if (!nu || !nv) continue;
    const eu = eff.get(edge.u) ?? 0;
    const ev = eff.get(edge.v) ?? 0;
    const term = constants.gamma * edge.rho * eu * ev;
    const uComp = nu.kind === "computation";
    const vComp = nv.kind === "computation";
    let category: "concept" | "computation" | "cross";
    if (uComp && vComp) {
      compSum += term;
      category = "computation";
    } else if (!uComp && !vComp) {
      conceptSum += term;
      category = "concept";
    } else {
      crossSum += term;
      category = "cross";
    }
    const sameStep = nu.step_index === nv.step_index;
    if (sameStep) {
      stepLoads.set(nu.step_index, (stepLoads.get(nu.step_index) ?? 0) + term);
    }
    edgeDetails.push({
      ...edge,
      coupling_term: round4(term),
      category,
      same_step: sameStep,
    });
  }

  let peak = 0;
  for (const load of stepLoads.values()) {
    if (load > peak) peak = load;
  }

  return { conceptSum, compSum, crossSum, peak, nodeDetails, edgeDetails };
}

export function scoreChallengeGraphDetailed(
  graph: ChallengeGraph,
  learnerStage: number | null,
  constants: ScoringConstants = DEFAULT_SCORING_CONSTANTS,
): DetailedScoreResult {
  const standaloneStage = graph.nodes.reduce(
    (maxStage, n) => Math.max(maxStage, Math.trunc(n.intro_stage)),
    1,
  );
  const effStage = learnerStage == null ? standaloneStage : Math.trunc(learnerStage);

  const raw = computeRawBreakdown(graph, effStage, constants);
  const cR = round4(raw.conceptSum);
  const oR = round4(raw.compSum);
  const xR = round4(raw.crossSum);
  const sTotal = round4(cR + oR + xR);

  let sStandalone = sTotal;
  if (effStage !== standaloneStage) {
    const sRaw = computeRawBreakdown(graph, standaloneStage, constants);
    sStandalone = round4(round4(sRaw.conceptSum) + round4(sRaw.compSum) + round4(sRaw.crossSum));
  }

  const skillSet = new Set<string>();
  const activeTraps: string[] = [];
  const activeRecognitions: string[] = [];
  for (const node of graph.nodes) {
    if (node.skill) skillSet.add(node.skill);
    if (node.kind === "trap") activeTraps.push(node.node_id);
    if (node.kind === "recognition") activeRecognitions.push(node.node_id);
  }

  return {
    learner_stage: effStage,
    s_total: sTotal,
    s_standalone: sStandalone,
    concept_subscore: cR,
    computation_subscore: oR,
    cross_coupling_subscore: xR,
    peak_step_load: round4(raw.peak),
    skills_used: Array.from(skillSet).sort(),
    active_traps: activeTraps,
    active_recognitions: activeRecognitions,
    node_details: raw.nodeDetails,
    edge_details: raw.edgeDetails,
  };
}

export function effectiveTopicCutoffs(
  topic: TopicSpecInfo,
  archetypeId: string,
  override?: TopicWhatIfOverride,
): [number, number, number, number] {
  if (override?.cutoffs) {
    return override.cutoffs;
  }
  const rule = topic.archetype_rules[archetypeId];
  if (rule?.cutoffs_override) {
    return rule.cutoffs_override;
  }
  return topic.cutoffs;
}

export function effectiveExcludedSkillsForStage(
  topic: TopicSpecInfo,
  learnerStage: number,
  skillsMap: Record<string, SkillInfo>,
): Set<string> {
  const excluded = new Set<string>(topic.excluded_skills);
  if (topic.auto_exclude_future_stages) {
    for (const info of Object.values(skillsMap)) {
      if (info.intro_stage > learnerStage) {
        excluded.add(info.skill_id);
      }
    }
  }
  for (const allowed of topic.allowed_skills) {
    excluded.delete(allowed);
  }
  return excluded;
}

export function classifyQuestionForTopic(
  question: Pick<ArchetypeQuestionItem, "graph" | "modifiers" | "cue_intro_stage"> & {
    archetype_id: string;
  },
  topic: TopicSpecInfo,
  constants: ScoringConstants,
  skillsMap: Record<string, SkillInfo>,
  override?: TopicWhatIfOverride,
): TopicClassification {
  const effStage = override?.learner_stage ?? topic.learner_stage;
  const effBranching = override?.prompt_branching_factor ?? topic.prompt_branching_factor;
  const effMaxModifiers = override?.max_modifiers ?? topic.max_modifiers;
  const effMaxComp =
    override && "max_computation" in override
      ? override.max_computation ?? null
      : topic.max_computation;
  const effMaxConcept =
    override && "max_concept" in override ? override.max_concept ?? null : topic.max_concept;
  const effMaxPeak =
    override && "max_peak_step" in override ? override.max_peak_step ?? null : topic.max_peak_step;
  const cutoffs = effectiveTopicCutoffs(topic, question.archetype_id, override);

  const adjGraph = adjustGraphForBranching(
    question.graph,
    effBranching,
    question.cue_intro_stage,
    constants.beta_r,
    constants.rho_simultaneous,
  );
  const bd = scoreChallengeGraphDetailed(adjGraph, effStage, constants);
  const rule = topic.archetype_rules[question.archetype_id];
  const exclusionReasons: string[] = [];

  const effExcludedSkills = effectiveExcludedSkillsForStage(topic, effStage, skillsMap);
  const blockedSkills = bd.skills_used.filter((s) => effExcludedSkills.has(s));
  if (blockedSkills.length > 0) {
    exclusionReasons.push(`excluded skills: ${blockedSkills.join(", ")}`);
  }

  const modSet = new Set(question.modifiers);
  const blockedMods = topic.excluded_modifiers.filter((m) => modSet.has(m)).sort();
  if (blockedMods.length > 0) {
    exclusionReasons.push(`excluded modifiers: ${blockedMods.join(", ")}`);
  }

  if (rule) {
    const ruleBlockedMods = rule.excluded_modifiers.filter((m) => modSet.has(m)).sort();
    if (ruleBlockedMods.length > 0) {
      exclusionReasons.push(`rule excluded modifiers: ${ruleBlockedMods.join(", ")}`);
    }
  }

  if (question.modifiers.length > effMaxModifiers) {
    exclusionReasons.push(
      `modifiers (${question.modifiers.length}) > max_modifiers (${effMaxModifiers})`,
    );
  }

  if (effMaxComp !== null && bd.computation_subscore > effMaxComp + EPS) {
    exclusionReasons.push(
      `computation (${bd.computation_subscore.toFixed(2)}) > max_computation (${effMaxComp.toFixed(2)})`,
    );
  }
  if (rule && rule.max_computation !== null && bd.computation_subscore > rule.max_computation + EPS) {
    exclusionReasons.push(
      `computation (${bd.computation_subscore.toFixed(2)}) > rule max_computation (${rule.max_computation.toFixed(2)})`,
    );
  }
  if (effMaxConcept !== null && bd.concept_subscore > effMaxConcept + EPS) {
    exclusionReasons.push(
      `concept (${bd.concept_subscore.toFixed(2)}) > max_concept (${effMaxConcept.toFixed(2)})`,
    );
  }
  if (effMaxPeak !== null && bd.peak_step_load > effMaxPeak + EPS) {
    exclusionReasons.push(
      `peak step (${bd.peak_step_load.toFixed(2)}) > max_peak_step (${effMaxPeak.toFixed(2)})`,
    );
  }

  let region: DifficultyRegion;
  if (exclusionReasons.length > 0) {
    region = "excluded";
  } else if (rule && rule.s_min !== null && bd.s_total < rule.s_min - EPS) {
    region = "too_easy";
  } else if (rule && rule.s_max !== null && bd.s_total > rule.s_max + EPS) {
    region = "too_hard";
  } else {
    const [c1, c2, c3, c4] = cutoffs;
    if (bd.s_total < c1 - EPS) region = "too_easy";
    else if (bd.s_total < c2 - EPS) region = "easy";
    else if (bd.s_total < c3 - EPS) region = "medium";
    else if (bd.s_total <= c4 + EPS) region = "hard";
    else region = "too_hard";
  }

  return {
    type_id: topic.type_id,
    learner_stage: effStage,
    prompt_branching_factor: effBranching,
    region,
    cutoffs,
    breakdown: {
      learner_stage: bd.learner_stage,
      s_total: bd.s_total,
      s_standalone: bd.s_standalone,
      concept_subscore: bd.concept_subscore,
      computation_subscore: bd.computation_subscore,
      cross_coupling_subscore: bd.cross_coupling_subscore,
      peak_step_load: bd.peak_step_load,
      skills_used: bd.skills_used,
      active_traps: bd.active_traps,
      active_recognitions: bd.active_recognitions,
    },
    exclusion_reasons: exclusionReasons,
  };
}

export function areCutoffsStrictlyIncreasing(cutoffs: [number, number, number, number]): boolean {
  return (
    cutoffs.every((v) => Number.isFinite(v)) &&
    cutoffs[0] < cutoffs[1] &&
    cutoffs[1] < cutoffs[2] &&
    cutoffs[2] < cutoffs[3]
  );
}

export function formatTopicSpecPythonSnippet(
  topic: TopicSpecInfo,
  override?: TopicWhatIfOverride,
): string {
  const stage = override?.learner_stage ?? topic.learner_stage;
  const branching = override?.prompt_branching_factor ?? topic.prompt_branching_factor;
  const cutoffs = override?.cutoffs ?? topic.cutoffs;
  const maxComp =
    override && "max_computation" in override
      ? override.max_computation ?? null
      : topic.max_computation;
  const maxConcept =
    override && "max_concept" in override ? override.max_concept ?? null : topic.max_concept;
  const maxPeak =
    override && "max_peak_step" in override ? override.max_peak_step ?? null : topic.max_peak_step;
  const maxMods = override?.max_modifiers ?? topic.max_modifiers;

  const lines: string[] = [
    "TopicSpec(",
    `    type_id="${topic.type_id}",`,
    `    learner_stage=${stage},`,
    `    cutoffs=(${cutoffs.map((c) => Number(c.toFixed(2))).join(", ")}),`,
  ];
  if (branching !== 1) lines.push(`    prompt_branching_factor=${branching},`);
  if (maxComp !== null) lines.push(`    max_computation=${Number(maxComp.toFixed(2))},`);
  if (maxConcept !== null) lines.push(`    max_concept=${Number(maxConcept.toFixed(2))},`);
  if (maxPeak !== null) lines.push(`    max_peak_step=${Number(maxPeak.toFixed(2))},`);
  if (maxMods !== 2) lines.push(`    max_modifiers=${maxMods},`);
  if (topic.excluded_skills.length > 0) {
    lines.push(
      `    excluded_skills=frozenset({${topic.excluded_skills.map((s) => `"${s}"`).join(", ")}}),`,
    );
  }
  if (topic.allowed_skills.length > 0) {
    lines.push(
      `    allowed_skills=frozenset({${topic.allowed_skills.map((s) => `"${s}"`).join(", ")}}),`,
    );
  }
  if (topic.excluded_modifiers.length > 0) {
    lines.push(
      `    excluded_modifiers=frozenset({${topic.excluded_modifiers.map((m) => `"${m}"`).join(", ")}}),`,
    );
  }
  if (!topic.auto_exclude_future_stages) {
    lines.push("    auto_exclude_future_stages=False,");
  }
  lines.push(")");
  return lines.join("\n");
}
