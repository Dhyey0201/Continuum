"""What the model is asked to return: quotes instead of character offsets.

Models are unreliable at counting characters, so they copy the user's words and the
grounding step (`app.services.grounding`) locates each quote in the input text. This model
is internal; the public contract is `app.schemas.proposal.DecisionProposal`.
"""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import Confidence, Importance, Relation

MAX_ITEMS = 5

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Quote = Annotated[
    str,
    StringConstraints(min_length=1, max_length=500),
    Field(description="Exact words copied from the user's text, without paraphrasing"),
]
CandidateRef = Annotated[str, StringConstraints(pattern=r"^(decision|a[1-5]|c[1-5])$")]


class CandidateModel(BaseModel):
    # Extra keys from the model are ignored; only the fields below are ever read.
    model_config = ConfigDict(extra="ignore")


class CandidateDecision(CandidateModel):
    title: Text = Field(description="Short imperative title, e.g. 'Visit parents Saturday'")
    intention: Text | None = None
    effective_date: str | None = Field(
        default=None, description="YYYY-MM-DD; only when a time mention resolves to it"
    )
    quote: Quote | None = None


class CandidateReason(CandidateModel):
    text: Text
    quote: Quote


class CandidateAssumption(CandidateModel):
    ref: Annotated[str, StringConstraints(pattern=r"^a[1-5]$")]
    claim: Text
    importance: Importance = Importance.MEDIUM
    valid_from: str | None = Field(default=None, description="ISO-8601 datetime with offset")
    valid_until: str | None = Field(default=None, description="ISO-8601 datetime with offset")
    quote: Quote | None = None


class CandidateCommitment(CandidateModel):
    ref: Annotated[str, StringConstraints(pattern=r"^c[1-5]$")]
    action: Text
    due_at: str | None = Field(default=None, description="ISO-8601 datetime with offset")
    quote: Quote | None = None


class CandidateEdge(CandidateModel):
    from_ref: CandidateRef
    relation: Relation
    to_ref: CandidateRef
    quote: Quote | None = Field(
        default=None, description="The user's words stating this link; omit if only implied"
    )


class CandidateTimeMention(CandidateModel):
    quote: Quote
    resolved: str | None = Field(
        default=None, description="ISO-8601 date or datetime with offset; null if ambiguous"
    )


class ExtractionCandidate(CandidateModel):
    decision: CandidateDecision | None = Field(
        description="null when the text contains no decision or plan"
    )
    stated_reasons: list[CandidateReason] = Field(default_factory=list, max_length=MAX_ITEMS)
    assumptions: list[CandidateAssumption] = Field(default_factory=list, max_length=MAX_ITEMS)
    commitments: list[CandidateCommitment] = Field(default_factory=list, max_length=MAX_ITEMS)
    edges: list[CandidateEdge] = Field(default_factory=list, max_length=20)
    time_mentions: list[CandidateTimeMention] = Field(default_factory=list, max_length=10)
    questions: list[Text] = Field(default_factory=list, max_length=MAX_ITEMS)
    confidence: Confidence


def tool_input_schema() -> dict[str, Any]:
    """JSON Schema for the Bedrock tool, with `$ref`s inlined for broad model support."""
    schema = ExtractionCandidate.model_json_schema()
    defs = schema.pop("$defs", {})

    def inline(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return inline(defs[node["$ref"].rsplit("/", 1)[-1]])
            # Drop schema `title` annotations (strings), not properties that are named "title".
            return {
                key: inline(value)
                for key, value in node.items()
                if not (key == "title" and isinstance(value, str))
            }
        if isinstance(node, list):
            return [inline(item) for item in node]
        return node

    return inline(schema)
