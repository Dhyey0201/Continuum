"""Versioned revisions, archive, delete and the cited timeline.

Revisions never overwrite the past: each one appends a `revision` row with its diff and
the user's own words as evidence, and bumps `current_version`. `expected_version` must
equal the current version (optimistic locking); the unique (decision_id, new_version)
constraint settles a race, and the loser gets 409 `stale_version`.
"""

import uuid
from datetime import date, datetime
from enum import Enum
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Assumption,
    Commitment,
    Decision,
    DecisionProposalRecord,
    Edge,
    Evidence,
    IdempotencyRecord,
    NodeEvidence,
    ReviewAlert,
    Revision,
)
from app.models.domain import AlertState
from app.repositories import alerts as alert_repo
from app.repositories import decisions as repo
from app.repositories import idempotency
from app.schemas.common import (
    CommitmentStatus,
    DecisionStatus,
    EdgeStatus,
    NodeKind,
    Relation,
    SourceType,
    TrustTier,
)
from app.schemas.decision import (
    DecisionGraph,
    DiffEntry,
    ReviseRequest,
    Timeline,
    TimelineEntry,
)
from app.schemas.decision import Revision as ApiRevision
from app.services.contradiction import human
from app.services.decision_service import CONFIRM_OPERATION
from app.services.errors import ServiceError, idempotency_conflict, not_found
from app.services.event_ingest import EVENT_OPERATION
from app.services.ids import Clock, IdFactory, aware, utc_now

REVISE_OPERATION = "revise_decision"
RESOLVED_BY_REVISION = "Review resolved by your revision."
CLOSED_BY_ARCHIVE = "Closed because the decision was archived."


def _stale(current: int) -> ServiceError:
    return ServiceError(
        409,
        "stale_version",
        f"This decision changed since you loaded it; it is now version {current}. "
        "Reload it and try again.",
    )


def _json(value: Any) -> Any:
    if isinstance(value, datetime):
        return aware(value).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return value


def _same(old: Any, new: Any) -> bool:
    if isinstance(old, datetime) and isinstance(new, datetime):
        return aware(old) == aware(new)
    return old == new


def _load(session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID) -> Decision:
    decision = repo.get_decision(session, owner_id, decision_id)
    if decision is None:
        raise not_found("Decision")
    return decision


# --- revise -----------------------------------------------------------------------------------


def revise_decision(
    session: Session,
    owner_id: uuid.UUID,
    decision_id: uuid.UUID,
    body: ReviseRequest,
    *,
    ids: IdFactory | None = None,
    clock: Clock = utc_now,
) -> DecisionGraph:
    """Apply a confirmed patch as a new version and resolve the decision's open reviews."""
    ids = ids or IdFactory()
    digest = idempotency.request_hash(
        {
            "decision_id": str(decision_id),
            **body.model_dump(mode="json", exclude={"idempotency_key"}),
        }
    )
    replay = _replay(session, owner_id, body.idempotency_key, digest)
    if replay is not None:
        return replay

    decision = _load(session, owner_id, decision_id)
    if decision.status == DecisionStatus.ARCHIVED:
        raise ServiceError(409, "decision_archived", "An archived decision cannot be revised.")
    if decision.current_version != body.expected_version:
        raise _stale(decision.current_version)

    records = repo.DecisionRecords(session, owner_id, decision)
    patch = body.patch
    assumptions = {a.id: a for a in records.assumptions}
    commitments = {c.id: c for c in records.commitments}
    unknown = [u.id for u in patch.assumption_updates if u.id not in assumptions]
    unknown += [u.id for u in patch.commitment_updates if u.id not in commitments]
    if unknown:
        raise ServiceError(422, "unknown_node", "The patch names a node of another decision.")
    reason = (body.reason or "").strip() or None
    if patch.new_commitments and reason is None:
        raise ServiceError(
            422, "reason_required", "Say why in `reason`; new commitments cite it as evidence."
        )

    now = clock()
    diff: list[DiffEntry] = []

    def change(row: Any, attr: str, field: str, new: Any) -> None:
        old = getattr(row, attr)
        if new is None or _same(old, new):
            return
        diff.append(DiffEntry(field=field, old=_json(old), new=_json(new)))
        setattr(row, attr, new)
        row.updated_at = now

    change(decision, "title", "title", patch.title)
    change(decision, "intention", "intention", patch.intention)
    change(decision, "effective_date", "effective_date", patch.effective_date)
    claim_changed: list[Assumption] = []
    for update in patch.assumption_updates:
        row = assumptions[update.id]
        before = len(diff)
        change(row, "claim", f"assumptions[{row.id}].claim", update.claim)
        if len(diff) > before:
            row.anchor_dates = []  # the new wording is not a quote; its dates are unverified
            claim_changed.append(row)
        change(row, "state", f"assumptions[{row.id}].state", update.state)
    for update in patch.commitment_updates:
        row = commitments[update.id]
        change(row, "action", f"commitments[{row.id}].action", update.action)
        change(row, "due_at", f"commitments[{row.id}].due_at", update.due_at)
        change(row, "status", f"commitments[{row.id}].status", update.status)
    if not diff and not patch.new_commitments:
        session.rollback()
        raise ServiceError(422, "no_changes", "The patch matches the current decision.")

    reason_evidence = None
    if reason is not None:
        reason_evidence = Evidence(
            id=ids.new(NodeKind.EVIDENCE),
            owner_id=owner_id,
            source_type=SourceType.USER_CONFIRMATION,
            source_ref=None,
            excerpt=reason,
            captured_at=now,
            claim_span=None,
            trust_tier=TrustTier.USER_CONFIRMED,
        )
        session.add(reason_evidence)
        session.flush()
        for row in claim_changed:
            _link(session, owner_id, NodeKind.ASSUMPTION, row.id, reason_evidence.id)

    for item in patch.new_commitments:
        row = Commitment(
            id=ids.new(NodeKind.COMMITMENT),
            owner_id=owner_id,
            decision_id=decision.id,
            action=item.action,
            due_at=item.due_at,
            status=CommitmentStatus.PENDING,
            external_action=False,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.flush()
        _link(session, owner_id, NodeKind.COMMITMENT, row.id, reason_evidence.id)
        session.add(
            Edge(
                id=ids.new("edge"),
                owner_id=owner_id,
                from_kind=NodeKind.COMMITMENT,
                from_id=row.id,
                relation=Relation.DEPENDS_ON,
                to_kind=NodeKind.DECISION,
                to_id=decision.id,
                status=EdgeStatus.CONFIRMED,
                provenance_evidence_id=reason_evidence.id,
                created_at=now,
            )
        )
        diff.append(
            DiffEntry(
                field=f"commitments[{row.id}]",
                old=None,
                new={"action": item.action, "due_at": _json(item.due_at)},
            )
        )

    reason_id = reason_evidence.id if reason_evidence else None
    try:
        _bump(session, owner_id, decision, diff, reason_id, ids, now)
        closed = alert_repo.close(
            alert_repo.open_alerts(session, owner_id, decision_id=decision.id),
            state=AlertState.RESOLVED,
            now=now,
            note=RESOLVED_BY_REVISION,
            evidence_id=reason_id,
        )
        alert_repo.settle(session, owner_id, closed, now=now, restore_assumptions=False)
        session.flush()
        graph = repo.DecisionRecords(session, owner_id, decision).to_api()
        idempotency.remember(
            session,
            owner_id=owner_id,
            key=body.idempotency_key,
            operation=REVISE_OPERATION,
            request_digest=digest,
            status_code=200,
            response=graph.model_dump(mode="json"),
        )
        session.commit()
    except IntegrityError:
        # The same request committed concurrently (replay it), or another write took
        # this version number first.
        session.rollback()
        replay = _replay(session, owner_id, body.idempotency_key, digest)
        if replay is not None:
            return replay
        raise _stale(_current_version(session, owner_id, decision_id)) from None
    return graph


def _link(
    session: Session, owner_id: uuid.UUID, kind: NodeKind, node_id: uuid.UUID, evidence_id
) -> None:
    session.add(
        NodeEvidence(owner_id=owner_id, node_kind=kind, node_id=node_id, evidence_id=evidence_id)
    )


def _bump(
    session: Session,
    owner_id: uuid.UUID,
    decision: Decision,
    diff: list[DiffEntry],
    reason_evidence_id: uuid.UUID | None,
    ids: IdFactory,
    now: datetime,
) -> None:
    prior = decision.current_version
    decision.current_version = prior + 1
    decision.updated_at = now
    session.add(
        Revision(
            id=ids.new("revision"),
            owner_id=owner_id,
            decision_id=decision.id,
            prior_version=prior,
            new_version=prior + 1,
            diff_json=[entry.model_dump(mode="json") for entry in diff],
            changed_by="user",
            reason_evidence_id=reason_evidence_id,
            created_at=now,
        )
    )


def _current_version(session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID) -> int:
    current = repo.get_decision(session, owner_id, decision_id)
    return current.current_version if current else 0


def _replay(session: Session, owner_id: uuid.UUID, key: str, digest: str) -> DecisionGraph | None:
    record = idempotency.find(session, owner_id, key)
    if record is None:
        return None
    if record.operation != REVISE_OPERATION or record.request_hash != digest:
        raise idempotency_conflict(409)
    return DecisionGraph.model_validate(record.response_json)


# --- archive and delete -----------------------------------------------------------------------


def archive_decision(
    session: Session,
    owner_id: uuid.UUID,
    decision_id: uuid.UUID,
    *,
    ids: IdFactory | None = None,
    clock: Clock = utc_now,
) -> DecisionGraph:
    """Archive as a new version; open reviews close. Archiving twice changes nothing."""
    decision = _load(session, owner_id, decision_id)
    if decision.status != DecisionStatus.ARCHIVED:
        now = clock()
        diff = [DiffEntry(field="status", old=decision.status.value, new="archived")]
        decision.status = DecisionStatus.ARCHIVED
        try:
            _bump(session, owner_id, decision, diff, None, ids or IdFactory(), now)
            alert_repo.close(
                alert_repo.open_alerts(session, owner_id, decision_id=decision.id),
                state=AlertState.RESOLVED,
                now=now,
                note=CLOSED_BY_ARCHIVE,
            )
            session.commit()
        except IntegrityError:
            session.rollback()
            raise _stale(_current_version(session, owner_id, decision_id)) from None
    return repo.DecisionRecords(session, owner_id, decision).to_api()


def delete_decision(
    session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID, *, confirm: bool
) -> None:
    """Irreversibly delete the decision and the data that exists only because of it.

    Removed: its nodes, edges, evidence links, alerts, revisions, saved proposals, the
    user's quotes that nothing else cites, and stored confirm/revise/dismiss responses.
    Events and their evidence are source records and stay; stored event results that
    named this decision are scrubbed of it so retries still replay.
    """
    if not confirm:
        raise ServiceError(422, "confirmation_required", "Pass confirm=true to delete.")
    decision = _load(session, owner_id, decision_id)
    records = repo.DecisionRecords(session, owner_id, decision)
    node_ids = [decision.id, *(a.id for a in records.assumptions)]
    node_ids += [c.id for c in records.commitments]
    alerts = list(
        session.scalars(
            select(ReviewAlert).where(
                ReviewAlert.owner_id == owner_id, ReviewAlert.decision_id == decision.id
            )
        )
    )
    evidence_ids = {e.id for e in records.evidence}
    for alert in alerts:
        evidence_ids |= {alert.original_evidence_id, alert.new_evidence_id}
        if alert.resolution_evidence_id:
            evidence_ids.add(alert.resolution_evidence_id)
    hidden = {str(i) for i in [*node_ids, *(a.id for a in alerts)]}

    _forget_responses(session, owner_id, str(decision.id), hidden)
    owned = (ReviewAlert.owner_id == owner_id, ReviewAlert.decision_id == decision.id)
    session.execute(delete(ReviewAlert).where(*owned))
    session.execute(
        delete(Revision).where(Revision.owner_id == owner_id, Revision.decision_id == decision.id)
    )
    session.execute(
        delete(Edge).where(
            Edge.owner_id == owner_id, or_(Edge.from_id.in_(node_ids), Edge.to_id.in_(node_ids))
        )
    )
    session.execute(
        delete(NodeEvidence).where(
            NodeEvidence.owner_id == owner_id, NodeEvidence.node_id.in_(node_ids)
        )
    )
    session.execute(
        delete(DecisionProposalRecord).where(
            DecisionProposalRecord.owner_id == owner_id,
            DecisionProposalRecord.confirmed_decision_id == decision.id,
        )
    )
    for model in (Commitment, Assumption):
        session.execute(
            delete(model).where(model.owner_id == owner_id, model.decision_id == decision.id)
        )
    session.execute(
        delete(Decision).where(Decision.owner_id == owner_id, Decision.id == decision.id)
    )
    _delete_orphaned_quotes(session, owner_id, evidence_ids)
    session.commit()


def _forget_responses(
    session: Session, owner_id: uuid.UUID, decision_id: str, hidden: set[str]
) -> None:
    rows = session.scalars(select(IdempotencyRecord).where(IdempotencyRecord.owner_id == owner_id))
    for record in rows:
        body = record.response_json
        if record.operation in (CONFIRM_OPERATION, REVISE_OPERATION):
            if body.get("decision", {}).get("id") == decision_id:
                session.delete(record)
        elif record.operation == "dismiss_alert":
            if body.get("decision_id") == decision_id:
                session.delete(record)
        elif record.operation == EVENT_OPERATION:
            impact = body["impact"]
            named = [
                "candidate_assumption_ids",
                "review_decision_ids",
                "review_commitment_ids",
                "alert_ids",
            ]
            if not any(i in hidden for k in named for i in impact[k]):
                continue
            scrubbed = {k: [i for i in impact[k] if i not in hidden] for k in named}
            if not scrubbed["review_decision_ids"]:
                scrubbed |= {"status": "no_impact", "certainty": "none"}
            scrubbed["explanation"] = "A decision this update affected was deleted."
            record.response_json = {**body, "impact": {**impact, **scrubbed}}


def _delete_orphaned_quotes(
    session: Session, owner_id: uuid.UUID, evidence_ids: set[uuid.UUID]
) -> None:
    """Delete the user's quotes nothing cites any more. Event evidence is kept."""
    for evidence_id in evidence_ids:
        cited = (
            session.scalar(
                select(NodeEvidence.node_id).where(NodeEvidence.evidence_id == evidence_id).limit(1)
            )
            or session.scalar(
                select(Edge.id).where(Edge.provenance_evidence_id == evidence_id).limit(1)
            )
            or session.scalar(
                select(ReviewAlert.id)
                .where(
                    or_(
                        ReviewAlert.original_evidence_id == evidence_id,
                        ReviewAlert.new_evidence_id == evidence_id,
                        ReviewAlert.resolution_evidence_id == evidence_id,
                    )
                )
                .limit(1)
            )
            or session.scalar(
                select(Revision.id).where(Revision.reason_evidence_id == evidence_id).limit(1)
            )
        )
        if cited is None:
            session.execute(
                delete(Evidence).where(
                    Evidence.owner_id == owner_id,
                    Evidence.id == evidence_id,
                    Evidence.event_id.is_(None),
                )
            )


# --- timeline ---------------------------------------------------------------------------------

_RANK = {
    "decision_created": 0,
    "evidence_added": 1,
    "alert_opened": 2,
    "decision_revised": 3,
    "decision_archived": 3,
    "alert_dismissed": 4,
    "alert_resolved": 4,
}
SOURCE_SAID = {
    SourceType.USER_CONVERSATION: "You said",
    SourceType.MOCK_CALENDAR: "Your calendar changed",
}


def _revision_summary(diff: list[dict], records: repo.DecisionRecords) -> str:
    """'You renamed it to ..., moved it to ... and added ...', from the stored diff."""
    claims = {str(a.id): a.claim for a in records.assumptions}
    actions = {str(c.id): c.action for c in records.commitments}
    parts: list[str] = []
    touched: set[str] = set()
    for entry in diff:
        field, new = entry["field"], entry["new"]
        node = field.split("[", 1)[1].split("]", 1)[0] if "[" in field else None
        if field == "title":
            parts.append(f'renamed it to "{new}"')
        elif field == "effective_date":
            parts.append(f"moved it to {human(new)}" if new else "cleared its date")
        elif field == "intention":
            parts.append("updated the intention")
        elif field.endswith("].state"):
            parts.append(f'marked "{claims.get(node, "an assumption")}" as {new}')
        elif field.endswith("].claim"):
            parts.append(f'reworded an assumption to "{new}"')
        elif field.startswith("commitments[") and field.endswith("]"):
            parts.append(f'added "{new["action"]}"')
        elif node and node not in touched:
            touched.add(node)
            parts.append(f'updated "{actions.get(node, "a commitment")}"')
    parts = [p for p in parts if p]
    if not parts:
        return "You revised this decision."
    text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return f"You {text}."


def _created_summary(records: repo.DecisionRecords) -> str:
    title = records.decision.title
    for revision in records.revisions:
        renamed = [e for e in revision.diff_json if e["field"] == "title"]
        if renamed:
            title = renamed[0]["old"]
            break
    quotes = {e.id: e.excerpt for e in records.evidence}
    reasons = [
        quotes[e.provenance_evidence_id]
        for e in records.edges
        if e.from_id == records.decision.id
        and e.relation == Relation.DEPENDS_ON
        and e.provenance_evidence_id in quotes
    ]
    because = f' because you said "{reasons[0]}"' if reasons else ""
    return f'You decided "{title}"{because}.'


def get_timeline(session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID) -> Timeline:
    """Cited history built from stored rows only; nothing is inferred or invented."""
    decision = _load(session, owner_id, decision_id)
    records = repo.DecisionRecords(session, owner_id, decision)
    revision_times = [aware(r.created_at) for r in records.revisions]

    def version_at(at: datetime) -> int:
        return 1 + sum(1 for t in revision_times if t <= at)

    entries: list[TimelineEntry] = []

    def add(at: datetime, kind: str, summary: str, evidence: list, **extra) -> None:
        at = aware(at)
        version = extra.pop("version", None) or version_at(at)
        entries.append(
            TimelineEntry(
                at=at,
                kind=kind,
                version=version,
                summary=summary,
                evidence_ids=[e for e in evidence if e is not None],
                **extra,
            )
        )

    created = aware(decision.created_at)
    quoted = [
        e.id
        for e in records.evidence
        if e.event_id is None and e.source_type == SourceType.USER_CONVERSATION
    ]
    add(created, "decision_created", _created_summary(records), quoted, version=1)
    for evidence in records.evidence:
        if evidence.event_id is not None:
            said = SOURCE_SAID.get(evidence.source_type, "New information")
            add(
                evidence.captured_at,
                "evidence_added",
                f'{said}: "{evidence.excerpt}"',
                [evidence.id],
            )

    alerts = session.scalars(
        select(ReviewAlert)
        .where(ReviewAlert.owner_id == owner_id, ReviewAlert.decision_id == decision.id)
        .order_by(ReviewAlert.created_at, ReviewAlert.id)
    )
    for alert in alerts:
        add(
            alert.created_at,
            "alert_opened",
            alert.reason,
            [alert.original_evidence_id, alert.new_evidence_id],
            alert_id=alert.id,
        )
        if alert.state == AlertState.DISMISSED and alert.closed_at:
            summary = f'You dismissed the review: "{alert.dismiss_reason}"'
            add(alert.closed_at, "alert_dismissed", summary, [], alert_id=alert.id)
        elif alert.state == AlertState.RESOLVED and alert.closed_at:
            add(
                alert.closed_at,
                "alert_resolved",
                alert.resolution_note or "Review resolved.",
                [alert.resolution_evidence_id],
                alert_id=alert.id,
            )

    for revision in records.revisions:
        archived = [e["field"] for e in revision.diff_json] == ["status"] and (
            revision.diff_json[0]["new"] == DecisionStatus.ARCHIVED.value
        )
        add(
            revision.created_at,
            "decision_archived" if archived else "decision_revised",
            "You archived this decision."
            if archived
            else _revision_summary(revision.diff_json, records),
            [revision.reason_evidence_id],
            version=revision.new_version,
            revision=ApiRevision(
                id=revision.id,
                decision_id=revision.decision_id,
                prior_version=revision.prior_version,
                new_version=revision.new_version,
                diff=revision.diff_json,
                changed_by="user",
                reason_evidence_id=revision.reason_evidence_id,
                created_at=aware(revision.created_at),
            ),
        )

    entries.sort(key=lambda e: (e.at, _RANK[e.kind]))
    return Timeline(
        decision_id=decision.id, current_version=decision.current_version, entries=entries
    )
