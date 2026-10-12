import { NextResponse } from "next/server";
import { callEngine, DEMO_SOURCE_HEADER } from "@/lib/api/engine-proxy";
import { applyProposalEdits, findConfirmFixture } from "@/lib/fixtures/engine-fixtures";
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

  // outcome is "not_implemented" or "unreachable": fall back to the scenario this proposal came from.
  const match = findConfirmFixture(body.proposal.proposal_id);
  if (!match) {
    return errorEnvelope(
      502,
      "no_scripted_save",
      "This draft isn't from a scripted demo scenario, and the engine can't persist it yet.",
    );
  }

  return NextResponse.json(applyProposalEdits(match.body, body.proposal), {
    status: 201,
    headers: { [DEMO_SOURCE_HEADER]: `fixture:${match.scenario}` },
  });
}
