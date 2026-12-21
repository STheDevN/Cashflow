# CashFlow IQ — Financial Command Centre for Small Businesses

**Know what you have, what you are owed, what you need to pay, and what your cash position may look like next.**

CashFlow IQ is a practical financial visibility and cash-flow planning web application built with **Python, Streamlit, SQLAlchemy, Alembic, Pydantic, and Plotly**. It runs locally on **SQLite** out of the box and supports **PostgreSQL (e.g., Neon)** for production deployments.

> **Disclaimer:** CashFlow IQ is an operational cash-flow visibility tool for the MVP scope. It does **not** file GST/taxes, replace statutory bookkeeping, connect to bank accounts, initiate payments, or provide regulated financial/tax/legal advice.

---

## Features Implemented

- **Authentication & Isolated Workspaces:** Email/password registration and login (`bcrypt`), business profile, currency, timezone, opening cash balance (with effective date), minimum cash threshold, and strict server-side `business_id` authorization.
- **Dashboard / Overview:** KPI summary cards (current cash, receivables, payables, 30-day projected cash), calculation breakdown expanders, cash-in vs cash-out chart, 30-day forecast chart, active alerts, overdue invoices, upcoming payables, and recent activity.
- **Customers & Suppliers:** Create, edit, search, archive/restore (preserving historical links), CSV import, and detailed linked invoice/payable history.
- **Invoices & Receivables:** Manual creation, editing, draft/issued/cancelled lifecycle, full and partial payments, overpayment tracking as separate unapplied credit, combined status labels (e.g., `Partially paid · Overdue`), receivables aging buckets (`Current`, `1–30`, `31–60`, `61–90`, `90+ days`), and validated CSV import with duplicate detection.
- **Payables & Expenses:** Create bills/expenses, categories, supplier linking, partial/full payment recording, cancellation guards, category breakdown chart, and validated CSV import.
- **Cash Flow & Deterministic Forecast Engine:** Canonical idempotent `CashTransaction` ledger (prevents double-counting), opening-balance effective-date protection, manual & one-off planned entries, reversals, and transparent 30/60/90-day projections with contributing assumptions and minimum-threshold breach flags.
- **Reports & Exports:** Date-filtered Cash Flow Summary, Receivables Summary, and Payables & Expense Summary, formula-safe CSV exports, and printable HTML/PDF executive summary.
- **In-App Alerts:** Overdue invoices, overdue/upcoming payables, and low projected cash alerts with dismiss/resolve lifecycle and history.
- **Grounded AI Assistant:** Answers natural-language questions strictly from backend-computed, authorized workspace metrics. Works offline with zero API keys using a deterministic grounded fallback, and optionally supports **Gemini API** when `GEMINI_API_KEY` is configured and external AI consent is enabled in Settings.
- **Privacy, Audit Trail & Data Controls:** Consent toggle for external AI, CSV import history, audit logs for financial changes, full JSON workspace backup export, and workspace deletion.

---

## Project Structure

```text
cashflow-iq/
├── app.py
├── pages/
│   ├── overview.py
│   ├── invoices.py
│   ├── payables.py
│   ├── customers.py
│   ├── suppliers.py
│   ├── cash_flow.py
│   ├── reports.py
│   ├── ai_assistant.py
│   └── settings.py
├── src/
│   ├── config/
│   │   └── settings.py
│   ├── database/
│   │   ├── connection.py
│   │   ├── models.py
│   │   └── repositories/
│   ├── schemas/
│   ├── services/
│   │   ├── auth_service.py
│   │   ├── customer_service.py
│   │   ├── supplier_service.py
│   │   ├── invoice_service.py
│   │   ├── payment_service.py
│   │   ├── receivables_service.py
│   │   ├── payables_service.py
│   │   ├── cashflow_service.py
│   │   ├── forecast_service.py
│   │   ├── report_service.py
│   │   ├── alert_service.py
│   │   └── csv_import_service.py
│   ├── ai/
│   │   ├── assistant.py
│   │   ├── prompts.py
│   │   └── data_context.py
│   └── utils/
├── tests/
│   ├── conftest.py
│   ├── test_invoice_calculations.py
│   ├── test_cashflow_forecast.py
│   ├── test_payables.py
│   └── test_authorization.py
├── migrations/
├── sample_data/
├── alembic.ini
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## Quick Start

### 1. Install dependencies

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment (optional)

```bash
copy .env.example .env   # or cp .env.example .env
```

By default, CashFlow IQ uses a local SQLite database (`cashflow_iq.db`). To use PostgreSQL (e.g., Neon), set `DATABASE_URL` in `.env`.

### 3. Run database migrations (optional for SQLite; required for PostgreSQL)

```bash
alembic upgrade head
```

*(On first run in local mode, the app also initializes missing tables automatically.)*

### 4. Start the application

```bash
streamlit run app.py
```

1. Register an account on the **Create Account** tab.
2. Create your business workspace (keep **"Load realistic sample business data"** checked to explore immediately).
3. You can also test CSV imports using the files in `sample_data/`.

---

## Running Tests

```bash
pytest -v
```

Tests run against an isolated in-memory SQLite database and cover:
- Invoice totals, partial/full payments, combined overdue labels, overpayments, and reversals
- Decimal-safe monetary arithmetic
- Draft/cancelled exclusion from receivables and aging buckets
- Cash-flow ledger idempotency and opening-balance effective-date rules
- 30/60/90-day deterministic forecast assumptions, overdue exclusion disclosure, and minimum-cash threshold breaches
- Payables partial payments, overpayment guards, and cancellation checks
- CSV validation and duplicate detection
- Grounded AI assistant responses
- Authentication and strict cross-workspace data isolation

---

## Optional External AI Configuration

To enable Gemini phrasing in the AI Assistant:
1. Set `GEMINI_API_KEY=your_key_here` in `.env`.
2. Restart the app.
3. Open **Settings → Privacy & Data** and enable **"Allow summarized workspace metrics to be sent to the configured Gemini AI provider"**.

When unconfigured or consent is disabled, the AI Assistant continues working locally with deterministic grounded responses.
