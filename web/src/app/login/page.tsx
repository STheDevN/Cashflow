"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, CheckCircle2, Lock, ShieldCheck, TrendingUp } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { btnPrimary, inputCls, Notice } from "@/components/ui";
import { SITE } from "@/lib/site";

export default function LoginPage() {
  const { user, workspace, loading, refresh } = useAuth();
  const router = useRouter();
  const [tab, setTab] = useState<"login" | "register" | "reset">("login");

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [remember, setRemember] = useState(true);

  const [resetEmail, setResetEmail] = useState("");
  const [resetCode, setResetCode] = useState("");
  const [resetNewPw, setResetNewPw] = useState("");
  const [resetConfirmPw, setResetConfirmPw] = useState("");
  const [devCode, setDevCode] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && user) {
      router.replace(workspace ? "/app" : "/onboarding");
    }
  }, [loading, user, workspace, router]);

  const clearFeedback = () => {
    setError(null);
    setMsg(null);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setBusy(true);
    try {
      await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password, remember }),
      });
      const res = await refresh();
      router.replace(res.workspaces.length > 0 ? "/app" : "/onboarding");
    } catch (err: any) {
      setError(err.message || "Sign in failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    if (password.trim() !== confirmPassword.trim()) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await apiFetch("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({ name, email, password, remember: true }),
      });
      await refresh();
      router.replace("/onboarding");
    } catch (err: any) {
      setError(err.message || "Could not create account.");
    } finally {
      setBusy(false);
    }
  };

  const handleRequestReset = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    setBusy(true);
    try {
      const res = await apiFetch("/api/auth/password-reset/request", {
        method: "POST",
        body: JSON.stringify({ email: resetEmail }),
      });
      if (res.dev_code) {
        setDevCode(res.dev_code);
        setMsg(`Local dev reset code: ${res.dev_code} (expires in 30 minutes).`);
      } else {
        setDevCode(null);
        setMsg("If an account exists for that email, a reset code has been sent.");
      }
    } catch (err: any) {
      setError(err.message || "Could not send reset code.");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmReset = async (e: React.FormEvent) => {
    e.preventDefault();
    clearFeedback();
    if (resetNewPw.trim() !== resetConfirmPw.trim()) {
      setError("New passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await apiFetch("/api/auth/password-reset/confirm", {
        method: "POST",
        body: JSON.stringify({
          email: resetEmail,
          reset_code: resetCode,
          new_password: resetNewPw,
        }),
      });
      setDevCode(null);
      setMsg("Password reset successfully. You can now sign in.");
      setTab("login");
      setEmail(resetEmail);
      setPassword("");
    } catch (err: any) {
      setError(err.message || "Could not reset password.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen aurora-bg px-6 py-8">
      <div className="mx-auto max-w-6xl">
        <div className="mb-8 flex items-center justify-between">
          <Link href="/" className="inline-flex items-center gap-2 text-sm text-slate-400 transition hover:text-white">
            <ArrowLeft className="h-4 w-4" /> Back to {SITE.brand}
          </Link>
          <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-emerald-400">
            <Lock className="h-3.5 w-3.5" /> HttpOnly Cookie Sessions
          </span>
        </div>

        <div className="grid items-center gap-10 lg:grid-cols-12">
          {/* Executive Hero */}
          <div className="glass-card relative overflow-hidden rounded-3xl p-8 sm:p-10 lg:col-span-7">
            <div className="pointer-events-none absolute inset-0 bg-grid opacity-40" />
            <div className="relative z-10">
              <div className="inline-flex items-center gap-2.5">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 via-sky-500 to-emerald-500 shadow-[0_0_24px_rgba(37,99,235,0.4)]">
                  <TrendingUp className="h-5 w-5 text-white" />
                </div>
                <span className="text-xl font-extrabold tracking-tight text-white">
                  {SITE.brand}
                </span>
              </div>

              <h1 className="mt-7 text-3xl font-black leading-tight tracking-tight text-white sm:text-4xl">
                Clarity on every payment in, owed, and ahead.
              </h1>
              <p className="mt-3 text-sm leading-relaxed text-slate-400 sm:text-base">
                Sign in to your isolated financial command centre — zero bank
                credentials, exact Decimal calculations, and true cookie-based
                session security.
              </p>

              <div className="mt-8 grid gap-3 sm:grid-cols-2">
                {[
                  "Live Cash & Canonical Ledger",
                  "30/60/90d Scenario Forecasts",
                  "Bulk PDF & Image AI Hub",
                  "Grounded AI Financial Copilot",
                ].map((f) => (
                  <div key={f} className="flex items-center gap-2 rounded-xl border border-white/[0.07] bg-white/[0.03] px-3.5 py-2.5 text-xs font-medium text-slate-200">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                    {f}
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Auth Card — intentionally NO input placeholders */}
          <div className="glass-card rounded-3xl p-7 sm:p-8 lg:col-span-5">
            <h2 className="text-2xl font-extrabold tracking-tight text-white">
              {tab === "login"
                ? "Sign In"
                : tab === "register"
                  ? "Create Account"
                  : "Reset Password"}
            </h2>

            <div className="mt-5 grid grid-cols-3 gap-1 rounded-xl border border-white/10 bg-black/40 p-1">
              {(
                [
                  ["login", "Sign In"],
                  ["register", "Create"],
                  ["reset", "Forgot"],
                ] as const
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => {
                    setTab(k);
                    clearFeedback();
                  }}
                  className={`rounded-lg py-2 text-xs font-semibold transition ${
                    tab === k
                      ? "bg-white/15 text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="mt-5">
              {error && <Notice tone="error">{error}</Notice>}
              {msg && <Notice tone="success">{msg}</Notice>}

              {tab === "login" && (
                <form onSubmit={handleLogin} className="space-y-4">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                      Email address
                    </label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                      Password
                    </label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                  <label className="flex items-center gap-2 text-xs text-slate-400">
                    <input
                      type="checkbox"
                      checked={remember}
                      onChange={(e) => setRemember(e.target.checked)}
                      className="rounded border-white/20 accent-sky-500"
                    />
                    Keep me signed in (7 days)
                  </label>
                  <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
                    {busy ? "Signing in…" : "Sign In →"}
                  </button>
                </form>
              )}

              {tab === "register" && (
                <form onSubmit={handleRegister} className="space-y-4">
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                      Your full name
                    </label>
                    <input
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                      Work email
                    </label>
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                      Password (min 8 characters)
                    </label>
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                      Confirm password
                    </label>
                    <input
                      type="password"
                      required
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      className={inputCls}
                    />
                  </div>
                  <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
                    {busy ? "Creating account…" : "Create Account →"}
                  </button>
                </form>
              )}

              {tab === "reset" && (
                <div className="space-y-5">
                  <form onSubmit={handleRequestReset} className="space-y-3">
                    <div>
                      <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                        Registered email
                      </label>
                      <input
                        type="email"
                        required
                        value={resetEmail}
                        onChange={(e) => setResetEmail(e.target.value)}
                        className={inputCls}
                      />
                    </div>
                    <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
                      Send Reset Code
                    </button>
                  </form>

                  {devCode && (
                    <div className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-3 py-2 font-mono text-xs text-sky-200">
                      Active dev code: {devCode}
                    </div>
                  )}

                  <form onSubmit={handleConfirmReset} className="space-y-3 border-t border-white/10 pt-4">
                    <div>
                      <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                        6-digit reset code
                      </label>
                      <input
                        required
                        value={resetCode}
                        onChange={(e) => setResetCode(e.target.value)}
                        className={inputCls}
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                        New password (min 8 characters)
                      </label>
                      <input
                        type="password"
                        required
                        value={resetNewPw}
                        onChange={(e) => setResetNewPw(e.target.value)}
                        className={inputCls}
                      />
                    </div>
                    <div>
                      <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                        Confirm new password
                      </label>
                      <input
                        type="password"
                        required
                        value={resetConfirmPw}
                        onChange={(e) => setResetConfirmPw(e.target.value)}
                        className={inputCls}
                      />
                    </div>
                    <button type="submit" disabled={busy} className={`${btnPrimary} w-full`}>
                      Reset Password →
                    </button>
                  </form>
                </div>
              )}
            </div>

            <div className="mt-6 flex items-center gap-2 border-t border-white/[0.07] pt-4 text-[11px] text-slate-500">
              <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
              Isolated workspace records · Sessions protected by signed HttpOnly cookies.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
