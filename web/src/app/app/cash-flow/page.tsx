"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Camera, Plus, RotateCcw } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { KpiCard, Notice, PageHeader, btnPrimary, btnSecondary, inputCls } from "@/components/ui";
import { fmtDate, fmtMoney } from "@/lib/site";

export default function CashFlowPage() {
  const { workspace } = useAuth();
  const cur = workspace?.base_currency || "INR";

  const [tab, setTab] = useState<"forecast" | "scenarios" | "ledger">("forecast");
  const [horizon, setHorizon] = useState(30);
  const [granularity, setGranularity] = useState("week");

  const [fcData, setFcData] = useState<any>(null);
  const [scData, setScData] = useState<any>(null);
  const [ledger, setLedger] = useState<any>(null);
  const [accuracy, setAccuracy] = useState<any>(null);

  // What-if sliders
  const [wiDelay, setWiDelay] = useState(0);
  const [wiRate, setWiRate] = useState(100);
  const [wiExtra, setWiExtra] = useState("0");
  const [wiDay, setWiDay] = useState(10);
  const [wiResult, setWiResult] = useState<any>(null);

  // New transaction form
  const [txType, setTxType] = useState("inflow");
  const [sourceType, setSourceType] = useState("manual");
  const [txAmt, setTxAmt] = useState("");
  const [txDate, setTxDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [txDesc, setTxDesc] = useState("");

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setErr(null);
    try {
      const [fc, sc, lg, ac] = await Promise.all([
        apiFetch(`/api/cashflow/forecast?horizon_days=${horizon}&granularity=${granularity}`),
        apiFetch(`/api/cashflow/scenarios?horizon_days=${horizon}&granularity=${granularity}`),
        apiFetch("/api/cashflow/ledger"),
        apiFetch("/api/cashflow/snapshots/accuracy"),
      ]);
      setFcData(fc.forecast);
      setScData(sc);
      setLedger(lg);
      setAccuracy(ac);
    } catch (e: any) {
      setErr(e.message);
    }
  }, [horizon, granularity]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (tab !== "scenarios") return;
    let alive = true;
    apiFetch("/api/cashflow/what-if", {
      method: "POST",
      body: JSON.stringify({
        horizon_days: horizon,
        granularity,
        collection_delay_days: wiDelay,
        collection_rate_pct: wiRate,
        extra_expense_amount: wiExtra || "0",
        extra_expense_day: wiDay,
      }),
    })
      .then((res) => alive && setWiResult(res.simulation))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [tab, horizon, granularity, wiDelay, wiRate, wiExtra, wiDay]);

  const handleAddTx = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      await apiFetch("/api/cashflow/transactions", {
        method: "POST",
        body: JSON.stringify({
          transaction_type: txType,
          source_type: sourceType,
          amount: txAmt,
          transaction_date: txDate,
          description: txDesc,
        }),
      });
      setTxAmt("");
      setTxDesc("");
      setMsg("Cash entry recorded.");
      loadAll();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const reverseTx = async (id: string) => {
    await apiFetch(`/api/cashflow/transactions/${id}/reverse`, { method: "POST" });
    setMsg("Transaction reversed.");
    loadAll();
  };

  const saveSnapshot = async () => {
    await apiFetch(`/api/cashflow/snapshots?horizon_days=${horizon}`, { method: "POST" });
    setMsg(`Saved Optimistic, Base & Conservative ${horizon}-day snapshots.`);
    loadAll();
  };

  const scenarioSeries = scData
    ? scData.optimistic.points.map((p: any, i: number) => ({
        label: p.label,
        Optimistic: p.closing_cash,
        Base: scData.base.points[i]?.closing_cash ?? p.closing_cash,
        Conservative: scData.conservative.points[i]?.closing_cash ?? p.closing_cash,
      }))
    : [];

  return (
    <div>
      <PageHeader
        title="Cash Flow & Forecast"
        subtitle="Canonical cash ledger, deterministic 30/60/90-day forecasts, scenarios, and read-only What-If simulations."
        right={
          <>
            <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} className="rounded-xl border border-white/10 bg-[#0b1120] px-3 py-2 text-xs font-semibold text-slate-200">
              <option value={30}>30 Days</option>
              <option value={60}>60 Days</option>
              <option value={90}>90 Days</option>
            </select>
            <select value={granularity} onChange={(e) => setGranularity(e.target.value)} className="rounded-xl border border-white/10 bg-[#0b1120] px-3 py-2 text-xs font-semibold text-slate-200">
              <option value="day">Daily</option>
              <option value="week">Weekly</option>
              <option value="month">Monthly</option>
            </select>
          </>
        }
      />

      {err && <Notice tone="error">{err}</Notice>}
      {msg && <Notice tone="success">{msg}</Notice>}

      <div className="mb-5 inline-flex gap-1 rounded-xl border border-white/10 bg-black/40 p-1">
        {(
          [
            ["forecast", "Baseline Forecast"],
            ["scenarios", "Scenarios & What-If"],
            ["ledger", "Cash Ledger & Planned"],
          ] as const
        ).map(([k, lbl]) => (
          <button
            key={k}
            onClick={() => setTab(k)}
            className={`rounded-lg px-4 py-2 text-xs font-semibold transition ${
              tab === k ? "bg-white/15 text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            {lbl}
          </button>
        ))}
      </div>

      {tab === "forecast" && fcData && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard label="Opening Cash" value={fmtMoney(fcData.opening_cash, cur)} tone="blue" />
            <KpiCard label={`Expected Inflows (${horizon}d)`} value={fmtMoney(fcData.total_expected_inflows, cur)} tone="green" />
            <KpiCard label={`Expected Outflows (${horizon}d)`} value={fmtMoney(fcData.total_expected_outflows, cur)} tone="amber" />
            <KpiCard
              label={`Closing Cash Est. (${horizon}d)`}
              value={fmtMoney(fcData.projected_closing_cash, cur)}
              sub={`Lowest: ${fmtMoney(fcData.lowest_projected_cash, cur)} (${fmtDate(fcData.lowest_projected_date)})`}
              tone={fcData.threshold_breach_dates?.length ? "red" : "green"}
            />
          </div>

          <div className="glass-card mt-5 rounded-2xl p-5">
            <h3 className="mb-3 text-sm font-bold text-white">{horizon}-Day Projected Cash Balance (Estimate)</h3>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={fcData.points}>
                  <defs>
                    <linearGradient id="cfArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid rgba(148,163,184,0.2)", borderRadius: 10 }} />
                  {Number(fcData.minimum_cash_threshold) > 0 && (
                    <ReferenceLine y={Number(fcData.minimum_cash_threshold)} stroke="#f59e0b" strokeDasharray="4 4" />
                  )}
                  <Area type="monotone" dataKey="closing_cash" name="Est. Closing Cash" stroke="#38bdf8" strokeWidth={2.5} fill="url(#cfArea)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="glass-card mt-5 rounded-2xl p-5">
            <h3 className="mb-3 text-sm font-bold text-white">Contributing Records &amp; Explicit Assumptions</h3>
            {Number(fcData.excluded_overdue_receivables) > 0 && (
              <Notice tone="warning">
                {fmtMoney(fcData.excluded_overdue_receivables, cur)} in overdue receivables are excluded from automatic projections until you set an expected collection date.
              </Notice>
            )}
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-white/10 text-slate-500">
                  <tr>
                    <th className="py-2">Included</th>
                    <th className="py-2">Reference</th>
                    <th className="py-2">Counterparty</th>
                    <th className="py-2">Direction</th>
                    <th className="py-2">Date</th>
                    <th className="py-2 text-right">Amount</th>
                    <th className="py-2">Basis / Note</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {fcData.assumptions.map((a: any, i: number) => (
                    <tr key={i}>
                      <td className="py-2.5">{a.included ? <span className="text-emerald-400">✓ Included</span> : <span className="text-slate-500">○ Excluded</span>}</td>
                      <td className="py-2.5 font-mono text-slate-200">{a.reference}</td>
                      <td className="py-2.5 text-slate-300">{a.counterparty}</td>
                      <td className="py-2.5 capitalize text-slate-400">{a.direction}</td>
                      <td className="py-2.5 text-slate-400">{fmtDate(a.scheduled_date)}</td>
                      <td className="tabular py-2.5 text-right font-semibold text-white">{fmtMoney(a.amount, cur)}</td>
                      <td className="py-2.5 text-slate-400">{a.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {tab === "scenarios" && scData && (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            <KpiCard label="Optimistic (On-Time)" value={fmtMoney(scData.optimistic.projected_closing_cash, cur)} sub="Collections arrive on due/expected date" tone="green" />
            <KpiCard label="Base Case (History-Adj.)" value={fmtMoney(scData.base.projected_closing_cash, cur)} sub={`${scData.adjusted_customer_count} customer(s) shifted by avg lag (2+ paid)`} tone="blue" />
            <KpiCard label="Conservative (+15d, 85%)" value={fmtMoney(scData.conservative.projected_closing_cash, cur)} sub="Delayed & partial collections; bills stay due" tone={scData.conservative.threshold_breach_dates?.length ? "red" : "amber"} />
          </div>

          <div className="glass-card mt-5 rounded-2xl p-5">
            <h3 className="mb-3 text-sm font-bold text-white">Scenario Comparison Curve</h3>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={scenarioSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                  <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                  <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid rgba(148,163,184,0.2)", borderRadius: 10 }} />
                  <Legend />
                  <Line type="monotone" dataKey="Optimistic" stroke="#10b981" strokeDasharray="4 4" strokeWidth={2} />
                  <Line type="monotone" dataKey="Base" stroke="#38bdf8" strokeWidth={2.8} />
                  <Line type="monotone" dataKey="Conservative" stroke="#fb7185" strokeDasharray="4 4" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="glass-card mt-5 rounded-2xl p-5">
            <h3 className="mb-1 text-sm font-bold text-white">Interactive What-If Simulator (Read-Only)</h3>
            <p className="mb-4 text-xs text-slate-400">Adjust assumptions below — nothing alters your real invoices, payables, or ledger.</p>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <div className="mb-1 flex justify-between text-xs"><span className="text-slate-400">Collection delay</span><span className="font-mono text-sky-300">+{wiDelay}d</span></div>
                <input type="range" min={0} max={60} step={5} value={wiDelay} onChange={(e) => setWiDelay(Number(e.target.value))} className="w-full accent-sky-500" />
              </div>
              <div>
                <div className="mb-1 flex justify-between text-xs"><span className="text-slate-400">Collection rate</span><span className="font-mono text-emerald-300">{wiRate}%</span></div>
                <input type="range" min={50} max={100} step={5} value={wiRate} onChange={(e) => setWiRate(Number(e.target.value))} className="w-full accent-emerald-500" />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Extra unexpected expense</label>
                <input type="number" step="500" min="0" value={wiExtra} onChange={(e) => setWiExtra(e.target.value)} className={inputCls} />
              </div>
              <div>
                <div className="mb-1 flex justify-between text-xs"><span className="text-slate-400">Expense occurs on day</span><span className="font-mono text-amber-300">Day {wiDay}</span></div>
                <input type="range" min={1} max={horizon} value={wiDay} onChange={(e) => setWiDay(Number(e.target.value))} className="w-full accent-amber-500" />
              </div>
            </div>
            {wiResult && (
              <div className={`mt-4 rounded-xl border p-4 text-sm ${wiResult.threshold_breach_dates?.length ? "border-rose-500/35 bg-rose-500/10 text-rose-200" : "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"}`}>
                <strong>What-If Closing Cash ({horizon}d):</strong> {fmtMoney(wiResult.projected_closing_cash, cur)} · Lowest: {fmtMoney(wiResult.lowest_projected_cash, cur)} on {fmtDate(wiResult.lowest_projected_date)}
                {wiResult.threshold_breach_dates?.length > 0 && ` · Drops below threshold starting ${fmtDate(wiResult.threshold_breach_dates[0])}`}
              </div>
            )}
          </div>

          <div className="glass-card mt-5 rounded-2xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-bold text-white">Forecast vs. Actual Accuracy Tracking</h3>
                <p className="text-xs text-slate-400">
                  Saved: {accuracy?.total_snapshots ?? 0} · Matured: {accuracy?.matured_count ?? 0} · Pending: {accuracy?.pending_count ?? 0}
                </p>
              </div>
              <button onClick={saveSnapshot} className={`${btnPrimary} py-2 text-xs`}>
                <Camera className="h-3.5 w-3.5" /> Save {horizon}d Snapshot
              </button>
            </div>
            {accuracy?.by_scenario?.length > 0 && (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-white/10 text-slate-500">
                    <tr><th className="py-2">Scenario</th><th className="py-2">Samples</th><th className="py-2 text-right">MAE</th><th className="py-2 text-right">Avg Bias</th></tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.05]">
                    {accuracy.by_scenario.map((r: any) => (
                      <tr key={r.scenario}>
                        <td className="py-2 capitalize font-semibold text-white">{r.scenario}</td>
                        <td className="py-2 text-slate-300">{r.sample_count}</td>
                        <td className="tabular py-2 text-right text-slate-200">{fmtMoney(r.mae, cur)}</td>
                        <td className="tabular py-2 text-right text-slate-300">{fmtMoney(r.avg_bias, cur)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {tab === "ledger" && ledger && (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="glass-card rounded-2xl p-5 lg:col-span-4">
            <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-white">
              <Plus className="h-4 w-4 text-sky-400" /> Record Cash Movement
            </h3>
            <form onSubmit={handleAddTx} className="space-y-3">
              <select value={sourceType} onChange={(e) => { setSourceType(e.target.value); if (e.target.value === "planned" && txType === "adjustment") setTxType("inflow"); }} className={inputCls}>
                <option value="manual">Actual manual movement</option>
                <option value="planned">One-off planned forecast entry</option>
              </select>
              <select value={txType} onChange={(e) => setTxType(e.target.value)} className={inputCls}>
                <option value="inflow">Inflow</option>
                <option value="outflow">Outflow</option>
                {sourceType === "manual" && <option value="adjustment">Adjustment (+/-)</option>}
              </select>
              <input required type="number" step="0.01" placeholder="Amount" value={txAmt} onChange={(e) => setTxAmt(e.target.value)} className={inputCls} />
              <input required type="date" value={txDate} onChange={(e) => setTxDate(e.target.value)} className={inputCls} />
              <input required placeholder="Description" value={txDesc} onChange={(e) => setTxDesc(e.target.value)} className={inputCls} />
              <button type="submit" className={`${btnPrimary} w-full`}>Save Entry</button>
            </form>
          </div>

          <div className="glass-card rounded-2xl p-5 lg:col-span-8">
            <h3 className="mb-3 text-sm font-bold text-white">Canonical Cash Ledger ({fmtMoney(ledger.balance.current_cash, cur)})</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-white/10 text-slate-500">
                  <tr>
                    <th className="py-2">Date</th>
                    <th className="py-2">Type</th>
                    <th className="py-2">Description</th>
                    <th className="py-2 text-right">Amount</th>
                    <th className="py-2"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {ledger.transactions.map((t: any) => (
                    <tr key={t.id}>
                      <td className="py-2.5 text-slate-400">{fmtDate(t.date)}</td>
                      <td className="py-2.5 capitalize text-slate-300">{t.transaction_type}</td>
                      <td className="py-2.5 text-slate-200">{t.description}</td>
                      <td className={`tabular py-2.5 text-right font-semibold ${t.transaction_type === "inflow" ? "text-emerald-400" : "text-rose-400"}`}>{fmtMoney(t.amount, cur)}</td>
                      <td className="py-2.5 text-right">
                        {!["invoice_payment", "payable_payment"].includes(t.source_type) && (
                          <button onClick={() => reverseTx(t.id)} className={`${btnSecondary} py-1 px-2 text-[10px]`}>
                            <RotateCcw className="h-3 w-3" /> Reverse
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
