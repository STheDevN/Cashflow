"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getActiveBusinessId, setActiveBusinessId } from "@/lib/api";

export interface UserInfo {
  id: string;
  name: string;
  email: string;
}

export interface WorkspaceInfo {
  id: string;
  name: string;
  business_type: string;
  base_currency: string;
  timezone: string;
  opening_cash_balance: string;
  opening_cash_date: string | null;
  minimum_cash_threshold: string;
  alert_window_days: number;
  ai_consent_external: boolean;
  as_of: string | null;
}

interface AuthContextValue {
  user: UserInfo | null;
  workspaces: WorkspaceInfo[];
  workspace: WorkspaceInfo | null;
  loading: boolean;
  refresh: () => Promise<{ user: UserInfo | null; workspaces: WorkspaceInfo[] }>;
  switchWorkspace: (id: string) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceInfo[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const data = await apiFetch<{ user: UserInfo; workspaces: WorkspaceInfo[] }>("/api/auth/me");
      setUser(data.user);
      setWorkspaces(data.workspaces);
      const saved = getActiveBusinessId();
      const valid = data.workspaces.find((w) => w.id === saved) || data.workspaces[0] || null;
      setActiveId(valid?.id ?? null);
      setActiveBusinessId(valid?.id ?? null);
      return { user: data.user, workspaces: data.workspaces };
    } catch {
      setUser(null);
      setWorkspaces([]);
      setActiveId(null);
      return { user: null, workspaces: [] };
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const switchWorkspace = useCallback((id: string) => {
    setActiveId(id);
    setActiveBusinessId(id);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore network error on logout
    }
    setUser(null);
    setWorkspaces([]);
    setActiveId(null);
    setActiveBusinessId(null);
  }, []);

  const workspace = workspaces.find((w) => w.id === activeId) || workspaces[0] || null;

  return (
    <AuthContext.Provider value={{ user, workspaces, workspace, loading, refresh, switchWorkspace, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
