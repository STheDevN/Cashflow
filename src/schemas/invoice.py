"""Invoice and payment schemas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.utils.money import ZERO, to_decimal


class InvoiceCreate(BaseModel):
    customer_id: str = Field(..., min_length=1)
    invoice_number: str = Field(..., min_length=1, max_length=80)
    issue_date: date
    due_date: date
    expected_collection_date: date | None = None
    description: str | None = None
    subtotal: Decimal = Field(...)
    tax_amount: Decimal = Field(default=ZERO)
    status: str = Field(default="issued")  # draft | issued
    notes: str | None = None

    @field_validator("subtotal", "tax_amount", mode="before")
    @classmethod
    def _dec(cls, v):
        return to_decimal(v)

    @field_validator("status")
    @classmethod
    def _valid_status(cls, v: str) -> str:
        low = (v or "issued").strip().lower()
        if low not in {"draft", "issued"}:
            raise ValueError("Initial invoice status must be 'draft' or 'issued'.")
        return low

    @model_validator(mode="after")
    def _check_dates_and_amounts(self):
        if self.due_date < self.issue_date:
            raise ValueError("Due date cannot be earlier than issue date.")
        if self.subtotal <= ZERO:
            raise ValueError("Invoice subtotal must be greater than zero.")
        if self.tax_amount < ZERO:
            raise ValueError("Tax amount cannot be negative.")
        return self


class InvoiceUpdate(BaseModel):
    customer_id: str | None = None
    invoice_number: str | None = None
    issue_date: date | None = None
    due_date: date | None = None
    expected_collection_date: date | None = None
    description: str | None = None
    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    status: str | None = None
    notes: str | None = None

    @field_validator("subtotal", "tax_amount", mode="before")
    @classmethod
    def _dec(cls, v):
        if v is None:
            return None
        return to_decimal(v)


class PaymentCreate(BaseModel):
    amount: Decimal = Field(...)
    payment_date: date
    payment_method: str | None = Field(default="Bank Transfer", max_length=50)
    reference: str | None = Field(default=None, max_length=120)
    notes: str | None = None

    @field_validator("amount", mode="before")
    @classmethod
    def _dec(cls, v):
        return to_decimal(v)

    @model_validator(mode="after")
    def _check_positive(self):
        if self.amount <= ZERO:
            raise ValueError("Payment amount must be greater than zero.")
        return self
