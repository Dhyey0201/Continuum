from fastapi import APIRouter

from app.api.errors import error_responses
from app.auth import CurrentPrincipal
from app.db import DbSession
from app.schemas.event import EventRequest, EventResult
from app.services import event_ingest

router = APIRouter(tags=["events"], responses=error_responses(401, 422, 501))


@router.post(
    "/events",
)
def record_event(
    body: EventRequest, principal: CurrentPrincipal, session: DbSession
) -> EventResult:
    """Ingest a change and return its impact. Replays return the original result."""
    return event_ingest.record_event(session, principal.owner_id, body)
