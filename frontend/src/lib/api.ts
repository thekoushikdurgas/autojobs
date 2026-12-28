import type {
  CompanyQualityMetric,
  CompanySource,
  CompanySourceCreatePayload,
  CompanySourceUpdatePayload,
  DiscoverCompanySourcesBatchPayload,
  DiscoverCompanySourcesBatchResponse,
  DiscoverCompanySourcesResponse,
} from "@/lib/types";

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

const DEFAULT_GET_TTL_MS = 30_000;
const LONG_GET_TTL_MS = 120_000;
const SS_CACHE_KEY = "autojobs_api_get_cache_v2";
const responseCache = new Map<string, CacheEntry>();
const inflightGets = new Map<string, Promise<unknown>>();

function isTestRuntime(): boolean {
  return (
    typeof process !== "undefined" &&
    Boolean(process.env?.VITEST || process.env?.NODE_ENV === "test")
  );
}

function cacheKeyFor(path: string): string {
  // Normalize so "?foo=1&" / ordering quirks don't defeat dedupe for identical URLs.
  try {
    if (path.startsWith("/")) {
      const u = new URL(path, "http://local.invalid");
      u.searchParams.sort();
      return `${u.pathname}${u.search}`;
    }
  } catch {
    /* fall through */
  }
  return path;
}

function ttlForPath(path: string): number {
  const key = cacheKeyFor(path);
  if (
    key.startsWith("/api/v1/auth/me") ||
    key.startsWith("/api/v1/settings") ||
    key.startsWith("/api/v1/companies") ||
    key.startsWith("/api/v1/forge/profiles") ||
    key.startsWith("/api/v1/forge/health") ||
    key.startsWith("/api/v1/email/accounts") ||
    key.startsWith("/api/v1/monitoring/overview") ||
    key.startsWith("/api/v1/outreach/overview") ||
    key.startsWith("/api/v1/outreach/analytics") ||
    key.startsWith("/api/v1/outreach/campaigns") ||
    key.startsWith("/api/v1/outreach/contacts/counts") ||
    key.startsWith("/api/v1/outreach/contacts") ||
    key.startsWith("/api/v1/outreach/suppressions")
  ) {
    return LONG_GET_TTL_MS;
  }
  return DEFAULT_GET_TTL_MS;
}

function persistablePath(path: string): boolean {
  return ttlForPath(path) >= LONG_GET_TTL_MS;
}

function readSessionCache(key: string): CacheEntry | null {
  if (typeof window === "undefined" || isTestRuntime()) return null;
  try {
    const raw = window.sessionStorage.getItem(SS_CACHE_KEY);
    if (!raw) return null;
    const all = JSON.parse(raw) as Record<string, CacheEntry>;
    const entry = all[key];
    if (!entry || entry.expiresAt <= Date.now()) return null;
    return entry;
  } catch {
    return null;
  }
}

function writeSessionCache(key: string, entry: CacheEntry): void {
  if (typeof window === "undefined" || isTestRuntime()) return;
  try {
    const raw = window.sessionStorage.getItem(SS_CACHE_KEY);
    const all = (raw ? JSON.parse(raw) : {}) as Record<string, CacheEntry>;
    const now = Date.now();
    for (const k of Object.keys(all)) {
      if (!all[k] || all[k].expiresAt <= now) delete all[k];
    }
    all[key] = entry;
    // Bound size: keep newest ~40 entries.
    const keys = Object.keys(all);
    if (keys.length > 40) {
      keys
        .sort((a, b) => (all[a].expiresAt || 0) - (all[b].expiresAt || 0))
        .slice(0, keys.length - 40)
        .forEach((k) => delete all[k]);
    }
    window.sessionStorage.setItem(SS_CACHE_KEY, JSON.stringify(all));
  } catch {
    /* ignore quota / private mode */
  }
}

function invalidateSessionCache(prefix?: string): void {
  if (typeof window === "undefined") return;
  try {
    if (!prefix) {
      window.sessionStorage.removeItem(SS_CACHE_KEY);
      return;
    }
    const raw = window.sessionStorage.getItem(SS_CACHE_KEY);
    if (!raw) return;
    const all = JSON.parse(raw) as Record<string, CacheEntry>;
    for (const k of Object.keys(all)) {
      if (k.startsWith(prefix)) delete all[k];
    }
    window.sessionStorage.setItem(SS_CACHE_KEY, JSON.stringify(all));
  } catch {
    /* ignore */
  }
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
  invalidateSessionCache(prefix);
  if (prefix === "/api/v1/email") {
    invalidateSessionCache("/api/v1/outreach");
  }
  if (
    prefix === "/api/v1/companies" ||
    prefix === "/api/v1/jobs" ||
    prefix === "/api/v1/resume" ||
    prefix === "/api/v1/settings" ||
    prefix === "/api/v1/notifications"
  ) {
    invalidateSessionCache("/api/v1/monitoring");
  }
}

export function clearApiCache(prefix?: string): void {
  if (!prefix) {
    responseCache.clear();
    invalidateSessionCache();
    return;
  }
  for (const key of responseCache.keys()) {
    if (key.startsWith(prefix)) {
      responseCache.delete(key);
    }
  }
  invalidateSessionCache(prefix);
}

async function performFetch<T>(
  path: string,
  options: RequestInit,
  retryOn503 = true
): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const forceRefresh = options.cache === "reload";
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { "Content-Type": "application/json" }),
    // Use a dedicated header for intentional refresh. Browser fetch cache:"no-store"
    // injects Cache-Control: no-cache and was bypassing the API HTTP cache on every call.
    ...(forceRefresh ? { "X-AutoJobs-Refresh": "1" } : {}),
    ...((options.headers as Record<string, string>) || {}),
  };

  // Omit fetch cache mode so the browser does not attach Cache-Control: no-cache.
  const rest = { ...options };
  delete rest.cache;
  const res = await fetch(path, {
    ...rest,
    headers,
    credentials: "include",
  });

  // One automatic retry for pool/connect pressure or stale remote sockets.
  if ((res.status === 503 || res.status === 500) && retryOn503) {
    const retryAfter = Number(res.headers.get("Retry-After") || "1");
    const waitMs = Number.isFinite(retryAfter) ? Math.min(Math.max(retryAfter, 1), 3) * 1000 : 1000;
    await new Promise<void>((resolve) => {
      setTimeout(resolve, waitMs);
    });
    return performFetch<T>(path, options, false);
  }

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
    const isPublicPath =
      p === "/" ||
      p.startsWith("/search") ||
      p.startsWith("/browse") ||
      p.startsWith("/login") ||
      p.startsWith("/register");
    if (!isPublicPath) {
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
  const key = cacheKeyFor(path);
  // Memory + inflight dedupe apply in tests too (sessionStorage still skipped).
  // clearApiCache() in afterEach keeps suites isolated.
  const useCache =
    typeof window !== "undefined" &&
    method === "GET" &&
    options.cache !== "reload" &&
    !path.includes("/progress");

  if (method !== "GET") {
    const result = await performFetch<T>(path, options);
    invalidateByMutationPath(path);
    return result;
  }

  if (options.cache === "reload") {
    responseCache.delete(key);
    invalidateSessionCache(key);
  }

  if (useCache) {
    const mem = responseCache.get(key);
    if (mem && mem.expiresAt > Date.now()) {
      return mem.data as T;
    }
    const ss = persistablePath(key) ? readSessionCache(key) : null;
    if (ss) {
      responseCache.set(key, ss);
      return ss.data as T;
    }
    const inflight = inflightGets.get(key);
    if (inflight) {
      return inflight as Promise<T>;
    }
  }

  const reqPromise = performFetch<T>(path, options)
    .then((data) => {
      if (useCache) {
        const entry = {
          data,
          expiresAt: Date.now() + ttlForPath(key),
        };
        responseCache.set(key, entry);
        if (persistablePath(key)) {
          writeSessionCache(key, entry);
        }
      }
      return data;
    })
    .finally(() => {
      if (useCache) {
        inflightGets.delete(key);
      }
    });

  if (useCache) {
    inflightGets.set(key, reqPromise);
  }

  return reqPromise;
}

export function fetchCompanyQualityMetrics(): Promise<CompanyQualityMetric[]> {
  return apiFetch<CompanyQualityMetric[]>("/api/v1/jobs/company-quality-metrics");
}

export function addCompanySource(
  companyId: number,
  payload: CompanySourceCreatePayload
): Promise<CompanySource> {
  return apiFetch<CompanySource>(`/api/v1/companies/${companyId}/sources`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCompanySource(
  companyId: number,
  sourceId: number,
  payload: CompanySourceUpdatePayload
): Promise<CompanySource> {
  return apiFetch<CompanySource>(`/api/v1/companies/${companyId}/sources/${sourceId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteCompanySource(
  companyId: number,
  sourceId: number
): Promise<void> {
  return apiFetch<void>(`/api/v1/companies/${companyId}/sources/${sourceId}`, {
    method: "DELETE",
  });
}

export function discoverCompanySources(
  companyId: number,
  autoAdd = false
): Promise<DiscoverCompanySourcesResponse> {
  const qs = autoAdd ? "?auto_add=true" : "";
  return apiFetch<DiscoverCompanySourcesResponse>(
    `/api/v1/companies/${companyId}/discover-sources${qs}`,
    { method: "POST" }
  );
}

export function discoverCompanySourcesBatch(
  payload: DiscoverCompanySourcesBatchPayload = {}
): Promise<DiscoverCompanySourcesBatchResponse> {
  return apiFetch<DiscoverCompanySourcesBatchResponse>(
    "/api/v1/companies/discover-batch",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}
