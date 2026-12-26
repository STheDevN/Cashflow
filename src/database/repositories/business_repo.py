"""Business workspace and membership repository."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.database.models import Business, BusinessMembership
from src.database.read_cache import cached_read
from src.database.repositories.base import BaseRepository


class BusinessRepository(BaseRepository):
    def get_by_id(self, business_id: str) -> Business | None:
        return cached_read(
            self.db,
            ("business", business_id),
            lambda: self.db.query(Business).filter(Business.id == business_id).first(),
        )

    def list_for_user(self, user_id: str) -> list[Business]:
        return (
            self.db.query(Business)
            .join(BusinessMembership, BusinessMembership.business_id == Business.id)
            .filter(BusinessMembership.user_id == user_id)
            .order_by(Business.created_at.asc())
            .all()
        )

    def create_with_owner(
        self,
        *,
        owner_user_id: str,
        name: str,
        business_type: str,
        base_currency: str,
        timezone: str,
        opening_cash_balance: Decimal,
        opening_cash_date: date | None,
        minimum_cash_threshold: Decimal,
        alert_window_days: int,
    ) -> Business:
        business = Business(
            name=name,
            business_type=business_type,
            base_currency=base_currency,
            timezone=timezone,
            owner_user_id=owner_user_id,
            opening_cash_balance=opening_cash_balance,
            opening_cash_date=opening_cash_date,
            minimum_cash_threshold=minimum_cash_threshold,
            alert_window_days=alert_window_days,
        )
        self.db.add(business)
        self.db.flush()

        membership = BusinessMembership(
            business_id=business.id,
            user_id=owner_user_id,
            role="owner",
        )
        self.db.add(membership)
        self.db.flush()
        return business

    def delete(self, business: Business) -> None:
        self.db.delete(business)
        self.db.flush()
