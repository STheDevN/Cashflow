import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  CheckCircle2,
  Database,
  FileScan,
  Layers,
  Lock,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { InteractiveHud } from "@/components/InteractiveHud";
import { WhatIfPreview } from "@/components/WhatIfPreview";
import { SITE } from "@/lib/site";

const MARQUEE_ITEMS = [
  "DECIMAL-EXACT ARITHMETIC",
  "POSTGRESQL 16 READY",
  "CLOUDFLARE R2 STORAGE",
  "GROQ VISION + TEXT AI",
  "ZERO BANK LOGIN REQUIRED",
  "DB-BACKED RATE LIMITING",
  "38 AUTOMATED TESTS",
  "BACKUP v2.0 ATOMIC RESTORE",
];

const PIPELINE = [
  {
    step: "01 · INGEST",
    title: "PDFs, Images & CSV",
    desc: "Bulk upload invoices & bills with magic-byte checks and duplicate guards.",
  },
  {
    step: "02 · EXTRACT",
    title: "AI + Human Review",
    desc: "Groq Vision & text models pre-fill editable forms. Nothing posts silently.",
  },
  {
    step: "03 · LEDGER",
    title: "Canonical Cash Engine",
    desc: "Single-source ledger with partial payments, reversals & unapplied credits.",
  },
  {
    step: "04 · DECIDE",
    title: "Scenarios & Copilot",
    desc: "Health Score, What-If curves, forecast snapshots & grounded Q&A.",
  },
];

export default function HomePage() {
  return (
    <div className="relative">
      {/* Subtle architectural grid overlay */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[760px] bg-grid opacity-60 [mask-image:radial-gradient(ellipse_at_top,black_35%,transparent_80%)]" />

      {/* HERO */}
      <section className="relative mx-auto max-w-7xl px-6 pb-16 pt-14 md:pt-20">
        <div className="grid items-center gap-12 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-400/25 bg-blue-500/10 px-3.5 py-1.5 font-mono text-[11px] font-semibold uppercase tracking-wider text-blue-300">
              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />
              CashFlow IQ 2.0 · Live Pilot
            </div>

            <h1 className="mt-6 text-4xl font-black leading-[1.05] tracking-[-0.04em] text-white sm:text-5xl lg:text-[58px]">
              See your cash.
              <br />
              <span className="grad-text">Predict the crunch.</span>
              <br />
              Act before it hits.
            </h1>

            <p className="mt-6 max-w-xl text-base leading-relaxed text-slate-400 sm:text-lg">
              The modern financial command centre for small businesses. Unify
              customer invoices, supplier bills, payment behavior, deterministic
              30/60/90-day scenario forecasts, and a grounded AI Copilot —
              without handing over bank logins.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <a
                href={SITE.appUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 via-sky-500 to-emerald-500 px-6 py-3 text-sm font-semibold text-white shadow-[0_10px_35px_rgba(37,99,235,0.45)] transition hover:brightness-110"
              >
                Create Free Workspace
                <ArrowUpRight className="h-4 w-4" />
              </a>
              <Link
                href="/about"
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/[0.04] px-6 py-3 text-sm font-semibold text-slate-200 transition hover:bg-white/[0.08]"
              >
                Explore Architecture
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>

            <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-400">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                Zero bank login required
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                Isolated per-workspace DB
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                Export or delete anytime
              </span>
            </div>
          </div>

          <div className="lg:col-span-6">
            <InteractiveHud />
          </div>
        </div>
      </section>

      {/* TECH MARQUEE STRIP */}
      <section className="overflow-hidden border-y border-white/[0.07] bg-white/[0.02] py-3.5">
        <div className="flex w-max animate-marquee gap-10 whitespace-nowrap font-mono text-[11px] font-semibold tracking-widest text-slate-400">
          {[...MARQUEE_ITEMS, ...MARQUEE_ITEMS].map((item, idx) => (
            <span key={idx} className="inline-flex items-center gap-3">
              <span className="h-1.5 w-1.5 rounded-full bg-blue-500/80" />
              {item}
            </span>
          ))}
        </div>
      </section>

      {/* METRICS STRIP */}
      <section className="mx-auto max-w-7xl px-6 py-14">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { num: "30 / 60 / 90d", label: "Deterministic Forecast Horizons" },
            { num: "NUMERIC(14,2)", label: "Exact Decimal Money Precision" },
            { num: "20 Tables", label: "Schema Synced via Alembic + CI" },
            { num: "38 / 38", label: "Automated Financial & Auth Tests" },
          ].map((stat) => (
            <div
              key={stat.label}
              className="glass-card rounded-2xl p-5"
            >
              <div className="tabular font-mono text-2xl font-bold tracking-tight text-white">
                {stat.num}
              </div>
              <div className="mt-1 text-xs text-slate-400">{stat.label}</div>
            </div>
          ))}
        </div>
      </section>

      {/* INTERACTIVE COPILOT & WHAT-IF BENTO */}
      <section className="mx-auto max-w-7xl px-6 py-8">
        <div className="mb-8 max-w-2xl">
          <div className="font-mono text-[11px] font-semibold uppercase tracking-widest text-blue-400">
            Interactive Decision Intelligence
          </div>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
            Ask real business questions. Test outcomes safely.
          </h2>
          <p className="mt-2.5 text-sm leading-relaxed text-slate-400 sm:text-base">
            Every simulation runs read-only against your ledger. Try clicking
            different prompts or sliding the delay assumptions below.
          </p>
        </div>

        <WhatIfPreview />
      </section>

      {/* PIPELINE ARCHITECTURE */}
      <section className="mx-auto max-w-7xl px-6 py-16">
        <div className="mb-8 max-w-2xl">
          <div className="font-mono text-[11px] font-semibold uppercase tracking-widest text-emerald-400">
            System Pipeline
          </div>
          <h2 className="mt-2 text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
            From scattered PDFs to decision-ready cash clarity
          </h2>
        </div>

        <div className="glass-card rounded-2xl p-6">
          <div className="grid gap-4 md:grid-cols-4">
            {PIPELINE.map((item, i) => (
              <div
                key={item.step}
                className="relative rounded-xl border border-white/[0.08] bg-black/35 p-5"
              >
                <div className="font-mono text-[10px] font-semibold tracking-widest text-emerald-400">
                  {item.step}
                </div>
                <div className="mt-2 text-base font-bold text-white">
                  {item.title}
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                  {item.desc}
                </p>
                {i < PIPELINE.length - 1 && (
                  <ArrowRight className="absolute -right-3 top-1/2 hidden h-5 w-5 -translate-y-1/2 rounded-full bg-[#090e1a] p-0.5 text-blue-400 md:block" />
                )}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* FEATURE BENTO */}
      <section className="mx-auto max-w-7xl px-6 pb-16">
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {[
            {
              icon: Activity,
              title: "Financial Health Centre",
              body: "Transparent 0–100 score with 4-part structured insights: What happened, Why it matters, Supporting records, and Next action.",
              badge: "NO BLACK BOX",
            },
            {
              icon: FileScan,
              title: "Bulk PDF & Image AI Hub",
              body: "Upload batches of invoices and bills. Groq Vision & text models pre-fill editable forms, then store originals in Cloudflare R2.",
              badge: "HUMAN-IN-THE-LOOP",
            },
            {
              icon: TrendingUp,
              title: "Forecast vs Actual Snapshots",
              body: "Save Optimistic, Base, and Conservative snapshots and track real Mean Absolute Error (MAE) and bias as horizons mature.",
              badge: "MEASURED ACCURACY",
            },
            {
              icon: Layers,
              title: "Canonical Single Ledger",
              body: "Unique ledger source keys prevent double-counting. Full support for partial payments, reversals, and unapplied credits.",
              badge: "IDEMPOTENT ENGINE",
            },
            {
              icon: Database,
              title: "Backup v2.0 Atomic Restore",
              body: "Export all 13 business tables as structured JSON and restore atomically into an empty workspace with full PK/FK remapping.",
              badge: "FULL PORTABILITY",
            },
            {
              icon: Lock,
              title: "Security & Workspace Isolation",
              body: "bcrypt passwords, DB-backed login rate limiting, revocable sessions, Sign Out All Devices, and server-side workspace checks.",
              badge: "POSTGRES 16 + R2",
            },
          ].map((feat) => {
            const Icon = feat.icon;
            return (
              <div
                key={feat.title}
                className="glass-card glass-card-hover rounded-2xl p-6"
              >
                <div className="flex items-center justify-between">
                  <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-white/[0.05] text-sky-300">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="font-mono text-[9px] font-semibold tracking-wider text-slate-400">
                    {feat.badge}
                  </span>
                </div>
                <h3 className="mt-4 text-lg font-bold tracking-tight text-white">
                  {feat.title}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">
                  {feat.body}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      {/* BOTTOM CTA */}
      <section className="mx-auto max-w-7xl px-6 pb-20">
        <div className="relative overflow-hidden rounded-3xl border border-blue-400/25 bg-gradient-to-br from-blue-950/80 via-[#090e1a] to-emerald-950/60 p-10 text-center sm:p-14">
          <div className="pointer-events-none absolute inset-0 bg-grid opacity-40" />
          <div className="relative z-10 mx-auto max-w-2xl">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/30 bg-emerald-500/10 px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-widest text-emerald-300">
              <ShieldCheck className="h-3.5 w-3.5" /> Early Access Pilot
            </div>
            <h2 className="mt-4 text-3xl font-black tracking-tight text-white sm:text-4xl">
              Ready to see your real cash position?
            </h2>
            <p className="mt-3 text-sm text-slate-300 sm:text-base">
              Launch an isolated workspace in under two minutes with sample or
              live records. No bank credentials required.
            </p>
            <div className="mt-7 flex flex-wrap justify-center gap-3">
              <a
                href={SITE.appUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-bold text-slate-950 shadow-lg transition hover:bg-slate-100"
              >
                Launch CashFlow IQ
                <ArrowUpRight className="h-4 w-4" />
              </a>
              <Link
                href="/privacy"
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/[0.06] px-6 py-3 text-sm font-semibold text-white transition hover:bg-white/[0.12]"
              >
                Read Privacy Policy
              </Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
