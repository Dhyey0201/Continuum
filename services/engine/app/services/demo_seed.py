"""Fixture loader: reset the demo owner to a scenario's confirmed starting state.

Seeding runs the scripted extraction through the normal grounding and persistence code,
with the readable IDs and timestamps used in packages/contracts/fixtures, so the engine and
the fixture-driven web app agree on what exists after a reset.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import (
    Assumption,
    Commitment,
    Decision,
    DecisionProposalRecord,
    Edge,
    Event,
    Evidence,
    ExtractionRun,
    IdempotencyRecord,
    NodeEvidence,
    ReviewAlert,
    Revision,
)
from app.repositories.decisions import create_from_proposal
from app.repositories.owners import ensure_owner
from app.schemas.common import NodeKind
from app.schemas.proposal import ExtractionInfo
from app.services.demo_extractions import (
    FAMILY_TRIP_TEXT,
    STUDY_DEADLINE_TEXT,
    scripted_candidate,
)
from app.services.grounding import ground_candidate
from app.services.ids import SequentialIds

DEMO_TIMEZONE = "America/Phoenix"


@dataclass(frozen=True)
class Scenario:
    text: str
    proposal_number: int
    created_at: datetime
    first_ids: dict


_FAMILY_IDS = {NodeKind.DECISION: 1, NodeKind.ASSUMPTION: 1, NodeKind.COMMITMENT: 1,
               NodeKind.EVIDENCE: 0, "edge": 1}  # fmt: skip
SCENARIOS = {
    "family-trip": Scenario(
        FAMILY_TRIP_TEXT, 1, datetime(2026, 10, 12, 17, tzinfo=UTC), _FAMILY_IDS
    ),
    "negative-unrelated-event": Scenario(
        FAMILY_TRIP_TEXT, 1, datetime(2026, 10, 12, 17, tzinfo=UTC), _FAMILY_IDS
    ),
    "study-deadline": Scenario(
        STUDY_DEADLINE_TEXT,
        2,
        datetime(2026, 10, 12, 22, tzinfo=UTC),
        {
            NodeKind.DECISION: 2,
            NodeKind.ASSUMPTION: 2,
            NodeKind.COMMITMENT: 3,
            NodeKind.EVIDENCE: 5,
            "edge": 4,
        },  # fmt: skip
    ),
}

# Children before parents, so foreign keys never block the wipe.
_OWNED_TABLES = (
    ReviewAlert, Revision, NodeEvidence, Edge, DecisionProposalRecord, IdempotencyRecord,
    Commitment, Assumption, Decision, Evidence, Event, ExtractionRun,
)  # fmt: skip


def wipe_owner(session: Session, owner_id: uuid.UUID) -> None:
    for model in _OWNED_TABLES:
        session.execute(delete(model).where(model.owner_id == owner_id))


EMPTY = "empty"  # no decisions: for a demo that starts by capturing one


def reset_scenario(session: Session, owner_id: uuid.UUID, name: str) -> uuid.UUID | None:
    """Replace all of the owner's data with the scenario's confirmed decision, or nothing."""
    if name == EMPTY:
        wipe_owner(session, owner_id)
        ensure_owner(session, owner_id)
        session.commit()
        return None
    scenario = SCENARIOS[name]
    candidate = scripted_candidate(scenario.text)
    assert candidate is not None  # noqa: S101 — scripted texts are constants
    proposal = ground_candidate(
        candidate,
        input_text=scenario.text,
        timezone=DEMO_TIMEZONE,
        proposal_id=uuid.UUID(f"b0000000-0000-4000-8000-{scenario.proposal_number:012d}"),
        extraction=ExtractionInfo(mode="deterministic_demo"),
    )
    wipe_owner(session, owner_id)
    ensure_owner(session, owner_id)
    decision_id = create_from_proposal(
        session,
        owner_id,
        proposal,
        ids=SequentialIds(scenario.first_ids),
        now=scenario.created_at,
    )
    session.commit()
    return decision_id
