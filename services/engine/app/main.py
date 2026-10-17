import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings

from app.api import alerts, decisions, demo, events, graph, health
from app.api.errors import register_error_handlers
from app.config import Settings, get_settings
from app.db import get_engine
from app.limits import BodyLimit, RateLimiter
from app.logging import configure_logging, request_id_var
from app.mcp.auth import BearerGuard
from app.mcp.server import build_mcp_server

API_PREFIX = "/api/v1"
MCP_PATH = "/mcp"

logger = logging.getLogger("continuum.request")

# Sent on every response: API data is private and never meant to be framed or cached.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
HSTS = "max-age=31536000; includeSubDomains"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    # MCP tools read settings and the engine per call, honouring test dependency overrides.
    def current_settings() -> Settings:
        return app.dependency_overrides.get(get_settings, lambda: settings)()

    def current_engine():
        return app.dependency_overrides.get(get_engine, get_engine)()

    extract_limiter = RateLimiter(settings.extract_rate_per_minute)
    mcp = build_mcp_server(current_settings, current_engine, extract_limiter)
    mcp.streamable_http_app(
        streamable_http_path=MCP_PATH,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=settings.mcp_allowed_hosts,
            allowed_origins=[*settings.api_allowed_origins, *settings.mcp_allowed_origins],
        ),
    )  # builds the session manager; the route is mounted below behind the bearer guard

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        lifespan=lifespan,
        title="Continuum Engine",
        version="0.1.0",
        docs_url=None if settings.app_env == "production" else "/docs",
        redoc_url=None,
        separate_input_output_schemas=False,
    )
    app.state.extract_limiter = extract_limiter

    # Inside CORS, so a 413 still carries CORS headers the browser can read.
    app.add_middleware(BodyLimit, max_bytes=settings.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
            "Accept",
            "Mcp-Session-Id",
            "Mcp-Protocol-Version",
            "Last-Event-ID",
        ],  # fmt: skip
        expose_headers=["X-Request-ID", "Mcp-Session-Id"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next) -> Response:
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if 0 < len(incoming) <= 64 else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            for name, value in SECURITY_HEADERS.items():
                response.headers.setdefault(name, value)
            if settings.app_env == "production":
                response.headers.setdefault("Strict-Transport-Security", HSTS)
            # Log method/path/status/latency only — never request bodies (may contain user text).
            logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            return response
        finally:
            request_id_var.reset(token)

    register_error_handlers(app)
    for module in (health, decisions, events, alerts, graph, demo):
        app.include_router(module.router, prefix=API_PREFIX)
    app.add_route(
        MCP_PATH,
        BearerGuard(StreamableHTTPASGIApp(mcp.session_manager), current_settings),
        methods=["GET", "POST", "DELETE"],
        include_in_schema=False,
    )
    return app


app = create_app()
