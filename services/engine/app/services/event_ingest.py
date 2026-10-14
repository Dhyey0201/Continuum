"""Idempotent change ingestion: store the event as evidence, match it, compute the impact.

Event text is untrusted data. It is stored and quoted, never interpreted as instructions.
Matching is deterministic (spec §7.2 step 4): a fact matches an assumption when a
distinctive word of the fact's subject appears in the claim. It is a verified change when
the fact's old date is one the user's own quote named and the new date differs; anything
else that matches is only a possible change.

Opening review alerts and changing assumption state is the contradiction policy's job and
happens on top of this result; until then `alert_ids` is empty.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Assumption, Commitment, Decision, Event, Evidence, NodeEvidence
from app.repositories import idempotency
from app.repositories.owners import ensure_owner
from app.schemas.common import (
    AssumptionState,
    Certainty,
    CommitmentStatus,
    DecisionStatus,
    NodeKind,
    SourceType,
    TrustTier,
)
from app.schemas.event import EventRequest, EventResult, Fact, Impact
from app.services.errors import idempotency_conflict
from app.services.graph_impact import edge_dependents, traverse
from app.services.ids import Clock, IdFactory, utc_now

EVENT_OPERATION = "record_event"
NO_IMPACT = "No affected commitments."

# Words too common to identify what a fact is about.
GENERIC_TERMS = {
    "the", "and", "for", "with", "from", "into", "this", "that", "your", "our", "work",
    "date", "time", "day", "status", "start", "end", "event", "appointment", "meeting",
    "plan", "location", "place", "new", "old",
}  # fmt: skip
TRUST_BY_SOURCE = {
    SourceType.USER_CONVERSATION: TrustTier.USER_STATED,
    SourceType.MOCK_CALENDAR: TrustTier.CONNECTED_SOURCE,
}


def terms(text: str) -> set[str]:
    """Distinctive words, with simple plurals folded ("meetings" -> "meeting")."""
    words = set(re.findall(r"[a-z0-9]+", text.lower())) - GENERIC_TERMS
    plural = re.compile(r"^.{3,}[^su]s$")  # not "status", "class", "bus"
    stemmed = {w[:-1] if plural.match(w) else w for w in words}
    return {w for w in stemmed if len(w) >= 3 and w not in GENERIC_TERMS}


def _day(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return (
            date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value).date()
        )
    except ValueError:
        return None


@dataclass(frozen=True)
class Match:
    assumption: Assumption
    fact: Fact
    certainty: Certainty


def match_facts(facts: list[Fact], assumptions: list[Assumption]) -> list[Match]:
    """At most one match per assumption, the most certain one; ordered like `assumptions`."""
    matches = []
    for assumption in assumptions:
        claim_terms = terms(assumption.claim)
        best: Match | None = None
        for fact in facts:
            about = f"{fact.subject} {fact.field.replace('.', ' ').replace('_', ' ')}"
            if not terms(about) & claim_terms:
                continue
            old, new = _day(fact.old), _day(fact.new)
            verified = (
                old is not None
                and new is not None
                and old != new
                and old.isoformat() in (assumption.anchor_dates or [])
            )
            certainty = Certainty.VERIFIED_CHANGE if verified else Certainty.POSSIBLE_CHANGE
            if best is None or (verified and best.certainty != Certainty.VERIFIED_CHANGE):
                best = Match(assumption, fact, certainty)
        if best is not None:
            matches.append(best)
    return matches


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
    event = Event(
        id=ids.new("event"),
        owner_id=owner_id,
        event_type="fact_change",
        source=body.source,
        source_event_id=body.source_event_id,
        source_version=body.source_version,
        event_time=body.event_time,
        ingested_at=clock(),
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

    impact = _impact(session, owner_id, body.facts, evidence.id)
    for assumption_id in impact.candidate_assumption_ids:
        session.add(
            NodeEvidence(
                owner_id=owner_id,
                node_kind=NodeKind.ASSUMPTION,
                node_id=assumption_id,
                evidence_id=evidence.id,
            )
        )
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


def _impact(
    session: Session, owner_id: uuid.UUID, facts: list[Fact], event_evidence_id: uuid.UUID
) -> Impact:
    assumptions = list(
        session.scalars(
            select(Assumption)
            .join(Decision, Decision.id == Assumption.decision_id)
            .where(
                Assumption.owner_id == owner_id,
                Assumption.deleted_at.is_(None),
                Assumption.state != AssumptionState.INVALIDATED,
                Decision.owner_id == owner_id,
                Decision.deleted_at.is_(None),
                Decision.status != DecisionStatus.ARCHIVED,
            )
            .order_by(Assumption.created_at, Assumption.id)
        )
    )
    matches = match_facts(facts, assumptions)
    if not matches:
        return _no_impact(event_evidence_id)

    start = [(NodeKind.ASSUMPTION, m.assumption.id) for m in matches]
    reached = traverse(start, edge_dependents(session, owner_id)).nodes
    decision_ids = [n.id for n in reached if n.kind == NodeKind.DECISION]
    decisions = _live_by_id(session, Decision, owner_id, decision_ids)
    decision_ids = [i for i in decision_ids if i in decisions]
    commitment_ids = [n.id for n in reached if n.kind == NodeKind.COMMITMENT]
    commitments = _live_by_id(session, Commitment, owner_id, commitment_ids)
    pending = {i for i, c in commitments.items() if c.status == CommitmentStatus.PENDING}
    commitment_ids = [i for i in commitment_ids if i in pending]
    if not decision_ids:
        return _no_impact(event_evidence_id)

    verified = any(m.certainty == Certainty.VERIFIED_CHANGE for m in matches)
    original_evidence = _first_evidence(session, owner_id, [m.assumption.id for m in matches])
    return Impact(
        candidate_assumption_ids=[m.assumption.id for m in matches],
        review_decision_ids=decision_ids,
        review_commitment_ids=commitment_ids,
        alert_ids=[],
        status="needs_review" if verified else "possible_change",
        explanation=_explain(matches[0], decisions[decision_ids[0]], verified, len(commitment_ids)),
        evidence_refs=[*original_evidence, event_evidence_id],
        certainty=Certainty.VERIFIED_CHANGE if verified else Certainty.POSSIBLE_CHANGE,
    )


def _no_impact(event_evidence_id: uuid.UUID) -> Impact:
    return Impact(
        candidate_assumption_ids=[],
        review_decision_ids=[],
        review_commitment_ids=[],
        alert_ids=[],
        status="no_impact",
        explanation=NO_IMPACT,
        evidence_refs=[event_evidence_id],
        certainty=Certainty.NONE,
    )


def _live_by_id(session: Session, model, owner_id: uuid.UUID, ids: list[uuid.UUID]) -> dict:
    if not ids:
        return {}
    rows = session.scalars(
        select(model).where(
            model.owner_id == owner_id, model.id.in_(ids), model.deleted_at.is_(None)
        )
    )
    return {
        row.id: row
        for row in rows
        if not (isinstance(row, Decision) and row.status == DecisionStatus.ARCHIVED)
    }


def _first_evidence(
    session: Session, owner_id: uuid.UUID, assumption_ids: list[uuid.UUID]
) -> list[uuid.UUID]:
    """The user's original quote behind each matched assumption, in assumption order."""
    rows = session.execute(
        select(NodeEvidence.node_id, Evidence.id)
        .join(Evidence, Evidence.id == NodeEvidence.evidence_id)
        .where(
            NodeEvidence.owner_id == owner_id,
            NodeEvidence.node_kind == NodeKind.ASSUMPTION,
            NodeEvidence.node_id.in_(assumption_ids),
            Evidence.event_id.is_(None),
        )
        .order_by(Evidence.captured_at, Evidence.id)
    ).all()
    first: dict[uuid.UUID, uuid.UUID] = {}
    for node_id, evidence_id in rows:
        first.setdefault(node_id, evidence_id)
    ordered = [first[a] for a in assumption_ids if a in first]
    return list(dict.fromkeys(ordered))


def _explain(match: Match, decision: Decision, verified: bool, commitments: int) -> str:
    """Built only from stored records and the event's facts, never from model output."""
    fact = match.fact
    change = f"{fact.subject} changed"
    if fact.old and fact.new:
        change += f" from {fact.old} to {fact.new}"
    affected = f'"{decision.title}"'
    if commitments:
        affected += f" and {commitments} commitment{'s' if commitments > 1 else ''}"
    basis = f'"{decision.title}" relied on "{match.assumption.claim}".'
    if verified:
        return f"{basis} {change}, so {affected} may need review."
    return f"Possible change — please confirm. {basis} {change}, which may affect {affected}."
