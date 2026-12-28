"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { ArrowUpRight, Search } from "lucide-react";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner } from "@/components/ui/primitives";
import { publicApi, type PublicCompanyItem } from "@/lib/public-api";

function PublicCompaniesInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";

  const [q, setQ] = useState(initialQ);
  const [companies, setCompanies] = useState<PublicCompanyItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCompanies = useCallback(async (query: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await publicApi.listCompanies({
        q: query.trim() || undefined,
        limit: 120,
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
    setQ(query);
    void loadCompanies(query);
  }, [searchParams, loadCompanies]);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = q.trim();
    router.push(trimmed ? `/browse/companies?q=${encodeURIComponent(trimmed)}` : "/browse/companies");
  }

  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <h1 className="text-2xl sm:text-3xl font-semibold text-[var(--ink)]">
          Hiring Companies ({total})
        </h1>
        <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">
          Browse every tracked company, inspect open roles, or visit their official careers portal.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 flex flex-col sm:flex-row gap-2.5 max-w-xl">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter companies by name..."
              className="w-full h-10 pl-10 pr-4 text-sm rounded-[var(--radius-md)] bg-[var(--surface)] border border-[var(--border-strong)] text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--signal)]"
            />
          </div>
          <Button type="submit" variant="primary" className="h-10 px-4">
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
          <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {companies.map((co) => (
              <div
                key={co.id}
                className="bg-[var(--surface)] rounded-[var(--radius-lg)] p-5 shadow-[var(--shadow-card)] flex flex-col justify-between gap-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <Link
                      href={`/browse/companies/${encodeURIComponent(co.slug)}`}
                      className="text-base font-semibold text-[var(--ink)] hover:text-[var(--signal)] truncate block"
                    >
                      {co.name}
                    </Link>
                    <p className="text-xs text-[var(--ink-muted)] mt-1">
                      {co.open_jobs_count} open role{co.open_jobs_count === 1 ? "" : "s"} •{" "}
                      {co.total_jobs_count} tracked
                    </p>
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

                <div className="pt-2 border-t border-[var(--border)] flex items-center justify-between text-xs">
                  <Link
                    href={`/browse/companies/${encodeURIComponent(co.slug)}`}
                    className="font-medium text-[var(--signal)] hover:underline"
                  >
                    View company jobs →
                  </Link>
                </div>
              </div>
            ))}
          </div>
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
