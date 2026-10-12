from uuid import UUID

from fastapi import APIRouter

from app.api.errors import error_responses, not_implemented
from app.auth import CurrentPrincipal
from app.schemas.graph import Graph

router = APIRouter(tags=["graph"], responses=error_responses(401, 422, 501))


@router.get("/graph", responses=error_responses(404))
def get_graph(principal: CurrentPrincipal, decision_id: UUID | None = None) -> Graph:
    """Nodes and directed edges for the React Flow map, optionally for one decision."""
    raise not_implemented()
