"""Invoice and invoice-payment repository scoped by business_id."""

from __future__ import annotations

from sqlalchemy.orm import joinedload

from src.database.models import Invoice, InvoicePayment
from src.database.read_cache import cached_read
from src.database.repositories.base import BaseRepository


class InvoiceRepository(BaseRepository):
    def get(self, business_id: str, invoice_id: str) -> Invoice | None:
        return (
            self.db.query(Invoice)
            .options(joinedload(Invoice.customer), joinedload(Invoice.payments))
            .filter(Invoice.business_id == business_id, Invoice.id == invoice_id)
            .first()
        )

    def get_by_number(self, business_id: str, invoice_number: str) -> Invoice | None:
        return (
            self.db.query(Invoice)
            .filter(
                Invoice.business_id == business_id,
                Invoice.invoice_number.ilike(invoice_number.strip()),
            )
            .first()
        )

    def list(self, business_id: str, *, customer_id: str | None = None) -> list[Invoice]:
        def _load_all() -> list[Invoice]:
            return (
                self.db.query(Invoice)
                .options(joinedload(Invoice.customer), joinedload(Invoice.payments))
                .filter(Invoice.business_id == business_id)
                .order_by(Invoice.due_date.asc(), Invoice.created_at.desc())
                .all()
            )

        rows = cached_read(self.db, ("invoices", business_id), _load_all)
        if customer_id:
            return [r for r in rows if r.customer_id == customer_id]
        return list(rows)

    def create(self, business_id: str, **kwargs) -> Invoice:
        invoice = Invoice(business_id=business_id, **kwargs)
        self.db.add(invoice)
        self.db.flush()
        return invoice

    def create_payment(self, business_id: str, **kwargs) -> InvoicePayment:
        payment = InvoicePayment(business_id=business_id, **kwargs)
        self.db.add(payment)
        self.db.flush()
        return payment

    def get_payment(self, business_id: str, payment_id: str) -> InvoicePayment | None:
        return (
            self.db.query(InvoicePayment)
            .filter(InvoicePayment.business_id == business_id, InvoicePayment.id == payment_id)
            .first()
        )

    def list_payments(self, business_id: str, invoice_id: str | None = None) -> list[InvoicePayment]:
        query = self.db.query(InvoicePayment).filter(InvoicePayment.business_id == business_id)
        if invoice_id:
            query = query.filter(InvoicePayment.invoice_id == invoice_id)
        return query.order_by(InvoicePayment.payment_date.desc(), InvoicePayment.created_at.desc()).all()
