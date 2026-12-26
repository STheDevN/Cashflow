"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Sparkles, UploadCloud } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { Notice, PageHeader, btnPrimary, btnSecondary, inputCls } from "@/components/ui";

interface StagedDoc {
  id: string;
  kind: "invoice" | "bill";
  file: File;
  include: boolean;
  extractor_used?: string;
  warnings: string[];
  invoice_number: string;
  counterparty_name: string;
  issue_date: string;
  due_date: string;
  subtotal: string;
  tax_amount: string;
  description: string;
  category_id: string;
  paid_now: boolean;
}

export default function UploadPage() {
  const { workspace, refresh } = useAuth();
  const router = useRouter();
  const today = workspace?.as_of || new Date().toISOString().slice(0, 10);

  const [cats, setCats] = useState<{ id: string; name: string }[]>([]);
  const [docs, setDocs] = useState<StagedDoc[]>([]);
  const [extracting, setExtracting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/api/payables/categories?category_type=expense")
      .then((res) => setCats(res.items || []))
      .catch(() => {});
  }, []);

  const addFiles = (kind: "invoice" | "bill", list: FileList | null) => {
    if (!list?.length) return;
    const defaultDue = new Date();
    defaultDue.setDate(defaultDue.getDate() + (kind === "invoice" ? 30 : 15));
    const added: StagedDoc[] = Array.from(list).map((file, i) => ({
      id: `${kind}-${file.name}-${Date.now()}-${i}`,
      kind,
      file,
      include: true,
      warnings: [],
      invoice_number: "",
      counterparty_name: "",
      issue_date: today,
      due_date: defaultDue.toISOString().slice(0, 10),
      subtotal: "0.00",
      tax_amount: "0.00",
      description: "",
      category_id: cats[0]?.id || "",
      paid_now: false,
    }));
    setDocs((prev) => [...prev, ...added]);
  };

  const enableAiConsent = async () => {
    await apiFetch("/api/auth/workspaces/current", {
      method: "PATCH",
      body: JSON.stringify({ ai_consent_external: true }),
    });
    await refresh();
    setMsg("AI document extraction enabled for this workspace.");
  };

  const extractAll = async () => {
    setExtracting(true);
    setErr(null);
    setMsg(null);
    let ok = 0;
    const updated = [...docs];
    for (let i = 0; i < updated.length; i++) {
      const d = updated[i];
      const fd = new FormData();
      fd.append("kind", d.kind);
      fd.append("file", d.file);
      try {
        const res = await apiFetch("/api/documents/extract", { method: "POST", body: fd });
        updated[i] = {
          ...d,
          extractor_used: res.extractor_used,
          warnings: res.warnings || [],
          invoice_number: res.invoice_number || d.invoice_number,
          counterparty_name: res.counterparty_name || d.counterparty_name,
          issue_date: res.issue_date || d.issue_date,
          due_date: res.due_date || d.due_date,
          subtotal: res.subtotal || res.total_amount || d.subtotal,
          tax_amount: res.tax_amount || d.tax_amount,
          description:
            res.description ||
            (d.kind === "bill" && res.invoice_number ? `Bill ${res.invoice_number}` : "") ||
            (d.kind === "bill" && res.counterparty_name ? `${res.counterparty_name} bill` : "") ||
            d.description,
        };
        if (res.invoice_number || res.counterparty_name || res.subtotal || res.total_amount) ok++;
      } catch (e: any) {
        updated[i] = { ...d, warnings: [e.message] };
      }
      setDocs([...updated]);
    }
    setExtracting(false);
    setMsg(`Extracted fields from ${ok}/${updated.length} document(s). Review below before saving.`);
  };

  const updateDoc = (id: string, patch: Partial<StagedDoc>) => {
    setDocs((prev) => prev.map((d) => (d.id === id ? { ...d, ...patch } : d)));
  };

  const saveAll = async () => {
    const selected = docs.filter((d) => d.include);
    if (!selected.length) {
      setErr("Select at least one document to save.");
      return;
    }
    setSaving(true);
    setErr(null);
    setMsg(null);
    let invSaved = 0;
    let billSaved = 0;
    const errors: string[] = [];

    try {
      const custRes = await apiFetch("/api/parties/customers?include_archived=true");
      const supRes = await apiFetch("/api/parties/suppliers?include_archived=true");
      const custMap = new Map<string, string>((custRes.items || []).map((c: any) => [c.name.toLowerCase(), c.id]));
      const supMap = new Map<string, string>((supRes.items || []).map((s: any) => [s.name.toLowerCase(), s.id]));

      for (const d of selected) {
        try {
          if (d.kind === "invoice") {
            const cname = d.counterparty_name.trim();
            if (!cname) throw new Error("Customer name is required.");
            let cid = custMap.get(cname.toLowerCase());
            if (!cid) {
              const created = await apiFetch("/api/parties/customers", {
                method: "POST",
                body: JSON.stringify({ name: cname }),
              });
              cid = created.id as string;
              custMap.set(cname.toLowerCase(), cid);
            }
            const inv = await apiFetch("/api/invoices", {
              method: "POST",
              body: JSON.stringify({
                customer_id: cid,
                invoice_number: d.invoice_number,
                issue_date: d.issue_date,
                due_date: d.due_date,
                subtotal: d.subtotal || "0",
                tax_amount: d.tax_amount || "0",
                status: "issued",
                description: d.description || null,
              }),
            });
            if (d.paid_now) {
              const total = (Number(d.subtotal || 0) + Number(d.tax_amount || 0)).toFixed(2);
              await apiFetch(`/api/invoices/${inv.id}/payments`, {
                method: "POST",
                body: JSON.stringify({ amount: total, payment_date: d.issue_date, payment_method: "Bank Transfer" }),
              });
            }
            const fd = new FormData();
            fd.append("file", d.file);
            await apiFetch(`/api/invoices/${inv.id}/attachments`, { method: "POST", body: fd });
            invSaved++;
          } else {
            let sid: string | null = null;
            const sname = d.counterparty_name.trim();
            if (sname) {
              sid = supMap.get(sname.toLowerCase()) || null;
              if (!sid) {
                const created = await apiFetch("/api/parties/suppliers", {
                  method: "POST",
                  body: JSON.stringify({ name: sname }),
                });
                sid = created.id as string;
                supMap.set(sname.toLowerCase(), sid);
              }
            }
            const pay = await apiFetch("/api/payables", {
              method: "POST",
              body: JSON.stringify({
                description: d.description,
                amount: d.subtotal || "0",
                bill_date: d.issue_date,
                due_date: d.due_date || null,
                supplier_id: sid,
                category_id: d.category_id || cats[0]?.id || null,
                pay_full_now: d.paid_now,
              }),
            });
            const fd = new FormData();
            fd.append("file", d.file);
            await apiFetch(`/api/payables/${pay.id}/attachments`, { method: "POST", body: fd });
            billSaved++;
          }
        } catch (e: any) {
          errors.push(`${d.file.name}: ${e.message}`);
        }
      }

      if (errors.length) setErr(errors.join(" | "));
      if (invSaved || billSaved) {
        setMsg(`Saved ${invSaved} invoice(s) and ${billSaved} bill(s) with attachments!`);
        if (!errors.length) {
          setDocs([]);
        }
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Upload Documents"
        subtitle="Bulk upload PDFs or photos of customer invoices & supplier bills. Review AI-extracted fields before saving."
        right={
          <button onClick={() => router.push("/app")} className={btnSecondary}>
            Go to Dashboard →
          </button>
        }
      />

      {err && <Notice tone="error">{err}</Notice>}
      {msg && <Notice tone="success">{msg}</Notice>}

      {!workspace?.ai_consent_external ? (
        <div className="glass-card mb-5 flex flex-col items-start justify-between gap-3 rounded-2xl border border-blue-400/25 p-4 sm:flex-row sm:items-center">
          <div className="text-sm text-slate-300">
            Enable workspace AI consent to auto-extract PDFs and photos via Groq AI (nothing posts without your review).
          </div>
          <button onClick={enableAiConsent} className={`${btnPrimary} shrink-0 py-2 text-xs`}>
            <Sparkles className="h-3.5 w-3.5" /> Enable AI Extraction
          </button>
        </div>
      ) : (
        <Notice tone="success">AI extraction is enabled for this workspace. Review all extracted fields before saving.</Notice>
      )}

      <div className="grid gap-5 md:grid-cols-2">
        <label className="glass-card glass-card-hover flex cursor-pointer flex-col items-center rounded-2xl border-dashed p-8 text-center">
          <UploadCloud className="h-8 w-8 text-sky-400" />
          <div className="mt-2 text-sm font-bold text-white">Customer Invoices</div>
          <div className="mt-1 text-xs text-slate-400">PDF, PNG, JPG, JPEG, WEBP (adds to Receivables)</div>
          <input type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.webp" className="hidden" onChange={(e) => addFiles("invoice", e.target.files)} />
        </label>

        <label className="glass-card glass-card-hover flex cursor-pointer flex-col items-center rounded-2xl border-dashed p-8 text-center">
          <UploadCloud className="h-8 w-8 text-emerald-400" />
          <div className="mt-2 text-sm font-bold text-white">Supplier Bills &amp; Expenses</div>
          <div className="mt-1 text-xs text-slate-400">PDF, PNG, JPG, JPEG, WEBP (adds to Payables)</div>
          <input type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.webp" className="hidden" onChange={(e) => addFiles("bill", e.target.files)} />
        </label>
      </div>

      {docs.length > 0 && (
        <div className="mt-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-bold text-white">Staged Documents ({docs.length})</h2>
            <div className="flex gap-2">
              <button onClick={extractAll} disabled={extracting} className={btnPrimary}>
                <Sparkles className="h-4 w-4" />
                {extracting ? "Extracting…" : `Extract All (${docs.length})`}
              </button>
              <button onClick={saveAll} disabled={saving} className={btnSecondary}>
                {saving ? "Saving…" : "Save Confirmed →"}
              </button>
            </div>
          </div>

          <div className="space-y-4">
            {docs.map((d) => (
              <div key={d.id} className="glass-card rounded-2xl p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <label className="flex items-center gap-2 text-sm font-bold text-white">
                    <input type="checkbox" checked={d.include} onChange={(e) => updateDoc(d.id, { include: e.target.checked })} className="accent-sky-500" />
                    <span className="font-mono text-[10px] uppercase text-sky-400">{d.kind}</span>
                    {d.file.name}
                  </label>
                  {d.extractor_used && <span className="font-mono text-[10px] text-slate-400">Extractor: {d.extractor_used}</span>}
                </div>

                {d.warnings.map((w, i) => (
                  <div key={i} className="mb-2 rounded-lg border border-amber-500/25 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-200">{w}</div>
                ))}

                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {d.kind === "invoice" ? (
                    <>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Invoice # *</label><input value={d.invoice_number} onChange={(e) => updateDoc(d.id, { invoice_number: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Customer *</label><input value={d.counterparty_name} onChange={(e) => updateDoc(d.id, { counterparty_name: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Issue Date</label><input type="date" value={d.issue_date} onChange={(e) => updateDoc(d.id, { issue_date: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Due Date</label><input type="date" value={d.due_date} onChange={(e) => updateDoc(d.id, { due_date: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Subtotal *</label><input type="number" step="0.01" value={d.subtotal} onChange={(e) => updateDoc(d.id, { subtotal: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Tax</label><input type="number" step="0.01" value={d.tax_amount} onChange={(e) => updateDoc(d.id, { tax_amount: e.target.value })} className={inputCls} /></div>
                      <div className="sm:col-span-2"><label className="mb-1 block text-[11px] text-slate-400">Description</label><input value={d.description} onChange={(e) => updateDoc(d.id, { description: e.target.value })} className={inputCls} /></div>
                    </>
                  ) : (
                    <>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Description *</label><input value={d.description} onChange={(e) => updateDoc(d.id, { description: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Supplier</label><input value={d.counterparty_name} onChange={(e) => updateDoc(d.id, { counterparty_name: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Bill Date</label><input type="date" value={d.issue_date} onChange={(e) => updateDoc(d.id, { issue_date: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Due Date</label><input type="date" value={d.due_date} onChange={(e) => updateDoc(d.id, { due_date: e.target.value })} className={inputCls} /></div>
                      <div><label className="mb-1 block text-[11px] text-slate-400">Total Amount *</label><input type="number" step="0.01" value={d.subtotal} onChange={(e) => updateDoc(d.id, { subtotal: e.target.value })} className={inputCls} /></div>
                      <div>
                        <label className="mb-1 block text-[11px] text-slate-400">Category</label>
                        <select value={d.category_id} onChange={(e) => updateDoc(d.id, { category_id: e.target.value })} className={inputCls}>
                          {cats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                        </select>
                      </div>
                    </>
                  )}
                </div>

                <label className="mt-3 flex items-center gap-2 text-xs text-slate-300">
                  <input type="checkbox" checked={d.paid_now} onChange={(e) => updateDoc(d.id, { paid_now: e.target.checked })} className="accent-emerald-500" />
                  {d.kind === "invoice" ? "Already received full payment (adds to cash)" : "Already paid in full (deducts from cash)"}
                </label>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
