"""Decision persistence and event ingestion against real PostgreSQL constraints."""

import json
import threading
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.contracts_export import CONTRACTS_DIR
from app.models import Decision, Event, ReviewAlert, Revision
from app.repositories import proposals
from app.repositories.owners import ensure_owner
from app.schemas.decision import ReviseRequest
from app.schemas.event import EventRequest
from app.schemas.proposal import ConfirmDecisionRequest
from app.services.decision_service import confirm_decision
from app.services.demo_seed import wipe_owner
from app.services.errors import ServiceError
from app.services.event_ingest import record_event
from app.services.proposal_service import confirm_proposal
from app.services.revision_service import revise_decision

STEPS = {
    s["id"]: s
    for s in json.loads((CONTRACTS_DIR / "fixtures" / "family-trip.json").read_text())["steps"]
}
CONFIRM = ConfirmDecisionRequest.model_validate(STEPS["confirm"]["request"]["body"])
# Decisions here are confirmed on the real clock; changes must be reported after them.
CHANGE = EventRequest.model_validate(STEPS["change"]["request"]["body"]).model_copy(
    update={"event_time": datetime.now(UTC) + timedelta(minutes=5)}
)
REVISE = STEPS["revise"]["request"]["body"]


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
        assert len(result.impact.alert_ids) == 1
        with Session(pg_engine) as session:
            alerts = session.scalars(select(ReviewAlert).where(ReviewAlert.owner_id == owner))
            assert [a.id for a in alerts] == result.impact.alert_ids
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
        assert len({tuple(r.impact.alert_ids) for r in results}) == 1
    finally:
        with Session(pg_engine) as session:
            wipe_owner(session, owner)
            session.commit()


def _race(n: int, work) -> list:
    """Run `work(i)` on n threads at once; returns results or raised exceptions."""
    results, barrier = [], threading.Barrier(n)

    def run(i: int) -> None:
        barrier.wait()
        try:
            results.append(work(i))
        except Exception as exc:  # noqa: BLE001 — collected for the assertions
            results.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def test_concurrent_reports_of_one_change_open_one_alert(pg_engine: Engine) -> None:
    owner = uuid.uuid4()
    with Session(pg_engine) as session:
        confirm_decision(session, owner, CONFIRM)

    def report(i: int):
        body = CHANGE.model_copy(
            update={"source_event_id": f"source-{i}", "idempotency_key": f"report-key-{i:04d}"}
        )
        with Session(pg_engine) as session:
            return record_event(session, owner, body)

    try:
        results = _race(4, report)
        assert all(not isinstance(r, Exception) for r in results), results
        assert len({tuple(r.impact.alert_ids) for r in results}) == 1
        with Session(pg_engine) as session:
            count = session.scalar(
                select(func.count()).select_from(ReviewAlert).where(ReviewAlert.owner_id == owner)
            )
        assert count == 1
    finally:
        with Session(pg_engine) as session:
            wipe_owner(session, owner)
            session.commit()


def test_concurrent_revisions_of_one_version_let_exactly_one_win(pg_engine: Engine) -> None:
    owner = uuid.uuid4()
    with Session(pg_engine) as session:
        graph = confirm_decision(session, owner, CONFIRM)
    text = json.dumps(REVISE)
    fixture = STEPS["confirm"]["response"]["body"]
    for kind in ("assumptions", "commitments"):
        for want, got in zip(fixture[kind], getattr(graph, kind), strict=False):
            text = text.replace(want["id"], str(got.id))

    def revise(i: int):
        body = ReviseRequest.model_validate(
            json.loads(text) | {"idempotency_key": f"revise-race-{i:04d}"}
        )
        with Session(pg_engine) as session:
            return revise_decision(session, owner, graph.decision.id, body)

    try:
        results = _race(4, revise)
        wins = [r for r in results if not isinstance(r, Exception)]
        losses = [r for r in results if isinstance(r, ServiceError)]
        assert len(wins) == 1 and len(losses) == 3, results
        assert {e.code for e in losses} == {"stale_version"}
        assert wins[0].decision.current_version == 2
        with Session(pg_engine) as session:
            versions = session.scalars(
                select(Revision.new_version).where(Revision.owner_id == owner)
            )
            assert list(versions) == [2]
    finally:
        with Session(pg_engine) as session:
            wipe_owner(session, owner)
            session.commit()


def test_concurrent_confirms_of_one_draft_save_it_once(pg_engine: Engine) -> None:
    owner = uuid.uuid4()
    with Session(pg_engine) as session:
        ensure_owner(session, owner)
        proposals.save_draft(session, owner, CONFIRM.proposal, datetime.now(UTC))
        session.commit()

    def confirm(i: int):
        with Session(pg_engine) as session:
            return confirm_proposal(
                session, owner, CONFIRM.proposal.proposal_id, f"draft-race-{i:04d}"
            )

    try:
        results = _race(4, confirm)
        assert all(not isinstance(r, Exception) for r in results), results
        assert len({r.decision.id for r in results}) == 1
        with Session(pg_engine) as session:
            count = session.scalar(
                select(func.count()).select_from(Decision).where(Decision.owner_id == owner)
            )
        assert count == 1
    finally:
        with Session(pg_engine) as session:
            wipe_owner(session, owner)
            session.commit()
