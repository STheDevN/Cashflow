"""Grounded AI Copilot Q&A endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import get_db, resolve_active_business
from src.ai.assistant import AIAssistantService
from src.config.settings import get_settings
from src.database.models import Business, User
from src.database.read_cache import read_cache_scope

router = APIRouter()


class AskBody(BaseModel):
    question: str


@router.get("/status")
def ai_status(ctx: tuple[User, Business] = Depends(resolve_active_business)):
    _user, biz = ctx
    settings = get_settings()
    return {
        "active_provider": settings.active_ai_provider or "local_grounded",
        "active_model": settings.active_ai_model,
        "vision_model": settings.groq_vision_model if settings.active_ai_provider == "groq" else settings.gemini_model,
        "ai_consent_external": bool(biz.ai_consent_external),
    }


@router.post("/ask")
def ask_copilot(
    body: AskBody,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    with read_cache_scope(db):
        resp = AIAssistantService(db).ask(user.id, biz.id, body.question)
    return {
        "answer": resp.answer,
        "mode": resp.mode,
        "reporting_period": resp.reporting_period,
        "data_basis": resp.data_basis,
        "references": resp.references,
        "suggestions": resp.suggestions,
    }
