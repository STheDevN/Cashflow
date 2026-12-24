"""Financial Health Centre — CashFlow IQ 2.0 decision-support layer."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.database.connection import get_db_session
from src.services.health_service import FinancialHealthService
from src.services.insight_telemetry_service import InsightTelemetryService, make_insight_key
from src.utils.ui_helpers import (
    flash_message,
    fmt_dt,
    fmt_money,
    render_flash_messages,
    render_kpi_card,
    render_page_header,
    require_auth,
)

user_id, business_id, ctx = require_auth()
as_of = ctx["as_of"]
render_flash_messages()

render_page_header(
    "Financial Health",
    "Actionable risks, trends, and priorities derived transparently from your workspace records.",
    right_meta=f"As of {fmt_dt(as_of)}",
)

with get_db_session() as db:
    report = FinancialHealthService(db).build_report(user_id, business_id, as_of=as_of)

comp = report.comparison_30d

# Top Summary Row
c1, c2, c3, c4 = st.columns(4)
accent = (
    "green" if report.score_label == "Healthy"
    else ("amber" if report.score_label == "Watch" else ("red" if report.score_label == "At Risk" else "slate"))
)
with c1:
    render_kpi_card(
        "Health Score",
        f"{report.score}/100" if report.has_sufficient_data else "—",
        report.score_label,
        accent=accent,
        icon="🩺",
    )
with c2:
    render_kpi_card(
        "Last 30d Inflows",
        fmt_money(comp["current_inflows"], ctx),
        f"Prior 30d: {fmt_money(comp['previous_inflows'], ctx)}",
        accent="green",
        icon="↗",
    )
with c3:
    render_kpi_card(
        "Last 30d Outflows",
        fmt_money(comp["current_outflows"], ctx),
        f"Prior 30d: {fmt_money(comp['previous_outflows'], ctx)}",
        accent="amber",
        icon="↘",
    )
with c4:
    render_kpi_card(
        "Last 30d Invoiced",
        fmt_money(comp["current_invoiced"], ctx),
        f"Prior 30d: {fmt_money(comp['previous_invoiced'], ctx)}",
        accent="blue",
        icon="🧾",
    )

if report.score_breakdown:
    with st.expander("How is this Health Score calculated?"):
        st.caption("Transparent deterministic scoring starting at 100, deducting points only for evidenced risks.")
        st.dataframe(
            pd.DataFrame(
                [
                    {"Factor": b["factor"], "Impact": b["impact"], "Detail": b["detail"]}
                    for b in report.score_breakdown
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

st.write("")
st.markdown(f"### Insights Requiring Attention ({len(report.insights)})")

for idx, ins in enumerate(report.insights):
    ins_key = make_insight_key(ins.category, ins.title)
    with st.container(border=True):
        top_l, top_r = st.columns([4.2, 1.1])
        with top_l:
            if ins.severity == "critical":
                st.error(f"**CRITICAL · {ins.title}**")
            elif ins.severity == "warning":
                st.warning(f"**ATTENTION · {ins.title}**")
            elif ins.severity == "positive":
                st.success(f"**HEALTHY · {ins.title}**")
            else:
                st.info(f"**INFO · {ins.title}**")
        with top_r:
            st.write("")
            if st.button("Open Records →", key=f"fh_go_{idx}", use_container_width=True):
                with get_db_session() as db:
                    InsightTelemetryService(db).record_event(
                        user_id,
                        business_id,
                        insight_key=ins_key,
                        insight_category=ins.category,
                        severity=ins.severity,
                        event_type="viewed_records",
                    )
                st.switch_page(f"pages/{ins.target_page}.py")

        b1, b2 = st.columns(2)
        with b1:
            st.markdown(f"**What happened**\n\n{ins.what_happened}")
            st.markdown(f"**Why it matters**\n\n{ins.why_it_matters}")
        with b2:
            st.markdown("**Supporting records**")
            for rec_line in ins.supporting_records:
                st.markdown(f"- {rec_line}")
            st.markdown(f"**What you can do next**\n\n{ins.next_action}")

        fb1, fb2, fb3, fb4, fb_sp = st.columns([0.9, 1.1, 1.0, 1.0, 2.5])
        with fb1:
            if st.button("👍 Useful", key=f"fh_yes_{idx}", use_container_width=True):
                with get_db_session() as db:
                    InsightTelemetryService(db).record_event(
                        user_id,
                        business_id,
                        insight_key=ins_key,
                        insight_category=ins.category,
                        severity=ins.severity,
                        event_type="feedback",
                        useful=True,
                    )
                flash_message("success", "Thanks — marked this insight as useful.")
                st.rerun()
        with fb2:
            if st.button("👎 Not helpful", key=f"fh_no_{idx}", use_container_width=True):
                with get_db_session() as db:
                    InsightTelemetryService(db).record_event(
                        user_id,
                        business_id,
                        insight_key=ins_key,
                        insight_category=ins.category,
                        severity=ins.severity,
                        event_type="feedback",
                        useful=False,
                    )
                flash_message("info", "Thanks — feedback recorded to improve insight accuracy.")
                st.rerun()
        with fb3:
            if st.button("✓ Handled", key=f"fh_act_{idx}", use_container_width=True):
                with get_db_session() as db:
                    InsightTelemetryService(db).record_event(
                        user_id,
                        business_id,
                        insight_key=ins_key,
                        insight_category=ins.category,
                        severity=ins.severity,
                        event_type="acted",
                    )
                flash_message("success", "Action recorded.")
                st.rerun()
        with fb4:
            if st.button("Dismiss", key=f"fh_dis_{idx}", use_container_width=True):
                with get_db_session() as db:
                    InsightTelemetryService(db).record_event(
                        user_id,
                        business_id,
                        insight_key=ins_key,
                        insight_category=ins.category,
                        severity=ins.severity,
                        event_type="dismissed",
                    )
                flash_message("info", "Dismissal recorded.")
                st.rerun()

if comp["category_spikes"]:
    st.write("")
    st.markdown("### Category Spending Spikes (Last 30d vs Prior 30d)")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Category": s["category"],
                    "Prior 30d": fmt_money(s["previous"], ctx),
                    "Last 30d": fmt_money(s["current"], ctx),
                    "Change": fmt_money(s["delta"], ctx),
                    "Increase %": f"+{s['increase_pct']}%",
                }
                for s in comp["category_spikes"]
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )
