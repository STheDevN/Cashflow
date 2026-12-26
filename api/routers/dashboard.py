"""Overview dashboard, Financial Health Centre, alerts, and insight telemetry endpoints."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import biz_as_of, get_db, resolve_active_business
from api.serializers import dec_str, iso, serialize_business
from src.database.models import Business, User
from src.database.read_cache import read_cache_scope
from src.services.alert_service import AlertService
from src.services.cashflow_service import CashFlowService
from src.services.forecast_service import ForecastService
from src.services.health_service import FinancialHealthService
from src.services.insight_telemetry_service import InsightTelemetryService, make_insight_key
from src.services.payables_service import PayablesService
from src.services.receivables_service import ReceivablesService
from src.utils.money import ZERO

router = APIRouter()


class AlertStatusBody(BaseModel):
    status: str  # active | dismissed | resolved


class InsightEventBody(BaseModel):
    insight_key: str
    insight_category: str
    severity: str = "info"
    event_type: str  # viewed_records | acted | dismissed | feedback
    useful: bool | None = None
    note: str | None = None


def _range_dates(range_key: str, ref: date) -> tuple[date, date]:
    rk = (range_key or "last_30").lower()
    if rk == "this_month":
        return ref.replace(day=1), ref
    if rk == "last_90":
        return ref - timedelta(days=89), ref
    if rk == "this_quarter":
        q_month = ((ref.month - 1) // 3) * 3 + 1
        return date(ref.year, q_month, 1), ref
    if rk == "ytd":
        return date(ref.year, 1, 1), ref
    return ref - timedelta(days=29), ref


def _serialize_insight(ins: Any) -> dict[str, Any]:
    return {
        "key": make_insight_key(ins.category, ins.title),
        "category": ins.category,
        "severity": ins.severity,
        "title": ins.title,
        "what_happened": ins.what_happened,
        "why_it_matters": ins.why_it_matters,
        "supporting_records": ins.supporting_records,
        "next_action": ins.next_action,
        "target_page": ins.target_page,
    }


@router.get("/overview")
def get_overview(
    range_key: str = Query(default="last_30"),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    start_dt, end_dt = _range_dates(range_key, as_of)

    cash_svc = CashFlowService(db)
    rec_svc = ReceivablesService(db)
    pay_svc = PayablesService(db)
    fc_svc = ForecastService(db)
    alert_svc = AlertService(db)

    with read_cache_scope(db):
        alert_svc.sync_alerts(user.id, biz.id, as_of=as_of)
        cash = cash_svc.get_cash_balance(user.id, biz.id, as_of=as_of)
        period = cash_svc.get_period_summary(user.id, biz.id, start_dt, end_dt)
        trend = cash_svc.get_cash_trend(user.id, biz.id, start_dt, end_dt)
        recent = cash_svc.get_recent_activity(user.id, biz.id, limit=8)
        rec = rec_svc.get_summary(user.id, biz.id, as_of=as_of)
        pay = pay_svc.get_summary(user.id, biz.id, window_days=biz.alert_window_days or 14, as_of=as_of)
        fc30 = fc_svc.generate_forecast(user.id, biz.id, horizon_days=30, granularity="week", as_of=as_of)
        active_alerts = alert_svc.list_alerts(user.id, biz.id, status="active")
        health = FinancialHealthService(db).build_report(user.id, biz.id, as_of=as_of)

    is_empty = not (
        rec["active_count"] > 0
        or rec["total_paid"] > ZERO
        or len(pay["active_items"]) > 0
        or pay["total_paid"] > ZERO
        or cash["included_tx_count"] > 0
    )

    return {
        "business": serialize_business(biz, as_of),
        "range": {"key": range_key, "start": iso(start_dt), "end": iso(end_dt)},
        "is_empty": is_empty,
        "kpis": {
            "current_cash": dec_str(cash["current_cash"]),
            "opening_cash": dec_str(cash["opening_cash_balance"]),
            "opening_cash_date": iso(cash["opening_cash_date"]),
            "included_tx_count": cash["included_tx_count"],
            "excluded_pre_opening_count": cash.get("excluded_pre_opening_count", 0),
            "outstanding_receivables": dec_str(rec["total_receivables"]),
            "overdue_receivables": dec_str(rec["overdue_receivables"]),
            "overdue_invoice_count": rec["overdue_count"],
            "active_invoice_count": rec["active_count"],
            "outstanding_payables": dec_str(pay["total_outstanding"]),
            "overdue_payables": dec_str(pay["total_overdue"]),
            "upcoming_payables": dec_str(pay["total_upcoming"]),
            "projected_cash_30d": dec_str(fc30.projected_closing_cash),
            "lowest_cash_30d": dec_str(fc30.lowest_projected_cash),
            "lowest_cash_date": iso(fc30.lowest_projected_date),
            "threshold_breached": len(fc30.threshold_breach_dates) > 0,
        },
        "period_summary": {
            "inflows": dec_str(period["inflows"]),
            "outflows": dec_str(period["outflows"]),
            "adjustments": dec_str(period.get("adjustments", ZERO)),
            "net_movement": dec_str(period["net_movement"]),
        },
        "cash_trend": [
            {
                "label": str(row.get("period", row.get("label", ""))),
                "inflows": float(row.get("inflows", 0)),
                "outflows": float(row.get("outflows", 0)),
                "net": float(row.get("net_movement", row.get("net", 0))),
            }
            for row in trend
        ],
        "forecast_30d": [
            {
                "label": p.period_label,
                "date": iso(p.period_date),
                "closing_cash": float(p.closing_cash),
                "inflows": float(p.expected_inflows),
                "outflows": float(p.expected_outflows),
                "below_threshold": p.below_threshold,
            }
            for p in fc30.points
        ],
        "minimum_cash_threshold": float(fc30.minimum_cash_threshold),
        "overdue_invoices": [
            {
                "id": inv.id,
                "invoice_number": inv.invoice_number,
                "customer_name": inv.customer_name,
                "due_date": iso(inv.due_date),
                "overdue_days": inv.overdue_days,
                "outstanding": dec_str(inv.outstanding_balance),
                "status": inv.display_status,
            }
            for inv in rec["overdue_items"][:8]
        ],
        "upcoming_payables": [
            {
                "id": p.id,
                "description": p.description,
                "supplier_name": p.supplier_name,
                "category_name": p.category_name,
                "due_date": iso(p.due_date),
                "outstanding": dec_str(p.outstanding_balance),
                "status": p.display_status,
            }
            for p in (pay["overdue_items"] + pay["upcoming_items"])[:8]
        ],
        "recent_activity": [
            {
                "id": str(tx.get("entity_id", "")),
                "date": iso(tx.get("date")),
                "type": str(tx.get("direction", tx.get("kind", ""))),
                "kind": str(tx.get("kind", "")),
                "description": str(tx.get("description", "")),
                "amount": dec_str(tx.get("amount")),
                "source_type": str(tx.get("entity_type", "")),
                "target_page": str(tx.get("target_page", "cash_flow")),
            }
            for tx in recent
        ],
        "alerts": [
            {
                "id": a.id,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "title": a.title,
                "description": a.description,
                "status": a.status,
                "created_at": iso(a.created_at),
            }
            for a in active_alerts[:10]
        ],
        "health_score": {
            "score": health.score,
            "label": health.score_label,
            "has_sufficient_data": health.has_sufficient_data,
        },
        "daily_priorities": [_serialize_insight(i) for i in health.insights[:3]],
    }


@router.get("/health-report")
def get_health_report(
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    with read_cache_scope(db):
        rep = FinancialHealthService(db).build_report(user.id, biz.id, as_of=as_of)
    comp = rep.comparison_30d
    return {
        "as_of": iso(rep.as_of),
        "currency": biz.base_currency,
        "score": rep.score,
        "score_label": rep.score_label,
        "has_sufficient_data": rep.has_sufficient_data,
        "score_breakdown": [
            {"factor": str(b["factor"]), "impact": str(b["impact"]), "detail": str(b["detail"])}
            for b in rep.score_breakdown
        ],
        "insights": [_serialize_insight(i) for i in rep.insights],
        "comparison_30d": {
            "current_inflows": dec_str(comp["current_inflows"]),
            "previous_inflows": dec_str(comp["previous_inflows"]),
            "current_outflows": dec_str(comp["current_outflows"]),
            "previous_outflows": dec_str(comp["previous_outflows"]),
            "current_invoiced": dec_str(comp["current_invoiced"]),
            "previous_invoiced": dec_str(comp["previous_invoiced"]),
            "category_spikes": [
                {
                    "category": s["category"],
                    "previous": dec_str(s["previous"]),
                    "current": dec_str(s["current"]),
                    "delta": dec_str(s["delta"]),
                    "increase_pct": str(s["increase_pct"]),
                }
                for s in comp["category_spikes"]
            ],
        },
    }


@router.get("/alerts")
def list_alerts(
    status: str | None = Query(default=None),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    svc = AlertService(db)
    svc.sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    rows = svc.list_alerts(user.id, biz.id, status=status)
    return {
        "alerts": [
            {
                "id": a.id,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "title": a.title,
                "description": a.description,
                "status": a.status,
                "related_entity_type": a.related_entity_type,
                "related_entity_id": a.related_entity_id,
                "created_at": iso(a.created_at),
            }
            for a in rows
        ]
    }


@router.patch("/alerts/{alert_id}")
def update_alert_status(
    alert_id: str,
    body: AlertStatusBody,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    a = AlertService(db).update_status(user.id, biz.id, alert_id, body.status)
    return {"id": a.id, "status": a.status}


@router.post("/insight-events")
def record_insight_event(
    body: InsightEventBody,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    ev = InsightTelemetryService(db).record_event(
        user.id,
        biz.id,
        insight_key=body.insight_key,
        insight_category=body.insight_category,
        severity=body.severity,
        event_type=body.event_type,
        useful=body.useful,
        note=body.note,
    )
    return {"id": ev.id, "event_type": ev.event_type}


@router.get("/insight-events/summary")
def get_insight_telemetry_summary(
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    return InsightTelemetryService(db).get_summary(user.id, biz.id)
