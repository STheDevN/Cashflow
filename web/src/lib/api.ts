import { SITE } from "./site";

const WS_KEY = "cfiq_active_business_id";

export function getActiveBusinessId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(WS_KEY);
}

export function setActiveBusinessId(id: string | null): void {
  if (typeof window === "undefined") return;
  if (id) window.localStorage.setItem(WS_KEY, id);
  else window.localStorage.removeItem(WS_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail)) return data.detail.map((e: { msg?: string }) => e.msg || "Invalid input").join("; ");
    return res.statusText || "Request failed";
  } catch {
    return res.statusText || `HTTP ${res.status}`;
  }
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers || {});
  const bizId = getActiveBusinessId();
  if (bizId && !headers.has("X-Business-Id")) {
    headers.set("X-Business-Id", bizId);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${SITE.apiUrl}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  if (!res.ok) {
    throw new ApiError(res.status, await parseError(res));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function apiDownload(path: string, fallbackName: string): Promise<void> {
  const headers = new Headers();
  const bizId = getActiveBusinessId();
  if (bizId) headers.set("X-Business-Id", bizId);
  const res = await fetch(`${SITE.apiUrl}${path}`, {
    headers,
    credentials: "include",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  const blob = await res.blob();
  const cd = res.headers.get("Content-Disposition") || "";
  const match = cd.match(/filename="?([^"]+)"?/i);
  const fileName = match?.[1] || fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
