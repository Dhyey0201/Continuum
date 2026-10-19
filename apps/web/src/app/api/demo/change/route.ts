import { callEngine, forwardEngineOutcome } from "@/lib/api/engine-proxy";
import { errorEnvelope } from "@/lib/api/route-errors";
import { findChangeFixture } from "@/lib/fixtures/engine-fixtures";

type ChangeRequest = { scenario: string; run_id: string; event_time: string };

/**
 * Send a scenario's synthetic change event to the real engine's POST /events.
 *
 * The fixture's text and facts are sent unchanged. `event_time` is the time of the click, so
 * the change is newer than a decision just captured in the app. The ids get the page's
 * `run_id`, so sending again from the same page is a true replay, which the engine
 * deduplicates.
 */
export async function POST(request: Request) {
  const { scenario, run_id: runId, event_time: eventTime } = (await request.json()) as ChangeRequest;
  if (!/^[a-z0-9]{4,16}$/.test(runId ?? "") || Number.isNaN(Date.parse(eventTime ?? ""))) {
    return errorEnvelope(422, "invalid_request", "run_id must be 4-16 lowercase letters or digits, and event_time an ISO time.");
  }
  const change = findChangeFixture(scenario);
  if (!change) return errorEnvelope(404, "unknown_scenario", "No change event for that scenario.");
  const outcome = await callEngine("/api/v1/events", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ...change,
      source_event_id: `${change.source_event_id}-${runId}`,
      idempotency_key: `${change.idempotency_key}-${runId}`,
      event_time: eventTime,
    }),
  });
  return forwardEngineOutcome(outcome);
}
