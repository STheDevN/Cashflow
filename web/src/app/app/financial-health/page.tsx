"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Check, ThumbsDown, ThumbsUp, X } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { KpiCard, Notice, PageHeader, StatusBadge, btnSecondary } from "@/components/ui";
import { fmtDate, fmtMoney } from "@/lib/site";

function routeFor(target: string): string {
  const m: Record<string, string> = {
    invoices: "/app/invoices",
    payables: "/app/payables",
    cash_flow: "/app/cash-flow",
    customers: "/app/customers",
    suppliers: "/app/suppliers",
    upload_center: "/app/upload",
  };
  return m[target] || "/app";
}

export default function FinancialHealthPage() {
  const { workspace } = useAuth();
  const [rep, setRep] = useState<any>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const cur = workspace?.base_currency || "INR";

  const load = useCallback(async () => {
    try {
      setRep(await apiFetch("/api/dashboard/health-report"));
    } catch (e: any) {
      setErr(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const sendEvent = async (ins: any, event_type: string, useful?: boolean, label?: string) => {
    try {
      await apiFetch("/api/dashboard/insight-events", {
        method: "POST",
        body: JSON.stringify({
          insight_key: ins.key,
          insight_category: ins.category,
          severity: ins.severity,
          event_type,
          useful,
        }),
      });
      if (label) {
        setToast(label);
        setTimeout(() => setToast(null), 2500);
      }
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Financial Health"
        subtitle="Transparent 0–100 scoring and 4-part actionable insights grounded strictly in your records."
        right={rep && <span className="font-mono text-xs text-slate-400">As of {fmtDate(rep.as_of)}</span>}
      />

      {err && <Notice tone="error">{err}</Notice>}
      {toast && <Notice tone="success">{toast}</Notice>}

      {rep && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Health Score"
              value={rep.has_sufficient_data ? `${rep.score}/100` : "—"}
              sub={rep.score_label}
              tone={rep.score_label === "Healthy" ? "green" : rep.score_label === "Watch" ? "amber" : rep.score_label === "At Risk" ? "red" : "slate"}
            />
            <KpiCard label="Last 30d Inflows" value={fmtMoney(rep.comparison_30d.current_inflows, cur)} sub={`Prior 30d: ${fmtMoney(rep.comparison_30d.previous_inflows, cur)}`} tone="green" />
            <KpiCard label="Last 30d Outflows" value={fmtMoney(rep.comparison_30d.current_outflows, cur)} sub={`Prior 30d: ${fmtMoney(rep.comparison_30d.previous_outflows, cur)}`} tone="amber" />
            <KpiCard label="Last 30d Invoiced" value={fmtMoney(rep.comparison_30d.current_invoiced, cur)} sub={`Prior 30d: ${fmtMoney(rep.comparison_30d.previous_invoiced, cur)}`} tone="blue" />
          </div>

          {rep.score_breakdown?.length > 0 && (
            <div className="glass-card mt-6 rounded-2xl p-5">
              <h2 className="mb-3 text-sm font-bold text-white">Score Calculation Breakdown</h2>
              <p className="mb-3 text-xs text-slate-400">Starts at 100 and deducts points strictly for evidenced risks.</p>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-white/10 text-slate-500">
                    <tr>
                      <th className="py-2">Factor</th>
                      <th className="py-2">Impact</th>
                      <th className="py-2">Detail</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {rep.score_breakdown.map((b: any, idx: number) => (
                      <tr key={idx}>
                        <td className="py-2.5 font-semibold text-white">{b.factor}</td>
                        <td className="py-2.5 font-mono text-rose-300">{b.impact} pts</td>
                        <td className="py-2.5 text-slate-300">{b.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <h2 className="mb-3 mt-7 text-base font-bold text-white">
            Insights Requiring Attention ({rep.insights.length})
          </h2>
          <div className="space-y-4">
            {rep.insights.map((ins: any) => (
              <div key={ins.key} className="glass-card rounded-2xl p-5">
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                  <div className="flex items-center gap-2.5">
                    <StatusBadge status={ins.severity} />
                    <h3 className="text-base font-bold text-white">{ins.title}</h3>
                  </div>
                  <Link
                    href={routeFor(ins.target_page)}
                    onClick={() => sendEvent(ins, "viewed_records")}
                    className={`${btnSecondary} py-1.5 text-xs`}
                  >
                    Open Records →
                  </Link>
                </div>

                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <div className="space-y-3 text-sm">
                    <div>
                      <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">What happened</div>
                      <p className="mt-0.5 text-slate-200">{ins.what_happened}</p>
                    </div>
                    <div>
                      <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">Why it matters</div>
                      <p className="mt-0.5 text-slate-400">{ins.why_it_matters}</p>
                    </div>
                  </div>
                  <div className="space-y-3 text-sm">
                    <div>
                      <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">Supporting records</div>
                      <ul className="mt-0.5 space-y-1 text-xs text-slate-300">
                        {ins.supporting_records.map((r: string, i: number) => (
                          <li key={i}>• {r}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">Next action</div>
                      <p className="mt-0.5 text-sky-200">{ins.next_action}</p>
                    </div>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap gap-2 border-t border-white/[0.07] pt-3">
                  <button onClick={() => sendEvent(ins, "feedback", true, "Marked as useful — thanks!")} className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-300 hover:border-emerald-400/40 hover:text-emerald-200">
                    <ThumbsUp className="h-3.5 w-3.5" /> Useful
                  </button>
                  <button onClick={() => sendEvent(ins, "feedback", false, "Feedback recorded — thanks!")} className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-300 hover:border-rose-400/40 hover:text-rose-200">
                    <ThumbsDown className="h-3.5 w-3.5" /> Not helpful
                  </button>
                  <button onClick={() => sendEvent(ins, "acted", undefined, "Marked as handled.")} className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-300 hover:border-sky-400/40 hover:text-sky-200">
                    <Check className="h-3.5 w-3.5" /> Handled
                  </button>
                  <button onClick={() => sendEvent(ins, "dismissed", undefined, "Dismissal recorded.")} className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-400 hover:bg-white/10">
                    <X className="h-3.5 w-3.5" /> Dismiss
                  </button>
                </div>
              </div>
            ))}
          </div>

          {rep.comparison_30d.category_spikes?.length > 0 && (
            <div className="glass-card mt-6 rounded-2xl p-5">
              <h3 className="mb-3 text-sm font-bold text-white">Category Spending Spikes (Last 30d vs Prior 30d)</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-white/10 text-slate-500">
                    <tr>
                      <th className="py-2">Category</th>
                      <th className="py-2 text-right">Prior 30d</th>
                      <th className="py-2 text-right">Last 30d</th>
                      <th className="py-2 text-right">Change</th>
                      <th className="py-2 text-right">Increase %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {rep.comparison_30d.category_spikes.map((s: any) => (
                      <tr key={s.category}>
                        <td className="py-2.5 font-semibold text-white">{s.category}</td>
                        <td className="tabular py-2.5 text-right text-slate-400">{fmtMoney(s.previous, cur)}</td>
                        <td className="tabular py-2.5 text-right text-slate-200">{fmtMoney(s.current, cur)}</td>
                        <td className="tabular py-2.5 text-right text-amber-300">{fmtMoney(s.delta, cur)}</td>
                        <td className="tabular py-2.5 text-right font-mono text-rose-300">+{s.increase_pct}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
