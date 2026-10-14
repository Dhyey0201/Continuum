import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from app.api.errors import ApiError, error_responses
from app.config import Settings, get_settings
from app.db import DbSession
from app.schemas.system import DemoResetRequest
from app.services.demo_seed import reset_scenario

router = APIRouter(prefix="/demo", tags=["demo"], responses=error_responses(403, 404, 422, 501))


@router.post("/reset", status_code=204)
def reset_demo(
    body: DemoResetRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    session: DbSession,
    x_demo_key: Annotated[str | None, Header()] = None,
) -> Response:
    """Reset the synthetic fixture data. Only exists in DEMO_MODE outside production."""
    if not settings.demo_mode or settings.app_env == "production":
        raise ApiError(404, "http_404", "Not Found")
    expected = settings.demo_reset_key
    if not expected or not x_demo_key or not secrets.compare_digest(x_demo_key, expected):
        raise ApiError(403, "forbidden", "A valid demo key is required.")
    reset_scenario(session, settings.demo_owner_id, body.scenario)
    return Response(status_code=204)
