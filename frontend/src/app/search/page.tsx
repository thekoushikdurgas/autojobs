"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import {
  ArrowUpRight,
  Briefcase,
  Building2,
  Search,
  Sparkles,
} from "lucide-react";
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner } from "@/components/ui/primitives";
import { publicApi, type PublicSearchResponse } from "@/lib/public-api";

type SearchTab = "all" | "jobs" | "companies" | "titles";

function SearchPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";
  const initialType = (searchParams.get("type") as SearchTab) || "all";
  const initialWorkMode = searchParams.get("work_mode") || "";

  const [inputQ, setInputQ] = useState(initialQ);
  const [activeType, setActiveType] = useState<SearchTab>(
    ["all", "jobs", "companies", "titles"].includes(initialType) ? initialType : "all"
  );
  const [workMode, setWorkMode] = useState(initialWorkMode);
  const [data, setData] = useState<PublicSearchResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const runSearch = useCallback(
    async (q: string, type: SearchTab, mode: string) => {
      setLoading(true);
      setError(null);
      try {
        const res = await publicApi.search({
          q: q.trim() || undefined,
          type,
          work_mode: mode || undefined,
          limit: 24,
        });
        setData(res);
      } catch {
        setData(null);
        setError("Could not load search results. Please try again.");
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    const q = searchParams.get("q") || "";
    const t = (searchParams.get("type") as SearchTab) || "all";
    const m = searchParams.get("work_mode") || "";
    setInputQ(q);
    setActiveType(["all", "jobs", "companies", "titles"].includes(t) ? t : "all");
    setWorkMode(m);
    void runSearch(q, ["all", "jobs", "companies", "titles"].includes(t) ? t : "all", m);
  }, [searchParams, runSearch]);

  function updateUrl(q: string, type: SearchTab, mode: string) {
    const sp = new URLSearchParams();
    if (q.trim()) sp.set("q", q.trim());
    if (type !== "all") sp.set("type", type);
    if (mode) sp.set("work_mode", mode);
    const qs = sp.toString();
    router.push(qs ? `/search?${qs}` : "/search");
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    updateUrl(inputQ, activeType, workMode);
  }

  const jobsTotal = data?.jobs.total ?? 0;
  const companiesTotal = data?.companies.total ?? 0;
  const titlesTotal = data?.titles.total ?? 0;

  return (
    <PublicShell showHeaderSearch={false} initialQuery={inputQ}>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <div className="max-w-3xl">
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-[-0.02em] text-[var(--ink)]">
            Search jobs, companies &amp; job titles
          </h1>
          <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">
            Explore all open roles, tracked hiring companies, and normalized job titles across InfraHireJobs.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="mt-6 bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] shadow-[var(--shadow-card)] p-1.5 flex flex-col sm:flex-row items-stretch sm:items-center gap-1.5"
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              value={inputQ}
              onChange={(e) => setInputQ(e.target.value)}
              placeholder="Search by job title, company name, skill, or keyword..."
              aria-label="Search query"
              className="w-full h-10 pl-10 pr-4 text-sm bg-transparent text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:outline-none"
            />
          </div>

          <div className="sm:border-l sm:border-[var(--border)] sm:pl-1.5 flex items-center">
            <select
              value={workMode}
              onChange={(e) => {
                const nextMode = e.target.value;
                setWorkMode(nextMode);
                updateUrl(inputQ, activeType, nextMode);
              }}
              aria-label="Work mode filter"
              className="w-full sm:w-auto h-10 px-3 text-sm rounded-[var(--radius-md)] bg-transparent text-[var(--ink)] focus:outline-none cursor-pointer"
            >
              <option value="">All work modes</option>
              <option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option>
              <option value="onsite">Onsite</option>
            </select>
          </div>

          <Button type="submit" variant="primary" className="h-10 px-5 shrink-0">
            <Search className="w-4 h-4" />
            Search
          </Button>
        </form>

        {/* Category Tabs */}
        <div className="mt-5 flex flex-wrap items-center gap-2">
          {(
            [
              { id: "all", label: "All results" },
              { id: "jobs", label: `Jobs (${jobsTotal.toLocaleString()})` },
              { id: "companies", label: `Companies (${companiesTotal.toLocaleString()})` },
              { id: "titles", label: `Job Titles (${titlesTotal.toLocaleString()})` },
            ] as const
          ).map((tab) => {
            const active = activeType === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setActiveType(tab.id);
                  updateUrl(inputQ, tab.id, workMode);
                }}
                className={`px-3.5 py-1.5 rounded-full text-xs font-medium tabular-nums transition-colors cursor-pointer ${
                  active
                    ? "bg-[var(--signal)] text-white shadow-[var(--shadow-xs)]"
                    : "bg-[var(--surface)] text-[var(--ink-secondary)] border border-[var(--border)] hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {error && (
          <div className="mt-6">
            <StatusBanner tone="danger">{error}</StatusBanner>
          </div>
        )}

        {loading ? (
          <div
            className={`mt-8 grid grid-cols-1 md:grid-cols-2 ${
              activeType === "jobs" ? "" : "lg:grid-cols-3"
            } gap-4`}
          >
            {[...Array(6)].map((_, i) => (
              <Skeleton key={i} className="h-36 rounded-[var(--radius-lg)]" />
            ))}
          </div>
        ) : (
          <div className="mt-8 space-y-10">
            {/* Companies Section */}
            {(activeType === "all" || activeType === "companies") && (
              <section>
                <div className="flex items-center justify-between gap-2 mb-4">
                  <h2 className="text-lg font-semibold text-[var(--ink)] flex items-center gap-2">
                    <Building2 className="w-4 h-4 text-[var(--signal)]" />
                    Companies ({companiesTotal.toLocaleString()})
                  </h2>
                  {activeType === "all" && companiesTotal > 0 && (
                    <Link
                      href="/browse/companies"
                      className="text-xs font-medium text-[var(--signal)] hover:underline"
                    >
                      View all companies →
                    </Link>
                  )}
                </div>

                {data && data.companies.items.length > 0 ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                    {data.companies.items.map((company) => (
                      <div
                        key={company.id}
                        className="bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] p-4 shadow-[var(--shadow-card)] hover:border-[var(--border-strong)] hover:shadow-[var(--shadow-elevated)] transition-all duration-150 flex flex-col justify-between gap-3"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex items-center gap-3 min-w-0">
                            <span
                              aria-hidden="true"
                              className="w-10 h-10 rounded-[var(--radius-md)] bg-[var(--surface-subtle)] border border-[var(--border)] flex items-center justify-center text-sm font-semibold text-[var(--ink)] shrink-0"
                            >
                              {company.name.slice(0, 1).toUpperCase()}
                            </span>
                            <div className="min-w-0">
                              <Link
                                href={`/browse/companies/${encodeURIComponent(company.slug)}`}
                                className="text-[15px] font-semibold text-[var(--ink)] hover:text-[var(--signal)] truncate block"
                              >
                                {company.name}
                              </Link>
                              <span className="inline-block mt-1 px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--signal-soft)] text-[var(--signal)] text-[11px] font-medium tabular-nums">
                                {company.open_jobs_count} open role
                                {company.open_jobs_count === 1 ? "" : "s"}
                              </span>
                            </div>
                          </div>
                          <a
                            href={company.careers_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            aria-label={`${company.name} careers portal`}
                            className="p-1.5 rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-subtle)] shrink-0"
                          >
                            <ArrowUpRight className="w-4 h-4" />
                          </a>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No matching companies"
                    description="Try a different company name or clear your search filter."
                  />
                )}
              </section>
            )}

            {/* Job Titles Section */}
            {(activeType === "all" || activeType === "titles") && (
              <section>
                <div className="flex items-center justify-between gap-2 mb-4">
                  <h2 className="text-lg font-semibold text-[var(--ink)] flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-[var(--signal)]" />
                    Job Titles ({titlesTotal.toLocaleString()})
                  </h2>
                  {activeType === "all" && titlesTotal > 0 && (
                    <Link
                      href="/browse/titles"
                      className="text-xs font-medium text-[var(--signal)] hover:underline"
                    >
                      View all job titles →
                    </Link>
                  )}
                </div>

                {data && data.titles.items.length > 0 ? (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                    {data.titles.items.map((item) => (
                      <Link
                        key={item.slug}
                        href={`/browse/titles/${encodeURIComponent(item.slug)}`}
                        className="bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] p-4 shadow-[var(--shadow-card)] hover:border-[var(--border-strong)] hover:shadow-[var(--shadow-elevated)] transition-all duration-150 flex flex-col justify-between gap-3 group"
                      >
                        <div>
                          <div className="text-[15px] font-semibold text-[var(--ink)] group-hover:text-[var(--signal)] transition-colors line-clamp-1">
                            {item.title}
                          </div>
                          <div className="mt-1 text-xs text-[var(--ink-muted)] tabular-nums">
                            Across {item.company_count} compan
                            {item.company_count === 1 ? "y" : "ies"}
                          </div>
                        </div>
                        <div className="pt-2.5 border-t border-[var(--border)] flex items-center justify-between text-xs">
                          <span className="font-medium text-[var(--signal)] tabular-nums">
                            {item.open_jobs_count} open role{item.open_jobs_count === 1 ? "" : "s"}
                          </span>
                          <span className="text-[var(--ink-secondary)] group-hover:text-[var(--ink)] transition-colors">
                            Explore →
                          </span>
                        </div>
                      </Link>
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No matching job titles"
                    description="Try searching a broader role title such as Engineer or Architect."
                  />
                )}
              </section>
            )}

            {/* Jobs Section */}
            {(activeType === "all" || activeType === "jobs") && (
              <section>
                <div className="flex items-center justify-between gap-2 mb-4">
                  <h2 className="text-lg font-semibold text-[var(--ink)] flex items-center gap-2">
                    <Briefcase className="w-4 h-4 text-[var(--signal)]" />
                    Jobs ({jobsTotal.toLocaleString()})
                  </h2>
                  {activeType === "all" && jobsTotal > 0 && (
                    <Link
                      href="/browse/jobs"
                      className="text-xs font-medium text-[var(--signal)] hover:underline"
                    >
                      View all jobs →
                    </Link>
                  )}
                </div>

                {data && data.jobs.items.length > 0 ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {data.jobs.items.map((job) => (
                      <PublicJobCard key={job.id} job={job} />
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No matching jobs"
                    description="Try adjusting your keywords or work mode filter."
                  />
                )}
              </section>
            )}
          </div>
        )}
      </section>
    </PublicShell>
  );
}

export default function SearchPage() {
  return (
    <Suspense
      fallback={
        <PublicShell showHeaderSearch={false}>
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12">
            <Skeleton className="h-10 w-64 mb-6" />
            <Skeleton className="h-40 w-full rounded-[var(--radius-lg)]" />
          </div>
        </PublicShell>
      }
    >
      <SearchPageInner />
    </Suspense>
  );
}
