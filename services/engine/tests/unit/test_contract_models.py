import json
from typing import Any

import pytest
from pydantic import ValidationError

from app.contracts_export import CONTRACTS_DIR
from app.schemas.decision import Commitment, Edge, ReviseRequest, RevisionPatch
from app.schemas.event import EventRequest
from app.schemas.proposal import DecisionProposal, ExtractRequest


def _proposal() -> dict[str, Any]:
    fixture = json.loads((CONTRACTS_DIR / "fixtures" / "family-trip.json").read_text())
    return fixture["steps"][0]["response"]["body"]


def test_fixture_proposal_is_valid() -> None:
    DecisionProposal.model_validate(_proposal())


def test_rejects_quote_the_user_never_said() -> None:
    data = _proposal()
    data["assumptions"][0]["evidence_span"] = {"start": 0, "end": 10, "text": "I promised"}
    with pytest.raises(ValidationError, match="not a substring"):
        DecisionProposal.model_validate(data)


def test_rejects_span_with_shifted_offsets() -> None:
    data = _proposal()
    span = data["assumptions"][0]["evidence_span"]
    span["start"] += 1
    span["end"] += 1
    with pytest.raises(ValidationError, match="not a substring"):
        DecisionProposal.model_validate(data)


def test_stated_edge_requires_quote() -> None:
    data = _proposal()
    data["edges"][0]["evidence_span"] = None
    with pytest.raises(ValidationError, match="stated edge"):
        DecisionProposal.model_validate(data)


def test_suggested_edge_may_lack_quote() -> None:
    data = _proposal()
    data["edges"][0].update(status="suggested", evidence_span=None)
    DecisionProposal.model_validate(data)


def test_edge_to_unknown_node_rejected() -> None:
    data = _proposal()
    data["edges"][0]["to_ref"] = "a5"
    with pytest.raises(ValidationError, match="unknown node"):
        DecisionProposal.model_validate(data)


def test_at_most_five_assumptions() -> None:
    data = _proposal()
    base = data["assumptions"][0]
    data["assumptions"] = [dict(base, ref=f"a{i}") for i in range(1, 7)]
    with pytest.raises(ValidationError):
        DecisionProposal.model_validate(data)


def test_unknown_fields_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        DecisionProposal.model_validate(_proposal() | {"owner_id": "someone-else"})


def test_extract_rejects_invalid_timezone() -> None:
    with pytest.raises(ValidationError, match="IANA"):
        ExtractRequest(text="I'll go Friday", timezone="Mars/Olympus")


def test_commitments_cannot_be_external_actions() -> None:
    with pytest.raises(ValidationError):
        Commitment.model_validate(
            {
                "id": "c0000000-0000-4000-8000-000000000001",
                "decision_id": "de000000-0000-4000-8000-000000000001",
                "action": "Buy train ticket",
                "due_at": None,
                "status": "pending",
                "external_action": True,
            }
        )


def test_stated_edge_must_cite_evidence() -> None:
    with pytest.raises(ValidationError, match="provenance"):
        Edge.model_validate(
            {
                "id": "ed000000-0000-4000-8000-000000000001",
                "from_kind": "decision",
                "from_id": "de000000-0000-4000-8000-000000000001",
                "relation": "DEPENDS_ON",
                "to_kind": "assumption",
                "to_id": "a5000000-0000-4000-8000-000000000001",
                "status": "stated",
                "provenance_evidence_id": None,
            }
        )


def test_empty_revision_patch_rejected() -> None:
    with pytest.raises(ValidationError, match="at least one field"):
        RevisionPatch()


def test_clearing_a_field_counts_as_a_change() -> None:
    RevisionPatch(effective_date=None)


def test_revision_requires_explicit_confirmation() -> None:
    with pytest.raises(ValidationError):
        ReviseRequest.model_validate(
            {
                "expected_version": 1,
                "patch": {"title": "Visit parents Sunday"},
                "confirmation": False,
                "idempotency_key": "revise-0001",
            }
        )


def test_event_requires_timezone_aware_time() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        EventRequest.model_validate(
            {
                "source": "mock_calendar",
                "source_event_id": "evt-1",
                "event_time": "2026-10-14T09:00:00",
                "excerpt": "Moved",
                "facts": [
                    {"field": "presentation.date", "subject": "Talk", "old": "a", "new": "b"}
                ],
                "idempotency_key": "event-0001",
            }
        )
