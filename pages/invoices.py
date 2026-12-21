"""Invoices & Receivables page (PRD Section 8.5, 8.6 & 8.12)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pandas as pd
import plotly.express as px
import streamlit as st

from src.config.settings import PAYMENT_METHODS
from src.database.connection import get_db_session
from src.schemas.invoice import InvoiceCreate, InvoiceUpdate, PaymentCreate
from src.schemas.party import PartyCreate
from src.services.csv_import_service import CSVImportService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.services.payment_service import PaymentService
from src.services.receivables_service import AGING_BUCKETS, ReceivablesService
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
    "Invoices & Receivables",
    "Track customer invoices, record full or partial payments, monitor aging, and import from CSV.",
    right_meta=f"As of {fmt_dt(as_of)}",
)

with get_db_session() as db:
    rec_summary = ReceivablesService(db).get_summary(user_id, business_id, as_of=as_of)

# Top Receivables Summary Cards
c1, c2, c3, c4 = st.columns(4)
with c1:
    render_kpi_card("Total Receivables", fmt_money(rec_summary["total_receivables"], ctx), f"{rec_summary['active_count']} active invoices", "blue")
with c2:
    render_kpi_card("Overdue Receivables", fmt_money(rec_summary["overdue_receivables"], ctx), f"{rec_summary['overdue_count']} past due", "red" if rec_summary["overdue_receivables"] > ZERO else "green")
with c3:
    render_kpi_card("Collected to Date", fmt_money(rec_summary["total_paid"], ctx), "Valid non-reversed payments", "green")
with c4:
    render_kpi_card("Unapplied Credits", fmt_money(rec_summary["total_unapplied_credit"], ctx), "From overpayments (kept separate)", "amber")

st.write("")

tab_list, tab_create, tab_aging, tab_import = st.tabs(
    ["📋 Invoices List & Payments", "➕ Create Invoice", "📊 Receivables Aging", "📥 CSV Import"]
)

with tab_list:
    with get_db_session() as db:
        customers = CustomerService(db).list_customers(user_id, business_id, include_archived=True)
        cust_map = {"All Customers": None}
        for label, c in unique_option_labels(customers, lambda x: x.name).items():
            cust_map[label] = c.id

    f1, f2, f3, f4 = st.columns([2, 1.3, 1.3, 1.2])
    with f1:
        search = st.text_input("Search invoice #, customer, or description", key="inv_search")
    with f2:
        selected_cust_label = st.selectbox("Customer", list(cust_map.keys()), key="inv_cust_filter")
    with f3:
        status_filter = st.selectbox(
            "Status",
            ["All", "Active", "Overdue", "Unpaid", "Partially paid", "Paid", "Draft", "Cancelled"],
            key="inv_status_filter",
        )
    with f4:
        sort_by = st.selectbox("Sort by", ["Due date (soonest)", "Due date (latest)", "Balance (highest)", "Invoice #"], key="inv_sort")

    with get_db_session() as db:
        inv_views = InvoiceService(db).list_invoice_views(
            user_id,
            business_id,
            customer_id=cust_map[selected_cust_label],
            status_filter=status_filter,
            search=search,
            as_of=as_of,
        )

    if sort_by == "Due date (latest)":
        inv_views.sort(key=lambda v: v.due_date, reverse=True)
    elif sort_by == "Balance (highest)":
        inv_views.sort(key=lambda v: v.outstanding_balance, reverse=True)
    elif sort_by == "Invoice #":
        inv_views.sort(key=lambda v: v.invoice_number)

    if not inv_views:
        render_empty_state(
            "No matching invoices found",
            "Create your first invoice using the 'Create Invoice' tab, import via CSV, or relax your filters.",
        )
    else:
        filtered_balance = sum((v.outstanding_balance for v in inv_views if v.lifecycle_status == "issued"), ZERO)
        st.caption(f"Showing **{len(inv_views)}** invoice(s) · Active outstanding in view: **{fmt_money(filtered_balance, ctx)}**")

        df = pd.DataFrame(
            [
                {
                    "Invoice #": v.invoice_number,
                    "Customer": v.customer_name,
                    "Issue Date": fmt_dt(v.issue_date),
                    "Due Date": fmt_dt(v.due_date),
                    "Total": fmt_money(v.total_amount, ctx),
                    "Paid": fmt_money(v.amount_paid, ctx),
                    "Balance": fmt_money(v.outstanding_balance, ctx),
                    "Status": v.display_status,
                }
                for v in inv_views
            ]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Invoice Details & Actions")
        inv_choices = {f"{v.invoice_number} — {v.customer_name} ({v.display_status}, bal: {fmt_money(v.outstanding_balance, ctx)})": v.id for v in inv_views}
        selected_label = st.selectbox("Select an invoice to inspect, edit, or record a payment", list(inv_choices.keys()))
        selected_inv_id = inv_choices[selected_label]

        with get_db_session() as db:
            inv_svc = InvoiceService(db)
            inv_obj = inv_svc.get_invoice(user_id, business_id, selected_inv_id)
            inv_view = inv_svc.get_invoice_view(user_id, business_id, selected_inv_id, as_of=as_of)
            payments = list(inv_obj.payments or [])

        d1, d2 = st.columns([1.4, 1])
        with d1:
            st.markdown(
                f"#### {inv_view.invoice_number} &nbsp; {status_badge_html(inv_view.display_status)}",
                unsafe_allow_html=True,
            )
            st.markdown(
                f"- **Customer:** {inv_view.customer_name}\n"
                f"- **Issue / Due Date:** {fmt_dt(inv_view.issue_date)} → {fmt_dt(inv_view.due_date)}"
                + (f" (expected collection: {fmt_dt(inv_view.expected_collection_date)})" if inv_view.expected_collection_date else "")
                + f"\n- **Subtotal / Tax / Total:** {fmt_money(inv_view.subtotal, ctx)} + {fmt_money(inv_view.tax_amount, ctx)} = **{fmt_money(inv_view.total_amount, ctx)}**\n"
                f"- **Paid / Outstanding:** {fmt_money(inv_view.amount_paid, ctx)} / **{fmt_money(inv_view.outstanding_balance, ctx)}**"
                + (f"\n- **Unapplied Credit (overpayment):** {fmt_money(inv_view.unapplied_credit, ctx)}" if inv_view.unapplied_credit > ZERO else "")
            )
            if inv_view.description:
                st.caption(f"Description: {inv_view.description}")
            if inv_view.notes:
                st.caption(f"Notes: {inv_view.notes}")

            # Payment History
            st.markdown("**Payment History**")
            if payments:
                for p in payments:
                    pcol1, pcol2 = st.columns([4, 1.2])
                    with pcol1:
                        tag = " *(Reversed)*" if p.is_reversed else ""
                        ref = f" · Ref: {p.reference}" if p.reference else ""
                        st.write(f"- {fmt_dt(p.payment_date)}: **{fmt_money(p.amount, ctx)}** via {p.payment_method or '—'}{ref}{tag}")
                    with pcol2:
                        if not p.is_reversed:
                            if st.button("Reverse", key=f"rev_inv_pay_{p.id}", use_container_width=True):
                                with get_db_session() as db:
                                    PaymentService(db).reverse_invoice_payment(user_id, business_id, p.id)
                                flash_message("success", "Payment reversed and cash ledger updated.")
                                st.rerun()
            else:
                st.caption("No payments recorded yet.")

        with d2:
            if inv_view.lifecycle_status != "cancelled":
                st.markdown("##### Record Payment")
                with st.form(f"pay_inv_{inv_view.id}"):
                    default_amt = float(inv_view.outstanding_balance) if inv_view.outstanding_balance > ZERO else 0.0
                    p_amt = st.number_input("Payment amount", min_value=0.0, value=default_amt, step=100.0, format="%.2f")
                    p_date = st.date_input("Payment date", value=as_of)
                    p_method = st.selectbox("Method", PAYMENT_METHODS)
                    p_ref = st.text_input("Reference (optional)", placeholder="NEFT / UPI / Cheque #")
                    p_notes = st.text_input("Notes (optional)")
                    if st.form_submit_button("Record Payment", type="primary", use_container_width=True):
                        overpay_note = (
                            " Excess above the remaining balance is tracked as unapplied credit."
                            if Decimal(str(p_amt)) > inv_view.outstanding_balance and inv_view.outstanding_balance > ZERO
                            else ""
                        )
                        try:
                            with get_db_session() as db:
                                PaymentService(db).record_invoice_payment(
                                    user_id,
                                    business_id,
                                    inv_view.id,
                                    PaymentCreate(
                                        amount=Decimal(str(p_amt)),
                                        payment_date=p_date,
                                        payment_method=p_method,
                                        reference=p_ref or None,
                                        notes=p_notes or None,
                                    ),
                                )
                            flash_message("success", f"Payment recorded and added to cash inflows.{overpay_note}")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

                if inv_view.lifecycle_status == "draft":
                    if st.button("Confirm & Issue Draft Invoice", use_container_width=True):
                        with get_db_session() as db:
                            InvoiceService(db).issue_invoice(user_id, business_id, inv_view.id)
                        flash_message("success", "Invoice issued.")
                        st.rerun()

                with st.expander("Edit Invoice / Forecast Date"):
                    with st.form(f"edit_inv_{inv_view.id}"):
                        e_num = st.text_input("Invoice number", value=inv_view.invoice_number)
                        e_due = st.date_input("Due date", value=inv_view.due_date)
                        use_exp = st.checkbox("Set custom expected collection date", value=inv_view.expected_collection_date is not None)
                        e_exp = st.date_input(
                            "Expected collection date",
                            value=inv_view.expected_collection_date or inv_view.due_date,
                        )
                        e_sub = st.number_input("Subtotal", value=float(inv_view.subtotal), min_value=0.01, format="%.2f")
                        e_tax = st.number_input("Tax amount (informational)", value=float(inv_view.tax_amount), min_value=0.0, format="%.2f")
                        e_notes = st.text_area("Notes", value=inv_view.notes or "")
                        if st.form_submit_button("Save Changes", use_container_width=True):
                            try:
                                with get_db_session() as db:
                                    InvoiceService(db).update_invoice(
                                        user_id,
                                        business_id,
                                        inv_view.id,
                                        InvoiceUpdate(
                                            invoice_number=e_num,
                                            due_date=e_due,
                                            expected_collection_date=e_exp if use_exp else None,
                                            subtotal=Decimal(str(e_sub)),
                                            tax_amount=Decimal(str(e_tax)),
                                            notes=e_notes or None,
                                        ),
                                    )
                                flash_message("success", "Invoice updated.")
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))

                if inv_view.amount_paid == ZERO:
                    if st.button("Void / Cancel Invoice", type="secondary", use_container_width=True):
                        try:
                            with get_db_session() as db:
                                InvoiceService(db).cancel_invoice(user_id, business_id, inv_view.id)
                            flash_message("warning", "Invoice cancelled and excluded from receivables & forecasts.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

with tab_create:
    with get_db_session() as db:
        active_customers = CustomerService(db).list_customers(user_id, business_id, include_archived=False)

    st.markdown("#### Quick-add a customer (optional)")
    with st.expander("Create a new customer inline"):
        with st.form("inline_cust_form"):
            nc_name = st.text_input("Customer name *")
            nc_email = st.text_input("Email (optional)")
            if st.form_submit_button("Add Customer"):
                try:
                    with get_db_session() as db:
                        CustomerService(db).create_customer(
                            user_id, business_id, PartyCreate(name=nc_name, email=nc_email or None)
                        )
                    flash_message("success", "Customer added!")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    if not active_customers:
        render_empty_state("Add a customer first", "Create a customer above or on the Customers page before adding an invoice.")
    else:
        with st.form("create_invoice_form"):
            c_options = {label: c.id for label, c in unique_option_labels(active_customers, lambda x: x.name).items()}
            col1, col2 = st.columns(2)
            with col1:
                inv_num = st.text_input("Invoice number *", placeholder="e.g., INV-2026-105")
                cust_name = st.selectbox("Customer *", list(c_options.keys()))
                issue_dt = st.date_input("Issue date *", value=as_of)
                due_dt = st.date_input("Due date *", value=as_of + timedelta(days=30))
            with col2:
                subtotal = st.number_input("Subtotal *", min_value=0.0, value=0.0, step=500.0, format="%.2f")
                tax_amt = st.number_input("Tax amount (informational)", min_value=0.0, value=0.0, step=100.0, format="%.2f")
                status_sel = st.selectbox("Status", ["issued", "draft"], help="Draft invoices are excluded from active receivables.")
                use_exp_new = st.checkbox("Set custom expected collection date")
                exp_dt = st.date_input("Expected collection date", value=as_of + timedelta(days=30))

            desc = st.text_input("Line-item description (optional)", placeholder="e.g., Monthly retainer services")
            notes = st.text_area("Notes (optional)")

            if st.form_submit_button("Save Invoice", type="primary", use_container_width=True):
                try:
                    with get_db_session() as db:
                        InvoiceService(db).create_invoice(
                            user_id,
                            business_id,
                            InvoiceCreate(
                                customer_id=c_options[cust_name],
                                invoice_number=inv_num,
                                issue_date=issue_dt,
                                due_date=due_dt,
                                expected_collection_date=exp_dt if use_exp_new else None,
                                subtotal=Decimal(str(subtotal)),
                                tax_amount=Decimal(str(tax_amt)),
                                status=status_sel,
                                description=desc or None,
                                notes=notes or None,
                            ),
                        )
                    flash_message("success", f"Invoice '{inv_num}' saved! Creating an invoice does not increase cash until payment is recorded.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

with tab_aging:
    st.subheader("Receivables Aging Breakdown")
    buckets = rec_summary["aging_buckets"]
    counts = rec_summary["aging_counts"]
    bucket_rows = [
        {"Aging Bucket": b, "Invoices": counts[b], "Amount": float(buckets[b]), "Formatted": fmt_money(buckets[b], ctx)}
        for b in AGING_BUCKETS
    ]
    bdf = pd.DataFrame(bucket_rows)
    if sum(buckets.values(), ZERO) > ZERO:
        fig = px.bar(
            bdf,
            x="Aging Bucket",
            y="Amount",
            text="Formatted",
            color="Aging Bucket",
            color_discrete_map={
                "Current": "#059669",
                "1–30 days": "#eab308",
                "31–60 days": "#f97316",
                "61–90 days": "#ef4444",
                "90+ days": "#991b1b",
            },
        )
        fig.update_layout(showlegend=False, height=300, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(bdf[["Aging Bucket", "Invoices", "Formatted"]], use_container_width=True, hide_index=True)
    else:
        render_empty_state("No active receivables", "Once issued invoices have unpaid balances, aging buckets will appear here.")

    st.subheader("Top Customers by Outstanding Balance")
    if rec_summary["top_customers"]:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Customer": c["customer_name"],
                        "Open Invoices": c["invoice_count"],
                        "Outstanding": fmt_money(c["outstanding"], ctx),
                        "Overdue": fmt_money(c["overdue"], ctx),
                    }
                    for c in rec_summary["top_customers"]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

with tab_import:
    import_kind = st.radio(
        "What would you like to import?",
        ["invoices", "invoice_payments"],
        format_func=lambda k: "Invoices (unpaid/draft customer bills)" if k == "invoices" else "Invoice Payments Received (creates cash inflows)",
        horizontal=True,
        key="inv_import_kind",
    )

    if import_kind == "invoices":
        st.subheader("Import Invoices from CSV")
        st.caption("Download the template, fill in your invoices, preview validation & duplicate checks, then confirm import.")
        st.download_button(
            "Download Sample Invoice CSV Template",
            data=CSVImportService.get_template("invoices"),
            file_name="invoices_template.csv",
            mime="text/csv",
        )
        uploaded = st.file_uploader("Upload invoices CSV", type=["csv"], key="inv_csv_upload")
        if uploaded is not None:
            raw_bytes = uploaded.getvalue()
            try:
                with get_db_session() as db:
                    preview = CSVImportService(db).preview_invoices(user_id, business_id, uploaded.name, raw_bytes)
                st.markdown(
                    f"**Preview:** `{preview.valid_count}` valid · `{preview.duplicate_count}` duplicates (skipped) · `{preview.error_count}` errors"
                )
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Row": r.row_number,
                                "Status": r.status.upper(),
                                "Invoice #": r.data.get("invoice_number", ""),
                                "Customer": r.data.get("customer_name", ""),
                                "Subtotal": r.data.get("subtotal", ""),
                                "Message": r.message,
                            }
                            for r in preview.rows
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                if preview.valid_count > 0:
                    if st.button(f"Confirm & Import {preview.valid_count} Valid Invoice(s)", type="primary"):
                        with get_db_session() as db:
                            result = CSVImportService(db).commit_invoices(user_id, business_id, preview)
                        flash_message("success", f"Imported {result['imported']} invoice(s). Skipped {result['skipped']} duplicate(s), {result['errors']} error(s).")
                        st.rerun()
                else:
                    st.warning("No valid rows available to import.")
            except Exception as exc:
                st.error(str(exc))
    else:
        st.subheader("Import Invoice Payments from CSV")
        st.caption("Import payments already received against existing invoices. Each valid row updates the invoice balance and creates one cash inflow.")
        st.download_button(
            "Download Sample Invoice Payments CSV Template",
            data=CSVImportService.get_template("invoice_payments"),
            file_name="invoice_payments_template.csv",
            mime="text/csv",
        )
        uploaded_pay = st.file_uploader("Upload invoice payments CSV", type=["csv"], key="inv_pay_csv_upload")
        if uploaded_pay is not None:
            try:
                with get_db_session() as db:
                    preview = CSVImportService(db).preview_invoice_payments(
                        user_id, business_id, uploaded_pay.name, uploaded_pay.getvalue()
                    )
                st.markdown(
                    f"**Preview:** `{preview.valid_count}` valid · `{preview.duplicate_count}` duplicates (skipped) · `{preview.error_count}` errors"
                )
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Row": r.row_number,
                                "Status": r.status.upper(),
                                "Invoice #": r.data.get("invoice_number", ""),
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
                            result = CSVImportService(db).commit_invoice_payments(user_id, business_id, preview)
                        flash_message("success", f"Imported {result['imported']} payment(s). Skipped {result['skipped']} duplicate(s), {result['errors']} error(s).")
                        st.rerun()
                else:
                    st.warning("No valid rows available to import.")
            except Exception as exc:
                st.error(str(exc))
