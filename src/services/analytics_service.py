"""Customer and supplier financial intelligence analytics (CashFlow IQ 2.0)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.repositories import (
    BusinessRepository,
    CustomerRepository,
    InvoiceRepository,
    PayableRepository,
    SupplierRepository,
    assert_workspace_access,
)
from src.services.invoice_service import build_invoice_view, compute_invoice_amounts
from src.services.payables_service import build_payable_view
from src.utils.dates import today_in_timezone
from src.utils.money import ZERO, percent_of, to_decimal


@dataclass
class CustomerAnalytics:
    customer_id: str
    customer_name: str
    total_invoiced: Decimal
    total_collected: Decimal
    outstanding: Decimal
    overdue: Decimal
    invoice_count: int
    overdue_invoice_count: int
    paid_invoice_count: int
    late_invoice_count: int
    avg_days_to_pay: float | None
    avg_days_past_due: float | None
    repeat_late_pattern: bool  # Strictly True only when late_invoice_count >= 2
    share_of_receivables_pct: Decimal


@dataclass
class SupplierAnalytics:
    supplier_id: str
    supplier_name: str
    total_billed: Decimal
    total_paid: Decimal
    outstanding: Decimal
    overdue: Decimal
    bill_count: int
    recent_30d_spend: Decimal
    prior_30d_spend: Decimal
    spend_change_pct: Decimal | None
    share_of_spend_pct: Decimal


class AnalyticsService:
    """Computes transparent payment-behaviour and spending analytics from real records."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.businesses = BusinessRepository(db)
        self.customers = CustomerRepository(db)
        self.suppliers = SupplierRepository(db)
        self.invoices = InvoiceRepository(db)
        self.payables = PayableRepository(db)

    def _as_of(self, business_id: str, as_of: date | None = None) -> date:
        if as_of is not None:
            return as_of
        biz = self.businesses.get_by_id(business_id)
        return today_in_timezone(biz.timezone if biz else "Asia/Kolkata")

    def get_customer_analytics(
        self,
        user_id: str,
        business_id: str,
        *,
        include_archived: bool = True,
        as_of: date | None = None,
    ) -> list[CustomerAnalytics]:
        assert_workspace_access(self.db, user_id, business_id)
        ref_date = self._as_of(business_id, as_of)
        customers = self.customers.list(business_id, include_archived=include_archived)
        all_invs = self.invoices.list(business_id)

        by_cust: dict[str, list] = {}
        total_open_rec = ZERO
        for inv in all_invs:
            if (inv.status or "").lower() != "issued":
                continue
            by_cust.setdefault(inv.customer_id, []).append(inv)
            _, out, _ = compute_invoice_amounts(inv)
            total_open_rec = to_decimal(total_open_rec + out)

        results: list[CustomerAnalytics] = []
        for cust in customers:
            invs = by_cust.get(cust.id, [])
            total_invoiced = ZERO
            total_collected = ZERO
            outstanding = ZERO
            overdue = ZERO
            overdue_count = 0
            paid_count = 0
            late_count = 0
            days_to_pay_samples: list[int] = []
            delay_samples: list[int] = []

            for inv in invs:
                view = build_invoice_view(inv, ref_date)
                total_invoiced = to_decimal(total_invoiced + view.total_amount)
                total_collected = to_decimal(total_collected + view.amount_paid)
                outstanding = to_decimal(outstanding + view.outstanding_balance)
                if view.is_overdue:
                    overdue = to_decimal(overdue + view.outstanding_balance)
                    overdue_count += 1
                    late_count += 1
                    delay_samples.append(view.overdue_days)

                valid_payments = [p for p in (inv.payments or []) if not p.is_reversed]
                if view.payment_status == "paid" and valid_payments:
                    paid_count += 1
                    settled_date = max(p.payment_date for p in valid_payments)
                    dtp = max(0, (settled_date - inv.issue_date).days)
                    days_to_pay_samples.append(dtp)
                    past_due = (settled_date - inv.due_date).days
                    delay_samples.append(past_due)
                    if past_due > 0:
                        late_count += 1

            avg_dtp = round(sum(days_to_pay_samples) / len(days_to_pay_samples), 1) if days_to_pay_samples else None
            avg_delay = round(sum(delay_samples) / len(delay_samples), 1) if delay_samples else None

            results.append(
                CustomerAnalytics(
                    customer_id=cust.id,
                    customer_name=cust.name,
                    total_invoiced=total_invoiced,
                    total_collected=total_collected,
                    outstanding=outstanding,
                    overdue=overdue,
                    invoice_count=len(invs),
                    overdue_invoice_count=overdue_count,
                    paid_invoice_count=paid_count,
                    late_invoice_count=late_count,
                    avg_days_to_pay=avg_dtp,
                    avg_days_past_due=avg_delay,
                    # Strictly avoid labeling a customer on a single late invoice.
                    repeat_late_pattern=late_count >= 2,
                    share_of_receivables_pct=percent_of(outstanding, total_open_rec),
                )
            )

        results.sort(key=lambda r: (r.outstanding, r.total_invoiced), reverse=True)
        return results

    def get_customer_delay_map(
        self,
        user_id: str,
        business_id: str,
        *,
        min_paid_invoices: int = 2,
        as_of: date | None = None,
    ) -> dict[str, int]:
        """Return {customer_id: average_positive_delay_days} for customers with sufficient history."""
        analytics = self.get_customer_analytics(user_id, business_id, include_archived=True, as_of=as_of)
        delay_map: dict[str, int] = {}
        for row in analytics:
            if row.paid_invoice_count >= min_paid_invoices and row.avg_days_past_due is not None and row.avg_days_past_due > 0:
                delay_map[row.customer_id] = int(round(row.avg_days_past_due))
        return delay_map

    def get_supplier_analytics(
        self,
        user_id: str,
        business_id: str,
        *,
        include_archived: bool = True,
        as_of: date | None = None,
    ) -> list[SupplierAnalytics]:
        assert_workspace_access(self.db, user_id, business_id)
        ref_date = self._as_of(business_id, as_of)
        recent_start = ref_date - timedelta(days=29)
        prior_end = recent_start - timedelta(days=1)
        prior_start = prior_end - timedelta(days=29)

        suppliers = self.suppliers.list(business_id, include_archived=include_archived)
        all_pays = [
            build_payable_view(p, ref_date)
            for p in self.payables.list(business_id)
            if (p.status or "").lower() != "cancelled"
        ]
        total_all_spend = to_decimal(sum((p.amount for p in all_pays), ZERO))

        by_sup: dict[str, list] = {}
        for pv in all_pays:
            if pv.supplier_id:
                by_sup.setdefault(pv.supplier_id, []).append(pv)

        results: list[SupplierAnalytics] = []
        for sup in suppliers:
            items = by_sup.get(sup.id, [])
            total_billed = to_decimal(sum((p.amount for p in items), ZERO))
            total_paid = to_decimal(sum((p.amount_paid for p in items), ZERO))
            outstanding = to_decimal(sum((p.outstanding_balance for p in items), ZERO))
            overdue = to_decimal(sum((p.outstanding_balance for p in items if p.is_overdue), ZERO))
            recent = to_decimal(sum((p.amount for p in items if recent_start <= p.bill_date <= ref_date), ZERO))
            prior = to_decimal(sum((p.amount for p in items if prior_start <= p.bill_date <= prior_end), ZERO))
            change_pct = None
            if prior > ZERO:
                change_pct = (((recent - prior) / prior) * Decimal("100")).quantize(Decimal("0.1"))

            results.append(
                SupplierAnalytics(
                    supplier_id=sup.id,
                    supplier_name=sup.name,
                    total_billed=total_billed,
                    total_paid=total_paid,
                    outstanding=outstanding,
                    overdue=overdue,
                    bill_count=len(items),
                    recent_30d_spend=recent,
                    prior_30d_spend=prior,
                    spend_change_pct=change_pct,
                    share_of_spend_pct=percent_of(total_billed, total_all_spend),
                )
            )

        results.sort(key=lambda r: (r.total_billed, r.outstanding), reverse=True)
        return results

    def get_period_comparison(
        self,
        user_id: str,
        business_id: str,
        *,
        days: int = 30,
        as_of: date | None = None,
    ) -> dict:
        """Compare recent `days` vs prior `days` across cash inflows, outflows, invoiced, and expenses."""
        from src.services.cashflow_service import CashFlowService

        assert_workspace_access(self.db, user_id, business_id)
        ref_date = self._as_of(business_id, as_of)
        cur_start = ref_date - timedelta(days=days - 1)
        prev_end = cur_start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=days - 1)

        cf = CashFlowService(self.db)
        cur_cf = cf.get_period_summary(user_id, business_id, cur_start, ref_date)
        prev_cf = cf.get_period_summary(user_id, business_id, prev_start, prev_end)

        invs = [
            build_invoice_view(i, ref_date)
            for i in self.invoices.list(business_id)
            if (i.status or "").lower() == "issued"
        ]
        pays = [
            build_payable_view(p, ref_date)
            for p in self.payables.list(business_id)
            if (p.status or "").lower() != "cancelled"
        ]

        cur_invoiced = to_decimal(sum((i.total_amount for i in invs if cur_start <= i.issue_date <= ref_date), ZERO))
        prev_invoiced = to_decimal(sum((i.total_amount for i in invs if prev_start <= i.issue_date <= prev_end), ZERO))

        cur_cat: dict[str, Decimal] = {}
        prev_cat: dict[str, Decimal] = {}
        for p in pays:
            if cur_start <= p.bill_date <= ref_date:
                cur_cat[p.category_name] = to_decimal(cur_cat.get(p.category_name, ZERO) + p.amount)
            elif prev_start <= p.bill_date <= prev_end:
                prev_cat[p.category_name] = to_decimal(prev_cat.get(p.category_name, ZERO) + p.amount)

        category_spikes = []
        for cat, cur_amt in cur_cat.items():
            prev_amt = prev_cat.get(cat, ZERO)
            if prev_amt > ZERO and cur_amt > prev_amt:
                pct = (((cur_amt - prev_amt) / prev_amt) * Decimal("100")).quantize(Decimal("0.1"))
                if pct >= Decimal("20.0"):
                    category_spikes.append(
                        {
                            "category": cat,
                            "current": cur_amt,
                            "previous": prev_amt,
                            "increase_pct": pct,
                            "delta": to_decimal(cur_amt - prev_amt),
                        }
                    )
        category_spikes.sort(key=lambda x: x["delta"], reverse=True)

        return {
            "days": days,
            "current_range": (cur_start, ref_date),
            "previous_range": (prev_start, prev_end),
            "current_inflows": cur_cf["inflows"],
            "previous_inflows": prev_cf["inflows"],
            "current_outflows": cur_cf["outflows"],
            "previous_outflows": prev_cf["outflows"],
            "current_net": cur_cf["net_movement"],
            "previous_net": prev_cf["net_movement"],
            "current_invoiced": cur_invoiced,
            "previous_invoiced": prev_invoiced,
            "category_spikes": category_spikes,
        }
