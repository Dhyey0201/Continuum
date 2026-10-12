from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AwareDatetime, Field, StringConstraints, field_validator, model_validator

from app.schemas.common import (
    SCHEMA_VERSION,
    Confidence,
    ContractModel,
    EdgeStatus,
    EvidenceSpan,
    IdempotencyKey,
    Importance,
    LongText,
    Relation,
    ShortText,
)

MAX_ITEMS = 5
ProposalRef = Annotated[str, StringConstraints(pattern=r"^(decision|a[1-5]|c[1-5])$")]


def _check_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("timezone must be an IANA name such as America/Phoenix") from exc
    return value


class ExtractRequest(ContractModel):
    text: LongText
    timezone: str = Field(examples=["America/Phoenix"])
    source: Literal["user_conversation"] = "user_conversation"

    _tz = field_validator("timezone")(_check_timezone)


class ProposedDecision(ContractModel):
    title: ShortText
    intention: Annotated[str, StringConstraints(max_length=500)] | None = None
    effective_date: date | None = None
    evidence_span: EvidenceSpan | None = None


class ProposedReason(ContractModel):
    text: ShortText
    evidence_span: EvidenceSpan


class ProposedAssumption(ContractModel):
    ref: Annotated[str, StringConstraints(pattern=r"^a[1-5]$")]
    claim: ShortText
    valid_from: AwareDatetime | None = None
    valid_until: AwareDatetime | None = None
    importance: Importance = Importance.MEDIUM
    evidence_span: EvidenceSpan | None = None


class ProposedCommitment(ContractModel):
    ref: Annotated[str, StringConstraints(pattern=r"^c[1-5]$")]
    action: ShortText
    due_at: AwareDatetime | None = None
    evidence_span: EvidenceSpan | None = None


class ProposedEdge(ContractModel):
    from_ref: ProposalRef
    relation: Relation
    to_ref: ProposalRef
    status: Literal[EdgeStatus.STATED, EdgeStatus.SUGGESTED]
    evidence_span: EvidenceSpan | None = None


class TimeMention(ContractModel):
    text: ShortText
    resolved: str | None = Field(
        default=None, description="ISO-8601 date or datetime, or null when ambiguous"
    )
    evidence_span: EvidenceSpan


class ExtractionInfo(ContractModel):
    mode: Literal["bedrock", "deterministic_demo"]
    model_id: str | None = None


class DecisionProposal(ContractModel):
    """An extracted draft. Not persisted until the user confirms it."""

    proposal_id: UUID
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    input_text: LongText
    timezone: str
    decision: ProposedDecision
    stated_reasons: list[ProposedReason] = Field(default_factory=list, max_length=MAX_ITEMS)
    assumptions: list[ProposedAssumption] = Field(default_factory=list, max_length=MAX_ITEMS)
    commitments: list[ProposedCommitment] = Field(default_factory=list, max_length=MAX_ITEMS)
    edges: list[ProposedEdge] = Field(default_factory=list, max_length=20)
    time_mentions: list[TimeMention] = Field(default_factory=list, max_length=10)
    questions: list[ShortText] = Field(default_factory=list, max_length=MAX_ITEMS)
    warnings: list[ShortText] = Field(default_factory=list, max_length=10)
    confidence: Confidence
    extraction: ExtractionInfo

    _tz = field_validator("timezone")(_check_timezone)

    @model_validator(mode="after")
    def _verify_grounding(self) -> Self:
        for span in self._spans():
            if self.input_text[span.start : span.end] != span.text:
                raise ValueError(f"evidence span {span.text!r} is not a substring at its offsets")

        refs = {"decision"} | {a.ref for a in self.assumptions} | {c.ref for c in self.commitments}
        if len(refs) != 1 + len(self.assumptions) + len(self.commitments):
            raise ValueError("assumption and commitment refs must be unique")
        for edge in self.edges:
            if edge.from_ref not in refs or edge.to_ref not in refs:
                raise ValueError(f"edge references unknown node {edge.from_ref}->{edge.to_ref}")
            if edge.from_ref == edge.to_ref:
                raise ValueError("edge cannot point to itself")
            if edge.status == EdgeStatus.STATED and edge.evidence_span is None:
                raise ValueError("a stated edge needs the user's quote as evidence_span")
        return self

    def _spans(self) -> list[EvidenceSpan]:
        items = [self.decision, *self.stated_reasons, *self.assumptions, *self.commitments]
        items += [*self.edges, *self.time_mentions]
        return [item.evidence_span for item in items if item.evidence_span is not None]


class ConfirmDecisionRequest(ContractModel):
    proposal: DecisionProposal
    explicit_confirmation: Literal[True]
    idempotency_key: IdempotencyKey
