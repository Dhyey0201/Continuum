from uuid import UUID

from fastapi import APIRouter

from app.api.errors import error_responses
from app.auth import CurrentPrincipal
from app.db import DbSession
from app.schemas.graph import Graph
from app.services.graph_view import build_graph

router = APIRouter(tags=["graph"], responses=error_responses(401, 422, 501))


@router.get("/graph", responses=error_responses(404))
def get_graph(
    principal: CurrentPrincipal, session: DbSession, decision_id: UUID | None = None
) -> Graph:
    """Nodes and directed edges for the React Flow map, optionally for one decision."""
    return build_graph(session, principal.owner_id, decision_id)
