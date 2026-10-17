import { NextResponse } from "next/server";
import { callMcpTool } from "@/lib/mcp/client";
import { errorEnvelope } from "@/lib/api/route-errors";

/**
 * Deliberately only two tools, both safe to call freely from a visible "try the real MCP
 * server" demo action: propose_decision only drafts (kept 24h, nothing visible until the
 * existing confirm flow is used), and list_pending_reviews is read-only. The other six tools
 * (confirm/revise/dismiss/record_change) go through their own already-validated REST-proxy
 * routes, not this generic passthrough — this isn't a backdoor around those.
 */
type Body =
  | { tool: "continuum.propose_decision"; text: string; timezone: string }
  | { tool: "continuum.list_pending_reviews" };

export async function POST(request: Request) {
  const body = (await request.json()) as Body;

  if (body.tool === "continuum.propose_decision") {
    if (!body.text?.trim() || !body.timezone) {
      return errorEnvelope(422, "validation_error", "text and timezone are required.");
    }
    const trace = await callMcpTool("continuum.propose_decision", {
      text: body.text,
      timezone: body.timezone,
    });
    return NextResponse.json(trace);
  }

  if (body.tool === "continuum.list_pending_reviews") {
    const trace = await callMcpTool("continuum.list_pending_reviews", {});
    return NextResponse.json(trace);
  }

  return errorEnvelope(400, "validation_error", "Unsupported tool for this demo endpoint.");
}
