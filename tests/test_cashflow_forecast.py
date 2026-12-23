"""Tests for cash-flow balance, idempotency, deterministic 30/60/90-day forecasting, and AI grounding."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.ai.assistant import AIAssistantService
from src.schemas.cashflow import CashTransactionCreate
from src.schemas.invoice import InvoiceCreate, PaymentCreate
from src.schemas.party import PartyCreate
from src.schemas.payable import PayableCreate
from src.services.cashflow_service import CashFlowService
from src.services.customer_service import CustomerService
from src.services.forecast_service import ForecastService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.payment_service import PaymentService


def test_creating_invoice_or_payable_does_not_move_cash_until_paid(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 19)

    cash_svc = CashFlowService(db)
    assert cash_svc.get_cash_balance(uid, bid, as_of=as_of)["current_cash"] == Decimal("100000.00")

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Client A"))
    inv = InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-100",
            issue_date=date(2026, 12, 5), due_date=date(2026, 12, 28),
            subtotal=Decimal("25000.00"), status="issued",
        )
    )
    pay = PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Office rent", amount=Decimal("15000.00"),
            bill_date=date(2026, 12, 5), due_date=date(2026, 12, 25),
        )
    )

    # Still unchanged!
    assert cash_svc.get_cash_balance(uid, bid, as_of=as_of)["current_cash"] == Decimal("100000.00")

    # Record payments -> cash moves once each
    PaymentService(db).record_invoice_payment(
        uid, bid, inv.id, PaymentCreate(amount=Decimal("25000.00"), payment_date=date(2026, 12, 12))
    )
    PaymentService(db).record_payable_payment(
        uid, bid, pay.id, PaymentCreate(amount=Decimal("15000.00"), payment_date=date(2026, 12, 14))
    )
    assert cash_svc.get_cash_balance(uid, bid, as_of=as_of)["current_cash"] == Decimal("110000.00")


def test_opening_cash_effective_date_avoids_double_counting(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    # opening_cash_date is 2026-12-01 with balance 100,000.00
    cash_svc = CashFlowService(db)
    cash_svc.record_transaction(
        uid, bid, CashTransactionCreate(
            transaction_type="inflow", amount=Decimal("40000.00"),
            transaction_date=date(2026, 11, 20), description="Old pre-opening payment",
        )
    )
    cash_svc.record_transaction(
        uid, bid, CashTransactionCreate(
            transaction_type="inflow", amount=Decimal("5000.00"),
            transaction_date=date(2026, 12, 2), description="Post-opening inflow",
        )
    )

    bal = cash_svc.get_cash_balance(uid, bid, as_of=date(2026, 12, 19))
    assert bal["current_cash"] == Decimal("105000.00")
    assert bal["excluded_prior_tx_count"] == 1


def test_forecast_respects_expected_dates_excludes_overdue_and_flags_threshold(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 19)

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Forecast Client"))
    inv_svc = InvoiceService(db)

    # Overdue with no revised expected date -> excluded & disclosed
    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-OLD",
            issue_date=date(2026, 11, 1), due_date=date(2026, 12, 1),
            subtotal=Decimal("50000.00"), status="issued",
        )
    )
    # Due in 10 days -> included
    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-SOON",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 29),
            subtotal=Decimal("20000.00"), status="issued",
        )
    )
    # Due in 5 days, but user set expected collection date 40 days out -> outside 30d window
    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-DEF",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 24),
            expected_collection_date=date(2027, 1, 28),
            subtotal=Decimal("30000.00"), status="issued",
        )
    )

    # Big payable due in 4 days -> dips cash below minimum_cash_threshold (50,000)
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Payroll run", amount=Decimal("65000.00"),
            bill_date=date(2026, 12, 18), due_date=date(2026, 12, 23),
        )
    )
    # Payable with no due date and no expected date -> excluded & disclosed
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="TBD repair bill", amount=Decimal("8000.00"),
            bill_date=date(2026, 12, 18), due_date=None,
        )
    )

    fc30 = ForecastService(db).generate_forecast(uid, bid, horizon_days=30, granularity="day", as_of=as_of)
    assert fc30.opening_cash == Decimal("100000.00")
    assert fc30.total_expected_inflows == Decimal("20000.00")
    assert fc30.total_expected_outflows == Decimal("65000.00")
    assert fc30.projected_closing_cash == Decimal("55000.00")
    assert fc30.lowest_projected_cash == Decimal("35000.00")
    assert fc30.lowest_projected_date == date(2026, 12, 23)
    assert date(2026, 12, 23) in fc30.threshold_breach_dates
    assert fc30.excluded_overdue_receivables == Decimal("50000.00")
    assert fc30.excluded_unscheduled_payables == Decimal("8000.00")

    # 60-day horizon includes the deferred INV-DEF (30,000)
    fc60 = ForecastService(db).generate_forecast(uid, bid, horizon_days=60, granularity="month", as_of=as_of)
    assert fc60.total_expected_inflows == Decimal("50000.00")
    assert fc60.projected_closing_cash == Decimal("85000.00")

    # AI local grounded engine returns exact computed figures with reporting period
    ai_resp = AIAssistantService(db).ask(uid, bid, "Which invoices are overdue?")
    assert ai_resp.mode == "local_grounded"
    assert "INV-OLD" in ai_resp.answer
    assert ai_resp.reporting_period


def test_weekly_forecast_flags_midweek_dip_and_past_planned_item(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 19)  # Saturday

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Rebound Client"))
    # Outflow dips below 50,000 on Monday Dec 21, then inflow recovers above 50,000 on Friday Dec 25
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Big bill", amount=Decimal("60000.00"),
            bill_date=date(2026, 12, 18), due_date=date(2026, 12, 21),
        )
    )
    InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-REBOUND",
            issue_date=date(2026, 12, 18), due_date=date(2026, 12, 25),
            subtotal=Decimal("30000.00"), status="issued",
        )
    )
    # Past planned entry should be disclosed as excluded, not silently dropped
    CashFlowService(db).record_transaction(
        uid, bid, CashTransactionCreate(
            transaction_type="outflow", amount=Decimal("4000.00"),
            transaction_date=date(2026, 12, 10), description="Missed planned renewal",
            source_type="planned",
        )
    )

    fc = ForecastService(db).generate_forecast(uid, bid, horizon_days=30, granularity="week", as_of=as_of)
    dip_week = next(p for p in fc.points if p.period_date == date(2026, 12, 21))
    assert dip_week.closing_cash == Decimal("70000.00")
    assert dip_week.below_threshold is True
    assert any(a.date_basis == "excluded_past_planned" for a in fc.assumptions)


def test_period_summary_and_trend_exclude_pre_opening_and_recent_activity_uses_newest(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    cash_svc = CashFlowService(db)
    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Activity Client"))

    cash_svc.record_transaction(
        uid, bid, CashTransactionCreate(
            transaction_type="inflow", amount=Decimal("12000.00"),
            transaction_date=date(2026, 11, 20), description="Pre-opening inflow",
        )
    )
    cash_svc.record_transaction(
        uid, bid, CashTransactionCreate(
            transaction_type="inflow", amount=Decimal("8000.00"),
            transaction_date=date(2026, 12, 5), description="Post-opening inflow",
        )
    )

    summary = cash_svc.get_period_summary(uid, bid, date(2026, 11, 1), date(2026, 12, 19))
    assert summary["inflows"] == Decimal("8000.00")
    assert len(summary["transactions"]) == 1
    assert summary["excluded_prior_tx_count"] == 1
    assert summary["opening_date_after_start"] is True

    trend = cash_svc.get_cash_trend(uid, bid, date(2026, 11, 1), date(2026, 12, 19), granularity="month")
    assert sum((t["inflows"] for t in trend), Decimal("0.00")) == Decimal("8000.00")

    # Create 3 invoices with early due dates, then 1 newest invoice with a far-future due date
    inv_svc = InvoiceService(db)
    for i in range(3):
        inv_svc.create_invoice(
            uid, bid, InvoiceCreate(
                customer_id=cust.id, invoice_number=f"INV-EARLY-{i}",
                issue_date=date(2026, 12, 1), due_date=date(2026, 12, 5 + i),
                subtotal=Decimal("100.00"), status="issued",
            )
        )
    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-NEWEST-FAR-DUE",
            issue_date=date(2026, 12, 19), due_date=date(2027, 6, 1),
            subtotal=Decimal("999.00"), status="issued",
        )
    )
    activity = cash_svc.get_recent_activity(uid, bid, limit=2)
    assert any("INV-NEWEST-FAR-DUE" in ev["description"] for ev in activity)


def test_alert_refires_after_auto_resolve_and_ai_non_inr_currency_zero_overdue(db):
    from src.schemas.auth import UserRegister
    from src.schemas.business import BusinessCreate
    from src.services.alert_service import AlertService
    from src.services.auth_service import AuthService

    auth = AuthService(db)
    user = auth.register_user(UserRegister(name="EU Owner", email="eu@test.com", password="StrongPassword123"))
    biz = auth.create_workspace(
        user.id,
        BusinessCreate(
            name="Euro Studio", base_currency="EUR", timezone="UTC",
            opening_cash_balance=Decimal("10000.00"), opening_cash_date=date(2026, 12, 1),
            minimum_cash_threshold=Decimal("5000.00"),
        ),
    )
    as_of = date(2026, 12, 19)

    # AI forecast answer must NOT mention "€0.00 of overdue receivables"
    ai_resp = AIAssistantService(db).ask(user.id, biz.id, "Why is my projected cash balance decreasing?")
    assert "€0.00 of overdue receivables" not in ai_resp.answer

    # Alert triggers -> auto-resolves -> recurs -> triggers again
    alert_svc = AlertService(db)
    tx1 = CashFlowService(db).record_transaction(
        user.id, biz.id, CashTransactionCreate(
            transaction_type="outflow", amount=Decimal("7000.00"),
            transaction_date=as_of, description="Drop 1",
        )
    )
    assert len(alert_svc.sync_alerts(user.id, biz.id, as_of=as_of)) == 1

    CashFlowService(db).reverse_transaction(user.id, biz.id, tx1.id)
    assert len(alert_svc.sync_alerts(user.id, biz.id, as_of=as_of)) == 0

    CashFlowService(db).record_transaction(
        user.id, biz.id, CashTransactionCreate(
            transaction_type="outflow", amount=Decimal("8000.00"),
            transaction_date=as_of, description="Drop 2",
        )
    )
    assert len(alert_svc.sync_alerts(user.id, biz.id, as_of=as_of)) == 1


def test_groq_provider_respects_consent_and_calls_openai_compatible_endpoint(db, workspace, monkeypatch):
    from unittest.mock import MagicMock
    from src.config.settings import Settings
    from src.schemas.business import BusinessUpdate
    from src.services.auth_service import AuthService

    uid = workspace["user"].id
    bid = workspace["business"].id

    fake_settings = Settings(
        app_env="test",
        app_name="CashFlow IQ",
        log_level="INFO",
        database_url="sqlite:///:memory:",
        session_secret="test-session-secret",
        ai_provider="groq",
        groq_api_key="test-groq-key",
        groq_model="llama-3.3-70b-versatile",
        groq_vision_model="meta-llama/llama-4-scout-17b-16e-instruct",
        gemini_api_key=None,
        gemini_model="gemini-2.0-flash",
        ai_enabled=True,
        resend_api_key=None,
        reminder_from_email=None,
        r2_account_id=None,
        r2_access_key_id=None,
        r2_secret_access_key=None,
        r2_bucket_name=None,
        default_currency="INR",
        default_timezone="Asia/Kolkata",
        max_upload_size_mb=5,
    )

    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": "Grounded Groq answer."}}]
    }
    mock_post = MagicMock(return_value=mock_resp)
    monkeypatch.setattr("src.ai.assistant.requests.post", mock_post)

    svc = AIAssistantService(db)
    svc.settings = fake_settings

    # Consent off -> must stay local and NOT call Groq
    resp_local = svc.ask(uid, bid, "Summarize this month's cash flow.")
    assert resp_local.mode == "local_grounded"
    assert mock_post.call_count == 0

    # Consent on -> calls Groq with Bearer auth and configured model
    AuthService(db).update_workspace(uid, bid, BusinessUpdate(ai_consent_external=True))
    resp_groq = svc.ask(uid, bid, "Summarize this month's cash flow.")
    assert resp_groq.mode == "groq"
    assert resp_groq.answer == "Grounded Groq answer."
    assert mock_post.call_count == 1
    _, kwargs = mock_post.call_args
    assert kwargs["headers"]["Authorization"] == "Bearer test-groq-key"
    assert kwargs["json"]["model"] == "llama-3.3-70b-versatile"
