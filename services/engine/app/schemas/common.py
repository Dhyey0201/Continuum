from enum import StrEnum
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

SCHEMA_VERSION = "1.0"

IdempotencyKey = Annotated[
    str, StringConstraints(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ContractModel(BaseModel):
    """Base for every contract model: unknown fields are rejected, not ignored."""

    model_config = ConfigDict(extra="forbid")


class DecisionStatus(StrEnum):
    ACTIVE = "active"
    NEEDS_REVIEW = "needs_review"
    REVISED = "revised"
    ARCHIVED = "archived"


class AssumptionState(StrEnum):
    ACTIVE = "active"
    CHALLENGED = "challenged"
    INVALIDATED = "invalidated"
    RESTORED = "restored"
    UNKNOWN = "unknown"


class CommitmentStatus(StrEnum):
    PENDING = "pending"
    DONE = "done"
    CANCELLED = "cancelled"


class Importance(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Relation(StrEnum):
    """`A DEPENDS_ON B` means A may need review when B changes."""

    DEPENDS_ON = "DEPENDS_ON"
    MOTIVATES = "MOTIVATES"
    REQUIRES = "REQUIRES"
    AFFECTS = "AFFECTS"


class NodeKind(StrEnum):
    DECISION = "decision"
    ASSUMPTION = "assumption"
    COMMITMENT = "commitment"
    EVIDENCE = "evidence"


class EdgeStatus(StrEnum):
    STATED = "stated"  # supported by a quote from the user
    CONFIRMED = "confirmed"  # user explicitly confirmed the relationship
    SUGGESTED = "suggested"  # proposed, not yet confirmed; never drives alerts


class SourceType(StrEnum):
    USER_CONVERSATION = "user_conversation"
    USER_CONFIRMATION = "user_confirmation"
    MOCK_CALENDAR = "mock_calendar"


class TrustTier(StrEnum):
    USER_STATED = "user_stated"
    USER_CONFIRMED = "user_confirmed"
    CONNECTED_SOURCE = "connected_source"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Certainty(StrEnum):
    VERIFIED_CHANGE = "verified_change"
    POSSIBLE_CHANGE = "possible_change"
    NONE = "none"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class TextSpan(ContractModel):
    """Character offsets [start, end) into the source text."""

    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end <= self.start:
            raise ValueError("span end must be greater than start")
        return self


class EvidenceSpan(TextSpan):
    """A quoted span; `text` must equal source_text[start:end]."""

    text: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def _length_matches(self) -> Self:
        if len(self.text) != self.end - self.start:
            raise ValueError("span text length does not match its offsets")
        return self


class ErrorBody(ContractModel):
    code: str
    message: str
    request_id: str | None


class ErrorEnvelope(ContractModel):
    error: ErrorBody


class Ref(ContractModel):
    kind: NodeKind
    id: UUID
