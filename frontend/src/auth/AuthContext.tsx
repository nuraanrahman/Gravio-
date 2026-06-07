import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api, clearToken, getToken, setToken } from "../api";
import type { LoginResponse, MeResponse } from "../types";

interface AuthState {
  me: MeResponse | null;
  loading: boolean;
  login: (tenantSlug: string, email: string, password: string) => Promise<void>;
  register: (tenantName: string, tenantSlug: string, email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);

  async function refreshMe() {
    if (!getToken()) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      setMe(await api.get<MeResponse>("/auth/me"));
    } catch {
      clearToken();
      setMe(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refreshMe();
  }, []);

  async function login(tenantSlug: string, email: string, password: string) {
    const form = new URLSearchParams({ username: `${tenantSlug}:${email}`, password });
    const res = await api.postForm<LoginResponse>("/auth/login", form);
    setToken(res.access_token);
    await refreshMe();
  }

  async function register(tenantName: string, tenantSlug: string, email: string, password: string) {
    const res = await api.post<LoginResponse>("/auth/register", {
      tenant_name: tenantName,
      tenant_slug: tenantSlug,
      email,
      password,
    });
    setToken(res.access_token);
    await refreshMe();
  }

  function logout() {
    clearToken();
    setMe(null);
  }

  return (
    <AuthContext.Provider value={{ me, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
