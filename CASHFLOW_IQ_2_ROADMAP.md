# CashFlow IQ 2.0 — Manager Review Mapping & Upgrade Roadmap

**Date:** 2026-12-23  
**Source:** CashFlow IQ — Application Review & Product Audit

Every suggestion from the manager review is mapped below to its concrete module, phase, and delivery status.

---

## Phase 1 — Production Readiness & Safety

| # | Manager Suggestion | Mapped Change / File | Status |
|---|---|---|---|
| 1.1 | Rotate exposed Groq API key & set `SESSION_SECRET`, `APP_ENV=production` | Manual secret rotation in Groq console + Streamlit Cloud / `.env` | **Ops Action (Manual)** |
| 1.2 | Streamlit `st.secrets` support | `src/config/settings.py` reads `os.getenv` first, then `st.secrets` safely | **Done (2.0)** |
| 1.3 | Complete, restorable workspace backup (all tables) | `src/services/backup_service.py` — Backup v2.0 exporting all 13 business tables + atomic validated `restore_backup()` | **Done (2.0)** |
| 1.4 | Login & password-reset rate limiting | `src/utils/security.py` (`AuthRateLimiter`) + `src/services/auth_service.py` (5 failures / 15 min lockout, resets on success) | **Done (2.0)** |
| 1.5 | GitHub Actions CI/CD (compile, migrate, drift check, pytest) | `.github/workflows/ci.yml` running on every push/PR to `main` | **Done (2.0)** |
| 1.6 | Require confirmation when invoice edit creates unapplied credit | `pages/invoices.py` edit form shows exact financial impact + explicit confirmation checkbox | **Done (2.0)** |
| 1.7 | Money & party input validation hardening | `src/utils/money.py` strips `AED`/`S$`/`C$`/`A$`; `src/schemas/party.py` rejects whitespace-only `name` | **Done (2.0)** |
| 1.8 | Production PostgreSQL deployment & test run | CI `verify-postgres` job in `.github/workflows/ci.yml` runs migrations, drift check & pytest on Postgres 16; Neon DB provisioning remains manual | **CI Ready / Neon Manual** |
| 1.9 | Persistent object storage for attachments (R2/S3) | `AttachmentService` refactored with pluggable `StorageBackend` + Cloudflare R2 (`R2StorageBackend` via `boto3`, local fallback for dev) | **Done (Sprint 2)** |
| 1.10 | Replace URL-based session token with `HttpOnly` cookie | Streamlit lacks native `set_cookie()`; added Active Sessions + **Sign Out All Devices** + DB-backed `AuthRateLimit` + mandatory `SESSION_SECRET` in production; `HttpOnly` cookies tracked for FastAPI/Next.js phase | **Hardened (Constraint)** |
| 1.11 | Monitoring & structured error tracking | `src/utils/observability.py` (secret-redacted JSON logging + optional Sentry DSN hook) + pre-launch checklist in Settings | **Done (Sprint 2)** |
| 1.12 | Privacy policy & DPDP Act 2023 legal review | External legal review before public launch | **Ops Action (Manual)** |

---

## Phase 2 — Product Quality & UX

| # | Manager Suggestion | Mapped Change / File | Status |
|---|---|---|---|
| 2.1 | **Financial Health Centre** (4-part insights: What happened, Why it matters, Supporting records, Next action) | `src/services/health_service.py` + `pages/financial_health.py` (Collection risk, Cash pressure, Customer concentration, Expense spike, Sales-vs-cash divergence, Data completeness + transparent 0–100 score) | **Done (2.0)** |
| 2.2 | **Customer & supplier financial intelligence** (avg days to pay, invoiced vs collected, repeat-late only at ≥2 late invoices, spending trends) | `src/services/analytics_service.py` + upgraded `pages/customers.py` & `pages/suppliers.py` | **Done (2.0)** |
| 2.3 | **KPI drill-downs & trends** (jump from metric → contributing records; vs prior 30d delta) | `pages/overview.py` enhanced KPI sub-deltas + quick drill-down buttons | **Done (2.0)** |
| 2.4 | **Daily Action Centre** on Overview | `pages/overview.py` surfaces top 3 Financial Health priorities with direct jump actions | **Done (2.0)** |
| 2.5 | **AI Copilot intent fixes & richer explanations** (combined overdue+upcoming, top-customer refs, MoM comparison, honest "insufficient data" fallback) | `src/ai/data_context.py` + `src/ai/assistant.py` + `pages/ai_assistant.py` | **Done (2.0)** |
| 2.6 | **Real-world pilot validation** (5–10 small-business owners) | `InsightTelemetryService` (`insight_events` table, feedback buttons, JSON export) + `PILOT_GUIDE.md` observation script ready; live sessions next | **Instrumented (Pilot Next)** |

---

## Phase 3 — Product Intelligence & Forecasting

| # | Manager Suggestion | Mapped Change / File | Status |
|---|---|---|---|
| 3.1 | **3-scenario forecast** (`Optimistic`, `Base Case` history-adjusted, `Conservative`) | `src/services/forecast_service.py` + `pages/cash_flow.py` (preserves conservative baseline!) | **Done (2.0)** |
| 3.2 | **Interactive what-if simulation** (delay days, extra expense, collection slippage % — read-only, never alters DB) | `src/services/forecast_service.py` (`simulate_what_if`) + `pages/cash_flow.py` sliders | **Done (2.0)** |
| 3.3 | **Expense trend analysis / category spikes** | `src/services/health_service.py` & `src/services/analytics_service.py` (current 30d vs prior 30d) | **Done (2.0)** |
| 3.4 | **Recurring invoices & expenses** | Scheduled recurrence rules without duplicating paid history | **Next Sprint (2.1)** |
| 3.5 | **Forecast vs actual tracking over time** | `forecast_snapshots` table + `ForecastSnapshotService` + **Forecast vs. Actual Accuracy** section in Cash Flow + SME benchmark backtest | **Done (Sprint 2)** |

---

## Phase 4 — Expansion

| # | Manager Suggestion | Status |
|---|---|---|
| 4.1 | Automated email payment reminders / follow-up drafts | Deferred until pilot validates owner preference |
| 4.2 | Multi-user workspaces & role-based permissions UI | Deferred (schema ready via `business_memberships`) |
| 4.3 | Accounting software integrations (Tally, Zoho Books, QuickBooks) | Deferred |
| 4.4 | Bank statement import & assisted reconciliation | Deferred |
| 4.5 | Native binary PDF report generation | Deferred (printable HTML/PDF exists) |
| 4.6 | Multi-currency aggregation & multi-branch consolidation | Deferred |
| 4.7 | Dedicated local OCR (`PaddleOCR`) for scanned PDFs | Deferred (Groq Vision/Gemini multimodal handles images) |

---

## Recommended Navigation Structure (2.0)

1. **Command Centre:** `Overview` · **`Financial Health`** *(new)* · `Cash Flow & Forecast`
2. **Operations:** `Upload Documents` · `Invoices & Receivables` · `Payables & Expenses` · `Customers` · `Suppliers`
3. **Insights:** `Reports & Exports` · **`AI Copilot`** *(upgraded)*
4. **Workspace:** `Settings`
