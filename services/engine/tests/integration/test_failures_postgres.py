"""Failure and retry behaviour against real PostgreSQL transactions.

A failure is injected at the INSERT of a row that comes late in a write, after earlier
rows of the same transaction were flushed to the server; a partial save would show up.
"""

import json
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.contracts_export import CONTRACTS_DIR
from app.models import Assumption, Decision, Event, Evidence, ReviewAlert, Revision
from app.schemas.decision import ReviseRequest
from app.schemas.event import EventRequest
from app.schemas.proposal import ConfirmDecisionRequest
from app.services.decision_service import confirm_decision
from app.services.demo_seed import wipe_owner
from app.services.event_ingest import record_event
from app.services.revision_service import revise_decision

STEPS = {
    s["id"]: s
    for s in json.loads((CONTRACTS_DIR / "fixtures" / "family-trip.json").read_text())["steps"]
}
CONFIRM = ConfirmDecisionRequest.model_validate(STEPS["confirm"]["request"]["body"])
CHANGE = EventRequest.model_validate(STEPS["change"]["request"]["body"]).model_copy(
    update={"event_time": datetime.now(UTC) + timedelta(minutes=5)}
)
REVISE = STEPS["revise"]["request"]["body"]
FIXTURE_GRAPH = STEPS["confirm"]["response"]["body"]


@contextmanager
def failing_insert(model) -> Iterator[None]:
    def fail(*_):
        raise OperationalError("INSERT", {}, Exception("simulated storage failure"))

    event.listen(model, "before_insert", fail)
    try:
        yield
    finally:
        event.remove(model, "before_insert", fail)


@pytest.fixture
def owner(pg_engine: Engine) -> Iterator[uuid.UUID]:
    owner_id = uuid.uuid4()
    yield owner_id
    with Session(pg_engine) as session:
        wipe_owner(session, owner_id)
        session.commit()


def _count(engine: Engine, owner: uuid.UUID, model) -> int:
    with Session(engine) as session:
        return session.scalar(
            select(func.count()).select_from(model).where(model.owner_id == owner)
        )


def test_event_rolls_back_when_its_alert_cannot_be_saved(
    pg_engine: Engine, owner: uuid.UUID
) -> None:
    with Session(pg_engine) as session:
        graph = confirm_decision(session, owner, CONFIRM)
    evidence_before = _count(pg_engine, owner, Evidence)

    with (
        failing_insert(ReviewAlert),
        Session(pg_engine) as session,
        pytest.raises(OperationalError),
    ):
        record_event(session, owner, CHANGE)

    assert _count(pg_engine, owner, Event) == 0
    assert _count(pg_engine, owner, ReviewAlert) == 0
    assert _count(pg_engine, owner, Evidence) == evidence_before
    with Session(pg_engine) as session:
        assert session.get(Assumption, graph.assumptions[0].id).state == "active"
        assert session.get(Decision, graph.decision.id).status == "active"

    with Session(pg_engine) as session:
        retried = record_event(session, owner, CHANGE)
    assert retried.deduplicated is False and len(retried.impact.alert_ids) == 1
    assert _count(pg_engine, owner, Event) == 1


def test_revision_rolls_back_when_its_history_cannot_be_saved(
    pg_engine: Engine, owner: uuid.UUID
) -> None:
    with Session(pg_engine) as session:
        graph = confirm_decision(session, owner, CONFIRM)
        record_event(session, owner, CHANGE)
    text = json.dumps(REVISE)
    for kind in ("assumptions", "commitments"):
        for want, got in zip(FIXTURE_GRAPH[kind], getattr(graph, kind), strict=False):
            text = text.replace(want["id"], str(got.id))
    body = ReviseRequest.model_validate(json.loads(text))

    with (
        failing_insert(Revision),
        Session(pg_engine) as session,
        pytest.raises(OperationalError),
    ):
        revise_decision(session, owner, graph.decision.id, body)

    with Session(pg_engine) as session:
        decision = session.get(Decision, graph.decision.id)
        assert (decision.current_version, decision.title) == (1, graph.decision.title)
        assert decision.status == "needs_review"
    assert _count(pg_engine, owner, Revision) == 0
    with Session(pg_engine) as session:
        open_alerts = session.scalars(
            select(ReviewAlert.state).where(ReviewAlert.owner_id == owner)
        ).all()
    assert open_alerts == ["open"]

    with Session(pg_engine) as session:
        revised = revise_decision(session, owner, graph.decision.id, body)
    assert revised.decision.current_version == 2
    assert _count(pg_engine, owner, Revision) == 1


def test_concurrent_retries_under_one_key_store_one_event(
    pg_engine: Engine, owner: uuid.UUID
) -> None:
    """A host that times out and retries the identical call while the first is in flight."""
    with Session(pg_engine) as session:
        confirm_decision(session, owner, CONFIRM)
    results, errors, barrier = [], [], threading.Barrier(4)

    def deliver() -> None:
        barrier.wait()
        try:
            with Session(pg_engine) as session:
                results.append(record_event(session, owner, CHANGE))
        except Exception as exc:  # noqa: BLE001 — collected and asserted on below
            errors.append(exc)

    threads = [threading.Thread(target=deliver) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len({r.event_id for r in results}) == 1
    assert sorted(r.deduplicated for r in results) == [False, True, True, True]
    assert _count(pg_engine, owner, Event) == 1
    assert _count(pg_engine, owner, ReviewAlert) == 1
