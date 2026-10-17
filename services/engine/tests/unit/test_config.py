import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.fixture(autouse=True)
def _isolate_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings read env vars (e.g. CI sets DEMO_API_TOKEN); tests must not depend on them."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def test_origins_parsed_from_comma_string() -> None:
    settings = Settings(_env_file=None, api_allowed_origins="http://a.test, http://b.test")
    assert settings.api_allowed_origins == ["http://a.test", "http://b.test"]


def test_demo_mode_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="DEMO_MODE"):
        Settings(_env_file=None, app_env="production", demo_mode=True, demo_api_token="x")


def test_placeholder_token_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="DEMO_API_TOKEN"):
        Settings(_env_file=None, app_env="production")


def test_bedrock_requires_model_id() -> None:
    with pytest.raises(ValidationError, match="BEDROCK_MODEL_ID"):
        Settings(_env_file=None, bedrock_enabled=True)


def test_short_token_refused_in_production() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(_env_file=None, app_env="production", demo_api_token="short-but-not-placeholder")


@pytest.mark.parametrize(
    "override",
    [
        {"api_allowed_origins": "*"},
        {"mcp_allowed_origins": "https://*.example.test"},
        {"mcp_allowed_hosts": "*"},
    ],
)
def test_wildcards_refused_in_production(override: dict) -> None:
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(_env_file=None, app_env="production", demo_api_token="t" * 40, **override)


def test_production_accepts_a_long_token_and_explicit_hosts() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        demo_api_token="t" * 40,
        mcp_allowed_hosts="continuum.example.test",
        api_allowed_origins="https://continuum.example.test",
    )
    assert settings.mcp_allowed_hosts == ["continuum.example.test"]
