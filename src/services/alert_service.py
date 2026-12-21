"""In-app alert generation and lifecycle management service (PRD Section 8.9)."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from src.database.models import Alert
from src.database.repositories import AlertRepository, BusinessRepository, assert_workspace_access
from src.services.forecast_service import ForecastService
from src.services.payables_service import PayablesService
from src.services.receivables_service import ReceivablesService
from src.utils.dates import format_date, today_in_timezone, utc_now
from src.utils.money import format_currency


class AlertService:
    """Synchronizes deterministic alerts and lets users dismiss or resolve them."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AlertRepository(db)
        self.businesses = BusinessRepository(db)
        self.receivables = ReceivablesService(db)
        self.payables = PayablesService(db)
        self.forecast = ForecastService(db)

    def sync_alerts(
        self,
        user_id: str,
        business_id: str,
        *,
        as_of: date | None = None,
    ) -> list[Alert]:
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")

        ref_date = as_of or today_in_timezone(biz.timezone)
        currency = biz.base_currency
        window = biz.alert_window_days or 14

        expected_keys: set[tuple[str, str | None, str | None]] = set()

        # 1. Overdue invoices
        rec = self.receivables.get_summary(user_id, business_id, as_of=ref_date)
        for inv in rec["overdue_items"]:
            key = ("overdue_invoice", "invoice", inv.id)
            expected_keys.add(key)
            severity = "critical" if inv.overdue_days > 30 else "warning"
            self._upsert_alert(
                business_id=business_id,
                alert_type="overdue_invoice",
                severity=severity,
                title=f"Overdue Invoice {inv.invoice_number} ({inv.overdue_days}d past due)",
                description=(
                    f"{inv.customer_name} owes {format_currency(inv.outstanding_balance, currency)} "
                    f"(due {format_date(inv.due_date)})."
                ),
                related_entity_type="invoice",
                related_entity_id=inv.id,
            )

        # 2. Overdue & upcoming payables
        pay = self.payables.get_summary(user_id, business_id, window_days=window, as_of=ref_date)
        for item in pay["overdue_items"]:
            key = ("overdue_payable", "payable", item.id)
            expected_keys.add(key)
            self._upsert_alert(
                business_id=business_id,
                alert_type="overdue_payable",
                severity="critical",
                title=f"Overdue Payable: {item.description}",
                description=(
                    f"{format_currency(item.outstanding_balance, currency)} due on "
                    f"{format_date(item.due_date)} ({item.overdue_days}d overdue)."
                ),
                related_entity_type="payable",
                related_entity_id=item.id,
            )

        for item in pay["upcoming_items"]:
            key = ("upcoming_payable", "payable", item.id)
            expected_keys.add(key)
            days_left = (item.due_date - ref_date).days if item.due_date else 0
            self._upsert_alert(
                business_id=business_id,
                alert_type="upcoming_payable",
                severity="warning" if days_left <= 5 else "info",
                title=f"Upcoming Payable due in {days_left}d: {item.description}",
                description=(
                    f"{format_currency(item.outstanding_balance, currency)} due on "
                    f"{format_date(item.due_date)} ({item.supplier_name})."
                ),
                related_entity_type="payable",
                related_entity_id=item.id,
            )

        # 3. Low projected cash alert (30-day horizon)
        if biz.minimum_cash_threshold and biz.minimum_cash_threshold > 0:
            fc = self.forecast.generate_forecast(
                user_id,
                business_id,
                horizon_days=30,
                granularity="day",
                as_of=ref_date,
            )
            if fc.threshold_breach_dates:
                first_breach = fc.threshold_breach_dates[0]
                key = ("low_cash", "business", business_id)
                expected_keys.add(key)
                self._upsert_alert(
                    business_id=business_id,
                    alert_type="low_cash",
                    severity="critical",
                    title="Projected cash dips below minimum threshold",
                    description=(
                        f"30-day forecast drops below {format_currency(biz.minimum_cash_threshold, currency)} "
                        f"starting {format_date(first_breach)}. Lowest projected balance: "
                        f"{format_currency(fc.lowest_projected_cash, currency)} on {format_date(fc.lowest_projected_date)}."
                    ),
                    related_entity_type="business",
                    related_entity_id=business_id,
                )

        # Auto-resolve previously active alerts whose condition no longer holds
        for existing in self.repo.list(business_id, status="active"):
            k = (existing.alert_type, existing.related_entity_type, existing.related_entity_id)
            if k not in expected_keys:
                existing.status = "resolved"
                existing.resolved_at = utc_now()

        self.db.flush()
        return self.repo.list(business_id, status="active")

    def _upsert_alert(
        self,
        *,
        business_id: str,
        alert_type: str,
        severity: str,
        title: str,
        description: str,
        related_entity_type: str | None,
        related_entity_id: str | None,
    ) -> None:
        existing = self.repo.find_existing(business_id, alert_type, related_entity_type, related_entity_id)
        if existing is not None:
            if existing.status == "active":
                existing.severity = severity
                existing.title = title
                existing.description = description
                return
            if existing.status == "dismissed":
                # Respect dismissed alerts; do not spam the user again.
                return
            # If previously auto-resolved and the condition has recurred, create a new active alert
            # so alert history remains intact and the recurring risk is surfaced.
        self.repo.create(
            business_id,
            alert_type=alert_type,
            severity=severity,
            title=title,
            description=description,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            status="active",
        )

    def list_alerts(self, user_id: str, business_id: str, *, status: str | None = None) -> list[Alert]:
        assert_workspace_access(self.db, user_id, business_id)
        return self.repo.list(business_id, status=status)

    def update_status(self, user_id: str, business_id: str, alert_id: str, new_status: str) -> Alert:
        assert_workspace_access(self.db, user_id, business_id)
        if new_status not in {"active", "dismissed", "resolved"}:
            raise ValueError("Invalid alert status.")
        alert = self.repo.get(business_id, alert_id)
        if alert is None:
            raise ValueError("Alert not found in this workspace.")
        alert.status = new_status
        alert.resolved_at = utc_now() if new_status in {"dismissed", "resolved"} else None
        self.db.flush()
        return alert
