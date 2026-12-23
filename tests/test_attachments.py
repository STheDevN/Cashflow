"""Tests for secure PDF/image document attachments and human-reviewed field extraction."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from src.ai.document_extractor import extract_document_fields, parse_extracted_json
from src.config.settings import Settings
from src.database.repositories import AuditLogRepository
from src.schemas.auth import UserRegister
from src.schemas.business import BusinessCreate
from src.schemas.invoice import InvoiceCreate
from src.schemas.party import PartyCreate
from src.schemas.payable import PayableCreate
from src.services.attachment_service import AttachmentService
from src.services.auth_service import AuthService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService

FAKE_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
FAKE_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfakeimage"


def test_attachment_upload_download_delete_and_audit(db, workspace, tmp_path):
    uid = workspace["user"].id
    bid = workspace["business"].id

    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Doc Client"))
    inv = InvoiceService(db).create_invoice(
        uid,
        bid,
        InvoiceCreate(
            customer_id=cust.id,
            invoice_number="INV-DOC-1",
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 30),
            subtotal=Decimal("2500.00"),
            status="issued",
        ),
    )
    pay = PayablesService(db).create_payable(
        uid,
        bid,
        PayableCreate(description="Power bill", amount=Decimal("1200.00"), bill_date=date(2026, 12, 2)),
    )

    svc = AttachmentService(db, storage_root=tmp_path)
    att_pdf = svc.save_attachment(
        uid, bid, entity_type="invoice", entity_id=inv.id, file_name="invoice 01.pdf", file_bytes=FAKE_PDF
    )
    att_png = svc.save_attachment(
        uid, bid, entity_type="payable", entity_id=pay.id, file_name="receipt.png", file_bytes=FAKE_PNG
    )

    assert len(svc.list_attachments(uid, bid, entity_type="invoice", entity_id=inv.id)) == 1
    assert len(svc.list_attachments(uid, bid, entity_type="payable", entity_id=pay.id)) == 1

    got_att, got_bytes = svc.get_attachment_bytes(uid, bid, att_pdf.id)
    assert got_att.mime_type == "application/pdf"
    assert got_bytes == FAKE_PDF

    svc.delete_attachment(uid, bid, att_png.id)
    assert svc.list_attachments(uid, bid, entity_type="payable", entity_id=pay.id) == []

    actions = [a.action for a in AuditLogRepository(db).list(bid, limit=50)]
    assert "upload_attachment" in actions
    assert "delete_attachment" in actions


def test_attachment_validation_and_workspace_isolation(db, workspace, tmp_path):
    uid = workspace["user"].id
    bid = workspace["business"].id
    cust = CustomerService(db).create_customer(uid, bid, PartyCreate(name="Secure Client"))
    inv = InvoiceService(db).create_invoice(
        uid,
        bid,
        InvoiceCreate(
            customer_id=cust.id,
            invoice_number="INV-SEC-1",
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 30),
            subtotal=Decimal("500.00"),
            status="issued",
        ),
    )

    svc = AttachmentService(db, storage_root=tmp_path)
    with pytest.raises(ValueError, match="Unsupported file type"):
        svc.save_attachment(uid, bid, entity_type="invoice", entity_id=inv.id, file_name="evil.exe", file_bytes=b"MZ123")

    with pytest.raises(ValueError, match="does not match a valid PDF"):
        svc.save_attachment(uid, bid, entity_type="invoice", entity_id=inv.id, file_name="fake.pdf", file_bytes=b"not a pdf")

    att = svc.save_attachment(uid, bid, entity_type="invoice", entity_id=inv.id, file_name="real.pdf", file_bytes=FAKE_PDF)

    auth = AuthService(db)
    attacker = auth.register_user(UserRegister(name="Other", email="att_other@test.com", password="OtherPassword123"))
    auth.create_workspace(attacker.id, BusinessCreate(name="Other Biz"))

    with pytest.raises(PermissionError):
        svc.get_attachment_bytes(attacker.id, bid, att.id)
    with pytest.raises(PermissionError):
        svc.delete_attachment(attacker.id, bid, att.id)


def test_document_extractor_parsing_and_groq_vision_consent(monkeypatch):
    parsed = parse_extracted_json(
        '```json\n{"invoice_number": "INV-900", "counterparty_name": "SunTech", "issue_date": "2026-12-01", "due_date": "2026-12-31", "subtotal": 1000, "tax_amount": 180, "total_amount": 1180, "description": "Consulting"}\n```',
        "test",
    )
    assert parsed.invoice_number == "INV-900"
    assert parsed.counterparty_name == "SunTech"
    assert parsed.total_amount == Decimal("1180.00")

    fake_settings = Settings(
        app_env="test",
        app_name="CashFlow IQ",
        log_level="INFO",
        database_url="sqlite:///:memory:",
        session_secret="test-session-secret",
        ai_provider="groq",
        groq_api_key="test-key",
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

    mock_post = MagicMock()
    monkeypatch.setattr("src.ai.document_extractor.requests.post", mock_post)

    # Consent off -> never calls Groq
    no_ai = extract_document_fields(
        FAKE_PNG, "bill.png", "image/png", doc_kind="bill/expense", allow_external_ai=False, settings=fake_settings
    )
    assert no_ai.extractor_used == "manual_only"
    assert mock_post.call_count == 0

    # Consent on -> calls Groq Vision
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": '{"invoice_number":"BILL-7","counterparty_name":"PowerCo","issue_date":"2026-12-05","due_date":"2026-12-20","subtotal":500,"tax_amount":0,"total_amount":500,"description":"Power"}'
                }
            }
        ]
    }
    mock_post.return_value = mock_resp

    res = extract_document_fields(
        FAKE_PNG, "bill.png", "image/png", doc_kind="bill/expense", allow_external_ai=True, settings=fake_settings
    )
    assert res.extractor_used == "groq_vision"
    assert res.counterparty_name == "PowerCo"
    assert res.total_amount == Decimal("500.00")
    assert mock_post.call_args.kwargs["json"]["model"] == "meta-llama/llama-4-scout-17b-16e-instruct"
