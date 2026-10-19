"""The real engine, run against the scenario fixtures, returns what the fixtures promise.

Seeded state must match exactly. Later steps create rows with fresh IDs and timestamps,
and their prose (alert reasons, timeline summaries) is the engine's own template rather
than the fixture's hand-written copy, so those steps are compared after normalizing IDs by
first appearance and blanking timestamps and prose.
"""

import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.contracts_export import CONTRACTS_DIR

DEMO_KEY = "fixture-demo-key"
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TIMESTAMPS = {"created_at", "updated_at", "captured_at", "at"}
PROSE = {"reason", "explanation", "summary"}


def _fixture(name: str) -> dict[str, dict]:
    steps = json.loads((CONTRACTS_DIR / "fixtures" / f"{name}.json").read_text())["steps"]
    return {step["id"]: step for step in steps}


def _call(client: TestClient, step: dict, headers: dict) -> Any:
    request = step["request"]
    response = client.request(
        request["method"], request["path"], json=request.get("body"), headers=headers
    )
    assert response.status_code == step["response"]["status"], response.text
    return response.json()


def _normalize(value: Any, ids: dict[str, str] | None = None, key: str = "") -> Any:
    """Rename UUIDs by first appearance and blank timestamps and prose, for shape comparison."""
    ids = {} if ids is None else ids
    if isinstance(value, dict):
        return {k: _normalize(v, ids, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize(v, ids, key) for v in value]
    if key in TIMESTAMPS:
        return "<ts>"
    if key in PROSE:
        return "<text>"
    if isinstance(value, str):
        # Also inside strings such as "commitments[<id>].due_at" or "evidence:<id>:<id>".
        return UUID_RE.sub(lambda m: ids.setdefault(m[0], f"<id{len(ids)}>"), value)
    return value


@pytest.fixture
def demo(client: TestClient, settings: Settings) -> TestClient:
    demo_settings = settings.model_copy(update={"demo_mode": True, "demo_reset_key": DEMO_KEY})
    client.app.dependency_overrides[get_settings] = lambda: demo_settings
    return client


def _reset(client: TestClient, scenario: str) -> None:
    response = client.post(
        "/api/v1/demo/reset", json={"scenario": scenario}, headers={"X-Demo-Key": DEMO_KEY}
    )
    assert response.status_code == 204, response.text


@pytest.mark.parametrize("scenario", ["family-trip", "study-deadline", "negative-unrelated-event"])
def test_reset_seeds_exactly_the_confirmed_fixture(
    demo: TestClient, auth_headers: dict, scenario: str
) -> None:
    _reset(demo, scenario)
    expected = _fixture(scenario)["confirm"]["response"]["body"]
    decision_id = expected["decision"]["id"]

    got = demo.get(f"/api/v1/decisions/{decision_id}", headers=auth_headers)

    assert got.status_code == 200
    assert got.json() == expected


def test_list_after_reset_matches_fixture(demo: TestClient, auth_headers: dict) -> None:
    _reset(demo, "family-trip")
    step = _fixture("family-trip")["list-before"]
    assert _call(demo, step, auth_headers) == step["response"]["body"]


def test_reset_replaces_previous_scenario(demo: TestClient, auth_headers: dict) -> None:
    _reset(demo, "family-trip")
    _reset(demo, "study-deadline")
    items = demo.get("/api/v1/decisions", headers=auth_headers).json()["items"]
    assert [item["title"] for item in items] == ["Finish essay draft by Wednesday night"]


def test_reset_to_empty_leaves_no_decisions_or_reviews(
    demo: TestClient, auth_headers: dict
) -> None:
    _reset(demo, "family-trip")
    _reset(demo, "empty")
    assert demo.get("/api/v1/decisions", headers=auth_headers).json()["items"] == []
    assert demo.get("/api/v1/alerts", headers=auth_headers).json()["items"] == []


@pytest.mark.parametrize("scenario", ["family-trip", "study-deadline"])
def test_confirm_returns_fixture_shape(
    client: TestClient, auth_headers: dict, scenario: str
) -> None:
    step = _fixture(scenario)["confirm"]
    got = _call(client, step, auth_headers)
    assert _normalize(got) == _normalize(step["response"]["body"])


@pytest.mark.parametrize("scenario", ["family-trip", "study-deadline", "negative-unrelated-event"])
def test_change_event_impacts_the_fixture_nodes(
    demo: TestClient, auth_headers: dict, scenario: str
) -> None:
    _reset(demo, scenario)
    step = _fixture(scenario)["change"]
    expected = step["response"]["body"]["impact"]

    impact = _call(demo, step, auth_headers)["impact"]

    for field in (
        "candidate_assumption_ids",
        "review_decision_ids",
        "review_commitment_ids",
        "status",
        "certainty",
    ):
        assert impact[field] == expected[field], field
    assert impact["evidence_refs"][:-1] == expected["evidence_refs"][:-1]
    assert len(impact["alert_ids"]) == len(expected["alert_ids"])
    if scenario == "negative-unrelated-event":
        assert impact["explanation"] == expected["explanation"]


def test_change_replay_is_deduplicated(demo: TestClient, auth_headers: dict) -> None:
    _reset(demo, "family-trip")
    steps = _fixture("family-trip")
    first = _call(demo, steps["change"], auth_headers)
    replay = _call(demo, steps["change-replay"], auth_headers)

    assert first["deduplicated"] is False
    assert replay["deduplicated"] is True
    assert replay["event_id"] == first["event_id"]
    assert replay["impact"] == first["impact"]


def test_event_evidence_is_linked_to_the_matched_assumption(
    demo: TestClient, auth_headers: dict
) -> None:
    _reset(demo, "family-trip")
    steps = _fixture("family-trip")
    event_evidence = _call(demo, steps["change"], auth_headers)["impact"]["evidence_refs"][-1]
    expected = steps["decision-needs-review"]["response"]["body"]

    graph = demo.get(f"/api/v1/decisions/{expected['decision']['id']}", headers=auth_headers).json()

    assumption = graph["assumptions"][0]
    assert assumption["evidence_ids"][0] == expected["assumptions"][0]["evidence_ids"][0]
    assert assumption["evidence_ids"][1] == event_evidence
    new = next(e for e in graph["evidence"] if e["id"] == event_evidence)
    fixture_new = next(e for e in expected["evidence"] if e["event_id"])
    assert {k: v for k, v in new.items() if k not in {"id", "event_id"}} == {
        k: v for k, v in fixture_new.items() if k not in {"id", "event_id"}
    }


def _journey(client: TestClient, headers: dict, scenario: str, step_ids: list[str]) -> None:
    """Run fixture steps in order; each response must match the fixture's after normalizing.

    One ID map spans the whole journey, so an ID must refer to the same thing in every step.
    """
    steps = _fixture(scenario)
    got_ids: dict[str, str] = {}
    want_ids: dict[str, str] = {}
    for step_id in step_ids:
        step = steps[step_id]
        request = step["request"]
        path = request["path"]
        for fixture_id, real_id in _aliases(got_ids, want_ids).items():
            path = path.replace(fixture_id, real_id)
        response = client.request(
            request["method"], path, json=request.get("body"), headers=headers
        )
        assert response.status_code == step["response"]["status"], (step_id, response.text)
        got = _normalize(response.json(), got_ids)
        want = _normalize(step["response"]["body"], want_ids)
        assert got == want, step_id


def _aliases(got_ids: dict[str, str], want_ids: dict[str, str]) -> dict[str, str]:
    """Fixture ID -> real ID, paired by order of first appearance."""
    real = {alias: uuid for uuid, alias in got_ids.items()}
    return {uuid: real[alias] for uuid, alias in want_ids.items() if alias in real}


FAMILY_JOURNEY = [
    "list-before", "change", "change-replay", "alerts", "decision-needs-review", "revise",
    "timeline", "graph", "alerts-after",
]  # fmt: skip


def test_family_trip_journey_matches_fixture(demo: TestClient, auth_headers: dict) -> None:
    _reset(demo, "family-trip")
    _journey(demo, auth_headers, "family-trip", FAMILY_JOURNEY)


def test_study_deadline_journey_matches_fixture(demo: TestClient, auth_headers: dict) -> None:
    _reset(demo, "study-deadline")
    _journey(demo, auth_headers, "study-deadline", ["change", "alerts", "dismiss"])


def test_negative_event_raises_no_alert(demo: TestClient, auth_headers: dict) -> None:
    _reset(demo, "negative-unrelated-event")
    _journey(demo, auth_headers, "negative-unrelated-event", ["change", "alerts"])
