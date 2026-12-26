"""Base repository and workspace authorization helpers."""

from __future__ import annotations

from sqlalchemy.orm import Session

from src.database.models import BusinessMembership
from src.database.read_cache import cached_read


def assert_workspace_access(db: Session, user_id: str, business_id: str) -> BusinessMembership:
    """Verify that user_id belongs to business_id.

    Raises PermissionError if the membership does not exist.
    """
    if not user_id or not business_id:
        raise PermissionError("Missing user or workspace context.")

    def _load() -> BusinessMembership | None:
        return (
            db.query(BusinessMembership)
            .filter(
                BusinessMembership.user_id == user_id,
                BusinessMembership.business_id == business_id,
            )
            .first()
        )

    membership = cached_read(db, ("membership", user_id, business_id), _load)
    if membership is None:
        raise PermissionError("Access denied: user is not authorized for this business workspace.")
    return membership


class BaseRepository:
    """Base repository holding a SQLAlchemy session."""

    def __init__(self, db: Session) -> None:
        self.db = db
