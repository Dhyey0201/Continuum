"""Render packages/contracts from the Pydantic contract models and FastAPI routes.

`scripts/export_contracts.py` writes these files; a test fails if the committed copies drift.
"""

import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from app.config import Settings
from app.schemas.common import ErrorEnvelope
from app.schemas.decision import DecisionGraph
from app.schemas.event import EventRequest, EventResult
from app.schemas.graph import Graph
from app.schemas.proposal import DecisionProposal
from app.schemas.review import ReviewAlert

CONTRACTS_DIR = Path(__file__).resolve().parents[3] / "packages" / "contracts"
SCHEMA_BASE_ID = "https://github.com/Dhyey0201/Continuum/packages/contracts/schemas/"

SCHEMA_FILES: dict[str, type[BaseModel]] = {
    "decision-proposal.schema.json": DecisionProposal,
    "decision.schema.json": DecisionGraph,
    "event.schema.json": EventRequest,
    "impact.schema.json": EventResult,
    "review.schema.json": ReviewAlert,
    "graph.schema.json": Graph,
    "error.schema.json": ErrorEnvelope,
}


def _dump_json(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def render_schema(filename: str, model: type[BaseModel]) -> str:
    schema = model.model_json_schema()
    return _dump_json(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": SCHEMA_BASE_ID + filename,
        }
        | schema
    )


def render_openapi() -> str:
    from app.main import create_app

    # Fixed settings so the output never depends on the local environment.
    settings = Settings(_env_file=None, app_env="development", demo_api_token="export")  # noqa: S106
    spec = create_app(settings).openapi()
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=100)


def render_all() -> dict[Path, str]:
    files = {CONTRACTS_DIR / "openapi.yaml": render_openapi()}
    for filename, model in SCHEMA_FILES.items():
        files[CONTRACTS_DIR / "schemas" / filename] = render_schema(filename, model)
    return files
