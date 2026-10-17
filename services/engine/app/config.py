from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Repo-root .env when running locally; Docker Compose injects variables directly.
REPO_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
PLACEHOLDER_SECRET = "REPLACE_WITH_GENERATED_SECRET"  # noqa: S105 — sentinel, not a secret
PLACEHOLDER_MODEL_ID = "SET_TO_ACTUALLY_ENABLED_MODEL_ID"
MIN_PRODUCTION_TOKEN_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT_ENV, extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    demo_mode: bool = False
    database_url: str = "postgresql+psycopg://continuum:local_only@localhost:5432/continuum"
    demo_api_token: str = PLACEHOLDER_SECRET
    # Single synthetic demo account; every request authenticated by the demo token acts as it.
    demo_owner_id: UUID = UUID("00000000-0000-4000-8000-00000000000a")
    demo_reset_key: str | None = None
    api_allowed_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # Host headers the MCP endpoint answers (DNS-rebinding protection). Add the public
    # hostname when deploying or tunnelling, e.g. "continuum.example.com".
    mcp_allowed_hosts: Annotated[list[str], NoDecode] = [
        "localhost:*", "127.0.0.1:*", "[::1]:*",
    ]  # fmt: skip
    # Browser origins allowed to call the MCP endpoint, besides API_ALLOWED_ORIGINS. The
    # default is the MCP Inspector's local UI. Requests without an Origin header are allowed.
    mcp_allowed_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:6274", "http://127.0.0.1:6274",
    ]  # fmt: skip
    aws_region: str = "us-west-2"
    bedrock_model_id: str | None = None
    bedrock_enabled: bool = False
    bedrock_timeout_seconds: float = Field(default=20.0, gt=0, le=60)
    bedrock_max_concurrency: int = Field(default=4, ge=1, le=16)
    # Largest request body accepted on any route, MCP included (0 disables the check).
    max_request_bytes: int = Field(default=64 * 1024, ge=0)
    # Drafts per owner per minute across REST extract and MCP propose; each may cost a
    # Bedrock call (0 disables the limit).
    extract_rate_per_minute: int = Field(default=20, ge=0)
    log_level: str = "INFO"

    @field_validator(
        "api_allowed_origins", "mcp_allowed_hosts", "mcp_allowed_origins", mode="before"
    )
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _check_production_safety(self) -> "Settings":
        if self.app_env == "production":
            if self.demo_mode:
                raise ValueError("DEMO_MODE must not be enabled when APP_ENV=production")
            if self.demo_api_token == PLACEHOLDER_SECRET:
                raise ValueError("DEMO_API_TOKEN must be set to a generated secret in production")
            if len(self.demo_api_token) < MIN_PRODUCTION_TOKEN_LENGTH:
                raise ValueError(
                    f"DEMO_API_TOKEN must be at least {MIN_PRODUCTION_TOKEN_LENGTH} characters "
                    "in production"
                )
            wildcards = [
                v for v in (*self.api_allowed_origins, *self.mcp_allowed_origins) if "*" in v
            ]
            if wildcards or "*" in self.mcp_allowed_hosts:
                raise ValueError("Wildcard origins or hosts are not allowed in production")
        if self.bedrock_enabled and self.bedrock_model_id in (None, "", PLACEHOLDER_MODEL_ID):
            raise ValueError("BEDROCK_MODEL_ID is required when BEDROCK_ENABLED=true")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
