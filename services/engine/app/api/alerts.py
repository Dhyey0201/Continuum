from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from app.api.errors import error_responses, not_implemented
from app.auth import CurrentPrincipal
from app.schemas.review import AlertList, DismissRequest, ReviewAlert

router = APIRouter(prefix="/alerts", tags=["reviews"], responses=error_responses(401, 422, 501))


@router.get("")
def list_alerts(
    principal: CurrentPrincipal,
    state: Literal["open", "acknowledged", "dismissed", "resolved"] | None = "open",
) -> AlertList:
    raise not_implemented()


@router.post("/{alert_id}/dismiss", responses=error_responses(404))
def dismiss_alert(alert_id: UUID, body: DismissRequest, principal: CurrentPrincipal) -> ReviewAlert:
    """Dismiss with an audited reason. The underlying event is kept."""
    raise not_implemented()
