"use client";

export type AuthUser = {
  id: string;
  email: string;
  display_name: string;
  role: "author" | "trainer" | "admin" | string;
  permissions: string[];
};

export type AuthResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: AuthUser;
};

const ACCESS_TOKEN_KEY = "webnovel.accessToken";
const USER_KEY = "webnovel.user";

type AuthListener = (user: AuthUser | null) => void;
const listeners = new Set<AuthListener>();

function canUseStorage(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

export function getStoredAccessToken(): string | null {
  if (!canUseStorage()) return null;
  return window.localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getStoredUser(): AuthUser | null {
  if (!canUseStorage()) return null;
  const raw = window.localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    window.localStorage.removeItem(USER_KEY);
    return null;
  }
}

export function persistAuth(accessToken: string, user: AuthUser) {
  if (!canUseStorage()) return;
  window.localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
  window.localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function persistUser(user: AuthUser) {
  if (!canUseStorage()) return;
  window.localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearStoredAuth() {
  if (!canUseStorage()) return;
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(USER_KEY);
}

export function onAuthChanged(listener: AuthListener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function emitAuthChanged(user: AuthUser | null) {
  listeners.forEach((listener) => listener(user));
}

export function hasRole(user: AuthUser | null, roles?: string[]) {
  if (!roles?.length) return true;
  return Boolean(user && roles.includes(user.role));
}

export function hasPermission(user: AuthUser | null, permission: string) {
  return Boolean(user?.permissions?.includes(permission));
}

export function roleLabel(role: string) {
  const labels: Record<string, string> = {
    author: "作者",
    trainer: "训练师",
    admin: "管理员",
  };
  return labels[role] || role;
}
