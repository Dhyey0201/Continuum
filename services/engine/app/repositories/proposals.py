"""Unconfirmed drafts, so an MCP host can confirm a proposal by id after the user reviews it.

A draft is not a decision: nothing reads it except `confirm_decision`, and it expires.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import DecisionProposalRecord
from app.schemas.proposal import DecisionProposal
from app.services.ids import aware

DRAFT_TTL = timedelta(hours=24)


def save_draft(
    session: Session, owner_id: uuid.UUID, proposal: DecisionProposal, now: datetime
) -> None:
    """Store the draft and drop the owner's expired, never-confirmed ones."""
    session.execute(
        delete(DecisionProposalRecord).where(
            DecisionProposalRecord.owner_id == owner_id,
            DecisionProposalRecord.expires_at < now,
            DecisionProposalRecord.confirmed_decision_id.is_(None),
        )
    )
    session.add(
        DecisionProposalRecord(
            id=proposal.proposal_id,
            owner_id=owner_id,
            payload=proposal.model_dump(mode="json"),
            expires_at=now + DRAFT_TTL,
            created_at=now,
        )
    )


def find_draft(
    session: Session, owner_id: uuid.UUID, proposal_id: uuid.UUID, *, lock: bool = False
) -> DecisionProposalRecord | None:
    query = select(DecisionProposalRecord).where(
        DecisionProposalRecord.owner_id == owner_id,
        DecisionProposalRecord.id == proposal_id,
    )
    return session.scalar(query.with_for_update() if lock else query)


def is_expired(record: DecisionProposalRecord, now: datetime) -> bool:
    return aware(record.expires_at) < now
