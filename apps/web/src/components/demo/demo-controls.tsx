"use client";

import Link from "next/link";
import { useState } from "react";
import type { components } from "@/lib/api/schema";

type EventResult = components["schemas"]["EventResult"];
type ErrorEnvelope = components["schemas"]["ErrorEnvelope"];

const SCENARIOS = [
  {
    id: "family-trip",
    name: "Friday became Saturday",
    description:
      "Saved: visit parents Saturday because the presentation is Friday. Change: the presentation moves to Saturday, so the plan needs review.",
  },
  {
    id: "study-deadline",
    name: "Maybe rescheduled",
    description:
      "Saved: a study plan around a Writing Center appointment. Change: the appointment “may be rescheduled”, which is only a possible change.",
  },
  {
    id: "negative-unrelated-event",
    name: "Unrelated event",
    description:
      "Saved: the family trip. Change: a dentist appointment moves by an hour, which should raise no alert.",
  },
] as const;

type ScenarioId = (typeof SCENARIOS)[number]["id"];

type Outcome =
  | { kind: "reset" }
  | { kind: "change"; result: EventResult }
  | { kind: "error"; message: string };

const STATUS_LABEL: Record<EventResult["impact"]["status"], string> = {
  needs_review: "Needs review",
  possible_change: "Possible change",
  no_impact: "No impact",
};

function newRunId(): string {
  return crypto.randomUUID().replaceAll("-", "").slice(0, 12);
}

async function errorMessage(response: Response): Promise<string> {
  const body = (await response.json().catch(() => null)) as ErrorEnvelope | null;
  return body?.error?.message ?? `The engine returned ${response.status}.`;
}

export function DemoControls() {
  // One run id and event time per page load: sending the same change again is a replay.
  const [run, setRun] = useState(() => ({ id: newRunId(), eventTime: new Date().toISOString() }));
  const [pending, setPending] = useState<string | null>(null);
  const [outcomes, setOutcomes] = useState<Partial<Record<ScenarioId | "empty", Outcome>>>({});

  async function act(scenario: ScenarioId | "empty", action: "reset" | "change") {
    setPending(`${scenario}:${action}`);
    try {
      let outcome: Outcome;
      if (action === "reset") {
        const response = await fetch("/api/demo/reset", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ scenario }),
        });
        outcome = response.ok ? { kind: "reset" } : { kind: "error", message: await errorMessage(response) };
        // After a reset, the next change is a new event again.
        if (response.ok) setRun({ id: newRunId(), eventTime: new Date().toISOString() });
      } else {
        const response = await fetch("/api/demo/change", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ scenario, run_id: run.id, event_time: run.eventTime }),
        });
        outcome = response.ok
          ? { kind: "change", result: (await response.json()) as EventResult }
          : { kind: "error", message: await errorMessage(response) };
      }
      setOutcomes((current) => ({ ...current, [scenario]: outcome }));
    } catch {
      setOutcomes((current) => ({
        ...current,
        [scenario]: { kind: "error", message: "Couldn't reach the web server." },
      }));
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-slate-600">
        Each scenario&rsquo;s data comes from <code>packages/contracts/fixtures</code> and is labeled
        synthetic. <strong>Load scenario</strong> replaces the demo account&rsquo;s data with the
        saved decision. <strong>Send the change</strong> posts the scripted change event to the
        real engine. You can also skip the reset and send it after capturing the decision on Home.
        Sending it again is a replay, and the engine stores it once.
      </p>
      <section
        aria-labelledby="scenario-empty"
        className="flex flex-col gap-3 rounded-lg border border-slate-200 bg-white p-5 sm:flex-row sm:items-center sm:justify-between"
      >
        <div>
          <h2 id="scenario-empty" className="text-sm font-medium text-slate-900">
            Start empty
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Remove all demo data, then capture the first decision on Home.
          </p>
          <div aria-live="polite">
            {outcomes.empty?.kind === "reset" ? (
              <p className="mt-2 text-sm text-slate-700">Cleared. No decisions or reviews remain.</p>
            ) : null}
            {outcomes.empty?.kind === "error" ? (
              <p role="alert" className="mt-2 text-sm text-red-700">
                {outcomes.empty.message}
              </p>
            ) : null}
          </div>
        </div>
        <button
          type="button"
          disabled={pending !== null}
          onClick={() => act("empty", "reset")}
          className="shrink-0 rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        >
          {pending === "empty:reset" ? "Clearing…" : "Clear demo data"}
        </button>
      </section>
      {SCENARIOS.map((scenario) => {
        const outcome = outcomes[scenario.id];
        return (
          <section
            key={scenario.id}
            aria-labelledby={`scenario-${scenario.id}`}
            className="rounded-lg border border-slate-200 bg-white p-5"
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <h2 id={`scenario-${scenario.id}`} className="text-sm font-medium text-slate-900">
                  {scenario.name}
                </h2>
                <p className="mt-1 text-sm text-slate-600">{scenario.description}</p>
              </div>
              <div className="flex shrink-0 gap-2">
                <button
                  type="button"
                  disabled={pending !== null}
                  onClick={() => act(scenario.id, "reset")}
                  className="rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
                >
                  {pending === `${scenario.id}:reset` ? "Loading…" : "Load scenario"}
                </button>
                <button
                  type="button"
                  disabled={pending !== null}
                  onClick={() => act(scenario.id, "change")}
                  className="rounded-md bg-slate-900 px-3 py-2 text-sm font-medium text-white disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
                >
                  {pending === `${scenario.id}:change` ? "Sending…" : "Send the change"}
                </button>
              </div>
            </div>

            <div aria-live="polite">
              {outcome?.kind === "reset" ? (
                <p className="mt-3 text-sm text-slate-700">
                  Loaded. The saved decision is in the{" "}
                  <Link href="/decisions" className="font-medium text-teal-700 underline">
                    decision library
                  </Link>
                  .
                </p>
              ) : null}
              {outcome?.kind === "error" ? (
                <p role="alert" className="mt-3 text-sm text-red-700">
                  {outcome.message}
                </p>
              ) : null}
              {outcome?.kind === "change" ? (
                <div className="mt-3 rounded-md border border-slate-200 bg-slate-50 px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-sm bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-800">
                      {STATUS_LABEL[outcome.result.impact.status]}
                    </span>
                    {outcome.result.deduplicated ? (
                      <span className="rounded-sm bg-teal-100 px-2 py-0.5 text-xs font-medium text-teal-800">
                        Replay: already recorded, nothing new stored
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-2 text-sm text-slate-700">{outcome.result.impact.explanation}</p>
                  {outcome.result.impact.alert_ids.length > 0 ? (
                    <Link href="/reviews" className="mt-2 inline-block text-sm font-medium text-teal-700 underline">
                      Open the review
                    </Link>
                  ) : null}
                </div>
              ) : null}
            </div>
          </section>
        );
      })}
    </div>
  );
}
