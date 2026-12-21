"""Shared test fixtures using an isolated in-memory SQLite database."""

from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

# Ensure the project root is importable when invoking `pytest` directly.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.database.connection import Base, create_db_engine
from src.schemas.auth import UserRegister
from src.schemas.business import BusinessCreate
from src.services.auth_service import AuthService


@pytest.fixture()
def db():
    """Provide a clean transactional SQLAlchemy session per test."""
    engine = create_db_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False, future=True)
    session = Session()
    try:
        yield session
        session.commit()
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def workspace(db):
    """Create a user and business workspace for tests."""
    auth = AuthService(db)
    user = auth.register_user(
        UserRegister(
            name="Test Owner",
            email="owner@cashflow.test",
            password="StrongPassword123",
        )
    )
    biz = auth.create_workspace(
        user.id,
        BusinessCreate(
            name="Meridian Studio",
            business_type="Service Business / Agency",
            base_currency="INR",
            timezone="Asia/Kolkata",
            opening_cash_balance=Decimal("100000.00"),
            opening_cash_date=date(2026, 12, 1),
            minimum_cash_threshold=Decimal("50000.00"),
            alert_window_days=14,
        ),
    )
    return {"user": user, "business": biz}
