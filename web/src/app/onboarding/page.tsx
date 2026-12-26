"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { btnPrimary, btnSecondary, inputCls, Notice } from "@/components/ui";
import { BUSINESS_TYPES, CURRENCIES, TIMEZONES } from "@/lib/site";

export default function OnboardingPage() {
  const { user, workspace, loading, refresh, logout } = useAuth();
  const router = useRouter();

  const [bizName, setBizName] = useState("");
  const [bizType, setBizType] = useState(BUSINESS_TYPES[0]);
  const [currency, setCurrency] = useState("INR");
  const [timezone, setTimezone] = useState("Asia/Kolkata");
  const [openingCash, setOpeningCash] = useState("0");
  const [openingDate, setOpeningDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() - 30);
    return d.toISOString().slice(0, 10);
  });
  const [threshold, setThreshold] = useState("0");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
    if (!loading && user && workspace) router.replace("/app");
  }, [loading, user, workspace, router]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await apiFetch("/api/auth/workspaces", {
        method: "POST",
        body: JSON.stringify({
          name: bizName,
          business_type: bizType,
          base_currency: currency,
          timezone,
          opening_cash_balance: openingCash || "0",
          opening_cash_date: openingDate,
          minimum_cash_threshold: threshold || "0",
          alert_window_days: 14,
        }),
      });
      await refresh();
      router.replace("/app/upload?onboarding=1");
    } catch (err: any) {
      setError(err.message || "Could not create workspace.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen aurora-bg px-6 py-12">
      <div className="mx-auto max-w-2xl">
        <div className="mb-6">
          <span className="rounded-full border border-blue-400/30 bg-blue-500/10 px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-widest text-blue-300">
            Step 1 of 2 · Workspace Setup
          </span>
          <h1 className="mt-3 text-3xl font-black tracking-tight text-white">
            Create your business workspace
          </h1>
          <p className="mt-1.5 text-sm text-slate-400">
            Welcome{user ? `, ${user.name}` : ""}. Your workspace starts clean
            and empty — next you can upload invoices and bills or enter them
            manually.
          </p>
        </div>

        <div className="glass-card rounded-3xl p-7 sm:p-8">
          {error && <Notice tone="error">{error}</Notice>}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                Business name *
              </label>
              <input
                required
                value={bizName}
                onChange={(e) => setBizName(e.target.value)}
                className={inputCls}
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Business type
                </label>
                <select value={bizType} onChange={(e) => setBizType(e.target.value)} className={inputCls}>
                  {BUSINESS_TYPES.map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Base currency
                </label>
                <select value={currency} onChange={(e) => setCurrency(e.target.value)} className={inputCls}>
                  {Object.keys(CURRENCIES).map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Timezone
                </label>
                <select value={timezone} onChange={(e) => setTimezone(e.target.value)} className={inputCls}>
                  {TIMEZONES.map((tz) => (
                    <option key={tz}>{tz}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Opening cash effective date
                </label>
                <input
                  type="date"
                  value={openingDate}
                  onChange={(e) => setOpeningDate(e.target.value)}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Opening cash balance
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={openingCash}
                  onChange={(e) => setOpeningCash(e.target.value)}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Minimum cash alert threshold
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={threshold}
                  onChange={(e) => setThreshold(e.target.value)}
                  className={inputCls}
                />
              </div>
            </div>

            <div className="flex items-center justify-between pt-3">
              <button
                type="button"
                onClick={async () => {
                  await logout();
                  router.replace("/login");
                }}
                className={btnSecondary}
              >
                ← Sign out
              </button>
              <button type="submit" disabled={busy} className={btnPrimary}>
                {busy ? "Creating…" : "Continue to Upload Documents →"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
