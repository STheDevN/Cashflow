"""Shared Streamlit UI styling, layout components, Plotly theme, and auth helpers."""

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
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    }

    /* App canvas */
    .stApp {
        background-color: #f4f6fa;
    }
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1320px;
    }

    /* Hide Streamlit chrome clutter while keeping sidebar toggle */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header[data-testid="stHeader"] {
        background: rgba(244, 246, 250, 0.85);
        backdrop-filter: blur(8px);
    }

    /* Deep slate-navy SaaS sidebar */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f172a 0%, #131c31 100%);
        border-right: 1px solid rgba(148, 163, 184, 0.14);
    }
    section[data-testid="stSidebar"] * {
        color: #e2e8f0;
    }
    section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {
        color: #64748b !important;
        font-size: 0.7rem !important;
        font-weight: 700 !important;
        letter-spacing: 0.08em !important;
        text-transform: uppercase !important;
        margin-top: 0.9rem !important;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] {
        border-radius: 8px;
        margin: 0.12rem 0.25rem;
        padding: 0.42rem 0.65rem;
        transition: background 0.15s ease, color 0.15s ease;
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {
        background: rgba(59, 130, 246, 0.16);
    }
    section[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] {
        background: rgba(37, 99, 235, 0.28);
        border-left: 3px solid #60a5fa;
        font-weight: 600;
    }
    section[data-testid="stSidebar"] hr {
        border-color: rgba(148, 163, 184, 0.16);
    }
    section[data-testid="stSidebar"] button {
        background: rgba(255, 255, 255, 0.06) !important;
        border: 1px solid rgba(148, 163, 184, 0.22) !important;
        color: #f1f5f9 !important;
        border-radius: 8px !important;
        font-weight: 500 !important;
    }
    section[data-testid="stSidebar"] button:hover {
        background: rgba(239, 68, 68, 0.18) !important;
        border-color: rgba(248, 113, 113, 0.45) !important;
    }
    section[data-testid="stSidebar"] .stCaption,
    section[data-testid="stSidebar"] small {
        color: #94a3b8 !important;
    }

    /* Brand & workspace card in sidebar */
    .cfiq-brand-wrap {
        display: flex;
        align-items: center;
        gap: 0.6rem;
        padding: 0.25rem 0.2rem 0.85rem 0.2rem;
    }
    .cfiq-logo-mark {
        width: 34px;
        height: 34px;
        border-radius: 10px;
        background: linear-gradient(135deg, #2563eb 0%, #10b981 100%);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 1.05rem;
        box-shadow: 0 4px 12px rgba(37, 99, 235, 0.35);
    }
    .cfiq-brand {
        font-size: 1.15rem;
        font-weight: 800;
        color: #f8fafc !important;
        letter-spacing: -0.02em;
        line-height: 1.1;
    }
    .cfiq-brand-sub {
        font-size: 0.68rem;
        color: #94a3b8 !important;
        letter-spacing: 0.03em;
    }
    .cfiq-workspace-pill {
        background: rgba(255, 255, 255, 0.06);
        border: 1px solid rgba(148, 163, 184, 0.18);
        border-radius: 10px;
        padding: 0.6rem 0.75rem;
        margin-bottom: 0.6rem;
    }
    .cfiq-ws-name {
        font-size: 0.86rem;
        font-weight: 700;
        color: #f8fafc !important;
        line-height: 1.25;
    }
    .cfiq-ws-user {
        font-size: 0.74rem;
        color: #94a3b8 !important;
        margin-top: 0.18rem;
    }

    /* Page header */
    .cfiq-page-header {
        display: flex;
        justify-content: space-between;
        align-items: flex-end;
        padding-bottom: 0.85rem;
        margin-bottom: 1.2rem;
        border-bottom: 1px solid #e2e8f0;
    }
    .cfiq-page-title {
        font-size: 1.7rem;
        font-weight: 800;
        color: #0f172a;
        margin: 0;
        letter-spacing: -0.025em;
        line-height: 1.2;
    }
    .cfiq-page-subtitle {
        font-size: 0.9rem;
        color: #64748b;
        margin: 0.22rem 0 0 0;
    }
    .cfiq-date-pill {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 999px;
        padding: 0.28rem 0.75rem;
        font-size: 0.78rem;
        font-weight: 600;
        color: #334155;
        white-space: nowrap;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }

    /* KPI cards */
    .cfiq-kpi-card {
        background: #ffffff;
        border: 1px solid #e5e9f0;
        border-radius: 14px;
        padding: 1.05rem 1.2rem 1rem 1.2rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04), 0 1px 2px rgba(15, 23, 42, 0.02);
        transition: transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease;
        height: 100%;
    }
    .cfiq-kpi-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 20px rgba(15, 23, 42, 0.07);
        border-color: #cbd5e1;
    }
    .cfiq-kpi-card.accent-green { border-top: 3px solid #059669; }
    .cfiq-kpi-card.accent-blue  { border-top: 3px solid #2563eb; }
    .cfiq-kpi-card.accent-amber { border-top: 3px solid #d97706; }
    .cfiq-kpi-card.accent-red   { border-top: 3px solid #dc2626; }
    .cfiq-kpi-card.accent-slate { border-top: 3px solid #334155; }
    .cfiq-kpi-top {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 0.45rem;
    }
    .cfiq-kpi-label {
        font-size: 0.74rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #64748b;
    }
    .cfiq-kpi-icon {
        width: 28px;
        height: 28px;
        border-radius: 8px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font-size: 0.88rem;
    }
    .cfiq-kpi-icon.green { background: #ecfdf5; color: #059669; }
    .cfiq-kpi-icon.blue  { background: #eff6ff; color: #2563eb; }
    .cfiq-kpi-icon.amber { background: #fffbeb; color: #d97706; }
    .cfiq-kpi-icon.red   { background: #fef2f2; color: #dc2626; }
    .cfiq-kpi-icon.slate { background: #f1f5f9; color: #334155; }
    .cfiq-kpi-value {
        font-size: 1.56rem;
        font-weight: 800;
        color: #0f172a;
        letter-spacing: -0.025em;
        line-height: 1.18;
        font-variant-numeric: tabular-nums;
    }
    .cfiq-kpi-meta {
        font-size: 0.78rem;
        color: #64748b;
        margin-top: 0.4rem;
        line-height: 1.3;
    }

    /* Section card wrapper */
    .cfiq-panel {
        background: #ffffff;
        border: 1px solid #e5e9f0;
        border-radius: 14px;
        padding: 1.15rem 1.25rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        margin-bottom: 1rem;
    }
    .cfiq-panel-title {
        font-size: 0.98rem;
        font-weight: 700;
        color: #0f172a;
        margin: 0 0 0.25rem 0;
        letter-spacing: -0.01em;
    }
    .cfiq-panel-sub {
        font-size: 0.78rem;
        color: #64748b;
        margin: 0 0 0.75rem 0;
    }

    /* Accessible status badges (icon + text + color) */
    .cfiq-badge {
        display: inline-block;
        padding: 0.2rem 0.6rem;
        border-radius: 999px;
        font-size: 0.73rem;
        font-weight: 600;
        line-height: 1.3;
        white-space: nowrap;
        border: 1px solid transparent;
    }
    .cfiq-badge-paid      { background: #ecfdf5; color: #065f46; border-color: #a7f3d0; }
    .cfiq-badge-unpaid    { background: #eff6ff; color: #1e40af; border-color: #bfdbfe; }
    .cfiq-badge-partial   { background: #fffbeb; color: #92400e; border-color: #fde68a; }
    .cfiq-badge-overdue   { background: #fef2f2; color: #991b1b; border-color: #fecaca; }
    .cfiq-badge-draft     { background: #f1f5f9; color: #475569; border-color: #cbd5e1; }
    .cfiq-badge-cancelled { background: #e2e8f0; color: #334155; text-decoration: line-through; }

    /* Empty state */
    .cfiq-empty {
        background: #ffffff;
        border: 1.5px dashed #cbd5e1;
        border-radius: 14px;
        padding: 2rem 1.5rem;
        text-align: center;
        color: #475569;
        margin: 0.5rem 0 0.75rem 0;
    }
    .cfiq-empty-icon {
        font-size: 1.6rem;
        margin-bottom: 0.45rem;
    }
    .cfiq-empty h4 {
        margin: 0 0 0.3rem 0;
        color: #0f172a;
        font-size: 1.02rem;
        font-weight: 700;
    }
    .cfiq-empty p {
        margin: 0;
        font-size: 0.86rem;
        color: #64748b;
    }

    /* Onboarding hero & checklist cards */
    .cfiq-hero-card {
        background: linear-gradient(145deg, #0f172a 0%, #1e3a8a 100%);
        color: #f8fafc;
        border-radius: 18px;
        padding: 2.2rem 2rem;
        box-shadow: 0 18px 40px rgba(15, 23, 42, 0.16);
        height: 100%;
    }
    .cfiq-hero-badge {
        display: inline-block;
        background: rgba(59, 130, 246, 0.25);
        border: 1px solid rgba(147, 197, 253, 0.35);
        color: #bfdbfe;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        padding: 0.25rem 0.65rem;
        border-radius: 999px;
        margin-bottom: 1rem;
    }
    .cfiq-hero-title {
        font-size: 2rem;
        font-weight: 800;
        line-height: 1.15;
        letter-spacing: -0.03em;
        margin: 0 0 0.75rem 0;
        color: #ffffff;
    }
    .cfiq-hero-copy {
        font-size: 0.96rem;
        color: #cbd5e1;
        line-height: 1.55;
        margin-bottom: 1.5rem;
    }
    .cfiq-hero-feature {
        display: flex;
        gap: 0.7rem;
        align-items: flex-start;
        margin-bottom: 0.85rem;
        font-size: 0.88rem;
        color: #e2e8f0;
    }
    .cfiq-hero-feature strong {
        display: block;
        color: #ffffff;
        font-weight: 600;
    }
    .cfiq-hero-feature span {
        color: #cbd5e1;
        font-size: 0.8rem;
    }
    .cfiq-step-card {
        background: #ffffff;
        border: 1px solid #e5e9f0;
        border-radius: 12px;
        padding: 0.95rem 1.05rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
        height: 100%;
    }
    .cfiq-step-num {
        display: inline-flex;
        width: 24px;
        height: 24px;
        border-radius: 999px;
        background: #eff6ff;
        color: #1d4ed8;
        font-weight: 800;
        font-size: 0.75rem;
        align-items: center;
        justify-content: center;
        margin-bottom: 0.45rem;
    }
    .cfiq-step-title {
        font-size: 0.9rem;
        font-weight: 700;
        color: #0f172a;
        margin-bottom: 0.2rem;
    }
    .cfiq-step-desc {
        font-size: 0.79rem;
        color: #64748b;
        line-height: 1.4;
    }

    /* Callout disclaimer & chat metadata */
    .cfiq-disclaimer {
        background: #eff6ff;
        border-left: 3px solid #2563eb;
        padding: 0.68rem 0.95rem;
        border-radius: 0 10px 10px 0;
        font-size: 0.82rem;
        color: #1e3a8a;
        margin: 0.4rem 0 1rem 0;
    }
    .cfiq-chat-meta {
        font-size: 0.76rem;
        color: #64748b;
        margin-top: 0.45rem;
        padding-top: 0.35rem;
        border-top: 1px solid #f1f5f9;
    }

    /* Polished tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 0.35rem;
        background: #ffffff;
        padding: 0.32rem;
        border-radius: 11px;
        border: 1px solid #e5e9f0;
        margin-bottom: 0.85rem;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px;
        padding: 0.42rem 0.85rem;
        font-weight: 600;
        font-size: 0.86rem;
        color: #475569;
    }
    .stTabs [aria-selected="true"] {
        background: #eff6ff !important;
        color: #1d4ed8 !important;
    }
    .stTabs [data-baseweb="tab-highlight"] {
        display: none;
    }

    /* Forms & primary buttons */
    [data-testid="stForm"] {
        background: #ffffff;
        border: 1px solid #e5e9f0;
        border-radius: 14px;
        padding: 1.25rem 1.35rem;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .stButton > button[kind="primary"],
    [data-testid="stFormSubmitButton"] > button[kind="primary"] {
        border-radius: 9px;
        font-weight: 600;
        box-shadow: 0 2px 6px rgba(37, 99, 235, 0.22);
    }
    .stButton > button[kind="secondary"] {
        border-radius: 9px;
        font-weight: 500;
        border-color: #cbd5e1;
        background: #ffffff;
    }
    [data-testid="stDataFrame"] {
        border: 1px solid #e5e9f0;
        border-radius: 12px;
        overflow: hidden;
        background: #ffffff;
    }
    [data-testid="stExpander"] {
        background: #ffffff;
        border: 1px solid #e5e9f0;
        border-radius: 12px;
    }
</style>
"""


def inject_styles() -> None:
    """Apply consistent CashFlow IQ fintech styles (deduplicated per render cycle)."""
    st.markdown(_CSS, unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str = "", right_meta: str = "") -> None:
    """Render a consistent header block across all pages."""
    right_html = f'<div class="cfiq-date-pill">{escape(right_meta)}</div>' if right_meta else ""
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


def render_kpi_card(
    label: str,
    value: str,
    meta: str = "",
    accent: str = "slate",
    icon: str = "",
) -> None:
    """Render a styled fintech KPI metric card with tabular numerals."""
    default_icons = {
        "green": "↗",
        "blue": "◆",
        "amber": "◷",
        "red": "⚠",
        "slate": "◉",
    }
    glyph = icon or default_icons.get(accent, "◉")
    st.markdown(
        f"""
        <div class="cfiq-kpi-card accent-{escape(accent)}">
            <div class="cfiq-kpi-top">
                <div class="cfiq-kpi-label">{escape(label)}</div>
                <span class="cfiq-kpi-icon {escape(accent)}">{escape(glyph)}</span>
            </div>
            <div class="cfiq-kpi-value">{escape(value)}</div>
            <div class="cfiq-kpi-meta">{escape(meta)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, message: str, icon: str = "📭") -> None:
    """Render an accessible empty state card."""
    st.markdown(
        f"""
        <div class="cfiq-empty">
            <div class="cfiq-empty-icon">{escape(icon)}</div>
            <h4>{escape(title)}</h4>
            <p>{escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_plotly_fig(fig, *, height: int = 310, legend_top: bool = True):
    """Apply unified CashFlow IQ visual styling to any Plotly figure."""
    layout_kwargs: dict = {
        "height": height,
        "margin": dict(l=12, r=12, t=28 if legend_top else 16, b=12),
        "font": dict(family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", color="#334155", size=12),
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "hovermode": "x unified",
        "hoverlabel": dict(bgcolor="#0f172a", font_color="#f8fafc", bordercolor="#0f172a"),
        "xaxis": dict(showgrid=False, linecolor="#e2e8f0", tickfont=dict(color="#64748b")),
        "yaxis": dict(gridcolor="#e2e8f0", griddash="dot", zerolinecolor="#cbd5e1", tickfont=dict(color="#64748b")),
    }
    if legend_top:
        layout_kwargs["legend"] = dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            bgcolor="rgba(0,0,0,0)",
            font=dict(size=12, color="#334155"),
        )
    fig.update_layout(**layout_kwargs)
    return fig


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


@st.cache_resource(show_spinner=False)
def _init_db_once() -> bool:
    init_db()
    return True


def ensure_db_ready() -> None:
    """Initialize database schema once per server process (avoids per-visitor startup delay)."""
    _init_db_once()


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

    # Re-attach persistent session token after Streamlit multipage navigation clears query params.
    sess_tok = st.session_state.get("session_token")
    if sess_tok and st.session_state.get("remember_session", False):
        if st.query_params.get("session") != sess_tok:
            st.query_params["session"] = sess_tok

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


def render_attachments_panel(
    user_id: str,
    business_id: str,
    *,
    entity_type: str,
    entity_id: str,
) -> None:
    """Reusable uploader, inline image preview, download, and delete panel for PDF/image attachments."""
    from src.services.attachment_service import AttachmentService

    st.markdown("**Attached Documents (PDF / Images)**")
    with get_db_session() as db:
        att_svc = AttachmentService(db)
        items = att_svc.list_attachments(
            user_id,
            business_id,
            entity_type=entity_type,
            entity_id=entity_id,
        )
        loaded = []
        for att in items:
            try:
                _obj, raw = att_svc.get_attachment_bytes(user_id, business_id, att.id)
                loaded.append((att, raw))
            except FileNotFoundError:
                loaded.append((att, None))

    if loaded:
        for att, raw in loaded:
            kb = max(1, round(att.file_size / 1024))
            ac1, ac2, ac3 = st.columns([3.2, 1.3, 1.0])
            with ac1:
                st.write(f"📎 **{att.file_name}** ({kb} KB)")
            with ac2:
                if raw is not None:
                    st.download_button(
                        "Download",
                        data=raw,
                        file_name=att.file_name,
                        mime=att.mime_type,
                        key=f"dl_att_{att.id}",
                        use_container_width=True,
                    )
                else:
                    st.caption("File missing")
            with ac3:
                if st.button("Delete", key=f"del_att_{att.id}", use_container_width=True):
                    with get_db_session() as db:
                        AttachmentService(db).delete_attachment(user_id, business_id, att.id)
                    flash_message("info", f"Removed attachment '{att.file_name}'.")
                    st.rerun()
            if raw is not None and att.mime_type.startswith("image/"):
                with st.expander(f"Preview {att.file_name}"):
                    st.image(raw, use_container_width=True)
    else:
        st.caption("No documents attached yet.")

    uploaded = st.file_uploader(
        "Attach a PDF or image",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
        key=f"att_up_{entity_type}_{entity_id}",
    )
    if uploaded is not None:
        if st.button("Save Attachment", key=f"att_save_{entity_type}_{entity_id}"):
            try:
                with get_db_session() as db:
                    AttachmentService(db).save_attachment(
                        user_id,
                        business_id,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        file_name=uploaded.name,
                        file_bytes=uploaded.getvalue(),
                    )
                flash_message("success", f"Attached '{uploaded.name}'.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

