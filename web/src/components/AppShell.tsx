"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bot,
  Building2,
  FileSpreadsheet,
  LayoutDashboard,
  LogOut,
  Menu,
  Receipt,
  Settings,
  TrendingUp,
  UploadCloud,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { useAuth } from "./AuthProvider";
import { SITE } from "@/lib/site";

const NAV_GROUPS = [
  {
    label: "Command Centre",
    items: [
      { href: "/app", label: "Overview", icon: LayoutDashboard },
      { href: "/app/financial-health", label: "Financial Health", icon: Activity },
      { href: "/app/cash-flow", label: "Cash Flow & Forecast", icon: TrendingUp },
    ],
  },
  {
    label: "Operations",
    items: [
      { href: "/app/upload", label: "Upload Documents", icon: UploadCloud },
      { href: "/app/invoices", label: "Invoices & Receivables", icon: Receipt },
      { href: "/app/payables", label: "Payables & Expenses", icon: Wallet },
      { href: "/app/customers", label: "Customers", icon: Users },
      { href: "/app/suppliers", label: "Suppliers", icon: Building2 },
    ],
  },
  {
    label: "Insights",
    items: [
      { href: "/app/reports", label: "Reports & Exports", icon: FileSpreadsheet },
      { href: "/app/copilot", label: "AI Copilot", icon: Bot },
    ],
  },
  {
    label: "Workspace",
    items: [{ href: "/app/settings", label: "Settings", icon: Settings }],
  },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, workspace, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (loading) return;
    if (!user) router.replace("/login");
    else if (!workspace) router.replace("/onboarding");
  }, [loading, user, workspace, router]);

  if (loading || !user || !workspace) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#050811]">
        <div className="flex items-center gap-3 font-mono text-xs text-slate-400">
          <BarChart3 className="h-5 w-5 animate-pulse text-sky-400" />
          Loading workspace…
        </div>
      </div>
    );
  }

  const handleLogout = async () => {
    await logout();
    router.replace("/login");
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#080d1a] border-r border-white/[0.07]">
      <div className="p-4">
        <Link href="/app" className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 via-sky-500 to-emerald-500 shadow-[0_0_20px_rgba(37,99,235,0.35)]">
            <TrendingUp className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="text-sm font-extrabold tracking-tight text-white">
              {SITE.brand}
            </div>
            <div className="font-mono text-[9px] uppercase tracking-widest text-slate-500">
              Command Centre
            </div>
          </div>
        </Link>

        <div className="mt-4 rounded-xl border border-white/[0.08] bg-white/[0.03] px-3 py-2.5">
          <div className="truncate text-xs font-bold text-slate-100">
            {workspace.name}
          </div>
          <div className="mt-0.5 flex items-center justify-between text-[11px] text-slate-400">
            <span className="truncate">{user.name}</span>
            <span className="font-mono text-[10px] text-emerald-400">
              {workspace.base_currency}
            </span>
          </div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 pb-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.label} className="mb-4">
            <div className="mb-1.5 px-2.5 font-mono text-[10px] font-semibold uppercase tracking-widest text-slate-500">
              {group.label}
            </div>
            <div className="space-y-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/app"
                    ? pathname === "/app"
                    : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={`flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition ${
                      active
                        ? "bg-blue-600/20 text-white border border-blue-400/25 shadow-sm"
                        : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100 border border-transparent"
                    }`}
                  >
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        active ? "text-sky-400" : "text-slate-500"
                      }`}
                    />
                    <span className="truncate">{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="border-t border-white/[0.07] p-3">
        <button
          onClick={handleLogout}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-xs font-semibold text-slate-300 transition hover:border-rose-400/35 hover:bg-rose-500/15 hover:text-rose-200"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#050811] text-slate-100">
      {/* Desktop sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64">{sidebarContent}</div>
          <button
            className="flex-1 bg-black/60 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
            aria-label="Close menu"
          />
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile topbar */}
        <header className="sticky top-0 z-40 flex h-14 items-center justify-between border-b border-white/[0.07] bg-[#050811]/90 px-4 backdrop-blur-xl lg:hidden">
          <button
            onClick={() => setMobileOpen((v) => !v)}
            className="rounded-lg border border-white/10 p-1.5 text-slate-300"
            aria-label="Open menu"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <span className="text-sm font-bold text-white">{workspace.name}</span>
          <span className="font-mono text-[10px] text-emerald-400">
            {workspace.base_currency}
          </span>
        </header>

        <main className="mx-auto w-full max-w-[1380px] flex-1 px-5 py-6 sm:px-7">
          {children}
        </main>
      </div>
    </div>
  );
}
