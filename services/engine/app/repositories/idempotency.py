import hashlib
import json
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import IdempotencyRecord


def request_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def find(session: Session, owner_id: UUID, key: str) -> IdempotencyRecord | None:
    return session.get(IdempotencyRecord, (owner_id, key))


def remember(
    session: Session,
    *,
    owner_id: UUID,
    key: str,
    operation: str,
    request_digest: str,
    status_code: int,
    response: dict[str, Any],
) -> None:
    session.add(
        IdempotencyRecord(
            owner_id=owner_id,
            key=key,
            operation=operation,
            request_hash=request_digest,
            status_code=status_code,
            response_json=response,
        )
    )
