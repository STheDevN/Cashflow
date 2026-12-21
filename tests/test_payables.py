"""Tests for payables, expenses, partial payable payments, cancellation rules, and CSV import."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.schemas.invoice import PaymentCreate
from src.schemas.party import PartyCreate
from src.schemas.payable import PayableCreate
from src.services.csv_import_service import CSVImportService
from src.services.payables_service import PayablesService
from src.services.payment_service import PaymentService
from src.services.supplier_service import SupplierService
from src.utils.money import ZERO


def test_payable_partial_payment_and_overpayment_guard(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 19)

    sup = SupplierService(db).create_supplier(uid, bid, PartyCreate(name="Cloud Vendor"))
    pay_svc = PayablesService(db)
    payment_svc = PaymentService(db)

    p = pay_svc.create_payable(
        uid, bid, PayableCreate(
            description="Annual hosting", supplier_id=sup.id,
            amount=Decimal("10000.00"), bill_date=date(2026, 12, 1), due_date=date(2026, 12, 10),
        )
    )
    payment_svc.record_payable_payment(
        uid, bid, p.id, PaymentCreate(amount=Decimal("4000.00"), payment_date=date(2026, 12, 12))
    )

    views = pay_svc.list_payable_views(uid, bid, as_of=as_of)
    assert len(views) == 1
    assert views[0].outstanding_balance == Decimal("6000.00")
    assert views[0].display_status == "Partially paid · Overdue"

    with pytest.raises(ValueError, match="exceeds remaining"):
        payment_svc.record_payable_payment(
            uid, bid, p.id, PaymentCreate(amount=Decimal("7000.00"), payment_date=date(2026, 12, 15))
        )

    # Cannot cancel payable while active payments exist
    with pytest.raises(ValueError, match="active payments"):
        pay_svc.cancel_payable(uid, bid, p.id)

    # Full settlement marks paid
    payment_svc.record_payable_payment(
        uid, bid, p.id, PaymentCreate(amount=Decimal("6000.00"), payment_date=date(2026, 12, 16))
    )
    views = pay_svc.list_payable_views(uid, bid, as_of=as_of)
    assert views[0].outstanding_balance == ZERO
    assert views[0].display_status == "Paid"


def test_expense_csv_import_detects_duplicates_and_errors(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    csv_bytes = (
        "description,supplier_name,category,amount,bill_date,due_date\n"
        "Internet bill,FiberCo,Rent & Utilities,2500.00,2026-12-01,2026-12-15\n"
        "Internet bill,FiberCo,Rent & Utilities,2500.00,2026-12-01,2026-12-15\n"
        "Bad negative,FiberCo,Rent & Utilities,-100.00,2026-12-01,2026-12-15\n"
    ).encode("utf-8")

    svc = CSVImportService(db)
    preview = svc.preview_expenses(uid, bid, "expenses.csv", csv_bytes)
    assert preview.valid_count == 1
    assert preview.duplicate_count == 1
    assert preview.error_count == 1

    res = svc.commit_expenses(uid, bid, preview)
    assert res["imported"] == 1


def test_cancelled_payable_not_flagged_as_csv_duplicate(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id

    pay_svc = PayablesService(db)
    p = pay_svc.create_payable(
        uid, bid, PayableCreate(
            description="Retried bill", amount=Decimal("1500.00"),
            bill_date=date(2026, 12, 1), due_date=date(2026, 12, 15),
        )
    )
    pay_svc.cancel_payable(uid, bid, p.id)

    csv_bytes = (
        "description,amount,bill_date,due_date\n"
        "Retried bill,1500.00,2026-12-01,2026-12-15\n"
    ).encode("utf-8")
    preview = CSVImportService(db).preview_expenses(uid, bid, "retry.csv", csv_bytes)
    assert preview.valid_count == 1
    assert preview.duplicate_count == 0


def test_payable_payments_csv_import_disambiguates_and_guards_overpayment(db, workspace):
    from src.services.cashflow_service import CashFlowService

    uid = workspace["user"].id
    bid = workspace["business"].id
    pay_svc = PayablesService(db)
    p = pay_svc.create_payable(
        uid, bid, PayableCreate(
            description="Office Rent", amount=Decimal("5000.00"),
            bill_date=date(2026, 12, 1), due_date=date(2026, 12, 15),
        )
    )
    csv_bytes = (
        "description,bill_date,amount,payment_date,payment_method,reference\n"
        "Office Rent,2026-12-01,3000.00,2026-12-05,Bank Transfer,P1\n"
        "Office Rent,2026-12-01,3000.00,2026-12-05,Bank Transfer,P1\n"
        "Office Rent,2026-12-01,2500.00,2026-12-06,Bank Transfer,P2\n"
        "Unknown Bill,,100.00,2026-12-06,Cash,P3\n"
    ).encode("utf-8")

    importer = CSVImportService(db)
    preview = importer.preview_payable_payments(uid, bid, "pp.csv", csv_bytes)
    assert preview.valid_count == 1
    assert preview.duplicate_count == 1
    assert preview.error_count == 2

    res = importer.commit_payable_payments(uid, bid, preview)
    assert res["imported"] == 1
    view = next(v for v in pay_svc.list_payable_views(uid, bid, as_of=date(2026, 12, 19)) if v.id == p.id)
    assert view.outstanding_balance == Decimal("2000.00")
    assert CashFlowService(db).get_cash_balance(uid, bid, as_of=date(2026, 12, 19))["current_cash"] == Decimal("97000.00")
