"""Live Amazon Bedrock extractions, printed as a sanitized trace.

Uses BEDROCK_* and AWS_REGION from .env plus your normal AWS credentials chain. Every input
is a synthetic sentence, so nothing personal is sent. Nothing is written to the project
database (run records go to a throwaway in-memory one).

By default it runs the family-trip demo sentence once and prints the full proposal. With
`--runs N` it runs each synthetic sentence N times (the two demo sentences and three the demo
script does not know) and prints one JSON line per call plus a latency summary; `--out`
also writes those lines to a file.

Usage (from the repo root):
    services/engine/.venv/bin/python scripts/bedrock_smoke.py
    services/engine/.venv/bin/python scripts/bedrock_smoke.py --runs 3 \
        --out docs/release/bedrock-smoke.jsonl
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "engine"))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

import app.models  # noqa: E402, F401
from app.config import Settings  # noqa: E402
from app.db import Base  # noqa: E402
from app.models import ExtractionRun  # noqa: E402
from app.schemas.proposal import DecisionProposal, ExtractRequest  # noqa: E402
from app.services.demo_extractions import FAMILY_TRIP_TEXT, STUDY_DEADLINE_TEXT  # noqa: E402
from app.services.extraction import ExtractionError, build_extraction_service  # noqa: E402

# Synthetic sentences the demo script has no answer for, so only the model can draft them.
UNSCRIPTED = {
    "airport-pickup": (
        "I'll skip the gym on Thursday because my sister's flight lands Thursday at 6pm. "
        "Remind me to pick her up at the airport."
    ),
    "team-dinner": "We're moving the team dinner to Tuesday since the office is closed Monday.",
    "grant-report": (
        "I'm submitting the grant report on November 2 because the review panel meets "
        "November 5. Remind me to send the draft to my advisor on October 30."
    ),
}
SENTENCES = {
    "family-trip": FAMILY_TRIP_TEXT,
    "study-deadline": STUDY_DEADLINE_TEXT,
    **UNSCRIPTED,
}


def spans(proposal: DecisionProposal) -> list:
    found = [proposal.decision.evidence_span]
    found += [r.evidence_span for r in proposal.stated_reasons]
    found += [a.evidence_span for a in proposal.assumptions]
    found += [c.evidence_span for c in proposal.commitments]
    found += [t.evidence_span for t in proposal.time_mentions]
    return [s for s in found if s is not None]


def run_once(settings: Settings, name: str, text: str) -> tuple[dict, DecisionProposal | None]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    service = build_extraction_service(settings)
    request = ExtractRequest(text=text, timezone="America/Phoenix")
    with Session(engine) as session:
        try:
            proposal = service.extract(session, settings.demo_owner_id, request)
            error = None
        except ExtractionError as exc:
            proposal, error = None, f"{exc.code} ({exc.reason})"
        run = session.scalars(select(ExtractionRun)).one()

    line = {
        "sentence": name,
        "region": settings.aws_region,
        "model_id": run.model_id,
        "mode": run.mode,
        "validation_status": run.validation_status.value,
        "elapsed_ms": run.elapsed_ms,
        "summary": run.result_json,
    }
    if error:
        line["error"] = error
    if proposal is not None:
        quoted = spans(proposal)
        line["quotes"] = len(quoted)
        line["quotes_exact"] = sum(text[s.start : s.end] == s.text for s in quoted)
    return line, proposal


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=0, help="runs per synthetic sentence")
    parser.add_argument("--out", type=Path, help="also write the JSON lines here")
    args = parser.parse_args()

    settings = Settings(demo_mode=False)  # never let the demo script stand in for Bedrock
    if not settings.bedrock_enabled:
        print("BEDROCK_ENABLED is false; set it and BEDROCK_MODEL_ID in .env first.")
        return 2

    if args.runs <= 0:
        line, proposal = run_once(settings, "family-trip", FAMILY_TRIP_TEXT)
        print(json.dumps(line, indent=2))
        if proposal is not None:
            print(proposal.model_dump_json(indent=2))
        return 0 if proposal is not None and line["mode"] == "bedrock" else 1

    lines = []
    for _ in range(args.runs):
        for name, text in SENTENCES.items():
            line, _proposal = run_once(settings, name, text)
            lines.append(line)
            print(json.dumps(line))
    ok = [x for x in lines if x["mode"] == "bedrock" and "error" not in x]
    elapsed = sorted(x["elapsed_ms"] for x in ok)
    summary = {
        "step": "summary",
        "calls": len(lines),
        "succeeded": len(ok),
        "first_attempt_valid": sum(x["summary"].get("attempts") == 1 for x in ok),
        "quotes": sum(x["quotes"] for x in ok),
        "quotes_exact": sum(x["quotes_exact"] for x in ok),
        "p50_ms": statistics.median(elapsed) if elapsed else None,
        "p95_ms": elapsed[max(0, round(0.95 * len(elapsed)) - 1)] if elapsed else None,
        "max_ms": elapsed[-1] if elapsed else None,
        "mean_input_tokens": round(statistics.mean(x["summary"]["input_tokens"] for x in ok))
        if ok
        else None,
        "mean_output_tokens": round(statistics.mean(x["summary"]["output_tokens"] for x in ok))
        if ok
        else None,
    }
    lines.append(summary)
    print(json.dumps(summary))
    if args.out:
        args.out.write_text("".join(json.dumps(x) + "\n" for x in lines))
    return 0 if len(ok) == len(lines) - 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
