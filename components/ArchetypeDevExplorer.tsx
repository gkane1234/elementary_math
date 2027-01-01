"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArchetypeDagVisualizer } from "@/components/ArchetypeDagVisualizer";
import { QuestionDiagramFromMetadata } from "@/components/QuestionDiagram";
import { QuestionGraphFromMetadata } from "@/components/QuestionGraph";
import { InlineLatex, QuestionPrompt } from "@/components/QuestionPrompt";
import { fetchArchetypeCatalog, generateArchetypeSamples } from "@/lib/archetype-api";
import type { DagLevel } from "@/lib/archetype-dag";
import { hasAnswerDiagram, hasRenderableDiagram } from "@/lib/diagram-metadata";
import {
  DEFAULT_SCORING_CONSTANTS,
  adjustGraphForBranching,
  areCutoffsStrictlyIncreasing,
  classifyQuestionForTopic,
  formatTopicSpecPythonSnippet,
  scoreChallengeGraphDetailed,
  type ArchetypeCatalogItem,
  type ArchetypeCatalogResponse,
  type ArchetypeProfileSummary,
  type ArchetypeQuestionItem,
  type DifficultyRegion,
  type ScoringConstants,
  type TopicClassification,
  type TopicProfilePlacement,
  type TopicSpecInfo,
  type TopicWhatIfOverride,
} from "@/lib/archetype-scoring";

const INLINE_MATH_SPLIT = /(\$[^$]+\$)/g;

const REGION_LABELS: Record<DifficultyRegion, string> = {
  too_easy: "too easy",
  easy: "easy",
  medium: "medium",
  hard: "hard",
  too_hard: "too hard",
  excluded: "excluded",
};

function InlineMathMarkdown({ text }: { text: string }) {
  if (!text) return null;
  const parts = text.split(INLINE_MATH_SPLIT);
  return (
    <>
      {parts.map((part, idx) => {
        if (part.startsWith("$") && part.endsWith("$") && part.length > 2) {
          return <InlineLatex key={idx} content={part.slice(1, -1)} />;
        }
        return <span key={idx}>{part}</span>;
      })}
    </>
  );
}

function hasGraphMetadata(metadata: Record<string, unknown> | undefined): boolean {
  if (!metadata) return false;
  return Boolean(
    metadata.graph_spec || metadata.answer_graph_spec || metadata.number_line_spec,
  );
}

function RulerBar({
  cutoffs,
  profilePlacement,
  points,
}: {
  cutoffs: [number, number, number, number];
  profilePlacement?: TopicProfilePlacement;
  points: Array<{ index: number; s: number; region: DifficultyRegion; intensity: number }>;
}) {
  const [c1, c2, c3, c4] = cutoffs;
  const values: number[] = [0, c4 * 1.15];
  for (const pt of points) {
    if (Number.isFinite(pt.s)) values.push(pt.s);
  }
  if (profilePlacement) {
    for (const range of Object.values(profilePlacement.region_ranges)) {
      values.push(range[0], range[1]);
    }
  }
  const minCandidate = Math.min(...values.filter((v) => v >= 0), 0);
  const maxCandidate = Math.max(...values, c4 + 1, 1);
  const scaleMin = Math.max(0, Math.min(minCandidate, c1 * 0.5));
  const scaleMax = Math.max(scaleMin + 1, maxCandidate * 1.05);
  const span = scaleMax - scaleMin;
  const pct = (v: number) => `${Math.max(0, Math.min(100, ((v - scaleMin) / span) * 100))}%`;
  const widthPct = (a: number, b: number) => {
    const start = Math.max(scaleMin, Math.min(scaleMax, a));
    const end = Math.max(scaleMin, Math.min(scaleMax, b));
    return `${Math.max(0, ((end - start) / span) * 100)}%`;
  };

  let bandRange: [number, number] | null = null;
  if (profilePlacement) {
    const active = profilePlacement.active_regions
      .map((r) => profilePlacement.region_ranges[r])
      .filter((r): r is [number, number] => Boolean(r));
    if (active.length > 0) {
      bandRange = [
        Math.min(...active.map((r) => r[0])),
        Math.max(...active.map((r) => r[1])),
      ];
    }
  }

  return (
    <div className="arch-ruler-wrap">
      <div className="arch-ruler">
        <div
          className="arch-ruler-seg arch-ruler-seg-too_easy"
          style={{ width: widthPct(scaleMin, c1) }}
          title={`too_easy: < ${c1.toFixed(2)}`}
        />
        <div
          className="arch-ruler-seg arch-ruler-seg-easy"
          style={{ width: widthPct(c1, c2) }}
          title={`easy: ${c1.toFixed(2)} – ${c2.toFixed(2)}`}
        />
        <div
          className="arch-ruler-seg arch-ruler-seg-medium"
          style={{ width: widthPct(c2, c3) }}
          title={`medium: ${c2.toFixed(2)} – ${c3.toFixed(2)}`}
        />
        <div
          className="arch-ruler-seg arch-ruler-seg-hard"
          style={{ width: widthPct(c3, c4) }}
          title={`hard: ${c3.toFixed(2)} – ${c4.toFixed(2)}`}
        />
        <div
          className="arch-ruler-seg arch-ruler-seg-too_hard"
          style={{ width: widthPct(c4, scaleMax) }}
          title={`too_hard: > ${c4.toFixed(2)}`}
        />
        {bandRange ? (
          <div
            className="arch-ruler-profile-band"
            style={{
              left: pct(bandRange[0]),
              width: widthPct(bandRange[0], bandRange[1]),
            }}
            title={`Empirical active profile: ${bandRange[0].toFixed(2)}–${bandRange[1].toFixed(2)}`}
          />
        ) : null}
        {points.map((pt) => (
          <div
            key={pt.index}
            className={`arch-ruler-dot${pt.region === "excluded" ? " is-excluded" : ""}`}
            style={{ left: pct(pt.s) }}
            title={`#${pt.index + 1} (i=${pt.intensity.toFixed(2)}): S=${pt.s.toFixed(2)} → ${pt.region}`}
          />
        ))}
      </div>
      <div className="arch-ruler-labels">
        <span>{scaleMin.toFixed(1)}</span>
        <span>c1 {c1.toFixed(1)}</span>
        <span>c4 {c4.toFixed(1)}</span>
        <span>{scaleMax.toFixed(1)}</span>
      </div>
    </div>
  );
}

function parseOptionalCap(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const n = Number(trimmed);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

export function ArchetypeDevExplorer() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlId = searchParams.get("id");
  const urlView = searchParams.get("view") === "dag" ? "dag" : "workbench";
  const rawLevel = searchParams.get("level");
  const urlLevel: DagLevel =
    rawLevel === "archetype" || rawLevel === "topic" || rawLevel === "section"
      ? rawLevel
      : "domain";
  const urlFocus = searchParams.get("focus");

  const [viewMode, setViewMode] = useState<"workbench" | "dag">(urlView);
  const [dagLevel, setDagLevel] = useState<DagLevel>(urlLevel);
  const [dagFocusId, setDagFocusId] = useState<string | null>(urlFocus);

  const [catalog, setCatalog] = useState<ArchetypeCatalogResponse | null>(null);
  const [catalogError, setCatalogError] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [domainFilter, setDomainFilter] = useState("all");
  const [courseFilter, setCourseFilter] = useState("all");

  const [selectedId, setSelectedId] = useState<string>("");
  const [focusedTopicId, setFocusedTopicId] = useState<string>("");
  const [compareTopicIds, setCompareTopicIds] = useState<string[]>([]);
  const [activeStageOverride, setActiveStageOverride] = useState<number | null>(null);

  // Generation knobs (trigger backend POST /api/archetypes/generate)
  const [intensityMode, setIntensityMode] = useState<"single" | "sweep">("sweep");
  const [intensity, setIntensity] = useState<number>(0.5);
  const [count, setCount] = useState<number>(5);
  const [seed, setSeed] = useState<number>(2026);
  const [selectedMods, setSelectedMods] = useState<string[]>([]);
  const [branchingFactor, setBranchingFactor] = useState<number>(1);
  const [onlyX, setOnlyX] = useState<boolean>(false);
  const [showAnswers, setShowAnswers] = useState<boolean>(true);
  const [expandAllTraces, setExpandAllTraces] = useState<boolean>(false);

  // Live what-if knobs (0ms client recompute)
  const [scoringConstants, setScoringConstants] = useState<ScoringConstants>(
    DEFAULT_SCORING_CONSTANTS,
  );
  const [topicOverrides, setTopicOverrides] = useState<Record<string, TopicWhatIfOverride>>({});
  const [cutoffDraft, setCutoffDraft] = useState<[string, string, string, string]>([
    "",
    "",
    "",
    "",
  ]);
  const [cutoffError, setCutoffError] = useState("");
  const [copiedKey, setCopiedKey] = useState("");

  // Generation state & profile cache
  const [questions, setQuestions] = useState<ArchetypeQuestionItem[]>([]);
  const [cueIntroStage, setCueIntroStage] = useState<number>(4);
  const [generating, setGenerating] = useState<boolean>(false);
  const [generateError, setGenerateError] = useState<string>("");
  const [profileMap, setProfileMap] = useState<Record<string, ArchetypeProfileSummary>>({});
  const profileCacheRef = useRef<Map<string, ArchetypeProfileSummary>>(new Map());
  const requestSeqRef = useRef(0);

  // Load catalog once
  useEffect(() => {
    let active = true;
    fetchArchetypeCatalog()
      .then((data) => {
        if (!active) return;
        setCatalog(data);
        setScoringConstants(data.constants);
        const match =
          urlId && data.archetypes.some((a) => a.archetype_id === urlId)
            ? urlId
            : data.archetypes[0]?.archetype_id ?? "";
        setSelectedId(match);
      })
      .catch((err) => {
        if (!active) return;
        setCatalogError(err instanceof Error ? err.message : "Failed to load catalog");
      });
    return () => {
      active = false;
    };
  }, [urlId]);

  const selectedArchetype: ArchetypeCatalogItem | null = useMemo(() => {
    if (!catalog || !selectedId) return null;
    return catalog.archetypes.find((a) => a.archetype_id === selectedId) ?? null;
  }, [catalog, selectedId]);

  // Reset archetype-specific selections when archetype changes
  useEffect(() => {
    if (!selectedArchetype) return;
    setSelectedMods([]);
    setCompareTopicIds([]);
    setActiveStageOverride(null);
    setFocusedTopicId(selectedArchetype.topics[0] ?? "");
    if (!selectedArchetype.supports_only_x) {
      setOnlyX(false);
    }
  }, [selectedArchetype]);

  const allCourseOptions = useMemo(() => {
    if (!catalog) return [];
    const order = ["Grade 6", "Pre-Algebra", "Algebra 1", "Geometry", "Algebra 2", "Precalculus", "Calculus"];
    const found = new Set<string>();
    for (const topic of Object.values(catalog.topics)) found.add(topic.course);
    return Array.from(found).sort((a, b) => {
      const ia = order.indexOf(a);
      const ib = order.indexOf(b);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    });
  }, [catalog]);

  const filteredArchetypes = useMemo(() => {
    if (!catalog) return [];
    const q = searchQuery.trim().toLowerCase();
    return catalog.archetypes.filter((arch) => {
      if (domainFilter !== "all" && arch.domain !== domainFilter) return false;
      if (courseFilter !== "all" && !arch.courses.includes(courseFilter)) return false;
      if (!q) return true;
      const hay = [
        arch.archetype_id,
        arch.title,
        arch.solving_strategy,
        ...arch.required_skills,
        ...arch.topics,
        ...arch.source_refs,
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [catalog, searchQuery, domainFilter, courseFilter]);

  const groupedArchetypes = useMemo(() => {
    const groups: Array<{ domain: string; title: string; items: ArchetypeCatalogItem[] }> = [];
    const byDomain = new Map<string, ArchetypeCatalogItem[]>();
    for (const arch of filteredArchetypes) {
      const arr = byDomain.get(arch.domain) ?? [];
      arr.push(arch);
      byDomain.set(arch.domain, arr);
    }
    const domainMeta = new Map((catalog?.domains ?? []).map((d) => [d.domain, d.title]));
    for (const [dom, items] of byDomain.entries()) {
      groups.push({ domain: dom, title: domainMeta.get(dom) ?? dom, items });
    }
    return groups;
  }, [filteredArchetypes, catalog]);

  const displayedTopics: TopicSpecInfo[] = useMemo(() => {
    if (!catalog || !selectedArchetype) return [];
    const ids = [...selectedArchetype.topics, ...compareTopicIds];
    const seen = new Set<string>();
    const list: TopicSpecInfo[] = [];
    for (const id of ids) {
      if (seen.has(id)) continue;
      seen.add(id);
      const t = catalog.topics[id];
      if (t) list.push(t);
    }
    return list;
  }, [catalog, selectedArchetype, compareTopicIds]);

  const focusedTopic: TopicSpecInfo | null = useMemo(() => {
    if (!catalog) return null;
    if (focusedTopicId && catalog.topics[focusedTopicId]) return catalog.topics[focusedTopicId];
    return displayedTopics[0] ?? null;
  }, [catalog, focusedTopicId, displayedTopics]);

  // Sync cutoff draft inputs whenever focused topic or its override changes
  useEffect(() => {
    if (!focusedTopic || !selectedArchetype) {
      setCutoffDraft(["", "", "", ""]);
      setCutoffError("");
      return;
    }
    const ov = topicOverrides[focusedTopic.type_id];
    const rule = focusedTopic.archetype_rules[selectedArchetype.archetype_id];
    const c = ov?.cutoffs ?? rule?.cutoffs_override ?? focusedTopic.cutoffs;
    setCutoffDraft([
      String(Number(c[0].toFixed(2))),
      String(Number(c[1].toFixed(2))),
      String(Number(c[2].toFixed(2))),
      String(Number(c[3].toFixed(2))),
    ]);
    setCutoffError("");
  }, [focusedTopic, selectedArchetype, topicOverrides]);

  const runGenerate = useCallback(
    async (overrides?: { seed?: number; forceProfile?: boolean }) => {
      if (!selectedArchetype) return;
      if (selectedArchetype.has_generator === false) {
        setQuestions([]);
        setGenerateError("");
        setGenerating(false);
        return;
      }
      const seq = ++requestSeqRef.current;
      const useSeed = overrides?.seed ?? seed;
      const cachedProfile = profileCacheRef.current.get(selectedArchetype.archetype_id);
      const needProfile = Boolean(overrides?.forceProfile || !cachedProfile);

      setGenerating(true);
      setGenerateError("");
      try {
        const res = await generateArchetypeSamples({
          archetype_id: selectedArchetype.archetype_id,
          intensity_mode: intensityMode,
          intensity,
          modifiers: selectedMods,
          count,
          seed: useSeed,
          only_x: selectedArchetype.supports_only_x ? onlyX : false,
          prompt_branching_factor: branchingFactor,
          scoring_constants: scoringConstants,
          include_profile: needProfile,
        });
        if (seq !== requestSeqRef.current) return;
        setQuestions(res.questions);
        setCueIntroStage(res.cue_intro_stage);
        if (res.profile) {
          profileCacheRef.current.set(selectedArchetype.archetype_id, res.profile);
          setProfileMap((prev) => ({ ...prev, [selectedArchetype.archetype_id]: res.profile! }));
        }
      } catch (err) {
        if (seq !== requestSeqRef.current) return;
        setGenerateError(err instanceof Error ? err.message : "Generation failed");
      } finally {
        if (seq === requestSeqRef.current) setGenerating(false);
      }
    },
    [
      selectedArchetype,
      intensityMode,
      intensity,
      selectedMods,
      count,
      seed,
      onlyX,
      branchingFactor,
      // Intentionally omit scoringConstants so constant sliders recompute at 0ms on the client.
    ],
  );

  // Debounced auto-generate when generation knobs or selected archetype change
  const modsKey = selectedMods.slice().sort().join(",");
  useEffect(() => {
    if (!selectedArchetype || viewMode !== "workbench") return;
    if (selectedArchetype.has_generator === false) {
      setQuestions([]);
      setGenerateError("");
      setGenerating(false);
      return;
    }
    const timer = window.setTimeout(() => {
      void runGenerate();
    }, 180);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    selectedArchetype?.archetype_id,
    selectedArchetype?.has_generator,
    viewMode,
    intensityMode,
    intensity,
    count,
    seed,
    modsKey,
    branchingFactor,
    onlyX,
  ]);

  const switchView = (nextView: "workbench" | "dag", nextLevel?: DagLevel, nextFocus?: string | null) => {
    setViewMode(nextView);
    const params = new URLSearchParams(searchParams.toString());
    if (nextView === "dag") {
      params.set("view", "dag");
      const effLevel = nextLevel ?? dagLevel;
      params.set("level", effLevel);
      setDagLevel(effLevel);
      const effFocus = nextFocus === undefined ? dagFocusId : nextFocus;
      setDagFocusId(effFocus);
      if (effFocus) params.set("focus", effFocus);
      else params.delete("focus");
    } else {
      params.delete("view");
      params.delete("level");
      params.delete("focus");
    }
    const qs = params.toString();
    router.replace(qs ? `/dev/archetypes?${qs}` : "/dev/archetypes", { scroll: false });
  };

  const openArchetypeFromDag = (archetypeId: string) => {
    setSelectedId(archetypeId);
    setViewMode("workbench");
    const params = new URLSearchParams(searchParams.toString());
    params.set("id", archetypeId);
    params.delete("view");
    params.delete("level");
    params.delete("focus");
    router.replace(`/dev/archetypes?${params.toString()}`, { scroll: false });
  };

  const syncDagUrl = useCallback(
    (level: DagLevel, focusId: string | null) => {
      setDagLevel(level);
      setDagFocusId(focusId);
      const params = new URLSearchParams(searchParams.toString());
      params.set("view", "dag");
      params.set("level", level);
      if (focusId) params.set("focus", focusId);
      else params.delete("focus");
      router.replace(`/dev/archetypes?${params.toString()}`, { scroll: false });
    },
    [router, searchParams],
  );

  const handleSelectArchetype = (archetypeId: string) => {
    if (archetypeId === selectedId) return;
    setSelectedId(archetypeId);
    const params = new URLSearchParams(searchParams.toString());
    params.set("id", archetypeId);
    router.replace(`/dev/archetypes?${params.toString()}`, { scroll: false });
  };

  const activeStage = useMemo(() => {
    if (activeStageOverride !== null) return activeStageOverride;
    if (focusedTopic) {
      return topicOverrides[focusedTopic.type_id]?.learner_stage ?? focusedTopic.learner_stage;
    }
    return selectedArchetype?.min_stage ?? 4;
  }, [activeStageOverride, focusedTopic, topicOverrides, selectedArchetype]);

  // 0ms live recomputed stage curve across stages 1..7
  const stageCurveData = useMemo(() => {
    if (!catalog) return [];
    const perStage = catalog.stages.map((st) => {
      const scores = questions.map((q) => {
        const adj = adjustGraphForBranching(
          q.graph,
          branchingFactor,
          q.cue_intro_stage ?? cueIntroStage,
          scoringConstants.beta_r,
          scoringConstants.rho_simultaneous,
        );
        return scoreChallengeGraphDetailed(adj, st.stage, scoringConstants).s_total;
      });
      const min = scores.length ? Math.min(...scores) : 0;
      const max = scores.length ? Math.max(...scores) : 0;
      const mean = scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : 0;
      return { ...st, min, max, mean, hasScores: scores.length > 0 };
    });
    const globalMax = Math.max(...perStage.map((s) => s.max), 1);
    return perStage.map((s) => ({ ...s, globalMax }));
  }, [catalog, questions, branchingFactor, cueIntroStage, scoringConstants]);

  // 0ms live recomputed classifications & detailed trace for each generated question
  const liveQuestionViews = useMemo(() => {
    if (!catalog || !selectedArchetype) return [];
    return questions.map((q) => {
      const adj = adjustGraphForBranching(
        q.graph,
        branchingFactor,
        q.cue_intro_stage ?? cueIntroStage,
        scoringConstants.beta_r,
        scoringConstants.rho_simultaneous,
      );
      const activeDetail = scoreChallengeGraphDetailed(adj, activeStage, scoringConstants);
      const classifications: TopicClassification[] = displayedTopics.map((topic) =>
        classifyQuestionForTopic(
          {
            archetype_id: selectedArchetype.archetype_id,
            graph: q.graph,
            modifiers: q.modifiers,
            cue_intro_stage: q.cue_intro_stage ?? cueIntroStage,
          },
          topic,
          scoringConstants,
          catalog.skills,
          topicOverrides[topic.type_id],
        ),
      );
      const focusedClass =
        (focusedTopic
          ? classifications.find((c) => c.type_id === focusedTopic.type_id)
          : undefined) ?? classifications[0];
      return {
        question: q,
        activeDetail,
        classifications,
        focusedClass,
      };
    });
  }, [
    catalog,
    selectedArchetype,
    questions,
    branchingFactor,
    cueIntroStage,
    scoringConstants,
    activeStage,
    displayedTopics,
    topicOverrides,
    focusedTopic,
  ]);

  const currentProfile = selectedArchetype ? profileMap[selectedArchetype.archetype_id] : undefined;

  const updateFocusedTopicOverride = (patch: Partial<TopicWhatIfOverride>) => {
    if (!focusedTopic) return;
    setTopicOverrides((prev) => ({
      ...prev,
      [focusedTopic.type_id]: {
        ...(prev[focusedTopic.type_id] ?? {}),
        ...patch,
      },
    }));
  };

  const applyCutoffDraft = (nextDraft: [string, string, string, string]) => {
    setCutoffDraft(nextDraft);
    if (!focusedTopic) return;
    const nums = nextDraft.map((s) => Number(s));
    if (nums.some((n) => !Number.isFinite(n))) {
      setCutoffError("Cutoffs must be valid numbers.");
      return;
    }
    const tuple = nums as [number, number, number, number];
    if (!areCutoffsStrictlyIncreasing(tuple)) {
      setCutoffError("Cutoffs must strictly increase: c1 < c2 < c3 < c4.");
      return;
    }
    setCutoffError("");
    updateFocusedTopicOverride({ cutoffs: tuple });
  };

  const copyText = (key: string, text: string) => {
    navigator.clipboard?.writeText(text).then(() => {
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey((cur) => (cur === key ? "" : cur)), 1500);
    });
  };

  const randomizeSeed = () => {
    setSeed(Math.floor(Math.random() * 999_000) + 1);
  };

  const totalCatalogTopics = useMemo(() => {
    if (!catalog) return 0;
    return catalog.roadmap.reduce((acc, r) => acc + r.total_catalog_topics, 0);
  }, [catalog]);

  const totalMigratedTopics = useMemo(() => {
    if (!catalog) return 0;
    return catalog.roadmap.reduce((acc, r) => acc + r.migrated_catalog_topics, 0);
  }, [catalog]);

  const totalArchetypeOnly = useMemo(() => {
    if (!catalog) return 0;
    return catalog.roadmap.reduce((acc, r) => acc + r.archetype_only_topics, 0);
  }, [catalog]);

  const otherTopicsToCompare = useMemo(() => {
    if (!catalog || !selectedArchetype) return [];
    const linked = new Set([...selectedArchetype.topics, ...compareTopicIds]);
    return Object.values(catalog.topics)
      .filter((t) => !linked.has(t.type_id))
      .sort((a, b) => a.course.localeCompare(b.course) || a.name.localeCompare(b.name));
  }, [catalog, selectedArchetype, compareTopicIds]);

  const modifierExclusionMap = useMemo(() => {
    const out = new Map<string, string[]>();
    if (!selectedArchetype || !catalog) return out;
    for (const mid of selectedArchetype.compatible_modifiers) {
      const excludedIn: string[] = [];
      for (const tid of selectedArchetype.topics) {
        const t = catalog.topics[tid];
        if (!t) continue;
        const rule = t.archetype_rules[selectedArchetype.archetype_id];
        const modDef = catalog.modifiers[mid];
        if (
          t.excluded_modifiers.includes(mid) ||
          rule?.excluded_modifiers.includes(mid) ||
          (modDef &&
            modDef.skills_added.some((s) => t.effective_excluded_skills.includes(s)))
        ) {
          excludedIn.push(tid);
        }
      }
      out.set(mid, excludedIn);
    }
    return out;
  }, [selectedArchetype, catalog]);

  if (catalogError) {
    return (
      <div className="arch-dev-root">
        <div className="arch-error-banner">
          Failed to load archetype catalog: {catalogError}. Make sure the Python API server is
          running (`npm run dev:api`).
        </div>
      </div>
    );
  }

  if (!catalog) {
    return (
      <section className="arch-panel arch-loading-panel" aria-busy="true">
        <p>Loading archetype catalog and difficulty workbench…</p>
      </section>
    );
  }

  const focusedOverride = focusedTopic ? topicOverrides[focusedTopic.type_id] : undefined;

  return (
    <div className="arch-dev-root">
      <header className="arch-header">
        <div className="arch-header-top">
          <div className="arch-header-title-wrap">
            <span className="arch-kicker">Dev Workbench · Unlisted Read-Only</span>
            <h1 className="arch-title">Archetype Explorer &amp; Difficulty Workbench</h1>
            <p className="arch-subtitle">
              Browse every Challenge-Graph v2 archetype, generate live questions, inspect
              cross-course difficulty placement, and tune scoring or topic-lens knobs locally.
            </p>
          </div>
          <div className="arch-header-right">
            <div className="arch-view-switcher" role="group" aria-label="Explorer view mode">
              <button
                id="arch-view-workbench-btn"
                type="button"
                className={`arch-view-btn${viewMode === "workbench" ? " is-active" : ""}`}
                onClick={() => switchView("workbench")}
              >
                Difficulty Workbench
              </button>
              <button
                id="arch-view-dag-btn"
                type="button"
                className={`arch-view-btn${viewMode === "dag" ? " is-active" : ""}`}
                onClick={() => switchView("dag")}
              >
                Curriculum &amp; Archetype DAG
              </button>
            </div>
            <div className="arch-stats-strip">
              <span className="arch-stat-pill">
                <strong>{catalog.totals.archetypes}</strong> archetypes
              </span>
              <span className="arch-stat-pill">
                <strong>{catalog.totals.domains}</strong> domains
              </span>
              <span className="arch-stat-pill">
                <strong>{catalog.totals.topics}</strong> topics
              </span>
              <span className="arch-stat-pill">
                <strong>{catalog.totals.source_exemplars}</strong> source exemplars
              </span>
            </div>
          </div>
        </div>

        <details className="arch-roadmap-toggle">
          <summary>
            {totalCatalogTopics}-Topic Migration Roadmap ({totalMigratedTopics}/{totalCatalogTopics}{" "}
            catalog topics migrated · +{totalArchetypeOnly} archetype-only)
          </summary>
          <div className="arch-roadmap-grid">
            {catalog.roadmap.map((row) => {
              const pct =
                row.total_catalog_topics > 0
                  ? Math.round((row.migrated_catalog_topics / row.total_catalog_topics) * 100)
                  : 0;
              return (
                <div
                  key={row.domain}
                  className={`arch-roadmap-row${row.migrated_catalog_topics > 0 ? " is-migrated" : ""}`}
                >
                  <div className="arch-roadmap-row-head">
                    <code>{row.domain}</code>
                    <span>
                      {row.migrated_catalog_topics}/{row.total_catalog_topics}
                      {row.archetype_only_topics > 0 ? ` (+${row.archetype_only_topics})` : ""}
                    </span>
                  </div>
                  <div className="arch-roadmap-row-title" title={row.title}>
                    {row.title}
                  </div>
                  <div className="arch-roadmap-bar">
                    <div className="arch-roadmap-bar-fill" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </details>
      </header>

      {viewMode === "dag" ? (
        <ArchetypeDagVisualizer
          catalog={catalog}
          initialLevel={dagLevel}
          initialFocusId={dagFocusId}
          onOpenInWorkbench={openArchetypeFromDag}
          onUrlSync={syncDagUrl}
        />
      ) : (
      <div className="archetype-dev-shell">
        {/* LEFT RAIL — Catalog Browser */}
        <aside className="arch-panel arch-rail-left" aria-label="Archetype catalog browser">
          <input
            id="arch-search-input"
            type="search"
            className="arch-search-input"
            placeholder="Search id, title, skill, topic, ref…"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            aria-label="Search archetypes"
          />

          <div className="arch-filter-pills" role="group" aria-label="Filter by domain">
            <button
              type="button"
              className={`arch-filter-pill${domainFilter === "all" ? " is-active" : ""}`}
              onClick={() => setDomainFilter("all")}
            >
              All ({catalog.totals.archetypes})
            </button>
            {catalog.domains.map((dom) => (
              <button
                key={dom.domain}
                type="button"
                className={`arch-filter-pill${domainFilter === dom.domain ? " is-active" : ""}`}
                onClick={() => setDomainFilter(dom.domain)}
              >
                {dom.domain} ({dom.archetype_count})
              </button>
            ))}
          </div>

          <select
            id="arch-course-filter"
            className="arch-select"
            value={courseFilter}
            onChange={(e) => setCourseFilter(e.target.value)}
            aria-label="Filter by course"
          >
            <option value="all">All Courses</option>
            {allCourseOptions.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <div className="arch-catalog-list">
            {groupedArchetypes.length === 0 ? (
              <p className="arch-section-note">No archetypes match your filters.</p>
            ) : (
              groupedArchetypes.map((grp) => (
                <div key={grp.domain}>
                  <p className="arch-domain-group-label">
                    <span>{grp.domain}</span>
                    <span>{grp.items.length}</span>
                  </p>
                  <div className="arch-catalog-items">
                    {grp.items.map((arch) => {
                      const isSel = arch.archetype_id === selectedId;
                      return (
                        <button
                          key={arch.archetype_id}
                          type="button"
                          id={`arch-item-${arch.archetype_id}`}
                          className={`arch-catalog-item${isSel ? " is-selected" : ""}`}
                          onClick={() => handleSelectArchetype(arch.archetype_id)}
                        >
                          <span className="arch-catalog-item-title">{arch.title}</span>
                          <span className="arch-catalog-item-id">{arch.archetype_id}</span>
                          <span className="arch-catalog-item-meta">
                            {arch.courses.map((c) => (
                              <span key={c} className="arch-chip arch-chip-course">
                                {c}
                              </span>
                            ))}
                            <span className="arch-chip arch-chip-mod">
                              {arch.compatible_modifiers.length}{" "}
                              {arch.compatible_modifiers.length === 1 ? "mod" : "mods"}
                            </span>
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))
            )}
          </div>
        </aside>

        {/* CENTER COLUMN — Overview, Cross-Course Difficulty, Live Samples */}
        <section className="arch-center-col" aria-label="Archetype inspector">
          {selectedArchetype ? (
            <>
              {/* Overview Card */}
              <article className="arch-panel">
                <h2 className="arch-overview-title">{selectedArchetype.title}</h2>
                <div className="arch-overview-id-row">
                  <code>{selectedArchetype.archetype_id}</code>
                  <span className="arch-chip">{selectedArchetype.domain}</span>
                  {selectedArchetype.courses.map((c) => (
                    <span key={c} className="arch-chip arch-chip-course">
                      {c}
                    </span>
                  ))}
                  {currentProfile ? (
                    <span className="arch-chip">
                      Standalone S: {currentProfile.standalone_s_range[0].toFixed(2)}–
                      {currentProfile.standalone_s_range[1].toFixed(2)} (l=
                      {currentProfile.standalone_stage})
                    </span>
                  ) : null}
                </div>

                <div className="arch-meta-grid">
                  <div>
                    <div className="arch-meta-label">Solving Strategy</div>
                    <p className="arch-meta-text">{selectedArchetype.solving_strategy}</p>
                  </div>
                  <div>
                    <div className="arch-meta-label">Disjointness Rule</div>
                    <p className="arch-meta-text">{selectedArchetype.disjointness_rule}</p>
                  </div>
                </div>

                <div className="arch-meta-label">Required Skills &amp; Intro Stage (τ)</div>
                <div className="arch-skills-row">
                  {selectedArchetype.required_skills.map((sid) => {
                    const sk = catalog.skills[sid];
                    return (
                      <span key={sid} className="arch-chip arch-chip-skill">
                        {sid}
                        {sk ? <span className="arch-chip-stage">τ={sk.intro_stage}</span> : null}
                      </span>
                    );
                  })}
                </div>

                <div className="arch-meta-label">Exact Source Questions Emulated</div>
                <ul className="arch-exemplars-list">
                  {selectedArchetype.source_exemplars.map((ex) => {
                    const shortId = ex.ref.includes(":") ? ex.ref.split(":").pop() : ex.ref;
                    return (
                      <li key={ex.ref}>
                        {ex.source_url ? (
                          <a href={ex.source_url} target="_blank" rel="noreferrer">
                            {ex.citation}
                          </a>
                        ) : (
                          <strong>{ex.citation}</strong>
                        )}
                        <span className="arch-exemplar-ref">({shortId})</span>
                        {ex.prompt_markdown ? (
                          <>
                            {": "}
                            <InlineMathMarkdown text={ex.prompt_markdown} />
                          </>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>

                <div className="arch-dag-strip">
                  <div className="arch-dag-strip-head">
                    <div className="arch-meta-label">DAG Connectivity</div>
                    <button
                      id="arch-focus-in-dag-btn"
                      type="button"
                      className="arch-btn arch-btn-sm"
                      onClick={() =>
                        switchView("dag", "archetype", selectedArchetype.archetype_id)
                      }
                    >
                      Focus in DAG Visualizer →
                    </button>
                  </div>
                  <div className="arch-dag-groups">
                    <div className="arch-dag-group">
                      <span className="arch-dag-group-label is-pre">
                        Prereqs ({selectedArchetype.prereq_archetypes?.length ?? 0})
                      </span>
                      <div className="dag-pill-list">
                        {(selectedArchetype.prereq_archetypes ?? []).length > 0 ? (
                          (selectedArchetype.prereq_archetypes ?? []).map((pid) => (
                            <button
                              key={pid}
                              type="button"
                              className="dag-link-pill"
                              onClick={() => handleSelectArchetype(pid)}
                            >
                              {pid}
                            </button>
                          ))
                        ) : (
                          <span className="arch-field-hint">Entry root</span>
                        )}
                      </div>
                    </div>
                    <div className="arch-dag-group">
                      <span className="arch-dag-group-label is-co">
                        Coreqs ({selectedArchetype.coreq_archetypes?.length ?? 0})
                      </span>
                      <div className="dag-pill-list">
                        {(selectedArchetype.coreq_archetypes ?? []).length > 0 ? (
                          (selectedArchetype.coreq_archetypes ?? []).map((cid) => (
                            <button
                              key={cid}
                              type="button"
                              className="dag-link-pill"
                              onClick={() => handleSelectArchetype(cid)}
                            >
                              {cid}
                            </button>
                          ))
                        ) : (
                          <span className="arch-field-hint">None</span>
                        )}
                      </div>
                    </div>
                    <div className="arch-dag-group">
                      <span className="arch-dag-group-label is-post">
                        Postreqs / Unlocks ({selectedArchetype.postreq_archetypes?.length ?? 0})
                      </span>
                      <div className="dag-pill-list">
                        {(selectedArchetype.postreq_archetypes ?? []).length > 0 ? (
                          (selectedArchetype.postreq_archetypes ?? []).map((pid) => (
                            <button
                              key={pid}
                              type="button"
                              className="dag-link-pill"
                              onClick={() => handleSelectArchetype(pid)}
                            >
                              {pid}
                            </button>
                          ))
                        ) : (
                          <span className="arch-field-hint">Terminal in current set</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              </article>

              {selectedArchetype.has_generator === false ? (
                <article className="arch-panel">
                  <div className="arch-spec-notice">
                    <strong>Blueprint Spec (<code>status=spec</code>) — Generator Pending Phase 2.</strong>{" "}
                    This archetype&apos;s solving strategy, disjointness rule, verbatim source
                    exemplar(s), linked topics, and DAG edges are finalized. Live question
                    generation and cutoff calibration will be enabled once Phase 2 implements its
                    generator and verifier.
                  </div>
                </article>
              ) : (
              <>
              {/* Cross-Course Difficulty & Topic Placement */}
              <article className="arch-panel">
                <div className="arch-section-head">
                  <h2>Cross-Course Difficulty Curve &amp; Topic Placement</h2>
                  <span className="arch-section-note">
                    Inspecting stage l={activeStage} · Click a stage or topic row to focus
                  </span>
                </div>

                <div className="arch-stage-strip" role="group" aria-label="7-stage course curve">
                  {stageCurveData.map((st) => {
                    const isActive = st.stage === activeStage;
                    const leftPct = (st.min / st.globalMax) * 100;
                    const rangePct = Math.max(2, ((st.max - st.min) / st.globalMax) * 100);
                    const meanPct = (st.mean / st.globalMax) * 100;
                    return (
                      <button
                        key={st.stage}
                        type="button"
                        className={`arch-stage-card${isActive ? " is-active" : ""}`}
                        onClick={() => setActiveStageOverride(st.stage)}
                      >
                        <span className="arch-stage-card-num">Stage {st.stage}</span>
                        <span className="arch-stage-card-label" title={st.label}>
                          {st.label}
                        </span>
                        <div className="arch-stage-bar-track">
                          {st.hasScores ? (
                            <>
                              <div
                                className="arch-stage-bar-range"
                                style={{ left: `${leftPct}%`, width: `${rangePct}%` }}
                              />
                              <div
                                className="arch-stage-bar-mean"
                                style={{ left: `${meanPct}%` }}
                              />
                            </>
                          ) : null}
                        </div>
                        <span className="arch-stage-card-score">
                          {st.hasScores ? `μ=${st.mean.toFixed(2)}` : "—"}
                        </span>
                        <span className="arch-stage-card-sub">
                          {st.hasScores ? `${st.min.toFixed(1)}–${st.max.toFixed(1)}` : "no draws"}
                        </span>
                      </button>
                    );
                  })}
                </div>

                <div className="arch-compare-bar">
                  <select
                    id="arch-compare-topic-select"
                    className="arch-select"
                    value=""
                    onChange={(e) => {
                      const val = e.target.value;
                      if (!val) return;
                      setCompareTopicIds((prev) => (prev.includes(val) ? prev : [...prev, val]));
                      setFocusedTopicId(val);
                      setActiveStageOverride(null);
                    }}
                    aria-label="Compare with any other topic"
                  >
                    <option value="">Compare with any other topic…</option>
                    {otherTopicsToCompare.map((t) => (
                      <option key={t.type_id} value={t.type_id}>
                        {t.course} · {t.name} ({t.type_id})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="arch-placement-table-wrap">
                  <table className="arch-placement-table">
                    <thead>
                      <tr>
                        <th>Course / Topic</th>
                        <th>Cutoffs (c1..c4)</th>
                        <th>5-Region S-Ruler &amp; Batch Draws</th>
                        <th>Batch Classification</th>
                      </tr>
                    </thead>
                    <tbody>
                      {displayedTopics.map((topic) => {
                        const isFocused = focusedTopic?.type_id === topic.type_id;
                        const isCompare = !selectedArchetype.topics.includes(topic.type_id);
                        const ov = topicOverrides[topic.type_id];
                        const effStage = ov?.learner_stage ?? topic.learner_stage;
                        const effB = ov?.prompt_branching_factor ?? topic.prompt_branching_factor;
                        const rule = topic.archetype_rules[selectedArchetype.archetype_id];
                        const effCutoffs = ov?.cutoffs ?? rule?.cutoffs_override ?? topic.cutoffs;
                        const placement = currentProfile?.topic_placements.find(
                          (p) => p.type_id === topic.type_id,
                        );
                        const rowResults = liveQuestionViews
                          .map((v) => ({
                            index: v.question.index,
                            intensity: v.question.intensity,
                            cls: v.classifications.find((c) => c.type_id === topic.type_id),
                          }))
                          .filter(
                            (
                              x,
                            ): x is {
                              index: number;
                              intensity: number;
                              cls: TopicClassification;
                            } => Boolean(x.cls),
                          );
                        const counts = new Map<DifficultyRegion, number>();
                        const exclSet = new Set<string>();
                        for (const item of rowResults) {
                          counts.set(item.cls.region, (counts.get(item.cls.region) ?? 0) + 1);
                          for (const r of item.cls.exclusion_reasons) exclSet.add(r);
                        }
                        return (
                          <tr
                            key={topic.type_id}
                            className={`arch-placement-row${isFocused ? " is-focused" : ""}`}
                            onClick={() => {
                              setFocusedTopicId(topic.type_id);
                              setActiveStageOverride(null);
                            }}
                          >
                            <td>
                              <div className="arch-placement-topic-name">
                                <span className="arch-chip arch-chip-course">{topic.course}</span>{" "}
                                {topic.name}
                                {isCompare ? (
                                  <button
                                    type="button"
                                    className="arch-remove-compare"
                                    title="Remove comparison topic"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      setCompareTopicIds((prev) =>
                                        prev.filter((id) => id !== topic.type_id),
                                      );
                                    }}
                                  >
                                    ✕
                                  </button>
                                ) : null}
                              </div>
                              <div className="arch-placement-topic-id">
                                {topic.type_id} · l={effStage}, B={effB}
                                {topic.default_live ? " · live" : ""}
                              </div>
                            </td>
                            <td>
                              <code className={ov?.cutoffs ? "arch-cutoff-overridden" : undefined}>
                                ({effCutoffs.map((c) => c.toFixed(2)).join(", ")})
                              </code>
                            </td>
                            <td>
                              <RulerBar
                                cutoffs={effCutoffs}
                                profilePlacement={placement}
                                points={rowResults.map((r) => ({
                                  index: r.index,
                                  intensity: r.intensity,
                                  s: r.cls.breakdown.s_total,
                                  region: r.cls.region,
                                }))}
                              />
                            </td>
                            <td>
                              <div className="arch-topic-chips">
                                {Array.from(counts.entries()).map(([reg, n]) => (
                                  <span
                                    key={reg}
                                    className={`arch-region-badge arch-region-${reg}`}
                                  >
                                    {REGION_LABELS[reg]} ×{n}
                                  </span>
                                ))}
                              </div>
                              {exclSet.size > 0 ? (
                                <div className="arch-exclusion-note">
                                  {Array.from(exclSet).join(" · ")}
                                </div>
                              ) : null}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </article>

              {/* Generated Questions */}
              <article className="arch-panel">
                <div className="arch-section-head">
                  <h2>Generated Questions ({liveQuestionViews.length})</h2>
                  {generating ? <span className="arch-section-note">Generating…</span> : null}
                </div>

                <div className="arch-gen-toolbar">
                  <div className="arch-gen-toolbar-group">
                    <button
                      type="button"
                      id="arch-generate-btn"
                      className="arch-btn"
                      onClick={() => void runGenerate()}
                      disabled={generating}
                    >
                      Generate
                    </button>
                    <button
                      type="button"
                      id="arch-new-seed-btn"
                      className="arch-btn arch-btn-secondary"
                      onClick={randomizeSeed}
                      disabled={generating}
                    >
                      New Seed
                    </button>
                    <div className="arch-segmented" role="group" aria-label="Intensity mode">
                      <button
                        type="button"
                        className={intensityMode === "single" ? "is-active" : undefined}
                        onClick={() => setIntensityMode("single")}
                      >
                        Single Intensity
                      </button>
                      <button
                        type="button"
                        className={intensityMode === "sweep" ? "is-active" : undefined}
                        onClick={() => setIntensityMode("sweep")}
                      >
                        Sweep (0→1)
                      </button>
                    </div>
                  </div>
                  <div className="arch-gen-toolbar-group">
                    <label className="arch-check-label">
                      <input
                        type="checkbox"
                        checked={showAnswers}
                        onChange={(e) => setShowAnswers(e.target.checked)}
                      />
                      Show Answers
                    </label>
                    <label className="arch-check-label">
                      <input
                        type="checkbox"
                        checked={expandAllTraces}
                        onChange={(e) => setExpandAllTraces(e.target.checked)}
                      />
                      Expand All Traces
                    </label>
                  </div>
                </div>

                {generateError ? <div className="arch-error-banner">{generateError}</div> : null}

                <div className="arch-questions-list">
                  {liveQuestionViews.map(({ question: q, activeDetail, classifications, focusedClass }) => {
                    const total = Math.max(activeDetail.s_total, 0.0001);
                    const cPct = (activeDetail.concept_subscore / total) * 100;
                    const oPct = (activeDetail.computation_subscore / total) * 100;
                    const xPct = (activeDetail.cross_coupling_subscore / total) * 100;
                    const showGraphs = hasGraphMetadata(q.extra_metadata);
                    const showDiagrams = hasRenderableDiagram(q.extra_metadata);
                    const showAnsDiagram = hasAnswerDiagram(q.extra_metadata);
                    return (
                      <div key={`${q.index}-${q.seed}`} className="arch-question-card">
                        <div className="arch-question-head">
                          <div className="arch-question-meta">
                            <span className="arch-question-index">#{q.index + 1}</span>
                            <span>i={q.intensity.toFixed(2)}</span>
                            <span>seed={q.seed}</span>
                            {q.sub_form ? <span className="arch-chip">{q.sub_form}</span> : null}
                            {q.modifiers.map((m) => (
                              <span key={m} className="arch-chip arch-chip-mod">
                                {m}
                              </span>
                            ))}
                          </div>
                          <div className="arch-question-meta">
                            {focusedClass ? (
                              <span
                                className={`arch-region-badge arch-region-${focusedClass.region}`}
                                title={focusedClass.exclusion_reasons.join(" · ") || undefined}
                              >
                                {REGION_LABELS[focusedClass.region]}
                              </span>
                            ) : null}
                            <span className="arch-stat-pill">
                              <strong>S={activeDetail.s_total.toFixed(2)}</strong>
                              <span>l={activeStage}</span>
                            </span>
                          </div>
                        </div>

                        <div className="arch-question-prompt">
                          <QuestionPrompt content={q.prompt_latex} />
                        </div>

                        {showGraphs ? (
                          <div className="arch-question-graphs">
                            <div className="arch-graph-box">
                              <span>Prompt graph</span>
                              <QuestionGraphFromMetadata metadata={q.extra_metadata} />
                            </div>
                            {showAnswers ? (
                              <div className="arch-graph-box">
                                <span>Answer graph</span>
                                <QuestionGraphFromMetadata
                                  metadata={q.extra_metadata}
                                  variant="answer"
                                />
                              </div>
                            ) : null}
                          </div>
                        ) : null}

                        {showDiagrams ? (
                          <div className="arch-question-graphs">
                            <div className="arch-graph-box">
                              <span>Prompt diagram</span>
                              <QuestionDiagramFromMetadata metadata={q.extra_metadata} />
                            </div>
                            {showAnswers && showAnsDiagram ? (
                              <div className="arch-graph-box">
                                <span>Answer diagram</span>
                                <QuestionDiagramFromMetadata
                                  metadata={q.extra_metadata}
                                  variant="answer"
                                />
                              </div>
                            ) : null}
                          </div>
                        ) : null}

                        {showAnswers ? (
                          <div className="arch-question-answer">
                            <span className="arch-answer-label">Answer</span>
                            <InlineLatex content={q.answer_latex} />
                          </div>
                        ) : null}

                        <div className="arch-decomp">
                          <div className="arch-decomp-bar">
                            <div className="arch-decomp-concept" style={{ width: `${cPct}%` }} />
                            <div
                              className="arch-decomp-computation"
                              style={{ width: `${oPct}%` }}
                            />
                            <div className="arch-decomp-cross" style={{ width: `${xPct}%` }} />
                          </div>
                          <div className="arch-decomp-legend">
                            <span>
                              <span
                                className="arch-decomp-dot"
                                style={{ background: "#2563eb" }}
                              />
                              Concept {activeDetail.concept_subscore.toFixed(2)}
                            </span>
                            <span>
                              <span
                                className="arch-decomp-dot"
                                style={{ background: "#0d9488" }}
                              />
                              Computation {activeDetail.computation_subscore.toFixed(2)}
                            </span>
                            <span>
                              <span
                                className="arch-decomp-dot"
                                style={{ background: "#d97706" }}
                              />
                              Cross {activeDetail.cross_coupling_subscore.toFixed(2)}
                            </span>
                            <span>Peak step {activeDetail.peak_step_load.toFixed(2)}</span>
                          </div>
                        </div>

                        <div className="arch-topic-chips">
                          {classifications.map((cls) => {
                            const t = catalog.topics[cls.type_id];
                            return (
                              <span
                                key={cls.type_id}
                                className="arch-topic-chip"
                                title={
                                  cls.exclusion_reasons.length > 0
                                    ? cls.exclusion_reasons.join(" · ")
                                    : `${cls.type_id} (l=${cls.learner_stage})`
                                }
                              >
                                <strong>{t?.course ?? "?"}</strong>
                                <span>{t?.name ?? cls.type_id}:</span>
                                <span className={`arch-region-badge arch-region-${cls.region}`}>
                                  {REGION_LABELS[cls.region]}
                                </span>
                                <span>(S={cls.breakdown.s_total.toFixed(2)})</span>
                              </span>
                            );
                          })}
                        </div>

                        <details className="arch-trace-details" open={expandAllTraces}>
                          <summary>
                            Trace &amp; Knobs ({activeDetail.node_details.length} nodes ·{" "}
                            {activeDetail.edge_details.length} edges)
                          </summary>
                          <div className="arch-trace-body">
                            <div>
                              <div className="arch-meta-label">Instance Knobs</div>
                              <div className="arch-kv-list">
                                {Object.entries(q.knobs).map(([k, v]) => (
                                  <span key={k} className="arch-kv-pill">
                                    {k}={typeof v === "object" ? JSON.stringify(v) : String(v)}
                                  </span>
                                ))}
                              </div>
                            </div>

                            <div className="arch-trace-table-wrap">
                              <div className="arch-meta-label">
                                Challenge Graph Nodes (live at l={activeStage})
                              </div>
                              <table className="arch-trace-table">
                                <thead>
                                  <tr>
                                    <th>Step</th>
                                    <th>Node ID</th>
                                    <th>Kind</th>
                                    <th>Skill</th>
                                    <th>τ</th>
                                    <th>Raw w</th>
                                    <th>δ(l,τ)</th>
                                    <th>Eff x̃</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {activeDetail.node_details.map((n) => (
                                    <tr key={n.node_id}>
                                      <td>{n.step_index}</td>
                                      <td>
                                        <code>{n.node_id}</code>
                                      </td>
                                      <td>{n.kind}</td>
                                      <td>
                                        <code>{n.skill}</code>
                                      </td>
                                      <td>{n.intro_stage}</td>
                                      <td>{n.weight.toFixed(3)}</td>
                                      <td>{n.delta.toFixed(3)}</td>
                                      <td>
                                        <strong>{n.effective_weight.toFixed(3)}</strong>
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>

                            <div className="arch-trace-table-wrap">
                              <div className="arch-meta-label">Interaction Edges</div>
                              <table className="arch-trace-table">
                                <thead>
                                  <tr>
                                    <th>Edge (u ↔ v)</th>
                                    <th>ρ</th>
                                    <th>γ·ρ·x̃_u·x̃_v</th>
                                    <th>Category</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {activeDetail.edge_details.map((e, eidx) => (
                                    <tr key={`${e.u}-${e.v}-${eidx}`}>
                                      <td>
                                        <code>{e.u}</code> ↔ <code>{e.v}</code>
                                      </td>
                                      <td>{e.rho.toFixed(2)}</td>
                                      <td>{e.coupling_term.toFixed(4)}</td>
                                      <td>{e.category}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>

                            <div>
                              <div className="arch-meta-label">Raw LaTeX</div>
                              <div className="arch-raw-latex">
                                <span>{q.prompt_latex}</span>
                                <button
                                  type="button"
                                  className="arch-link-btn"
                                  onClick={() => copyText(`latex-${q.index}`, q.prompt_latex)}
                                >
                                  {copiedKey === `latex-${q.index}` ? "Copied!" : "Copy"}
                                </button>
                              </div>
                            </div>
                          </div>
                        </details>
                      </div>
                    );
                  })}
                </div>
              </article>
              </>
              )}
            </>
          ) : (
            <div className="arch-panel">Select an archetype to inspect.</div>
          )}
        </section>

        {/* RIGHT RAIL — Knobs Workbench */}
        <aside className="arch-rail-right" aria-label="Knobs workbench">
          {/* 1. Generation Knobs */}
          <section className="arch-panel arch-knob-card">
            <div className="arch-knob-head">
              <h3>1. Generation Knobs</h3>
              <span className="arch-section-note">re-generates</span>
            </div>

            <div className="arch-field">
              <div className="arch-field-row">
                <label htmlFor="knob-intensity">Intensity</label>
                <span className="arch-field-val">
                  {intensityMode === "sweep" ? "0.00 → 1.00" : intensity.toFixed(2)}
                </span>
              </div>
              <input
                id="knob-intensity"
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={intensity}
                disabled={intensityMode === "sweep"}
                onChange={(e) => setIntensity(Number(e.target.value))}
              />
            </div>

            <div className="arch-field-inline">
              <div className="arch-field">
                <label htmlFor="knob-count" className="arch-field-row">
                  Count
                </label>
                <input
                  id="knob-count"
                  type="number"
                  className="arch-num-input"
                  min={1}
                  max={15}
                  value={count}
                  onChange={(e) =>
                    setCount(Math.max(1, Math.min(15, Math.trunc(Number(e.target.value) || 1))))
                  }
                />
              </div>
              <div className="arch-field">
                <label htmlFor="knob-branching" className="arch-field-row">
                  Branching B
                </label>
                <input
                  id="knob-branching"
                  type="number"
                  className="arch-num-input"
                  min={1}
                  max={10}
                  value={branchingFactor}
                  onChange={(e) =>
                    setBranchingFactor(
                      Math.max(1, Math.min(10, Math.trunc(Number(e.target.value) || 1))),
                    )
                  }
                />
              </div>
            </div>
            <p className="arch-field-hint">
              Prompt cue stripping activates when <code>B &gt;= 4</code> (adds{" "}
              <code>β_r · ln(B)</code> recognition load).
            </p>

            <div className="arch-field">
              <label htmlFor="knob-seed" className="arch-field-row">
                Seed
              </label>
              <div className="arch-seed-row">
                <input
                  id="knob-seed"
                  type="number"
                  className="arch-num-input"
                  value={seed}
                  onChange={(e) => setSeed(Math.trunc(Number(e.target.value) || 0))}
                />
                <button
                  type="button"
                  className="arch-btn arch-btn-secondary"
                  onClick={randomizeSeed}
                >
                  Randomize
                </button>
              </div>
            </div>

            <label className="arch-check-label">
              <input
                type="checkbox"
                checked={selectedArchetype?.supports_only_x ? onlyX : false}
                disabled={!selectedArchetype?.supports_only_x}
                onChange={(e) => setOnlyX(e.target.checked)}
              />
              <span>
                <code>only_x</code>{" "}
                {selectedArchetype?.supports_only_x
                  ? "(force variable x)"
                  : "(factoring domain only)"}
              </span>
            </label>

            <div className="arch-field">
              <span className="arch-field-row">
                Compatible Modifiers ({selectedArchetype?.compatible_modifiers.length ?? 0})
              </span>
              {selectedArchetype && selectedArchetype.compatible_modifiers.length > 0 ? (
                <div className="arch-mod-list">
                  {selectedArchetype.compatible_modifiers.map((mid) => {
                    const modDef = catalog.modifiers[mid];
                    const exclIn = modifierExclusionMap.get(mid) ?? [];
                    const checked = selectedMods.includes(mid);
                    return (
                      <label key={mid} className="arch-mod-item">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => {
                            setSelectedMods((prev) =>
                              e.target.checked ? [...prev, mid] : prev.filter((x) => x !== mid),
                            );
                          }}
                        />
                        <span className="arch-mod-info">
                          <code>{mid}</code>
                          {modDef?.description ? (
                            <span className="arch-mod-desc">{modDef.description}</span>
                          ) : null}
                          {modDef && modDef.skills_added.length > 0 ? (
                            <span className="arch-field-hint">
                              adds: {modDef.skills_added.join(", ")}
                            </span>
                          ) : null}
                          {exclIn.length > 0 ? (
                            <span className="arch-mod-excl">
                              excluded in {exclIn.length} linked topic
                              {exclIn.length === 1 ? "" : "s"}
                            </span>
                          ) : null}
                        </span>
                      </label>
                    );
                  })}
                </div>
              ) : (
                <span className="arch-field-hint">No modifiers registered for this archetype.</span>
              )}
            </div>
          </section>

          {/* 2. Global Scoring Constants */}
          <section className="arch-panel arch-knob-card">
            <div className="arch-knob-head">
              <h3>2. Global Constants (What-If)</h3>
              <button
                type="button"
                className="arch-link-btn"
                onClick={() => setScoringConstants(catalog.constants)}
              >
                Reset
              </button>
            </div>
            <p className="arch-field-hint">Updates scores, curves, and rulers live in 0ms.</p>

            <div className="arch-field">
              <div className="arch-field-row">
                <label htmlFor="const-lambda">Chunking decay λ</label>
                <span className="arch-field-val">{scoringConstants.decay_lambda.toFixed(2)}</span>
              </div>
              <input
                id="const-lambda"
                type="range"
                min={0.3}
                max={1.0}
                step={0.01}
                value={scoringConstants.decay_lambda}
                onChange={(e) =>
                  setScoringConstants((p) => ({ ...p, decay_lambda: Number(e.target.value) }))
                }
              />
            </div>

            <div className="arch-field">
              <div className="arch-field-row">
                <label htmlFor="const-delta">Chunking floor δ_min</label>
                <span className="arch-field-val">{scoringConstants.delta_min.toFixed(2)}</span>
              </div>
              <input
                id="const-delta"
                type="range"
                min={0.0}
                max={0.5}
                step={0.01}
                value={scoringConstants.delta_min}
                onChange={(e) =>
                  setScoringConstants((p) => ({ ...p, delta_min: Number(e.target.value) }))
                }
              />
            </div>

            <div className="arch-field">
              <div className="arch-field-row">
                <label htmlFor="const-gamma">Coupling γ</label>
                <span className="arch-field-val">{scoringConstants.gamma.toFixed(3)}</span>
              </div>
              <input
                id="const-gamma"
                type="range"
                min={0.0}
                max={0.2}
                step={0.005}
                value={scoringConstants.gamma}
                onChange={(e) =>
                  setScoringConstants((p) => ({ ...p, gamma: Number(e.target.value) }))
                }
              />
            </div>

            <div className="arch-field">
              <div className="arch-field-row">
                <label htmlFor="const-beta">Cue entropy β_r</label>
                <span className="arch-field-val">{scoringConstants.beta_r.toFixed(2)}</span>
              </div>
              <input
                id="const-beta"
                type="range"
                min={0.0}
                max={6.0}
                step={0.1}
                value={scoringConstants.beta_r}
                onChange={(e) =>
                  setScoringConstants((p) => ({ ...p, beta_r: Number(e.target.value) }))
                }
              />
            </div>
          </section>

          {/* 3. Topic & Course Lens Knobs */}
          <section className="arch-panel arch-knob-card">
            <div className="arch-knob-head">
              <h3>3. Topic Lens Knobs</h3>
              {focusedTopic ? (
                <button
                  type="button"
                  className="arch-link-btn"
                  onClick={() => {
                    setTopicOverrides((prev) => {
                      const next = { ...prev };
                      delete next[focusedTopic.type_id];
                      return next;
                    });
                    setActiveStageOverride(null);
                  }}
                >
                  Reset Topic
                </button>
              ) : null}
            </div>

            {focusedTopic ? (
              <>
                <select
                  className="arch-select"
                  value={focusedTopic.type_id}
                  onChange={(e) => {
                    setFocusedTopicId(e.target.value);
                    setActiveStageOverride(null);
                  }}
                  aria-label="Focused topic"
                >
                  {displayedTopics.map((t) => (
                    <option key={t.type_id} value={t.type_id}>
                      {t.course} · {t.name}
                    </option>
                  ))}
                </select>

                <div className="arch-field-inline">
                  <div className="arch-field">
                    <label htmlFor="topic-stage" className="arch-field-row">
                      learner_stage
                    </label>
                    <input
                      id="topic-stage"
                      type="number"
                      className="arch-num-input"
                      min={1}
                      max={7}
                      value={focusedOverride?.learner_stage ?? focusedTopic.learner_stage}
                      onChange={(e) => {
                        const st = Math.max(1, Math.min(7, Math.trunc(Number(e.target.value) || 1)));
                        updateFocusedTopicOverride({ learner_stage: st });
                        setActiveStageOverride(null);
                      }}
                    />
                  </div>
                  <div className="arch-field">
                    <label htmlFor="topic-branching" className="arch-field-row">
                      Topic B
                    </label>
                    <input
                      id="topic-branching"
                      type="number"
                      className="arch-num-input"
                      min={1}
                      max={12}
                      value={
                        focusedOverride?.prompt_branching_factor ??
                        focusedTopic.prompt_branching_factor
                      }
                      onChange={(e) => {
                        const b = Math.max(1, Math.min(12, Math.trunc(Number(e.target.value) || 1)));
                        updateFocusedTopicOverride({ prompt_branching_factor: b });
                      }}
                    />
                  </div>
                </div>

                <div className="arch-field">
                  <span className="arch-field-row">Cutoffs (c1 &lt; c2 &lt; c3 &lt; c4)</span>
                  <div className="arch-cutoff-grid">
                    {(["c1", "c2", "c3", "c4"] as const).map((label, idx) => (
                      <input
                        key={label}
                        type="number"
                        step="0.1"
                        className="arch-num-input"
                        aria-label={label}
                        title={label}
                        value={cutoffDraft[idx]}
                        onChange={(e) => {
                          const next = [...cutoffDraft] as [string, string, string, string];
                          next[idx] = e.target.value;
                          applyCutoffDraft(next);
                        }}
                      />
                    ))}
                  </div>
                  {cutoffError ? <div className="arch-validation-msg">{cutoffError}</div> : null}
                </div>

                <div className="arch-field-inline">
                  <div className="arch-field">
                    <label htmlFor="topic-max-comp" className="arch-field-row">
                      max_computation
                    </label>
                    <input
                      id="topic-max-comp"
                      type="number"
                      step="0.1"
                      placeholder="none"
                      className="arch-num-input"
                      value={
                        focusedOverride && "max_computation" in focusedOverride
                          ? (focusedOverride.max_computation ?? "")
                          : (focusedTopic.max_computation ?? "")
                      }
                      onChange={(e) =>
                        updateFocusedTopicOverride({
                          max_computation: parseOptionalCap(e.target.value),
                        })
                      }
                    />
                  </div>
                  <div className="arch-field">
                    <label htmlFor="topic-max-concept" className="arch-field-row">
                      max_concept
                    </label>
                    <input
                      id="topic-max-concept"
                      type="number"
                      step="0.1"
                      placeholder="none"
                      className="arch-num-input"
                      value={
                        focusedOverride && "max_concept" in focusedOverride
                          ? (focusedOverride.max_concept ?? "")
                          : (focusedTopic.max_concept ?? "")
                      }
                      onChange={(e) =>
                        updateFocusedTopicOverride({
                          max_concept: parseOptionalCap(e.target.value),
                        })
                      }
                    />
                  </div>
                </div>

                <div className="arch-field-inline">
                  <div className="arch-field">
                    <label htmlFor="topic-max-peak" className="arch-field-row">
                      max_peak_step
                    </label>
                    <input
                      id="topic-max-peak"
                      type="number"
                      step="0.1"
                      placeholder="none"
                      className="arch-num-input"
                      value={
                        focusedOverride && "max_peak_step" in focusedOverride
                          ? (focusedOverride.max_peak_step ?? "")
                          : (focusedTopic.max_peak_step ?? "")
                      }
                      onChange={(e) =>
                        updateFocusedTopicOverride({
                          max_peak_step: parseOptionalCap(e.target.value),
                        })
                      }
                    />
                  </div>
                  <div className="arch-field">
                    <label htmlFor="topic-max-mods" className="arch-field-row">
                      max_modifiers
                    </label>
                    <input
                      id="topic-max-mods"
                      type="number"
                      min={0}
                      max={6}
                      className="arch-num-input"
                      value={focusedOverride?.max_modifiers ?? focusedTopic.max_modifiers}
                      onChange={(e) =>
                        updateFocusedTopicOverride({
                          max_modifiers: Math.max(
                            0,
                            Math.min(6, Math.trunc(Number(e.target.value) || 0)),
                          ),
                        })
                      }
                    />
                  </div>
                </div>

                <div className="arch-snippet-actions">
                  <button
                    type="button"
                    className="arch-btn arch-btn-secondary"
                    onClick={() =>
                      copyText(
                        "topicspec",
                        formatTopicSpecPythonSnippet(focusedTopic, focusedOverride),
                      )
                    }
                  >
                    {copiedKey === "topicspec" ? "Copied Python!" : "Copy TopicSpec Python"}
                  </button>
                </div>
              </>
            ) : (
              <span className="arch-field-hint">No linked topic specs.</span>
            )}
          </section>
        </aside>
      </div>
      )}
    </div>
  );
}
