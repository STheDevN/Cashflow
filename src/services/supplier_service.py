"""Supplier management service."""

from __future__ import annotations

from sqlalchemy.orm import Session

from src.database.models import Supplier
from src.database.repositories import AuditLogRepository, SupplierRepository, assert_workspace_access
from src.schemas.party import PartyCreate, PartyUpdate


class SupplierService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = SupplierRepository(db)
        self.audit = AuditLogRepository(db)

    def list_suppliers(
        self,
        user_id: str,
        business_id: str,
        *,
        include_archived: bool = False,
        search: str | None = None,
    ) -> list[Supplier]:
        assert_workspace_access(self.db, user_id, business_id)
        return self.repo.list(business_id, include_archived=include_archived, search=search)

    def get_supplier(self, user_id: str, business_id: str, supplier_id: str) -> Supplier:
        assert_workspace_access(self.db, user_id, business_id)
        supplier = self.repo.get(business_id, supplier_id)
        if supplier is None:
            raise ValueError("Supplier not found in this workspace.")
        return supplier

    def create_supplier(self, user_id: str, business_id: str, payload: PartyCreate) -> Supplier:
        assert_workspace_access(self.db, user_id, business_id)
        supplier = self.repo.create(
            business_id,
            name=payload.name,
            email=payload.email,
            phone=(payload.phone or "").strip() or None,
            address=(payload.address or "").strip() or None,
            notes=(payload.notes or "").strip() or None,
        )
        self.audit.log(
            business_id,
            user_id=user_id,
            action="create_supplier",
            entity_type="supplier",
            entity_id=supplier.id,
            after={"name": supplier.name},
        )
        return supplier

    def update_supplier(
        self,
        user_id: str,
        business_id: str,
        supplier_id: str,
        payload: PartyUpdate,
    ) -> Supplier:
        supplier = self.get_supplier(user_id, business_id, supplier_id)
        before = {"name": supplier.name, "email": supplier.email, "phone": supplier.phone}
        data = payload.model_dump(exclude_unset=True)
        for field_name, value in data.items():
            if field_name == "name" and value is not None:
                supplier.name = value.strip()
            else:
                setattr(supplier, field_name, value.strip() if isinstance(value, str) else value)
        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="update_supplier",
            entity_type="supplier",
            entity_id=supplier.id,
            before=before,
            after={"name": supplier.name, "email": supplier.email, "phone": supplier.phone},
        )
        return supplier

    def archive_supplier(self, user_id: str, business_id: str, supplier_id: str) -> Supplier:
        supplier = self.get_supplier(user_id, business_id, supplier_id)
        self.repo.archive(supplier)
        self.audit.log(
            business_id,
            user_id=user_id,
            action="archive_supplier",
            entity_type="supplier",
            entity_id=supplier.id,
            after={"archived": True},
        )
        return supplier

    def restore_supplier(self, user_id: str, business_id: str, supplier_id: str) -> Supplier:
        supplier = self.get_supplier(user_id, business_id, supplier_id)
        self.repo.restore(supplier)
        self.audit.log(
            business_id,
            user_id=user_id,
            action="restore_supplier",
            entity_type="supplier",
            entity_id=supplier.id,
            after={"archived": False},
        )
        return supplier
