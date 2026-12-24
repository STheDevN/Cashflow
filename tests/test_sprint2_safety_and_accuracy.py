"""Sprint 2 verification: Production safety, R2 storage, DB rate limits, snapshots, telemetry, and SME accuracy benchmarks."""

from __future__ import annotations

import io
import json
import logging
from datetime import date, timedelta
from decimal import Decimal

import pytest

from src.config.settings import Settings, _load_or_create_session_secret, get_production_readiness_issues
from src.schemas.auth import UserLogin, UserRegister
from src.schemas.business import BusinessCreate
from src.schemas.invoice import InvoiceCreate, PaymentCreate
from src.schemas.party import PartyCreate
from src.schemas.payable import PayableCreate
from src.services.attachment_service import AttachmentService, R2StorageBackend
from src.services.auth_service import AuthService
from src.services.customer_service import CustomerService
from src.services.forecast_service import ForecastService
from src.services.health_service import FinancialHealthService
from src.services.insight_telemetry_service import InsightTelemetryService, make_insight_key
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.payment_service import PaymentService
from src.services.snapshot_service import ForecastSnapshotService
from src.services.supplier_service import SupplierService
from src.utils.observability import JsonLogFormatter, _sanitize_fields


class _FakeS3Error(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class _FakeS3Client:
    """In-memory stand-in for Cloudflare R2 S3-compatible boto3 client."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, *, Bucket: str, Key: str) -> dict:
        if (Bucket, Key) not in self.objects:
            raise _FakeS3Error("NoSuchKey")
        data, content_type = self.objects[(Bucket, Key)]
        return {"Body": io.BytesIO(data), "ContentType": content_type}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)


def _setup_workspace(db_session, email: str, name: str, opening_cash: str, opening_date: date, threshold: str = "20000"):
    auth = AuthService(db_session)
    user = auth.register_user(UserRegister(name=name, email=email, password="StrongPassword123!"))
    biz = auth.create_workspace(
        user.id,
        BusinessCreate(
            name=f"{name} Co",
            base_currency="INR",
            timezone="Asia/Kolkata",
            opening_cash_balance=Decimal(opening_cash),
            opening_cash_date=opening_date,
            minimum_cash_threshold=Decimal(threshold),
            alert_window_days=14,
        ),
    )
    return user, biz


def test_r2_storage_backend_roundtrip_and_isolation(db):
    u1, b1 = _setup_workspace(db, "r2_one@test.com", "R2 One", "50000", date(2026, 12, 1))
    u2, b2 = _setup_workspace(db, "r2_two@test.com", "R2 Two", "50000", date(2026, 12, 1))
    cust = CustomerService(db).create_customer(u1.id, b1.id, PartyCreate(name="Acme"))
    inv = InvoiceService(db).create_invoice(
        u1.id,
        b1.id,
        InvoiceCreate(
            customer_id=cust.id,
            invoice_number="INV-R2-001",
            issue_date=date(2026, 12, 1),
            due_date=date(2026, 12, 15),
            subtotal=Decimal("10000"),
            status="issued",
        ),
    )

    fake_s3 = _FakeS3Client()
    backend = R2StorageBackend(
        bucket_name="cfiq-prod-attachments",
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        access_key_id="ak",
        secret_access_key="sk",
        s3_client=fake_s3,
    )
    svc = AttachmentService(db, storage_backend=backend)
    pdf_bytes = b"%PDF-1.4\n%fake-invoice\n"

    att = svc.save_attachment(
        u1.id, b1.id, entity_type="invoice", entity_id=inv.id, file_name="../evil.pdf", file_bytes=pdf_bytes
    )
    assert (backend.bucket_name, att.storage_key) in fake_s3.objects

    fetched_att, fetched_bytes = svc.get_attachment_bytes(u1.id, b1.id, att.id)
    assert fetched_att.file_name == "evil.pdf"
    assert fetched_bytes == pdf_bytes

    # Cross-workspace access must be blocked (both wrong-user/right-ws and right-user/wrong-ws)
    with pytest.raises(PermissionError):
        svc.get_attachment_bytes(u2.id, b1.id, att.id)
    with pytest.raises(ValueError, match="not found in this workspace"):
        svc.get_attachment_bytes(u2.id, b2.id, att.id)

    # Deletion removes both DB metadata and R2 object
    svc.delete_attachment(u1.id, b1.id, att.id)
    assert (backend.bucket_name, att.storage_key) not in fake_s3.objects

    # Traversal rejected directly at backend
    with pytest.raises(PermissionError):
        backend.put_bytes("../../outside.pdf", pdf_bytes, content_type="application/pdf")

    # Missing key maps cleanly to FileNotFoundError
    with pytest.raises(FileNotFoundError):
        backend.get_bytes(f"{b1.id}/invoice/does-not-exist.pdf")


def test_production_secret_guard_and_log_redaction(monkeypatch):
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        _load_or_create_session_secret("production")

    monkeypatch.setenv("SESSION_SECRET", "too-short")
    with pytest.raises(RuntimeError, match="24 characters"):
        _load_or_create_session_secret("production")

    settings = Settings(
        app_env="production",
        app_name="CashFlow IQ",
        log_level="INFO",
        database_url="sqlite:///local.db",
        session_secret="short",
        ai_provider="auto",
        groq_api_key=None,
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
        storage_backend="auto",
        r2_endpoint_url=None,
        sentry_dsn=None,
    )
    issues = get_production_readiness_issues(settings)
    assert any("PostgreSQL" in i for i in issues)
    assert any("Cloudflare R2" in i for i in issues)
    assert any("SESSION_SECRET" in i for i in issues)

    redacted = _sanitize_fields({"password": "abc", "session_token": "xyz", "groq_api_key": "gsk_123", "business_id": "b1"})
    assert redacted["password"] == "[REDACTED]"
    assert redacted["session_token"] == "[REDACTED]"
    assert redacted["groq_api_key"] == "[REDACTED]"
    assert redacted["business_id"] == "b1"

    rec = logging.LogRecord("cfiq.events", logging.INFO, "", 0, "auth_login_failed", (), None)
    rec.cfiq_event = "auth_login_failed"
    rec.cfiq_fields = {"api_key": "secret-val", "attempt": 1}
    parsed = json.loads(JsonLogFormatter().format(rec))
    assert parsed["api_key"] == "[REDACTED]"
    assert parsed["attempt"] == 1


def test_db_backed_rate_limiter_and_session_management(db):
    user, _ = _setup_workspace(db, "rl@test.com", "Rate User", "10000", date(2026, 12, 1))
    auth_a = AuthService(db)
    for _ in range(5):
        with pytest.raises(ValueError, match="Invalid email or password"):
            auth_a.authenticate_user(UserLogin(email="rl@test.com", password="WrongPassword!"))

    # A brand new AuthService instance shares lockout via DB state (survives restart/worker switch)
    auth_b = AuthService(db)
    with pytest.raises(ValueError, match="Too many failed attempts"):
        auth_b.authenticate_user(UserLogin(email="rl@test.com", password="StrongPassword123!"))

    # Sessions list & revoke all
    t1 = auth_b.create_session_token(user.id)
    t2 = auth_b.create_session_token(user.id)
    assert len(auth_b.list_active_sessions(user.id)) == 2
    assert auth_b.validate_session_token(t1) is not None
    revoked = auth_b.revoke_all_user_sessions(user.id)
    assert revoked == 2
    assert auth_b.validate_session_token(t1) is None
    assert auth_b.validate_session_token(t2) is None


def test_forecast_snapshot_and_insight_telemetry(db):
    as_of = date(2026, 12, 1)
    user, biz = _setup_workspace(db, "snap@test.com", "Snap User", "50000", as_of - timedelta(days=40))
    cust = CustomerService(db).create_customer(user.id, biz.id, PartyCreate(name="Reliable Client"))
    inv = InvoiceService(db).create_invoice(
        user.id,
        biz.id,
        InvoiceCreate(
            customer_id=cust.id,
            invoice_number="INV-SNAP-1",
            issue_date=as_of,
            due_date=as_of + timedelta(days=15),
            subtotal=Decimal("25000"),
            status="issued",
        ),
    )

    snap_svc = ForecastSnapshotService(db)
    s1 = snap_svc.capture_all_scenarios(user.id, biz.id, horizon_days=30, as_of=as_of)
    # Re-capturing same day upserts instead of duplicating
    s2 = snap_svc.capture_all_scenarios(user.id, biz.id, horizon_days=30, as_of=as_of)
    assert len(s1) == 3
    assert len(s2) == 3
    assert len(snap_svc.list_snapshots(user.id, biz.id)) == 3

    # Actual cash only receives partial 20,000 by target date
    PaymentService(db).record_invoice_payment(
        user.id,
        biz.id,
        inv.id,
        PaymentCreate(amount=Decimal("20000"), payment_date=as_of + timedelta(days=20), payment_method="Bank Transfer"),
    )
    report = snap_svc.get_accuracy_report(user.id, biz.id, as_of=as_of + timedelta(days=30))
    assert report["matured_count"] == 3
    opt_row = next(c for c in report["comparisons"] if c["scenario"] == "optimistic")
    assert opt_row["projected_cash"] == Decimal("75000.00")
    assert opt_row["actual_cash"] == Decimal("70000.00")
    assert opt_row["error"] == Decimal("5000.00")

    # Insight telemetry tracking & usefulness rate
    tel = InsightTelemetryService(db)
    k = make_insight_key("collection_risk", "Overdue invoices")
    tel.record_event(user.id, biz.id, insight_key=k, insight_category="collection_risk", severity="warning", event_type="viewed_records")
    tel.record_event(user.id, biz.id, insight_key=k, insight_category="collection_risk", severity="warning", event_type="acted")
    tel.record_event(user.id, biz.id, insight_key=k, insight_category="collection_risk", severity="warning", event_type="feedback", useful=True, note="Helped me call client")
    tel.record_event(user.id, biz.id, insight_key=k, insight_category="concentration", severity="info", event_type="feedback", useful=False)
    summary = tel.get_summary(user.id, biz.id)
    assert summary["total_events"] == 4
    assert summary["viewed_records"] == 1
    assert summary["acted"] == 1
    assert summary["useful_rate_pct"] == 50.0


def test_sme_benchmark_personas_health_and_forecast_backtest(db):
    """Validate Health Score ordering and history-adjusted Base Case accuracy on 3 realistic SME personas."""
    ref_date = date(2026, 12, 15)
    start_date = ref_date - timedelta(days=120)

    # 1. Healthy Retainer Agency: on-time payments, diversified customers, healthy cash buffer
    u_h, b_h = _setup_workspace(db, "healthy@sme.test", "Healthy Agency", "250000", start_date, "50000")
    for i in range(3):
        c = CustomerService(db).create_customer(u_h.id, b_h.id, PartyCreate(name=f"Retainer {i+1}"))
        for m in range(2):
            inv = InvoiceService(db).create_invoice(
                u_h.id,
                b_h.id,
                InvoiceCreate(
                    customer_id=c.id,
                    invoice_number=f"H-{i}-{m}",
                    issue_date=start_date + timedelta(days=m * 30 + 5),
                    due_date=start_date + timedelta(days=m * 30 + 20),
                    subtotal=Decimal("40000"),
                    status="issued",
                ),
            )
            PaymentService(db).record_invoice_payment(
                u_h.id,
                b_h.id,
                inv.id,
                PaymentCreate(amount=Decimal("40000"), payment_date=start_date + timedelta(days=m * 30 + 19), payment_method="Bank Transfer"),
            )

    # 2. Late-Paying Wholesaler: dominant customer paying consistently 22 days late
    u_w, b_w = _setup_workspace(db, "wholesaler@sme.test", "Late Wholesaler", "100000", start_date, "40000")
    big_c = CustomerService(db).create_customer(u_w.id, b_w.id, PartyCreate(name="Mega Retail"))
    for idx, issue_offset in enumerate([10, 40]):
        inv = InvoiceService(db).create_invoice(
            u_w.id,
            b_w.id,
            InvoiceCreate(
                customer_id=big_c.id,
                invoice_number=f"W-PAST-{idx}",
                issue_date=start_date + timedelta(days=issue_offset),
                due_date=start_date + timedelta(days=issue_offset + 15),
                subtotal=Decimal("60000"),
                status="issued",
            ),
        )
        # Paid 22 days AFTER due date
        PaymentService(db).record_invoice_payment(
            u_w.id,
            b_w.id,
            inv.id,
            PaymentCreate(amount=Decimal("60000"), payment_date=start_date + timedelta(days=issue_offset + 37), payment_method="Bank Transfer"),
        )
    # Upcoming invoice due in 15 days (within 30d horizon, but delayed past 30d under real 22d payment lag!)
    InvoiceService(db).create_invoice(
        u_w.id,
        b_w.id,
        InvoiceCreate(
            customer_id=big_c.id,
            invoice_number="W-UPCOMING",
            issue_date=ref_date,
            due_date=ref_date + timedelta(days=15),
            subtotal=Decimal("80000"),
            status="issued",
        ),
    )

    # 3. Cash-Crunch Studio: overdue receivables + big overdue payable + low cash vs threshold
    u_c, b_c = _setup_workspace(db, "crunch@sme.test", "Crunch Studio", "15000", start_date, "50000")
    cc = CustomerService(db).create_customer(u_c.id, b_c.id, PartyCreate(name="Slow Buyer"))
    InvoiceService(db).create_invoice(
        u_c.id,
        b_c.id,
        InvoiceCreate(
            customer_id=cc.id,
            invoice_number="C-OVERDUE",
            issue_date=ref_date - timedelta(days=45),
            due_date=ref_date - timedelta(days=15),
            subtotal=Decimal("90000"),
            status="issued",
        ),
    )
    sup = SupplierService(db).create_supplier(u_c.id, b_c.id, PartyCreate(name="Landlord"))
    PayablesService(db).create_payable(
        u_c.id,
        b_c.id,
        PayableCreate(
            description="Office Rent",
            supplier_id=sup.id,
            bill_date=ref_date - timedelta(days=20),
            due_date=ref_date - timedelta(days=5),
            amount=Decimal("40000"),
        ),
    )

    health = FinancialHealthService(db)
    h_healthy = health.build_report(u_h.id, b_h.id, as_of=ref_date)
    h_wholesale = health.build_report(u_w.id, b_w.id, as_of=ref_date)
    h_crunch = health.build_report(u_c.id, b_c.id, as_of=ref_date)

    # Score ordering must reflect real business risk
    assert h_healthy.score > h_wholesale.score > h_crunch.score
    assert h_healthy.score_label == "Healthy"
    assert h_crunch.score_label == "At Risk"
    # Wholesaler must be flagged for repeat late pattern (2 late paid invoices)
    assert any("late" in i.title.lower() for i in h_wholesale.insights)
    # Single overdue invoice in Crunch Studio must NOT trigger repeat-late label
    assert not any("repeat late" in i.title.lower() for i in h_crunch.insights)

    # Historical payment adjustment backtest: Base Case pushes W-UPCOMING past 30d window
    fc_w = ForecastService(db).generate_scenarios(u_w.id, b_w.id, horizon_days=30, as_of=ref_date)
    assert fc_w["adjusted_customer_count"] == 1
    # Optimistic assumes ₹80k arrives inside 30d; history-adjusted Base Case knows 15d+22d=37d > 30d
    assert fc_w["optimistic"].total_expected_inflows == Decimal("80000.00")
    assert fc_w["base"].total_expected_inflows == Decimal("0.00")
