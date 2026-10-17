"use client";

import { useState } from "react";
import Link from "next/link";
import { EvidenceExcerpt } from "@/components/decision/evidence-excerpt";
import { dismissAlert, EngineApiError } from "@/lib/api/engine";
import type { components } from "@/lib/api/schema";

type ReviewAlert = components["schemas"]["ReviewAlert"];

const SEVERITY_STYLE: Record<ReviewAlert["severity"], string> = {
  low: "bg-slate-100 text-slate-600",
  medium: "bg-amber-100 text-amber-800",
  high: "bg-red-100 text-red-800",
};

const CERTAINTY_LABEL: Record<ReviewAlert["certainty"], string> = {
  verified_change: "Confirmed change",
  possible_change: "Possible change — please confirm",
  none: "No confirmed change",
};

export function ImpactReview({
  alert,
  onDismissed,
}: {
  alert: ReviewAlert;
  onDismissed: (alertId: string) => void;
}) {
  const [dismissing, setDismissing] = useState(false);
  const [showReasonInput, setShowReasonInput] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function handleDismiss() {
    if (!reason.trim()) return;
    setDismissing(true);
    setError(null);
    try {
      const idempotencyKey =
        typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `dismiss-${Date.now()}`;
      await dismissAlert(alert.id, reason.trim(), idempotencyKey);
      onDismissed(alert.id);
    } catch (err) {
      setError(err instanceof EngineApiError ? err.message : "Couldn't dismiss this review.");
      setDismissing(false);
    }
  }

  return (
    <article className="rounded-lg border border-amber-300 bg-white p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          href={`/decisions/${alert.decision_id}`}
          className="text-sm font-semibold text-slate-900 hover:underline"
        >
          {alert.decision_title}
        </Link>
        <div className="flex items-center gap-2">
          <span className="rounded-sm bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
            {CERTAINTY_LABEL[alert.certainty]}
          </span>
          <span
            className={`rounded-sm px-2 py-0.5 text-xs font-medium ${SEVERITY_STYLE[alert.severity]}`}
          >
            {alert.severity} severity
          </span>
        </div>
      </div>

      <p className="mt-3 text-sm text-slate-700">{alert.reason}</p>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2">
          <p className="text-xs font-medium text-slate-500">Before</p>
          <div className="mt-1">
            <EvidenceExcerpt quote={alert.original_evidence.excerpt} />
          </div>
        </div>
        <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2">
          <p className="text-xs font-medium text-amber-700">After</p>
          <div className="mt-1">
            <EvidenceExcerpt quote={alert.new_evidence.excerpt} />
          </div>
        </div>
      </div>

      {alert.impacted.length > 0 ? (
        <div className="mt-3">
          <p className="text-xs font-medium text-slate-500">May affect</p>
          <ul className="mt-1 flex flex-wrap gap-2">
            {alert.impacted.map((node) => (
              <li
                key={node.id}
                className="rounded-sm bg-violet-50 px-2 py-0.5 text-xs text-violet-700"
              >
                {node.label}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {error ? (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {error}
        </p>
      ) : null}

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Link
          href={`/decisions/${alert.decision_id}`}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        >
          Review decision
        </Link>
        {showReasonInput ? (
          <div className="flex flex-1 flex-wrap items-center gap-2">
            <label htmlFor={`dismiss-reason-${alert.id}`} className="sr-only">
              Reason for dismissing
            </label>
            <input
              id={`dismiss-reason-${alert.id}`}
              type="text"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder="Why doesn't this affect your plan?"
              className="min-w-48 flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
            />
            <button
              type="button"
              onClick={handleDismiss}
              disabled={dismissing || !reason.trim()}
              className="rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
            >
              {dismissing ? "Dismissing…" : "Confirm dismiss"}
            </button>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setShowReasonInput(true)}
            className="rounded-md px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          >
            Dismiss
          </button>
        )}
      </div>
    </article>
  );
}
