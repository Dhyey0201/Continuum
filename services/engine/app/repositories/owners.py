from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AppUser

DEMO_DISPLAY_NAME = "Demo user"


def ensure_owner(session: Session, owner_id: UUID) -> AppUser:
    """Return the owner's row, creating it on first use (single synthetic demo account)."""
    owner = session.get(AppUser, owner_id)
    if owner is not None:
        return owner
    try:
        with session.begin_nested():
            owner = AppUser(id=owner_id, display_name=DEMO_DISPLAY_NAME)
            session.add(owner)
    except IntegrityError:
        # A concurrent request created it first.
        owner = session.get(AppUser, owner_id)
    return owner
