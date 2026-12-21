"""Date and timezone helpers for consistent business-date handling."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def utc_now() -> datetime:
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc)


def get_zoneinfo(tz_name: str | None) -> ZoneInfo | timezone:
    """Resolve a timezone name safely, falling back to UTC."""
    if not tz_name:
        return timezone.utc
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return timezone.utc


def today_in_timezone(tz_name: str | None = "Asia/Kolkata") -> date:
    """Return today's calendar date in the workspace timezone."""
    tz = get_zoneinfo(tz_name)
    return datetime.now(tz).date()


def format_date(value: date | datetime | None, fmt: str = "%d %b %Y") -> str:
    """Format a date or datetime for display."""
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return value.strftime(fmt)
    return value.strftime(fmt)


def parse_date(value: str | date | datetime | None) -> date | None:
    """Parse common date string formats into a Python date."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    formats = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d %b %Y", "%m/%d/%Y")
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {raw!r}. Use YYYY-MM-DD.")


def days_overdue(due_date: date | None, as_of: date) -> int:
    """Return number of calendar days past due_date (overdue starts the day after due_date)."""
    if due_date is None or as_of <= due_date:
        return 0
    return (as_of - due_date).days


def aging_bucket(due_date: date | None, as_of: date) -> str:
    """Classify a receivable into standard PRD aging buckets."""
    overdue = days_overdue(due_date, as_of)
    if overdue == 0:
        return "Current"
    if overdue <= 30:
        return "1–30 days"
    if overdue <= 60:
        return "31–60 days"
    if overdue <= 90:
        return "61–90 days"
    return "90+ days"


def date_range_preset(preset: str, as_of: date) -> tuple[date, date]:
    """Return (start_date, end_date) for common reporting presets."""
    if preset == "This Month":
        start = as_of.replace(day=1)
        return start, as_of
    if preset == "Last Month":
        first_this = as_of.replace(day=1)
        end = first_this - timedelta(days=1)
        start = end.replace(day=1)
        return start, end
    if preset == "Last 30 Days":
        return as_of - timedelta(days=29), as_of
    if preset == "Last 90 Days":
        return as_of - timedelta(days=89), as_of
    if preset == "This Quarter":
        quarter_start_month = ((as_of.month - 1) // 3) * 3 + 1
        start = as_of.replace(month=quarter_start_month, day=1)
        return start, as_of
    if preset == "Year to Date":
        start = as_of.replace(month=1, day=1)
        return start, as_of
    return as_of - timedelta(days=29), as_of
