import { callEngine, forwardEngineOutcome } from "@/lib/api/engine-proxy";

export async function GET(request: Request) {
  const url = new URL(request.url);
  const outcome = await callEngine(`/api/v1/alerts${url.search}`, { method: "GET" });
  return forwardEngineOutcome(outcome);
}
