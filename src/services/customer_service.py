"""Customer management service."""

from __future__ import annotations

from sqlalchemy.orm import Session

from src.database.models import Customer
from src.database.repositories import AuditLogRepository, CustomerRepository, assert_workspace_access
from src.schemas.party import PartyCreate, PartyUpdate


class CustomerService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = CustomerRepository(db)
        self.audit = AuditLogRepository(db)

    def list_customers(
        self,
        user_id: str,
        business_id: str,
        *,
        include_archived: bool = False,
        search: str | None = None,
    ) -> list[Customer]:
        assert_workspace_access(self.db, user_id, business_id)
        return self.repo.list(business_id, include_archived=include_archived, search=search)

    def get_customer(self, user_id: str, business_id: str, customer_id: str) -> Customer:
        assert_workspace_access(self.db, user_id, business_id)
        customer = self.repo.get(business_id, customer_id)
        if customer is None:
            raise ValueError("Customer not found in this workspace.")
        return customer

    def create_customer(self, user_id: str, business_id: str, payload: PartyCreate) -> Customer:
        assert_workspace_access(self.db, user_id, business_id)
        customer = self.repo.create(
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
            action="create_customer",
            entity_type="customer",
            entity_id=customer.id,
            after={"name": customer.name},
        )
        return customer

    def update_customer(
        self,
        user_id: str,
        business_id: str,
        customer_id: str,
        payload: PartyUpdate,
    ) -> Customer:
        customer = self.get_customer(user_id, business_id, customer_id)
        before = {"name": customer.name, "email": customer.email, "phone": customer.phone}
        data = payload.model_dump(exclude_unset=True)
        for field_name, value in data.items():
            if field_name == "name" and value is not None:
                customer.name = value.strip()
            else:
                setattr(customer, field_name, value.strip() if isinstance(value, str) else value)
        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="update_customer",
            entity_type="customer",
            entity_id=customer.id,
            before=before,
            after={"name": customer.name, "email": customer.email, "phone": customer.phone},
        )
        return customer

    def archive_customer(self, user_id: str, business_id: str, customer_id: str) -> Customer:
        customer = self.get_customer(user_id, business_id, customer_id)
        self.repo.archive(customer)
        self.audit.log(
            business_id,
            user_id=user_id,
            action="archive_customer",
            entity_type="customer",
            entity_id=customer.id,
            after={"archived": True},
        )
        return customer

    def restore_customer(self, user_id: str, business_id: str, customer_id: str) -> Customer:
        customer = self.get_customer(user_id, business_id, customer_id)
        self.repo.restore(customer)
        self.audit.log(
            business_id,
            user_id=user_id,
            action="restore_customer",
            entity_type="customer",
            entity_id=customer.id,
            after={"archived": False},
        )
        return customer
