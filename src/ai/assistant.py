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
        refs: list[dict[str, str]] = []
        suggestions: list[str] = []

        if "overdue" in q:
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

        elif any(k in q for k in ("due this week", "payments are due", "upcoming payment", "pay this week")):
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

        elif any(k in q for k in ("largest", "top customer", "which customer")):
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
                suggestions.append("Check concentration risk if one customer holds a large share of receivables.")
                answer = "\n".join(lines)

        elif any(k in q for k in ("owe", "receivable")):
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

        elif any(k in q for k in ("decreasing", "dropping", "why is my projected", "forecast", "future", "next 30")):
            net_val = Decimal(fc30["net_movement_raw"])
            trend = "decreasing" if net_val < ZERO else ("increasing" if net_val > ZERO else "flat")
            lines = [
                f"**Estimate (30-day forecast to {fc30['end_date']}):** Your projected cash is **{trend}** "
                f"by **{fc30['net_movement_formatted']}**, moving from **{cash['current_cash_formatted']}** "
                f"to **{fc30['projected_closing_formatted']}**.",
                f"- Expected inflows: **{fc30['expected_inflows_formatted']}**",
                f"- Expected outflows: **{fc30['expected_outflows_formatted']}**",
                f"- Lowest projected balance: **{fc30['lowest_cash_formatted']}** on {fc30['lowest_cash_date']}.",
            ]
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
                suggestions.append("Inspect the Cash Flow Assumptions table to review payment timing or follow up on overdue receivables.")
            refs.append({"label": "Open Cash Flow Forecast", "page": "cash_flow"})
            answer = "\n".join(lines)

        elif any(k in q for k in ("review", "attention", "end of the month", "action", "priority")):
            lines = [
                f"**Review checklist for {ctx['business_name']} (as of {ctx['as_of']}):**",
                f"1. **Cash position (fact):** Current cash is **{cash['current_cash_formatted']}**; "
                f"30-day estimate is **{fc30['projected_closing_formatted']}**.",
                f"2. **Overdue receivables (fact):** **{rec['overdue_formatted']}** across {rec['overdue_count']} invoice(s).",
                f"3. **Overdue & upcoming payables (fact):** **{pay['overdue_formatted']}** overdue; "
                f"**{pay['upcoming_formatted']}** due within {pay['window_days']} days.",
            ]
            if fc30["threshold_breaches"]:
                lines.append(
                    f"4. **Minimum cash threshold (estimate):** Forecast drops below {cash['minimum_threshold_formatted']} "
                    f"on **{fc30['threshold_breaches'][0]}**."
                )
            if pay["by_category"]:
                top_cat, top_amt = next(iter(pay["by_category"].items()))
                lines.append(f"5. **Largest expense category (fact):** {top_cat} ({top_amt}).")
            suggestions.append("Prioritize overdue receivables and confirm due dates for upcoming obligations.")
            suggestions.append("Verify unscheduled payables without due dates so forecasts remain complete.")
            refs = self._extract_references(question, ctx)
            answer = "\n".join(lines)

        else:
            # Default: concise executive cash-flow summary grounded in workspace facts + estimates
            lines = [
                f"**Cash-flow summary for {ctx['business_name']}** ({ctx['reporting_period']}):",
                f"- **Current cash (fact):** **{cash['current_cash_formatted']}** "
                f"(opening {cash['opening_cash_formatted']} effective {cash['opening_cash_date']})",
                f"- **This month's recorded movement (fact):** Inflows **{cash['month_inflows_formatted']}**, "
                f"Outflows **{cash['month_outflows_formatted']}**, Net **{cash['month_net_formatted']}**",
                f"- **Outstanding receivables (fact):** **{rec['total_formatted']}** "
                f"({rec['overdue_formatted']} overdue across {rec['overdue_count']} invoice(s))",
                f"- **Outstanding payables (fact):** **{pay['total_formatted']}** "
                f"({pay['overdue_formatted']} overdue; {pay['upcoming_formatted']} due in next {pay['window_days']} days)",
                f"- **30-day projected closing cash (estimate):** **{fc30['projected_closing_formatted']}** "
                f"(lowest: {fc30['lowest_cash_formatted']} on {fc30['lowest_cash_date']})",
                f"- **60-day projected closing cash (estimate):** **{ctx['forecast_60d']['projected_closing_formatted']}**",
            ]
            suggestions.append("Ask: 'Which invoices are overdue?' or 'What payments are due this week?' or 'Why is my projected cash balance decreasing?'")
            answer = "\n".join(lines)

        return AIResponse(
            answer=answer,
            mode="local_grounded",
            reporting_period=ctx["reporting_period"],
            data_basis=ctx["data_basis"],
            references=refs,
            suggestions=suggestions,
        )
