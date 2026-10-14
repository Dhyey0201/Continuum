from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Decision, ExtractionRun
from app.models.domain import ValidationStatus
from app.repositories.extraction_runs import input_fingerprint
from app.schemas.proposal import ExtractRequest
from app.services.demo_extractions import STUDY_DEADLINE_TEXT
from app.services.extraction import ExtractionService


def test_extraction_records_redacted_run_and_saves_no_decision(session: Session) -> None:
    settings = Settings(_env_file=None, app_env="test")
    request = ExtractRequest(text=STUDY_DEADLINE_TEXT, timezone="America/Phoenix")

    decisions_before = len(session.scalars(select(Decision)).all())
    proposal = ExtractionService(settings, None).extract(session, settings.demo_owner_id, request)

    [run] = session.scalars(
        select(ExtractionRun).where(ExtractionRun.input_hash == input_fingerprint(request.text))
    ).all()
    assert run.owner_id == settings.demo_owner_id
    assert run.validation_status == ValidationStatus.VALID
    assert run.result_json["commitments"] == len(proposal.commitments) == 1
    assert "essay" not in str(run.result_json)
    assert len(session.scalars(select(Decision)).all()) == decisions_before
