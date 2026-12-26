// Single configuration file for public site links & metadata.
// Set NEXT_PUBLIC_APP_URL in Vercel / Cloudflare Pages to your live Streamlit Cloud URL.
export const SITE = {
  brand: "CashFlow IQ",
  version: "v2.0",
  tagline: "See your cash. Predict the crunch. Act before it hits.",
  description:
    "AI-assisted financial command centre for small businesses. Deterministic 30/60/90-day scenario forecasting, bulk PDF/image AI ingestion, Financial Health scoring, and a grounded Copilot — with zero bank login required.",
  appUrl:
    process.env.NEXT_PUBLIC_APP_URL?.trim() || "http://localhost:8501",
  supportEmail:
    process.env.NEXT_PUBLIC_SUPPORT_EMAIL?.trim() ||
    "support@cashflowiq.example",
  lastUpdated: "25 December 2026",
} as const;
