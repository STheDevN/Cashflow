"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, ShieldCheck } from "lucide-react";

type ScenarioKey = "optimistic" | "base" | "conservative";

const SCENARIOS: Record<
  ScenarioKey,
  {
    label: string;
    closing: string;
    delta: string;
    deltaTone: string;
    stroke: string;
    path: string;
    area: string;
    dotY: number;
    endY: number;
    alertText: string;
    alertTone: "ok" | "warn" | "risk";
  }
> = {
  optimistic: {
    label: "Optimistic",
    closing: "₹5,64,500",
    delta: "+16.3% on-time",
    deltaTone: "text-emerald-400",
    stroke: "#34d399",
    path: "M 0 64 C 65 56, 130 42, 195 36 C 260 28, 315 20, 380 14",
    area: "M 0 64 C 65 56, 130 42, 195 36 C 260 28, 315 20, 380 14 L 380 120 L 0 120 Z",
    dotY: 36,
    endY: 14,
    alertText: "All invoices settle on due date — stays well above threshold.",
    alertTone: "ok",
  },
  base: {
    label: "Base Case",
    closing: "₹4,92,800",
    delta: "History-adjusted",
    deltaTone: "text-sky-400",
    stroke: "#38bdf8",
    path: "M 0 64 C 65 60, 130 50, 195 48 C 260 44, 315 36, 380 30",
    area: "M 0 64 C 65 60, 130 50, 195 48 C 260 44, 315 36, 380 30 L 380 120 L 0 120 Z",
    dotY: 48,
    endY: 30,
    alertText: "2 customers shifted by observed average payment lag (2+ paid invs).",
    alertTone: "warn",
  },
  conservative: {
    label: "Conservative",
    closing: "₹3,78,400",
    delta: "+15d lag · 85%",
    deltaTone: "text-rose-400",
    stroke: "#fb7185",
    path: "M 0 64 C 65 72, 130 82, 195 92 C 260 95, 315 80, 380 68",
    area: "M 0 64 C 65 72, 130 82, 195 92 C 260 95, 315 80, 380 68 L 380 120 L 0 120 Z",
    dotY: 92,
    endY: 68,
    alertText: "Threshold dip flagged on Day 15 unless INV-003 settles earlier.",
    alertTone: "risk",
  },
};

export function InteractiveHud() {
  const [active, setActive] = useState<ScenarioKey>("base");
  const sc = SCENARIOS[active];

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.15, ease: "easeOut" }}
      className="glass-card relative rounded-2xl p-5 shadow-[0_32px_80px_rgba(2,6,23,0.75)]"
    >
      {/* Top glow rim */}
      <div className="pointer-events-none absolute inset-x-8 top-0 h-px bg-gradient-to-r from-transparent via-sky-400/60 to-transparent" />

      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-mono text-[10px] font-semibold uppercase tracking-widest text-slate-400">
          <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_10px_#34d399]" />
          Live Preview · Illustrative
        </div>
        <div className="flex items-center gap-1 rounded-lg border border-white/10 bg-black/40 p-0.5">
          {(["optimistic", "base", "conservative"] as ScenarioKey[]).map(
            (key) => (
              <button
                key={key}
                onClick={() => setActive(key)}
                className={`rounded-md px-2.5 py-1 font-mono text-[10px] font-semibold transition ${
                  active === key
                    ? "bg-white/15 text-white shadow-sm"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {SCENARIOS[key].label}
              </button>
            ),
          )}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <div className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-3.5">
          <div className="text-[11px] text-slate-400">Current Cash</div>
          <div className="tabular mt-0.5 text-xl font-extrabold tracking-tight text-white">
            ₹4,85,200
          </div>
          <div className="mt-0.5 flex items-center gap-1 font-mono text-[10px] text-emerald-400">
            <ShieldCheck className="h-3 w-3" /> Canonical ledger
          </div>
        </div>
        <div className="rounded-xl border border-white/[0.08] bg-white/[0.03] p-3.5">
          <div className="text-[11px] text-slate-400">
            30d Closing ({sc.label})
          </div>
          <motion.div
            key={active}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            className="tabular mt-0.5 text-xl font-extrabold tracking-tight text-white"
          >
            {sc.closing}
          </motion.div>
          <div className={`mt-0.5 font-mono text-[10px] ${sc.deltaTone}`}>
            {sc.delta}
          </div>
        </div>
      </div>

      <div className="mt-3 rounded-xl border border-white/[0.07] bg-[#03060d]/70 p-3.5">
        <div className="mb-2 flex items-center justify-between font-mono text-[10px] text-slate-500">
          <span>30-DAY CASH CURVE</span>
          <span className="text-slate-400">MIN THRESHOLD: ₹4,00,000</span>
        </div>
        <svg viewBox="0 0 380 120" className="h-28 w-full overflow-visible">
          <defs>
            <linearGradient id="hudFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={sc.stroke} stopOpacity="0.34" />
              <stop offset="100%" stopColor={sc.stroke} stopOpacity="0.0" />
            </linearGradient>
          </defs>
          <line
            x1="0"
            y1="82"
            x2="380"
            y2="82"
            stroke="#64748b"
            strokeWidth="1"
            strokeDasharray="4 4"
            opacity="0.55"
          />
          <motion.path
            d={sc.area}
            animate={{ d: sc.area }}
            transition={{ duration: 0.45, ease: "easeInOut" }}
            fill="url(#hudFill)"
          />
          <motion.path
            d={sc.path}
            animate={{ d: sc.path, stroke: sc.stroke }}
            transition={{ duration: 0.45, ease: "easeInOut" }}
            fill="none"
            strokeWidth="2.8"
            strokeLinecap="round"
          />
          <motion.circle
            cx="195"
            animate={{ cy: sc.dotY, fill: sc.stroke }}
            transition={{ duration: 0.45, ease: "easeInOut" }}
            r="4.5"
            stroke="#050811"
            strokeWidth="2"
          />
          <motion.circle
            cx="380"
            animate={{ cy: sc.endY, fill: sc.stroke }}
            transition={{ duration: 0.45, ease: "easeInOut" }}
            r="5"
            stroke="#050811"
            strokeWidth="2"
          />
        </svg>
      </div>

      <div
        className={`mt-3 flex items-center gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs ${
          sc.alertTone === "ok"
            ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-200"
            : sc.alertTone === "warn"
              ? "border-sky-500/25 bg-sky-500/10 text-sky-200"
              : "border-rose-500/30 bg-rose-500/10 text-rose-200"
        }`}
      >
        {sc.alertTone === "ok" ? (
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
        ) : (
          <AlertTriangle
            className={`h-4 w-4 shrink-0 ${
              sc.alertTone === "warn" ? "text-sky-400" : "text-rose-400"
            }`}
          />
        )}
        <span>{sc.alertText}</span>
      </div>
    </motion.div>
  );
}
