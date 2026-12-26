import { CheckCircle2, Info, Shield, Sparkles, Target } from "lucide-react";

export default function AboutPage() {
  return (
    <div className="mx-auto max-w-6xl px-6 py-16">
      <div className="max-w-3xl">
        <div className="font-mono text-[11px] font-semibold uppercase tracking-widest text-blue-400">
          About &amp; Philosophy
        </div>
        <h1 className="mt-2 text-4xl font-black tracking-tight text-white sm:text-5xl">
          Built for clarity. Engineered for{" "}
          <span className="grad-text">financial trust.</span>
        </h1>
        <p className="mt-4 text-base leading-relaxed text-slate-400 sm:text-lg">
          CashFlow IQ turns scattered invoice PDFs, supplier bills, and ad-hoc
          spreadsheets into deterministic cash intelligence for owner-managed
          small businesses — without accounting jargon or forced bank logins.
        </p>
      </div>

      <div className="mt-12 grid gap-5 md:grid-cols-2">
        <div className="glass-card rounded-2xl p-7">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-blue-400/25 bg-blue-500/15 text-blue-300">
            <Target className="h-5 w-5" />
          </div>
          <h2 className="mt-4 text-xl font-bold text-white">
            Why CashFlow IQ exists
          </h2>
          <p className="mt-2.5 text-sm leading-relaxed text-slate-400">
            High sales do not guarantee healthy cash. Most small-business owners
            discover liquidity squeezes only when rent, vendor payments, or
            salaries come due. CashFlow IQ separates{" "}
            <strong className="text-slate-200">actual cash</strong>,{" "}
            <strong className="text-slate-200">open obligations</strong>, and{" "}
            <strong className="text-slate-200">forecast assumptions</strong> so
            you can act weeks earlier.
          </p>
        </div>

        <div className="glass-card rounded-2xl p-7">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-400/25 bg-emerald-500/15 text-emerald-300">
            <Sparkles className="h-5 w-5" />
          </div>
          <h2 className="mt-4 text-xl font-bold text-white">
            Who it is designed for
          </h2>
          <ul className="mt-3 space-y-2 text-sm text-slate-400">
            <li>• Service agencies, studios, and consultancies</li>
            <li>• Freelancers and independent professionals</li>
            <li>• Small retail, trading, and wholesale businesses</li>
            <li>• Owner-managed teams outgrowing manual spreadsheets</li>
          </ul>
        </div>
      </div>

      <div className="mt-10 grid gap-5 md:grid-cols-3">
        {[
          {
            num: "01",
            title: "Deterministic Math First",
            body: "Every balance, aging bucket, and scenario runs in exact Python Decimal arithmetic. AI explains backend results — it never invents balances.",
          },
          {
            num: "02",
            title: "Show the Evidence",
            body: "Every Financial Health deduction, forecast assumption, and Copilot response traces back to the supporting invoice, bill, or cash entry.",
          },
          {
            num: "03",
            title: "Human-in-the-Loop Control",
            body: "Uploaded documents and CSV rows always require review before posting. What-If simulations are 100% read-only against your records.",
          },
        ].map((p) => (
          <div key={p.num} className="glass-card rounded-2xl p-6">
            <div className="font-mono text-xs font-semibold text-emerald-400">
              PRINCIPLE {p.num}
            </div>
            <h3 className="mt-2 text-lg font-bold text-white">{p.title}</h3>
            <p className="mt-2 text-sm leading-relaxed text-slate-400">
              {p.body}
            </p>
          </div>
        ))}
      </div>

      <div className="mt-10 grid gap-5 md:grid-cols-2">
        <div className="rounded-2xl border border-emerald-500/25 bg-emerald-500/[0.06] p-7">
          <div className="flex items-center gap-2 text-base font-bold text-emerald-300">
            <CheckCircle2 className="h-5 w-5" /> What CashFlow IQ IS
          </div>
          <ul className="mt-3 space-y-2 text-sm text-emerald-100/80">
            <li>• Operational cash-flow visibility &amp; forecasting</li>
            <li>• Invoice, payable, payment &amp; document tracking</li>
            <li>• Collection &amp; cash-pressure decision support</li>
            <li>• Exportable reports &amp; full JSON backups</li>
          </ul>
        </div>

        <div className="rounded-2xl border border-slate-700 bg-white/[0.03] p-7">
          <div className="flex items-center gap-2 text-base font-bold text-slate-200">
            <Info className="h-5 w-5 text-sky-400" /> What It Is NOT (Yet)
          </div>
          <ul className="mt-3 space-y-2 text-sm text-slate-400">
            <li>• Statutory GST or income-tax filing software</li>
            <li>• Full double-entry accounting or payroll</li>
            <li>• Regulated financial, legal, or lending advice</li>
            <li>• Direct banking login or payment initiation</li>
          </ul>
        </div>
      </div>

      <div className="mt-10 glass-card flex items-start gap-4 rounded-2xl p-6">
        <Shield className="mt-0.5 h-6 w-6 shrink-0 text-blue-400" />
        <p className="text-sm leading-relaxed text-slate-300">
          Built with an isolated multi-workspace architecture, PostgreSQL 16,
          Cloudflare R2 durable storage, DB-backed rate limiting, revocable
          sessions, and 38 automated tests covering financial integrity and
          authorization checks.
        </p>
      </div>
    </div>
  );
}
