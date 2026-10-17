import type { McpTrace } from "@/lib/mcp/client";

async function post(body: unknown): Promise<McpTrace> {
  const response = await fetch("/api/mcp/call", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return (await response.json()) as McpTrace;
}

export function callProposeDecisionViaMcp(text: string, timezone: string) {
  return post({ tool: "continuum.propose_decision", text, timezone });
}

export function callListPendingReviewsViaMcp() {
  return post({ tool: "continuum.list_pending_reviews" });
}
