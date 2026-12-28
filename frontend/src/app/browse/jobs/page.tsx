"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { Search } from "lucide-react";
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner } from "@/components/ui/primitives";
import { publicApi, type PublicJobItem } from "@/lib/public-api";

function PublicJobsListInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";
  const initialMode = searchParams.get("work_mode") || "";

  const [q, setQ] = useState(initialQ);
  const [workMode, setWorkMode] = useState(initialMode);
  const [jobs, setJobs] = useState<PublicJobItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async (query: string, mode: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await publicApi.listJobs({
        q: query.trim() || undefined,
        work_mode: mode || undefined,
        limit: 48,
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
    setQ(query);
    setWorkMode(mode);
    void loadJobs(query, mode);
  }, [searchParams, loadJobs]);

  function applyFilters(nextQ: string, nextMode: string) {
    const sp = new URLSearchParams();
    if (nextQ.trim()) sp.set("q", nextQ.trim());
    if (nextMode) sp.set("work_mode", nextMode);
    const qs = sp.toString();
    router.push(qs ? `/browse/jobs?${qs}` : "/browse/jobs");
  }

  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
          <div>
            <h1 className="text-2xl sm:text-3xl font-semibold text-[var(--ink)]">
              All Open Jobs ({total})
            </h1>
            <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">
              Publicly tracked openings across all monitored company career pages.
            </p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            applyFilters(q, workMode);
          }}
          className="mt-6 flex flex-col sm:flex-row gap-2.5"
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Filter jobs by title, company, or keyword..."
              className="w-full h-10 pl-10 pr-4 text-sm rounded-[var(--radius-md)] bg-[var(--surface)] border border-[var(--border-strong)] text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--signal)]"
            />
          </div>
          <select
            value={workMode}
            onChange={(e) => {
              const nextMode = e.target.value;
              setWorkMode(nextMode);
              applyFilters(q, nextMode);
            }}
            aria-label="Filter by work mode"
            className="h-10 px-3 text-sm rounded-[var(--radius-md)] bg-[var(--surface)] border border-[var(--border-strong)] text-[var(--ink)]"
          >
            <option value="">All work modes</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">Onsite</option>
          </select>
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
          <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-4">
            {[...Array(6)].map((_, i) => (
              <Skeleton key={i} className="h-40 rounded-[var(--radius-lg)]" />
            ))}
          </div>
        ) : jobs.length > 0 ? (
          <div className="mt-8 grid grid-cols-1 md:grid-cols-2 gap-4">
            {jobs.map((job) => (
              <PublicJobCard key={job.id} job={job} />
            ))}
          </div>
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
