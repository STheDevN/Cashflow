# Product Requirements Document (PRD)

## CashFlow IQ --- Financial Command Centre for Small Businesses

**Document version:** 1.0\
**Status:** Initial product definition\
**Product type:** Web application / SaaS\
**Primary audience:** Small businesses, micro and small enterprises,
freelancers, and service-based businesses\
**Working name:** CashFlow IQ

------------------------------------------------------------------------

## 1. Executive Summary

CashFlow IQ is a financial operations platform that helps small-business
owners understand, manage, and plan their business cash flow without
needing advanced accounting knowledge.

Many small businesses maintain financial information across
spreadsheets, invoice files, messaging apps, notebooks, and accounting
tools. This makes it difficult to answer basic but critical questions:

-   How much cash does the business currently have?
-   How much money are customers expected to pay, and when?
-   Which supplier or operating payments are due?
-   Which invoices are overdue?
-   Will the business have enough cash to meet upcoming obligations?
-   What actions should the owner take to reduce cash-flow risk?

CashFlow IQ brings these operational financial records into one place.
It provides invoice and payment tracking, receivables and payables
management, cash-flow projections, alerts, reports, and an AI assistant
that explains financial information in plain language.

The product is not intended to replace a full accounting, tax, banking,
or enterprise resource planning system in its initial release. It is a
practical financial visibility and planning tool.

### Product vision

Make cash-flow visibility and financial planning accessible to every
small-business owner.

### Core product promise

**Know what you have, what you are owed, what you need to pay, and what
your cash position may look like next.**

------------------------------------------------------------------------

## 2. Problem Statement

Small businesses often experience cash-flow uncertainty even when they
have sales and active customers. Revenue recorded on an invoice does not
necessarily mean cash has been received. At the same time, rent,
salaries, supplier bills, subscriptions, and other expenses may become
due.

When receivables, payables, and cash balances are tracked separately,
owners may lack a reliable picture of their near-term financial
position.

### Key problems

1.  **Fragmented financial information:** Invoices, expenses, customer
    details, and payment records are stored in different places.
2.  **Poor receivables visibility:** Owners may not know which customers
    have unpaid or overdue invoices.
3.  **Missed payment obligations:** Upcoming supplier bills and
    recurring expenses can be overlooked.
4.  **Limited forward planning:** Owners often understand their current
    balance but cannot estimate their future cash position.
5.  **Manual reporting:** Preparing monthly summaries and reviewing
    trends takes time.
6.  **Low financial interpretability:** Raw tables and figures do not
    always explain what is changing or what needs attention.

### Product opportunity

Provide one lightweight workspace that turns manually entered or
imported business records into clear financial status, forecasts, and
actionable insights.

------------------------------------------------------------------------

## 3. Goals and Non-Goals

### 3.1 Product goals

-   Give business owners a consolidated view of cash, receivables, and
    payables.
-   Make it easy to record, import, and manage invoices and financial
    transactions.
-   Identify overdue invoices and upcoming payment obligations.
-   Generate transparent cash-flow projections for configurable future
    periods.
-   Explain important financial movements and risks in understandable
    language.
-   Reduce manual effort in routine financial monitoring and reporting.
-   Build trust through traceable calculations, clear assumptions, and
    editable source records.

### 3.2 Non-goals for the MVP

The MVP will not:

-   Replace a professional accounting or bookkeeping platform.
-   File GST, income tax, or other statutory returns.
-   Provide regulated investment, lending, or tax advice.
-   Initiate payments or hold customer funds.
-   Connect directly to bank accounts or payment networks.
-   Automatically reconcile every bank transaction.
-   Support complex multi-entity consolidation.
-   Provide payroll processing.
-   Guarantee that forecasts will match actual future cash flow.
-   Make autonomous financial decisions or execute transactions.

------------------------------------------------------------------------

## 4. Target Users and Personas

### Persona A: Small-business owner

**Profile:** Owns a small retail, trading, service, or distribution
business.

**Needs:** - Understand available cash. - Track customer dues and
supplier payments. - See upcoming obligations. - Avoid cash shortages.

**Pain points:** - Relies on spreadsheets or notebooks. - Follows up
with customers manually. - Has limited time to prepare reports.

### Persona B: Service-business owner

**Profile:** Runs an agency, consultancy, studio, or small
professional-services firm.

**Needs:** - Track project invoices and payment milestones. - Monitor
delayed client payments. - Plan for salaries, contractors, rent, and
subscriptions. - Estimate cash availability between projects.

### Persona C: Freelancer or independent professional

**Profile:** Works with multiple clients and receives irregular
payments.

**Needs:** - Track invoices and payment dates. - Understand monthly
income and expenses. - Identify clients with repeated late payments. -
Set aside money for upcoming expenses.

### Primary MVP persona

The initial product should prioritize an owner or operator of a small
service-based business with recurring expenses and multiple customer
invoices. This creates a manageable first use case while remaining
relevant to other small businesses.

------------------------------------------------------------------------

## 5. Product Principles

1.  **Clarity over complexity:** Show the most important financial
    information first.
2.  **User-confirmed records:** Imported or extracted information must
    be reviewable before it affects financial totals.
3.  **Transparent calculations:** Every important number should be
    explainable and traceable to underlying records.
4.  **AI as an assistant, not the source of truth:** AI may summarize
    and explain computed results but must not invent amounts or silently
    modify records.
5.  **Useful without integrations:** Users must be able to get value
    through manual entry and file import.
6.  **Progressive sophistication:** Start with reliable core workflows;
    add automation and integrations after validation.
7.  **Privacy by design:** Financial records should be accessible only
    to authorized users.

------------------------------------------------------------------------

## 6. MVP Scope

### P0 --- Required for MVP

-   User registration, login, and business workspace.
-   Business profile and currency settings.
-   Dashboard with cash position, receivables, payables, and key alerts.
-   Customer and supplier records.
-   Invoice creation and management.
-   Expense and payable entry.
-   Payment recording and invoice status updates.
-   CSV import for supported records.
-   Cash-flow projection using recorded and scheduled transactions.
-   Basic reports and date filters.
-   AI-generated explanations grounded in application data.
-   Data export and account-level data controls.

### P1 --- After MVP validation

-   Invoice upload and OCR-assisted data extraction.
-   Recurring expenses and recurring invoices.
-   Automated email reminders.
-   Custom categories and tags.
-   Multiple users with role-based permissions.
-   Forecast scenarios and what-if analysis.
-   More detailed customer payment-behaviour analysis.
-   Scheduled report delivery.

### P2 --- Later opportunities

-   Bank statement import and assisted reconciliation.
-   Accounting software integrations.
-   Payment gateway integrations.
-   Multi-branch or multi-entity support.
-   Mobile application.
-   Advanced anomaly detection.
-   Industry-specific templates.

------------------------------------------------------------------------

## 7. Information Architecture

The primary navigation should contain:

1.  **Overview**
2.  **Invoices**
3.  **Receivables**
4.  **Payables & Expenses**
5.  **Cash Flow**
6.  **Customers**
7.  **Suppliers**
8.  **Reports**
9.  **AI Assistant**
10. **Settings**

The MVP may combine Receivables with Invoices and Suppliers with
Payables if that produces a simpler interface. The underlying data model
should still distinguish these concepts.

------------------------------------------------------------------------

## 8. Functional Requirements

Priority definitions: - **P0:** Must be included in the MVP. - **P1:**
Important enhancement after MVP. - **P2:** Future capability.

### 8.1 Authentication and business workspace

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  AUTH-01          Users can                           P0 Valid
                   register with                          registration
                   email and                              creates a user
                   password.                              account and
                                                          starts an
                                                          authenticated
                                                          session.

  AUTH-02          Users can log in                    P0 Only
                   and log out.                           authenticated
                                                          users can access
                                                          protected
                                                          business data.

  AUTH-03          Users can create                    P0 Workspace stores
                   a business                             business name,
                   workspace.                             business type,
                                                          base currency,
                                                          and timezone.

  AUTH-04          Users can edit                      P0 Changes are
                   business                               saved and
                   settings.                              reflected in
                                                          relevant views.

  AUTH-05          Users can reset                     P1 A secure reset
                   a forgotten                            flow is
                   password.                              available.

  AUTH-06          A user can                          P2 Workspace
                   belong to                              switching
                   multiple                               preserves data
                   workspaces.                            isolation.
  ------------------------------------------------------------------------

### 8.2 Dashboard / Overview

The dashboard is the primary landing page and should answer the owner's
most important questions at a glance.

**Required dashboard elements:**

-   Current cash balance (user-entered opening/current balance and
    subsequent recorded movements).
-   Total outstanding receivables.
-   Total outstanding payables.
-   Net receivables position.
-   Overdue receivables.
-   Upcoming payments.
-   Expected cash position at the end of the selected forecast period.
-   Cash-in versus cash-out trend.
-   Recent financial activity.
-   Alerts requiring attention.

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  DASH-01          Display key                         P0 Cards show
                   financial                              values for the
                   summary cards.                         selected
                                                          workspace and
                                                          date context.

  DASH-02          Display overdue                     P0 Only unpaid
                   receivables.                           invoice balances
                                                          past their due
                                                          dates are
                                                          included.

  DASH-03          Display upcoming                    P0 Unpaid
                   payables.                              obligations due
                                                          within the
                                                          configured
                                                          window are
                                                          listed.

  DASH-04          Display cash-in                     P0 Chart values
                   and cash-out                           reconcile with
                   trends.                                included
                                                          transactions for
                                                          the selected
                                                          period.

  DASH-05          Display recent                      P0 Activity is
                   activity.                              ordered newest
                                                          first and links
                                                          to the relevant
                                                          record.

  DASH-06          Allow date-range                    P1 Dashboard
                   filtering.                             metrics and
                                                          charts update
                                                          consistently
                                                          when the range
                                                          changes.

  DASH-07          Explain how each                    P0 A help
                   metric is                              description or
                   calculated.                            drill-down shows
                                                          the calculation
                                                          and included
                                                          records.
  ------------------------------------------------------------------------

### 8.3 Customer management

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  CUST-01          Create a                            P0 Name is
                   customer record.                       required; email,
                                                          phone, address,
                                                          and notes are
                                                          optional.

  CUST-02          Edit and archive                    P0 Archived
                   customers.                             customers remain
                                                          linked to
                                                          historical
                                                          records.

  CUST-03          View                                P0 The customer
                   customer-level                         detail page
                   invoices and                           shows linked
                   payments.                              financial
                                                          records and
                                                          outstanding
                                                          balance.

  CUST-04          Search and                          P1 Search supports
                   filter                                 customer name
                   customers.                             and available
                                                          contact fields.

  CUST-05          Show customer                       P1 Paid, partially
                   payment history.                       paid, and
                                                          overdue invoices
                                                          are visible.
  ------------------------------------------------------------------------

### 8.4 Supplier management

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  SUP-01           Create and edit                     P0 Supplier name is
                   supplier                               required;
                   records.                               contact details
                                                          are optional.

  SUP-02           Archive                             P0 Historical
                   suppliers.                             expenses and
                                                          payable records
                                                          remain intact.

  SUP-03           View                                P1 Linked payable
                   supplier-level                         records are
                   obligations and                        displayed with
                   payment history.                       current
                                                          balances.
  ------------------------------------------------------------------------

### 8.5 Invoice management

Invoices represent money expected from customers. The product must
distinguish an invoice's total amount from the remaining unpaid balance.

**Invoice fields:** - Invoice number. - Customer. - Issue date. - Due
date. - Currency. - Line-item description (optional for MVP). -
Subtotal. - Tax amount (optional; informational unless configured). -
Total amount. - Amount paid. - Outstanding balance. - Status. - Notes
and attachment reference.

  -------------------------------------------------------------------------
  ID               Requirement                    Priority Acceptance
                                                           criteria
  ---------------- ----------------- --------------------- ----------------
  INV-01           Create an invoice                    P0 Required fields
                   manually.                               are validated
                                                           and the invoice
                                                           is saved.

  INV-02           Edit an invoice.                     P0 Changes are
                                                           reflected in the
                                                           invoice detail
                                                           and relevant
                                                           summaries.

  INV-03           View invoice list                    P0 User can search,
                   and detail.                             filter, sort,
                                                           and open an
                                                           invoice.

  INV-04           Track invoice                        P0 Status is
                   status.                                 derived
                                                           consistently
                                                           from due date,
                                                           total, and
                                                           recorded
                                                           payments.

  INV-05           Record a full or                     P0 Payment reduces
                   partial payment.                        outstanding
                                                           balance and
                                                           updates status.

  INV-06           Mark an invoice                      P0 Cancelled
                   as                                      invoices are
                   void/cancelled.                         excluded from
                                                           active
                                                           receivables and
                                                           forecasts.

  INV-07           Upload invoice                       P1 Supported files
                   documents.                              are stored
                                                           securely and
                                                           linked to the
                                                           invoice.

  INV-08           Extract invoice                      P1 Extracted fields
                   fields using                            are presented
                   OCR/AI.                                 for user review
                                                           before saving.

  INV-09           Import invoices                      P0 Import validates
                   from CSV.                               columns, dates,
                                                           amounts,
                                                           duplicates, and
                                                           row errors
                                                           before
                                                           committing.
  -------------------------------------------------------------------------

**Invoice status rules:**

-   **Draft:** Not yet issued or confirmed.
-   **Unpaid:** Issued, no payment recorded, and not past due.
-   **Partially paid:** Some payment received, with a remaining balance.
-   **Paid:** Outstanding balance is zero.
-   **Overdue:** Outstanding balance is greater than zero and current
    date is after due date.
-   **Cancelled:** Voided by the user.

Status precedence should ensure that a partially paid invoice can also
be overdue. The interface may display a combined label such as
"Partially paid · Overdue" rather than losing either fact.

### 8.6 Receivables

Receivables are the amounts customers still owe.

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  REC-01           Show total                          P0 Sum of positive
                   outstanding                            outstanding
                   receivables.                           balances on
                                                          active invoices.

  REC-02           Show overdue                        P0 Sum of
                   receivables.                           outstanding
                                                          balances on
                                                          invoices past
                                                          due.

  REC-03           Show ageing                         P1 Balances are
                   buckets.                               grouped into
                                                          current, 1--30,
                                                          31--60, 61--90,
                                                          and 90+ days
                                                          overdue.

  REC-04           Filter by                           P0 Filters update
                   customer and due                       the list and
                   date.                                  totals.

  REC-05           Show expected                       P1 Forecast uses
                   collection                             due date unless
                   dates.                                 a user-defined
                                                          expected date is
                                                          supplied.
  ------------------------------------------------------------------------

### 8.7 Payables and expenses

Payables represent money the business expects to pay. Expenses are
categorized business outflows; a payable may be created from an expense
or entered independently.

**Payable/expense fields:** - Description. - Supplier (optional). -
Category. - Amount. - Transaction or bill date. - Due date (optional). -
Expected payment date. - Status. - Notes. - Attachment reference
(optional).

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  PAY-01           Create an                           P0 User can enter
                   expense or                             amount,
                   payable.                               category, date,
                                                          and description.

  PAY-02           Record a payment                    P0 Outstanding
                   against a                              amount decreases
                   payable.                               and payment is
                                                          recorded.

  PAY-03           Track due and                       P0 Unpaid
                   overdue                                obligations past
                   payables.                              due are marked
                                                          overdue.

  PAY-04           Categorize                          P0 Each record has
                   expenses.                              one category;
                                                          user can select
                                                          from defaults.

  PAY-05           Support                             P1 Recurrence
                   recurring                              creates
                   expenses.                              scheduled future
                                                          obligations
                                                          without
                                                          duplicating paid
                                                          history.

  PAY-06           Import expenses                     P0 Invalid rows are
                   from CSV.                              identified
                                                          before import.

  PAY-07           Edit or cancel a                    P0 Historical
                   payable.                               payment records
                                                          remain
                                                          auditable.
  ------------------------------------------------------------------------

### 8.8 Cash-flow management and forecasting

This is a core differentiator. Cash-flow projections must be based on
explicit assumptions and recorded data.

**MVP forecast inputs:** - Opening cash balance. - Expected invoice
collections. - Scheduled payable payments. - Recorded income and
expenses. - User-entered one-off expected inflows and outflows. -
Recurring transactions, when supported.

**MVP forecast outputs:** - Projected closing cash balance by
day/week/month. - Expected cash inflows. - Expected cash outflows. - Net
cash movement. - Lowest projected cash balance in the selected period. -
Dates when projected balance falls below a user-defined minimum
threshold.

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  CF-01            Set an opening                      P0 User can enter
                   cash balance.                          the starting
                                                          balance and
                                                          effective date.

  CF-02            Record cash                         P0 Transactions
                   inflows and                            affect cash
                   outflows.                              movement once
                                                          and are
                                                          traceable.

  CF-03            Generate a                          P0 Projection uses
                   30/60/90-day                           eligible
                   projection.                            scheduled and
                                                          expected
                                                          records.

  CF-04            Display                             P0 Chart and
                   projected cash                         tabular values
                   balance over                           reconcile.
                   time.                                  

  CF-05            Configure a                         P1 The system flags
                   minimum cash                           projected
                   threshold.                             balances below
                                                          the threshold.

  CF-06            Create what-if                      P2 User can adjust
                   scenarios.                             collection or
                                                          payment
                                                          assumptions
                                                          without changing
                                                          actual records.

  CF-07            Explain forecast                    P0 Forecast view
                   assumptions.                           shows which
                                                          records and
                                                          assumptions
                                                          contribute to
                                                          the projection.
  ------------------------------------------------------------------------

**Forecasting approach for MVP:**

Use a deterministic, explainable calculation engine rather than machine
learning as the first forecasting method.

For each period:

`Projected closing cash = Opening cash + Expected inflows - Expected outflows`

Expected invoice collection date: 1. Use a user-entered expected
collection date when available. 2. Otherwise use invoice due date. 3. Do
not silently assume that every overdue invoice will be collected
immediately. 4. Clearly label the forecast as an estimate.

Expected payable date: 1. Use a user-entered expected payment date when
available. 2. Otherwise use the payable due date. 3. If no due date
exists, include it only when the user has provided an expected date or
explicitly configured a default rule.

Actual and projected values must be visually distinguished.

### 8.9 Alerts and reminders

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  ALERT-01         Flag overdue                        P0 Alert is
                   invoices.                              generated when
                                                          an active
                                                          invoice has an
                                                          outstanding
                                                          balance after
                                                          its due date.

  ALERT-02         Flag upcoming                       P0 Obligations due
                   payables.                              within the
                                                          configured alert
                                                          window are
                                                          shown.

  ALERT-03         Flag low                            P1 Alert is shown
                   projected cash.                        when projected
                                                          balance crosses
                                                          the configured
                                                          threshold.

  ALERT-04         Let users                           P1 Alert state is
                   dismiss or mark                        stored and
                   alerts as                              visible in alert
                   resolved.                              history.

  ALERT-05         Send email                          P1 Email is sent
                   reminders.                             only when the
                                                          user enables
                                                          reminders and
                                                          configures
                                                          recipients.
  ------------------------------------------------------------------------

MVP alerts should be visible inside the application. External email or
messaging notifications can follow later.

### 8.10 Reports

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  REP-01           Generate a                          P0 Report shows
                   cash-flow                              opening balance,
                   summary.                               inflows,
                                                          outflows, and
                                                          closing balance
                                                          for a selected
                                                          period.

  REP-02           Generate                            P0 Report shows
                   receivables                            outstanding,
                   summary.                               overdue, and
                                                          paid invoice
                                                          totals.

  REP-03           Generate                            P0 Report shows
                   payables and                           obligations and
                   expense summary.                       categorized
                                                          outflows.

  REP-04           Filter reports                      P0 All report
                   by date range.                         totals respond
                                                          to the selected
                                                          period.

  REP-05           Export reports                      P0 Exported records
                   to CSV.                                match the
                                                          filtered
                                                          on-screen data.

  REP-06           Export a                            P1 PDF includes
                   printable PDF                          business name,
                   summary.                               date range,
                                                          totals, and
                                                          generation date.
  ------------------------------------------------------------------------

### 8.11 AI financial assistant

The AI assistant should make the platform easier to understand. It
should answer questions using data retrieved from the user's workspace
and calculations performed by the application.

**Example questions:** - "How much do customers currently owe me?" -
"Which invoices are overdue?" - "What payments are due this week?" -
"Why is my projected cash balance decreasing?" - "Which customers
account for the largest outstanding balances?" - "Summarize this month's
cash flow." - "What should I review before the end of the month?"

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  AI-01            Answer questions                    P0 Answers are
                   about workspace                        grounded in
                   financial data.                        authorized
                                                          workspace data.

  AI-02            Summarize                           P0 Summary uses
                   cash-flow                              calculated
                   position.                              metrics returned
                                                          by the
                                                          application.

  AI-03            Explain overdue                     P0 Answer
                   receivables and                        identifies
                   upcoming                               relevant records
                   payables.                              and dates.

  AI-04            Show the period                     P0 Responses
                   and data basis                         disclose the
                   used.                                  reporting period
                                                          and relevant
                                                          assumptions.

  AI-05            Provide links to                    P1 User can open
                   relevant                               invoices or
                   records.                               transactions
                                                          referenced in an
                                                          answer.

  AI-06            Suggest actions                     P1 Suggestions are
                   for user review.                       clearly advisory
                                                          and require user
                                                          action.

  AI-07            Modify financial                    P2 Any future write
                   records through                        action requires
                   chat.                                  explicit
                                                          confirmation and
                                                          audit logging.
  ------------------------------------------------------------------------

**AI safety and reliability rules:**

-   The AI must not calculate authoritative totals from raw
    conversational context when a backend calculation is available.
-   The application should retrieve and calculate data first, then pass
    structured results to the model.
-   The model must not invent invoices, customers, amounts, dates, or
    payment statuses.
-   If information is missing, the assistant must say so.
-   Responses should distinguish facts from estimates and suggestions.
-   The assistant must not provide tax, legal, lending, or investment
    advice.
-   Sensitive financial data must not be sent to an AI provider unless
    the product's privacy terms and user consent permit it.
-   AI output must never silently update the database.

### 8.12 CSV import and data validation

  ------------------------------------------------------------------------
  ID               Requirement                   Priority Acceptance
                                                          criteria
  ---------------- ---------------- --------------------- ----------------
  IMP-01           Download sample                     P0 Templates show
                   CSV templates.                         required columns
                                                          and accepted
                                                          formats.

  IMP-02           Upload CSV                          P0 Supported files
                   files.                                 are parsed and
                                                          previewed.

  IMP-03           Validate rows                       P0 Invalid rows
                   before import.                         show actionable
                                                          error messages.

  IMP-04           Detect likely                       P0 Potential
                   duplicates.                            duplicates are
                                                          flagged before
                                                          committing.

  IMP-05           Confirm import.                     P0 Only validated
                                                          and
                                                          user-confirmed
                                                          rows are saved.

  IMP-06           Show import                         P1 User can review
                   history.                               file name, date,
                                                          result, and row
                                                          counts.
  ------------------------------------------------------------------------

------------------------------------------------------------------------

## 9. Core Business Rules and Calculations

These rules should be implemented centrally in the backend and reused by
dashboards, reports, forecasts, and AI responses.

### 9.1 Outstanding invoice balance

`Outstanding balance = Invoice total - Sum of valid payments`

The outstanding balance cannot be less than zero. Overpayments should be
represented as a separate credit or unapplied amount rather than
creating a negative receivable silently.

### 9.2 Total receivables

`Total receivables = Sum of outstanding balances for active invoices`

Draft and cancelled invoices are excluded.

### 9.3 Overdue receivables

`Overdue receivables = Sum of outstanding balances where due date < today`

Only active invoices with a positive outstanding balance are included.

### 9.4 Outstanding payables

`Outstanding payable = Payable amount - Sum of valid payments against payable`

### 9.5 Cash movement

Cash movement should be based on recorded cash transactions, not merely
invoice creation.

-   Creating an invoice does not increase cash.
-   Recording an invoice payment creates an inflow.
-   Creating a payable does not reduce cash.
-   Recording a payable payment creates an outflow.
-   Cancelled or reversed transactions must not be counted as active
    cash movement.

### 9.6 Cash balance

`Closing cash = Opening cash + Recorded inflows - Recorded outflows`

The system must define an effective date for the opening balance and
avoid double-counting transactions before that date.

### 9.7 Forecast balance

`Projected closing cash = Current cash + Forecast inflows - Forecast outflows`

Actual and projected cash should not be combined without clear labels.

### 9.8 Currency handling

-   Each workspace has a base currency in the MVP.
-   Financial calculations should use decimal-safe numeric types, not
    floating-point arithmetic.
-   The MVP should not aggregate different currencies without an
    explicit exchange-rate process.
-   Currency formatting should follow the workspace setting.

### 9.9 Date and timezone handling

-   Store timestamps consistently in UTC where appropriate.
-   Store business dates as date values when time-of-day is not
    meaningful.
-   Display dates using the workspace timezone and preferred format.
-   Clearly define whether due dates are inclusive or overdue begins on
    the following calendar day.

------------------------------------------------------------------------

## 10. User Journeys

### Journey A: First-time setup

1.  User registers.
2.  User creates a business workspace.
3.  User enters business name, business type, base currency, and opening
    cash balance.
4.  User lands on an onboarding dashboard.
5.  User is guided to add customers, suppliers, invoices, and expenses.
6.  Dashboard begins showing financial information as records are added.

**Success condition:** User can reach a meaningful first dashboard
without connecting a bank account.

### Journey B: Create and track an invoice

1.  User opens Invoices.
2.  User selects Create Invoice.
3.  User selects or creates a customer.
4.  User enters invoice number, issue date, due date, and amount.
5.  User reviews and saves.
6.  Invoice appears in the invoice list and receivables summary.
7.  User records a payment when money is received.
8.  Outstanding balance and invoice status update.

**Success condition:** The user can see exactly how much remains unpaid
and when it is due.

### Journey C: Record a business expense

1.  User opens Payables & Expenses.
2.  User selects Add Expense or Payable.
3.  User enters description, category, amount, and relevant dates.
4.  User saves the record.
5.  The obligation appears in payables and the forecast when applicable.
6.  User records payment when paid.

**Success condition:** The obligation is visible without prematurely
reducing actual cash.

### Journey D: Review future cash position

1.  User opens Cash Flow.
2.  User selects 30, 60, or 90 days.
3.  System calculates expected inflows and outflows.
4.  User views the projected balance chart and period breakdown.
5.  User opens the assumptions list to inspect contributing invoices and
    payables.
6.  User adjusts expected collection/payment dates where needed.

**Success condition:** User understands the forecast and can identify
the records driving a potential cash shortage.

### Journey E: Ask the AI assistant

1.  User opens AI Assistant.
2.  User asks a question about the business.
3.  Backend identifies the relevant data query and retrieves authorized
    records.
4.  Calculation services produce structured metrics.
5.  AI generates a plain-language response from those results.
6.  The response includes the period and links or references to
    supporting records where available.

**Success condition:** The response is accurate, explainable, and does
not fabricate financial facts.

------------------------------------------------------------------------

## 11. UX and Interface Requirements

### 11.1 Design direction

-   Modern, clean, professional SaaS interface.
-   Prioritize readability and information hierarchy.
-   Use restrained color to distinguish positive, warning, overdue, and
    neutral states.
-   Avoid overcrowding the dashboard with too many charts.
-   Provide clear empty states for new businesses.
-   Use consistent currency, date, and number formatting.
-   Ensure key actions are discoverable and accessible.

### 11.2 Dashboard layout proposal

**Top area** - Workspace name and date context. - Primary action: Add
transaction or Create invoice.

**Summary cards** - Current cash. - Receivables. - Payables. - Projected
closing cash.

**Middle area** - Cash inflow/outflow chart. - Forecast cash balance
chart.

**Lower area** - Overdue invoices. - Upcoming payments. - Recent
activity. - Alerts and recommended reviews.

### 11.3 Important UX states

Every data-driven screen must support: - Loading state. - Empty state. -
Error state with recovery guidance. - Success feedback after save. -
Validation feedback. - No-results state for filters. - Permission-denied
state where applicable.

### 11.4 Accessibility

-   Use readable contrast.
-   Support keyboard navigation for primary workflows.
-   Associate form labels with inputs.
-   Do not communicate status using color alone.
-   Provide meaningful text alternatives for charts and icons.
-   Use clear error messages.

------------------------------------------------------------------------

## 12. Data Model --- Initial Logical Schema

The following is a proposed logical model. Final database types and
constraints should be decided during technical design.

### 12.1 User

-   `id`
-   `name`
-   `email`
-   `password_hash` or external authentication identifier
-   `created_at`
-   `updated_at`

### 12.2 Business

-   `id`
-   `name`
-   `business_type`
-   `base_currency`
-   `timezone`
-   `owner_user_id`
-   `created_at`
-   `updated_at`

### 12.3 BusinessMembership

-   `id`
-   `business_id`
-   `user_id`
-   `role`
-   `created_at`

### 12.4 Customer

-   `id`
-   `business_id`
-   `name`
-   `email`
-   `phone`
-   `address`
-   `notes`
-   `archived_at`
-   `created_at`
-   `updated_at`

### 12.5 Supplier

-   `id`
-   `business_id`
-   `name`
-   `email`
-   `phone`
-   `address`
-   `notes`
-   `archived_at`
-   `created_at`
-   `updated_at`

### 12.6 Invoice

-   `id`
-   `business_id`
-   `customer_id`
-   `invoice_number`
-   `issue_date`
-   `due_date`
-   `currency`
-   `subtotal`
-   `tax_amount`
-   `total_amount`
-   `status`
-   `notes`
-   `created_at`
-   `updated_at`

### 12.7 InvoicePayment

-   `id`
-   `business_id`
-   `invoice_id`
-   `amount`
-   `payment_date`
-   `payment_method`
-   `reference`
-   `notes`
-   `created_at`

### 12.8 Payable

-   `id`
-   `business_id`
-   `supplier_id`
-   `description`
-   `category_id`
-   `amount`
-   `bill_date`
-   `due_date`
-   `expected_payment_date`
-   `status`
-   `notes`
-   `created_at`
-   `updated_at`

### 12.9 PayablePayment

-   `id`
-   `business_id`
-   `payable_id`
-   `amount`
-   `payment_date`
-   `payment_method`
-   `reference`
-   `notes`
-   `created_at`

### 12.10 CashTransaction

-   `id`
-   `business_id`
-   `transaction_type` (inflow/outflow/adjustment)
-   `source_type`
-   `source_id`
-   `amount`
-   `transaction_date`
-   `category_id`
-   `description`
-   `is_reversed`
-   `created_at`

The system must avoid double-counting payment records if cash
transactions are generated from invoice and payable payments. Choose one
canonical approach: either derive cash movements from payment records or
create linked cash transaction records with idempotent generation.

### 12.11 Category

-   `id`
-   `business_id`
-   `name`
-   `category_type`
-   `is_default`
-   `created_at`

### 12.12 Attachment

-   `id`
-   `business_id`
-   `entity_type`
-   `entity_id`
-   `storage_key`
-   `file_name`
-   `mime_type`
-   `file_size`
-   `uploaded_by`
-   `created_at`

### 12.13 Alert

-   `id`
-   `business_id`
-   `alert_type`
-   `severity`
-   `title`
-   `description`
-   `related_entity_type`
-   `related_entity_id`
-   `status`
-   `created_at`
-   `resolved_at`

### 12.14 AuditLog

-   `id`
-   `business_id`
-   `user_id`
-   `action`
-   `entity_type`
-   `entity_id`
-   `before_snapshot`
-   `after_snapshot`
-   `created_at`

### Data isolation requirement

Every business-owned record must include or be securely scoped to a
`business_id`. Every backend query must enforce workspace authorization.
A user must never be able to access another business's records by
changing an identifier in a request.

------------------------------------------------------------------------

## 13. Technical Architecture --- Suggested MVP

The architecture should prioritize delivery speed while keeping the
business logic independent of the UI.

### Suggested stack

  -----------------------------------------------------------------------
  Layer                   Suggested technology    Purpose
  ----------------------- ----------------------- -----------------------
  UI                      Streamlit               Fast MVP interface and
                                                  data workflows

  Language                Python                  Backend logic,
                                                  calculations, AI
                                                  integration

  Database                PostgreSQL on Neon      Persistent relational
                                                  data

  ORM                     SQLAlchemy              Data access and schema
                                                  mapping

  Migrations              Alembic                 Version-controlled
                                                  database changes

  Data validation         Pydantic                Validate inputs and
                                                  structured outputs

  Charts                  Plotly                  Dashboard and forecast
                                                  visualizations

  OCR                     PaddleOCR               Optional local document
                                                  text extraction

  AI                      Gemini API or another   Natural-language
                          model provider          explanations and
                                                  assistance

  File storage            Cloudflare R2 or        Invoice attachments
                          compatible object       
                          storage                 

  Hosting                 Streamlit Community     MVP deployment
                          Cloud or suitable       
                          application host        
  -----------------------------------------------------------------------

Technology choices are provisional. Confirm current free-tier limits,
data-processing terms, regional availability, and production suitability
before launch.

### Architecture principles

-   Keep business calculations in independent service modules.
-   Keep database access separate from UI code.
-   Use a service layer for invoices, payments, receivables, payables,
    forecasts, and reports.
-   Keep AI prompts and provider calls isolated behind an AI service
    interface.
-   Store secrets in environment variables or a managed secret store.
-   Use database migrations from the beginning.
-   Add automated tests for financial calculations and data isolation.
-   Avoid putting critical business logic directly inside Streamlit page
    scripts.

### Proposed project structure

``` text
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
│   │   ├── invoice_service.py
│   │   ├── payment_service.py
│   │   ├── receivables_service.py
│   │   ├── payables_service.py
│   │   ├── cashflow_service.py
│   │   ├── forecast_service.py
│   │   ├── report_service.py
│   │   └── alert_service.py
│   ├── ai/
│   │   ├── assistant.py
│   │   ├── prompts.py
│   │   └── data_context.py
│   └── utils/
├── tests/
│   ├── test_invoice_calculations.py
│   ├── test_cashflow_forecast.py
│   ├── test_payables.py
│   └── test_authorization.py
├── migrations/
├── sample_data/
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

This structure should allow a future migration from Streamlit to a
separate frontend, such as Next.js, without rewriting the core financial
services.

------------------------------------------------------------------------

## 14. API and Integration Requirements

The MVP can use internal Python service functions rather than exposing a
public REST API. If a separate frontend is introduced, these services
can be exposed through FastAPI endpoints.

### Potential external services

  -----------------------------------------------------------------------
  Service                 MVP usage               Required secret
  ----------------------- ----------------------- -----------------------
  Neon PostgreSQL         Persistent database     Database connection
                                                  string

  Gemini or alternative   AI assistant            Provider API key
  LLM                                             

  Resend or alternative   Optional reminders      Email API key
  email provider                                  

  Cloudflare R2           Optional invoice file   Account credentials and
                          storage                 bucket configuration

  PaddleOCR               Local OCR processing    No external API key for
                                                  local execution
  -----------------------------------------------------------------------

Do not make optional services mandatory for the first usable release.
The app should remain functional if AI, email, OCR, or object storage is
not configured.

------------------------------------------------------------------------

## 15. Security, Privacy, and Compliance

Financial information is sensitive. Security must be considered from the
first implementation.

### Requirements

-   Use secure authentication and password handling.
-   Enforce workspace-level authorization on every data operation.
-   Use TLS for network connections.
-   Store secrets outside source control.
-   Validate file type, size, and content before processing uploads.
-   Restrict attachment access using private storage and short-lived
    access links.
-   Avoid logging full invoice contents, credentials, or unnecessary
    personal information.
-   Maintain audit history for important financial record changes.
-   Provide a way to export user data.
-   Provide a way to request account and data deletion.
-   Define retention and backup policies before production launch.
-   Disclose any third-party AI processing and obtain appropriate user
    consent.
-   Do not use customer financial records to train models without
    explicit permission and a clear legal basis.

### India-specific considerations

If the product is offered in India, assess applicable requirements under
the Digital Personal Data Protection Act, 2023 and rules in force at
launch. Obtain qualified legal and tax review before making compliance
claims. The MVP should not present itself as a GST filing or statutory
accounting product.

------------------------------------------------------------------------

## 16. Non-Functional Requirements

  -----------------------------------------------------------------------
  Area                                Requirement
  ----------------------------------- -----------------------------------
  Performance                         Common dashboard and list views
                                      should load within approximately
                                      2--3 seconds under normal MVP data
                                      volumes and hosting conditions.

  Reliability                         Financial writes must be
                                      transactional; partial updates must
                                      not leave inconsistent balances.

  Accuracy                            Monetary calculations use
                                      decimal-safe types and tested
                                      business rules.

  Security                            Workspace isolation is enforced
                                      server-side, not only in the UI.

  Scalability                         Service and data layers should
                                      support future API/frontend
                                      separation.

  Maintainability                     Business logic is modular,
                                      documented, and covered by
                                      automated tests.

  Usability                           A first-time user should be able to
                                      create an invoice and record an
                                      expense without training.

  Observability                       Application errors should be logged
                                      without exposing sensitive
                                      financial data.

  Portability                         Data can be exported in common
                                      formats such as CSV.

  Accessibility                       Primary workflows should be
                                      keyboard-accessible and use clear
                                      labels and contrast.
  -----------------------------------------------------------------------

Performance targets are initial engineering goals, not guarantees;
validate them with representative hosting and data volumes.

------------------------------------------------------------------------

## 17. Analytics and Success Metrics

### North-star metric

**Weekly active businesses that review or update their cash-flow
position.**

This metric reflects whether the product is becoming part of the owner's
regular financial-management routine.

### Activation metrics

-   Percentage of registered users who create a business workspace.
-   Percentage who enter an opening cash balance.
-   Percentage who add at least one customer or supplier.
-   Percentage who create or import an invoice.
-   Percentage who record an expense or payable.
-   Percentage who view their cash-flow forecast within the first
    session or first week.

### Engagement metrics

-   Weekly active workspaces.
-   Invoices created or imported per active workspace.
-   Payments recorded per active workspace.
-   Forecast views per active workspace.
-   Reports generated.
-   AI assistant usage and helpfulness feedback.

### Outcome metrics

-   Percentage of active workspaces with up-to-date receivables and
    payables.
-   Percentage of overdue invoices reviewed.
-   Percentage of forecasts with user-confirmed assumptions.
-   User-reported time saved on financial tracking.
-   User-reported improvement in awareness of upcoming cash obligations.

### Quality metrics

-   Invoice extraction correction rate (once OCR is introduced).
-   CSV import failure rate.
-   Financial calculation defect rate.
-   AI answer grounding and factuality review score.
-   Application error rate.

Do not optimize only for AI chat volume. The product's value is better
measured by reliable financial visibility and repeat usage.

------------------------------------------------------------------------

## 18. Risks and Mitigations

  -----------------------------------------------------------------------
  Risk                    Impact                  Mitigation
  ----------------------- ----------------------- -----------------------
  Users enter incomplete  Forecasts and summaries Show data completeness
  or inaccurate records.  become misleading.      indicators and clearly
                                                  disclose assumptions.

  Users mistake forecasts Poor business decisions Label forecasts as
  for guaranteed          and loss of trust.      estimates and show
  outcomes.                                       contributing records.

  AI produces incorrect   Financial               Use deterministic
  financial statements.   misinformation.         calculations,
                                                  structured context,
                                                  citations to records,
                                                  and safe fallback
                                                  responses.

  Financial data is       Severe privacy and      Enforce authorization
  exposed across          trust impact.           in every
  workspaces.                                     repository/service
                                                  query and test
                                                  cross-workspace access.

  OCR misreads invoice    Incorrect records.      Require human review
  amounts or dates.                               and confirmation before
                                                  saving extracted
                                                  fields.

  MVP scope expands       Delayed release.        Protect P0 scope and
  excessively.                                    defer integrations and
                                                  advanced automation.

  Hosting or free-tier    Poor user experience.   Validate provider
  limitations interrupt                           limits, configure
  availability.                                   backups, and choose
                                                  production hosting
                                                  based on expected
                                                  usage.

  Cash movements are      Incorrect cash          Establish a canonical
  double-counted.         position.               transaction model and
                                                  test idempotency.
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 19. MVP Delivery Plan

An indicative solo-developer sequence. Actual duration depends on
experience, testing depth, and deployment complexity.

### Phase 0 --- Product and technical foundation

-   Finalize core terminology and calculation rules.
-   Create repository and environment configuration.
-   Set up PostgreSQL and migrations.
-   Define models, schemas, and service boundaries.
-   Add sample business data.

**Exit criteria:** Database schema and core calculations are documented
and testable.

### Phase 1 --- Workspace and financial records

-   Authentication and business workspace.
-   Customer and supplier management.
-   Invoice creation and listing.
-   Payable and expense creation.
-   Payment recording.
-   Basic validation and error handling.

**Exit criteria:** A user can manage the core records and payment status
end to end.

### Phase 2 --- Dashboard and cash-flow engine

-   Opening cash balance.
-   Receivables and payables calculations.
-   Cash transaction logic.
-   Dashboard summary cards and charts.
-   30/60/90-day deterministic forecast.
-   Forecast assumptions and drill-down.

**Exit criteria:** Dashboard and forecast values reconcile with
underlying records and automated tests.

### Phase 3 --- Import, reports, and alerts

-   CSV templates and import preview.
-   Duplicate detection and validation.
-   Cash-flow, receivables, and payables reports.
-   In-app overdue and upcoming-payment alerts.
-   CSV exports.

**Exit criteria:** Users can bring in existing records and produce
useful summaries.

### Phase 4 --- AI assistant and product polish

-   Data-grounded question answering.
-   Cash-flow summaries and explanations.
-   Links to supporting records.
-   Empty states, onboarding, responsive layout, and error handling.
-   Security review and deployment.

**Exit criteria:** AI answers are grounded in application calculations,
and the product is usable in a real pilot.

### Phase 5 --- Pilot and iteration

-   Recruit a small group of target business owners.
-   Observe onboarding and core workflows.
-   Collect feedback on terminology, data entry, forecasts, and trust.
-   Fix high-severity defects.
-   Reassess P1 features based on observed needs.

**Exit criteria:** Pilot users can independently maintain records and
use the dashboard to review cash position.

------------------------------------------------------------------------

## 20. Testing Strategy

### Unit tests

Test: - Invoice outstanding balance. - Partial and full payments. -
Overpayment handling. - Invoice status transitions. - Receivables
totals. - Payables totals. - Cash balance calculation. - Forecast date
allocation. - Currency precision and rounding. - Recurring transaction
generation, when implemented.

### Integration tests

Test: - Database writes and reads. - Invoice-to-payment relationships. -
Payable-to-payment relationships. - CSV import validation and commit. -
Dashboard aggregation. - AI context retrieval. - Attachment
authorization.

### Security tests

Test: - Unauthenticated access. - Cross-workspace record access. -
Unauthorized record updates and deletions. - File access control. -
Secret leakage in logs and errors.

### User acceptance tests

A pilot user should be able to: 1. Create a workspace. 2. Enter an
opening cash balance. 3. Add a customer and supplier. 4. Create an
invoice. 5. Record a partial payment. 6. Add a payable. 7. Record a
payable payment. 8. Review dashboard totals. 9. Review a 30-day
forecast. 10. Export a report.

------------------------------------------------------------------------

## 21. Open Product Decisions

These decisions should be resolved before or during implementation:

1.  **Initial target segment:** Service businesses, retailers,
    freelancers, or a narrow combination?
2.  **Workspace model:** Single owner initially, or multi-user access in
    the first release?
3.  **Opening cash:** One combined cash balance, or separate cash/bank
    accounts?
4.  **Invoice tax fields:** Informational tax amount only, or
    configurable tax line items?
5.  **Payment methods:** Free-text method or a predefined list?
6.  **Forecast collection assumptions:** Due date by default, or
    user-configurable expected collection date required?
7.  **Document support:** Is invoice upload important enough to move
    into MVP, or should CSV/manual entry come first?
8.  **Deployment and privacy:** Is the first release a private portfolio
    demo, a closed pilot, or a public product?
9.  **Currency scope:** Single base currency for MVP, with
    multi-currency deferred?
10. **AI provider:** Which provider best fits cost, quality, data
    handling, and availability requirements?

Recommended MVP defaults: - Start with service businesses. - Support one
workspace owner initially, while designing the schema for future
memberships. - Use one base currency per workspace. - Support manual
entry and CSV import first. - Use deterministic forecasting. - Keep OCR,
email automation, bank connections, and advanced AI actions out of P0.

------------------------------------------------------------------------

## 22. Definition of MVP Done

CashFlow IQ MVP is ready for a controlled pilot when:

-   A user can register and create a business workspace.
-   A user can create customers, suppliers, invoices, expenses, and
    payables.
-   A user can record full and partial payments.
-   Receivables and payables totals are correct and traceable.
-   Dashboard metrics reconcile with the underlying records.
-   A user can view a 30/60/90-day cash-flow projection with explicit
    assumptions.
-   Overdue invoices and upcoming obligations are visible.
-   CSV import validates data before saving.
-   Reports can be filtered and exported.
-   The AI assistant answers supported questions using calculated,
    authorized data.
-   Core financial calculations have automated tests.
-   Workspace data isolation has been tested.
-   Secrets are not committed to the repository.
-   Errors and empty states are handled clearly.
-   A pilot user can complete the primary workflows without developer
    intervention.

------------------------------------------------------------------------

## 23. Product Summary

CashFlow IQ should begin as a dependable financial operations
workspace---not an AI chatbot wrapped around a dashboard.

The first release should solve a focused, recurring problem: helping a
small-business owner understand outstanding customer payments, upcoming
business obligations, and the likely cash position ahead.

The product's foundation is accurate records, clear calculations, and
explainable forecasts. AI should make those capabilities easier to
understand, not substitute for them.

**Build order:** Reliable records → accurate calculations → useful
dashboard → explainable forecast → grounded AI assistance → integrations
and automation.
