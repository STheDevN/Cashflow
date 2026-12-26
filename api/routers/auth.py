"""Auth, session cookie, password reset, and workspace onboarding endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import (
    clear_session_cookie,
    extract_session_token,
    get_current_user,
    get_db,
    resolve_active_business,
    set_session_cookie,
)
from api.serializers import iso, serialize_business, serialize_user
from src.database.models import Business, User
from src.schemas.auth import PasswordResetConfirm, UserLogin, UserRegister
from src.schemas.business import BusinessCreate, BusinessUpdate
from src.services.auth_service import AuthService
from src.utils.dates import today_in_timezone

router = APIRouter()


class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str
    remember: bool = True


class LoginRequest(BaseModel):
    email: str
    password: str
    remember: bool = True


class ResetRequestBody(BaseModel):
    email: str


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    auth = AuthService(db)
    user = auth.register_user(UserRegister(name=body.name, email=body.email, password=body.password))
    token = auth.create_session_token(user.id)
    set_session_cookie(response, token, remember=body.remember)
    return {"user": serialize_user(user), "workspaces": []}


@router.post("/login")
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    auth = AuthService(db)
    user = auth.authenticate_user(UserLogin(email=body.email, password=body.password))
    token = auth.create_session_token(user.id)
    set_session_cookie(response, token, remember=body.remember)
    workspaces = auth.get_user_workspaces(user.id)
    return {
        "user": serialize_user(user),
        "workspaces": [serialize_business(b, today_in_timezone(b.timezone)) for b in workspaces],
    }


@router.post("/logout")
def logout(
    response: Response,
    token: str | None = Depends(extract_session_token),
    db: Session = Depends(get_db),
):
    if token:
        AuthService(db).revoke_session_token(token)
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    workspaces = AuthService(db).get_user_workspaces(user.id)
    return {
        "user": serialize_user(user),
        "workspaces": [serialize_business(b, today_in_timezone(b.timezone)) for b in workspaces],
    }


@router.post("/password-reset/request")
def request_password_reset(body: ResetRequestBody, db: Session = Depends(get_db)):
    return AuthService(db).request_password_reset(body.email)


@router.post("/password-reset/confirm")
def confirm_password_reset(body: PasswordResetConfirm, response: Response, db: Session = Depends(get_db)):
    AuthService(db).reset_password(body)
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/sessions")
def list_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = AuthService(db).list_active_sessions(user.id)
    return {
        "count": len(rows),
        "sessions": [
            {"id": s.id, "created_at": iso(s.created_at), "expires_at": iso(s.expires_at)}
            for s in rows
        ],
    }


@router.post("/sessions/revoke-all")
def revoke_all_sessions(
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    revoked = AuthService(db).revoke_all_user_sessions(user.id)
    clear_session_cookie(response)
    return {"revoked": revoked}


@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    body: BusinessCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    biz = AuthService(db).create_workspace(user.id, body)
    return serialize_business(biz, today_in_timezone(biz.timezone))


@router.patch("/workspaces/current")
def update_workspace(
    body: BusinessUpdate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    updated = AuthService(db).update_workspace(user.id, biz.id, body)
    return serialize_business(updated, today_in_timezone(updated.timezone))


@router.delete("/workspaces/current")
def delete_workspace(
    confirm_name: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    if confirm_name.strip() != biz.name.strip():
        raise HTTPException(status_code=400, detail="Workspace name confirmation did not match.")
    AuthService(db).delete_workspace(user.id, biz.id)
    return {"deleted": True}
