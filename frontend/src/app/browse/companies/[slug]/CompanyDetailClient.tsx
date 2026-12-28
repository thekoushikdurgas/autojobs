"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, ArrowUpRight, Building2 } from "lucide-react";
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner, buttonClasses } from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { publicApi, type PublicCompanyDetail } from "@/lib/public-api";

const INITIAL_TITLES_LIMIT = 16;

export default function PublicCompanyDetailPage() {
  const params = useParams<{ slug: string }>();
  const slug = params?.slug || "";
  const [data, setData] = useState<PublicCompanyDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; canRetry: boolean } | null>(null);
  const [retryKey, setRetryKey] = useState(0);
  const [showAllTitles, setShowAllTitles] = useState(false);

  useEffect(() => {
    setShowAllTitles(false);
  }, [slug]);

  useEffect(() => {
    if (!slug) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    publicApi
      .getCompany(slug, "open")
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) {
          const isNotFound = err instanceof ApiError && err.status === 404;
          setError({
            message: isNotFound
              ? "Company could not be found."
              : "Could not load company details. Please try again.",
            canRetry: !isNotFound,
          });
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [slug, retryKey]);

  return (
    <PublicShell>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <Link
          href="/browse/companies"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)] mb-6"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to all companies
        </Link>

        {loading ? (
          <div className="space-y-4">
            <Skeleton className="h-24 w-full rounded-[var(--radius-lg)]" />
            <Skeleton className="h-48 w-full rounded-[var(--radius-lg)]" />
          </div>
        ) : error || !data ? (
          <StatusBanner tone="danger">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>{error?.message || "Company not found."}</span>
              {error?.canRetry && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setRetryKey((k) => k + 1)}
                >
                  Retry
                </Button>
              )}
            </div>
          </StatusBanner>
        ) : (
          <div className="space-y-8">
            <script
              type="application/ld+json"
              dangerouslySetInnerHTML={{
                __html: JSON.stringify([
                  {
                    "@context": "https://schema.org",
                    "@type": "Organization",
                    name: data.company.name,
                    url: `https://infrahirejobs.co/browse/companies/${encodeURIComponent(data.company.slug)}`,
                    sameAs: data.company.careers_url,
                  },
                  {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    itemListElement: [
                      { "@type": "ListItem", position: 1, name: "Home", item: "https://infrahirejobs.co/" },
                      { "@type": "ListItem", position: 2, name: "Companies", item: "https://infrahirejobs.co/browse/companies" },
                      { "@type": "ListItem", position: 3, name: data.company.name, item: `https://infrahirejobs.co/browse/companies/${encodeURIComponent(data.company.slug)}` },
                    ],
                  },
                ]),
              }}
            />
            <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] shadow-[var(--shadow-card)] p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
              <div className="flex items-start gap-4">
                <span
                  aria-hidden="true"
                  className="hidden sm:flex w-12 h-12 rounded-[var(--radius-md)] bg-[var(--surface-subtle)] border border-[var(--border)] items-center justify-center text-lg font-semibold text-[var(--ink)] shrink-0"
                >
                  {data.company.name.slice(0, 1).toUpperCase()}
                </span>
                <div>
                  <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
                    <Building2 className="w-4 h-4" />
                    Company Profile
                  </div>
                  <h1 className="mt-1.5 text-2xl sm:text-3xl font-semibold tracking-[-0.02em] text-[var(--ink)]">
                    {data.company.name}
                  </h1>
                  <p className="mt-1 text-sm text-[var(--ink-secondary)] tabular-nums">
                    {data.company.open_jobs_count} open role
                    {data.company.open_jobs_count === 1 ? "" : "s"} • {data.company.total_jobs_count}{" "}
                    total tracked
                  </p>
                </div>
              </div>
              <a
                href={data.company.careers_url}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonClasses("primary", "md")}
              >
                Official Careers Portal
                <ArrowUpRight className="w-4 h-4" />
              </a>
            </div>

            {data.titles.length > 0 && (
              <section>
                <h2 className="text-base font-semibold text-[var(--ink)] mb-3">
                  Job titles at {data.company.name} ({data.titles.length})
                </h2>
                <div className="flex flex-wrap gap-2">
                  {(showAllTitles ? data.titles : data.titles.slice(0, INITIAL_TITLES_LIMIT)).map(
                    (t) => (
                      <Link
                        key={t.slug}
                        href={`/browse/titles/${encodeURIComponent(t.slug)}`}
                        className="px-3 py-1.5 rounded-full bg-[var(--surface)] border border-[var(--border)] text-xs font-medium text-[var(--ink-secondary)] hover:border-[var(--signal)] hover:text-[var(--signal)] transition-colors"
                      >
                        {t.title} ({t.open_jobs_count})
                      </Link>
                    )
                  )}
                  {data.titles.length > INITIAL_TITLES_LIMIT && (
                    <button
                      type="button"
                      onClick={() => setShowAllTitles((v) => !v)}
                      className="px-3 py-1.5 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] text-xs font-medium text-[var(--signal)] hover:border-[var(--signal)] transition-colors cursor-pointer"
                    >
                      {showAllTitles ? "Show fewer" : `Show all ${data.titles.length} titles`}
                    </button>
                  )}
                </div>
              </section>
            )}

            <section>
              <div className="flex flex-wrap items-baseline justify-between gap-2 mb-4">
                <h2 className="text-lg font-semibold text-[var(--ink)]">
                  Open roles at {data.company.name} ({data.jobs.length})
                </h2>
                {data.company.open_jobs_count > data.jobs.length && (
                  <span className="text-xs text-[var(--ink-muted)] tabular-nums">
                    Showing latest {data.jobs.length.toLocaleString()} of{" "}
                    {data.company.open_jobs_count.toLocaleString()} open roles
                  </span>
                )}
              </div>
              {data.jobs.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {data.jobs.map((job) => (
                    <PublicJobCard key={job.id} job={job} />
                  ))}
                </div>
              ) : (
                <EmptyState
                  title="No open roles right now"
                  description="Check back after the next monitoring scan or visit their official careers portal."
                />
              )}
            </section>
          </div>
        )}
      </section>
    </PublicShell>
  );
}
