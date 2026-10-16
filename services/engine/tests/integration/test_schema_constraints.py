"""The database itself enforces the invariants the spec relies on, independent of app code."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.models import (
    AppUser,
    Assumption,
    Commitment,
    Decision,
    Edge,
    Event,
    Evidence,
    ReviewAlert,
    Revision,
)

NOW = datetime(2026, 10, 14, 16, 0, tzinfo=UTC)


def _decision(session: Session, owner: AppUser) -> Decision:
    decision = Decision(owner_id=owner.id, title="Visit parents Saturday")
    session.add(decision)
    session.flush()
    return decision


def _evidence(session: Session, owner: AppUser) -> Evidence:
    evidence = Evidence(
        owner_id=owner.id,
        source_type="user_conversation",
        excerpt="since my presentation is Friday",
        trust_tier="user_stated",
    )
    session.add(evidence)
    session.flush()
    return evidence


def _event(session: Session, owner: AppUser, key: str = "event-0001", version: int = 1) -> Event:
    event = Event(
        owner_id=owner.id,
        event_type="change",
        source="mock_calendar",
        source_event_id="evt-1",
        source_version=version,
        event_time=NOW,
        payload_hash="0" * 64,
        canonical_facts=[],
        idempotency_key=key,
    )
    session.add(event)
    session.flush()
    return event


def _expect_violation(session: Session, obj: object) -> None:
    with pytest.raises((IntegrityError, StatementError)), session.begin_nested():
        session.add(obj)
        session.flush()


def test_defaults_and_round_trip(session: Session, owner: AppUser) -> None:
    decision = _decision(session, owner)
    session.refresh(decision)
    assert decision.status == "active"
    assert decision.current_version == 1
    assert decision.created_at.tzinfo is not None


def test_enum_values_enforced_by_database(session: Session, owner: AppUser) -> None:
    decision = _decision(session, owner)
    # Raw SQL bypasses SQLAlchemy's client-side enum check, so this hits the CHECK constraint.
    with pytest.raises(IntegrityError, match="ck_decision_decision_status"), session.begin_nested():
        session.execute(
            text("UPDATE decision SET status = 'deleted' WHERE id = :id"), {"id": decision.id}
        )


def test_commitments_cannot_be_external(session: Session, owner: AppUser) -> None:
    decision = _decision(session, owner)
    _expect_violation(
        session,
        Commitment(
            owner_id=owner.id, decision_id=decision.id, action="Buy ticket", external_action=True
        ),
    )


def test_edges_must_be_grounded_unless_suggested(session: Session, owner: AppUser) -> None:
    decision = _decision(session, owner)
    edge = dict(
        owner_id=owner.id,
        from_kind="decision",
        from_id=decision.id,
        relation="DEPENDS_ON",
        to_kind="assumption",
        to_id=uuid.uuid4(),
    )
    _expect_violation(session, Edge(**edge, status="stated", provenance_evidence_id=None))
    session.add(Edge(**edge, status="suggested", provenance_evidence_id=None))
    session.flush()


def test_edges_cannot_loop_to_themselves(session: Session, owner: AppUser) -> None:
    decision = _decision(session, owner)
    evidence = _evidence(session, owner)
    _expect_violation(
        session,
        Edge(
            owner_id=owner.id,
            from_kind="decision",
            from_id=decision.id,
            relation="DEPENDS_ON",
            to_kind="decision",
            to_id=decision.id,
            status="stated",
            provenance_evidence_id=evidence.id,
        ),
    )


def test_event_source_version_is_unique_per_owner(session: Session, owner: AppUser) -> None:
    _event(session, owner, key="event-0001", version=1)
    with pytest.raises(IntegrityError), session.begin_nested():
        _event(session, owner, key="event-0002", version=1)
    _event(session, owner, key="event-0003", version=2)  # a newer version is a new event


def test_event_idempotency_key_is_unique_per_owner(session: Session, owner: AppUser) -> None:
    _event(session, owner, key="same-key-0001", version=1)
    with pytest.raises(IntegrityError), session.begin_nested():
        _event(session, owner, key="same-key-0001", version=2)


def test_only_one_open_alert_per_dedupe_key(session: Session, owner: AppUser) -> None:
    decision = _decision(session, owner)
    evidence = _evidence(session, owner)
    event = _event(session, owner)
    assumption = Assumption(owner_id=owner.id, decision_id=decision.id, claim="Presentation Friday")
    session.add(assumption)
    session.flush()
    alert = dict(
        owner_id=owner.id,
        decision_id=decision.id,
        event_id=event.id,
        assumption_id=assumption.id,
        reason="moved",
        severity="high",
        certainty="verified_change",
        original_evidence_id=evidence.id,
        new_evidence_id=evidence.id,
        dedupe_key="dec:evt:presentation.date",
    )
    first = ReviewAlert(**alert)
    session.add(first)
    session.flush()
    _expect_violation(session, ReviewAlert(**alert))

    first.state = "dismissed"
    session.flush()
    session.add(ReviewAlert(**alert))  # allowed once the earlier alert is no longer open
    session.flush()


def test_revisions_are_sequential_and_unique(session: Session, owner: AppUser) -> None:
    decision = _decision(session, owner)
    rev = dict(owner_id=owner.id, decision_id=decision.id, diff_json=[])
    _expect_violation(session, Revision(**rev, prior_version=1, new_version=3))
    session.add(Revision(**rev, prior_version=1, new_version=2))
    session.flush()
    _expect_violation(session, Revision(**rev, prior_version=1, new_version=2))
