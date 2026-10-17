"""Idempotent change ingestion: store the event as evidence, then apply the contradiction policy.

Event text is untrusted data. It is stored and quoted, never interpreted as instructions.
The event, its evidence, state changes and alerts are written in one transaction, so no
alert ever exists without the evidence behind it (spec §7.2 step 7).
"""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Event, Evidence
from app.repositories import idempotency
from app.repositories.owners import ensure_owner
from app.schemas.common import NodeKind, SourceType, TrustTier
from app.schemas.event import EventRequest, EventResult
from app.services import contradiction
from app.services.errors import idempotency_conflict
from app.services.ids import Clock, IdFactory, utc_now

EVENT_OPERATION = "record_event"
TRUST_BY_SOURCE = {
    SourceType.USER_CONVERSATION: TrustTier.USER_STATED,
    SourceType.MOCK_CALENDAR: TrustTier.CONNECTED_SOURCE,
}


def record_event(
    session: Session,
    owner_id: uuid.UUID,
    body: EventRequest,
    *,
    ids: IdFactory | None = None,
    clock: Clock = utc_now,
) -> EventResult:
    ids = ids or IdFactory()
    digest = idempotency.request_hash(body.model_dump(mode="json", exclude={"idempotency_key"}))
    replay = _replay(session, owner_id, body, digest)
    if replay is not None:
        return replay

    ensure_owner(session, owner_id)
    try:
        result = _ingest(session, owner_id, body, digest, ids, clock)
        session.commit()
    except IntegrityError:
        # Same key or same source event committed concurrently: return that result.
        session.rollback()
        replay = _replay(session, owner_id, body, digest)
        if replay is None:
            raise
        return replay
    return result


def _ingest(
    session: Session,
    owner_id: uuid.UUID,
    body: EventRequest,
    digest: str,
    ids: IdFactory,
    clock: Clock,
) -> EventResult:
    now = clock()
    event = Event(
        id=ids.new("event"),
        owner_id=owner_id,
        event_type="fact_change",
        source=body.source,
        source_event_id=body.source_event_id,
        source_version=body.source_version,
        event_time=body.event_time,
        ingested_at=now,
        payload_hash=digest,
        canonical_facts=[fact.model_dump(mode="json") for fact in body.facts],
        idempotency_key=body.idempotency_key,
    )
    evidence = Evidence(
        id=ids.new(NodeKind.EVIDENCE),
        owner_id=owner_id,
        source_type=body.source,
        source_ref=body.source_event_id,
        excerpt=body.excerpt,
        captured_at=body.event_time,
        claim_span=None,
        trust_tier=TRUST_BY_SOURCE[body.source],
        event_id=event.id,
    )
    session.add(event)
    session.flush()  # the event must exist before evidence references it
    session.add(evidence)
    session.flush()

    impact = contradiction.assess(session, owner_id, body, event, evidence, ids=ids, now=now)
    result = EventResult(event_id=event.id, deduplicated=False, impact=impact)
    idempotency.remember(
        session,
        owner_id=owner_id,
        key=body.idempotency_key,
        operation=EVENT_OPERATION,
        request_digest=digest,
        status_code=200,
        response=result.model_dump(mode="json"),
    )
    session.flush()
    return result


def _replay(
    session: Session, owner_id: uuid.UUID, body: EventRequest, digest: str
) -> EventResult | None:
    record = idempotency.find(session, owner_id, body.idempotency_key)
    if record is not None and (
        record.operation != EVENT_OPERATION or record.request_hash != digest
    ):
        raise idempotency_conflict(422)
    if record is None:
        # A retry under a new key, or a re-delivery of the same source version.
        original_key = session.scalar(
            select(Event.idempotency_key).where(
                Event.owner_id == owner_id,
                Event.source == body.source,
                Event.source_event_id == body.source_event_id,
                Event.source_version == body.source_version,
            )
        )
        if original_key is None:
            return None
        record = idempotency.find(session, owner_id, original_key)
        if record is None:
            return None
    original = EventResult.model_validate(record.response_json)
    return original.model_copy(update={"deduplicated": True})


def known_event_time(
    session: Session,
    owner_id: uuid.UUID,
    *,
    idempotency_key: str,
    source: SourceType,
    source_event_id: str,
    source_version: int,
):
    """When a retried event that omitted its time was first recorded, so retries replay."""
    return session.scalar(
        select(Event.event_time).where(
            Event.owner_id == owner_id,
            (Event.idempotency_key == idempotency_key)
            | (
                (Event.source == source)
                & (Event.source_event_id == source_event_id)
                & (Event.source_version == source_version)
            ),
        )
    )
