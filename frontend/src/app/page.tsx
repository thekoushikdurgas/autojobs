"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bell,
  Briefcase,
  Building2,
  CheckCircle2,
  RefreshCw,
} from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { EligibilityBadge, ScoreBadge } from "@/components/ui/ScoreBadge";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Skeleton,
  StatusBanner,
  StatusPill,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import type { JobListItem, MonitoringOverview, MonitoringRun } from "@/lib/types";

export default function OverviewPage() {
  const [overview, setOverview] = useState<MonitoringOverview | null>(null);
  const [recentJobs, setRecentJobs] = useState<JobListItem[]>([]);
  const [recentRuns, setRecentRuns] = useState<MonitoringRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const [ov, jobsRes, runs] = await Promise.all([
        apiFetch<MonitoringOverview>("/api/v1/monitoring/overview"),
        apiFetch<{ total: number; items: JobListItem[] }>("/api/v1/jobs?limit=8&sort_by=score"),
        apiFetch<MonitoringRun[]>("/api/v1/monitoring/runs?limit=8"),
      ]);
      setOverview(ov);
      setRecentJobs(jobsRes.items);
      setRecentRuns(runs);
    } catch {
      setError("Could not load monitoring overview. Check that the backend API is running.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  const kpis = overview
    ? [
        {
          label: "Active companies",
          value: `${overview.active_companies} / ${overview.total_companies}`,
          icon: Building2,
          tone: "bg-[var(--signal-soft)] text-[var(--signal)]",
        },
        {
          label: "Open jobs stored",
          value: `${overview.open_jobs} / ${overview.total_jobs}`,
          icon: Briefcase,
          tone: "bg-[var(--surface-subtle)] text-[var(--ink-secondary)]",
        },
        {
          label: "Location-eligible",
          value: String(overview.eligible_jobs),
          icon: CheckCircle2,
          tone: "bg-[var(--status-ok-bg)] text-[var(--status-ok)]",
        },
        {
          label: "65%+ matches",
          value: String(overview.high_match_jobs),
          icon: Activity,
          tone: "bg-[var(--status-info-bg)] text-[var(--status-info)]",
        },
        {
          label: "Alerts sent (24h)",
          value: String(overview.alerts_sent_24h),
          icon: Bell,
          tone: "bg-[var(--signal-soft)] text-[var(--signal-hover)]",
        },
        {
          label: "Failing sources",
          value: String(overview.failing_sources),
          icon: AlertTriangle,
          tone:
            overview.failing_sources > 0
              ? "bg-[var(--status-danger-bg)] text-[var(--status-danger)]"
              : "bg-[var(--surface-subtle)] text-[var(--ink-muted)]",
        },
      ]
    : [];

  const allWorkersOnline =
    overview &&
    overview.worker_heartbeat.alive &&
    (overview.worker_heartbeat.workers?.process.alive ?? true);

  return (
    <AppShell
      title="Overview"
      subtitle="24/7 career-page monitoring, explainable matching, and Telegram delivery"
      actions={
        <Button variant="secondary" size="sm" onClick={load} disabled={loading}>
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-6">
          {error}
        </StatusBanner>
      )}

      {/* Worker Health Telemetry */}
      {loading && !overview ? (
        <Skeleton className="h-12 w-full mb-6 rounded-[var(--radius-md)]" />
      ) : (
        overview && (
          <StatusBanner
            tone={allWorkersOnline ? "ok" : "warn"}
            className="mb-6 flex flex-wrap items-center justify-between gap-3"
          >
            <div className="flex flex-wrap items-center gap-4 text-xs sm:text-sm font-medium">
              <span className="inline-flex items-center gap-2">
                <StatusPill
                  status={overview.worker_heartbeat.alive ? "online" : "offline"}
                  label={`Monitor worker: ${overview.worker_heartbeat.alive ? "Online" : "Offline"}`}
                />
              </span>
              {overview.worker_heartbeat.workers && (
                <span className="inline-flex items-center gap-2">
                  <StatusPill
                    status={overview.worker_heartbeat.workers.process.alive ? "online" : "offline"}
                    label={`Process & notify: ${
                      overview.worker_heartbeat.workers.process.alive ? "Online" : "Offline"
                    }`}
                  />
                </span>
              )}
            </div>
            <span className="text-xs font-mono tabular-nums opacity-85">
              Heartbeat {formatIST(overview.worker_heartbeat.last_heartbeat)}
            </span>
          </StatusBanner>
        )
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
        {loading && !overview
          ? Array.from({ length: 6 }).map((_, idx) => (
              <Card key={idx} className="p-5">
                <Skeleton className="h-3.5 w-28 mb-3" />
                <Skeleton className="h-7 w-20" />
              </Card>
            ))
          : kpis.map(({ label, value, icon: Icon, tone }) => (
              <Card key={label} className="p-5 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="text-xs font-medium text-[var(--ink-muted)]">{label}</div>
                  <div className="text-2xl font-semibold text-[var(--ink)] tabular-nums mt-1.5 tracking-tight">
                    {value}
                  </div>
                </div>
                <div
                  className={`w-10 h-10 rounded-[var(--radius-md)] flex items-center justify-center shrink-0 ${tone}`}
                  aria-hidden="true"
                >
                  <Icon className="w-5 h-5" />
                </div>
              </Card>
            ))}
      </div>

      {/* Two-Column Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader
            title="Top matched jobs"
            description="Highest-scoring roles against your active resume profile"
            action={
              <Link
                href="/jobs"
                className="text-xs font-medium text-[var(--signal)] hover:text-[var(--signal-hover)] hover:underline"
              >
                View all jobs
              </Link>
            }
          />
          <div className="px-5 py-2">
            {loading && recentJobs.length === 0 ? (
              <div className="py-4 space-y-3">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-12 w-full" />
                ))}
              </div>
            ) : recentJobs.length === 0 ? (
              <EmptyState
                title="No jobs discovered yet"
                description="Enable at least one company source to start collecting open roles."
              />
            ) : (
              <div className="divide-y divide-[var(--border)]">
                {recentJobs.map((job) => (
                  <Link
                    key={job.id}
                    href={`/jobs/${job.id}`}
                    className="py-3.5 flex items-start justify-between gap-3 hover:bg-[var(--surface-subtle)]/70 -mx-3 px-3 rounded-[var(--radius-md)] transition-colors duration-150"
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-[var(--ink)] truncate">
                        {job.title}
                      </div>
                      <div className="text-xs text-[var(--ink-muted)] mt-1 truncate">
                        <span className="font-medium text-[var(--ink-secondary)]">
                          {job.company_name}
                        </span>
                        <span className="mx-1.5 text-[var(--border-strong)]">/</span>
                        <span>{job.locations.join(", ") || "Location unknown"}</span>
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-1.5 shrink-0">
                      <ScoreBadge score={job.latest_score} />
                      <EligibilityBadge status={job.location_eligibility} />
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Recent monitoring runs"
            description="Latest career-page polls and discovered job deltas"
            action={
              <Link
                href="/monitoring"
                className="text-xs font-medium text-[var(--signal)] hover:text-[var(--signal-hover)] hover:underline"
              >
                View all runs
              </Link>
            }
          />
          <div className="px-5 py-2">
            {loading && recentRuns.length === 0 ? (
              <div className="py-4 space-y-3">
                {Array.from({ length: 4 }).map((_, i) => (
                  <Skeleton key={i} className="h-12 w-full" />
                ))}
              </div>
            ) : recentRuns.length === 0 ? (
              <EmptyState
                title="No monitoring runs recorded yet"
                description="Runs will appear here as soon as the monitor worker checks a source."
              />
            ) : (
              <div className="divide-y divide-[var(--border)]">
                {recentRuns.map((run) => (
                  <div
                    key={run.id}
                    className="py-3.5 flex items-center justify-between gap-3 text-sm"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-[var(--ink)] truncate">
                        {run.company_name || `Source #${run.company_source_id}`}
                      </div>
                      <div className="text-xs text-[var(--ink-muted)] tabular-nums mt-0.5">
                        {formatIST(run.started_at)}
                        <span className="mx-1.5 text-[var(--border-strong)]">/</span>
                        Found {run.jobs_discovered} (+{run.jobs_inserted} new)
                      </div>
                      {run.error_message && (
                        <div className="text-xs text-[var(--status-danger)] truncate mt-1">
                          {run.error_message}
                        </div>
                      )}
                    </div>
                    <StatusPill status={run.status} />
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
