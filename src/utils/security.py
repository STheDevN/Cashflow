"""Security helpers for password hashing and safe CSV export."""

from __future__ import annotations

import threading
import time
from collections import defaultdict

import bcrypt


class AuthRateLimiter:
    """Thread-safe sliding-window rate limiter for login & password reset attempts."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 900) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> list[float]:
        cutoff = now - self.window_seconds
        kept = [t for t in self._attempts.get(key, []) if t > cutoff]
        if kept:
            self._attempts[key] = kept
        else:
            self._attempts.pop(key, None)
        return kept

    def check(self, key: str) -> None:
        """Raise ValueError if the key is temporarily locked out."""
        norm = (key or "").strip().lower()
        now = time.monotonic()
        with self._lock:
            kept = self._prune(norm, now)
            if len(kept) >= self.max_attempts:
                retry_sec = max(1, int(self.window_seconds - (now - kept[0])))
                retry_min = max(1, (retry_sec + 59) // 60)
                raise ValueError(
                    f"Too many failed attempts. Please wait about {retry_min} minute(s) before trying again."
                )

    def record_failure(self, key: str) -> None:
        norm = (key or "").strip().lower()
        now = time.monotonic()
        with self._lock:
            kept = self._prune(norm, now)
            kept.append(now)
            self._attempts[norm] = kept

    def reset(self, key: str) -> None:
        norm = (key or "").strip().lower()
        with self._lock:
            self._attempts.pop(norm, None)


login_rate_limiter = AuthRateLimiter(max_attempts=5, window_seconds=900)
reset_rate_limiter = AuthRateLimiter(max_attempts=5, window_seconds=900)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    raw = password.encode("utf-8")
    if len(raw) > 72:
        raise ValueError("Password must not exceed 72 UTF-8 bytes.")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password or not password_hash:
        return False
    raw = password.encode("utf-8")
    if len(raw) > 72:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except ValueError:
        return False


def sanitize_csv_cell(value: object) -> object:
    """Neutralize spreadsheet formula injection when exporting CSV cells."""
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value
