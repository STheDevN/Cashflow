"""CSV import validation, duplicate detection, preview, and commit service (PRD Section 8.12)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from src.config.settings import get_settings
from src.database.repositories import (
    AuditLogRepository,
    CategoryRepository,
    CustomerRepository,
    InvoiceRepository,
    PayableRepository,
    SupplierRepository,
    assert_workspace_access,
)
from src.schemas.invoice import InvoiceCreate, PaymentCreate
from src.schemas.party import PartyCreate
from src.schemas.payable import PayableCreate
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService, compute_invoice_amounts
from src.services.payables_service import PayablesService, compute_payable_amounts
from src.services.payment_service import PaymentService
from src.services.supplier_service import SupplierService
from src.utils.dates import parse_date
from src.utils.money import ZERO, to_decimal


INVOICE_TEMPLATE = (
    "invoice_number,customer_name,issue_date,due_date,subtotal,tax_amount,status,description,notes\n"
    "INV-2026-101,Acme Solutions,2026-12-01,2026-12-31,50000.00,9000.00,issued,Monthly retainer,Sample row\n"
)

EXPENSE_TEMPLATE = (
    "description,supplier_name,category,amount,bill_date,due_date,notes\n"
    "Cloud hosting bill,AWS Cloud Services,Software & Subscriptions,12500.00,2026-12-05,2026-12-20,Sample row\n"
)

CUSTOMER_TEMPLATE = (
    "name,email,phone,address,notes\n"
    "Brightline Media,accounts@brightline.example,+91-9876543210,Mumbai,Key agency client\n"
)

SUPPLIER_TEMPLATE = (
    "name,email,phone,address,notes\n"
    "Metro Office Spaces,billing@metrospaces.example,+91-9876501234,Bengaluru,Office lease\n"
)

INVOICE_PAYMENT_TEMPLATE = (
    "invoice_number,amount,payment_date,payment_method,reference,notes\n"
    "INV-2026-201,50000.00,2026-12-10,Bank Transfer,NEFT-100201,Partial payment received\n"
)

PAYABLE_PAYMENT_TEMPLATE = (
    "description,bill_date,amount,payment_date,payment_method,reference,notes\n"
    "December Office Rent,2026-12-01,55000.00,2026-12-15,Bank Transfer,IMPS-900123,Paid in full\n"
)


@dataclass
class CSVRowResult:
    row_number: int
    status: str  # valid | duplicate | error
    data: dict
    message: str


@dataclass
class CSVPreview:
    record_type: str
    file_name: str
    rows: list[CSVRowResult] = field(default_factory=list)

    @property
    def valid_count(self) -> int:
        return sum(1 for r in self.rows if r.status == "valid")

    @property
    def duplicate_count(self) -> int:
        return sum(1 for r in self.rows if r.status == "duplicate")

    @property
    def error_count(self) -> int:
        return sum(1 for r in self.rows if r.status == "error")


class CSVImportService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.customers = CustomerRepository(db)
        self.suppliers = SupplierRepository(db)
        self.categories = CategoryRepository(db)
        self.invoices = InvoiceRepository(db)
        self.payables = PayableRepository(db)
        self.invoice_service = InvoiceService(db)
        self.payables_service = PayablesService(db)
        self.payment_service = PaymentService(db)
        self.customer_service = CustomerService(db)
        self.supplier_service = SupplierService(db)
        self.audit = AuditLogRepository(db)

    @staticmethod
    def get_template(record_type: str) -> bytes:
        templates = {
            "invoices": INVOICE_TEMPLATE,
            "expenses": EXPENSE_TEMPLATE,
            "customers": CUSTOMER_TEMPLATE,
            "suppliers": SUPPLIER_TEMPLATE,
            "invoice_payments": INVOICE_PAYMENT_TEMPLATE,
            "payable_payments": PAYABLE_PAYMENT_TEMPLATE,
        }
        return templates[record_type].encode("utf-8-sig")

    @staticmethod
    def _parse_rows(csv_bytes: bytes) -> tuple[list[str], list[dict[str, str]]]:
        max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
        if len(csv_bytes) > max_bytes:
            raise ValueError(
                f"CSV file exceeds the maximum allowed size of {get_settings().max_upload_size_mb} MB."
            )
        text = csv_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV file is empty or missing a header row.")
        headers = [(h or "").strip().lower() for h in reader.fieldnames]
        normalized = []
        for raw in reader:
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
            if any(row.values()):
                normalized.append(row)
        return headers, normalized

    def preview_invoices(
        self,
        user_id: str,
        business_id: str,
        file_name: str,
        csv_bytes: bytes,
    ) -> CSVPreview:
        assert_workspace_access(self.db, user_id, business_id)
        headers, rows = self._parse_rows(csv_bytes)
        required = {"invoice_number", "customer_name", "issue_date", "due_date", "subtotal"}
        if not required.issubset(set(headers)):
            missing = sorted(required - set(headers))
            raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")

        preview = CSVPreview(record_type="invoices", file_name=file_name)
        seen_numbers: set[str] = set()

        for idx, row in enumerate(rows, start=2):
            inv_num = row.get("invoice_number", "").strip()
            cust_name = row.get("customer_name", "").strip()
            if not inv_num or not cust_name:
                preview.rows.append(CSVRowResult(idx, "error", row, "invoice_number and customer_name are required."))
                continue
            try:
                issue_dt = parse_date(row.get("issue_date"))
                due_dt = parse_date(row.get("due_date"))
                if issue_dt is None or due_dt is None:
                    raise ValueError("issue_date and due_date are required.")
                if due_dt < issue_dt:
                    raise ValueError("due_date cannot be earlier than issue_date.")
                subtotal = to_decimal(row.get("subtotal"))
                if subtotal <= ZERO:
                    raise ValueError("subtotal must be greater than zero.")
                tax_amt = to_decimal(row.get("tax_amount") or "0")
                if tax_amt < ZERO:
                    raise ValueError("tax_amount cannot be negative.")
                status = (row.get("status") or "issued").lower()
                if status not in {"draft", "issued"}:
                    raise ValueError("status must be 'draft' or 'issued'.")
            except ValueError as exc:
                preview.rows.append(CSVRowResult(idx, "error", row, str(exc)))
                continue

            lower_num = inv_num.lower()
            if lower_num in seen_numbers or self.invoices.get_by_number(business_id, inv_num) is not None:
                preview.rows.append(
                    CSVRowResult(idx, "duplicate", row, f"Invoice '{inv_num}' already exists or is duplicated in file.")
                )
                continue

            seen_numbers.add(lower_num)
            existing_cust = self.customers.get_by_name(business_id, cust_name)
            if existing_cust is not None and existing_cust.archived_at is not None:
                msg = f"Ready to import (note: links to archived customer '{existing_cust.name}')."
            else:
                msg = "Ready to import (customer auto-created if new)."
            preview.rows.append(CSVRowResult(idx, "valid", row, msg))

        return preview

    def commit_invoices(
        self,
        user_id: str,
        business_id: str,
        preview: CSVPreview,
    ) -> dict[str, int]:
        assert_workspace_access(self.db, user_id, business_id)
        imported = 0
        skipped = preview.duplicate_count
        errors = preview.error_count

        for item in preview.rows:
            if item.status != "valid":
                continue
            row = item.data
            cust_name = row["customer_name"].strip()
            customer = self.customers.get_by_name(business_id, cust_name)
            if customer is None:
                customer = self.customers.create(business_id, name=cust_name)

            payload = InvoiceCreate(
                customer_id=customer.id,
                invoice_number=row["invoice_number"].strip(),
                issue_date=parse_date(row["issue_date"]),  # type: ignore[arg-type]
                due_date=parse_date(row["due_date"]),  # type: ignore[arg-type]
                subtotal=to_decimal(row["subtotal"]),
                tax_amount=to_decimal(row.get("tax_amount") or "0"),
                status=(row.get("status") or "issued").lower(),
                description=row.get("description") or None,
                notes=row.get("notes") or None,
            )
            self.invoice_service.create_invoice(user_id, business_id, payload)
            imported += 1

        self.audit.log_import(
            business_id,
            user_id=user_id,
            record_type="invoices",
            file_name=preview.file_name,
            total_rows=len(preview.rows),
            imported_rows=imported,
            skipped_rows=skipped,
            error_rows=errors,
            status="completed",
        )
        return {"imported": imported, "skipped": skipped, "errors": errors}

    def preview_expenses(
        self,
        user_id: str,
        business_id: str,
        file_name: str,
        csv_bytes: bytes,
    ) -> CSVPreview:
        assert_workspace_access(self.db, user_id, business_id)
        headers, rows = self._parse_rows(csv_bytes)
        required = {"description", "amount", "bill_date"}
        if not required.issubset(set(headers)):
            missing = sorted(required - set(headers))
            raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")

        existing_keys = {
            (p.description.strip().lower(), str(p.bill_date), to_decimal(p.amount))
            for p in self.payables.list(business_id)
            if (p.status or "").lower() != "cancelled"
        }
        seen_keys: set[tuple[str, str, object]] = set()
        preview = CSVPreview(record_type="expenses", file_name=file_name)

        for idx, row in enumerate(rows, start=2):
            desc = row.get("description", "").strip()
            if not desc:
                preview.rows.append(CSVRowResult(idx, "error", row, "description is required."))
                continue
            try:
                bill_dt = parse_date(row.get("bill_date"))
                if bill_dt is None:
                    raise ValueError("bill_date is required.")
                due_dt = parse_date(row.get("due_date")) if row.get("due_date") else None
                if due_dt is not None and due_dt < bill_dt:
                    raise ValueError("due_date cannot be earlier than bill_date.")
                amount = to_decimal(row.get("amount"))
                if amount <= ZERO:
                    raise ValueError("amount must be greater than zero.")
            except ValueError as exc:
                preview.rows.append(CSVRowResult(idx, "error", row, str(exc)))
                continue

            dup_key = (desc.lower(), str(bill_dt), amount)
            if dup_key in seen_keys or dup_key in existing_keys:
                preview.rows.append(
                    CSVRowResult(idx, "duplicate", row, "Likely duplicate (same description, bill date, and amount).")
                )
                continue

            seen_keys.add(dup_key)
            preview.rows.append(CSVRowResult(idx, "valid", row, "Ready to import."))

        return preview

    def commit_expenses(
        self,
        user_id: str,
        business_id: str,
        preview: CSVPreview,
    ) -> dict[str, int]:
        assert_workspace_access(self.db, user_id, business_id)
        imported = 0
        skipped = preview.duplicate_count
        errors = preview.error_count

        for item in preview.rows:
            if item.status != "valid":
                continue
            row = item.data
            supplier_id = None
            sup_name = row.get("supplier_name", "").strip()
            if sup_name:
                sup = self.suppliers.get_by_name(business_id, sup_name)
                if sup is None:
                    sup = self.suppliers.create(business_id, name=sup_name)
                supplier_id = sup.id

            cat_name = row.get("category", "").strip() or "Miscellaneous"
            cat = self.categories.get_by_name(business_id, cat_name, "expense")
            if cat is None:
                cat = self.categories.create(business_id, name=cat_name, category_type="expense", is_default=False)

            payload = PayableCreate(
                description=row["description"].strip(),
                amount=to_decimal(row["amount"]),
                bill_date=parse_date(row["bill_date"]),  # type: ignore[arg-type]
                due_date=parse_date(row.get("due_date")) if row.get("due_date") else None,
                supplier_id=supplier_id,
                category_id=cat.id,
                notes=row.get("notes") or None,
            )
            self.payables_service.create_payable(user_id, business_id, payload)
            imported += 1

        self.audit.log_import(
            business_id,
            user_id=user_id,
            record_type="expenses",
            file_name=preview.file_name,
            total_rows=len(preview.rows),
            imported_rows=imported,
            skipped_rows=skipped,
            error_rows=errors,
            status="completed",
        )
        return {"imported": imported, "skipped": skipped, "errors": errors}

    def preview_parties(
        self,
        user_id: str,
        business_id: str,
        record_type: str,  # customers | suppliers
        file_name: str,
        csv_bytes: bytes,
    ) -> CSVPreview:
        assert_workspace_access(self.db, user_id, business_id)
        headers, rows = self._parse_rows(csv_bytes)
        if "name" not in headers:
            raise ValueError("Missing required CSV column: name")

        repo = self.customers if record_type == "customers" else self.suppliers
        preview = CSVPreview(record_type=record_type, file_name=file_name)
        seen: set[str] = set()

        for idx, row in enumerate(rows, start=2):
            name = row.get("name", "").strip()
            if not name:
                preview.rows.append(CSVRowResult(idx, "error", row, "name is required."))
                continue
            try:
                PartyCreate(
                    name=name,
                    email=row.get("email") or None,
                    phone=row.get("phone") or None,
                    address=row.get("address") or None,
                    notes=row.get("notes") or None,
                )
            except ValueError as exc:
                preview.rows.append(CSVRowResult(idx, "error", row, str(exc)))
                continue

            if name.lower() in seen or repo.get_by_name(business_id, name) is not None:
                preview.rows.append(CSVRowResult(idx, "duplicate", row, f"'{name}' already exists."))
                continue
            seen.add(name.lower())
            preview.rows.append(CSVRowResult(idx, "valid", row, "Ready to import."))
        return preview

    def commit_parties(self, user_id: str, business_id: str, preview: CSVPreview) -> dict[str, int]:
        assert_workspace_access(self.db, user_id, business_id)
        svc = self.customer_service if preview.record_type == "customers" else self.supplier_service
        create_fn = svc.create_customer if preview.record_type == "customers" else svc.create_supplier
        imported = 0
        for item in preview.rows:
            if item.status != "valid":
                continue
            r = item.data
            payload = PartyCreate(
                name=r["name"].strip(),
                email=r.get("email") or None,
                phone=r.get("phone") or None,
                address=r.get("address") or None,
                notes=r.get("notes") or None,
            )
            create_fn(user_id, business_id, payload)
            imported += 1

        self.audit.log_import(
            business_id,
            user_id=user_id,
            record_type=preview.record_type,
            file_name=preview.file_name,
            total_rows=len(preview.rows),
            imported_rows=imported,
            skipped_rows=preview.duplicate_count,
            error_rows=preview.error_count,
            status="completed",
        )
        return {"imported": imported, "skipped": preview.duplicate_count, "errors": preview.error_count}

    def preview_invoice_payments(
        self,
        user_id: str,
        business_id: str,
        file_name: str,
        csv_bytes: bytes,
    ) -> CSVPreview:
        assert_workspace_access(self.db, user_id, business_id)
        headers, rows = self._parse_rows(csv_bytes)
        required = {"invoice_number", "amount", "payment_date"}
        if not required.issubset(set(headers)):
            missing = sorted(required - set(headers))
            raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")

        existing_sigs = {
            (p.invoice_id, to_decimal(p.amount), str(p.payment_date), (p.reference or "").strip().lower())
            for p in self.invoices.list_payments(business_id)
            if not p.is_reversed
        }
        seen_sigs: set[tuple] = set()
        running_paid: dict[str, object] = {}
        preview = CSVPreview(record_type="invoice_payments", file_name=file_name)

        for idx, row in enumerate(rows, start=2):
            inv_num = row.get("invoice_number", "").strip()
            if not inv_num:
                preview.rows.append(CSVRowResult(idx, "error", row, "invoice_number is required."))
                continue
            inv = self.invoices.get_by_number(business_id, inv_num)
            if inv is None:
                preview.rows.append(CSVRowResult(idx, "error", row, f"Invoice '{inv_num}' not found. Import invoices first."))
                continue
            if (inv.status or "").lower() == "cancelled":
                preview.rows.append(CSVRowResult(idx, "error", row, f"Invoice '{inv_num}' is cancelled."))
                continue

            try:
                amount = to_decimal(row.get("amount"))
                if amount <= ZERO:
                    raise ValueError("amount must be greater than zero.")
                pay_dt = parse_date(row.get("payment_date"))
                if pay_dt is None:
                    raise ValueError("payment_date is required.")
            except ValueError as exc:
                preview.rows.append(CSVRowResult(idx, "error", row, str(exc)))
                continue

            ref = row.get("reference", "").strip().lower()
            sig = (inv.id, amount, str(pay_dt), ref)
            if sig in seen_sigs or sig in existing_sigs:
                preview.rows.append(
                    CSVRowResult(idx, "duplicate", row, "Duplicate payment (same invoice, amount, date, and reference).")
                )
                continue

            full_inv = self.invoices.get(business_id, inv.id)
            paid_so_far = running_paid.get(inv.id)
            if paid_so_far is None:
                paid_so_far, _, _ = compute_invoice_amounts(full_inv)
            total = to_decimal(full_inv.total_amount)
            new_paid = to_decimal(paid_so_far + amount)  # type: ignore[operator]
            running_paid[inv.id] = new_paid
            seen_sigs.add(sig)

            if new_paid > total:
                msg = "Ready to import (note: excess above invoice total will be tracked as unapplied credit)."
            else:
                msg = "Ready to import."
            preview.rows.append(CSVRowResult(idx, "valid", {**row, "_invoice_id": inv.id}, msg))

        return preview

    def commit_invoice_payments(
        self,
        user_id: str,
        business_id: str,
        preview: CSVPreview,
    ) -> dict[str, int]:
        assert_workspace_access(self.db, user_id, business_id)
        imported = 0
        for item in preview.rows:
            if item.status != "valid":
                continue
            r = item.data
            self.payment_service.record_invoice_payment(
                user_id,
                business_id,
                r["_invoice_id"],
                PaymentCreate(
                    amount=to_decimal(r["amount"]),
                    payment_date=parse_date(r["payment_date"]),  # type: ignore[arg-type]
                    payment_method=r.get("payment_method") or "Bank Transfer",
                    reference=r.get("reference") or None,
                    notes=r.get("notes") or None,
                ),
            )
            imported += 1

        self.audit.log_import(
            business_id,
            user_id=user_id,
            record_type="invoice_payments",
            file_name=preview.file_name,
            total_rows=len(preview.rows),
            imported_rows=imported,
            skipped_rows=preview.duplicate_count,
            error_rows=preview.error_count,
            status="completed",
        )
        return {"imported": imported, "skipped": preview.duplicate_count, "errors": preview.error_count}

    def preview_payable_payments(
        self,
        user_id: str,
        business_id: str,
        file_name: str,
        csv_bytes: bytes,
    ) -> CSVPreview:
        assert_workspace_access(self.db, user_id, business_id)
        headers, rows = self._parse_rows(csv_bytes)
        required = {"description", "amount", "payment_date"}
        if not required.issubset(set(headers)):
            missing = sorted(required - set(headers))
            raise ValueError(f"Missing required CSV columns: {', '.join(missing)}")

        active_payables = [
            p for p in self.payables.list(business_id)
            if (p.status or "").lower() != "cancelled"
        ]
        existing_sigs = {
            (p.payable_id, to_decimal(p.amount), str(p.payment_date), (p.reference or "").strip().lower())
            for p in self.payables.list_payments(business_id)
            if not p.is_reversed
        }
        seen_sigs: set[tuple] = set()
        remaining_map = {p.id: compute_payable_amounts(p)[1] for p in active_payables}
        preview = CSVPreview(record_type="payable_payments", file_name=file_name)

        for idx, row in enumerate(rows, start=2):
            desc = row.get("description", "").strip()
            if not desc:
                preview.rows.append(CSVRowResult(idx, "error", row, "description is required."))
                continue
            try:
                amount = to_decimal(row.get("amount"))
                if amount <= ZERO:
                    raise ValueError("amount must be greater than zero.")
                pay_dt = parse_date(row.get("payment_date"))
                if pay_dt is None:
                    raise ValueError("payment_date is required.")
                bill_dt = parse_date(row.get("bill_date")) if row.get("bill_date") else None
            except ValueError as exc:
                preview.rows.append(CSVRowResult(idx, "error", row, str(exc)))
                continue

            matches = [p for p in active_payables if p.description.strip().lower() == desc.lower()]
            if bill_dt is not None:
                matches = [p for p in matches if p.bill_date == bill_dt]
            if not matches:
                preview.rows.append(
                    CSVRowResult(idx, "error", row, f"No active payable found matching '{desc}'. Import expenses first.")
                )
                continue
            if len(matches) > 1:
                preview.rows.append(
                    CSVRowResult(idx, "error", row, f"Multiple payables match '{desc}'. Add bill_date to disambiguate.")
                )
                continue

            target = matches[0]
            ref = row.get("reference", "").strip().lower()
            sig = (target.id, amount, str(pay_dt), ref)
            if sig in seen_sigs or sig in existing_sigs:
                preview.rows.append(
                    CSVRowResult(idx, "duplicate", row, "Duplicate payment (same payable, amount, date, and reference).")
                )
                continue

            rem = remaining_map[target.id]
            if amount > rem:
                preview.rows.append(
                    CSVRowResult(idx, "error", row, f"Amount ({amount}) exceeds remaining payable balance ({rem}).")
                )
                continue

            remaining_map[target.id] = to_decimal(rem - amount)
            seen_sigs.add(sig)
            preview.rows.append(CSVRowResult(idx, "valid", {**row, "_payable_id": target.id}, "Ready to import."))

        return preview

    def commit_payable_payments(
        self,
        user_id: str,
        business_id: str,
        preview: CSVPreview,
    ) -> dict[str, int]:
        assert_workspace_access(self.db, user_id, business_id)
        imported = 0
        for item in preview.rows:
            if item.status != "valid":
                continue
            r = item.data
            self.payment_service.record_payable_payment(
                user_id,
                business_id,
                r["_payable_id"],
                PaymentCreate(
                    amount=to_decimal(r["amount"]),
                    payment_date=parse_date(r["payment_date"]),  # type: ignore[arg-type]
                    payment_method=r.get("payment_method") or "Bank Transfer",
                    reference=r.get("reference") or None,
                    notes=r.get("notes") or None,
                ),
            )
            imported += 1

        self.audit.log_import(
            business_id,
            user_id=user_id,
            record_type="payable_payments",
            file_name=preview.file_name,
            total_rows=len(preview.rows),
            imported_rows=imported,
            skipped_rows=preview.duplicate_count,
            error_rows=preview.error_count,
            status="completed",
        )
        return {"imported": imported, "skipped": preview.duplicate_count, "errors": preview.error_count}
