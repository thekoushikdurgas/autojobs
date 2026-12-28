"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  Briefcase,
  Building2,
  Lock,
  MapPin,
  Sparkles,
} from "lucide-react";
import { FormattedJobDescription } from "@/components/public/FormattedJobDescription";
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, Skeleton, StatusBanner, buttonClasses } from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatIST } from "@/lib/format";
import { extractTechSkills } from "@/lib/jd-parser";
import { publicApi, type PublicJobDetail } from "@/lib/public-api";

export default function PublicJobDetailPage() {
  const params = useParams<{ id: string }>();
  const jobId = params?.id || "";
  const { user } = useAuth();
  const [job, setJob] = useState<PublicJobDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; canRetry: boolean } | null>(null);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    publicApi
      .getJob(jobId)
      .then((res) => {
        if (!cancelled) setJob(res);
      })
      .catch((err) => {
        if (!cancelled) {
          const isNotFound = err instanceof ApiError && err.status === 404;
          setError({
            message: isNotFound
              ? "Job posting could not be found."
              : "Could not load job posting. Please try again.",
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
  }, [jobId, retryKey]);

  return (
    <PublicShell>
      <section className="max-w-5xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
        <Link
          href="/browse/jobs"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)] mb-6"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to all jobs
        </Link>

        {loading ? (
          <div className="space-y-4">
            <Skeleton className="h-12 w-2/3" />
            <Skeleton className="h-64 w-full rounded-[var(--radius-lg)]" />
          </div>
        ) : error || !job ? (
          <StatusBanner tone="danger">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span>{error?.message || "Job posting not found."}</span>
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
                    "@type": "JobPosting",
                    title: job.title,
                    description: job.description || `${job.title} at ${job.company_name}`,
                    datePosted: job.first_seen_at || undefined,
                    employmentType: job.employment_type || undefined,
                    hiringOrganization: {
                      "@type": "Organization",
                      name: job.company_name,
                      sameAs: job.company_careers_url || undefined,
                    },
                    jobLocationType: job.work_mode === "remote" ? "TELECOMMUTE" : undefined,
                    directApply: Boolean(job.apply_url),
                    url: `https://infrahirejobs.co/browse/jobs/${encodeURIComponent(job.slug || String(job.id))}`,
                  },
                  {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    itemListElement: [
                      { "@type": "ListItem", position: 1, name: "Home", item: "https://infrahirejobs.co/" },
                      { "@type": "ListItem", position: 2, name: "Jobs", item: "https://infrahirejobs.co/browse/jobs" },
                      { "@type": "ListItem", position: 3, name: job.title, item: `https://infrahirejobs.co/browse/jobs/${encodeURIComponent(job.slug || String(job.id))}` },
                    ],
                  },
                ]),
              }}
            />
            <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] shadow-[var(--shadow-card)] p-6 sm:p-8">
              <div className="space-y-4">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span
                    className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full font-medium capitalize ${
                      job.status === "open"
                        ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)]"
                        : "bg-[var(--surface-subtle)] text-[var(--ink-muted)] border border-[var(--border)]"
                    }`}
                  >
                    {job.status === "open" && (
                      <span className="w-1.5 h-1.5 rounded-full bg-[var(--status-ok)]" aria-hidden="true" />
                    )}
                    {job.status}
                  </span>
                  {job.work_mode && job.work_mode !== "unknown" && (
                    <span className="px-2.5 py-0.5 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)] capitalize">
                      {job.work_mode}
                    </span>
                  )}
                  {job.employment_type && (
                    <span className="px-2.5 py-0.5 rounded-full bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink-secondary)]">
                      {job.employment_type}
                    </span>
                  )}
                </div>

                <h1 className="text-2xl sm:text-3xl font-semibold tracking-[-0.02em] text-[var(--ink)]">
                  {job.title}
                </h1>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-[var(--ink-secondary)]">
                  <Link
                    href={`/browse/companies/${encodeURIComponent(job.company_slug)}`}
                    className="inline-flex items-center gap-1.5 font-semibold text-[var(--ink)] hover:text-[var(--signal)] underline decoration-[var(--border-strong)] underline-offset-4"
                  >
                    <Building2 className="w-4 h-4 text-[var(--ink-muted)]" />
                    {job.company_name}
                  </Link>
                  <Link
                    href={`/browse/titles/${encodeURIComponent(job.title_slug)}`}
                    className="inline-flex items-center gap-1.5 font-medium text-[var(--signal)] hover:underline"
                  >
                    <Briefcase className="w-4 h-4" />
                    All {job.title} roles
                  </Link>
                  {job.locations && job.locations.length > 0 && (
                    <span className="inline-flex items-center gap-1.5 text-[var(--ink-muted)]">
                      <MapPin className="w-4 h-4" />
                      {job.locations.join(" • ")}
                    </span>
                  )}
                </div>

                <div className="pt-1 flex flex-wrap items-center gap-2.5">
                  {(job.apply_url || job.job_url) && (
                    <a
                      href={job.apply_url || job.job_url || "#"}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={buttonClasses("primary", "md")}
                    >
                      Apply directly
                      <ArrowUpRight className="w-4 h-4" />
                    </a>
                  )}
                  <Link
                    href={user ? `/jobs/${job.id}` : "/login"}
                    className={buttonClasses("secondary", "md")}
                  >
                    {user ? <Sparkles className="w-4 h-4" /> : <Lock className="w-4 h-4" />}
                    {user ? "Check match & tailor" : "Sign in to match & tailor"}
                  </Link>
                </div>
              </div>

              {(job.required_skills.length > 0 ||
                job.preferred_skills.length > 0 ||
                extractTechSkills(job.description).length > 0 ||
                job.experience_text ||
                job.work_mode ||
                job.employment_type ||
                job.first_seen_at) && (
                <dl className="mt-6 pt-5 border-t border-[var(--border)] grid grid-cols-2 sm:grid-cols-4 gap-4">
                  <div>
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      Experience
                    </dt>
                    <dd className="mt-1 text-sm font-medium text-[var(--ink)]">
                      {job.experience_text ||
                        (job.experience_min_years !== null &&
                        job.experience_min_years !== undefined
                          ? job.experience_max_years
                            ? `${job.experience_min_years}–${job.experience_max_years} yrs`
                            : `${job.experience_min_years}+ yrs`
                          : "Not specified")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      Work Mode
                    </dt>
                    <dd className="mt-1 text-sm font-medium text-[var(--ink)] capitalize">
                      {job.work_mode && job.work_mode !== "unknown"
                        ? job.work_mode
                        : "Not specified"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      Employment Type
                    </dt>
                    <dd className="mt-1 text-sm font-medium text-[var(--ink)]">
                      {job.employment_type || "Not specified"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      First Seen
                    </dt>
                    <dd className="mt-1 text-sm font-medium text-[var(--ink)] font-mono tabular-nums">
                      {job.first_seen_at ? formatIST(job.first_seen_at) : "—"}
                    </dd>
                  </div>
                </dl>
              )}

              {(() => {
                const fallbackSkills =
                  job.required_skills.length > 0
                    ? []
                    : extractTechSkills(job.description);
                const primarySkills =
                  job.required_skills.length > 0
                    ? job.required_skills
                    : fallbackSkills;
                if (primarySkills.length === 0 && job.preferred_skills.length === 0) {
                  return null;
                }
                return (
                  <div className="mt-6 pt-6 border-t border-[var(--border)] grid grid-cols-1 md:grid-cols-2 gap-6">
                    {primarySkills.length > 0 && (
                      <div>
                        <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2.5">
                          {job.required_skills.length > 0 ? "Required skills" : "Key skills"}
                        </h2>
                        <div className="flex flex-wrap gap-1.5">
                          {primarySkills.map((skill) => (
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
                    {job.preferred_skills.length > 0 && (
                      <div>
                        <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2.5">
                          Preferred skills
                        </h2>
                        <div className="flex flex-wrap gap-1.5">
                          {job.preferred_skills.map((skill) => (
                            <span
                              key={skill}
                              className="px-2.5 py-1 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] text-xs text-[var(--ink-secondary)]"
                            >
                              {skill}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })()}

              {job.description && (
                <div className="mt-6 pt-6 border-t border-[var(--border)]">
                  <h2 className="text-base font-semibold text-[var(--ink)] mb-3">
                    Job description
                  </h2>
                  <FormattedJobDescription description={job.description} />
                </div>
              )}
            </div>

            {job.related_jobs && job.related_jobs.length > 0 && (
              <section>
                <div className="flex items-center justify-between gap-2 mb-4">
                  <h2 className="text-lg font-semibold text-[var(--ink)]">
                    Related open roles
                  </h2>
                  <Link
                    href="/browse/jobs"
                    className="text-xs font-medium text-[var(--signal)] hover:underline"
                  >
                    View all jobs →
                  </Link>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {job.related_jobs.map((rel) => (
                    <PublicJobCard key={rel.id} job={rel} />
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </section>
    </PublicShell>
  );
}
