"""Authentication and business workspace management service."""

from __future__ import annotations

from sqlalchemy.orm import Session

from src.config.settings import DEFAULT_EXPENSE_CATEGORIES, DEFAULT_INCOME_CATEGORIES
from src.database.models import Business, Invoice, Payable, User
from src.database.repositories import (
    AuditLogRepository,
    BusinessRepository,
    CategoryRepository,
    UserRepository,
    assert_workspace_access,
)
from src.schemas.auth import UserLogin, UserRegister
from src.schemas.business import BusinessCreate, BusinessUpdate
from src.utils.dates import today_in_timezone
from src.utils.security import hash_password, verify_password


class AuthService:
    """Handles user registration, login, and authorized workspace access."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.businesses = BusinessRepository(db)
        self.categories = CategoryRepository(db)
        self.audit = AuditLogRepository(db)

    def register_user(self, payload: UserRegister) -> User:
        existing = self.users.get_by_email(payload.email)
        if existing is not None:
            raise ValueError("An account with this email already exists.")
        pw_hash = hash_password(payload.password)
        return self.users.create(name=payload.name, email=payload.email, password_hash=pw_hash)

    def authenticate_user(self, payload: UserLogin) -> User:
        user = self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.password_hash):
            raise ValueError("Invalid email or password.")
        return user

    def get_user_workspaces(self, user_id: str) -> list[Business]:
        return self.businesses.list_for_user(user_id)

    def get_authorized_business(self, user_id: str, business_id: str) -> Business:
        assert_workspace_access(self.db, user_id, business_id)
        business = self.businesses.get_by_id(business_id)
        if business is None:
            raise PermissionError("Business workspace not found.")
        return business

    def create_workspace(self, user_id: str, payload: BusinessCreate) -> Business:
        user = self.users.get_by_id(user_id)
        if user is None:
            raise PermissionError("Authenticated user not found.")

        effective_date = payload.opening_cash_date or today_in_timezone(payload.timezone)
        business = self.businesses.create_with_owner(
            owner_user_id=user_id,
            name=payload.name,
            business_type=payload.business_type,
            base_currency=payload.base_currency,
            timezone=payload.timezone,
            opening_cash_balance=payload.opening_cash_balance,
            opening_cash_date=effective_date,
            minimum_cash_threshold=payload.minimum_cash_threshold,
            alert_window_days=payload.alert_window_days,
        )
        self._seed_default_categories(business.id)
        self.audit.log(
            business.id,
            user_id=user_id,
            action="create_workspace",
            entity_type="business",
            entity_id=business.id,
            after={"name": business.name, "currency": business.base_currency},
        )
        return business

    def update_workspace(self, user_id: str, business_id: str, payload: BusinessUpdate) -> Business:
        business = self.get_authorized_business(user_id, business_id)
        before = {
            "name": business.name,
            "business_type": business.business_type,
            "base_currency": business.base_currency,
            "timezone": business.timezone,
            "opening_cash_balance": str(business.opening_cash_balance),
            "opening_cash_date": str(business.opening_cash_date),
            "minimum_cash_threshold": str(business.minimum_cash_threshold),
            "alert_window_days": business.alert_window_days,
            "ai_consent_external": business.ai_consent_external,
        }
        data = payload.model_dump(exclude_unset=True)
        if (
            "base_currency" in data
            and data["base_currency"] is not None
            and data["base_currency"].upper() != (business.base_currency or "").upper()
        ):
            has_invoices = (
                self.db.query(Invoice.id).filter(Invoice.business_id == business_id).first() is not None
            )
            has_payables = (
                self.db.query(Payable.id).filter(Payable.business_id == business_id).first() is not None
            )
            if has_invoices or has_payables:
                raise ValueError(
                    "Base currency cannot be changed after invoices or payables exist "
                    "(to avoid mixing currencies without FX conversion)."
                )
        for field_name, value in data.items():
            if value is not None or field_name == "opening_cash_date":
                setattr(business, field_name, value)
        self.db.flush()

        after = {
            "name": business.name,
            "business_type": business.business_type,
            "base_currency": business.base_currency,
            "timezone": business.timezone,
            "opening_cash_balance": str(business.opening_cash_balance),
            "opening_cash_date": str(business.opening_cash_date),
            "minimum_cash_threshold": str(business.minimum_cash_threshold),
            "alert_window_days": business.alert_window_days,
            "ai_consent_external": business.ai_consent_external,
        }
        self.audit.log(
            business_id,
            user_id=user_id,
            action="update_workspace",
            entity_type="business",
            entity_id=business_id,
            before=before,
            after=after,
        )
        return business

    def delete_workspace(self, user_id: str, business_id: str) -> None:
        membership = assert_workspace_access(self.db, user_id, business_id)
        if membership.role != "owner":
            raise PermissionError("Only the workspace owner can delete the workspace.")
        business = self.businesses.get_by_id(business_id)
        if business is not None:
            self.businesses.delete(business)

    def _seed_default_categories(self, business_id: str) -> None:
        for name in DEFAULT_EXPENSE_CATEGORIES:
            if not self.categories.get_by_name(business_id, name, "expense"):
                self.categories.create(business_id, name=name, category_type="expense", is_default=True)
        for name in DEFAULT_INCOME_CATEGORIES:
            if not self.categories.get_by_name(business_id, name, "income"):
                self.categories.create(business_id, name=name, category_type="income", is_default=True)
