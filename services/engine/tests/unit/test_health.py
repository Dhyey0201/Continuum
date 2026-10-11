from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.db import get_engine


def test_healthz_ok(client: TestClient) -> None:
    response = client.get("/api/v1/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]


def test_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/api/v1/healthz", headers={"X-Request-ID": "abc123"})
    assert response.headers["X-Request-ID"] == "abc123"


def test_readyz_reports_database_and_flags(client: TestClient) -> None:
    response = client.get("/api/v1/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"
    assert body["config"]["bedrock_enabled"] is False


def test_readyz_503_when_database_unreachable(client: TestClient) -> None:
    unreachable = create_engine(
        "postgresql+psycopg://nobody:nothing@127.0.0.1:1/none?connect_timeout=1"
    )
    client.app.dependency_overrides[get_engine] = lambda: unreachable
    response = client.get("/api/v1/readyz")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "unavailable"


def test_readyz_never_leaks_secrets(client: TestClient) -> None:
    text = client.get("/api/v1/readyz").text
    assert "test-token" not in text
    assert "postgresql" not in text


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "http_404"
    assert error["request_id"] == response.headers["X-Request-ID"]
