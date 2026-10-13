import { NextResponse } from "next/server";
import { callEngine, DEMO_SOURCE_HEADER } from "@/lib/api/engine-proxy";
import { applyProposalEdits, findConfirmFixture } from "@/lib/fixtures/engine-fixtures";
import { synthesizeDecisionGraph } from "@/lib/demo/synthesize-graph";
import { errorEnvelope } from "@/lib/api/route-errors";
import type { components } from "@/lib/api/schema";

type ConfirmDecisionRequest = components["schemas"]["ConfirmDecisionRequest"];

export async function POST(request: Request) {
  const body = (await request.json()) as ConfirmDecisionRequest;

  if (!body.explicit_confirmation) {
    return errorEnvelope(422, "validation_error", "explicit_confirmation must be true.");
  }

  const outcome = await callEngine("/api/v1/decisions", {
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

  // outcome is "not_implemented" or "unreachable": the engine can't persist this yet.
  // Prefer the exact scripted response when this proposal_id came from one of our fixtures
  // (keeps the three scenario journeys byte-identical); otherwise synthesize a graph from
  // whatever the user actually confirmed, so capture keeps working for any input.
  const match = findConfirmFixture(body.proposal.proposal_id);
  if (match) {
    return NextResponse.json(applyProposalEdits(match.body, body.proposal), {
      status: 201,
      headers: { [DEMO_SOURCE_HEADER]: `fixture:${match.scenario}` },
    });
  }

  return NextResponse.json(synthesizeDecisionGraph(body.proposal), {
    status: 201,
    headers: { [DEMO_SOURCE_HEADER]: "local:not-persisted" },
  });
}
