"""One live Amazon Bedrock extraction, printed as a sanitized trace.

Uses BEDROCK_* and AWS_REGION from .env plus your normal AWS credentials chain. The input
is the synthetic demo sentence, so nothing personal is sent. Nothing is written to the
project database (the run record goes to a throwaway in-memory one).

Usage (from the repo root):
    services/engine/.venv/bin/python scripts/bedrock_smoke.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "engine"))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import app.models  # noqa: E402, F401
from app.config import Settings  # noqa: E402
from app.db import Base  # noqa: E402
from app.models import ExtractionRun  # noqa: E402
from app.schemas.proposal import ExtractRequest  # noqa: E402
from app.services.demo_extractions import FAMILY_TRIP_TEXT  # noqa: E402
from app.services.extraction import ExtractionError, build_extraction_service  # noqa: E402


def main() -> int:
    settings = Settings(demo_mode=False)  # never let the demo script stand in for Bedrock
    if not settings.bedrock_enabled:
        print("BEDROCK_ENABLED is false; set it and BEDROCK_MODEL_ID in .env first.")
        return 2

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    service = build_extraction_service(settings)
    request = ExtractRequest(text=FAMILY_TRIP_TEXT, timezone="America/Phoenix")
    with Session(engine) as session:
        try:
            proposal = service.extract(session, settings.demo_owner_id, request)
        except ExtractionError as exc:
            proposal = None
            print(f"extraction failed: {exc.code} ({exc.reason})")
        run = session.scalars(select(ExtractionRun)).one()

    trace = {
        "region": settings.aws_region,
        "model_id": run.model_id,
        "mode": run.mode,
        "validation_status": run.validation_status.value,
        "elapsed_ms": run.elapsed_ms,
        "summary": run.result_json,
    }
    print(json.dumps(trace, indent=2))
    if proposal is not None:
        print(proposal.model_dump_json(indent=2))
    return 0 if proposal is not None and run.mode == "bedrock" else 1


if __name__ == "__main__":
    raise SystemExit(main())
