import { EvidenceExcerpt } from "@/components/decision/evidence-excerpt";
import type { components } from "@/lib/api/schema";

type ProposedAssumption = components["schemas"]["ProposedAssumption"];

const IMPORTANCE_LABEL: Record<ProposedAssumption["importance"], string> = {
  low: "Low importance",
  medium: "Medium importance",
  high: "High importance",
};

export function AssumptionList({
  assumptions,
  onClaimChange,
}: {
  assumptions: ProposedAssumption[];
  onClaimChange: (ref: string, claim: string) => void;
}) {
  if (assumptions.length === 0) {
    return <p className="text-sm text-slate-500">No assumptions were stated.</p>;
  }

  return (
    <ul className="flex flex-col gap-3">
      {assumptions.map((assumption) => (
        <li
          key={assumption.ref}
          className="rounded-md border border-violet-200 bg-violet-50 px-4 py-3"
        >
          <div className="flex items-center justify-between gap-3">
            <label htmlFor={`assumption-${assumption.ref}`} className="sr-only">
              Assumption
            </label>
            <input
              id={`assumption-${assumption.ref}`}
              type="text"
              value={assumption.claim}
              onChange={(event) => onClaimChange(assumption.ref, event.target.value)}
              className="flex-1 rounded-md border border-transparent bg-white px-2 py-1 text-sm text-slate-900 focus-visible:border-violet-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-violet-500"
            />
            <span className="shrink-0 rounded-sm bg-violet-100 px-2 py-0.5 text-xs font-medium text-violet-700">
              {IMPORTANCE_LABEL[assumption.importance]}
            </span>
          </div>
          {assumption.evidence_span ? (
            <div className="mt-2">
              <EvidenceExcerpt quote={assumption.evidence_span.text} />
            </div>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
