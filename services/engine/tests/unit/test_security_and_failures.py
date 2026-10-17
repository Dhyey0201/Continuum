"""Hardening: two real accounts, failed writes that must leave nothing behind, request limits
and response headers.

Failures are injected at the database write itself (a mapper `before_insert` hook raising
the error a full disk or dropped connection would), after earlier rows of the same
transaction were already flushed, so a partial save would be visible if it happened.
"""

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.contracts_export import CONTRACTS_DIR
from app.db import get_engine
from app.limits import RateLimiter
from app.main import create_app
from app.models import (
    Assumption,
    Decision,
    Event,
    Evidence,
    IdempotencyRecord,
    ReviewAlert,
    Revision,
)
from tests.conftest import TEST_TOKEN

STEPS = {
    s["id"]: s
    for s in json.loads((CONTRACTS_DIR / "fixtures" / "family-trip.json").read_text())["steps"]
}
CONFIRM = STEPS["confirm"]["request"]["body"]
EXTRACT = STEPS["extract"]["request"]["body"]
FIXTURE_GRAPH = STEPS["confirm"]["response"]["body"]
REVISE = STEPS["revise"]["request"]["body"]

OTHER_TOKEN = "other-owner-token"
OTHER_OWNER = uuid.UUID("00000000-0000-4000-8000-0000000000bb")


@contextmanager
def _client(engine: Engine, **overrides) -> Iterator[TestClient]:
    settings = Settings(
        **{"_env_file": None, "app_env": "test", "demo_api_token": TEST_TOKEN} | overrides
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_engine] = lambda: engine
    # Return the 500 envelope the way a real server does instead of re-raising in the test;
    # entering the client runs the lifespan, which the MCP session manager needs.
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def _headers(token: str = TEST_TOKEN) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def me(sqlite_engine: Engine) -> Iterator[TestClient]:
    with _client(sqlite_engine) as client:
        yield client


@pytest.fixture
def other(sqlite_engine: Engine) -> Iterator[TestClient]:
    """A second, separately authenticated account on the same database."""
    with _client(sqlite_engine, demo_api_token=OTHER_TOKEN, demo_owner_id=OTHER_OWNER) as client:
        yield client


@pytest.fixture
def family(me: TestClient) -> dict:
    response = me.post("/api/v1/decisions", json=CONFIRM, headers=_headers())
    assert response.status_code == 201
    return response.json()


def _change(n: int = 1) -> dict:
    body = STEPS["change"]["request"]["body"]
    return body | {
        "event_time": datetime.now(UTC).isoformat(),
        "source_event_id": f"hardening-{n}",
        "idempotency_key": f"hardening-key-{n:04d}",
    }


def _revise_body(family: dict, key: str = "hardening-revise-0001") -> dict:
    text = json.dumps(REVISE | {"idempotency_key": key})
    for kind in ("assumptions", "commitments"):
        for want, got in zip(FIXTURE_GRAPH[kind], family[kind], strict=False):
            text = text.replace(want["id"], got["id"])
    return json.loads(text)


def _count(engine: Engine, model, *where) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model).where(*where))


@contextmanager
def failing_insert(model) -> Iterator[None]:
    """Make every INSERT of `model` fail the way a lost connection or full disk would."""

    def fail(*_):
        raise OperationalError("INSERT", {}, Exception("simulated storage failure"))

    event.listen(model, "before_insert", fail)
    try:
        yield
    finally:
        event.remove(model, "before_insert", fail)


# --- two accounts ----------------------------------------------------------------------------


def test_another_account_can_neither_see_nor_change_my_records(
    me: TestClient, other: TestClient, family: dict
) -> None:
    alert_id = me.post("/api/v1/events", json=_change(), headers=_headers()).json()["impact"][
        "alert_ids"
    ][0]
    decision_id = family["decision"]["id"]
    them = _headers(OTHER_TOKEN)
    before = me.get(f"/api/v1/decisions/{decision_id}", headers=_headers()).json()

    reads = [
        f"/api/v1/decisions/{decision_id}",
        f"/api/v1/decisions/{decision_id}/timeline",
        f"/api/v1/graph?decision_id={decision_id}",
    ]
    for path in reads:
        response = other.get(path, headers=them)
        assert response.status_code == 404, path
        assert decision_id not in response.text
    assert other.get("/api/v1/decisions", headers=them).json()["items"] == []
    assert other.get("/api/v1/alerts", headers=them).json()["items"] == []
    assert other.get("/api/v1/graph", headers=them).json() == {"nodes": [], "edges": []}

    base = f"/api/v1/decisions/{decision_id}"
    writes = [
        other.post(f"{base}/revise", json=_revise_body(family), headers=them),
        other.post(f"{base}/archive", json={"confirmation": True}, headers=them),
        other.delete(f"{base}?confirm=true", headers=them),
        other.post(
            f"/api/v1/alerts/{alert_id}/dismiss",
            json={"reason": "Not mine to dismiss.", "idempotency_key": "other-dismiss-0001"},
            headers=them,
        ),
    ]
    assert [w.status_code for w in writes] == [404, 404, 404, 404]

    after = me.get(f"/api/v1/decisions/{decision_id}", headers=_headers()).json()
    assert after == before
    still_open = me.get("/api/v1/alerts?state=open", headers=_headers()).json()["items"]
    assert [a["id"] for a in still_open] == [alert_id]


def test_reusing_my_idempotency_key_in_another_account_does_not_replay_my_result(
    me: TestClient, other: TestClient, family: dict
) -> None:
    mine = me.post("/api/v1/events", json=_change(), headers=_headers()).json()

    theirs = other.post("/api/v1/events", json=_change(), headers=_headers(OTHER_TOKEN)).json()

    assert theirs["event_id"] != mine["event_id"]
    assert theirs["deduplicated"] is False
    assert theirs["impact"]["alert_ids"] == []


# --- failed writes leave nothing behind --------------------------------------------------------


def test_event_whose_alert_cannot_be_saved_leaves_no_trace(
    me: TestClient, family: dict, sqlite_engine: Engine
) -> None:
    evidence_before = _count(sqlite_engine, Evidence)
    change = _change()

    with failing_insert(ReviewAlert):
        response = me.post("/api/v1/events", json=change, headers=_headers())

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "simulated" not in response.text and "INSERT" not in response.text
    assert _count(sqlite_engine, Event) == 0
    assert _count(sqlite_engine, ReviewAlert) == 0
    assert _count(sqlite_engine, Evidence) == evidence_before
    key = IdempotencyRecord.key == change["idempotency_key"]
    assert _count(sqlite_engine, IdempotencyRecord, key) == 0
    graph = me.get(f"/api/v1/decisions/{family['decision']['id']}", headers=_headers()).json()
    assert graph["decision"]["status"] == "active"
    assert graph["assumptions"][0]["state"] == "active"

    retry = me.post("/api/v1/events", json=change, headers=_headers())

    assert retry.status_code == 200
    assert retry.json()["deduplicated"] is False
    assert len(retry.json()["impact"]["alert_ids"]) == 1
    assert _count(sqlite_engine, Event) == 1


def test_revision_that_cannot_be_saved_keeps_the_current_version(
    me: TestClient, family: dict, sqlite_engine: Engine
) -> None:
    me.post("/api/v1/events", json=_change(), headers=_headers())
    decision_id = family["decision"]["id"]
    path = f"/api/v1/decisions/{decision_id}/revise"
    before = me.get(f"/api/v1/decisions/{decision_id}", headers=_headers()).json()
    body = _revise_body(family)

    with failing_insert(Revision):
        response = me.post(path, json=body, headers=_headers())

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    after = me.get(f"/api/v1/decisions/{decision_id}", headers=_headers()).json()
    assert after == before  # same version, title, alerts, commitments and evidence
    assert _count(sqlite_engine, Revision) == 0
    with Session(sqlite_engine) as session:
        assert session.get(Decision, uuid.UUID(decision_id)).current_version == 1

    retry = me.post(path, json=body, headers=_headers())

    assert retry.status_code == 200
    assert retry.json()["decision"]["current_version"] == 2
    assert _count(sqlite_engine, Revision) == 1


def test_confirm_that_cannot_be_saved_stores_no_partial_graph(
    me: TestClient, sqlite_engine: Engine
) -> None:
    with failing_insert(Assumption):
        response = me.post("/api/v1/decisions", json=CONFIRM, headers=_headers())

    assert response.status_code == 500
    assert _count(sqlite_engine, Decision) == 0
    assert _count(sqlite_engine, Evidence) == 0
    assert me.post("/api/v1/decisions", json=CONFIRM, headers=_headers()).status_code == 201


# --- request limits --------------------------------------------------------------------------


def test_oversized_body_is_refused_before_any_route_runs(sqlite_engine: Engine) -> None:
    big = CONFIRM | {"idempotency_key": "too-big-0001", "padding": "x" * 2000}

    with _client(sqlite_engine, max_request_bytes=1024) as client:
        response = client.post("/api/v1/decisions", json=big, headers=_headers())

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
    assert response.headers["X-Request-ID"] == response.json()["error"]["request_id"]
    assert _count(sqlite_engine, Decision) == 0


def test_oversized_body_without_a_length_is_refused_while_streaming(
    sqlite_engine: Engine,
) -> None:
    def chunks():
        for _ in range(4):
            yield b"x" * 512

    with _client(sqlite_engine, max_request_bytes=1024) as client:
        response = client.post(
            "/api/v1/decisions",
            content=chunks(),
            headers=_headers() | {"Content-Type": "application/json"},
        )

    assert response.status_code == 413


def test_oversized_mcp_message_is_refused(sqlite_engine: Engine) -> None:
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"x": "y" * 2000}}

    with _client(sqlite_engine, max_request_bytes=1024) as client:
        response = client.post(
            "/mcp",
            json=message,
            headers=_headers() | {"Accept": "application/json, text/event-stream"},
        )

    assert response.status_code == 413


def test_normal_requests_fit_the_default_limit(me: TestClient) -> None:
    assert Settings(_env_file=None).max_request_bytes == 64 * 1024
    assert me.post("/api/v1/decisions", json=CONFIRM, headers=_headers()).status_code == 201


def test_extraction_is_rate_limited_per_account(sqlite_engine: Engine) -> None:
    with _client(sqlite_engine, extract_rate_per_minute=2) as client:
        responses = [
            client.post("/api/v1/decisions/extract", json=EXTRACT, headers=_headers())
            for _ in range(3)
        ]
    with _client(
        sqlite_engine,
        extract_rate_per_minute=2,
        demo_api_token=OTHER_TOKEN,
        demo_owner_id=OTHER_OWNER,
    ) as other:
        theirs = other.post(
            "/api/v1/decisions/extract", json=EXTRACT, headers=_headers(OTHER_TOKEN)
        )

    assert [r.status_code for r in responses] == [200, 200, 429], responses[0].text
    limited = responses[-1]
    assert limited.json()["error"]["code"] == "rate_limited"
    assert int(limited.headers["Retry-After"]) >= 1
    assert theirs.status_code == 200


def test_invalid_extract_requests_do_not_spend_the_budget(sqlite_engine: Engine) -> None:
    bad = EXTRACT | {"timezone": "Not/AZone"}

    with _client(sqlite_engine, extract_rate_per_minute=1) as client:
        invalid = client.post("/api/v1/decisions/extract", json=bad, headers=_headers())
        valid = client.post("/api/v1/decisions/extract", json=EXTRACT, headers=_headers())

    assert (invalid.status_code, valid.status_code) == (422, 200)


def test_rate_limiter_window_slides() -> None:
    now = [0.0]
    limiter = RateLimiter(2, window=60, clock=lambda: now[0])

    assert limiter.hit("a") is None and limiter.hit("a") is None
    assert limiter.hit("a") == 60
    now[0] = 30
    assert limiter.hit("a") == 30
    assert limiter.hit("b") is None
    now[0] = 60
    assert limiter.hit("a") is None
    assert RateLimiter(0).hit("a") is None


# --- response headers ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/api/v1/healthz"), ("GET", "/api/v1/alerts"), ("POST", "/mcp")],
)
def test_every_response_carries_security_headers(me: TestClient, method: str, path: str) -> None:
    response = me.request(method, path, headers=_headers(), json={} if method == "POST" else None)

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    assert "Strict-Transport-Security" not in response.headers


def test_production_adds_hsts(sqlite_engine: Engine) -> None:
    with _client(sqlite_engine, app_env="production", demo_api_token="p" * 40) as client:
        response = client.get("/api/v1/healthz")

    assert response.headers["Strict-Transport-Security"].startswith("max-age=")


def test_unauthenticated_mcp_request_echoes_its_request_id(me: TestClient) -> None:
    response = me.post("/mcp", json={}, headers={"X-Request-ID": "trace-me-123"})

    assert response.status_code == 401
    assert response.json()["error"]["request_id"] == "trace-me-123"
