import { AssumptionList } from "@/components/decision/assumption-list";
import { EvidenceExcerpt } from "@/components/decision/evidence-excerpt";
import { demoSourceLabel } from "@/lib/api/engine";
import type { components } from "@/lib/api/schema";

type DecisionProposal = components["schemas"]["DecisionProposal"];

const CONFIDENCE_LABEL: Record<DecisionProposal["confidence"], string> = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
};

export function DecisionDraft({
  proposal,
  demoSource,
  onTitleChange,
  onAssumptionClaimChange,
  onCommitmentActionChange,
  onConfirm,
  onDiscard,
  confirming,
  confirmError,
}: {
  proposal: DecisionProposal;
  demoSource: string | null;
  onTitleChange: (title: string) => void;
  onAssumptionClaimChange: (ref: string, claim: string) => void;
  onCommitmentActionChange: (ref: string, action: string) => void;
  onConfirm: () => void;
  onDiscard: () => void;
  confirming: boolean;
  confirmError?: string | null;
}) {
  const statedReasons = proposal.stated_reasons ?? [];
  const assumptions = proposal.assumptions ?? [];
  const commitments = proposal.commitments ?? [];
  const questions = proposal.questions ?? [];
  const warnings = proposal.warnings ?? [];
  const sourceLabel = demoSourceLabel(demoSource);

  return (
    <section
      aria-labelledby="draft-heading"
      className="rounded-lg border border-teal-200 bg-white p-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="draft-heading" className="text-sm font-semibold text-slate-900">
          Review the draft
        </h2>
        <div className="flex items-center gap-2">
          {sourceLabel ? (
            <span
              title="This didn't come straight from the engine's live extraction."
              className="rounded-sm bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800"
            >
              {sourceLabel}
            </span>
          ) : null}
          <span className="rounded-sm bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
            {CONFIDENCE_LABEL[proposal.confidence]}
          </span>
        </div>
      </div>

      <p className="mt-2 text-sm text-slate-600">
        Nothing is saved yet. Edit anything that&rsquo;s wrong, then confirm.
      </p>

      <div className="mt-5 flex flex-col gap-5">
        <div>
          <label htmlFor="draft-title" className="text-xs font-medium text-slate-500">
            Decision
          </label>
          <input
            id="draft-title"
            type="text"
            value={proposal.decision.title}
            onChange={(event) => onTitleChange(event.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 bg-teal-50 px-3 py-2 text-sm font-medium text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-teal-600"
          />
          {proposal.decision.evidence_span ? (
            <div className="mt-1.5">
              <EvidenceExcerpt quote={proposal.decision.evidence_span.text} />
            </div>
          ) : null}
        </div>

        {statedReasons.length > 0 ? (
          <div>
            <p className="text-xs font-medium text-slate-500">Stated reason</p>
            <ul className="mt-1.5 flex flex-col gap-1.5">
              {statedReasons.map((reason) => (
                <li key={reason.text} className="text-sm text-slate-700">
                  {reason.text}
                  <EvidenceExcerpt quote={reason.evidence_span.text} />
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <div>
          <p className="text-xs font-medium text-slate-500">Assumptions</p>
          <div className="mt-1.5">
            <AssumptionList assumptions={assumptions} onClaimChange={onAssumptionClaimChange} />
          </div>
        </div>

        <div>
          <p className="text-xs font-medium text-slate-500">Commitments</p>
          {commitments.length === 0 ? (
            <p className="mt-1.5 text-sm text-slate-500">No commitments were stated.</p>
          ) : (
            <ul className="mt-1.5 flex flex-col gap-3">
              {commitments.map((commitment) => (
                <li
                  key={commitment.ref}
                  className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3"
                >
                  <label htmlFor={`commitment-${commitment.ref}`} className="sr-only">
                    Commitment
                  </label>
                  <input
                    id={`commitment-${commitment.ref}`}
                    type="text"
                    value={commitment.action}
                    onChange={(event) =>
                      onCommitmentActionChange(commitment.ref, event.target.value)
                    }
                    className="w-full rounded-md border border-transparent bg-white px-2 py-1 text-sm text-slate-900 focus-visible:border-amber-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-amber-500"
                  />
                  {commitment.evidence_span ? (
                    <div className="mt-2">
                      <EvidenceExcerpt quote={commitment.evidence_span.text} />
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </div>

        {questions.length > 0 ? (
          <div
            role="status"
            className="rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          >
            <p className="font-medium">Continuum isn&rsquo;t sure about:</p>
            <ul className="mt-1 list-inside list-disc">
              {questions.map((question) => (
                <li key={question}>{question}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {warnings.length > 0 ? (
          <div
            role="status"
            className="rounded-md border border-slate-300 bg-slate-50 px-4 py-3 text-sm text-slate-700"
          >
            {warnings.map((warning) => (
              <p key={warning}>{warning}</p>
            ))}
          </div>
        ) : null}

        {confirmError ? (
          <p role="alert" className="text-sm text-red-700">
            {confirmError}
          </p>
        ) : null}

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onConfirm}
            disabled={confirming}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          >
            {confirming ? "Saving…" : "Save decision"}
          </button>
          <button
            type="button"
            onClick={onDiscard}
            disabled={confirming}
            className="rounded-md px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          >
            Discard
          </button>
        </div>
      </div>
    </section>
  );
}
