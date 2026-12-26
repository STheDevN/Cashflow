"""Cash ledger, deterministic 30/60/90-day forecasts, scenarios, what-if simulator & accuracy snapshots."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import biz_as_of, get_db, resolve_active_business
from api.serializers import dec_str, iso
from src.database.models import Business, User
from src.database.read_cache import read_cache_scope
from src.schemas.cashflow import CashTransactionCreate
from src.services.alert_service import AlertService
from src.services.cashflow_service import CashFlowService
from src.services.forecast_service import ForecastService
from src.services.snapshot_service import ForecastSnapshotService

router = APIRouter()


class WhatIfBody(BaseModel):
    horizon_days: int = 30
    granularity: str = "week"
    collection_delay_days: int = 0
    collection_rate_pct: int = 100
    extra_expense_amount: str = "0"
    extra_expense_day: int = 10


def _serialize_fc(fc) -> dict:
    return {
        "horizon_days": fc.horizon_days,
        "as_of": iso(fc.as_of),
        "end_date": iso(fc.end_date),
        "granularity": fc.granularity,
        "opening_cash": dec_str(fc.opening_cash),
        "total_expected_inflows": dec_str(fc.total_expected_inflows),
        "total_expected_outflows": dec_str(fc.total_expected_outflows),
        "net_movement": dec_str(fc.net_movement),
        "projected_closing_cash": dec_str(fc.projected_closing_cash),
        "lowest_projected_cash": dec_str(fc.lowest_projected_cash),
        "lowest_projected_date": iso(fc.lowest_projected_date),
        "minimum_cash_threshold": dec_str(fc.minimum_cash_threshold),
        "threshold_breach_dates": [iso(d) for d in fc.threshold_breach_dates],
        "excluded_overdue_receivables": dec_str(fc.excluded_overdue_receivables),
        "excluded_unscheduled_payables": dec_str(fc.excluded_unscheduled_payables),
        "points": [
            {
                "label": p.period_label,
                "date": iso(p.period_date),
                "opening_cash": float(p.opening_cash),
                "expected_inflows": float(p.expected_inflows),
                "expected_outflows": float(p.expected_outflows),
                "net_movement": float(p.net_movement),
                "closing_cash": float(p.closing_cash),
                "below_threshold": bool(p.below_threshold),
            }
            for p in fc.points
        ],
        "assumptions": [
            {
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "reference": a.reference,
                "counterparty": a.counterparty,
                "direction": a.direction,
                "amount": dec_str(a.amount),
                "scheduled_date": iso(a.scheduled_date),
                "date_basis": a.date_basis,
                "included": bool(a.included),
                "note": a.note,
            }
            for a in fc.assumptions
        ],
    }


@router.get("/ledger")
def get_ledger(
    include_reversed: bool = Query(default=False),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    svc = CashFlowService(db)
    bal = svc.get_cash_balance(user.id, biz.id, as_of=as_of)
    txs = svc.list_transactions(user.id, biz.id, include_reversed=include_reversed)
    planned = svc.list_planned_items(user.id, biz.id)
    return {
        "currency": biz.base_currency,
        "balance": {
            "current_cash": dec_str(bal["current_cash"]),
            "opening_cash_balance": dec_str(bal["opening_cash_balance"]),
            "opening_cash_date": iso(bal["opening_cash_date"]),
            "included_tx_count": bal["included_tx_count"],
        },
        "transactions": [
            {
                "id": t.id,
                "date": iso(t.transaction_date),
                "transaction_type": t.transaction_type,
                "source_type": t.source_type,
                "amount": dec_str(t.amount),
                "description": t.description,
                "is_reversed": bool(t.is_reversed),
            }
            for t in txs
        ],
        "planned_items": [
            {
                "id": p.id,
                "date": iso(p.transaction_date),
                "transaction_type": p.transaction_type,
                "amount": dec_str(p.amount),
                "description": p.description,
            }
            for p in planned
        ],
    }


@router.post("/transactions", status_code=status.HTTP_201_CREATED)
def record_transaction(
    body: CashTransactionCreate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    tx = CashFlowService(db).record_transaction(user.id, biz.id, body)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"id": tx.id, "source_type": tx.source_type}


@router.post("/transactions/{tx_id}/reverse")
def reverse_transaction(
    tx_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    CashFlowService(db).reverse_transaction(user.id, biz.id, tx_id)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"ok": True}


@router.get("/forecast")
def get_forecast(
    horizon_days: int = Query(default=30, ge=7, le=180),
    granularity: str = Query(default="week"),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    with read_cache_scope(db):
        fc = ForecastService(db).generate_forecast(
            user.id, biz.id, horizon_days=horizon_days, granularity=granularity, as_of=biz_as_of(biz)
        )
    return {"currency": biz.base_currency, "forecast": _serialize_fc(fc)}


@router.get("/scenarios")
def get_scenarios(
    horizon_days: int = Query(default=30, ge=7, le=180),
    granularity: str = Query(default="week"),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    with read_cache_scope(db):
        res = ForecastService(db).generate_scenarios(
            user.id, biz.id, horizon_days=horizon_days, granularity=granularity, as_of=biz_as_of(biz)
        )
    return {
        "currency": biz.base_currency,
        "adjusted_customer_count": res["adjusted_customer_count"],
        "optimistic": _serialize_fc(res["optimistic"]),
        "base": _serialize_fc(res["base"]),
        "conservative": _serialize_fc(res["conservative"]),
    }


@router.post("/what-if")
def simulate_what_if(
    body: WhatIfBody,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    with read_cache_scope(db):
        fc = ForecastService(db).simulate_what_if(
            user.id,
            biz.id,
            horizon_days=max(7, min(180, body.horizon_days)),
            granularity=body.granularity,
            collection_delay_days=max(0, min(90, body.collection_delay_days)),
            extra_expense_amount=Decimal(str(body.extra_expense_amount or "0")),
            extra_expense_day=max(1, body.extra_expense_day),
            collection_rate_pct=max(0, min(100, body.collection_rate_pct)),
            as_of=biz_as_of(biz),
        )
    return {"currency": biz.base_currency, "simulation": _serialize_fc(fc)}


@router.post("/snapshots")
def capture_snapshot(
    horizon_days: int = Query(default=30, ge=7, le=180),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    snaps = ForecastSnapshotService(db).capture_all_scenarios(
        user.id, biz.id, horizon_days=horizon_days, as_of=biz_as_of(biz)
    )
    return {"saved": len(snaps)}


@router.get("/snapshots/accuracy")
def get_snapshot_accuracy(
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    rep = ForecastSnapshotService(db).get_accuracy_report(user.id, biz.id, as_of=biz_as_of(biz))
    return {
        "currency": biz.base_currency,
        "total_snapshots": rep["total_snapshots"],
        "matured_count": rep["matured_count"],
        "pending_count": rep["pending_count"],
        "by_scenario": [
            {
                "scenario": str(r["scenario"]),
                "sample_count": r["sample_count"],
                "mae": dec_str(r["mae"]),
                "avg_bias": dec_str(r["avg_bias"]),
            }
            for r in rep["by_scenario"]
        ],
        "comparisons": [
            {
                "snapshot_date": iso(c["snapshot_date"]),
                "target_date": iso(c["target_date"]),
                "horizon_days": c["horizon_days"],
                "scenario": c["scenario"],
                "projected_cash": dec_str(c["projected_cash"]),
                "actual_cash": dec_str(c["actual_cash"]),
                "error": dec_str(c["error"]),
            }
            for c in rep["comparisons"][:50]
        ],
    }
