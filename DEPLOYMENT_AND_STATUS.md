# CashFlow IQ — Implementation Status & Pre-Deployment Guide

**Generated:** 2026-12-23  
**Repository:** `https://github.com/STheDevN/Cashflow` (`main`)  
**Current Verification:** `compileall` clean · **`pytest -v`: 27 passed, 0 failed** · Alembic schema at revision `0002_auth_tokens`

---

## 1. Executive Summary

CashFlow IQ MVP is functionally built with a redesigned Streamlit fintech UI, isolated multi-workspace data architecture, decimal-safe financial calculations, deterministic 30/60/90-day cash-flow forecasting, CSV imports (including payments), bulk PDF/image invoice & bill uploads with optional Groq/Gemini AI extraction, persistent signed session tokens, password reset flow, and a data-grounded AI assistant.

Before exposing the app to real users on the public internet, several **security, persistence, and configuration steps** are mandatory (listed in Section 5).

---

## 2. Everything That Is Implemented

### 2.1 Authentication, Sessions & Workspace Onboarding
| ID / Area | Status | Details |
|---|---|---|
| Register / Login / Logout (AUTH-01, AUTH-02) | **Implemented** | Email/password auth with `bcrypt` hashing (`src/utils/security.py`), email & password whitespace trimming, clear case-sensitivity error guidance. |
| Persistent Login Sessions | **Implemented** | 256-bit random token signed via `itsdangerous` HMAC (`SESSION_SECRET`), SHA-256 hash stored in `user_sessions` table (7-day expiry), revoked immediately on Sign Out or password reset. |
| Password Reset Flow (AUTH-05) | **Implemented** | Single-use 6-digit hashed reset codes in `password_reset_tokens` (30-min expiry). Sends email via **Resend** when configured; shows dev code only in non-production (`APP_ENV != production`). |
| Workspace Creation & Settings (AUTH-03, AUTH-04) | **Implemented** | Business name, type, base currency (locked after invoices/payables exist to prevent mixed-currency totals), timezone, opening cash balance & effective date, minimum cash threshold, alert window days, AI consent toggle. |
| Clean Dynamic Onboarding | **Implemented** | Split executive hero auth screen (no input placeholders). **Step 1 of 2:** company details & opening cash (starts completely empty, no auto-demo data). **Step 2 of 2:** bulk PDF/image document upload & AI extraction hub (smooth transition without sidebar flicker, skippable). |
| Server-Side Workspace Isolation | **Implemented** | Every business-owned record is scoped to `business_id` and verified via `assert_workspace_access()`. Tested against cross-workspace read/write/hijack attempts. |

### 2.2 Dashboard / Overview (`pages/overview.py`)
- KPI cards (with tabular numerals & icons): **Current Cash Balance**, **Outstanding Receivables**, **Outstanding Payables**, **Projected Cash (30d Est.)**, plus net receivables subtitle.
- Expandable calculation breakdown explaining every metric (`DASH-07`).
- Date-range filter (`This Month`, `Last 30 Days`, `Last 90 Days`, `This Quarter`, `Year to Date`).
- **Cash In vs Out** grouped bar chart & **30-Day Projected Cash Balance (Estimate)** line/area chart with minimum threshold line (unified Plotly theme).
- Pre-opening excluded transaction notice (when applicable).
- Active in-app alerts with one-click **Dismiss**.
- Actionable **Overdue Invoices**, **Upcoming Payables**, and newest-first **Recent Activity** tables.
- Interactive 4-step quick-start onboarding strip when a workspace has zero records.

### 2.3 Customers & Suppliers (`pages/customers.py`, `pages/suppliers.py`)
- Create, edit, search, archive, and restore (preserving historical invoice/payable links).
- Duplicate-name disambiguation in all dropdowns (`unique_option_labels()`).
- Detail view displaying contact details and linked invoices / payables with balances.
- Validated CSV import with preview, duplicate detection, email normalization, and `AuditLog` tracking.

### 2.4 Invoices & Receivables (`pages/invoices.py`)
- Manual invoice creation/editing with subtotal, informational tax, total, issue date, due date, optional expected collection date, description, and notes.
- Lifecycle statuses: `Draft`, `Unpaid`, `Partially paid`, `Paid`, `Overdue`, **`Partially paid · Overdue`**, `Cancelled`.
- Full/partial payment recording, payment reversal (reverses linked cash ledger entry cleanly), and overpayment tracking as separate **`unapplied_credit`** (never negative balances).
- Guard preventing reverting paid invoices to `draft` or cancelling invoices with active payments.
- **Receivables Aging** chart & table (`Current`, `1–30`, `31–60`, `61–90`, `90+ days`) + top customers by outstanding balance.
- **CSV Import:** both **Invoices** and **Invoice Payments Received** (with downloadable templates, preview, duplicate detection, archived-customer flagging, and size/header validation).
- **Document Upload (INV-07, INV-08):** upload PDF/PNG/JPG/JPEG/WEBP invoices, extract fields for mandatory human review, attach to existing invoices, inline image preview, download, and delete.

### 2.5 Payables & Expenses (`pages/payables.py`)
- Create/edit/cancel supplier bills and business expenses with default + custom categories, supplier linking, bill date, optional due date, and optional expected payment date.
- Preserve `— Uncategorized —` when editing uncategorized records.
- Partial/full payment recording with overpayment guard and payment reversal.
- **"Also record full payment right now"** option on create.
- Category breakdown horizontal bar chart and table.
- **CSV Import:** both **Expenses / Payables** (ignores cancelled records during duplicate detection) and **Payable Payments Made** (disambiguates duplicate descriptions via `bill_date`).
- **Document Upload:** upload PDF/PNG/JPG/JPEG/WEBP bills & receipts, extract fields for review, attach/preview/download/delete.

### 2.6 Unified Bulk Upload Center (`pages/upload_center.py` & `src/utils/upload_hub.py`)
- Permanent sidebar page (**Operations → Upload Documents**) AND Step 2 of workspace onboarding.
- Side-by-side bulk uploaders for **Customer Invoices** and **Supplier Bills & Expenses**.
- Inline **"Enable Groq AI / Gemini AI"** consent button.
- Batch extraction with progress bar (`Groq Vision` for images, `Groq text` / `local regex` for PDFs via optional `pypdf`, `Gemini multimodal` if Gemini is active).
- Per-document editable review forms with optional **"Already paid in full?"** toggle (updates current cash immediately), auto-creating new customers/suppliers, attaching original documents, and refreshing alerts.

### 2.7 Cash Flow & Deterministic Forecasting (`pages/cash_flow.py`)
- Canonical single-source-of-truth `CashTransaction` ledger enforcing uniqueness on `(business_id, source_type, source_id)` so payments are never double-counted.
- Opening balance effective-date protection (consistent across `get_cash_balance`, `get_period_summary`, and `get_cash_trend`).
- Live dynamic form for **Actual Manual Cash Movements** (`inflow`, `outflow`, `adjustment`) and **One-off Planned Cash Items** (`inflow`, `outflow` only).
- **30 / 60 / 90-day deterministic forecast** by day/week/month:
  - Uses `expected_collection_date` / `expected_payment_date` when set, otherwise `due_date`.
  - Does **not** silently assume overdue invoices are collected immediately (excluded & disclosed explicitly).
  - Flags mid-week/mid-month minimum threshold dips accurately even if period closing recovers.
  - Surfaces past-dated planned entries and unscheduled/overdue payables in the **Assumptions** tab.
  - Reconciling interactive chart + projection table.

### 2.8 Reports, Alerts, AI Assistant & Settings
- **Reports & Exports (`pages/reports.py`):** Date-filtered **Cash Flow Summary** (Opening, Inflows, Outflows, **Adjustments**, Closing), **Receivables Summary**, and **Payables & Expense Summary** (including `Paid` column and donut chart), formula-safe CSV exports (`sanitize_csv_cell`), and printable HTML/PDF executive summary.
- **In-App Alerts (`src/services/alert_service.py`):** Overdue invoices, overdue/upcoming payables, and low projected cash. Supports dismiss/resolve lifecycle; auto-resolved alerts re-fire if the risk recurs while respecting manual dismissals.
- **Grounded AI Assistant (`pages/ai_assistant.py`, `src/ai/`):** Answers questions strictly from pre-calculated backend metrics with period & data-basis disclosures and jump links to relevant pages. Supports **Groq** (`llama-3.3-70b-versatile`), **Google Gemini** (`gemini-2.0-flash`), and **local deterministic fallback** (works with zero API keys). Enforces explicit workspace consent.
- **Settings (`pages/settings.py`):** Business profile, alert thresholds, custom income/expense categories, alert history, AI consent toggle, CSV import history, audit log viewer, persistent JSON workspace backup download, and workspace deletion (with name confirmation).

### 2.9 Database Schema & Migrations
- **17 tables** synchronized between `src/database/models.py` and Alembic migrations:
  - `0001_initial_schema.py`: `users`, `businesses`, `business_memberships`, `customers`, `suppliers`, `categories`, `invoices`, `invoice_payments`, `payables`, `payable_payments`, `cash_transactions`, `attachments`, `alerts`, `audit_logs`, `import_logs`
  - `0002_auth_tokens.py`: `user_sessions`, `password_reset_tokens`
- Decimal-safe `Numeric(14, 2)` columns and Python `Decimal` (`ROUND_HALF_UP`) math everywhere.
- Relative SQLite URLs resolve strictly to `D:/cashflow/cashflow_iq.db`.

### 2.10 UI & Theme
- `.streamlit/config.toml` + `src/utils/ui_helpers.py`: Deep slate-navy sidebar, soft cool-slate canvas (`#f4f6fa`), elevated white cards, tabular numerals, pill tabs, accessible icon+text+color badges, unified `style_plotly_fig()` chart theme, and flash messages surviving `st.rerun()`.

### 2.11 Automated Test Suite (`tests/` — 27 passing tests)
- `test_attachments.py` (3 tests): PDF/PNG upload/download/delete/audit, extension & magic-byte validation, cross-workspace isolation, extraction parsing & Groq Vision consent gating.
- `test_authorization.py` (4 tests): auth validation, cross-workspace denial, currency-change lock, relative SQLite resolution, password whitespace stripping, persistent session signing/tampering/revocation, single-use password reset revoking sessions.
- `test_cashflow_forecast.py` (7 tests): non-premature cash movement, opening-date protection, forecast assumptions/thresholds, mid-week dip & past planned disclosure, period/trend reconciliation & newest-first activity, recurring alerts & non-INR AI check, mocked Groq API consent & request format.
- `test_invoice_calculations.py` (9 tests): partial/full payments, combined overdue status, unapplied credit overpayment, draft/cancelled exclusion, decimal precision & reversal, CSV validation/duplicates, paid-to-draft guard, party import audit logging & archived customer flagging, invoice payments CSV import.
- `test_payables.py` (4 tests): partial payable payments & overpayment guard, expense CSV import, cancelled payable duplicate skip, payable payments CSV import disambiguation.

---

## 3. What Is NOT Implemented Yet

### Deferred P1 Features (PRD Section 6)
- **Recurring expenses & recurring invoices** (scheduled auto-generation without duplicating paid history).
- **Automated email reminders** for overdue invoices & upcoming bills (only password-reset email via Resend is implemented).
- **Multi-user workspaces & role-based permissions** (`business_memberships` table exists, UI supports single owner only; no invite flow or role switcher yet).
- **Forecast what-if scenarios** (adjusting collection/payment delays without modifying real records).
- **Scheduled report delivery** (emailing weekly/monthly summaries).
- **Native PDF binary export** (currently exports a printable HTML summary meant to be saved as PDF via browser print).
- **Advanced customer payment-behaviour analytics** (average days to pay, late-payment score).
- **Dedicated local OCR engine (`PaddleOCR`)** (currently uses Groq Vision / Gemini multimodal + optional `pypdf` embedded text; scanned PDFs need image screenshots unless OCR is added).
- **Individual payment-row sub-tables** on Customer & Supplier detail pages (currently shows invoice/payable totals with Paid & Balance columns).

### Deferred P2 Features
- Bank statement import & assisted reconciliation / live bank feeds.
- Accounting software integrations (Tally, Zoho Books, QuickBooks, etc.).
- Payment gateway integrations (Razorpay, Stripe) & initiating payments.
- Multi-currency aggregation with live exchange rates.
- Multi-branch / multi-entity consolidation & workspace switcher UI.
- Native mobile app.
- GST / income tax return filing & payroll processing (explicit MVP non-goals).

### Current Technical / Deployment Gaps
- **Cloud object storage for attachments:** `AttachmentService` stores files on local disk (`uploads/`). On ephemeral hosts like Streamlit Community Cloud, uploaded PDFs/images are lost on container restart/redeploy until Cloudflare R2 / S3 is wired in.
- **Native `HttpOnly` cookie sessions:** Persistent login currently uses a signed, DB-verified `?session=` URL query parameter (because Streamlit lacks a native Python `set_cookie()` API). Safe against forgery/reuse after Sign Out, **but** URLs should not be shared or screenshot while logged in.
- **`st.secrets` fallback in `src/config/settings.py`:** Currently reads `os.getenv(...)` and `.env`. On Streamlit Community Cloud, you should verify/add a `st.secrets` fallback so Secrets are always picked up reliably.
- **Incomplete full JSON backup:** `Settings → Privacy & Data → Prepare Full Workspace Export` does not yet include `categories`, `invoice_payments`, `payable_payments`, `planned` cash items, `alerts`, or `audit_logs`.
- **Minor UX/data polish:**
  - `src/utils/money.py` `to_decimal()` does not strip `AED`, `S$`, `C$`, `A$` prefixes (only commas and `₹`/`$`/`€`/`£`).
  - `src/schemas/party.py` `PartyUpdate` does not reject whitespace-only `name`.
  - `src/ai/assistant.py` local fallback matches `"overdue"` before `"due this week"` and omits clickable `references` for `"top customer"` questions.
  - `InvoiceService.update_invoice()` allows lowering `total_amount` below `amount_paid` (excess becomes `unapplied_credit` without an explicit confirmation dialog).
  - SQLAlchemy logs `SAWarning` on SQLite for `Decimal` columns (does not occur on PostgreSQL).
  - Excel `.xlsx` import is not yet wired up (CSV, PDF, and images only).
  - No automated rate limiting / brute-force lockout on login or password-reset endpoints yet.
  - No automated CI workflow (e.g., GitHub Actions running `pytest` on push).

---

## 4. Everything Required Before Deployment

### A. Critical Security Actions (Do First)
- [ ] **Rotate your Groq API key** (the key previously pasted into `.env.example` should be deleted & regenerated in the Groq console). Never put real keys in `.env.example` or commit `.env`.
- [ ] **Generate and set a strong `SESSION_SECRET`** (at least 32 random bytes, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`). Keep it constant in deployment secrets so sessions survive container restarts.
- [ ] **Set `APP_ENV=production`** so password-reset codes are never displayed in the UI.
- [ ] **Verify `.env`, `.session_secret`, `cashflow_iq.db`, and `uploads/` are NOT tracked by Git** (all are already in `.gitignore`).

### B. Commit & Push Pending Local Changes
Your latest local changes are **not pushed to GitHub yet**. Uncommitted updates include:
- UI redesign (`.streamlit/config.toml`, `ui_helpers.py`, `app.py`, `overview.py`, etc.)
- Bulk PDF/image upload hub (`pages/upload_center.py`, `src/utils/upload_hub.py`, `src/services/attachment_service.py`, `src/ai/document_extractor.py`, `tests/test_attachments.py`)
- Persistent sessions & password reset (`migrations/versions/0002_auth_tokens.py`, `auth_service.py`, `models.py`, `schemas/auth.py`)
- Relative SQLite path fix & whitespace trimming

Run before deploying:
```powershell
git status
git add .
git commit -m "Add UI redesign, PDF/image AI upload hub, persistent sessions, and password reset"
git push
```

### C. Production Database (Mandatory for Real Data)
- [ ] Provision a **PostgreSQL** database (recommended free option: **Neon PostgreSQL**).
- [ ] Do **NOT** use local SQLite on Streamlit Community Cloud (ephemeral disk wipes data on reboot/sleep).
- [ ] Run migrations once against PostgreSQL:
  ```powershell
  $env:DATABASE_URL="postgresql://USER:PASSWORD@HOST/DB?sslmode=require"
  & "C:\Users\SAHIL NALE\AppData\Local\Programs\Python\Python312\python.exe" -m alembic upgrade head
  ```
- [ ] Enable automated backups / point-in-time recovery on Neon (check free-tier retention limits).

### D. Optional External Services (Configure as Needed)
| Variable | Purpose | Required? |
|---|---|---|
| `DATABASE_URL` | Neon PostgreSQL connection string | **Yes** (for real users) |
| `SESSION_SECRET` | HMAC key for persistent login tokens | **Yes** |
| `APP_ENV` | Set to `production` | **Yes** |
| `AI_ENABLED` / `AI_PROVIDER` | `true` / `groq` (or `gemini` / `local`) | Optional |
| `GROQ_API_KEY` | Groq text + Vision extraction + AI Assistant | Optional |
| `GROQ_MODEL` / `GROQ_VISION_MODEL` | Defaults: `llama-3.3-70b-versatile` / `meta-llama/llama-4-scout-17b-16e-instruct` | Optional |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | Alternative AI provider | Optional |
| `RESEND_API_KEY` + `REMINDER_FROM_EMAIL` | Email delivery for Forgot Password codes | **Yes** in production if using password reset |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` / `R2_BUCKET_NAME` | Permanent attachment storage | Future upgrade (code currently uses local `uploads/`) |

### E. Dependencies & Hosting Configuration
- [ ] Ensure `pypdf>=4.0.0` is installed in the deployed environment (already in `requirements.txt`) for PDF text extraction.
- [ ] Verify `pyarrow>=12.0.0,<25.0.0` stays pinned so NumPy 1.26.x environments don't break.
- [ ] Select **Python 3.12** on Streamlit Community Cloud.
- [ ] Add a `st.secrets` fallback in `src/config/settings.py` if deployed secrets are not automatically injected into `os.environ`.
- [ ] Note: on Streamlit Community Cloud free tier, apps sleep after inactivity (~10–30s cold wake-up) and local `uploads/` files are ephemeral — plan Cloudflare R2/S3 before storing critical receipts long term.

### F. Legal, Privacy & Pre-Launch QA
- [ ] **Clear disclaimer & terms:** Keep the operational-visibility disclaimer visible (not GST/tax filing, bookkeeping, or regulated advice).
- [ ] **Privacy policy & consent (India DPDP Act 2023 if serving Indian users):** Document what financial data is stored, retention/deletion process, and third-party AI processing (Groq/Gemini). Obtain qualified legal review before public launch.
- [ ] **Run full automated verification:**
  ```powershell
  python -m compileall -q app.py pages src sample_data tests migrations
  pytest -v
  ```
- [ ] **Live end-to-end UAT on the deployed URL:**
  1. Register account → refresh browser (`F5`) → confirm login persists.
  2. Sign Out → confirm old `?session=` URL no longer logs in.
  3. Complete Step 1 (company details) → smooth transition to Step 2 (no flicker).
  4. Enable AI consent → upload 1 PDF invoice + 1 photo bill → extract → review → save → verify Dashboard KPIs, Receivables/Payables, Forecast, and Attachments preview/download.
  5. Record a partial payment → confirm balance & cash update once (no double-counting).
  6. Test CSV import (invoices, expenses, payments) + duplicate warning.
  7. Test Reports date filter, CSV export reconciliation, and printable HTML summary.
  8. Test AI Assistant questions (fact vs estimate disclosures).
  9. Test Forgot Password flow (with Resend configured).
  10. Test workspace isolation with a second account.
