"use client";

import React from "react";
import Link from "next/link";

export function PageHeader({
  title,
  subtitle,
  right,
}: {
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-white sm:text-[28px]">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1 text-sm text-slate-400">{subtitle}</p>
        )}
      </div>
      {right && <div className="flex flex-wrap items-center gap-2">{right}</div>}
    </div>
  );
}

export function KpiCard({
  label,
  value,
  sub,
  tone = "blue",
  href,
  ctaLabel,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "blue" | "green" | "amber" | "red" | "slate";
  href?: string;
  ctaLabel?: string;
}) {
  const accent =
    tone === "green"
      ? "from-emerald-400/60"
      : tone === "amber"
        ? "from-amber-400/60"
        : tone === "red"
          ? "from-rose-400/60"
          : tone === "slate"
            ? "from-slate-400/40"
            : "from-sky-400/60";
  return (
    <div className="glass-card glass-card-hover relative flex flex-col justify-between overflow-hidden rounded-2xl p-5">
      <div className={`pointer-events-none absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r ${accent} to-transparent`} />
      <div>
        <div className="font-mono text-[10px] font-semibold uppercase tracking-widest text-slate-400">
          {label}
        </div>
        <div className="tabular mt-2 text-2xl font-extrabold tracking-tight text-white">
          {value}
        </div>
        {sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}
      </div>
      {href && (
        <Link
          href={href}
          className="mt-3 inline-flex items-center text-[11px] font-semibold text-sky-400 transition hover:text-sky-300"
        >
          {ctaLabel || "Open records →"}
        </Link>
      )}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const low = (status || "").toLowerCase();
  const cls =
    low.includes("overdue") || low === "critical"
      ? "border-rose-500/30 bg-rose-500/15 text-rose-300"
      : low === "paid" || low === "healthy" || low === "positive"
        ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-300"
        : low.includes("partial") || low === "warning" || low === "watch" || low.includes("upcoming")
          ? "border-amber-500/30 bg-amber-500/15 text-amber-300"
          : low === "cancelled" || low === "draft"
            ? "border-slate-600/40 bg-slate-700/30 text-slate-400"
            : "border-sky-500/30 bg-sky-500/15 text-sky-300";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${cls}`}>
      {status}
    </span>
  );
}

export function Notice({
  tone = "info",
  children,
}: {
  tone?: "success" | "error" | "info" | "warning";
  children: React.ReactNode;
}) {
  const cls =
    tone === "success"
      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
      : tone === "error"
        ? "border-rose-500/35 bg-rose-500/10 text-rose-200"
        : tone === "warning"
          ? "border-amber-500/30 bg-amber-500/10 text-amber-200"
          : "border-sky-500/30 bg-sky-500/10 text-sky-200";
  return (
    <div className={`mb-4 rounded-xl border px-4 py-3 text-sm ${cls}`}>
      {children}
    </div>
  );
}

export const inputCls =
  "w-full rounded-xl border border-white/10 bg-[#070c17] px-3.5 py-2.5 text-sm text-white outline-none transition focus:border-sky-400/60";
export const btnPrimary =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-sky-500 px-4 py-2.5 text-sm font-semibold text-white shadow-[0_6px_22px_rgba(37,99,235,0.35)] transition hover:brightness-110 disabled:opacity-50";
export const btnSecondary =
  "inline-flex items-center justify-center gap-2 rounded-xl border border-white/12 bg-white/[0.04] px-4 py-2.5 text-sm font-semibold text-slate-200 transition hover:bg-white/[0.08] disabled:opacity-50";
export const btnDanger =
  "inline-flex items-center justify-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-sm font-semibold text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50";
