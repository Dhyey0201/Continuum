"""Amazon Bedrock Converse adapter that forces a single structured tool call.

Model IDs differ by account and region, so they always come from configuration
(`BEDROCK_MODEL_ID`, usually a cross-region inference profile such as `us.<provider>.<model>`).
Timeouts, a concurrency cap and a token budget bound the cost of a bad loop.
"""

import logging
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)

MAX_OUTPUT_TOKENS = 2000
SLOT_WAIT_SECONDS = 2.0


class BedrockUnavailable(Exception):
    """Bedrock could not be reached or refused the call. `reason` is safe to log."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class BedrockNoToolUse(Exception):
    """The model answered without calling the requested tool."""


@dataclass(frozen=True)
class ToolCall:
    tool_use_id: str
    tool_input: dict[str, Any]
    assistant_message: dict[str, Any]
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int


class BedrockClient:
    def __init__(
        self,
        *,
        region: str,
        model_id: str,
        timeout_seconds: float,
        max_concurrency: int,
        client: Any | None = None,
    ) -> None:
        self.model_id = model_id
        self._client = client or boto3.client(
            "bedrock-runtime",
            region_name=region,
            config=Config(
                connect_timeout=5,
                read_timeout=timeout_seconds,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )
        self._slots = threading.BoundedSemaphore(max_concurrency)

    def call_tool(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tool_name: str,
        tool_description: str,
        input_schema: dict[str, Any],
    ) -> ToolCall:
        if not self._slots.acquire(timeout=SLOT_WAIT_SECONDS):
            raise BedrockUnavailable("concurrency_limit")
        started = time.perf_counter()
        try:
            response = self._client.converse(
                modelId=self.model_id,
                system=[{"text": system}],
                messages=messages,
                inferenceConfig={"maxTokens": MAX_OUTPUT_TOKENS, "temperature": 0},
                toolConfig={
                    "tools": [
                        {
                            "toolSpec": {
                                "name": tool_name,
                                "description": tool_description,
                                "inputSchema": {"json": input_schema},
                            }
                        }
                    ],
                    "toolChoice": {"tool": {"name": tool_name}},
                },
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "client_error")
            raise BedrockUnavailable(code) from exc
        except BotoCoreError as exc:
            raise BedrockUnavailable(type(exc).__name__) from exc
        finally:
            self._slots.release()

        latency_ms = round((time.perf_counter() - started) * 1000)
        message = response["output"]["message"]
        usage = response.get("usage", {})
        logger.info(
            "bedrock converse",
            extra={
                "model_id": self.model_id,
                "elapsed_ms": latency_ms,
                "stop_reason": response.get("stopReason"),
                "input_tokens": usage.get("inputTokens"),
                "output_tokens": usage.get("outputTokens"),
            },
        )
        for block in message.get("content", []):
            tool_use = block.get("toolUse")
            if tool_use and tool_use.get("name") == tool_name:
                return ToolCall(
                    tool_use_id=tool_use["toolUseId"],
                    tool_input=tool_use.get("input") or {},
                    assistant_message=message,
                    input_tokens=usage.get("inputTokens"),
                    output_tokens=usage.get("outputTokens"),
                    latency_ms=latency_ms,
                )
        raise BedrockNoToolUse(response.get("stopReason", "unknown"))


@lru_cache
def get_bedrock_client(
    region: str, model_id: str, timeout_seconds: float, max_concurrency: int
) -> BedrockClient:
    return BedrockClient(
        region=region,
        model_id=model_id,
        timeout_seconds=timeout_seconds,
        max_concurrency=max_concurrency,
    )
