"""CashTransaction repository scoped by business_id."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import joinedload

from src.database.models import CashTransaction
from src.database.read_cache import cached_read
from src.database.repositories.base import BaseRepository


class CashTransactionRepository(BaseRepository):
    def get(self, business_id: str, tx_id: str) -> CashTransaction | None:
        return (
            self.db.query(CashTransaction)
            .filter(CashTransaction.business_id == business_id, CashTransaction.id == tx_id)
            .first()
        )

    def get_by_source(
        self,
        business_id: str,
        source_type: str,
        source_id: str,
    ) -> CashTransaction | None:
        return (
            self.db.query(CashTransaction)
            .filter(
                CashTransaction.business_id == business_id,
                CashTransaction.source_type == source_type,
                CashTransaction.source_id == source_id,
            )
            .first()
        )

    def list(
        self,
        business_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        include_reversed: bool = False,
        exclude_planned: bool = True,
    ) -> list[CashTransaction]:
        def _load_all() -> list[CashTransaction]:
            query = (
                self.db.query(CashTransaction)
                .options(joinedload(CashTransaction.category))
                .filter(CashTransaction.business_id == business_id)
            )
            if not include_reversed:
                query = query.filter(CashTransaction.is_reversed.is_(False))
            if exclude_planned:
                query = query.filter(CashTransaction.source_type != "planned")
            return query.order_by(CashTransaction.transaction_date.desc(), CashTransaction.created_at.desc()).all()

        rows = cached_read(self.db, ("cash_tx", business_id, include_reversed, exclude_planned), _load_all)
        if start_date:
            rows = [r for r in rows if r.transaction_date >= start_date]
        if end_date:
            rows = [r for r in rows if r.transaction_date <= end_date]
        return list(rows)

    def list_planned(self, business_id: str) -> list[CashTransaction]:
        return list(
            cached_read(
                self.db,
                ("cash_planned", business_id),
                lambda: (
                    self.db.query(CashTransaction)
                    .filter(
                        CashTransaction.business_id == business_id,
                        CashTransaction.source_type == "planned",
                        CashTransaction.is_reversed.is_(False),
                    )
                    .order_by(CashTransaction.transaction_date.asc())
                    .all()
                ),
            )
        )

    def create(self, business_id: str, **kwargs) -> CashTransaction:
        tx = CashTransaction(business_id=business_id, **kwargs)
        self.db.add(tx)
        self.db.flush()
        return tx
