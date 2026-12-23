"""Financial Health Centre intelligence engine (CashFlow IQ 2.0).

Produces structured 4-part actionable insights grounded strictly in workspace records:
1. What happened?
2. Why does it matter?
3. Which records support it?
4. What can the owner do next?
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from src.database.repositories import BusinessRepository, assert_workspace_access
from src.services.analytics_service import AnalyticsService
from src.services.cashflow_service import CashFlowService
from src.services.forecast_service import ForecastService
from src.services.payables_service import PayablesService
from src.services.receivables_service import ReceivablesService
from src.utils.dates import format_date, today_in_timezone
from src.utils.money import ZERO, format_currency, percent_of, to_decimal


@dataclass
class HealthInsight:
    category: str  # collection_risk | cash_pressure | concentration | expense_movement | sales_cash_gap | data_quality
    severity: str  # critical | warning | info | positive
    title: str
    what_happened: str
    why_it_matters: str
    supporting_records: list[str]
    next_action: str
    target_page: str  # e.g. "invoices", "payables", "cash_flow", "customers"


@dataclass
class HealthReport:
    as_of: date
    score: int  # 0-100 transparent heuristic score
    score_label: str  # Healthy | Watch | At Risk | Insufficient Data
    score_breakdown: list[dict[str, object]] = field(default_factory=list)
    insights: list[HealthInsight] = field(default_factory=list)
    comparison_30d: dict = field(default_factory=dict)
    has_sufficient_data: bool = False


class FinancialHealthService:
    """Deterministic decision-support layer sitting above core CashFlow IQ modules."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.businesses = BusinessRepository(db)
        self.cashflow = CashFlowService(db)
        self.receivables = ReceivablesService(db)
        self.payables = PayablesService(db)
        self.forecast = ForecastService(db)
        self.analytics = AnalyticsService(db)

    def build_report(
        self,
        user_id: str,
        business_id: str,
        *,
        as_of: date | None = None,
    ) -> HealthReport:
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        if biz is None:
            raise ValueError("Business workspace not found.")

        ref_date = as_of or today_in_timezone(biz.timezone)
        cur = biz.base_currency
        threshold = to_decimal(biz.minimum_cash_threshold)

        cash = self.cashflow.get_cash_balance(user_id, business_id, as_of=ref_date)
        rec = self.receivables.get_summary(user_id, business_id, as_of=ref_date)
        pay = self.payables.get_summary(user_id, business_id, window_days=biz.alert_window_days or 14, as_of=ref_date)
        fc30 = self.forecast.generate_forecast(user_id, business_id, horizon_days=30, granularity="day", as_of=ref_date)
        comp = self.analytics.get_period_comparison(user_id, business_id, days=30, as_of=ref_date)
        cust_analytics = self.analytics.get_customer_analytics(user_id, business_id, include_archived=True, as_of=ref_date)

        has_data = bool(
            rec["active_count"] > 0
            or rec["total_paid"] > ZERO
            or len(pay["active_items"]) > 0
            or pay["total_paid"] > ZERO
            or cash["included_tx_count"] > 0
        )
        if not has_data:
            return HealthReport(
                as_of=ref_date,
                score=0,
                score_label="Insufficient Data",
                insights=[
                    HealthInsight(
                        category="data_quality",
                        severity="info",
                        title="Add records to unlock financial health insights",
                        what_happened="This workspace does not yet have invoices, payables, or cash movements.",
                        why_it_matters="CashFlow IQ needs real business records to spot collection risk, cash pressure, and spending trends.",
                        supporting_records=["No active invoices, payables, or cash ledger entries found."],
                        next_action="Upload your invoices and bills from Upload Documents or enter them manually.",
                        target_page="upload_center",
                    )
                ],
                comparison_30d=comp,
                has_sufficient_data=False,
            )

        score = 100
        breakdown: list[dict[str, object]] = []
        insights: list[HealthInsight] = []

        # 1. Collection risk (overdue receivables)
        if rec["overdue_receivables"] > ZERO:
            overdue_share = percent_of(rec["overdue_receivables"], rec["total_receivables"])
            deduction = 25 if overdue_share >= Decimal("50.0") else (15 if overdue_share >= Decimal("20.0") else 8)
            score -= deduction
            breakdown.append({"factor": "Overdue Receivables", "impact": -deduction, "detail": f"{overdue_share}% of open receivables past due"})
            top_od = rec["overdue_items"][:5]
            insights.append(
                HealthInsight(
                    category="collection_risk",
                    severity="critical" if overdue_share >= Decimal("40.0") else "warning",
                    title=f"Collection risk: {format_currency(rec['overdue_receivables'], cur)} overdue",
                    what_happened=(
                        f"{rec['overdue_count']} issued invoice(s) totalling "
                        f"{format_currency(rec['overdue_receivables'], cur)} ({overdue_share}% of open receivables) are past due."
                    ),
                    why_it_matters="Overdue customer invoices are excluded from automatic cash inflows and delay cash available for rent, salaries, and suppliers.",
                    supporting_records=[
                        f"{i.invoice_number} — {i.customer_name}: {format_currency(i.outstanding_balance, cur)} ({i.overdue_days}d overdue, due {format_date(i.due_date)})"
                        for i in top_od
                    ],
                    next_action="Follow up starting with the largest/oldest invoice and set realistic expected collection dates to refine your forecast.",
                    target_page="invoices",
                )
            )
        else:
            breakdown.append({"factor": "Overdue Receivables", "impact": 0, "detail": "No overdue invoices"})

        # 2. Repeat late-payment patterns (strictly requires >= 2 late invoices!)
        repeat_late = [c for c in cust_analytics if c.repeat_late_pattern]
        if repeat_late:
            deduction = min(15, 5 * len(repeat_late))
            score -= deduction
            breakdown.append({"factor": "Repeat Late Payers", "impact": -deduction, "detail": f"{len(repeat_late)} customer(s) with 2+ late invoices"})
            insights.append(
                HealthInsight(
                    category="collection_risk",
                    severity="warning",
                    title=f"Repeat late-payment pattern ({len(repeat_late)} customer(s))",
                    what_happened="One or more customers have paid late or are overdue on 2 or more separate invoices.",
                    why_it_matters="Relying on nominal due dates for repeat late payers can overstate near-term cash availability.",
                    supporting_records=[
                        f"{c.customer_name}: {c.late_invoice_count} late invoice(s)"
                        + (f", avg {c.avg_days_past_due}d past due" if c.avg_days_past_due is not None else "")
                        for c in repeat_late[:5]
                    ],
                    next_action="Review these customers' payment timelines and check the Base Case (history-adjusted) scenario in Cash Flow.",
                    target_page="customers",
                )
            )

        # 3. Upcoming cash pressure (threshold breach or overdue payables)
        if fc30.threshold_breach_dates:
            deduction = 25
            score -= deduction
            first_breach = fc30.threshold_breach_dates[0]
            breakdown.append({"factor": "Cash Threshold Breach (30d)", "impact": -deduction, "detail": f"Drops below threshold on {format_date(first_breach)}"})
            outflow_refs = [
                f"{a.reference} ({a.counterparty}): {format_currency(a.amount, cur)} on {format_date(a.scheduled_date)}"
                for a in fc30.assumptions
                if a.included and a.direction == "outflow"
            ][:4]
            insights.append(
                HealthInsight(
                    category="cash_pressure",
                    severity="critical",
                    title=f"Projected cash dips below minimum on {format_date(first_breach)}",
                    what_happened=(
                        f"Your 30-day forecast falls below {format_currency(threshold, cur)} "
                        f"and hits a low of {format_currency(fc30.lowest_projected_cash, cur)} on {format_date(fc30.lowest_projected_date)}."
                    ),
                    why_it_matters="Crossing your minimum reserve raises the risk of delayed vendor payments or short-term cash crunches.",
                    supporting_records=outflow_refs or [f"Current cash: {format_currency(fc30.opening_cash, cur)}"],
                    next_action="Accelerate open collections or run a What-If scenario in Cash Flow to explore payment timing options.",
                    target_page="cash_flow",
                )
            )
        elif pay["total_overdue"] > ZERO:
            deduction = 15
            score -= deduction
            breakdown.append({"factor": "Overdue Payables", "impact": -deduction, "detail": f"{pay['overdue_count']} bill(s) past due"})
            insights.append(
                HealthInsight(
                    category="cash_pressure",
                    severity="warning",
                    title=f"Overdue obligations: {format_currency(pay['total_overdue'], cur)}",
                    what_happened=f"{pay['overdue_count']} unpaid bill(s) are past their due date.",
                    why_it_matters="Unsettled overdue payables are excluded from the forward cash line and could trigger late fees or service disruption.",
                    supporting_records=[
                        f"{p.description} ({p.supplier_name}): {format_currency(p.outstanding_balance, cur)}, due {format_date(p.due_date)}"
                        for p in pay["overdue_items"][:4]
                    ],
                    next_action="Confirm which overdue bills need immediate settlement and record payments once paid.",
                    target_page="payables",
                )
            )
        else:
            breakdown.append({"factor": "30-Day Cash Buffer", "impact": 0, "detail": "Above configured minimum threshold"})

        # 4. Customer concentration risk (>= 40% share when total receivables > 0 and >= 2 open customers)
        if len(rec["top_customers"]) >= 2 and rec["total_receivables"] > ZERO:
            top_c = rec["top_customers"][0]
            share = percent_of(top_c["outstanding"], rec["total_receivables"])
            if share >= Decimal("40.0"):
                deduction = 10 if share < Decimal("65.0") else 15
                score -= deduction
                breakdown.append({"factor": "Customer Concentration", "impact": -deduction, "detail": f"{top_c['customer_name']} holds {share}% of receivables"})
                insights.append(
                    HealthInsight(
                        category="concentration",
                        severity="warning" if share >= Decimal("55.0") else "info",
                        title=f"High customer concentration: {share}% with {top_c['customer_name']}",
                        what_happened=(
                            f"{top_c['customer_name']} accounts for {format_currency(top_c['outstanding'], cur)} "
                            f"({share}%) of your {format_currency(rec['total_receivables'], cur)} open receivables."
                        ),
                        why_it_matters="If a single customer delays payment, it disproportionately reduces your near-term cash flow.",
                        supporting_records=[
                            f"{c['customer_name']}: {format_currency(c['outstanding'], cur)} ({percent_of(c['outstanding'], rec['total_receivables'])}%)"
                            for c in rec["top_customers"][:4]
                        ],
                        next_action="Track this customer's due date closely and consider milestone billing or earlier reminders.",
                        target_page="customers",
                    )
                )

        # 5. Expense movement / category spike (current 30d vs prior 30d >= 20%)
        if comp["category_spikes"]:
            top_spike = comp["category_spikes"][0]
            deduction = 8
            score -= deduction
            breakdown.append({"factor": "Expense Spike", "impact": -deduction, "detail": f"{top_spike['category']} up {top_spike['increase_pct']}%"})
            insights.append(
                HealthInsight(
                    category="expense_movement",
                    severity="warning" if top_spike["increase_pct"] >= Decimal("50.0") else "info",
                    title=f"Spending increased in {top_spike['category']} (+{top_spike['increase_pct']}%)",
                    what_happened=(
                        f"Bills in '{top_spike['category']}' rose from {format_currency(top_spike['previous'], cur)} "
                        f"to {format_currency(top_spike['current'], cur)} over the last 30 days."
                    ),
                    why_it_matters="Unnoticed jumps in recurring or vendor categories reduce cash runway faster than expected.",
                    supporting_records=[
                        f"{s['category']}: {format_currency(s['previous'], cur)} → {format_currency(s['current'], cur)} (+{s['increase_pct']}%)"
                        for s in comp["category_spikes"][:4]
                    ],
                    next_action="Inspect bills inside this category to verify whether the increase is one-off or recurring.",
                    target_page="payables",
                )
            )

        # 6. Sales vs cash divergence (billed more than collected in last 30d)
        if comp["current_invoiced"] > ZERO and comp["current_inflows"] < (comp["current_invoiced"] * Decimal("0.5")):
            deduction = 10
            score -= deduction
            gap = to_decimal(comp["current_invoiced"] - comp["current_inflows"])
            breakdown.append({"factor": "Sales vs Cash Gap", "impact": -deduction, "detail": f"Invoiced {format_currency(comp['current_invoiced'], cur)} vs collected {format_currency(comp['current_inflows'], cur)}"})
            insights.append(
                HealthInsight(
                    category="sales_cash_gap",
                    severity="warning",
                    title="Strong invoicing, slower cash collection (last 30d)",
                    what_happened=(
                        f"You invoiced {format_currency(comp['current_invoiced'], cur)} in the last 30 days, "
                        f"while recorded cash inflows were {format_currency(comp['current_inflows'], cur)} "
                        f"(gap: {format_currency(gap, cur)})."
                    ),
                    why_it_matters="Healthy sales do not automatically cover immediate bills until customers actually pay.",
                    supporting_records=[
                        f"Last 30d invoiced: {format_currency(comp['current_invoiced'], cur)}",
                        f"Last 30d cash inflows: {format_currency(comp['current_inflows'], cur)}",
                    ],
                    next_action="Check payment terms and follow up on open invoices scheduled to settle soon.",
                    target_page="invoices",
                )
            )

        # 7. Data completeness (unscheduled payables or overdue invoices without expected date)
        unscheduled_count = sum(1 for a in fc30.assumptions if a.date_basis == "excluded_no_date")
        if unscheduled_count > 0:
            deduction = 5
            score -= deduction
            breakdown.append({"factor": "Forecast Completeness", "impact": -deduction, "detail": f"{unscheduled_count} payable(s) missing dates"})
            insights.append(
                HealthInsight(
                    category="data_quality",
                    severity="info",
                    title=f"{unscheduled_count} payable(s) missing due or expected dates",
                    what_happened="Some unpaid bills have neither a due date nor an expected payment date.",
                    why_it_matters="Without a date, those obligations are excluded from your 30/60/90-day forecast timeline.",
                    supporting_records=[
                        f"{a.reference}: {format_currency(a.amount, cur)}"
                        for a in fc30.assumptions
                        if a.date_basis == "excluded_no_date"
                    ][:4],
                    next_action="Open Payables & Expenses and assign a due date or expected payment date.",
                    target_page="payables",
                )
            )

        if not insights:
            insights.append(
                HealthInsight(
                    category="cash_pressure",
                    severity="positive",
                    title="Cash position looks healthy across current records",
                    what_happened="No overdue invoices, overdue payables, threshold breaches, or sharp expense spikes were detected.",
                    why_it_matters="Maintaining clean, dated records keeps your 30/60/90-day forecast reliable as new obligations arrive.",
                    supporting_records=[
                        f"Current cash: {format_currency(cash['current_cash'], cur)}",
                        f"30-day projected closing (est.): {format_currency(fc30.projected_closing_cash, cur)}",
                    ],
                    next_action="Continue keeping payment records and expected dates up to date.",
                    target_page="cash_flow",
                )
            )

        score = max(0, min(100, score))
        label = "Healthy" if score >= 80 else ("Watch" if score >= 55 else "At Risk")
        severity_order = {"critical": 0, "warning": 1, "info": 2, "positive": 3}
        insights.sort(key=lambda i: severity_order.get(i.severity, 9))

        return HealthReport(
            as_of=ref_date,
            score=score,
            score_label=label,
            score_breakdown=breakdown,
            insights=insights,
            comparison_30d=comp,
            has_sufficient_data=True,
        )
