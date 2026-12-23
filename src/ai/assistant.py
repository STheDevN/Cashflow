"""Provider-abstracted AI Assistant service (Groq / Gemini) with deterministic grounded fallback."""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from typing import Any

import requests
from sqlalchemy.orm import Session

from src.ai.data_context import build_workspace_context
from src.ai.prompts import SYSTEM_PROMPT, build_user_prompt
from src.config.settings import get_settings
from src.schemas.ai import AIResponse
from src.utils.money import ZERO

logger = logging.getLogger(__name__)

GROQ_CHAT_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"


class AIAssistantService:
    """Answers workspace questions using computed metrics and optional Groq/Gemini LLM."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def ask(self, user_id: str, business_id: str, question: str) -> AIResponse:
        cleaned = (question or "").strip()
        if not cleaned:
            raise ValueError("Please enter a question.")

        context = build_workspace_context(self.db, user_id, business_id)
        provider = self.settings.active_ai_provider

        # Use external LLM only if configured AND the workspace owner explicitly consented.
        if provider and context.get("ai_consent_external"):
            try:
                if provider == "groq":
                    answer = self._call_groq(cleaned, context)
                elif provider == "gemini":
                    answer = self._call_gemini(cleaned, context)
                else:
                    raise RuntimeError(f"Unsupported AI provider: {provider}")
                refs = self._extract_references(cleaned, context)
                return AIResponse(
                    answer=answer,
                    mode=provider,
                    reporting_period=context["reporting_period"],
                    data_basis=context["data_basis"],
                    references=refs,
                )
            except Exception as exc:  # pragma: no cover - network/provider failure fallback
                logger.warning(
                    "External AI call (%s) failed (%s); falling back to local grounded engine.",
                    provider,
                    type(exc).__name__,
                )

        return self._local_grounded_answer(cleaned, context)

    def _call_groq(self, question: str, context: dict[str, Any]) -> str:
        if not self.settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        prompt = build_user_prompt(question, json.dumps(context, indent=2, default=str))
        headers = {
            "Authorization": f"Bearer {self.settings.groq_api_key.strip()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.groq_model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.1,
            "max_tokens": 700,
        }
        resp = requests.post(GROQ_CHAT_COMPLETIONS_URL, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        text = ((choices[0].get("message") or {}).get("content") if choices else None)
        if not text:
            raise RuntimeError("Empty response from Groq API.")
        return text.strip()

    def _call_gemini(self, question: str, context: dict[str, Any]) -> str:
        import google.generativeai as genai  # optional dependency at runtime

        genai.configure(api_key=self.settings.gemini_api_key)
        model = genai.GenerativeModel(
            model_name=self.settings.gemini_model,
            system_instruction=SYSTEM_PROMPT,
        )
        prompt = build_user_prompt(question, json.dumps(context, indent=2, default=str))
        response = model.generate_content(prompt)
        text = getattr(response, "text", None)
        if not text:
            raise RuntimeError("Empty response from AI provider.")
        return text.strip()

    def _extract_references(self, question: str, ctx: dict[str, Any]) -> list[dict[str, str]]:
        q = question.lower()
        refs: list[dict[str, str]] = []
        if any(w in q for w in ("overdue", "owe", "receiv", "customer", "invoice", "review")):
            for inv in ctx["receivables"]["overdue_invoices"][:5]:
                refs.append(
                    {
                        "label": f"{inv['invoice_number']} ({inv['customer']}) — {inv['outstanding_formatted']}",
                        "page": "invoices",
                    }
                )
        if any(w in q for w in ("due", "pay", "bill", "expense", "week", "review")):
            for p in ctx["payables"]["due_this_week"][:5]:
                refs.append(
                    {
                        "label": f"{p['description']} — {p['outstanding_formatted']} (due {p['due_date']})",
                        "page": "payables",
                    }
                )
        return refs

    def _local_grounded_answer(self, question: str, ctx: dict[str, Any]) -> AIResponse:
        q = question.lower()
        cash = ctx["cash"]
        rec = ctx["receivables"]
        pay = ctx["payables"]
        fc30 = ctx["forecast_30d"]
        sc30 = ctx.get("scenarios_30d", {})
        health = ctx.get("financial_health", {})
        comp = ctx.get("comparison_30d", {})
        refs: list[dict[str, str]] = []
        suggestions: list[str] = []

        wants_overdue = "overdue" in q
        wants_due_week = any(k in q for k in ("due this week", "payments are due", "upcoming payment", "pay this week"))
        wants_top_cust = any(k in q for k in ("largest", "top customer", "which customer", "concentration"))
        wants_owe = any(k in q for k in ("owe", "receivable"))
        wants_forecast = any(k in q for k in ("decreasing", "dropping", "why is my projected", "forecast", "future", "next 30", "scenario", "optimistic", "conservative"))
        wants_review = any(k in q for k in ("review", "attention", "end of the month", "action", "priority", "health", "risk"))
        wants_summary = any(k in q for k in ("summar", "cash flow", "this month", "overview", "compare", "last month", "spending", "expense"))

        # Handle combined questions (e.g., overdue AND due this week) cleanly without dropping either!
        if wants_overdue and wants_due_week:
            lines = [f"**Combined status (recorded facts as of {ctx['as_of']}):**"]
            od_items = rec["overdue_invoices"]
            if od_items:
                lines.append(f"\n**Overdue Invoices ({rec['overdue_count']} · {rec['overdue_formatted']}):**")
                for inv in od_items:
                    lines.append(f"- **{inv['invoice_number']}** — {inv['customer']}: **{inv['outstanding_formatted']}** (due {inv['due_date']}, {inv['overdue_days']}d overdue)")
                    refs.append({"label": f"{inv['invoice_number']} — {inv['customer']}", "page": "invoices"})
            else:
                lines.append("\n- No overdue customer invoices.")

            week_items = pay["due_this_week"]
            if week_items:
                lines.append(f"\n**Payments Due Within 7 Days ({len(week_items)}):**")
                for p in week_items:
                    lines.append(f"- **{p['description']}** ({p['supplier']}): **{p['outstanding_formatted']}** — due {p['due_date']} ({p['status']})")
                    refs.append({"label": f"{p['description']} ({p['due_date']})", "page": "payables"})
            else:
                lines.append(f"\n- No unpaid payables due within the next 7 days.")
            suggestions.append("Prioritize overdue collections before upcoming outflow dates.")
            answer = "\n".join(lines)

        elif wants_overdue:
            items = rec["overdue_invoices"]
            if not items:
                lines = [
                    f"**Recorded fact (as of {ctx['as_of']}):** You currently have **no overdue customer invoices**.",
                    f"Total active receivables stand at **{rec['total_formatted']}** across {rec['active_count']} open invoice(s).",
                ]
            else:
                lines = [
                    f"**Recorded fact (as of {ctx['as_of']}):** You have **{rec['overdue_count']} overdue invoice(s)** totalling **{rec['overdue_formatted']}**:",
                ]
                for inv in items:
                    lines.append(
                        f"- **{inv['invoice_number']}** — {inv['customer']}: **{inv['outstanding_formatted']}** "
                        f"(due {inv['due_date']}, {inv['overdue_days']} days overdue, status: {inv['status']})"
                    )
                    refs.append({"label": f"{inv['invoice_number']} — {inv['customer']}", "page": "invoices"})
                suggestions.append("Review the oldest overdue invoices and follow up with those customers.")
                suggestions.append("Update the expected collection date on invoices if a customer confirmed a new payment date.")
            answer = "\n".join(lines)

        elif wants_due_week:
            items = pay["due_this_week"]
            overdue_pay = pay["overdue_payables"]
            lines = [f"**Recorded fact (as of {ctx['as_of']}):**"]
            if overdue_pay:
                lines.append(
                    f"- You also have **{pay['overdue_count']} overdue payable(s)** totalling **{pay['overdue_formatted']}**."
                )
            if not items:
                lines.append(
                    f"- No unpaid payables are due within the next 7 days. "
                    f"Over your configured {pay['window_days']}-day window, **{pay['upcoming_formatted']}** is upcoming."
                )
            else:
                lines.append(f"- **{len(items)} payable(s)** are due within the next 7 days (or already past due):")
                for p in items:
                    lines.append(
                        f"  - **{p['description']}** ({p['supplier']}): **{p['outstanding_formatted']}** "
                        f"— due {p['due_date']} ({p['status']})"
                    )
                    refs.append({"label": f"{p['description']} ({p['due_date']})", "page": "payables"})
                suggestions.append("Confirm cash availability before each upcoming due date.")
            answer = "\n".join(lines)

        elif wants_top_cust:
            tops = rec["top_customers"]
            if not tops:
                answer = f"**Recorded fact (as of {ctx['as_of']}):** No customers currently have open receivable balances."
            else:
                lines = [
                    f"**Recorded fact (as of {ctx['as_of']}):** Customers with the largest outstanding balances "
                    f"(out of **{rec['total_formatted']}** total receivables):",
                ]
                for idx, c in enumerate(tops, start=1):
                    lines.append(
                        f"{idx}. **{c['customer_name']}** — **{c['outstanding_formatted']}** "
                        f"across {c['invoice_count']} invoice(s) (overdue: {c['overdue_formatted']})"
                    )
                refs.append({"label": "Open Customer Analytics", "page": "customers"})
                refs.append({"label": "Open Invoices & Receivables", "page": "invoices"})
                suggestions.append("Check concentration risk if one customer holds a large share of receivables.")
                answer = "\n".join(lines)

        elif wants_owe:
            lines = [
                f"**Recorded fact (as of {ctx['as_of']}):** Customers currently owe you **{rec['total_formatted']}** "
                f"across **{rec['active_count']} active invoice(s)**.",
                f"- Overdue portion: **{rec['overdue_formatted']}** ({rec['overdue_count']} invoice(s)).",
                "- Ageing breakdown: "
                + ", ".join(f"{k}: {v}" for k, v in rec["aging_buckets"].items()),
            ]
            if rec["top_customers"]:
                top = rec["top_customers"][0]
                lines.append(f"- Largest balance: **{top['customer_name']}** ({top['outstanding_formatted']}).")
            refs.append({"label": "Open Invoices & Receivables", "page": "invoices"})
            answer = "\n".join(lines)

        elif wants_forecast:
            net_val = Decimal(fc30["net_movement_raw"])
            trend = "decreasing" if net_val < ZERO else ("increasing" if net_val > ZERO else "flat")
            lines = [
                f"**Estimate (30-day forecast to {fc30['end_date']}):** Your baseline projected cash is **{trend}** "
                f"by **{fc30['net_movement_formatted']}**, moving from **{cash['current_cash_formatted']}** "
                f"to **{fc30['projected_closing_formatted']}**.",
                f"- Expected inflows: **{fc30['expected_inflows_formatted']}**",
                f"- Expected outflows: **{fc30['expected_outflows_formatted']}**",
                f"- Lowest projected balance: **{fc30['lowest_cash_formatted']}** on {fc30['lowest_cash_date']}.",
            ]
            if sc30:
                lines.append(
                    f"- **30-day scenarios:** Optimistic **{sc30['optimistic_closing']}** · "
                    f"Base Case **{sc30['base_closing']}** ({sc30['adjusted_customers']} customer(s) history-adjusted) · "
                    f"Conservative **{sc30['conservative_closing']}**"
                )
            if fc30["top_outflows"]:
                lines.append("- Key scheduled outflows: " + "; ".join(f"{o['ref']} ({o['amount']}, {o['date']})" for o in fc30["top_outflows"][:3]))
            if fc30["top_inflows"]:
                lines.append("- Key scheduled inflows: " + "; ".join(f"{i['ref']} ({i['amount']}, {i['date']})" for i in fc30["top_inflows"][:3]))
            if Decimal(fc30.get("excluded_overdue_raw", "0")) > ZERO:
                lines.append(
                    f"- **Assumption note:** **{fc30['excluded_overdue_formatted']}** of overdue receivables are "
                    "not automatically assumed collected in the forecast until you set an expected collection date."
                )
            if fc30["threshold_breaches"]:
                lines.append(
                    f"- **Warning:** Projected cash dips below your minimum threshold "
                    f"({cash['minimum_threshold_formatted']}) starting **{fc30['threshold_breaches'][0]}**."
                )
                suggestions.append("Run What-If scenarios in Cash Flow to test collection delays or unexpected expenses.")
            refs.append({"label": "Open Cash Flow Scenarios", "page": "cash_flow"})
            answer = "\n".join(lines)

        elif wants_review:
            lines = [
                f"**Review checklist & Financial Health for {ctx['business_name']} (as of {ctx['as_of']}):**",
            ]
            if health:
                lines.append(f"- **Health Score:** **{health['score']}/100 ({health['label']})**")
            lines.append(
                f"1. **Cash position (fact):** Current cash **{cash['current_cash_formatted']}**; "
                f"30-day estimate **{fc30['projected_closing_formatted']}**."
            )
            lines.append(
                f"2. **Overdue receivables (fact):** **{rec['overdue_formatted']}** across {rec['overdue_count']} invoice(s)."
            )
            lines.append(
                f"3. **Overdue & upcoming payables (fact):** **{pay['overdue_formatted']}** overdue; "
                f"**{pay['upcoming_formatted']}** due within {pay['window_days']} days."
            )
            for idx, ins in enumerate(health.get("top_insights", [])[:3], start=4):
                lines.append(f"{idx}. **{ins['title']}** — {ins['next_action']}")
                refs.append({"label": f"Review: {ins['title'][:34]}", "page": ins["target_page"]})
            if not refs:
                refs.append({"label": "Open Financial Health", "page": "financial_health"})
            suggestions.append("Prioritize overdue receivables and confirm due dates for upcoming obligations.")
            answer = "\n".join(lines)

        elif wants_summary:
            lines = [
                f"**Cash-flow summary for {ctx['business_name']}** ({ctx['reporting_period']}):",
                f"- **Current cash (fact):** **{cash['current_cash_formatted']}** "
                f"(opening {cash['opening_cash_formatted']} effective {cash['opening_cash_date']})",
                f"- **This month's recorded movement (fact):** Inflows **{cash['month_inflows_formatted']}**, "
                f"Outflows **{cash['month_outflows_formatted']}**, Net **{cash['month_net_formatted']}**",
            ]
            if comp:
                lines.append(
                    f"- **Last 30d vs prior 30d:** Inflows {comp['previous_inflows']} → **{comp['current_inflows']}** · "
                    f"Outflows {comp['previous_outflows']} → **{comp['current_outflows']}** · "
                    f"Invoiced {comp['previous_invoiced']} → **{comp['current_invoiced']}**"
                )
                if comp.get("category_spikes"):
                    sp = comp["category_spikes"][0]
                    lines.append(f"- **Top expense spike:** {sp['category']} (+{sp['increase_pct']}%, +{sp['delta']})")
            lines.append(
                f"- **30-day projected closing cash (estimate):** **{fc30['projected_closing_formatted']}** "
                f"(lowest: {fc30['lowest_cash_formatted']} on {fc30['lowest_cash_date']})"
            )
            if health:
                lines.append(f"- **Financial Health:** **{health['score']}/100 ({health['label']})**")
            refs.append({"label": "Open Financial Health", "page": "financial_health"})
            refs.append({"label": "Open Reports & Exports", "page": "reports"})
            answer = "\n".join(lines)

        else:
            # Honest fallback when the question is outside available workspace data
            answer = (
                f"I don't have enough specific data in CashFlow IQ to answer *\"{question.strip()}\"* directly. "
                "I can explain your **cash balance**, **overdue invoices**, **upcoming payments**, "
                "**top customers**, **30/60-day forecast scenarios**, **spending spikes**, or **financial health score**.\n\n"
                f"As a quick snapshot (as of {ctx['as_of']}): Current cash is **{cash['current_cash_formatted']}**, "
                f"open receivables are **{rec['total_formatted']}**, and open payables are **{pay['total_formatted']}**."
            )
            suggestions.append("Try: 'Which invoices are overdue and what is due this week?' or 'What should I review before the end of the month?'")
            refs.append({"label": "Open Financial Health", "page": "financial_health"})

        return AIResponse(
            answer=answer,
            mode="local_grounded",
            reporting_period=ctx["reporting_period"],
            data_basis=ctx["data_basis"],
            references=refs,
            suggestions=suggestions,
        )
