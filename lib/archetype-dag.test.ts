import assert from "node:assert/strict";
import test from "node:test";
import {
  extractNeighborhood,
  filterDagSubgraph,
  getEdgeArchetypeLinks,
  layoutLayeredDag,
  pickDefaultSelectedEdge,
} from "./archetype-dag";
import type { DagEdge, DagNodeBase } from "./archetype-scoring";

const ACYCLIC_NODES: DagNodeBase[] = [
  { id: "a", title: "Root A", domain: "arithmetic_and_expressions", min_stage: 1, status: "live" },
  { id: "b", title: "Mid B", domain: "number_theory", min_stage: 2, status: "live" },
  { id: "c", title: "Peer C", domain: "number_theory", min_stage: 2, status: "spec" },
  { id: "d", title: "Top D", domain: "fractions_decimals_percents", min_stage: 3, status: "live" },
];

const ACYCLIC_EDGES: DagEdge[] = [
  {
    id: "e:a->b",
    source: "a",
    target: "b",
    kind: "prereq",
    link_count: 1,
    archetype_links: [{ source_id: "a", target_id: "b", relation: "prereq" }],
  },
  {
    id: "e:b->d",
    source: "b",
    target: "d",
    kind: "prereq",
    link_count: 1,
    archetype_links: [{ source_id: "b", target_id: "d", relation: "prereq" }],
  },
  {
    id: "e:a->c",
    source: "a",
    target: "c",
    kind: "prereq",
    link_count: 1,
    archetype_links: [{ source_id: "a", target_id: "c", relation: "prereq" }],
  },
  {
    id: "e:b<->c",
    source: "b",
    target: "c",
    kind: "coreq",
    link_count: 1,
    archetype_links: [{ source_id: "b", target_id: "c", relation: "coreq" }],
  },
];

test("layoutLayeredDag enforces strict left-to-right flow on acyclic DAGs", () => {
  const layout = layoutLayeredDag({ nodes: ACYCLIC_NODES, edges: ACYCLIC_EDGES }, "archetype");
  assert.equal(layout.nodes.length, 4);
  assert.equal(layout.edges.length, 4);
  for (const pe of layout.edges) {
    if (pe.edge.kind !== "coreq") {
      assert.equal(pe.isBackEdge, false);
      assert.ok(
        pe.sourceNode.x < pe.targetNode.x,
        `Expected ${pe.edge.source} (${pe.sourceNode.x}) left of ${pe.edge.target} (${pe.targetNode.x})`,
      );
    }
    assert.ok(pe.path.startsWith("M "));
  }
});

test("layoutLayeredDag handles cyclic domain edges without starving nodes", () => {
  const domNodes: DagNodeBase[] = [
    { id: "arithmetic_and_expressions", title: "Arithmetic", domain: "arithmetic_and_expressions", order_index: 4, min_stage: 2, status: "live", archetype_count: 29 },
    { id: "exponents_and_radicals", title: "Exponents", domain: "exponents_and_radicals", order_index: 8, min_stage: 3, status: "live", archetype_count: 23 },
  ];
  const domEdges: DagEdge[] = [
    {
      id: "dom:prereq:arithmetic_and_expressions->exponents_and_radicals",
      source: "arithmetic_and_expressions",
      target: "exponents_and_radicals",
      kind: "prereq",
      link_count: 4,
      archetype_links: [{ source_id: "expr_numeric_whole_exponents", target_id: "exp_product_quotient_power_laws", relation: "prereq" }],
    },
    {
      id: "dom:prereq:exponents_and_radicals->arithmetic_and_expressions",
      source: "exponents_and_radicals",
      target: "arithmetic_and_expressions",
      kind: "prereq",
      link_count: 1,
      archetype_links: [{ source_id: "rad_evaluate_perfect_squares_and_roots", target_id: "real_classify_number_sets", relation: "prereq" }],
    },
  ];
  const layout = layoutLayeredDag({ nodes: domNodes, edges: domEdges }, "domain");
  assert.equal(layout.nodes.length, 2);
  const backCount = layout.edges.filter((e) => e.isBackEdge).length;
  assert.equal(backCount, 1);
  const forward = layout.edges.find((e) => !e.isBackEdge)!;
  assert.ok(forward.sourceNode.x < forward.targetNode.x);
});

test("extractNeighborhood returns bounded ancestors, descendants, and coreqs", () => {
  const n1 = extractNeighborhood("b", ACYCLIC_EDGES, 1);
  assert.deepEqual([...n1.directPrereqs].sort(), ["a"]);
  assert.deepEqual([...n1.directPostreqs].sort(), ["d"]);
  assert.deepEqual([...n1.coreqs].sort(), ["c"]);
  assert.deepEqual([...n1.includedNodes].sort(), ["a", "b", "c", "d"]);

  const nAnc = extractNeighborhood("d", ACYCLIC_EDGES, 1);
  assert.equal(nAnc.ancestors.has("b"), true);
  assert.equal(nAnc.ancestors.has("a"), false);

  const nAll = extractNeighborhood("d", ACYCLIC_EDGES, "all");
  assert.equal(nAll.ancestors.has("a"), true);
  assert.equal(nAll.ancestors.has("b"), true);
});

test("filterDagSubgraph toggles coreqs and preserves edge archetype links", () => {
  const noCoreq = filterDagSubgraph(
    { nodes: ACYCLIC_NODES, edges: ACYCLIC_EDGES },
    {
      level: "archetype",
      domainFilter: "all",
      stageFilter: "all",
      statusFilter: "all",
      searchQuery: "",
      withArchetypesOnly: false,
      showCoreqs: false,
      focusNodeId: null,
      hopDepth: 2,
    },
  );
  assert.equal(noCoreq.edges.some((e) => e.kind === "coreq"), false);

  const best = pickDefaultSelectedEdge(ACYCLIC_EDGES);
  assert.ok(best);
  assert.equal(getEdgeArchetypeLinks(best).length, 1);
});
