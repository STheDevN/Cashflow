"use client";

import { useCallback, useEffect, useState } from "react";
import { Archive, Download, Plus, RotateCcw } from "lucide-react";
import { apiDownload, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { Notice, PageHeader, StatusBadge, btnPrimary, btnSecondary, inputCls } from "@/components/ui";
import { fmtDate, fmtMoney } from "@/lib/site";

export default function SuppliersPage() {
  const { workspace } = useAuth();
  const cur = workspace?.base_currency || "INR";

  const [items, setItems] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [selected, setSelected] = useState<any>(null);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const qs = new URLSearchParams();
      if (showArchived) qs.set("include_archived", "true");
      if (search) qs.set("search", search);
      const res = await apiFetch(`/api/parties/suppliers?${qs.toString()}`);
      setItems(res.items || []);
    } catch (e: any) {
      setErr(e.message);
    }
  }, [search, showArchived]);

  useEffect(() => {
    load();
  }, [load]);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch("/api/parties/suppliers", {
        method: "POST",
        body: JSON.stringify({ name, email: email || null, phone: phone || null }),
      });
      setName("");
      setEmail("");
      setPhone("");
      setMsg("Supplier added.");
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Suppliers"
        subtitle="Manage suppliers and track billed totals, last 30d spend trends, and open obligations."
        right={
          <button onClick={() => apiDownload("/api/parties/csv-template/suppliers", "suppliers_template.csv")} className={`${btnSecondary} py-2 text-xs`}>
            <Download className="h-3.5 w-3.5" /> CSV Template
          </button>
        }
      />
      {err && <Notice tone="error">{err}</Notice>}
      {msg && <Notice tone="success">{msg}</Notice>}

      <div className="mb-5 grid gap-4 lg:grid-cols-12">
        <form onSubmit={handleAdd} className="glass-card flex flex-wrap items-end gap-2 rounded-2xl p-4 lg:col-span-8">
          <div className="min-w-[160px] flex-1"><label className="mb-1 block text-[11px] text-slate-400">Name *</label><input required value={name} onChange={(e) => setName(e.target.value)} className={inputCls} /></div>
          <div className="min-w-[160px] flex-1"><label className="mb-1 block text-[11px] text-slate-400">Email</label><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputCls} /></div>
          <div className="min-w-[120px] flex-1"><label className="mb-1 block text-[11px] text-slate-400">Phone</label><input value={phone} onChange={(e) => setPhone(e.target.value)} className={inputCls} /></div>
          <button type="submit" className={btnPrimary}><Plus className="h-4 w-4" /> Add</button>
        </form>
        <div className="glass-card flex flex-col justify-between gap-2 rounded-2xl p-4 lg:col-span-4">
          <input type="file" accept=".csv" onChange={(e) => setCsvFile(e.target.files?.[0] || null)} className="text-xs text-slate-300" />
          <button
            disabled={!csvFile}
            onClick={async () => {
              if (!csvFile) return;
              const fd = new FormData();
              fd.append("file", csvFile);
              const r = await apiFetch("/api/parties/suppliers/import/commit", { method: "POST", body: fd });
              setMsg(`Imported ${r.imported}, skipped ${r.skipped}, errors ${r.errors}.`);
              load();
            }}
            className={`${btnSecondary} py-2 text-xs`}
          >
            Import Suppliers CSV
          </button>
        </div>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-3">
        <input placeholder="Search suppliers…" value={search} onChange={(e) => setSearch(e.target.value)} className={`${inputCls} max-w-xs`} />
        <label className="flex items-center gap-2 text-xs text-slate-400">
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} className="accent-sky-500" />
          Show archived
        </label>
      </div>

      <div className="grid gap-5 lg:grid-cols-12">
        <div className="glass-card overflow-x-auto rounded-2xl p-4 lg:col-span-8">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-white/10 text-slate-500">
              <tr>
                <th className="py-2">Supplier</th>
                <th className="py-2 text-right">Billed</th>
                <th className="py-2 text-right">Paid</th>
                <th className="py-2 text-right">Outstanding</th>
                <th className="py-2 text-right">Last 30d</th>
                <th className="py-2 text-right">Trend</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {items.map((s) => (
                <tr key={s.id} onClick={async () => setSelected(await apiFetch(`/api/parties/suppliers/${s.id}`))} className="cursor-pointer hover:bg-white/[0.04]">
                  <td className="py-2.5 font-semibold text-white">{s.name}{s.archived_at && <span className="ml-1.5 text-[10px] text-slate-500">(archived)</span>}</td>
                  <td className="tabular py-2.5 text-right text-slate-300">{fmtMoney(s.total_billed, cur)}</td>
                  <td className="tabular py-2.5 text-right text-emerald-400">{fmtMoney(s.total_paid, cur)}</td>
                  <td className="tabular py-2.5 text-right font-semibold text-white">{fmtMoney(s.outstanding, cur)}</td>
                  <td className="tabular py-2.5 text-right text-slate-300">{fmtMoney(s.last_30d_spend, cur)}</td>
                  <td className="py-2.5 text-right font-mono text-amber-300">{s.spend_change_pct !== null ? `${Number(s.spend_change_pct) >= 0 ? "+" : ""}${s.spend_change_pct}%` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="lg:col-span-4">
          {selected ? (
            <div className="glass-card space-y-4 rounded-2xl p-5">
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="text-lg font-bold text-white">{selected.supplier.name}</h3>
                  <div className="text-xs text-slate-400">{selected.supplier.email || "No email"} · {selected.supplier.phone || "No phone"}</div>
                </div>
                {selected.supplier.archived_at ? (
                  <button onClick={async () => { await apiFetch(`/api/parties/suppliers/${selected.supplier.id}/restore`, { method: "POST" }); setSelected(null); load(); }} className={`${btnSecondary} py-1.5 px-2.5 text-xs`}><RotateCcw className="h-3.5 w-3.5" /> Restore</button>
                ) : (
                  <button onClick={async () => { await apiFetch(`/api/parties/suppliers/${selected.supplier.id}/archive`, { method: "POST" }); setSelected(null); load(); }} className={`${btnSecondary} py-1.5 px-2.5 text-xs`}><Archive className="h-3.5 w-3.5" /> Archive</button>
                )}
              </div>
              <div className="space-y-2 border-t border-white/10 pt-3">
                <div className="text-xs font-bold text-white">Linked Payables ({selected.payables.length})</div>
                {selected.payables.map((b: any) => (
                  <div key={b.id} className="flex items-center justify-between rounded-lg bg-white/[0.03] px-3 py-2 text-xs">
                    <div>
                      <div className="text-slate-100">{b.description}</div>
                      <div className="text-[10px] text-slate-500">Bill {fmtDate(b.bill_date)}</div>
                    </div>
                    <div className="text-right">
                      <div className="tabular font-semibold text-white">{fmtMoney(b.outstanding_balance, cur)}</div>
                      <StatusBadge status={b.status} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="glass-card rounded-2xl p-6 text-center text-xs text-slate-400">Select a supplier row to inspect linked bills and archive/restore controls.</div>
          )}
        </div>
      </div>
    </div>
  );
}
