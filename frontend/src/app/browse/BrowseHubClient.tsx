"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Briefcase,
  Building2,
  Search,
  Sparkles,
} from "lucide-react";
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Skeleton, StatusBanner } from "@/components/ui/primitives";
import {
  publicApi,
  type PublicJobItem,
  type PublicTitleItem,
} from "@/lib/public-api";

export default function BrowseHubClient() {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [jobsTotal, setJobsTotal] = useState<number | null>(null);
  const [companiesTotal, setCompaniesTotal] = useState<number | null>(null);
  const [titlesTotal, setTitlesTotal] = useState<number | null>(null);
  const [featuredJobs, setFeaturedJobs] = useState<PublicJobItem[]>([]);
  const [popularTitles, setPopularTitles] = useState<PublicTitleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    Promise.all([
      publicApi.listJobs({ status: "open", limit: 6, offset: 0 }),
      publicApi.listCompanies({ limit: 1, offset: 0 }),
      publicApi.listTitles({ limit: 3, offset: 0 }),
    ])
      .then(([jobsRes, companiesRes, titlesRes]) => {
        if (cancelled) return;
        setJobsTotal(jobsRes.total);
        setFeaturedJobs(jobsRes.items);
        setCompaniesTotal(companiesRes.total);
        setTitlesTotal(titlesRes.total);
        setPopularTitles(titlesRes.items);
      })
      .catch(() => {
        if (!cancelled) {
          setError("Could not load live catalog data. Please refresh to try again.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    router.push(trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search");
  }

  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-12 sm:py-16 space-y-12">
        {/* Hero & Unified Search */}
        <div className="max-w-3xl mx-auto text-center space-y-5">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[var(--signal-soft)] border border-[var(--signal-border)] text-xs font-medium text-[var(--signal)]">
            <Sparkles className="w-3.5 h-3.5" />
            Real-time ATS-indexed catalog
          </div>
          <h1 className="text-3xl sm:text-4xl font-semibold tracking-[-0.025em] text-[var(--ink)]">
            Browse Live Infrastructure &amp; Engineering Roles
          </h1>
          <p className="text-sm sm:text-base text-[var(--ink-secondary)] leading-relaxed">
            Explore verified open roles, tracked engineering organizations, and normalized job
            titles polled directly from company career pages.
          </p>

          <form
            onSubmit={handleSearch}
            className="mt-4 flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 max-w-2xl mx-auto"
          >
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search jobs, companies, or job titles..."
                aria-label="Search jobs, companies, or job titles"
                className="w-full h-11 pl-10 pr-4 rounded-[var(--radius-md)] bg-[var(--surface)] border border-[var(--border-strong)] text-sm text-[var(--ink)] placeholder:text-[var(--ink-muted)] shadow-[var(--shadow-xs)] focus:outline-none focus:border-[var(--signal)]"
              />
            </div>
            <button
              type="submit"
              className="h-11 px-5 rounded-[var(--radius-md)] bg-[var(--signal)] hover:bg-[var(--signal-hover)] text-white text-sm font-semibold transition-colors cursor-pointer shrink-0"
            >
              Search
            </button>
          </form>
        </div>

        {error && <StatusBanner tone="danger">{error}</StatusBanner>}

        {/* Three Primary Directory Entry Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {/* Open Jobs */}
          <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] p-6 flex flex-col justify-between gap-5">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
                  <Briefcase className="w-4 h-4" />
                  Open Jobs
                </span>
                <span className="font-mono text-lg font-semibold text-[var(--ink)] tabular-nums">
                  {jobsTotal !== null ? jobsTotal.toLocaleString() : "—"}
                </span>
              </div>
              <p className="text-xs text-[var(--ink-secondary)] leading-relaxed">
                Live roles indexed directly from Greenhouse, Lever, Ashby, Workday, and custom
                career boards.
              </p>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {["remote", "hybrid", "onsite"].map((mode) => (
                  <Link
                    key={mode}
                    href={`/browse/jobs?work_mode=${mode}`}
                    className="px-2.5 py-0.5 rounded-full text-[11px] font-medium capitalize bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)] hover:border-[var(--signal-border)] hover:text-[var(--signal)] transition-colors"
                  >
                    {mode}
                  </Link>
                ))}
              </div>
            </div>
            <Link
              href="/browse/jobs"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--signal)] hover:underline"
            >
              Browse all jobs
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {/* Tracked Companies */}
          <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] p-6 flex flex-col justify-between gap-5">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
                  <Building2 className="w-4 h-4" />
                  Tracked Companies
                </span>
                <span className="font-mono text-lg font-semibold text-[var(--ink)] tabular-nums">
                  {companiesTotal !== null ? companiesTotal.toLocaleString() : "—"}
                </span>
              </div>
              <p className="text-xs text-[var(--ink-secondary)] leading-relaxed">
                Engineering organizations continuously monitored for new openings and role updates.
              </p>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {["Greenhouse", "Lever", "Ashby", "Workday"].map((ats) => (
                  <span
                    key={ats}
                    className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)]"
                  >
                    {ats}
                  </span>
                ))}
              </div>
            </div>
            <Link
              href="/browse/companies"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--signal)] hover:underline"
            >
              Explore companies
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {/* Job Titles */}
          <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] p-6 flex flex-col justify-between gap-5">
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <span className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
                  <Sparkles className="w-4 h-4" />
                  Job Titles
                </span>
                <span className="font-mono text-lg font-semibold text-[var(--ink)] tabular-nums">
                  {titlesTotal !== null ? titlesTotal.toLocaleString() : "—"}
                </span>
              </div>
              <p className="text-xs text-[var(--ink-secondary)] leading-relaxed">
                Normalized role directories grouped across companies with shared skills and work
                modes.
              </p>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {popularTitles.slice(0, 3).map((t) => (
                  <Link
                    key={t.slug}
                    href={`/browse/titles/${encodeURIComponent(t.slug)}`}
                    className="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal)] hover:underline truncate max-w-[190px]"
                  >
                    {t.title}
                  </Link>
                ))}
              </div>
            </div>
            <Link
              href="/browse/titles"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--signal)] hover:underline"
            >
              View job titles
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        {/* Featured Open Roles */}
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold tracking-[-0.015em] text-[var(--ink)]">
              Featured Open Roles
            </h2>
            <Link
              href="/browse/jobs"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--signal)] hover:underline tabular-nums"
            >
              {jobsTotal !== null ? `View all ${jobsTotal.toLocaleString()} jobs` : "View all jobs"}
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {loading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-44 rounded-[var(--radius-lg)]" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {featuredJobs.map((job) => (
                <PublicJobCard key={job.id} job={job} />
              ))}
            </div>
          )}
        </div>
      </section>
    </PublicShell>
  );
}
