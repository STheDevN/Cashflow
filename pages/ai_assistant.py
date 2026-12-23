"""Data-grounded AI Financial Assistant page (PRD Section 8.11)."""

from __future__ import annotations

from html import escape

import streamlit as st

from src.ai.assistant import AIAssistantService
from src.config.settings import get_settings
from src.database.connection import get_db_session
from src.utils.ui_helpers import render_page_header, require_auth

user_id, business_id, ctx = require_auth()
settings = get_settings()

render_page_header(
    "AI Copilot",
    "Ask plain-language questions grounded strictly in your workspace's calculated financial data, health insights, and scenarios.",
)

# Clear mode & privacy disclosure
provider = settings.active_ai_provider
model_name = settings.active_ai_model
provider_label = {"groq": "Groq", "gemini": "Gemini"}.get(provider or "", "External AI")

if provider and ctx["ai_consent_external"]:
    st.info(
        f"**Mode:** {provider_label} AI (`{model_name}`) grounded in backend calculations. "
        "External AI processing is enabled in Settings. The assistant cannot modify your records."
    )
elif provider and not ctx["ai_consent_external"]:
    st.info(
        f"**Mode:** Local grounded assistant (privacy-safe). {provider_label} API is configured on the server, "
        "but workspace consent is currently off. You can enable it under **Settings → Privacy & Data**."
    )
else:
    st.info(
        "**Mode:** Local grounded assistant (zero external data sharing). "
        "All answers are generated deterministically from your workspace's backend calculations. "
        "Optionally configure `GROQ_API_KEY` (or `GEMINI_API_KEY`) and enable consent in Settings for LLM phrasing."
    )

st.markdown(
    '<div class="cfiq-disclaimer">'
    'CashFlow IQ AI explains recorded facts and forecast estimates — it does not invent amounts, '
    'provide tax/legal/lending/investment advice, or modify your database.'
    '</div>',
    unsafe_allow_html=True,
)

# Quick example questions from PRD Section 8.11
EXAMPLE_QUESTIONS = [
    "How much do customers currently owe me?",
    "Which invoices are overdue?",
    "What payments are due this week?",
    "Why is my projected cash balance decreasing?",
    "Which customers account for the largest outstanding balances?",
    "Summarize this month's cash flow.",
    "What should I review before the end of the month?",
]

st.caption("Suggested questions:")
cols = st.columns(3)
queued_prompt = None
for i, q in enumerate(EXAMPLE_QUESTIONS):
    with cols[i % 3]:
        if st.button(q, key=f"ai_chip_{i}", use_container_width=True):
            queued_prompt = q

if "ai_messages" not in st.session_state:
    st.session_state["ai_messages"] = []

for idx, msg in enumerate(st.session_state["ai_messages"]):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            if msg.get("suggestions"):
                st.caption("Advisory suggestions (for your review): " + " · ".join(msg["suggestions"]))
            if msg.get("references"):
                ref_cols = st.columns(min(len(msg["references"]), 3))
                for ridx, ref in enumerate(msg["references"][:3]):
                    with ref_cols[ridx]:
                        target = f"pages/{ref['page']}.py"
                        if st.button(f"↗ {ref['label']}", key=f"ai_ref_{idx}_{ridx}", use_container_width=True):
                            st.switch_page(target)
            st.markdown(
                f'<div class="cfiq-chat-meta"><strong>Period:</strong> {escape(str(msg.get("period", "")))} · '
                f'<strong>Engine:</strong> {escape(str(msg.get("mode", "local_grounded")))}</div>',
                unsafe_allow_html=True,
            )

user_input = st.chat_input("Ask about your cash balance, overdue invoices, upcoming bills, or forecast...")
prompt = queued_prompt or user_input

if prompt:
    st.session_state["ai_messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Retrieving authorized workspace calculations..."):
            try:
                with get_db_session() as db:
                    resp = AIAssistantService(db).ask(user_id, business_id, prompt)
                st.markdown(resp.answer)
                if resp.suggestions:
                    st.caption("Advisory suggestions (for your review): " + " · ".join(resp.suggestions))
                st.markdown(
                    f'<div class="cfiq-chat-meta"><strong>Period:</strong> {escape(resp.reporting_period)} · '
                    f'<strong>Data basis:</strong> {escape(resp.data_basis)}</div>',
                    unsafe_allow_html=True,
                )
                st.session_state["ai_messages"].append(
                    {
                        "role": "assistant",
                        "content": resp.answer,
                        "period": resp.reporting_period,
                        "basis": resp.data_basis,
                        "mode": resp.mode,
                        "references": resp.references,
                        "suggestions": resp.suggestions,
                    }
                )
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

if st.session_state["ai_messages"]:
    if st.button("Clear conversation"):
        st.session_state["ai_messages"] = []
        st.rerun()
