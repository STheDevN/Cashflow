"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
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
    ai_provider: str
    groq_api_key: str | None
    groq_model: str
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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache runtime settings."""
    default_db_path = (PROJECT_ROOT / "cashflow_iq.db").as_posix()
    db_url = os.getenv("DATABASE_URL", f"sqlite:///{default_db_path}").strip()
    if db_url.startswith("postgres://"):
        # Normalize legacy scheme for SQLAlchemy 1.4+
        db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif db_url.startswith("postgresql://") and "+psycopg2" not in db_url:
        db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)

    return Settings(
        app_env=os.getenv("APP_ENV", "development").strip(),
        app_name=os.getenv("APP_NAME", "CashFlow IQ").strip(),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        database_url=db_url,
        ai_provider=os.getenv("AI_PROVIDER", "auto").strip().lower(),
        groq_api_key=os.getenv("GROQ_API_KEY") or None,
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip(),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip(),
        ai_enabled=_parse_bool(os.getenv("AI_ENABLED"), default=True),
        resend_api_key=os.getenv("RESEND_API_KEY") or None,
        reminder_from_email=os.getenv("REMINDER_FROM_EMAIL") or None,
        r2_account_id=os.getenv("R2_ACCOUNT_ID") or None,
        r2_access_key_id=os.getenv("R2_ACCESS_KEY_ID") or None,
        r2_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY") or None,
        r2_bucket_name=os.getenv("R2_BUCKET_NAME") or None,
        default_currency=os.getenv("DEFAULT_CURRENCY", "INR").strip().upper(),
        default_timezone=os.getenv("DEFAULT_TIMEZONE", "Asia/Kolkata").strip(),
        max_upload_size_mb=int(os.getenv("MAX_UPLOAD_SIZE_MB", "5")),
    )
