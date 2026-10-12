import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.db import get_engine
from app.main import create_app

TEST_TOKEN = "test-token"


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, app_env="test", demo_api_token=TEST_TOKEN)


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app = create_app(settings)
    engine = create_engine("sqlite://", poolclass=StaticPool)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_engine] = lambda: engine
    return TestClient(app)


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TEST_TOKEN}"}
