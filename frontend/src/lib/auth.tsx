"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { apiFetch } from "@/lib/api";
import type { User } from "@/lib/types";

export interface AuthContextValue {
  user: User | null;
  isAdmin: boolean;
  loading: boolean;
  provided: boolean;
  refresh: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue>({
  user: null,
  isAdmin: false,
  loading: true,
  provided: false,
  refresh: async () => {},
});

export function useAuth(): AuthContextValue {
  return useContext(AuthContext);
}

export function useAuthOrFetch(): AuthContextValue {
  const outer = useContext(AuthContext);
  const fallback = useCurrentUser(outer.provided);
  return outer.provided ? outer : fallback;
}

const AUTH_STORAGE_KEY = "autojobs_auth_user_v1";

function readCachedUser(): User | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(AUTH_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function useCurrentUser(skip = false): AuthContextValue {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(!skip);

  useEffect(() => {
    if (skip) return;
    const cached = readCachedUser();
    if (cached) {
      setUser(cached);
      setLoading(false);
    }
  }, [skip]);

  const refresh = useCallback(async () => {
    try {
      const me = await apiFetch<User>("/api/v1/auth/me");
      setUser(me);
      if (typeof window !== "undefined") {
        try {
          window.sessionStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(me));
        } catch {
          /* ignore storage errors */
        }
      }
    } catch {
      /* 401 handler redirects to /login */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (skip) {
      setLoading(false);
      return;
    }
    void refresh();
  }, [skip, refresh]);

  // Backward-compatible: if a mock/legacy response omits role, treat as admin only if username === "admin"
  const isAdmin = Boolean(
    user && (user.role === "admin" || (!user.role && user.username === "admin"))
  );

  return { user, isAdmin, loading, provided: true, refresh };
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isPublicAuthRoute = pathname?.startsWith("/login") || pathname?.startsWith("/register");
  const auth = useCurrentUser(Boolean(isPublicAuthRoute));
  return <AuthContext.Provider value={auth}>{children}</AuthContext.Provider>;
}
