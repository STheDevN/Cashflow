"""Decimal-safe monetary arithmetic and currency formatting helpers."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from src.config.settings import SUPPORTED_CURRENCIES

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def to_decimal(value: Any, default: Decimal = ZERO) -> Decimal:
    """Safely convert any numeric input to a 2-decimal-place Decimal."""
    if value is None or value == "":
        return default
    if isinstance(value, Decimal):
        return value.quantize(CENT, rounding=ROUND_HALF_UP)
    if isinstance(value, bool):
        return default
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        for prefix in ("AED", "S$", "C$", "A$", "₹", "$", "€", "£"):
            cleaned = cleaned.replace(prefix, "")
        cleaned = cleaned.strip()
        if not cleaned:
            return default
        try:
            return Decimal(cleaned).quantize(CENT, rounding=ROUND_HALF_UP)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid monetary amount: {value!r}") from exc
    try:
        return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid monetary amount: {value!r}") from exc


def format_currency(amount: Decimal | int | float | str | None, currency: str = "INR") -> str:
    """Format a monetary value using the workspace base currency."""
    dec = to_decimal(amount)
    code = (currency or "INR").upper()
    symbol = SUPPORTED_CURRENCIES.get(code, f"{code} ")
    sign = "-" if dec < ZERO else ""
    abs_val = abs(dec)

    if code == "INR":
        formatted = _format_indian_number(abs_val)
    else:
        formatted = f"{abs_val:,.2f}"
    return f"{sign}{symbol}{formatted}"


def _format_indian_number(value: Decimal) -> str:
    """Format a positive Decimal using Indian numbering (lakhs/crores)."""
    quantized = value.quantize(CENT, rounding=ROUND_HALF_UP)
    whole_str, frac_str = f"{quantized:.2f}".split(".")
    if len(whole_str) <= 3:
        return f"{whole_str}.{frac_str}"
    last3 = whole_str[-3:]
    rest = whole_str[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return f"{','.join(groups)},{last3}.{frac_str}"


def percent_of(part: Decimal, whole: Decimal) -> Decimal:
    """Safely compute percentage with 1 decimal place."""
    if whole <= ZERO:
        return Decimal("0.0")
    return ((part / whole) * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
