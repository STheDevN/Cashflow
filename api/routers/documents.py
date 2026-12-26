"""Bulk PDF/image document AI extraction endpoint (human-in-the-loop review before save)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from api.deps import get_db, resolve_active_business
from api.serializers import dec_str, iso
from src.ai.document_extractor import extract_document_fields
from src.database.models import Business, User
from src.services.attachment_service import ALLOWED_EXTENSIONS

router = APIRouter()


@router.post("/extract")
async def extract_document(
    kind: str = Form(default="invoice"),  # invoice | bill
    file: UploadFile = File(...),
    ctx: tuple[User, Business] = Depends(resolve_active_business),
    db: Session = Depends(get_db),
):
    _user, biz = ctx
    if kind not in {"invoice", "bill"}:
        raise HTTPException(status_code=400, detail="kind must be 'invoice' or 'bill'.")
    raw = await file.read()
    fname = file.filename or "document.pdf"
    ext = "." + fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    mime = ALLOWED_EXTENSIONS.get(ext, file.content_type or "application/octet-stream")

    res = extract_document_fields(
        raw,
        fname,
        mime,
        doc_kind="invoice" if kind == "invoice" else "bill/expense",
        allow_external_ai=bool(biz.ai_consent_external),
    )
    return {
        "file_name": fname,
        "mime_type": mime,
        "kind": kind,
        "invoice_number": res.invoice_number,
        "counterparty_name": res.counterparty_name,
        "issue_date": iso(res.issue_date),
        "due_date": iso(res.due_date),
        "subtotal": dec_str(res.subtotal) if res.subtotal is not None else None,
        "tax_amount": dec_str(res.tax_amount) if res.tax_amount is not None else None,
        "total_amount": dec_str(res.total_amount) if res.total_amount is not None else None,
        "description": res.description,
        "notes": res.notes,
        "extractor_used": res.extractor_used,
        "warnings": res.warnings,
    }
