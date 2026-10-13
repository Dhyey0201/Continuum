import { NextResponse } from "next/server";
import { callEngine, DEMO_SOURCE_HEADER } from "@/lib/api/engine-proxy";
import { findExtractFixture } from "@/lib/fixtures/engine-fixtures";
import { noScriptedDraft } from "@/lib/api/route-errors";
import type { components } from "@/lib/api/schema";

type ExtractRequest = components["schemas"]["ExtractRequest"];

export async function POST(request: Request) {
  const body = (await request.json()) as ExtractRequest;

  const outcome = await callEngine("/api/v1/decisions/extract", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (outcome.kind === "ok") {
    return NextResponse.json(outcome.body, { status: outcome.status });
  }
  if (outcome.kind === "error") {
    return NextResponse.json(outcome.body, { status: outcome.status });
  }

  // outcome is "not_implemented" or "unreachable": the engine doesn't do this yet.
  const match = findExtractFixture(body.text);
  if (!match) return noScriptedDraft();

  return NextResponse.json(match.body, {
    status: 200,
    headers: { [DEMO_SOURCE_HEADER]: `fixture:${match.scenario}` },
  });
}
