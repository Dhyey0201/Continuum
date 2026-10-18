"""Black-box evaluation: 20 labeled scenarios run against a real running engine over its
REST API, scoring the contradiction/impact/alert layer against master spec §10.3-10.4.

Each case hand-builds a grounded `DecisionProposal` (every quote and time_mention a real
substring of its own `input_text`, exactly like `packages/contracts/fixtures/
negative-unrelated-event.json` already does) and confirms it directly, bypassing
`/decisions/extract`. That endpoint's demo mode only recognizes 2 scripted inputs without a
live Bedrock call (`services/engine/app/services/demo_extractions.py`; AWS credentials are
still invalid per Dhyey's 2026-10-13 note), so a dataset exercising arbitrary inputs through
real extraction isn't honestly measurable yet. This dataset is a different, complementary
layer of proof from `services/engine`'s own unit tests: it hits the real HTTP contract
end to end, the way a user or an MCP client actually would.

20 cases is Ancy's share of the master spec's 40 (§13: "Annotation of at least 20
evaluation cases; Dhyey reviews the labeling; both sign off") — not a claim that the full
40-case dataset or Dhyey's review is done.

Usage (engine running, from repo root):
    services/engine/.venv/bin/python scripts/run_evaluations.py [--url URL] [--out PATH]
"""

import argparse
import json
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "engine"))

import httpx
from app.config import Settings

TIMEZONE = "America/Phoenix"
Category = Literal[
    "conflicting", "non_conflicting", "ambiguous", "duplicate_correction"
]


def _span(text: str, phrase: str, start_from: int = 0) -> dict:
    i = text.index(phrase, start_from)
    return {"start": i, "end": i + len(phrase), "text": phrase}


@dataclass
class Case:
    id: str
    category: Category
    decision_phrase: str
    decision_day_label: str
    decision_date: str
    assumption_subject: str
    assumption_day_label: str
    assumption_date: str
    commitment_phrase: str
    fact_field: str
    fact_subject: str
    fact_old: str | None
    fact_new: str | None
    excerpt: str
    expected_status: Literal["needs_review", "possible_change", "no_impact"]
    expected_assumption_state: (
        str  # active | challenged | restored (after the final event)
    )
    note: str = ""
    second_event: dict[str, Any] | None = None  # duplicate_correction cases only


def build_proposal(case: Case) -> dict:
    """A DecisionProposal with every quote and time_mention grounded in its own input_text."""
    text = (
        f"I'm planning to {case.decision_phrase} on {case.decision_day_label}, since my "
        f"{case.assumption_subject} is on {case.assumption_day_label}. Remind me to "
        f"{case.commitment_phrase}."
    )
    decision_span = _span(
        text, f"I'm planning to {case.decision_phrase} on {case.decision_day_label}"
    )
    reason_span = _span(
        text, f"since my {case.assumption_subject} is on {case.assumption_day_label}"
    )
    assumption_span = _span(
        text, f"my {case.assumption_subject} is on {case.assumption_day_label}"
    )
    day_span = _span(
        text, case.assumption_day_label, start_from=assumption_span["start"]
    )
    commitment_span = _span(text, f"Remind me to {case.commitment_phrase}")

    return {
        "proposal_id": str(uuid.uuid4()),
        "schema_version": "1.0",
        "input_text": text,
        "timezone": TIMEZONE,
        "decision": {
            "title": case.decision_phrase.capitalize(),
            "intention": None,
            "effective_date": case.decision_date,
            "evidence_span": decision_span,
        },
        "stated_reasons": [
            {
                "text": f"{case.assumption_subject} is on {case.assumption_day_label}",
                "evidence_span": reason_span,
            }
        ],
        "assumptions": [
            {
                "ref": "a1",
                "claim": f"{case.assumption_subject} is on {case.assumption_day_label}".capitalize(),
                "valid_from": None,
                "valid_until": None,
                "importance": "high",
                "evidence_span": assumption_span,
            }
        ],
        "commitments": [
            {
                "ref": "c1",
                "action": case.commitment_phrase.capitalize(),
                "due_at": None,
                "evidence_span": commitment_span,
            }
        ],
        "edges": [
            {
                "from_ref": "decision",
                "relation": "DEPENDS_ON",
                "to_ref": "a1",
                "status": "stated",
                "evidence_span": reason_span,
            },
            {
                "from_ref": "c1",
                "relation": "DEPENDS_ON",
                "to_ref": "decision",
                "status": "stated",
                "evidence_span": commitment_span,
            },
        ],
        "time_mentions": [
            {
                "text": case.assumption_day_label,
                "resolved": case.assumption_date,
                "evidence_span": day_span,
            }
        ],
        "questions": [],
        "warnings": [],
        "confidence": "high",
        "extraction": {"mode": "deterministic_demo", "model_id": None},
    }


# --- 8 conflicting: a verified date change that breaks the order the decision depended on ---
CONFLICTING: list[Case] = [
    Case(
        "c01",
        "conflicting",
        "visit my cousin",
        "Sunday",
        "2026-11-01",
        "project demo",
        "Friday",
        "2026-10-30",
        "reserve a rental car",
        "demo.date",
        "Project demo",
        "2026-10-30",
        "2026-11-02",
        "The project demo got pushed to Monday, November 2nd.",
        "needs_review",
        "challenged",
    ),
    Case(
        "c02",
        "conflicting",
        "go to the lake house",
        "Saturday",
        "2026-11-07",
        "dentist appointment",
        "Thursday",
        "2026-11-05",
        "pack the cooler",
        "dentist.appointment.date",
        "Dentist appointment",
        "2026-11-05",
        "2026-11-09",
        "The dentist moved my cleaning to Monday the 9th.",
        "needs_review",
        "challenged",
    ),
    Case(
        "c03",
        "conflicting",
        "fly to Denver",
        "Wednesday",
        "2026-11-11",
        "client renewal call",
        "Monday",
        "2026-11-09",
        "submit the expense report",
        "client_call.date",
        "Client renewal call",
        "2026-11-09",
        "2026-11-13",
        "The client pushed the renewal call to Friday the 13th.",
        "needs_review",
        "challenged",
    ),
    Case(
        "c04",
        "conflicting",
        "host the study group",
        "Tuesday",
        "2026-11-17",
        "chemistry exam",
        "Thursday",
        "2026-11-19",
        "print the practice set",
        "exam.date",
        "Chemistry exam",
        "2026-11-19",
        "2026-11-16",
        "The chemistry exam got moved up to Monday the 16th.",
        "needs_review",
        "challenged",
    ),
    Case(
        "c05",
        "conflicting",
        "drive to the cabin",
        "Friday",
        "2026-11-20",
        "landlord inspection",
        "Wednesday",
        "2026-11-18",
        "leave a key with the neighbor",
        "inspection.date",
        "Landlord inspection",
        "2026-11-18",
        "2026-11-21",
        "The landlord rescheduled the inspection to Saturday the 21st.",
        "needs_review",
        "challenged",
    ),
    Case(
        "c06",
        "conflicting",
        "attend the conference",
        "Monday",
        "2026-11-23",
        "flight connection",
        "Sunday",
        "2026-11-22",
        "confirm the hotel booking",
        "flight.departure_date",
        "Flight connection",
        "2026-11-22",
        "2026-11-24",
        "The airline moved my connecting flight to Tuesday the 24th.",
        "needs_review",
        "challenged",
    ),
    Case(
        "c07",
        "conflicting",
        "help my sister move",
        "Saturday",
        "2026-11-28",
        "performance review",
        "Thursday",
        "2026-11-26",
        "rent a moving van",
        "review.date",
        "Performance review",
        "2026-11-26",
        "2026-11-30",
        "My manager moved the performance review to Monday the 30th.",
        "needs_review",
        "challenged",
    ),
    Case(
        "c08",
        "conflicting",
        "go camping",
        "Sunday",
        "2026-12-06",
        "car service appointment",
        "Friday",
        "2026-12-04",
        "buy extra propane",
        "car_service.date",
        "Car service appointment",
        "2026-12-04",
        "2026-12-07",
        "The shop moved my car service to Monday the 7th.",
        "needs_review",
        "challenged",
    ),
]

# --- 5 non-conflicting: unrelated subject, or a verified change that keeps the order ---
NON_CONFLICTING: list[Case] = [
    Case(
        "n01",
        "non_conflicting",
        "go to the lake house",
        "Saturday",
        "2026-11-07",
        "family reunion",
        "Friday",
        "2026-11-06",
        "pack the cooler",
        "software_update.date",
        "Office software update",
        "2026-11-02",
        "2026-11-05",
        "The office software update got pushed to next week.",
        "no_impact",
        "active",
        note="unrelated subject, no term overlap",
    ),
    Case(
        "n02",
        "non_conflicting",
        "go to the lake house",
        "Saturday",
        "2026-11-07",
        "project demo",
        "Thursday",
        "2026-11-05",
        "pack the cooler",
        "demo.date",
        "Project demo",
        "2026-11-05",
        "2026-11-04",
        "The project demo moved up a day, to Wednesday the 4th.",
        "no_impact",
        "active",
        note="verified change, order preserved (still before the decision day)",
    ),
    Case(
        "n03",
        "non_conflicting",
        "visit my parents",
        "Saturday",
        "2026-11-14",
        "work presentation",
        "Friday",
        "2026-11-13",
        "book a train",
        "presentation.date",
        "Work presentation",
        "2026-11-13",
        "2026-11-12",
        "The presentation moved to Thursday the 12th.",
        "no_impact",
        "active",
        note="master spec §1.4's own negative example: Friday -> Thursday, Saturday plan unaffected",
    ),
    Case(
        "n04",
        "non_conflicting",
        "submit the grant application",
        "Tuesday",
        "2026-11-17",
        "review board meeting",
        "Wednesday",
        "2026-11-18",
        "email the finance office",
        "parking.maintenance_date",
        "Parking garage maintenance",
        "2026-11-10",
        "2026-11-12",
        "Parking garage maintenance got moved to Thursday the 12th.",
        "no_impact",
        "active",
        note="unrelated subject, no term overlap",
    ),
    Case(
        "n05",
        "non_conflicting",
        "finish the tax filing",
        "Monday",
        "2026-11-23",
        "accountant call",
        "Friday",
        "2026-11-20",
        "scan the receipts",
        "fire_drill.date",
        "Building fire drill",
        "2026-11-24",
        "2026-11-26",
        "The building fire drill moved to Thursday the 26th.",
        "no_impact",
        "active",
        note="unrelated subject, no term overlap",
    ),
]

# --- 5 ambiguous: a status change on the matching subject, no date named -> possible_change ---
AMBIGUOUS: list[Case] = [
    Case(
        "a01",
        "ambiguous",
        "finish my essay draft",
        "Wednesday",
        "2026-11-11",
        "writing center appointment",
        "Thursday",
        "2026-11-12",
        "print the cover page",
        "writing_center.appointment.status",
        "Writing center appointment",
        "confirmed",
        "tentative",
        "Writing Center: your Thursday appointment may be rescheduled. We'll confirm by email.",
        "possible_change",
        "active",
    ),
    Case(
        "a02",
        "ambiguous",
        "fly to the conference",
        "Monday",
        "2026-11-23",
        "flight",
        "Sunday",
        "2026-11-22",
        "confirm the hotel booking",
        "flight.status",
        "Flight",
        "on_time",
        "delayed",
        "The airline app now shows my Sunday flight as delayed, no new time yet.",
        "possible_change",
        "active",
    ),
    Case(
        "a03",
        "ambiguous",
        "host game night",
        "Friday",
        "2026-11-27",
        "venue booking",
        "Thursday",
        "2026-11-26",
        "buy snacks",
        "venue.booking_status",
        "Venue booking",
        "booked",
        "under_review",
        "The venue emailed that our Thursday booking is under review.",
        "possible_change",
        "active",
    ),
    Case(
        "a04",
        "ambiguous",
        "go to physical therapy",
        "Tuesday",
        "2026-12-01",
        "insurance approval",
        "Monday",
        "2026-11-30",
        "arrange a ride",
        "insurance.approval_status",
        "Insurance approval",
        "approved",
        "pending_review",
        "The insurance portal now shows Monday's approval as pending review.",
        "possible_change",
        "active",
    ),
    Case(
        "a05",
        "ambiguous",
        "pick up the car from the shop",
        "Thursday",
        "2026-12-03",
        "repair",
        "Wednesday",
        "2026-12-02",
        "arrange a ride home",
        "repair.status",
        "Car repair",
        "in_progress",
        "awaiting_parts",
        "The shop's text now says Wednesday's repair is awaiting parts.",
        "possible_change",
        "active",
    ),
]

# --- 2 duplicate/correction ---
DUPLICATE_CORRECTION: list[Case] = [
    Case(
        "d01",
        "duplicate_correction",
        "visit my grandparents",
        "Sunday",
        "2026-12-13",
        "work training",
        "Friday",
        "2026-12-11",
        "book a flight",
        "training.date",
        "Work training",
        "2026-12-11",
        "2026-12-14",
        "Work training got pushed to Monday the 14th.",
        "needs_review",
        "challenged",
        note="replay: the identical event is resent with the same idempotency key",
    ),
    Case(
        "d02",
        "duplicate_correction",
        "go to the beach",
        "Saturday",
        "2026-12-19",
        "work presentation",
        "Friday",
        "2026-12-18",
        "book a ride",
        "presentation.date",
        "Work presentation",
        "2026-12-18",
        "2026-12-20",
        "The presentation moved to Sunday the 20th.",
        "needs_review",
        "challenged",
        note="correction: a second event moves it back onto the day the user originally quoted",
        second_event={
            "fact_old": "2026-12-20",
            "fact_new": "2026-12-18",
            "excerpt": "Correction: the presentation is back to Friday the 18th after all.",
            "expected_status": "no_impact",  # the revert closes the review it opened
            "expected_assumption_state": "restored",
        },
    ),
]

CASES = CONFLICTING + NON_CONFLICTING + AMBIGUOUS + DUPLICATE_CORRECTION
assert len(CASES) == 20, len(CASES)


@dataclass
class CaseResult:
    case_id: str
    category: str
    passed: bool
    expected_status: str
    actual_status: str
    expected_assumption_state: str
    actual_assumption_state: str | None
    deduplicated: bool | None = None
    detail: str = ""


def decision_scoped_status(client: httpx.Client, decision_id: str) -> str:
    """The case's own decision's actual outcome, immune to other decisions that share a
    distinctive word (this demo account has days of accumulated manual-testing data, and a
    20-case dataset can't guarantee every word is globally unique) — scored from its own
    open alerts, not the raw event's account-wide `impact` field, which the real product
    correctly reports across every decision the change affects, not just this one's."""
    alerts = client.get("/alerts", params={"state": "open"}).json()["items"]
    mine = [a for a in alerts if a["decision_id"] == decision_id]
    if not mine:
        return "no_impact"
    return (
        "needs_review"
        if any(a["certainty"] == "verified_change" for a in mine)
        else "possible_change"
    )


def run_case(client: httpx.Client, case: Case, run_id: str) -> CaseResult:
    proposal = build_proposal(case)
    confirm = client.post(
        "/decisions",
        json={
            "proposal": proposal,
            "explicit_confirmation": True,
            "idempotency_key": f"eval-{run_id}-{case.id}-confirm",
        },
    )
    confirm.raise_for_status()
    decision_id = confirm.json()["decision"]["id"]
    assumption_id = confirm.json()["assumptions"][0]["id"]

    def send_event(
        suffix: str,
        fact_old: str | None,
        fact_new: str | None,
        excerpt: str,
        when: datetime,
    ) -> dict:
        response = client.post(
            "/events",
            json={
                "source": "mock_calendar",
                "source_event_id": f"eval-{run_id}-{case.id}-{suffix}",
                "source_version": 1,
                "event_time": when.isoformat(),
                "excerpt": excerpt,
                "facts": [
                    {
                        "field": case.fact_field,
                        "subject": case.fact_subject,
                        "old": fact_old,
                        "new": fact_new,
                    }
                ],
                "idempotency_key": f"eval-{run_id}-{case.id}-{suffix}",
            },
        )
        response.raise_for_status()
        return response.json()

    # Captured fresh per case, right before use — not once for the whole run — so a long
    # run (20 cases, real network round trips) can't make a later case's event look "older"
    # than evidence that was actually captured only moments before it, in real wall-clock time.
    t1 = datetime.now(UTC) + timedelta(seconds=1)
    result = send_event("event1", case.fact_old, case.fact_new, case.excerpt, t1)

    if case.id == "d01":
        replay = send_event("event1", case.fact_old, case.fact_new, case.excerpt, t1)
        deduplicated = replay["deduplicated"]
        alerts = client.get("/alerts", params={"state": "open"}).json()["items"]
        matching = [a for a in alerts if a["decision_id"] == decision_id]
        detail = f"deduplicated={deduplicated}, open alerts for this decision={len(matching)}"
        passed = deduplicated is True and len(matching) == 1
        actual_status = decision_scoped_status(client, decision_id)
        return CaseResult(
            case.id,
            case.category,
            passed,
            case.expected_status,
            actual_status,
            case.expected_assumption_state,
            None,
            deduplicated,
            detail,
        )

    if case.second_event:
        se = case.second_event
        t2 = datetime.now(UTC) + timedelta(seconds=1)
        result = send_event("event2", se["fact_old"], se["fact_new"], se["excerpt"], t2)

    decision_after = client.get(f"/decisions/{decision_id}").json()
    actual_assumption_state = next(
        (a["state"] for a in decision_after["assumptions"] if a["id"] == assumption_id),
        None,
    )
    actual_status = decision_scoped_status(client, decision_id)
    expected_status = (
        case.second_event["expected_status"]
        if case.second_event
        else case.expected_status
    )
    expected_state = (
        case.second_event["expected_assumption_state"]
        if case.second_event
        else case.expected_assumption_state
    )
    passed = (
        actual_status == expected_status and actual_assumption_state == expected_state
    )
    return CaseResult(
        case.id,
        case.category,
        passed,
        expected_status,
        actual_status,
        expected_state,
        actual_assumption_state,
        None,
        result["impact"]["explanation"],
    )


def score(results: list[CaseResult]) -> dict:
    """Master spec §10.4 metrics, computed across all 20 cases (a false "needs_review" could
    come from any category, not just the ones labeled "conflicting")."""
    non_conflicting = [r for r in results if r.category == "non_conflicting"]
    ambiguous = [r for r in results if r.category == "ambiguous"]
    # Cases where "needs_review" is genuinely the right final answer: every "conflicting"
    # case, plus d01 (a replayed, still-unresolved conflict) but not d02 (its correction
    # resolves it, so "no_impact" is the right final answer there).
    should_flag = [r for r in results if r.expected_status == "needs_review"]
    flagged_needs_review = [r for r in results if r.actual_status == "needs_review"]
    correctly_flagged = [r for r in should_flag if r.actual_status == "needs_review"]
    false_alerts_on_non_conflicting = sum(
        1 for r in non_conflicting if r.actual_status != "no_impact"
    )

    return {
        "conflict_recall": len(correctly_flagged) / len(should_flag)
        if should_flag
        else None,
        "conflict_precision": (
            len(correctly_flagged) / len(flagged_needs_review)
            if flagged_needs_review
            else None
        ),
        "false_alert_rate_on_non_conflicting": (
            false_alerts_on_non_conflicting / len(non_conflicting)
            if non_conflicting
            else None
        ),
        "ambiguous_classified_correctly": (
            sum(1 for r in ambiguous if r.actual_status == "possible_change")
            / len(ambiguous)
            if ambiguous
            else None
        ),
        "overall_pass_rate": sum(1 for r in results if r.passed) / len(results)
        if results
        else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:8000/api/v1")
    parser.add_argument("--out", default="docs/eval/results.json")
    args = parser.parse_args()

    token = Settings().demo_api_token
    headers = {"Authorization": f"Bearer {token}"}
    run_id = uuid.uuid4().hex[
        :8
    ]  # fresh decisions/events every run; never replays a past run
    results: list[CaseResult] = []
    with httpx.Client(base_url=args.url, headers=headers, timeout=10.0) as client:
        for case in CASES:
            try:
                result = run_case(client, case, run_id)
            except httpx.HTTPStatusError as exc:
                result = CaseResult(
                    case.id,
                    case.category,
                    False,
                    case.expected_status,
                    f"http_{exc.response.status_code}",
                    case.expected_assumption_state,
                    None,
                    None,
                    exc.response.text[:300],
                )
            results.append(result)
            mark = "PASS" if result.passed else "FAIL"
            print(
                f"[{mark}] {result.case_id:4s} {result.category:20s} "
                f"expected={result.expected_status}/{result.expected_assumption_state} "
                f"actual={result.actual_status}/{result.actual_assumption_state}"
            )

    metrics = score(results)
    print("\nMetrics:")
    for key, value in metrics.items():
        print(f"  {key}: {value}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "cases": [vars(r) for r in results],
                "metrics": metrics,
            },
            indent=2,
            default=str,
        )
    )
    print(f"\nWrote {out_path}")

    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
