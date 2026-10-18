import uuid

from app.models import Assumption
from app.schemas.common import Certainty
from app.schemas.event import Fact
from app.services.event_matching import match_facts, terms


def assumption(claim: str, anchors: list[str] | None = None) -> Assumption:
    return Assumption(id=uuid.uuid4(), claim=claim, anchor_dates=anchors or [])


def fact(field: str, subject: str, old: str | None, new: str | None) -> Fact:
    return Fact(field=field, subject=subject, old=old, new=new)


PRESENTATION = assumption("Work presentation is on Friday, October 16", ["2026-10-16"])


def test_terms_skip_generic_words() -> None:
    assert terms("Dentist appointment time") == {"dentist"}
    assert terms("Writing center appointment status") == {"writing", "center"}
    assert terms("Meetings dates") == set()


def test_date_move_of_a_quoted_day_is_verified() -> None:
    [match] = match_facts(
        [fact("presentation.date", "Work presentation", "2026-10-16", "2026-10-17")],
        [PRESENTATION],
    )
    assert match.certainty == Certainty.VERIFIED_CHANGE


def test_date_change_from_an_unquoted_day_is_only_possible() -> None:
    [match] = match_facts(
        [fact("presentation.date", "Work presentation", "2026-10-20", "2026-10-21")],
        [PRESENTATION],
    )
    assert match.certainty == Certainty.POSSIBLE_CHANGE


def test_a_quoted_day_reported_without_an_old_value_agrees_with_the_user() -> None:
    [match] = match_facts(
        [fact("presentation.date", "Work presentation", None, "2026-10-16")], [PRESENTATION]
    )
    assert (match.certainty, match.reverts) == (Certainty.VERIFIED_CHANGE, True)


def test_a_fact_whose_value_did_not_change_matches_nothing() -> None:
    unchanged = [
        fact("presentation.date", "Work presentation", "2026-10-16", "2026-10-16"),
        fact("presentation.status", "Work presentation", "confirmed", "confirmed"),
    ]
    assert match_facts(unchanged, [PRESENTATION]) == []


def test_an_unquoted_day_without_an_old_value_is_only_possible() -> None:
    [match] = match_facts(
        [fact("presentation.date", "Work presentation", None, "2026-10-19")], [PRESENTATION]
    )
    assert match.certainty == Certainty.POSSIBLE_CHANGE


def test_status_change_is_possible_not_verified() -> None:
    writing = assumption("Writing center appointment is Thursday, October 15 at 2pm")
    [match] = match_facts(
        [
            fact(
                "writing_center.appointment.status",
                "Writing center appointment",
                "confirmed",
                "tentative",
            )
        ],
        [writing],
    )
    assert match.certainty == Certainty.POSSIBLE_CHANGE


def test_shared_generic_word_does_not_match() -> None:
    writing = assumption("Writing center appointment is Thursday at 2pm")
    dentist = fact("dentist.appointment.time", "Dentist appointment", "09:00", "10:00")
    assert match_facts([dentist], [writing, PRESENTATION]) == []


def test_verified_fact_wins_over_possible_one_for_the_same_assumption() -> None:
    facts = [
        fact("presentation.room", "Work presentation", "A1", "B2"),
        fact("presentation.date", "Work presentation", "2026-10-16", "2026-10-17"),
    ]
    [match] = match_facts(facts, [PRESENTATION])
    assert match.fact.field == "presentation.date"
