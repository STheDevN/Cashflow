import { AlertTriangle } from "lucide-react";
import { SITE } from "@/lib/site";

export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-4xl px-6 py-16">
      <div className="font-mono text-[11px] font-semibold uppercase tracking-widest text-blue-400">
        Trust &amp; Governance
      </div>
      <h1 className="mt-2 text-4xl font-black tracking-tight text-white">
        Privacy Policy &amp; Terms of Service
      </h1>
      <p className="mt-2 font-mono text-xs text-slate-500">
        Last updated {SITE.lastUpdated} · Pilot Release Draft (pending formal
        legal review for India DPDP Act 2023)
      </p>

      <div className="mt-6 flex items-start gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/10 p-5 text-sm text-amber-100">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
        <div>
          <strong>Pilot Release Notice:</strong> Please test with sample or
          non-sensitive business records until formal legal review (including
          applicable provisions of India&apos;s Digital Personal Data Protection
          Act, 2023) is completed.
        </div>
      </div>

      <div className="mt-10 space-y-6">
        <section className="glass-card rounded-2xl p-7">
          <h2 className="text-xl font-bold text-white">Privacy Policy</h2>
          <div className="mt-4 space-y-4 text-sm leading-relaxed text-slate-300">
            <div>
              <h3 className="font-semibold text-white">1. Data We Store</h3>
              <p className="mt-1 text-slate-400">
                Account details (name, email, bcrypt-hashed password),
                workspace financial records you create (customers, suppliers,
                invoices, payables, payments, cash ledger entries, forecast
                snapshots), optional uploaded PDF/image attachments, hashed
                session/reset tokens, DB-backed rate-limit counters, and
                secret-redacted operational logs.
              </p>
            </div>
            <div>
              <h3 className="font-semibold text-white">
                2. Strict Workspace Isolation
              </h3>
              <p className="mt-1 text-slate-400">
                Every financial record and attachment is scoped to your{" "}
                <code className="font-mono text-xs text-sky-300">
                  business_id
                </code>{" "}
                and verified server-side. Other users cannot view, search, or
                download your records.
              </p>
            </div>
            <div>
              <h3 className="font-semibold text-white">
                3. Optional AI Processing (Groq / Google Gemini)
              </h3>
              <p className="mt-1 text-slate-400">
                External AI extraction and Copilot responses are{" "}
                <strong className="text-slate-200">
                  opt-in per workspace
                </strong>{" "}
                under Settings → Privacy &amp; Data. When disabled, AI Copilot
                runs locally using deterministic templates and sends zero
                workspace data to external AI providers.
              </p>
            </div>
            <div>
              <h3 className="font-semibold text-white">
                4. Infrastructure &amp; Subprocessors
              </h3>
              <p className="mt-1 text-slate-400">
                PostgreSQL hosting (Neon), durable file storage (Cloudflare
                R2), password-reset email delivery (Resend), and optional AI
                inference (Groq / Gemini) only when workspace consent is enabled.
              </p>
            </div>
            <div>
              <h3 className="font-semibold text-white">
                5. Export &amp; Permanent Deletion
              </h3>
              <p className="mt-1 text-slate-400">
                Export a complete Backup v2.0 JSON file or permanently delete
                your entire workspace anytime inside Settings. For privacy
                requests, contact{" "}
                <code className="font-mono text-xs text-sky-300">
                  {SITE.supportEmail}
                </code>
                .
              </p>
            </div>
          </div>
        </section>

        <section className="glass-card rounded-2xl p-7">
          <h2 className="text-xl font-bold text-white">
            Terms of Service &amp; Disclaimers
          </h2>
          <div className="mt-4 space-y-4 text-sm leading-relaxed text-slate-400">
            <p>
              <strong className="text-white">
                Operational visibility only:
              </strong>{" "}
              {SITE.brand} does not provide statutory GST/tax filing, audit,
              legal, lending, or investment advice.
            </p>
            <p>
              <strong className="text-white">
                Forecast &amp; AI disclaimers:
              </strong>{" "}
              30/60/90-day forecasts, What-If simulations, and Financial Health
              Scores are deterministic estimates — not guarantees. You remain
              responsible for reviewing AI-extracted document fields before
              saving.
            </p>
            <p>
              <strong className="text-white">Session hygiene:</strong> Avoid
              sharing URLs or screenshots while signed into the Streamlit pilot
              deployment. Use Settings → Sign Out All Devices immediately if you
              suspect unauthorized access.
            </p>
            <p>
              <strong className="text-white">Pilot availability:</strong>{" "}
              Features may evolve during pilot testing. Keep your own backup
              copies of critical invoices and financial records.
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
