"""Bearer-token guard in front of the MCP transport.

Every HTTP request to the MCP endpoint must carry the demo bearer token, checked before the
MCP SDK sees the body, so unauthenticated clients cannot initialize, list tools or call them.
The answer to a bad token is a plain 401 that reveals nothing about the server's data.
"""

import json
from collections.abc import Callable

from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth import bearer_token, principal_for_token
from app.config import Settings
from app.logging import request_id_var


class BearerGuard:
    def __init__(self, app: ASGIApp, settings: Callable[[], Settings]) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        token = bearer_token(headers.get("authorization"))
        if principal_for_token(token, self.settings()) is None:
            await _unauthorized(send)
            return
        await self.app(scope, receive, send)


async def _unauthorized(send: Send) -> None:
    body = json.dumps(
        {
            "error": {
                "code": "unauthorized",
                "message": "Missing or invalid credentials.",
                "request_id": request_id_var.get(),
            }
        }
    ).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b"Bearer"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
