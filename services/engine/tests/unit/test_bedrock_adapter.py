"""The adapter's requests are validated against botocore's Bedrock Runtime service model."""

import json

import boto3
import pytest
from botocore.stub import ANY, Stubber

from app.services.bedrock import BedrockClient, BedrockNoToolUse, BedrockUnavailable
from app.services.candidate import tool_input_schema

MODEL_ID = "us.example.test-model-v1:0"


@pytest.fixture
def stubbed() -> tuple[BedrockClient, Stubber]:
    runtime = boto3.client(
        "bedrock-runtime",
        region_name="us-west-2",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",  # noqa: S106 — fake credentials for the stub
    )
    stubber = Stubber(runtime)
    client = BedrockClient(
        region="us-west-2",
        model_id=MODEL_ID,
        timeout_seconds=5,
        max_concurrency=1,
        client=runtime,
    )
    return client, stubber


def _call(client: BedrockClient):
    return client.call_tool(
        system="rules",
        messages=[{"role": "user", "content": [{"text": "hello"}]}],
        tool_name="record_decision_proposal",
        tool_description="Record it.",
        input_schema=tool_input_schema(),
    )


def _response(content: list[dict], stop_reason: str = "tool_use") -> dict:
    return {
        "output": {"message": {"role": "assistant", "content": content}},
        "stopReason": stop_reason,
        "usage": {"inputTokens": 900, "outputTokens": 250, "totalTokens": 1150},
        "metrics": {"latencyMs": 1200},
    }


def test_forces_the_tool_and_returns_its_input(stubbed) -> None:
    client, stubber = stubbed
    tool_input = {"decision": None, "confidence": "low"}
    expected_params = {
        "modelId": MODEL_ID,
        "system": [{"text": "rules"}],
        "messages": ANY,
        "inferenceConfig": {"maxTokens": 2000, "temperature": 0},
        "toolConfig": ANY,
    }
    stubber.add_response(
        "converse",
        _response(
            [
                {
                    "toolUse": {
                        "toolUseId": "tu_1",
                        "name": "record_decision_proposal",
                        "input": tool_input,
                    }
                }
            ]
        ),
        expected_params,
    )
    with stubber:
        call = _call(client)
    assert call.tool_use_id == "tu_1"
    assert call.tool_input == tool_input
    assert (call.input_tokens, call.output_tokens) == (900, 250)
    stubber.assert_no_pending_responses()


def test_throttling_is_unavailable_with_safe_reason(stubbed) -> None:
    client, stubber = stubbed
    stubber.add_client_error("converse", service_error_code="ThrottlingException")
    stubber.add_client_error("converse", service_error_code="ThrottlingException")
    with stubber, pytest.raises(BedrockUnavailable) as exc:
        _call(client)
    assert exc.value.reason == "ThrottlingException"


def test_access_denied_is_unavailable(stubbed) -> None:
    client, stubber = stubbed
    stubber.add_client_error("converse", service_error_code="AccessDeniedException")
    with stubber, pytest.raises(BedrockUnavailable):
        _call(client)


def test_text_answer_without_tool_call_is_rejected(stubbed) -> None:
    client, stubber = stubbed
    stubber.add_response("converse", _response([{"text": "Sure!"}], stop_reason="end_turn"))
    with stubber, pytest.raises(BedrockNoToolUse):
        _call(client)


def test_concurrency_cap_refuses_instead_of_queueing(stubbed, monkeypatch) -> None:
    client, _ = stubbed
    monkeypatch.setattr("app.services.bedrock.SLOT_WAIT_SECONDS", 0.01)
    assert client._slots.acquire(blocking=False)  # the only slot is taken
    with pytest.raises(BedrockUnavailable) as exc:
        _call(client)
    assert exc.value.reason == "concurrency_limit"


def test_tool_schema_is_self_contained() -> None:
    schema = tool_input_schema()
    assert "$ref" not in json.dumps(schema)
    decision = schema["properties"]["decision"]["anyOf"][0]
    assert {"title", "quote"} <= set(decision["properties"])
    assert schema["properties"]["assumptions"]["maxItems"] == 5
