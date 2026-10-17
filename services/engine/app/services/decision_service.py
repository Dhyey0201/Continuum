"""Confirming and reading decisions. Only an explicit confirmation persists a proposal."""

import base64
import binascii
import uuid
from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.repositories import decisions as repo
from app.repositories import idempotency
from app.repositories.owners import ensure_owner
from app.schemas.common import DecisionStatus
from app.schemas.decision import DecisionGraph, DecisionList
from app.schemas.proposal import ConfirmDecisionRequest
from app.services.errors import ServiceError, idempotency_conflict, not_found
from app.services.ids import Clock, IdFactory, utc_now

CONFIRM_OPERATION = "confirm_decision"


def confirm_decision(
    session: Session,
    owner_id: uuid.UUID,
    body: ConfirmDecisionRequest,
    *,
    ids: IdFactory | None = None,
    clock: Clock = utc_now,
    before_commit: Callable[[DecisionGraph], None] | None = None,
) -> DecisionGraph:
    """Persist the reviewed proposal once per idempotency key; replays return the original.

    `before_commit` runs inside the saving transaction, for writes that must land with it.
    """
    digest = idempotency.request_hash(body.model_dump(mode="json", exclude={"idempotency_key"}))
    replay = _replay(session, owner_id, body.idempotency_key, digest)
    if replay is not None:
        return replay

    ensure_owner(session, owner_id)
    decision_id = repo.create_from_proposal(
        session, owner_id, body.proposal, ids=ids or IdFactory(), now=clock()
    )
    graph = _graph(session, owner_id, decision_id)
    idempotency.remember(
        session,
        owner_id=owner_id,
        key=body.idempotency_key,
        operation=CONFIRM_OPERATION,
        request_digest=digest,
        status_code=201,
        response=graph.model_dump(mode="json"),
    )
    if before_commit is not None:
        before_commit(graph)
    try:
        session.commit()
    except IntegrityError:
        # A concurrent retry with the same key won the race; answer with its result.
        session.rollback()
        replay = _replay(session, owner_id, body.idempotency_key, digest)
        if replay is None:
            raise
        return replay
    return graph


def _replay(session: Session, owner_id: uuid.UUID, key: str, digest: str) -> DecisionGraph | None:
    record = idempotency.find(session, owner_id, key)
    if record is None:
        return None
    if record.operation != CONFIRM_OPERATION or record.request_hash != digest:
        raise idempotency_conflict(409)
    return DecisionGraph.model_validate(record.response_json)


def _graph(session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID) -> DecisionGraph:
    decision = repo.get_decision(session, owner_id, decision_id)
    if decision is None:
        raise not_found("Decision")
    return repo.DecisionRecords(session, owner_id, decision).to_api()


def get_decision_graph(
    session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID
) -> DecisionGraph:
    return _graph(session, owner_id, decision_id)


def _decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        offset = int(base64.urlsafe_b64decode(cursor.encode()).decode())
    except (ValueError, binascii.Error) as exc:
        raise ServiceError(422, "invalid_cursor", "The cursor is not valid.") from exc
    if offset < 0:
        raise ServiceError(422, "invalid_cursor", "The cursor is not valid.")
    return offset


def list_decisions(
    session: Session,
    owner_id: uuid.UUID,
    *,
    status: DecisionStatus | None,
    cursor: str | None,
    limit: int,
) -> DecisionList:
    offset = _decode_cursor(cursor)
    items, more = repo.list_decisions(session, owner_id, status=status, offset=offset, limit=limit)
    next_cursor = base64.urlsafe_b64encode(str(offset + limit).encode()).decode() if more else None
    return DecisionList(items=items, next_cursor=next_cursor)
