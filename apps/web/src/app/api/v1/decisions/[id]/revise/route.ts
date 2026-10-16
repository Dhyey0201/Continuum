import { callEngine, forwardEngineOutcome } from "@/lib/api/engine-proxy";

export async function POST(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const body = await request.json();
  const outcome = await callEngine(`/api/v1/decisions/${encodeURIComponent(id)}/revise`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return forwardEngineOutcome(outcome);
}
