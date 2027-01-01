/**
 * Pure filtering, k-hop neighborhood extraction, cycle-safe longest-path layering,
 * crossing minimization, and SVG Bézier geometry helpers for the /dev/archetypes
 * Curriculum & Archetype DAG Visualizer.
 */

import type {
  ArchetypeLinkPair,
  DagEdge,
  DagGraph,
  DagNodeBase,
  DagPayload,
} from "./archetype-scoring";

export type DagLevel = "domain" | "archetype" | "topic" | "section";
export type DagStatusFilter = "all" | "live" | "spec" | "unmigrated";
export type DagHopDepth = 1 | 2 | 3 | "all";

export type DagFilterOptions = {
  level: DagLevel;
  domainFilter: string;
  stageFilter: string;
  statusFilter: DagStatusFilter;
  searchQuery: string;
  withArchetypesOnly: boolean;
  showCoreqs: boolean;
  focusNodeId: string | null;
  hopDepth: DagHopDepth;
};

export type PositionedNode<T extends DagNodeBase = DagNodeBase> = {
  node: T;
  layer: number;
  order: number;
  x: number;
  y: number;
  width: number;
  height: number;
};

export type PositionedEdge = {
  edge: DagEdge;
  sourceNode: PositionedNode;
  targetNode: PositionedNode;
  isBackEdge: boolean;
  path: string;
  mx: number;
  my: number;
  label: string;
};

export type LayeredDagLayout<T extends DagNodeBase = DagNodeBase> = {
  nodes: PositionedNode<T>[];
  edges: PositionedEdge[];
  nodeById: Record<string, PositionedNode<T>>;
  layers: Array<{ layer: number; label: string; x: number; width: number; count: number }>;
  width: number;
  height: number;
};

export type NeighborhoodSets = {
  ancestors: Set<string>;
  descendants: Set<string>;
  coreqs: Set<string>;
  directPrereqs: Set<string>;
  directPostreqs: Set<string>;
  includedNodes: Set<string>;
};

const NODE_WIDTH_BY_LEVEL: Record<DagLevel, number> = {
  domain: 224,
  archetype: 228,
  topic: 224,
  section: 204,
};

const NODE_HEIGHT_BY_LEVEL: Record<DagLevel, number> = {
  domain: 82,
  archetype: 74,
  topic: 70,
  section: 68,
};

const LAYER_GAP_X = 96;
const NODE_GAP_Y = 20;
const PAD_X = 48;
const PAD_TOP = 64;
const PAD_BOTTOM = 48;

export const DOMAIN_ACCENT_COLORS: Record<string, string> = {
  number_theory: "#0f766e",
  factoring: "#1d4ed8",
  fractions_decimals_percents: "#0369a1",
  ratios_proportions_rates: "#b45309",
  arithmetic_and_expressions: "#334155",
  linear_equations_inequalities: "#2563eb",
  linear_functions_graphing: "#0284c7",
  systems_and_matrices: "#4338ca",
  exponents_and_radicals: "#0d9488",
  polynomials_and_rationals: "#1e40af",
  quadratics_and_complex: "#9a3412",
  functions_and_conics: "#0f766e",
  exponentials_logs_sequences: "#b45309",
  trigonometry_and_vectors: "#0369a1",
  probability_combinatorics_stats: "#475569",
  geometry: "#15803d",
  calculus: "#991b1b",
};

export function getDagGraphForLevel(dag: DagPayload, level: DagLevel): DagGraph<DagNodeBase> {
  if (level === "domain") return dag.domain_graph;
  if (level === "topic") return dag.topic_graph;
  if (level === "section") return dag.section_graph;
  return dag.archetype_graph;
}

export function nodeStageNumber(node: DagNodeBase): number {
  if (typeof node.min_stage === "number" && Number.isFinite(node.min_stage)) return node.min_stage;
  if (typeof node.stage === "number" && Number.isFinite(node.stage)) return node.stage;
  if (typeof node.order_index === "number" && Number.isFinite(node.order_index)) {
    return Math.min(7, Math.max(1, 1 + Math.floor(node.order_index / 3)));
  }
  return 1;
}

export function nodeHasArchetypes(node: DagNodeBase, level: DagLevel): boolean {
  if (level === "archetype") return true;
  if (typeof node.archetype_count === "number") return node.archetype_count > 0;
  if (Array.isArray(node.archetype_ids)) return node.archetype_ids.length > 0;
  return false;
}

export function extractNeighborhood(
  nodeId: string,
  edges: DagEdge[],
  hopDepth: DagHopDepth,
): NeighborhoodSets {
  const maxHops = hopDepth === "all" ? Number.POSITIVE_INFINITY : hopDepth;
  const incoming = new Map<string, string[]>();
  const outgoing = new Map<string, string[]>();
  const coreqAdj = new Map<string, string[]>();

  for (const e of edges) {
    if (e.kind === "coreq") {
      if (!coreqAdj.has(e.source)) coreqAdj.set(e.source, []);
      if (!coreqAdj.has(e.target)) coreqAdj.set(e.target, []);
      coreqAdj.get(e.source)!.push(e.target);
      coreqAdj.get(e.target)!.push(e.source);
    } else {
      if (!outgoing.has(e.source)) outgoing.set(e.source, []);
      if (!incoming.has(e.target)) incoming.set(e.target, []);
      outgoing.get(e.source)!.push(e.target);
      incoming.get(e.target)!.push(e.source);
    }
  }

  const walk = (start: string, adj: Map<string, string[]>): Set<string> => {
    const visited = new Set<string>();
    const queue: Array<{ id: string; depth: number }> = [{ id: start, depth: 0 }];
    while (queue.length > 0) {
      const cur = queue.shift()!;
      if (cur.depth >= maxHops) continue;
      for (const nxt of adj.get(cur.id) ?? []) {
        if (nxt === start || visited.has(nxt)) continue;
        visited.add(nxt);
        queue.push({ id: nxt, depth: cur.depth + 1 });
      }
    }
    return visited;
  };

  const ancestors = walk(nodeId, incoming);
  const descendants = walk(nodeId, outgoing);
  const coreqs = new Set<string>(coreqAdj.get(nodeId) ?? []);
  const directPrereqs = new Set<string>(incoming.get(nodeId) ?? []);
  const directPostreqs = new Set<string>(outgoing.get(nodeId) ?? []);

  const includedNodes = new Set<string>([nodeId, ...ancestors, ...descendants, ...coreqs]);
  return {
    ancestors,
    descendants,
    coreqs,
    directPrereqs,
    directPostreqs,
    includedNodes,
  };
}

export function filterDagSubgraph<T extends DagNodeBase>(
  graph: DagGraph<T>,
  options: DagFilterOptions,
): DagGraph<T> {
  const {
    level,
    domainFilter,
    stageFilter,
    statusFilter,
    searchQuery,
    withArchetypesOnly,
    showCoreqs,
    focusNodeId,
    hopDepth,
  } = options;

  const q = searchQuery.trim().toLowerCase();
  const baseEdges = showCoreqs
    ? graph.edges
    : graph.edges.filter((e) => e.kind !== "coreq");

  let focusSet: Set<string> | null = null;
  if (focusNodeId && graph.nodes.some((n) => n.id === focusNodeId)) {
    focusSet = extractNeighborhood(focusNodeId, baseEdges, hopDepth).includedNodes;
  }

  const stageNum = stageFilter !== "all" ? Number(stageFilter) : null;
  const keptNodes = graph.nodes.filter((node) => {
    if (focusSet && !focusSet.has(node.id)) return false;
    if (domainFilter !== "all" && node.domain !== domainFilter && node.id !== domainFilter) {
      // When focusing on a node, keep cross-domain neighbors so edges stay connected.
      if (!focusSet) return false;
    }
    if (stageNum !== null && Number.isFinite(stageNum)) {
      const lo = node.min_stage ?? node.stage ?? nodeStageNumber(node);
      const hi = node.max_stage ?? node.stage ?? lo;
      if (!(lo <= stageNum && stageNum <= hi) && !focusSet) return false;
    }
    if (statusFilter !== "all" && node.status && node.status !== statusFilter && !focusSet) {
      return false;
    }
    if (withArchetypesOnly && !nodeHasArchetypes(node, level) && !focusSet) {
      return false;
    }
    if (q && !focusSet) {
      const hay = [
        node.id,
        node.title,
        node.domain,
        node.course ?? "",
        node.section_ref ?? "",
        ...(node.required_skills ?? []),
        ...(node.topics ?? []),
        ...(node.archetype_ids ?? []),
      ]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const keptIds = new Set(keptNodes.map((n) => n.id));
  const keptEdges = baseEdges.filter((e) => keptIds.has(e.source) && keptIds.has(e.target));
  return { nodes: keptNodes, edges: keptEdges };
}

function edgeWeight(edge: DagEdge): number {
  return Math.max(1, edge.link_count || edge.section_links_count || 1);
}

/**
 * Determine a cycle-free forward edge set using a deterministic curriculum-ordered
 * linear arrangement. Edges pointing backward only become `isBackEdge: true` when
 * the directed graph actually contains a cycle involving them (e.g., coarse
 * `domain_graph` reciprocal edges); acyclic DAGs have zero back-edges.
 */
function findBackEdges<T extends DagNodeBase>(
  nodes: T[],
  directedEdges: DagEdge[],
): Set<string> {
  const idSet = new Set(nodes.map((n) => n.id));
  const indeg = new Map<string, number>();
  const adj = new Map<string, string[]>();
  for (const n of nodes) {
    indeg.set(n.id, 0);
    adj.set(n.id, []);
  }
  for (const e of directedEdges) {
    if (!idSet.has(e.source) || !idSet.has(e.target) || e.source === e.target) continue;
    adj.get(e.source)!.push(e.target);
    indeg.set(e.target, (indeg.get(e.target) ?? 0) + 1);
  }

  // Fast Kahn check: if acyclic, zero back-edges exist.
  const queue: string[] = [];
  for (const [id, d] of indeg.entries()) {
    if (d === 0) queue.push(id);
  }
  let visited = 0;
  const kahnDeg = new Map(indeg);
  while (queue.length > 0) {
    const u = queue.shift()!;
    visited += 1;
    for (const v of adj.get(u) ?? []) {
      const nextD = (kahnDeg.get(v) ?? 0) - 1;
      kahnDeg.set(v, nextD);
      if (nextD === 0) queue.push(v);
    }
  }
  if (visited === nodes.length) {
    return new Set<string>();
  }

  // Cycle detected (e.g., coarse domain aggregation): order deterministically by
  // curriculum position and net flow, then break only backward edges.
  const outW = new Map<string, number>();
  const inW = new Map<string, number>();
  for (const e of directedEdges) {
    const w = edgeWeight(e);
    outW.set(e.source, (outW.get(e.source) ?? 0) + w);
    inW.set(e.target, (inW.get(e.target) ?? 0) + w);
  }

  const ordered = nodes.slice().sort((a, b) => {
    const sa = nodeStageNumber(a);
    const sb = nodeStageNumber(b);
    if (sa !== sb) return sa - sb;
    const oa = a.order_index ?? 999;
    const ob = b.order_index ?? 999;
    if (oa !== ob) return oa - ob;
    const fa = (outW.get(a.id) ?? 0) - (inW.get(a.id) ?? 0);
    const fb = (outW.get(b.id) ?? 0) - (inW.get(b.id) ?? 0);
    if (fa !== fb) return fb - fa;
    return a.id.localeCompare(b.id);
  });

  const rank = new Map<string, number>();
  ordered.forEach((n, idx) => rank.set(n.id, idx));

  const backEdges = new Set<string>();
  for (const e of directedEdges) {
    const rs = rank.get(e.source);
    const rt = rank.get(e.target);
    if (rs !== undefined && rt !== undefined && rs >= rt) {
      backEdges.add(e.id);
    }
  }
  return backEdges;
}

function edgeBadgeLabel(edge: DagEdge, level: DagLevel): string {
  if (edge.kind === "coreq") return "coreq";
  if (level === "archetype") return "";
  if (edge.link_count > 0) return `${edge.link_count} arch`;
  if ((edge.section_links_count ?? 0) > 0) return `${edge.section_links_count} sec`;
  return "";
}

export function layoutLayeredDag<T extends DagNodeBase>(
  graph: DagGraph<T>,
  level: DagLevel,
): LayeredDagLayout<T> {
  const nodes = graph.nodes;
  const edges = graph.edges;
  if (nodes.length === 0) {
    return { nodes: [], edges: [], nodeById: {}, layers: [], width: 640, height: 320 };
  }

  const nodeW = NODE_WIDTH_BY_LEVEL[level];
  const nodeH = NODE_HEIGHT_BY_LEVEL[level];
  const directed = edges.filter((e) => e.kind !== "coreq" && e.source !== e.target);
  const backEdges = findBackEdges(nodes, directed);
  const forwardDirected = directed.filter((e) => !backEdges.has(e.id));

  // Longest-path topological layering over forwardDirected edges.
  const idSet = new Set(nodes.map((n) => n.id));
  const indeg = new Map<string, number>();
  const children = new Map<string, string[]>();
  const parents = new Map<string, string[]>();
  for (const n of nodes) {
    indeg.set(n.id, 0);
    children.set(n.id, []);
    parents.set(n.id, []);
  }
  for (const e of forwardDirected) {
    if (!idSet.has(e.source) || !idSet.has(e.target)) continue;
    children.get(e.source)!.push(e.target);
    parents.get(e.target)!.push(e.source);
    indeg.set(e.target, (indeg.get(e.target) ?? 0) + 1);
  }

  const queue: string[] = nodes
    .filter((n) => (indeg.get(n.id) ?? 0) === 0)
    .sort((a, b) => nodeStageNumber(a) - nodeStageNumber(b) || a.id.localeCompare(b.id))
    .map((n) => n.id);

  const layerMap = new Map<string, number>();
  for (const n of nodes) {
    layerMap.set(n.id, 0);
  }

  const topoOrder: string[] = [];
  while (queue.length > 0) {
    const u = queue.shift()!;
    topoOrder.push(u);
    const lu = layerMap.get(u) ?? 0;
    for (const v of children.get(u) ?? []) {
      const lv = layerMap.get(v) ?? 0;
      if (lu + 1 > lv) layerMap.set(v, lu + 1);
      const nextD = (indeg.get(v) ?? 0) - 1;
      indeg.set(v, nextD);
      if (nextD === 0) queue.push(v);
    }
  }

  // Group into columns
  const maxLayer = Math.max(0, ...Array.from(layerMap.values()));
  const columns: T[][] = Array.from({ length: maxLayer + 1 }, () => []);
  for (const n of nodes) {
    const l = layerMap.get(n.id) ?? 0;
    columns[l].push(n);
  }

  // Initial stable order within each column
  for (const col of columns) {
    col.sort((a, b) => {
      const da = (a.domain ?? a.id).localeCompare(b.domain ?? b.id);
      if (da !== 0) return da;
      const sa = nodeStageNumber(a) - nodeStageNumber(b);
      if (sa !== 0) return sa;
      return a.id.localeCompare(b.id);
    });
  }

  // 4 sweeps of barycentric ordering to reduce edge crossings
  const orderIndex = new Map<string, number>();
  const syncOrder = () => {
    for (const col of columns) {
      col.forEach((n, idx) => orderIndex.set(n.id, idx));
    }
  };
  syncOrder();

  for (let sweep = 0; sweep < 4; sweep += 1) {
    const forward = sweep % 2 === 0;
    const start = forward ? 1 : columns.length - 2;
    const end = forward ? columns.length : -1;
    const step = forward ? 1 : -1;
    for (let l = start; l !== end; l += step) {
      const col = columns[l];
      const bary = new Map<string, number>();
      col.forEach((n, idx) => {
        const nbrs = (forward ? parents.get(n.id) : children.get(n.id)) ?? [];
        if (nbrs.length === 0) {
          bary.set(n.id, idx);
        } else {
          const sum = nbrs.reduce((acc, nid) => acc + (orderIndex.get(nid) ?? idx), 0);
          bary.set(n.id, sum / nbrs.length);
        }
      });
      col.sort((a, b) => {
        const diff = (bary.get(a.id) ?? 0) - (bary.get(b.id) ?? 0);
        if (Math.abs(diff) > 1e-6) return diff;
        return a.id.localeCompare(b.id);
      });
      syncOrder();
    }
  }

  // Compute canvas positions
  const maxColLen = Math.max(1, ...columns.map((c) => c.length));
  const contentHeight = maxColLen * nodeH + (maxColLen - 1) * NODE_GAP_Y;
  const totalHeight = Math.max(360, PAD_TOP + contentHeight + PAD_BOTTOM);
  const totalWidth = Math.max(
    680,
    PAD_X * 2 + (maxLayer + 1) * nodeW + maxLayer * LAYER_GAP_X,
  );

  const positionedNodes: PositionedNode<T>[] = [];
  const nodeById: Record<string, PositionedNode<T>> = {};
  const layers: Array<{ layer: number; label: string; x: number; width: number; count: number }> = [];

  for (let l = 0; l <= maxLayer; l += 1) {
    const col = columns[l];
    const x = PAD_X + l * (nodeW + LAYER_GAP_X);
    const colH = col.length * nodeH + Math.max(0, col.length - 1) * NODE_GAP_Y;
    const startY = PAD_TOP + Math.max(0, (contentHeight - colH) / 2);

    col.forEach((n, idx) => {
      const pn: PositionedNode<T> = {
        node: n,
        layer: l,
        order: idx,
        x,
        y: startY + idx * (nodeH + NODE_GAP_Y),
        width: nodeW,
        height: nodeH,
      };
      positionedNodes.push(pn);
      nodeById[n.id] = pn;
    });

    layers.push({
      layer: l,
      label: col.length > 0 ? `Layer ${l}` : `Layer ${l}`,
      x,
      width: nodeW,
      count: col.length,
    });
  }

  // Compute SVG Bézier curves
  const positionedEdges: PositionedEdge[] = [];
  edges.forEach((edge, idx) => {
    const src = nodeById[edge.source];
    const dst = nodeById[edge.target];
    if (!src || !dst) return;

    const isBackEdge = backEdges.has(edge.id);
    let path = "";
    let mx = 0;
    let my = 0;

    if (edge.kind === "coreq") {
      const sameCol = src.layer === dst.layer;
      if (sameCol) {
        const sx = src.x + src.width;
        const sy = src.y + src.height / 2;
        const tx = dst.x + dst.width;
        const ty = dst.y + dst.height / 2;
        const arch = 34 + Math.min(48, Math.abs(ty - sy) * 0.14);
        path = `M ${sx} ${sy} C ${sx + arch} ${sy}, ${tx + arch} ${ty}, ${tx} ${ty}`;
        mx = sx + arch * 0.72;
        my = (sy + ty) / 2;
      } else {
        const left = src.x < dst.x ? src : dst;
        const right = src.x < dst.x ? dst : src;
        const sx = left.x + left.width;
        const sy = left.y + left.height / 2;
        const tx = right.x;
        const ty = right.y + right.height / 2;
        const cx = (sx + tx) / 2;
        const lift = -22;
        path = `M ${sx} ${sy} C ${cx} ${sy + lift}, ${cx} ${ty + lift}, ${tx} ${ty}`;
        mx = cx;
        my = (sy + ty) / 2 + lift * 0.75;
      }
    } else if (isBackEdge) {
      // Arch cleanly over the top/bottom to highlight reciprocal feedback edges.
      const sx = src.x + src.width / 2;
      const sy = src.y;
      const tx = dst.x + dst.width / 2;
      const ty = dst.y;
      const archY = Math.min(sy, ty) - 34 - ((idx % 3) * 14);
      path = `M ${sx} ${sy} C ${sx} ${archY}, ${tx} ${archY}, ${tx} ${ty}`;
      mx = (sx + tx) / 2;
      my = Math.max(18, (sy + ty) * 0.25 + archY * 0.75);
    } else {
      const sx = src.x + src.width;
      const sy = src.y + src.height / 2;
      const tx = dst.x;
      const ty = dst.y + dst.height / 2;
      const dx = Math.max(36, (tx - sx) * 0.45);
      path = `M ${sx} ${sy} C ${sx + dx} ${sy}, ${tx - dx} ${ty}, ${tx} ${ty}`;
      mx = (sx + tx) / 2;
      my = (sy + ty) / 2;
    }

    positionedEdges.push({
      edge,
      sourceNode: src,
      targetNode: dst,
      isBackEdge,
      path,
      mx,
      my,
      label: edgeBadgeLabel(edge, level),
    });
  });

  // Prevent unused lint warning if topoOrder differs only on cyclic graphs.
  void topoOrder;

  return {
    nodes: positionedNodes,
    edges: positionedEdges,
    nodeById,
    layers,
    width: totalWidth,
    height: totalHeight,
  };
}

export function getEdgeArchetypeLinks(edge: DagEdge): ArchetypeLinkPair[] {
  return edge.archetype_links ?? [];
}

export function pickDefaultSelectedEdge(edges: DagEdge[]): DagEdge | null {
  const withLinks = edges
    .filter((e) => e.kind === "prereq" && (e.archetype_links?.length ?? 0) > 0)
    .sort((a, b) => (b.link_count ?? 0) - (a.link_count ?? 0) || a.id.localeCompare(b.id));
  if (withLinks.length > 0) return withLinks[0];
  return edges[0] ?? null;
}
