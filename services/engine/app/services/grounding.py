"""Turn a model candidate into a contract `DecisionProposal`, keeping only grounded content.

Deterministic rules (spec §7.1):
- every quote must appear in the user's text; it becomes an `EvidenceSpan` with real offsets
- a reason, or a stated edge, without a findable quote is dropped or downgraded to suggested
- an assumption quoted inside a stated reason is a stated dependency of the decision
- a date may only be used if one of the grounded time mentions resolves to that calendar day
- any quote that cannot be found lowers confidence to `low`

Warnings never contain the user's text, so they are safe to log and store.
"""

import unicodedata
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from app.schemas.common import Confidence, EdgeStatus, EvidenceSpan, Relation
from app.schemas.proposal import (
    DecisionProposal,
    ExtractionInfo,
    ProposedAssumption,
    ProposedCommitment,
    ProposedDecision,
    ProposedEdge,
    ProposedReason,
    TimeMention,
)
from app.services.candidate import ExtractionCandidate

MAX_WARNINGS = 10
_QUOTE_FOLD = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


class NoDecisionFound(Exception):
    """The text does not contain a decision the user could confirm."""


def normalize_text(value: str) -> str:
    return unicodedata.normalize("NFC", value)


def _fold(value: str) -> str:
    """Case- and quote-insensitive form with the same length, so offsets carry over."""
    folded = (char.lower() if len(char.lower()) == 1 else char for char in value)
    return "".join(folded).translate(_QUOTE_FOLD)


class _Grounder:
    def __init__(self, text: str, timezone: str) -> None:
        self.text = text
        self.folded_text = _fold(text)
        self.tz = ZoneInfo(timezone)
        self.warnings: list[str] = []
        self.fabricated = False
        self.mentioned_days: set[date] = set()

    def warn(self, message: str) -> None:
        if message not in self.warnings and len(self.warnings) < MAX_WARNINGS:
            self.warnings.append(message)

    def locate(self, quote: str | None) -> EvidenceSpan | None:
        """The span for `quote` (first occurrence), or None if it isn't in the text."""
        if not quote or not (needle := normalize_text(quote).strip()):
            return None
        start = self.text.find(needle)
        if start < 0:
            start = self.folded_text.find(_fold(needle))
        if start < 0:
            self.fabricated = True
            return None
        end = start + len(needle)
        return EvidenceSpan(start=start, end=end, text=self.text[start:end])

    def resolve_mention(self, value: str | None) -> str | None:
        """Validate a time mention's resolution and remember which calendar day it names."""
        if value is None:
            return None
        try:
            if len(value) == 10:
                self.mentioned_days.add(date.fromisoformat(value))
                return value
            moment = datetime.fromisoformat(value)
        except ValueError:
            self.warn("A time in your text couldn't be read, so it was left unresolved.")
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=self.tz)
            value = moment.isoformat()
        self.mentioned_days.add(moment.astimezone(self.tz).date())
        return value

    def grounded_date(self, value: str | None, what: str) -> date | None:
        if value is None:
            return None
        try:
            day = date.fromisoformat(value[:10])
        except ValueError:
            day = None
        if day is None or day not in self.mentioned_days:
            self.warn(f"Removed a {what} that isn't mentioned in your text.")
            return None
        return day

    def grounded_datetime(self, value: str | None, what: str) -> datetime | None:
        if value is None:
            return None
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            moment = None
        if moment is not None and moment.tzinfo is None:
            moment = moment.replace(tzinfo=self.tz)
        if moment is None or moment.astimezone(self.tz).date() not in self.mentioned_days:
            self.warn(f"Removed a {what} that isn't mentioned in your text.")
            return None
        return moment.astimezone(ZoneInfo("UTC"))


def _state_reason_dependencies(
    edges: list[ProposedEdge],
    reasons: list[ProposedReason],
    assumptions: list[ProposedAssumption],
) -> None:
    """The decision DEPENDS_ON an assumption the user quoted inside their own stated reason.

    "since my presentation is Friday" states the link even when the model marks it as only
    suggested, or leaves it out. The reason's quote becomes the link's evidence.
    """
    for assumption in assumptions:
        quoted = assumption.evidence_span
        if quoted is None:
            continue
        reason = next(
            (
                r
                for r in reasons
                if r.evidence_span.start <= quoted.start and quoted.end <= r.evidence_span.end
            ),
            None,
        )
        if reason is None:
            continue
        stated = ProposedEdge(
            from_ref="decision",
            relation=Relation.DEPENDS_ON,
            to_ref=assumption.ref,
            status=EdgeStatus.STATED,
            evidence_span=reason.evidence_span,
        )
        for i, edge in enumerate(edges):
            if (edge.from_ref, edge.relation, edge.to_ref) == (
                "decision",
                Relation.DEPENDS_ON,
                assumption.ref,
            ):
                if edge.status != EdgeStatus.STATED:
                    edges[i] = stated
                break
        else:
            edges.append(stated)


def ground_candidate(
    candidate: ExtractionCandidate,
    *,
    input_text: str,
    timezone: str,
    proposal_id: UUID,
    extraction: ExtractionInfo,
) -> DecisionProposal:
    if candidate.decision is None:
        raise NoDecisionFound
    g = _Grounder(input_text, timezone)

    time_mentions = []
    for mention in candidate.time_mentions:
        span = g.locate(mention.quote)
        if span is None:
            g.warn("Left out a time that isn't in your text.")
            continue
        resolved = g.resolve_mention(mention.resolved)
        time_mentions.append(TimeMention(text=span.text, resolved=resolved, evidence_span=span))

    decision_span = g.locate(candidate.decision.quote)
    if decision_span is None:
        g.warn("The decision isn't directly quoted from your text; check it before saving.")
    decision = ProposedDecision(
        title=candidate.decision.title,
        intention=candidate.decision.intention,
        effective_date=g.grounded_date(candidate.decision.effective_date, "decision date"),
        evidence_span=decision_span,
    )

    reasons = []
    for reason in candidate.stated_reasons:
        span = g.locate(reason.quote)
        if span is None:
            g.warn("Left out a reason that isn't quoted from your text.")
            continue
        reasons.append(ProposedReason(text=reason.text, evidence_span=span))

    # Keep grounded items and renumber them a1.., c1.. so edges stay consistent.
    ref_map: dict[str, str] = {"decision": "decision"}
    assumptions = []
    for item in candidate.assumptions:
        span = g.locate(item.quote)
        if item.ref in ref_map or (item.quote and span is None):
            g.warn("Left out an assumption that isn't supported by your text.")
            continue
        if span is None:
            g.warn("Some assumptions are inferred, not quoted; check them before saving.")
        ref = f"a{len(assumptions) + 1}"
        ref_map[item.ref] = ref
        assumptions.append(
            ProposedAssumption(
                ref=ref,
                claim=item.claim,
                valid_from=g.grounded_datetime(item.valid_from, "validity date"),
                valid_until=g.grounded_datetime(item.valid_until, "validity date"),
                importance=item.importance,
                evidence_span=span,
            )
        )

    commitments = []
    for item in candidate.commitments:
        span = g.locate(item.quote)
        if item.ref in ref_map or (item.quote and span is None):
            g.warn("Left out a commitment that isn't supported by your text.")
            continue
        ref = f"c{len(commitments) + 1}"
        ref_map[item.ref] = ref
        commitments.append(
            ProposedCommitment(
                ref=ref,
                action=item.action,
                due_at=g.grounded_datetime(item.due_at, "due date"),
                evidence_span=span,
            )
        )

    edges = []
    seen_edges: set[tuple[str, str, str]] = set()
    for edge in candidate.edges:
        from_ref, to_ref = ref_map.get(edge.from_ref), ref_map.get(edge.to_ref)
        key = (from_ref or "", edge.relation.value, to_ref or "")
        if from_ref is None or to_ref is None or from_ref == to_ref or key in seen_edges:
            continue
        seen_edges.add(key)
        span = g.locate(edge.quote)
        if edge.quote and span is None:
            g.warn("A link you didn't state was marked as suggested.")
        edges.append(
            ProposedEdge(
                from_ref=from_ref,
                relation=edge.relation,
                to_ref=to_ref,
                status=EdgeStatus.STATED if span else EdgeStatus.SUGGESTED,
                evidence_span=span,
            )
        )
    _state_reason_dependencies(edges, reasons, assumptions)

    return DecisionProposal(
        proposal_id=proposal_id,
        input_text=input_text,
        timezone=timezone,
        decision=decision,
        stated_reasons=reasons,
        assumptions=assumptions,
        commitments=commitments,
        edges=edges,
        time_mentions=time_mentions,
        questions=candidate.questions,
        warnings=g.warnings,
        confidence=Confidence.LOW if g.fabricated else candidate.confidence,
        extraction=extraction,
    )
