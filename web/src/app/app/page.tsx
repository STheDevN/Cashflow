"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { KpiCard, Notice, PageHeader, StatusBadge, btnSecondary } from "@/components/ui";
import { fmtDate, fmtMoney } from "@/lib/site";

const RANGES = [
  ["this_month", "This Month"],
  ["last_30", "Last 30 Days"],
  ["last_90", "Last 90 Days"],
  ["this_quarter", "This Quarter"],
  ["ytd", "Year to Date"],
];

function pageRoute(target: string): string {
  const map: Record<string, string> = {
    overview: "/app",
    financial_health: "/app/financial-health",
    cash_flow: "/app/cash-flow",
    upload_center: "/app/upload",
    invoices: "/app/invoices",
    payables: "/app/payables",
    customers: "/app/customers",
    suppliers: "/app/suppliers",
    reports: "/app/reports",
    ai_assistant: "/app/copilot",
    settings: "/app/settings",
  };
  return map[target] || "/app";
}

export default function OverviewPage() {
  const { workspace } = useAuth();
  const [rangeKey, setRangeKey] = useState("last_30");
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setErr(null);
    try {
      const res = await apiFetch(`/api/dashboard/overview?range_key=${rangeKey}`);
      setData(res);
    } catch (e: any) {
      setErr(e.message || "Failed to load overview.");
    } finally {
      setLoading(false);
    }
  }, [rangeKey]);

  useEffect(() => {
    load();
  }, [load]);

  const dismissAlert = async (id: string) => {
    await apiFetch(`/api/dashboard/alerts/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "dismissed" }),
    });
    load();
  };

  const cur = workspace?.base_currency || "INR";

  return (
    <div>
      <PageHeader
        title="Overview"
        subtitle="Your live cash position, open obligations, 30-day estimate, and top daily priorities."
        right={
          <>
            <select
              value={rangeKey}
              onChange={(e) => setRangeKey(e.target.value)}
              className="rounded-xl border border-white/10 bg-[#0b1120] px-3 py-2 text-xs font-semibold text-slate-200 outline-none"
            >
              {RANGES.map(([k, lbl]) => (
                <option key={k} value={k}>
                  {lbl}
                </option>
              ))}
            </select>
            <button onClick={load} className={`${btnSecondary} py-2 text-xs`}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
          </>
        }
      />

      {err && <Notice tone="error">{err}</Notice>}

      {loading && !data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="glass-card h-28 animate-pulse rounded-2xl" />
          ))}
        </div>
      ) : data ? (
        <>
          {data.is_empty && (
            <div className="glass-card mb-6 rounded-2xl border border-blue-400/25 p-6">
              <div className="font-mono text-[10px] font-semibold uppercase tracking-widest text-sky-400">
                Quick-Start Checklist
              </div>
              <h2 className="mt-1 text-lg font-bold text-white">
                Your workspace is clean — add records to unlock intelligence
              </h2>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  ["1. Upload Documents", "Drop invoice & bill PDFs/images for AI extraction.", "/app/upload"],
                  ["2. Add Customers", "Track balances and repeat-late payment patterns.", "/app/customers"],
                  ["3. Record Invoices", "Track due dates, partial payments & aging.", "/app/invoices"],
                  ["4. Add Bills & Expenses", "Forecast outflows and spot spending spikes.", "/app/payables"],
                ].map(([t, d, href]) => (
                  <Link
                    key={t}
                    href={href}
                    className="rounded-xl border border-white/10 bg-white/[0.03] p-4 transition hover:border-sky-400/40 hover:bg-white/[0.06]"
                  >
                    <div className="text-sm font-bold text-white">{t}</div>
                    <div className="mt-1 text-xs text-slate-400">{d}</div>
                  </Link>
                ))}
              </div>
            </div>
          )}

          {/* 4 Clickable KPI Cards */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label="Current Cash Balance"
              value={fmtMoney(data.kpis.current_cash, cur)}
              sub={`Opening: ${fmtMoney(data.kpis.opening_cash, cur)} (${fmtDate(data.kpis.opening_cash_date)})`}
              tone="blue"
              href="/app/cash-flow"
              ctaLabel="Open Cash Ledger →"
            />
            <KpiCard
              label="Outstanding Receivables"
              value={fmtMoney(data.kpis.outstanding_receivables, cur)}
              sub={`Overdue: ${fmtMoney(data.kpis.overdue_receivables, cur)} (${data.kpis.overdue_invoice_count})`}
              tone={Number(data.kpis.overdue_receivables) > 0 ? "amber" : "green"}
              href="/app/invoices"
              ctaLabel="View Invoices →"
            />
            <KpiCard
              label="Outstanding Payables"
              value={fmtMoney(data.kpis.outstanding_payables, cur)}
              sub={`Overdue: ${fmtMoney(data.kpis.overdue_payables, cur)} · Upcoming: ${fmtMoney(data.kpis.upcoming_payables, cur)}`}
              tone={Number(data.kpis.overdue_payables) > 0 ? "red" : "slate"}
              href="/app/payables"
              ctaLabel="View Payables →"
            />
            <KpiCard
              label="Projected Cash (30d Est.)"
              value={fmtMoney(data.kpis.projected_cash_30d, cur)}
              sub={`Lowest: ${fmtMoney(data.kpis.lowest_cash_30d, cur)} (${fmtDate(data.kpis.lowest_cash_date)})`}
              tone={data.kpis.threshold_breached ? "red" : "green"}
              href="/app/cash-flow"
              ctaLabel="Open Scenarios →"
            />
          </div>

          {data.kpis.excluded_pre_opening_count > 0 && (
            <div className="mt-3 text-xs text-slate-500">
              Note: {data.kpis.excluded_pre_opening_count} ledger transaction(s) prior to your opening cash date are excluded from current cash to prevent double-counting.
            </div>
          )}

          {/* Daily Action Centre */}
          {data.daily_priorities?.length > 0 && (
            <div className="mt-6">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-base font-bold text-white">
                  Daily Action Centre{" "}
                  <span className="ml-2 font-mono text-xs font-semibold text-slate-400">
                    Health: {data.health_score.has_sufficient_data ? `${data.health_score.score}/100 · ${data.health_score.label}` : data.health_score.label}
                  </span>
                </h2>
                <Link href="/app/financial-health" className="text-xs font-semibold text-sky-400 hover:text-sky-300">
                  All insights →
                </Link>
              </div>
              <div className="grid gap-3 lg:grid-cols-3">
                {data.daily_priorities.map((ins: any) => (
                  <div key={ins.key} className="glass-card flex flex-col justify-between rounded-2xl p-4">
                    <div>
                      <StatusBadge status={ins.severity} />
                      <div className="mt-2 text-sm font-bold text-white">{ins.title}</div>
                      <p className="mt-1 text-xs leading-relaxed text-slate-400">{ins.next_action}</p>
                    </div>
                    <Link
                      href={pageRoute(ins.target_page)}
                      className="mt-3 text-xs font-semibold text-sky-400 hover:text-sky-300"
                    >
                      Open Records →
                    </Link>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Charts */}
          <div className="mt-6 grid gap-5 lg:grid-cols-2">
            <div className="glass-card rounded-2xl p-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-bold text-white">Cash In vs Out</h3>
                <span className="font-mono text-[10px] text-slate-400">
                  Net: {fmtMoney(data.period_summary.net_movement, cur)}
                </span>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.cash_trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                    <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid rgba(148,163,184,0.2)", borderRadius: 10 }} />
                    <Bar dataKey="inflows" name="Inflows" fill="#10b981" radius={[5, 5, 0, 0]} />
                    <Bar dataKey="outflows" name="Outflows" fill="#f43f5e" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="glass-card rounded-2xl p-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-bold text-white">30-Day Projected Cash (Estimate)</h3>
                <span className="font-mono text-[10px] text-slate-400">
                  Min threshold: {fmtMoney(data.minimum_cash_threshold, cur)}
                </span>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.forecast_30d}>
                    <defs>
                      <linearGradient id="ovArea" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                        <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                    <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid rgba(148,163,184,0.2)", borderRadius: 10 }} />
                    {data.minimum_cash_threshold > 0 && (
                      <ReferenceLine y={data.minimum_cash_threshold} stroke="#f59e0b" strokeDasharray="4 4" />
                    )}
                    <Area type="monotone" dataKey="closing_cash" name="Est. Closing Cash" stroke="#38bdf8" strokeWidth={2.5} fill="url(#ovArea)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Alerts */}
          {data.alerts?.length > 0 && (
            <div className="glass-card mt-6 rounded-2xl p-5">
              <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-white">
                <AlertTriangle className="h-4 w-4 text-amber-400" /> Active Alerts ({data.alerts.length})
              </h3>
              <div className="space-y-2">
                {data.alerts.map((a: any) => (
                  <div key={a.id} className="flex flex-col justify-between gap-2 rounded-xl border border-white/[0.08] bg-white/[0.02] px-4 py-3 sm:flex-row sm:items-center">
                    <div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={a.severity} />
                        <span className="text-sm font-semibold text-white">{a.title}</span>
                      </div>
                      <div className="mt-0.5 text-xs text-slate-400">{a.description}</div>
                    </div>
                    <button onClick={() => dismissAlert(a.id)} className="shrink-0 rounded-lg border border-white/10 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-white/10">
                      Dismiss
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Action Tables */}
          <div className="mt-6 grid gap-5 lg:grid-cols-2">
            <div className="glass-card rounded-2xl p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-bold text-white">Overdue Invoices</h3>
                <Link href="/app/invoices" className="text-xs font-semibold text-sky-400">View all →</Link>
              </div>
              {data.overdue_invoices?.length === 0 ? (
                <div className="flex items-center gap-2 py-6 text-xs text-emerald-300">
                  <CheckCircle2 className="h-4 w-4" /> No overdue invoices.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-white/10 text-slate-500">
                      <tr>
                        <th className="py-2">Invoice</th>
                        <th className="py-2">Customer</th>
                        <th className="py-2">Overdue</th>
                        <th className="py-2 text-right">Balance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.05]">
                      {data.overdue_invoices.map((inv: any) => (
                        <tr key={inv.id}>
                          <td className="py-2.5 font-mono text-slate-200">{inv.invoice_number}</td>
                          <td className="py-2.5 text-slate-300">{inv.customer_name}</td>
                          <td className="py-2.5 text-rose-300">{inv.overdue_days}d</td>
                          <td className="tabular py-2.5 text-right font-semibold text-white">{fmtMoney(inv.outstanding, cur)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="glass-card rounded-2xl p-5">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-bold text-white">Recent Activity</h3>
                <Link href="/app/cash-flow" className="text-xs font-semibold text-sky-400">Ledger →</Link>
              </div>
              {data.recent_activity?.length === 0 ? (
                <p className="py-6 text-xs text-slate-500">No activity recorded yet.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-white/10 text-slate-500">
                      <tr>
                        <th className="py-2">Date</th>
                        <th className="py-2">Description</th>
                        <th className="py-2 text-right">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.05]">
                      {data.recent_activity.map((ev: any, idx: number) => (
                        <tr key={`${ev.id}-${idx}`}>
                          <td className="py-2.5 text-slate-400">{fmtDate(ev.date)}</td>
                          <td className="py-2.5 text-slate-200">{ev.description}</td>
                          <td className={`tabular py-2.5 text-right font-semibold ${ev.type === "inflow" ? "text-emerald-400" : ev.type === "outflow" ? "text-rose-400" : "text-slate-200"}`}>
                            {fmtMoney(ev.amount, cur)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
