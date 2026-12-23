"""Customers management page (PRD Section 8.3)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.database.connection import get_db_session
from src.schemas.party import PartyCreate, PartyUpdate
from src.services.analytics_service import AnalyticsService
from src.services.csv_import_service import CSVImportService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.utils.money import ZERO
from src.utils.ui_helpers import (
    flash_message,
    fmt_dt,
    fmt_money,
    render_empty_state,
    render_page_header,
    require_auth,
    unique_option_labels,
)

user_id, business_id, ctx = require_auth()
as_of = ctx["as_of"]

render_page_header(
    "Customers",
    "Manage customer contacts, review invoice and payment history, and archive inactive records safely.",
)

tab_dir, tab_add, tab_import = st.tabs(["👥 Directory & Details", "➕ Add Customer", "📥 CSV Import"])

with tab_dir:
    col_s, col_arch = st.columns([3, 1])
    with col_s:
        search = st.text_input("Search by name, email, or phone", key="cust_search")
    with col_arch:
        st.write("")
        show_archived = st.checkbox("Include archived", value=False)

    with get_db_session() as db:
        customers = CustomerService(db).list_customers(
            user_id,
            business_id,
            include_archived=show_archived,
            search=search,
        )
        all_invs = InvoiceService(db).list_invoice_views(user_id, business_id, as_of=as_of)
        cust_analytics_map = {
            a.customer_id: a
            for a in AnalyticsService(db).get_customer_analytics(user_id, business_id, include_archived=True, as_of=as_of)
        }

    inv_by_cust: dict[str, list] = {}
    for inv in all_invs:
        inv_by_cust.setdefault(inv.customer_id, []).append(inv)

    if not customers:
        render_empty_state("No customers found", "Add your first customer or import a list using CSV.")
    else:
        rows = []
        for c in customers:
            cinvs = [i for i in inv_by_cust.get(c.id, []) if i.lifecycle_status != "cancelled"]
            outstanding = sum((i.outstanding_balance for i in cinvs if i.lifecycle_status == "issued"), ZERO)
            overdue = sum((i.outstanding_balance for i in cinvs if i.is_overdue), ZERO)
            ca = cust_analytics_map.get(c.id)
            avg_dtp = f"{ca.avg_days_to_pay}d" if ca and ca.avg_days_to_pay is not None else "—"
            pattern = "Repeat late (2+)" if ca and ca.repeat_late_pattern else "Normal"
            rows.append(
                {
                    "Name": c.name,
                    "Invoiced": fmt_money(ca.total_invoiced if ca else ZERO, ctx),
                    "Collected": fmt_money(ca.total_collected if ca else ZERO, ctx),
                    "Outstanding": fmt_money(outstanding, ctx),
                    "Overdue": fmt_money(overdue, ctx),
                    "Avg Days to Pay": avg_dtp,
                    "Pattern": pattern,
                    "Status": "Archived" if c.archived_at else "Active",
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Customer Detail & History")
        choice_map = unique_option_labels(
            customers,
            lambda c: f"{c.name}" + (" (Archived)" if c.archived_at else ""),
        )
        selected = choice_map[st.selectbox("Select customer", list(choice_map.keys()))]
        cinvs = inv_by_cust.get(selected.id, [])

        d1, d2 = st.columns([1.4, 1])
        with d1:
            st.markdown(f"#### {selected.name}")
            st.markdown(
                f"- **Email:** {selected.email or '—'}\n"
                f"- **Phone:** {selected.phone or '—'}\n"
                f"- **Address:** {selected.address or '—'}\n"
                f"- **Notes:** {selected.notes or '—'}"
            )
            st.markdown("**Linked Invoices**")
            if cinvs:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Invoice #": i.invoice_number,
                                "Issue": fmt_dt(i.issue_date),
                                "Due": fmt_dt(i.due_date),
                                "Total": fmt_money(i.total_amount, ctx),
                                "Paid": fmt_money(i.amount_paid, ctx),
                                "Balance": fmt_money(i.outstanding_balance, ctx),
                                "Status": i.display_status,
                            }
                            for i in cinvs
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.caption("No invoices linked to this customer yet.")

        with d2:
            st.markdown("##### Edit Customer")
            with st.form(f"edit_cust_{selected.id}"):
                e_name = st.text_input("Name *", value=selected.name)
                e_email = st.text_input("Email", value=selected.email or "")
                e_phone = st.text_input("Phone", value=selected.phone or "")
                e_addr = st.text_area("Address", value=selected.address or "")
                e_notes = st.text_area("Notes", value=selected.notes or "")
                if st.form_submit_button("Save Changes", type="primary", use_container_width=True):
                    try:
                        with get_db_session() as db:
                            CustomerService(db).update_customer(
                                user_id,
                                business_id,
                                selected.id,
                                PartyUpdate(
                                    name=e_name,
                                    email=e_email or None,
                                    phone=e_phone or None,
                                    address=e_addr or None,
                                    notes=e_notes or None,
                                ),
                            )
                        flash_message("success", "Customer updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

            if selected.archived_at is None:
                if st.button("Archive Customer", use_container_width=True):
                    with get_db_session() as db:
                        CustomerService(db).archive_customer(user_id, business_id, selected.id)
                    flash_message("info", "Customer archived. Historical invoices remain intact.")
                    st.rerun()
            else:
                if st.button("Restore Customer", use_container_width=True):
                    with get_db_session() as db:
                        CustomerService(db).restore_customer(user_id, business_id, selected.id)
                    flash_message("success", "Customer restored.")
                    st.rerun()

with tab_add:
    with st.form("create_customer_form"):
        name = st.text_input("Customer name *")
        c1, c2 = st.columns(2)
        with c1:
            email = st.text_input("Email (optional)")
        with c2:
            phone = st.text_input("Phone (optional)")
        address = st.text_area("Address (optional)")
        notes = st.text_area("Notes (optional)")
        if st.form_submit_button("Add Customer", type="primary", use_container_width=True):
            try:
                with get_db_session() as db:
                    CustomerService(db).create_customer(
                        user_id,
                        business_id,
                        PartyCreate(name=name, email=email or None, phone=phone or None, address=address or None, notes=notes or None),
                    )
                flash_message("success", "Customer created!")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

with tab_import:
    st.subheader("Import Customers from CSV")
    st.download_button(
        "Download Customer CSV Template",
        data=CSVImportService.get_template("customers"),
        file_name="customers_template.csv",
        mime="text/csv",
    )
    uploaded = st.file_uploader("Upload customers CSV", type=["csv"], key="cust_csv_upload")
    if uploaded is not None:
        try:
            with get_db_session() as db:
                preview = CSVImportService(db).preview_parties(user_id, business_id, "customers", uploaded.name, uploaded.getvalue())
            st.markdown(f"**Preview:** `{preview.valid_count}` valid · `{preview.duplicate_count}` duplicates · `{preview.error_count}` errors")
            st.dataframe(
                pd.DataFrame([{"Row": r.row_number, "Status": r.status.upper(), "Name": r.data.get("name", ""), "Message": r.message} for r in preview.rows]),
                use_container_width=True,
                hide_index=True,
            )
            if preview.valid_count > 0 and st.button(f"Confirm & Import {preview.valid_count} Customer(s)", type="primary"):
                with get_db_session() as db:
                    res = CSVImportService(db).commit_parties(user_id, business_id, preview)
                flash_message("success", f"Imported {res['imported']} customer(s).")
                st.rerun()
        except Exception as exc:
            st.error(str(exc))
