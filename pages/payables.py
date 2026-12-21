"""Payables & Expenses page (PRD Section 8.7 & 8.12)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pandas as pd
import plotly.express as px
import streamlit as st

from src.config.settings import PAYMENT_METHODS
from src.database.connection import get_db_session
from src.schemas.invoice import PaymentCreate
from src.schemas.payable import PayableCreate, PayableUpdate
from src.services.csv_import_service import CSVImportService
from src.services.payables_service import PayablesService
from src.services.payment_service import PaymentService
from src.services.supplier_service import SupplierService
from src.utils.money import ZERO
from src.utils.ui_helpers import (
    flash_message,
    fmt_dt,
    fmt_money,
    render_empty_state,
    render_kpi_card,
    render_page_header,
    require_auth,
    status_badge_html,
    unique_option_labels,
)

user_id, business_id, ctx = require_auth()
as_of = ctx["as_of"]

render_page_header(
    "Payables & Expenses",
    "Record supplier bills and business expenses, schedule payment dates, and track obligations without double-counting.",
    right_meta=f"As of {fmt_dt(as_of)}",
)

with get_db_session() as db:
    summary = PayablesService(db).get_summary(user_id, business_id, window_days=ctx["alert_window_days"], as_of=as_of)

c1, c2, c3, c4 = st.columns(4)
with c1:
    render_kpi_card("Outstanding Payables", fmt_money(summary["total_outstanding"], ctx), f"{len(summary['active_items'])} unpaid bills", "amber")
with c2:
    render_kpi_card("Overdue Payables", fmt_money(summary["total_overdue"], ctx), f"{summary['overdue_count']} past due", "red" if summary["total_overdue"] > ZERO else "green")
with c3:
    render_kpi_card(f"Due in Next {ctx['alert_window_days']}d", fmt_money(summary["total_upcoming"], ctx), f"{summary['upcoming_count']} upcoming", "blue")
with c4:
    render_kpi_card("Paid Out", fmt_money(summary["total_paid"], ctx), "Recorded payable payments", "green")

st.write("")

tab_list, tab_create, tab_cats, tab_import = st.tabs(
    ["📋 Payables List & Payments", "➕ Add Expense / Payable", "🏷️ Category Breakdown", "📥 CSV Import"]
)

with tab_list:
    with get_db_session() as db:
        cats = PayablesService(db).list_categories(user_id, business_id, "expense")
        cat_filter_map = {"All Categories": None}
        for c in cats:
            cat_filter_map[c.name] = c.id

    f1, f2, f3 = st.columns([2, 1.3, 1.3])
    with f1:
        search = st.text_input("Search description, supplier, or category", key="pay_search")
    with f2:
        cat_label = st.selectbox("Category", list(cat_filter_map.keys()), key="pay_cat_filter")
    with f3:
        status_filter = st.selectbox("Status", ["All", "Active", "Overdue", "Unpaid", "Partially paid", "Paid", "Cancelled"], key="pay_status_filter")

    with get_db_session() as db:
        views = PayablesService(db).list_payable_views(
            user_id,
            business_id,
            category_id=cat_filter_map[cat_label],
            status_filter=status_filter,
            search=search,
            as_of=as_of,
        )

    if not views:
        render_empty_state(
            "No matching payables found",
            "Add an expense or supplier bill in the 'Add Expense / Payable' tab or import from CSV.",
        )
    else:
        filtered_bal = sum((v.outstanding_balance for v in views if v.lifecycle_status != "cancelled"), ZERO)
        st.caption(f"Showing **{len(views)}** record(s) · Outstanding in view: **{fmt_money(filtered_bal, ctx)}**")

        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Description": v.description,
                        "Supplier": v.supplier_name,
                        "Category": v.category_name,
                        "Bill Date": fmt_dt(v.bill_date),
                        "Due Date": fmt_dt(v.due_date),
                        "Total": fmt_money(v.amount, ctx),
                        "Balance": fmt_money(v.outstanding_balance, ctx),
                        "Status": v.display_status,
                    }
                    for v in views
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        st.divider()
        st.subheader("Payable Details & Actions")
        choices = {f"{v.description} — {v.supplier_name} ({v.display_status}, bal: {fmt_money(v.outstanding_balance, ctx)})": v.id for v in views}
        selected_label = st.selectbox("Select a payable", list(choices.keys()))
        selected_id = choices[selected_label]

        with get_db_session() as db:
            pay_obj = PayablesService(db).get_payable(user_id, business_id, selected_id)
            pview = next(v for v in PayablesService(db).list_payable_views(user_id, business_id, as_of=as_of) if v.id == selected_id)
            payments = list(pay_obj.payments or [])
            exp_cats = PayablesService(db).list_categories(user_id, business_id, "expense")

        d1, d2 = st.columns([1.4, 1])
        with d1:
            st.markdown(f"#### {pview.description} &nbsp; {status_badge_html(pview.display_status)}", unsafe_allow_html=True)
            st.markdown(
                f"- **Supplier:** {pview.supplier_name}\n"
                f"- **Category:** {pview.category_name}\n"
                f"- **Bill / Due Date:** {fmt_dt(pview.bill_date)} → {fmt_dt(pview.due_date)}"
                + (f" (expected payment: {fmt_dt(pview.expected_payment_date)})" if pview.expected_payment_date else "")
                + f"\n- **Amount / Paid / Balance:** {fmt_money(pview.amount, ctx)} / {fmt_money(pview.amount_paid, ctx)} / **{fmt_money(pview.outstanding_balance, ctx)}**"
            )
            if pview.notes:
                st.caption(f"Notes: {pview.notes}")

            st.markdown("**Payment History**")
            if payments:
                for p in payments:
                    pc1, pc2 = st.columns([4, 1.2])
                    with pc1:
                        tag = " *(Reversed)*" if p.is_reversed else ""
                        ref = f" · Ref: {p.reference}" if p.reference else ""
                        st.write(f"- {fmt_dt(p.payment_date)}: **{fmt_money(p.amount, ctx)}** via {p.payment_method or '—'}{ref}{tag}")
                    with pc2:
                        if not p.is_reversed:
                            if st.button("Reverse", key=f"rev_pay_{p.id}", use_container_width=True):
                                with get_db_session() as db:
                                    PaymentService(db).reverse_payable_payment(user_id, business_id, p.id)
                                flash_message("success", "Payable payment reversed and cash ledger updated.")
                                st.rerun()
            else:
                st.caption("No payments recorded yet.")

        with d2:
            if pview.lifecycle_status != "cancelled":
                if pview.outstanding_balance > ZERO:
                    st.markdown("##### Record Payment")
                    with st.form(f"pay_payable_{pview.id}"):
                        amt = st.number_input("Payment amount", min_value=0.01, max_value=float(pview.outstanding_balance), value=float(pview.outstanding_balance), step=100.0, format="%.2f")
                        p_date = st.date_input("Payment date", value=as_of)
                        p_method = st.selectbox("Method", PAYMENT_METHODS)
                        p_ref = st.text_input("Reference (optional)")
                        if st.form_submit_button("Record Outflow Payment", type="primary", use_container_width=True):
                            try:
                                with get_db_session() as db:
                                    PaymentService(db).record_payable_payment(
                                        user_id,
                                        business_id,
                                        pview.id,
                                        PaymentCreate(
                                            amount=Decimal(str(amt)),
                                            payment_date=p_date,
                                            payment_method=p_method,
                                            reference=p_ref or None,
                                        ),
                                    )
                                flash_message("success", "Payment recorded and deducted from actual cash.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

                with st.expander("Edit Payable / Expected Date"):
                    cat_edit_map = {c.name: c.id for c in exp_cats}
                    with st.form(f"edit_pay_{pview.id}"):
                        ed_desc = st.text_input("Description", value=pview.description)
                        ed_amt = st.number_input("Amount", value=float(pview.amount), min_value=0.01, format="%.2f")
                        ed_cat = st.selectbox("Category", list(cat_edit_map.keys()), index=list(cat_edit_map.keys()).index(pview.category_name) if pview.category_name in cat_edit_map else 0)
                        has_due = st.checkbox("Has due date", value=pview.due_date is not None)
                        ed_due = st.date_input("Due date", value=pview.due_date or pview.bill_date)
                        has_exp = st.checkbox("Set expected payment date", value=pview.expected_payment_date is not None)
                        ed_exp = st.date_input("Expected payment date", value=pview.expected_payment_date or pview.due_date or as_of)
                        ed_notes = st.text_area("Notes", value=pview.notes or "")
                        if st.form_submit_button("Save Changes", use_container_width=True):
                            try:
                                with get_db_session() as db:
                                    PayablesService(db).update_payable(
                                        user_id,
                                        business_id,
                                        pview.id,
                                        PayableUpdate(
                                            description=ed_desc,
                                            amount=Decimal(str(ed_amt)),
                                            category_id=cat_edit_map[ed_cat],
                                            due_date=ed_due if has_due else None,
                                            expected_payment_date=ed_exp if has_exp else None,
                                            notes=ed_notes or None,
                                        ),
                                    )
                                flash_message("success", "Payable updated.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

                if pview.amount_paid == ZERO:
                    if st.button("Cancel Payable", use_container_width=True):
                        try:
                            with get_db_session() as db:
                                PayablesService(db).cancel_payable(user_id, business_id, pview.id)
                            flash_message("warning", "Payable cancelled.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

with tab_create:
    with get_db_session() as db:
        suppliers = SupplierService(db).list_suppliers(user_id, business_id, include_archived=False)
        cats = PayablesService(db).list_categories(user_id, business_id, "expense")

    sup_map = {"— No supplier —": None}
    for label, s in unique_option_labels(suppliers, lambda x: x.name).items():
        sup_map[label] = s.id
    cat_map = {c.name: c.id for c in cats}

    with st.form("create_payable_form"):
        col1, col2 = st.columns(2)
        with col1:
            desc = st.text_input("Description *", placeholder="e.g., Office rent — December")
            amount = st.number_input("Amount *", min_value=0.0, value=0.0, step=500.0, format="%.2f")
            sup_name = st.selectbox("Supplier (optional)", list(sup_map.keys()))
            cat_name = st.selectbox("Category *", list(cat_map.keys()))
        with col2:
            bill_dt = st.date_input("Bill / Transaction date *", value=as_of)
            use_due = st.checkbox("Set due date", value=True)
            due_dt = st.date_input("Due date", value=as_of + timedelta(days=15))
            use_exp = st.checkbox("Set expected payment date (for forecast)", value=False)
            exp_dt = st.date_input("Expected payment date", value=as_of + timedelta(days=15))
        notes = st.text_area("Notes (optional)")
        mark_paid_now = st.checkbox("Also record full payment right now (deducts from current cash)")
        if st.form_submit_button("Save Expense / Payable", type="primary", use_container_width=True):
            try:
                with get_db_session() as db:
                    pay = PayablesService(db).create_payable(
                        user_id,
                        business_id,
                        PayableCreate(
                            description=desc,
                            amount=Decimal(str(amount)),
                            bill_date=bill_dt,
                            due_date=due_dt if use_due else None,
                            expected_payment_date=exp_dt if use_exp else None,
                            supplier_id=sup_map[sup_name],
                            category_id=cat_map[cat_name],
                            notes=notes or None,
                        ),
                    )
                    if mark_paid_now:
                        PaymentService(db).record_payable_payment(
                            user_id,
                            business_id,
                            pay.id,
                            PaymentCreate(
                                amount=Decimal(str(amount)),
                                payment_date=bill_dt,
                                payment_method="Bank Transfer",
                            ),
                        )
                flash_message("success", "Saved!" if not mark_paid_now else "Saved and recorded payment in cash ledger!")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

with tab_cats:
    st.subheader("Expenses by Category (All Active Records)")
    if summary["by_category"]:
        cdf = pd.DataFrame(
            [{"Category": k, "Amount": float(v), "Formatted": fmt_money(v, ctx)} for k, v in summary["by_category"].items()]
        )
        fig = px.bar(cdf, x="Amount", y="Category", orientation="h", text="Formatted", color_discrete_sequence=["#334155"])
        fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=320, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(cdf[["Category", "Formatted"]], use_container_width=True, hide_index=True)
    else:
        render_empty_state("No expenses yet", "Category totals will appear after you add payables or expenses.")

with tab_import:
    import_kind = st.radio(
        "What would you like to import?",
        ["expenses", "payable_payments"],
        format_func=lambda k: "Expenses / Payables (unpaid bills)" if k == "expenses" else "Payable Payments Made (creates cash outflows)",
        horizontal=True,
        key="pay_import_kind",
    )

    if import_kind == "expenses":
        st.subheader("Import Expenses / Payables from CSV")
        st.download_button(
            "Download Sample Expense CSV Template",
            data=CSVImportService.get_template("expenses"),
            file_name="expenses_template.csv",
            mime="text/csv",
        )
        uploaded = st.file_uploader("Upload expenses CSV", type=["csv"], key="exp_csv_upload")
        if uploaded is not None:
            try:
                with get_db_session() as db:
                    preview = CSVImportService(db).preview_expenses(user_id, business_id, uploaded.name, uploaded.getvalue())
                st.markdown(f"**Preview:** `{preview.valid_count}` valid · `{preview.duplicate_count}` duplicates · `{preview.error_count}` errors")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Row": r.row_number,
                                "Status": r.status.upper(),
                                "Description": r.data.get("description", ""),
                                "Amount": r.data.get("amount", ""),
                                "Bill Date": r.data.get("bill_date", ""),
                                "Message": r.message,
                            }
                            for r in preview.rows
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                if preview.valid_count > 0:
                    if st.button(f"Confirm & Import {preview.valid_count} Valid Expense(s)", type="primary"):
                        with get_db_session() as db:
                            res = CSVImportService(db).commit_expenses(user_id, business_id, preview)
                        flash_message("success", f"Imported {res['imported']} expense(s). Skipped {res['skipped']} duplicate(s), {res['errors']} error(s).")
                        st.rerun()
            except Exception as exc:
                st.error(str(exc))
    else:
        st.subheader("Import Payable Payments from CSV")
        st.caption("Import payments already made against existing payables. Match by description (plus optional bill_date if duplicate descriptions exist).")
        st.download_button(
            "Download Sample Payable Payments CSV Template",
            data=CSVImportService.get_template("payable_payments"),
            file_name="payable_payments_template.csv",
            mime="text/csv",
        )
        uploaded_pp = st.file_uploader("Upload payable payments CSV", type=["csv"], key="pay_pay_csv_upload")
        if uploaded_pp is not None:
            try:
                with get_db_session() as db:
                    preview = CSVImportService(db).preview_payable_payments(
                        user_id, business_id, uploaded_pp.name, uploaded_pp.getvalue()
                    )
                st.markdown(f"**Preview:** `{preview.valid_count}` valid · `{preview.duplicate_count}` duplicates · `{preview.error_count}` errors")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Row": r.row_number,
                                "Status": r.status.upper(),
                                "Description": r.data.get("description", ""),
                                "Amount": r.data.get("amount", ""),
                                "Payment Date": r.data.get("payment_date", ""),
                                "Reference": r.data.get("reference", ""),
                                "Message": r.message,
                            }
                            for r in preview.rows
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                if preview.valid_count > 0:
                    if st.button(f"Confirm & Import {preview.valid_count} Payment(s)", type="primary"):
                        with get_db_session() as db:
                            res = CSVImportService(db).commit_payable_payments(user_id, business_id, preview)
                        flash_message("success", f"Imported {res['imported']} payment(s). Skipped {res['skipped']} duplicate(s), {res['errors']} error(s).")
                        st.rerun()
                else:
                    st.warning("No valid rows available to import.")
            except Exception as exc:
                st.error(str(exc))
