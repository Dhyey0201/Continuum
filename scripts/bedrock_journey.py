"""Run the change journey on drafts written by live Bedrock, and print a sanitized trace.

For each synthetic sentence: draft it through `POST /decisions/extract` (the engine must run
with BEDROCK_ENABLED=true), confirm the draft unchanged, report that the quoted day moved by
one day, and check that the decision's own review opened. One sentence is the family-trip
demo; the other is one the demo script does not know, so only the model can draft it.

It resets the demo account to empty first, so point it at demo data only. The token and
reset key come from DEMO_API_TOKEN and DEMO_RESET_KEY (environment or .env), never printed.

Usage (from the repo root, with the engine running):
    services/engine/.venv/bin/python scripts/bedrock_journey.py [--url URL] [--out FILE]
"""

import argparse
import json
import sys
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "engine"))

import httpx  # noqa: E402

from app.config import Settings  # noqa: E402
from app.services.demo_extractions import FAMILY_TRIP_TEXT  # noqa: E402

CASES = [
    {
        "name": "family-trip",
        "text": FAMILY_TRIP_TEXT,
        "fact": {"subject": "Work presentation", "field": "presentation.date"},
        "excerpt": "The presentation has been moved to Saturday morning.",
    },
    {
        "name": "airport-pickup",
        "text": (
            "I'll skip the gym on Thursday because my sister's flight lands Thursday at 6pm. "
            "Remind me to pick her up at the airport."
        ),
        "fact": {"subject": "Sister's flight", "field": "flight.arrival_date"},
        "excerpt": "The airline moved my sister's flight to Friday.",
    },
]


def quoted_day(proposal: dict) -> str:
    """The first resolved day the user mentioned inside a quoted assumption."""
    quoted = [a["evidence_span"] for a in proposal["assumptions"] if a["evidence_span"]]
    for mention in proposal["time_mentions"]:
        span = mention["evidence_span"]
        inside = any(q["start"] <= span["start"] and span["end"] <= q["end"] for q in quoted)
        if inside and mention["resolved"]:
            return mention["resolved"][:10]
    raise SystemExit("no quoted day in the draft; nothing to move")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000/api/v1")
    parser.add_argument("--out", type=Path, help="also write the JSON lines here")
    args = parser.parse_args()

    settings = Settings()
    client = httpx.Client(
        base_url=args.url,
        headers={"Authorization": f"Bearer {settings.demo_api_token}"},
        timeout=60,
    )
    reset = client.post(
        "/demo/reset",
        json={"scenario": "empty"},
        headers={"X-Demo-Key": settings.demo_reset_key or ""},
    )
    if reset.status_code != 204:
        raise SystemExit(f"demo reset failed: {reset.status_code}")

    run, lines, ok = uuid.uuid4().hex[:8], [], True

    def trace(**fields) -> None:
        lines.append(fields)
        print(json.dumps(fields))

    for case in CASES:
        name = case["name"]
        started = time.perf_counter()
        response = client.post(
            "/decisions/extract",
            json={"text": case["text"], "timezone": "America/Phoenix"},
        )
        response.raise_for_status()
        proposal = response.json()
        trace(
            step="extract",
            case=name,
            mode=proposal["extraction"]["mode"],
            model=proposal["extraction"]["model_id"],
            ms=round((time.perf_counter() - started) * 1000),
            assumptions=len(proposal["assumptions"]),
            stated_links=sum(e["status"] == "stated" for e in proposal["edges"]),
            confidence=proposal["confidence"],
        )
        ok = ok and proposal["extraction"]["mode"] == "bedrock"

        body = {
            "proposal": proposal,
            "explicit_confirmation": True,
            "idempotency_key": f"journey-{name}-{run}",
        }
        response = client.post("/decisions", json=body)
        response.raise_for_status()
        decision_id = response.json()["decision"]["id"]

        old = quoted_day(proposal)
        new = (date.fromisoformat(old) + timedelta(days=1)).isoformat()
        event = {
            "source": "user_conversation",
            "source_event_id": f"journey-{name}-{run}",
            "source_version": 1,
            "event_time": datetime.now(UTC).isoformat(),
            "excerpt": case["excerpt"],
            "facts": [{**case["fact"], "old": old, "new": new}],
            "idempotency_key": f"journey-event-{name}-{run}",
        }
        response = client.post("/events", json=event)
        response.raise_for_status()
        certainty = response.json()["impact"]["certainty"]

        alerts = client.get("/alerts", params={"state": "open"}).json()["items"]
        own = [a for a in alerts if a.get("decision_id") == decision_id]
        listed = client.get("/decisions").json()["items"]
        status = next((d["status"] for d in listed if d["id"] == decision_id), None)
        trace(
            step="review",
            case=name,
            moved=f"{old} -> {new}",
            certainty=certainty,
            open_alerts=len(own),
            decision_status=status,
        )
        ok = ok and certainty == "verified_change" and len(own) == 1

    trace(step="result", ok=ok)
    if args.out:
        args.out.write_text("".join(json.dumps(x) + "\n" for x in lines))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
