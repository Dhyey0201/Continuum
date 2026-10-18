"""Deterministic fact matching (spec §7.2 step 4).

A fact matches an assumption when a distinctive word of the fact's subject appears in the
claim. It is a verified change when the fact's old date is one the user's own quote named
and the new date differs; it reverts a change when it moves back onto a quoted date, or
reports a quoted date with no old value (a calendar re-sync of what the user said); a fact
whose old and new values are equal reports nothing and is skipped; anything else that
matches is only a possible change.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime

from app.models import Assumption
from app.schemas.common import Certainty
from app.schemas.event import Fact

# Words too common to identify what a fact is about.
GENERIC_TERMS = {
    "the", "and", "for", "with", "from", "into", "this", "that", "your", "our", "work",
    "date", "time", "day", "status", "start", "end", "event", "appointment", "meeting",
    "plan", "location", "place", "new", "old",
}  # fmt: skip


def terms(text: str) -> set[str]:
    """Distinctive words, with simple plurals folded ("meetings" -> "meeting")."""
    words = set(re.findall(r"[a-z0-9]+", text.lower())) - GENERIC_TERMS
    plural = re.compile(r"^.{3,}[^su]s$")  # not "status", "class", "bus"
    stemmed = {w[:-1] if plural.match(w) else w for w in words}
    return {w for w in stemmed if len(w) >= 3 and w not in GENERIC_TERMS}


def as_day(value: str | None) -> date | None:
    """The calendar day of an ISO date or datetime (in its own offset), else None."""
    if value is None:
        return None
    try:
        return (
            date.fromisoformat(value) if len(value) == 10 else datetime.fromisoformat(value).date()
        )
    except ValueError:
        return None


@dataclass(frozen=True)
class Match:
    assumption: Assumption
    fact: Fact
    certainty: Certainty
    reverts: bool = False  # moves back onto a day the user quoted


def _classify(assumption: Assumption, fact: Fact) -> Match:
    old, new = as_day(fact.old), as_day(fact.new)
    anchors = set(assumption.anchor_dates or [])
    if old is not None and new is not None and old != new:
        if old.isoformat() in anchors:
            return Match(assumption, fact, Certainty.VERIFIED_CHANGE)
        if new.isoformat() in anchors:
            return Match(assumption, fact, Certainty.VERIFIED_CHANGE, reverts=True)
    if old is None and new is not None and new.isoformat() in anchors:
        return Match(assumption, fact, Certainty.VERIFIED_CHANGE, reverts=True)
    return Match(assumption, fact, Certainty.POSSIBLE_CHANGE)


def _rank(match: Match) -> int:
    if match.certainty == Certainty.VERIFIED_CHANGE:
        return 1 if match.reverts else 2
    return 0


def match_facts(facts: list[Fact], assumptions: list[Assumption]) -> list[Match]:
    """At most one match per assumption, the most certain one; ordered like `assumptions`."""
    matches = []
    for assumption in assumptions:
        claim_terms = terms(assumption.claim)
        best: Match | None = None
        for fact in facts:
            if fact.old is not None and fact.old == fact.new:
                continue  # nothing changed
            about = f"{fact.subject} {fact.field.replace('.', ' ').replace('_', ' ')}"
            if not terms(about) & claim_terms:
                continue
            match = _classify(assumption, fact)
            if best is None or _rank(match) > _rank(best):
                best = match
        if best is not None:
            matches.append(best)
    return matches
