"""Customer repository scoped by business_id."""

from __future__ import annotations

from sqlalchemy import or_

from src.database.models import Customer
from src.database.repositories.base import BaseRepository
from src.utils.dates import utc_now


class CustomerRepository(BaseRepository):
    def get(self, business_id: str, customer_id: str) -> Customer | None:
        return (
            self.db.query(Customer)
            .filter(Customer.business_id == business_id, Customer.id == customer_id)
            .first()
        )

    def get_by_name(self, business_id: str, name: str) -> Customer | None:
        return (
            self.db.query(Customer)
            .filter(Customer.business_id == business_id, Customer.name.ilike(name.strip()))
            .first()
        )

    def list(
        self,
        business_id: str,
        *,
        include_archived: bool = False,
        search: str | None = None,
    ) -> list[Customer]:
        query = self.db.query(Customer).filter(Customer.business_id == business_id)
        if not include_archived:
            query = query.filter(Customer.archived_at.is_(None))
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Customer.name.ilike(term),
                    Customer.email.ilike(term),
                    Customer.phone.ilike(term),
                )
            )
        return query.order_by(Customer.name.asc()).all()

    def create(self, business_id: str, **kwargs) -> Customer:
        customer = Customer(business_id=business_id, **kwargs)
        self.db.add(customer)
        self.db.flush()
        return customer

    def archive(self, customer: Customer) -> Customer:
        customer.archived_at = utc_now()
        self.db.flush()
        return customer

    def restore(self, customer: Customer) -> Customer:
        customer.archived_at = None
        self.db.flush()
        return customer
