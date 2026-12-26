"""CashFlow IQ — Financial Command Centre for Small Businesses.

Main Streamlit entry point managing authentication, workspace onboarding,
and multi-page navigation.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from html import escape

import streamlit as st

from src.config.settings import (
    BUSINESS_TYPES,
    COMMON_TIMEZONES,
    SUPPORTED_CURRENCIES,
    get_settings,
)
from src.database.connection import get_db_session
from src.schemas.auth import PasswordResetConfirm, UserLogin, UserRegister
from src.schemas.business import BusinessCreate
from src.services.auth_service import AuthService
from src.utils.dates import today_in_timezone
from src.utils.observability import configure_logging, init_sentry
from src.utils.ui_helpers import ensure_db_ready, flash_message, inject_styles, render_flash_messages
from src.utils.upload_hub import render_document_upload_hub

_boot_settings = get_settings()
configure_logging(_boot_settings.log_level, json_format=_boot_settings.is_production)
init_sentry(_boot_settings.sentry_dsn, environment=_boot_settings.app_env)

st.set_page_config(
    page_title="CashFlow IQ — Financial Command Centre",
    page_icon="💹",
    layout="wide",
    initial_sidebar_state="auto",
)
if not (st.session_state.get("user_id") or st.query_params.get("session")):
    # Hide sidebar immediately on frame 0 before any DB call so logged-out visitors see no flash.
    st.markdown(
        "<style>section[data-testid='stSidebar'], [data-testid='stSidebarCollapsedControl'] { display: none !important; }</style>",
        unsafe_allow_html=True,
    )


def _set_user_session(user, session_token: str | None = None, remember: bool = True) -> None:
    st.session_state["user_id"] = user.id
    st.session_state["user_name"] = user.name
    st.session_state["user_email"] = user.email
    st.session_state["remember_session"] = bool(remember and session_token)
    if session_token:
        st.session_state["session_token"] = session_token
        if remember:
            st.query_params["session"] = session_token
        else:
            st.query_params.pop("session", None)


def _restore_persistent_session() -> bool:
    """Restore login from a signed, DB-verified session token across page refreshes."""
    qp_token = st.query_params.get("session")
    if not qp_token:
        return False
    with get_db_session() as db:
        auth = AuthService(db)
        user = auth.validate_session_token(qp_token)
        if user is None:
            st.query_params.pop("session", None)
            return False
        workspaces = auth.get_user_workspaces(user.id)
        _set_user_session(user, session_token=qp_token, remember=True)
        if workspaces:
            st.session_state["business_id"] = workspaces[0].id
            st.session_state["business_name"] = workspaces[0].name
    return True


def _logout() -> None:
    token = st.session_state.get("session_token") or st.query_params.get("session")
    if token:
        with get_db_session() as db:
            AuthService(db).revoke_session_token(token)
    st.query_params.pop("session", None)
    for key in [
        "user_id",
        "user_name",
        "user_email",
        "session_token",
        "remember_session",
        "business_id",
        "business_name",
        "ai_messages",
        "_cfiq_backup_json",
        "_cfiq_backup_name",
        "_inv_doc_extracted",
        "_pay_doc_extracted",
        "_cfiq_hub_extracted",
        "_cfiq_reset_dev_code",
        "_cfiq_reset_email",
        "onboarding_step",
    ]:
        st.session_state.pop(key, None)
    st.rerun()


def _render_auth_screen() -> None:
    inject_styles()
    # Hide sidebar on the public sign-in screen
    st.markdown(
        "<style>section[data-testid='stSidebar'] { display: none; }</style>",
        unsafe_allow_html=True,
    )

    render_flash_messages()
    st.write("")

    spacer_l, hero_col, gap_col, form_col, spacer_r = st.columns([0.35, 1.35, 0.18, 1.15, 0.35])

    with hero_col:
        st.markdown(
            """
            <div class="cfiq-hero-card">
                <div class="cfiq-hero-badge">Financial Command Centre</div>
                <h1 class="cfiq-hero-title">Clarity on every payment in, owed, and ahead.</h1>
                <p class="cfiq-hero-copy">
                    CashFlow IQ brings invoices, receivables, payables, and deterministic
                    30/60/90-day cash projections into one calm workspace — without complex accounting
                    or bank logins.
                </p>
                <div class="cfiq-hero-feature">
                    <div>📊</div>
                    <div>
                        <strong>Live Cash &amp; Obligations</strong>
                        <span>Separate recorded cash from open invoices and upcoming bills.</span>
                    </div>
                </div>
                <div class="cfiq-hero-feature">
                    <div>📈</div>
                    <div>
                        <strong>Transparent 30/60/90-Day Forecasts</strong>
                        <span>Every projected number traces straight back to editable due dates.</span>
                    </div>
                </div>
                <div class="cfiq-hero-feature">
                    <div>📥</div>
                    <div>
                        <strong>CSV Import With Preview</strong>
                        <span>Validate rows and catch duplicates before anything touches your ledger.</span>
                    </div>
                </div>
                <div class="cfiq-hero-feature" style="margin-bottom:0;">
                    <div>🤖</div>
                    <div>
                        <strong>Data-Grounded AI Assistant</strong>
                        <span>Plain-language explanations strictly backed by your real numbers.</span>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with form_col:
        st.markdown(
            """
            <div style="margin-bottom:0.85rem; padding-top:0.25rem;">
                <div style="font-size:1.5rem; font-weight:800; color:#0f172a; letter-spacing:-0.025em;">
                    Welcome to CashFlow IQ
                </div>
                <div style="font-size:0.88rem; color:#64748b; margin-top:0.15rem;">
                    Sign in to your workspace or create a new account to get started.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        tab_login, tab_register, tab_reset = st.tabs(["Sign In", "Create Account", "Forgot Password"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email address")
                password = st.text_input("Password", type="password")
                remember_me = st.checkbox("Keep me signed in across refreshes (7 days)", value=True)
                st.write("")
                submitted = st.form_submit_button("Sign In →", type="primary", use_container_width=True)
                if submitted:
                    try:
                        payload = UserLogin(email=email, password=password)
                        with get_db_session() as db:
                            auth = AuthService(db)
                            user = auth.authenticate_user(payload)
                            token = auth.create_session_token(user.id) if remember_me else None
                            workspaces = auth.get_user_workspaces(user.id)
                            _set_user_session(user, session_token=token, remember=remember_me)
                            if workspaces:
                                st.session_state["business_id"] = workspaces[0].id
                                st.session_state["business_name"] = workspaces[0].name
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with tab_register:
            with st.form("register_form"):
                name = st.text_input("Your full name")
                email = st.text_input("Work email")
                password = st.text_input("Password (min 8 characters)", type="password")
                confirm = st.text_input("Confirm password", type="password")
                st.write("")
                submitted = st.form_submit_button("Create Account →", type="primary", use_container_width=True)
                if submitted:
                    if password.strip() != confirm.strip():
                        st.error("Passwords do not match.")
                    else:
                        try:
                            payload = UserRegister(name=name, email=email, password=password)
                            with get_db_session() as db:
                                auth = AuthService(db)
                                user = auth.register_user(payload)
                                token = auth.create_session_token(user.id)
                                _set_user_session(user, session_token=token, remember=True)
                            flash_message("success", "Account created! Let's set up your business workspace.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

        with tab_reset:
            st.caption("Request a single-use 6-digit reset code, then choose a new password.")
            with st.form("request_reset_form"):
                reset_req_email = st.text_input("Registered email")
                if st.form_submit_button("Send Reset Code", use_container_width=True):
                    try:
                        with get_db_session() as db:
                            res = AuthService(db).request_password_reset(reset_req_email)
                        st.session_state["_cfiq_reset_email"] = reset_req_email.strip().lower()
                        if res.get("dev_code"):
                            st.session_state["_cfiq_reset_dev_code"] = res["dev_code"]
                            st.info(
                                f"**Local dev reset code:** `{res['dev_code']}` (expires in 30 min). "
                                "Configure `RESEND_API_KEY` + `REMINDER_FROM_EMAIL` in `.env` for email delivery."
                            )
                        else:
                            st.session_state.pop("_cfiq_reset_dev_code", None)
                            st.success("If an account exists for that email, a reset code has been sent.")
                    except Exception as exc:
                        st.error(str(exc))

            if st.session_state.get("_cfiq_reset_dev_code"):
                st.caption(f"Active local dev code: `{st.session_state['_cfiq_reset_dev_code']}`")

            with st.form("confirm_reset_form"):
                rc_email = st.text_input(
                    "Email address",
                    value=st.session_state.get("_cfiq_reset_email", ""),
                    key="rc_email_input",
                )
                rc_code = st.text_input("6-digit reset code")
                rc_new = st.text_input("New password (min 8 characters)", type="password")
                rc_confirm = st.text_input("Confirm new password", type="password")
                if st.form_submit_button("Reset Password →", type="primary", use_container_width=True):
                    if rc_new.strip() != rc_confirm.strip():
                        st.error("New passwords do not match.")
                    else:
                        try:
                            payload = PasswordResetConfirm(
                                email=rc_email,
                                reset_code=rc_code,
                                new_password=rc_new,
                            )
                            with get_db_session() as db:
                                AuthService(db).reset_password(payload)
                            st.session_state.pop("_cfiq_reset_dev_code", None)
                            st.session_state.pop("_cfiq_reset_email", None)
                            flash_message("success", "Password reset! You can now sign in with your new password.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

        st.markdown(
            """
            <div class="cfiq-disclaimer" style="margin-top:0.95rem;">
                <strong>Privacy by Design:</strong> Isolated per-workspace financial records.
                No bank login required — works with manual entry and validated CSV imports.
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_workspace_onboarding(user_id: str) -> None:
    inject_styles()
    st.markdown(
        "<style>section[data-testid='stSidebar'] { display: none; }</style>",
        unsafe_allow_html=True,
    )

    left, center, right = st.columns([0.65, 1.7, 0.65])
    with center:
        render_flash_messages()
        st.markdown(
            f"""
            <div style="margin-bottom:1rem;">
                <div class="cfiq-date-pill" style="display:inline-block; margin-bottom:0.55rem;">Step 1 of 2 · Workspace Setup</div>
                <h1 class="cfiq-page-title">Create your business workspace</h1>
                <p class="cfiq-page-subtitle">
                    Welcome, <strong>{escape(str(st.session_state.get('user_name', '')))}</strong>.
                    Set your currency, timezone, and real starting cash balance.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        settings = get_settings()
        with st.form("onboarding_workspace_form"):
            biz_name = st.text_input("Business name *")
            col1, col2 = st.columns(2)
            with col1:
                biz_type = st.selectbox("Business type", BUSINESS_TYPES, index=0)
                currency = st.selectbox(
                    "Base currency",
                    list(SUPPORTED_CURRENCIES.keys()),
                    index=list(SUPPORTED_CURRENCIES.keys()).index(settings.default_currency)
                    if settings.default_currency in SUPPORTED_CURRENCIES
                    else 0,
                )
            with col2:
                tz = st.selectbox(
                    "Timezone",
                    COMMON_TIMEZONES,
                    index=COMMON_TIMEZONES.index(settings.default_timezone)
                    if settings.default_timezone in COMMON_TIMEZONES
                    else 0,
                )
                opening_date = st.date_input(
                    "Opening cash effective date",
                    value=today_in_timezone(settings.default_timezone) - timedelta(days=30),
                )

            col3, col4 = st.columns(2)
            with col3:
                opening_cash = st.number_input(
                    "Opening cash balance",
                    value=0.00,
                    step=5000.0,
                    format="%.2f",
                    help="Enter your real starting cash/bank balance. Transactions on or after the effective date adjust this balance.",
                )
            with col4:
                min_threshold = st.number_input(
                    "Minimum cash alert threshold",
                    value=0.00,
                    step=5000.0,
                    format="%.2f",
                    help="Optional. Set a balance level to get warned when projected cash drops below it.",
                )

            st.caption(
                "Your workspace starts completely empty. Next, add or CSV-import your own "
                "Customers, Suppliers, Invoices, Expenses/Payables, and Payments."
            )
            st.write("")
            submitted = st.form_submit_button("Continue to Upload Documents →", type="primary", use_container_width=True)
            if submitted:
                try:
                    payload = BusinessCreate(
                        name=biz_name,
                        business_type=biz_type,
                        base_currency=currency,
                        timezone=tz,
                        opening_cash_balance=Decimal(str(opening_cash)),
                        opening_cash_date=opening_date,
                        minimum_cash_threshold=Decimal(str(min_threshold)),
                        alert_window_days=14,
                    )
                    with get_db_session() as db:
                        auth = AuthService(db)
                        biz = auth.create_workspace(user_id, payload)
                        st.session_state["business_id"] = biz.id
                        st.session_state["business_name"] = biz.name
                    st.session_state["onboarding_step"] = "upload_docs"
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        st.write("")
        if st.button("← Sign out"):
            _logout()


def _render_onboarding_upload_step(user_id: str, business_id: str) -> None:
    """Step 2 of 2: Bulk upload invoices/bills with AI extraction before entering dashboard."""
    inject_styles()
    st.markdown(
        "<style>section[data-testid='stSidebar'] { display: none; }</style>",
        unsafe_allow_html=True,
    )
    render_flash_messages()

    with get_db_session() as db:
        biz = AuthService(db).get_authorized_business(user_id, business_id)
        ctx = {
            "id": biz.id,
            "name": biz.name,
            "business_type": biz.business_type,
            "base_currency": biz.base_currency,
            "timezone": biz.timezone,
            "opening_cash_balance": Decimal(str(biz.opening_cash_balance)),
            "opening_cash_date": biz.opening_cash_date,
            "minimum_cash_threshold": Decimal(str(biz.minimum_cash_threshold)),
            "alert_window_days": biz.alert_window_days,
            "ai_consent_external": bool(biz.ai_consent_external),
            "as_of": today_in_timezone(biz.timezone),
            "user_name": st.session_state.get("user_name", "Owner"),
            "user_email": st.session_state.get("user_email", ""),
        }

    done = render_document_upload_hub(user_id, business_id, ctx, is_onboarding=True)
    if done:
        st.session_state.pop("onboarding_step", None)
        st.rerun()


def main() -> None:
    ensure_db_ready()

    user_id = st.session_state.get("user_id")
    if not user_id:
        if _restore_persistent_session():
            user_id = st.session_state.get("user_id")
        else:
            _render_auth_screen()
            return

    # Verify user has a workspace loaded
    if not st.session_state.get("business_id"):
        with get_db_session() as db:
            workspaces = AuthService(db).get_user_workspaces(user_id)
            if workspaces:
                st.session_state["business_id"] = workspaces[0].id
                st.session_state["business_name"] = workspaces[0].name
            else:
                _render_workspace_onboarding(user_id)
                return

    # Keep persistent session query param synced across st.navigation page switches
    # (Streamlit clears query params on multipage navigation unless re-attached).
    sess_tok = st.session_state.get("session_token")
    if sess_tok and st.session_state.get("remember_session", False):
        if st.query_params.get("session") != sess_tok:
            st.query_params["session"] = sess_tok

    # Step 2 of 2 right after workspace creation — renders cleanly before sidebar/navigation mounts
    if st.session_state.get("onboarding_step") == "upload_docs":
        _render_onboarding_upload_step(user_id, st.session_state["business_id"])
        return

    inject_styles()

    # Deep-navy sidebar brand header & workspace pill
    with st.sidebar:
        biz_label = escape(str(st.session_state.get("business_name", "Workspace")))
        user_label = escape(str(st.session_state.get("user_name", "")))
        st.markdown(
            f"""
            <div class="cfiq-brand-wrap">
                <span class="cfiq-logo-mark">💹</span>
                <div>
                    <div class="cfiq-brand">CashFlow IQ</div>
                    <div class="cfiq-brand-sub">FINANCIAL COMMAND CENTRE</div>
                </div>
            </div>
            <div class="cfiq-workspace-pill">
                <div class="cfiq-ws-name">{biz_label}</div>
                <div class="cfiq-ws-user">Signed in as {user_label}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    overview_page = st.Page("pages/overview.py", title="Overview", icon="📊", default=True)
    health_page = st.Page("pages/financial_health.py", title="Financial Health", icon="🩺")
    cash_flow_page = st.Page("pages/cash_flow.py", title="Cash Flow & Forecast", icon="📈")
    upload_page = st.Page("pages/upload_center.py", title="Upload Documents", icon="📤")
    invoices_page = st.Page("pages/invoices.py", title="Invoices & Receivables", icon="🧾")
    payables_page = st.Page("pages/payables.py", title="Payables & Expenses", icon="💸")
    customers_page = st.Page("pages/customers.py", title="Customers", icon="👥")
    suppliers_page = st.Page("pages/suppliers.py", title="Suppliers", icon="🏢")
    reports_page = st.Page("pages/reports.py", title="Reports & Exports", icon="📑")
    ai_page = st.Page("pages/ai_assistant.py", title="AI Copilot", icon="🤖")
    settings_page = st.Page("pages/settings.py", title="Settings", icon="⚙️")

    pg = st.navigation(
        {
            "Command Centre": [overview_page, health_page, cash_flow_page],
            "Operations": [upload_page, invoices_page, payables_page, customers_page, suppliers_page],
            "Insights": [reports_page, ai_page],
            "Workspace": [settings_page],
        }
    )

    with st.sidebar:
        st.divider()
        if st.button("Sign Out", use_container_width=True):
            _logout()
        st.caption("CashFlow IQ v1.0 · Operational cash visibility")

    pg.run()


if __name__ == "__main__":
    main()
