"""Propose-then-confirm by id: the two-step capture flow for assistant hosts.

`propose` extracts exactly like `POST /decisions/extract` and also keeps the draft, so the
host can show it to the user and later confirm it with only its id. Confirmation goes
through the same `confirm_decision` as REST, with the same idempotency guarantees.
"""

import uuid

from sqlalchemy.orm import Session

from app.repositories import proposals
from app.repositories.owners import ensure_owner
from app.schemas.decision import DecisionGraph
from app.schemas.proposal import ConfirmDecisionRequest, DecisionProposal, ExtractRequest
from app.services import decision_service
from app.services.errors import ServiceError, not_found
from app.services.extraction import ExtractionService
from app.services.ids import Clock, utc_now


def propose(
    session: Session,
    owner_id: uuid.UUID,
    body: ExtractRequest,
    extraction: ExtractionService,
    *,
    clock: Clock = utc_now,
) -> DecisionProposal:
    proposal = extraction.extract(session, owner_id, body)
    ensure_owner(session, owner_id)
    proposals.save_draft(session, owner_id, proposal, clock())
    session.commit()
    return proposal


def confirm_proposal(
    session: Session,
    owner_id: uuid.UUID,
    proposal_id: uuid.UUID,
    idempotency_key: str,
    *,
    clock: Clock = utc_now,
) -> DecisionGraph:
    """Save a stored draft. Confirming one draft twice, under any key, saves it once."""
    # The row lock serializes confirmations of one draft; the mark lands with the decision.
    record = proposals.find_draft(session, owner_id, proposal_id, lock=True)
    if record is None:
        raise not_found("Proposal")
    if record.confirmed_decision_id is not None:
        decision_id = record.confirmed_decision_id
        session.rollback()
        return decision_service.get_decision_graph(session, owner_id, decision_id)
    if proposals.is_expired(record, clock()):
        raise ServiceError(422, "proposal_expired", "This draft expired; propose it again.")

    def mark(graph: DecisionGraph) -> None:
        record.confirmed_decision_id = graph.decision.id

    body = ConfirmDecisionRequest(
        proposal=DecisionProposal.model_validate(record.payload),
        explicit_confirmation=True,
        idempotency_key=idempotency_key,
    )
    return decision_service.confirm_decision(
        session, owner_id, body, clock=clock, before_commit=mark
    )
