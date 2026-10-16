"""Contradiction policy (spec §5.2, §7.2 steps 5-7): what a matched change does.

- A verified date change that breaks the order the user planned around challenges the
  assumption, flags each dependent decision `needs_review` and opens one alert per decision.
- A verified date change that keeps that order is recorded but raises nothing: if the
  presentation moves from Friday to Thursday, the Saturday visit is still after it.
- A possible change (a status, an unquoted date) opens an alert that says "Possible change
  — please confirm" and changes no state; only the user can act on ambiguous news.
- A change back to the day the user quoted closes the alerts it caused and restores the
  assumption.
- An event older than the user's own statement cannot overrule it: at most it is a
  possible change, and it never closes a review.

Alerts need the user's original quote; no quote means no actionable alert. One open alert
exists per decision, assumption and change, however many sources report that change.
Explanations are templates over stored rows and the event's facts, never model output.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Assumption, Commitment, Decision, Event, Evidence, NodeEvidence, ReviewAlert
from app.models.domain import AlertState
from app.repositories import alerts as alert_repo
from app.schemas.common import (
    AssumptionState,
    Certainty,
    CommitmentStatus,
    DecisionStatus,
    Importance,
    NodeKind,
    Severity,
    SourceType,
)
from app.schemas.event import EventRequest, Impact
from app.services.event_matching import Match, as_day, match_facts
from app.services.graph_impact import edge_dependents, traverse
from app.services.ids import IdFactory, aware

NO_IMPACT = "No affected commitments."
REVERTED_NOTE = "Resolved: the change was reversed."
SOURCE_SAYS = {
    SourceType.USER_CONVERSATION: "You then said",
    SourceType.MOCK_CALENDAR: "Your calendar now shows",
}
_LOWER = {Severity.HIGH: Severity.MEDIUM, Severity.MEDIUM: Severity.LOW, Severity.LOW: Severity.LOW}


@dataclass(frozen=True)
class Finding:
    """A decision that needs review because of one matched change."""

    match: Match
    decision: Decision
    commitments: list[Commitment]
    original: Evidence

    @property
    def verified(self) -> bool:
        return self.match.certainty == Certainty.VERIFIED_CHANGE


def assess(
    session: Session,
    owner_id: uuid.UUID,
    body: EventRequest,
    event: Event,
    new_evidence: Evidence,
    *,
    ids: IdFactory,
    now: datetime,
) -> Impact:
    """Apply the policy to a stored event and return its impact. Does not commit."""
    matches = match_facts(body.facts, _live_assumptions(session, owner_id))
    if not matches:
        return _no_impact([new_evidence.id], NO_IMPACT)

    candidate_ids = [m.assumption.id for m in matches]
    originals = _original_evidence(session, owner_id, candidate_ids)
    evidence_refs = [*dict.fromkeys(originals[a].id for a in candidate_ids if a in originals)]
    evidence_refs.append(new_evidence.id)
    for assumption_id in candidate_ids:
        session.add(
            NodeEvidence(
                owner_id=owner_id,
                node_kind=NodeKind.ASSUMPTION,
                node_id=assumption_id,
                evidence_id=new_evidence.id,
            )
        )

    notes: list[str] = []
    findings: list[Finding] = []
    for match in matches:
        original = originals.get(match.assumption.id)
        if original is None:
            continue  # no quote, no actionable alert
        older = aware(body.event_time) < aware(original.captured_at)
        if match.reverts:
            if older:
                notes.append(_consistent(match))
            else:
                notes.append(_revert(session, owner_id, match, new_evidence, now))
            continue
        if older:
            # The user spoke after this update, so it can only raise a question.
            match = replace(match, certainty=Certainty.POSSIBLE_CHANGE)
        decisions, commitments = _dependents(session, owner_id, match.assumption)
        for decision in decisions:
            if match.certainty == Certainty.VERIFIED_CHANGE and not _breaks_order(match, decision):
                notes.append(_order_kept(match, decision))
                continue
            mine = [c for c in commitments if c.decision_id == decision.id]
            findings.append(Finding(match, decision, mine, original))

    # Per decision, the most certain finding wins.
    findings.sort(key=lambda f: not f.verified)
    by_decision = {}
    for finding in findings:
        by_decision.setdefault(finding.decision.id, finding)
    findings = list(by_decision.values())
    if not findings:
        return _no_impact(evidence_refs, notes[0] if notes else NO_IMPACT, candidate_ids)

    alert_ids = [
        _open_alert(session, owner_id, finding, event, new_evidence, body.source, ids, now)
        for finding in findings
    ]
    verified = any(f.verified for f in findings)
    commitment_ids = [c.id for f in findings for c in f.commitments]
    return Impact(
        candidate_assumption_ids=candidate_ids,
        review_decision_ids=[f.decision.id for f in findings],
        review_commitment_ids=list(dict.fromkeys(commitment_ids)),
        alert_ids=alert_ids,
        status="needs_review" if verified else "possible_change",
        explanation=explain(findings[0], body.source),
        evidence_refs=evidence_refs,
        certainty=Certainty.VERIFIED_CHANGE if verified else Certainty.POSSIBLE_CHANGE,
    )


# --- policy -----------------------------------------------------------------------------------


def _breaks_order(match: Match, decision: Decision) -> bool:
    """Whether a date move changes the order between the anchored event and the decision.

    Unknown dates, or an event on the decision's own day, always count as breaking it.
    """
    old, new, day = as_day(match.fact.old), as_day(match.fact.new), decision.effective_date
    if day is None or old is None or new is None or old == day:
        return True
    return new >= day if old < day else new <= day


def severity(finding: Finding) -> Severity:
    by_importance = Severity(finding.match.assumption.importance.value)
    if finding.match.assumption.importance == Importance.LOW and finding.commitments:
        by_importance = Severity.MEDIUM  # a pending commitment is at stake
    return by_importance if finding.verified else _LOWER[by_importance]


def _open_alert(
    session: Session,
    owner_id: uuid.UUID,
    finding: Finding,
    event: Event,
    new_evidence: Evidence,
    source: SourceType,
    ids: IdFactory,
    now: datetime,
) -> uuid.UUID:
    assumption, decision, fact = finding.match.assumption, finding.decision, finding.match.fact
    key = f"{decision.id}:{assumption.id}:{fact.field}:{fact.new}"
    existing = alert_repo.open_alerts(session, owner_id, dedupe_key=key)
    if existing:
        alert = existing[0]
        if finding.verified and alert.certainty != Certainty.VERIFIED_CHANGE:
            # A trusted report confirms what an earlier one only suggested.
            alert.certainty = finding.match.certainty
            alert.severity = severity(finding)
            alert.reason = explain(finding, source)
            alert.event_id, alert.new_evidence_id = event.id, new_evidence.id
            alert.updated_at = now
            _flag(finding, now)
        return alert.id
    alert = ReviewAlert(
        id=ids.new("alert"),
        owner_id=owner_id,
        decision_id=decision.id,
        event_id=event.id,
        assumption_id=assumption.id,
        impacted=[
            {"kind": NodeKind.ASSUMPTION.value, "id": str(assumption.id)},
            {"kind": NodeKind.DECISION.value, "id": str(decision.id)},
            *({"kind": NodeKind.COMMITMENT.value, "id": str(c.id)} for c in finding.commitments),
        ],
        state=AlertState.OPEN,
        reason=explain(finding, source),
        severity=severity(finding),
        certainty=finding.match.certainty,
        original_evidence_id=finding.original.id,
        new_evidence_id=new_evidence.id,
        dedupe_key=key,
        created_at=now,
        updated_at=now,
    )
    try:
        with session.begin_nested():
            session.add(alert)
    except IntegrityError:
        # Another delivery of the same change opened it concurrently.
        return alert_repo.open_alerts(session, owner_id, dedupe_key=key)[0].id
    if finding.verified:
        _flag(finding, now)
    return alert.id


def _flag(finding: Finding, now: datetime) -> None:
    """A verified conflict challenges the assumption and flags the decision for review."""
    assumption, decision = finding.match.assumption, finding.decision
    if assumption.state in (AssumptionState.ACTIVE, AssumptionState.RESTORED):
        assumption.state = AssumptionState.CHALLENGED
        assumption.updated_at = now
    if decision.status == DecisionStatus.ACTIVE:
        decision.status = DecisionStatus.NEEDS_REVIEW
        decision.updated_at = now


def _revert(
    session: Session, owner_id: uuid.UUID, match: Match, new_evidence: Evidence, now: datetime
) -> str:
    opened = alert_repo.open_alerts(session, owner_id, assumption_id=match.assumption.id)
    closed = alert_repo.close(
        opened, state=AlertState.RESOLVED, now=now, note=REVERTED_NOTE, evidence_id=new_evidence.id
    )
    alert_repo.settle(session, owner_id, closed, now=now, restore_assumptions=True)
    when = human(match.fact.new)
    if closed:
        return f'"{match.fact.subject}" is back to {when}, as you said, so the review was closed.'
    return _consistent(match)


def _consistent(match: Match) -> str:
    return f'"{match.fact.subject}" is {human(match.fact.new)}, as you said. Nothing needs review.'


def _order_kept(match: Match, decision: Decision) -> str:
    """Only called when `_breaks_order` found both days and the decision's day."""
    fact = match.fact
    side = "after" if as_day(fact.old) < decision.effective_date else "before"
    return (
        f'"{fact.subject}" moved from {human(fact.old)} to {human(fact.new)}. '
        f'"{decision.title}" on {_long(decision.effective_date)} is still {side} it, '
        "so nothing needs review."
    )


# --- explanations -----------------------------------------------------------------------------


def _long(day: date) -> str:
    return f"{day:%A}, {day:%B} {day.day}"


def human(value: str | None) -> str:
    """A fact value for people: dates as weekdays, anything else quoted as given."""
    if value is None:
        return "nothing"
    if len(value) == 10 and as_day(value) is not None:
        return _long(as_day(value))
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return f'"{value}"'
    clock = f"{moment:%I:%M %p}".lstrip("0")
    return f"{_long(moment.date())} at {clock}"


def _quoted_list(labels: list[str]) -> str:
    quoted = [f'"{label}"' for label in labels]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]


def explain(finding: Finding, source: SourceType) -> str:
    """Original quote, what changed and what it may affect, from stored tuples only."""
    fact, decision = finding.match.fact, finding.decision
    is_date = as_day(fact.old) is not None and as_day(fact.new) is not None
    verb = "moved" if is_date else "changed"
    change = f'{SOURCE_SAYS[source]} "{fact.subject}" {verb} from {human(fact.old)} to '
    change += f"{human(fact.new)}"
    actions = [c.action for c in finding.commitments]
    if finding.verified:
        affected = "this decision" + (f" and {_quoted_list(actions)}" if actions else "")
        return (
            f'You decided "{decision.title}" because you said "{finding.original.excerpt}". '
            f"{change}, so {affected} may need review."
        )
    affects = f" It may affect {_quoted_list(actions)}." if actions else ""
    return (
        f'Possible change — please confirm. {change}. "{decision.title}" was based on '
        f'"{finding.match.assumption.claim}".{affects}'
    )


# --- lookups ----------------------------------------------------------------------------------


def _no_impact(evidence_refs: list[uuid.UUID], explanation: str, candidates=()) -> Impact:
    return Impact(
        candidate_assumption_ids=list(candidates),
        review_decision_ids=[],
        review_commitment_ids=[],
        alert_ids=[],
        status="no_impact",
        explanation=explanation,
        evidence_refs=evidence_refs,
        certainty=Certainty.NONE,
    )


def _live_assumptions(session: Session, owner_id: uuid.UUID) -> list[Assumption]:
    return list(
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


def _original_evidence(
    session: Session, owner_id: uuid.UUID, assumption_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Evidence]:
    """The user's own first quote behind each assumption (never an event's text)."""
    rows = session.execute(
        select(NodeEvidence.node_id, Evidence)
        .join(Evidence, Evidence.id == NodeEvidence.evidence_id)
        .where(
            NodeEvidence.owner_id == owner_id,
            NodeEvidence.node_kind == NodeKind.ASSUMPTION,
            NodeEvidence.node_id.in_(assumption_ids),
            Evidence.event_id.is_(None),
            Evidence.deleted_at.is_(None),
        )
        .order_by(Evidence.captured_at, Evidence.id)
    ).all()
    first: dict[uuid.UUID, Evidence] = {}
    for node_id, evidence in rows:
        first.setdefault(node_id, evidence)
    return first


def _dependents(
    session: Session, owner_id: uuid.UUID, assumption: Assumption
) -> tuple[list[Decision], list[Commitment]]:
    """Live decisions and pending commitments that depend on the assumption, BFS order."""
    reached = traverse(
        [(NodeKind.ASSUMPTION, assumption.id)], edge_dependents(session, owner_id)
    ).nodes
    decisions = _live(
        session, owner_id, Decision, [n.id for n in reached if n.kind == NodeKind.DECISION]
    )
    commitments = _live(
        session, owner_id, Commitment, [n.id for n in reached if n.kind == NodeKind.COMMITMENT]
    )
    return (
        [d for d in decisions if d.status != DecisionStatus.ARCHIVED],
        [c for c in commitments if c.status == CommitmentStatus.PENDING],
    )


def _live(session: Session, owner_id: uuid.UUID, model, ids: list[uuid.UUID]) -> list:
    if not ids:
        return []
    rows = {
        row.id: row
        for row in session.scalars(
            select(model).where(
                model.owner_id == owner_id, model.id.in_(ids), model.deleted_at.is_(None)
            )
        )
    }
    return [rows[i] for i in ids if i in rows]
