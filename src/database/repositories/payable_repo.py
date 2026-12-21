"""Payable and payable-payment repository scoped by business_id."""

from __future__ import annotations

from sqlalchemy.orm import joinedload

from src.database.models import Payable, PayablePayment
from src.database.repositories.base import BaseRepository


class PayableRepository(BaseRepository):
    def get(self, business_id: str, payable_id: str) -> Payable | None:
        return (
            self.db.query(Payable)
            .options(
                joinedload(Payable.supplier),
                joinedload(Payable.category),
                joinedload(Payable.payments),
            )
            .filter(Payable.business_id == business_id, Payable.id == payable_id)
            .first()
        )

    def list(
        self,
        business_id: str,
        *,
        supplier_id: str | None = None,
        category_id: str | None = None,
    ) -> list[Payable]:
        query = (
            self.db.query(Payable)
            .options(
                joinedload(Payable.supplier),
                joinedload(Payable.category),
                joinedload(Payable.payments),
            )
            .filter(Payable.business_id == business_id)
        )
        if supplier_id:
            query = query.filter(Payable.supplier_id == supplier_id)
        if category_id:
            query = query.filter(Payable.category_id == category_id)
        return query.order_by(Payable.due_date.asc().nulls_last(), Payable.bill_date.desc()).all()

    def create(self, business_id: str, **kwargs) -> Payable:
        payable = Payable(business_id=business_id, **kwargs)
        self.db.add(payable)
        self.db.flush()
        return payable

    def create_payment(self, business_id: str, **kwargs) -> PayablePayment:
        payment = PayablePayment(business_id=business_id, **kwargs)
        self.db.add(payment)
        self.db.flush()
        return payment

    def get_payment(self, business_id: str, payment_id: str) -> PayablePayment | None:
        return (
            self.db.query(PayablePayment)
            .filter(PayablePayment.business_id == business_id, PayablePayment.id == payment_id)
            .first()
        )

    def list_payments(self, business_id: str, payable_id: str | None = None) -> list[PayablePayment]:
        query = self.db.query(PayablePayment).filter(PayablePayment.business_id == business_id)
        if payable_id:
            query = query.filter(PayablePayment.payable_id == payable_id)
        return query.order_by(PayablePayment.payment_date.desc(), PayablePayment.created_at.desc()).all()
