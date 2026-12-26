"""Invoices, receivables aging, payments, reversals, attachments, and CSV import endpoints."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.deps import biz_as_of, get_db, resolve_active_business
from api.routers.parties import _serialize_preview
from api.serializers import dec_str, iso
from src.database.models import Business, User
from src.schemas.invoice import InvoiceCreate, InvoiceUpdate, PaymentCreate
from src.services.alert_service import AlertService
from src.services.attachment_service import AttachmentService
from src.services.csv_import_service import CSVImportService
from src.services.invoice_service import InvoiceService, compute_invoice_amounts
from src.services.payment_service import PaymentService
from src.services.receivables_service import ReceivablesService
from src.utils.money import to_decimal

router = APIRouter()


class InvoiceUpdateBody(InvoiceUpdate):
    confirm_unapplied_credit: bool = False


def _serialize_inv_view(v) -> dict:
    return {
        "id": v.id,
        "invoice_number": v.invoice_number,
        "customer_id": v.customer_id,
        "customer_name": v.customer_name,
        "issue_date": iso(v.issue_date),
        "due_date": iso(v.due_date),
        "expected_collection_date": iso(v.expected_collection_date),
        "currency": v.currency,
        "description": v.description,
        "subtotal": dec_str(v.subtotal),
        "tax_amount": dec_str(v.tax_amount),
        "total_amount": dec_str(v.total_amount),
        "amount_paid": dec_str(v.amount_paid),
        "outstanding_balance": dec_str(v.outstanding_balance),
        "unapplied_credit": dec_str(v.unapplied_credit),
        "lifecycle_status": v.lifecycle_status,
        "display_status": v.display_status,
        "is_overdue": bool(v.is_overdue),
        "overdue_days": v.overdue_days,
        "notes": v.notes,
    }


@router.get("")
def list_invoices(
    search: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    views = InvoiceService(db).list_invoice_views(user.id, biz.id, as_of=as_of)
    if search:
        s = search.strip().lower()
        views = [v for v in views if s in v.invoice_number.lower() or s in v.customer_name.lower() or s in (v.description or "").lower()]
    if status_filter and status_filter.lower() != "all":
        sf = status_filter.strip().lower()
        views = [v for v in views if sf in v.display_status.lower() or sf == v.lifecycle_status.lower()]

    rec = ReceivablesService(db).get_summary(user.id, biz.id, as_of=as_of)
    return {
        "currency": biz.base_currency,
        "summary": {
            "total_receivables": dec_str(rec["total_receivables"]),
            "overdue_receivables": dec_str(rec["overdue_receivables"]),
            "total_paid": dec_str(rec["total_paid"]),
            "active_count": rec["active_count"],
            "overdue_count": rec["overdue_count"],
            "aging_buckets": {k: dec_str(v) for k, v in rec["aging_buckets"].items()},
            "top_customers": [
                {
                    "customer_id": c["customer_id"],
                    "customer_name": c["customer_name"],
                    "outstanding": dec_str(c["outstanding"]),
                    "overdue": dec_str(c["overdue"]),
                    "invoice_count": c["invoice_count"],
                }
                for c in rec["top_customers"][:6]
            ],
        },
        "items": [_serialize_inv_view(v) for v in views],
    }


@router.get("/csv-template/{kind}")
def download_invoice_csv_template(kind: str):
    if kind not in {"invoices", "invoice_payments"}:
        raise HTTPException(status_code=400, detail="kind must be 'invoices' or 'invoice_payments'.")
    return Response(
        content=CSVImportService.get_template(kind),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{kind}_template.csv"'},
    )


@router.get("/{invoice_id}")
def get_invoice_detail(
    invoice_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    inv = InvoiceService(db).get_invoice(user.id, biz.id, invoice_id)
    view = InvoiceService(db).get_invoice_view(user.id, biz.id, invoice_id, as_of=as_of)
    atts = AttachmentService(db).list_attachments(user.id, biz.id, entity_type="invoice", entity_id=invoice_id)
    return {
        "invoice": _serialize_inv_view(view),
        "payments": [
            {
                "id": p.id,
                "amount": dec_str(p.amount),
                "payment_date": iso(p.payment_date),
                "payment_method": p.payment_method,
                "reference": p.reference,
                "notes": p.notes,
                "is_reversed": bool(p.is_reversed),
                "created_at": iso(p.created_at),
            }
            for p in sorted(inv.payments, key=lambda x: x.payment_date, reverse=True)
        ],
        "attachments": [
            {
                "id": a.id,
                "file_name": a.file_name,
                "mime_type": a.mime_type,
                "file_size": a.file_size,
                "created_at": iso(a.created_at),
            }
            for a in atts
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_invoice(
    body: InvoiceCreate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    inv = InvoiceService(db).create_invoice(user.id, biz.id, body)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return _serialize_inv_view(InvoiceService(db).get_invoice_view(user.id, biz.id, inv.id, as_of=biz_as_of(biz)))


@router.patch("/{invoice_id}")
def update_invoice(
    invoice_id: str,
    body: InvoiceUpdateBody,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    inv = InvoiceService(db).get_invoice(user.id, biz.id, invoice_id)
    paid, _, _ = compute_invoice_amounts(inv)
    new_sub = to_decimal(body.subtotal) if body.subtotal is not None else to_decimal(inv.subtotal)
    new_tax = to_decimal(body.tax_amount) if body.tax_amount is not None else to_decimal(inv.tax_amount)
    new_total = to_decimal(new_sub + new_tax)
    if new_total < paid and not body.confirm_unapplied_credit:
        credit = to_decimal(paid - new_total)
        raise HTTPException(
            status_code=409,
            detail=(
                f"New total ({new_total:.2f}) is below recorded payments ({paid:.2f}), "
                f"which creates {credit:.2f} unapplied credit. Set confirm_unapplied_credit=true to proceed."
            ),
        )
    update_payload = InvoiceUpdate(**body.model_dump(exclude={"confirm_unapplied_credit"}, exclude_unset=True))
    InvoiceService(db).update_invoice(user.id, biz.id, invoice_id, update_payload)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return _serialize_inv_view(InvoiceService(db).get_invoice_view(user.id, biz.id, invoice_id, as_of=biz_as_of(biz)))


@router.post("/{invoice_id}/issue")
def issue_invoice(
    invoice_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    InvoiceService(db).issue_invoice(user.id, biz.id, invoice_id)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"ok": True}


@router.post("/{invoice_id}/cancel")
def cancel_invoice(
    invoice_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    InvoiceService(db).cancel_invoice(user.id, biz.id, invoice_id)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"ok": True}


@router.post("/{invoice_id}/payments", status_code=status.HTTP_201_CREATED)
def record_invoice_payment(
    invoice_id: str,
    body: PaymentCreate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    payment, cash_tx = PaymentService(db).record_invoice_payment(user.id, biz.id, invoice_id, body)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"payment_id": payment.id, "cash_transaction_id": cash_tx.id}


@router.post("/payments/{payment_id}/reverse")
def reverse_invoice_payment(
    payment_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    PaymentService(db).reverse_invoice_payment(user.id, biz.id, payment_id)
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return {"ok": True}


@router.post("/{invoice_id}/attachments", status_code=status.HTTP_201_CREATED)
async def upload_invoice_attachment(
    invoice_id: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    raw = await file.read()
    att = AttachmentService(db).save_attachment(
        user.id,
        biz.id,
        entity_type="invoice",
        entity_id=invoice_id,
        file_name=file.filename or "invoice.pdf",
        file_bytes=raw,
    )
    return {"id": att.id, "file_name": att.file_name, "mime_type": att.mime_type, "file_size": att.file_size}


@router.get("/attachments/{attachment_id}")
def download_invoice_attachment(
    attachment_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    att, raw = AttachmentService(db).get_attachment_bytes(user.id, biz.id, attachment_id)
    return Response(
        content=raw,
        media_type=att.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{att.file_name}"'},
    )


@router.delete("/attachments/{attachment_id}")
def delete_invoice_attachment(
    attachment_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    AttachmentService(db).delete_attachment(user.id, biz.id, attachment_id)
    return {"ok": True}


@router.post("/import/{kind}/preview")
async def preview_invoice_csv(
    kind: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    raw = await file.read()
    svc = CSVImportService(db)
    if kind == "invoices":
        preview = svc.preview_invoices(user.id, biz.id, raw, file.filename or "invoices.csv")
    elif kind == "invoice_payments":
        preview = svc.preview_invoice_payments(user.id, biz.id, raw, file.filename or "invoice_payments.csv")
    else:
        raise HTTPException(status_code=400, detail="kind must be 'invoices' or 'invoice_payments'.")
    return _serialize_preview(preview)


@router.post("/import/{kind}/commit")
async def commit_invoice_csv(
    kind: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    raw = await file.read()
    svc = CSVImportService(db)
    if kind == "invoices":
        preview = svc.preview_invoices(user.id, biz.id, raw, file.filename or "invoices.csv")
        res = svc.commit_invoices(user.id, biz.id, preview)
    elif kind == "invoice_payments":
        preview = svc.preview_invoice_payments(user.id, biz.id, raw, file.filename or "invoice_payments.csv")
        res = svc.commit_invoice_payments(user.id, biz.id, preview)
    else:
        raise HTTPException(status_code=400, detail="kind must be 'invoices' or 'invoice_payments'.")
    AlertService(db).sync_alerts(user.id, biz.id, as_of=biz_as_of(biz))
    return res
