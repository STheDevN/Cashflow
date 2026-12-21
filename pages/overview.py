"""Dashboard / Overview page (PRD Section 8.2 & 11.2)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.database.connection import get_db_session
from src.services.alert_service import AlertService
from src.services.cashflow_service import CashFlowService
from src.services.forecast_service import ForecastService
from src.services.payables_service import PayablesService
from src.services.receivables_service import ReceivablesService
from src.utils.dates import date_range_preset
from src.utils.money import ZERO
from src.utils.ui_helpers import (
    fmt_dt,
    fmt_money,
    render_empty_state,
    render_kpi_card,
    render_page_header,
    require_auth,
    status_badge_html,
)

user_id, business_id, ctx = require_auth()
as_of = ctx["as_of"]

# Top header + date filter + quick action
col_hdr, col_filter, col_action = st.columns([2.6, 1.1, 0.9])
with col_hdr:
    render_page_header(
        "Overview",
        f"{ctx['name']} · Financial snapshot as of {fmt_dt(as_of)}",
    )
with col_filter:
    st.write("")
    range_preset = st.selectbox(
        "Cash-flow trend period",
        ["This Month", "Last 30 Days", "Last 90 Days", "This Quarter", "Year to Date"],
        index=1,
        label_visibility="collapsed",
    )
with col_action:
    st.write("")
    if st.button("+ New Invoice", type="primary", use_container_width=True):
        st.switch_page("pages/invoices.py")

start_date, end_date = date_range_preset(range_preset, as_of)

with get_db_session() as db:
    cash_svc = CashFlowService(db)
    rec_svc = ReceivablesService(db)
    pay_svc = PayablesService(db)
    fc_svc = ForecastService(db)
    alert_svc = AlertService(db)

    cash_state = cash_svc.get_cash_balance(user_id, business_id, as_of=as_of)
    rec = rec_svc.get_summary(user_id, business_id, as_of=as_of)
    pay = pay_svc.get_summary(
        user_id,
        business_id,
        window_days=ctx["alert_window_days"],
        as_of=as_of,
    )
    fc30 = fc_svc.generate_forecast(user_id, business_id, horizon_days=30, granularity="week", as_of=as_of)
    fc30_daily = fc_svc.generate_forecast(user_id, business_id, horizon_days=30, granularity="day", as_of=as_of)
    trend = cash_svc.get_cash_trend(
        user_id,
        business_id,
        start_date,
        end_date,
        granularity="week" if range_preset in {"This Month", "Last 30 Days"} else "month",
    )
    activity = cash_svc.get_recent_activity(user_id, business_id, limit=8)
    active_alerts = alert_svc.sync_alerts(user_id, business_id, as_of=as_of)

net_receivables = rec["total_receivables"] - pay["total_outstanding"]

# KPI Row 1
k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi_card(
        "Current Cash Balance",
        fmt_money(cash_state["current_cash"], ctx),
        f"Opening {fmt_money(cash_state['opening_cash_balance'], ctx)} ({fmt_dt(cash_state['opening_cash_date'])})",
        accent="green" if cash_state["current_cash"] >= ctx["minimum_cash_threshold"] else "red",
    )
with k2:
    render_kpi_card(
        "Outstanding Receivables",
        fmt_money(rec["total_receivables"], ctx),
        f"{rec['active_count']} open · {fmt_money(rec['overdue_receivables'], ctx)} overdue",
        accent="blue" if rec["overdue_receivables"] == ZERO else "amber",
    )
with k3:
    render_kpi_card(
        "Outstanding Payables",
        fmt_money(pay["total_outstanding"], ctx),
        f"{fmt_money(pay['total_upcoming'], ctx)} due in next {ctx['alert_window_days']}d",
        accent="amber" if pay["total_overdue"] == ZERO else "red",
    )
with k4:
    render_kpi_card(
        "Projected Cash (30d Est.)",
        fmt_money(fc30.projected_closing_cash, ctx),
        f"Net receivables: {fmt_money(net_receivables, ctx)}",
        accent="green" if fc30.projected_closing_cash >= ctx["minimum_cash_threshold"] else "red",
    )

# Calculation transparency expander (DASH-07)
with st.expander("How are these metrics calculated?"):
    c_a, c_b, c_c, c_d = st.columns(4)
    with c_a:
        st.markdown(
            f"**Current Cash**\n\n"
            f"Opening: `{fmt_money(cash_state['opening_cash_balance'], ctx)}`\n\n"
            f"+ Inflows: `{fmt_money(cash_state['recorded_inflows'], ctx)}`\n\n"
            f"- Outflows: `{fmt_money(cash_state['recorded_outflows'], ctx)}`\n\n"
            f"+ Adjustments: `{fmt_money(cash_state['adjustments'], ctx)}`\n\n"
            f"= **{fmt_money(cash_state['current_cash'], ctx)}**"
        )
    with c_b:
        st.markdown(
            f"**Receivables**\n\n"
            f"Sum of positive unpaid balances on issued invoices "
            f"(draft & cancelled excluded). "
            f"Overdue includes invoices where `due date < {fmt_dt(as_of)}`."
        )
    with c_c:
        st.markdown(
            f"**Payables**\n\n"
            f"Sum of unpaid balances on active bills/expenses "
            f"(cancelled excluded). Creating a payable does not reduce cash until payment is recorded."
        )
    with c_d:
        st.markdown(
            f"**30-Day Forecast (Estimate)**\n\n"
            f"Current cash + expected inflows (`{fmt_money(fc30.total_expected_inflows, ctx)}`) "
            f"- expected outflows (`{fmt_money(fc30.total_expected_outflows, ctx)}`). "
            f"Overdue receivables (`{fmt_money(fc30.excluded_overdue_receivables, ctx)}`) are NOT assumed collected automatically."
        )

st.write("")

# Charts Row
ch1, ch2 = st.columns(2)
with ch1:
    st.subheader(f"Cash In vs Out ({range_preset})")
    if trend and any(t["inflows"] > ZERO or t["outflows"] > ZERO for t in trend):
        fig_bar = go.Figure()
        fig_bar.add_trace(
            go.Bar(
                name="Cash In",
                x=[t["label"] for t in trend],
                y=[float(t["inflows"]) for t in trend],
                marker_color="#059669",
            )
        )
        fig_bar.add_trace(
            go.Bar(
                name="Cash Out",
                x=[t["label"] for t in trend],
                y=[float(t["outflows"]) for t in trend],
                marker_color="#dc2626",
            )
        )
        fig_bar.update_layout(
            barmode="group",
            height=300,
            margin=dict(l=10, r=10, t=20, b=10),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            yaxis=dict(gridcolor="#e2e8f0"),
        )
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        render_empty_state(
            "No recorded cash movements in this period",
            "Record an invoice payment, payable payment, or manual cash entry to see inflow/outflow trends.",
        )

with ch2:
    st.subheader("30-Day Projected Cash Balance (Estimate)")
    fig_fc = go.Figure()
    fig_fc.add_trace(
        go.Scatter(
            name="Projected Cash",
            x=[p.period_date for p in fc30_daily.points],
            y=[float(p.closing_cash) for p in fc30_daily.points],
            mode="lines+markers",
            line=dict(color="#2563eb", width=2.5, dash="dash"),
            marker=dict(size=4),
            fill="tozeroy",
            fillcolor="rgba(37, 99, 235, 0.08)",
        )
    )
    if ctx["minimum_cash_threshold"] > ZERO:
        fig_fc.add_hline(
            y=float(ctx["minimum_cash_threshold"]),
            line_dash="dot",
            line_color="#dc2626",
            annotation_text=f"Min Threshold ({fmt_money(ctx['minimum_cash_threshold'], ctx)})",
            annotation_position="top left",
        )
    fig_fc.update_layout(
        height=300,
        margin=dict(l=10, r=10, t=20, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        yaxis=dict(gridcolor="#e2e8f0"),
    )
    st.plotly_chart(fig_fc, use_container_width=True)

# Alerts Banner / Section
if active_alerts:
    st.subheader(f"Alerts Requiring Attention ({len(active_alerts)})")
    for alert in active_alerts[:6]:
        acol, bcol = st.columns([5, 1])
        with acol:
            if alert.severity == "critical":
                st.error(f"**{alert.title}** — {alert.description}")
            elif alert.severity == "warning":
                st.warning(f"**{alert.title}** — {alert.description}")
            else:
                st.info(f"**{alert.title}** — {alert.description}")
        with bcol:
            if st.button("Dismiss", key=f"dash_dismiss_{alert.id}", use_container_width=True):
                with get_db_session() as db:
                    AlertService(db).update_status(user_id, business_id, alert.id, "dismissed")
                st.rerun()

# Lower Actionable Tables
low_l, low_r = st.columns(2)
with low_l:
    st.subheader("Overdue Invoices")
    if rec["overdue_items"]:
        rows = [
            {
                "Invoice": inv.invoice_number,
                "Customer": inv.customer_name,
                "Due Date": fmt_dt(inv.due_date),
                "Days Overdue": inv.overdue_days,
                "Balance": fmt_money(inv.outstanding_balance, ctx),
                "Status": inv.display_status,
            }
            for inv in rec["overdue_items"][:6]
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        if st.button("Manage Invoices & Receivables", key="goto_inv"):
            st.switch_page("pages/invoices.py")
    else:
        render_empty_state("No overdue invoices", "All issued invoices are either paid or within their due date.")

with low_r:
    st.subheader(f"Upcoming Payables (Next {ctx['alert_window_days']} Days)")
    combined_pay = (pay["overdue_items"] + pay["upcoming_items"])[:6]
    if combined_pay:
        rows = [
            {
                "Description": p.description,
                "Supplier": p.supplier_name,
                "Due Date": fmt_dt(p.due_date),
                "Balance": fmt_money(p.outstanding_balance, ctx),
                "Status": p.display_status,
            }
            for p in combined_pay
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        if st.button("Manage Payables & Expenses", key="goto_pay"):
            st.switch_page("pages/payables.py")
    else:
        render_empty_state("No urgent payables", "No unpaid bills are due in your configured alert window.")

st.write("")
st.subheader("Recent Activity")
if activity:
    act_rows = []
    for ev in activity:
        act_rows.append(
            {
                "Date": fmt_dt(ev["date"]),
                "Type": ev["kind"],
                "Description": ev["description"],
                "Amount": fmt_money(ev["amount"], ctx),
            }
        )
    st.dataframe(pd.DataFrame(act_rows), use_container_width=True, hide_index=True)
else:
    render_empty_state(
        "Your workspace is ready",
        "Add or CSV-import your Customers, Suppliers, Invoices, Expenses, and Payments to populate your command centre.",
    )
