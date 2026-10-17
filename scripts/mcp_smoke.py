"""Check a running Continuum MCP endpoint end to end and print a sanitized trace.

Steps: an unauthenticated request must get 401; then, over both the initialize handshake
(2025-11-25) and the current protocol (2026-07-28), the client discovers the tools and
calls a read-only one. With --write it also runs the scripted demo journey (propose,
confirm, record a change, list reviews, explain), so point it at demo data only.

The token comes from DEMO_API_TOKEN (environment or .env) and is never printed.

Usage (from the repo root, with the engine running):
    services/engine/.venv/bin/python scripts/mcp_smoke.py [--url URL] [--write]
"""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "engine"))

import httpx2  # noqa: E402
from mcp import Client  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402

from app.config import Settings  # noqa: E402
from app.services.demo_extractions import FAMILY_TRIP_TEXT  # noqa: E402

EXPECTED_TOOLS = 8


def trace(step: str, **fields) -> None:
    print(json.dumps({"step": step, **fields}, default=str))


def check_auth_denied(url: str) -> bool:
    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    headers = {"Accept": "application/json, text/event-stream"}
    response = httpx2.post(url, json=body, headers=headers | {"Authorization": "Bearer wrong"})
    ok = response.status_code == 401
    trace("auth_denied", ok=ok, status=response.status_code)
    return ok


async def session(url: str, token: str, mode: str, write: bool) -> bool:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=60)
    async with http, Client(streamable_http_client(url, http_client=http), mode=mode) as client:
        trace("connect", mode=mode, protocol=client.protocol_version, server=client.server_info)
        started = time.perf_counter()
        tools = [tool.name for tool in (await client.list_tools()).tools]
        trace("tools/list", count=len(tools), tools=tools, ms=_ms(started))
        ok = len(tools) >= EXPECTED_TOOLS

        async def call(name: str, args: dict) -> dict | None:
            nonlocal ok
            started = time.perf_counter()
            result = await client.call_tool(name, args)
            ok = ok and not result.is_error
            # Report shape and status only; user text stays out of the trace.
            keys = sorted((result.structured_content or {}).keys())
            trace("tools/call", tool=name, error=result.is_error, keys=keys, ms=_ms(started))
            return result.structured_content

        await call("continuum.list_pending_reviews", {})
        if write:
            stamp = int(time.time())
            draft = await call(
                "continuum.propose_decision",
                {"text": FAMILY_TRIP_TEXT, "timezone": "America/Phoenix"},
            )
            if draft:
                graph = await call(
                    "continuum.confirm_decision",
                    {"proposal_id": draft["proposal_id"], "idempotency_key": f"smoke-{stamp}"},
                )
                change = {
                    "source": "user_conversation",
                    "source_event_id": f"smoke-{stamp}",
                    "changes": [
                        {
                            "field": "presentation.date",
                            "subject": "Work presentation",
                            "old": "2026-10-16",
                            "new": "2026-10-17",
                        }
                    ],
                    "excerpt": "The presentation has been moved to Saturday morning.",
                    "idempotency_key": f"smoke-change-{stamp}",
                }
                first = await call("continuum.record_change", change)
                replay = await call("continuum.record_change", change)
                if first and replay:
                    trace("replay", deduplicated=replay["deduplicated"])
                    ok = ok and replay["deduplicated"] and replay["event_id"] == first["event_id"]
                await call("continuum.list_pending_reviews", {})
                if graph:
                    await call(
                        "continuum.explain_decision", {"decision_id": graph["decision"]["id"]}
                    )
        return ok


def _ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:8000/mcp")
    parser.add_argument("--write", action="store_true", help="also run the demo journey")
    args = parser.parse_args()
    token = Settings().demo_api_token
    ok = check_auth_denied(args.url)
    for mode in ("legacy", "auto"):
        ok = asyncio.run(session(args.url, token, mode, args.write and mode == "auto")) and ok
    trace("result", ok=ok)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
