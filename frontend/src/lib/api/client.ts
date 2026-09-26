"use client";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
    /** a structured detail ({code, message, ...}) when the API sent one */
    public data: Record<string, unknown> | null = null,
  ) {
    super(detail);
    this.name = "ApiError";
  }

  /** The machine code of a structured detail, e.g. "implausible". */
  get code(): string | null {
    return typeof this.data?.code === "string" ? this.data.code : null;
  }
}

// --- bearer token -----------------------------------------------------------
// Neon Auth JWTs live 15 minutes; cache one and refresh a minute early. The
// token comes from OUR /api/auth/token route (the Next.js handler proxies it
// with the first-party session cookie) via a plain fetch: the SDK's
// authClient.token() shares the adapter's get-session cache and, once
// useSession() has populated it, answers with the session object instead of
// a token - a silent "signed out" for every API call after a page load.
let cached: { token: string; exp: number } | null = null;

function jwtExp(token: string): number {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return typeof payload.exp === "number" ? payload.exp : 0;
  } catch {
    return 0;
  }
}

async function bearer(force = false): Promise<string> {
  const now = Date.now() / 1000;
  if (!force && cached && cached.exp - now > 60) return cached.token;
  let res: Response;
  try {
    res = await fetch("/api/auth/token", { credentials: "same-origin", cache: "no-store" });
  } catch {
    throw new ApiError(0, "network");
  }
  const body = res.ok ? await res.json().catch(() => null) : null;
  const token = typeof body?.token === "string" ? body.token : "";
  if (!token) {
    cached = null;
    throw new ApiError(401, "not signed in");
  }
  cached = { token, exp: jwtExp(token) };
  return token;
}

export function forgetToken() {
  cached = null;
}

// --- requests ---------------------------------------------------------------
async function request(path: string, init: RequestInit = {}, retried = false): Promise<Response> {
  const token = await bearer(retried);
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "network");
  }
  // a 401 with a cached token means it was revoked/rotated - refresh once
  if (res.status === 401 && !retried) return request(path, init, true);
  if (!res.ok) {
    let detail = res.statusText;
    let data: Record<string, unknown> | null = null;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (body?.detail && typeof body.detail === "object" && !Array.isArray(body.detail)) {
        data = body.detail;
        if (typeof body.detail.message === "string") detail = body.detail.message;
      }
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail, data);
  }
  return res;
}

export const apiRequest = request;

export async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await request(path, init);
  return (await res.json()) as T;
}

export async function apiBlob(path: string): Promise<Blob> {
  const res = await request(path);
  return res.blob();
}

export async function apiHealth(): Promise<boolean> {
  try {
    const r = await fetch(`${API_URL}/health`);
    return r.ok;
  } catch {
    return false;
  }
}
