"""A real engine on a local port, so MCP tests go through actual Streamable HTTP."""

import asyncio
import socket
import threading
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager

import httpx2
import pytest
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import Engine

from app.config import Settings, get_settings
from app.db import get_engine
from app.main import create_app

TOKEN = "mcp-test-token"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def serve(engine: Engine, **overrides) -> Iterator[str]:
    """Run the real app on a free local port against `engine`; yields the MCP URL."""
    settings = Settings(
        **{"_env_file": None, "app_env": "test", "demo_api_token": TOKEN} | overrides
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_engine] = lambda: engine
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("engine did not start")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        server.should_exit = True
        thread.join(timeout=10)


@pytest.fixture
def mcp_url(sqlite_engine: Engine) -> Iterator[str]:
    with serve(sqlite_engine) as url:
        yield url


@asynccontextmanager
async def connect(url: str, *, token: str = TOKEN, mode: str = "auto") -> AsyncIterator[Client]:
    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30)
    async with http, Client(streamable_http_client(url, http_client=http), mode=mode) as client:
        yield client


def run(coro):
    return asyncio.run(coro)
