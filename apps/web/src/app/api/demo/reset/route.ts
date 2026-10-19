import { NextResponse } from "next/server";
import { callEngine, forwardEngineOutcome } from "@/lib/api/engine-proxy";
import { errorEnvelope } from "@/lib/api/route-errors";

/** Reset the demo account to a scenario's saved starting state. The key stays server-side. */
export async function POST(request: Request) {
  const key = process.env.DEMO_RESET_KEY;
  if (!key) {
    return errorEnvelope(503, "demo_reset_unconfigured", "Set DEMO_RESET_KEY for the web app to reset demo data.");
  }
  const body = await request.json();
  const outcome = await callEngine("/api/v1/demo/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Demo-Key": key },
    body: JSON.stringify({ scenario: body.scenario }),
  });
  // 204 carries no body, which NextResponse.json can't send.
  if (outcome.kind === "ok") return new NextResponse(null, { status: 204 });
  return forwardEngineOutcome(outcome);
}
