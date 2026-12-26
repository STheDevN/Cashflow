"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import { Bot, SlidersHorizontal, Sparkles } from "lucide-react";

const PROMPTS = [
  {
    q: "What happens if my biggest customer pays 15 days late?",
    a: "Read-only simulation: 30-day closing cash shifts from ₹4,92,800 to ₹4,12,800 (−₹80,000 impact). Your balance stays ₹12,800 above your ₹4,00,000 minimum threshold — zero records modified.",
    tag: "SCENARIO ENGINE",
  },
  {
    q: "Why is my Financial Health score 78/100?",
    a: "Starting at 100: −12 pts for 2 overdue invoices (₹90,000), −10 pts for top-customer concentration (58% of receivables). Cash buffer & payable timing are healthy.",
    tag: "SCORE BREAKDOWN",
  },
  {
    q: "Which customers are repeatedly paying late?",
    a: "1 customer has 2+ late-paid invoices: Mega Retail (2/2 paid late, avg 22d past due, ₹80,000 currently open). We never flag repeat late risk from a single invoice.",
    tag: "PAYMENT ANALYTICS",
  },
];

export function WhatIfPreview() {
  const [delay, setDelay] = useState(15);
  const [rate, setRate] = useState(95);
  const [promptIdx, setPromptIdx] = useState(0);

  const baseClosing = 492800;
  const threshold = 400000;
  const projected = Math.round(
    (baseClosing - delay * 3800) * (rate / 100),
  );
  const delta = projected - baseClosing;
  const breached = projected < threshold;

  return (
    <div className="grid gap-5 lg:grid-cols-12">
      {/* Interactive AI Copilot Preview */}
      <div className="glass-card glass-card-hover relative overflow-hidden rounded-2xl p-6 lg:col-span-7">
        <div className="pointer-events-none absolute -right-12 -top-12 h-48 w-48 rounded-full bg-blue-500/15 blur-3xl" />
        <div className="flex items-center justify-between">
          <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-blue-400/25 bg-blue-500/15 text-blue-300">
            <Bot className="h-5 w-5" />
          </div>
          <span className="rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2.5 py-1 font-mono text-[10px] font-semibold text-emerald-300">
            GROQ LLM + LOCAL FALLBACK
          </span>
        </div>

        <h3 className="mt-4 text-xl font-bold tracking-tight text-white">
          Grounded AI Financial Copilot
        </h3>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
          Ask plain-English questions. Backend Python services compute every
          rupee first — AI only explains verified results with clickable
          supporting links.
        </p>

        <div className="mt-5 flex flex-wrap gap-2">
          {PROMPTS.map((item, i) => (
            <button
              key={item.tag}
              onClick={() => setPromptIdx(i)}
              className={`rounded-lg border px-2.5 py-1.5 font-mono text-[10px] font-semibold transition ${
                promptIdx === i
                  ? "border-blue-400/50 bg-blue-500/20 text-blue-200"
                  : "border-white/10 bg-white/[0.03] text-slate-400 hover:border-white/20 hover:text-slate-200"
              }`}
            >
              {item.tag}
            </button>
          ))}
        </div>

        <motion.div
          key={promptIdx}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="mt-4 space-y-2.5"
        >
          <div className="ml-8 rounded-2xl rounded-br-sm border border-blue-400/25 bg-blue-500/15 px-4 py-2.5 text-sm text-sky-100">
            “{PROMPTS[promptIdx].q}”
          </div>
          <div className="mr-6 rounded-2xl rounded-bl-sm border border-white/10 bg-black/45 px-4 py-3 text-sm leading-relaxed text-slate-300">
            <div className="mb-1 flex items-center gap-1.5 font-mono text-[10px] font-semibold text-emerald-400">
              <Sparkles className="h-3 w-3" /> VERIFIED BACKEND ANSWER
            </div>
            {PROMPTS[promptIdx].a}
          </div>
        </motion.div>
      </div>

      {/* Interactive What-If Mini Simulator */}
      <div className="glass-card glass-card-hover relative overflow-hidden rounded-2xl p-6 lg:col-span-5">
        <div className="pointer-events-none absolute -bottom-10 -left-10 h-44 w-44 rounded-full bg-emerald-500/15 blur-3xl" />
        <div className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-400/25 bg-emerald-500/15 text-emerald-300">
          <SlidersHorizontal className="h-5 w-5" />
        </div>
        <h3 className="mt-4 text-xl font-bold tracking-tight text-white">
          Try the What-If Engine
        </h3>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-400">
          Illustrative read-only simulator — stress-test delayed collections
          without touching a single record.
        </p>

        <div className="mt-5 space-y-4">
          <div>
            <div className="mb-1.5 flex justify-between font-mono text-xs">
              <span className="text-slate-400">Collection delay</span>
              <span className="font-semibold text-sky-300">+{delay} days</span>
            </div>
            <input
              type="range"
              min={0}
              max={45}
              step={5}
              value={delay}
              onChange={(e) => setDelay(Number(e.target.value))}
              className="w-full accent-sky-500"
            />
          </div>

          <div>
            <div className="mb-1.5 flex justify-between font-mono text-xs">
              <span className="text-slate-400">Collection rate</span>
              <span className="font-semibold text-emerald-300">{rate}%</span>
            </div>
            <input
              type="range"
              min={65}
              max={100}
              step={5}
              value={rate}
              onChange={(e) => setRate(Number(e.target.value))}
              className="w-full accent-emerald-500"
            />
          </div>
        </div>

        <div
          className={`mt-5 rounded-xl border p-4 transition ${
            breached
              ? "border-rose-500/35 bg-rose-500/10"
              : "border-emerald-500/30 bg-emerald-500/10"
          }`}
        >
          <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
            Simulated 30d Closing Cash
          </div>
          <div className="tabular mt-1 text-2xl font-black tracking-tight text-white">
            ₹{projected.toLocaleString("en-IN")}
          </div>
          <div
            className={`mt-1 font-mono text-[11px] font-semibold ${
              breached ? "text-rose-300" : "text-emerald-300"
            }`}
          >
            {delta >= 0 ? "+" : "−"}₹{Math.abs(delta).toLocaleString("en-IN")}{" "}
            vs baseline ·{" "}
            {breached ? "Below ₹4,00,000 threshold" : "Above safe buffer"}
          </div>
        </div>
      </div>
    </div>
  );
}
