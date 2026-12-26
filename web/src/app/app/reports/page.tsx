"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, FileText } from "lucide-react";
import { apiDownload, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { KpiCard, Notice, PageHeader, StatusBadge, btnPrimary, btnSecondary, inputCls } from "@/components/ui";
import { fmtDate, fmtMoney } from "@/lib/site";

export default function ReportsPage() {
  const { workspace } = useAuth();
  const cur = workspace?.base_currency || "INR";

  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [startDate, setStartDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() - 30);
    return d.toISOString().slice(0, 10);
  });
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setErr(null);
    try {
      setData(await apiFetch(`/api/reports/summary?start_date=${startDate}&end_date=${endDate}`));
    } catch (e: any) {
      setErr(e.message);
    }
  }, [startDate, endDate]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <PageHeader
        title="Reports & Exports"
        subtitle="Date-filtered summaries with formula-safe CSV exports and printable executive HTML/PDF report."
        right={
          <>
            <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className={`${inputCls} w-auto py-2 text-xs`} />
            <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className={`${inputCls} w-auto py-2 text-xs`} />
            <button onClick={() => apiDownload(`/api/reports/export/html?start_date=${startDate}&end_date=${endDate}`, "cashflow_iq_summary.html")} className={`${btnPrimary} py-2 text-xs`}>
              <FileText className="h-3.5 w-3.5" /> Printable HTML
            </button>
          </>
        }
      />

      {err && <Notice tone="error">{err}</Notice>}

      {data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard label="Cash Inflows" value={fmtMoney(data.cash_flow.inflows, cur)} tone="green" />
            <KpiCard label="Cash Outflows" value={fmtMoney(data.cash_flow.outflows, cur)} tone="amber" />
            <KpiCard label="Adjustments" value={fmtMoney(data.cash_flow.adjustments, cur)} tone="slate" />
            <KpiCard label="Closing Cash" value={fmtMoney(data.cash_flow.closing_cash, cur)} sub={`Net: ${fmtMoney(data.cash_flow.net_movement, cur)}`} tone="blue" />
          </div>

          <div className="flex flex-wrap gap-2">
            <button onClick={() => apiDownload(`/api/reports/export/csv/cash_flow?start_date=${startDate}&end_date=${endDate}`, "cash_flow.csv")} className={`${btnSecondary} py-2 text-xs`}><Download className="h-3.5 w-3.5" /> Cash Flow CSV</button>
            <button onClick={() => apiDownload(`/api/reports/export/csv/receivables?start_date=${startDate}&end_date=${endDate}`, "receivables.csv")} className={`${btnSecondary} py-2 text-xs`}><Download className="h-3.5 w-3.5" /> Receivables CSV</button>
            <button onClick={() => apiDownload(`/api/reports/export/csv/payables?start_date=${startDate}&end_date=${endDate}`, "payables.csv")} className={`${btnSecondary} py-2 text-xs`}><Download className="h-3.5 w-3.5" /> Payables CSV</button>
          </div>

          <div className="glass-card overflow-x-auto rounded-2xl p-5">
            <h3 className="mb-3 text-sm font-bold text-white">Receivables Summary (Invoiced: {fmtMoney(data.receivables.total_invoiced, cur)} · Paid: {fmtMoney(data.receivables.total_paid, cur)})</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-white/10 text-slate-500">
                <tr><th className="py-2">Invoice</th><th className="py-2">Customer</th><th className="py-2">Issue</th><th className="py-2 text-right">Total</th><th className="py-2 text-right">Paid</th><th className="py-2 text-right">Balance</th><th className="py-2">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {data.receivables.items.map((r: any) => (
                  <tr key={r.invoice_number}>
                    <td className="py-2 font-mono text-sky-300">{r.invoice_number}</td>
                    <td className="py-2 text-slate-200">{r.customer_name}</td>
                    <td className="py-2 text-slate-400">{fmtDate(r.issue_date)}</td>
                    <td className="tabular py-2 text-right text-slate-300">{fmtMoney(r.total_amount, cur)}</td>
                    <td className="tabular py-2 text-right text-emerald-400">{fmtMoney(r.amount_paid, cur)}</td>
                    <td className="tabular py-2 text-right font-semibold text-white">{fmtMoney(r.outstanding_balance, cur)}</td>
                    <td className="py-2"><StatusBadge status={r.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="glass-card overflow-x-auto rounded-2xl p-5">
            <h3 className="mb-3 text-sm font-bold text-white">Payables Summary (Billed: {fmtMoney(data.payables.total_billed, cur)} · Paid: {fmtMoney(data.payables.total_paid, cur)})</h3>
            <table className="w-full text-left text-xs">
              <thead className="border-b border-white/10 text-slate-500">
                <tr><th className="py-2">Description</th><th className="py-2">Supplier</th><th className="py-2">Category</th><th className="py-2 text-right">Amount</th><th className="py-2 text-right">Paid</th><th className="py-2 text-right">Balance</th><th className="py-2">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {data.payables.items.map((p: any, i: number) => (
                  <tr key={i}>
                    <td className="py-2 text-slate-100">{p.description}</td>
                    <td className="py-2 text-slate-300">{p.supplier_name}</td>
                    <td className="py-2 text-slate-400">{p.category_name}</td>
                    <td className="tabular py-2 text-right text-slate-300">{fmtMoney(p.amount, cur)}</td>
                    <td className="tabular py-2 text-right text-emerald-400">{fmtMoney(p.amount_paid, cur)}</td>
                    <td className="tabular py-2 text-right font-semibold text-white">{fmtMoney(p.outstanding_balance, cur)}</td>
                    <td className="py-2"><StatusBadge status={p.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
