"""Nodes and edges for the decision map (React Flow), built from stored records."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Decision
from app.repositories.decisions import DecisionRecords, get_decision
from app.schemas.common import EdgeStatus, NodeKind
from app.schemas.graph import Graph, GraphEdge, GraphNode
from app.services.errors import not_found


def _decision_graph(records: DecisionRecords, nodes: list[GraphNode], edges: list[GraphEdge]):
    d = records.decision
    nodes.append(
        GraphNode(id=d.id, kind=NodeKind.DECISION, label=d.title, state=d.status, decision_id=d.id)
    )
    nodes += [
        GraphNode(id=a.id, kind=NodeKind.ASSUMPTION, label=a.claim, state=a.state, decision_id=d.id)
        for a in records.assumptions
    ]
    nodes += [
        GraphNode(
            id=c.id, kind=NodeKind.COMMITMENT, label=c.action, state=c.status, decision_id=d.id
        )
        for c in records.commitments
    ]
    nodes += [
        GraphNode(
            id=e.id, kind=NodeKind.EVIDENCE, label=e.excerpt, state=e.trust_tier, decision_id=d.id
        )
        for e in records.evidence
    ]
    edges += [
        GraphEdge(
            id=str(e.id), source=e.from_id, target=e.to_id, relation=e.relation, status=e.status
        )
        for e in records.edges
    ]
    # Derived provenance links, for display only; traversal never follows them.
    for node_id in [
        d.id,
        *(a.id for a in records.assumptions),
        *(c.id for c in records.commitments),
    ]:
        edges += [
            GraphEdge(
                id=f"evidence:{node_id}:{evidence_id}",
                source=node_id,
                target=evidence_id,
                relation="EVIDENCED_BY",
                status=EdgeStatus.STATED,
            )
            for evidence_id in records.evidence_for(node_id)
        ]


def build_graph(session: Session, owner_id: uuid.UUID, decision_id: uuid.UUID | None) -> Graph:
    if decision_id is not None:
        decision = get_decision(session, owner_id, decision_id)
        if decision is None:
            raise not_found("Decision")
        decisions = [decision]
    else:
        decisions = list(
            session.scalars(
                select(Decision)
                .where(Decision.owner_id == owner_id, Decision.deleted_at.is_(None))
                .order_by(Decision.created_at, Decision.id)
            )
        )
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    for decision in decisions:
        _decision_graph(DecisionRecords(session, owner_id, decision), nodes, edges)
    # Edges between decisions appear under both; keep each once.
    unique_edges = list({edge.id: edge for edge in edges}.values())
    return Graph(nodes=nodes, edges=unique_edges)
