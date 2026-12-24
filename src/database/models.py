"""SQLAlchemy ORM models implementing the CashFlow IQ logical schema."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from src.database.connection import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Registered user account."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(150), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    memberships = relationship("BusinessMembership", back_populates="user", cascade="all, delete-orphan")


class Business(Base):
    """Business workspace holding isolated financial records."""

    __tablename__ = "businesses"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(200), nullable=False)
    business_type = Column(String(100), nullable=False, default="Service Business / Agency")
    base_currency = Column(String(10), nullable=False, default="INR")
    timezone = Column(String(64), nullable=False, default="Asia/Kolkata")
    owner_user_id = Column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    opening_cash_balance = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    opening_cash_date = Column(Date, nullable=True)
    minimum_cash_threshold = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    alert_window_days = Column(Integer, nullable=False, default=14)
    ai_consent_external = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    memberships = relationship("BusinessMembership", back_populates="business", cascade="all, delete-orphan")
    customers = relationship("Customer", back_populates="business", cascade="all, delete-orphan")
    suppliers = relationship("Supplier", back_populates="business", cascade="all, delete-orphan")
    categories = relationship("Category", back_populates="business", cascade="all, delete-orphan")
    invoices = relationship("Invoice", back_populates="business", cascade="all, delete-orphan")
    payables = relationship("Payable", back_populates="business", cascade="all, delete-orphan")
    cash_transactions = relationship("CashTransaction", back_populates="business", cascade="all, delete-orphan")
    alerts = relationship("Alert", back_populates="business", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="business", cascade="all, delete-orphan")


class BusinessMembership(Base):
    """Links users to business workspaces with a role."""

    __tablename__ = "business_memberships"
    __table_args__ = (
        UniqueConstraint("business_id", "user_id", name="uq_membership_business_user"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(40), nullable=False, default="owner")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    business = relationship("Business", back_populates="memberships")
    user = relationship("User", back_populates="memberships")


class Customer(Base):
    """Customer record scoped to a business workspace."""

    __tablename__ = "customers"
    __table_args__ = (
        Index("ix_customers_business_name", "business_id", "name"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    business = relationship("Business", back_populates="customers")
    invoices = relationship("Invoice", back_populates="customer")


class Supplier(Base):
    """Supplier / vendor record scoped to a business workspace."""

    __tablename__ = "suppliers"
    __table_args__ = (
        Index("ix_suppliers_business_name", "business_id", "name"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    business = relationship("Business", back_populates="suppliers")
    payables = relationship("Payable", back_populates="supplier")


class Category(Base):
    """Income or expense category scoped to a business workspace."""

    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("business_id", "name", "category_type", name="uq_category_business_name_type"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    category_type = Column(String(20), nullable=False, default="expense")  # expense | income
    is_default = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    business = relationship("Business", back_populates="categories")


class Invoice(Base):
    """Customer invoice representing expected cash inflow."""

    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("business_id", "invoice_number", name="uq_invoice_business_number"),
        Index("ix_invoices_business_due_date", "business_id", "due_date"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    invoice_number = Column(String(80), nullable=False)
    issue_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=False)
    expected_collection_date = Column(Date, nullable=True)
    currency = Column(String(10), nullable=False, default="INR")
    description = Column(Text, nullable=True)
    subtotal = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    tax_amount = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    total_amount = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    # Stored lifecycle status: draft | issued | cancelled (derived status includes unpaid/partial/paid/overdue)
    status = Column(String(30), nullable=False, default="issued")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    business = relationship("Business", back_populates="invoices")
    customer = relationship("Customer", back_populates="invoices")
    payments = relationship("InvoicePayment", back_populates="invoice", cascade="all, delete-orphan")


class InvoicePayment(Base):
    """Payment recorded against a customer invoice."""

    __tablename__ = "invoice_payments"
    __table_args__ = (
        Index("ix_invoice_payments_business_date", "business_id", "payment_date"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Numeric(14, 2), nullable=False)
    payment_date = Column(Date, nullable=False)
    payment_method = Column(String(50), nullable=True)
    reference = Column(String(120), nullable=True)
    notes = Column(Text, nullable=True)
    is_reversed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    invoice = relationship("Invoice", back_populates="payments")


class Payable(Base):
    """Expense or supplier bill representing expected cash outflow."""

    __tablename__ = "payables"
    __table_args__ = (
        Index("ix_payables_business_due_date", "business_id", "due_date"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = Column(String(36), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True)
    description = Column(String(300), nullable=False)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    amount = Column(Numeric(14, 2), nullable=False)
    bill_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=True)
    expected_payment_date = Column(Date, nullable=True)
    # Stored lifecycle status: unpaid | paid | cancelled (derived status calculates partial/overdue)
    status = Column(String(30), nullable=False, default="unpaid")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    business = relationship("Business", back_populates="payables")
    supplier = relationship("Supplier", back_populates="payables")
    category = relationship("Category")
    payments = relationship("PayablePayment", back_populates="payable", cascade="all, delete-orphan")


class PayablePayment(Base):
    """Payment recorded against a payable / expense obligation."""

    __tablename__ = "payable_payments"
    __table_args__ = (
        Index("ix_payable_payments_business_date", "business_id", "payment_date"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    payable_id = Column(String(36), ForeignKey("payables.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Numeric(14, 2), nullable=False)
    payment_date = Column(Date, nullable=False)
    payment_method = Column(String(50), nullable=True)
    reference = Column(String(120), nullable=True)
    notes = Column(Text, nullable=True)
    is_reversed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    payable = relationship("Payable", back_populates="payments")


class CashTransaction(Base):
    """Canonical ledger of actual cash inflows, outflows, and adjustments.

    Linked invoice/payable payments enforce uniqueness on (business_id, source_type, source_id)
    so cash movement is never double-counted.
    """

    __tablename__ = "cash_transactions"
    __table_args__ = (
        UniqueConstraint("business_id", "source_type", "source_id", name="uq_cash_tx_source"),
        Index("ix_cash_tx_business_date", "business_id", "transaction_date"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_type = Column(String(20), nullable=False)  # inflow | outflow | adjustment
    source_type = Column(String(40), nullable=False)  # invoice_payment | payable_payment | manual | planned
    source_id = Column(String(36), nullable=True)
    amount = Column(Numeric(14, 2), nullable=False)  # Positive for inflow/outflow; signed for adjustment
    transaction_date = Column(Date, nullable=False)
    category_id = Column(String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    description = Column(String(300), nullable=False)
    is_reversed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    business = relationship("Business", back_populates="cash_transactions")
    category = relationship("Category")


class Attachment(Base):
    """Metadata reference for uploaded invoice or payable documents."""

    __tablename__ = "attachments"

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type = Column(String(40), nullable=False)  # invoice | payable
    entity_id = Column(String(36), nullable=False, index=True)
    storage_key = Column(String(500), nullable=False)
    file_name = Column(String(255), nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size = Column(Integer, nullable=False)
    uploaded_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class Alert(Base):
    """In-app alerts for overdue invoices, upcoming payables, and low projected cash."""

    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_business_status", "business_id", "status"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    alert_type = Column(String(50), nullable=False)  # overdue_invoice | upcoming_payable | low_cash | overdue_payable
    severity = Column(String(20), nullable=False, default="warning")  # info | warning | critical
    title = Column(String(250), nullable=False)
    description = Column(Text, nullable=False)
    related_entity_type = Column(String(40), nullable=True)
    related_entity_id = Column(String(36), nullable=True)
    status = Column(String(20), nullable=False, default="active")  # active | dismissed | resolved
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    business = relationship("Business", back_populates="alerts")


class AuditLog(Base):
    """Audit trail for significant financial record changes."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_business_created", "business_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(80), nullable=False)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(36), nullable=True)
    before_snapshot = Column(Text, nullable=True)
    after_snapshot = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    business = relationship("Business", back_populates="audit_logs")


class ImportLog(Base):
    """History of CSV imports (IMP-06)."""

    __tablename__ = "import_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    record_type = Column(String(40), nullable=False)  # invoices | expenses | customers | suppliers
    file_name = Column(String(255), nullable=False)
    total_rows = Column(Integer, nullable=False, default=0)
    imported_rows = Column(Integer, nullable=False, default=0)
    skipped_rows = Column(Integer, nullable=False, default=0)
    error_rows = Column(Integer, nullable=False, default=0)
    status = Column(String(30), nullable=False, default="completed")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class UserSession(Base):
    """Server-side session record backing persistent signed login tokens."""

    __tablename__ = "user_sessions"
    __table_args__ = (
        Index("ix_user_sessions_user_id", "user_id"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class PasswordResetToken(Base):
    """Single-use hashed password reset code."""

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        Index("ix_password_reset_tokens_user_id", "user_id"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(String(64), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class AuthRateLimit(Base):
    """Persistent sliding-window rate-limit counter shared across workers and restarts."""

    __tablename__ = "auth_rate_limits"

    scope = Column(String(32), primary_key=True)  # login | reset
    identifier = Column(String(255), primary_key=True)
    failure_count = Column(Integer, nullable=False, default=0)
    window_started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    locked_until = Column(DateTime(timezone=True), nullable=True)


class ForecastSnapshot(Base):
    """Saved projection snapshot for forecast-vs-actual accuracy tracking."""

    __tablename__ = "forecast_snapshots"
    __table_args__ = (
        Index("ix_forecast_snapshots_business_date", "business_id", "as_of_date"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    as_of_date = Column(Date, nullable=False)
    horizon_days = Column(Integer, nullable=False, default=30)
    scenario = Column(String(32), nullable=False, default="conservative")  # optimistic | base | conservative
    opening_cash = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    projected_inflows = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    projected_outflows = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    projected_closing_cash = Column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)


class InsightEvent(Base):
    """Workspace-scoped decision telemetry for validating Financial Health insight usefulness."""

    __tablename__ = "insight_events"
    __table_args__ = (
        Index("ix_insight_events_business_created", "business_id", "created_at"),
    )

    id = Column(String(36), primary_key=True, default=_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    insight_key = Column(String(120), nullable=False)
    insight_category = Column(String(64), nullable=False)
    severity = Column(String(32), nullable=False, default="info")
    event_type = Column(String(32), nullable=False)  # viewed_records | acted | dismissed | feedback
    useful = Column(Boolean, nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
