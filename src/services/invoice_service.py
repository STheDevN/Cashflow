"""Invoice management and centralized invoice calculation rules (PRD Section 8.5 & 9.1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.models import Invoice
from src.database.repositories import (
    AuditLogRepository,
    BusinessRepository,
    CustomerRepository,
    InvoiceRepository,
    assert_workspace_access,
)
from src.schemas.invoice import InvoiceCreate, InvoiceUpdate
from src.utils.dates import days_overdue, today_in_timezone
from src.utils.money import ZERO, to_decimal


@dataclass
class InvoiceView:
    """Computed invoice representation including derived balances and status."""

    id: str
    invoice_number: str
    customer_id: str
    customer_name: str
    issue_date: date
    due_date: date
    expected_collection_date: date | None
    currency: str
    description: str | None
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    amount_paid: Decimal
    outstanding_balance: Decimal
    unapplied_credit: Decimal
    lifecycle_status: str  # draft | issued | cancelled
    payment_status: str  # draft | unpaid | partially_paid | paid | cancelled
    is_overdue: bool
    overdue_days: int
    display_status: str  # e.g. "Partially paid · Overdue"
    notes: str | None


def compute_invoice_amounts(invoice: Invoice) -> tuple[Decimal, Decimal, Decimal]:
    """Return (amount_paid, outstanding_balance, unapplied_credit).

    Per PRD Section 9.1:
    - Outstanding balance = Invoice total - Sum of valid payments
    - Outstanding balance cannot be less than zero.
    - Any overpayment is tracked separately as unapplied_credit.
    """
    total = to_decimal(invoice.total_amount)
    paid = ZERO
    for payment in invoice.payments or []:
        if not payment.is_reversed:
            paid += to_decimal(payment.amount)
    paid = to_decimal(paid)

    raw_diff = total - paid
    if raw_diff >= ZERO:
        return paid, to_decimal(raw_diff), ZERO
    return paid, ZERO, to_decimal(abs(raw_diff))


def derive_invoice_status(
    invoice: Invoice,
    as_of: date,
) -> tuple[str, bool, int, str]:
    """Return (payment_status, is_overdue, overdue_days, display_status)."""
    lifecycle = (invoice.status or "issued").lower()
    if lifecycle == "cancelled":
        return "cancelled", False, 0, "Cancelled"
    if lifecycle == "draft":
        return "draft", False, 0, "Draft"

    paid, outstanding, _credit = compute_invoice_amounts(invoice)
    if outstanding == ZERO:
        return "paid", False, 0, "Paid"

    overdue_cnt = days_overdue(invoice.due_date, as_of)
    overdue = overdue_cnt > 0

    if paid > ZERO:
        label = "Partially paid · Overdue" if overdue else "Partially paid"
        return "partially_paid", overdue, overdue_cnt, label

    label = "Overdue" if overdue else "Unpaid"
    return "unpaid", overdue, overdue_cnt, label


def build_invoice_view(invoice: Invoice, as_of: date) -> InvoiceView:
    paid, outstanding, credit = compute_invoice_amounts(invoice)
    payment_status, is_overdue, overdue_cnt, display_status = derive_invoice_status(invoice, as_of)
    customer_name = invoice.customer.name if invoice.customer else "Unknown Customer"
    return InvoiceView(
        id=invoice.id,
        invoice_number=invoice.invoice_number,
        customer_id=invoice.customer_id,
        customer_name=customer_name,
        issue_date=invoice.issue_date,
        due_date=invoice.due_date,
        expected_collection_date=invoice.expected_collection_date,
        currency=invoice.currency,
        description=invoice.description,
        subtotal=to_decimal(invoice.subtotal),
        tax_amount=to_decimal(invoice.tax_amount),
        total_amount=to_decimal(invoice.total_amount),
        amount_paid=paid,
        outstanding_balance=outstanding,
        unapplied_credit=credit,
        lifecycle_status=invoice.status,
        payment_status=payment_status,
        is_overdue=is_overdue,
        overdue_days=overdue_cnt,
        display_status=display_status,
        notes=invoice.notes,
    )


class InvoiceService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = InvoiceRepository(db)
        self.customers = CustomerRepository(db)
        self.businesses = BusinessRepository(db)
        self.audit = AuditLogRepository(db)

    def _as_of(self, business_id: str, as_of: date | None = None) -> date:
        if as_of is not None:
            return as_of
        biz = self.businesses.get_by_id(business_id)
        return today_in_timezone(biz.timezone if biz else "Asia/Kolkata")

    def create_invoice(self, user_id: str, business_id: str, payload: InvoiceCreate) -> Invoice:
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")

        customer = self.customers.get(business_id, payload.customer_id)
        if customer is None:
            raise ValueError("Selected customer does not exist in this workspace.")

        inv_num = payload.invoice_number.strip()
        if self.repo.get_by_number(business_id, inv_num) is not None:
            raise ValueError(f"Invoice number '{inv_num}' already exists in this workspace.")

        total = to_decimal(payload.subtotal + payload.tax_amount)
        invoice = self.repo.create(
            business_id,
            customer_id=customer.id,
            invoice_number=inv_num,
            issue_date=payload.issue_date,
            due_date=payload.due_date,
            expected_collection_date=payload.expected_collection_date,
            currency=biz.base_currency,
            description=(payload.description or "").strip() or None,
            subtotal=to_decimal(payload.subtotal),
            tax_amount=to_decimal(payload.tax_amount),
            total_amount=total,
            status=payload.status,
            notes=(payload.notes or "").strip() or None,
        )
        self.audit.log(
            business_id,
            user_id=user_id,
            action="create_invoice",
            entity_type="invoice",
            entity_id=invoice.id,
            after={
                "invoice_number": invoice.invoice_number,
                "total_amount": str(invoice.total_amount),
                "status": invoice.status,
            },
        )
        return invoice

    def get_invoice(self, user_id: str, business_id: str, invoice_id: str) -> Invoice:
        assert_workspace_access(self.db, user_id, business_id)
        invoice = self.repo.get(business_id, invoice_id)
        if invoice is None:
            raise ValueError("Invoice not found in this workspace.")
        return invoice

    def get_invoice_view(
        self,
        user_id: str,
        business_id: str,
        invoice_id: str,
        *,
        as_of: date | None = None,
    ) -> InvoiceView:
        invoice = self.get_invoice(user_id, business_id, invoice_id)
        return build_invoice_view(invoice, self._as_of(business_id, as_of))

    def list_invoice_views(
        self,
        user_id: str,
        business_id: str,
        *,
        customer_id: str | None = None,
        status_filter: str | None = None,
        search: str | None = None,
        as_of: date | None = None,
    ) -> list[InvoiceView]:
        assert_workspace_access(self.db, user_id, business_id)
        ref_date = self._as_of(business_id, as_of)
        invoices = self.repo.list(business_id, customer_id=customer_id)
        views = [build_invoice_view(inv, ref_date) for inv in invoices]

        if search and search.strip():
            term = search.strip().lower()
            views = [
                v for v in views
                if term in v.invoice_number.lower()
                or term in v.customer_name.lower()
                or (v.description and term in v.description.lower())
            ]

        if status_filter and status_filter != "All":
            sf = status_filter.lower()
            if sf == "overdue":
                views = [v for v in views if v.is_overdue]
            elif sf == "active":
                views = [v for v in views if v.lifecycle_status == "issued" and v.outstanding_balance > ZERO]
            elif sf == "partially paid":
                views = [v for v in views if v.payment_status == "partially_paid"]
            else:
                views = [v for v in views if v.payment_status == sf]

        return views

    def update_invoice(
        self,
        user_id: str,
        business_id: str,
        invoice_id: str,
        payload: InvoiceUpdate,
    ) -> Invoice:
        invoice = self.get_invoice(user_id, business_id, invoice_id)
        if invoice.status == "cancelled":
            raise ValueError("Cancelled invoices cannot be edited.")

        before = {
            "invoice_number": invoice.invoice_number,
            "due_date": str(invoice.due_date),
            "expected_collection_date": str(invoice.expected_collection_date),
            "total_amount": str(invoice.total_amount),
            "status": invoice.status,
        }
        data = payload.model_dump(exclude_unset=True)

        if "customer_id" in data and data["customer_id"] is not None:
            customer = self.customers.get(business_id, data["customer_id"])
            if customer is None:
                raise ValueError("Customer not found in this workspace.")
            invoice.customer_id = customer.id

        if "invoice_number" in data and data["invoice_number"] is not None:
            new_num = data["invoice_number"].strip()
            existing = self.repo.get_by_number(business_id, new_num)
            if existing is not None and existing.id != invoice.id:
                raise ValueError(f"Invoice number '{new_num}' is already used.")
            invoice.invoice_number = new_num

        if "issue_date" in data and data["issue_date"] is not None:
            invoice.issue_date = data["issue_date"]
        if "due_date" in data and data["due_date"] is not None:
            invoice.due_date = data["due_date"]
        if invoice.due_date < invoice.issue_date:
            raise ValueError("Due date cannot be earlier than issue date.")

        if "expected_collection_date" in data:
            invoice.expected_collection_date = data["expected_collection_date"]
        if "description" in data:
            invoice.description = (data["description"] or "").strip() or None
        if "notes" in data:
            invoice.notes = (data["notes"] or "").strip() or None

        subtotal = to_decimal(data["subtotal"]) if data.get("subtotal") is not None else to_decimal(invoice.subtotal)
        tax_amount = to_decimal(data["tax_amount"]) if data.get("tax_amount") is not None else to_decimal(invoice.tax_amount)
        if subtotal <= ZERO:
            raise ValueError("Invoice subtotal must be greater than zero.")
        if tax_amount < ZERO:
            raise ValueError("Tax amount cannot be negative.")
        invoice.subtotal = subtotal
        invoice.tax_amount = tax_amount
        invoice.total_amount = to_decimal(subtotal + tax_amount)

        if "status" in data and data["status"] is not None:
            new_status = data["status"].strip().lower()
            if new_status not in {"draft", "issued"}:
                raise ValueError("Use cancel_invoice() to cancel an invoice.")
            paid, _, _ = compute_invoice_amounts(invoice)
            if new_status == "draft" and paid > ZERO:
                raise ValueError(
                    "Cannot revert an invoice with active payments back to Draft. Reverse payments first."
                )
            invoice.status = new_status

        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="update_invoice",
            entity_type="invoice",
            entity_id=invoice.id,
            before=before,
            after={
                "invoice_number": invoice.invoice_number,
                "due_date": str(invoice.due_date),
                "expected_collection_date": str(invoice.expected_collection_date),
                "total_amount": str(invoice.total_amount),
                "status": invoice.status,
            },
        )
        return invoice

    def issue_invoice(self, user_id: str, business_id: str, invoice_id: str) -> Invoice:
        invoice = self.get_invoice(user_id, business_id, invoice_id)
        if invoice.status == "cancelled":
            raise ValueError("Cancelled invoices cannot be issued.")
        invoice.status = "issued"
        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="issue_invoice",
            entity_type="invoice",
            entity_id=invoice.id,
            after={"status": "issued"},
        )
        return invoice

    def cancel_invoice(self, user_id: str, business_id: str, invoice_id: str) -> Invoice:
        invoice = self.get_invoice(user_id, business_id, invoice_id)
        if invoice.status == "cancelled":
            return invoice
        paid, _, _ = compute_invoice_amounts(invoice)
        if paid > ZERO:
            raise ValueError(
                "This invoice has active payments recorded. Reverse the payments before cancelling."
            )
        before_status = invoice.status
        invoice.status = "cancelled"
        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="cancel_invoice",
            entity_type="invoice",
            entity_id=invoice.id,
            before={"status": before_status},
            after={"status": "cancelled"},
        )
        return invoice
