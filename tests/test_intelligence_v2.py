"""Tests for CashFlow IQ 2.0 features: Health Centre, Analytics, Scenarios, Backup v2, Copilot, Rate Limiting."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.ai.assistant import AIAssistantService
from src.schemas.auth import UserLogin, UserRegister
from src.schemas.business import BusinessCreate
from src.schemas.cashflow import CashTransactionCreate
from src.schemas.invoice import InvoiceCreate, PaymentCreate
from src.schemas.party import PartyCreate, PartyUpdate
from src.schemas.payable import PayableCreate
from src.services.analytics_service import AnalyticsService
from src.services.auth_service import AuthService
from src.services.backup_service import BackupService
from src.services.cashflow_service import CashFlowService
from src.services.customer_service import CustomerService
from src.services.forecast_service import ForecastService
from src.services.health_service import FinancialHealthService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.payment_service import PaymentService
from src.services.supplier_service import SupplierService
from src.utils.money import to_decimal
from src.utils.security import AuthRateLimiter


def test_financial_health_and_repeat_late_rule(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 23)

    # Empty workspace returns Insufficient Data
    empty_rep = FinancialHealthService(db).build_report(uid, bid, as_of=as_of)
    assert empty_rep.has_sufficient_data is False
    assert empty_rep.score_label == "Insufficient Data"

    cust_svc = CustomerService(db)
    inv_svc = InvoiceService(db)
    pay_svc = PaymentService(db)

    c_one_late = cust_svc.create_customer(uid, bid, PartyCreate(name="One Late Client"))
    c_repeat = cust_svc.create_customer(uid, bid, PartyCreate(name="Repeat Late Client"))

    # One single late invoice must NOT flag repeat_late_pattern
    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=c_one_late.id, invoice_number="INV-ONE",
            issue_date=date(2026, 11, 1), due_date=date(2026, 12, 1),
            subtotal=Decimal("10000.00"), status="issued",
        )
    )
    # Two paid-late invoices MUST flag repeat_late_pattern and compute avg_days_past_due
    for idx, (iss, due, paid_dt) in enumerate(
        [
            (date(2026, 9, 1), date(2026, 9, 15), date(2026, 9, 25)),   # +10d late
            (date(2026, 10, 1), date(2026, 10, 15), date(2026, 11, 4)), # +20d late
        ]
    ):
        inv = inv_svc.create_invoice(
            uid, bid, InvoiceCreate(
                customer_id=c_repeat.id, invoice_number=f"INV-REP-{idx}",
                issue_date=iss, due_date=due,
                subtotal=Decimal("20000.00"), status="issued",
            )
        )
        pay_svc.record_invoice_payment(
            uid, bid, inv.id, PaymentCreate(amount=Decimal("20000.00"), payment_date=paid_dt)
        )

    # Open future invoice for concentration & history-adjusted scenario
    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=c_repeat.id, invoice_number="INV-OPEN-CONC",
            issue_date=date(2026, 12, 15), due_date=date(2027, 1, 2), # 10d from Dec 23
            subtotal=Decimal("50000.00"), status="issued",
        )
    )

    analytics = {a.customer_id: a for a in AnalyticsService(db).get_customer_analytics(uid, bid, as_of=as_of)}
    assert analytics[c_one_late.id].repeat_late_pattern is False
    assert analytics[c_repeat.id].repeat_late_pattern is True
    assert analytics[c_repeat.id].avg_days_past_due == 15.0

    # Big payable to trigger cash pressure + category spike
    sup = SupplierService(db).create_supplier(uid, bid, PartyCreate(name="Vendor"))
    cats = {c.name: c.id for c in PayablesService(db).list_categories(uid, bid, "expense")}
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Prior rent", supplier_id=sup.id, category_id=cats["Rent & Utilities"],
            amount=Decimal("10000.00"), bill_date=date(2026, 11, 10), due_date=date(2026, 11, 20),
        )
    )
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Spike rent", supplier_id=sup.id, category_id=cats["Rent & Utilities"],
            amount=Decimal("20000.00"), bill_date=date(2026, 12, 10), due_date=date(2027, 1, 5),
        )
    )

    report = FinancialHealthService(db).build_report(uid, bid, as_of=as_of)
    assert report.has_sufficient_data is True
    assert report.score < 100
    categories = {i.category for i in report.insights}
    assert "collection_risk" in categories
    assert "concentration" in categories
    assert "expense_movement" in categories


def test_three_scenarios_and_what_if_do_not_mutate_db(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 23)

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Delayed Payer"))
    inv_svc = InvoiceService(db)
    pay_svc = PaymentService(db)

    # 2 paid invoices averaging +15 days late
    for idx, (iss, due, pdt) in enumerate(
        [
            (date(2026, 9, 1), date(2026, 9, 15), date(2026, 9, 30)),
            (date(2026, 10, 1), date(2026, 10, 15), date(2026, 10, 30)),
        ]
    ):
        inv = inv_svc.create_invoice(
            uid, bid, InvoiceCreate(
                customer_id=cust.id, invoice_number=f"INV-HIST-{idx}",
                issue_date=iss, due_date=due, subtotal=Decimal("1000.00"), status="issued",
            )
        )
        pay_svc.record_invoice_payment(uid, bid, inv.id, PaymentCreate(amount=Decimal("1000.00"), payment_date=pdt))

    # Open invoice due in 20 days (on-time in 30d optimistic, shifted +15d -> day 35 in base case!)
    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-FUT",
            issue_date=as_of, due_date=date(2027, 1, 12), subtotal=Decimal("40000.00"), status="issued",
        )
    )

    cash_before = CashFlowService(db).get_cash_balance(uid, bid, as_of=as_of)["current_cash"]
    sc = ForecastService(db).generate_scenarios(uid, bid, horizon_days=30, granularity="week", as_of=as_of)
    assert sc["adjusted_customer_count"] == 1
    assert sc["optimistic"].total_expected_inflows == Decimal("40000.00")
    assert sc["base"].total_expected_inflows == Decimal("0.00")
    assert sc["conservative"].projected_closing_cash <= sc["optimistic"].projected_closing_cash

    wi = ForecastService(db).simulate_what_if(
        uid, bid, horizon_days=30, extra_expense_amount=Decimal("10000.00"), extra_expense_day=5, as_of=as_of
    )
    assert wi.projected_closing_cash == sc["optimistic"].projected_closing_cash - Decimal("10000.00")
    # DB untouched
    assert CashFlowService(db).get_cash_balance(uid, bid, as_of=as_of)["current_cash"] == cash_before


def test_backup_v2_complete_export_and_atomic_restore(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 23)

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Backup Cust"))
    sup = SupplierService(db).create_supplier(uid, bid, PartyCreate(name="Backup Sup"))
    inv = InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-BK-1",
            issue_date=date(2026, 12, 5), due_date=date(2026, 12, 30), subtotal=Decimal("25000.00"), status="issued",
        )
    )
    PaymentService(db).record_invoice_payment(uid, bid, inv.id, PaymentCreate(amount=Decimal("10000.00"), payment_date=date(2026, 12, 10)))
    pay = PayablesService(db).create_payable(
        uid, bid, PayableCreate(description="Backup Bill", supplier_id=sup.id, amount=Decimal("6000.00"), bill_date=date(2026, 12, 6), due_date=date(2026, 12, 28))
    )
    PaymentService(db).record_payable_payment(uid, bid, pay.id, PaymentCreate(amount=Decimal("2000.00"), payment_date=date(2026, 12, 11)))
    CashFlowService(db).record_transaction(
        uid, bid, CashTransactionCreate(
            transaction_type="inflow", amount=Decimal("3000.00"),
            transaction_date=date(2027, 1, 5), description="Planned bonus", source_type="planned",
        )
    )

    backup_svc = BackupService(db)
    payload = backup_svc.export_workspace(uid, bid)
    assert payload["backup_version"] == "2.0"
    assert len(payload["invoice_payments"]) == 1
    assert len(payload["payable_payments"]) == 1
    assert any(t["source_type"] == "planned" for t in payload["cash_transactions"])

    # Restore into a brand-new empty workspace and verify exact balance reconciliation
    new_biz = AuthService(db).create_workspace(uid, BusinessCreate(name="Restored Co"))
    counts = backup_svc.restore_into_workspace(uid, new_biz.id, payload)
    assert counts["invoices"] == 1
    assert counts["invoice_payments"] == 1
    assert counts["payable_payments"] == 1

    orig_cash = CashFlowService(db).get_cash_balance(uid, bid, as_of=as_of)["current_cash"]
    rest_cash = CashFlowService(db).get_cash_balance(uid, new_biz.id, as_of=as_of)["current_cash"]
    assert rest_cash == orig_cash


def test_copilot_combined_intents_top_customer_refs_and_honest_fallback(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Top Co"))
    InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-OD-1",
            issue_date=date(2026, 11, 1), due_date=date(2026, 11, 15), subtotal=Decimal("5000.00"), status="issued",
        )
    )
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Weekly Bill", amount=Decimal("2000.00"), bill_date=date(2026, 12, 15), due_date=date(2026, 12, 24),
        )
    )

    ai = AIAssistantService(db)
    both = ai.ask(uid, bid, "Which invoices are overdue and what payments are due this week?")
    assert "INV-OD-1" in both.answer
    assert "Weekly Bill" in both.answer

    top = ai.ask(uid, bid, "Which customers have the largest balances?")
    assert "Top Co" in top.answer
    assert any(r["page"] == "customers" for r in top.references)

    unknown = ai.ask(uid, bid, "What is the weather in Tokyo tomorrow?")
    assert "don't have enough specific data" in unknown.answer.lower()


def test_rate_limiter_and_money_party_validation_hardening():
    limiter = AuthRateLimiter(max_attempts=3, window_seconds=60)
    limiter.record_failure("a@b.com")
    limiter.record_failure("a@b.com")
    limiter.record_failure("a@b.com")
    with pytest.raises(ValueError, match="Too many failed attempts"):
        limiter.check("a@b.com")
    limiter.reset("a@b.com")
    limiter.check("a@b.com")  # allowed again

    assert to_decimal("AED 1,250.50") == Decimal("1250.50")
    assert to_decimal("S$500.00") == Decimal("500.00")
    assert to_decimal("C$99.99") == Decimal("99.99")
    assert to_decimal("A$42.00") == Decimal("42.00")

    with pytest.raises(ValueError, match="cannot be empty"):
        PartyUpdate(name="   ")


def test_copilot_all_six_plain_english_questions(db, workspace):
    """Verify all 6 plain-English Copilot questions work deterministically with zero DB mutation."""
    from datetime import timedelta
    from src.utils.dates import today_in_timezone

    uid = workspace["user"].id
    bid = workspace["business"].id
    today = today_in_timezone(workspace["business"].timezone)

    big_c = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Mega Client"))
    small_c = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Small Client"))

    # Overdue invoice (older) + upcoming invoice due in 10 days (delayed by 30d leaves 30d window!)
    InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=small_c.id, invoice_number="INV-OLD-1",
            issue_date=today - timedelta(days=50), due_date=today - timedelta(days=20),
            subtotal=Decimal("5000.00"), status="issued",
        )
    )
    InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=big_c.id, invoice_number="INV-MEGA-UP",
            issue_date=today, due_date=today + timedelta(days=10),
            subtotal=Decimal("40000.00"), status="issued",
        )
    )

    # Prior 30d vs current 30d spend spike in Rent & Utilities
    cat = PayablesService(db).list_categories(uid, bid, "expense")[0]
    p_old = PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Prior bill", amount=Decimal("1000.00"),
            bill_date=today - timedelta(days=40), due_date=today - timedelta(days=35),
            category_id=cat.id,
        )
    )
    PaymentService(db).record_payable_payment(
        uid, bid, p_old.id, PaymentCreate(amount=Decimal("1000.00"), payment_date=today - timedelta(days=38))
    )
    p_new = PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Big spike bill", amount=Decimal("5000.00"),
            bill_date=today - timedelta(days=5), due_date=today - timedelta(days=2),
            category_id=cat.id,
        )
    )
    PaymentService(db).record_payable_payment(
        uid, bid, p_new.id, PaymentCreate(amount=Decimal("5000.00"), payment_date=today - timedelta(days=4))
    )
    # Two bills due within next 7 days
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Week Bill A", amount=Decimal("2000.00"),
            bill_date=today, due_date=today + timedelta(days=3),
        )
    )
    PayablesService(db).create_payable(
        uid, bid, PayableCreate(
            description="Week Bill B", amount=Decimal("3000.00"),
            bill_date=today, due_date=today + timedelta(days=5),
        )
    )

    cash_before = CashFlowService(db).get_cash_balance(uid, bid, as_of=today)["current_cash"]
    ai = AIAssistantService(db)

    # 1. Top customers
    q1 = ai.ask(uid, bid, "Which customers owe me the most money?")
    assert "Mega Client" in q1.answer

    # 2. Due this week (with total sum!)
    q2 = ai.ask(uid, bid, "How much money do I need to pay this week?")
    assert "5,000.00" in q2.answer
    assert "Week Bill A" in q2.answer and "Week Bill B" in q2.answer

    # 3. Financial health score explanation with exact point breakdown
    q3 = ai.ask(uid, bid, "Why is my financial health score low?")
    assert "/100" in q3.answer
    assert "pts" in q3.answer

    # 4. Expense increase / spike explanation
    q4 = ai.ask(uid, bid, "What is causing my expenses to increase?")
    assert cat.name in q4.answer
    assert "%" in q4.answer

    # 5. Follow up priority
    q5 = ai.ask(uid, bid, "Which invoices should I follow up on first?")
    assert "INV-OLD-1" in q5.answer

    # 6. Per-customer 30-day delay simulation (read-only!)
    q6 = ai.ask(uid, bid, "What happens if my biggest customer delays payment by 30 days?")
    assert "Mega Client" in q6.answer
    assert "40,000.00" in q6.answer
    assert "read-only" in q6.answer.lower()

    # 7. Next-level decision questions
    q_dec = ai.ask(uid, bid, "Why did my cash balance decrease this month?")
    assert "outflow" in q_dec.answer.lower() or "decreased" in q_dec.answer.lower()

    q_late = ai.ask(uid, bid, "Which customers are repeatedly paying late?")
    assert "2 or more" in q_late.answer.lower() or "paid late" in q_late.answer.lower()

    q_hire = ai.ask(uid, bid, "Can I afford another employee?")
    assert "recurring" in q_hire.answer.lower()

    q_prio = ai.ask(uid, bid, "What should I prioritize this week?")
    assert "INV-OLD-1" in q_prio.answer
    assert "5,000.00" in q_prio.answer

    cash_after = CashFlowService(db).get_cash_balance(uid, bid, as_of=today)["current_cash"]
    assert cash_after == cash_before
