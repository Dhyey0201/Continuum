"use client";

import { useMemo, useState } from "react";
import { Background, Controls, ReactFlow, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { components } from "@/lib/api/schema";

type Graph = components["schemas"]["Graph"];
type GraphNode = components["schemas"]["GraphNode"];

const KIND_COLOR: Record<GraphNode["kind"], string> = {
  decision: "#0d9488", // teal-600
  assumption: "#7c3aed", // violet-600
  commitment: "#f59e0b", // amber-500
  evidence: "#94a3b8", // slate-400
};

const KIND_TEXT_COLOR: Record<GraphNode["kind"], string> = {
  decision: "#f0fdfa",
  assumption: "#f5f3ff",
  commitment: "#111827",
  evidence: "#111827",
};

// No coordinates come from the engine; lay nodes out in fixed columns by kind. Keeping this
// static (no auto-layout library, no animation) is deliberate — see master spec §12.2 ("Day 3
// lag: show read-only graph first; use simple graph layout, no animation").
const COLUMN: Record<GraphNode["kind"], number> = {
  commitment: 0,
  decision: 1,
  assumption: 2,
  evidence: 3,
};

const COLUMN_WIDTH = 260;
const ROW_HEIGHT = 110;

function toFlowNodes(nodes: GraphNode[]): Node[] {
  const columnCounts: Record<number, number> = {};
  return nodes.map((node) => {
    const column = COLUMN[node.kind];
    const row = columnCounts[column] ?? 0;
    columnCounts[column] = row + 1;
    return {
      id: node.id,
      position: { x: column * COLUMN_WIDTH, y: row * ROW_HEIGHT },
      data: { label: node.label },
      style: {
        background: KIND_COLOR[node.kind],
        color: KIND_TEXT_COLOR[node.kind],
        border: "none",
        borderRadius: 8,
        padding: "8px 12px",
        fontSize: 12,
        width: 220,
      },
    };
  });
}

function toFlowEdges(edges: Graph["edges"]): Edge[] {
  return edges.map((edge) => {
    const isEvidence = edge.relation === "EVIDENCED_BY";
    return {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      label: edge.relation,
      animated: false,
      style: isEvidence
        ? { stroke: "#cbd5e1", strokeDasharray: "4 4" }
        : { stroke: "#334155" },
      labelStyle: { fontSize: 10, fill: "#64748b" },
      markerEnd: isEvidence ? undefined : { type: "arrowclosed" as const, color: "#334155" },
    };
  });
}

/** Plain-text edge list: the keyboard/screen-reader alternative to the canvas (master spec §8.3). */
function EdgeList({ graph }: { graph: Graph }) {
  const nodesById = new Map(graph.nodes.map((node) => [node.id, node]));
  return (
    <ul className="flex flex-col gap-1 text-sm text-slate-700">
      {graph.edges.map((edge) => {
        const source = nodesById.get(edge.source);
        const target = nodesById.get(edge.target);
        if (!source || !target) return null;
        return (
          <li key={edge.id}>
            <span className="font-medium">{source.label}</span>{" "}
            <span className="text-slate-500">{edge.relation.replace(/_/g, " ").toLowerCase()}</span>{" "}
            <span className="font-medium">{target.label}</span>
          </li>
        );
      })}
    </ul>
  );
}

export function DependencyGraph({ graph }: { graph: Graph }) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const flowNodes = useMemo(() => toFlowNodes(graph.nodes), [graph.nodes]);
  const flowEdges = useMemo(() => toFlowEdges(graph.edges), [graph.edges]);
  const selected = graph.nodes.find((node) => node.id === selectedId) ?? null;

  return (
    <div className="flex flex-col gap-4">
      <div
        style={{ height: 420 }}
        className="rounded-lg border border-slate-200 bg-white"
        role="img"
        aria-label="Decision dependency graph. A text list of the same edges follows below."
      >
        <ReactFlow
          nodes={flowNodes}
          edges={flowEdges}
          onNodeClick={(_, node) => setSelectedId(node.id)}
          onPaneClick={() => setSelectedId(null)}
          fitView
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable
          proOptions={{ hideAttribution: true }}
        >
          <Background />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      {selected ? (
        <div className="rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm">
          <p className="font-medium text-slate-900">{selected.label}</p>
          <p className="mt-1 text-slate-600">
            {selected.kind} · {selected.state}
          </p>
          <button
            type="button"
            onClick={() => setSelectedId(null)}
            className="mt-2 text-xs font-medium text-teal-700 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          >
            Clear selection
          </button>
        </div>
      ) : null}

      <details className="rounded-md border border-slate-200 bg-white px-4 py-3">
        <summary className="cursor-pointer text-sm font-medium text-slate-900">
          View as a list (keyboard and screen-reader alternative)
        </summary>
        <div className="mt-3">
          <EdgeList graph={graph} />
        </div>
      </details>
    </div>
  );
}
