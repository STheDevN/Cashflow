"""Deterministic, explainable 30/60/90-day cash-flow forecast engine (PRD Section 8.8)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.repositories import (
    BusinessRepository,
    CashTransactionRepository,
    InvoiceRepository,
    PayableRepository,
    assert_workspace_access,
)
from src.schemas.cashflow import ForecastAssumptionItem, ForecastPoint, ForecastSummary
from src.services.cashflow_service import CashFlowService
from src.services.invoice_service import compute_invoice_amounts
from src.services.payables_service import compute_payable_amounts
from src.utils.dates import today_in_timezone
from src.utils.money import ZERO, to_decimal


class ForecastService:
    """Produces transparent, traceable cash-flow projections without black-box guesses."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.businesses = BusinessRepository(db)
        self.invoices = InvoiceRepository(db)
        self.payables = PayableRepository(db)
        self.cash_repo = CashTransactionRepository(db)
        self.cashflow = CashFlowService(db)

    def generate_forecast(
        self,
        user_id: str,
        business_id: str,
        *,
        horizon_days: int = 30,
        granularity: str = "day",  # day | week | month
        as_of: date | None = None,
    ) -> ForecastSummary:
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")

        ref_date = as_of or today_in_timezone(biz.timezone)
        end_date = ref_date + timedelta(days=horizon_days)
        threshold = to_decimal(biz.minimum_cash_threshold)
        opening_cash = self.cashflow.get_cash_balance(user_id, business_id, as_of=ref_date)["current_cash"]

        assumptions: list[ForecastAssumptionItem] = []
        daily_inflows: dict[date, Decimal] = defaultdict(lambda: ZERO)
        daily_outflows: dict[date, Decimal] = defaultdict(lambda: ZERO)
        excluded_overdue = ZERO
        excluded_unscheduled = ZERO

        # 1. Eligible active invoices (exclude draft and cancelled).
        # Rules (PRD Section 8.8):
        # - Use expected_collection_date if provided; otherwise due_date.
        # - Do NOT silently assume overdue invoices will be collected immediately.
        for inv in self.invoices.list(business_id):
            if (inv.status or "").lower() != "issued":
                continue
            _, outstanding, _ = compute_invoice_amounts(inv)
            if outstanding <= ZERO:
                continue

            customer_name = inv.customer.name if inv.customer else "Customer"
            if inv.expected_collection_date is not None:
                sched_date = inv.expected_collection_date
                basis = "expected_date"
            else:
                sched_date = inv.due_date
                basis = "due_date"

            if sched_date < ref_date:
                # Overdue without a revised future expected date: disclose, do NOT assume immediate cash.
                excluded_overdue = to_decimal(excluded_overdue + outstanding)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="invoice",
                        entity_id=inv.id,
                        reference=inv.invoice_number,
                        counterparty=customer_name,
                        direction="inflow",
                        amount=outstanding,
                        scheduled_date=sched_date,
                        date_basis="excluded_overdue",
                        included=False,
                        note="Past due with no future expected collection date; excluded from automatic timeline.",
                    )
                )
            elif sched_date <= end_date:
                daily_inflows[sched_date] = to_decimal(daily_inflows[sched_date] + outstanding)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="invoice",
                        entity_id=inv.id,
                        reference=inv.invoice_number,
                        counterparty=customer_name,
                        direction="inflow",
                        amount=outstanding,
                        scheduled_date=sched_date,
                        date_basis=basis,
                        included=True,
                        note="User-set expected collection date." if basis == "expected_date" else "Invoice due date.",
                    )
                )

        # 2. Eligible unpaid payables (exclude cancelled).
        # Rules (PRD Section 8.8):
        # - Use expected_payment_date if provided; otherwise due_date.
        # - If no due date and no expected date, exclude and disclose explicitly.
        for pay in self.payables.list(business_id):
            if (pay.status or "").lower() == "cancelled":
                continue
            _, outstanding = compute_payable_amounts(pay)
            if outstanding <= ZERO:
                continue

            supplier_name = pay.supplier.name if pay.supplier else (pay.category.name if pay.category else "Expense")
            if pay.expected_payment_date is not None:
                sched_date = pay.expected_payment_date
                basis = "expected_date"
            elif pay.due_date is not None:
                sched_date = pay.due_date
                basis = "due_date"
            else:
                excluded_unscheduled = to_decimal(excluded_unscheduled + outstanding)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="payable",
                        entity_id=pay.id,
                        reference=pay.description,
                        counterparty=supplier_name,
                        direction="outflow",
                        amount=outstanding,
                        scheduled_date=None,
                        date_basis="excluded_no_date",
                        included=False,
                        note="No due date or expected payment date; excluded until scheduled.",
                    )
                )
                continue

            if sched_date < ref_date:
                # Overdue payables are surfaced as immediate review items, not silently dropped.
                excluded_unscheduled = to_decimal(excluded_unscheduled + outstanding)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="payable",
                        entity_id=pay.id,
                        reference=pay.description,
                        counterparty=supplier_name,
                        direction="outflow",
                        amount=outstanding,
                        scheduled_date=sched_date,
                        date_basis="excluded_overdue",
                        included=False,
                        note="Past due payable with no future expected payment date; review immediately.",
                    )
                )
            elif sched_date <= end_date:
                daily_outflows[sched_date] = to_decimal(daily_outflows[sched_date] + outstanding)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="payable",
                        entity_id=pay.id,
                        reference=pay.description,
                        counterparty=supplier_name,
                        direction="outflow",
                        amount=outstanding,
                        scheduled_date=sched_date,
                        date_basis=basis,
                        included=True,
                        note="User-set expected payment date." if basis == "expected_date" else "Payable due date.",
                    )
                )

        # 3. User-entered one-off planned cash inflows/outflows (source_type='planned').
        for planned in self.cash_repo.list_planned(business_id):
            d = planned.transaction_date
            amt = to_decimal(planned.amount)
            if planned.transaction_type == "inflow":
                direction = "inflow"
            elif planned.transaction_type == "outflow":
                direction = "outflow"
            else:
                continue

            if d < ref_date:
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="planned_cash",
                        entity_id=planned.id,
                        reference=planned.description,
                        counterparty="Planned Entry",
                        direction=direction,
                        amount=amt,
                        scheduled_date=d,
                        date_basis="excluded_past_planned",
                        included=False,
                        note="Planned entry date has passed; remove it or record it as an actual transaction.",
                    )
                )
            elif d <= end_date:
                if direction == "inflow":
                    daily_inflows[d] = to_decimal(daily_inflows[d] + amt)
                else:
                    daily_outflows[d] = to_decimal(daily_outflows[d] + amt)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="planned_cash",
                        entity_id=planned.id,
                        reference=planned.description,
                        counterparty="Planned Entry",
                        direction=direction,
                        amount=amt,
                        scheduled_date=d,
                        date_basis="expected_date",
                        included=True,
                        note="One-off planned cash-flow item.",
                    )
                )

        # Build daily running ledger first so lowest balance & threshold dates are exact.
        running = opening_cash
        lowest_cash = opening_cash
        lowest_date = ref_date
        breach_dates: list[date] = []
        daily_rows: list[ForecastPoint] = []

        cursor = ref_date
        while cursor <= end_date:
            infl = to_decimal(daily_inflows.get(cursor, ZERO))
            outfl = to_decimal(daily_outflows.get(cursor, ZERO))
            net = to_decimal(infl - outfl)
            day_open = running
            running = to_decimal(day_open + net)
            below = threshold > ZERO and running < threshold
            if below:
                breach_dates.append(cursor)
            if running < lowest_cash:
                lowest_cash = running
                lowest_date = cursor
            daily_rows.append(
                ForecastPoint(
                    period_label=cursor.strftime("%d %b"),
                    period_date=cursor,
                    opening_cash=day_open,
                    expected_inflows=infl,
                    expected_outflows=outfl,
                    net_movement=net,
                    closing_cash=running,
                    below_threshold=below,
                )
            )
            cursor += timedelta(days=1)

        # Aggregate display points according to granularity while guaranteeing reconciliation.
        if granularity == "week":
            points = self._aggregate_points(daily_rows, "week", threshold)
        elif granularity == "month":
            points = self._aggregate_points(daily_rows, "month", threshold)
        else:
            points = daily_rows

        total_in = to_decimal(sum((p.expected_inflows for p in daily_rows), ZERO))
        total_out = to_decimal(sum((p.expected_outflows for p in daily_rows), ZERO))
        net_total = to_decimal(total_in - total_out)

        assumptions.sort(key=lambda a: (not a.included, a.scheduled_date or date.max))

        return ForecastSummary(
            horizon_days=horizon_days,
            as_of=ref_date,
            end_date=end_date,
            granularity=granularity,
            opening_cash=opening_cash,
            total_expected_inflows=total_in,
            total_expected_outflows=total_out,
            net_movement=net_total,
            projected_closing_cash=running,
            lowest_projected_cash=lowest_cash,
            lowest_projected_date=lowest_date,
            minimum_cash_threshold=threshold,
            threshold_breach_dates=breach_dates,
            points=points,
            assumptions=assumptions,
            excluded_overdue_receivables=excluded_overdue,
            excluded_unscheduled_payables=excluded_unscheduled,
        )

    def simulate_what_if(
        self,
        user_id: str,
        business_id: str,
        *,
        horizon_days: int = 30,
        granularity: str = "week",
        collection_delay_days: int = 0,
        extra_expense_amount: Decimal = ZERO,
        extra_expense_day: int = 10,
        collection_rate_pct: int = 100,
        customer_delay_overrides: dict[str, int] | None = None,
        as_of: date | None = None,
    ) -> ForecastSummary:
        """Read-only what-if simulation without modifying any database records."""
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")

        ref_date = as_of or today_in_timezone(biz.timezone)
        end_date = ref_date + timedelta(days=horizon_days)
        threshold = to_decimal(biz.minimum_cash_threshold)
        opening_cash = self.cashflow.get_cash_balance(user_id, business_id, as_of=ref_date)["current_cash"]
        rate = Decimal(str(max(0, min(100, collection_rate_pct)))) / Decimal("100")

        daily_inflows: dict[date, Decimal] = defaultdict(lambda: ZERO)
        daily_outflows: dict[date, Decimal] = defaultdict(lambda: ZERO)
        assumptions: list[ForecastAssumptionItem] = []

        # Eligible invoices shifted by customer-specific delay or global delay slider
        for inv in self.invoices.list(business_id):
            if (inv.status or "").lower() != "issued":
                continue
            _, outstanding, _ = compute_invoice_amounts(inv)
            if outstanding <= ZERO:
                continue
            base_dt = inv.expected_collection_date or inv.due_date
            if base_dt < ref_date:
                continue
            delay = (
                customer_delay_overrides.get(inv.customer_id, collection_delay_days)
                if customer_delay_overrides is not None
                else collection_delay_days
            )
            shifted_dt = base_dt + timedelta(days=max(0, delay))
            adjusted_amt = to_decimal(outstanding * rate)
            if ref_date <= shifted_dt <= end_date and adjusted_amt > ZERO:
                daily_inflows[shifted_dt] = to_decimal(daily_inflows[shifted_dt] + adjusted_amt)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="invoice",
                        entity_id=inv.id,
                        reference=inv.invoice_number,
                        counterparty=inv.customer.name if inv.customer else "Customer",
                        direction="inflow",
                        amount=adjusted_amt,
                        scheduled_date=shifted_dt,
                        date_basis="scenario_adjusted" if (delay or collection_rate_pct != 100) else "due_date",
                        included=True,
                        note=f"Shifted +{delay}d, {collection_rate_pct}% collection assumption.",
                    )
                )

        # Payables remain payable on schedule
        for pay in self.payables.list(business_id):
            if (pay.status or "").lower() == "cancelled":
                continue
            _, outstanding = compute_payable_amounts(pay)
            if outstanding <= ZERO:
                continue
            sched_dt = pay.expected_payment_date or pay.due_date
            if sched_dt is None or sched_dt < ref_date:
                continue
            if sched_dt <= end_date:
                daily_outflows[sched_dt] = to_decimal(daily_outflows[sched_dt] + outstanding)
                assumptions.append(
                    ForecastAssumptionItem(
                        entity_type="payable",
                        entity_id=pay.id,
                        reference=pay.description,
                        counterparty=pay.supplier.name if pay.supplier else "Expense",
                        direction="outflow",
                        amount=outstanding,
                        scheduled_date=sched_dt,
                        date_basis="due_date",
                        included=True,
                        note="Scheduled obligation (remains payable on time).",
                    )
                )

        # One-off planned cash entries
        for planned in self.cash_repo.list_planned(business_id):
            d = planned.transaction_date
            if ref_date <= d <= end_date:
                amt = to_decimal(planned.amount)
                if planned.transaction_type == "inflow":
                    daily_inflows[d] = to_decimal(daily_inflows[d] + amt)
                elif planned.transaction_type == "outflow":
                    daily_outflows[d] = to_decimal(daily_outflows[d] + amt)

        # Optional simulated unexpected expense
        extra = to_decimal(extra_expense_amount)
        if extra > ZERO:
            exp_dt = ref_date + timedelta(days=max(0, min(horizon_days, extra_expense_day)))
            daily_outflows[exp_dt] = to_decimal(daily_outflows[exp_dt] + extra)
            assumptions.append(
                ForecastAssumptionItem(
                    entity_type="planned_cash",
                    entity_id="what_if_extra",
                    reference="Simulated unexpected expense",
                    counterparty="What-If",
                    direction="outflow",
                    amount=extra,
                    scheduled_date=exp_dt,
                    date_basis="scenario_adjusted",
                    included=True,
                    note="Hypothetical expense (not saved to database).",
                )
            )

        running = opening_cash
        lowest_cash = opening_cash
        lowest_date = ref_date
        breach_dates: list[date] = []
        daily_rows: list[ForecastPoint] = []

        cursor = ref_date
        while cursor <= end_date:
            infl = to_decimal(daily_inflows.get(cursor, ZERO))
            outfl = to_decimal(daily_outflows.get(cursor, ZERO))
            net = to_decimal(infl - outfl)
            day_open = running
            running = to_decimal(day_open + net)
            below = threshold > ZERO and running < threshold
            if below:
                breach_dates.append(cursor)
            if running < lowest_cash:
                lowest_cash = running
                lowest_date = cursor
            daily_rows.append(
                ForecastPoint(
                    period_label=cursor.strftime("%d %b"),
                    period_date=cursor,
                    opening_cash=day_open,
                    expected_inflows=infl,
                    expected_outflows=outfl,
                    net_movement=net,
                    closing_cash=running,
                    below_threshold=below,
                )
            )
            cursor += timedelta(days=1)

        if granularity == "week":
            points = self._aggregate_points(daily_rows, "week", threshold)
        elif granularity == "month":
            points = self._aggregate_points(daily_rows, "month", threshold)
        else:
            points = daily_rows

        total_in = to_decimal(sum((p.expected_inflows for p in daily_rows), ZERO))
        total_out = to_decimal(sum((p.expected_outflows for p in daily_rows), ZERO))
        return ForecastSummary(
            horizon_days=horizon_days,
            as_of=ref_date,
            end_date=end_date,
            granularity=granularity,
            opening_cash=opening_cash,
            total_expected_inflows=total_in,
            total_expected_outflows=total_out,
            net_movement=to_decimal(total_in - total_out),
            projected_closing_cash=running,
            lowest_projected_cash=lowest_cash,
            lowest_projected_date=lowest_date,
            minimum_cash_threshold=threshold,
            threshold_breach_dates=breach_dates,
            points=points,
            assumptions=assumptions,
        )

    def generate_scenarios(
        self,
        user_id: str,
        business_id: str,
        *,
        horizon_days: int = 30,
        granularity: str = "week",
        conservative_delay_days: int = 15,
        as_of: date | None = None,
    ) -> dict[str, ForecastSummary]:
        """Generate Optimistic, Base Case (history-adjusted), and Conservative scenarios."""
        from src.services.analytics_service import AnalyticsService

        ref_date = as_of or today_in_timezone(
            self.businesses.get_by_id(business_id).timezone if self.businesses.get_by_id(business_id) else "Asia/Kolkata"
        )
        delay_map = AnalyticsService(self.db).get_customer_delay_map(
            user_id, business_id, min_paid_invoices=2, as_of=ref_date
        )

        optimistic = self.generate_forecast(
            user_id, business_id, horizon_days=horizon_days, granularity=granularity, as_of=ref_date
        )
        base_case = self.simulate_what_if(
            user_id,
            business_id,
            horizon_days=horizon_days,
            granularity=granularity,
            collection_delay_days=0,
            collection_rate_pct=100,
            customer_delay_overrides=delay_map,
            as_of=ref_date,
        )
        conservative = self.simulate_what_if(
            user_id,
            business_id,
            horizon_days=horizon_days,
            granularity=granularity,
            collection_delay_days=conservative_delay_days,
            collection_rate_pct=85,
            as_of=ref_date,
        )
        return {
            "optimistic": optimistic,
            "base": base_case,
            "conservative": conservative,
            "adjusted_customer_count": len(delay_map),
        }

    @staticmethod
    def _aggregate_points(
        daily_rows: list[ForecastPoint],
        granularity: str,
        threshold: Decimal,
    ) -> list[ForecastPoint]:
        grouped: dict[date, list[ForecastPoint]] = defaultdict(list)
        for row in daily_rows:
            if granularity == "week":
                key = row.period_date - timedelta(days=row.period_date.weekday())
            else:
                key = row.period_date.replace(day=1)
            grouped[key].append(row)

        points: list[ForecastPoint] = []
        for key in sorted(grouped.keys()):
            items = grouped[key]
            opening = items[0].opening_cash
            closing = items[-1].closing_cash
            infl = to_decimal(sum((i.expected_inflows for i in items), ZERO))
            outfl = to_decimal(sum((i.expected_outflows for i in items), ZERO))
            label = f"Wk {key.strftime('%d %b')}" if granularity == "week" else key.strftime("%b %Y")
            points.append(
                ForecastPoint(
                    period_label=label,
                    period_date=key,
                    opening_cash=opening,
                    expected_inflows=infl,
                    expected_outflows=outfl,
                    net_movement=to_decimal(infl - outfl),
                    closing_cash=closing,
                    below_threshold=any(i.below_threshold for i in items)
                    or (threshold > ZERO and closing < threshold),
                )
            )
        return points
