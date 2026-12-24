"""Workspace-scoped decision telemetry for Financial Health insights (Sprint 2 — User Value Pillar)."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from sqlalchemy.orm import Session

from src.database.models import InsightEvent
from src.database.repositories import assert_workspace_access

ALLOWED_EVENT_TYPES = frozenset({"viewed_records", "acted", "dismissed", "feedback"})


def make_insight_key(category: str, title: str) -> str:
    """Create a stable, privacy-safe key for an insight without storing raw customer names."""
    digest = hashlib.sha256(f"{category}:{title}".encode("utf-8")).hexdigest()[:12]
    return f"{category}:{digest}"


class InsightTelemetryService:
    """Records whether owners open, act on, dismiss, or find insights useful."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def record_event(
        self,
        user_id: str,
        business_id: str,
        *,
        insight_key: str,
        insight_category: str,
        severity: str,
        event_type: str,
        useful: bool | None = None,
        note: str | None = None,
    ) -> InsightEvent:
        assert_workspace_access(self.db, user_id, business_id)
        norm_type = (event_type or "").strip().lower()
        if norm_type not in ALLOWED_EVENT_TYPES:
            raise ValueError(f"Unsupported insight event type: {event_type}")

        cleaned_note = (note or "").strip()[:500] or None
        ev = InsightEvent(
            business_id=business_id,
            user_id=user_id,
            insight_key=(insight_key or "")[:120],
            insight_category=(insight_category or "general")[:64],
            severity=(severity or "info")[:32],
            event_type=norm_type,
            useful=useful,
            note=cleaned_note,
        )
        self.db.add(ev)
        self.db.flush()
        return ev

    def get_summary(self, user_id: str, business_id: str) -> dict[str, object]:
        assert_workspace_access(self.db, user_id, business_id)
        events = (
            self.db.query(InsightEvent)
            .filter(InsightEvent.business_id == business_id)
            .order_by(InsightEvent.created_at.desc())
            .all()
        )
        counts: dict[str, int] = defaultdict(int)
        by_category: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        useful_yes = 0
        useful_no = 0
        notes: list[dict[str, object]] = []

        for ev in events:
            counts[ev.event_type] += 1
            by_category[ev.insight_category][ev.event_type] += 1
            if ev.useful is True:
                useful_yes += 1
                by_category[ev.insight_category]["useful_yes"] += 1
            elif ev.useful is False:
                useful_no += 1
                by_category[ev.insight_category]["useful_no"] += 1
            if ev.note:
                notes.append(
                    {
                        "category": ev.insight_category,
                        "useful": ev.useful,
                        "note": ev.note,
                        "created_at": ev.created_at.isoformat() if ev.created_at else None,
                    }
                )

        total_votes = useful_yes + useful_no
        return {
            "total_events": len(events),
            "viewed_records": counts["viewed_records"],
            "acted": counts["acted"],
            "dismissed": counts["dismissed"],
            "useful_yes": useful_yes,
            "useful_no": useful_no,
            "useful_rate_pct": round((useful_yes / total_votes) * 100, 1) if total_votes else None,
            "by_category": {k: dict(v) for k, v in sorted(by_category.items())},
            "recent_notes": notes[:20],
        }
