/**
 * Server-only helper for forwarding a request to `services/engine`.
 *
 * The bearer token (`DEMO_API_TOKEN`) is read from a server-side env var, never a
 * `NEXT_PUBLIC_*` one, so it's never shipped in the browser bundle (see master spec §6.3 and §9.2).
 */
import { NextResponse } from "next/server";
import { errorEnvelope } from "@/lib/api/route-errors";

export const DEMO_SOURCE_HEADER = "X-Continuum-Demo-Source";

export type EngineOutcome =
  | { kind: "ok"; status: number; body: unknown }
  | { kind: "not_implemented" }
  | { kind: "unreachable" }
  | { kind: "error"; status: number; body: unknown };

export async function callEngine(path: string, init: RequestInit): Promise<EngineOutcome> {
  const baseUrl = process.env.ENGINE_BASE_URL ?? "http://localhost:8000";
  const token = process.env.DEMO_API_TOKEN;

  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...init,
      headers: {
        ...init.headers,
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      cache: "no-store",
    });
  } catch {
    return { kind: "unreachable" };
  }

  const body = await response.json().catch(() => null);
  if (response.status === 501) return { kind: "not_implemented" };
  if (!response.ok) return { kind: "error", status: response.status, body };
  return { kind: "ok", status: response.status, body };
}

/** For Route Handlers that just pass the engine's response straight through, no fallback. */
export function forwardEngineOutcome(outcome: EngineOutcome) {
  if (outcome.kind === "ok") return NextResponse.json(outcome.body, { status: outcome.status });
  if (outcome.kind === "error") return NextResponse.json(outcome.body, { status: outcome.status });
  if (outcome.kind === "not_implemented") {
    return errorEnvelope(501, "not_implemented", "This endpoint is defined but not implemented yet.");
  }
  return errorEnvelope(503, "engine_unreachable", "Couldn't reach the engine.");
}

type ErrorBody = { error?: { message?: string } };

/** For Server Component pages: unwrap a GET outcome into data or a short, honest error message. */
export function unwrapEngineOutcome<T>(
  outcome: EngineOutcome,
): { data: T; error?: undefined } | { data?: undefined; error: { title: string; body: string } } {
  if (outcome.kind === "ok") return { data: outcome.body as T };
  if (outcome.kind === "error") {
    const message = (outcome.body as ErrorBody | null)?.error?.message;
    return { error: { title: "Couldn't load this.", body: message ?? "The engine returned an error." } };
  }
  if (outcome.kind === "not_implemented") {
    return { error: { title: "Not implemented yet.", body: "The engine doesn't support this yet." } };
  }
  return {
    error: {
      title: "Couldn't reach the engine.",
      body: "Make sure services/engine is running, then refresh.",
    },
  };
}
