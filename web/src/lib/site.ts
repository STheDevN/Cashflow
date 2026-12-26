// Single configuration file for public site & app API links.
export const SITE = {
  brand: "CashFlow IQ",
  version: "v2.0",
  tagline: "See your cash. Predict the crunch. Act before it hits.",
  description:
    "AI-assisted financial command centre for small businesses. Deterministic 30/60/90-day scenario forecasting, bulk PDF/image AI ingestion, Financial Health scoring, and a grounded Copilot — with zero bank login required.",
  appUrl: process.env.NEXT_PUBLIC_APP_URL?.trim() || "/login",
  apiUrl: (
    process.env.NEXT_PUBLIC_API_URL?.trim() ||
    (process.env.NODE_ENV === "production"
      ? "https://cashflow-f2m7.onrender.com"
      : "http://localhost:8000")
  ).replace(/\/+$/, ""),
  supportEmail:
    process.env.NEXT_PUBLIC_SUPPORT_EMAIL?.trim() || "support@cashflowiq.example",
  lastUpdated: "25 December 2026",
} as const;

export const CURRENCIES: Record<string, string> = {
  INR: "₹",
  USD: "$",
  EUR: "€",
  GBP: "£",
  AED: "AED ",
  SGD: "S$",
  CAD: "C$",
  AUD: "A$",
};

export const TIMEZONES = [
  "Asia/Kolkata",
  "UTC",
  "America/New_York",
  "America/Chicago",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Dubai",
  "Asia/Singapore",
  "Australia/Sydney",
];

export const BUSINESS_TYPES = [
  "Service Business / Agency",
  "Consultancy / Studio",
  "Freelancer / Independent",
  "Retail / Trading",
  "Distribution / Wholesale",
  "SaaS / Digital Product",
  "Other Small Business",
];

export const PAYMENT_METHODS = [
  "Bank Transfer",
  "UPI",
  "Card",
  "Cash",
  "Cheque",
  "Online Payment",
  "Other",
];

export function fmtMoney(val: string | number | null | undefined, currency = "INR"): string {
  const num = Number(val ?? 0);
  if (Number.isNaN(num)) return `${CURRENCIES[currency] ?? currency + " "}0.00`;
  const sym = CURRENCIES[currency] ?? `${currency} `;
  const sign = num < 0 ? "-" : "";
  const abs = Math.abs(num);
  const locale = currency === "INR" ? "en-IN" : "en-US";
  return `${sign}${sym}${abs.toLocaleString(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
}
