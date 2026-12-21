"""Alert repository scoped by business_id."""

from __future__ import annotations

from src.database.models import Alert
from src.database.repositories.base import BaseRepository


class AlertRepository(BaseRepository):
    def get(self, business_id: str, alert_id: str) -> Alert | None:
        return (
            self.db.query(Alert)
            .filter(Alert.business_id == business_id, Alert.id == alert_id)
            .first()
        )

    def list(self, business_id: str, *, status: str | None = None) -> list[Alert]:
        query = self.db.query(Alert).filter(Alert.business_id == business_id)
        if status:
            query = query.filter(Alert.status == status)
        return query.order_by(Alert.created_at.desc()).all()

    def find_existing(
        self,
        business_id: str,
        alert_type: str,
        related_entity_type: str | None,
        related_entity_id: str | None,
    ) -> Alert | None:
        return (
            self.db.query(Alert)
            .filter(
                Alert.business_id == business_id,
                Alert.alert_type == alert_type,
                Alert.related_entity_type == related_entity_type,
                Alert.related_entity_id == related_entity_id,
            )
            .order_by(Alert.created_at.desc())
            .first()
        )

    def create(self, business_id: str, **kwargs) -> Alert:
        alert = Alert(business_id=business_id, **kwargs)
        self.db.add(alert)
        self.db.flush()
        return alert
