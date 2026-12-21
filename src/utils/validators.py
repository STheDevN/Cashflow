"""Input validation helpers."""

from __future__ import annotations

import re
from decimal import Decimal

from src.utils.money import ZERO, to_decimal

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(email: str) -> str:
    cleaned = (email or "").strip().lower()
    if not EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


def require_non_empty(value: str | None, field_name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{field_name} is required.")
    return cleaned


def require_positive_amount(value: object, field_name: str = "Amount") -> Decimal:
    dec = to_decimal(value)
    if dec <= ZERO:
        raise ValueError(f"{field_name} must be greater than zero.")
    return dec


def require_non_negative_amount(value: object, field_name: str = "Amount") -> Decimal:
    dec = to_decimal(value)
    if dec < ZERO:
        raise ValueError(f"{field_name} cannot be negative.")
    return dec
