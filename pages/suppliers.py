"""Suppliers management page (PRD Section 8.4)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.database.connection import get_db_session
from src.schemas.party import PartyCreate, PartyUpdate
from src.services.analytics_service import AnalyticsService
from src.services.csv_import_service import CSVImportService
from src.services.payables_service import PayablesService
from src.services.supplier_service import SupplierService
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
    "Suppliers",
    "Track vendors and suppliers, inspect linked obligations and payment history, and archive safely.",
)

tab_dir, tab_add, tab_import = st.tabs(["🏢 Directory & Details", "➕ Add Supplier", "📥 CSV Import"])

with tab_dir:
    col_s, col_arch = st.columns([3, 1])
    with col_s:
        search = st.text_input("Search by name, email, or phone", key="sup_search")
    with col_arch:
        st.write("")
        show_archived = st.checkbox("Include archived", value=False)

    with get_db_session() as db:
        suppliers = SupplierService(db).list_suppliers(
            user_id,
            business_id,
            include_archived=show_archived,
            search=search,
        )
        all_pays = PayablesService(db).list_payable_views(user_id, business_id, as_of=as_of)
        sup_analytics_map = {
            a.supplier_id: a
            for a in AnalyticsService(db).get_supplier_analytics(user_id, business_id, include_archived=True, as_of=as_of)
        }

    pay_by_sup: dict[str, list] = {}
    for p in all_pays:
        if p.supplier_id:
            pay_by_sup.setdefault(p.supplier_id, []).append(p)

    if not suppliers:
        render_empty_state("No suppliers found", "Add a supplier or import a CSV list.")
    else:
        rows = []
        for s in suppliers:
            spays = [p for p in pay_by_sup.get(s.id, []) if p.lifecycle_status != "cancelled"]
            outstanding = sum((p.outstanding_balance for p in spays), ZERO)
            sa = sup_analytics_map.get(s.id)
            trend_str = f"{sa.spend_change_pct:+.1f}%" if sa and sa.spend_change_pct is not None else "—"
            rows.append(
                {
                    "Name": s.name,
                    "Total Billed": fmt_money(sa.total_billed if sa else ZERO, ctx),
                    "Total Paid": fmt_money(sa.total_paid if sa else ZERO, ctx),
                    "Outstanding": fmt_money(outstanding, ctx),
                    "Last 30d Spend": fmt_money(sa.recent_30d_spend if sa else ZERO, ctx),
                    "30d Trend": trend_str,
                    "Status": "Archived" if s.archived_at else "Active",
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Supplier Detail & History")
        choice_map = unique_option_labels(
            suppliers,
            lambda s: f"{s.name}" + (" (Archived)" if s.archived_at else ""),
        )
        selected = choice_map[st.selectbox("Select supplier", list(choice_map.keys()))]
        spays = pay_by_sup.get(selected.id, [])

        d1, d2 = st.columns([1.4, 1])
        with d1:
            st.markdown(f"#### {selected.name}")
            st.markdown(
                f"- **Email:** {selected.email or '—'}\n"
                f"- **Phone:** {selected.phone or '—'}\n"
                f"- **Address:** {selected.address or '—'}\n"
                f"- **Notes:** {selected.notes or '—'}"
            )
            st.markdown("**Linked Payables & Payment History**")
            if spays:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Description": p.description,
                                "Category": p.category_name,
                                "Due Date": fmt_dt(p.due_date),
                                "Amount": fmt_money(p.amount, ctx),
                                "Paid": fmt_money(p.amount_paid, ctx),
                                "Balance": fmt_money(p.outstanding_balance, ctx),
                                "Status": p.display_status,
                            }
                            for p in spays
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.caption("No payables linked to this supplier yet.")

        with d2:
            st.markdown("##### Edit Supplier")
            with st.form(f"edit_sup_{selected.id}"):
                e_name = st.text_input("Name *", value=selected.name)
                e_email = st.text_input("Email", value=selected.email or "")
                e_phone = st.text_input("Phone", value=selected.phone or "")
                e_addr = st.text_area("Address", value=selected.address or "")
                e_notes = st.text_area("Notes", value=selected.notes or "")
                if st.form_submit_button("Save Changes", type="primary", use_container_width=True):
                    try:
                        with get_db_session() as db:
                            SupplierService(db).update_supplier(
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
                        flash_message("success", "Supplier updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

            if selected.archived_at is None:
                if st.button("Archive Supplier", use_container_width=True):
                    with get_db_session() as db:
                        SupplierService(db).archive_supplier(user_id, business_id, selected.id)
                    flash_message("info", "Supplier archived. Historical records remain intact.")
                    st.rerun()
            else:
                if st.button("Restore Supplier", use_container_width=True):
                    with get_db_session() as db:
                        SupplierService(db).restore_supplier(user_id, business_id, selected.id)
                    flash_message("success", "Supplier restored.")
                    st.rerun()

with tab_add:
    with st.form("create_supplier_form"):
        name = st.text_input("Supplier name *")
        c1, c2 = st.columns(2)
        with c1:
            email = st.text_input("Email (optional)")
        with c2:
            phone = st.text_input("Phone (optional)")
        address = st.text_area("Address (optional)")
        notes = st.text_area("Notes (optional)")
        if st.form_submit_button("Add Supplier", type="primary", use_container_width=True):
            try:
                with get_db_session() as db:
                    SupplierService(db).create_supplier(
                        user_id,
                        business_id,
                        PartyCreate(name=name, email=email or None, phone=phone or None, address=address or None, notes=notes or None),
                    )
                flash_message("success", "Supplier created!")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

with tab_import:
    st.subheader("Import Suppliers from CSV")
    st.download_button(
        "Download Supplier CSV Template",
        data=CSVImportService.get_template("suppliers"),
        file_name="suppliers_template.csv",
        mime="text/csv",
    )
    uploaded = st.file_uploader("Upload suppliers CSV", type=["csv"], key="sup_csv_upload")
    if uploaded is not None:
        try:
            with get_db_session() as db:
                preview = CSVImportService(db).preview_parties(user_id, business_id, "suppliers", uploaded.name, uploaded.getvalue())
            st.markdown(f"**Preview:** `{preview.valid_count}` valid · `{preview.duplicate_count}` duplicates · `{preview.error_count}` errors")
            st.dataframe(
                pd.DataFrame([{"Row": r.row_number, "Status": r.status.upper(), "Name": r.data.get("name", ""), "Message": r.message} for r in preview.rows]),
                use_container_width=True,
                hide_index=True,
            )
            if preview.valid_count > 0 and st.button(f"Confirm & Import {preview.valid_count} Supplier(s)", type="primary"):
                with get_db_session() as db:
                    res = CSVImportService(db).commit_parties(user_id, business_id, preview)
                flash_message("success", f"Imported {res['imported']} supplier(s).")
                st.rerun()
        except Exception as exc:
            st.error(str(exc))
