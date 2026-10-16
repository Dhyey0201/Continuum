"""Review alerts: lookups, closing, and the API view. Every query is filtered by `owner_id`."""

import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assumption, Commitment, Decision, Evidence, ReviewAlert
from app.models.domain import AlertState
from app.repositories.decisions import evidence_to_api
from app.schemas.common import AssumptionState, DecisionStatus, NodeKind
from app.schemas.review import ImpactedNode
from app.schemas.review import ReviewAlert as ApiAlert
from app.services.ids import aware

_LABEL = {
    NodeKind.ASSUMPTION: (Assumption, "claim"),
    NodeKind.DECISION: (Decision, "title"),
    NodeKind.COMMITMENT: (Commitment, "action"),
}


def open_alerts(session: Session, owner_id: uuid.UUID, **where) -> list[ReviewAlert]:
    """Open alerts matching column filters such as `decision_id=` or `assumption_id=`."""
    query = select(ReviewAlert).where(
        ReviewAlert.owner_id == owner_id, ReviewAlert.state == AlertState.OPEN
    )
    for column, value in where.items():
        query = query.where(getattr(ReviewAlert, column) == value)
    return list(session.scalars(query.order_by(ReviewAlert.created_at, ReviewAlert.id)))


def close(
    alerts: Iterable[ReviewAlert],
    *,
    state: AlertState,
    now: datetime,
    note: str | None = None,
    evidence_id: uuid.UUID | None = None,
    dismiss_reason: str | None = None,
) -> list[ReviewAlert]:
    """Close open alerts. The event and its evidence are always kept."""
    closed = []
    for alert in alerts:
        alert.state = state
        alert.closed_at = now
        alert.updated_at = now
        alert.resolution_note = note
        alert.resolution_evidence_id = evidence_id
        alert.dismiss_reason = dismiss_reason
        closed.append(alert)
    return closed


def settle(
    session: Session,
    owner_id: uuid.UUID,
    alerts: Iterable[ReviewAlert],
    *,
    now: datetime,
    restore_assumptions: bool,
) -> None:
    """After closing `alerts`, clear review flags that no open alert still justifies.

    A decision leaves `needs_review` once it has no open alert. A challenged assumption is
    restored only when the closing says the original statement holds (a dismissal or a
    change back), never as a side effect of the user revising the plan.
    """
    alerts = list(alerts)
    session.flush()
    for decision_id in dict.fromkeys(a.decision_id for a in alerts):
        decision = session.get(Decision, decision_id)
        if (
            decision is not None
            and decision.owner_id == owner_id
            and decision.status == DecisionStatus.NEEDS_REVIEW
            and not open_alerts(session, owner_id, decision_id=decision_id)
        ):
            decision.status = DecisionStatus.ACTIVE
            decision.updated_at = now
    if not restore_assumptions:
        return
    for assumption_id in dict.fromkeys(a.assumption_id for a in alerts):
        assumption = session.get(Assumption, assumption_id)
        if (
            assumption is not None
            and assumption.owner_id == owner_id
            and assumption.state == AssumptionState.CHALLENGED
            and not open_alerts(session, owner_id, assumption_id=assumption_id)
        ):
            assumption.state = AssumptionState.RESTORED
            assumption.updated_at = now


def to_api(session: Session, owner_id: uuid.UUID, alert: ReviewAlert) -> ApiAlert:
    decision = session.get(Decision, alert.decision_id)
    evidence = {
        row.id: row
        for row in session.scalars(
            select(Evidence).where(
                Evidence.owner_id == owner_id,
                Evidence.id.in_([alert.original_evidence_id, alert.new_evidence_id]),
            )
        )
    }
    impacted = []
    for ref in alert.impacted:
        kind = NodeKind(ref["kind"])
        model, label = _LABEL[kind]
        row = session.get(model, uuid.UUID(ref["id"]))
        if row is not None and row.owner_id == owner_id and row.deleted_at is None:
            impacted.append(ImpactedNode(kind=kind, id=row.id, label=getattr(row, label)))
    return ApiAlert(
        id=alert.id,
        decision_id=alert.decision_id,
        decision_title=decision.title,
        event_id=alert.event_id,
        state=alert.state.value,
        severity=alert.severity,
        certainty=alert.certainty,
        reason=alert.reason,
        original_evidence=evidence_to_api(evidence[alert.original_evidence_id]),
        new_evidence=evidence_to_api(evidence[alert.new_evidence_id]),
        impacted=impacted,
        created_at=aware(alert.created_at),
        updated_at=aware(alert.updated_at),
    )
