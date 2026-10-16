"""Decision graph persistence. Every query is filtered by `owner_id`."""

import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Assumption,
    Commitment,
    Decision,
    Edge,
    Evidence,
    NodeEvidence,
    ReviewAlert,
    Revision,
)
from app.models.domain import AlertState
from app.schemas import decision as api
from app.schemas.common import (
    CommitmentStatus,
    DecisionStatus,
    EdgeStatus,
    EvidenceSpan,
    NodeKind,
    SourceType,
    TextSpan,
    TrustTier,
)
from app.schemas.proposal import DecisionProposal
from app.services.ids import IdFactory, aware

NodeRef = tuple[NodeKind, uuid.UUID]


# --- writes ---------------------------------------------------------------------------------


def _evidence_spans(proposal: DecisionProposal) -> list[EvidenceSpan]:
    """Distinct quotes worth storing. A quote inside a longer stored quote is not repeated."""
    spans = [proposal.decision.evidence_span]
    spans += [reason.evidence_span for reason in proposal.stated_reasons]
    spans += [item.evidence_span for item in (*proposal.commitments, *proposal.edges)]
    spans += [item.evidence_span for item in proposal.assumptions]
    unique = {(s.start, s.end): s for s in spans if s is not None}
    ordered = sorted(unique.values(), key=lambda s: (s.start, -s.end))
    kept: list[EvidenceSpan] = []
    for span in ordered:
        if not any(k.start <= span.start and span.end <= k.end for k in kept):
            kept.append(span)
    return kept


def _container(spans: list[tuple[EvidenceSpan, uuid.UUID]], span: EvidenceSpan | None):
    """The smallest stored quote that contains `span`."""
    if span is None:
        return None
    holders = [(s, eid) for s, eid in spans if s.start <= span.start and span.end <= s.end]
    return min(holders, key=lambda h: h[0].end - h[0].start) if holders else None


def _day(resolved: str, tz: ZoneInfo) -> date:
    if len(resolved) == 10:
        return date.fromisoformat(resolved)
    return datetime.fromisoformat(resolved).astimezone(tz).date()


def create_from_proposal(
    session: Session,
    owner_id: uuid.UUID,
    proposal: DecisionProposal,
    *,
    ids: IdFactory,
    now: datetime,
) -> uuid.UUID:
    """Persist a confirmed proposal with its evidence, provenance links and edges."""
    tz = ZoneInfo(proposal.timezone)
    # Row creation order is kept through created_at so lists come back in proposal order.
    tick = iter(now + timedelta(microseconds=i) for i in range(10_000))

    stored: list[tuple[EvidenceSpan, uuid.UUID]] = []
    for span in _evidence_spans(proposal):
        evidence = Evidence(
            id=ids.new(NodeKind.EVIDENCE),
            owner_id=owner_id,
            source_type=SourceType.USER_CONVERSATION,
            excerpt=span.text,
            captured_at=now,
            claim_span={"start": span.start, "end": span.end},
            trust_tier=TrustTier.USER_STATED,
        )
        session.add(evidence)
        stored.append((span, evidence.id))

    def link(kind: NodeKind, node_id: uuid.UUID, span: EvidenceSpan | None) -> None:
        holder = _container(stored, span)
        if holder is not None:
            session.add(
                NodeEvidence(
                    owner_id=owner_id, node_kind=kind, node_id=node_id, evidence_id=holder[1]
                )
            )

    proposed = proposal.decision
    decision = Decision(
        id=ids.new(NodeKind.DECISION),
        owner_id=owner_id,
        title=proposed.title,
        intention=proposed.intention,
        status=DecisionStatus.ACTIVE,
        effective_date=proposed.effective_date,
        current_version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(decision)
    # No ORM relationships are declared, so flush parents before children for the FKs.
    session.flush()
    link(NodeKind.DECISION, decision.id, proposed.evidence_span)
    refs: dict[str, NodeRef] = {"decision": (NodeKind.DECISION, decision.id)}

    for item in proposal.assumptions:
        holder = _container(stored, item.evidence_span)
        quoted = holder[0] if holder else item.evidence_span
        anchors = sorted(
            {
                _day(m.resolved, tz).isoformat()
                for m in proposal.time_mentions
                if m.resolved
                and quoted is not None
                and quoted.start <= m.evidence_span.start
                and m.evidence_span.end <= quoted.end
            }
        )
        row = Assumption(
            id=ids.new(NodeKind.ASSUMPTION),
            owner_id=owner_id,
            decision_id=decision.id,
            claim=item.claim,
            valid_from=item.valid_from,
            valid_until=item.valid_until,
            importance=item.importance,
            anchor_dates=anchors,
            created_at=next(tick),
            updated_at=now,
        )
        session.add(row)
        link(NodeKind.ASSUMPTION, row.id, item.evidence_span)
        refs[item.ref] = (NodeKind.ASSUMPTION, row.id)

    for item in proposal.commitments:
        row = Commitment(
            id=ids.new(NodeKind.COMMITMENT),
            owner_id=owner_id,
            decision_id=decision.id,
            action=item.action,
            due_at=item.due_at,
            status=CommitmentStatus.PENDING,
            external_action=False,
            created_at=next(tick),
            updated_at=now,
        )
        session.add(row)
        link(NodeKind.COMMITMENT, row.id, item.evidence_span)
        refs[item.ref] = (NodeKind.COMMITMENT, row.id)

    session.flush()
    for item in proposal.edges:
        holder = _container(stored, item.evidence_span)
        stated = item.status == EdgeStatus.STATED and holder is not None
        (from_kind, from_id), (to_kind, to_id) = refs[item.from_ref], refs[item.to_ref]
        session.add(
            Edge(
                id=ids.new("edge"),
                owner_id=owner_id,
                from_kind=from_kind,
                from_id=from_id,
                relation=item.relation,
                to_kind=to_kind,
                to_id=to_id,
                status=EdgeStatus.STATED if stated else EdgeStatus.SUGGESTED,
                provenance_evidence_id=holder[1] if stated else None,
                created_at=next(tick),
            )
        )
    session.flush()
    return decision.id


# --- reads ----------------------------------------------------------------------------------


def get_decision(session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID) -> Decision | None:
    return session.scalar(
        select(Decision).where(
            Decision.id == decision_id,
            Decision.owner_id == owner_id,
            Decision.deleted_at.is_(None),
        )
    )


def _live(model, owner_id: uuid.UUID, decision_id: uuid.UUID):
    return (
        select(model)
        .where(
            model.owner_id == owner_id,
            model.decision_id == decision_id,
            model.deleted_at.is_(None),
        )
        .order_by(model.created_at, model.id)
    )


def evidence_to_api(row: Evidence) -> api.Evidence:
    return api.Evidence(
        id=row.id,
        source_type=row.source_type,
        source_ref=row.source_ref,
        excerpt=row.excerpt,
        captured_at=aware(row.captured_at),
        claim_span=TextSpan(**row.claim_span) if row.claim_span else None,
        trust_tier=row.trust_tier,
        event_id=row.event_id,
    )


def _evidence_order(row: Evidence) -> tuple:
    start = row.claim_span["start"] if row.claim_span else 1 << 30
    return (aware(row.captured_at), start, str(row.id))


class DecisionRecords:
    """Every live row belonging to one decision, loaded once."""

    def __init__(self, session: Session, owner_id: uuid.UUID, decision: Decision) -> None:
        self.decision = decision
        self.assumptions = list(session.scalars(_live(Assumption, owner_id, decision.id)))
        self.commitments = list(session.scalars(_live(Commitment, owner_id, decision.id)))
        node_ids = [decision.id, *(a.id for a in self.assumptions)]
        node_ids += [c.id for c in self.commitments]
        self.links = list(
            session.scalars(
                select(NodeEvidence).where(
                    NodeEvidence.owner_id == owner_id, NodeEvidence.node_id.in_(node_ids)
                )
            )
        )
        self.edges = list(
            session.scalars(
                select(Edge)
                .where(
                    Edge.owner_id == owner_id,
                    Edge.deleted_at.is_(None),
                    Edge.from_id.in_(node_ids) | Edge.to_id.in_(node_ids),
                )
                .order_by(Edge.created_at, Edge.id)
            )
        )
        self.revisions = list(
            session.scalars(
                select(Revision)
                .where(Revision.owner_id == owner_id, Revision.decision_id == decision.id)
                .order_by(Revision.new_version)
            )
        )
        evidence_ids = {link.evidence_id for link in self.links}
        evidence_ids |= {e.provenance_evidence_id for e in self.edges if e.provenance_evidence_id}
        # The user's own words for each revision, even when no node quotes them.
        evidence_ids |= {r.reason_evidence_id for r in self.revisions if r.reason_evidence_id}
        rows = session.scalars(
            select(Evidence).where(
                Evidence.owner_id == owner_id,
                Evidence.id.in_(evidence_ids),
                Evidence.deleted_at.is_(None),
            )
        )
        self.evidence = sorted(rows, key=_evidence_order)
        self.open_alert_ids = list(
            session.scalars(
                select(ReviewAlert.id)
                .where(
                    ReviewAlert.owner_id == owner_id,
                    ReviewAlert.decision_id == decision.id,
                    ReviewAlert.state == AlertState.OPEN,
                )
                .order_by(ReviewAlert.created_at, ReviewAlert.id)
            )
        )

    def evidence_for(self, node_id: uuid.UUID) -> list[uuid.UUID]:
        linked = {link.evidence_id for link in self.links if link.node_id == node_id}
        return [e.id for e in self.evidence if e.id in linked]

    def to_api(self) -> api.DecisionGraph:
        d = self.decision
        return api.DecisionGraph(
            decision=api.Decision(
                id=d.id,
                title=d.title,
                intention=d.intention,
                status=d.status,
                effective_date=d.effective_date,
                current_version=d.current_version,
                created_at=aware(d.created_at),
                updated_at=aware(d.updated_at),
            ),
            assumptions=[
                api.Assumption(
                    id=a.id,
                    decision_id=a.decision_id,
                    claim=a.claim,
                    valid_from=aware(a.valid_from) if a.valid_from else None,
                    valid_until=aware(a.valid_until) if a.valid_until else None,
                    state=a.state,
                    importance=a.importance,
                    evidence_ids=self.evidence_for(a.id),
                )
                for a in self.assumptions
            ],
            commitments=[
                api.Commitment(
                    id=c.id,
                    decision_id=c.decision_id,
                    action=c.action,
                    due_at=aware(c.due_at) if c.due_at else None,
                    status=c.status,
                )
                for c in self.commitments
            ],
            evidence=[evidence_to_api(e) for e in self.evidence],
            edges=[
                api.Edge(
                    id=e.id,
                    from_kind=e.from_kind,
                    from_id=e.from_id,
                    relation=e.relation,
                    to_kind=e.to_kind,
                    to_id=e.to_id,
                    status=e.status,
                    provenance_evidence_id=e.provenance_evidence_id,
                )
                for e in self.edges
            ],
            open_alert_ids=self.open_alert_ids,
        )


def list_decisions(
    session: Session,
    owner_id: uuid.UUID,
    *,
    status: DecisionStatus | None,
    offset: int,
    limit: int,
) -> tuple[list[api.DecisionSummary], bool]:
    """Most recently updated first. Returns one page and whether more exist."""
    query = select(Decision).where(Decision.owner_id == owner_id, Decision.deleted_at.is_(None))
    if status is not None:
        query = query.where(Decision.status == status)
    rows = list(
        session.scalars(
            query.order_by(Decision.updated_at.desc(), Decision.id).offset(offset).limit(limit + 1)
        )
    )
    page = rows[:limit]
    ids = [d.id for d in page]
    next_due = dict(
        session.execute(
            select(Commitment.decision_id, func.min(Commitment.due_at))
            .where(
                Commitment.owner_id == owner_id,
                Commitment.decision_id.in_(ids),
                Commitment.status == CommitmentStatus.PENDING,
                Commitment.deleted_at.is_(None),
            )
            .group_by(Commitment.decision_id)
        ).all()
    )
    open_alerts = dict(
        session.execute(
            select(ReviewAlert.decision_id, func.count())
            .where(
                ReviewAlert.owner_id == owner_id,
                ReviewAlert.decision_id.in_(ids),
                ReviewAlert.state == AlertState.OPEN,
            )
            .group_by(ReviewAlert.decision_id)
        ).all()
    )
    items = [
        api.DecisionSummary(
            id=d.id,
            title=d.title,
            status=d.status,
            effective_date=d.effective_date,
            next_due_at=aware(next_due[d.id]) if next_due.get(d.id) else None,
            open_alert_count=open_alerts.get(d.id, 0),
            current_version=d.current_version,
            updated_at=aware(d.updated_at),
        )
        for d in page
    ]
    return items, len(rows) > limit
