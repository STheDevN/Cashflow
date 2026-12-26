"use client";

import { useCallback, useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download, Plus, RotateCcw, Trash2 } from "lucide-react";
import { apiDownload, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { KpiCard, Notice, PageHeader, StatusBadge, btnDanger, btnPrimary, btnSecondary, inputCls } from "@/components/ui";
import { PAYMENT_METHODS, fmtDate, fmtMoney } from "@/lib/site";

export default function PayablesPage() {
  const { workspace } = useAuth();
  const cur = workspace?.base_currency || "INR";
  const today = workspace?.as_of || new Date().toISOString().slice(0, 10);

  const [data, setData] = useState<any>(null);
  const [suppliers, setSuppliers] = useState<any[]>([]);
  const [cats, setCats] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<"list" | "create" | "csv">("list");

  const [desc, setDesc] = useState("");
  const [amt, setAmt] = useState("");
  const [billDate, setBillDate] = useState(today);
  const [dueDate, setDueDate] = useState("");
  const [supId, setSupId] = useState("");
  const [catId, setCatId] = useState("");
  const [payFullNow, setPayFullNow] = useState(false);

  const [selected, setSelected] = useState<any>(null);
  const [payAmt, setPayAmt] = useState("");
  const [payDate, setPayDate] = useState(today);
  const [payMethod, setPayMethod] = useState(PAYMENT_METHODS[0]);

  const [csvKind, setCsvKind] = useState<"expenses" | "payable_payments">("expenses");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvPreview, setCsvPreview] = useState<any>(null);

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [pRes, sRes, cRes] = await Promise.all([
        apiFetch(`/api/payables${search ? `?search=${encodeURIComponent(search)}` : ""}`),
        apiFetch("/api/parties/suppliers"),
        apiFetch("/api/payables/categories?category_type=expense"),
      ]);
      setData(pRes);
      setSuppliers(sRes.items || []);
      setCats(cRes.items || []);
      if (!catId && cRes.items?.length) setCatId(cRes.items[0].id);
    } catch (e: any) {
      setErr(e.message);
    }
  }, [search, catId]);

  useEffect(() => {
    load();
  }, [load]);

  const openDetail = async (id: string) => {
    const d = await apiFetch(`/api/payables/${id}`);
    setSelected(d);
    setPayAmt(d.payable.outstanding_balance);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch("/api/payables", {
        method: "POST",
        body: JSON.stringify({
          description: desc,
          amount: amt,
          bill_date: billDate,
          due_date: dueDate || null,
          supplier_id: supId || null,
          category_id: catId || null,
          pay_full_now: payFullNow,
        }),
      });
      setDesc("");
      setAmt("");
      setMsg("Payable recorded.");
      setTab("list");
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleRecordPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch(`/api/payables/${selected.payable.id}/payments`, {
        method: "POST",
        body: JSON.stringify({ amount: payAmt, payment_date: payDate, payment_method: payMethod }),
      });
      setMsg("Payment recorded.");
      await openDetail(selected.payable.id);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const catChart = data
    ? data.summary.by_category.slice(0, 7).map((r: any) => ({ name: r.category, amount: Number(r.amount) }))
    : [];

  return (
    <div>
      <PageHeader title="Payables & Expenses" subtitle="Track supplier bills, operating expenses, partial payments, and category spend." />
      {err && <Notice tone="error">{err}</Notice>}
      {msg && <Notice tone="success">{msg}</Notice>}

      {data && (
        <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard label="Total Outstanding" value={fmtMoney(data.summary.total_outstanding, cur)} tone="blue" />
          <KpiCard label="Overdue Bills" value={fmtMoney(data.summary.total_overdue, cur)} sub={`${data.summary.overdue_count} overdue`} tone={Number(data.summary.total_overdue) > 0 ? "red" : "green"} />
          <KpiCard label="Upcoming" value={fmtMoney(data.summary.total_upcoming, cur)} sub={`${data.summary.upcoming_count} upcoming`} tone="amber" />
          <KpiCard label="Total Paid" value={fmtMoney(data.summary.total_paid, cur)} tone="green" />
        </div>
      )}

      <div className="mb-5 inline-flex gap-1 rounded-xl border border-white/10 bg-black/40 p-1">
        {([["list", "All Bills & Categories"], ["create", "Add Bill / Expense"], ["csv", "CSV Import"]] as const).map(([k, lbl]) => (
          <button key={k} onClick={() => setTab(k)} className={`rounded-lg px-4 py-2 text-xs font-semibold ${tab === k ? "bg-white/15 text-white" : "text-slate-400 hover:text-white"}`}>{lbl}</button>
        ))}
      </div>

      {tab === "list" && data && (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            <input placeholder="Search bills, supplier, category…" value={search} onChange={(e) => setSearch(e.target.value)} className={`${inputCls} max-w-xs`} />
            <div className="glass-card overflow-x-auto rounded-2xl p-4">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-white/10 text-slate-500">
                  <tr>
                    <th className="py-2">Description</th>
                    <th className="py-2">Supplier</th>
                    <th className="py-2">Category</th>
                    <th className="py-2">Due</th>
                    <th className="py-2 text-right">Balance</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {data.items.map((p: any) => (
                    <tr key={p.id} onClick={() => openDetail(p.id)} className="cursor-pointer hover:bg-white/[0.04]">
                      <td className="py-2.5 text-slate-100">{p.description}</td>
                      <td className="py-2.5 text-slate-300">{p.supplier_name}</td>
                      <td className="py-2.5 text-slate-400">{p.category_name}</td>
                      <td className="py-2.5 text-slate-400">{fmtDate(p.due_date)}</td>
                      <td className="tabular py-2.5 text-right font-semibold text-white">{fmtMoney(p.outstanding_balance, cur)}</td>
                      <td className="py-2.5"><StatusBadge status={p.display_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {catChart.length > 0 && (
              <div className="glass-card rounded-2xl p-5">
                <h3 className="mb-3 text-sm font-bold text-white">Spend by Category</h3>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={catChart} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                      <XAxis type="number" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <YAxis type="category" dataKey="name" width={120} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                      <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid rgba(148,163,184,0.2)", borderRadius: 10 }} />
                      <Bar dataKey="amount" fill="#10b981" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>

          <div className="lg:col-span-4">
            {selected ? (
              <div className="glass-card space-y-4 rounded-2xl p-5">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-lg font-bold text-white">{selected.payable.description}</h3>
                    <div className="text-xs text-slate-400">{selected.payable.supplier_name} · {selected.payable.category_name}</div>
                    <div className="mt-1"><StatusBadge status={selected.payable.display_status} /></div>
                  </div>
                  <button onClick={() => setSelected(null)} className="text-xs text-slate-400 hover:text-white">Close</button>
                </div>

                <div className="grid grid-cols-2 gap-2 rounded-xl border border-white/10 bg-black/30 p-3 text-xs">
                  <div><div className="text-slate-500">Amount</div><div className="tabular font-bold text-white">{fmtMoney(selected.payable.amount, cur)}</div></div>
                  <div><div className="text-slate-500">Balance</div><div className="tabular font-bold text-amber-300">{fmtMoney(selected.payable.outstanding_balance, cur)}</div></div>
                </div>

                {selected.payable.lifecycle_status !== "cancelled" && Number(selected.payable.outstanding_balance) > 0 && (
                  <form onSubmit={handleRecordPayment} className="space-y-2 border-t border-white/10 pt-3">
                    <div className="text-xs font-bold text-white">Record Payment</div>
                    <input required type="number" step="0.01" value={payAmt} onChange={(e) => setPayAmt(e.target.value)} className={inputCls} />
                    <div className="grid grid-cols-2 gap-2">
                      <input type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} className={inputCls} />
                      <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} className={inputCls}>
                        {PAYMENT_METHODS.map((m) => <option key={m}>{m}</option>)}
                      </select>
                    </div>
                    <button type="submit" className={`${btnPrimary} w-full py-2 text-xs`}>Record Payment</button>
                  </form>
                )}

                <div className="border-t border-white/10 pt-3">
                  <div className="mb-2 text-xs font-bold text-white">Payments ({selected.payments.length})</div>
                  {selected.payments.map((p: any) => (
                    <div key={p.id} className="mb-1.5 flex items-center justify-between rounded-lg bg-white/[0.03] px-2.5 py-2 text-xs">
                      <span className={p.is_reversed ? "line-through text-slate-500" : "text-slate-200"}>{fmtMoney(p.amount, cur)} · {fmtDate(p.payment_date)}</span>
                      {!p.is_reversed && (
                        <button onClick={async () => { await apiFetch(`/api/payables/payments/${p.id}/reverse`, { method: "POST" }); openDetail(selected.payable.id); load(); }} className="text-[10px] text-rose-300 hover:underline">
                          <RotateCcw className="inline h-3 w-3" /> Reverse
                        </button>
                      )}
                    </div>
                  ))}
                </div>

                <div className="border-t border-white/10 pt-3">
                  <div className="mb-2 text-xs font-bold text-white">Attachments ({selected.attachments.length})</div>
                  {selected.attachments.map((a: any) => (
                    <div key={a.id} className="mb-1.5 flex items-center justify-between rounded-lg bg-white/[0.03] px-2.5 py-1.5 text-xs">
                      <button onClick={() => apiDownload(`/api/invoices/attachments/${a.id}`, a.file_name)} className="truncate text-sky-300 hover:underline">{a.file_name}</button>
                      <button onClick={async () => { await apiFetch(`/api/invoices/attachments/${a.id}`, { method: "DELETE" }); openDetail(selected.payable.id); }} className="text-rose-400"><Trash2 className="h-3.5 w-3.5" /></button>
                    </div>
                  ))}
                  <label className={`${btnSecondary} mt-2 w-full cursor-pointer py-1.5 text-xs`}>
                    Attach Receipt / Bill
                    <input type="file" className="hidden" accept=".pdf,.png,.jpg,.jpeg,.webp" onChange={async (e) => { const f = e.target.files?.[0]; if (!f) return; const fd = new FormData(); fd.append("file", f); await apiFetch(`/api/payables/${selected.payable.id}/attachments`, { method: "POST", body: fd }); openDetail(selected.payable.id); }} />
                  </label>
                </div>

                {selected.payable.lifecycle_status !== "cancelled" && Number(selected.payable.amount_paid) === 0 && (
                  <button onClick={async () => { await apiFetch(`/api/payables/${selected.payable.id}/cancel`, { method: "POST" }); openDetail(selected.payable.id); load(); }} className={`${btnDanger} w-full py-2 text-xs`}>Cancel Payable</button>
                )}
              </div>
            ) : (
              <div className="glass-card rounded-2xl p-6 text-center text-xs text-slate-400">
                Click any payable row to record payments, reverse, cancel, or attach receipts.
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "create" && (
        <div className="glass-card max-w-2xl rounded-2xl p-6">
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2"><label className="mb-1 block text-xs text-slate-400">Description *</label><input required value={desc} onChange={(e) => setDesc(e.target.value)} className={inputCls} /></div>
              <div><label className="mb-1 block text-xs text-slate-400">Amount *</label><input required type="number" step="0.01" value={amt} onChange={(e) => setAmt(e.target.value)} className={inputCls} /></div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Category</label>
                <select value={catId} onChange={(e) => setCatId(e.target.value)} className={inputCls}>
                  <option value="">— Uncategorized —</option>
                  {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Supplier (optional)</label>
                <select value={supId} onChange={(e) => setSupId(e.target.value)} className={inputCls}>
                  <option value="">— None —</option>
                  {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </div>
              <div><label className="mb-1 block text-xs text-slate-400">Bill Date *</label><input required type="date" value={billDate} onChange={(e) => setBillDate(e.target.value)} className={inputCls} /></div>
              <div><label className="mb-1 block text-xs text-slate-400">Due Date (optional)</label><input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className={inputCls} /></div>
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input type="checkbox" checked={payFullNow} onChange={(e) => setPayFullNow(e.target.checked)} className="accent-emerald-500" />
              Also record full payment right now
            </label>
            <button type="submit" className={btnPrimary}><Plus className="h-4 w-4" /> Save Payable</button>
          </form>
        </div>
      )}

      {tab === "csv" && (
        <div className="glass-card max-w-2xl space-y-4 rounded-2xl p-6">
          <div className="flex flex-wrap gap-2">
            <select value={csvKind} onChange={(e) => { setCsvKind(e.target.value as any); setCsvPreview(null); }} className={`${inputCls} w-auto`}>
              <option value="expenses">Expenses / Payables CSV</option>
              <option value="payable_payments">Payable Payments CSV</option>
            </select>
            <button onClick={() => apiDownload(`/api/payables/csv-template/${csvKind}`, `${csvKind}_template.csv`)} className={btnSecondary}>
              <Download className="h-4 w-4" /> Template
            </button>
          </div>
          <input type="file" accept=".csv" onChange={(e) => setCsvFile(e.target.files?.[0] || null)} className="text-xs text-slate-300" />
          <div className="flex gap-2">
            <button disabled={!csvFile} onClick={async () => { if (!csvFile) return; const fd = new FormData(); fd.append("file", csvFile); setCsvPreview(await apiFetch(`/api/payables/import/${csvKind}/preview`, { method: "POST", body: fd })); }} className={btnSecondary}>Preview &amp; Validate</button>
            <button disabled={!csvFile} onClick={async () => { if (!csvFile) return; const fd = new FormData(); fd.append("file", csvFile); const r = await apiFetch(`/api/payables/import/${csvKind}/commit`, { method: "POST", body: fd }); setMsg(`Imported ${r.imported}, skipped ${r.skipped}, errors ${r.errors}.`); setCsvPreview(null); load(); }} className={btnPrimary}>Commit Import</button>
          </div>
          {csvPreview && (
            <div className="rounded-xl border border-white/10 bg-black/30 p-3 text-xs text-slate-300">
              Total: {csvPreview.total_rows} · Valid: <span className="text-emerald-400">{csvPreview.valid_count}</span> · Duplicates: <span className="text-amber-300">{csvPreview.duplicate_count}</span> · Errors: <span className="text-rose-400">{csvPreview.error_count}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
