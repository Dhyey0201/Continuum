from fastapi import APIRouter

from app.api.errors import error_responses, not_implemented
from app.auth import CurrentPrincipal
from app.schemas.event import EventRequest, EventResult

router = APIRouter(tags=["events"], responses=error_responses(401, 422, 501))


@router.post(
    "/events",
)
def record_event(body: EventRequest, principal: CurrentPrincipal) -> EventResult:
    """Ingest a change and return its impact. Replays return the original result."""
    raise not_implemented()
