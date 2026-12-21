"""Payables and expenses service (PRD Section 8.7 & 9.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.models import Category, Payable
from src.database.repositories import (
    AuditLogRepository,
    BusinessRepository,
    CategoryRepository,
    PayableRepository,
    SupplierRepository,
    assert_workspace_access,
)
from src.schemas.payable import PayableCreate, PayableUpdate
from src.utils.dates import days_overdue, today_in_timezone
from src.utils.money import ZERO, to_decimal


@dataclass
class PayableView:
    id: str
    description: str
    supplier_id: str | None
    supplier_name: str
    category_id: str | None
    category_name: str
    amount: Decimal
    amount_paid: Decimal
    outstanding_balance: Decimal
    bill_date: date
    due_date: date | None
    expected_payment_date: date | None
    lifecycle_status: str
    payment_status: str  # unpaid | partially_paid | paid | cancelled
    is_overdue: bool
    overdue_days: int
    display_status: str
    notes: str | None


def compute_payable_amounts(payable: Payable) -> tuple[Decimal, Decimal]:
    """Return (amount_paid, outstanding_balance)."""
    total = to_decimal(payable.amount)
    paid = ZERO
    for payment in payable.payments or []:
        if not payment.is_reversed:
            paid += to_decimal(payment.amount)
    paid = to_decimal(paid)
    outstanding = max(ZERO, to_decimal(total - paid))
    return paid, outstanding


def build_payable_view(payable: Payable, as_of: date) -> PayableView:
    paid, outstanding = compute_payable_amounts(payable)
    lifecycle = (payable.status or "unpaid").lower()

    if lifecycle == "cancelled":
        payment_status, overdue, overdue_cnt, label = "cancelled", False, 0, "Cancelled"
    elif outstanding == ZERO:
        payment_status, overdue, overdue_cnt, label = "paid", False, 0, "Paid"
    else:
        overdue_cnt = days_overdue(payable.due_date, as_of)
        overdue = overdue_cnt > 0
        if paid > ZERO:
            payment_status = "partially_paid"
            label = "Partially paid · Overdue" if overdue else "Partially paid"
        else:
            payment_status = "unpaid"
            label = "Overdue" if overdue else "Unpaid"

    return PayableView(
        id=payable.id,
        description=payable.description,
        supplier_id=payable.supplier_id,
        supplier_name=payable.supplier.name if payable.supplier else "—",
        category_id=payable.category_id,
        category_name=payable.category.name if payable.category else "Uncategorized",
        amount=to_decimal(payable.amount),
        amount_paid=paid,
        outstanding_balance=outstanding,
        bill_date=payable.bill_date,
        due_date=payable.due_date,
        expected_payment_date=payable.expected_payment_date,
        lifecycle_status=lifecycle,
        payment_status=payment_status,
        is_overdue=overdue,
        overdue_days=overdue_cnt,
        display_status=label,
        notes=payable.notes,
    )


class PayablesService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = PayableRepository(db)
        self.suppliers = SupplierRepository(db)
        self.categories = CategoryRepository(db)
        self.businesses = BusinessRepository(db)
        self.audit = AuditLogRepository(db)

    def _as_of(self, business_id: str, as_of: date | None = None) -> date:
        if as_of is not None:
            return as_of
        biz = self.businesses.get_by_id(business_id)
        return today_in_timezone(biz.timezone if biz else "Asia/Kolkata")

    def list_categories(self, user_id: str, business_id: str, category_type: str = "expense") -> list[Category]:
        assert_workspace_access(self.db, user_id, business_id)
        return self.categories.list(business_id, category_type=category_type)

    def create_category(
        self,
        user_id: str,
        business_id: str,
        name: str,
        category_type: str = "expense",
    ) -> Category:
        assert_workspace_access(self.db, user_id, business_id)
        cleaned = (name or "").strip()
        if not cleaned:
            raise ValueError("Category name is required.")
        existing = self.categories.get_by_name(business_id, cleaned, category_type)
        if existing is not None:
            return existing
        return self.categories.create(business_id, name=cleaned, category_type=category_type, is_default=False)

    def create_payable(self, user_id: str, business_id: str, payload: PayableCreate) -> Payable:
        assert_workspace_access(self.db, user_id, business_id)
        if payload.supplier_id:
            if self.suppliers.get(business_id, payload.supplier_id) is None:
                raise ValueError("Selected supplier not found in this workspace.")
        if payload.category_id:
            if self.categories.get(business_id, payload.category_id) is None:
                raise ValueError("Selected category not found in this workspace.")

        payable = self.repo.create(
            business_id,
            supplier_id=payload.supplier_id or None,
            description=payload.description.strip(),
            category_id=payload.category_id or None,
            amount=to_decimal(payload.amount),
            bill_date=payload.bill_date,
            due_date=payload.due_date,
            expected_payment_date=payload.expected_payment_date,
            status="unpaid",
            notes=(payload.notes or "").strip() or None,
        )
        self.audit.log(
            business_id,
            user_id=user_id,
            action="create_payable",
            entity_type="payable",
            entity_id=payable.id,
            after={"description": payable.description, "amount": str(payable.amount)},
        )
        return payable

    def get_payable(self, user_id: str, business_id: str, payable_id: str) -> Payable:
        assert_workspace_access(self.db, user_id, business_id)
        payable = self.repo.get(business_id, payable_id)
        if payable is None:
            raise ValueError("Payable not found in this workspace.")
        return payable

    def list_payable_views(
        self,
        user_id: str,
        business_id: str,
        *,
        supplier_id: str | None = None,
        category_id: str | None = None,
        status_filter: str | None = None,
        search: str | None = None,
        as_of: date | None = None,
    ) -> list[PayableView]:
        assert_workspace_access(self.db, user_id, business_id)
        ref_date = self._as_of(business_id, as_of)
        payables = self.repo.list(business_id, supplier_id=supplier_id, category_id=category_id)
        views = [build_payable_view(p, ref_date) for p in payables]

        if search and search.strip():
            term = search.strip().lower()
            views = [
                v for v in views
                if term in v.description.lower()
                or term in v.supplier_name.lower()
                or term in v.category_name.lower()
            ]
        if status_filter and status_filter != "All":
            sf = status_filter.lower()
            if sf == "overdue":
                views = [v for v in views if v.is_overdue]
            elif sf == "active":
                views = [v for v in views if v.lifecycle_status != "cancelled" and v.outstanding_balance > ZERO]
            elif sf == "partially paid":
                views = [v for v in views if v.payment_status == "partially_paid"]
            else:
                views = [v for v in views if v.payment_status == sf]
        return views

    def update_payable(
        self,
        user_id: str,
        business_id: str,
        payable_id: str,
        payload: PayableUpdate,
    ) -> Payable:
        payable = self.get_payable(user_id, business_id, payable_id)
        if payable.status == "cancelled":
            raise ValueError("Cancelled payables cannot be edited.")

        before = {"description": payable.description, "amount": str(payable.amount), "due_date": str(payable.due_date)}
        data = payload.model_dump(exclude_unset=True)

        if "supplier_id" in data:
            if data["supplier_id"] and self.suppliers.get(business_id, data["supplier_id"]) is None:
                raise ValueError("Supplier not found in this workspace.")
            payable.supplier_id = data["supplier_id"] or None
        if "category_id" in data:
            if data["category_id"] and self.categories.get(business_id, data["category_id"]) is None:
                raise ValueError("Category not found in this workspace.")
            payable.category_id = data["category_id"] or None
        if "description" in data and data["description"] is not None:
            payable.description = data["description"].strip()
        if "amount" in data and data["amount"] is not None:
            new_amt = to_decimal(data["amount"])
            paid, _ = compute_payable_amounts(payable)
            if new_amt <= ZERO:
                raise ValueError("Payable amount must be greater than zero.")
            if new_amt < paid:
                raise ValueError(f"Amount cannot be less than already paid ({paid}).")
            payable.amount = new_amt
            payable.status = "paid" if new_amt == paid else "unpaid"
        if "bill_date" in data and data["bill_date"] is not None:
            payable.bill_date = data["bill_date"]
        if "due_date" in data:
            payable.due_date = data["due_date"]
        if payable.due_date is not None and payable.due_date < payable.bill_date:
            raise ValueError("Due date cannot be earlier than bill date.")
        if "expected_payment_date" in data:
            payable.expected_payment_date = data["expected_payment_date"]
        if "notes" in data:
            payable.notes = (data["notes"] or "").strip() or None

        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="update_payable",
            entity_type="payable",
            entity_id=payable.id,
            before=before,
            after={"description": payable.description, "amount": str(payable.amount), "due_date": str(payable.due_date)},
        )
        return payable

    def cancel_payable(self, user_id: str, business_id: str, payable_id: str) -> Payable:
        payable = self.get_payable(user_id, business_id, payable_id)
        if payable.status == "cancelled":
            return payable
        paid, _ = compute_payable_amounts(payable)
        if paid > ZERO:
            raise ValueError(
                "This payable has active payments recorded. Reverse the payments before cancelling."
            )
        payable.status = "cancelled"
        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="cancel_payable",
            entity_type="payable",
            entity_id=payable.id,
            after={"status": "cancelled"},
        )
        return payable

    def get_summary(
        self,
        user_id: str,
        business_id: str,
        *,
        window_days: int = 14,
        as_of: date | None = None,
    ) -> dict:
        ref_date = self._as_of(business_id, as_of)
        views = self.list_payable_views(user_id, business_id, as_of=ref_date)

        active = [v for v in views if v.lifecycle_status != "cancelled" and v.outstanding_balance > ZERO]
        total_outstanding = to_decimal(sum((v.outstanding_balance for v in active), ZERO))
        overdue = [v for v in active if v.is_overdue]
        total_overdue = to_decimal(sum((v.outstanding_balance for v in overdue), ZERO))
        upcoming = [
            v for v in active
            if not v.is_overdue and v.due_date is not None and (v.due_date - ref_date).days <= window_days
        ]
        total_upcoming = to_decimal(sum((v.outstanding_balance for v in upcoming), ZERO))
        total_paid = to_decimal(sum((v.amount_paid for v in views if v.lifecycle_status != "cancelled"), ZERO))

        by_category: dict[str, Decimal] = {}
        for v in views:
            if v.lifecycle_status == "cancelled":
                continue
            by_category[v.category_name] = to_decimal(by_category.get(v.category_name, ZERO) + v.amount)

        return {
            "as_of": ref_date,
            "total_outstanding": total_outstanding,
            "total_overdue": total_overdue,
            "overdue_count": len(overdue),
            "total_upcoming": total_upcoming,
            "upcoming_count": len(upcoming),
            "total_paid": total_paid,
            "active_items": active,
            "overdue_items": overdue,
            "upcoming_items": sorted(upcoming, key=lambda x: x.due_date or ref_date),
            "by_category": dict(sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)),
        }
