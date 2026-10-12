import pytest
from fastapi.testclient import TestClient

from app.config import PLACEHOLDER_SECRET, Settings, get_settings

PROTECTED = [
    ("get", "/api/v1/decisions"),
    ("get", "/api/v1/alerts"),
    ("get", "/api/v1/graph"),
    ("get", "/api/v1/decisions/de000000-0000-4000-8000-000000000001"),
]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_missing_token_is_401_envelope(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_wrong_token_is_401(client: TestClient) -> None:
    response = client.get("/api/v1/decisions", headers={"Authorization": "Bearer nope"})
    assert response.status_code == 401


def test_placeholder_token_is_never_accepted(client: TestClient) -> None:
    placeholder = Settings(_env_file=None, app_env="test", demo_api_token=PLACEHOLDER_SECRET)
    client.app.dependency_overrides[get_settings] = lambda: placeholder
    headers = {"Authorization": f"Bearer {placeholder.demo_api_token}"}
    assert client.get("/api/v1/decisions", headers=headers).status_code == 401


def test_authorized_stub_is_501_envelope(client: TestClient, auth_headers: dict) -> None:
    response = client.get("/api/v1/decisions", headers=auth_headers)
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "not_implemented"


def test_invalid_body_is_422_envelope(client: TestClient, auth_headers: dict) -> None:
    response = client.post(
        "/api/v1/decisions/extract", json={"text": "", "timezone": "UTC"}, headers=auth_headers
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_demo_reset_hidden_outside_demo_mode(client: TestClient) -> None:
    response = client.post("/api/v1/demo/reset", json={"scenario": "family-trip"})
    assert response.status_code == 404


def test_demo_reset_requires_key(client: TestClient, settings: Settings) -> None:
    demo = settings.model_copy(update={"demo_mode": True, "demo_reset_key": "local-demo-key"})
    client.app.dependency_overrides[get_settings] = lambda: demo
    body = {"scenario": "family-trip"}
    assert client.post("/api/v1/demo/reset", json=body).status_code == 403
    wrong = client.post("/api/v1/demo/reset", json=body, headers={"X-Demo-Key": "guess"})
    assert wrong.status_code == 403
    ok = client.post("/api/v1/demo/reset", json=body, headers={"X-Demo-Key": "local-demo-key"})
    assert ok.status_code == 501
