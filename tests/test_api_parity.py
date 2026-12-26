"""FastAPI parity tests verifying HttpOnly cookie auth, workspace isolation, and full financial flows."""

from __future__ import annotations

from datetime import date, timedelta

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from api.deps import SESSION_COOKIE_NAME, get_db
from api.main import app
from src.database.connection import Base, create_db_engine


def _client(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'api_parity.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False, future=True)

    def _override_db():
        session = SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), engine


def test_api_httponly_cookie_auth_isolation_and_full_flow(tmp_path):
    client, engine = _client(tmp_path)
    try:
        # 1. Health check
        assert client.get("/api/health").json()["status"] == "ok"

        # 2. Protected route rejects anonymous call
        assert client.get("/api/auth/me").status_code == 401

        # 3. Register User A -> HttpOnly cookie set
        r_reg = client.post(
            "/api/auth/register",
            json={"name": "Owner A", "email": "apia@test.com", "password": "StrongPassword123!"},
        )
        assert r_reg.status_code == 201
        assert SESSION_COOKIE_NAME in client.cookies
        set_cookie_header = r_reg.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie_header

        # 4. Create workspace A
        today = date.today()
        ws_a = client.post(
            "/api/auth/workspaces",
            json={
                "name": "Alpha Studio",
                "base_currency": "INR",
                "timezone": "Asia/Kolkata",
                "opening_cash_balance": "100000.00",
                "opening_cash_date": (today - timedelta(days=30)).isoformat(),
                "minimum_cash_threshold": "25000.00",
                "alert_window_days": 14,
            },
        )
        assert ws_a.status_code == 201
        biz_a_id = ws_a.json()["id"]
        hdr_a = {"X-Business-Id": biz_a_id}

        # 5. Customer + Invoice + Partial Payment -> exact cash ledger update
        cust = client.post("/api/parties/customers", json={"name": "Orbit Client"}, headers=hdr_a)
        assert cust.status_code == 201
        cust_id = cust.json()["id"]

        inv = client.post(
            "/api/invoices",
            json={
                "customer_id": cust_id,
                "invoice_number": "INV-API-1",
                "issue_date": today.isoformat(),
                "due_date": (today + timedelta(days=10)).isoformat(),
                "subtotal": "50000.00",
                "tax_amount": "0.00",
                "status": "issued",
            },
            headers=hdr_a,
        )
        assert inv.status_code == 201
        inv_id = inv.json()["id"]

        pay = client.post(
            f"/api/invoices/{inv_id}/payments",
            json={"amount": "30000.00", "payment_date": today.isoformat(), "payment_method": "Bank Transfer"},
            headers=hdr_a,
        )
        assert pay.status_code == 201

        ov = client.get("/api/dashboard/overview", headers=hdr_a)
        assert ov.status_code == 200
        assert ov.json()["kpis"]["current_cash"] == "130000.00"
        assert ov.json()["kpis"]["outstanding_receivables"] == "20000.00"

        # 6. Credit confirmation guard on invoice edit below amount_paid
        bad_edit = client.patch(
            f"/api/invoices/{inv_id}",
            json={"subtotal": "20000.00", "tax_amount": "0.00"},
            headers=hdr_a,
        )
        assert bad_edit.status_code == 409
        ok_edit = client.patch(
            f"/api/invoices/{inv_id}",
            json={"subtotal": "20000.00", "tax_amount": "0.00", "confirm_unapplied_credit": True},
            headers=hdr_a,
        )
        assert ok_edit.status_code == 200
        assert ok_edit.json()["unapplied_credit"] == "10000.00"

        # 7. Payables, scenarios, what-if, snapshots, health, copilot, reports, backup
        assert client.post(
            "/api/payables",
            json={"description": "Cloud bill", "amount": "5000.00", "bill_date": today.isoformat(), "due_date": (today + timedelta(days=5)).isoformat()},
            headers=hdr_a,
        ).status_code == 201

        assert client.get("/api/cashflow/scenarios?horizon_days=30", headers=hdr_a).status_code == 200
        assert client.post("/api/cashflow/what-if", json={"collection_delay_days": 15, "collection_rate_pct": 90}, headers=hdr_a).status_code == 200
        assert client.post("/api/cashflow/snapshots?horizon_days=30", headers=hdr_a).json()["saved"] == 3
        assert client.get("/api/dashboard/health-report", headers=hdr_a).status_code == 200
        assert client.post("/api/ai/ask", json={"question": "How much money do I need to pay this week?"}, headers=hdr_a).status_code == 200
        assert client.get(
            f"/api/reports/export/csv/receivables?start_date={(today - timedelta(days=30)).isoformat()}&end_date={today.isoformat()}",
            headers=hdr_a,
        ).status_code == 200
        assert client.get("/api/settings/backup/export", headers=hdr_a).json()["backup_version"] == "2.0"

        # 8. Register User B -> must be denied access to Workspace A (403)
        client.post("/api/auth/logout")
        assert client.get("/api/auth/me").status_code == 401

        client.post(
            "/api/auth/register",
            json={"name": "Owner B", "email": "apib@test.com", "password": "StrongPassword123!"},
        )
        assert client.get("/api/dashboard/overview", headers=hdr_a).status_code == 403
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
