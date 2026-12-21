"""Unit and integration tests for invoice calculations, statuses, overpayments, and receivables."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from src.schemas.invoice import InvoiceCreate, PaymentCreate
from src.schemas.party import PartyCreate
from src.services.csv_import_service import CSVImportService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.services.payment_service import PaymentService
from src.services.receivables_service import ReceivablesService
from src.utils.money import ZERO, to_decimal


def test_partial_and_full_payment_updates_status_and_cash(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 19)

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Acme Corp"))
    inv_svc = InvoiceService(db)
    pay_svc = PaymentService(db)

    inv = inv_svc.create_invoice(
        uid,
        bid,
        InvoiceCreate(
            customer_id=cust.id,
            invoice_number="INV-001",
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 25),
            subtotal=Decimal("1000.00"),
            tax_amount=Decimal("180.00"),
            status="issued",
        ),
    )

    view = inv_svc.get_invoice_view(uid, bid, inv.id, as_of=as_of)
    assert view.total_amount == Decimal("1180.00")
    assert view.outstanding_balance == Decimal("1180.00")
    assert view.display_status == "Unpaid"

    # Partial payment
    pay_svc.record_invoice_payment(
        uid, bid, inv.id, PaymentCreate(amount=Decimal("500.00"), payment_date=date(2026, 12, 10))
    )
    view = inv_svc.get_invoice_view(uid, bid, inv.id, as_of=as_of)
    assert view.amount_paid == Decimal("500.00")
    assert view.outstanding_balance == Decimal("680.00")
    assert view.display_status == "Partially paid"

    # Remaining balance
    pay_svc.record_invoice_payment(
        uid, bid, inv.id, PaymentCreate(amount=Decimal("680.00"), payment_date=date(2026, 12, 15))
    )
    view = inv_svc.get_invoice_view(uid, bid, inv.id, as_of=as_of)
    assert view.amount_paid == Decimal("1180.00")
    assert view.outstanding_balance == ZERO
    assert view.display_status == "Paid"


def test_partially_paid_and_overdue_combined_label(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 19)

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Late Client"))
    inv = InvoiceService(db).create_invoice(
        uid,
        bid,
        InvoiceCreate(
            customer_id=cust.id,
            invoice_number="INV-LATE",
            issue_date=date(2026, 11, 1),
            due_date=date(2026, 11, 30),
            subtotal=Decimal("2000.00"),
            tax_amount=ZERO,
            status="issued",
        ),
    )
    PaymentService(db).record_invoice_payment(
        uid, bid, inv.id, PaymentCreate(amount=Decimal("750.00"), payment_date=date(2026, 12, 2))
    )

    view = InvoiceService(db).get_invoice_view(uid, bid, inv.id, as_of=as_of)
    assert view.is_overdue is True
    assert view.overdue_days == 19
    assert view.display_status == "Partially paid · Overdue"
    assert view.outstanding_balance == Decimal("1250.00")


def test_overpayment_tracked_as_unapplied_credit_not_negative_balance(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Generous Client"))
    inv = InvoiceService(db).create_invoice(
        uid,
        bid,
        InvoiceCreate(
            customer_id=cust.id,
            invoice_number="INV-OVER",
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 30),
            subtotal=Decimal("500.00"),
            tax_amount=ZERO,
            status="issued",
        ),
    )
    PaymentService(db).record_invoice_payment(
        uid, bid, inv.id, PaymentCreate(amount=Decimal("650.00"), payment_date=date(2026, 12, 5))
    )

    view = InvoiceService(db).get_invoice_view(uid, bid, inv.id, as_of=date(2026, 12, 19))
    assert view.outstanding_balance == ZERO
    assert view.unapplied_credit == Decimal("150.00")
    assert view.display_status == "Paid"


def test_draft_and_cancelled_excluded_from_receivables(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    as_of = date(2026, 12, 19)

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Beta LLC"))
    inv_svc = InvoiceService(db)

    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-DRAFT",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 10),
            subtotal=Decimal("9000.00"), status="draft",
        )
    )
    inv_cancel = inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-VOID",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 10),
            subtotal=Decimal("4000.00"), status="issued",
        )
    )
    inv_svc.cancel_invoice(uid, bid, inv_cancel.id)

    inv_svc.create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-LIVE",
            issue_date=date(2026, 11, 1), due_date=date(2026, 11, 10),
            subtotal=Decimal("3000.00"), status="issued",
        )
    )

    rec = ReceivablesService(db).get_summary(uid, bid, as_of=as_of)
    assert rec["total_receivables"] == Decimal("3000.00")
    assert rec["overdue_receivables"] == Decimal("3000.00")
    assert rec["aging_buckets"]["31–60 days"] == Decimal("3000.00")


def test_decimal_precision_and_payment_reversal(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id

    assert to_decimal("0.1") + to_decimal("0.2") == Decimal("0.30")

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Gamma Inc"))
    inv = InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-REV",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 31),
            subtotal=Decimal("333.33"), tax_amount=Decimal("60.00"), status="issued",
        )
    )
    payment, tx = PaymentService(db).record_invoice_payment(
        uid, bid, inv.id, PaymentCreate(amount=Decimal("393.33"), payment_date=date(2026, 12, 5))
    )
    assert tx.is_reversed is False

    PaymentService(db).reverse_invoice_payment(uid, bid, payment.id)
    assert tx.is_reversed is True
    view = InvoiceService(db).get_invoice_view(uid, bid, inv.id, as_of=date(2026, 12, 19))
    assert view.outstanding_balance == Decimal("393.33")


def test_csv_import_validation_and_duplicate_detection(db, workspace):
    uid = workspace["user"].id
    bid = workspace["business"].id
    csv_data = (
        "invoice_number,customer_name,issue_date,due_date,subtotal,tax_amount,status\n"
        "INV-CSV-1,Acme One,2026-12-01,2026-12-30,1000.00,180.00,issued\n"
        "INV-CSV-1,Acme One,2026-12-01,2026-12-30,1000.00,180.00,issued\n"
        "INV-CSV-BAD,Acme One,2026-12-20,2026-12-10,500.00,0,issued\n"
    ).encode("utf-8")

    importer = CSVImportService(db)
    preview = importer.preview_invoices(uid, bid, "test.csv", csv_data)
    assert preview.valid_count == 1
    assert preview.duplicate_count == 1
    assert preview.error_count == 1

    result = importer.commit_invoices(uid, bid, preview)
    assert result["imported"] == 1


def test_paid_invoice_cannot_revert_to_draft_and_empty_csv_validates_headers(db, workspace):
    from src.schemas.invoice import InvoiceUpdate

    uid = workspace["user"].id
    bid = workspace["business"].id
    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Lock Client"))
    inv = InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-LOCK",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 30),
            subtotal=Decimal("500.00"), status="issued",
        )
    )
    PaymentService(db).record_invoice_payment(
        uid, bid, inv.id, PaymentCreate(amount=Decimal("200.00"), payment_date=date(2026, 12, 5))
    )
    with pytest.raises(ValueError, match="Cannot revert"):
        InvoiceService(db).update_invoice(uid, bid, inv.id, InvoiceUpdate(status="draft"))

    # Header-only CSV missing required columns must fail validation
    with pytest.raises(ValueError, match="Missing required CSV columns"):
        CSVImportService(db).preview_invoices(uid, bid, "empty_bad.csv", b"foo,bar\n")


def test_party_csv_import_writes_audit_log_and_archived_customer_flagged(db, workspace):
    from src.database.repositories import AuditLogRepository

    uid = workspace["user"].id
    bid = workspace["business"].id
    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Old Archived"))
    CustomerService(db).archive_customer(uid, bid, cust.id)

    inv_csv = (
        "invoice_number,customer_name,issue_date,due_date,subtotal,tax_amount,status\n"
        "INV-ARCH-1,Old Archived,2026-12-01,2026-12-30,1000.00,0,issued\n"
    ).encode("utf-8")
    preview = CSVImportService(db).preview_invoices(uid, bid, "arch.csv", inv_csv)
    assert preview.valid_count == 1
    assert "archived customer" in preview.rows[0].message.lower()

    party_csv = "name,email\nNew CSV Cust,  NEW@EXAMPLE.COM  \n".encode("utf-8")
    ppreview = CSVImportService(db).preview_parties(uid, bid, "customers", "custs.csv", party_csv)
    CSVImportService(db).commit_parties(uid, bid, ppreview)
    audits = AuditLogRepository(db).list(bid, limit=50)
    assert any(a.action == "create_customer" for a in audits)


def test_invoice_payments_csv_import_updates_balance_and_cash_and_deduplicates(db, workspace):
    from src.services.cashflow_service import CashFlowService

    uid = workspace["user"].id
    bid = workspace["business"].id
    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="CSV Pay Client"))
    inv = InvoiceService(db).create_invoice(
        uid, bid, InvoiceCreate(
            customer_id=cust.id, invoice_number="INV-PAY-1",
            issue_date=date(2026, 12, 1), due_date=date(2026, 12, 30),
            subtotal=Decimal("1000.00"), status="issued",
        )
    )

    csv_bytes = (
        "invoice_number,amount,payment_date,payment_method,reference\n"
        "INV-PAY-1,600.00,2026-12-05,Bank Transfer,REF-1\n"
        "INV-PAY-1,600.00,2026-12-05,Bank Transfer,REF-1\n"
        "INV-PAY-1,500.00,2026-12-06,UPI,REF-2\n"
        "INV-MISSING,100.00,2026-12-06,UPI,REF-3\n"
    ).encode("utf-8")

    importer = CSVImportService(db)
    preview = importer.preview_invoice_payments(uid, bid, "inv_pay.csv", csv_bytes)
    assert preview.valid_count == 2
    assert preview.duplicate_count == 1
    assert preview.error_count == 1
    assert "unapplied credit" in preview.rows[2].message.lower()

    res = importer.commit_invoice_payments(uid, bid, preview)
    assert res["imported"] == 2
    view = InvoiceService(db).get_invoice_view(uid, bid, inv.id, as_of=date(2026, 12, 19))
    assert view.amount_paid == Decimal("1100.00")
    assert view.outstanding_balance == ZERO
    assert view.unapplied_credit == Decimal("100.00")
    assert CashFlowService(db).get_cash_balance(uid, bid, as_of=date(2026, 12, 19))["current_cash"] == Decimal("101100.00")
