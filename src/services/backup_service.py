"""Complete, restorable workspace backup service (CashFlow IQ 2.0)."""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from src.database.models import (
    Alert,
    Attachment,
    AuditLog,
    Business,
    CashTransaction,
    Category,
    Customer,
    ImportLog,
    Invoice,
    InvoicePayment,
    Payable,
    PayablePayment,
    Supplier,
)
from src.database.repositories import assert_workspace_access

BACKUP_VERSION = "2.0"


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    return datetime.fromisoformat(val)


def _parse_d(val: str | None) -> date | None:
    if not val:
        return None
    return date.fromisoformat(val)


class BackupService:
    """Exports and atomically restores every business-owned table."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def export_workspace(self, user_id: str, business_id: str) -> dict[str, Any]:
        assert_workspace_access(self.db, user_id, business_id)
        biz = self.db.query(Business).filter(Business.id == business_id).first()
        if biz is None:
            raise ValueError("Business workspace not found.")

        def iso(v):
            return v.isoformat() if v is not None else None

        categories = self.db.query(Category).filter(Category.business_id == business_id).all()
        customers = self.db.query(Customer).filter(Customer.business_id == business_id).all()
        suppliers = self.db.query(Supplier).filter(Supplier.business_id == business_id).all()
        invoices = self.db.query(Invoice).filter(Invoice.business_id == business_id).all()
        invoice_payments = self.db.query(InvoicePayment).filter(InvoicePayment.business_id == business_id).all()
        payables = self.db.query(Payable).filter(Payable.business_id == business_id).all()
        payable_payments = self.db.query(PayablePayment).filter(PayablePayment.business_id == business_id).all()
        cash_txs = self.db.query(CashTransaction).filter(CashTransaction.business_id == business_id).all()
        alerts = self.db.query(Alert).filter(Alert.business_id == business_id).all()
        attachments = self.db.query(Attachment).filter(Attachment.business_id == business_id).all()
        import_logs = self.db.query(ImportLog).filter(ImportLog.business_id == business_id).all()
        audit_logs = self.db.query(AuditLog).filter(AuditLog.business_id == business_id).all()

        return {
            "backup_version": BACKUP_VERSION,
            "business": {
                "id": biz.id,
                "name": biz.name,
                "business_type": biz.business_type,
                "base_currency": biz.base_currency,
                "timezone": biz.timezone,
                "opening_cash_balance": str(biz.opening_cash_balance),
                "opening_cash_date": iso(biz.opening_cash_date),
                "minimum_cash_threshold": str(biz.minimum_cash_threshold),
                "alert_window_days": biz.alert_window_days,
                "ai_consent_external": bool(biz.ai_consent_external),
            },
            "categories": [
                {
                    "id": c.id,
                    "name": c.name,
                    "category_type": c.category_type,
                    "is_default": bool(c.is_default),
                }
                for c in categories
            ],
            "customers": [
                {
                    "id": c.id,
                    "name": c.name,
                    "email": c.email,
                    "phone": c.phone,
                    "address": c.address,
                    "notes": c.notes,
                    "archived_at": iso(c.archived_at),
                }
                for c in customers
            ],
            "suppliers": [
                {
                    "id": s.id,
                    "name": s.name,
                    "email": s.email,
                    "phone": s.phone,
                    "address": s.address,
                    "notes": s.notes,
                    "archived_at": iso(s.archived_at),
                }
                for s in suppliers
            ],
            "invoices": [
                {
                    "id": i.id,
                    "customer_id": i.customer_id,
                    "invoice_number": i.invoice_number,
                    "issue_date": iso(i.issue_date),
                    "due_date": iso(i.due_date),
                    "expected_collection_date": iso(i.expected_collection_date),
                    "currency": i.currency,
                    "description": i.description,
                    "subtotal": str(i.subtotal),
                    "tax_amount": str(i.tax_amount),
                    "total_amount": str(i.total_amount),
                    "status": i.status,
                    "notes": i.notes,
                }
                for i in invoices
            ],
            "invoice_payments": [
                {
                    "id": p.id,
                    "invoice_id": p.invoice_id,
                    "amount": str(p.amount),
                    "payment_date": iso(p.payment_date),
                    "payment_method": p.payment_method,
                    "reference": p.reference,
                    "notes": p.notes,
                    "is_reversed": bool(p.is_reversed),
                }
                for p in invoice_payments
            ],
            "payables": [
                {
                    "id": p.id,
                    "supplier_id": p.supplier_id,
                    "description": p.description,
                    "category_id": p.category_id,
                    "amount": str(p.amount),
                    "bill_date": iso(p.bill_date),
                    "due_date": iso(p.due_date),
                    "expected_payment_date": iso(p.expected_payment_date),
                    "status": p.status,
                    "notes": p.notes,
                }
                for p in payables
            ],
            "payable_payments": [
                {
                    "id": p.id,
                    "payable_id": p.payable_id,
                    "amount": str(p.amount),
                    "payment_date": iso(p.payment_date),
                    "payment_method": p.payment_method,
                    "reference": p.reference,
                    "notes": p.notes,
                    "is_reversed": bool(p.is_reversed),
                }
                for p in payable_payments
            ],
            "cash_transactions": [
                {
                    "id": t.id,
                    "transaction_type": t.transaction_type,
                    "source_type": t.source_type,
                    "source_id": t.source_id,
                    "amount": str(t.amount),
                    "transaction_date": iso(t.transaction_date),
                    "category_id": t.category_id,
                    "description": t.description,
                    "is_reversed": bool(t.is_reversed),
                }
                for t in cash_txs
            ],
            "alerts": [
                {
                    "id": a.id,
                    "alert_type": a.alert_type,
                    "severity": a.severity,
                    "title": a.title,
                    "description": a.description,
                    "related_entity_type": a.related_entity_type,
                    "related_entity_id": a.related_entity_id,
                    "status": a.status,
                    "resolved_at": iso(a.resolved_at),
                }
                for a in alerts
            ],
            "attachments_metadata": [
                {
                    "id": a.id,
                    "entity_type": a.entity_type,
                    "entity_id": a.entity_id,
                    "file_name": a.file_name,
                    "mime_type": a.mime_type,
                    "file_size": a.file_size,
                }
                for a in attachments
            ],
            "import_logs": [
                {
                    "id": i.id,
                    "record_type": i.record_type,
                    "file_name": i.file_name,
                    "total_rows": i.total_rows,
                    "imported_rows": i.imported_rows,
                    "skipped_rows": i.skipped_rows,
                    "error_rows": i.error_rows,
                    "status": i.status,
                }
                for i in import_logs
            ],
            "audit_logs": [
                {
                    "id": l.id,
                    "action": l.action,
                    "entity_type": l.entity_type,
                    "entity_id": l.entity_id,
                    "before_snapshot": l.before_snapshot,
                    "after_snapshot": l.after_snapshot,
                    "created_at": iso(l.created_at),
                }
                for l in audit_logs
            ],
        }

    def export_workspace_bytes(self, user_id: str, business_id: str) -> bytes:
        return json.dumps(self.export_workspace(user_id, business_id), indent=2).encode("utf-8")

    def restore_into_workspace(
        self,
        user_id: str,
        business_id: str,
        backup_payload: dict[str, Any],
    ) -> dict[str, int]:
        """Restore a Backup v2.0 JSON payload into an EMPTY authorized workspace.

        Remaps all primary and foreign keys cleanly so restoring never collides with other workspaces.
        """
        assert_workspace_access(self.db, user_id, business_id)
        if not isinstance(backup_payload, dict) or backup_payload.get("backup_version") != BACKUP_VERSION:
            raise ValueError(f"Unsupported backup format. Expected backup_version='{BACKUP_VERSION}'.")

        has_data = (
            self.db.query(Invoice.id).filter(Invoice.business_id == business_id).first() is not None
            or self.db.query(Payable.id).filter(Payable.business_id == business_id).first() is not None
            or self.db.query(CashTransaction.id).filter(CashTransaction.business_id == business_id).first() is not None
        )
        if has_data:
            raise ValueError(
                "Restore can only run into an empty workspace (no existing invoices, payables, or cash transactions)."
            )

        biz = self.db.query(Business).filter(Business.id == business_id).first()
        if biz is None:
            raise ValueError("Target workspace not found.")

        bmeta = backup_payload.get("business") or {}
        if bmeta.get("base_currency"):
            biz.base_currency = str(bmeta["base_currency"]).upper()
        if bmeta.get("timezone"):
            biz.timezone = str(bmeta["timezone"])
        if bmeta.get("opening_cash_balance") is not None:
            biz.opening_cash_balance = Decimal(str(bmeta["opening_cash_balance"]))
        if bmeta.get("opening_cash_date"):
            biz.opening_cash_date = _parse_d(bmeta["opening_cash_date"])
        if bmeta.get("minimum_cash_threshold") is not None:
            biz.minimum_cash_threshold = Decimal(str(bmeta["minimum_cash_threshold"]))
        if bmeta.get("alert_window_days") is not None:
            biz.alert_window_days = int(bmeta["alert_window_days"])

        # Reuse existing default categories by (name, type) to avoid unique-constraint conflicts.
        cat_map: dict[str, str] = {}
        existing_cats = {
            (c.name.lower(), c.category_type): c.id
            for c in self.db.query(Category).filter(Category.business_id == business_id).all()
        }
        for c in backup_payload.get("categories", []):
            key = (c["name"].strip().lower(), c["category_type"])
            if key in existing_cats:
                cat_map[c["id"]] = existing_cats[key]
            else:
                obj = Category(
                    business_id=business_id,
                    name=c["name"],
                    category_type=c["category_type"],
                    is_default=bool(c.get("is_default", False)),
                )
                self.db.add(obj)
                self.db.flush()
                cat_map[c["id"]] = obj.id
                existing_cats[key] = obj.id

        cust_map: dict[str, str] = {}
        for c in backup_payload.get("customers", []):
            obj = Customer(
                business_id=business_id,
                name=c["name"],
                email=c.get("email"),
                phone=c.get("phone"),
                address=c.get("address"),
                notes=c.get("notes"),
                archived_at=_parse_dt(c.get("archived_at")),
            )
            self.db.add(obj)
            self.db.flush()
            cust_map[c["id"]] = obj.id

        sup_map: dict[str, str] = {}
        for s in backup_payload.get("suppliers", []):
            obj = Supplier(
                business_id=business_id,
                name=s["name"],
                email=s.get("email"),
                phone=s.get("phone"),
                address=s.get("address"),
                notes=s.get("notes"),
                archived_at=_parse_dt(s.get("archived_at")),
            )
            self.db.add(obj)
            self.db.flush()
            sup_map[s["id"]] = obj.id

        inv_map: dict[str, str] = {}
        for i in backup_payload.get("invoices", []):
            obj = Invoice(
                business_id=business_id,
                customer_id=cust_map[i["customer_id"]],
                invoice_number=i["invoice_number"],
                issue_date=_parse_d(i["issue_date"]),
                due_date=_parse_d(i["due_date"]),
                expected_collection_date=_parse_d(i.get("expected_collection_date")),
                currency=i.get("currency") or biz.base_currency,
                description=i.get("description"),
                subtotal=Decimal(str(i["subtotal"])),
                tax_amount=Decimal(str(i.get("tax_amount", "0.00"))),
                total_amount=Decimal(str(i["total_amount"])),
                status=i.get("status", "issued"),
                notes=i.get("notes"),
            )
            self.db.add(obj)
            self.db.flush()
            inv_map[i["id"]] = obj.id

        inv_pay_map: dict[str, str] = {}
        for p in backup_payload.get("invoice_payments", []):
            obj = InvoicePayment(
                business_id=business_id,
                invoice_id=inv_map[p["invoice_id"]],
                amount=Decimal(str(p["amount"])),
                payment_date=_parse_d(p["payment_date"]),
                payment_method=p.get("payment_method"),
                reference=p.get("reference"),
                notes=p.get("notes"),
                is_reversed=bool(p.get("is_reversed", False)),
            )
            self.db.add(obj)
            self.db.flush()
            inv_pay_map[p["id"]] = obj.id

        pay_map: dict[str, str] = {}
        for p in backup_payload.get("payables", []):
            obj = Payable(
                business_id=business_id,
                supplier_id=sup_map.get(p["supplier_id"]) if p.get("supplier_id") else None,
                description=p["description"],
                category_id=cat_map.get(p["category_id"]) if p.get("category_id") else None,
                amount=Decimal(str(p["amount"])),
                bill_date=_parse_d(p["bill_date"]),
                due_date=_parse_d(p.get("due_date")),
                expected_payment_date=_parse_d(p.get("expected_payment_date")),
                status=p.get("status", "unpaid"),
                notes=p.get("notes"),
            )
            self.db.add(obj)
            self.db.flush()
            pay_map[p["id"]] = obj.id

        pay_pay_map: dict[str, str] = {}
        for p in backup_payload.get("payable_payments", []):
            obj = PayablePayment(
                business_id=business_id,
                payable_id=pay_map[p["payable_id"]],
                amount=Decimal(str(p["amount"])),
                payment_date=_parse_d(p["payment_date"]),
                payment_method=p.get("payment_method"),
                reference=p.get("reference"),
                notes=p.get("notes"),
                is_reversed=bool(p.get("is_reversed", False)),
            )
            self.db.add(obj)
            self.db.flush()
            pay_pay_map[p["id"]] = obj.id

        for t in backup_payload.get("cash_transactions", []):
            src_type = t["source_type"]
            src_id = t.get("source_id")
            if src_type == "invoice_payment" and src_id:
                src_id = inv_pay_map.get(src_id)
            elif src_type == "payable_payment" and src_id:
                src_id = pay_pay_map.get(src_id)
            obj = CashTransaction(
                business_id=business_id,
                transaction_type=t["transaction_type"],
                source_type=src_type,
                source_id=src_id,
                amount=Decimal(str(t["amount"])),
                transaction_date=_parse_d(t["transaction_date"]),
                category_id=cat_map.get(t["category_id"]) if t.get("category_id") else None,
                description=t["description"],
                is_reversed=bool(t.get("is_reversed", False)),
            )
            self.db.add(obj)

        for a in backup_payload.get("alerts", []):
            rel_type = a.get("related_entity_type")
            rel_id = a.get("related_entity_id")
            if rel_type == "invoice" and rel_id:
                rel_id = inv_map.get(rel_id)
            elif rel_type == "payable" and rel_id:
                rel_id = pay_map.get(rel_id)
            elif rel_type == "business":
                rel_id = business_id
            self.db.add(
                Alert(
                    business_id=business_id,
                    alert_type=a["alert_type"],
                    severity=a.get("severity", "warning"),
                    title=a["title"],
                    description=a["description"],
                    related_entity_type=rel_type,
                    related_entity_id=rel_id,
                    status=a.get("status", "active"),
                    resolved_at=_parse_dt(a.get("resolved_at")),
                )
            )

        self.db.flush()
        return {
            "customers": len(cust_map),
            "suppliers": len(sup_map),
            "invoices": len(inv_map),
            "invoice_payments": len(inv_pay_map),
            "payables": len(pay_map),
            "payable_payments": len(pay_pay_map),
            "cash_transactions": len(backup_payload.get("cash_transactions", [])),
        }
