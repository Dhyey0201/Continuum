import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";

const LEGEND = [
  { label: "Decision", swatchClassName: "bg-teal-600" },
  { label: "Assumption", swatchClassName: "bg-violet-600" },
  { label: "Commitment", swatchClassName: "bg-amber-500" },
  { label: "Evidence", swatchClassName: "bg-slate-400" },
];

export default function GraphPage() {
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

      <EmptyState
        title="The graph will appear here once you have at least one decision."
        body="Each node will be keyboard navigable, with a textual list of edges available as an alternative to the visual map."
      />
    </div>
  );
}
