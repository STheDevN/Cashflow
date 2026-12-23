"""Builds authorized, deterministically computed financial context for the AI assistant."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from src.database.repositories import BusinessRepository, assert_workspace_access
from src.services.cashflow_service import CashFlowService
from src.services.forecast_service import ForecastService
from src.services.payables_service import PayablesService
from src.services.receivables_service import ReceivablesService
from src.utils.dates import format_date, today_in_timezone
from src.utils.money import format_currency


def build_workspace_context(
    db: Session,
    user_id: str,
    business_id: str,
    *,
    as_of: date | None = None,
) -> dict[str, Any]:
    """Gather pre-calculated, authorized metrics for a single business workspace."""
    assert_workspace_access(db, user_id, business_id)
    biz = BusinessRepository(db).get_by_id(business_id)
    if biz is None:
        raise ValueError("Business workspace not found.")

    ref_date = as_of or today_in_timezone(biz.timezone)
    currency = biz.base_currency
    month_start = ref_date.replace(day=1)
    week_end = ref_date + timedelta(days=7)

    cash_svc = CashFlowService(db)
    rec_svc = ReceivablesService(db)
    pay_svc = PayablesService(db)
    fc_svc = ForecastService(db)

    from src.services.analytics_service import AnalyticsService
    from src.services.health_service import FinancialHealthService

    cash_bal = cash_svc.get_cash_balance(user_id, business_id, as_of=ref_date)
    month_summary = cash_svc.get_period_summary(user_id, business_id, month_start, ref_date)
    rec = rec_svc.get_summary(user_id, business_id, as_of=ref_date)
    pay = pay_svc.get_summary(user_id, business_id, window_days=biz.alert_window_days or 14, as_of=ref_date)
    fc30 = fc_svc.generate_forecast(user_id, business_id, horizon_days=30, granularity="week", as_of=ref_date)
    fc60 = fc_svc.generate_forecast(user_id, business_id, horizon_days=60, granularity="month", as_of=ref_date)
    scenarios_30d = fc_svc.generate_scenarios(user_id, business_id, horizon_days=30, granularity="week", as_of=ref_date)
    comp_30d = AnalyticsService(db).get_period_comparison(user_id, business_id, days=30, as_of=ref_date)
    health = FinancialHealthService(db).build_report(user_id, business_id, as_of=ref_date)

    due_this_week = [
        {
            "id": p.id,
            "description": p.description,
            "supplier": p.supplier_name,
            "outstanding": str(p.outstanding_balance),
            "outstanding_formatted": format_currency(p.outstanding_balance, currency),
            "due_date": format_date(p.due_date),
            "status": p.display_status,
        }
        for p in pay["active_items"]
        if p.due_date is not None and p.due_date <= week_end
    ]

    overdue_invoices = [
        {
            "id": inv.id,
            "invoice_number": inv.invoice_number,
            "customer": inv.customer_name,
            "outstanding": str(inv.outstanding_balance),
            "outstanding_formatted": format_currency(inv.outstanding_balance, currency),
            "due_date": format_date(inv.due_date),
            "overdue_days": inv.overdue_days,
            "status": inv.display_status,
        }
        for inv in rec["overdue_items"]
    ]

    upcoming_payables = [
        {
            "id": p.id,
            "description": p.description,
            "supplier": p.supplier_name,
            "category": p.category_name,
            "outstanding": str(p.outstanding_balance),
            "outstanding_formatted": format_currency(p.outstanding_balance, currency),
            "due_date": format_date(p.due_date),
            "status": p.display_status,
        }
        for p in pay["upcoming_items"]
    ]

    overdue_payables = [
        {
            "id": p.id,
            "description": p.description,
            "supplier": p.supplier_name,
            "outstanding": str(p.outstanding_balance),
            "outstanding_formatted": format_currency(p.outstanding_balance, currency),
            "due_date": format_date(p.due_date),
            "overdue_days": p.overdue_days,
        }
        for p in pay["overdue_items"]
    ]

    top_customers = [
        {
            "customer_id": c["customer_id"],
            "customer_name": c["customer_name"],
            "outstanding": str(c["outstanding"]),
            "outstanding_formatted": format_currency(c["outstanding"], currency),
            "overdue_formatted": format_currency(c["overdue"], currency),
            "invoice_count": c["invoice_count"],
        }
        for c in rec["top_customers"][:5]
    ]

    reporting_period = f"{format_date(month_start)} to {format_date(ref_date)} (with 30-day forecast to {format_date(fc30.end_date)})"

    return {
        "business_name": biz.name,
        "currency": currency,
        "as_of": format_date(ref_date),
        "reporting_period": reporting_period,
        "data_basis": (
            f"Computed deterministically from active workspace records as of {format_date(ref_date)}. "
            "Draft and cancelled invoices are excluded from receivables. "
            "Forecasts use expected dates where provided, otherwise due dates, and are estimates only."
        ),
        "cash": {
            "current_cash": str(cash_bal["current_cash"]),
            "current_cash_formatted": format_currency(cash_bal["current_cash"], currency),
            "opening_cash_formatted": format_currency(cash_bal["opening_cash_balance"], currency),
            "opening_cash_date": format_date(cash_bal["opening_cash_date"]),
            "minimum_threshold_formatted": format_currency(biz.minimum_cash_threshold, currency),
            "month_inflows_formatted": format_currency(month_summary["inflows"], currency),
            "month_outflows_formatted": format_currency(month_summary["outflows"], currency),
            "month_net_formatted": format_currency(month_summary["net_movement"], currency),
            "month_net_raw": str(month_summary["net_movement"]),
        },
        "receivables": {
            "total_formatted": format_currency(rec["total_receivables"], currency),
            "total_raw": str(rec["total_receivables"]),
            "overdue_formatted": format_currency(rec["overdue_receivables"], currency),
            "overdue_count": rec["overdue_count"],
            "active_count": rec["active_count"],
            "aging_buckets": {k: format_currency(v, currency) for k, v in rec["aging_buckets"].items()},
            "overdue_invoices": overdue_invoices,
            "top_customers": top_customers,
        },
        "payables": {
            "total_formatted": format_currency(pay["total_outstanding"], currency),
            "total_raw": str(pay["total_outstanding"]),
            "overdue_formatted": format_currency(pay["total_overdue"], currency),
            "overdue_count": pay["overdue_count"],
            "upcoming_formatted": format_currency(pay["total_upcoming"], currency),
            "upcoming_count": pay["upcoming_count"],
            "window_days": biz.alert_window_days or 14,
            "due_this_week": due_this_week,
            "upcoming_payables": upcoming_payables,
            "overdue_payables": overdue_payables,
            "by_category": {k: format_currency(v, currency) for k, v in list(pay["by_category"].items())[:6]},
        },
        "forecast_30d": {
            "end_date": format_date(fc30.end_date),
            "expected_inflows_formatted": format_currency(fc30.total_expected_inflows, currency),
            "expected_outflows_formatted": format_currency(fc30.total_expected_outflows, currency),
            "net_movement_formatted": format_currency(fc30.net_movement, currency),
            "net_movement_raw": str(fc30.net_movement),
            "projected_closing_formatted": format_currency(fc30.projected_closing_cash, currency),
            "lowest_cash_formatted": format_currency(fc30.lowest_projected_cash, currency),
            "lowest_cash_date": format_date(fc30.lowest_projected_date),
            "threshold_breaches": [format_date(d) for d in fc30.threshold_breach_dates[:5]],
            "excluded_overdue_raw": str(fc30.excluded_overdue_receivables),
            "excluded_overdue_formatted": format_currency(fc30.excluded_overdue_receivables, currency),
            "excluded_unscheduled_formatted": format_currency(fc30.excluded_unscheduled_payables, currency),
            "top_inflows": [
                {"ref": a.reference, "counterparty": a.counterparty, "amount": format_currency(a.amount, currency), "date": format_date(a.scheduled_date)}
                for a in fc30.assumptions if a.included and a.direction == "inflow"
            ][:5],
            "top_outflows": [
                {"ref": a.reference, "counterparty": a.counterparty, "amount": format_currency(a.amount, currency), "date": format_date(a.scheduled_date)}
                for a in fc30.assumptions if a.included and a.direction == "outflow"
            ][:5],
        },
        "forecast_60d": {
            "end_date": format_date(fc60.end_date),
            "projected_closing_formatted": format_currency(fc60.projected_closing_cash, currency),
            "net_movement_formatted": format_currency(fc60.net_movement, currency),
        },
        "scenarios_30d": {
            "optimistic_closing": format_currency(scenarios_30d["optimistic"].projected_closing_cash, currency),
            "base_closing": format_currency(scenarios_30d["base"].projected_closing_cash, currency),
            "conservative_closing": format_currency(scenarios_30d["conservative"].projected_closing_cash, currency),
            "adjusted_customers": scenarios_30d["adjusted_customer_count"],
        },
        "comparison_30d": {
            "current_inflows": format_currency(comp_30d["current_inflows"], currency),
            "previous_inflows": format_currency(comp_30d["previous_inflows"], currency),
            "current_outflows": format_currency(comp_30d["current_outflows"], currency),
            "previous_outflows": format_currency(comp_30d["previous_outflows"], currency),
            "current_invoiced": format_currency(comp_30d["current_invoiced"], currency),
            "previous_invoiced": format_currency(comp_30d["previous_invoiced"], currency),
            "category_spikes": [
                {"category": s["category"], "increase_pct": str(s["increase_pct"]), "delta": format_currency(s["delta"], currency)}
                for s in comp_30d["category_spikes"][:4]
            ],
        },
        "financial_health": {
            "score": health.score,
            "label": health.score_label,
            "top_insights": [
                {
                    "title": i.title,
                    "severity": i.severity,
                    "what_happened": i.what_happened,
                    "next_action": i.next_action,
                    "target_page": i.target_page,
                }
                for i in health.insights[:5]
            ],
        },
        "ai_consent_external": bool(biz.ai_consent_external),
    }
