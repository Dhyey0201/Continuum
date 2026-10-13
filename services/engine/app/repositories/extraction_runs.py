import hashlib
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import ExtractionRun
from app.models.domain import ValidationStatus
from app.schemas.common import SCHEMA_VERSION


def input_fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def record_extraction_run(
    session: Session,
    *,
    owner_id: UUID,
    mode: str,
    model_id: str | None,
    input_text: str,
    validation_status: ValidationStatus,
    elapsed_ms: int,
    summary: dict[str, Any] | None,
) -> ExtractionRun:
    """Store call metadata only: a hash of the input and a redacted summary, never raw text."""
    run = ExtractionRun(
        owner_id=owner_id,
        mode=mode,
        model_id=model_id,
        input_hash=input_fingerprint(input_text),
        schema_version=SCHEMA_VERSION,
        result_json=summary,
        validation_status=validation_status,
        elapsed_ms=elapsed_ms,
    )
    session.add(run)
    return run
