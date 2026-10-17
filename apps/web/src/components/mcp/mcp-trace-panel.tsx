"use client";

import { useState } from "react";
import { callListPendingReviewsViaMcp, callProposeDecisionViaMcp } from "@/lib/mcp/browser-client";
import type { McpTrace } from "@/lib/mcp/client";

const DEFAULT_TEXT =
  "I'm visiting my parents Saturday, since my presentation is Friday. Remind me to book a train Friday evening.";

function localTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch {
    return "UTC";
  }
}

export function McpTracePanel() {
  const [text, setText] = useState(DEFAULT_TEXT);
  const [traces, setTraces] = useState<McpTrace[]>([]);
  const [pending, setPending] = useState<string | null>(null);

  async function run(label: string, call: () => Promise<McpTrace>) {
    setPending(label);
    try {
      const trace = await call();
      setTraces((current) => [trace, ...current].slice(0, 5));
    } finally {
      setPending(null);
    }
  }

  return (
    <section
      aria-labelledby="mcp-trace-heading"
      className="rounded-lg border border-slate-200 bg-white p-6"
    >
      <h2 id="mcp-trace-heading" className="text-sm font-semibold text-slate-900">
        See it work through the real MCP server
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        This calls <code>services/engine</code>&rsquo;s actual Streamable HTTP MCP endpoint —
        the same one an MCP Inspector or an Alexa+-style host would call — independently of the
        REST capture flow above. See <code>docs/MCP_COMPATIBILITY.md</code>.
      </p>

      <div className="mt-4 flex flex-col gap-3 sm:flex-row">
        <label htmlFor="mcp-trace-text" className="sr-only">
          Text to send to continuum.propose_decision
        </label>
        <input
          id="mcp-trace-text"
          type="text"
          value={text}
          onChange={(event) => setText(event.target.value)}
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        />
        <button
          type="button"
          disabled={pending !== null || !text.trim()}
          onClick={() =>
            run("propose_decision", () => callProposeDecisionViaMcp(text, localTimezone()))
          }
          className="shrink-0 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        >
          {pending === "propose_decision" ? "Calling…" : "Call continuum.propose_decision"}
        </button>
        <button
          type="button"
          disabled={pending !== null}
          onClick={() => run("list_pending_reviews", callListPendingReviewsViaMcp)}
          className="shrink-0 rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600"
        >
          {pending === "list_pending_reviews" ? "Calling…" : "Call continuum.list_pending_reviews"}
        </button>
      </div>

      {traces.length > 0 ? (
        <ul className="mt-4 flex flex-col gap-2">
          {traces.map((trace, index) => (
            <li
              key={`${trace.tool}-${trace.startedAt}-${index}`}
              className="rounded-md border border-slate-200 bg-slate-50 px-4 py-3"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs text-slate-700">{trace.tool}</span>
                <span
                  className={`rounded-sm px-2 py-0.5 text-xs font-medium ${
                    trace.status === "ok"
                      ? "bg-teal-100 text-teal-800"
                      : "bg-red-100 text-red-800"
                  }`}
                >
                  {trace.status === "ok" ? "Success" : "Error"}
                </span>
                <span className="text-xs text-slate-500">{trace.latencyMs}ms</span>
                {trace.protocolVersion ? (
                  <span className="text-xs text-slate-400">MCP {trace.protocolVersion}</span>
                ) : null}
              </div>
              {trace.error ? (
                <p role="alert" className="mt-2 text-sm text-red-700">
                  {trace.error}
                </p>
              ) : (
                <details className="mt-2">
                  <summary className="cursor-pointer text-xs text-slate-500">
                    View raw tool output
                  </summary>
                  <pre className="mt-1 max-h-48 overflow-auto rounded bg-white p-2 text-xs text-slate-700">
                    {JSON.stringify(trace.output, null, 2)}
                  </pre>
                </details>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
