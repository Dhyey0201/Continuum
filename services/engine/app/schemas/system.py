from typing import Literal

from pydantic import Field

from app.schemas.common import ContractModel


class Health(ContractModel):
    status: Literal["ok"]


class ReadinessChecks(ContractModel):
    database: Literal["ok", "unavailable"]


class ReadinessConfig(ContractModel):
    app_env: str
    demo_mode: bool
    bedrock_enabled: bool
    bedrock_model_configured: bool


class Readiness(ContractModel):
    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks
    config: ReadinessConfig


class DemoResetRequest(ContractModel):
    scenario: Literal["family-trip", "study-deadline", "negative-unrelated-event", "empty"] = Field(
        description='"empty" removes all demo data without seeding a decision'
    )
