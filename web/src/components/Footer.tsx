import Link from "next/link";
import { TrendingUp } from "lucide-react";
import { SITE } from "@/lib/site";

export function Footer() {
  return (
    <footer className="border-t border-white/[0.07] bg-[#03060d]">
      <div className="mx-auto max-w-7xl px-6 py-12">
        <div className="grid gap-10 md:grid-cols-4">
          <div className="md:col-span-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-emerald-500">
                <TrendingUp className="h-4 w-4 text-white" />
              </div>
              <span className="text-base font-extrabold tracking-tight text-white">
                {SITE.brand}
              </span>
            </div>
            <p className="mt-3 max-w-md text-sm leading-relaxed text-slate-400">
              Deterministic cash-flow intelligence for small and growing
              businesses. Track invoices, supplier bills, scenarios, and risks
              without handing over bank logins.
            </p>
            <p className="mt-4 font-mono text-[11px] text-slate-500">
              Operational visibility only — not tax filing, bookkeeping, or
              regulated financial advice.
            </p>
          </div>

          <div>
            <h4 className="font-mono text-[11px] font-semibold uppercase tracking-widest text-slate-500">
              Product
            </h4>
            <ul className="mt-3 space-y-2 text-sm text-slate-400">
              <li>
                <Link href="/" className="transition hover:text-white">
                  Home
                </Link>
              </li>
              <li>
                <Link href="/about" className="transition hover:text-white">
                  About &amp; Principles
                </Link>
              </li>
              <li>
                <a
                  href={SITE.appUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="transition hover:text-white"
                >
                  Open Command Centre
                </a>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="font-mono text-[11px] font-semibold uppercase tracking-widest text-slate-500">
              Trust &amp; Support
            </h4>
            <ul className="mt-3 space-y-2 text-sm text-slate-400">
              <li>
                <Link href="/privacy" className="transition hover:text-white">
                  Privacy Policy &amp; Terms
                </Link>
              </li>
              <li>
                <Link href="/contact" className="transition hover:text-white">
                  Contact &amp; Feedback
                </Link>
              </li>
              <li className="font-mono text-xs text-slate-500">
                {SITE.supportEmail}
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-start justify-between gap-2 border-t border-white/[0.06] pt-6 text-xs text-slate-500 sm:flex-row sm:items-center">
          <span>© 2026 {SITE.brand}. Pilot Release.</span>
          <span className="font-mono text-[11px]">
            Built with exact Decimal math · Postgres 16 · Cloudflare R2 · Groq AI
          </span>
        </div>
      </div>
    </footer>
  );
}
