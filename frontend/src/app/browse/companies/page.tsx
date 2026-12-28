"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { ArrowUpRight, Search } from "lucide-react";
import { PaginationControls } from "@/components/public/PaginationControls";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner } from "@/components/ui/primitives";
import { publicApi, type PublicCompanyItem } from "@/lib/public-api";

const PAGE_SIZE = 60;

function PublicCompaniesInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";
  const currentPage = Math.max(1, Number(searchParams.get("page") || "1") || 1);

  const [q, setQ] = useState(initialQ);
  const [companies, setCompanies] = useState<PublicCompanyItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCompanies = useCallback(async (query: string, pageNum: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await publicApi.listCompanies({
        q: query.trim() || undefined,
        limit: PAGE_SIZE,
        offset: (pageNum - 1) * PAGE_SIZE,
      });
      setCompanies(res.items);
      setTotal(res.total);
    } catch {
      setError("Could not load companies directory.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const query = searchParams.get("q") || "";
    const pageNum = Math.max(1, Number(searchParams.get("page") || "1") || 1);
    setQ(query);
    void loadCompanies(query, pageNum);
  }, [searchParams, loadCompanies]);

  function buildHref(nextQ: string, targetPage = 1) {
    const sp = new URLSearchParams();
    if (nextQ.trim()) sp.set("q", nextQ.trim());
    if (targetPage > 1) sp.set("page", String(targetPage));
    const qs = sp.toString();
    return qs ? `/browse/companies?${qs}` : "/browse/companies";
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    router.push(buildHref(q, 1));
  }

  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-[-0.02em] text-[var(--ink)] tabular-nums">
          Hiring Companies ({total.toLocaleString()})
        </h1>
        <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">
          Browse every tracked company, inspect open roles, or visit their official careers portal.
        </p>

        <form
          onSubmit={handleSubmit}
          className="mt-6 max-w-xl bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] shadow-[var(--shadow-card)] p-1.5 flex flex-col sm:flex-row items-stretch sm:items-center gap-1.5"
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter companies by name..."
              aria-label="Filter companies"
              className="w-full h-10 pl-10 pr-4 text-sm bg-transparent text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:outline-none"
            />
          </div>
          <Button type="submit" variant="primary" className="h-10 px-4 shrink-0">
            Filter
          </Button>
        </form>

        {error && (
          <div className="mt-6">
            <StatusBanner tone="danger">{error}</StatusBanner>
          </div>
        )}

        {loading ? (
          <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {[...Array(9)].map((_, i) => (
              <Skeleton key={i} className="h-28 rounded-[var(--radius-lg)]" />
            ))}
          </div>
        ) : companies.length > 0 ? (
          <>
            <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {companies.map((co) => (
                <div
                  key={co.id}
                  className="bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] p-5 shadow-[var(--shadow-card)] hover:border-[var(--border-strong)] hover:shadow-[var(--shadow-elevated)] transition-all duration-150 flex flex-col justify-between gap-3.5"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <span
                        aria-hidden="true"
                        className="w-10 h-10 rounded-[var(--radius-md)] bg-[var(--surface-subtle)] border border-[var(--border)] flex items-center justify-center text-sm font-semibold text-[var(--ink)] shrink-0"
                      >
                        {co.name.slice(0, 1).toUpperCase()}
                      </span>
                      <div className="min-w-0">
                        <Link
                          href={`/browse/companies/${encodeURIComponent(co.slug)}`}
                          className="text-[15px] font-semibold text-[var(--ink)] hover:text-[var(--signal)] truncate block"
                        >
                          {co.name}
                        </Link>
                        <p className="text-xs text-[var(--ink-muted)] mt-0.5 tabular-nums">
                          {co.total_jobs_count} tracked
                        </p>
                      </div>
                    </div>
                    <a
                      href={co.careers_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      aria-label={`${co.name} official careers`}
                      className="p-1.5 rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-subtle)] shrink-0"
                    >
                      <ArrowUpRight className="w-4 h-4" />
                    </a>
                  </div>

                  <div className="pt-2.5 border-t border-[var(--border)] flex items-center justify-between text-xs">
                    <span className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--signal-soft)] text-[var(--signal)] font-medium tabular-nums">
                      {co.open_jobs_count} open role{co.open_jobs_count === 1 ? "" : "s"}
                    </span>
                    <Link
                      href={`/browse/companies/${encodeURIComponent(co.slug)}`}
                      className="font-semibold text-[var(--signal)] hover:underline"
                    >
                      View company jobs →
                    </Link>
                  </div>
                </div>
              ))}
            </div>
            <PaginationControls
              total={total}
              limit={PAGE_SIZE}
              page={currentPage}
              buildHref={(p) => buildHref(q, p)}
            />
          </>
        ) : (
          <div className="mt-8">
            <EmptyState
              title="No companies found"
              description="Try adjusting your company filter."
            />
          </div>
        )}
      </section>
    </PublicShell>
  );
}

export default function PublicCompaniesPage() {
  return (
    <Suspense
      fallback={
        <PublicShell>
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12">
            <Skeleton className="h-10 w-64 mb-6" />
            <Skeleton className="h-40 w-full rounded-[var(--radius-lg)]" />
          </div>
        </PublicShell>
      }
    >
      <PublicCompaniesInner />
    </Suspense>
  );
}
