export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

interface CacheEntry {
  data: unknown;
  expiresAt: number;
}

const DEFAULT_GET_TTL_MS = 15_000;
const LONG_GET_TTL_MS = 45_000;
const responseCache = new Map<string, CacheEntry>();
const inflightGets = new Map<string, Promise<unknown>>();

function isTestRuntime(): boolean {
  return (
    typeof process !== "undefined" &&
    Boolean(process.env?.VITEST || process.env?.NODE_ENV === "test")
  );
}

function ttlForPath(path: string): number {
  if (
    path.startsWith("/api/v1/auth/me") ||
    path.startsWith("/api/v1/settings") ||
    path.startsWith("/api/v1/companies") ||
    path.startsWith("/api/v1/forge/profiles")
  ) {
    return LONG_GET_TTL_MS;
  }
  return DEFAULT_GET_TTL_MS;
}

function invalidateByMutationPath(path: string): void {
  const match = path.match(/^(\/api\/v1\/[^/?]+)/);
  const prefix = match ? match[1] : "/api/v1/";
  for (const key of responseCache.keys()) {
    if (
      key.startsWith(prefix) ||
      key.startsWith("/api/v1/monitoring") ||
      (prefix === "/api/v1/email" && key.startsWith("/api/v1/outreach"))
    ) {
      responseCache.delete(key);
    }
  }
}

export function clearApiCache(prefix?: string): void {
  if (!prefix) {
    responseCache.clear();
    return;
  }
  for (const key of responseCache.keys()) {
    if (key.startsWith(prefix)) {
      responseCache.delete(key);
    }
  }
}

async function performFetch<T>(path: string, options: RequestInit): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    ...(options.cache === "reload" ? { "Cache-Control": "no-cache" } : {}),
    ...((options.headers as Record<string, string>) || {}),
  };

  const res = await fetch(path, {
    ...options,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  if (res.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await res.json();
  } else {
    data = await res.text();
  }

  if (res.status === 401 && typeof window !== "undefined") {
    clearApiCache();
    try {
      window.sessionStorage.removeItem("autojobs_auth_user_v1");
    } catch {
      /* ignore storage errors */
    }
    const p = window.location.pathname;
    if (!p.startsWith("/login") && !p.startsWith("/register")) {
      window.location.href = "/login";
    }
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : "Authentication required";
    throw new ApiError(401, detail);
  }

  if (!res.ok) {
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : `Request failed with status ${res.status}`;
    throw new ApiError(res.status, detail);
  }

  return data as T;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const useCache =
    !isTestRuntime() &&
    typeof window !== "undefined" &&
    method === "GET" &&
    options.cache !== "reload" &&
    !path.includes("/progress");

  if (method !== "GET") {
    const result = await performFetch<T>(path, options);
    invalidateByMutationPath(path);
    return result;
  }

  if (useCache) {
    const cached = responseCache.get(path);
    if (cached && cached.expiresAt > Date.now()) {
      return cached.data as T;
    }
    const inflight = inflightGets.get(path);
    if (inflight) {
      return inflight as Promise<T>;
    }
  }

  const reqPromise = performFetch<T>(path, options)
    .then((data) => {
      if (useCache) {
        responseCache.set(path, {
          data,
          expiresAt: Date.now() + ttlForPath(path),
        });
      }
      return data;
    })
    .finally(() => {
      if (useCache) {
        inflightGets.delete(path);
      }
    });

  if (useCache) {
    inflightGets.set(path, reqPromise);
  }

  return reqPromise;
}
