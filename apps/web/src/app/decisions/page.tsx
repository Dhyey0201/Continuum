import Link from "next/link";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { callEngine, unwrapEngineOutcome } from "@/lib/api/engine-proxy";
import type { components } from "@/lib/api/schema";

type DecisionList = components["schemas"]["DecisionList"];
type DecisionSummary = components["schemas"]["DecisionSummary"];

const STATUS_STYLE: Record<DecisionSummary["status"], string> = {
  active: "bg-slate-100 text-slate-700",
  needs_review: "bg-amber-100 text-amber-800",
  revised: "bg-teal-100 text-teal-800",
  archived: "bg-slate-100 text-slate-400",
};

export default async function DecisionLibraryPage() {
  const outcome = await callEngine("/api/v1/decisions", { method: "GET" });
  const { data, error } = unwrapEngineOutcome<DecisionList>(outcome);

  if (error) {
    return (
      <div>
        <PageHeader
          title="Decision library"
          description="Every decision you've confirmed, sorted by upcoming due date."
        />
        <ErrorState title={error.title} body={error.body} />
      </div>
    );
  }

  const items = [...data.items].sort((a, b) => {
    if (!a.next_due_at) return 1;
    if (!b.next_due_at) return -1;
    return a.next_due_at.localeCompare(b.next_due_at);
  });

  return (
    <div>
      <PageHeader
        title="Decision library"
        description="Every decision you've confirmed, sorted by upcoming due date."
      />

      {items.length === 0 ? (
        <EmptyState
          title="No decisions yet."
          body="Capture your first decision from Home. Confirmed decisions, and anything that needs review, will appear here."
        />
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((decision) => (
            <li key={decision.id}>
              <Link
                href={`/decisions/${decision.id}`}
                className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 bg-white p-4 hover:border-teal-400 hover:bg-teal-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
              >
                <div>
                  <p className="text-sm font-medium text-slate-900">{decision.title}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {decision.next_due_at
                      ? `Due ${new Date(decision.next_due_at).toLocaleString()}`
                      : "No upcoming due date"}{" "}
                    · version {decision.current_version}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {decision.open_alert_count > 0 ? (
                    <span className="rounded-sm bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
                      {decision.open_alert_count} open review
                      {decision.open_alert_count === 1 ? "" : "s"}
                    </span>
                  ) : null}
                  <span
                    className={`rounded-sm px-2 py-0.5 text-xs font-medium ${STATUS_STYLE[decision.status]}`}
                  >
                    {decision.status.replace("_", " ")}
                  </span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
