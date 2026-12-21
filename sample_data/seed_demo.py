"""Deterministic demo dataset loader for CashFlow IQ workspaces."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from src.schemas.cashflow import CashTransactionCreate
from src.schemas.invoice import InvoiceCreate, PaymentCreate
from src.schemas.party import PartyCreate
from src.schemas.payable import PayableCreate
from src.services.alert_service import AlertService
from src.services.cashflow_service import CashFlowService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.payment_service import PaymentService
from src.services.supplier_service import SupplierService
from src.utils.dates import today_in_timezone


def seed_workspace_demo_data(db: Session, user_id: str, business_id: str, timezone_name: str = "Asia/Kolkata") -> dict[str, int]:
    """Populate an empty workspace with realistic service-business records relative to today."""
    today = today_in_timezone(timezone_name)

    cust_svc = CustomerService(db)
    sup_svc = SupplierService(db)
    inv_svc = InvoiceService(db)
    pay_svc = PayablesService(db)
    payment_svc = PaymentService(db)
    cash_svc = CashFlowService(db)
    alert_svc = AlertService(db)

    # Guard against double-seeding
    if inv_svc.list_invoice_views(user_id, business_id, as_of=today):
        return {"customers": 0, "suppliers": 0, "invoices": 0, "payables": 0}

    # Customers
    c_acme = cust_svc.create_customer(user_id, business_id, PartyCreate(
        name="Acme Solutions Pvt Ltd", email="finance@acmesolutions.example", phone="+91-9820011223",
        address="Mumbai, Maharashtra", notes="Monthly product retainer client",
    ))
    c_bright = cust_svc.create_customer(user_id, business_id, PartyCreate(
        name="Brightline Media", email="accounts@brightlinemedia.example", phone="+91-9845022334",
        address="Bengaluru, Karnataka", notes="Brand & design sprint client",
    ))
    c_north = cust_svc.create_customer(user_id, business_id, PartyCreate(
        name="Northstar Logistics", email="ap@northstarlogistics.example", phone="+91-9811033445",
        address="Gurugram, Haryana", notes="Data platform build",
    ))
    c_vertex = cust_svc.create_customer(user_id, business_id, PartyCreate(
        name="Vertex Health Labs", email="billing@vertexhealth.example", phone="+91-9880044556",
        address="Hyderabad, Telangana", notes="UX research advisory",
    ))

    # Suppliers
    s_metro = sup_svc.create_supplier(user_id, business_id, PartyCreate(
        name="Metro Workspace Co", email="billing@metroworkspace.example", phone="+91-8041112233",
        address="Indiranagar, Bengaluru", notes="Office lease",
    ))
    s_aws = sup_svc.create_supplier(user_id, business_id, PartyCreate(
        name="AWS Cloud India", email="cloud-billing@example.com", phone="+91-8042223344",
        address="Mumbai", notes="Cloud hosting",
    ))
    s_pixel = sup_svc.create_supplier(user_id, business_id, PartyCreate(
        name="PixelCraft Freelancers", email="hello@pixelcraft.example", phone="+91-9822012345",
        address="Remote", notes="UI/UX contractors",
    ))
    s_pulse = sup_svc.create_supplier(user_id, business_id, PartyCreate(
        name="Pulse Payroll Advisors", email="team@pulseadvisors.example", phone="+91-8043334455",
        address="Pune", notes="Bookkeeping and payroll support",
    ))

    # Categories lookup
    cats = {c.name: c.id for c in pay_svc.list_categories(user_id, business_id, "expense")}

    # Invoices (mix of Paid, Overdue, Partially paid · Overdue, Unpaid, Draft)
    inv_paid = inv_svc.create_invoice(user_id, business_id, InvoiceCreate(
        customer_id=c_acme.id, invoice_number="INV-DEMO-001",
        issue_date=today - timedelta(days=55), due_date=today - timedelta(days=25),
        subtotal=Decimal("110000.00"), tax_amount=Decimal("19800.00"),
        status="issued", description="October Engineering Retainer",
    ))
    payment_svc.record_invoice_payment(user_id, business_id, inv_paid.id, PaymentCreate(
        amount=Decimal("129800.00"), payment_date=today - timedelta(days=22),
        payment_method="Bank Transfer", reference="NEFT-882104",
    ))

    inv_partial_overdue = inv_svc.create_invoice(user_id, business_id, InvoiceCreate(
        customer_id=c_bright.id, invoice_number="INV-DEMO-002",
        issue_date=today - timedelta(days=48), due_date=today - timedelta(days=18),
        subtotal=Decimal("90000.00"), tax_amount=Decimal("16200.00"),
        status="issued", description="Brand Refresh & Design System",
    ))
    payment_svc.record_invoice_payment(user_id, business_id, inv_partial_overdue.id, PaymentCreate(
        amount=Decimal("40000.00"), payment_date=today - timedelta(days=12),
        payment_method="UPI", reference="UPI-654219", notes="First milestone paid",
    ))

    inv_svc.create_invoice(user_id, business_id, InvoiceCreate(
        customer_id=c_north.id, invoice_number="INV-DEMO-003",
        issue_date=today - timedelta(days=40), due_date=today - timedelta(days=10),
        subtotal=Decimal("75000.00"), tax_amount=Decimal("13500.00"),
        status="issued", description="Logistics Dashboard Sprint 1",
    ))

    inv_svc.create_invoice(user_id, business_id, InvoiceCreate(
        customer_id=c_acme.id, invoice_number="INV-DEMO-004",
        issue_date=today - timedelta(days=12), due_date=today + timedelta(days=14),
        subtotal=Decimal("120000.00"), tax_amount=Decimal("21600.00"),
        status="issued", description="December Engineering Retainer",
    ))

    inv_svc.create_invoice(user_id, business_id, InvoiceCreate(
        customer_id=c_vertex.id, invoice_number="INV-DEMO-005",
        issue_date=today - timedelta(days=5), due_date=today + timedelta(days=26),
        expected_collection_date=today + timedelta(days=32),
        subtotal=Decimal("80000.00"), tax_amount=Decimal("14400.00"),
        status="issued", description="Q1 UX Audit & Workshop",
    ))

    inv_svc.create_invoice(user_id, business_id, InvoiceCreate(
        customer_id=c_bright.id, invoice_number="INV-DEMO-006",
        issue_date=today - timedelta(days=1), due_date=today + timedelta(days=45),
        subtotal=Decimal("55000.00"), tax_amount=Decimal("9900.00"),
        status="draft", description="Social Campaign Add-on (Draft)",
    ))

    # Payables / Expenses (paid, overdue, upcoming, future, unscheduled)
    p_rent_prev = pay_svc.create_payable(user_id, business_id, PayableCreate(
        description="Previous Month Office Rent", supplier_id=s_metro.id,
        category_id=cats.get("Rent & Utilities"), amount=Decimal("55000.00"),
        bill_date=today - timedelta(days=32), due_date=today - timedelta(days=20),
    ))
    payment_svc.record_payable_payment(user_id, business_id, p_rent_prev.id, PaymentCreate(
        amount=Decimal("55000.00"), payment_date=today - timedelta(days=19),
        payment_method="Bank Transfer", reference="IMPS-331002",
    ))

    pay_svc.create_payable(user_id, business_id, PayableCreate(
        description="Cloud Hosting Invoice (AWS)", supplier_id=s_aws.id,
        category_id=cats.get("Software & Subscriptions"), amount=Decimal("24500.00"),
        bill_date=today - timedelta(days=20), due_date=today - timedelta(days=3),
    ))

    pay_svc.create_payable(user_id, business_id, PayableCreate(
        description="Office Rent — Current Month", supplier_id=s_metro.id,
        category_id=cats.get("Rent & Utilities"), amount=Decimal("55000.00"),
        bill_date=today - timedelta(days=10), due_date=today + timedelta(days=5),
    ))

    pay_svc.create_payable(user_id, business_id, PayableCreate(
        description="Team Salaries & Contractor Payout", supplier_id=s_pixel.id,
        category_id=cats.get("Salaries & Contractors"), amount=Decimal("165000.00"),
        bill_date=today - timedelta(days=3), due_date=today + timedelta(days=11),
    ))

    pay_svc.create_payable(user_id, business_id, PayableCreate(
        description="Quarterly Bookkeeping & Advisory", supplier_id=s_pulse.id,
        category_id=cats.get("Professional Fees"), amount=Decimal("28000.00"),
        bill_date=today, due_date=today + timedelta(days=38),
    ))

    # One-off planned cash entry for forecast visibility
    cash_svc.record_transaction(user_id, business_id, CashTransactionCreate(
        transaction_type="outflow",
        amount=Decimal("18000.00"),
        transaction_date=today + timedelta(days=18),
        description="Planned Annual Domain & SaaS Renewal",
        category_id=cats.get("Software & Subscriptions"),
        source_type="planned",
    ))

    alert_svc.sync_alerts(user_id, business_id, as_of=today)
    return {"customers": 4, "suppliers": 4, "invoices": 6, "payables": 5}
