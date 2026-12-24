"""Forecast-vs-actual snapshot tracking service (Sprint 2 — Accuracy Pillar)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.models import ForecastSnapshot
from src.database.repositories import BusinessRepository, assert_workspace_access
from src.services.cashflow_service import CashFlowService
from src.services.forecast_service import ForecastService
from src.utils.dates import today_in_timezone
from src.utils.money import ZERO, to_decimal


class ForecastSnapshotService:
    """Stores periodic scenario projections and measures error against actual cash."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.businesses = BusinessRepository(db)
        self.forecast = ForecastService(db)
        self.cashflow = CashFlowService(db)

    def capture_all_scenarios(
        self,
        user_id: str,
        business_id: str,
        *,
        horizon_days: int = 30,
        as_of: date | None = None,
    ) -> list[ForecastSnapshot]:
        """Snapshot Optimistic, Base, and Conservative projections for the given date.

        Upserts if a snapshot already exists for (business_id, as_of_date, horizon_days, scenario)
        so repeated captures on the same day never duplicate history.
        """
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")
        ref_date = as_of or today_in_timezone(biz.timezone)
        scenarios = self.forecast.generate_scenarios(user_id, business_id, horizon_days=horizon_days, as_of=ref_date)

        saved: list[ForecastSnapshot] = []
        for key in ("optimistic", "base", "conservative"):
            summary = scenarios[key]
            existing = (
                self.db.query(ForecastSnapshot)
                .filter(
                    ForecastSnapshot.business_id == business_id,
                    ForecastSnapshot.as_of_date == ref_date,
                    ForecastSnapshot.horizon_days == horizon_days,
                    ForecastSnapshot.scenario == key,
                )
                .first()
            )
            if existing is None:
                snap = ForecastSnapshot(
                    business_id=business_id,
                    as_of_date=ref_date,
                    horizon_days=horizon_days,
                    scenario=key,
                    opening_cash=to_decimal(summary.opening_cash),
                    projected_inflows=to_decimal(summary.total_expected_inflows),
                    projected_outflows=to_decimal(summary.total_expected_outflows),
                    projected_closing_cash=to_decimal(summary.projected_closing_cash),
                    created_by=user_id,
                )
                self.db.add(snap)
                saved.append(snap)
            else:
                existing.opening_cash = to_decimal(summary.opening_cash)
                existing.projected_inflows = to_decimal(summary.total_expected_inflows)
                existing.projected_outflows = to_decimal(summary.total_expected_outflows)
                existing.projected_closing_cash = to_decimal(summary.projected_closing_cash)
                saved.append(existing)
        self.db.flush()
        return saved

    def list_snapshots(self, user_id: str, business_id: str, *, limit: int = 120) -> list[ForecastSnapshot]:
        assert_workspace_access(self.db, user_id, business_id)
        return (
            self.db.query(ForecastSnapshot)
            .filter(ForecastSnapshot.business_id == business_id)
            .order_by(ForecastSnapshot.as_of_date.desc(), ForecastSnapshot.horizon_days.asc())
            .limit(limit)
            .all()
        )

    def get_accuracy_report(
        self,
        user_id: str,
        business_id: str,
        *,
        as_of: date | None = None,
    ) -> dict[str, object]:
        """Compare matured snapshots against actual ledger closing cash on target dates."""
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")
        ref_date = as_of or today_in_timezone(biz.timezone)

        snaps = self.list_snapshots(user_id, business_id, limit=300)
        comparisons: list[dict[str, object]] = []
        actual_cache: dict[date, Decimal] = {}
        scenario_abs_errors: dict[str, list[Decimal]] = defaultdict(list)
        scenario_signed_errors: dict[str, list[Decimal]] = defaultdict(list)

        for snap in snaps:
            target_date = snap.as_of_date + timedelta(days=snap.horizon_days)
            if target_date > ref_date:
                continue
            if target_date not in actual_cache:
                actual_cache[target_date] = self.cashflow.get_cash_balance(
                    user_id, business_id, as_of=target_date
                )["current_cash"]
            actual_cash = actual_cache[target_date]
            projected = to_decimal(snap.projected_closing_cash)
            signed_err = to_decimal(projected - actual_cash)
            abs_err = to_decimal(abs(signed_err))
            scenario_abs_errors[snap.scenario].append(abs_err)
            scenario_signed_errors[snap.scenario].append(signed_err)
            comparisons.append(
                {
                    "snapshot_date": snap.as_of_date,
                    "target_date": target_date,
                    "horizon_days": snap.horizon_days,
                    "scenario": snap.scenario,
                    "projected_cash": projected,
                    "actual_cash": actual_cash,
                    "error": signed_err,  # positive = optimistic over-projection
                    "abs_error": abs_err,
                }
            )

        summary_by_scenario: list[dict[str, object]] = []
        for scenario in ("optimistic", "base", "conservative"):
            errs = scenario_abs_errors.get(scenario, [])
            signed = scenario_signed_errors.get(scenario, [])
            if not errs:
                continue
            mae = to_decimal(sum(errs, ZERO) / Decimal(len(errs)))
            bias = to_decimal(sum(signed, ZERO) / Decimal(len(signed)))
            summary_by_scenario.append(
                {
                    "scenario": scenario,
                    "sample_count": len(errs),
                    "mae": mae,
                    "avg_bias": bias,
                }
            )

        return {
            "total_snapshots": len(snaps),
            "matured_count": len(comparisons),
            "pending_count": max(0, len(snaps) - len(comparisons)),
            "comparisons": comparisons,
            "by_scenario": summary_by_scenario,
        }
