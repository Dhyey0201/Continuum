"""Deterministic impact traversal over the decision graph (spec §5, §7.2 step 6).

Edge semantics, for a change to node X:
- `A DEPENDS_ON X` and `A REQUIRES X`: A may need review (walk the edge in reverse)
- `X MOTIVATES B` and `X AFFECTS B`: B may need review (walk the edge forward)
Only `stated` and `confirmed` edges count; `suggested` edges never drive reviews.
Results are breadth-first, ordered by depth, then kind, then id; cycles are visited once;
depth and size are capped so a malformed graph cannot run away.
"""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Edge
from app.schemas.common import EdgeStatus, NodeKind, Relation

NodeRef = tuple[NodeKind, uuid.UUID]

MAX_DEPTH = 4
MAX_NODES = 100
REVERSE_RELATIONS = (Relation.DEPENDS_ON, Relation.REQUIRES)
FORWARD_RELATIONS = (Relation.MOTIVATES, Relation.AFFECTS)
LIVE_STATUSES = (EdgeStatus.STATED, EdgeStatus.CONFIRMED)
_KIND_ORDER = {
    NodeKind.ASSUMPTION: 0,
    NodeKind.DECISION: 1,
    NodeKind.COMMITMENT: 2,
    NodeKind.EVIDENCE: 3,
}


@dataclass(frozen=True)
class ImpactedNode:
    kind: NodeKind
    id: uuid.UUID
    depth: int


@dataclass(frozen=True)
class Traversal:
    nodes: list[ImpactedNode]
    truncated: bool


Dependents = Callable[[list[NodeRef]], Iterable[NodeRef]]


def _order(ref: NodeRef) -> tuple[int, str]:
    return (_KIND_ORDER[ref[0]], str(ref[1]))


def traverse(
    start: Iterable[NodeRef],
    dependents: Dependents,
    *,
    max_depth: int = MAX_DEPTH,
    max_nodes: int = MAX_NODES,
) -> Traversal:
    """Nodes that may need review when every node in `start` changes (starts excluded)."""
    frontier = sorted(set(start), key=_order)
    seen = set(frontier)
    found: list[ImpactedNode] = []
    for depth in range(1, max_depth + 1):
        if not frontier:
            break
        level = sorted({ref for ref in dependents(frontier) if ref not in seen}, key=_order)
        for ref in level:
            if len(found) == max_nodes:
                return Traversal(found, truncated=True)
            seen.add(ref)
            found.append(ImpactedNode(kind=ref[0], id=ref[1], depth=depth))
        frontier = level
    truncated = bool(frontier) and any(ref not in seen for ref in dependents(frontier))
    return Traversal(found, truncated=truncated)


def edge_dependents(session: Session, owner_id: uuid.UUID) -> Dependents:
    """`Dependents` backed by the owner's live edges (uses ix_edge_reverse)."""

    def dependents(frontier: list[NodeRef]) -> list[NodeRef]:
        ids = [node_id for _, node_id in frontier]
        live = (
            Edge.owner_id == owner_id,
            Edge.deleted_at.is_(None),
            Edge.status.in_(LIVE_STATUSES),
        )
        reverse = session.execute(
            select(Edge.from_kind, Edge.from_id, Edge.to_kind, Edge.to_id).where(
                *live, Edge.to_id.in_(ids), Edge.relation.in_(REVERSE_RELATIONS)
            )
        )
        forward = session.execute(
            select(Edge.to_kind, Edge.to_id, Edge.from_kind, Edge.from_id).where(
                *live, Edge.from_id.in_(ids), Edge.relation.in_(FORWARD_RELATIONS)
            )
        )
        wanted = set(frontier)
        return [
            (kind, node_id)
            for kind, node_id, via_kind, via_id in [*reverse, *forward]
            if (via_kind, via_id) in wanted
        ]

    return dependents
