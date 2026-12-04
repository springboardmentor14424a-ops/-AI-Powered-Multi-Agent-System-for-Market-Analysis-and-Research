import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, setCsrfToken, setUnauthorizedHandler } from "./api";
import type { AuthResponse, User } from "./types";

interface AuthContextType {
  user: User | null;
  loading: boolean;
  expired: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: { email: string; password: string; confirm_password: string; full_name: string }) => Promise<any>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [expired, setExpired] = useState<boolean>(false);

  const clear = useCallback(() => {
    setUser(null);
    setCsrfToken(null);
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const data = await api<AuthResponse>("/auth/me");
      setCsrfToken(data.csrf_token);
      setUser(data.user);
    } catch {
      clear();
    }
  }, [clear]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clear();
      setExpired(true);
    });

    api<AuthResponse>("/auth/me")
      .then((d) => {
        setCsrfToken(d.csrf_token);
        setUser(d.user);
      })
      .catch(clear)
      .finally(() => setLoading(false));
  }, [clear]);

  const login = useCallback(async (email: string, password: string) => {
    const data = await api<AuthResponse>("/auth/login", {
      method: "POST",
      body: { email, password },
    });
    setCsrfToken(data.csrf_token);
    setUser(data.user);
    setExpired(false);
  }, []);

  const register = useCallback((payload: { email: string; password: string; confirm_password: string; full_name: string }) => {
    return api("/auth/register", {
      method: "POST",
      body: payload,
    });
  }, []);

  const logout = useCallback(async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } finally {
      clear();
      setExpired(false);
    }
  }, [clear]);

  const value = useMemo<AuthContextType>(
    () => ({ user, loading, expired, login, register, logout, refreshUser }),
    [user, loading, expired, login, register, logout, refreshUser]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextType {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider>");
  }
  return ctx;
}
