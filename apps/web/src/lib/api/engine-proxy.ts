/**
 * Server-only helper for forwarding a request to `services/engine`.
 *
 * The bearer token (`DEMO_API_TOKEN`) is read from a server-side env var, never a
 * `NEXT_PUBLIC_*` one, so it's never shipped in the browser bundle (see master spec §6.3 and §9.2).
 */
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
