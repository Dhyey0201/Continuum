import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401 — registers every table on Base.metadata
from app.config import Settings, get_settings
from app.db import Base, get_engine
from app.main import create_app

TEST_TOKEN = "test-token"


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, app_env="test", demo_api_token=TEST_TOKEN)


@pytest.fixture
def sqlite_engine() -> Engine:
    """In-memory database with every table, for unit tests that touch persistence."""
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    # SQLite ignores foreign keys unless asked; enforce them like PostgreSQL does.
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def client(settings: Settings, sqlite_engine: Engine) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_engine] = lambda: sqlite_engine
    return TestClient(app)


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TEST_TOKEN}"}
