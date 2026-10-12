from datetime import date
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from app.schemas.common import (
    AssumptionState,
    CommitmentStatus,
    ContractModel,
    DecisionStatus,
    EdgeStatus,
    IdempotencyKey,
    Importance,
    NodeKind,
    Relation,
    ShortText,
    SourceType,
    TextSpan,
    TrustTier,
)


class Decision(ContractModel):
    id: UUID
    title: str
    intention: str | None
    status: DecisionStatus
    effective_date: date | None
    current_version: int = Field(ge=1)
    created_at: AwareDatetime
    updated_at: AwareDatetime


class Assumption(ContractModel):
    id: UUID
    decision_id: UUID
    claim: str
    valid_from: AwareDatetime | None
    valid_until: AwareDatetime | None
    state: AssumptionState
    importance: Importance
    evidence_ids: list[UUID]


class Commitment(ContractModel):
    id: UUID
    decision_id: UUID
    action: str
    due_at: AwareDatetime | None
    status: CommitmentStatus
    external_action: Literal[False] = Field(
        default=False, description="MVP commitments are app-owned only; nothing external runs"
    )


class Evidence(ContractModel):
    id: UUID
    source_type: SourceType
    source_ref: str | None = Field(description="e.g. calendar event id; null for conversation")
    excerpt: str
    captured_at: AwareDatetime
    claim_span: TextSpan | None
    trust_tier: TrustTier
    event_id: UUID | None


class Edge(ContractModel):
    id: UUID
    from_kind: NodeKind
    from_id: UUID
    relation: Relation
    to_kind: NodeKind
    to_id: UUID
    status: EdgeStatus
    provenance_evidence_id: UUID | None

    @model_validator(mode="after")
    def _grounded(self) -> Self:
        if self.status != EdgeStatus.SUGGESTED and self.provenance_evidence_id is None:
            raise ValueError("stated/confirmed edges must cite provenance evidence")
        return self


class DecisionGraph(ContractModel):
    decision: Decision
    assumptions: list[Assumption]
    commitments: list[Commitment]
    evidence: list[Evidence]
    edges: list[Edge]
    open_alert_ids: list[UUID]


class DecisionSummary(ContractModel):
    id: UUID
    title: str
    status: DecisionStatus
    effective_date: date | None
    next_due_at: AwareDatetime | None
    open_alert_count: int = Field(ge=0)
    current_version: int = Field(ge=1)
    updated_at: AwareDatetime


class DecisionList(ContractModel):
    items: list[DecisionSummary]
    next_cursor: str | None


class AssumptionUpdate(ContractModel):
    id: UUID
    claim: ShortText | None = None
    state: (
        Literal[AssumptionState.ACTIVE, AssumptionState.INVALIDATED, AssumptionState.RESTORED]
        | None
    ) = None


class CommitmentUpdate(ContractModel):
    id: UUID
    action: ShortText | None = None
    due_at: AwareDatetime | None = None
    status: CommitmentStatus | None = None


class NewCommitment(ContractModel):
    action: ShortText
    due_at: AwareDatetime | None = None


class RevisionPatch(ContractModel):
    title: ShortText | None = None
    intention: Annotated[str, StringConstraints(max_length=500)] | None = None
    effective_date: date | None = None
    assumption_updates: list[AssumptionUpdate] = Field(default_factory=list, max_length=5)
    commitment_updates: list[CommitmentUpdate] = Field(default_factory=list, max_length=5)
    new_commitments: list[NewCommitment] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        scalar_changed = bool(self.model_fields_set & {"title", "intention", "effective_date"})
        lists_changed = self.assumption_updates or self.commitment_updates or self.new_commitments
        if not (scalar_changed or lists_changed):
            raise ValueError("patch must change at least one field")
        return self


class ReviseRequest(ContractModel):
    expected_version: int = Field(ge=1)
    patch: RevisionPatch
    reason: Annotated[str, StringConstraints(max_length=2000)] | None = Field(
        default=None, description="The user's own words for the change; stored as evidence"
    )
    confirmation: Literal[True]
    idempotency_key: IdempotencyKey


class ArchiveRequest(ContractModel):
    confirmation: Literal[True]


class DiffEntry(ContractModel):
    field: str = Field(examples=["effective_date", "commitments[<id>].due_at"])
    old: Any
    new: Any


class Revision(ContractModel):
    id: UUID
    decision_id: UUID
    prior_version: int = Field(ge=1)
    new_version: int = Field(ge=2)
    diff: list[DiffEntry]
    changed_by: Literal["user"]
    reason_evidence_id: UUID | None
    created_at: AwareDatetime


TimelineKind = Literal[
    "decision_created",
    "evidence_added",
    "assumption_state_changed",
    "alert_opened",
    "alert_dismissed",
    "alert_resolved",
    "decision_revised",
    "decision_archived",
]


class TimelineEntry(ContractModel):
    at: AwareDatetime
    kind: TimelineKind
    version: int = Field(ge=1)
    summary: str
    evidence_ids: list[UUID]
    alert_id: UUID | None = None
    revision: Revision | None = None


class Timeline(ContractModel):
    decision_id: UUID
    current_version: int = Field(ge=1)
    entries: list[TimelineEntry]
