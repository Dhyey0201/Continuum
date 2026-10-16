import { RevisionDiff } from "@/components/decision/revision-diff";
import type { components } from "@/lib/api/schema";

type Timeline = components["schemas"]["Timeline"];
type TimelineEntry = components["schemas"]["TimelineEntry"];

const KIND_LABEL: Record<TimelineEntry["kind"], string> = {
  decision_created: "Created",
  evidence_added: "New evidence",
  assumption_state_changed: "Assumption changed",
  alert_opened: "Review opened",
  alert_dismissed: "Review dismissed",
  alert_resolved: "Review resolved",
  decision_revised: "Revised",
  decision_archived: "Archived",
};

const KIND_STYLE: Record<TimelineEntry["kind"], string> = {
  decision_created: "bg-teal-100 text-teal-800",
  evidence_added: "bg-slate-100 text-slate-600",
  assumption_state_changed: "bg-violet-100 text-violet-800",
  alert_opened: "bg-amber-100 text-amber-800",
  alert_dismissed: "bg-slate-100 text-slate-500",
  alert_resolved: "bg-teal-100 text-teal-800",
  decision_revised: "bg-teal-100 text-teal-800",
  decision_archived: "bg-slate-100 text-slate-400",
};

export function DecisionTimeline({ timeline }: { timeline: Timeline }) {
  if (timeline.entries.length === 0) {
    return <p className="text-sm text-slate-500">No history yet.</p>;
  }

  return (
    <ol className="flex flex-col gap-4">
      {timeline.entries.map((entry, index) => (
        <li key={`${entry.kind}-${entry.at}-${index}`} className="flex gap-3">
          <div className="flex flex-col items-center">
            <span
              aria-hidden
              className="mt-1 h-2 w-2 shrink-0 rounded-full bg-slate-400"
            />
            {index < timeline.entries.length - 1 ? (
              <span aria-hidden className="mt-1 w-px flex-1 bg-slate-200" />
            ) : null}
          </div>
          <div className="pb-2">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-sm px-2 py-0.5 text-xs font-medium ${KIND_STYLE[entry.kind]}`}
              >
                {KIND_LABEL[entry.kind]}
              </span>
              <span className="text-xs text-slate-400">
                v{entry.version} · {new Date(entry.at).toLocaleString()}
              </span>
            </div>
            <p className="mt-1 text-sm text-slate-700">{entry.summary}</p>
            {entry.revision ? (
              <div className="mt-2">
                <RevisionDiff diff={entry.revision.diff} />
              </div>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  );
}
