"""Workspace Settings, Privacy, Categories, Import/Audit Logs, and Data Controls (PRD Section 8.1, 15)."""

from __future__ import annotations

import json
from decimal import Decimal

import pandas as pd
import streamlit as st

from src.config.settings import (
    BUSINESS_TYPES,
    COMMON_TIMEZONES,
    SUPPORTED_CURRENCIES,
    get_production_readiness_issues,
    get_settings,
)
from src.database.connection import get_db_session
from src.database.models import Invoice, Payable
from src.database.repositories import AuditLogRepository, assert_workspace_access
from src.schemas.business import BusinessUpdate
from src.services.alert_service import AlertService
from src.services.auth_service import AuthService
from src.services.backup_service import BackupService
from src.services.insight_telemetry_service import InsightTelemetryService
from src.services.payables_service import PayablesService
from src.utils.ui_helpers import flash_message, fmt_dt, render_page_header, require_auth

user_id, business_id, ctx = require_auth()
settings = get_settings()

render_page_header(
    "Settings",
    "Configure workspace profile, cash-flow thresholds, privacy & AI consent, categories, and data controls.",
)

tab_profile, tab_alerts, tab_cats, tab_privacy, tab_logs = st.tabs(
    ["🏢 Business Profile", "🔔 Alerts & Thresholds", "🏷️ Categories", "🔐 Privacy & Data", "📜 History & Audit"]
)

with tab_profile:
    with get_db_session() as db:
        has_financial_records = (
            db.query(Invoice.id).filter(Invoice.business_id == business_id).first() is not None
            or db.query(Payable.id).filter(Payable.business_id == business_id).first() is not None
        )

    with st.form("settings_profile_form"):
        name = st.text_input("Business name", value=ctx["name"])
        c1, c2 = st.columns(2)
        with c1:
            btype_idx = BUSINESS_TYPES.index(ctx["business_type"]) if ctx["business_type"] in BUSINESS_TYPES else 0
            btype = st.selectbox("Business type", BUSINESS_TYPES, index=btype_idx)
            curr_keys = list(SUPPORTED_CURRENCIES.keys())
            curr_idx = curr_keys.index(ctx["base_currency"]) if ctx["base_currency"] in curr_keys else 0
            currency = st.selectbox(
                "Base currency",
                curr_keys,
                index=curr_idx,
                disabled=has_financial_records,
                help="Locked once invoices or payables exist to avoid mixing currencies without FX conversion."
                if has_financial_records
                else "Base currency for all financial totals in this workspace.",
            )
        with c2:
            tz_idx = COMMON_TIMEZONES.index(ctx["timezone"]) if ctx["timezone"] in COMMON_TIMEZONES else 0
            tz = st.selectbox("Timezone", COMMON_TIMEZONES, index=tz_idx)
            op_date = st.date_input("Opening cash effective date", value=ctx["opening_cash_date"] or ctx["as_of"])

        c3, c4 = st.columns(2)
        with c3:
            op_cash = st.number_input("Opening cash balance", value=float(ctx["opening_cash_balance"]), step=1000.0, format="%.2f")
        with c4:
            min_thresh = st.number_input("Minimum cash threshold", value=float(ctx["minimum_cash_threshold"]), step=1000.0, format="%.2f")
        alert_win = st.number_input("Upcoming payable alert window (days)", min_value=1, max_value=90, value=int(ctx["alert_window_days"]))

        if st.form_submit_button("Save Workspace Settings", type="primary", use_container_width=True):
            try:
                with get_db_session() as db:
                    biz = AuthService(db).update_workspace(
                        user_id,
                        business_id,
                        BusinessUpdate(
                            name=name,
                            business_type=btype,
                            base_currency=currency,
                            timezone=tz,
                            opening_cash_balance=Decimal(str(op_cash)),
                            opening_cash_date=op_date,
                            minimum_cash_threshold=Decimal(str(min_thresh)),
                            alert_window_days=int(alert_win),
                        ),
                    )
                    st.session_state["business_name"] = biz.name
                flash_message("success", "Workspace settings updated!")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

with tab_alerts:
    st.subheader("Alert History & Status")
    if st.button("Refresh Alerts Now"):
        with get_db_session() as db:
            AlertService(db).sync_alerts(user_id, business_id, as_of=ctx["as_of"])
        flash_message("success", "Alerts synchronized.")
        st.rerun()

    with get_db_session() as db:
        alerts = AlertService(db).list_alerts(user_id, business_id)

    if not alerts:
        st.caption("No alerts recorded yet.")
    else:
        for a in alerts[:30]:
            ac1, ac2, ac3 = st.columns([4.2, 1, 1])
            with ac1:
                st.write(f"**[{a.severity.upper()}]** {a.title} — *{a.status}*")
                st.caption(a.description)
            with ac2:
                if a.status == "active" and st.button("Resolve", key=f"res_{a.id}"):
                    with get_db_session() as db:
                        AlertService(db).update_status(user_id, business_id, a.id, "resolved")
                    st.rerun()
            with ac3:
                if a.status != "dismissed" and st.button("Dismiss", key=f"dis_{a.id}"):
                    with get_db_session() as db:
                        AlertService(db).update_status(user_id, business_id, a.id, "dismissed")
                    st.rerun()

with tab_cats:
    st.subheader("Custom Expense & Income Categories")
    with st.form("add_category_form"):
        c1, c2 = st.columns([2, 1])
        with c1:
            cat_name = st.text_input("New category name")
        with c2:
            cat_type = st.selectbox("Type", ["expense", "income"])
        if st.form_submit_button("Add Category"):
            try:
                with get_db_session() as db:
                    PayablesService(db).create_category(user_id, business_id, cat_name, cat_type)
                flash_message("success", f"Category '{cat_name}' ready.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    with get_db_session() as db:
        exp_cats = PayablesService(db).list_categories(user_id, business_id, "expense")
        inc_cats = PayablesService(db).list_categories(user_id, business_id, "income")
    col_e, col_i = st.columns(2)
    with col_e:
        st.markdown("**Expense Categories**")
        st.write(", ".join(c.name for c in exp_cats))
    with col_i:
        st.markdown("**Income Categories**")
        st.write(", ".join(c.name for c in inc_cats))

with tab_privacy:
    st.subheader("AI Processing Consent")
    provider = settings.active_ai_provider
    provider_label = {"groq": "Groq", "gemini": "Gemini"}.get(provider or "", "Groq / Gemini")
    consent = st.checkbox(
        f"Allow summarized workspace metrics to be sent to the configured {provider_label} AI provider when using the AI Assistant.",
        value=ctx["ai_consent_external"],
        help="When unchecked, the AI Assistant runs strictly locally using deterministic templates.",
    )
    if st.button("Save Privacy Preference"):
        with get_db_session() as db:
            AuthService(db).update_workspace(
                user_id,
                business_id,
                BusinessUpdate(ai_consent_external=consent),
            )
        flash_message("success", "AI consent preference saved.")
        st.rerun()

    st.caption(
        f"Database backend: `{settings.masked_database_url}` · "
        f"Attachment storage: `{settings.effective_storage_backend}` · "
        f"Active AI provider: `{provider or 'local_grounded'}`"
        + (f" (`{settings.active_ai_model}`)" if settings.active_ai_model else "")
    )

    st.divider()
    st.subheader("Active Sessions & Production Safety")
    with get_db_session() as db:
        active_sessions = AuthService(db).list_active_sessions(user_id)
        telemetry_summary = InsightTelemetryService(db).get_summary(user_id, business_id)

    sc1, sc2 = st.columns([2.5, 1.5])
    with sc1:
        st.caption(
            f"You currently have **{len(active_sessions)}** active signed-in session(s). "
            "If you opened your link on a shared device, sign out all devices immediately."
        )
    with sc2:
        if st.button("Sign Out All Devices", key="btn_revoke_all_sessions", use_container_width=True):
            with get_db_session() as db:
                revoked = AuthService(db).revoke_all_user_sessions(user_id)
            st.query_params.pop("session", None)
            for key in ["user_id", "user_name", "user_email", "session_token", "business_id", "business_name", "ai_messages"]:
                st.session_state.pop(key, None)
            flash_message("info", f"Revoked {revoked} active session(s). Please sign in again.")
            st.rerun()

    readiness_issues = get_production_readiness_issues(settings)
    if readiness_issues:
        with st.expander(f"Pre-Launch Safety Checklist ({len(readiness_issues)} item(s) pending)"):
            for item in readiness_issues:
                st.markdown(f"- {item}")
    else:
        st.success("All automated pre-launch production safety checks passed.")

    st.divider()
    st.subheader("Insight Usefulness & Pilot Feedback")
    st.caption(
        f"Events recorded: **{telemetry_summary['total_events']}** · "
        f"Opened records: **{telemetry_summary['viewed_records']}** · "
        f"Handled: **{telemetry_summary['acted']}** · "
        f"Dismissed: **{telemetry_summary['dismissed']}** · "
        f"Useful votes: **{telemetry_summary['useful_yes']} / {telemetry_summary['useful_yes'] + telemetry_summary['useful_no']}**"
        + (
            f" ({telemetry_summary['useful_rate_pct']}%)"
            if telemetry_summary["useful_rate_pct"] is not None
            else ""
        )
    )
    st.download_button(
        "Export Pilot Feedback JSON",
        data=json.dumps(telemetry_summary, indent=2),
        file_name=f"cashflow_iq_insight_feedback_{ctx['as_of']}.json",
        mime="application/json",
        key="download_insight_feedback",
    )

    st.divider()
    st.subheader("Full Workspace Backup & Restore (v2.0)")
    st.caption(
        "Exports every table: workspace settings, categories, customers, suppliers, invoices, "
        "invoice payments, payables, payable payments, cash ledger (including planned items), alerts, "
        "attachment metadata, import history, and audit logs."
    )
    if st.button("Prepare Complete JSON Backup"):
        with get_db_session() as db:
            st.session_state["_cfiq_backup_json"] = BackupService(db).export_workspace_bytes(user_id, business_id)
            st.session_state["_cfiq_backup_name"] = f"cashflow_iq_backup_v2_{ctx['as_of']}.json"

    if st.session_state.get("_cfiq_backup_json"):
        st.download_button(
            "Download Full JSON Backup (v2.0)",
            data=st.session_state["_cfiq_backup_json"],
            file_name=st.session_state.get("_cfiq_backup_name", "cashflow_iq_backup_v2.json"),
            mime="application/json",
            key="download_backup_json",
        )

    with st.expander("Restore from a Backup v2.0 JSON file (empty workspace only)"):
        restore_file = st.file_uploader("Upload backup JSON", type=["json"], key="restore_backup_upload")
        if restore_file is not None:
            if st.button("Validate & Restore Backup", type="primary", key="btn_restore_backup"):
                try:
                    payload = json.loads(restore_file.getvalue().decode("utf-8"))
                    with get_db_session() as db:
                        counts = BackupService(db).restore_into_workspace(user_id, business_id, payload)
                    flash_message("success", f"Backup restored successfully: {counts}")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    st.divider()
    st.subheader("Danger Zone — Delete Workspace")
    st.warning("Deleting this workspace permanently removes all its customers, suppliers, invoices, payables, cash ledger, alerts, and logs.")
    confirm_name = st.text_input("Type the workspace name to confirm deletion", placeholder=ctx["name"])
    if st.button("Permanently Delete Workspace", type="secondary"):
        if confirm_name.strip() == ctx["name"].strip():
            with get_db_session() as db:
                AuthService(db).delete_workspace(user_id, business_id)
            for key in ["business_id", "business_name", "ai_messages", "_cfiq_backup_json", "_cfiq_backup_name"]:
                st.session_state.pop(key, None)
            flash_message("success", "Workspace deleted.")
            st.rerun()
        else:
            st.error("Workspace name did not match.")

with tab_logs:
    with get_db_session() as db:
        assert_workspace_access(db, user_id, business_id)
        imports = AuditLogRepository(db).list_imports(business_id)
        audits = AuditLogRepository(db).list(business_id, limit=50)

    st.subheader("CSV Import History")
    if imports:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Date": fmt_dt(i.created_at),
                        "Type": i.record_type.title(),
                        "File": i.file_name,
                        "Total": i.total_rows,
                        "Imported": i.imported_rows,
                        "Skipped": i.skipped_rows,
                        "Errors": i.error_rows,
                    }
                    for i in imports
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No CSV imports yet.")

    st.subheader("Audit Log (Latest 50 Actions)")
    if audits:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Timestamp": i.created_at.strftime("%Y-%m-%d %H:%M UTC"),
                        "Action": i.action,
                        "Entity": i.entity_type,
                        "After": i.after_snapshot or "",
                    }
                    for i in audits
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("No audit events yet.")
