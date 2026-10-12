import secrets
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.errors import ApiError
from app.config import PLACEHOLDER_SECRET, Settings, get_settings

_bearer = HTTPBearer(auto_error=False, description="Demo bearer token (DEMO_API_TOKEN)")


@dataclass(frozen=True)
class Principal:
    """The authenticated owner. Owner IDs are never taken from client input."""

    owner_id: UUID


def require_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Principal:
    expected = settings.demo_api_token
    if (
        credentials is None
        or expected == PLACEHOLDER_SECRET
        or not secrets.compare_digest(credentials.credentials.encode(), expected.encode())
    ):
        raise ApiError(
            401,
            "unauthorized",
            "Missing or invalid credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Principal(owner_id=settings.demo_owner_id)


CurrentPrincipal = Annotated[Principal, Depends(require_principal)]
