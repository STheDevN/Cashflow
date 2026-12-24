"""Authentication and business workspace management service."""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

import requests
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from src.config.settings import DEFAULT_EXPENSE_CATEGORIES, DEFAULT_INCOME_CATEGORIES, get_settings
from src.database.models import AuthRateLimit, Business, Invoice, PasswordResetToken, Payable, User, UserSession
from src.database.repositories import (
    AuditLogRepository,
    BusinessRepository,
    CategoryRepository,
    UserRepository,
    assert_workspace_access,
)
from src.schemas.auth import PasswordResetConfirm, UserLogin, UserRegister
from src.schemas.business import BusinessCreate, BusinessUpdate
from src.utils.dates import today_in_timezone, utc_now
from src.utils.observability import log_event
from src.utils.security import hash_password, verify_password
from src.utils.validators import normalize_email

logger = logging.getLogger(__name__)

SESSION_TTL_SECONDS = 7 * 24 * 3600  # 7 days
RESET_TTL_MINUTES = 30
RATE_LIMIT_MAX_ATTEMPTS = 5
RATE_LIMIT_WINDOW_SECONDS = 900
RESEND_EMAILS_URL = "https://api.resend.com/emails"


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class AuthService:
    """Handles user registration, login, and authorized workspace access."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.businesses = BusinessRepository(db)
        self.categories = CategoryRepository(db)
        self.audit = AuditLogRepository(db)

    def register_user(self, payload: UserRegister) -> User:
        existing = self.users.get_by_email(payload.email)
        if existing is not None:
            raise ValueError("An account with this email already exists.")
        pw_hash = hash_password(payload.password)
        return self.users.create(name=payload.name, email=payload.email, password_hash=pw_hash)

    # --- DB-backed persistent rate limiting (shared across restarts/workers) ---

    def _check_rate_limit(self, scope: str, identifier: str) -> None:
        norm = (identifier or "").strip().lower()[:255]
        now = utc_now()
        row = (
            self.db.query(AuthRateLimit)
            .filter(AuthRateLimit.scope == scope, AuthRateLimit.identifier == norm)
            .first()
        )
        if row is None:
            return
        if row.locked_until is not None and _as_utc(row.locked_until) > now:
            retry_sec = max(1, int((_as_utc(row.locked_until) - now).total_seconds()))
            retry_min = max(1, (retry_sec + 59) // 60)
            raise ValueError(
                f"Too many failed attempts. Please wait about {retry_min} minute(s) before trying again."
            )
        if (now - _as_utc(row.window_started_at)).total_seconds() >= RATE_LIMIT_WINDOW_SECONDS:
            self.db.delete(row)
            self.db.flush()

    def _record_rate_limit_failure(self, scope: str, identifier: str) -> None:
        norm = (identifier or "").strip().lower()[:255]
        now = utc_now()
        row = (
            self.db.query(AuthRateLimit)
            .filter(AuthRateLimit.scope == scope, AuthRateLimit.identifier == norm)
            .first()
        )
        if row is None:
            row = AuthRateLimit(
                scope=scope,
                identifier=norm,
                failure_count=1,
                window_started_at=now,
                locked_until=None,
            )
            self.db.add(row)
        else:
            if (now - _as_utc(row.window_started_at)).total_seconds() >= RATE_LIMIT_WINDOW_SECONDS:
                row.failure_count = 1
                row.window_started_at = now
                row.locked_until = None
            else:
                row.failure_count += 1
            if row.failure_count >= RATE_LIMIT_MAX_ATTEMPTS:
                row.locked_until = now + timedelta(seconds=RATE_LIMIT_WINDOW_SECONDS)
        self.db.flush()

    def _reset_rate_limit(self, scope: str, identifier: str) -> None:
        norm = (identifier or "").strip().lower()[:255]
        row = (
            self.db.query(AuthRateLimit)
            .filter(AuthRateLimit.scope == scope, AuthRateLimit.identifier == norm)
            .first()
        )
        if row is not None:
            self.db.delete(row)
            self.db.flush()

    def authenticate_user(self, payload: UserLogin) -> User:
        self._check_rate_limit("login", payload.email)
        user = self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.password_hash):
            self._record_rate_limit_failure("login", payload.email)
            log_event("auth_login_failed", level="warning", email_hash=_hash_token(payload.email)[:12])
            raise ValueError(
                "Invalid email or password. Passwords are case-sensitive — check Caps Lock or use 'Forgot Password' to reset."
            )
        self._reset_rate_limit("login", payload.email)
        log_event("auth_login_succeeded", user_id=user.id)
        return user

    # --- Persistent signed session tokens ---

    def _serializer(self) -> URLSafeTimedSerializer:
        return URLSafeTimedSerializer(get_settings().session_secret, salt="cfiq-session")

    def create_session_token(self, user_id: str) -> str:
        """Create a DB-backed, HMAC-signed persistent session token."""
        raw_token = secrets.token_urlsafe(32)
        expires_at = utc_now() + timedelta(seconds=SESSION_TTL_SECONDS)
        record = UserSession(
            user_id=user_id,
            token_hash=_hash_token(raw_token),
            expires_at=expires_at,
        )
        self.db.add(record)
        self.db.flush()
        return self._serializer().dumps({"u": user_id, "t": raw_token})

    def validate_session_token(self, signed_token: str | None) -> User | None:
        """Verify HMAC signature, expiry, and DB revocation status for a session token."""
        if not signed_token:
            return None
        try:
            data = self._serializer().loads(signed_token, max_age=SESSION_TTL_SECONDS)
        except (BadSignature, SignatureExpired, ValueError):
            return None
        raw_token = data.get("t")
        user_id = data.get("u")
        if not raw_token or not user_id:
            return None

        record = (
            self.db.query(UserSession)
            .filter(
                UserSession.token_hash == _hash_token(raw_token),
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
            .first()
        )
        if record is None or _as_utc(record.expires_at) <= utc_now():
            return None
        return self.users.get_by_id(user_id)

    def revoke_session_token(self, signed_token: str | None) -> None:
        """Revoke a session token immediately so it can never be reused."""
        if not signed_token:
            return
        try:
            data = self._serializer().loads(signed_token, max_age=SESSION_TTL_SECONDS * 2)
        except (BadSignature, SignatureExpired, ValueError):
            return
        raw_token = data.get("t")
        if not raw_token:
            return
        record = (
            self.db.query(UserSession)
            .filter(UserSession.token_hash == _hash_token(raw_token))
            .first()
        )
        if record is not None and record.revoked_at is None:
            record.revoked_at = utc_now()
            self.db.flush()

    def list_active_sessions(self, user_id: str) -> list[UserSession]:
        """Return currently active (unrevoked, unexpired) sessions for a user."""
        now = utc_now()
        rows = (
            self.db.query(UserSession)
            .filter(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .order_by(UserSession.created_at.desc())
            .all()
        )
        return [r for r in rows if _as_utc(r.expires_at) > now]

    def revoke_all_user_sessions(self, user_id: str) -> int:
        """Revoke every active session for a user (used after password reset or security action)."""
        now = utc_now()
        active = (
            self.db.query(UserSession)
            .filter(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
            .all()
        )
        for sess in active:
            sess.revoked_at = now
        self.db.flush()
        log_event("auth_sessions_revoked_all", user_id=user_id, count=len(active))
        return len(active)

    # --- Password reset flow (email via Resend, or dev code in local mode) ---

    def request_password_reset(self, email: str) -> dict[str, str | bool | None]:
        """Generate a single-use 6-digit password reset code."""
        normalized = normalize_email(email)
        self._check_rate_limit("reset", normalized)
        self._record_rate_limit_failure("reset", normalized)
        user = self.users.get_by_email(normalized)
        settings = get_settings()
        is_prod = settings.app_env.lower() == "production"
        email_configured = bool(settings.resend_api_key and settings.reminder_from_email)

        if is_prod and not email_configured:
            raise RuntimeError("Email delivery is not configured for password resets in production.")

        if user is None:
            # Avoid leaking account existence in production.
            if is_prod:
                return {"sent": True, "delivery": "email", "dev_code": None}
            raise ValueError(f"No account found for '{normalized}'.")

        # Invalidate any earlier unused reset tokens for this user.
        now = utc_now()
        for old in (
            self.db.query(PasswordResetToken)
            .filter(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .all()
        ):
            old.used_at = now

        code = f"{secrets.randbelow(1_000_000):06d}"
        reset_row = PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_token(code),
            expires_at=now + timedelta(minutes=RESET_TTL_MINUTES),
        )
        self.db.add(reset_row)
        self.db.flush()

        if email_configured:
            self._send_reset_email(normalized, code, settings)
            return {"sent": True, "delivery": "email", "dev_code": None}

        return {"sent": True, "delivery": "local_dev", "dev_code": code}

    @staticmethod
    def _send_reset_email(to_email: str, code: str, settings) -> None:
        resp = requests.post(
            RESEND_EMAILS_URL,
            headers={
                "Authorization": f"Bearer {settings.resend_api_key.strip()}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.reminder_from_email.strip(),
                "to": [to_email],
                "subject": "CashFlow IQ — Password Reset Code",
                "text": (
                    f"Your CashFlow IQ password reset code is: {code}\n\n"
                    f"This code expires in {RESET_TTL_MINUTES} minutes. "
                    "If you did not request this, you can safely ignore this email."
                ),
            },
            timeout=15,
        )
        resp.raise_for_status()

    def reset_password(self, payload: PasswordResetConfirm) -> User:
        """Verify reset code, update password hash, and revoke existing sessions."""
        user = self.users.get_by_email(payload.email)
        if user is None:
            raise ValueError("Invalid email or reset code.")

        token_hash = _hash_token(payload.reset_code)
        record = (
            self.db.query(PasswordResetToken)
            .filter(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.token_hash == token_hash,
                PasswordResetToken.used_at.is_(None),
            )
            .order_by(PasswordResetToken.created_at.desc())
            .first()
        )
        if record is None or _as_utc(record.expires_at) <= utc_now():
            raise ValueError("Invalid or expired reset code. Request a new one.")

        user.password_hash = hash_password(payload.new_password)
        record.used_at = utc_now()
        self.revoke_all_user_sessions(user.id)
        self.db.flush()
        return user

    def get_user_workspaces(self, user_id: str) -> list[Business]:
        return self.businesses.list_for_user(user_id)

    def get_authorized_business(self, user_id: str, business_id: str) -> Business:
        assert_workspace_access(self.db, user_id, business_id)
        business = self.businesses.get_by_id(business_id)
        if business is None:
            raise PermissionError("Business workspace not found.")
        return business

    def create_workspace(self, user_id: str, payload: BusinessCreate) -> Business:
        user = self.users.get_by_id(user_id)
        if user is None:
            raise PermissionError("Authenticated user not found.")

        effective_date = payload.opening_cash_date or today_in_timezone(payload.timezone)
        business = self.businesses.create_with_owner(
            owner_user_id=user_id,
            name=payload.name,
            business_type=payload.business_type,
            base_currency=payload.base_currency,
            timezone=payload.timezone,
            opening_cash_balance=payload.opening_cash_balance,
            opening_cash_date=effective_date,
            minimum_cash_threshold=payload.minimum_cash_threshold,
            alert_window_days=payload.alert_window_days,
        )
        self._seed_default_categories(business.id)
        self.audit.log(
            business.id,
            user_id=user_id,
            action="create_workspace",
            entity_type="business",
            entity_id=business.id,
            after={"name": business.name, "currency": business.base_currency},
        )
        return business

    def update_workspace(self, user_id: str, business_id: str, payload: BusinessUpdate) -> Business:
        business = self.get_authorized_business(user_id, business_id)
        before = {
            "name": business.name,
            "business_type": business.business_type,
            "base_currency": business.base_currency,
            "timezone": business.timezone,
            "opening_cash_balance": str(business.opening_cash_balance),
            "opening_cash_date": str(business.opening_cash_date),
            "minimum_cash_threshold": str(business.minimum_cash_threshold),
            "alert_window_days": business.alert_window_days,
            "ai_consent_external": business.ai_consent_external,
        }
        data = payload.model_dump(exclude_unset=True)
        if (
            "base_currency" in data
            and data["base_currency"] is not None
            and data["base_currency"].upper() != (business.base_currency or "").upper()
        ):
            has_invoices = (
                self.db.query(Invoice.id).filter(Invoice.business_id == business_id).first() is not None
            )
            has_payables = (
                self.db.query(Payable.id).filter(Payable.business_id == business_id).first() is not None
            )
            if has_invoices or has_payables:
                raise ValueError(
                    "Base currency cannot be changed after invoices or payables exist "
                    "(to avoid mixing currencies without FX conversion)."
                )
        for field_name, value in data.items():
            if value is not None or field_name == "opening_cash_date":
                setattr(business, field_name, value)
        self.db.flush()

        after = {
            "name": business.name,
            "business_type": business.business_type,
            "base_currency": business.base_currency,
            "timezone": business.timezone,
            "opening_cash_balance": str(business.opening_cash_balance),
            "opening_cash_date": str(business.opening_cash_date),
            "minimum_cash_threshold": str(business.minimum_cash_threshold),
            "alert_window_days": business.alert_window_days,
            "ai_consent_external": business.ai_consent_external,
        }
        self.audit.log(
            business_id,
            user_id=user_id,
            action="update_workspace",
            entity_type="business",
            entity_id=business_id,
            before=before,
            after=after,
        )
        return business

    def delete_workspace(self, user_id: str, business_id: str) -> None:
        membership = assert_workspace_access(self.db, user_id, business_id)
        if membership.role != "owner":
            raise PermissionError("Only the workspace owner can delete the workspace.")
        business = self.businesses.get_by_id(business_id)
        if business is not None:
            self.businesses.delete(business)

    def _seed_default_categories(self, business_id: str) -> None:
        for name in DEFAULT_EXPENSE_CATEGORIES:
            if not self.categories.get_by_name(business_id, name, "expense"):
                self.categories.create(business_id, name=name, category_type="expense", is_default=True)
        for name in DEFAULT_INCOME_CATEGORIES:
            if not self.categories.get_by_name(business_id, name, "income"):
                self.categories.create(business_id, name=name, category_type="income", is_default=True)
