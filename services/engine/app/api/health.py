import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.db import get_engine
from app.schemas.system import Health, Readiness, ReadinessChecks, ReadinessConfig

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> Health:
    """Liveness: the process is up. Never touches dependencies or reveals config."""
    return Health(status="ok")


@router.get("/readyz", response_model=Readiness, responses={503: {"model": Readiness}})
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

    body = Readiness(
        status="ready" if database == "ok" else "not_ready",
        checks=ReadinessChecks(database=database),
        config=ReadinessConfig(
            app_env=settings.app_env,
            demo_mode=settings.demo_mode,
            bedrock_enabled=settings.bedrock_enabled,
            bedrock_model_configured=bool(settings.bedrock_model_id),
        ),
    )
    return JSONResponse(status_code=200 if database == "ok" else 503, content=body.model_dump())
