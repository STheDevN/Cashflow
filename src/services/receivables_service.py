"""Receivables aggregation and aging service (PRD Section 8.6 & 9.2-9.3)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.repositories import BusinessRepository, assert_workspace_access
from src.services.invoice_service import InvoiceService, InvoiceView
from src.utils.dates import aging_bucket, today_in_timezone
from src.utils.money import ZERO, to_decimal

AGING_BUCKETS = ["Current", "1–30 days", "31–60 days", "61–90 days", "90+ days"]


class ReceivablesService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.invoices = InvoiceService(db)
        self.businesses = BusinessRepository(db)

    def _as_of(self, business_id: str, as_of: date | None = None) -> date:
        if as_of is not None:
            return as_of
        biz = self.businesses.get_by_id(business_id)
        return today_in_timezone(biz.timezone if biz else "Asia/Kolkata")

    def get_summary(
        self,
        user_id: str,
        business_id: str,
        *,
        customer_id: str | None = None,
        due_before: date | None = None,
        as_of: date | None = None,
    ) -> dict:
        assert_workspace_access(self.db, user_id, business_id)
        ref_date = self._as_of(business_id, as_of)
        all_views = self.invoices.list_invoice_views(
            user_id,
            business_id,
            customer_id=customer_id,
            as_of=ref_date,
        )

        # Active receivables exclude draft and cancelled invoices (PRD 9.2).
        active: list[InvoiceView] = [
            v for v in all_views
            if v.lifecycle_status == "issued" and v.outstanding_balance > ZERO
        ]
        if due_before is not None:
            active = [v for v in active if v.due_date <= due_before]

        total_receivables = to_decimal(sum((v.outstanding_balance for v in active), ZERO))
        overdue_items = [v for v in active if v.is_overdue]
        overdue_receivables = to_decimal(sum((v.outstanding_balance for v in overdue_items), ZERO))
        total_paid = to_decimal(
            sum((v.amount_paid for v in all_views if v.lifecycle_status != "cancelled"), ZERO)
        )
        total_unapplied_credit = to_decimal(
            sum((v.unapplied_credit for v in all_views if v.lifecycle_status != "cancelled"), ZERO)
        )

        buckets: dict[str, Decimal] = {name: ZERO for name in AGING_BUCKETS}
        bucket_counts: dict[str, int] = {name: 0 for name in AGING_BUCKETS}
        for inv in active:
            b = aging_bucket(inv.due_date, ref_date)
            buckets[b] = to_decimal(buckets[b] + inv.outstanding_balance)
            bucket_counts[b] += 1

        by_customer: dict[str, dict] = {}
        for inv in active:
            entry = by_customer.setdefault(
                inv.customer_id,
                {
                    "customer_id": inv.customer_id,
                    "customer_name": inv.customer_name,
                    "outstanding": ZERO,
                    "overdue": ZERO,
                    "invoice_count": 0,
                },
            )
            entry["outstanding"] = to_decimal(entry["outstanding"] + inv.outstanding_balance)
            if inv.is_overdue:
                entry["overdue"] = to_decimal(entry["overdue"] + inv.outstanding_balance)
            entry["invoice_count"] += 1

        top_customers = sorted(by_customer.values(), key=lambda x: x["outstanding"], reverse=True)

        return {
            "as_of": ref_date,
            "total_receivables": total_receivables,
            "overdue_receivables": overdue_receivables,
            "overdue_count": len(overdue_items),
            "active_count": len(active),
            "total_paid": total_paid,
            "total_unapplied_credit": total_unapplied_credit,
            "aging_buckets": buckets,
            "aging_counts": bucket_counts,
            "top_customers": top_customers,
            "active_items": active,
            "overdue_items": overdue_items,
        }
