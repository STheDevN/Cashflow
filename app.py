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
from src.schemas.auth import UserLogin, UserRegister
from src.schemas.business import BusinessCreate
from src.services.auth_service import AuthService
from src.utils.dates import today_in_timezone
from src.utils.ui_helpers import ensure_db_ready, flash_message, inject_styles, render_flash_messages

st.set_page_config(
    page_title="CashFlow IQ — Financial Command Centre",
    page_icon="💹",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _set_user_session(user) -> None:
    st.session_state["user_id"] = user.id
    st.session_state["user_name"] = user.name
    st.session_state["user_email"] = user.email


def _logout() -> None:
    for key in ["user_id", "user_name", "user_email", "business_id", "business_name", "ai_messages"]:
        st.session_state.pop(key, None)
    st.rerun()


def _render_auth_screen() -> None:
    inject_styles()
    left, center, right = st.columns([1, 1.35, 1])
    with center:
        render_flash_messages()
        st.markdown(
            """
            <div style="text-align:center; padding: 1.5rem 0 1rem 0;">
                <div style="font-size:2.1rem; font-weight:800; color:#0f172a; letter-spacing:-0.03em;">
                    💹 CashFlow IQ
                </div>
                <p style="color:#475569; font-size:0.98rem; margin-top:0.35rem;">
                    Know what you have, what you are owed, what you need to pay,<br>
                    and what your cash position may look like next.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email address", placeholder="owner@yourbusiness.com")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)
                if submitted:
                    try:
                        payload = UserLogin(email=email, password=password)
                        with get_db_session() as db:
                            auth = AuthService(db)
                            user = auth.authenticate_user(payload)
                            workspaces = auth.get_user_workspaces(user.id)
                            _set_user_session(user)
                            if workspaces:
                                st.session_state["business_id"] = workspaces[0].id
                                st.session_state["business_name"] = workspaces[0].name
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with tab_register:
            with st.form("register_form"):
                name = st.text_input("Your full name", placeholder="e.g., Priya Nair")
                email = st.text_input("Work email", placeholder="priya@studio.com")
                password = st.text_input("Password (min 8 characters)", type="password")
                confirm = st.text_input("Confirm password", type="password")
                submitted = st.form_submit_button("Create Account", type="primary", use_container_width=True)
                if submitted:
                    if password != confirm:
                        st.error("Passwords do not match.")
                    else:
                        try:
                            payload = UserRegister(name=name, email=email, password=password)
                            with get_db_session() as db:
                                auth = AuthService(db)
                                user = auth.register_user(payload)
                                _set_user_session(user)
                            flash_message("success", "Account created! Let's set up your business workspace.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

        st.markdown(
            """
            <div class="cfiq-disclaimer" style="margin-top:1.2rem;">
                <strong>Privacy & Local Mode:</strong> Operational cash-flow workspace only —
                no bank login required. Works out of the box with local SQLite or PostgreSQL on Neon.
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_workspace_onboarding(user_id: str) -> None:
    inject_styles()
    left, center, right = st.columns([0.8, 1.6, 0.8])
    with center:
        render_flash_messages()
        st.markdown("## Create your business workspace")
        st.caption(
            f"Welcome, **{st.session_state.get('user_name', '')}**. "
            "Configure your business profile and starting cash balance to unlock your command centre."
        )

        settings = get_settings()
        with st.form("onboarding_workspace_form"):
            biz_name = st.text_input("Business name *", placeholder="e.g., Studio Meridian Pvt Ltd")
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
                "Your workspace starts completely empty. After setup, add or CSV-import your own "
                "Customers, Suppliers, Invoices, and Expenses/Payables."
            )
            submitted = st.form_submit_button("Create Workspace", type="primary", use_container_width=True)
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
                    flash_message(
                        "success",
                        "Workspace created! Start by uploading or adding your Customers, Suppliers, Invoices, and Expenses.",
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

        if st.button("Sign out"):
            _logout()


def main() -> None:
    ensure_db_ready()

    user_id = st.session_state.get("user_id")
    if not user_id:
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

    inject_styles()

    # Sidebar branding, workspace context, and logout
    with st.sidebar:
        st.markdown('<div class="cfiq-brand">💹 CashFlow IQ</div>', unsafe_allow_html=True)
        biz_label = escape(str(st.session_state.get("business_name", "Workspace")))
        user_label = escape(str(st.session_state.get("user_name", "")))
        st.markdown(
            f'<div class="cfiq-workspace-pill"><strong>{biz_label}</strong>'
            f'<br><span style="color:#475569;">{user_label}</span></div>',
            unsafe_allow_html=True,
        )

    overview_page = st.Page("pages/overview.py", title="Overview", icon="📊", default=True)
    invoices_page = st.Page("pages/invoices.py", title="Invoices & Receivables", icon="🧾")
    payables_page = st.Page("pages/payables.py", title="Payables & Expenses", icon="💸")
    cash_flow_page = st.Page("pages/cash_flow.py", title="Cash Flow & Forecast", icon="📈")
    customers_page = st.Page("pages/customers.py", title="Customers", icon="👥")
    suppliers_page = st.Page("pages/suppliers.py", title="Suppliers", icon="🏢")
    reports_page = st.Page("pages/reports.py", title="Reports & Exports", icon="📑")
    ai_page = st.Page("pages/ai_assistant.py", title="AI Assistant", icon="🤖")
    settings_page = st.Page("pages/settings.py", title="Settings", icon="⚙️")

    pg = st.navigation(
        {
            "Command Centre": [overview_page, cash_flow_page],
            "Operations": [invoices_page, payables_page, customers_page, suppliers_page],
            "Insights": [reports_page, ai_page],
            "Workspace": [settings_page],
        }
    )

    with st.sidebar:
        st.divider()
        if st.button("Sign Out", use_container_width=True):
            _logout()
        st.caption("CashFlow IQ v1.0 · Operational visibility tool (not statutory accounting).")

    pg.run()


if __name__ == "__main__":
    main()
