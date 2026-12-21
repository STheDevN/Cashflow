"""Shared Streamlit UI styling, layout components, and auth helpers."""

from __future__ import annotations

from decimal import Decimal
from html import escape

import streamlit as st

from src.database.connection import get_db_session, init_db
from src.services.auth_service import AuthService
from src.utils.dates import format_date, today_in_timezone
from src.utils.money import format_currency

_CSS = """
<style>
    /* Clean SaaS fintech theme tweaks */
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1280px;
    }
    .cfiq-page-header {
        display: flex;
        justify-content: space-between;
        align-items: flex-end;
        padding-bottom: 0.75rem;
        margin-bottom: 1.25rem;
        border-bottom: 1px solid #e2e8f0;
    }
    .cfiq-page-title {
        font-size: 1.65rem;
        font-weight: 700;
        color: #0f172a;
        margin: 0;
        letter-spacing: -0.02em;
    }
    .cfiq-page-subtitle {
        font-size: 0.9rem;
        color: #64748b;
        margin: 0.15rem 0 0 0;
    }
    .cfiq-kpi-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 1rem 1.15rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        height: 100%;
    }
    .cfiq-kpi-card.accent-green { border-top: 3px solid #059669; }
    .cfiq-kpi-card.accent-blue  { border-top: 3px solid #2563eb; }
    .cfiq-kpi-card.accent-amber { border-top: 3px solid #d97706; }
    .cfiq-kpi-card.accent-red   { border-top: 3px solid #dc2626; }
    .cfiq-kpi-card.accent-slate { border-top: 3px solid #334155; }
    .cfiq-kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #64748b;
        margin-bottom: 0.35rem;
    }
    .cfiq-kpi-value {
        font-size: 1.48rem;
        font-weight: 700;
        color: #0f172a;
        letter-spacing: -0.02em;
        line-height: 1.2;
    }
    .cfiq-kpi-meta {
        font-size: 0.78rem;
        color: #64748b;
        margin-top: 0.35rem;
    }
    .cfiq-badge {
        display: inline-block;
        padding: 0.18rem 0.55rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        line-height: 1.3;
        white-space: nowrap;
    }
    .cfiq-badge-paid      { background: #dcfce7; color: #166534; }
    .cfiq-badge-unpaid    { background: #dbeafe; color: #1e40af; }
    .cfiq-badge-partial   { background: #fef3c7; color: #92400e; }
    .cfiq-badge-overdue   { background: #fee2e2; color: #991b1b; }
    .cfiq-badge-draft     { background: #f1f5f9; color: #475569; }
    .cfiq-badge-cancelled { background: #e2e8f0; color: #334155; text-decoration: line-through; }
    .cfiq-empty {
        background: #f8fafc;
        border: 1px dashed #cbd5e1;
        border-radius: 12px;
        padding: 2rem 1.5rem;
        text-align: center;
        color: #475569;
        margin: 0.75rem 0;
    }
    .cfiq-empty h4 { margin: 0 0 0.35rem 0; color: #0f172a; font-size: 1.05rem; }
    .cfiq-empty p  { margin: 0; font-size: 0.88rem; color: #64748b; }
    .cfiq-brand {
        font-size: 1.15rem;
        font-weight: 800;
        color: #0f172a;
        letter-spacing: -0.02em;
    }
    .cfiq-workspace-pill {
        background: #eff6ff;
        border: 1px solid #bfdbfe;
        border-radius: 8px;
        padding: 0.45rem 0.65rem;
        font-size: 0.8rem;
        color: #1e3a8a;
        margin-bottom: 0.75rem;
    }
    .cfiq-disclaimer {
        background: #f8fafc;
        border-left: 3px solid #2563eb;
        padding: 0.65rem 0.9rem;
        border-radius: 0 8px 8px 0;
        font-size: 0.82rem;
        color: #334155;
        margin: 0.5rem 0 1rem 0;
    }
    .cfiq-chat-meta {
        font-size: 0.76rem;
        color: #64748b;
        margin-top: 0.4rem;
    }
</style>
"""


def inject_styles() -> None:
    """Apply consistent CashFlow IQ styles."""
    st.markdown(_CSS, unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str = "", right_meta: str = "") -> None:
    """Render a consistent header block across all pages."""
    right_html = f'<div style="font-size:0.82rem;color:#64748b;text-align:right;">{escape(right_meta)}</div>' if right_meta else ""
    st.markdown(
        f"""
        <div class="cfiq-page-header">
            <div>
                <h1 class="cfiq-page-title">{escape(title)}</h1>
                <p class="cfiq-page-subtitle">{escape(subtitle)}</p>
            </div>
            {right_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, meta: str = "", accent: str = "slate") -> None:
    """Render a styled KPI metric card."""
    st.markdown(
        f"""
        <div class="cfiq-kpi-card accent-{escape(accent)}">
            <div class="cfiq-kpi-label">{escape(label)}</div>
            <div class="cfiq-kpi-value">{escape(value)}</div>
            <div class="cfiq-kpi-meta">{escape(meta)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, message: str) -> None:
    """Render an accessible empty state card."""
    st.markdown(
        f"""
        <div class="cfiq-empty">
            <h4>{escape(title)}</h4>
            <p>{escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge_html(status_label: str) -> str:
    """Return an HTML badge using both text and color (accessible)."""
    low = (status_label or "").lower()
    if "cancelled" in low or "void" in low:
        cls, icon = "cfiq-badge-cancelled", "⊘"
    elif "overdue" in low:
        cls, icon = "cfiq-badge-overdue", "⚠"
    elif "paid" in low and "partially" not in low and "unpaid" not in low:
        cls, icon = "cfiq-badge-paid", "✓"
    elif "partially" in low:
        cls, icon = "cfiq-badge-partial", "◐"
    elif "draft" in low:
        cls, icon = "cfiq-badge-draft", "✎"
    else:
        cls, icon = "cfiq-badge-unpaid", "○"
    return f'<span class="cfiq-badge {cls}">{icon} {escape(status_label)}</span>'


def ensure_db_ready() -> None:
    """Initialize database schema once per session."""
    if not st.session_state.get("_cfiq_db_initialized"):
        init_db()
        st.session_state["_cfiq_db_initialized"] = True


def flash_message(kind: str, text: str) -> None:
    """Queue a feedback message that survives st.rerun()."""
    msgs = list(st.session_state.get("_cfiq_flash", []))
    msgs.append((kind, text))
    st.session_state["_cfiq_flash"] = msgs


def render_flash_messages() -> None:
    """Display and clear any queued flash messages."""
    msgs = st.session_state.pop("_cfiq_flash", [])
    for kind, text in msgs:
        if kind == "success":
            st.success(text)
        elif kind == "warning":
            st.warning(text)
        elif kind == "error":
            st.error(text)
        else:
            st.info(text)


def unique_option_labels(items: list, label_fn, id_fn=lambda x: x.id) -> dict[str, object]:
    """Build a label->item mapping that never drops duplicate names."""
    counts: dict[str, int] = {}
    for item in items:
        base = label_fn(item)
        counts[base] = counts.get(base, 0) + 1

    mapping: dict[str, object] = {}
    for item in items:
        base = label_fn(item)
        if counts[base] > 1:
            short_id = str(id_fn(item))[:6]
            label = f"{base} [#{short_id}]"
        else:
            label = base
        mapping[label] = item
    return mapping


def require_auth() -> tuple[str, str, dict]:
    """Ensure a user is logged in and has an active business workspace.

    Returns (user_id, business_id, business_context_dict).
    Calls st.stop() if not authenticated.
    """
    ensure_db_ready()
    inject_styles()

    user_id = st.session_state.get("user_id")
    business_id = st.session_state.get("business_id")
    if not user_id or not business_id:
        st.warning("Please sign in from the main entry page to access this workspace.")
        st.stop()

    with get_db_session() as db:
        auth = AuthService(db)
        try:
            biz = auth.get_authorized_business(user_id=user_id, business_id=business_id)
        except PermissionError:
            for key in ["business_id", "business_name", "ai_messages"]:
                st.session_state.pop(key, None)
            st.error("Your session no longer has access to this workspace. Please sign in again.")
            if st.button("Return to Sign In"):
                for key in ["user_id", "user_name", "user_email"]:
                    st.session_state.pop(key, None)
                st.rerun()
            st.stop()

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
    render_flash_messages()
    return user_id, business_id, ctx


def fmt_money(amount: Decimal | int | float | str | None, ctx: dict) -> str:
    return format_currency(amount, ctx["base_currency"])


def fmt_dt(val) -> str:
    return format_date(val)
