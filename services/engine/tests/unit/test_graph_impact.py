import uuid

from app.schemas.common import NodeKind
from app.services.graph_impact import traverse

D, A, C = NodeKind.DECISION, NodeKind.ASSUMPTION, NodeKind.COMMITMENT


def ref(kind: NodeKind, n: int) -> tuple[NodeKind, uuid.UUID]:
    return (kind, uuid.UUID(int=n))


def graph(*pairs) -> callable:
    """`pairs` are (changed, impacted): impacted may need review when changed changes."""

    def dependents(frontier):
        return [child for parent, child in pairs if parent in frontier]

    return dependents


def ids(traversal) -> list:
    return [(n.kind, n.id, n.depth) for n in traversal.nodes]


def test_assumption_change_reaches_decision_then_commitments() -> None:
    a, d, c1, c2 = ref(A, 1), ref(D, 2), ref(C, 4), ref(C, 3)
    result = traverse([a], graph((a, d), (d, c1), (d, c2)))
    assert ids(result) == [(*d, 1), (*c2, 2), (*c1, 2)]
    assert not result.truncated


def test_unrelated_nodes_are_not_reached() -> None:
    a, d, other = ref(A, 1), ref(D, 2), ref(D, 9)
    assert ids(traverse([ref(A, 7)], graph((a, d), (other, d)))) == []


def test_cycles_are_visited_once() -> None:
    a, d1, d2 = ref(A, 1), ref(D, 2), ref(D, 3)
    result = traverse([a], graph((a, d1), (d1, d2), (d2, d1), (d2, a)))
    assert ids(result) == [(*d1, 1), (*d2, 2)]


def test_depth_is_capped() -> None:
    chain = [ref(D, n) for n in range(1, 8)]
    pairs = list(zip(chain, chain[1:], strict=False))
    result = traverse([chain[0]], graph(*pairs), max_depth=4)
    assert [n.depth for n in result.nodes] == [1, 2, 3, 4]
    assert result.truncated


def test_size_is_capped() -> None:
    root = ref(A, 0)
    fan = [(root, ref(C, n)) for n in range(1, 150)]
    result = traverse([root], graph(*fan), max_nodes=100)
    assert len(result.nodes) == 100
    assert result.truncated


def test_order_is_deterministic_regardless_of_input_order() -> None:
    a, d, c1, c2 = ref(A, 1), ref(D, 2), ref(C, 3), ref(C, 4)
    one = traverse([a], graph((a, d), (d, c2), (d, c1)))
    two = traverse([a], graph((d, c1), (d, c2), (a, d)))
    assert ids(one) == ids(two)
