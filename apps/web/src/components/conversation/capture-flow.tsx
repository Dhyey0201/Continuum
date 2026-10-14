"use client";

import { useState } from "react";
import Link from "next/link";
import { DecisionDraft } from "@/components/decision/decision-draft";
import { confirmDecision, demoSourceLabel, EngineApiError, extractDecision } from "@/lib/api/engine";
import type { components } from "@/lib/api/schema";

type DecisionProposal = components["schemas"]["DecisionProposal"];
type DecisionGraph = components["schemas"]["DecisionGraph"];

type Status = "idle" | "extracting" | "reviewing" | "confirming" | "confirmed";

function localTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch {
    return "UTC";
  }
}

export function CaptureFlow({ sampleScenarios }: { sampleScenarios: string[] }) {
  const [status, setStatus] = useState<Status>("idle");
  const [inputText, setInputText] = useState("");
  const [proposal, setProposal] = useState<DecisionProposal | null>(null);
  const [demoSource, setDemoSource] = useState<string | null>(null);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [savedGraph, setSavedGraph] = useState<DecisionGraph | null>(null);
  const [savedSource, setSavedSource] = useState<string | null>(null);

  async function draft(text: string) {
    if (!text.trim()) return;
    setStatus("extracting");
    setExtractError(null);
    try {
      const { body, demoSource: source } = await extractDecision(text, localTimezone());
      setProposal(body);
      setDemoSource(source);
      setStatus("reviewing");
    } catch (error) {
      setExtractError(
        error instanceof EngineApiError
          ? error.message
          : "Something went wrong; nothing was saved.",
      );
      setStatus("idle");
    }
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void draft(inputText);
  }

  function handleSampleClick(text: string) {
    setInputText(text);
    void draft(text);
  }

  function handleDiscard() {
    setProposal(null);
    setDemoSource(null);
    setConfirmError(null);
    setSavedGraph(null);
    setSavedSource(null);
    setInputText("");
    setStatus("idle");
  }

  function updateProposal(updater: (draft: DecisionProposal) => DecisionProposal) {
    setProposal((current) => (current ? updater(current) : current));
  }

  function handleTitleChange(title: string) {
    updateProposal((draft) => ({ ...draft, decision: { ...draft.decision, title } }));
  }

  function handleAssumptionClaimChange(ref: string, claim: string) {
    updateProposal((draft) => ({
      ...draft,
      assumptions: (draft.assumptions ?? []).map((assumption) =>
        assumption.ref === ref ? { ...assumption, claim } : assumption,
      ),
    }));
  }

  function handleCommitmentActionChange(ref: string, action: string) {
    updateProposal((draft) => ({
      ...draft,
      commitments: (draft.commitments ?? []).map((commitment) =>
        commitment.ref === ref ? { ...commitment, action } : commitment,
      ),
    }));
  }

  async function handleConfirm() {
    if (!proposal) return;
    setStatus("confirming");
    setConfirmError(null);
    try {
      const idempotencyKey =
        typeof crypto.randomUUID === "function" ? crypto.randomUUID() : `confirm-${Date.now()}`;
      const { body, demoSource: source } = await confirmDecision(proposal, idempotencyKey);
      setSavedGraph(body);
      setSavedSource(source);
      setStatus("confirmed");
    } catch (error) {
      setConfirmError(
        error instanceof EngineApiError
          ? error.message
          : "Couldn't save this decision; nothing changed.",
      );
      setStatus("reviewing");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <section
        aria-labelledby="capture-heading"
        className="rounded-lg border border-slate-200 bg-white p-6"
      >
        <h2 id="capture-heading" className="text-sm font-semibold text-slate-900">
          Describe a decision
        </h2>
        <form onSubmit={handleSubmit} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <label htmlFor="decision-text" className="sr-only">
            Describe a decision
          </label>
          <input
            id="decision-text"
            name="decision-text"
            type="text"
            value={inputText}
            onChange={(event) => setInputText(event.target.value)}
            placeholder="e.g. I'm visiting my parents Saturday, since my presentation is Friday…"
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          />
          <button
            type="submit"
            disabled={status === "extracting" || !inputText.trim()}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
          >
            {status === "extracting" ? "Drafting…" : "Draft decision"}
          </button>
        </form>
        <p className="mt-2 text-xs text-slate-500">
          Voice input is an optional convenience where your browser supports it. Typing always
          works.
        </p>
        {extractError ? (
          <p role="alert" className="mt-3 text-sm text-red-700">
            {extractError}
          </p>
        ) : null}
      </section>

      {status === "reviewing" && proposal ? (
        <DecisionDraft
          proposal={proposal}
          demoSource={demoSource}
          onTitleChange={handleTitleChange}
          onAssumptionClaimChange={handleAssumptionClaimChange}
          onCommitmentActionChange={handleCommitmentActionChange}
          onConfirm={handleConfirm}
          onDiscard={handleDiscard}
          confirming={false}
          confirmError={confirmError}
        />
      ) : null}

      {status === "confirming" && proposal ? (
        <DecisionDraft
          proposal={proposal}
          demoSource={demoSource}
          onTitleChange={handleTitleChange}
          onAssumptionClaimChange={handleAssumptionClaimChange}
          onCommitmentActionChange={handleCommitmentActionChange}
          onConfirm={handleConfirm}
          onDiscard={handleDiscard}
          confirming={true}
        />
      ) : null}

      {status === "confirmed" && savedGraph ? (
        <section
          role="status"
          className="rounded-lg border border-teal-300 bg-teal-50 p-6"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-semibold text-teal-900">Decision saved.</p>
            {demoSourceLabel(savedSource) ? (
              <span className="rounded-sm bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                {demoSourceLabel(savedSource)}
              </span>
            ) : null}
          </div>
          <p className="mt-1 text-sm text-teal-800">
            &ldquo;{savedGraph.decision.title}&rdquo; — version {savedGraph.decision.current_version},
            status {savedGraph.decision.status}.
          </p>
          <p className="mt-2 text-xs text-teal-700">
            {savedSource
              ? "Not stored anywhere — refresh and it's gone. The decision library and graph " +
                "pages will show it for real once the engine persists this path."
              : "Saved by the engine. View it in your decision library or the dependency graph."}
          </p>
          <div className="mt-4 flex items-center gap-3">
            {!savedSource ? (
              <Link
                href={`/decisions/${savedGraph.decision.id}`}
                className="rounded-md bg-teal-900 px-4 py-2 text-sm font-medium text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
              >
                View decision
              </Link>
            ) : null}
            <button
              type="button"
              onClick={handleDiscard}
              className={
                savedSource
                  ? "rounded-md bg-teal-900 px-4 py-2 text-sm font-medium text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
                  : "rounded-md px-4 py-2 text-sm font-medium text-teal-900 hover:bg-teal-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
              }
            >
              Capture another decision
            </button>
          </div>
        </section>
      ) : null}

      <section aria-labelledby="scenarios-heading">
        <h2 id="scenarios-heading" className="text-sm font-semibold text-slate-900">
          Try a sample scenario
        </h2>
        <ul className="mt-4 grid gap-3 sm:grid-cols-3">
          {sampleScenarios.map((scenario) => (
            <li key={scenario}>
              <button
                type="button"
                onClick={() => handleSampleClick(scenario)}
                className="h-full w-full rounded-lg border border-slate-200 bg-white p-4 text-left text-sm text-slate-700 hover:border-teal-400 hover:bg-teal-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
              >
                {scenario}
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
