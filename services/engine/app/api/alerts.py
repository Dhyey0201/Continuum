from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from app.api.errors import error_responses
from app.auth import CurrentPrincipal
from app.db import DbSession
from app.schemas.review import AlertList, DismissRequest, ReviewAlert
from app.services import review_service

router = APIRouter(prefix="/alerts", tags=["reviews"], responses=error_responses(401, 422, 501))


@router.get("")
def list_alerts(
    principal: CurrentPrincipal,
    session: DbSession,
    state: Literal["open", "acknowledged", "dismissed", "resolved"] | None = "open",
) -> AlertList:
    return review_service.list_alerts(session, principal.owner_id, state)


@router.post("/{alert_id}/dismiss", responses=error_responses(404))
def dismiss_alert(
    alert_id: UUID, body: DismissRequest, principal: CurrentPrincipal, session: DbSession
) -> ReviewAlert:
    """Dismiss with an audited reason. The underlying event is kept."""
    return review_service.dismiss_alert(session, principal.owner_id, alert_id, body)
