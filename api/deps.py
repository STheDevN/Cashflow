"""FastAPI dependencies: DB sessions, HttpOnly cookie authentication & workspace authorization."""

from __future__ import annotations

import os
from collections.abc import Generator

from fastapi import Cookie, Depends, Header, HTTPException, Response, status
from sqlalchemy.orm import Session

from src.config.settings import get_settings
from src.database.connection import get_db_session
from src.database.models import Business, User
from src.services.auth_service import SESSION_TTL_SECONDS, AuthService
from src.utils.dates import today_in_timezone

SESSION_COOKIE_NAME = "cfiq_session"


def get_db() -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session (commits on success, rolls back on error)."""
    with get_db_session() as db:
        yield db


def set_session_cookie(response: Response, token: str, *, remember: bool = True) -> None:
    settings = get_settings()
    is_prod = settings.is_production
    # Cross-origin HTTPS (Vercel -> Render) requires SameSite=None; Secure=True.
    samesite_env = (os.getenv("COOKIE_SAMESITE", "") or "").strip().lower()
    if samesite_env in {"lax", "strict", "none"}:
        samesite = samesite_env
    else:
        samesite = "none" if is_prod else "lax"
    max_age = SESSION_TTL_SECONDS if remember else None
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=max_age,
        httponly=True,
        secure=is_prod or samesite == "none",
        samesite=samesite,  # type: ignore[arg-type]
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    is_prod = settings.is_production
    samesite_env = (os.getenv("COOKIE_SAMESITE", "") or "").strip().lower()
    samesite = samesite_env if samesite_env in {"lax", "strict", "none"} else ("none" if is_prod else "lax")
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=is_prod or samesite == "none",
        samesite=samesite,  # type: ignore[arg-type]
    )


def extract_session_token(
    cfiq_session: str | None = Cookie(default=None),
    authorization: str | None = Header(default=None),
) -> str | None:
    if cfiq_session:
        return cfiq_session
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip() or None
    return None


def get_current_user(
    token: str | None = Depends(extract_session_token),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    user = AuthService(db).validate_session_token(token)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or invalid.")
    return user


def resolve_active_business(
    user: User = Depends(get_current_user),
    x_business_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> tuple[User, Business]:
    """Authorize and return the active workspace for the authenticated user."""
    auth = AuthService(db)
    if x_business_id:
        try:
            biz = auth.get_authorized_business(user.id, x_business_id.strip())
            return user, biz
        except PermissionError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    workspaces = auth.get_user_workspaces(user.id)
    if not workspaces:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No business workspace found. Complete onboarding first.",
        )
    return user, workspaces[0]


def biz_as_of(biz: Business):
    return today_in_timezone(biz.timezone)
