"use client";

import { useCallback, useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download, Plus, RotateCcw, Trash2 } from "lucide-react";
import { apiDownload, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { KpiCard, Notice, PageHeader, StatusBadge, btnDanger, btnPrimary, btnSecondary, inputCls } from "@/components/ui";
import { PAYMENT_METHODS, fmtDate, fmtMoney } from "@/lib/site";

export default function InvoicesPage() {
  const { workspace } = useAuth();
  const cur = workspace?.base_currency || "INR";
  const today = workspace?.as_of || new Date().toISOString().slice(0, 10);

  const [data, setData] = useState<any>(null);
  const [customers, setCustomers] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [tab, setTab] = useState<"list" | "create" | "csv">("list");

  // Create form
  const [custId, setCustId] = useState("");
  const [invNum, setInvNum] = useState("");
  const [issueDate, setIssueDate] = useState(today);
  const [dueDate, setDueDate] = useState(today);
  const [subtotal, setSubtotal] = useState("");
  const [tax, setTax] = useState("0");
  const [desc, setDesc] = useState("");
  const [invStatus, setInvStatus] = useState("issued");

  // Detail modal/panel
  const [selected, setSelected] = useState<any>(null);
  const [payAmt, setPayAmt] = useState("");
  const [payDate, setPayDate] = useState(today);
  const [payMethod, setPayMethod] = useState(PAYMENT_METHODS[0]);
  const [editSub, setEditSub] = useState("");
  const [editTax, setEditTax] = useState("0");
  const [confirmCredit, setConfirmCredit] = useState(false);

  // CSV
  const [csvKind, setCsvKind] = useState<"invoices" | "invoice_payments">("invoices");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvPreview, setCsvPreview] = useState<any>(null);

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const qs = new URLSearchParams();
      if (search) qs.set("search", search);
      if (statusFilter !== "all") qs.set("status_filter", statusFilter);
      const [invRes, custRes] = await Promise.all([
        apiFetch(`/api/invoices?${qs.toString()}`),
        apiFetch("/api/parties/customers"),
      ]);
      setData(invRes);
      setCustomers(custRes.items || []);
      if (!custId && custRes.items?.length) setCustId(custRes.items[0].id);
    } catch (e: any) {
      setErr(e.message);
    }
  }, [search, statusFilter, custId]);

  useEffect(() => {
    load();
  }, [load]);

  const openDetail = async (id: string) => {
    const d = await apiFetch(`/api/invoices/${id}`);
    setSelected(d);
    setPayAmt(d.invoice.outstanding_balance);
    setEditSub(d.invoice.subtotal);
    setEditTax(d.invoice.tax_amount);
    setConfirmCredit(false);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      await apiFetch("/api/invoices", {
        method: "POST",
        body: JSON.stringify({
          customer_id: custId,
          invoice_number: invNum,
          issue_date: issueDate,
          due_date: dueDate,
          subtotal,
          tax_amount: tax || "0",
          status: invStatus,
          description: desc || null,
        }),
      });
      setInvNum("");
      setSubtotal("");
      setDesc("");
      setMsg("Invoice created.");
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
      await apiFetch(`/api/invoices/${selected.invoice.id}/payments`, {
        method: "POST",
        body: JSON.stringify({ amount: payAmt, payment_date: payDate, payment_method: payMethod }),
      });
      setMsg("Payment recorded and cash ledger updated.");
      await openDetail(selected.invoice.id);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleUpdateTotal = async () => {
    setErr(null);
    try {
      await apiFetch(`/api/invoices/${selected.invoice.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          subtotal: editSub,
          tax_amount: editTax,
          confirm_unapplied_credit: confirmCredit,
        }),
      });
      setMsg("Invoice updated.");
      await openDetail(selected.invoice.id);
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const handleAttach = async (file: File | null) => {
    if (!file || !selected) return;
    const fd = new FormData();
    fd.append("file", file);
    await apiFetch(`/api/invoices/${selected.invoice.id}/attachments`, { method: "POST", body: fd });
    setMsg("Attachment uploaded.");
    openDetail(selected.invoice.id);
  };

  const agingChart = data
    ? Object.entries(data.summary.aging_buckets).map(([bucket, amt]) => ({
        bucket,
        amount: Number(amt),
      }))
    : [];

  return (
    <div>
      <PageHeader
        title="Invoices & Receivables"
        subtitle="Track issued invoices, partial payments, unapplied credits, aging buckets, and attachments."
      />
      {err && <Notice tone="error">{err}</Notice>}
      {msg && <Notice tone="success">{msg}</Notice>}

      {data && (
        <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard label="Total Receivables" value={fmtMoney(data.summary.total_receivables, cur)} sub={`${data.summary.active_count} active invoice(s)`} tone="blue" />
          <KpiCard label="Overdue" value={fmtMoney(data.summary.overdue_receivables, cur)} sub={`${data.summary.overdue_count} overdue`} tone={Number(data.summary.overdue_receivables) > 0 ? "red" : "green"} />
          <KpiCard label="Total Collected" value={fmtMoney(data.summary.total_paid, cur)} tone="green" />
          <KpiCard label="Top Customer" value={data.summary.top_customers[0]?.customer_name || "—"} sub={data.summary.top_customers[0] ? fmtMoney(data.summary.top_customers[0].outstanding, cur) : "No open balance"} tone="slate" />
        </div>
      )}

      <div className="mb-5 inline-flex gap-1 rounded-xl border border-white/10 bg-black/40 p-1">
        {([["list", "All Invoices & Aging"], ["create", "New Invoice"], ["csv", "CSV Import"]] as const).map(([k, lbl]) => (
          <button key={k} onClick={() => setTab(k)} className={`rounded-lg px-4 py-2 text-xs font-semibold ${tab === k ? "bg-white/15 text-white" : "text-slate-400 hover:text-white"}`}>{lbl}</button>
        ))}
      </div>

      {tab === "list" && data && (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-8">
            <div className="flex flex-wrap gap-2">
              <input placeholder="Search invoice # or customer…" value={search} onChange={(e) => setSearch(e.target.value)} className={`${inputCls} max-w-xs`} />
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className={`${inputCls} w-auto`}>
                <option value="all">All Statuses</option>
                <option value="overdue">Overdue</option>
                <option value="unpaid">Unpaid</option>
                <option value="partially">Partially paid</option>
                <option value="paid">Paid</option>
                <option value="draft">Draft</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>

            <div className="glass-card rounded-2xl p-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-white/10 text-slate-500">
                  <tr>
                    <th className="py-2">Invoice</th>
                    <th className="py-2">Customer</th>
                    <th className="py-2">Due</th>
                    <th className="py-2 text-right">Total</th>
                    <th className="py-2 text-right">Balance</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {data.items.map((inv: any) => (
                    <tr key={inv.id} onClick={() => openDetail(inv.id)} className="cursor-pointer transition hover:bg-white/[0.04]">
                      <td className="py-2.5 font-mono text-sky-300">{inv.invoice_number}</td>
                      <td className="py-2.5 text-slate-200">{inv.customer_name}</td>
                      <td className="py-2.5 text-slate-400">{fmtDate(inv.due_date)}</td>
                      <td className="tabular py-2.5 text-right text-slate-300">{fmtMoney(inv.total_amount, cur)}</td>
                      <td className="tabular py-2.5 text-right font-semibold text-white">{fmtMoney(inv.outstanding_balance, cur)}</td>
                      <td className="py-2.5"><StatusBadge status={inv.display_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="glass-card rounded-2xl p-5">
              <h3 className="mb-3 text-sm font-bold text-white">Receivables Aging</h3>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={agingChart}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                    <XAxis dataKey="bucket" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ background: "#0b1120", border: "1px solid rgba(148,163,184,0.2)", borderRadius: 10 }} />
                    <Bar dataKey="amount" fill="#38bdf8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="lg:col-span-4">
            {selected ? (
              <div className="glass-card rounded-2xl p-5 space-y-4">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="font-mono text-xs text-sky-400">{selected.invoice.invoice_number}</div>
                    <h3 className="text-lg font-bold text-white">{selected.invoice.customer_name}</h3>
                    <div className="mt-1"><StatusBadge status={selected.invoice.display_status} /></div>
                  </div>
                  <button onClick={() => setSelected(null)} className="text-xs text-slate-400 hover:text-white">Close</button>
                </div>

                <div className="grid grid-cols-2 gap-2 rounded-xl border border-white/10 bg-black/30 p-3 text-xs">
                  <div><div className="text-slate-500">Total</div><div className="tabular font-bold text-white">{fmtMoney(selected.invoice.total_amount, cur)}</div></div>
                  <div><div className="text-slate-500">Paid</div><div className="tabular font-bold text-emerald-400">{fmtMoney(selected.invoice.amount_paid, cur)}</div></div>
                  <div><div className="text-slate-500">Balance</div><div className="tabular font-bold text-white">{fmtMoney(selected.invoice.outstanding_balance, cur)}</div></div>
                  <div><div className="text-slate-500">Unapplied Credit</div><div className="tabular font-bold text-amber-300">{fmtMoney(selected.invoice.unapplied_credit, cur)}</div></div>
                </div>

                {selected.invoice.lifecycle_status !== "cancelled" && (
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

                <div className="space-y-2 border-t border-white/10 pt-3">
                  <div className="text-xs font-bold text-white">Edit Invoice Total</div>
                  <div className="grid grid-cols-2 gap-2">
                    <input type="number" step="0.01" value={editSub} onChange={(e) => setEditSub(e.target.value)} className={inputCls} />
                    <input type="number" step="0.01" value={editTax} onChange={(e) => setEditTax(e.target.value)} className={inputCls} />
                  </div>
                  {Number(editSub || 0) + Number(editTax || 0) < Number(selected.invoice.amount_paid) && (
                    <label className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-200">
                      <input type="checkbox" checked={confirmCredit} onChange={(e) => setConfirmCredit(e.target.checked)} className="mt-0.5 accent-amber-500" />
                      Confirm unapplied credit: {(Number(selected.invoice.amount_paid) - (Number(editSub || 0) + Number(editTax || 0))).toFixed(2)}
                    </label>
                  )}
                  <button onClick={handleUpdateTotal} className={`${btnSecondary} w-full py-2 text-xs`}>Save Total</button>
                </div>

                <div className="border-t border-white/10 pt-3">
                  <div className="mb-2 text-xs font-bold text-white">Payments ({selected.payments.length})</div>
                  {selected.payments.map((p: any) => (
                    <div key={p.id} className="mb-1.5 flex items-center justify-between rounded-lg bg-white/[0.03] px-2.5 py-2 text-xs">
                      <span className={p.is_reversed ? "line-through text-slate-500" : "text-slate-200"}>{fmtMoney(p.amount, cur)} · {fmtDate(p.payment_date)}</span>
                      {!p.is_reversed && (
                        <button onClick={async () => { await apiFetch(`/api/invoices/payments/${p.id}/reverse`, { method: "POST" }); openDetail(selected.invoice.id); load(); }} className="text-[10px] text-rose-300 hover:underline">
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
                      <button onClick={async () => { await apiFetch(`/api/invoices/attachments/${a.id}`, { method: "DELETE" }); openDetail(selected.invoice.id); }} className="text-rose-400"><Trash2 className="h-3.5 w-3.5" /></button>
                    </div>
                  ))}
                  <label className={`${btnSecondary} mt-2 w-full cursor-pointer py-1.5 text-xs`}>
                    Attach PDF / Image
                    <input type="file" className="hidden" accept=".pdf,.png,.jpg,.jpeg,.webp" onChange={(e) => handleAttach(e.target.files?.[0] || null)} />
                  </label>
                </div>

                <div className="flex gap-2 border-t border-white/10 pt-3">
                  {selected.invoice.lifecycle_status === "draft" && (
                    <button onClick={async () => { await apiFetch(`/api/invoices/${selected.invoice.id}/issue`, { method: "POST" }); openDetail(selected.invoice.id); load(); }} className={`${btnPrimary} flex-1 py-2 text-xs`}>Issue</button>
                  )}
                  {selected.invoice.lifecycle_status !== "cancelled" && Number(selected.invoice.amount_paid) === 0 && (
                    <button onClick={async () => { await apiFetch(`/api/invoices/${selected.invoice.id}/cancel`, { method: "POST" }); openDetail(selected.invoice.id); load(); }} className={`${btnDanger} flex-1 py-2 text-xs`}>Cancel</button>
                  )}
                </div>
              </div>
            ) : (
              <div className="glass-card rounded-2xl p-6 text-center text-xs text-slate-400">
                Click any invoice row to record payments, edit totals, reverse payments, or manage attachments.
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "create" && (
        <div className="glass-card max-w-2xl rounded-2xl p-6">
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Customer *</label>
                <select required value={custId} onChange={(e) => setCustId(e.target.value)} className={inputCls}>
                  {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Invoice Number *</label>
                <input required value={invNum} onChange={(e) => setInvNum(e.target.value)} className={inputCls} />
              </div>
              <div><label className="mb-1 block text-xs text-slate-400">Issue Date</label><input type="date" value={issueDate} onChange={(e) => setIssueDate(e.target.value)} className={inputCls} /></div>
              <div><label className="mb-1 block text-xs text-slate-400">Due Date</label><input type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} className={inputCls} /></div>
              <div><label className="mb-1 block text-xs text-slate-400">Subtotal *</label><input required type="number" step="0.01" value={subtotal} onChange={(e) => setSubtotal(e.target.value)} className={inputCls} /></div>
              <div><label className="mb-1 block text-xs text-slate-400">Tax Amount</label><input type="number" step="0.01" value={tax} onChange={(e) => setTax(e.target.value)} className={inputCls} /></div>
            </div>
            <div><label className="mb-1 block text-xs text-slate-400">Description</label><input value={desc} onChange={(e) => setDesc(e.target.value)} className={inputCls} /></div>
            <div><label className="mb-1 block text-xs text-slate-400">Status</label><select value={invStatus} onChange={(e) => setInvStatus(e.target.value)} className={inputCls}><option value="issued">Issued (active receivable)</option><option value="draft">Draft</option></select></div>
            <button type="submit" className={btnPrimary}><Plus className="h-4 w-4" /> Create Invoice</button>
          </form>
        </div>
      )}

      {tab === "csv" && (
        <div className="glass-card max-w-2xl rounded-2xl p-6 space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <select value={csvKind} onChange={(e) => { setCsvKind(e.target.value as any); setCsvPreview(null); }} className={`${inputCls} w-auto`}>
              <option value="invoices">Invoices CSV</option>
              <option value="invoice_payments">Invoice Payments CSV</option>
            </select>
            <button onClick={() => apiDownload(`/api/invoices/csv-template/${csvKind}`, `${csvKind}_template.csv`)} className={btnSecondary}>
              <Download className="h-4 w-4" /> Template
            </button>
          </div>
          <input type="file" accept=".csv" onChange={(e) => setCsvFile(e.target.files?.[0] || null)} className="text-xs text-slate-300" />
          <div className="flex gap-2">
            <button disabled={!csvFile} onClick={async () => { if (!csvFile) return; const fd = new FormData(); fd.append("file", csvFile); setCsvPreview(await apiFetch(`/api/invoices/import/${csvKind}/preview`, { method: "POST", body: fd })); }} className={btnSecondary}>Preview &amp; Validate</button>
            <button disabled={!csvFile} onClick={async () => { if (!csvFile) return; const fd = new FormData(); fd.append("file", csvFile); const r = await apiFetch(`/api/invoices/import/${csvKind}/commit`, { method: "POST", body: fd }); setMsg(`Imported ${r.imported}, skipped ${r.skipped}, errors ${r.errors}.`); setCsvPreview(null); load(); }} className={btnPrimary}>Commit Import</button>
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
