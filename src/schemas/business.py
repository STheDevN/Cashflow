"""Business workspace schemas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from src.utils.money import to_decimal


class BusinessCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    business_type: str = Field(default="Service Business / Agency", max_length=100)
    base_currency: str = Field(default="INR", max_length=10)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    opening_cash_balance: Decimal = Field(default=Decimal("0.00"))
    opening_cash_date: date | None = None
    minimum_cash_threshold: Decimal = Field(default=Decimal("0.00"))
    alert_window_days: int = Field(default=14, ge=1, le=90)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Business name is required.")
        return cleaned

    @field_validator("base_currency")
    @classmethod
    def _upper_currency(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("opening_cash_balance", "minimum_cash_threshold", mode="before")
    @classmethod
    def _dec(cls, v):
        return to_decimal(v)


class BusinessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    business_type: str | None = Field(default=None, max_length=100)
    base_currency: str | None = Field(default=None, max_length=10)
    timezone: str | None = Field(default=None, max_length=64)
    opening_cash_balance: Decimal | None = None
    opening_cash_date: date | None = None
    minimum_cash_threshold: Decimal | None = None
    alert_window_days: int | None = Field(default=None, ge=1, le=90)
    ai_consent_external: bool | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Business name cannot be empty.")
        return cleaned

    @field_validator("base_currency")
    @classmethod
    def _upper_currency(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return v.strip().upper()

    @field_validator("opening_cash_balance", "minimum_cash_threshold", mode="before")
    @classmethod
    def _dec(cls, v):
        if v is None:
            return None
        return to_decimal(v)
