"""Cash Flow Management & Deterministic 30/60/90-day Forecast page (PRD Section 8.8)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.database.connection import get_db_session
from src.schemas.cashflow import CashTransactionCreate
from src.services.cashflow_service import CashFlowService
from src.services.forecast_service import ForecastService
from src.services.snapshot_service import ForecastSnapshotService
from src.services.payables_service import PayablesService
from src.utils.money import ZERO
from src.utils.ui_helpers import (
    flash_message,
    fmt_dt,
    fmt_money,
    render_empty_state,
    render_kpi_card,
    render_page_header,
    require_auth,
    style_plotly_fig,
)

user_id, business_id, ctx = require_auth()
as_of = ctx["as_of"]

render_page_header(
    "Cash Flow & Forecast",
    "Inspect actual cash movements alongside a transparent, assumption-driven 30/60/90-day estimate.",
    right_meta=f"Opening balance effective: {fmt_dt(ctx['opening_cash_date'])}",
)

ctrl1, ctrl2, ctrl3 = st.columns([1.2, 1.2, 2.2])
with ctrl1:
    horizon = st.selectbox("Forecast horizon", [30, 60, 90], format_func=lambda d: f"{d} Days", index=0)
with ctrl2:
    granularity = st.selectbox("Display interval", ["day", "week", "month"], format_func=str.title, index=1 if horizon >= 60 else 0)
with ctrl3:
    st.markdown(
        '<div class="cfiq-disclaimer" style="margin-top:0;">'
        '<strong>Estimate Disclosure:</strong> Projected figures are deterministic estimates based on recorded '
        'expected/due dates — not guaranteed future cash flows. Actual and projected values are displayed separately.'
        '</div>',
        unsafe_allow_html=True,
    )

with get_db_session() as db:
    cash_svc = CashFlowService(db)
    fc_svc = ForecastService(db)
    cash_bal = cash_svc.get_cash_balance(user_id, business_id, as_of=as_of)
    fc = fc_svc.generate_forecast(user_id, business_id, horizon_days=horizon, granularity=granularity, as_of=as_of)
    actual_txs = cash_svc.list_transactions(user_id, business_id, include_reversed=True)
    planned_txs = cash_svc.list_planned_items(user_id, business_id)

# KPI Row
k1, k2, k3, k4 = st.columns(4)
with k1:
    render_kpi_card("Current Actual Cash", fmt_money(fc.opening_cash, ctx), f"Recorded through {fmt_dt(as_of)}", "slate")
with k2:
    render_kpi_card(f"Expected Inflows ({horizon}d)", fmt_money(fc.total_expected_inflows, ctx), "Scheduled invoices + planned", "green")
with k3:
    render_kpi_card(f"Expected Outflows ({horizon}d)", fmt_money(fc.total_expected_outflows, ctx), "Scheduled payables + planned", "red")
with k4:
    render_kpi_card(
        f"Projected Closing ({horizon}d)",
        fmt_money(fc.projected_closing_cash, ctx),
        f"Lowest: {fmt_money(fc.lowest_projected_cash, ctx)} ({fmt_dt(fc.lowest_projected_date)})",
        "red" if fc.threshold_breach_dates else "blue",
    )

if fc.threshold_breach_dates:
    st.error(
        f"⚠️ **Minimum Cash Threshold Alert:** Projected balance dips below "
        f"**{fmt_money(fc.minimum_cash_threshold, ctx)}** on **{len(fc.threshold_breach_dates)}** day(s), "
        f"first crossing on **{fmt_dt(fc.threshold_breach_dates[0])}**."
    )

if fc.excluded_overdue_receivables > ZERO or fc.excluded_unscheduled_payables > ZERO:
    st.warning(
        f"**Excluded from automatic timeline for transparency:** "
        f"Overdue receivables without future expected collection date: **{fmt_money(fc.excluded_overdue_receivables, ctx)}** · "
        f"Unscheduled/overdue payables: **{fmt_money(fc.excluded_unscheduled_payables, ctx)}**. "
        "Review the Assumptions tab to schedule expected dates."
    )

st.write("")
tab_fc, tab_scenarios, tab_assumptions, tab_ledger, tab_add = st.tabs(
    ["📈 Projected Balance", "🎯 Scenarios & What-If", "🔍 Forecast Assumptions", "📒 Actual Cash Ledger", "➕ Add Cash / Planned Entry"]
)

with tab_fc:
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Expected Inflows (Est.)",
            x=[p.period_label for p in fc.points],
            y=[float(p.expected_inflows) for p in fc.points],
            marker_color="rgba(5, 150, 105, 0.55)",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Expected Outflows (Est.)",
            x=[p.period_label for p in fc.points],
            y=[-float(p.expected_outflows) for p in fc.points],
            marker_color="rgba(220, 38, 38, 0.55)",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Projected Closing Cash (Est.)",
            x=[p.period_label for p in fc.points],
            y=[float(p.closing_cash) for p in fc.points],
            mode="lines+markers",
            line=dict(color="#2563eb", width=2.8, dash="dash"),
            marker=dict(size=6),
        )
    )
    if fc.minimum_cash_threshold > ZERO:
        fig.add_hline(
            y=float(fc.minimum_cash_threshold),
            line_dash="dot",
            line_color="#dc2626",
            annotation_text=f"Minimum threshold ({fmt_money(fc.minimum_cash_threshold, ctx)})",
        )
    fig.update_layout(barmode="relative")
    style_plotly_fig(fig, height=370)
    st.plotly_chart(fig, use_container_width=True)

    st.subheader(f"{horizon}-Day Projection Table (Reconciles with Chart)")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Period": p.period_label,
                    "Opening Cash": fmt_money(p.opening_cash, ctx),
                    "Expected Inflows": fmt_money(p.expected_inflows, ctx),
                    "Expected Outflows": fmt_money(p.expected_outflows, ctx),
                    "Net Movement": fmt_money(p.net_movement, ctx),
                    "Closing Cash (Est.)": fmt_money(p.closing_cash, ctx),
                    "Below Threshold": "⚠ Yes" if p.below_threshold else "No",
                }
                for p in fc.points
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )

with tab_scenarios:
    st.subheader(f"{horizon}-Day Forecast Scenarios (Read-Only Simulation)")
    st.caption(
        "Compare three transparent outcomes — none of these sliders modify your real invoices, payables, or cash ledger."
    )
    with get_db_session() as db:
        scenarios = ForecastService(db).generate_scenarios(
            user_id, business_id, horizon_days=horizon, granularity=granularity, as_of=as_of
        )

    sc_opt = scenarios["optimistic"]
    sc_base = scenarios["base"]
    sc_cons = scenarios["conservative"]
    adj_cnt = scenarios["adjusted_customer_count"]

    s1, s2, s3 = st.columns(3)
    with s1:
        render_kpi_card("Optimistic (On-Time)", fmt_money(sc_opt.projected_closing_cash, ctx), "Collections arrive on due/expected date", "green", "↗")
    with s2:
        render_kpi_card("Base Case (History-Adj.)", fmt_money(sc_base.projected_closing_cash, ctx), f"{adj_cnt} customer(s) shifted by avg delay (2+ paid invs)", "blue", "◆")
    with s3:
        render_kpi_card("Conservative (+15d, 85%)", fmt_money(sc_cons.projected_closing_cash, ctx), "Delayed & partial collections; bills stay due", "red" if sc_cons.threshold_breach_dates else "amber", "⚠")

    fig_sc = go.Figure()
    fig_sc.add_trace(go.Scatter(name="Optimistic", x=[p.period_label for p in sc_opt.points], y=[float(p.closing_cash) for p in sc_opt.points], mode="lines", line=dict(color="#059669", width=2.2, dash="dot")))
    fig_sc.add_trace(go.Scatter(name="Base Case (History-Adj.)", x=[p.period_label for p in sc_base.points], y=[float(p.closing_cash) for p in sc_base.points], mode="lines+markers", line=dict(color="#2563eb", width=2.8)))
    fig_sc.add_trace(go.Scatter(name="Conservative", x=[p.period_label for p in sc_cons.points], y=[float(p.closing_cash) for p in sc_cons.points], mode="lines", line=dict(color="#dc2626", width=2.2, dash="dash")))
    if sc_opt.minimum_cash_threshold > ZERO:
        fig_sc.add_hline(y=float(sc_opt.minimum_cash_threshold), line_dash="dot", line_color="#64748b", annotation_text="Min threshold")
    style_plotly_fig(fig_sc, height=320)
    st.plotly_chart(fig_sc, use_container_width=True)

    st.divider()
    st.markdown("#### Interactive What-If Simulator")
    w1, w2, w3, w4 = st.columns(4)
    with w1:
        wi_delay = st.slider("Collection delay (days)", min_value=0, max_value=60, value=0, step=5)
    with w2:
        wi_rate = st.slider("Collection rate (%)", min_value=50, max_value=100, value=100, step=5)
    with w3:
        wi_extra = st.number_input("Extra unexpected expense", min_value=0.0, value=0.0, step=1000.0, format="%.2f")
    with w4:
        wi_day = st.slider("Expense occurs on day", min_value=1, max_value=horizon, value=min(10, horizon))

    with get_db_session() as db:
        wi_fc = ForecastService(db).simulate_what_if(
            user_id,
            business_id,
            horizon_days=horizon,
            granularity=granularity,
            collection_delay_days=wi_delay,
            extra_expense_amount=Decimal(str(wi_extra)),
            extra_expense_day=wi_day,
            collection_rate_pct=wi_rate,
            as_of=as_of,
        )
    diff = wi_fc.projected_closing_cash - sc_opt.projected_closing_cash
    st.markdown(
        f"**What-If closing cash ({horizon}d):** **{fmt_money(wi_fc.projected_closing_cash, ctx)}** "
        f"(vs Optimistic baseline: `{fmt_money(diff, ctx)}`) · "
        f"Lowest point: **{fmt_money(wi_fc.lowest_projected_cash, ctx)}** on {fmt_dt(wi_fc.lowest_projected_date)}"
    )
    if wi_fc.threshold_breach_dates:
        st.error(f"Under this what-if scenario, cash drops below your minimum threshold starting **{fmt_dt(wi_fc.threshold_breach_dates[0])}**.")

    st.divider()
    st.markdown("#### Forecast vs. Actual Accuracy Tracking")
    st.caption(
        "Save today's Optimistic, Base, and Conservative projections so CashFlow IQ can measure real error once the horizon completes."
    )
    snap_col1, snap_col2 = st.columns([1.4, 3.6])
    with snap_col1:
        if st.button(f"Save {horizon}d Scenario Snapshot", key="btn_save_fc_snapshot", use_container_width=True):
            with get_db_session() as db:
                ForecastSnapshotService(db).capture_all_scenarios(
                    user_id, business_id, horizon_days=horizon, as_of=as_of
                )
            flash_message("success", f"Saved Optimistic, Base, and Conservative {horizon}-day snapshots for {fmt_dt(as_of)}.")
            st.rerun()

    with get_db_session() as db:
        acc = ForecastSnapshotService(db).get_accuracy_report(user_id, business_id, as_of=as_of)

    with snap_col2:
        st.caption(
            f"Saved snapshots: **{acc['total_snapshots']}** · "
            f"Matured (ready to compare): **{acc['matured_count']}** · "
            f"Pending horizon: **{acc['pending_count']}**"
        )

    if acc["by_scenario"]:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Scenario": str(row["scenario"]).title(),
                        "Samples": row["sample_count"],
                        "Mean Abs Error (MAE)": fmt_money(row["mae"], ctx),
                        "Avg Bias (+ over / - under)": fmt_money(row["avg_bias"], ctx),
                    }
                    for row in acc["by_scenario"]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    if acc["comparisons"]:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Snapshot Date": fmt_dt(c["snapshot_date"]),
                        "Target Date": fmt_dt(c["target_date"]),
                        "Horizon": f"{c['horizon_days']}d",
                        "Scenario": str(c["scenario"]).title(),
                        "Projected": fmt_money(c["projected_cash"], ctx),
                        "Actual": fmt_money(c["actual_cash"], ctx),
                        "Error": fmt_money(c["error"], ctx),
                    }
                    for c in acc["comparisons"][:30]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

with tab_assumptions:
    st.subheader("Contributing Records & Explicit Assumptions")
    st.caption("Edit expected collection dates on Invoices or expected payment dates on Payables to refine this forecast.")
    if fc.assumptions:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Included": "✓ Included" if a.included else "○ Excluded",
                        "Type": a.entity_type.replace("_", " ").title(),
                        "Reference": a.reference,
                        "Counterparty": a.counterparty,
                        "Direction": a.direction.title(),
                        "Amount": fmt_money(a.amount, ctx),
                        "Date": fmt_dt(a.scheduled_date),
                        "Basis / Note": a.note,
                    }
                    for a in fc.assumptions
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        render_empty_state("No scheduled items in this horizon", "Issued invoices, unpaid payables, or planned entries will appear here.")

    if planned_txs:
        st.subheader("One-off Planned Cash Entries")
        for p in planned_txs:
            c1, c2 = st.columns([4.5, 1])
            with c1:
                st.write(f"- {fmt_dt(p.transaction_date)} · **{p.transaction_type.title()}** · {p.description} — **{fmt_money(p.amount, ctx)}**")
            with c2:
                if st.button("Remove", key=f"rm_plan_{p.id}", use_container_width=True):
                    with get_db_session() as db:
                        CashFlowService(db).reverse_transaction(user_id, business_id, p.id)
                    st.rerun()

with tab_ledger:
    st.subheader("Actual Recorded Cash Transactions")
    st.caption(
        f"Formula: Opening ({fmt_money(cash_bal['opening_cash_balance'], ctx)} on {fmt_dt(cash_bal['opening_cash_date'])}) "
        f"+ Inflows ({fmt_money(cash_bal['recorded_inflows'], ctx)}) "
        f"- Outflows ({fmt_money(cash_bal['recorded_outflows'], ctx)}) "
        f"+ Adjustments ({fmt_money(cash_bal['adjustments'], ctx)}) "
        f"= **{fmt_money(cash_bal['current_cash'], ctx)}**"
    )
    if cash_bal["excluded_prior_tx_count"] > 0:
        st.info(
            f"{cash_bal['excluded_prior_tx_count']} historical transaction(s) dated before your opening balance effective date "
            f"({fmt_dt(cash_bal['opening_cash_date'])}) are excluded from the current cash balance to avoid double-counting."
        )
    if actual_txs:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Date": fmt_dt(tx.transaction_date),
                        "Type": tx.transaction_type.title(),
                        "Source": tx.source_type.replace("_", " ").title(),
                        "Description": tx.description,
                        "Amount": fmt_money(tx.amount, ctx),
                        "Status": "Reversed" if tx.is_reversed else "Active",
                    }
                    for tx in actual_txs
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
        manual_active = [t for t in actual_txs if t.source_type == "manual" and not t.is_reversed]
        if manual_active:
            with st.expander("Reverse a manual cash transaction"):
                opts = {f"{fmt_dt(t.transaction_date)} · {t.description} ({fmt_money(t.amount, ctx)})": t.id for t in manual_active}
                sel = st.selectbox("Select transaction", list(opts.keys()))
                if st.button("Reverse Selected Transaction"):
                    with get_db_session() as db:
                        CashFlowService(db).reverse_transaction(user_id, business_id, opts[sel])
                    flash_message("success", "Transaction reversed.")
                    st.rerun()
    else:
        render_empty_state("No cash transactions yet", "Record payments against invoices/payables or add a manual entry.")

with tab_add:
    with get_db_session() as db:
        exp_cats = PayablesService(db).list_categories(user_id, business_id, "expense")
        inc_cats = PayablesService(db).list_categories(user_id, business_id, "income")

    st.subheader("Add Actual Cash Movement or One-off Planned Forecast Item")
    # Keep mode and direction outside the form so date defaults, allowed types, and categories update live.
    entry_kind = st.radio(
        "Entry mode",
        ["planned", "manual"],
        format_func=lambda v: "Planned future cash item (affects forecast only)" if v == "planned" else "Actual recorded cash movement (affects current cash)",
        horizontal=True,
        key="cf_entry_kind",
    )
    allowed_directions = ["inflow", "outflow"] if entry_kind == "planned" else ["inflow", "outflow", "adjustment"]
    tx_type = st.selectbox("Direction", allowed_directions, key=f"cf_tx_type_{entry_kind}")
    cat_pool = inc_cats if tx_type == "inflow" else exp_cats
    cat_opts = {"— None —": None}
    for c in cat_pool:
        cat_opts[c.name] = c.id

    with st.form(f"add_cash_tx_form_{entry_kind}_{tx_type}"):
        c1, c2 = st.columns(2)
        with c1:
            amount_label = "Amount (negative allowed for adjustments)" if tx_type == "adjustment" else "Amount"
            amount = st.number_input(amount_label, value=0.0, step=500.0, format="%.2f")
            cat_choice = st.selectbox("Category (optional)", list(cat_opts.keys()))
        with c2:
            tx_date = st.date_input("Date", value=as_of + timedelta(days=7) if entry_kind == "planned" else as_of)
            desc = st.text_input("Description *", placeholder="e.g., Expected grant payout or one-off equipment purchase")
        if st.form_submit_button("Save Entry", type="primary", use_container_width=True):
            try:
                with get_db_session() as db:
                    CashFlowService(db).record_transaction(
                        user_id,
                        business_id,
                        CashTransactionCreate(
                            transaction_type=tx_type,
                            amount=Decimal(str(amount)),
                            transaction_date=tx_date,
                            description=desc,
                            category_id=cat_opts[cat_choice],
                            source_type=entry_kind,
                        ),
                    )
                flash_message("success", "Cash entry saved!")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
