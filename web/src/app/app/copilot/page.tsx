"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bot, Send, Sparkles } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Notice, PageHeader, btnPrimary, inputCls } from "@/components/ui";

interface Msg {
  role: "user" | "assistant";
  content: string;
  mode?: string;
  period?: string;
  basis?: string;
  references?: { label: string; page: string }[];
}

const STARTERS = [
  "Which customers owe me the most money?",
  "How much money do I need to pay this week?",
  "Why is my financial health score low?",
  "What is causing my expenses to increase?",
  "Which invoices should I follow up on first?",
  "What happens if my biggest customer delays payment by 30 days?",
  "Why did my cash balance decrease this month?",
  "Which customers are repeatedly paying late?",
  "Can I afford another employee?",
  "What should I prioritize this week?",
];

function pageLink(p: string): string {
  const m: Record<string, string> = {
    invoices: "/app/invoices",
    payables: "/app/payables",
    customers: "/app/customers",
    cash_flow: "/app/cash-flow",
    financial_health: "/app/financial-health",
    reports: "/app/reports",
  };
  return m[p] || "/app";
}

export default function CopilotPage() {
  const [status, setStatus] = useState<any>(null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    apiFetch("/api/ai/status").then(setStatus).catch(() => {});
  }, []);

  const ask = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    setErr(null);
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: q }]);
    setBusy(true);
    try {
      const res = await apiFetch("/api/ai/ask", {
        method: "POST",
        body: JSON.stringify({ question: q }),
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.answer,
          mode: res.mode,
          period: res.reporting_period,
          basis: res.data_basis,
          references: res.references || [],
        },
      ]);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="AI Copilot"
        subtitle="Ask questions about your business in plain English. All numbers come strictly from backend services."
        right={
          status && (
            <span className="rounded-full border border-blue-400/30 bg-blue-500/10 px-3 py-1 font-mono text-[10px] font-semibold text-blue-300">
              {status.ai_consent_external ? `${status.active_provider} · ${status.active_model || "grounded"}` : "local_grounded (consent off)"}
            </span>
          )
        }
      />

      {err && <Notice tone="error">{err}</Notice>}

      <div className="mb-4 flex flex-wrap gap-2">
        {STARTERS.map((q) => (
          <button
            key={q}
            onClick={() => ask(q)}
            className="rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs text-slate-300 transition hover:border-sky-400/40 hover:bg-sky-500/10 hover:text-white"
          >
            {q}
          </button>
        ))}
      </div>

      <div className="glass-card flex min-h-[420px] flex-col rounded-2xl p-5">
        <div className="flex-1 space-y-4 overflow-y-auto pb-4">
          {messages.length === 0 && (
            <div className="py-16 text-center text-sm text-slate-500">
              <Bot className="mx-auto mb-3 h-10 w-10 text-sky-400/60" />
              Pick a question above or type anything about your cash, invoices, bills, or forecasts.
            </div>
          )}

          {messages.map((m, i) => (
            <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-3xl rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  m.role === "user"
                    ? "rounded-br-sm border border-blue-400/30 bg-blue-600/25 text-white"
                    : "rounded-bl-sm border border-white/10 bg-black/45 text-slate-200"
                }`}
              >
                {m.role === "assistant" && (
                  <div className="mb-1.5 flex items-center gap-1.5 font-mono text-[10px] font-semibold text-emerald-400">
                    <Sparkles className="h-3 w-3" /> {m.mode}
                  </div>
                )}
                <div className="whitespace-pre-wrap">{m.content}</div>
                {m.references && m.references.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {m.references.map((r, ri) => (
                      <Link key={ri} href={pageLink(r.page)} className="rounded-lg border border-sky-400/25 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-300 hover:bg-sky-500/20">
                        {r.label} →
                      </Link>
                    ))}
                  </div>
                )}
                {m.period && <div className="mt-2 font-mono text-[10px] text-slate-500">Period: {m.period}</div>}
              </div>
            </div>
          ))}
          {busy && <div className="font-mono text-xs text-slate-400">Analyzing workspace metrics…</div>}
        </div>

        <form onSubmit={(e) => { e.preventDefault(); ask(input); }} className="flex gap-2 border-t border-white/10 pt-3">
          <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask CashFlow IQ anything…" className={inputCls} />
          <button type="submit" disabled={busy || !input.trim()} className={btnPrimary}><Send className="h-4 w-4" /></button>
        </form>
      </div>
    </div>
  );
}
