"""Structured logging and optional Sentry observability helpers (CashFlow IQ 2.0).

Never logs passwords, session tokens, API keys, or full financial document payloads.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

_REDACTED_KEYS = frozenset({
    "password",
    "password_hash",
    "new_password",
    "token",
    "session_token",
    "reset_code",
    "secret",
    "session_secret",
    "api_key",
    "groq_api_key",
    "gemini_api_key",
    "resend_api_key",
    "r2_secret_access_key",
    "authorization",
    "cookie",
})

_LOGGING_CONFIGURED = False
_SENTRY_INITIALIZED = False


def _sanitize_fields(fields: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in fields.items():
        if key.lower() in _REDACTED_KEYS or any(bad in key.lower() for bad in ("secret", "password", "token", "api_key")):
            clean[key] = "[REDACTED]"
        elif isinstance(value, (str, int, float, bool)) or value is None:
            clean[key] = value
        else:
            clean[key] = str(value)[:300]
    return clean


class JsonLogFormatter(logging.Formatter):
    """Compact single-line JSON log formatter for production log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        event = getattr(record, "cfiq_event", None)
        if event:
            payload["event"] = event
        fields = getattr(record, "cfiq_fields", None)
        if isinstance(fields, dict):
            payload.update(_sanitize_fields(fields))
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO", *, json_format: bool = False) -> None:
    """Idempotently configure application logging."""
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return
    root = logging.getLogger("cfiq")
    root.setLevel(getattr(logging, (level or "INFO").upper(), logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        if json_format:
            handler.setFormatter(JsonLogFormatter())
        else:
            handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
            )
        root.addHandler(handler)
    root.propagate = False
    _LOGGING_CONFIGURED = True


def init_sentry(dsn: str | None, *, environment: str = "development") -> bool:
    """Initialize Sentry error tracking when SENTRY_DSN is configured and installed."""
    global _SENTRY_INITIALIZED
    if _SENTRY_INITIALIZED or not dsn or not dsn.strip():
        return _SENTRY_INITIALIZED
    try:
        import sentry_sdk  # type: ignore[import-not-found]
    except ImportError:
        logging.getLogger("cfiq.observability").warning(
            "SENTRY_DSN is set but sentry-sdk is not installed; skipping Sentry initialization."
        )
        return False

    sentry_sdk.init(
        dsn=dsn.strip(),
        environment=environment,
        send_default_pii=False,
        traces_sample_rate=0.1,
    )
    _SENTRY_INITIALIZED = True
    return True


def log_event(event: str, *, level: str = "info", **fields: Any) -> None:
    """Emit a structured, secret-redacted operational event."""
    logger = logging.getLogger("cfiq.events")
    lvl = getattr(logging, (level or "info").upper(), logging.INFO)
    logger.log(
        lvl,
        event,
        extra={"cfiq_event": event, "cfiq_fields": _sanitize_fields(fields)},
    )


def capture_exception(exc: BaseException, **context: Any) -> None:
    """Log an exception safely and forward to Sentry if initialized."""
    log_event(
        "unhandled_exception",
        level="error",
        error_type=type(exc).__name__,
        error_message=str(exc)[:300],
        **_sanitize_fields(context),
    )
    if _SENTRY_INITIALIZED:
        try:
            import sentry_sdk  # type: ignore[import-not-found]

            with sentry_sdk.push_scope() as scope:
                for key, val in _sanitize_fields(context).items():
                    scope.set_extra(key, val)
                sentry_sdk.capture_exception(exc)
        except Exception:
            pass
