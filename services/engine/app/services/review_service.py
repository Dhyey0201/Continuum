"""The review queue: list alerts and dismiss them with an audited reason."""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Event, ReviewAlert
from app.models.domain import AlertState
from app.repositories import alerts as repo
from app.repositories import idempotency
from app.schemas.event import EventResult
from app.schemas.review import AlertList, DismissRequest, EventImpact
from app.schemas.review import ReviewAlert as ApiAlert
from app.services.errors import ServiceError, idempotency_conflict, not_found
from app.services.ids import Clock, utc_now

DISMISS_OPERATION = "dismiss_alert"


def list_alerts(session: Session, owner_id: uuid.UUID, state: str | None) -> AlertList:
    """Newest first."""
    query = select(ReviewAlert).where(ReviewAlert.owner_id == owner_id)
    if state is not None:
        query = query.where(ReviewAlert.state == AlertState(state))
    rows = session.scalars(query.order_by(ReviewAlert.created_at.desc(), ReviewAlert.id))
    return AlertList(items=[repo.to_api(session, owner_id, alert) for alert in rows])


def dismiss_alert(
    session: Session,
    owner_id: uuid.UUID,
    alert_id: uuid.UUID,
    body: DismissRequest,
    *,
    clock: Clock = utc_now,
) -> ApiAlert:
    """Close an open alert as dismissed. The event and its evidence are kept.

    Dismissing says the user's original statement still holds, so a challenged assumption
    is restored and the decision leaves `needs_review` once nothing else is open.
    """
    digest = idempotency.request_hash(
        {"alert_id": str(alert_id), **body.model_dump(mode="json", exclude={"idempotency_key"})}
    )
    replay = _replay(session, owner_id, body.idempotency_key, digest)
    if replay is not None:
        return replay

    alert = session.scalar(
        select(ReviewAlert)
        .where(ReviewAlert.owner_id == owner_id, ReviewAlert.id == alert_id)
        .with_for_update()
    )
    if alert is None:
        raise not_found("Alert")
    if alert.state != AlertState.OPEN:
        raise ServiceError(422, "alert_not_open", f"This alert is already {alert.state.value}.")

    now = clock()
    closed = repo.close([alert], state=AlertState.DISMISSED, now=now, dismiss_reason=body.reason)
    repo.settle(session, owner_id, closed, now=now, restore_assumptions=True)
    result = repo.to_api(session, owner_id, alert)
    idempotency.remember(
        session,
        owner_id=owner_id,
        key=body.idempotency_key,
        operation=DISMISS_OPERATION,
        request_digest=digest,
        status_code=200,
        response=result.model_dump(mode="json"),
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        replay = _replay(session, owner_id, body.idempotency_key, digest)
        if replay is None:
            raise
        return replay
    return result


def _replay(session: Session, owner_id: uuid.UUID, key: str, digest: str) -> ApiAlert | None:
    record = idempotency.find(session, owner_id, key)
    if record is None:
        return None
    if record.operation != DISMISS_OPERATION or record.request_hash != digest:
        raise idempotency_conflict(422)  # 409 is not part of this route's contract
    return ApiAlert.model_validate(record.response_json)


def get_event_impact(session: Session, owner_id: uuid.UUID, event_id: uuid.UUID) -> EventImpact:
    """The impact recorded when the event was ingested, with its alerts as they are now."""
    key = session.scalar(
        select(Event.idempotency_key).where(Event.owner_id == owner_id, Event.id == event_id)
    )
    record = idempotency.find(session, owner_id, key) if key is not None else None
    if record is None:
        raise not_found("Event")
    impact = EventResult.model_validate(record.response_json).impact
    alerts = session.scalars(
        select(ReviewAlert)
        .where(ReviewAlert.owner_id == owner_id, ReviewAlert.id.in_(impact.alert_ids))
        .order_by(ReviewAlert.created_at, ReviewAlert.id)
    )
    return EventImpact(
        event_id=event_id,
        impact=impact,
        alerts=[repo.to_api(session, owner_id, alert) for alert in alerts],
    )
