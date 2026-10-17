"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { EngineApiError, reviseDecision } from "@/lib/api/engine";
import type { components } from "@/lib/api/schema";

type Decision = components["schemas"]["Decision"];
type Assumption = components["schemas"]["Assumption"];
type Commitment = components["schemas"]["Commitment"];
type AssumptionUpdate = components["schemas"]["AssumptionUpdate"];
type CommitmentUpdate = components["schemas"]["CommitmentUpdate"];

export function RevisionForm({
  decision,
  assumptions,
  commitments,
  onClose,
}: {
  decision: Decision;
  assumptions: Assumption[];
  commitments: Commitment[];
  onClose: () => void;
}) {
  const router = useRouter();
  const [title, setTitle] = useState(decision.title);
  const [effectiveDate, setEffectiveDate] = useState(decision.effective_date ?? "");
  const [assumptionState, setAssumptionState] = useState<
    Record<string, "invalidated" | "restored">
  >({});
  const [commitmentAction, setCommitmentAction] = useState<Record<string, string>>({});
  const [newCommitment, setNewCommitment] = useState("");
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleAssumption(assumption: Assumption) {
    const current = assumptionState[assumption.id] ?? assumption.state;
    const next = current === "invalidated" ? "restored" : "invalidated";
    setAssumptionState((state) => ({ ...state, [assumption.id]: next }));
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!reason.trim()) return;

    const assumption_updates: AssumptionUpdate[] = Object.entries(assumptionState)
      .filter(([id, state]) => state !== assumptions.find((a) => a.id === id)?.state)
      .map(([id, state]) => ({ id, state }));

    const commitment_updates: CommitmentUpdate[] = Object.entries(commitmentAction)
      .filter(([id, action]) => action.trim() && action !== commitments.find((c) => c.id === id)?.action)
      .map(([id, action]) => ({ id, action: action.trim() }));

    const patch: components["schemas"]["RevisionPatch"] = {
      ...(title !== decision.title ? { title } : {}),
      ...(effectiveDate !== (decision.effective_date ?? "") ? { effective_date: effectiveDate } : {}),
      ...(assumption_updates.length > 0 ? { assumption_updates } : {}),
      ...(commitment_updates.length > 0 ? { commitment_updates } : {}),
      ...(newCommitment.trim() ? { new_commitments: [{ action: newCommitment.trim() }] } : {}),
    };

    if (Object.keys(patch).length === 0) {
      setError("Change at least one field before saving.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const idempotencyKey =
        typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `revise-${Date.now()}`;
      await reviseDecision(decision.id, {
        expected_version: decision.current_version,
        patch,
        reason: reason.trim(),
        confirmation: true,
        idempotency_key: idempotencyKey,
      });
      onClose();
      router.refresh();
    } catch (err) {
      if (err instanceof EngineApiError && err.status === 409) {
        setError("Someone else already revised this decision. Refresh the page and try again.");
      } else {
        setError(err instanceof EngineApiError ? err.message : "Couldn't save this revision.");
      }
      setSubmitting(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="mt-4 flex flex-col gap-4 rounded-lg border border-teal-200 bg-teal-50 p-5"
    >
      <h3 className="text-sm font-semibold text-teal-900">Revise this decision</h3>

      <div>
        <label htmlFor="revise-title" className="text-xs font-medium text-slate-600">
          Title
        </label>
        <input
          id="revise-title"
          type="text"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        />
      </div>

      <div>
        <label htmlFor="revise-date" className="text-xs font-medium text-slate-600">
          Effective date
        </label>
        <input
          id="revise-date"
          type="date"
          value={effectiveDate}
          onChange={(event) => setEffectiveDate(event.target.value)}
          className="mt-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        />
      </div>

      {assumptions.length > 0 ? (
        <div>
          <p className="text-xs font-medium text-slate-600">Assumptions</p>
          <ul className="mt-1.5 flex flex-col gap-2">
            {assumptions.map((assumption) => {
              const state = assumptionState[assumption.id] ?? assumption.state;
              return (
                <li
                  key={assumption.id}
                  className="flex items-center justify-between gap-3 rounded-md bg-white px-3 py-2"
                >
                  <span className="text-sm text-slate-800">{assumption.claim}</span>
                  <button
                    type="button"
                    onClick={() => toggleAssumption(assumption)}
                    className="shrink-0 rounded-md border border-slate-300 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
                  >
                    {state === "invalidated" ? "Restore" : "Mark invalidated"}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}

      {commitments.length > 0 ? (
        <div>
          <p className="text-xs font-medium text-slate-600">Commitments</p>
          <ul className="mt-1.5 flex flex-col gap-2">
            {commitments.map((commitment) => (
              <li key={commitment.id}>
                <label htmlFor={`revise-commitment-${commitment.id}`} className="sr-only">
                  Commitment
                </label>
                <input
                  id={`revise-commitment-${commitment.id}`}
                  type="text"
                  value={commitmentAction[commitment.id] ?? commitment.action}
                  onChange={(event) =>
                    setCommitmentAction((state) => ({
                      ...state,
                      [commitment.id]: event.target.value,
                    }))
                  }
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
                />
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div>
        <label htmlFor="revise-new-commitment" className="text-xs font-medium text-slate-600">
          Add a commitment (optional)
        </label>
        <input
          id="revise-new-commitment"
          type="text"
          value={newCommitment}
          onChange={(event) => setNewCommitment(event.target.value)}
          placeholder="e.g. Call my parents about the new plan"
          className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        />
      </div>

      <div>
        <label htmlFor="revise-reason" className="text-xs font-medium text-slate-600">
          Why are you making this change?
        </label>
        <textarea
          id="revise-reason"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          required
          rows={2}
          placeholder="e.g. Move my trip to Sunday, and leave a note to call my parents."
          className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        />
      </div>

      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      ) : null}

      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={submitting || !reason.trim()}
          className="rounded-md bg-teal-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
        >
          {submitting ? "Saving…" : "Save revision"}
        </button>
        <button
          type="button"
          onClick={onClose}
          disabled={submitting}
          className="rounded-md px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
