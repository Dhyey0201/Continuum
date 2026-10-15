"""ID and clock sources, injectable so seeded demo data gets stable, readable IDs."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from app.schemas.common import NodeKind

IdKind = NodeKind | str  # node kinds plus "edge", "event", "alert", "revision"


class IdFactory:
    """Random UUIDs. Subclasses may return deterministic ones."""

    def new(self, kind: IdKind) -> uuid.UUID:
        return uuid.uuid4()


class SequentialIds(IdFactory):
    """Readable fixture IDs such as de000000-0000-4000-8000-000000000001.

    `start` gives the first number per kind; it matches packages/contracts/fixtures.
    """

    PREFIX = {
        NodeKind.DECISION: "de",
        NodeKind.ASSUMPTION: "a5",
        NodeKind.COMMITMENT: "c0",
        NodeKind.EVIDENCE: "e0",
        "edge": "ed",
        "event": "ee",
        "alert": "a1",
        "revision": "f0",
    }

    def __init__(self, start: dict[IdKind, int]) -> None:
        self.next = dict(start)

    def new(self, kind: IdKind) -> uuid.UUID:
        number = self.next.get(kind, 1)
        self.next[kind] = number + 1
        return uuid.UUID(f"{self.PREFIX[kind]:0<8}-0000-4000-8000-{number:012d}")


Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def aware(value: datetime) -> datetime:
    """SQLite drops tzinfo; every stored timestamp is UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
