"""Cash-flow and forecast schemas."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.utils.money import ZERO, to_decimal


class CashTransactionCreate(BaseModel):
    transaction_type: str = Field(...)  # inflow | outflow | adjustment
    amount: Decimal = Field(...)
    transaction_date: date
    description: str = Field(..., min_length=1, max_length=300)
    category_id: str | None = None
    source_type: str = Field(default="manual")  # manual | planned

    @field_validator("amount", mode="before")
    @classmethod
    def _dec(cls, v):
        return to_decimal(v)

    @field_validator("transaction_type")
    @classmethod
    def _type(cls, v: str) -> str:
        low = (v or "").strip().lower()
        if low not in {"inflow", "outflow", "adjustment"}:
            raise ValueError("transaction_type must be 'inflow', 'outflow', or 'adjustment'.")
        return low

    @model_validator(mode="after")
    def _check_amount(self):
        if self.transaction_type in {"inflow", "outflow"} and self.amount <= ZERO:
            raise ValueError("Inflow and outflow amounts must be greater than zero.")
        if self.transaction_type == "adjustment" and self.amount == ZERO:
            raise ValueError("Adjustment amount cannot be zero.")
        return self


@dataclass
class ForecastAssumptionItem:
    entity_type: str  # invoice | payable | planned_cash
    entity_id: str
    reference: str
    counterparty: str
    direction: str  # inflow | outflow
    amount: Decimal
    scheduled_date: date | None
    date_basis: str  # expected_date | due_date | excluded_overdue | excluded_no_date
    included: bool
    note: str


@dataclass
class ForecastPoint:
    period_label: str
    period_date: date
    opening_cash: Decimal
    expected_inflows: Decimal
    expected_outflows: Decimal
    net_movement: Decimal
    closing_cash: Decimal
    below_threshold: bool


@dataclass
class ForecastSummary:
    horizon_days: int
    as_of: date
    end_date: date
    granularity: str
    opening_cash: Decimal
    total_expected_inflows: Decimal
    total_expected_outflows: Decimal
    net_movement: Decimal
    projected_closing_cash: Decimal
    lowest_projected_cash: Decimal
    lowest_projected_date: date
    minimum_cash_threshold: Decimal
    threshold_breach_dates: list[date] = field(default_factory=list)
    points: list[ForecastPoint] = field(default_factory=list)
    assumptions: list[ForecastAssumptionItem] = field(default_factory=list)
    excluded_overdue_receivables: Decimal = ZERO
    excluded_unscheduled_payables: Decimal = ZERO
