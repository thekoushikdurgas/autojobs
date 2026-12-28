"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, Building2, Sparkles } from "lucide-react";
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, EmptyState, Skeleton, StatusBanner } from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { publicApi, type PublicTitleDetail } from "@/lib/public-api";

export default function PublicTitleDetailPage() {
  const params = useParams<{ slug: string }>();
  const slug = params?.slug || "";
  const [data, setData] = useState<PublicTitleDetail | null>(null);
  const [selectedWorkMode, setSelectedWorkMode] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; canRetry: boolean } | null>(null);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    if (!slug) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    publicApi
      .getTitle(slug, "open")
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) {
          const isNotFound = err instanceof ApiError && err.status === 404;
          setError({
            message: isNotFound
              ? "Job title could not be found."
              : "Could not load job title details. Please try again.",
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
          href="/browse/titles"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)] mb-6"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to all job titles
        </Link>

        {loading ? (
          <div className="space-y-4">
            <Skeleton className="h-28 w-full rounded-[var(--radius-lg)]" />
            <Skeleton className="h-48 w-full rounded-[var(--radius-lg)]" />
          </div>
        ) : error || !data ? (
          <StatusBanner tone="danger">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>{error?.message || "Job title not found."}</span>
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
                    "@type": "CollectionPage",
                    name: `${data.title} Jobs`,
                    description: `${data.open_jobs_count} open ${data.title} roles across ${data.company_count} companies.`,
                    url: `https://infrahirejobs.co/browse/titles/${encodeURIComponent(data.slug)}`,
                  },
                  {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    itemListElement: [
                      { "@type": "ListItem", position: 1, name: "Home", item: "https://infrahirejobs.co/" },
                      { "@type": "ListItem", position: 2, name: "Job Titles", item: "https://infrahirejobs.co/browse/titles" },
                      { "@type": "ListItem", position: 3, name: data.title, item: `https://infrahirejobs.co/browse/titles/${encodeURIComponent(data.slug)}` },
                    ],
                  },
                ]),
              }}
            />
            <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] p-6 sm:p-8 space-y-5">
              <div>
                <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
                  <Sparkles className="w-4 h-4" />
                  Job Title Overview
                </div>
                <h1 className="mt-1.5 text-2xl sm:text-3xl font-semibold tracking-[-0.02em] text-[var(--ink)]">
                  {data.title}
                </h1>
                <p className="mt-1 text-sm text-[var(--ink-secondary)] tabular-nums">
                  {data.open_jobs_count} open role{data.open_jobs_count === 1 ? "" : "s"} across{" "}
                  {data.company_count} compan{data.company_count === 1 ? "y" : "ies"}
                </p>
              </div>

              {data.top_skills.length > 0 && (
                <div>
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2">
                    Commonly requested skills
                  </h2>
                  <div className="flex flex-wrap gap-1.5">
                    {data.top_skills.map((skill) => (
                      <span
                        key={skill}
                        className="px-2.5 py-1 rounded-[var(--radius-sm)] bg-[var(--signal-soft)] border border-[var(--signal-border)] text-xs text-[var(--signal)] font-medium"
                      >
                        {skill}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {data.companies.length > 0 && (
                <div>
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2">
                    Companies hiring for {data.title}
                  </h2>
                  <div className="flex flex-wrap gap-2">
                    {data.companies.map((c) => (
                      <Link
                        key={c.id}
                        href={`/browse/companies/${encodeURIComponent(c.slug)}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[var(--surface-subtle)] text-xs font-medium text-[var(--ink-secondary)] hover:text-[var(--signal)] transition-colors"
                      >
                        <Building2 className="w-3.5 h-3.5" />
                        {c.name} ({c.open_jobs_count})
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <section>
              <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                <h2 className="text-lg font-semibold text-[var(--ink)] tabular-nums">
                  Open {data.title} positions (
                  {selectedWorkMode === "all"
                    ? data.jobs.length
                    : data.jobs.filter((j) => j.work_mode === selectedWorkMode).length}
                  )
                </h2>
                {data.work_modes && data.work_modes.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => setSelectedWorkMode("all")}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer ${
                        selectedWorkMode === "all"
                          ? "bg-[var(--signal)] text-white"
                          : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] hover:text-[var(--ink)]"
                      }`}
                    >
                      All ({data.jobs.length})
                    </button>
                    {data.work_modes.map((wm) => (
                      <button
                        key={wm.mode}
                        type="button"
                        onClick={() => setSelectedWorkMode(wm.mode)}
                        className={`px-2.5 py-1 rounded-full text-xs font-medium capitalize transition-colors cursor-pointer ${
                          selectedWorkMode === wm.mode
                            ? "bg-[var(--signal)] text-white"
                            : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] hover:text-[var(--ink)]"
                        }`}
                      >
                        {wm.mode} ({wm.count})
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {(() => {
                const filteredJobs =
                  selectedWorkMode === "all"
                    ? data.jobs
                    : data.jobs.filter((j) => j.work_mode === selectedWorkMode);
                return filteredJobs.length > 0 ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {filteredJobs.map((job) => (
                      <PublicJobCard key={job.id} job={job} hideSimilarRoles />
                    ))}
                  </div>
                ) : (
                  <EmptyState
                    title="No open roles for this work mode"
                    description="Try selecting All work modes or browse all open jobs."
                  />
                );
              })()}
            </section>
          </div>
        )}
      </section>
    </PublicShell>
  );
}
