"""Payables, expenses, categories, payments, reversals, attachments, and CSV import endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import biz_as_of, get_db, resolve_active_business
from api.routers.parties import _serialize_preview
from api.serializers import dec_str, iso
from src.database.models import Business, User
from src.schemas.invoice import PaymentCreate
from src.schemas.payable import PayableCreate, PayableUpdate
from src.services.alert_service import AlertService
from src.services.attachment_service import AttachmentService
from src.services.csv_import_service import CSVImportService
from src.services.payables_service import PayablesService, build_payable_view
from src.services.payment_service import PaymentService

router = APIRouter()


class PayableCreateBody(PayableCreate):
    pay_full_now: bool = False
    payment_method: str = "Bank Transfer"


class CategoryCreateBody(BaseModel):
    name: str
    category_type: str = "expense"


def _serialize_pay_view(v) -> dict:
    return {
        "id": v.id,
        "description": v.description,
        "supplier_id": v.supplier_id,
        "supplier_name": v.supplier_name,
        "category_id": v.category_id,
        "category_name": v.category_name,
        "amount": dec_str(v.amount),
        "amount_paid": dec_str(v.amount_paid),
        "outstanding_balance": dec_str(v.outstanding_balance),
        "bill_date": iso(v.bill_date),
        "due_date": iso(v.due_date),
        "expected_payment_date": iso(v.expected_payment_date),
        "lifecycle_status": v.lifecycle_status,
        "display_status": v.display_status,
        "is_overdue": bool(v.is_overdue),
        "overdue_days": v.overdue_days,
        "notes": v.notes,
    }


@router.get("")
def list_payables(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    svc = PayablesService(db)
    views = svc.list_payable_views(user.id, biz.id, as_of=as_of)
    if search:
        s = search.strip().lower()
        views = [v for v in views if s in v.description.lower() or s in v.supplier_name.lower() or s in v.category_name.lower()]
    if status_filter and status_filter.lower() != "all":
        sf = status_filter.strip().lower()
        views = [v for v in views if sf in v.display_status.lower() or sf == v.lifecycle_status.lower()]

    summary = svc.get_summary(user.id, biz.id, window_days=biz.alert_window_days or 14, as_of=as_of)
    return {
        "currency": biz.base_currency,
        "summary": {
            "total_outstanding": dec_str(summary["total_outstanding"]),
            "total_overdue": dec_str(summary["total_overdue"]),
            "total_upcoming": dec_str(summary["total_upcoming"]),
            "total_paid": dec_str(summary["total_paid"]),
            "overdue_count": summary["overdue_count"],
            "upcoming_count": summary["upcoming_count"],
            "by_category": [
                {"category": k, "amount": dec_str(v)}
                for k, v in summary["by_category"].items()
            ],
        },
        "items": [_serialize_pay_view(v) for v in views],
    }


@router.get("/categories")
def list_categories(
    category_type: str = Query(default="expense"),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    cats = PayablesService(db).list_categories(user.id, biz.id, category_type=category_type)
    return {"items": [{"id": c.id, "name": c.name, "category_type": c.category_type, "is_default": c.is_default} for c in cats]}


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(
    body: CategoryCreateBody,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    c = PayablesService(db).create_category(user.id, biz.id, body.name, body.category_type)
    return {"id": c.id, "name": c.name, "category_type": c.category_type}


@router.get("/csv-template/{kind}")
def download_payable_csv_template(kind: str):
    if kind not in {"expenses", "payable_payments"}:
        raise HTTPException(status_code=400, detail="kind must be 'expenses' or 'payable_payments'.")
    return Response(
        content=CSVImportService.get_template(kind),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{kind}_template.csv"'},
    )


@router.get("/{payable_id}")
def get_payable_detail(
    payable_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    p = PayablesService(db).get_payable(user.id, biz.id, payable_id)
    atts = AttachmentService(db).list_attachments(user.id, biz.id, entity_type="payable", entity_id=payable_id)
    return {
        "payable": _serialize_pay_view(build_payable_view(p, as_of)),
        "payments": [
            {
                "id": pay.id,
                "amount": dec_str(pay.amount),
                "payment_date": iso(pay.payment_date),
                "payment_method": pay.payment_method,
                "reference": pay.reference,
                "notes": pay.notes,
                "is_reversed": bool(pay.is_reversed),
                "created_at": iso(pay.created_at),
            }
            for pay in sorted(p.payments, key=lambda x: x.payment_date, reverse=True)
        ],
        "attachments": [
            {"id": a.id, "file_name": a.file_name, "mime_type": a.mime_type, "file_size": a.file_size, "created_at": iso(a.created_at)}
            for a in atts
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_payable(
    body: PayableCreateBody,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    payload = PayableCreate(**body.model_dump(exclude={"pay_full_now", "payment_method"}))
    p = PayablesService(db).create_payable(user.id, biz.id, payload)
    if body.pay_full_now:
        PaymentService(db).record_payable_payment(
            user.id,
            biz.id,
            p.id,
            PaymentCreate(amount=p.amount, payment_date=p.bill_date, payment_method=body.payment_method),
        )
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return _serialize_pay_view(build_payable_view(PayablesService(db).get_payable(user.id, biz.id, p.id), biz_as_of(biz)))


@router.patch("/{payable_id}")
def update_payable(
    payable_id: str,
    body: PayableUpdate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    p = PayablesService(db).update_payable(user.id, biz.id, payable_id, body)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return _serialize_pay_view(build_payable_view(p, biz_as_of(biz)))


@router.post("/{payable_id}/cancel")
def cancel_payable(
    payable_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    PayablesService(db).cancel_payable(user.id, biz.id, payable_id)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"ok": True}


@router.post("/{payable_id}/payments", status_code=status.HTTP_201_CREATED)
def record_payable_payment(
    payable_id: str,
    body: PaymentCreate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    pay, cash_tx = PaymentService(db).record_payable_payment(user.id, biz.id, payable_id, body)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"payment_id": pay.id, "cash_transaction_id": cash_tx.id}


@router.post("/payments/{payment_id}/reverse")
def reverse_payable_payment(
    payment_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    PaymentService(db).reverse_payable_payment(user.id, biz.id, payment_id)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"ok": True}


@router.post("/{payable_id}/attachments", status_code=status.HTTP_201_CREATED)
async def upload_payable_attachment(
    payable_id: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    raw = await file.read()
    att = AttachmentService(db).save_attachment(
        user.id,
        biz.id,
        entity_type="payable",
        entity_id=payable_id,
        file_name=file.filename or "bill.pdf",
        file_bytes=raw,
    )
    return {"id": att.id, "file_name": att.file_name, "mime_type": att.mime_type, "file_size": att.file_size}


@router.post("/import/{kind}/preview")
async def preview_payable_csv(
    kind: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    raw = await file.read()
    svc = CSVImportService(db)
    if kind == "expenses":
        preview = svc.preview_expenses(user.id, biz.id, raw, file.filename or "expenses.csv")
    elif kind == "payable_payments":
        preview = svc.preview_payable_payments(user.id, biz.id, raw, file.filename or "payable_payments.csv")
    else:
        raise HTTPException(status_code=400, detail="kind must be 'expenses' or 'payable_payments'.")
    return _serialize_preview(preview)


@router.post("/import/{kind}/commit")
async def commit_payable_csv(
    kind: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    raw = await file.read()
    svc = CSVImportService(db)
    if kind == "expenses":
        preview = svc.preview_expenses(user.id, biz.id, raw, file.filename or "expenses.csv")
        res = svc.commit_expenses(user.id, biz.id, preview)
    elif kind == "payable_payments":
        preview = svc.preview_payable_payments(user.id, biz.id, raw, file.filename or "payable_payments.csv")
        res = svc.commit_payable_payments(user.id, biz.id, preview)
    else:
        raise HTTPException(status_code=400, detail="kind must be 'expenses' or 'payable_payments'.")
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return res
