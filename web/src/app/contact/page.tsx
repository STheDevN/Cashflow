"use client";

import { useState } from "react";
import { CheckCircle2, Mail, MessageSquare, Send } from "lucide-react";
import { SITE } from "@/lib/site";

const FAQS = [
  {
    q: "Do I need to connect my bank account?",
    a: "No. CashFlow IQ works with manual entry, CSV imports, and PDF/image invoice & bill uploads — zero bank credentials needed.",
  },
  {
    q: "Is my data visible to other users?",
    a: "No. Every workspace is strictly isolated server-side by workspace ID. Other accounts can never access your records or attachments.",
  },
  {
    q: "Does AI read my files without asking?",
    a: "No. External AI extraction and Copilot are opt-in per workspace under Settings → Privacy & Data. You can disable it anytime.",
  },
  {
    q: "Can I export or delete everything later?",
    a: "Yes. Export a full Backup v2.0 JSON file or permanently delete your entire workspace inside Settings.",
  },
];

export default function ContactPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [topic, setTopic] = useState("Pilot Feedback");
  const [message, setMessage] = useState("");
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const subject = encodeURIComponent(
      `[${SITE.brand} · ${topic}] Message from ${name}`,
    );
    const body = encodeURIComponent(
      `From: ${name} <${email}>\nTopic: ${topic}\n\n${message}`,
    );
    if (!SITE.supportEmail.endsWith(".example")) {
      window.location.href = `mailto:${SITE.supportEmail}?subject=${subject}&body=${body}`;
    }
    setSubmitted(true);
  };

  return (
    <div className="mx-auto max-w-6xl px-6 py-16">
      <div className="max-w-2xl">
        <div className="font-mono text-[11px] font-semibold uppercase tracking-widest text-blue-400">
          Support &amp; Pilot Feedback
        </div>
        <h1 className="mt-2 text-4xl font-black tracking-tight text-white">
          Talk to the {SITE.brand} team
        </h1>
        <p className="mt-3 text-base text-slate-400">
          Found a bug, want a feature, or sharing observations from testing the
          pilot? Reach out here.
        </p>
      </div>

      <div className="mt-10 grid gap-8 lg:grid-cols-12">
        <div className="glass-card rounded-2xl p-7 lg:col-span-7">
          {submitted ? (
            <div className="py-10 text-center">
              <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-400" />
              <h2 className="mt-4 text-xl font-bold text-white">
                Thanks for reaching out!
              </h2>
              <p className="mx-auto mt-2 max-w-md text-sm text-slate-400">
                {SITE.supportEmail.endsWith(".example")
                  ? "This pilot site uses a placeholder contact email — please share your feedback directly with the person who sent you the pilot link."
                  : `Your email client should open a draft addressed to ${SITE.supportEmail}.`}
              </p>
              <button
                onClick={() => {
                  setSubmitted(false);
                  setMessage("");
                }}
                className="mt-6 rounded-xl border border-white/15 bg-white/[0.06] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-white/[0.12]"
              >
                Send another note
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                    Your name *
                  </label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-xl border border-white/10 bg-black/40 px-4 py-2.5 text-sm text-white outline-none transition focus:border-blue-400/60"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                    Your email *
                  </label>
                  <input
                    required
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full rounded-xl border border-white/10 bg-black/40 px-4 py-2.5 text-sm text-white outline-none transition focus:border-blue-400/60"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Topic
                </label>
                <select
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-[#0b1120] px-4 py-2.5 text-sm text-white outline-none transition focus:border-blue-400/60"
                >
                  <option>Pilot Feedback</option>
                  <option>Bug Report</option>
                  <option>Feature Suggestion</option>
                  <option>Account / Access Help</option>
                  <option>Privacy Question</option>
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-semibold text-slate-300">
                  Message *
                </label>
                <textarea
                  required
                  rows={5}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-black/40 px-4 py-2.5 text-sm text-white outline-none transition focus:border-blue-400/60"
                />
              </div>

              <button
                type="submit"
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-sky-500 px-5 py-3 text-sm font-semibold text-white shadow-[0_8px_28px_rgba(37,99,235,0.38)] transition hover:brightness-110"
              >
                <Send className="h-4 w-4" />
                Send Message
              </button>
            </form>
          )}
        </div>

        <div className="space-y-5 lg:col-span-5">
          <div className="glass-card rounded-2xl p-6">
            <div className="flex items-center gap-2.5 text-sm font-bold text-white">
              <Mail className="h-4 w-4 text-blue-400" /> Direct Contact
            </div>
            <p className="mt-2 font-mono text-xs text-sky-300">
              {SITE.supportEmail}
            </p>
            <p className="mt-2 text-xs text-slate-400">
              Stage: Pilot / Early Access · Response target: 1–2 business days
            </p>
          </div>

          <div className="glass-card rounded-2xl p-6">
            <div className="flex items-center gap-2.5 text-sm font-bold text-white">
              <MessageSquare className="h-4 w-4 text-emerald-400" /> Quick FAQ
            </div>
            <div className="mt-4 space-y-4">
              {FAQS.map((f) => (
                <div key={f.q} className="border-t border-white/[0.06] pt-3 first:border-t-0 first:pt-0">
                  <div className="text-sm font-semibold text-slate-100">
                    {f.q}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    {f.a}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
