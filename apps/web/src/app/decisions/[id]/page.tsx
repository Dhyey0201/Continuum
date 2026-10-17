import Link from "next/link";
import { notFound } from "next/navigation";
import { EvidenceExcerpt } from "@/components/decision/evidence-excerpt";
import { DecisionTimeline } from "@/components/decision/timeline";
import { RevisionPanel } from "@/components/decision/revision-panel";
import { ErrorState } from "@/components/ui/error-state";
import { callEngine, unwrapEngineOutcome } from "@/lib/api/engine-proxy";
import type { components } from "@/lib/api/schema";

type DecisionGraph = components["schemas"]["DecisionGraph"];
type Assumption = components["schemas"]["Assumption"];
type Commitment = components["schemas"]["Commitment"];
type Timeline = components["schemas"]["Timeline"];

const DECISION_STATUS_STYLE: Record<DecisionGraph["decision"]["status"], string> = {
  active: "bg-slate-100 text-slate-700",
  needs_review: "bg-amber-100 text-amber-800",
  revised: "bg-teal-100 text-teal-800",
  archived: "bg-slate-100 text-slate-400",
};

const ASSUMPTION_STATE_STYLE: Record<Assumption["state"], string> = {
  active: "bg-slate-100 text-slate-700",
  challenged: "bg-amber-100 text-amber-800",
  invalidated: "bg-red-100 text-red-800",
  restored: "bg-teal-100 text-teal-800",
  unknown: "bg-slate-100 text-slate-500",
};

const COMMITMENT_STATUS_STYLE: Record<Commitment["status"], string> = {
  pending: "bg-slate-100 text-slate-700",
  done: "bg-teal-100 text-teal-800",
  cancelled: "bg-slate-100 text-slate-400",
};

export default async function DecisionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const outcome = await callEngine(`/api/v1/decisions/${encodeURIComponent(id)}`, {
    method: "GET",
  });
  const { data: graph, error } = unwrapEngineOutcome<DecisionGraph>(outcome);

  if (outcome.kind === "error" && outcome.status === 404) notFound();
  if (error) return <ErrorState title={error.title} body={error.body} />;

  const timelineOutcome = await callEngine(`/api/v1/decisions/${encodeURIComponent(id)}/timeline`, {
    method: "GET",
  });
  const { data: timeline } = unwrapEngineOutcome<Timeline>(timelineOutcome);

  const evidenceById = new Map(graph.evidence.map((item) => [item.id, item]));

  return (
    <div className="flex flex-col gap-8">
      <div>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            {graph.decision.title}
          </h1>
          <span
            className={`rounded-sm px-2 py-0.5 text-xs font-medium ${DECISION_STATUS_STYLE[graph.decision.status]}`}
          >
            {graph.decision.status.replace("_", " ")}
          </span>
        </div>
        {graph.decision.intention ? (
          <p className="mt-2 text-sm text-slate-600">{graph.decision.intention}</p>
        ) : null}
        <p className="mt-1 text-xs text-slate-500">
          Version {graph.decision.current_version}
          {graph.decision.effective_date ? ` · effective ${graph.decision.effective_date}` : ""}
        </p>
        <Link
          href={`/graph?decision_id=${graph.decision.id}`}
          className="mt-3 inline-block text-sm font-medium text-teal-700 hover:underline"
        >
          View in the dependency graph →
        </Link>

        {graph.open_alert_ids.length > 0 ? (
          <div role="status" className="mt-4 rounded-md border border-amber-300 bg-amber-50 px-4 py-3">
            <p className="text-sm font-medium text-amber-900">
              {graph.open_alert_ids.length} open review
              {graph.open_alert_ids.length === 1 ? "" : "s"} — your plan may need a second look.
            </p>
            <Link href="/reviews" className="mt-1 inline-block text-sm text-amber-800 hover:underline">
              See the evidence that changed →
            </Link>
          </div>
        ) : null}

        <div className="mt-4">
          <RevisionPanel
            decision={graph.decision}
            assumptions={graph.assumptions}
            commitments={graph.commitments}
          />
        </div>
      </div>

      <section aria-labelledby="assumptions-heading">
        <h2 id="assumptions-heading" className="text-sm font-semibold text-slate-900">
          Assumptions
        </h2>
        {graph.assumptions.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">No assumptions were stated.</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-3">
            {graph.assumptions.map((assumption) => (
              <li
                key={assumption.id}
                className="rounded-md border border-violet-200 bg-violet-50 px-4 py-3"
              >
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm text-slate-900">{assumption.claim}</p>
                  <span
                    className={`shrink-0 rounded-sm px-2 py-0.5 text-xs font-medium ${ASSUMPTION_STATE_STYLE[assumption.state]}`}
                  >
                    {assumption.state}
                  </span>
                </div>
                {assumption.evidence_ids.map((evidenceId) => {
                  const evidence = evidenceById.get(evidenceId);
                  if (!evidence) return null;
                  return (
                    <div key={evidenceId} className="mt-2">
                      <EvidenceExcerpt quote={evidence.excerpt} />
                    </div>
                  );
                })}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="commitments-heading">
        <h2 id="commitments-heading" className="text-sm font-semibold text-slate-900">
          Commitments
        </h2>
        {graph.commitments.length === 0 ? (
          <p className="mt-2 text-sm text-slate-500">No commitments were stated.</p>
        ) : (
          <ul className="mt-3 flex flex-col gap-3">
            {graph.commitments.map((commitment) => (
              <li
                key={commitment.id}
                className="flex items-center justify-between gap-3 rounded-md border border-amber-200 bg-amber-50 px-4 py-3"
              >
                <div>
                  <p className="text-sm text-slate-900">{commitment.action}</p>
                  {commitment.due_at ? (
                    <p className="mt-1 text-xs text-slate-500">
                      Due {new Date(commitment.due_at).toLocaleString()}
                    </p>
                  ) : null}
                </div>
                <span
                  className={`shrink-0 rounded-sm px-2 py-0.5 text-xs font-medium ${COMMITMENT_STATUS_STYLE[commitment.status]}`}
                >
                  {commitment.status}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="evidence-heading">
        <h2 id="evidence-heading" className="text-sm font-semibold text-slate-900">
          Provenance
        </h2>
        <ul className="mt-3 flex flex-col gap-2">
          {graph.evidence.map((evidence) => (
            <li key={evidence.id} className="rounded-md border border-slate-200 bg-white px-4 py-3">
              <EvidenceExcerpt quote={evidence.excerpt} />
              <p className="mt-1 text-xs text-slate-500">
                {evidence.trust_tier.replace("_", " ")} ·{" "}
                {new Date(evidence.captured_at).toLocaleString()}
              </p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="timeline-heading">
        <h2 id="timeline-heading" className="text-sm font-semibold text-slate-900">
          Why this decision looks the way it does
        </h2>
        <div className="mt-3">
          {timeline ? (
            <DecisionTimeline timeline={timeline} />
          ) : (
            <p className="text-sm text-slate-500">Couldn&rsquo;t load the history right now.</p>
          )}
        </div>
      </section>
    </div>
  );
}
