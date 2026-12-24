"""Unified bulk PDF/image upload, AI extraction, human review, and save hub.

Used both as Step 2 of workspace onboarding and as the permanent Upload Documents page.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from decimal import Decimal

import streamlit as st

from src.ai.document_extractor import ExtractedDocumentResult, extract_document_fields
from src.config.settings import get_settings
from src.database.connection import get_db_session
from src.database.repositories import CustomerRepository, SupplierRepository
from src.schemas.business import BusinessUpdate
from src.schemas.invoice import InvoiceCreate, PaymentCreate
from src.schemas.party import PartyCreate
from src.schemas.payable import PayableCreate
from src.services.alert_service import AlertService
from src.services.attachment_service import ALLOWED_EXTENSIONS, AttachmentService
from src.services.auth_service import AuthService
from src.services.customer_service import CustomerService
from src.services.invoice_service import InvoiceService
from src.services.payables_service import PayablesService
from src.services.payment_service import PaymentService
from src.services.supplier_service import SupplierService
from src.utils.ui_helpers import flash_message, render_flash_messages, render_page_header


def _file_sig(kind: str, name: str, data: bytes) -> str:
    digest = hashlib.sha256(data).hexdigest()[:12]
    return f"{kind}:{name}:{len(data)}:{digest}"


def _mime_for(name: str, fallback: str | None) -> str:
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return ALLOWED_EXTENSIONS.get(ext, fallback or "application/octet-stream")


def render_document_upload_hub(
    user_id: str,
    business_id: str,
    ctx: dict,
    *,
    is_onboarding: bool = False,
) -> bool:
    """Render bulk invoice/bill upload + AI extraction + human review UI.

    Returns True when onboarding Step 2 is completed or skipped by the user.
    """
    settings = get_settings()
    as_of = ctx["as_of"]
    provider = settings.active_ai_provider
    provider_label = {"groq": "Groq AI", "gemini": "Gemini AI"}.get(provider or "", "AI")

    if is_onboarding:
        st.markdown(
            """
            <div style="margin-bottom:1rem;">
                <div class="cfiq-date-pill" style="display:inline-block; margin-bottom:0.55rem;">Step 2 of 2 · Upload Your Documents</div>
                <h1 class="cfiq-page-title">Upload your invoices, bills &amp; receipts</h1>
                <p class="cfiq-page-subtitle">
                    Upload PDFs or photos of your customer invoices and supplier bills.
                    AI extracts the key fields for your review — then updates your dashboard, receivables, payables, and forecast automatically.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        render_page_header(
            "Upload Documents",
            "Bulk upload customer invoices and supplier bills (PDF / PNG / JPG / WEBP). Review AI-extracted fields before saving.",
        )

    # Inline AI consent control so new users can enable extraction right here
    consent_enabled = bool(ctx.get("ai_consent_external"))
    if provider:
        if not consent_enabled:
            col_c1, col_c2 = st.columns([3.8, 1.2])
            with col_c1:
                st.info(
                    f"**{provider_label}** is ready to auto-read your uploaded PDFs and images. "
                    "Enable workspace AI consent to extract fields automatically (nothing is saved without your review)."
                )
            with col_c2:
                st.write("")
                if st.button(f"Enable {provider_label}", type="primary", use_container_width=True, key="hub_enable_ai"):
                    with get_db_session() as db:
                        AuthService(db).update_workspace(
                            user_id,
                            business_id,
                            BusinessUpdate(ai_consent_external=True),
                        )
                    flash_message("success", f"{provider_label} document extraction enabled!")
                    st.rerun()
        else:
            st.success(
                f"**{provider_label} extraction enabled** (`{settings.active_ai_model}` for PDF text, "
                f"`{settings.groq_vision_model if provider == 'groq' else settings.gemini_model}` for images)."
            )
    else:
        st.info(
            "No external AI key configured — uploaded PDFs with embedded text use local extraction, "
            "and you can always review or enter fields manually while attaching the original documents."
        )

    # Two side-by-side bulk uploaders
    col_inv, col_bill = st.columns(2)
    with col_inv:
        st.markdown(
            """<div class="cfiq-panel">
                <div class="cfiq-panel-title">🧾 Customer Invoices</div>
                <div class="cfiq-panel-sub">Money customers owe you (adds to Receivables &amp; cash forecast)</div>
            </div>""",
            unsafe_allow_html=True,
        )
        inv_files = st.file_uploader(
            "Upload customer invoice PDFs or images",
            type=["pdf", "png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key="hub_inv_files",
        )
    with col_bill:
        st.markdown(
            """<div class="cfiq-panel">
                <div class="cfiq-panel-title">💸 Supplier Bills &amp; Expenses</div>
                <div class="cfiq-panel-sub">Bills &amp; receipts you need to pay (adds to Payables &amp; category totals)</div>
            </div>""",
            unsafe_allow_html=True,
        )
        bill_files = st.file_uploader(
            "Upload bill/receipt PDFs or images",
            type=["pdf", "png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key="hub_bill_files",
        )

    pending_docs: list[dict] = []
    for f in inv_files or []:
        raw = f.getvalue()
        pending_docs.append(
            {
                "kind": "invoice",
                "name": f.name,
                "bytes": raw,
                "mime": _mime_for(f.name, f.type),
                "sig": _file_sig("invoice", f.name, raw),
            }
        )
    for f in bill_files or []:
        raw = f.getvalue()
        pending_docs.append(
            {
                "kind": "bill",
                "name": f.name,
                "bytes": raw,
                "mime": _mime_for(f.name, f.type),
                "sig": _file_sig("bill", f.name, raw),
            }
        )

    cache: dict[str, ExtractedDocumentResult] = st.session_state.setdefault("_cfiq_hub_extracted", {})
    hub_ver = int(st.session_state.get("_cfiq_hub_ver", 0))

    if is_onboarding:
        render_flash_messages()

    if pending_docs:
        st.write("")
        btn_col1, btn_col2 = st.columns([2.2, 2.8])
        with btn_col1:
            if st.button(
                f"✨ Extract Fields From All {len(pending_docs)} Document(s)",
                type="primary",
                use_container_width=True,
                key="hub_extract_all",
            ):
                prog = st.progress(0.0, text="Extracting fields from documents...")
                extracted_ok = 0
                for idx, doc in enumerate(pending_docs, start=1):
                    res = extract_document_fields(
                        doc["bytes"],
                        doc["name"],
                        doc["mime"],
                        doc_kind="invoice" if doc["kind"] == "invoice" else "bill/expense",
                        allow_external_ai=consent_enabled,
                    )
                    cache[doc["sig"]] = res
                    if any([res.invoice_number, res.counterparty_name, res.subtotal, res.total_amount, res.description]):
                        extracted_ok += 1
                    prog.progress(idx / len(pending_docs), text=f"Processed {idx}/{len(pending_docs)}: {doc['name']}")
                prog.empty()

                # Force Streamlit to re-bind form widget values from the freshly extracted cache
                # (Streamlit ignores `value=` if an older widget key already exists in session_state).
                prefixes = (
                    "hub_inc_", "hub_inv_num_", "hub_cust_", "hub_issue_", "hub_due_",
                    "hub_sub_", "hub_tax_", "hub_idesc_", "hub_ipaid_",
                    "hub_bdesc_", "hub_sup_", "hub_bdt_", "hub_bdue_", "hub_bamt_",
                    "hub_bcat_", "hub_bpaid_",
                )
                for k in [k for k in list(st.session_state.keys()) if k.startswith(prefixes)]:
                    st.session_state.pop(k, None)
                st.session_state["_cfiq_hub_ver"] = hub_ver + 1

                if extracted_ok == len(pending_docs):
                    flash_message(
                        "success",
                        f"Extracted fields from all {extracted_ok}/{len(pending_docs)} document(s)! Review below and click Save.",
                    )
                else:
                    flash_message(
                        "warning",
                        f"Extracted fields from {extracted_ok}/{len(pending_docs)} document(s). Check warnings below for any manual entries needed.",
                    )
                st.rerun()

        st.divider()
        st.markdown("### Review & Confirm Extracted Records")
        st.caption("Uncheck **Include** on any file you don't want to save yet. Nothing touches your dashboard until you click Save.")

        with get_db_session() as db:
            exp_cats = PayablesService(db).list_categories(user_id, business_id, "expense")
        cat_map = {c.name: c.id for c in exp_cats}
        cat_names = list(cat_map.keys())

        with st.form(f"hub_bulk_review_form_{hub_ver}"):
            reviewed_entries: list[dict] = []
            for idx, doc in enumerate(pending_docs):
                sig = doc["sig"]
                wk = f"{sig}_{hub_ver}"
                ex = cache.get(sig)
                is_inv = doc["kind"] == "invoice"
                badge = "🧾 Customer Invoice" if is_inv else "💸 Supplier Bill / Expense"
                st.markdown(f"#### {idx + 1}. {badge} — `{doc['name']}`")

                if ex:
                    if ex.extractor_used:
                        st.caption(f"Extractor: `{ex.extractor_used}`")
                    for w in ex.warnings:
                        st.warning(w)

                if doc["mime"].startswith("image/"):
                    with st.expander("Preview image"):
                        st.image(doc["bytes"], width=360)

                include = st.checkbox("Include and save this record", value=True, key=f"hub_inc_{wk}")

                if is_inv:
                    c1, c2, c3 = st.columns(3)
                    with c1:
                        inv_num = st.text_input(
                            "Invoice number *",
                            value=(ex.invoice_number if ex and ex.invoice_number else ""),
                            key=f"hub_inv_num_{wk}",
                        )
                        cust_name = st.text_input(
                            "Customer name *",
                            value=(ex.counterparty_name if ex and ex.counterparty_name else ""),
                            key=f"hub_cust_{wk}",
                        )
                    with c2:
                        issue_dt = st.date_input(
                            "Issue date *",
                            value=(ex.issue_date if ex and ex.issue_date else as_of),
                            key=f"hub_issue_{wk}",
                        )
                        due_dt = st.date_input(
                            "Due date *",
                            value=(ex.due_date if ex and ex.due_date else as_of + timedelta(days=30)),
                            key=f"hub_due_{wk}",
                        )
                    with c3:
                        sub_val = float(ex.subtotal) if ex and ex.subtotal is not None else 0.0
                        tax_val = float(ex.tax_amount) if ex and ex.tax_amount is not None else 0.0
                        subtotal = st.number_input(
                            "Subtotal *",
                            min_value=0.0,
                            value=sub_val,
                            step=100.0,
                            format="%.2f",
                            key=f"hub_sub_{wk}",
                        )
                        tax_amt = st.number_input(
                            "Tax amount",
                            min_value=0.0,
                            value=tax_val,
                            step=50.0,
                            format="%.2f",
                            key=f"hub_tax_{wk}",
                        )
                    desc = st.text_input(
                        "Description (optional)",
                        value=(ex.description if ex and ex.description else ""),
                        key=f"hub_idesc_{wk}",
                    )
                    paid_now = st.checkbox(
                        "Already received full payment (adds to current cash)",
                        value=False,
                        key=f"hub_ipaid_{wk}",
                    )
                    reviewed_entries.append(
                        {
                            "doc": doc,
                            "include": include,
                            "invoice_number": inv_num,
                            "customer_name": cust_name,
                            "issue_date": issue_dt,
                            "due_date": due_dt,
                            "subtotal": subtotal,
                            "tax_amount": tax_amt,
                            "description": desc,
                            "notes": ex.notes if ex else None,
                            "paid_now": paid_now,
                        }
                    )
                else:
                    default_desc = (
                        ex.description
                        or (f"Bill {ex.invoice_number}" if ex and ex.invoice_number else "")
                        or (f"{ex.counterparty_name} bill" if ex and ex.counterparty_name else "")
                        if ex
                        else ""
                    )
                    default_amt = (
                        float(ex.total_amount)
                        if ex and ex.total_amount is not None
                        else (float(ex.subtotal) if ex and ex.subtotal is not None else 0.0)
                    )
                    c1, c2, c3 = st.columns(3)
                    with c1:
                        desc = st.text_input(
                            "Description *",
                            value=default_desc,
                            key=f"hub_bdesc_{wk}",
                        )
                        sup_name = st.text_input(
                            "Supplier name (optional)",
                            value=(ex.counterparty_name if ex and ex.counterparty_name else ""),
                            key=f"hub_sup_{wk}",
                        )
                    with c2:
                        bill_dt = st.date_input(
                            "Bill date *",
                            value=(ex.issue_date if ex and ex.issue_date else as_of),
                            key=f"hub_bdt_{wk}",
                        )
                        due_dt = st.date_input(
                            "Due date",
                            value=(ex.due_date if ex and ex.due_date else as_of + timedelta(days=15)),
                            key=f"hub_bdue_{wk}",
                        )
                    with c3:
                        amount = st.number_input(
                            "Total Amount *",
                            min_value=0.0,
                            value=default_amt,
                            step=100.0,
                            format="%.2f",
                            key=f"hub_bamt_{wk}",
                        )
                        cat_choice = st.selectbox(
                            "Category *",
                            cat_names,
                            key=f"hub_bcat_{wk}",
                        )
                    paid_now = st.checkbox(
                        "Already paid in full (deducts from current cash)",
                        value=False,
                        key=f"hub_bpaid_{wk}",
                    )
                    reviewed_entries.append(
                        {
                            "doc": doc,
                            "include": include,
                            "description": desc,
                            "supplier_name": sup_name,
                            "bill_date": bill_dt,
                            "due_date": due_dt,
                            "amount": amount,
                            "category_id": cat_map[cat_choice],
                            "notes": ex.notes if ex else None,
                            "paid_now": paid_now,
                        }
                    )
                st.divider()

            submit_label = (
                "Save All Confirmed Records & Open Dashboard →"
                if is_onboarding
                else "Save All Confirmed Records & Update Dashboard"
            )
            if st.form_submit_button(submit_label, type="primary", use_container_width=True):
                selected = [r for r in reviewed_entries if r["include"]]
                if not selected:
                    st.warning("Select at least one document to save (or click Skip below).")
                else:
                    saved_inv = 0
                    saved_bill = 0
                    errors: list[str] = []
                    with get_db_session() as db:
                        inv_svc = InvoiceService(db)
                        pay_svc = PayablesService(db)
                        payment_svc = PaymentService(db)
                        cust_repo = CustomerRepository(db)
                        sup_repo = SupplierRepository(db)
                        cust_svc = CustomerService(db)
                        sup_svc = SupplierService(db)
                        att_svc = AttachmentService(db)

                        for entry in selected:
                            doc = entry["doc"]
                            try:
                                if doc["kind"] == "invoice":
                                    cname = entry["customer_name"].strip()
                                    if not cname:
                                        raise ValueError("Customer name is required.")
                                    cust = cust_repo.get_by_name(business_id, cname)
                                    if cust is None:
                                        cust = cust_svc.create_customer(
                                            user_id, business_id, PartyCreate(name=cname)
                                        )
                                    inv = inv_svc.create_invoice(
                                        user_id,
                                        business_id,
                                        InvoiceCreate(
                                            customer_id=cust.id,
                                            invoice_number=entry["invoice_number"],
                                            issue_date=entry["issue_date"],
                                            due_date=entry["due_date"],
                                            subtotal=Decimal(str(entry["subtotal"])),
                                            tax_amount=Decimal(str(entry["tax_amount"])),
                                            status="issued",
                                            description=entry["description"] or None,
                                            notes=entry["notes"] or None,
                                        ),
                                    )
                                    if entry["paid_now"]:
                                        total_amt = Decimal(str(entry["subtotal"])) + Decimal(str(entry["tax_amount"]))
                                        payment_svc.record_invoice_payment(
                                            user_id,
                                            business_id,
                                            inv.id,
                                            PaymentCreate(
                                                amount=total_amt,
                                                payment_date=entry["issue_date"],
                                                payment_method="Bank Transfer",
                                            ),
                                        )
                                    att_svc.save_attachment(
                                        user_id,
                                        business_id,
                                        entity_type="invoice",
                                        entity_id=inv.id,
                                        file_name=doc["name"],
                                        file_bytes=doc["bytes"],
                                    )
                                    saved_inv += 1
                                else:
                                    sup_id = None
                                    sname = entry["supplier_name"].strip()
                                    if sname:
                                        sup = sup_repo.get_by_name(business_id, sname)
                                        if sup is None:
                                            sup = sup_svc.create_supplier(
                                                user_id, business_id, PartyCreate(name=sname)
                                            )
                                        sup_id = sup.id
                                    pay = pay_svc.create_payable(
                                        user_id,
                                        business_id,
                                        PayableCreate(
                                            description=entry["description"],
                                            amount=Decimal(str(entry["amount"])),
                                            bill_date=entry["bill_date"],
                                            due_date=entry["due_date"],
                                            supplier_id=sup_id,
                                            category_id=entry["category_id"],
                                            notes=entry["notes"] or None,
                                        ),
                                    )
                                    if entry["paid_now"]:
                                        payment_svc.record_payable_payment(
                                            user_id,
                                            business_id,
                                            pay.id,
                                            PaymentCreate(
                                                amount=Decimal(str(entry["amount"])),
                                                payment_date=entry["bill_date"],
                                                payment_method="Bank Transfer",
                                            ),
                                        )
                                    att_svc.save_attachment(
                                        user_id,
                                        business_id,
                                        entity_type="payable",
                                        entity_id=pay.id,
                                        file_name=doc["name"],
                                        file_bytes=doc["bytes"],
                                    )
                                    saved_bill += 1
                            except Exception as exc:
                                errors.append(f"`{doc['name']}`: {exc}")

                        if saved_inv or saved_bill:
                            AlertService(db).sync_alerts(user_id, business_id, as_of=as_of)

                    if errors:
                        for err in errors:
                            st.error(err)
                    if (saved_inv or saved_bill) and not errors:
                        st.session_state.pop("_cfiq_hub_extracted", None)
                        flash_message(
                            "success",
                            f"Saved {saved_inv} invoice(s) and {saved_bill} bill(s) with attached documents. Dashboard updated!",
                        )
                        return True
                    if saved_inv or saved_bill:
                        st.success(
                            f"Saved {saved_inv} invoice(s) and {saved_bill} bill(s). Fix the error(s) above to save the remaining file(s)."
                        )

    if is_onboarding:
        st.write("")
        if st.button("Skip for now → Go to Dashboard", use_container_width=False, key="hub_skip_onboarding"):
            return True
    return False
