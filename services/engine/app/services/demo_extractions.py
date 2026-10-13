"""Scripted candidates for the demo scenarios, used only in explicit demo/test mode.

Results are labelled `deterministic_demo` and go through the same grounding step as Bedrock
output. `tests/contracts/test_demo_extractions.py` checks they reproduce the extract
responses in `packages/contracts/fixtures` exactly.
"""

from app.services.candidate import ExtractionCandidate

FAMILY_TRIP_TEXT = (
    "I'm visiting my parents Saturday, since my presentation is Friday. "
    "Remind me to book a train Friday evening."
)
STUDY_DEADLINE_TEXT = (
    "I'll finish my essay draft by Wednesday night because my writing center "
    "appointment is Thursday at 2pm."
)

_SCRIPTED: dict[str, dict] = {
    FAMILY_TRIP_TEXT: {
        "decision": {
            "title": "Visit parents Saturday",
            "intention": "Visit my parents",
            "effective_date": "2026-10-17",
            "quote": "I'm visiting my parents Saturday",
        },
        "stated_reasons": [
            {"text": "My presentation is on Friday", "quote": "since my presentation is Friday"}
        ],
        "assumptions": [
            {
                "ref": "a1",
                "claim": "Work presentation is on Friday, October 16",
                "importance": "high",
                "quote": "my presentation is Friday",
            }
        ],
        "commitments": [
            {
                "ref": "c1",
                "action": "Book a train to visit parents",
                "due_at": "2026-10-16T18:00:00-07:00",
                "quote": "Remind me to book a train Friday evening",
            }
        ],
        "edges": [
            {
                "from_ref": "decision",
                "relation": "DEPENDS_ON",
                "to_ref": "a1",
                "quote": "since my presentation is Friday",
            },
            {
                "from_ref": "c1",
                "relation": "DEPENDS_ON",
                "to_ref": "decision",
                "quote": "Remind me to book a train Friday evening",
            },
        ],
        "time_mentions": [
            {"quote": "Saturday", "resolved": "2026-10-17"},
            {"quote": "Friday", "resolved": "2026-10-16"},
            {"quote": "Friday evening", "resolved": "2026-10-16T18:00:00-07:00"},
        ],
        "confidence": "high",
    },
    STUDY_DEADLINE_TEXT: {
        "decision": {
            "title": "Finish essay draft by Wednesday night",
            "intention": "Have a draft ready for the writing center",
            "effective_date": "2026-10-14",
            "quote": "I'll finish my essay draft by Wednesday night",
        },
        "stated_reasons": [
            {
                "text": "Writing center appointment is Thursday at 2pm",
                "quote": "because my writing center appointment is Thursday at 2pm",
            }
        ],
        "assumptions": [
            {
                "ref": "a1",
                "claim": "Writing center appointment is Thursday, October 15 at 2pm",
                "importance": "high",
                "quote": "my writing center appointment is Thursday at 2pm",
            }
        ],
        "commitments": [
            {
                "ref": "c1",
                "action": "Finish essay draft",
                "due_at": "2026-10-14T23:59:00-07:00",
                "quote": "I'll finish my essay draft by Wednesday night",
            }
        ],
        "edges": [
            {
                "from_ref": "decision",
                "relation": "DEPENDS_ON",
                "to_ref": "a1",
                "quote": "because my writing center appointment is Thursday at 2pm",
            },
            {
                "from_ref": "c1",
                "relation": "DEPENDS_ON",
                "to_ref": "decision",
                "quote": "I'll finish my essay draft by Wednesday night",
            },
        ],
        "time_mentions": [
            {"quote": "Wednesday night", "resolved": "2026-10-14T23:59:00-07:00"},
            {"quote": "Thursday at 2pm", "resolved": "2026-10-15T14:00:00-07:00"},
        ],
        "confidence": "high",
    },
}


def scripted_candidate(text: str) -> ExtractionCandidate | None:
    """The scripted candidate for an exact demo input (surrounding whitespace ignored)."""
    raw = _SCRIPTED.get(text.strip())
    return ExtractionCandidate.model_validate(raw) if raw is not None else None
