"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Search } from "lucide-react";
import { PaginationControls } from "@/components/public/PaginationControls";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner } from "@/components/ui/primitives";
import { publicApi, type PublicTitleItem } from "@/lib/public-api";

const PAGE_SIZE = 60;

function PublicTitlesInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";
  const currentPage = Math.max(1, Number(searchParams.get("page") || "1") || 1);

  const [q, setQ] = useState(initialQ);
  const [titles, setTitles] = useState<PublicTitleItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadTitles = useCallback(async (query: string, pageNum: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await publicApi.listTitles({
        q: query.trim() || undefined,
        limit: PAGE_SIZE,
        offset: (pageNum - 1) * PAGE_SIZE,
      });
      setTitles(res.items);
      setTotal(res.total);
    } catch {
      setError("Could not load job titles directory.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const query = searchParams.get("q") || "";
    const pageNum = Math.max(1, Number(searchParams.get("page") || "1") || 1);
    setQ(query);
    void loadTitles(query, pageNum);
  }, [searchParams, loadTitles]);

  function buildHref(nextQ: string, targetPage = 1) {
    const sp = new URLSearchParams();
    if (nextQ.trim()) sp.set("q", nextQ.trim());
    if (targetPage > 1) sp.set("page", String(targetPage));
    const qs = sp.toString();
    return qs ? `/browse/titles?${qs}` : "/browse/titles";
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    router.push(buildHref(q, 1));
  }

  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <h1 className="text-2xl sm:text-3xl font-semibold text-[var(--ink)]">
          Job Titles ({total})
        </h1>
        <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">
          Explore every open role title, see how many companies are hiring, and jump into matching jobs.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 flex flex-col sm:flex-row gap-2.5 max-w-xl">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter job titles (e.g. Platform Engineer, Staff)..."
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
        ) : titles.length > 0 ? (
          <>
            <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {titles.map((item) => (
                <Link
                  key={item.slug}
                  href={`/browse/titles/${encodeURIComponent(item.slug)}`}
                  className="bg-[var(--surface)] rounded-[var(--radius-lg)] p-5 shadow-[var(--shadow-card)] hover:shadow-[var(--shadow-elevated)] transition-shadow flex flex-col justify-between gap-3"
                >
                  <div>
                    <h2 className="text-base font-semibold text-[var(--ink)] line-clamp-2">
                      {item.title}
                    </h2>
                    <p className="text-xs text-[var(--ink-muted)] mt-1">
                      {item.open_jobs_count} open role{item.open_jobs_count === 1 ? "" : "s"} •{" "}
                      {item.company_count} compan{item.company_count === 1 ? "y" : "ies"}
                    </p>
                  </div>
                  {item.companies.length > 0 && (
                    <div className="text-xs text-[var(--ink-secondary)] truncate">
                      {item.companies.map((c) => c.name).join(", ")}
                    </div>
                  )}
                </Link>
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
              title="No job titles found"
              description="Try clearing your filter or searching for another title."
            />
          </div>
        )}
      </section>
    </PublicShell>
  );
}

export default function PublicTitlesPage() {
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
      <PublicTitlesInner />
    </Suspense>
  );
}
