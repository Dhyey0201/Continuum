from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import ContractModel, EdgeStatus, NodeKind, Relation


class GraphNode(ContractModel):
    id: UUID
    kind: NodeKind
    label: str
    state: str = Field(
        description="Status/state of the node (e.g. needs_review); trust tier for evidence"
    )
    decision_id: UUID


class GraphEdge(ContractModel):
    """Directed: `source` relation `target` (e.g. commitment DEPENDS_ON decision).

    `EVIDENCED_BY` links a node to the evidence quoting it. It is derived for display and
    never participates in impact traversal.
    """

    id: str
    source: UUID
    target: UUID
    relation: Relation | Literal["EVIDENCED_BY"]
    status: EdgeStatus


class Graph(ContractModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
