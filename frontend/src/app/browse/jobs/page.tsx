"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Search } from "lucide-react";
import { PaginationControls } from "@/components/public/PaginationControls";
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner } from "@/components/ui/primitives";
import { publicApi, type PublicJobItem } from "@/lib/public-api";

const PAGE_SIZE = 48;

function PublicJobsListInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";
  const initialMode = searchParams.get("work_mode") || "";
  const currentPage = Math.max(1, Number(searchParams.get("page") || "1") || 1);

  const [q, setQ] = useState(initialQ);
  const [workMode, setWorkMode] = useState(initialMode);
  const [jobs, setJobs] = useState<PublicJobItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async (query: string, mode: string, pageNum: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await publicApi.listJobs({
        q: query.trim() || undefined,
        work_mode: mode || undefined,
        limit: PAGE_SIZE,
        offset: (pageNum - 1) * PAGE_SIZE,
      });
      setJobs(res.items);
      setTotal(res.total);
    } catch {
      setError("Could not load public jobs. Please try again.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const query = searchParams.get("q") || "";
    const mode = searchParams.get("work_mode") || "";
    const pageNum = Math.max(1, Number(searchParams.get("page") || "1") || 1);
    setQ(query);
    setWorkMode(mode);
    void loadJobs(query, mode, pageNum);
  }, [searchParams, loadJobs]);

  function buildHref(nextQ: string, nextMode: string, targetPage = 1) {
    const sp = new URLSearchParams();
    if (nextQ.trim()) sp.set("q", nextQ.trim());
    if (nextMode) sp.set("work_mode", nextMode);
    if (targetPage > 1) sp.set("page", String(targetPage));
    const qs = sp.toString();
    return qs ? `/browse/jobs?${qs}` : "/browse/jobs";
  }

  function applyFilters(nextQ: string, nextMode: string) {
    router.push(buildHref(nextQ, nextMode, 1));
  }

  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
          <div>
            <h1 className="text-2xl sm:text-3xl font-semibold tracking-[-0.02em] text-[var(--ink)] tabular-nums">
              All Open Jobs ({total.toLocaleString()})
            </h1>
            <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">
              Publicly tracked openings across all monitored company career pages.
            </p>
          </div>
          <span className="text-xs font-mono text-[var(--ink-muted)] shrink-0">
            Verified infrastructure roles
          </span>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            applyFilters(q, workMode);
          }}
          className="mt-6 bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] shadow-[var(--shadow-card)] p-1.5 flex flex-col sm:flex-row items-stretch sm:items-center gap-1.5"
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter jobs by title, company, or keyword..."
              aria-label="Filter jobs"
              className="w-full h-10 pl-10 pr-4 text-sm bg-transparent text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:outline-none"
            />
          </div>
          <div className="sm:border-l sm:border-[var(--border)] sm:pl-1.5 flex items-center">
            <select
              value={workMode}
              onChange={(e) => {
                const nextMode = e.target.value;
                setWorkMode(nextMode);
                applyFilters(q, nextMode);
              }}
              aria-label="Filter by work mode"
              className="w-full sm:w-auto h-10 px-3 text-sm rounded-[var(--radius-md)] bg-transparent text-[var(--ink)] focus:outline-none cursor-pointer"
            >
              <option value="">All work modes</option>
              <option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option>
              <option value="onsite">Onsite</option>
            </select>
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
          <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-4">
            {[...Array(6)].map((_, i) => (
              <Skeleton key={i} className="h-40 rounded-[var(--radius-lg)]" />
            ))}
          </div>
        ) : jobs.length > 0 ? (
          <>
            <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-4">
              {jobs.map((job) => (
                <PublicJobCard key={job.id} job={job} />
              ))}
            </div>
            <PaginationControls
              total={total}
              limit={PAGE_SIZE}
              page={currentPage}
              buildHref={(p) => buildHref(q, workMode, p)}
            />
          </>
        ) : (
          <div className="mt-8">
            <EmptyState
              title="No jobs found"
              description="Try clearing your search filter or checking back after the next monitoring cycle."
            />
          </div>
        )}
      </section>
    </PublicShell>
  );
}

export default function PublicJobsPage() {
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
      <PublicJobsListInner />
    </Suspense>
  );
}
