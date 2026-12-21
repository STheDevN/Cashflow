"""Security tests verifying authentication and strict cross-workspace data isolation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.schemas.auth import UserLogin, UserRegister
from src.schemas.business import BusinessCreate
from src.schemas.invoice import InvoiceCreate
from src.schemas.party import PartyCreate
from src.services.auth_service import AuthService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.cashflow_service import CashFlowService
from src.ai.assistant import AIAssistantService


def test_auth_register_and_login_validation(db):
    auth = AuthService(db)
    user = auth.register_user(
        UserRegister(name="Alice", email="alice@example.com", password="SecurePassword123")
    )
    assert user.password_hash != "SecurePassword123"

    with pytest.raises(ValueError, match="already exists"):
        auth.register_user(
            UserRegister(name="Alice 2", email="alice@example.com", password="SecurePassword123")
        )

    authed = auth.authenticate_user(UserLogin(email="alice@example.com", password="SecurePassword123"))
    assert authed.id == user.id

    with pytest.raises(ValueError, match="Invalid email or password"):
        auth.authenticate_user(UserLogin(email="alice@example.com", password="WrongPassword"))


def test_cross_workspace_access_is_denied(db, workspace):
    auth = AuthService(db)
    attacker = auth.register_user(
        UserRegister(name="Other User", email="other@example.com", password="OtherPassword123")
    )
    other_biz = auth.create_workspace(
        attacker.id,
        BusinessCreate(name="Other Co", base_currency="USD", opening_cash_balance=Decimal("1000.00")),
    )

    victim_uid = workspace["user"].id
    victim_bid = workspace["business"].id
    victim_cust = CustomerService(db).create_customer(victim_uid, victim_bid, PartyCreate(name="Secret Client"))
    victim_inv = InvoiceService(db).create_invoice(
        victim_uid,
        victim_bid,
        InvoiceCreate(
            customer_id=victim_cust.id,
            invoice_number="INV-SECRET",
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 31),
            subtotal=Decimal("99999.00"),
            status="issued",
        ),
    )

    # Other user cannot read or mutate victim's workspace records
    with pytest.raises(PermissionError):
        CustomerService(db).list_customers(attacker.id, victim_bid)
    with pytest.raises(PermissionError):
        InvoiceService(db).get_invoice(attacker.id, victim_bid, victim_inv.id)
    with pytest.raises(PermissionError):
        PayablesService(db).get_summary(attacker.id, victim_bid)
    with pytest.raises(PermissionError):
        CashFlowService(db).get_cash_balance(attacker.id, victim_bid)
    with pytest.raises(PermissionError):
        AIAssistantService(db).ask(attacker.id, victim_bid, "How much cash?")

    # Cross-workspace customer reference inside attacker's own workspace fails
    with pytest.raises(ValueError, match="does not exist in this workspace"):
        InvoiceService(db).create_invoice(
            attacker.id,
            other_biz.id,
            InvoiceCreate(
                customer_id=victim_cust.id,
                invoice_number="INV-HIJACK",
                issue_date=date(2026, 12, 1),
                due_date=date(2026, 12, 31),
                subtotal=Decimal("100.00"),
                status="issued",
            ),
        )


def test_currency_change_blocked_when_financial_records_exist(db, workspace):
    from src.schemas.business import BusinessUpdate

    uid = workspace["user"].id
    bid = workspace["business"].id
    auth = AuthService(db)

    # Allowed before invoices/payables exist
    auth.update_workspace(uid, bid, BusinessUpdate(base_currency="USD"))
    assert auth.get_authorized_business(uid, bid).base_currency == "USD"

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="USD Client"))
    InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-USD-1",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 31),
            subtotal=Decimal("100.00"), status="issued",
        )
    )
    with pytest.raises(ValueError, match="Base currency cannot be changed"):
        auth.update_workspace(uid, bid, BusinessUpdate(base_currency="EUR"))
