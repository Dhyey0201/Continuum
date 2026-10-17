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


def principal_for_token(token: str | None, settings: Settings) -> Principal | None:
    """The owner a bearer token authenticates, or None. Shared by REST and MCP."""
    expected = settings.demo_api_token
    if (
        not token
        or expected == PLACEHOLDER_SECRET
        or not secrets.compare_digest(token.encode(), expected.encode())
    ):
        return None
    return Principal(owner_id=settings.demo_owner_id)


def bearer_token(authorization: str | None) -> str | None:
    scheme, _, token = (authorization or "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else None


def require_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Principal:
    principal = principal_for_token(credentials.credentials if credentials else None, settings)
    if principal is None:
        raise ApiError(
            401,
            "unauthorized",
            "Missing or invalid credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


CurrentPrincipal = Annotated[Principal, Depends(require_principal)]
