"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { InlineLatex } from "@/components/QuestionPrompt";
import {
  DOMAIN_ACCENT_COLORS,
  extractNeighborhood,
  filterDagSubgraph,
  getDagGraphForLevel,
  layoutLayeredDag,
  pickDefaultSelectedEdge,
  type DagHopDepth,
  type DagLevel,
  type DagStatusFilter,
} from "@/lib/archetype-dag";
import type {
  ArchetypeCatalogItem,
  ArchetypeCatalogResponse,
  DagEdge,
  DagNodeBase,
} from "@/lib/archetype-scoring";

const INLINE_MATH_SPLIT = /(\$[^$]+\$)/g;

function InlineMathText({ text }: { text: string }) {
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

const LEVEL_OPTIONS: Array<{ id: DagLevel; label: string }> = [
  { id: "domain", label: "Domain Overview" },
  { id: "archetype", label: "Archetype DAG" },
  { id: "topic", label: "Topic DAG" },
  { id: "section", label: "Textbook Section DAG" },
];

function sanitizeDomId(raw: string): string {
  return raw.replace(/[^a-zA-Z0-9_-]/g, "_");
}

function truncateText(text: string, maxLen: number): string {
  if (text.length <= maxLen) return text;
  return `${text.slice(0, maxLen - 1)}…`;
}

function formatStageTag(node: DagNodeBase): string {
  if (typeof node.min_stage === "number" && typeof node.max_stage === "number") {
    return node.min_stage === node.max_stage
      ? `S${node.min_stage}`
      : `S${node.min_stage}–${node.max_stage}`;
  }
  if (typeof node.stage === "number") return `S${node.stage}`;
  return "";
}

function edgeRelationLabel(kind: DagEdge["kind"], isBackEdge: boolean): string {
  if (kind === "coreq") return "Corequisite";
  if (kind === "progression") return "Cross-Stage Progression";
  if (isBackEdge) return "Reciprocal Prerequisite";
  return "Prerequisite";
}

function statusBadgeText(status: DagNodeBase["status"]): string {
  if (status === "live") return "LIVE";
  if (status === "spec") return "SPEC";
  return "PENDING";
}

function statusBadgeClass(status: DagNodeBase["status"]): string {
  if (status === "live") return "dag-badge dag-badge-live";
  if (status === "spec") return "dag-badge dag-badge-spec";
  return "dag-badge dag-badge-pending";
}

type ArchetypeDagVisualizerProps = {
  catalog: ArchetypeCatalogResponse;
  initialLevel?: DagLevel;
  initialFocusId?: string | null;
  onOpenInWorkbench: (archetypeId: string) => void;
  onUrlSync?: (level: DagLevel, focusId: string | null) => void;
};

export function ArchetypeDagVisualizer({
  catalog,
  initialLevel = "domain",
  initialFocusId = null,
  onOpenInWorkbench,
  onUrlSync,
}: ArchetypeDagVisualizerProps) {
  const dag = catalog.dag;

  const [level, setLevel] = useState<DagLevel>(initialLevel);
  const [domainFilter, setDomainFilter] = useState<string>("all");
  const [stageFilter, setStageFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<DagStatusFilter>("all");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [withArchetypesOnly, setWithArchetypesOnly] = useState<boolean>(
    initialLevel === "section",
  );
  const [showCoreqs, setShowCoreqs] = useState<boolean>(true);
  const [focusNodeId, setFocusNodeId] = useState<string | null>(initialFocusId);
  const [hopDepth, setHopDepth] = useState<DagHopDepth>(2);

  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(initialFocusId);
  const [hoveredEdgeId, setHoveredEdgeId] = useState<string | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);

  // Viewport transform (pan/zoom)
  const canvasWrapRef = useRef<HTMLDivElement | null>(null);
  const [scale, setScale] = useState<number>(0.85);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 20, y: 12 });
  const dragRef = useRef<{ startX: number; startY: number; origX: number; origY: number } | null>(
    null,
  );

  // Sync external navigation props (e.g. clicking "Focus in DAG Visualizer" from Workbench)
  useEffect(() => {
    setLevel(initialLevel);
    if (initialLevel === "section" && !initialFocusId) {
      setWithArchetypesOnly(true);
    }
    if (initialFocusId) {
      setFocusNodeId(initialFocusId);
      setSelectedNodeId(initialFocusId);
      setSelectedEdgeId(null);
      setHopDepth(2);
    }
  }, [initialLevel, initialFocusId]);

  const archetypeById = useMemo(() => {
    const map = new Map<string, ArchetypeCatalogItem>();
    for (const a of catalog.archetypes) {
      map.set(a.archetype_id, a);
    }
    return map;
  }, [catalog.archetypes]);

  const domainTitleById = useMemo(() => {
    const map = new Map<string, string>();
    for (const r of catalog.roadmap) map.set(r.domain, r.title);
    for (const d of catalog.domains) map.set(d.domain, d.title);
    return map;
  }, [catalog.roadmap, catalog.domains]);

  const rawGraph = useMemo(() => {
    if (!dag) return { nodes: [], edges: [] };
    return getDagGraphForLevel(dag, level);
  }, [dag, level]);

  const filteredGraph = useMemo(() => {
    return filterDagSubgraph(rawGraph, {
      level,
      domainFilter,
      stageFilter,
      statusFilter,
      searchQuery,
      withArchetypesOnly,
      showCoreqs,
      focusNodeId,
      hopDepth,
    });
  }, [
    rawGraph,
    level,
    domainFilter,
    stageFilter,
    statusFilter,
    searchQuery,
    withArchetypesOnly,
    showCoreqs,
    focusNodeId,
    hopDepth,
  ]);

  const layout = useMemo(() => {
    return layoutLayeredDag(filteredGraph, level);
  }, [filteredGraph, level]);

  // Lookup map of raw nodes for inspector fallback
  const rawNodeById = useMemo(() => {
    const map = new Map<string, DagNodeBase>();
    for (const n of rawGraph.nodes) map.set(n.id, n);
    return map;
  }, [rawGraph.nodes]);

  // Active selection neighborhood for highlighting
  const activeHighlightNodeId = hoveredNodeId ?? selectedNodeId ?? focusNodeId;
  const highlightSet = useMemo(() => {
    if (!activeHighlightNodeId) return null;
    if (!filteredGraph.nodes.some((n) => n.id === activeHighlightNodeId)) return null;
    return extractNeighborhood(activeHighlightNodeId, filteredGraph.edges, "all");
  }, [activeHighlightNodeId, filteredGraph]);

  // Default to a rich cross-domain edge when entering Domain Overview with no selection
  useEffect(() => {
    if (selectedEdgeId && filteredGraph.edges.some((e) => e.id === selectedEdgeId)) {
      return;
    }
    if (selectedNodeId && filteredGraph.nodes.some((n) => n.id === selectedNodeId)) {
      return;
    }
    const defEdge = pickDefaultSelectedEdge(filteredGraph.edges);
    if (defEdge) {
      setSelectedEdgeId(defEdge.id);
      setSelectedNodeId(null);
    } else if (filteredGraph.nodes.length > 0) {
      setSelectedNodeId(filteredGraph.nodes[0].id);
      setSelectedEdgeId(null);
    } else {
      setSelectedEdgeId(null);
      setSelectedNodeId(null);
    }
  }, [filteredGraph, selectedEdgeId, selectedNodeId]);

  const fitToView = useCallback(() => {
    const el = canvasWrapRef.current;
    if (!el || layout.width <= 0 || layout.height <= 0) return;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const sx = (rect.width - 28) / layout.width;
    const sy = (rect.height - 28) / layout.height;
    const nextScale = Math.max(0.1, Math.min(1.05, Math.min(sx, sy)));
    setScale(nextScale);
    setPan({
      x: Math.max(12, (rect.width - layout.width * nextScale) / 2),
      y: Math.max(10, (rect.height - layout.height * nextScale) / 2),
    });
  }, [layout.width, layout.height]);

  // Auto-fit when level, focus, or filter counts change
  useEffect(() => {
    const id = window.requestAnimationFrame(() => {
      fitToView();
    });
    return () => window.cancelAnimationFrame(id);
  }, [level, focusNodeId, filteredGraph.nodes.length, fitToView]);

  const handleChangeLevel = (nextLevel: DagLevel) => {
    setLevel(nextLevel);
    setFocusNodeId(null);
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
    setWithArchetypesOnly(nextLevel === "section");
    if (nextLevel === "domain") {
      setDomainFilter("all");
      setStageFilter("all");
    }
    onUrlSync?.(nextLevel, null);
  };

  const handleFocusInArchetypeDag = (archetypeId: string) => {
    setLevel("archetype");
    setDomainFilter("all");
    setStageFilter("all");
    setStatusFilter("all");
    setSearchQuery("");
    setWithArchetypesOnly(false);
    setFocusNodeId(archetypeId);
    setHopDepth(2);
    setSelectedNodeId(archetypeId);
    setSelectedEdgeId(null);
    onUrlSync?.("archetype", archetypeId);
  };

  const handlePointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if ((e.target as Element).closest("[data-interactive='true']")) return;
    dragRef.current = {
      startX: e.clientX,
      startY: e.clientY,
      origX: pan.x,
      origY: pan.y,
    };
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const d = dragRef.current;
    if (!d) return;
    setPan({
      x: d.origX + (e.clientX - d.startX),
      y: d.origY + (e.clientY - d.startY),
    });
  };

  const handlePointerUp = () => {
    dragRef.current = null;
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (!e.ctrlKey && !e.metaKey && Math.abs(e.deltaY) < 4) return;
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    setScale((prev) => Math.max(0.2, Math.min(2.2, prev * factor)));
  };

  const selectedEdge = useMemo(() => {
    if (!selectedEdgeId) return null;
    return layout.edges.find((pe) => pe.edge.id === selectedEdgeId) ?? null;
  }, [layout.edges, selectedEdgeId]);

  const selectedNode = useMemo(() => {
    if (!selectedNodeId) return null;
    return rawNodeById.get(selectedNodeId) ?? null;
  }, [rawNodeById, selectedNodeId]);

  const selectedNodeEdges = useMemo(() => {
    if (!selectedNodeId) {
      return { incoming: [] as DagEdge[], coreqs: [] as DagEdge[], outgoing: [] as DagEdge[] };
    }
    const incoming: DagEdge[] = [];
    const coreqs: DagEdge[] = [];
    const outgoing: DagEdge[] = [];
    for (const e of rawGraph.edges) {
      if (e.kind === "coreq") {
        if (e.source === selectedNodeId || e.target === selectedNodeId) coreqs.push(e);
      } else if (e.target === selectedNodeId) {
        incoming.push(e);
      } else if (e.source === selectedNodeId) {
        outgoing.push(e);
      }
    }
    return { incoming, coreqs, outgoing };
  }, [rawGraph.edges, selectedNodeId]);

  // Render normal edges below, highlighted/selected edges on top for crisp readability
  const orderedEdges = useMemo(() => {
    return layout.edges.slice().sort((a, b) => {
      const rank = (pe: (typeof layout.edges)[number]) => {
        if (pe.edge.id === selectedEdgeId) return 3;
        if (pe.edge.id === hoveredEdgeId) return 2;
        if (
          activeHighlightNodeId &&
          (pe.edge.source === activeHighlightNodeId || pe.edge.target === activeHighlightNodeId)
        ) {
          return 1;
        }
        return 0;
      };
      return rank(a) - rank(b);
    });
  }, [layout.edges, selectedEdgeId, hoveredEdgeId, activeHighlightNodeId]);

  if (!dag) {
    return (
      <section className="arch-panel arch-loading-panel">
        <p>DAG payload is missing from `/api/archetypes/catalog`. Restart the Python dev API server.</p>
      </section>
    );
  }

  return (
    <div className="dag-view-root">
      {/* Toolbar */}
      <section className="arch-panel dag-toolbar" aria-label="DAG visualizer controls">
        <div className="dag-toolbar-row">
          <div className="dag-segmented" role="group" aria-label="DAG resolution level">
            {LEVEL_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                id={`dag-level-${opt.id}`}
                type="button"
                className={`dag-seg-btn${level === opt.id ? " is-active" : ""}`}
                onClick={() => handleChangeLevel(opt.id)}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="dag-zoom-controls">
            <button
              id="dag-zoom-out-btn"
              type="button"
              className="arch-btn arch-btn-sm"
              onClick={() => setScale((s) => Math.max(0.1, s * 0.85))}
              aria-label="Zoom out"
            >
              −
            </button>
            <span className="dag-zoom-readout">{Math.round(scale * 100)}%</span>
            <button
              id="dag-zoom-in-btn"
              type="button"
              className="arch-btn arch-btn-sm"
              onClick={() => setScale((s) => Math.min(2.2, s * 1.18))}
              aria-label="Zoom in"
            >
              +
            </button>
            <button
              id="dag-zoom-fit-btn"
              type="button"
              className="arch-btn arch-btn-sm"
              onClick={fitToView}
            >
              Fit
            </button>
          </div>
        </div>

        <div className="dag-toolbar-row dag-filters-row">
          <input
            id="dag-search-input"
            type="search"
            className="arch-search-input dag-search-input"
            placeholder={`Search ${level} nodes, skills, IDs…`}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            aria-label="Search DAG nodes"
          />

          <select
            id="dag-domain-filter"
            className="arch-select"
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value)}
            aria-label="Filter DAG by domain"
          >
            <option value="all">All domains (17)</option>
            {catalog.roadmap.map((r) => (
              <option key={r.domain} value={r.domain}>
                {r.domain} ({r.migrated_catalog_topics}/{r.total_catalog_topics})
              </option>
            ))}
          </select>

          <select
            id="dag-stage-filter"
            className="arch-select"
            value={stageFilter}
            onChange={(e) => setStageFilter(e.target.value)}
            aria-label="Filter DAG by curriculum stage"
          >
            <option value="all">All stages</option>
            {catalog.stages.map((st) => (
              <option key={st.stage} value={String(st.stage)}>
                Stage {st.stage}: {st.label}
              </option>
            ))}
          </select>

          <select
            id="dag-status-filter"
            className="arch-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as DagStatusFilter)}
            aria-label="Filter DAG by status"
          >
            <option value="all">All statuses</option>
            <option value="live">Live only</option>
            <option value="spec">Blueprint spec only</option>
            <option value="unmigrated">Pending Wave A/B</option>
          </select>

          <label className="dag-check-label">
            <input
              id="dag-show-coreqs"
              type="checkbox"
              checked={showCoreqs}
              onChange={(e) => setShowCoreqs(e.target.checked)}
            />
            Show coreqs
          </label>

          {level !== "archetype" ? (
            <label className="dag-check-label">
              <input
                id="dag-with-archetypes-only"
                type="checkbox"
                checked={withArchetypesOnly}
                onChange={(e) => setWithArchetypesOnly(e.target.checked)}
              />
              With archetypes only
            </label>
          ) : null}

          {focusNodeId ? (
            <div className="dag-focus-chip">
              <span>
                Focus: <code>{truncateText(focusNodeId, 28)}</code>
              </span>
              <select
                id="dag-hop-depth"
                className="arch-select dag-hop-select"
                value={String(hopDepth)}
                onChange={(e) => {
                  const val = e.target.value;
                  setHopDepth(val === "all" ? "all" : (Number(val) as 1 | 2 | 3));
                }}
                aria-label="Neighborhood hop depth"
              >
                <option value="1">±1 hop</option>
                <option value="2">±2 hops</option>
                <option value="3">±3 hops</option>
                <option value="all">All connected</option>
              </select>
              <button
                id="dag-clear-focus-btn"
                type="button"
                className="arch-btn arch-btn-sm"
                onClick={() => {
                  setFocusNodeId(null);
                  onUrlSync?.(level, null);
                }}
              >
                Clear
              </button>
            </div>
          ) : null}
        </div>

        <div className="dag-summary-strip">
          <span>
            Showing <strong>{layout.nodes.length}</strong> nodes &amp;{" "}
            <strong>{layout.edges.length}</strong> edges (from {rawGraph.nodes.length}/
            {rawGraph.edges.length})
          </span>
          <span className="dag-legend">
            <span className="dag-legend-item">
              <i className="dag-swatch dag-swatch-pre" /> Prerequisite / Ancestor
            </span>
            <span className="dag-legend-item">
              <i className="dag-swatch dag-swatch-co" /> Corequisite
            </span>
            <span className="dag-legend-item">
              <i className="dag-swatch dag-swatch-post" /> Postrequisite / Descendant
            </span>
            <span className="dag-legend-item">Click any edge to inspect associated archetypes</span>
          </span>
        </div>
      </section>

      {/* Main 2-column DAG Canvas + Inspector */}
      <div className="dag-split-shell">
        <div
          ref={canvasWrapRef}
          className="arch-panel dag-canvas-wrap"
          onWheel={handleWheel}
        >
          {layout.nodes.length === 0 ? (
            <div className="dag-empty-state">
              <p>No nodes match the current filters.</p>
              <button
                type="button"
                className="arch-btn"
                onClick={() => {
                  setDomainFilter("all");
                  setStageFilter("all");
                  setStatusFilter("all");
                  setSearchQuery("");
                  setWithArchetypesOnly(false);
                  setFocusNodeId(null);
                }}
              >
                Reset filters
              </button>
            </div>
          ) : (
            <svg
              id="dag-svg-canvas"
              className="dag-svg-canvas"
              role="img"
              aria-label={`${level} prerequisite and corequisite DAG`}
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
            >
              <defs>
                <marker
                  id="dag-arrow-prereq"
                  viewBox="0 0 10 10"
                  refX="8.5"
                  refY="5"
                  markerWidth="6.5"
                  markerHeight="6.5"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#94a3b8" />
                </marker>
                <marker
                  id="dag-arrow-prereq-active"
                  viewBox="0 0 10 10"
                  refX="8.5"
                  refY="5"
                  markerWidth="7"
                  markerHeight="7"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#1d4ed8" />
                </marker>
                <marker
                  id="dag-arrow-amber"
                  viewBox="0 0 10 10"
                  refX="8.5"
                  refY="5"
                  markerWidth="7"
                  markerHeight="7"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#b45309" />
                </marker>
                <marker
                  id="dag-arrow-progression"
                  viewBox="0 0 10 10"
                  refX="8.5"
                  refY="5"
                  markerWidth="6.5"
                  markerHeight="6.5"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
                </marker>
              </defs>

              <g transform={`translate(${pan.x}, ${pan.y}) scale(${scale})`}>
                {/* Column layer headers */}
                {layout.layers.map((col) => (
                  <g key={`layer-${col.layer}`} className="dag-layer-header">
                    <text x={col.x + col.width / 2} y={26} textAnchor="middle">
                      {col.label} ({col.count})
                    </text>
                    <line
                      x1={col.x + col.width / 2}
                      y1={36}
                      x2={col.x + col.width / 2}
                      y2={layout.height - 20}
                      stroke="#eef2f6"
                      strokeWidth={1}
                    />
                  </g>
                ))}

                {/* Edges */}
                {orderedEdges.map((pe) => {
                  const isSelected = pe.edge.id === selectedEdgeId;
                  const isHovered = pe.edge.id === hoveredEdgeId;
                  const isIncoming =
                    Boolean(activeHighlightNodeId) && pe.edge.target === activeHighlightNodeId;
                  const isOutgoing =
                    Boolean(activeHighlightNodeId) && pe.edge.source === activeHighlightNodeId;
                  const isPeer =
                    pe.edge.kind === "coreq" &&
                    Boolean(activeHighlightNodeId) &&
                    (pe.edge.source === activeHighlightNodeId ||
                      pe.edge.target === activeHighlightNodeId);

                  const isDimmed =
                    !isSelected &&
                    !isHovered &&
                    Boolean(selectedEdgeId || highlightSet) &&
                    !(
                      (selectedEdge &&
                        (pe.edge.id === selectedEdge.edge.id)) ||
                      (!selectedEdge && (isIncoming || isOutgoing || isPeer))
                    );

                  let stroke = "#94a3b8";
                  let markerEnd: string | undefined = "url(#dag-arrow-prereq)";
                  let strokeDasharray: string | undefined;
                  let strokeWidth = 1.6;

                  if (pe.edge.kind === "coreq") {
                    stroke = isSelected || isHovered || isPeer ? "#0f766e" : "#5eead4";
                    strokeDasharray = "5 4";
                    markerEnd = undefined;
                    strokeWidth = isSelected || isHovered ? 2.6 : 1.7;
                  } else if (pe.edge.kind === "progression") {
                    stroke = isSelected || isHovered || isOutgoing ? "#1d4ed8" : "#64748b";
                    strokeDasharray = "3 3";
                    markerEnd =
                      isSelected || isHovered || isOutgoing
                        ? "url(#dag-arrow-prereq-active)"
                        : "url(#dag-arrow-progression)";
                    strokeWidth = isSelected || isHovered ? 2.6 : 1.6;
                  } else if (isSelected || isHovered) {
                    stroke = "#1d4ed8";
                    markerEnd = "url(#dag-arrow-prereq-active)";
                    strokeWidth = 2.8;
                  } else if (isIncoming) {
                    stroke = "#b45309";
                    markerEnd = "url(#dag-arrow-amber)";
                    strokeWidth = 2.2;
                  } else if (isOutgoing) {
                    stroke = "#1d4ed8";
                    markerEnd = "url(#dag-arrow-prereq-active)";
                    strokeWidth = 2.2;
                  } else if (pe.isBackEdge) {
                    stroke = "#c2410c";
                    strokeDasharray = "6 3";
                    markerEnd = "url(#dag-arrow-amber)";
                    strokeWidth = 1.5;
                  }

                  const badgeW = pe.label ? Math.max(44, pe.label.length * 6.5 + 12) : 0;

                  return (
                    <g
                      key={pe.edge.id}
                      id={`dag-edge-${sanitizeDomId(pe.edge.id)}`}
                      data-edge-id={pe.edge.id}
                      data-interactive="true"
                      className={`dag-edge-group${isDimmed ? " is-dimmed" : ""}`}
                      onMouseEnter={() => setHoveredEdgeId(pe.edge.id)}
                      onMouseLeave={() => setHoveredEdgeId((cur) => (cur === pe.edge.id ? null : cur))}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedEdgeId(pe.edge.id);
                        setSelectedNodeId(null);
                      }}
                    >
                      <path
                        d={pe.path}
                        fill="none"
                        stroke="transparent"
                        strokeWidth={14}
                      />
                      <path
                        d={pe.path}
                        fill="none"
                        stroke={stroke}
                        strokeWidth={strokeWidth}
                        strokeDasharray={strokeDasharray}
                        markerEnd={markerEnd}
                      />
                      {pe.label ? (
                        <g transform={`translate(${pe.mx}, ${pe.my})`}>
                          <rect
                            x={-badgeW / 2}
                            y={-9.5}
                            width={badgeW}
                            height={19}
                            rx={9.5}
                            fill={isSelected ? "#1d4ed8" : "#ffffff"}
                            stroke={isSelected ? "#1d4ed8" : pe.edge.kind === "coreq" ? "#0f766e" : "#cbd5e1"}
                            strokeWidth={1}
                          />
                          <text
                            textAnchor="middle"
                            dominantBaseline="central"
                            fontSize={10.5}
                            fontWeight={600}
                            fill={isSelected ? "#ffffff" : "#1e293b"}
                          >
                            {pe.label}
                          </text>
                        </g>
                      ) : null}
                    </g>
                  );
                })}

                {/* Nodes */}
                {layout.nodes.map((pn) => {
                  const n = pn.node;
                  const nodeDomain = n.domain ?? n.id;
                  const accent = DOMAIN_ACCENT_COLORS[nodeDomain] ?? "#334155";
                  const isSelected = n.id === selectedNodeId;
                  const isEdgeEndpoint = Boolean(
                    selectedEdge &&
                      (selectedEdge.edge.source === n.id || selectedEdge.edge.target === n.id),
                  );
                  const isAncestor = Boolean(highlightSet?.ancestors.has(n.id));
                  const isDescendant = Boolean(highlightSet?.descendants.has(n.id));
                  const isCoreq = Boolean(highlightSet?.coreqs.has(n.id));
                  const isDimmed =
                    !isSelected &&
                    !isEdgeEndpoint &&
                    Boolean(
                      (selectedEdge && !isEdgeEndpoint) ||
                        (!selectedEdge &&
                          highlightSet &&
                          !highlightSet.includedNodes.has(n.id)),
                    );

                  let border = "#cbd5e1";
                  if (isSelected || isEdgeEndpoint) border = "#1d4ed8";
                  else if (isAncestor) border = "#d97706";
                  else if (isCoreq) border = "#0f766e";
                  else if (isDescendant) border = "#2563eb";

                  const metaLine =
                    level === "domain"
                      ? `${n.archetype_count ?? 0} arch · ${n.migrated_topics ?? 0}/${n.total_topics ?? 0} topics`
                      : level === "archetype"
                        ? nodeDomain
                        : `${n.archetype_count ?? 0} arch · ${n.course ?? nodeDomain}`;

                  return (
                    <g
                      key={n.id}
                      id={`dag-node-${sanitizeDomId(n.id)}`}
                      data-node-id={n.id}
                      data-interactive="true"
                      transform={`translate(${pn.x}, ${pn.y})`}
                      className={`dag-node-group${isDimmed ? " is-dimmed" : ""}`}
                      onMouseEnter={() => setHoveredNodeId(n.id)}
                      onMouseLeave={() => setHoveredNodeId((cur) => (cur === n.id ? null : cur))}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedNodeId(n.id);
                        setSelectedEdgeId(null);
                      }}
                    >
                      <rect
                        width={pn.width}
                        height={pn.height}
                        rx={8}
                        fill={isSelected ? "#eff6ff" : "#ffffff"}
                        stroke={border}
                        strokeWidth={isSelected || isEdgeEndpoint ? 2.2 : 1.2}
                      />
                      <rect x={0} y={8} width={4} height={pn.height - 16} rx={2} fill={accent} />
                      <text
                        x={12}
                        y={22}
                        fontSize={12}
                        fontWeight={650}
                        fill="#0f172a"
                      >
                        {truncateText(n.title, 26)}
                      </text>
                      <text
                        x={12}
                        y={40}
                        fontSize={10}
                        fill="#475569"
                        fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                      >
                        {truncateText(n.section_ref || n.id, 30)}
                      </text>
                      <text x={12} y={pn.height - 11} fontSize={10} fill="#64748b">
                        {truncateText(metaLine, 26)}
                      </text>
                      {formatStageTag(n) ? (
                        <text
                          x={pn.width - 10}
                          y={pn.height - 11}
                          fontSize={10}
                          fontWeight={600}
                          fill="#334155"
                          textAnchor="end"
                        >
                          {formatStageTag(n)}
                        </text>
                      ) : null}
                      {n.status ? (
                        <text
                          x={pn.width - 10}
                          y={22}
                          fontSize={9.5}
                          fontWeight={700}
                          textAnchor="end"
                          fill={
                            n.status === "live"
                              ? "#0f766e"
                              : n.status === "spec"
                                ? "#b45309"
                                : "#64748b"
                          }
                        >
                          {statusBadgeText(n.status)}
                        </text>
                      ) : null}
                    </g>
                  );
                })}
              </g>
            </svg>
          )}
        </div>

        {/* Right-Hand Edge & Node Inspector */}
        <aside className="arch-panel dag-inspector" aria-label="Edge and node inspector">
          {selectedEdge ? (
            <div className="dag-inspector-body">
              <div className="dag-inspector-kicker">
                Edge Inspector ·{" "}
                <span className={`dag-rel-pill is-${selectedEdge.edge.kind}`}>
                  {edgeRelationLabel(selectedEdge.edge.kind, selectedEdge.isBackEdge)}
                </span>
              </div>

              <div className="dag-edge-endpoints">
                <button
                  type="button"
                  className="dag-endpoint-btn"
                  onClick={() => {
                    setSelectedNodeId(selectedEdge.edge.source);
                    setSelectedEdgeId(null);
                  }}
                >
                  <strong>{selectedEdge.sourceNode.node.title}</strong>
                  <code>{selectedEdge.edge.source}</code>
                </button>
                <span className="dag-edge-arrow" aria-hidden="true">
                  {selectedEdge.edge.kind === "coreq" ? "↔" : "→"}
                </span>
                <button
                  type="button"
                  className="dag-endpoint-btn"
                  onClick={() => {
                    setSelectedNodeId(selectedEdge.edge.target);
                    setSelectedEdgeId(null);
                  }}
                >
                  <strong>{selectedEdge.targetNode.node.title}</strong>
                  <code>{selectedEdge.edge.target}</code>
                </button>
              </div>

              {selectedEdge.edge.reason ? (
                <div className="dag-reason-box">
                  <div className="arch-meta-label">Curated Prerequisite Reason</div>
                  <p>{selectedEdge.edge.reason}</p>
                </div>
              ) : null}

              {(selectedEdge.edge.bridging_skills?.length ||
                selectedEdge.edge.bridging_modifiers?.length) ? (
                <div className="dag-bridge-row">
                  {selectedEdge.edge.bridging_skills?.map((sk) => (
                    <span key={sk} className="dag-chip dag-chip-skill">
                      {sk}
                    </span>
                  ))}
                  {selectedEdge.edge.bridging_modifiers?.map((mid) => (
                    <span key={mid} className="dag-chip dag-chip-mod">
                      mod: {mid}
                    </span>
                  ))}
                </div>
              ) : null}

              <div className="dag-inspector-section">
                <div className="arch-meta-label">
                  Associated Archetype Links ({selectedEdge.edge.archetype_links.length})
                </div>

                {selectedEdge.edge.archetype_links.length === 0 ? (
                  <div className="dag-empty-links">
                    <p>
                      No direct archetype-to-archetype pair is registered on this edge yet
                      (endpoint domain(s) queued for Blueprint Wave A/B).
                    </p>
                    {selectedEdge.edge.source_archetype_ids?.length ? (
                      <div>
                        <span className="dag-mini-label">Source section archetypes:</span>
                        <div className="dag-pill-list">
                          {selectedEdge.edge.source_archetype_ids.map((aid) => (
                            <button
                              key={aid}
                              type="button"
                              className="dag-link-pill"
                              onClick={() => handleFocusInArchetypeDag(aid)}
                            >
                              {aid}
                            </button>
                          ))}
                        </div>
                      </div>
                    ) : null}
                    {selectedEdge.edge.target_archetype_ids?.length ? (
                      <div>
                        <span className="dag-mini-label">Target section archetypes:</span>
                        <div className="dag-pill-list">
                          {selectedEdge.edge.target_archetype_ids.map((aid) => (
                            <button
                              key={aid}
                              type="button"
                              className="dag-link-pill"
                              onClick={() => handleFocusInArchetypeDag(aid)}
                            >
                              {aid}
                            </button>
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <div className="dag-pair-list">
                    {selectedEdge.edge.archetype_links.map((link, idx) => {
                      const srcArch = archetypeById.get(link.source_id);
                      const dstArch = archetypeById.get(link.target_id);
                      const srcEx = srcArch?.source_exemplars?.[0];
                      const dstEx = dstArch?.source_exemplars?.[0];
                      return (
                        <article
                          key={`${link.source_id}-${link.target_id}-${link.relation}-${idx}`}
                          className="dag-pair-card"
                        >
                          <div className="dag-pair-head">
                            <span className="dag-rel-mini">{link.relation.replace(/_/g, " ")}</span>
                            <div className="dag-pair-actions">
                              <button
                                type="button"
                                className="arch-btn arch-btn-sm"
                                onClick={() => onOpenInWorkbench(link.target_id)}
                              >
                                Workbench
                              </button>
                              <button
                                type="button"
                                className="arch-btn arch-btn-sm"
                                onClick={() => handleFocusInArchetypeDag(link.target_id)}
                              >
                                Focus DAG
                              </button>
                            </div>
                          </div>

                          <div className="dag-pair-item">
                            <div className="dag-pair-title-row">
                              <span className={statusBadgeClass(srcArch?.status)}>
                                {statusBadgeText(srcArch?.status)}
                              </span>
                              <strong>{srcArch?.title ?? link.source_id}</strong>
                            </div>
                            <code>{link.source_id}</code>
                            {srcArch ? (
                              <span className="dag-pair-meta">
                                {srcArch.domain} · S{srcArch.min_stage}
                                {srcArch.max_stage !== srcArch.min_stage
                                  ? `–${srcArch.max_stage}`
                                  : ""}
                              </span>
                            ) : null}
                            {srcEx?.prompt_markdown ? (
                              <div className="dag-pair-exemplar">
                                <span className="dag-mini-label">{srcEx.citation}:</span>{" "}
                                <InlineMathText text={srcEx.prompt_markdown} />
                              </div>
                            ) : null}
                          </div>

                          {link.source_id !== link.target_id ? (
                            <>
                              <div className="dag-pair-divider">
                                {link.relation === "coreq" ? "↕ paired with" : "↓ unlocks"}
                              </div>
                              <div className="dag-pair-item">
                                <div className="dag-pair-title-row">
                                  <span className={statusBadgeClass(dstArch?.status)}>
                                    {statusBadgeText(dstArch?.status)}
                                  </span>
                                  <strong>{dstArch?.title ?? link.target_id}</strong>
                                </div>
                                <code>{link.target_id}</code>
                                {dstArch ? (
                                  <span className="dag-pair-meta">
                                    {dstArch.domain} · S{dstArch.min_stage}
                                    {dstArch.max_stage !== dstArch.min_stage
                                      ? `–${dstArch.max_stage}`
                                      : ""}
                                  </span>
                                ) : null}
                                {dstArch?.solving_strategy ? (
                                  <p className="dag-pair-strategy">{dstArch.solving_strategy}</p>
                                ) : null}
                                {dstEx?.prompt_markdown ? (
                                  <div className="dag-pair-exemplar">
                                    <span className="dag-mini-label">{dstEx.citation}:</span>{" "}
                                    <InlineMathText text={dstEx.prompt_markdown} />
                                  </div>
                                ) : null}
                              </div>
                            </>
                          ) : srcArch?.solving_strategy ? (
                            <p className="dag-pair-strategy">{srcArch.solving_strategy}</p>
                          ) : null}
                        </article>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          ) : selectedNode ? (
            <div className="dag-inspector-body">
              <div className="dag-inspector-kicker">
                Node Inspector ·{" "}
                <span className={statusBadgeClass(selectedNode.status)}>
                  {statusBadgeText(selectedNode.status)}
                </span>
              </div>
              <h2 className="dag-node-title">{selectedNode.title}</h2>
              <code className="dag-node-id">{selectedNode.id}</code>
              <p className="dag-node-sub">
                Domain: <strong>{domainTitleById.get(selectedNode.domain ?? selectedNode.id) ?? (selectedNode.domain ?? selectedNode.id)}</strong>{" "}
                {formatStageTag(selectedNode) ? `· ${formatStageTag(selectedNode)}` : ""}
              </p>

              <div className="dag-node-actions">
                <button
                  id="dag-focus-node-btn"
                  type="button"
                  className="arch-btn arch-btn-sm"
                  onClick={() => {
                    setFocusNodeId(selectedNode.id);
                    setHopDepth(2);
                    onUrlSync?.(level, selectedNode.id);
                  }}
                >
                  Focus ±2 hops
                </button>
                {level === "archetype" ? (
                  <button
                    id="dag-open-workbench-btn"
                    type="button"
                    className="arch-btn arch-btn-sm arch-btn-primary"
                    onClick={() => onOpenInWorkbench(selectedNode.id)}
                  >
                    Open in Workbench
                  </button>
                ) : null}
              </div>

              {level === "archetype" ? (() => {
                const a = archetypeById.get(selectedNode.id);
                if (!a) return null;
                return (
                  <div className="dag-inspector-section">
                    <div className="arch-meta-label">Solving Strategy</div>
                    <p className="dag-node-prose">{a.solving_strategy}</p>
                    <div className="arch-meta-label">Disjointness Rule</div>
                    <p className="dag-node-prose">{a.disjointness_rule}</p>
                    {a.source_exemplars.length ? (
                      <>
                        <div className="arch-meta-label">Exact Source Question(s) Emulated</div>
                        <ul className="dag-exemplar-list">
                          {a.source_exemplars.map((ex) => (
                            <li key={ex.ref}>
                              <strong>{ex.citation}</strong>:{" "}
                              <InlineMathText text={ex.prompt_markdown} />
                            </li>
                          ))}
                        </ul>
                      </>
                    ) : null}
                  </div>
                );
              })() : null}

              {selectedNode.archetype_ids && selectedNode.archetype_ids.length > 0 ? (
                <div className="dag-inspector-section">
                  <div className="arch-meta-label">
                    Archetypes in Node ({selectedNode.archetype_ids.length})
                  </div>
                  <div className="dag-pill-list">
                    {selectedNode.archetype_ids.map((aid) => (
                      <button
                        key={aid}
                        type="button"
                        className="dag-link-pill"
                        onClick={() => handleFocusInArchetypeDag(aid)}
                      >
                        {aid}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}

              {selectedNodeEdges.incoming.length > 0 ? (
                <div className="dag-inspector-section">
                  <div className="arch-meta-label">
                    Incoming Prerequisites ({selectedNodeEdges.incoming.length})
                  </div>
                  <div className="dag-edge-list">
                    {selectedNodeEdges.incoming.map((e) => (
                      <button
                        key={e.id}
                        type="button"
                        className="dag-edge-row is-pre"
                        onClick={() => {
                          setSelectedEdgeId(e.id);
                          setSelectedNodeId(null);
                        }}
                      >
                        <span>← {rawNodeById.get(e.source)?.title ?? e.source}</span>
                        <span className="dag-edge-row-meta">
                          {e.link_count > 0 ? `${e.link_count} arch` : `${e.section_links_count ?? 0} sec`}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}

              {selectedNodeEdges.coreqs.length > 0 ? (
                <div className="dag-inspector-section">
                  <div className="arch-meta-label">
                    Corequisites ({selectedNodeEdges.coreqs.length})
                  </div>
                  <div className="dag-edge-list">
                    {selectedNodeEdges.coreqs.map((e) => {
                      const peer = e.source === selectedNode.id ? e.target : e.source;
                      return (
                        <button
                          key={e.id}
                          type="button"
                          className="dag-edge-row is-co"
                          onClick={() => {
                            setSelectedEdgeId(e.id);
                            setSelectedNodeId(null);
                          }}
                        >
                          <span>↔ {rawNodeById.get(peer)?.title ?? peer}</span>
                          <span className="dag-edge-row-meta">coreq</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              ) : null}

              {selectedNodeEdges.outgoing.length > 0 ? (
                <div className="dag-inspector-section">
                  <div className="arch-meta-label">
                    Postrequisites / Unlocks ({selectedNodeEdges.outgoing.length})
                  </div>
                  <div className="dag-edge-list">
                    {selectedNodeEdges.outgoing.map((e) => (
                      <button
                        key={e.id}
                        type="button"
                        className="dag-edge-row is-post"
                        onClick={() => {
                          setSelectedEdgeId(e.id);
                          setSelectedNodeId(null);
                        }}
                      >
                        <span>→ {rawNodeById.get(e.target)?.title ?? e.target}</span>
                        <span className="dag-edge-row-meta">
                          {e.link_count > 0 ? `${e.link_count} arch` : `${e.section_links_count ?? 0} sec`}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="dag-inspector-body">
              <p className="dag-node-prose">Select any node or edge to inspect its archetype links.</p>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
