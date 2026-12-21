"""Payable / expense schemas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.utils.money import ZERO, to_decimal


class PayableCreate(BaseModel):
    description: str = Field(..., min_length=1, max_length=300)
    amount: Decimal = Field(...)
    bill_date: date
    due_date: date | None = None
    expected_payment_date: date | None = None
    supplier_id: str | None = None
    category_id: str | None = None
    notes: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def _dec(cls, v):
        return to_decimal(v)

    @model_validator(mode="after")
    def _check_values(self):
        if self.amount <= ZERO:
            raise ValueError("Payable amount must be greater than zero.")
        if self.due_date is not None and self.due_date < self.bill_date:
            raise ValueError("Due date cannot be earlier than bill date.")
        return self


class PayableUpdate(BaseModel):
    description: str | None = None
    amount: Decimal | None = None
    bill_date: date | None = None
    due_date: date | None = None
    expected_payment_date: date | None = None
    supplier_id: str | None = None
    category_id: str | None = None
    notes: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def _dec(cls, v):
        if v is None:
            return None
        return to_decimal(v)
