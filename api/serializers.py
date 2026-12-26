"""JSON serialization helpers preserving exact Decimal precision and ISO dates."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any


def dec_str(val: Any) -> str:
    if val is None:
        return "0.00"
    if isinstance(val, Decimal):
        return f"{val:.2f}"
    try:
        return f"{Decimal(str(val)):.2f}"
    except Exception:
        return "0.00"


def iso(val: date | datetime | None) -> str | None:
    if val is None:
        return None
    return val.isoformat()


def serialize_business(biz: Any, as_of: date | None = None) -> dict[str, Any]:
    return {
        "id": biz.id,
        "name": biz.name,
        "business_type": biz.business_type,
        "base_currency": biz.base_currency,
        "timezone": biz.timezone,
        "opening_cash_balance": dec_str(biz.opening_cash_balance),
        "opening_cash_date": iso(biz.opening_cash_date),
        "minimum_cash_threshold": dec_str(biz.minimum_cash_threshold),
        "alert_window_days": biz.alert_window_days,
        "ai_consent_external": bool(biz.ai_consent_external),
        "as_of": iso(as_of) if as_of else None,
    }


def serialize_user(user: Any) -> dict[str, Any]:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
    }
