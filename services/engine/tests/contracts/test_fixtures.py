"""Every fixture step must match the published contract exactly, so the web app can mock
the API with these files and the engine can later be tested against the same scenarios."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel

from app.contracts_export import CONTRACTS_DIR
from app.schemas import decision, event, graph, proposal, review

FIXTURES = sorted((CONTRACTS_DIR / "fixtures").glob("*.json"))
OPENAPI: dict[str, Any] = yaml.safe_load((CONTRACTS_DIR / "openapi.yaml").read_text())
MODELS: dict[str, type[BaseModel]] = {
    name: obj
    for module in (decision, event, graph, proposal, review)
    for name, obj in vars(module).items()
    if isinstance(obj, type) and issubclass(obj, BaseModel)
}


def _steps() -> list[tuple[str, dict[str, Any]]]:
    cases = []
    for path in FIXTURES:
        for step in json.loads(path.read_text())["steps"]:
            cases.append((f"{path.stem}:{step['id']}", step))
    return cases


def _operation(method: str, path: str) -> dict[str, Any]:
    bare = path.split("?", 1)[0]
    for template, ops in OPENAPI["paths"].items():
        if re.fullmatch(re.sub(r"\{[^}]+\}", r"[^/]+", template), bare) and method.lower() in ops:
            return ops[method.lower()]
    raise AssertionError(f"{method} {path} is not in openapi.yaml")


def _validate(schema_ref: dict[str, Any], body: Any) -> None:
    root = {"$ref": schema_ref["$ref"], "components": OPENAPI["components"]}
    Draft202012Validator(root).validate(body)


def test_expected_fixtures_exist() -> None:
    names = {path.stem for path in FIXTURES}
    assert {"family-trip", "study-deadline", "negative-unrelated-event"} <= names


@pytest.mark.parametrize(("case", "step"), _steps(), ids=[c for c, _ in _steps()])
def test_fixture_step_matches_contract(case: str, step: dict[str, Any]) -> None:
    request, response = step["request"], step["response"]
    operation = _operation(request["method"], request["path"])

    if request["body"] is not None:
        MODELS[request["schema"]].model_validate(request["body"])
        body_schema = operation["requestBody"]["content"]["application/json"]["schema"]
        assert body_schema["$ref"].endswith("/" + request["schema"])
        _validate(body_schema, request["body"])

    documented = operation["responses"][str(response["status"])]
    if response["body"] is not None:
        MODELS[response["schema"]].model_validate(response["body"])
        response_schema = documented["content"]["application/json"]["schema"]
        assert response_schema["$ref"].endswith("/" + response["schema"])
        _validate(response_schema, response["body"])


def test_fixture_files_are_json_documents_not_python() -> None:
    for path in FIXTURES:
        assert isinstance(json.loads(Path(path).read_text()), dict)
