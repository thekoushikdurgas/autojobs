"use client";

import Link from "next/link";
import { ArrowUpRight, Briefcase, MapPin } from "lucide-react";
import { publicJobPath, type PublicJobItem } from "@/lib/public-api";

export function PublicJobCard({
  job,
  hideSimilarRoles = false,
}: {
  job: PublicJobItem;
  hideSimilarRoles?: boolean;
}) {
  const jobHref = publicJobPath(job);
  const locationText =
    job.locations && job.locations.length > 0
      ? job.locations.slice(0, 2).join(" • ")
      : job.work_mode && job.work_mode !== "unknown"
        ? job.work_mode
        : "Location not specified";

  const isRemote = job.work_mode === "remote";

  return (
    <article className="bg-[var(--surface)] rounded-[var(--radius-lg)] border border-[var(--border)] p-5 shadow-[var(--shadow-card)] flex flex-col justify-between gap-4 hover:border-[var(--border-strong)] hover:shadow-[var(--shadow-elevated)] transition-all duration-150">
      <div className="space-y-2.5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <Link
              href={jobHref}
              className="text-[15px] font-semibold tracking-[-0.01em] text-[var(--ink)] hover:text-[var(--signal)] transition-colors line-clamp-2 leading-snug"
            >
              {job.title}
            </Link>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-[var(--ink-secondary)]">
              <Link
                href={`/browse/companies/${encodeURIComponent(job.company_slug)}`}
                className="font-medium text-[var(--signal)] hover:underline transition-colors"
              >
                {job.company_name}
              </Link>
              <span className="text-[var(--ink-muted)]" aria-hidden="true">
                ·
              </span>
              <span className="inline-flex items-center gap-1 text-[var(--ink-muted)]">
                <MapPin className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate max-w-[220px]">{locationText}</span>
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {job.work_mode && job.work_mode !== "unknown" && (
              <span
                className={`px-2.5 py-0.5 rounded-full text-[11px] font-medium capitalize ${
                  isRemote
                    ? "bg-[var(--signal-soft)] text-[var(--signal)] border border-[var(--signal-border)]"
                    : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border border-[var(--border)]"
                }`}
              >
                {job.work_mode}
              </span>
            )}
            {job.status !== "open" && (
              <span className="px-2 py-0.5 rounded-full text-[11px] font-medium capitalize bg-[var(--surface-subtle)] text-[var(--ink-muted)]">
                {job.status}
              </span>
            )}
          </div>
        </div>

        {job.required_skills && job.required_skills.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-0.5">
            {job.required_skills.slice(0, 5).map((skill) => (
              <span
                key={skill}
                className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] text-[11px] font-medium text-[var(--ink-secondary)]"
              >
                {skill}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="pt-3 border-t border-[var(--border)] flex flex-wrap items-center justify-between gap-2 text-xs">
        {!hideSimilarRoles ? (
          <Link
            href={`/browse/titles/${encodeURIComponent(job.title_slug)}`}
            className="inline-flex items-center gap-1 text-[var(--ink-muted)] hover:text-[var(--signal)] transition-colors"
          >
            <Briefcase className="w-3.5 h-3.5" />
            Similar roles
          </Link>
        ) : (
          <span />
        )}
        <div className="flex items-center gap-3.5">
          {(job.apply_url || job.job_url) && (
            <a
              href={job.apply_url || job.job_url || "#"}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 font-medium text-[var(--ink-secondary)] hover:text-[var(--ink)] transition-colors"
            >
              Apply
              <ArrowUpRight className="w-3.5 h-3.5" />
            </a>
          )}
          <Link
            href={jobHref}
            className="font-semibold text-[var(--signal)] hover:underline"
          >
            View job →
          </Link>
        </div>
      </div>
    </article>
  );
}
