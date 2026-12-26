"""Date-filtered financial reports, formula-safe CSV exports, and printable HTML/PDF summary."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from api.deps import get_db, resolve_active_business
from api.serializers import dec_str, iso
from src.database.models import Business, User
from src.services.report_service import ReportService, rows_to_csv_bytes

router = APIRouter()


@router.get("/summary")
def get_report_summary(
    start_date: date = Query(...),
    end_date: date = Query(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    if start_date > end_date:
        raise HTTPException(status_code=400, detail="start_date cannot be after end_date.")
    svc = ReportService(db)
    cf = svc.cash_flow_summary(user.id, biz.id, start_date, end_date)
    rec = svc.receivables_summary(user.id, biz.id, start_date, end_date)
    pay = svc.payables_summary(user.id, biz.id, start_date, end_date)
    return {
        "currency": biz.base_currency,
        "start_date": iso(start_date),
        "end_date": iso(end_date),
        "cash_flow": {
            "opening_cash": dec_str(cf.get("opening_cash", 0)),
            "inflows": dec_str(cf["inflows"]),
            "outflows": dec_str(cf["outflows"]),
            "adjustments": dec_str(cf.get("adjustments", 0)),
            "net_movement": dec_str(cf["net_movement"]),
            "closing_cash": dec_str(cf.get("closing_cash", 0)),
        },
        "receivables": {
            "total_invoiced": dec_str(rec["total_invoiced"]),
            "total_paid": dec_str(rec["total_paid"]),
            "total_outstanding": dec_str(rec["total_outstanding"]),
            "total_overdue": dec_str(rec["total_overdue"]),
            "items": [
                {
                    "invoice_number": v.invoice_number,
                    "customer_name": v.customer_name,
                    "issue_date": iso(v.issue_date),
                    "due_date": iso(v.due_date),
                    "total_amount": dec_str(v.total_amount),
                    "amount_paid": dec_str(v.amount_paid),
                    "outstanding_balance": dec_str(v.outstanding_balance),
                    "status": v.display_status,
                }
                for v in rec["items"]
            ],
        },
        "payables": {
            "total_billed": dec_str(pay["total_billed"]),
            "total_paid": dec_str(pay["total_paid"]),
            "total_outstanding": dec_str(pay["total_outstanding"]),
            "total_overdue": dec_str(pay["total_overdue"]),
            "by_category": [{"category": k, "amount": dec_str(v)} for k, v in pay["by_category"].items()],
            "items": [
                {
                    "description": v.description,
                    "supplier_name": v.supplier_name,
                    "category_name": v.category_name,
                    "bill_date": iso(v.bill_date),
                    "due_date": iso(v.due_date),
                    "amount": dec_str(v.amount),
                    "amount_paid": dec_str(v.amount_paid),
                    "outstanding_balance": dec_str(v.outstanding_balance),
                    "status": v.display_status,
                }
                for v in pay["items"]
            ],
        },
    }


@router.get("/export/csv/{report_type}")
def export_csv(
    report_type: str,
    start_date: date = Query(...),
    end_date: date = Query(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    svc = ReportService(db)
    if report_type == "receivables":
        rec = svc.receivables_summary(user.id, biz.id, start_date, end_date)
        data = rows_to_csv_bytes(
            ["Invoice #", "Customer", "Issue Date", "Due Date", "Total", "Paid", "Outstanding", "Status"],
            [
                [v.invoice_number, v.customer_name, str(v.issue_date), str(v.due_date), str(v.total_amount), str(v.amount_paid), str(v.outstanding_balance), v.display_status]
                for v in rec["items"]
            ],
        )
    elif report_type == "payables":
        pay = svc.payables_summary(user.id, biz.id, start_date, end_date)
        data = rows_to_csv_bytes(
            ["Description", "Supplier", "Category", "Bill Date", "Due Date", "Amount", "Paid", "Outstanding", "Status"],
            [
                [v.description, v.supplier_name, v.category_name, str(v.bill_date), str(v.due_date or ""), str(v.amount), str(v.amount_paid), str(v.outstanding_balance), v.display_status]
                for v in pay["items"]
            ],
        )
    elif report_type == "cash_flow":
        cf = svc.cash_flow_summary(user.id, biz.id, start_date, end_date)
        data = rows_to_csv_bytes(
            ["Metric", "Amount"],
            [
                ["Opening Cash", str(cf.get("opening_cash", 0))],
                ["Inflows", str(cf["inflows"])],
                ["Outflows", str(cf["outflows"])],
                ["Adjustments", str(cf.get("adjustments", 0))],
                ["Net Movement", str(cf["net_movement"])],
                ["Closing Cash", str(cf.get("closing_cash", 0))],
            ],
        )
    else:
        raise HTTPException(status_code=400, detail="report_type must be 'receivables', 'payables', or 'cash_flow'.")
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="cashflow_iq_{report_type}_{start_date}_{end_date}.csv"'},
    )


@router.get("/export/html")
def export_html(
    start_date: date = Query(...),
    end_date: date = Query(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    html_bytes = ReportService(db).build_printable_html(user.id, biz.id, start_date, end_date)
    return Response(
        content=html_bytes,
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="cashflow_iq_summary_{start_date}_{end_date}.html"'},
    )
