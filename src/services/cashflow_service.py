"""Cash-flow ledger, balance, trend, and recent activity service (PRD Section 8.8 & 9.5-9.6)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.models import CashTransaction
from src.database.repositories import (
    AuditLogRepository,
    BusinessRepository,
    CashTransactionRepository,
    InvoiceRepository,
    PayableRepository,
    assert_workspace_access,
)
from src.schemas.cashflow import CashTransactionCreate
from src.utils.dates import today_in_timezone
from src.utils.money import ZERO, to_decimal


class CashFlowService:
    """Computes actual cash balances and movements without double-counting."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.businesses = BusinessRepository(db)
        self.cash = CashTransactionRepository(db)
        self.invoices = InvoiceRepository(db)
        self.payables = PayableRepository(db)
        self.audit = AuditLogRepository(db)

    def _get_biz(self, user_id: str, business_id: str):
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")
        return biz

    def record_transaction(
        self,
        user_id: str,
        business_id: str,
        payload: CashTransactionCreate,
    ) -> CashTransaction:
        self._get_biz(user_id, business_id)
        source_type = payload.source_type if payload.source_type in {"manual", "planned"} else "manual"
        tx = self.cash.create(
            business_id,
            transaction_type=payload.transaction_type,
            source_type=source_type,
            source_id=None,
            amount=to_decimal(payload.amount),
            transaction_date=payload.transaction_date,
            category_id=payload.category_id or None,
            description=payload.description.strip(),
            is_reversed=False,
        )
        self.audit.log(
            business_id,
            user_id=user_id,
            action=f"record_cash_{source_type}",
            entity_type="cash_transaction",
            entity_id=tx.id,
            after={
                "type": tx.transaction_type,
                "amount": str(tx.amount),
                "date": str(tx.transaction_date),
                "description": tx.description,
            },
        )
        return tx

    def reverse_transaction(self, user_id: str, business_id: str, tx_id: str) -> CashTransaction:
        self._get_biz(user_id, business_id)
        tx = self.cash.get(business_id, tx_id)
        if tx is None:
            raise ValueError("Cash transaction not found.")
        if tx.source_type in {"invoice_payment", "payable_payment"}:
            raise ValueError("Reverse linked invoice/payable payments from the Invoice or Payable record.")
        tx.is_reversed = True
        self.db.flush()
        self.audit.log(
            business_id,
            user_id=user_id,
            action="reverse_cash_transaction",
            entity_type="cash_transaction",
            entity_id=tx.id,
            after={"is_reversed": True},
        )
        return tx

    def list_transactions(
        self,
        user_id: str,
        business_id: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        include_reversed: bool = False,
    ) -> list[CashTransaction]:
        self._get_biz(user_id, business_id)
        return self.cash.list(
            business_id,
            start_date=start_date,
            end_date=end_date,
            include_reversed=include_reversed,
            exclude_planned=True,
        )

    def list_planned_items(self, user_id: str, business_id: str) -> list[CashTransaction]:
        self._get_biz(user_id, business_id)
        return self.cash.list_planned(business_id)

    def get_cash_balance(
        self,
        user_id: str,
        business_id: str,
        *,
        as_of: date | None = None,
    ) -> dict:
        """Compute current cash balance respecting opening balance effective date (PRD 9.6).

        Only non-reversed actual transactions on or after opening_cash_date are applied
        to opening_cash_balance, preventing double-counting of prior historical records.
        """
        biz = self._get_biz(user_id, business_id)
        ref_date = as_of or today_in_timezone(biz.timezone)
        opening = to_decimal(biz.opening_cash_balance)
        eff_date = biz.opening_cash_date

        txs = self.cash.list(
            business_id,
            start_date=eff_date,
            end_date=ref_date,
            include_reversed=False,
            exclude_planned=True,
        )

        inflows = ZERO
        outflows = ZERO
        adjustments = ZERO
        for tx in txs:
            amt = to_decimal(tx.amount)
            if tx.transaction_type == "inflow":
                inflows += amt
            elif tx.transaction_type == "outflow":
                outflows += amt
            elif tx.transaction_type == "adjustment":
                adjustments += amt

        inflows = to_decimal(inflows)
        outflows = to_decimal(outflows)
        adjustments = to_decimal(adjustments)
        closing = to_decimal(opening + inflows - outflows + adjustments)

        # Count pre-opening records excluded from balance for transparency
        excluded_prior_count = 0
        if eff_date is not None:
            all_prior = self.cash.list(
                business_id,
                end_date=eff_date - timedelta(days=1),
                include_reversed=False,
                exclude_planned=True,
            )
            excluded_prior_count = len(all_prior)

        return {
            "as_of": ref_date,
            "opening_cash_balance": opening,
            "opening_cash_date": eff_date,
            "recorded_inflows": inflows,
            "recorded_outflows": outflows,
            "adjustments": adjustments,
            "current_cash": closing,
            "included_tx_count": len(txs),
            "excluded_prior_tx_count": excluded_prior_count,
        }

    def get_period_summary(
        self,
        user_id: str,
        business_id: str,
        start_date: date,
        end_date: date,
    ) -> dict:
        """Compute opening, inflows, outflows, adjustments, and closing cash for a date range."""
        biz = self._get_biz(user_id, business_id)
        opening_state = self.get_cash_balance(
            user_id,
            business_id,
            as_of=start_date - timedelta(days=1),
        )
        period_txs = self.cash.list(
            business_id,
            start_date=start_date,
            end_date=end_date,
            include_reversed=False,
            exclude_planned=True,
        )

        # Filter out pre-opening records from returned transactions so KPIs and exports always reconcile.
        eff_date = biz.opening_cash_date
        included_txs = []
        excluded_prior_count = 0
        inflows = ZERO
        outflows = ZERO
        adjustments = ZERO
        for tx in period_txs:
            if eff_date is not None and tx.transaction_date < eff_date:
                excluded_prior_count += 1
                continue
            included_txs.append(tx)
            amt = to_decimal(tx.amount)
            if tx.transaction_type == "inflow":
                inflows += amt
            elif tx.transaction_type == "outflow":
                outflows += amt
            elif tx.transaction_type == "adjustment":
                adjustments += amt

        opening_cash = opening_state["current_cash"]
        closing_cash = to_decimal(opening_cash + inflows - outflows + adjustments)

        return {
            "start_date": start_date,
            "end_date": end_date,
            "opening_cash": opening_cash,
            "opening_cash_date": eff_date,
            "opening_date_after_start": bool(eff_date is not None and start_date < eff_date),
            "inflows": to_decimal(inflows),
            "outflows": to_decimal(outflows),
            "adjustments": to_decimal(adjustments),
            "net_movement": to_decimal(inflows - outflows + adjustments),
            "closing_cash": closing_cash,
            "transactions": included_txs,
            "excluded_prior_tx_count": excluded_prior_count,
        }

    def get_cash_trend(
        self,
        user_id: str,
        business_id: str,
        start_date: date,
        end_date: date,
        *,
        granularity: str = "month",  # day | week | month
    ) -> list[dict]:
        """Return bucketed cash-in vs cash-out trend reconciling with included transactions."""
        biz = self._get_biz(user_id, business_id)
        eff_start = start_date
        if biz.opening_cash_date is not None and biz.opening_cash_date > eff_start:
            eff_start = biz.opening_cash_date
        txs = (
            self.cash.list(
                business_id,
                start_date=eff_start,
                end_date=end_date,
                include_reversed=False,
                exclude_planned=True,
            )
            if eff_start <= end_date
            else []
        )

        buckets: dict[date, dict[str, Decimal]] = defaultdict(lambda: {"inflow": ZERO, "outflow": ZERO})
        for tx in txs:
            d = tx.transaction_date
            if granularity == "month":
                key = d.replace(day=1)
            elif granularity == "week":
                key = d - timedelta(days=d.weekday())
            else:
                key = d
            amt = to_decimal(tx.amount)
            if tx.transaction_type == "inflow":
                buckets[key]["inflow"] += amt
            elif tx.transaction_type == "outflow":
                buckets[key]["outflow"] += amt
            elif tx.transaction_type == "adjustment":
                if amt >= ZERO:
                    buckets[key]["inflow"] += amt
                else:
                    buckets[key]["outflow"] += abs(amt)

        # Build complete sorted sequence across range for clean charts
        results: list[dict] = []
        cursor = start_date
        if granularity == "month":
            cursor = start_date.replace(day=1)
            while cursor <= end_date:
                inflow = to_decimal(buckets[cursor]["inflow"])
                outflow = to_decimal(buckets[cursor]["outflow"])
                results.append(
                    {
                        "period_date": cursor,
                        "label": cursor.strftime("%b %Y"),
                        "inflows": inflow,
                        "outflows": outflow,
                        "net": to_decimal(inflow - outflow),
                    }
                )
                # advance one month
                next_month = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
                cursor = next_month
        elif granularity == "week":
            cursor = start_date - timedelta(days=start_date.weekday())
            while cursor <= end_date:
                inflow = to_decimal(buckets[cursor]["inflow"])
                outflow = to_decimal(buckets[cursor]["outflow"])
                results.append(
                    {
                        "period_date": cursor,
                        "label": cursor.strftime("%d %b"),
                        "inflows": inflow,
                        "outflows": outflow,
                        "net": to_decimal(inflow - outflow),
                    }
                )
                cursor += timedelta(days=7)
        else:
            while cursor <= end_date:
                inflow = to_decimal(buckets[cursor]["inflow"])
                outflow = to_decimal(buckets[cursor]["outflow"])
                results.append(
                    {
                        "period_date": cursor,
                        "label": cursor.strftime("%d %b"),
                        "inflows": inflow,
                        "outflows": outflow,
                        "net": to_decimal(inflow - outflow),
                    }
                )
                cursor += timedelta(days=1)

        return results

    def get_recent_activity(self, user_id: str, business_id: str, limit: int = 12) -> list[dict]:
        """Return newest-first activity across invoices, payables, and cash transactions."""
        self._get_biz(user_id, business_id)
        events: list[dict] = []

        for tx in self.cash.list(business_id, include_reversed=False, exclude_planned=True)[:limit]:
            events.append(
                {
                    "timestamp": tx.created_at,
                    "date": tx.transaction_date,
                    "kind": f"Cash {tx.transaction_type.title()}",
                    "description": tx.description,
                    "amount": to_decimal(tx.amount),
                    "direction": tx.transaction_type,
                    "entity_type": "cash_transaction",
                    "entity_id": tx.id,
                    "target_page": "cash_flow",
                }
            )

        recent_invoices = sorted(
            self.invoices.list(business_id),
            key=lambda i: (i.issue_date, i.created_at),
            reverse=True,
        )[:limit]
        for inv in recent_invoices:
            customer_name = inv.customer.name if inv.customer else "Customer"
            events.append(
                {
                    "timestamp": inv.created_at,
                    "date": inv.issue_date,
                    "kind": "Invoice",
                    "description": f"{inv.invoice_number} — {customer_name}",
                    "amount": to_decimal(inv.total_amount),
                    "direction": "neutral",
                    "entity_type": "invoice",
                    "entity_id": inv.id,
                    "target_page": "invoices",
                }
            )

        recent_payables = sorted(
            self.payables.list(business_id),
            key=lambda p: (p.bill_date, p.created_at),
            reverse=True,
        )[:limit]
        for pay in recent_payables:
            events.append(
                {
                    "timestamp": pay.created_at,
                    "date": pay.bill_date,
                    "kind": "Payable / Expense",
                    "description": pay.description,
                    "amount": to_decimal(pay.amount),
                    "direction": "neutral",
                    "entity_type": "payable",
                    "entity_id": pay.id,
                    "target_page": "payables",
                }
            )

        events.sort(key=lambda e: (e["date"], e["timestamp"]), reverse=True)
        return events[:limit]
