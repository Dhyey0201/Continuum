import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.db import get_engine

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    """Liveness: the process is up. Never touches dependencies or reveals config."""
    return {"status": "ok"}


@router.get("/readyz")
def readyz(
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_engine)],
) -> JSONResponse:
    """Readiness: database reachable, plus non-secret configuration flags."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        database = "ok"
    except SQLAlchemyError:
        logger.warning("readiness check: database unreachable")
        database = "unavailable"

    ready = database == "ok"
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "checks": {"database": database},
            "config": {
                "app_env": settings.app_env,
                "demo_mode": settings.demo_mode,
                "bedrock_enabled": settings.bedrock_enabled,
                "bedrock_model_configured": bool(settings.bedrock_model_id),
            },
        },
    )
