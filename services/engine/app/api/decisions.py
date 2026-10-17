from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.errors import ApiError, error_responses
from app.auth import CurrentPrincipal
from app.config import Settings, get_settings
from app.db import DbSession
from app.schemas.common import DecisionStatus
from app.schemas.decision import (
    ArchiveRequest,
    DecisionGraph,
    DecisionList,
    ReviseRequest,
    Timeline,
)
from app.schemas.proposal import ConfirmDecisionRequest, DecisionProposal, ExtractRequest
from app.services import decision_service, revision_service
from app.services.extraction import ExtractionError, ExtractionService, build_extraction_service

router = APIRouter(
    prefix="/decisions", tags=["decisions"], responses=error_responses(401, 422, 501)
)


def get_extraction_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExtractionService:
    return build_extraction_service(settings)


@router.post("/extract", responses=error_responses(429, 503))
def extract_decision(
    body: ExtractRequest,
    principal: CurrentPrincipal,
    session: DbSession,
    service: Annotated[ExtractionService, Depends(get_extraction_service)],
    request: Request,
) -> DecisionProposal:
    """Draft a decision from user text. Nothing is saved."""
    wait = request.app.state.extract_limiter.hit(principal.owner_id)
    if wait is not None:
        raise ApiError(
            429,
            "rate_limited",
            f"Too many drafts; try again in {wait} s.",
            headers={"Retry-After": str(wait)},
        )
    try:
        return service.extract(session, principal.owner_id, body)
    except ExtractionError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc


@router.post("", status_code=201, responses=error_responses(409))
def confirm_decision(
    body: ConfirmDecisionRequest, principal: CurrentPrincipal, session: DbSession
) -> DecisionGraph:
    """Persist a reviewed proposal. Requires explicit confirmation; replay-safe by key."""
    return decision_service.confirm_decision(session, principal.owner_id, body)


@router.get("")
def list_decisions(
    principal: CurrentPrincipal,
    session: DbSession,
    status: DecisionStatus | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DecisionList:
    return decision_service.list_decisions(
        session, principal.owner_id, status=status, cursor=cursor, limit=limit
    )


@router.get("/{decision_id}", responses=error_responses(404))
def get_decision(
    decision_id: UUID, principal: CurrentPrincipal, session: DbSession
) -> DecisionGraph:
    return decision_service.get_decision_graph(session, principal.owner_id, decision_id)


@router.get("/{decision_id}/timeline", responses=error_responses(404))
def get_timeline(decision_id: UUID, principal: CurrentPrincipal, session: DbSession) -> Timeline:
    """Cited history of the decision, built from stored records only."""
    return revision_service.get_timeline(session, principal.owner_id, decision_id)


@router.post("/{decision_id}/revise", responses=error_responses(404, 409))
def revise_decision(
    decision_id: UUID, body: ReviseRequest, principal: CurrentPrincipal, session: DbSession
) -> DecisionGraph:
    """Apply a confirmed patch. 409 `stale_version` when expected_version is not current."""
    return revision_service.revise_decision(session, principal.owner_id, decision_id, body)


@router.post("/{decision_id}/archive", responses=error_responses(404))
def archive_decision(
    decision_id: UUID, body: ArchiveRequest, principal: CurrentPrincipal, session: DbSession
) -> DecisionGraph:
    return revision_service.archive_decision(session, principal.owner_id, decision_id)


@router.delete("/{decision_id}", status_code=204, responses=error_responses(404))
def delete_decision(
    decision_id: UUID,
    principal: CurrentPrincipal,
    session: DbSession,
    confirm: Annotated[bool, Query(description="Must be true; deletion is irreversible")],
) -> Response:
    revision_service.delete_decision(session, principal.owner_id, decision_id, confirm=confirm)
    return Response(status_code=204)
