"""Decision persistence and event ingestion against real PostgreSQL constraints."""

import json
import threading
import uuid

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.contracts_export import CONTRACTS_DIR
from app.models import Event, ReviewAlert
from app.schemas.event import EventRequest
from app.schemas.proposal import ConfirmDecisionRequest
from app.services.decision_service import confirm_decision
from app.services.demo_seed import wipe_owner
from app.services.event_ingest import record_event

STEPS = {
    s["id"]: s
    for s in json.loads((CONTRACTS_DIR / "fixtures" / "family-trip.json").read_text())["steps"]
}
CONFIRM = ConfirmDecisionRequest.model_validate(STEPS["confirm"]["request"]["body"])
CHANGE = EventRequest.model_validate(STEPS["change"]["request"]["body"])


def test_seed_and_event_on_postgres(pg_engine: Engine) -> None:
    owner = uuid.uuid4()
    try:
        with Session(pg_engine) as session:
            graph = confirm_decision(session, owner, CONFIRM)
            result = record_event(session, owner, CHANGE)
        assert result.impact.candidate_assumption_ids == [graph.assumptions[0].id]
        assert result.impact.review_decision_ids == [graph.decision.id]
        assert result.impact.review_commitment_ids == [graph.commitments[0].id]
        assert result.impact.certainty == "verified_change"
        with Session(pg_engine) as session:
            assert session.scalar(select(func.count()).select_from(ReviewAlert)) == 0
    finally:
        with Session(pg_engine) as session:
            wipe_owner(session, owner)
            session.commit()


def test_concurrent_duplicate_events_store_one_event(pg_engine: Engine) -> None:
    owner = uuid.uuid4()
    with Session(pg_engine) as session:
        confirm_decision(session, owner, CONFIRM)
    results, barrier = [], threading.Barrier(4)

    def deliver(n: int) -> None:
        body = CHANGE.model_copy(update={"idempotency_key": f"race-key-{n:04d}"})
        barrier.wait()
        with Session(pg_engine) as session:
            results.append(record_event(session, owner, body))

    threads = [threading.Thread(target=deliver, args=(n,)) for n in range(4)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(results) == 4
        assert len({r.event_id for r in results}) == 1
        assert sorted(r.deduplicated for r in results) == [False, True, True, True]
        with Session(pg_engine) as session:
            count = session.scalar(
                select(func.count()).select_from(Event).where(Event.owner_id == owner)
            )
        assert count == 1
    finally:
        with Session(pg_engine) as session:
            wipe_owner(session, owner)
            session.commit()
