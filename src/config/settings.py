"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


SUPPORTED_CURRENCIES: dict[str, str] = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "AED": "AED ",
    "SGD": "S$",
    "CAD": "C$",
    "AUD": "A$",
}

COMMON_TIMEZONES: list[str] = [
    "Asia/Kolkata",
    "UTC",
    "America/New_York",
    "America/Chicago",
    "America/Los_Angeles",
    "Europe/London",
    "Europe/Berlin",
    "Asia/Dubai",
    "Asia/Singapore",
    "Australia/Sydney",
]

BUSINESS_TYPES: list[str] = [
    "Service Business / Agency",
    "Consultancy / Studio",
    "Freelancer / Independent",
    "Retail / Trading",
    "Distribution / Wholesale",
    "SaaS / Digital Product",
    "Other Small Business",
]

PAYMENT_METHODS: list[str] = [
    "Bank Transfer",
    "UPI",
    "Card",
    "Cash",
    "Cheque",
    "Online Payment",
    "Other",
]

DEFAULT_EXPENSE_CATEGORIES: list[str] = [
    "Rent & Utilities",
    "Salaries & Contractors",
    "Suppliers & Inventory",
    "Software & Subscriptions",
    "Marketing & Advertising",
    "Office & Operations",
    "Travel & Transport",
    "Professional Fees",
    "Taxes & Compliance",
    "Miscellaneous",
]

DEFAULT_INCOME_CATEGORIES: list[str] = [
    "Invoice Payments",
    "Client Retainer",
    "Other Business Income",
    "Refunds Received",
]


@dataclass(frozen=True)
class Settings:
    """Runtime settings for CashFlow IQ."""

    app_env: str
    app_name: str
    log_level: str
    database_url: str
    session_secret: str
    ai_provider: str
    groq_api_key: str | None
    groq_model: str
    groq_vision_model: str
    gemini_api_key: str | None
    gemini_model: str
    ai_enabled: bool
    resend_api_key: str | None
    reminder_from_email: str | None
    r2_account_id: str | None
    r2_access_key_id: str | None
    r2_secret_access_key: str | None
    r2_bucket_name: str | None
    default_currency: str
    default_timezone: str
    max_upload_size_mb: int
    storage_backend: str = "auto"
    r2_endpoint_url: str | None = None
    sentry_dsn: str | None = None

    @property
    def is_r2_configured(self) -> bool:
        return bool(
            (self.r2_endpoint_url or self.r2_account_id)
            and self.r2_access_key_id
            and self.r2_secret_access_key
            and self.r2_bucket_name
        )

    @property
    def effective_r2_endpoint_url(self) -> str | None:
        if self.r2_endpoint_url and self.r2_endpoint_url.strip():
            return self.r2_endpoint_url.strip().rstrip("/")
        if self.r2_account_id and self.r2_account_id.strip():
            return f"https://{self.r2_account_id.strip()}.r2.cloudflarestorage.com"
        return None

    @property
    def effective_storage_backend(self) -> str:
        pref = (self.storage_backend or "auto").strip().lower()
        if pref == "local":
            return "local"
        if pref == "r2":
            return "r2"
        return "r2" if self.is_r2_configured else "local"

    @property
    def is_production(self) -> bool:
        return (self.app_env or "").strip().lower() == "production"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_groq_configured(self) -> bool:
        return bool(self.ai_enabled and self.groq_api_key and self.groq_api_key.strip())

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.ai_enabled and self.gemini_api_key and self.gemini_api_key.strip())

    @property
    def active_ai_provider(self) -> str | None:
        """Return 'groq', 'gemini', or None based on configuration and AI_PROVIDER."""
        if not self.ai_enabled:
            return None
        pref = (self.ai_provider or "auto").strip().lower()
        if pref == "local":
            return None
        if pref == "groq":
            return "groq" if self.is_groq_configured else None
        if pref == "gemini":
            return "gemini" if self.is_gemini_configured else None
        # auto: prefer Groq if configured, else Gemini
        if self.is_groq_configured:
            return "groq"
        if self.is_gemini_configured:
            return "gemini"
        return None

    @property
    def active_ai_model(self) -> str | None:
        provider = self.active_ai_provider
        if provider == "groq":
            return self.groq_model
        if provider == "gemini":
            return self.gemini_model
        return None

    @property
    def is_external_ai_configured(self) -> bool:
        return self.active_ai_provider is not None

    @property
    def masked_database_url(self) -> str:
        """Return database URL without exposing credentials."""
        if "@" not in self.database_url:
            return self.database_url
        scheme_part, host_part = self.database_url.split("://", 1)
        _, after_at = host_part.rsplit("@", 1)
        return f"{scheme_part}://***:***@{after_at}"


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_database_url(raw_url: str) -> str:
    """Normalize PostgreSQL URLs and anchor relative SQLite paths to PROJECT_ROOT."""
    db_url = (raw_url or "").strip()
    if not db_url:
        return f"sqlite:///{(PROJECT_ROOT / 'cashflow_iq.db').as_posix()}"
    if db_url.startswith("postgres://"):
        return db_url.replace("postgres://", "postgresql+psycopg2://", 1)
    if db_url.startswith("postgresql://") and "+psycopg2" not in db_url:
        return db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
    if db_url.startswith("sqlite:///"):
        path_part = db_url[len("sqlite:///"):]
        if path_part and path_part != ":memory:":
            candidate = Path(path_part)
            if not candidate.is_absolute():
                resolved = (PROJECT_ROOT / candidate).resolve().as_posix()
                return f"sqlite:///{resolved}"
    return db_url


def _env_or_secret(key: str, default: str | None = None) -> str | None:
    """Read a config value from os.environ first, falling back to Streamlit st.secrets."""
    val = os.getenv(key)
    if val is not None and val != "":
        return val
    try:
        import streamlit as st

        if hasattr(st, "secrets") and key in st.secrets:
            secret_val = st.secrets[key]
            return None if secret_val is None else str(secret_val)
    except Exception:
        # Outside a Streamlit runtime or no secrets.toml configured
        pass
    return default


def _load_or_create_session_secret(app_env: str = "development") -> str:
    """Return SESSION_SECRET from env/st.secrets.

    In production, a strong explicit SESSION_SECRET is mandatory so signed tokens
    do not silently break across container restarts.
    """
    env_secret = (_env_or_secret("SESSION_SECRET", "") or "").strip()
    is_prod = (app_env or "").strip().lower() == "production"
    if env_secret:
        if is_prod and len(env_secret) < 24:
            raise RuntimeError("SESSION_SECRET must be at least 24 characters in production.")
        return env_secret
    if is_prod:
        raise RuntimeError(
            "SESSION_SECRET environment variable or Streamlit secret is required when APP_ENV=production."
        )
    secret_file = PROJECT_ROOT / ".session_secret"
    if secret_file.exists():
        stored = secret_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_urlsafe(48)
    try:
        secret_file.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated


def get_production_readiness_issues(settings: Settings) -> list[str]:
    """Return human-readable safety checks that need attention before public launch."""
    issues: list[str] = []
    if settings.is_sqlite:
        issues.append("Database is SQLite — switch DATABASE_URL to PostgreSQL before public launch.")
    if settings.effective_storage_backend != "r2":
        issues.append("Attachment storage is local disk — configure Cloudflare R2 credentials for persistence.")
    if not settings.is_production:
        issues.append(f"APP_ENV is '{settings.app_env}' (set to 'production' for live deployment).")
    if len(settings.session_secret or "") < 24:
        issues.append("SESSION_SECRET is shorter than 24 characters.")
    if not settings.sentry_dsn:
        issues.append("SENTRY_DSN is not configured (optional, recommended for crash monitoring).")
    if settings.is_production and not (settings.resend_api_key and settings.reminder_from_email):
        issues.append("Resend email credentials are missing (required for production password resets).")
    return issues


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache runtime settings."""
    app_env = (_env_or_secret("APP_ENV", "development") or "development").strip()
    default_db_path = (PROJECT_ROOT / "cashflow_iq.db").as_posix()
    db_url = _resolve_database_url(_env_or_secret("DATABASE_URL", f"sqlite:///{default_db_path}") or "")

    return Settings(
        app_env=app_env,
        app_name=(_env_or_secret("APP_NAME", "CashFlow IQ") or "CashFlow IQ").strip(),
        log_level=(_env_or_secret("LOG_LEVEL", "INFO") or "INFO").strip().upper(),
        database_url=db_url,
        session_secret=_load_or_create_session_secret(app_env),
        ai_provider=(_env_or_secret("AI_PROVIDER", "auto") or "auto").strip().lower(),
        groq_api_key=_env_or_secret("GROQ_API_KEY") or None,
        groq_model=(_env_or_secret("GROQ_MODEL", "llama-3.3-70b-versatile") or "llama-3.3-70b-versatile").strip(),
        groq_vision_model=(
            _env_or_secret("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
            or "meta-llama/llama-4-scout-17b-16e-instruct"
        ).strip(),
        gemini_api_key=_env_or_secret("GEMINI_API_KEY") or None,
        gemini_model=(_env_or_secret("GEMINI_MODEL", "gemini-2.0-flash") or "gemini-2.0-flash").strip(),
        ai_enabled=_parse_bool(_env_or_secret("AI_ENABLED"), default=True),
        resend_api_key=_env_or_secret("RESEND_API_KEY") or None,
        reminder_from_email=_env_or_secret("REMINDER_FROM_EMAIL") or None,
        r2_account_id=_env_or_secret("R2_ACCOUNT_ID") or None,
        r2_access_key_id=_env_or_secret("R2_ACCESS_KEY_ID") or None,
        r2_secret_access_key=_env_or_secret("R2_SECRET_ACCESS_KEY") or None,
        r2_bucket_name=_env_or_secret("R2_BUCKET_NAME") or None,
        default_currency=(_env_or_secret("DEFAULT_CURRENCY", "INR") or "INR").strip().upper(),
        default_timezone=(_env_or_secret("DEFAULT_TIMEZONE", "Asia/Kolkata") or "Asia/Kolkata").strip(),
        max_upload_size_mb=int(_env_or_secret("MAX_UPLOAD_SIZE_MB", "5") or "5"),
        storage_backend=(_env_or_secret("STORAGE_BACKEND", "auto") or "auto").strip().lower(),
        r2_endpoint_url=_env_or_secret("R2_ENDPOINT_URL") or None,
        sentry_dsn=_env_or_secret("SENTRY_DSN") or None,
    )
