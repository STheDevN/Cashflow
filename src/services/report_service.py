"""Reporting, CSV export, printable HTML summary, and full data export service (PRD Section 8.10)."""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from html import escape

from sqlalchemy.orm import Session

from src.database.repositories import BusinessRepository, assert_workspace_access
from src.services.cashflow_service import CashFlowService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.receivables_service import ReceivablesService
from src.utils.dates import format_date, today_in_timezone
from src.utils.money import ZERO, format_currency, to_decimal
from src.utils.security import sanitize_csv_cell


def rows_to_csv_bytes(headers: list[str], rows: list[list]) -> bytes:
    """Serialize rows to UTF-8 CSV bytes with spreadsheet formula-injection protection."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue().encode("utf-8-sig")


class ReportService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.businesses = BusinessRepository(db)
        self.cashflow = CashFlowService(db)
        self.invoices = InvoiceService(db)
        self.receivables = ReceivablesService(db)
        self.payables = PayablesService(db)

    def cash_flow_summary(
        self,
        user_id: str,
        business_id: str,
        start_date: date,
        end_date: date,
    ) -> dict:
        return self.cashflow.get_period_summary(user_id, business_id, start_date, end_date)

    def receivables_summary(
        self,
        user_id: str,
        business_id: str,
        start_date: date,
        end_date: date,
    ) -> dict:
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        as_of = today_in_timezone(biz.timezone if biz else "Asia/Kolkata")
        all_views = self.invoices.list_invoice_views(user_id, business_id, as_of=as_of)
        filtered = [v for v in all_views if start_date <= v.issue_date <= end_date]
        active = [v for v in filtered if v.lifecycle_status == "issued"]

        total_invoiced = to_decimal(sum((v.total_amount for v in active), ZERO))
        total_paid = to_decimal(sum((v.amount_paid for v in active), ZERO))
        total_outstanding = to_decimal(sum((v.outstanding_balance for v in active), ZERO))
        total_overdue = to_decimal(sum((v.outstanding_balance for v in active if v.is_overdue), ZERO))

        return {
            "start_date": start_date,
            "end_date": end_date,
            "total_invoiced": total_invoiced,
            "total_paid": total_paid,
            "total_outstanding": total_outstanding,
            "total_overdue": total_overdue,
            "items": filtered,
        }

    def payables_summary(
        self,
        user_id: str,
        business_id: str,
        start_date: date,
        end_date: date,
    ) -> dict:
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        as_of = today_in_timezone(biz.timezone if biz else "Asia/Kolkata")
        all_views = self.payables.list_payable_views(user_id, business_id, as_of=as_of)
        filtered = [v for v in all_views if start_date <= v.bill_date <= end_date]
        active = [v for v in filtered if v.lifecycle_status != "cancelled"]

        total_billed = to_decimal(sum((v.amount for v in active), ZERO))
        total_paid = to_decimal(sum((v.amount_paid for v in active), ZERO))
        total_outstanding = to_decimal(sum((v.outstanding_balance for v in active), ZERO))
        total_overdue = to_decimal(sum((v.outstanding_balance for v in active if v.is_overdue), ZERO))

        by_category: dict[str, Decimal] = {}
        for v in active:
            by_category[v.category_name] = to_decimal(by_category.get(v.category_name, ZERO) + v.amount)

        return {
            "start_date": start_date,
            "end_date": end_date,
            "total_billed": total_billed,
            "total_paid": total_paid,
            "total_outstanding": total_outstanding,
            "total_overdue": total_overdue,
            "by_category": dict(sorted(by_category.items(), key=lambda kv: kv[1], reverse=True)),
            "items": filtered,
        }

    def build_printable_html(
        self,
        user_id: str,
        business_id: str,
        start_date: date,
        end_date: date,
    ) -> bytes:
        """Build a clean printable HTML executive summary (save/print to PDF from browser)."""
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.businesses.get_by_id(business_id)
        assert biz is not None
        currency = biz.base_currency
        generated_on = today_in_timezone(biz.timezone)

        cf = self.cash_flow_summary(user_id, business_id, start_date, end_date)
        rec = self.receivables_summary(user_id, business_id, start_date, end_date)
        pay = self.payables_summary(user_id, business_id, start_date, end_date)

        cat_rows = "".join(
            f"<tr><td>{escape(cat)}</td><td style='text-align:right'>{escape(format_currency(amt, currency))}</td></tr>"
            for cat, amt in pay["by_category"].items()
        ) or "<tr><td colspan='2'>No expenses in this period.</td></tr>"

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{escape(biz.name)} — CashFlow IQ Summary</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; color: #0f172a; max-width: 820px; margin: 2rem auto; padding: 0 1.5rem; }}
  h1 {{ margin-bottom: 0.25rem; }}
  .meta {{ color: #64748b; font-size: 0.9rem; margin-bottom: 1.5rem; }}
  .grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 0.75rem; margin-bottom: 1.5rem; }}
  .card {{ border: 1px solid #e2e8f0; border-radius: 8px; padding: 0.75rem; }}
  .label {{ font-size: 0.75rem; color: #64748b; text-transform: uppercase; }}
  .val {{ font-size: 1.05rem; font-weight: 700; margin-top: 0.25rem; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 0.5rem; }}
  th, td {{ border-bottom: 1px solid #e2e8f0; padding: 0.5rem; text-align: left; font-size: 0.9rem; }}
  th {{ background: #f8fafc; }}
  .footer {{ margin-top: 2rem; font-size: 0.8rem; color: #64748b; border-top: 1px solid #e2e8f0; padding-top: 0.75rem; }}
  @media print {{ .no-print {{ display: none; }} }}
</style>
</head>
<body>
  <div class="no-print" style="margin-bottom:1rem;">
    <button onclick="window.print()">Print / Save as PDF</button>
  </div>
  <h1>{escape(biz.name)} — Financial Summary</h1>
  <div class="meta">Period: {format_date(start_date)} to {format_date(end_date)} · Currency: {escape(currency)} · Generated: {format_date(generated_on)}</div>

  <h2>Cash Flow Summary</h2>
  <div class="grid">
    <div class="card"><div class="label">Opening Cash</div><div class="val">{escape(format_currency(cf['opening_cash'], currency))}</div></div>
    <div class="card"><div class="label">Inflows</div><div class="val">{escape(format_currency(cf['inflows'], currency))}</div></div>
    <div class="card"><div class="label">Outflows</div><div class="val">{escape(format_currency(cf['outflows'], currency))}</div></div>
    <div class="card"><div class="label">Adjustments</div><div class="val">{escape(format_currency(cf['adjustments'], currency))}</div></div>
    <div class="card"><div class="label">Closing Cash</div><div class="val">{escape(format_currency(cf['closing_cash'], currency))}</div></div>
  </div>

  <h2>Receivables Summary</h2>
  <table>
    <tr><th>Metric</th><th style="text-align:right">Amount</th></tr>
    <tr><td>Total Invoiced (Active)</td><td style="text-align:right">{escape(format_currency(rec['total_invoiced'], currency))}</td></tr>
    <tr><td>Amount Collected</td><td style="text-align:right">{escape(format_currency(rec['total_paid'], currency))}</td></tr>
    <tr><td>Outstanding Receivables</td><td style="text-align:right">{escape(format_currency(rec['total_outstanding'], currency))}</td></tr>
    <tr><td>Overdue Receivables</td><td style="text-align:right">{escape(format_currency(rec['total_overdue'], currency))}</td></tr>
  </table>

  <h2>Payables & Expenses by Category</h2>
  <table>
    <tr><th>Category</th><th style="text-align:right">Total Amount</th></tr>
    {cat_rows}
  </table>

  <div class="footer">
    Generated by CashFlow IQ. Operational visibility summary only — not a statutory tax filing or audited financial statement.
  </div>
</body>
</html>"""
        return html.encode("utf-8")
