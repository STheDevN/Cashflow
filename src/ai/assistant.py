"""Provider-abstracted AI Assistant service (Groq / Gemini) with deterministic grounded fallback."""

from __future__ import annotations

import json
import logging
import re
from datetime import date
from decimal import Decimal
from typing import Any

import requests
from sqlalchemy.orm import Session

from src.ai.data_context import build_workspace_context, compute_customer_delay_simulation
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
        delay_sim = self._maybe_run_delay_simulation(user_id, business_id, cleaned, context)
        if delay_sim is not None:
            context["requested_delay_simulation"] = delay_sim
        provider = self.settings.active_ai_provider

        # Use external LLM only if configured AND the workspace owner explicitly consented.
        if provider and context.get("ai_consent_external"):
            try:
                prompt_ctx = {k: v for k, v in context.items() if not k.startswith("_")}
                if provider == "groq":
                    answer = self._call_groq(cleaned, prompt_ctx)
                elif provider == "gemini":
                    answer = self._call_gemini(cleaned, prompt_ctx)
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
                    exc,
                )

        return self._local_grounded_answer(cleaned, context)

    def _maybe_run_delay_simulation(
        self,
        user_id: str,
        business_id: str,
        question: str,
        ctx: dict[str, Any],
    ) -> dict[str, Any] | None:
        q = question.lower()
        asks_delay = any(k in q for k in ("delay", "pays late", "paid late", "late payment", "push back", "postpone"))
        if not asks_delay:
            return None
        tops = ctx["receivables"]["top_customers"]
        if not tops:
            return None

        # Parse requested days (e.g. "30 days", "2 weeks", default 30d)
        delay_days = 30
        m_days = re.search(r"(\d{1,3})\s*day", q)
        m_weeks = re.search(r"(\d{1,2})\s*week", q)
        if m_days:
            delay_days = max(1, min(120, int(m_days.group(1))))
        elif m_weeks:
            delay_days = max(1, min(120, int(m_weeks.group(1)) * 7))

        # Match a specific customer name mentioned in the question, else default to largest customer.
        target = tops[0]
        for c in tops:
            if c["customer_name"].lower() in q:
                target = c
                break

        meta = ctx.get("_meta", {})
        as_of_iso = meta.get("as_of_date")
        as_of_dt = date.fromisoformat(as_of_iso) if as_of_iso else None
        return compute_customer_delay_simulation(
            self.db,
            user_id,
            business_id,
            customer_id=target["customer_id"],
            customer_name=target["customer_name"],
            delay_days=delay_days,
            currency=ctx["currency"],
            baseline_closing_cash=meta.get("baseline_30d_closing_raw", "0"),
            horizon_days=30,
            as_of=as_of_dt,
        )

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
            "max_tokens": 1200,
        }
        resp = requests.post(GROQ_CHAT_COMPLETIONS_URL, headers=headers, json=payload, timeout=30)
        if not resp.ok:
            raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:200]}")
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
        if any(w in q for w in ("overdue", "follow up", "chase", "collect", "owe", "receiv", "customer", "invoice", "review")):
            for inv in ctx["receivables"]["overdue_invoices"][:5]:
                refs.append(
                    {
                        "label": f"{inv['invoice_number']} ({inv['customer']}) — {inv['outstanding_formatted']}",
                        "page": "invoices",
                    }
                )
        if any(w in q for w in ("due", "pay", "bill", "expense", "spending", "week", "review")):
            for p in ctx["payables"]["due_this_week"][:5]:
                refs.append(
                    {
                        "label": f"{p['description']} — {p['outstanding_formatted']} (due {p['due_date']})",
                        "page": "payables",
                    }
                )
        if any(w in q for w in ("health", "score", "expense", "spending", "increase", "spike")):
            refs.append({"label": "Open Financial Health", "page": "financial_health"})
        if any(w in q for w in ("repeat", "late", "habitually")):
            refs.append({"label": "Open Customer Analytics", "page": "customers"})
        if any(w in q for w in ("delay", "what if", "scenario", "forecast", "afford", "employee", "hire")):
            refs.append({"label": "Open Scenarios & What-If", "page": "cash_flow"})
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
        delay_sim = ctx.get("requested_delay_simulation")
        refs: list[dict[str, str]] = []
        suggestions: list[str] = []

        wants_delay_sim = delay_sim is not None or any(
            k in q for k in ("delays payment", "delay payment", "pays late", "what happens if")
        )
        wants_afford = any(
            k in q for k in ("afford", "another employee", "hire", "hiring", "new employee")
        )
        wants_repeat_late = any(
            k in q for k in ("repeatedly", "repeat late", "always pay late", "habitually late")
        ) or ("paying late" in q and "customer" in q)
        wants_cash_decrease = (
            any(k in q for k in ("why did my cash", "cash balance decrease", "cash decrease", "cash drop", "cash go down"))
        )
        wants_this_week_priority = any(
            k in q for k in ("prioritize this week", "priority this week", "focus on this week", "this week's priorities")
        )
        wants_health_score = any(
            k in q for k in ("health score", "score low", "why is my score", "financial health")
        )
        wants_expense_increase = any(
            k in q for k in ("expense", "spending", "cost")
        ) and any(
            k in q for k in ("increase", "increasing", "spike", "rising", "higher", "causing", "up", "grow")
        )
        wants_overdue = any(
            k in q for k in ("overdue", "follow up", "chase", "collect first", "follow-up")
        )
        wants_due_week = any(k in q for k in ("due this week", "payments are due", "upcoming payment", "pay this week", "need to pay"))
        wants_top_cust = any(k in q for k in ("largest", "top customer", "which customer", "concentration"))
        wants_owe = any(k in q for k in ("owe", "receivable"))
        wants_forecast = any(k in q for k in ("decreasing", "dropping", "why is my projected", "forecast", "future", "next 30", "scenario", "optimistic", "conservative"))
        wants_review = any(k in q for k in ("review", "attention", "end of the month", "action", "priority", "risk"))
        wants_summary = any(k in q for k in ("summar", "cash flow", "this month", "overview", "compare", "last month", "spending", "expense"))

        if wants_delay_sim and delay_sim is not None:
            lines = [
                f"**Read-only What-If Simulation (estimate — no records modified):**",
                f"If **{delay_sim['customer_name']}** delays upcoming payments by **{delay_sim['delay_days']} days** over the next {delay_sim['horizon_days']} days:",
                f"- Baseline 30-day closing cash: **{delay_sim['baseline_closing_cash']}**",
                f"- Simulated closing cash: **{delay_sim['simulated_closing_cash']}**",
                f"- **Cash impact:** **{delay_sim['cash_impact_delta']}**",
                f"- Lowest projected balance: **{delay_sim['lowest_cash']}** on {delay_sim['lowest_cash_date']}",
            ]
            if delay_sim["threshold_breaches"]:
                lines.append(
                    f"- **Warning:** Cash drops below your minimum threshold ({cash['minimum_threshold_formatted']}) "
                    f"starting **{delay_sim['threshold_breaches'][0]}**."
                )
            elif Decimal(delay_sim["cash_impact_raw"]) == ZERO:
                lines.append(
                    "- *Note:* No upcoming non-overdue invoices from this customer fall inside the current 30-day window "
                    "(already-overdue invoices are excluded from automatic projections until you set an expected date)."
                )
            refs.append({"label": "Open Scenarios & What-If", "page": "cash_flow"})
            refs.append({"label": "Open Invoices & Receivables", "page": "invoices"})
            suggestions.append("Test additional delays or unexpected expenses in Cash Flow → Scenarios & What-If.")
            answer = "\n".join(lines)

        elif wants_afford:
            buf_val = Decimal(cash.get("buffer_above_threshold_raw", "0"))
            status = "above" if buf_val > ZERO else "at or below"
            answer = (
                f"**Hiring check (as of {ctx['as_of']} — estimate only):** "
                f"Cash is **{cash['current_cash_formatted']}** (**{cash['buffer_above_threshold_formatted']}** {status} your "
                f"{cash['minimum_threshold_formatted']} minimum threshold); 30-day estimate is **{fc30['projected_closing_formatted']}**.\n"
                f"- **Important caveat:** Recurring payroll, rent, and SaaS schedules are not yet tracked automatically, "
                "so I cannot safely approve a hire from current records alone.\n"
                "- Test the monthly salary as a hypothetical expense in **Cash Flow → Scenarios & What-If** first."
            )
            refs.append({"label": "Open Scenarios & What-If", "page": "cash_flow"})

        elif wants_repeat_late:
            late_list = ctx.get("repeat_late_customers") or []
            if not late_list:
                answer = (
                    f"**Recorded fact (as of {ctx['as_of']}):** No customer has **2 or more** late-paid invoices yet "
                    "(CashFlow IQ never labels a customer repeatedly late from a single invoice)."
                )
            else:
                lines = [f"**Customers with repeat late payments (2+ late paid invoices, as of {ctx['as_of']}):**"]
                for c in late_list:
                    avg_d = f"{c['avg_days_past_due']}d avg late" if c["avg_days_past_due"] is not None else "late history"
                    lines.append(
                        f"- **{c['customer_name']}**: {c['late_invoice_count']}/{c['paid_invoice_count']} paid late "
                        f"({avg_d}, open: {c['outstanding_formatted']})"
                    )
                answer = "\n".join(lines)
            refs.append({"label": "Open Customer Analytics", "page": "customers"})

        elif wants_cash_decrease:
            net_val = Decimal(cash["month_net_raw"])
            direction = "decreased" if net_val < ZERO else ("increased" if net_val > ZERO else "stayed flat")
            lines = [
                f"**This month (fact, as of {ctx['as_of']}):** Cash **{direction}** by **{cash['month_net_formatted']}** "
                f"(Inflows: **{cash['month_inflows_formatted']}** · Outflows: **{cash['month_outflows_formatted']}**).",
            ]
            top_out = cash.get("month_top_outflows") or []
            if top_out:
                lines.append("\n**Top outflows this month:**")
                for t in top_out[:4]:
                    lines.append(f"- {t['description']} — **{t['amount_formatted']}** ({t['date']})")
            refs.append({"label": "Open Cash Flow", "page": "cash_flow"})
            refs.append({"label": "Open Reports", "page": "reports"})
            answer = "\n".join(lines)

        elif wants_this_week_priority:
            items = []
            if rec["overdue_invoices"]:
                top_inv = sorted(rec["overdue_invoices"], key=lambda x: int(x.get("overdue_days") or 0), reverse=True)[0]
                items.append(f"1. **Follow up overdue:** **{top_inv['invoice_number']}** ({top_inv['customer']}) — **{top_inv['outstanding_formatted']}** ({top_inv['overdue_days']}d overdue)")
                refs.append({"label": f"{top_inv['invoice_number']} — {top_inv['customer']}", "page": "invoices"})
            if pay["due_this_week"]:
                items.append(f"{len(items)+1}. **Cover bills due in 7 days:** **{pay['due_this_week_total_formatted']}** across {len(pay['due_this_week'])} bill(s)")
                refs.append({"label": "Open Payables Due", "page": "payables"})
            if fc30["threshold_breaches"]:
                items.append(f"{len(items)+1}. **Protect cash buffer:** dips below threshold starting **{fc30['threshold_breaches'][0]}**")
                refs.append({"label": "Open Cash Flow Forecast", "page": "cash_flow"})
            if not items:
                items.append("No urgent overdue invoices, 7-day bills, or threshold breaches right now.")
                refs.append({"label": "Open Financial Health", "page": "financial_health"})
            answer = f"**This week's top priorities (as of {ctx['as_of']}):**\n" + "\n".join(items)

        elif wants_health_score:
            if not health.get("has_sufficient_data", False):
                answer = (
                    f"**Financial Health Score:** Not enough data yet ({health.get('label', 'Insufficient Data')}). "
                    "Add invoices, bills, or cash ledger entries to unlock a scored health breakdown."
                )
            else:
                lines = [
                    f"**Financial Health Score (as of {ctx['as_of']}):** **{health['score']}/100 ({health['label']})**",
                ]
                breakdown = health.get("score_breakdown") or []
                if breakdown:
                    lines.append("\n**Exact point deductions / factors:**")
                    for b in breakdown:
                        lines.append(f"- **{b['factor']}** ({b['impact']} pts): {b['detail']}")
                else:
                    lines.append("- No risk penalties triggered across current workspace records.")
                top_ins = health.get("top_insights") or []
                if top_ins:
                    lines.append("\n**Recommended next actions:**")
                    for ins in top_ins[:3]:
                        lines.append(f"- **{ins['title']}** — {ins['next_action']}")
                answer = "\n".join(lines)
            refs.append({"label": "Open Financial Health", "page": "financial_health"})
            suggestions.append("Mark insights Useful or Handled inside Financial Health to track follow-through.")

        elif wants_expense_increase:
            spikes = comp.get("category_spikes") or []
            lines = [
                f"**Expense movement (last 30 days vs prior 30 days, as of {ctx['as_of']}):**",
                f"- Total outflows: {comp.get('previous_outflows', '—')} → **{comp.get('current_outflows', '—')}**",
            ]
            if spikes:
                lines.append("\n**Categories driving higher spending (≥20% increase):**")
                for sp in spikes:
                    lines.append(
                        f"- **{sp['category']}**: {sp['previous']} → **{sp['current']}** "
                        f"(**+{sp['increase_pct']}%**, +{sp['delta']})"
                    )
                suggestions.append("Inspect bills in the top spiked category to separate one-off costs from recurring increases.")
            else:
                lines.append("- No expense category shows a ≥20% spike compared with the prior 30 days.")
            refs.append({"label": "Open Payables & Expenses", "page": "payables"})
            refs.append({"label": "Open Financial Health", "page": "financial_health"})
            answer = "\n".join(lines)

        # Handle combined questions (e.g., overdue AND due this week) cleanly without dropping either!
        elif wants_overdue and wants_due_week:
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
            items = sorted(
                rec["overdue_invoices"],
                key=lambda x: (int(x.get("overdue_days") or 0), Decimal(x.get("outstanding") or "0")),
                reverse=True,
            )
            if not items:
                lines = [
                    f"**Recorded fact (as of {ctx['as_of']}):** You currently have **no overdue customer invoices**.",
                    f"Total active receivables stand at **{rec['total_formatted']}** across {rec['active_count']} open invoice(s).",
                ]
            else:
                lines = [
                    f"**Recorded fact (as of {ctx['as_of']}):** Prioritize these **{rec['overdue_count']} overdue invoice(s)** "
                    f"totalling **{rec['overdue_formatted']}** (sorted by oldest overdue first):",
                ]
                for idx, inv in enumerate(items, start=1):
                    lines.append(
                        f"{idx}. **{inv['invoice_number']}** — {inv['customer']}: **{inv['outstanding_formatted']}** "
                        f"(due {inv['due_date']}, {inv['overdue_days']} days overdue, status: {inv['status']})"
                    )
                    refs.append({"label": f"{inv['invoice_number']} — {inv['customer']}", "page": "invoices"})
                suggestions.append("Follow up with the top invoice first and set an expected collection date once confirmed.")
            answer = "\n".join(lines)

        elif wants_due_week:
            items = pay["due_this_week"]
            overdue_pay = pay["overdue_payables"]
            week_total = pay.get("due_this_week_total_formatted", "")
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
                total_part = f" totalling **{week_total}**" if week_total else ""
                lines.append(f"- **{len(items)} payable(s)**{total_part} are due within the next 7 days (or already past due):")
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
