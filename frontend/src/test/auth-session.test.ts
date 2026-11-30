import { AxiosError } from "axios";
import type { AxiosAdapter, InternalAxiosRequestConfig } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  SESSION_EXPIRED_EVENT,
  TOKEN_KEY,
  api,
  exchangeLegacySession,
  getToken,
  setToken,
  takeLegacyToken,
} from "@/lib/api";
import type { CurrentUser } from "@/lib/types";

function response(config: InternalAxiosRequestConfig, status = 200, data: unknown = {}) {
  return { config, data, status, statusText: status === 200 ? "OK" : "Unauthorized", headers: {} };
}

function unauthorized(config: InternalAxiosRequestConfig, data: unknown = { detail: "expired" }): never {
  throw new AxiosError(
    "Unauthorized", "ERR_BAD_REQUEST", config, {}, response(config, 401, data),
  );
}

const user: CurrentUser = {
  id: 1,
  email: "ada@example.com",
  first_name: "Ada",
  last_name: "Lovelace",
  phone: "",
  role: "client",
  is_shop_admin: false,
  is_approver: false,
  can_review_orders: false,
  email_verified: true,
  marketing_opt_in: false,
  signup_source: "website",
  signup_campaign: "",
};

beforeEach(() => {
  setToken(null);
  document.cookie = "csrftoken=test-csrf; path=/";
});

describe("browser authentication session", () => {
  it("keeps access tokens in memory and adds bearer and CSRF headers", async () => {
    setToken("memory-access");
    let request: InternalAxiosRequestConfig | undefined;
    const adapter: AxiosAdapter = async (config) => {
      request = config;
      return response(config, 200, { ok: true });
    };
    api.defaults.adapter = adapter;

    await api.post("/orders/", { source: "browser" });

    expect(request?.headers.Authorization).toBe("Bearer memory-access");
    expect(request?.headers["X-CSRFToken"]).toBe("test-csrf");
    expect(request?.withCredentials).toBe(true);
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
  });

  it("coalesces concurrent 401 responses into one refresh and retries both", async () => {
    setToken("expired-access");
    let releaseRefresh!: () => void;
    const refreshGate = new Promise<void>((resolve) => { releaseRefresh = resolve; });
    let refreshCalls = 0;
    const adapter: AxiosAdapter = async (config) => {
      if (config.url === "/auth/cookie/refresh/") {
        refreshCalls += 1;
        await refreshGate;
        return response(config, 200, { access: "fresh-access" });
      }
      if (config.headers.Authorization === "Bearer expired-access") {
        return unauthorized(config);
      }
      return response(config, 200, { url: config.url, token: config.headers.Authorization });
    };
    api.defaults.adapter = adapter;

    const first = api.get<{ url: string; token?: string }>("/orders/1");
    const second = api.get<{ url: string; token?: string }>("/orders/2");
    await vi.waitFor(() => expect(refreshCalls).toBe(1));
    releaseRefresh();
    const results = await Promise.all([first, second]);

    expect(refreshCalls).toBe(1);
    expect(getToken()).toBe("fresh-access");
    expect(results.map((result) => result.data.url)).toEqual(["/orders/1", "/orders/2"]);
    expect(results.every((result) => result.data.token === "Bearer fresh-access")).toBe(true);
  });

  it("clears memory and emits session expiration when refresh is rejected", async () => {
    setToken("expired-access");
    const expired = vi.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, expired);
    const adapter: AxiosAdapter = async (config) => {
      if (config.url === "/auth/cookie/refresh/") {
        return unauthorized(config, { detail: "revoked" });
      }
      return unauthorized(config);
    };
    api.defaults.adapter = adapter;

    await expect(api.get("/orders/1")).rejects.toMatchObject({ response: { status: 401 } });
    expect(getToken()).toBeNull();
    expect(expired).toHaveBeenCalledTimes(1);
    window.removeEventListener(SESSION_EXPIRED_EVENT, expired);
  });

  it("exchanges a legacy token once and removes it from localStorage", async () => {
    localStorage.setItem(TOKEN_KEY, "legacy-access");
    const legacyToken = takeLegacyToken();
    expect(legacyToken).toBe("legacy-access");
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
    let authorization: unknown;
    const adapter: AxiosAdapter = async (config) => {
      authorization = config.headers.Authorization;
      return response(config, 200, { access: "cookie-access", user });
    };
    api.defaults.adapter = adapter;

    const session = await exchangeLegacySession(legacyToken!);

    expect(authorization).toBe("Bearer legacy-access");
    expect(session.user).toEqual(user);
    expect(getToken()).toBe("cookie-access");
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
  });
});
