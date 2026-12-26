"""Customers & Suppliers CRUD, analytics, linked records, and CSV import endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from api.deps import biz_as_of, get_db, resolve_active_business
from api.serializers import dec_str, iso
from src.database.models import Business, User
from src.database.read_cache import read_cache_scope
from src.schemas.party import PartyCreate, PartyUpdate
from src.services.analytics_service import AnalyticsService
from src.services.csv_import_service import CSVImportService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.supplier_service import SupplierService

router = APIRouter()


def _serialize_preview(p) -> dict:
    return {
        "record_type": p.record_type,
        "file_name": p.file_name,
        "total_rows": len(p.rows),
        "valid_count": p.valid_count,
        "duplicate_count": p.duplicate_count,
        "error_count": p.error_count,
        "header_errors": p.header_errors,
        "rows": [
            {
                "row_number": r.row_number,
                "status": r.status,
                "message": r.message,
                "raw": r.raw,
            }
            for r in p.rows[:100]
        ],
    }


# --- Customers ---

@router.get("/customers")
def list_customers(
    include_archived: bool = Query(default=False),
    search: str | None = Query(default=None),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    with read_cache_scope(db):
        customers = CustomerService(db).list_customers(
            user.id, biz.id, include_archived=include_archived, search=search
        )
        analytics = {
            a.customer_id: a
            for a in AnalyticsService(db).get_customer_analytics(
                user.id, biz.id, include_archived=True, as_of=as_of
            )
        }
    items = []
    for c in customers:
        a = analytics.get(c.id)
        items.append(
            {
                "id": c.id,
                "name": c.name,
                "email": c.email,
                "phone": c.phone,
                "address": c.address,
                "notes": c.notes,
                "archived_at": iso(c.archived_at),
                "total_invoiced": dec_str(a.total_invoiced) if a else "0.00",
                "total_collected": dec_str(a.total_collected) if a else "0.00",
                "outstanding": dec_str(a.outstanding) if a else "0.00",
                "overdue": dec_str(a.overdue) if a else "0.00",
                "invoice_count": a.invoice_count if a else 0,
                "overdue_invoice_count": a.overdue_invoice_count if a else 0,
                "paid_invoice_count": a.paid_invoice_count if a else 0,
                "late_invoice_count": a.late_invoice_count if a else 0,
                "avg_days_to_pay": a.avg_days_to_pay if a else None,
                "avg_days_past_due": a.avg_days_past_due if a else None,
                "repeat_late_pattern": bool(a.repeat_late_pattern) if a else False,
                "share_of_receivables_pct": dec_str(a.share_of_receivables_pct) if a else "0.00",
            }
        )
    return {"items": items, "currency": biz.base_currency}


@router.get("/customers/{customer_id}")
def get_customer_detail(
    customer_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    c = CustomerService(db).get_customer(user.id, biz.id, customer_id)
    invs = [
        v
        for v in InvoiceService(db).list_invoice_views(user.id, biz.id, as_of=as_of)
        if v.customer_id == customer_id
    ]
    return {
        "customer": {
            "id": c.id,
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "address": c.address,
            "notes": c.notes,
            "archived_at": iso(c.archived_at),
        },
        "invoices": [
            {
                "id": v.id,
                "invoice_number": v.invoice_number,
                "issue_date": iso(v.issue_date),
                "due_date": iso(v.due_date),
                "total_amount": dec_str(v.total_amount),
                "amount_paid": dec_str(v.amount_paid),
                "outstanding_balance": dec_str(v.outstanding_balance),
                "status": v.display_status,
            }
            for v in invs
        ],
    }


@router.post("/customers", status_code=status.HTTP_201_CREATED)
def create_customer(
    body: PartyCreate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    c = CustomerService(db).create_customer(user.id, biz.id, body)
    return {"id": c.id, "name": c.name}


@router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: str,
    body: PartyUpdate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    c = CustomerService(db).update_customer(user.id, biz.id, customer_id, body)
    return {"id": c.id, "name": c.name}


@router.post("/customers/{customer_id}/archive")
def archive_customer(
    customer_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    CustomerService(db).archive_customer(user.id, biz.id, customer_id)
    return {"ok": True}


@router.post("/customers/{customer_id}/restore")
def restore_customer(
    customer_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    CustomerService(db).restore_customer(user.id, biz.id, customer_id)
    return {"ok": True}


# --- Suppliers ---

@router.get("/suppliers")
def list_suppliers(
    include_archived: bool = Query(default=False),
    search: str | None = Query(default=None),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    with read_cache_scope(db):
        suppliers = SupplierService(db).list_suppliers(
            user.id, biz.id, include_archived=include_archived, search=search
        )
        analytics = {
            a.supplier_id: a
            for a in AnalyticsService(db).get_supplier_analytics(
                user.id, biz.id, include_archived=True, as_of=as_of
            )
        }
    items = []
    for s in suppliers:
        a = analytics.get(s.id)
        items.append(
            {
                "id": s.id,
                "name": s.name,
                "email": s.email,
                "phone": s.phone,
                "address": s.address,
                "notes": s.notes,
                "archived_at": iso(s.archived_at),
                "total_billed": dec_str(a.total_billed) if a else "0.00",
                "total_paid": dec_str(a.total_paid) if a else "0.00",
                "outstanding": dec_str(a.outstanding) if a else "0.00",
                "bill_count": a.bill_count if a else 0,
                "last_30d_spend": dec_str(a.last_30d_spend) if a else "0.00",
                "prior_30d_spend": dec_str(a.prior_30d_spend) if a else "0.00",
                "spend_change_pct": dec_str(a.spend_change_pct) if a and a.spend_change_pct is not None else None,
                "share_of_spend_pct": dec_str(a.share_of_spend_pct) if a else "0.00",
            }
        )
    return {"items": items, "currency": biz.base_currency}


@router.get("/suppliers/{supplier_id}")
def get_supplier_detail(
    supplier_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    as_of = biz_as_of(biz)
    s = SupplierService(db).get_supplier(user.id, biz.id, supplier_id)
    bills = [
        v
        for v in PayablesService(db).list_payable_views(user.id, biz.id, as_of=as_of)
        if v.supplier_id == supplier_id
    ]
    return {
        "supplier": {
            "id": s.id,
            "name": s.name,
            "email": s.email,
            "phone": s.phone,
            "address": s.address,
            "notes": s.notes,
            "archived_at": iso(s.archived_at),
        },
        "payables": [
            {
                "id": v.id,
                "description": v.description,
                "bill_date": iso(v.bill_date),
                "due_date": iso(v.due_date),
                "amount": dec_str(v.amount),
                "amount_paid": dec_str(v.amount_paid),
                "outstanding_balance": dec_str(v.outstanding_balance),
                "status": v.display_status,
            }
            for v in bills
        ],
    }


@router.post("/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier(
    body: PartyCreate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    s = SupplierService(db).create_supplier(user.id, biz.id, body)
    return {"id": s.id, "name": s.name}


@router.patch("/suppliers/{supplier_id}")
def update_supplier(
    supplier_id: str,
    body: PartyUpdate,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    s = SupplierService(db).update_supplier(user.id, biz.id, supplier_id, body)
    return {"id": s.id, "name": s.name}


@router.post("/suppliers/{supplier_id}/archive")
def archive_supplier(
    supplier_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    SupplierService(db).archive_supplier(user.id, biz.id, supplier_id)
    return {"ok": True}


@router.post("/suppliers/{supplier_id}/restore")
def restore_supplier(
    supplier_id: str,
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    SupplierService(db).restore_supplier(user.id, biz.id, supplier_id)
    return {"ok": True}


# --- Party CSV templates & import ---

@router.get("/csv-template/{party_type}")
def download_party_template(party_type: str):
    if party_type not in {"customers", "suppliers"}:
        raise HTTPException(status_code=400, detail="party_type must be 'customers' or 'suppliers'.")
    data = CSVImportService.get_template(party_type)
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{party_type}_template.csv"'},
    )


@router.post("/{party_type}/import/preview")
async def preview_party_csv(
    party_type: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    if party_type not in {"customers", "suppliers"}:
        raise HTTPException(status_code=400, detail="party_type must be 'customers' or 'suppliers'.")
    raw = await file.read()
    preview = CSVImportService(db).preview_parties(
        user.id, biz.id, raw, file.filename or f"{party_type}.csv", party_type=party_type
    )
    return _serialize_preview(preview)


@router.post("/{party_type}/import/commit")
async def commit_party_csv(
    party_type: str,
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    user, biz = ctx
    if party_type not in {"customers", "suppliers"}:
        raise HTTPException(status_code=400, detail="party_type must be 'customers' or 'suppliers'.")
    raw = await file.read()
    svc = CSVImportService(db)
    preview = svc.preview_parties(
        user.id, biz.id, raw, file.filename or f"{party_type}.csv", party_type=party_type
    )
    result = svc.commit_parties(user.id, biz.id, preview)
    return result
