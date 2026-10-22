from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.schemas.common import Confidence, EdgeStatus
from app.schemas.proposal import DecisionProposal, ExtractionInfo
from app.services.candidate import ExtractionCandidate
from app.services.grounding import NoDecisionFound, ground_candidate

TEXT = (
    "I'm visiting my parents Saturday, since my presentation is Friday. "
    "Remind me to book a train Friday evening."
)
TZ = "America/Phoenix"


def _ground(text: str = TEXT, **candidate) -> DecisionProposal:
    raw = {"decision": {"title": "Visit parents Saturday"}, "confidence": "high"} | candidate
    return ground_candidate(
        ExtractionCandidate.model_validate(raw),
        input_text=text,
        timezone=TZ,
        proposal_id=uuid4(),
        extraction=ExtractionInfo(mode="bedrock", model_id="test-model"),
    )


def test_quotes_become_offsets_into_the_user_text() -> None:
    proposal = _ground(
        stated_reasons=[{"text": "Presentation Friday", "quote": "since my presentation is Friday"}]
    )
    span = proposal.stated_reasons[0].evidence_span
    assert (span.start, span.end) == (34, 65)
    assert TEXT[span.start : span.end] == span.text


def test_quote_match_tolerates_case_and_curly_apostrophes_but_keeps_user_text() -> None:
    proposal = _ground(decision={"title": "Visit parents", "quote": "I’M VISITING my parents"})
    span = proposal.decision.evidence_span
    assert span.text == "I'm visiting my parents"
    assert proposal.confidence == Confidence.HIGH


def test_reason_with_invented_quote_is_dropped_and_confidence_lowered() -> None:
    proposal = _ground(
        stated_reasons=[{"text": "Mom asked me to", "quote": "because mom asked me to come"}]
    )
    assert proposal.stated_reasons == []
    assert proposal.confidence == Confidence.LOW
    assert any("reason" in warning for warning in proposal.warnings)


def test_no_reason_when_user_gave_none() -> None:
    proposal = _ground(text="I'm visiting my parents Saturday.")
    assert proposal.stated_reasons == []
    assert proposal.edges == []


def test_unsupported_assumption_is_dropped_with_its_edges_and_refs_renumbered() -> None:
    proposal = _ground(
        assumptions=[
            {"ref": "a1", "claim": "Trains are running", "quote": "the trains are running"},
            {"ref": "a2", "claim": "Presentation is Friday", "quote": "my presentation is Friday"},
        ],
        edges=[
            {"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "a1"},
            {
                "from_ref": "decision",
                "relation": "DEPENDS_ON",
                "to_ref": "a2",
                "quote": "since my presentation is Friday",
            },
        ],
    )
    assert [a.ref for a in proposal.assumptions] == ["a1"]
    assert proposal.assumptions[0].claim == "Presentation is Friday"
    assert [(e.from_ref, e.to_ref, e.status) for e in proposal.edges] == [
        ("decision", "a1", EdgeStatus.STATED)
    ]


def test_edge_with_invented_quote_is_downgraded_to_suggested() -> None:
    proposal = _ground(
        commitments=[{"ref": "c1", "action": "Book a train", "quote": "book a train"}],
        edges=[
            {
                "from_ref": "c1",
                "relation": "DEPENDS_ON",
                "to_ref": "decision",
                "quote": "only if the train is cheap",
            }
        ],
    )
    edge = proposal.edges[0]
    assert edge.status == EdgeStatus.SUGGESTED
    assert edge.evidence_span is None


def test_self_loops_unknown_refs_and_duplicate_edges_are_ignored() -> None:
    proposal = _ground(
        assumptions=[{"ref": "a1", "claim": "Presentation is Friday"}],
        edges=[
            {"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "decision"},
            {"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "a3"},
            {"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "a1"},
            {"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "a1"},
        ],
    )
    assert [(e.from_ref, e.to_ref) for e in proposal.edges] == [("decision", "a1")]
    assert proposal.edges[0].status == EdgeStatus.SUGGESTED


REASON = {"text": "Presentation is Friday", "quote": "since my presentation is Friday"}
PRESENTATION = {
    "ref": "a1",
    "claim": "Presentation is Friday",
    "quote": "my presentation is Friday",
}


def test_an_assumption_quoted_in_a_stated_reason_is_a_stated_dependency() -> None:
    # The shape a live model returned: the link only suggested, with no quote of its own.
    proposal = _ground(
        stated_reasons=[REASON],
        assumptions=[PRESENTATION],
        edges=[{"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "a1"}],
    )
    [edge] = proposal.edges
    assert (edge.from_ref, edge.to_ref, edge.status) == ("decision", "a1", EdgeStatus.STATED)
    assert edge.evidence_span.text == "since my presentation is Friday"


def test_the_stated_dependency_is_added_when_the_model_leaves_it_out() -> None:
    proposal = _ground(stated_reasons=[REASON], assumptions=[PRESENTATION])
    assert [(e.from_ref, e.relation, e.to_ref, e.status) for e in proposal.edges] == [
        ("decision", "DEPENDS_ON", "a1", EdgeStatus.STATED)
    ]


def test_assumptions_outside_any_reason_stay_suggested() -> None:
    proposal = _ground(
        stated_reasons=[REASON],
        assumptions=[
            {"ref": "a1", "claim": "Parents are home Saturday"},
            {"ref": "a2", "claim": "Train runs Friday", "quote": "book a train Friday evening"},
        ],
        edges=[
            {"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "a1"},
            {"from_ref": "decision", "relation": "DEPENDS_ON", "to_ref": "a2"},
        ],
    )
    assert [e.status for e in proposal.edges] == [EdgeStatus.SUGGESTED, EdgeStatus.SUGGESTED]


def test_dates_must_come_from_a_mentioned_day() -> None:
    proposal = _ground(
        decision={"title": "Visit parents", "effective_date": "2026-10-18"},
        commitments=[
            {"ref": "c1", "action": "Book a train", "due_at": "2026-10-16T18:00:00-07:00"},
            {"ref": "c2", "action": "Pack bags", "due_at": "2026-10-15T20:00:00-07:00"},
        ],
        time_mentions=[
            {"quote": "Saturday", "resolved": "2026-10-17"},
            {"quote": "Friday evening", "resolved": "2026-10-16T18:00:00-07:00"},
        ],
    )
    assert proposal.decision.effective_date is None  # Sunday was never mentioned
    assert proposal.commitments[0].due_at == datetime(2026, 10, 17, 1, 0, tzinfo=UTC)
    assert proposal.commitments[1].due_at is None
    assert any("isn't mentioned" in warning for warning in proposal.warnings)


def test_time_mention_without_offset_is_read_in_the_user_timezone() -> None:
    proposal = _ground(
        commitments=[{"ref": "c1", "action": "Book a train", "due_at": "2026-10-16T18:00:00"}],
        time_mentions=[{"quote": "Friday evening", "resolved": "2026-10-16T18:00:00"}],
    )
    assert proposal.time_mentions[0].resolved == "2026-10-16T18:00:00-07:00"
    assert proposal.commitments[0].due_at == datetime(2026, 10, 17, 1, 0, tzinfo=UTC)


def test_unreadable_or_invented_time_mentions_are_not_trusted() -> None:
    proposal = _ground(
        time_mentions=[
            {"quote": "Friday", "resolved": "next-ish friday"},
            {"quote": "Sunday", "resolved": "2026-10-18"},
        ]
    )
    assert [(m.text, m.resolved) for m in proposal.time_mentions] == [("Friday", None)]


def test_no_decision_raises() -> None:
    candidate = ExtractionCandidate.model_validate({"decision": None, "confidence": "low"})
    with pytest.raises(NoDecisionFound):
        ground_candidate(
            candidate,
            input_text="What's the weather like?",
            timezone=TZ,
            proposal_id=uuid4(),
            extraction=ExtractionInfo(mode="bedrock"),
        )


def test_warnings_never_echo_user_text() -> None:
    secret = "my landlord Priya at 42 Elm St"
    proposal = _ground(
        text=f"I'm moving out because of {secret}.",
        stated_reasons=[{"text": "Landlord", "quote": f"because {secret} said so"}],
        decision={"title": "Move out", "quote": "I'm leaving town"},
    )
    assert proposal.warnings
    assert all("Priya" not in w and "Elm" not in w for w in proposal.warnings)
