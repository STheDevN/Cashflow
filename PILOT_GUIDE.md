# CashFlow IQ — Pilot Validation Guide (User Value Testing)

**Goal:** Measure whether real small-business owners **use Financial Health insights and forecasts to make actual decisions**, not just whether they find the dashboard attractive.

**Recommended Cohort:** 5–10 small-business owners (mix of service agencies, consultants, wholesalers/traders).  
**Rule of Thumb:** Watch silently. Do **not** explain buttons or guide them unless they are completely stuck for 60+ seconds.

---

## 1. Pre-Session Checklist (Ops)

- [ ] Rotate any previously exposed API keys and configure strong `SESSION_SECRET`.
- [ ] Run PostgreSQL (`alembic upgrade head`) + **Cloudflare R2** (`STORAGE_BACKEND=r2`, `R2_*` vars).
- [ ] Set `APP_ENV=production` and optional `SENTRY_DSN` for crash monitoring.
- [ ] Verify `Settings → Pre-Launch Safety Checklist` shows no unexpected blockers.
- [ ] Confirm participants use anonymized/sample records or have reviewed your privacy notice.

---

## 2. Five Unscripted Observation Tasks

| # | Prompt to give the owner | What you are watching for |
|---|---|---|
| **1. Onboarding** | *"Set up your workspace and add 3 recent invoices and 2 upcoming bills."* | Do they choose Upload Documents (AI extraction) or manual entry? Where do they hesitate on fields? |
| **2. Daily Check** | *"Open the app like it's Monday morning. What do you notice first?"* | Do they read KPIs, the Daily Action Centre, or ignore them? Can they explain Cash vs Receivables? |
| **3. Collection Risk** | *"Who should you follow up with this week, and why?"* | Do they click **Open Records →** on a Financial Health insight? Do they understand the supporting records? |
| **4. Decision Simulation** | *"What happens if your biggest client pays 20 days late?"* | Do they find **Scenarios & What-If**? Do they trust **Base Case (history-adjusted)** vs **Conservative**? |
| **5. Feedback** | *"Would you act on any warning shown here today? Mark what felt useful or not."* | Check whether they click **👍 Useful / 👎 Not helpful / ✓ Handled / Dismiss**. |

---

## 3. Quantitative Signals to Export After Each Pilot

Go to **Settings → Insight Usefulness & Pilot Feedback → Export Pilot Feedback JSON** and record:

1. **Action Rate:** `acted / (acted + dismissed)` — target **≥ 40%** on critical/warning insights.
2. **Drill-Down Rate:** `viewed_records / total_events` — shows whether insights spark investigation.
3. **Usefulness Vote Rate:** `useful_yes / (useful_yes + useful_no)` — target **≥ 70%**.
4. **Forecast Trust:** Compare **Cash Flow → Forecast vs. Actual Accuracy** MAE after 30 days.
5. **Time to First Insight:** Minutes from signup to understanding their first actionable warning.

---

## 4. Debrief Questions (5 Minutes)

1. *"Which single screen or number would actually change what you do this week?"*
2. *"Was there any warning you disagreed with or found misleading?"*
3. *"What financial question did you still want to ask that CashFlow IQ didn't answer?"*
4. *"Would you keep updating this weekly? What would stop you?"*
5. *"What is the one problem here you would actually pay monthly to solve?"*
