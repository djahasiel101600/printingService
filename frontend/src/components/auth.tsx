import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import {
  SESSION_EXPIRED_EVENT,
  api,
  ensureCsrfToken,
  exchangeLegacySession,
  getToken,
  refreshAccessToken,
  setToken,
  takeLegacyToken,
} from "@/lib/api";
import type { CurrentUser } from "@/lib/types";

interface AuthContextValue {
  user: CurrentUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<CurrentUser>;
  register: (payload: RegisterPayload) => Promise<CurrentUser>;
  setupAdmin: (payload: SetupPayload, setupToken: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

export interface RegisterPayload {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  phone?: string;
  marketing_opt_in?: boolean;
  signup_source?: string;
  signup_campaign?: string;
  signup_utm?: Record<string, string>;
  promotion?: string;
}

export interface SetupPayload {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  phone?: string;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      if (!getToken()) await refreshAccessToken();
      const { data } = await api.get<CurrentUser>("/auth/me/");
      setUser(data);
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const expire = () => {
      setToken(null);
      setUser(null);
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, expire);

    const restore = async () => {
      try {
        const legacyToken = takeLegacyToken();
        if (legacyToken) {
          setToken(legacyToken);
          try {
            const session = await exchangeLegacySession(legacyToken);
            if (active) setUser(session.user);
            return;
          } catch {
            // A temporary exchange failure may still allow the short-lived
            // bearer token to load the profile before a cookie can be issued.
          }
        }
        await refresh();
      } finally {
        if (active) setLoading(false);
      }
    };
    void restore();

    return () => {
      active = false;
      window.removeEventListener(SESSION_EXPIRED_EVENT, expire);
    };
  }, [refresh]);

  const login = useCallback(async (email: string, password: string) => {
    await ensureCsrfToken();
    const { data } = await api.post<{ access: string; user: CurrentUser }>(
      "/auth/cookie/", { email, password },
    );
    setToken(data.access);
    setUser(data.user);
    return data.user;
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    await api.post("/auth/register/", payload);
    return login(payload.email, payload.password);
  }, [login]);

  /** First-run only: creates the shop's first admin and logs them straight in. */
  const setupAdmin = useCallback(async (payload: SetupPayload, setupToken: string) => {
    const { data } = await api.post<{ access: string; user: CurrentUser }>(
      "/auth/setup/", payload, { headers: { "X-Setup-Token": setupToken } },
    );
    setToken(data.access);
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/cookie/logout/", {}, { skipAuthRefresh: true });
    } catch {
      // Local state is cleared even when the network or refresh cookie is stale.
    } finally {
      setToken(null);
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, register, setupAdmin, logout, refresh }),
    [user, loading, login, register, setupAdmin, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}
