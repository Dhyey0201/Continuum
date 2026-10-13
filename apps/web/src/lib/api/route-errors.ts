import { NextResponse } from "next/server";
import type { components } from "@/lib/api/schema";

type ErrorEnvelope = components["schemas"]["ErrorEnvelope"];

/** Mirrors the engine's error envelope (master spec §6) so the client can handle both the same way. */
export function errorEnvelope(status: number, code: string, message: string) {
  const body: ErrorEnvelope = { error: { code, message, request_id: null } };
  return NextResponse.json(body, { status });
}

export const noScriptedDraft = () =>
  errorEnvelope(
    422,
    "no_scripted_draft",
    "This text doesn't match a scripted demo scenario yet, and the engine's real extraction " +
      "isn't implemented. Try one of the sample scenarios below.",
  );

export const engineUnreachable = () =>
  errorEnvelope(503, "engine_unreachable", "Couldn't reach the engine, and no demo fallback matched.");
