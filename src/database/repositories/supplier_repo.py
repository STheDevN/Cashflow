"""Supplier repository scoped by business_id."""

from __future__ import annotations

from sqlalchemy import or_

from src.database.models import Supplier
from src.database.repositories.base import BaseRepository
from src.utils.dates import utc_now


class SupplierRepository(BaseRepository):
    def get(self, business_id: str, supplier_id: str) -> Supplier | None:
        return (
            self.db.query(Supplier)
            .filter(Supplier.business_id == business_id, Supplier.id == supplier_id)
            .first()
        )

    def get_by_name(self, business_id: str, name: str) -> Supplier | None:
        return (
            self.db.query(Supplier)
            .filter(Supplier.business_id == business_id, Supplier.name.ilike(name.strip()))
            .first()
        )

    def list(
        self,
        business_id: str,
        *,
        include_archived: bool = False,
        search: str | None = None,
    ) -> list[Supplier]:
        query = self.db.query(Supplier).filter(Supplier.business_id == business_id)
        if not include_archived:
            query = query.filter(Supplier.archived_at.is_(None))
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Supplier.name.ilike(term),
                    Supplier.email.ilike(term),
                    Supplier.phone.ilike(term),
                )
            )
        return query.order_by(Supplier.name.asc()).all()

    def create(self, business_id: str, **kwargs) -> Supplier:
        supplier = Supplier(business_id=business_id, **kwargs)
        self.db.add(supplier)
        self.db.flush()
        return supplier

    def archive(self, supplier: Supplier) -> Supplier:
        supplier.archived_at = utc_now()
        self.db.flush()
        return supplier

    def restore(self, supplier: Supplier) -> Supplier:
        supplier.archived_at = None
        self.db.flush()
        return supplier
