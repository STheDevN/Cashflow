"""Reports & Exports page (PRD Section 8.10)."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from src.database.connection import get_db_session
from src.services.report_service import ReportService, rows_to_csv_bytes
from src.utils.dates import date_range_preset
from src.utils.ui_helpers import (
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
    "Reports & Exports",
    "Date-filtered financial summaries with matching CSV exports and printable summary output.",
)

f1, f2, f3 = st.columns([1.4, 1.1, 1.1])
with f1:
    preset = st.selectbox(
        "Date range preset",
        ["This Month", "Last Month", "Last 30 Days", "Last 90 Days", "This Quarter", "Year to Date", "Custom"],
        index=3,
    )
default_start, default_end = date_range_preset(preset if preset != "Custom" else "Last 90 Days", as_of)
with f2:
    start_date = st.date_input("From date", value=default_start, disabled=(preset != "Custom"))
with f3:
    end_date = st.date_input("To date", value=default_end, disabled=(preset != "Custom"))

if preset != "Custom":
    start_date, end_date = default_start, default_end

if start_date > end_date:
    st.error("From date cannot be later than To date.")
    st.stop()

with get_db_session() as db:
    rep = ReportService(db)
    cf = rep.cash_flow_summary(user_id, business_id, start_date, end_date)
    rec = rep.receivables_summary(user_id, business_id, start_date, end_date)
    pay = rep.payables_summary(user_id, business_id, start_date, end_date)
    printable_html = rep.build_printable_html(user_id, business_id, start_date, end_date)

st.download_button(
    "🖨️ Download Printable Summary (Open & Print to PDF)",
    data=printable_html,
    file_name=f"cashflow_iq_summary_{start_date}_{end_date}.html",
    mime="text/html",
)

tab_cf, tab_rec, tab_pay = st.tabs(["💰 Cash Flow Summary", "🧾 Receivables Summary", "💸 Payables & Expense Summary"])

with tab_cf:
    if cf.get("opening_date_after_start"):
        st.info(
            f"Your opening cash balance is effective from **{fmt_dt(cf['opening_cash_date'])}**. "
            f"{cf.get('excluded_prior_tx_count', 0)} earlier transaction(s) are excluded from these totals and export to prevent double-counting."
        )
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Opening Cash", fmt_money(cf["opening_cash"], ctx), f"Before {fmt_dt(start_date)}", "slate")
    with k2:
        render_kpi_card("Recorded Inflows", fmt_money(cf["inflows"], ctx), "Period cash in", "green")
    with k3:
        render_kpi_card("Recorded Outflows", fmt_money(cf["outflows"], ctx), "Period cash out", "red")
    with k4:
        render_kpi_card("Adjustments", fmt_money(cf["adjustments"], ctx), "Net adjustments", "amber")
    with k5:
        render_kpi_card("Closing Cash", fmt_money(cf["closing_cash"], ctx), f"As of {fmt_dt(end_date)}", "blue")

    tx_headers = ["Date", "Type", "Source", "Description", "Amount"]
    tx_rows = [
        [str(tx.transaction_date), tx.transaction_type, tx.source_type, tx.description, str(tx.amount)]
        for tx in cf["transactions"]
    ]
    st.write("")
    if tx_rows:
        st.download_button(
            "Export Cash Flow CSV",
            data=rows_to_csv_bytes(tx_headers, tx_rows),
            file_name=f"cashflow_report_{start_date}_{end_date}.csv",
            mime="text/csv",
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Date": fmt_dt(tx.transaction_date),
                        "Type": tx.transaction_type.title(),
                        "Source": tx.source_type.replace("_", " ").title(),
                        "Description": tx.description,
                        "Amount": fmt_money(tx.amount, ctx),
                    }
                    for tx in cf["transactions"]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        render_empty_state("No cash movements in selected range", "Try expanding the date filter.")

with tab_rec:
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Active Invoiced", fmt_money(rec["total_invoiced"], ctx), "Issued in period", "slate")
    with k2:
        render_kpi_card("Collected", fmt_money(rec["total_paid"], ctx), "Valid payments", "green")
    with k3:
        render_kpi_card("Outstanding", fmt_money(rec["total_outstanding"], ctx), "Still unpaid", "blue")
    with k4:
        render_kpi_card("Overdue", fmt_money(rec["total_overdue"], ctx), "Past due date", "red")

    rec_headers = ["Invoice Number", "Customer", "Issue Date", "Due Date", "Total", "Paid", "Outstanding", "Status"]
    rec_rows = [
        [v.invoice_number, v.customer_name, str(v.issue_date), str(v.due_date), str(v.total_amount), str(v.amount_paid), str(v.outstanding_balance), v.display_status]
        for v in rec["items"]
    ]
    st.write("")
    if rec_rows:
        st.download_button(
            "Export Receivables CSV",
            data=rows_to_csv_bytes(rec_headers, rec_rows),
            file_name=f"receivables_report_{start_date}_{end_date}.csv",
            mime="text/csv",
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Invoice #": v.invoice_number,
                        "Customer": v.customer_name,
                        "Issue": fmt_dt(v.issue_date),
                        "Due": fmt_dt(v.due_date),
                        "Total": fmt_money(v.total_amount, ctx),
                        "Paid": fmt_money(v.amount_paid, ctx),
                        "Balance": fmt_money(v.outstanding_balance, ctx),
                        "Status": v.display_status,
                    }
                    for v in rec["items"]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        render_empty_state("No invoices issued in selected range", "Try expanding the date filter.")

with tab_pay:
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Total Billed", fmt_money(pay["total_billed"], ctx), "Active bills in period", "slate")
    with k2:
        render_kpi_card("Paid Out", fmt_money(pay["total_paid"], ctx), "Settled payments", "green")
    with k3:
        render_kpi_card("Outstanding", fmt_money(pay["total_outstanding"], ctx), "Unpaid obligations", "amber")
    with k4:
        render_kpi_card("Overdue", fmt_money(pay["total_overdue"], ctx), "Past due date", "red")

    st.write("")
    if pay["by_category"]:
        cdf = pd.DataFrame(
            [{"Category": k, "Amount": float(v), "Formatted": fmt_money(v, ctx)} for k, v in pay["by_category"].items()]
        )
        fig = px.pie(
            cdf,
            names="Category",
            values="Amount",
            hole=0.5,
            color_discrete_sequence=["#2563eb", "#059669", "#d97706", "#7c3aed", "#0891b2", "#dc2626", "#475569"],
        )
        style_plotly_fig(fig, height=300, legend_top=False)
        fig.update_layout(hovermode="closest")
        st.plotly_chart(fig, use_container_width=True)

    pay_headers = ["Description", "Supplier", "Category", "Bill Date", "Due Date", "Amount", "Paid", "Outstanding", "Status"]
    pay_rows = [
        [v.description, v.supplier_name, v.category_name, str(v.bill_date), str(v.due_date or ""), str(v.amount), str(v.amount_paid), str(v.outstanding_balance), v.display_status]
        for v in pay["items"]
    ]
    if pay_rows:
        st.download_button(
            "Export Payables & Expenses CSV",
            data=rows_to_csv_bytes(pay_headers, pay_rows),
            file_name=f"payables_report_{start_date}_{end_date}.csv",
            mime="text/csv",
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Description": v.description,
                        "Supplier": v.supplier_name,
                        "Category": v.category_name,
                        "Bill Date": fmt_dt(v.bill_date),
                        "Due Date": fmt_dt(v.due_date),
                        "Amount": fmt_money(v.amount, ctx),
                        "Paid": fmt_money(v.amount_paid, ctx),
                        "Balance": fmt_money(v.outstanding_balance, ctx),
                        "Status": v.display_status,
                    }
                    for v in pay["items"]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        render_empty_state("No payables or expenses in selected range", "Try expanding the date filter.")
