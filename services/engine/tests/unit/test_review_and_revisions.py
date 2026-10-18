"""Contradiction policy, the review queue, versioned revisions, archive and delete."""

import copy
import json
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.contracts_export import CONTRACTS_DIR
from app.models import Evidence, ReviewAlert
from app.schemas.event import EventRequest
from app.schemas.proposal import ConfirmDecisionRequest
from app.services.decision_service import confirm_decision
from app.services.event_ingest import record_event


def _steps(name: str) -> dict[str, dict]:
    steps = json.loads((CONTRACTS_DIR / "fixtures" / f"{name}.json").read_text())["steps"]
    return {step["id"]: step for step in steps}


FAMILY = _steps("family-trip")
STUDY = _steps("study-deadline")
CONFIRM = FAMILY["confirm"]["request"]["body"]
REVISE = FAMILY["revise"]["request"]["body"]


def _now(body: dict) -> dict:
    """Decisions here are confirmed on the real clock; report changes after them."""
    return body | {"event_time": datetime.now(UTC).isoformat()}


def _change() -> dict:
    return _now(FAMILY["change"]["request"]["body"])


OTHER_OWNER = uuid.UUID("00000000-0000-4000-8000-0000000000bb")


def _move(new: str, old: str = "2026-10-16", n: int = 2, source: str = "user_conversation"):
    """A presentation date change, as a distinct event."""
    change = _change()
    return change | {
        "source": source,
        "source_event_id": f"move-{n}",
        "idempotency_key": f"move-key-{n:04d}",
        "facts": [{**change["facts"][0], "old": old, "new": new}],
    }


@pytest.fixture
def family(client: TestClient, auth_headers: dict) -> dict:
    """A confirmed family-trip decision; returns its graph."""
    response = client.post("/api/v1/decisions", json=CONFIRM, headers=auth_headers)
    assert response.status_code == 201
    return response.json()


def _post(client: TestClient, headers: dict, path: str, body: dict):
    return client.post(f"/api/v1{path}", json=body, headers=headers)


def _get(client: TestClient, headers: dict, path: str) -> dict:
    response = client.get(f"/api/v1{path}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _decision(client: TestClient, headers: dict, family: dict) -> dict:
    return _get(client, headers, f"/decisions/{family['decision']['id']}")


def _open_alerts(client: TestClient, headers: dict) -> list[dict]:
    return _get(client, headers, "/alerts?state=open")["items"]


# --- contradiction policy ---------------------------------------------------------------------


def test_verified_change_challenges_and_flags(client, auth_headers, family) -> None:
    impact = _post(client, auth_headers, "/events", _change()).json()["impact"]

    graph = _decision(client, auth_headers, family)
    assert graph["decision"]["status"] == "needs_review"
    assert graph["assumptions"][0]["state"] == "challenged"
    assert graph["open_alert_ids"] == impact["alert_ids"]
    [alert] = _open_alerts(client, auth_headers)
    assert (alert["severity"], alert["certainty"]) == ("high", "verified_change")
    assert alert["original_evidence"]["excerpt"] == "since my presentation is Friday"
    assert alert["new_evidence"]["excerpt"] == _change()["excerpt"]
    assert [n["kind"] for n in alert["impacted"]] == ["assumption", "decision", "commitment"]
    assert "since my presentation is Friday" in alert["reason"]
    assert "may need review" in alert["reason"]
    summary = _get(client, auth_headers, "/decisions")["items"][0]
    assert summary["open_alert_count"] == 1


def test_moving_the_presentation_to_thursday_is_not_a_conflict(
    client, auth_headers, family
) -> None:
    impact = _post(client, auth_headers, "/events", _move("2026-10-15")).json()["impact"]

    assert impact["status"] == "no_impact"
    assert impact["alert_ids"] == [] and impact["review_decision_ids"] == []
    assert impact["candidate_assumption_ids"] == [family["assumptions"][0]["id"]]
    assert "still after it" in impact["explanation"]
    graph = _decision(client, auth_headers, family)
    assert graph["decision"]["status"] == "active"
    assert graph["assumptions"][0]["state"] == "active"
    assert _open_alerts(client, auth_headers) == []


def test_moving_it_back_clears_the_review(client, auth_headers, family) -> None:
    _post(client, auth_headers, "/events", _change())
    back = _move("2026-10-16", old="2026-10-17", n=3)

    impact = _post(client, auth_headers, "/events", back).json()["impact"]

    assert impact["status"] == "no_impact"
    assert "the review was closed" in impact["explanation"]
    graph = _decision(client, auth_headers, family)
    assert graph["decision"]["status"] == "active"
    assert graph["assumptions"][0]["state"] == "restored"
    assert _open_alerts(client, auth_headers) == []
    [resolved] = _get(client, auth_headers, "/alerts?state=resolved")["items"]
    assert resolved["state"] == "resolved"
    timeline = _get(client, auth_headers, f"/decisions/{family['decision']['id']}/timeline")
    assert [e["kind"] for e in timeline["entries"]][-1] == "alert_resolved"


@pytest.mark.parametrize("old", [None, "2026-10-16"])
def test_a_calendar_sync_that_repeats_the_quoted_day_raises_nothing(
    client, auth_headers, family, old
) -> None:
    sync = _move("2026-10-16", old=old, n=5, source="mock_calendar")

    impact = _post(client, auth_headers, "/events", sync).json()["impact"]

    assert impact["status"] == "no_impact" and impact["alert_ids"] == []
    assert _decision(client, auth_headers, family)["assumptions"][0]["state"] == "active"
    assert _open_alerts(client, auth_headers) == []


def test_a_calendar_sync_showing_the_quoted_day_again_clears_the_review(
    client, auth_headers, family
) -> None:
    _post(client, auth_headers, "/events", _change())
    sync = _move("2026-10-16", old=None, n=6, source="mock_calendar")

    impact = _post(client, auth_headers, "/events", sync).json()["impact"]

    assert "the review was closed" in impact["explanation"]
    assert _decision(client, auth_headers, family)["assumptions"][0]["state"] == "restored"
    assert _open_alerts(client, auth_headers) == []


def test_same_change_from_two_sources_opens_one_alert(client, auth_headers, family) -> None:
    first = _post(client, auth_headers, "/events", _change()).json()["impact"]
    calendar = _move("2026-10-17", n=4, source="mock_calendar")

    second = _post(client, auth_headers, "/events", calendar).json()["impact"]

    assert second["alert_ids"] == first["alert_ids"]
    assert len(_open_alerts(client, auth_headers)) == 1


def test_possible_change_alerts_without_changing_state(client, auth_headers) -> None:
    graph = _post(client, auth_headers, "/decisions", STUDY["confirm"]["request"]["body"]).json()
    impact = _post(
        client, auth_headers, "/events", _now(STUDY["change"]["request"]["body"])
    ).json()["impact"]

    assert impact["status"] == "possible_change"
    assert impact["explanation"].startswith("Possible change — please confirm.")
    after = _get(client, auth_headers, f"/decisions/{graph['decision']['id']}")
    assert after["decision"]["status"] == "active"
    assert after["assumptions"][0]["state"] == "active"
    [alert] = _open_alerts(client, auth_headers)
    assert alert["severity"] == "medium"


def test_event_older_than_the_users_statement_is_only_possible(
    client, auth_headers, family
) -> None:
    stale = _change() | {"event_time": "2026-10-01T16:00:00Z"}
    impact = _post(client, auth_headers, "/events", stale).json()["impact"]

    assert (impact["status"], impact["certainty"]) == ("possible_change", "possible_change")
    graph = _decision(client, auth_headers, family)
    assert graph["decision"]["status"] == "active"
    assert graph["assumptions"][0]["state"] == "active"


def test_verified_report_upgrades_an_open_possible_alert(client, auth_headers, family) -> None:
    stale = _change() | {"event_time": "2026-10-01T16:00:00Z"}
    [alert_id] = _post(client, auth_headers, "/events", stale).json()["impact"]["alert_ids"]
    fresh = _move("2026-10-17", n=7, source="mock_calendar")

    impact = _post(client, auth_headers, "/events", fresh).json()["impact"]

    assert impact["alert_ids"] == [alert_id]
    [alert] = _open_alerts(client, auth_headers)
    assert alert["certainty"] == "verified_change"
    assert alert["new_evidence"]["source_type"] == "mock_calendar"
    assert _decision(client, auth_headers, family)["decision"]["status"] == "needs_review"


def test_event_replay_opens_no_second_alert(client, auth_headers, family, sqlite_engine) -> None:
    _post(client, auth_headers, "/events", _change())
    _post(client, auth_headers, "/events", _change() | {"idempotency_key": "retry-key-0001"})
    with Session(sqlite_engine) as session:
        assert session.scalar(select(func.count()).select_from(ReviewAlert)) == 1


# --- dismiss ----------------------------------------------------------------------------------


def _dismiss(client, headers, alert_id: str, reason: str = "Checked, still Friday.", key="d-0001"):
    body = {"reason": reason, "idempotency_key": f"dismiss-{key}"}
    return _post(client, headers, f"/alerts/{alert_id}/dismiss", body)


def test_dismiss_restores_and_is_audited(client, auth_headers, family) -> None:
    [alert_id] = _post(client, auth_headers, "/events", _change()).json()["impact"]["alert_ids"]

    response = _dismiss(client, auth_headers, alert_id)

    assert response.status_code == 200
    assert response.json()["state"] == "dismissed"
    graph = _decision(client, auth_headers, family)
    assert graph["decision"]["status"] == "active"
    assert graph["assumptions"][0]["state"] == "restored"
    assert len(graph["assumptions"][0]["evidence_ids"]) == 2  # the event is kept
    timeline = _get(client, auth_headers, f"/decisions/{family['decision']['id']}/timeline")
    last = timeline["entries"][-1]
    assert last["kind"] == "alert_dismissed"
    assert "Checked, still Friday." in last["summary"]


def test_dismiss_is_idempotent_and_guarded(client, auth_headers, family) -> None:
    [alert_id] = _post(client, auth_headers, "/events", _change()).json()["impact"]["alert_ids"]
    first = _dismiss(client, auth_headers, alert_id).json()

    assert _dismiss(client, auth_headers, alert_id).json() == first
    conflict = _dismiss(client, auth_headers, alert_id, reason="Something else")
    assert conflict.status_code == 422
    assert conflict.json()["error"]["code"] == "idempotency_conflict"
    again = _dismiss(client, auth_headers, alert_id, key="d-0002")
    assert again.status_code == 422
    assert again.json()["error"]["code"] == "alert_not_open"
    assert _dismiss(client, auth_headers, str(uuid.uuid4()), key="d-0003").status_code == 404


def test_other_owners_alerts_are_invisible(client, auth_headers, sqlite_engine) -> None:
    with Session(sqlite_engine) as session:
        confirm_decision(session, OTHER_OWNER, ConfirmDecisionRequest.model_validate(CONFIRM))
        result = record_event(session, OTHER_OWNER, EventRequest.model_validate(_change()))
    [their_alert] = result.impact.alert_ids

    assert _open_alerts(client, auth_headers) == []
    assert _dismiss(client, auth_headers, str(their_alert)).status_code == 404


# --- revise -----------------------------------------------------------------------------------


def _revise(client, headers, family, body: dict):
    """Revise `family`; fixture node IDs in the body are mapped to the real ones."""
    fixture = FAMILY["confirm"]["response"]["body"]
    text = json.dumps(body)
    for kind in ("assumptions", "commitments"):
        for want, got in zip(fixture[kind], family[kind], strict=False):
            text = text.replace(want["id"], got["id"])
    return _post(client, headers, f"/decisions/{family['decision']['id']}/revise", json.loads(text))


def test_revise_versions_resolves_and_keeps_history(client, auth_headers, family) -> None:
    _post(client, auth_headers, "/events", _change())

    graph = _revise(client, auth_headers, family, REVISE).json()

    assert graph["decision"]["current_version"] == 2
    assert graph["decision"]["status"] == "active"
    assert graph["open_alert_ids"] == []
    new = graph["commitments"][1]
    reason = next(e for e in graph["evidence"] if e["source_type"] == "user_confirmation")
    assert reason["trust_tier"] == "user_confirmed" and reason["excerpt"] == REVISE["reason"]
    edge = graph["edges"][-1]
    assert (edge["from_id"], edge["status"]) == (new["id"], "confirmed")
    assert edge["provenance_evidence_id"] == reason["id"]
    kinds = [
        e["kind"]
        for e in _get(client, auth_headers, f"/decisions/{family['decision']['id']}/timeline")[
            "entries"
        ]
    ]
    assert kinds == [
        "decision_created",
        "evidence_added",
        "alert_opened",
        "decision_revised",
        "alert_resolved",
    ]


def test_revise_with_a_stale_version_is_409(client, auth_headers, family) -> None:
    assert _revise(client, auth_headers, family, REVISE).status_code == 200
    stale = REVISE | {"idempotency_key": "revise-stale-0001"}

    response = _revise(client, auth_headers, family, stale)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "stale_version"


def test_revise_replay_returns_the_original(client, auth_headers, family) -> None:
    first = _revise(client, auth_headers, family, REVISE)
    second = _revise(client, auth_headers, family, REVISE)
    assert second.status_code == 200 and second.json() == first.json()
    altered = copy.deepcopy(REVISE)
    altered["patch"]["title"] = "Visit parents Monday"
    conflict = _revise(client, auth_headers, family, altered)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_conflict"


@pytest.mark.parametrize(
    ("patch", "code"),
    [
        ({"assumption_updates": [{"id": str(uuid.uuid4()), "state": "active"}]}, "unknown_node"),
        ({"title": "Visit parents Saturday"}, "no_changes"),
    ],
)
def test_revise_rejects_bad_patches(client, auth_headers, family, patch, code) -> None:
    body = {**REVISE, "patch": patch, "idempotency_key": f"bad-{code}"}
    response = _revise(client, auth_headers, family, body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert _decision(client, auth_headers, family)["decision"]["current_version"] == 1


def test_new_commitments_need_the_users_reason(client, auth_headers, family) -> None:
    body = REVISE | {"reason": None, "idempotency_key": "no-reason-0001"}
    response = _revise(client, auth_headers, family, body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "reason_required"


def test_revise_leaves_an_unaddressed_challenge_visible(client, auth_headers, family) -> None:
    _post(client, auth_headers, "/events", _change())
    body = {
        **REVISE,
        "patch": {"title": "Visit parents Sunday"},
        "idempotency_key": "title-only-0001",
    }

    graph = _revise(client, auth_headers, family, body).json()

    assert graph["decision"]["status"] == "active"
    assert graph["assumptions"][0]["state"] == "challenged"


def test_reworded_claim_drops_unverified_anchor_dates(client, auth_headers, family) -> None:
    assumption_id = family["assumptions"][0]["id"]
    body = {
        **REVISE,
        "patch": {
            "assumption_updates": [{"id": assumption_id, "claim": "Presentation is on Saturday"}]
        },
        "idempotency_key": "reword-0001",
    }
    _revise(client, auth_headers, family, body)

    impact = _post(client, auth_headers, "/events", _move("2026-10-18", n=5)).json()["impact"]

    assert impact["certainty"] == "possible_change"


# --- archive and delete -----------------------------------------------------------------------


def test_archive_closes_reviews_and_stops_matching(client, auth_headers, family) -> None:
    _post(client, auth_headers, "/events", _change())
    path = f"/decisions/{family['decision']['id']}/archive"

    graph = _post(client, auth_headers, path, {"confirmation": True}).json()

    assert graph["decision"]["status"] == "archived"
    assert graph["decision"]["current_version"] == 2
    assert _open_alerts(client, auth_headers) == []
    assert _post(client, auth_headers, path, {"confirmation": True}).json() == graph
    later = _move("2026-10-18", old="2026-10-16", n=6)
    assert _post(client, auth_headers, "/events", later).json()["impact"]["status"] == "no_impact"
    revise = _revise(client, auth_headers, family, REVISE | {"expected_version": 2})
    assert revise.json()["error"]["code"] == "decision_archived"
    timeline = _get(client, auth_headers, f"/decisions/{family['decision']['id']}/timeline")
    assert timeline["entries"][-2]["kind"] == "decision_archived"


def test_delete_requires_confirmation(client, auth_headers, family) -> None:
    response = client.delete(
        f"/api/v1/decisions/{family['decision']['id']}?confirm=false", headers=auth_headers
    )
    assert response.status_code == 422


def test_delete_removes_the_decision_and_its_quotes(
    client, auth_headers, family, sqlite_engine: Engine
) -> None:
    change = _change()
    event = _post(client, auth_headers, "/events", change).json()
    _revise(client, auth_headers, family, REVISE)
    decision_id = family["decision"]["id"]

    response = client.delete(f"/api/v1/decisions/{decision_id}?confirm=true", headers=auth_headers)

    assert response.status_code == 204
    assert client.get(f"/api/v1/decisions/{decision_id}", headers=auth_headers).status_code == 404
    assert _get(client, auth_headers, "/graph") == {"nodes": [], "edges": []}
    assert _get(client, auth_headers, "/alerts?state=resolved")["items"] == []
    with Session(sqlite_engine) as session:
        excerpts = list(session.scalars(select(Evidence.excerpt)))
    assert excerpts == [change["excerpt"]]  # only the event's own record remains
    replay = _post(client, auth_headers, "/events", change).json()
    assert replay["deduplicated"] is True and replay["event_id"] == event["event_id"]
    assert replay["impact"]["review_decision_ids"] == []
    assert "Visit parents" not in replay["impact"]["explanation"]
