"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Download, ShieldAlert, ShieldCheck } from "lucide-react";
import { apiDownload, apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { Notice, PageHeader, btnDanger, btnPrimary, btnSecondary, inputCls } from "@/components/ui";
import { BUSINESS_TYPES, TIMEZONES, fmtDate } from "@/lib/site";

export default function SettingsPage() {
  const { workspace, refresh, logout } = useAuth();
  const router = useRouter();

  const [bizName, setBizName] = useState(workspace?.name || "");
  const [bizType, setBizType] = useState(workspace?.business_type || BUSINESS_TYPES[0]);
  const [tz, setTz] = useState(workspace?.timezone || "Asia/Kolkata");
  const [threshold, setThreshold] = useState(workspace?.minimum_cash_threshold || "0");
  const [alertWin, setAlertWin] = useState(String(workspace?.alert_window_days || 14));
  const [consent, setConsent] = useState(Boolean(workspace?.ai_consent_external));

  const [catName, setCatName] = useState("");
  const [catType, setCatType] = useState("expense");
  const [expCats, setExpCats] = useState<any[]>([]);
  const [incCats, setIncCats] = useState<any[]>([]);

  const [readiness, setReadiness] = useState<any>(null);
  const [sessions, setSessions] = useState<any>(null);
  const [logs, setLogs] = useState<any>(null);
  const [restoreFile, setRestoreFile] = useState<File | null>(null);
  const [confirmDel, setConfirmDel] = useState("");

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [r, s, l, ec, ic] = await Promise.all([
        apiFetch("/api/settings/readiness"),
        apiFetch("/api/auth/sessions"),
        apiFetch("/api/settings/logs"),
        apiFetch("/api/payables/categories?category_type=expense"),
        apiFetch("/api/payables/categories?category_type=income"),
      ]);
      setReadiness(r);
      setSessions(s);
      setLogs(l);
      setExpCats(ec.items || []);
      setIncCats(ic.items || []);
    } catch (e: any) {
      setErr(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const saveWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await apiFetch("/api/auth/workspaces/current", {
        method: "PATCH",
        body: JSON.stringify({
          name: bizName,
          business_type: bizType,
          timezone: tz,
          minimum_cash_threshold: threshold,
          alert_window_days: Number(alertWin),
          ai_consent_external: consent,
        }),
      });
      await refresh();
      setMsg("Workspace settings saved.");
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" subtitle="Workspace profile, AI consent, active sessions, backups, safety checklist, and audit logs." />
      {err && <Notice tone="error">{err}</Notice>}
      {msg && <Notice tone="success">{msg}</Notice>}

      <form onSubmit={saveWorkspace} className="glass-card rounded-2xl p-6 space-y-4">
        <h2 className="text-base font-bold text-white">Workspace &amp; AI Privacy</h2>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div><label className="mb-1 block text-xs text-slate-400">Business Name</label><input value={bizName} onChange={(e) => setBizName(e.target.value)} className={inputCls} /></div>
          <div><label className="mb-1 block text-xs text-slate-400">Business Type</label><select value={bizType} onChange={(e) => setBizType(e.target.value)} className={inputCls}>{BUSINESS_TYPES.map((t) => <option key={t}>{t}</option>)}</select></div>
          <div><label className="mb-1 block text-xs text-slate-400">Timezone</label><select value={tz} onChange={(e) => setTz(e.target.value)} className={inputCls}>{TIMEZONES.map((t) => <option key={t}>{t}</option>)}</select></div>
          <div><label className="mb-1 block text-xs text-slate-400">Minimum Cash Threshold</label><input type="number" step="0.01" value={threshold} onChange={(e) => setThreshold(e.target.value)} className={inputCls} /></div>
          <div><label className="mb-1 block text-xs text-slate-400">Alert Window (days)</label><input type="number" min={1} max={90} value={alertWin} onChange={(e) => setAlertWin(e.target.value)} className={inputCls} /></div>
        </div>
        <label className="flex items-center gap-2 text-sm text-slate-300">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="accent-sky-500" />
          Allow summarized metrics &amp; uploaded documents to be processed by external AI (Groq / Gemini)
        </label>
        <button type="submit" className={btnPrimary}>Save Settings</button>
      </form>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="glass-card rounded-2xl p-6 space-y-4">
          <h2 className="text-base font-bold text-white">Active Sessions &amp; Safety Checklist</h2>
          {sessions && (
            <div className="flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-black/30 p-3.5 text-sm">
              <span className="text-slate-300">{sessions.count} active signed-in session(s)</span>
              <button
                onClick={async () => {
                  await apiFetch("/api/auth/sessions/revoke-all", { method: "POST" });
                  await logout();
                  router.replace("/login");
                }}
                className={`${btnDanger} py-1.5 text-xs`}
              >
                Sign Out All Devices
              </button>
            </div>
          )}
          {readiness && (
            <div className="space-y-2 text-xs">
              <div className="font-mono text-slate-400">
                DB: <span className="text-white">{readiness.db_backend}</span> · Storage: <span className="text-white">{readiness.storage_backend}</span> · AI: <span className="text-white">{readiness.ai_provider}</span>
              </div>
              {readiness.issues.length === 0 ? (
                <div className="flex items-center gap-2 text-emerald-300"><ShieldCheck className="h-4 w-4" /> All automated safety checks passed.</div>
              ) : (
                <div className="space-y-1.5 rounded-xl border border-amber-500/25 bg-amber-500/10 p-3 text-amber-200">
                  {readiness.issues.map((item: string, i: number) => (
                    <div key={i} className="flex items-start gap-2"><ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />{item}</div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="glass-card rounded-2xl p-6 space-y-4">
          <h2 className="text-base font-bold text-white">Backup v2.0 &amp; Pilot Feedback</h2>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => apiDownload("/api/settings/backup/export", "cashflow_iq_backup_v2.json")} className={`${btnSecondary} py-2 text-xs`}>
              <Download className="h-3.5 w-3.5" /> Download Backup v2.0 JSON
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2 border-t border-white/10 pt-3">
            <input type="file" accept=".json" onChange={(e) => setRestoreFile(e.target.files?.[0] || null)} className="text-xs text-slate-300" />
            <button
              disabled={!restoreFile}
              onClick={async () => {
                if (!restoreFile) return;
                const fd = new FormData();
                fd.append("file", restoreFile);
                try {
                  const res = await apiFetch("/api/settings/backup/restore", { method: "POST", body: fd });
                  setMsg(`Restored backup: ${JSON.stringify(res.restored)}`);
                  load();
                } catch (e: any) {
                  setErr(e.message);
                }
              }}
              className={`${btnPrimary} py-2 text-xs`}
            >
              Restore to Empty Workspace
            </button>
          </div>
          {logs?.telemetry && (
            <div className="rounded-xl border border-white/10 bg-black/30 p-3 text-xs text-slate-300">
              Insight events: {logs.telemetry.total_events} · Opened: {logs.telemetry.viewed_records} · Handled: {logs.telemetry.acted} · Useful: {logs.telemetry.useful_yes}/{logs.telemetry.useful_yes + logs.telemetry.useful_no}
            </div>
          )}
        </div>
      </div>

      <div className="glass-card rounded-2xl p-6 space-y-3">
        <h2 className="text-base font-bold text-white">Custom Categories</h2>
        <div className="flex flex-wrap gap-2">
          <input placeholder="New category name" value={catName} onChange={(e) => setCatName(e.target.value)} className={`${inputCls} max-w-xs`} />
          <select value={catType} onChange={(e) => setCatType(e.target.value)} className={`${inputCls} w-auto`}>
            <option value="expense">Expense</option>
            <option value="income">Income</option>
          </select>
          <button
            onClick={async () => {
              if (!catName.trim()) return;
              await apiFetch("/api/payables/categories", { method: "POST", body: JSON.stringify({ name: catName, category_type: catType }) });
              setCatName("");
              setMsg("Category added.");
              load();
            }}
            className={`${btnPrimary} py-2 text-xs`}
          >
            Add
          </button>
        </div>
        <div className="grid gap-3 text-xs text-slate-400 md:grid-cols-2">
          <div><strong className="text-slate-200">Expense:</strong> {expCats.map((c) => c.name).join(", ")}</div>
          <div><strong className="text-slate-200">Income:</strong> {incCats.map((c) => c.name).join(", ")}</div>
        </div>
      </div>

      {logs && (
        <div className="glass-card overflow-x-auto rounded-2xl p-6">
          <h2 className="mb-3 text-base font-bold text-white">Recent Audit Log</h2>
          <table className="w-full text-left text-xs">
            <thead className="border-b border-white/10 text-slate-500">
              <tr><th className="py-2">Date</th><th className="py-2">Action</th><th className="py-2">Entity</th></tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05]">
              {logs.audits.slice(0, 20).map((a: any) => (
                <tr key={a.id}>
                  <td className="py-2 text-slate-400">{fmtDate(a.created_at)}</td>
                  <td className="py-2 font-mono text-sky-300">{a.action}</td>
                  <td className="py-2 text-slate-300">{a.entity_type}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/[0.06] p-6 space-y-3">
        <h2 className="text-base font-bold text-rose-200">Danger Zone — Delete Workspace</h2>
        <p className="text-xs text-rose-200/80">Type <strong>{workspace?.name}</strong> to permanently delete this workspace and all its records.</p>
        <div className="flex flex-wrap gap-2">
          <input value={confirmDel} onChange={(e) => setConfirmDel(e.target.value)} className={`${inputCls} max-w-xs`} />
          <button
            disabled={confirmDel.trim() !== (workspace?.name || "").trim()}
            onClick={async () => {
              await apiFetch(`/api/auth/workspaces/current?confirm_name=${encodeURIComponent(confirmDel)}`, { method: "DELETE" });
              await refresh();
              router.replace("/onboarding");
            }}
            className={btnDanger}
          >
            Permanently Delete Workspace
          </button>
        </div>
      </div>
    </div>
  );
}
