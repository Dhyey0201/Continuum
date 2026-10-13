"""The scripted demo candidates, run through the real grounding step, must reproduce the
frozen extract responses in packages/contracts/fixtures."""

import json
from uuid import UUID

import pytest

from app.contracts_export import CONTRACTS_DIR
from app.schemas.proposal import ExtractionInfo
from app.services.demo_extractions import scripted_candidate
from app.services.grounding import ground_candidate


def _extract_steps() -> list[tuple[str, dict]]:
    steps = []
    for path in sorted((CONTRACTS_DIR / "fixtures").glob("*.json")):
        for step in json.loads(path.read_text())["steps"]:
            if step["request"]["path"] == "/api/v1/decisions/extract":
                steps.append((path.stem, step))
    return steps


def test_every_demo_scenario_has_an_extract_step() -> None:
    assert {name for name, _ in _extract_steps()} >= {"family-trip", "study-deadline"}


@pytest.mark.parametrize(("scenario", "step"), _extract_steps(), ids=lambda v: str(v)[:20])
def test_scripted_extraction_matches_fixture(scenario: str, step: dict) -> None:
    request, expected = step["request"]["body"], step["response"]["body"]
    candidate = scripted_candidate(request["text"])
    assert candidate is not None, f"{scenario}: no scripted candidate for the fixture text"

    proposal = ground_candidate(
        candidate,
        input_text=request["text"],
        timezone=request["timezone"],
        proposal_id=UUID(expected["proposal_id"]),
        extraction=ExtractionInfo(mode="deterministic_demo"),
    )

    assert proposal.model_dump(mode="json") == expected
