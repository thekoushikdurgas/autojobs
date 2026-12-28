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
import { PublicJobCard } from "@/components/public/PublicJobCard";
import { PublicShell } from "@/components/public/PublicShell";
import { Skeleton, StatusBanner, buttonClasses } from "@/components/ui/primitives";
import { useAuth } from "@/lib/auth";
import { publicApi, type PublicJobDetail } from "@/lib/public-api";

export default function PublicJobDetailPage() {
  const params = useParams<{ id: string }>();
  const jobId = params?.id || "";
  const { user } = useAuth();
  const [job, setJob] = useState<PublicJobDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
      .catch(() => {
        if (!cancelled) setError("Job posting could not be found.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [jobId]);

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
          <StatusBanner tone="danger">{error || "Job posting not found."}</StatusBanner>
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
            <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] p-6 sm:p-8">
              <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-6">
                <div className="space-y-3 min-w-0">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span
                      className={`px-2.5 py-0.5 rounded-full font-medium capitalize ${
                        job.status === "open"
                          ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)]"
                          : "bg-[var(--surface-subtle)] text-[var(--ink-muted)]"
                      }`}
                    >
                      {job.status}
                    </span>
                    {job.work_mode && job.work_mode !== "unknown" && (
                      <span className="px-2.5 py-0.5 rounded-full bg-[var(--surface-subtle)] text-[var(--ink-secondary)] capitalize">
                        {job.work_mode}
                      </span>
                    )}
                    {job.employment_type && (
                      <span className="px-2.5 py-0.5 rounded-full bg-[var(--surface-subtle)] text-[var(--ink-secondary)]">
                        {job.employment_type}
                      </span>
                    )}
                  </div>

                  <h1 className="text-2xl sm:text-3xl font-semibold text-[var(--ink)]">
                    {job.title}
                  </h1>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-[var(--ink-secondary)]">
                    <Link
                      href={`/browse/companies/${encodeURIComponent(job.company_slug)}`}
                      className="inline-flex items-center gap-1.5 font-medium text-[var(--signal)] hover:underline"
                    >
                      <Building2 className="w-4 h-4" />
                      {job.company_name}
                    </Link>
                    <Link
                      href={`/browse/titles/${encodeURIComponent(job.title_slug)}`}
                      className="inline-flex items-center gap-1.5 hover:text-[var(--ink)]"
                    >
                      <Briefcase className="w-4 h-4 text-[var(--ink-muted)]" />
                      All {job.title} roles
                    </Link>
                    {job.locations && job.locations.length > 0 && (
                      <span className="inline-flex items-center gap-1.5 text-[var(--ink-muted)]">
                        <MapPin className="w-4 h-4" />
                        {job.locations.join(" • ")}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2.5 shrink-0">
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

              {(job.required_skills.length > 0 || job.preferred_skills.length > 0) && (
                <div className="mt-6 pt-6 border-t border-[var(--border)] grid grid-cols-1 md:grid-cols-2 gap-6">
                  {job.required_skills.length > 0 && (
                    <div>
                      <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--ink-muted)] mb-2.5">
                        Required skills
                      </h2>
                      <div className="flex flex-wrap gap-1.5">
                        {job.required_skills.map((skill) => (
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
              )}

              {job.description && (
                <div className="mt-6 pt-6 border-t border-[var(--border)]">
                  <h2 className="text-sm font-semibold text-[var(--ink)] mb-3">
                    Job description
                  </h2>
                  <div className="text-sm text-[var(--ink-secondary)] leading-relaxed whitespace-pre-line">
                    {job.description}
                  </div>
                </div>
              )}
            </div>

            {job.related_jobs && job.related_jobs.length > 0 && (
              <section>
                <h2 className="text-lg font-semibold text-[var(--ink)] mb-4">
                  Related open roles
                </h2>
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
