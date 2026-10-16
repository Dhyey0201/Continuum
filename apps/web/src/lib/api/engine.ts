import type { components } from "@/lib/api/schema";

type ExtractRequest = components["schemas"]["ExtractRequest"];
type DecisionProposal = components["schemas"]["DecisionProposal"];
type ConfirmDecisionRequest = components["schemas"]["ConfirmDecisionRequest"];
type DecisionGraph = components["schemas"]["DecisionGraph"];
type ReviewAlert = components["schemas"]["ReviewAlert"];
type DismissRequest = components["schemas"]["DismissRequest"];
type ReviseRequest = components["schemas"]["ReviseRequest"];
type ErrorEnvelope = components["schemas"]["ErrorEnvelope"];

const DEMO_SOURCE_HEADER = "X-Continuum-Demo-Source";

export class EngineApiError extends Error {
  code: string;
  status: number;

  constructor(status: number, envelope: ErrorEnvelope) {
    super(envelope.error.message);
    this.code = envelope.error.code;
    this.status = status;
  }
}

/** Non-null when the response didn't come from the real engine. See engine-proxy.ts. */
function readDemoSource(response: Response): string | null {
  return response.headers.get(DEMO_SOURCE_HEADER);
}

/** A short, honest label for the demoSource value, or null if this really came from the engine. */
export function demoSourceLabel(source: string | null): string | null {
  if (!source) return null;
  if (source.startsWith("fixture:")) return `Demo data · ${source.slice("fixture:".length)}`;
  if (source === "local:not-persisted") return "Not saved — the engine doesn't persist decisions yet";
  return `Demo data · ${source}`;
}

async function parseOrThrow<T>(response: Response): Promise<{ body: T; demoSource: string | null }> {
  const json = await response.json();
  if (!response.ok) throw new EngineApiError(response.status, json as ErrorEnvelope);
  return { body: json as T, demoSource: readDemoSource(response) };
}

export function extractDecision(text: string, timezone: string) {
  const payload: ExtractRequest = { text, timezone, source: "user_conversation" };
  return fetch("/api/v1/decisions/extract", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then((response) => parseOrThrow<DecisionProposal>(response));
}

export function confirmDecision(proposal: DecisionProposal, idempotencyKey: string) {
  const payload: ConfirmDecisionRequest = {
    proposal,
    explicit_confirmation: true,
    idempotency_key: idempotencyKey,
  };
  return fetch("/api/v1/decisions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then((response) => parseOrThrow<DecisionGraph>(response));
}

export function dismissAlert(alertId: string, reason: string, idempotencyKey: string) {
  const payload: DismissRequest = { reason, idempotency_key: idempotencyKey };
  return fetch(`/api/v1/alerts/${alertId}/dismiss`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then((response) => parseOrThrow<ReviewAlert>(response));
}

export function reviseDecision(decisionId: string, body: ReviseRequest) {
  return fetch(`/api/v1/decisions/${decisionId}/revise`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).then((response) => parseOrThrow<DecisionGraph>(response));
}
