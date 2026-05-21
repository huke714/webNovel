"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import {
  clearStoredAuth,
  emitAuthChanged,
  getStoredAccessToken,
  getStoredUser,
  hasPermission,
  hasRole,
  onAuthChanged,
  persistAuth,
  persistUser,
  type AuthResponse,
  type AuthUser,
} from "@/lib/auth";

type LoginPayload = {
  email: string;
  password: string;
};

type RegisterPayload = LoginPayload & {
  display_name?: string;
};

type AuthContextValue = {
  user: AuthUser | null;
  accessToken: string | null;
  initializing: boolean;
  login: (payload: LoginPayload) => Promise<AuthUser>;
  register: (payload: RegisterPayload) => Promise<AuthUser>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<AuthUser | null>;
  hasRole: (roles?: string[]) => boolean;
  hasPermission: (permission: string) => boolean;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [accessToken, setAccessToken] = useState<string | null>(() => getStoredAccessToken());
  const [initializing, setInitializing] = useState(true);

  const applyAuth = useCallback((auth: AuthResponse) => {
    persistAuth(auth.access_token, auth.user);
    setAccessToken(auth.access_token);
    setUser(auth.user);
    emitAuthChanged(auth.user);
    return auth.user;
  }, []);

  const refreshMe = useCallback(async () => {
    if (getStoredAccessToken()) {
      try {
        const me = await api.get<AuthUser>("/auth/me");
        persistUser(me);
        setUser(me);
        emitAuthChanged(me);
        return me;
      } catch {
        // Fall through to refresh; the interceptor may already have tried once.
      }
    }

    try {
      const refreshed = await api.post<AuthResponse>("/auth/refresh");
      return applyAuth(refreshed);
    } catch {
      clearStoredAuth();
      setAccessToken(null);
      setUser(null);
      emitAuthChanged(null);
      return null;
    }
  }, [applyAuth]);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const nextUser = await refreshMe();
      if (!cancelled) {
        setUser(nextUser);
        setAccessToken(getStoredAccessToken());
        setInitializing(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshMe]);

  useEffect(() => {
    return onAuthChanged((nextUser) => {
      setUser(nextUser);
      setAccessToken(getStoredAccessToken());
    });
  }, []);

  const login = useCallback(
    async (payload: LoginPayload) => {
      const auth = await api.post<AuthResponse>("/auth/login", payload);
      return applyAuth(auth);
    },
    [applyAuth]
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const auth = await api.post<AuthResponse>("/auth/register", payload);
      return applyAuth(auth);
    },
    [applyAuth]
  );

  const logout = useCallback(async () => {
    try {
      await api.post<void>("/auth/logout");
    } finally {
      clearStoredAuth();
      setAccessToken(null);
      setUser(null);
      emitAuthChanged(null);
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      initializing,
      login,
      register,
      logout,
      refreshMe,
      hasRole: (roles?: string[]) => hasRole(user, roles),
      hasPermission: (permission: string) => hasPermission(user, permission),
    }),
    [accessToken, initializing, login, logout, refreshMe, register, user]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
