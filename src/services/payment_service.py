"""Payment service implementing canonical idempotent cash-movement ledger (PRD Section 9.5 & 12.10)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from src.database.models import CashTransaction, InvoicePayment, PayablePayment
from src.database.repositories import (
    AuditLogRepository,
    CashTransactionRepository,
    CategoryRepository,
    InvoiceRepository,
    PayableRepository,
    assert_workspace_access,
)
from src.schemas.invoice import PaymentCreate
from src.services.invoice_service import compute_invoice_amounts
from src.services.payables_service import compute_payable_amounts
from src.utils.money import ZERO, to_decimal


class PaymentService:
    """Records and reverses invoice/payable payments with idempotent CashTransaction creation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.invoices = InvoiceRepository(db)
        self.payables = PayableRepository(db)
        self.cash = CashTransactionRepository(db)
        self.categories = CategoryRepository(db)
        self.audit = AuditLogRepository(db)

    def record_invoice_payment(
        self,
        user_id: str,
        business_id: str,
        invoice_id: str,
        payload: PaymentCreate,
    ) -> tuple[InvoicePayment, CashTransaction]:
        assert_workspace_access(self.db, user_id, business_id)
        invoice = self.invoices.get(business_id, invoice_id)
        if invoice is None:
            raise ValueError("Invoice not found in this workspace.")
        if invoice.status == "cancelled":
            raise ValueError("Cannot record a payment against a cancelled invoice.")
        if invoice.status == "draft":
            invoice.status = "issued"

        payment = self.invoices.create_payment(
            business_id,
            invoice_id=invoice.id,
            amount=to_decimal(payload.amount),
            payment_date=payload.payment_date,
            payment_method=(payload.payment_method or "Bank Transfer").strip(),
            reference=(payload.reference or "").strip() or None,
            notes=(payload.notes or "").strip() or None,
            is_reversed=False,
        )

        # Idempotently create the single linked CashTransaction inflow.
        cash_tx = self.cash.get_by_source(business_id, "invoice_payment", payment.id)
        if cash_tx is None:
            income_cat = self.categories.get_by_name(business_id, "Invoice Payments", "income")
            customer_name = invoice.customer.name if invoice.customer else "Customer"
            cash_tx = self.cash.create(
                business_id,
                transaction_type="inflow",
                source_type="invoice_payment",
                source_id=payment.id,
                amount=to_decimal(payload.amount),
                transaction_date=payload.payment_date,
                category_id=income_cat.id if income_cat else None,
                description=f"Payment received — {invoice.invoice_number} ({customer_name})",
                is_reversed=False,
            )

        self.db.flush()
        self.db.expire(invoice, ["payments"])
        paid, outstanding, credit = compute_invoice_amounts(invoice)
        self.audit.log(
            business_id,
            user_id=user_id,
            action="record_invoice_payment",
            entity_type="invoice_payment",
            entity_id=payment.id,
            after={
                "invoice_id": invoice.id,
                "invoice_number": invoice.invoice_number,
                "payment_amount": str(payment.amount),
                "total_paid": str(paid),
                "outstanding_balance": str(outstanding),
                "unapplied_credit": str(credit),
            },
        )
        return payment, cash_tx

    def reverse_invoice_payment(self, user_id: str, business_id: str, payment_id: str) -> InvoicePayment:
        assert_workspace_access(self.db, user_id, business_id)
        payment = self.invoices.get_payment(business_id, payment_id)
        if payment is None:
            raise ValueError("Invoice payment not found in this workspace.")
        if payment.is_reversed:
            return payment

        payment.is_reversed = True
        linked_tx = self.cash.get_by_source(business_id, "invoice_payment", payment.id)
        if linked_tx is not None:
            linked_tx.is_reversed = True

        self.db.flush()
        invoice = self.invoices.get(business_id, payment.invoice_id)
        if invoice is not None:
            self.db.expire(invoice, ["payments"])
        self.audit.log(
            business_id,
            user_id=user_id,
            action="reverse_invoice_payment",
            entity_type="invoice_payment",
            entity_id=payment.id,
            after={"is_reversed": True, "amount": str(payment.amount)},
        )
        return payment

    def record_payable_payment(
        self,
        user_id: str,
        business_id: str,
        payable_id: str,
        payload: PaymentCreate,
    ) -> tuple[PayablePayment, CashTransaction]:
        assert_workspace_access(self.db, user_id, business_id)
        payable = self.payables.get(business_id, payable_id)
        if payable is None:
            raise ValueError("Payable not found in this workspace.")
        if payable.status == "cancelled":
            raise ValueError("Cannot record a payment against a cancelled payable.")

        _paid_before, outstanding_before = compute_payable_amounts(payable)
        if to_decimal(payload.amount) > outstanding_before:
            raise ValueError(
                f"Payment amount ({payload.amount}) exceeds remaining payable balance ({outstanding_before})."
            )

        payment = self.payables.create_payment(
            business_id,
            payable_id=payable.id,
            amount=to_decimal(payload.amount),
            payment_date=payload.payment_date,
            payment_method=(payload.payment_method or "Bank Transfer").strip(),
            reference=(payload.reference or "").strip() or None,
            notes=(payload.notes or "").strip() or None,
            is_reversed=False,
        )

        # Update stored lifecycle flag cleanly when fully settled
        self.db.expire(payable, ["payments"])
        paid_after, outstanding_after = compute_payable_amounts(payable)
        if outstanding_after == ZERO:
            payable.status = "paid"

        cash_tx = self.cash.get_by_source(business_id, "payable_payment", payment.id)
        if cash_tx is None:
            supplier_suffix = f" ({payable.supplier.name})" if payable.supplier else ""
            cash_tx = self.cash.create(
                business_id,
                transaction_type="outflow",
                source_type="payable_payment",
                source_id=payment.id,
                amount=to_decimal(payload.amount),
                transaction_date=payload.payment_date,
                category_id=payable.category_id,
                description=f"Payment made — {payable.description}{supplier_suffix}",
                is_reversed=False,
            )

        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="record_payable_payment",
            entity_type="payable_payment",
            entity_id=payment.id,
            after={
                "payable_id": payable.id,
                "payment_amount": str(payment.amount),
                "total_paid": str(paid_after),
                "outstanding_balance": str(outstanding_after),
            },
        )
        return payment, cash_tx

    def reverse_payable_payment(self, user_id: str, business_id: str, payment_id: str) -> PayablePayment:
        assert_workspace_access(self.db, user_id, business_id)
        payment = self.payables.get_payment(business_id, payment_id)
        if payment is None:
            raise ValueError("Payable payment not found in this workspace.")
        if payment.is_reversed:
            return payment

        payment.is_reversed = True
        linked_tx = self.cash.get_by_source(business_id, "payable_payment", payment.id)
        if linked_tx is not None:
            linked_tx.is_reversed = True

        payable = self.payables.get(business_id, payment.payable_id)
        if payable is not None and payable.status != "cancelled":
            self.db.expire(payable, ["payments"])
            _, outstanding = compute_payable_amounts(payable)
            payable.status = "paid" if outstanding == ZERO else "unpaid"

        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="reverse_payable_payment",
            entity_type="payable_payment",
            entity_id=payment.id,
            after={"is_reversed": True, "amount": str(payment.amount)},
        )
        return payment
