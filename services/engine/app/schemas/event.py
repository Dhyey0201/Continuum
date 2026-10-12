from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints

from app.schemas.common import (
    Certainty,
    ContractModel,
    IdempotencyKey,
    LongText,
    ShortText,
    SourceType,
)


class Fact(ContractModel):
    """One normalized change, e.g. presentation.date 2026-10-16 -> 2026-10-17."""

    field: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+(\.[a-z0-9_]+)*$", max_length=100)]
    subject: ShortText = Field(description="Human label of the thing that changed")
    old: Annotated[str, StringConstraints(max_length=200)] | None
    new: Annotated[str, StringConstraints(max_length=200)] | None


class EventRequest(ContractModel):
    """A change reported by the user or an authorized source. Content is untrusted data."""

    source: Literal[SourceType.USER_CONVERSATION, SourceType.MOCK_CALENDAR]
    source_event_id: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    source_version: int = Field(default=1, ge=1)
    event_time: AwareDatetime
    excerpt: LongText = Field(description="Verbatim statement or event text used as evidence")
    facts: list[Fact] = Field(min_length=1, max_length=10)
    idempotency_key: IdempotencyKey


class Impact(ContractModel):
    candidate_assumption_ids: list[UUID]
    review_decision_ids: list[UUID]
    review_commitment_ids: list[UUID]
    alert_ids: list[UUID]
    status: Literal["needs_review", "possible_change", "no_impact"]
    explanation: str
    evidence_refs: list[UUID]
    certainty: Certainty


class EventResult(ContractModel):
    event_id: UUID
    deduplicated: bool = Field(description="True when this event was already ingested")
    impact: Impact
