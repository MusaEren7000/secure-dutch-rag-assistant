"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import { ApiError, apiFetch } from "@/lib/api";
import type { AuthSessionResponse, UserPublic } from "@/lib/types";

interface AuthContextValue {
  user: UserPublic | null;
  csrfToken: string | null;
  loading: boolean;
  sessionExpired: boolean;
  login: (username: string, password: string) => Promise<UserPublic>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [csrfToken, setCsrfToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);

  const refreshSession = useCallback(async () => {
    try {
      const data = await apiFetch<AuthSessionResponse>("/api/auth/me");
      setUser(data.user);
      setCsrfToken(data.csrf_token);
      setSessionExpired(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUser(null);
        setCsrfToken(null);
      } else {
        setUser(null);
        setCsrfToken(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  useEffect(() => {
    function onUnauthorized() {
      setUser(null);
      setCsrfToken(null);
      setSessionExpired(true);
    }
    window.addEventListener("vdb:unauthorized", onUnauthorized);
    return () => window.removeEventListener("vdb:unauthorized", onUnauthorized);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const data = await apiFetch<AuthSessionResponse>("/api/auth/login", {
      method: "POST",
      body: { username, password },
    });
    setUser(data.user);
    setCsrfToken(data.csrf_token);
    setSessionExpired(false);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (csrfToken) {
        await apiFetch<{ detail: string }>("/api/auth/logout", {
          method: "POST",
          csrfToken,
        });
      }
    } finally {
      setUser(null);
      setCsrfToken(null);
      setSessionExpired(false);
    }
  }, [csrfToken]);

  return (
    <AuthContext.Provider
      value={{ user, csrfToken, loading, sessionExpired, login, logout, refreshSession }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth moet binnen AuthProvider worden gebruikt.");
  }
  return ctx;
}
