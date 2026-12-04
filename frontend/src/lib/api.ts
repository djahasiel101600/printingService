import axios from "axios";
import type { AxiosError, AxiosRequestConfig, InternalAxiosRequestConfig } from "axios";

import type { CriterionFailure, CurrentUser } from "@/lib/types";

declare module "axios" {
  interface AxiosRequestConfig {
    skipAuthRefresh?: boolean;
    skipAccessToken?: boolean;
    _retry?: boolean;
  }
}

export const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000/api";

/** Legacy key is read only during the one-time cookie-session migration. */
export const TOKEN_KEY = "printservice.token";
export const SESSION_EXPIRED_EVENT = "printservice:session-expired";

/**
 * Orders created without an account are remembered on this device so the
 * customer can reopen their confirmation page and view "My Orders" without
 * signing in. Each entry carries the tracking ID used as ownership proof.
 */
export interface GuestOrderRef {
  id: number;
  tracking_id: string;
  created_at: string;
}

const GUEST_ORDERS_KEY = "printservice.guest-orders";

export function loadGuestOrders(): GuestOrderRef[] {
  try {
    const raw = localStorage.getItem(GUEST_ORDERS_KEY);
    const parsed = raw ? (JSON.parse(raw) as GuestOrderRef[]) : [];
    return Array.isArray(parsed) ? parsed.filter((o) => o && typeof o.id === "number") : [];
  } catch {
    return [];
  }
}

export function saveGuestOrder(ref: GuestOrderRef): GuestOrderRef[] {
  const next = [ref, ...loadGuestOrders().filter((o) => o.id !== ref.id)].slice(0, 50);
  localStorage.setItem(GUEST_ORDERS_KEY, JSON.stringify(next));
  return next;
}

export function removeGuestOrder(id: number): GuestOrderRef[] {
  const next = loadGuestOrders().filter((o) => o.id !== id);
  localStorage.setItem(GUEST_ORDERS_KEY, JSON.stringify(next));
  return next;
}

interface AuthSessionResponse {
  access: string;
  user: CurrentUser;
}

type SessionRequestConfig = InternalAxiosRequestConfig;

let accessToken: string | null = null;
let csrfToken: string | null = null;
let csrfRequest: Promise<string> | null = null;
let refreshRequest: Promise<string> | null = null;

export function getToken(): string | null {
  return accessToken;
}

/** Browser access tokens never persist to localStorage or sessionStorage. */
export function setToken(token: string | null) {
  accessToken = token || null;
}

export function takeLegacyToken(): string | null {
  const token = localStorage.getItem(TOKEN_KEY);
  localStorage.removeItem(TOKEN_KEY);
  return token;
}

function readCsrfCookie(): string | null {
  const cookie = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith("csrftoken="));
  if (!cookie) return null;
  try {
    return decodeURIComponent(cookie.slice("csrftoken=".length));
  } catch {
    return cookie.slice("csrftoken=".length);
  }
}

function responseHeader(response: unknown, name: string): string | null {
  if (!response || typeof response !== "object") return null;
  const headers = (response as { headers?: unknown }).headers;
  if (!headers || typeof headers !== "object") return null;
  const record = headers as Record<string, unknown>;
  const value = record[name] ?? record[name.toLowerCase()] ?? record[name.toUpperCase()];
  if (typeof value === "string") return value;
  if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  return null;
}

function rememberCsrf(response: unknown) {
  const data = (response as { data?: { csrf_token?: unknown } } | undefined)?.data;
  const token = typeof data?.csrf_token === "string"
    ? data.csrf_token
    : responseHeader(response, "X-CSRFToken") ?? readCsrfCookie();
  if (token) csrfToken = token;
}

const sessionClient = axios.create({ baseURL: API_URL, withCredentials: true });

export async function ensureCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken;
  const cookieToken = readCsrfCookie();
  if (cookieToken) {
    csrfToken = cookieToken;
    return cookieToken;
  }
  if (!csrfRequest) {
    csrfRequest = sessionClient
      .get<{ csrf_token?: string }>("/auth/csrf/")
      .then((response) => {
        rememberCsrf(response);
        if (!csrfToken) throw new Error("The server did not provide a CSRF token.");
        return csrfToken;
      })
      .finally(() => {
        csrfRequest = null;
      });
  }
  return csrfRequest;
}

export const api = axios.create({ baseURL: API_URL, withCredentials: true });

api.interceptors.request.use(async (config: SessionRequestConfig) => {
  const token = getToken();
  if (token && !config.skipAccessToken) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  const method = (config.method ?? "get").toLowerCase();
  if (!["get", "head", "options"].includes(method)) {
    config.headers["X-CSRFToken"] = await ensureCsrfToken();
  }
  return config;
});

function notifySessionExpired() {
  window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
}

/** Rotate the httpOnly refresh cookie and return a new in-memory access token. */
export function refreshAccessToken(): Promise<string> {
  if (refreshRequest) return refreshRequest;
  refreshRequest = (async () => {
    await ensureCsrfToken();
    setToken(null);
    const { data } = await api.post<{ access: string }>(
      "/auth/cookie/refresh/",
      {},
      { skipAuthRefresh: true, skipAccessToken: true },
    );
    if (!data.access) throw new Error("The server did not provide an access token.");
    setToken(data.access);
    return data.access;
  })()
    .catch((error) => {
      setToken(null);
      throw error;
    })
    .finally(() => {
      refreshRequest = null;
    });
  return refreshRequest;
}

/** Compatibility bridge for access tokens stored by the previous frontend. */
export async function exchangeLegacySession(legacyToken: string): Promise<AuthSessionResponse> {
  const { data } = await api.post<AuthSessionResponse>(
    "/auth/cookie/exchange/",
    {},
    {
      skipAccessToken: true,
      skipAuthRefresh: true,
      headers: { Authorization: `Bearer ${legacyToken}` },
    },
  );
  setToken(data.access);
  return data;
}

function isAuthEndpoint(url: string | undefined): boolean {
  const path = (url ?? "").split("?")[0];
  return [
    "/auth/cookie/",
    "/auth/cookie/refresh/",
    "/auth/cookie/logout/",
    "/auth/cookie/exchange/",
    "/auth/token/",
    "/auth/token/refresh/",
    "/auth/csrf/",
  ].includes(path);
}

api.interceptors.response.use(
  (response) => {
    rememberCsrf(response);
    return response;
  },
  (error: AxiosError) => {
    const config = error.config as SessionRequestConfig | undefined;
    if (
      error.response?.status !== 401
      || !config
      || config.skipAuthRefresh
      || config._retry
      || isAuthEndpoint(config.url)
    ) {
      return Promise.reject(error);
    }

    return refreshAccessToken()
      .then((token) => {
        config.headers.Authorization = `Bearer ${token}`;
        return api.request({ ...config, _retry: true, skipAccessToken: true });
      })
      .catch((refreshError) => {
        setToken(null);
        notifySessionExpired();
        return Promise.reject(refreshError);
      });
  },
);

export function apiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as Record<string, unknown> | undefined;
    if (data) {
      if (typeof data.detail === "string") return data.detail;
      const first = Object.values(data)[0];
      if (typeof first === "string") return first;
      if (Array.isArray(first) && typeof first[0] === "string") return first[0];
    }
    if (error.code === "ERR_NETWORK") return "Cannot reach the print server.";
  }
  return "Something went wrong. Please try again.";
}

/**
 * Per-rule failures from a backend `criteria_not_met` / `criteria_conflict`
 * rejection. Returns null for unrelated errors so callers keep their generic
 * message via `apiErrorMessage`.
 */
export function criteriaFailures(error: unknown): CriterionFailure[] | null {
  if (!axios.isAxiosError(error)) return null;
  const data = error.response?.data as Record<string, unknown> | undefined;
  if (data?.code !== "criteria_not_met" || !Array.isArray(data.failures)) return null;
  return (data.failures as unknown[]).filter(
    (failure): failure is CriterionFailure =>
      typeof failure === "object" &&
      failure !== null &&
      typeof (failure as CriterionFailure).hint === "string",
  );
}
