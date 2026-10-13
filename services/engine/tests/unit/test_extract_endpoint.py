from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select

from app.models import Decision, ExtractionRun
from app.services.demo_extractions import FAMILY_TRIP_TEXT

URL = "/api/v1/decisions/extract"


def test_extract_returns_labelled_demo_proposal_in_test_env(
    client: TestClient, auth_headers: dict, sqlite_engine: Engine
) -> None:
    body = {"text": FAMILY_TRIP_TEXT, "timezone": "America/Phoenix"}
    response = client.post(URL, json=body, headers=auth_headers)

    assert response.status_code == 200
    proposal = response.json()
    assert proposal["extraction"] == {"mode": "deterministic_demo", "model_id": None}
    assert proposal["decision"]["title"] == "Visit parents Saturday"
    with sqlite_engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(ExtractionRun)) == 1
        assert conn.scalar(select(func.count()).select_from(Decision)) == 0  # nothing saved


def test_unscripted_text_without_bedrock_is_503_envelope(
    client: TestClient, auth_headers: dict
) -> None:
    body = {"text": "I'll call the dentist tomorrow.", "timezone": "America/Phoenix"}
    response = client.post(URL, json=body, headers=auth_headers)

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "extraction_unavailable"
    assert "dentist" not in error["message"]


def test_extract_requires_auth(client: TestClient) -> None:
    response = client.post(URL, json={"text": FAMILY_TRIP_TEXT, "timezone": "America/Phoenix"})
    assert response.status_code == 401


def test_extract_rejects_unknown_timezone(client: TestClient, auth_headers: dict) -> None:
    body = {"text": FAMILY_TRIP_TEXT, "timezone": "Mars/Olympus"}
    assert client.post(URL, json=body, headers=auth_headers).status_code == 422
