"""SQLAlchemy models. Importing this package registers every table on Base.metadata."""

from app.models.domain import (
    AppUser,
    Assumption,
    Commitment,
    Consent,
    Decision,
    DecisionProposalRecord,
    Edge,
    Event,
    Evidence,
    ExtractionRun,
    IdempotencyRecord,
    NodeEvidence,
    ReviewAlert,
    Revision,
)

__all__ = [
    "AppUser",
    "Assumption",
    "Commitment",
    "Consent",
    "Decision",
    "DecisionProposalRecord",
    "Edge",
    "Event",
    "Evidence",
    "ExtractionRun",
    "IdempotencyRecord",
    "NodeEvidence",
    "ReviewAlert",
    "Revision",
]
