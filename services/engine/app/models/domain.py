"""Persistent domain model (spec §5).

Every owned row carries `owner_id`; repositories must filter on it for every query.
Enum-like columns are VARCHAR + CHECK constraints so migrations stay simple.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.schemas.common import (
    AssumptionState,
    Certainty,
    CommitmentStatus,
    DecisionStatus,
    EdgeStatus,
    Importance,
    NodeKind,
    Relation,
    Severity,
    SourceType,
    TrustTier,
)

JsonB = JSON().with_variant(JSONB(), "postgresql")


class AlertState(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"
    RESOLVED = "resolved"


class ValidationStatus(StrEnum):
    VALID = "valid"
    REPAIRED = "repaired"
    INVALID = "invalid"
    FAILED = "failed"


def _enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _owner() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _updated() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


def _deleted() -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True))


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[uuid.UUID] = _uuid_pk()
    display_name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = _created()


class Consent(Base):
    __tablename__ = "consent"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    capture_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    cloud_processing_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    source_permissions_json: Mapped[dict[str, Any]] = mapped_column(JsonB, default=dict)
    effective_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class Decision(Base):
    __tablename__ = "decision"
    __table_args__ = (CheckConstraint("current_version >= 1", name="version_positive"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    title: Mapped[str] = mapped_column(String(200))
    intention: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[DecisionStatus] = mapped_column(
        _enum(DecisionStatus, "decision_status"), default=DecisionStatus.ACTIVE, index=True
    )
    effective_date: Mapped[date | None] = mapped_column(Date)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()
    deleted_at: Mapped[datetime | None] = _deleted()


class Assumption(Base):
    __tablename__ = "assumption"

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    decision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("decision.id", ondelete="CASCADE"), index=True
    )
    claim: Mapped[str] = mapped_column(String(200))
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    state: Mapped[AssumptionState] = mapped_column(
        _enum(AssumptionState, "assumption_state"), default=AssumptionState.ACTIVE
    )
    importance: Mapped[Importance] = mapped_column(
        _enum(Importance, "importance"), default=Importance.MEDIUM
    )
    # ISO days named by the user's quote for this assumption (from grounded time mentions).
    # Lets event ingestion verify a date change deterministically instead of parsing prose.
    anchor_dates: Mapped[list[str]] = mapped_column(JsonB, default=list, server_default="[]")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()
    deleted_at: Mapped[datetime | None] = _deleted()


class Commitment(Base):
    __tablename__ = "commitment"
    __table_args__ = (CheckConstraint("external_action = false", name="app_owned_only"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    decision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("decision.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(200))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[CommitmentStatus] = mapped_column(
        _enum(CommitmentStatus, "commitment_status"), default=CommitmentStatus.PENDING
    )
    external_action: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()
    deleted_at: Mapped[datetime | None] = _deleted()


class Event(Base):
    __tablename__ = "event"
    __table_args__ = (
        UniqueConstraint(
            "owner_id", "source", "source_event_id", "source_version", name="uq_event_source"
        ),
        UniqueConstraint("owner_id", "idempotency_key", name="uq_event_idempotency"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    event_type: Mapped[str] = mapped_column(String(50))
    source: Mapped[SourceType] = mapped_column(_enum(SourceType, "event_source"))
    source_event_id: Mapped[str] = mapped_column(String(200))
    source_version: Mapped[int] = mapped_column(Integer, default=1)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = _created()
    payload_hash: Mapped[str] = mapped_column(String(64))
    canonical_facts: Mapped[list[dict[str, Any]]] = mapped_column(JsonB)
    idempotency_key: Mapped[str] = mapped_column(String(128))


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    source_type: Mapped[SourceType] = mapped_column(_enum(SourceType, "evidence_source"))
    source_ref: Mapped[str | None] = mapped_column(String(200))
    excerpt: Mapped[str] = mapped_column(Text)
    captured_at: Mapped[datetime] = _created()
    claim_span: Mapped[dict[str, int] | None] = mapped_column(JsonB)
    trust_tier: Mapped[TrustTier] = mapped_column(_enum(TrustTier, "trust_tier"))
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("event.id", ondelete="SET NULL"), index=True
    )
    deleted_at: Mapped[datetime | None] = _deleted()


class NodeEvidence(Base):
    """Which evidence supports which decision/assumption/commitment."""

    __tablename__ = "node_evidence"

    owner_id: Mapped[uuid.UUID] = _owner()
    node_kind: Mapped[NodeKind] = mapped_column(_enum(NodeKind, "node_kind"), primary_key=True)
    node_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    evidence_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), primary_key=True
    )


class Edge(Base):
    """Directed relation; `A DEPENDS_ON B` means A may need review when B changes."""

    __tablename__ = "edge"
    __table_args__ = (
        UniqueConstraint(
            "owner_id", "from_kind", "from_id", "relation", "to_kind", "to_id", name="uq_edge"
        ),
        CheckConstraint("NOT (from_kind = to_kind AND from_id = to_id)", name="no_self_loop"),
        CheckConstraint(
            "status = 'suggested' OR provenance_evidence_id IS NOT NULL",
            name="grounded",
        ),
        Index("ix_edge_reverse", "owner_id", "to_kind", "to_id", "relation"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    from_kind: Mapped[NodeKind] = mapped_column(_enum(NodeKind, "edge_from_kind"))
    from_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    relation: Mapped[Relation] = mapped_column(_enum(Relation, "edge_relation"))
    to_kind: Mapped[NodeKind] = mapped_column(_enum(NodeKind, "edge_to_kind"))
    to_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    status: Mapped[EdgeStatus] = mapped_column(_enum(EdgeStatus, "edge_status"))
    provenance_evidence_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = _created()
    deleted_at: Mapped[datetime | None] = _deleted()


class ReviewAlert(Base):
    __tablename__ = "review_alert"
    __table_args__ = (
        # One open alert per decision/event/change.
        Index(
            "uq_review_alert_open_dedupe",
            "owner_id",
            "dedupe_key",
            unique=True,
            postgresql_where=text("state = 'open'"),
            sqlite_where=text("state = 'open'"),
        ),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    decision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("decision.id", ondelete="CASCADE"), index=True
    )
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("event.id", ondelete="CASCADE"))
    # The assumption the event contradicted; closing the alert may restore it.
    assumption_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assumption.id", ondelete="CASCADE"), index=True
    )
    # [{"kind", "id"}] in impact order; labels are read from the live rows.
    impacted: Mapped[list[dict[str, str]]] = mapped_column(JsonB, default=list, server_default="[]")
    state: Mapped[AlertState] = mapped_column(
        _enum(AlertState, "alert_state"), default=AlertState.OPEN, index=True
    )
    reason: Mapped[str] = mapped_column(Text)
    severity: Mapped[Severity] = mapped_column(_enum(Severity, "severity"))
    certainty: Mapped[Certainty] = mapped_column(_enum(Certainty, "certainty"))
    original_evidence_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evidence.id"))
    new_evidence_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evidence.id"))
    dedupe_key: Mapped[str] = mapped_column(String(200))
    dismiss_reason: Mapped[str | None] = mapped_column(String(500))
    # How a non-open alert was closed: when, by which evidence, and a templated note.
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_evidence_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("evidence.id"))
    resolution_note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _updated()


class Revision(Base):
    """Append-only audit of decision changes."""

    __tablename__ = "revision"
    __table_args__ = (
        UniqueConstraint("decision_id", "new_version", name="uq_revision_version"),
        CheckConstraint("new_version = prior_version + 1", name="sequential"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    decision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("decision.id", ondelete="CASCADE"), index=True
    )
    prior_version: Mapped[int] = mapped_column(Integer)
    new_version: Mapped[int] = mapped_column(Integer)
    diff_json: Mapped[list[dict[str, Any]]] = mapped_column(JsonB)
    changed_by: Mapped[str] = mapped_column(String(20), default="user")
    reason_evidence_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("evidence.id"))
    created_at: Mapped[datetime] = _created()


class DecisionProposalRecord(Base):
    """Unconfirmed extraction drafts, so MCP `confirm_decision(proposal_id)` can save them."""

    __tablename__ = "decision_proposal"

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    payload: Mapped[dict[str, Any]] = mapped_column(JsonB)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("decision.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = _created()


class ExtractionRun(Base):
    """Model call metadata. Stores an input hash, never the raw input text."""

    __tablename__ = "extraction_run"

    id: Mapped[uuid.UUID] = _uuid_pk()
    owner_id: Mapped[uuid.UUID] = _owner()
    mode: Mapped[str] = mapped_column(String(32))
    model_id: Mapped[str | None] = mapped_column(String(200))
    input_hash: Mapped[str] = mapped_column(String(64))
    schema_version: Mapped[str] = mapped_column(String(16))
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JsonB)
    validation_status: Mapped[ValidationStatus] = mapped_column(
        _enum(ValidationStatus, "validation_status")
    )
    elapsed_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created()


class IdempotencyRecord(Base):
    """Stored result of a write so retries return the original response."""

    __tablename__ = "idempotency_record"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    operation: Mapped[str] = mapped_column(String(64))
    request_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column(Integer)
    response_json: Mapped[dict[str, Any]] = mapped_column(JsonB)
    created_at: Mapped[datetime] = _created()
