from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, StringConstraints

from app.schemas.common import Certainty, ContractModel, IdempotencyKey, NodeKind, Severity
from app.schemas.decision import Evidence
from app.schemas.event import Impact


class ImpactedNode(ContractModel):
    kind: NodeKind
    id: UUID
    label: str


class ReviewAlert(ContractModel):
    id: UUID
    decision_id: UUID
    decision_title: str
    event_id: UUID
    state: Literal["open", "acknowledged", "dismissed", "resolved"]
    severity: Severity
    certainty: Certainty
    reason: str
    original_evidence: Evidence
    new_evidence: Evidence
    impacted: list[ImpactedNode]
    created_at: AwareDatetime
    updated_at: AwareDatetime


class AlertList(ContractModel):
    items: list[ReviewAlert]


class DismissRequest(ContractModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    idempotency_key: IdempotencyKey


class EventImpact(ContractModel):
    """An event's recorded impact plus the current state of the alerts it opened."""

    event_id: UUID
    impact: Impact
    alerts: list[ReviewAlert]
