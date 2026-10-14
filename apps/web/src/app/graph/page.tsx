import Link from "next/link";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { DependencyGraph } from "@/components/graph/dependency-graph";
import { callEngine, unwrapEngineOutcome } from "@/lib/api/engine-proxy";
import type { components } from "@/lib/api/schema";

type Graph = components["schemas"]["Graph"];

const LEGEND = [
  { label: "Decision", swatchClassName: "bg-teal-600" },
  { label: "Assumption", swatchClassName: "bg-violet-600" },
  { label: "Commitment", swatchClassName: "bg-amber-500" },
  { label: "Evidence", swatchClassName: "bg-slate-400" },
];

export default async function GraphPage({
  searchParams,
}: {
  searchParams: Promise<{ decision_id?: string }>;
}) {
  const { decision_id } = await searchParams;
  const path = decision_id
    ? `/api/v1/graph?decision_id=${encodeURIComponent(decision_id)}`
    : "/api/v1/graph";
  const outcome = await callEngine(path, { method: "GET" });
  const { data: graph, error } = unwrapEngineOutcome<Graph>(outcome);

  return (
    <div>
      <PageHeader
        title="Decision graph"
        description="How your decisions, assumptions, commitments and evidence depend on each other."
      />

      <ul className="mb-6 flex flex-wrap gap-4" aria-label="Legend">
        {LEGEND.map((item) => (
          <li key={item.label} className="flex items-center gap-2 text-sm text-slate-600">
            <span
              aria-hidden
              className={`inline-block h-2.5 w-2.5 rounded-full ${item.swatchClassName}`}
            />
            {item.label}
          </li>
        ))}
      </ul>

      {decision_id ? (
        <p className="mb-4 text-sm text-slate-600">
          Showing one decision.{" "}
          <Link href="/graph" className="text-teal-700 hover:underline">
            View the full graph
          </Link>
        </p>
      ) : null}

      {error ? (
        <ErrorState title={error.title} body={error.body} />
      ) : graph.nodes.length === 0 ? (
        <EmptyState
          title="The graph will appear here once you have at least one decision."
          body="Each node will be keyboard navigable, with a textual list of edges available as an alternative to the visual map."
        />
      ) : (
        <DependencyGraph graph={graph} />
      )}
    </div>
  );
}
