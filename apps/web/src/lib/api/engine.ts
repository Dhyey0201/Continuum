import type { components } from "@/lib/api/schema";

type ExtractRequest = components["schemas"]["ExtractRequest"];
type DecisionProposal = components["schemas"]["DecisionProposal"];
type ConfirmDecisionRequest = components["schemas"]["ConfirmDecisionRequest"];
type DecisionGraph = components["schemas"]["DecisionGraph"];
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

/** Non-null when the response came from a packages/contracts fixture, not the real engine. */
function readDemoSource(response: Response): string | null {
  return response.headers.get(DEMO_SOURCE_HEADER);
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
