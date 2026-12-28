"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bell,
  Building2,
  CheckCircle2,
  FileCode2,
  FilePlus2,
  FileText,
  FolderKanban,
  LayoutDashboard,
  RefreshCw,
  Send,
} from "lucide-react";
import { OutreachOverviewSection } from "@/components/outreach/OutreachOverviewSection";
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
  buttonClasses,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuthOrFetch } from "@/lib/auth";
import { forgeApi } from "@/lib/forge-api";
import type {
  ForgeHealthResponse,
  RunListItem,
  VerifiedCareerProfile,
} from "@/lib/forge-types";
import { formatIST } from "@/lib/format";
import type { JobListItem, MonitoringOverview, MonitoringRun } from "@/lib/types";

type OverviewTab = "jobs" | "outreach" | "monitoring";

const OVERVIEW_TABS: Array<{
  id: OverviewTab;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
    { id: "jobs", label: "Overview & Jobs", icon: LayoutDashboard },
    { id: "outreach", label: "Outreach & Referrals", icon: Send },
    { id: "monitoring", label: "Monitoring & Policy", icon: Activity },
  ];

function isOverviewTab(value: string | null): value is OverviewTab {
  return OVERVIEW_TABS.some((t) => t.id === value);
}

export default function OverviewPage() {
  const { isAdmin } = useAuthOrFetch();
  const visibleTabs = OVERVIEW_TABS.filter((t) => t.id !== "monitoring" || isAdmin);
  const [activeTab, setActiveTab] = useState<OverviewTab>("jobs");
  const [overview, setOverview] = useState<MonitoringOverview | null>(null);
  const [recentJobs, setRecentJobs] = useState<JobListItem[]>([]);
  const [recentRuns, setRecentRuns] = useState<MonitoringRun[]>([]);
  const [tailorRuns, setTailorRuns] = useState<RunListItem[]>([]);
  const [profiles, setProfiles] = useState<VerifiedCareerProfile[]>([]);
  const [forgeHealth, setForgeHealth] = useState<ForgeHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [jobsLoading, setJobsLoading] = useState(true);
  const [forgeRunsLoading, setForgeRunsLoading] = useState(true);
  const [forgeRunsError, setForgeRunsError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const snapshotRef = useRef<{
    overview?: MonitoringOverview;
    recentJobs?: JobListItem[];
    recentRuns?: MonitoringRun[];
    tailorRuns?: RunListItem[];
    profiles?: VerifiedCareerProfile[];
    forgeHealth?: ForgeHealthResponse | null;
  }>({});
  const jobsAuxLoaded = useRef(false);
  const monitoringLoaded = useRef(false);

  const persistSnapshot = useCallback(() => {
    if (typeof window === "undefined") return;
    try {
      window.sessionStorage.setItem(
        "infrahirejobs_overview_swr_v1",
        JSON.stringify(snapshotRef.current)
      );
    } catch {
      /* ignore storage errors */
    }
  }, []);

  const loadCore = useCallback(
    async (forceRefresh = false) => {
      if (forceRefresh || !snapshotRef.current.overview) {
        setLoading(true);
      }
      if (forceRefresh || !snapshotRef.current.recentJobs) {
        setJobsLoading(true);
      }
      setError(null);
      const reqOpts: RequestInit = forceRefresh ? { cache: "reload" } : {};
      await Promise.allSettled([
        apiFetch<MonitoringOverview>("/api/v1/monitoring/overview", reqOpts)
          .then((ov) => {
            snapshotRef.current.overview = ov;
            setOverview(ov);
            persistSnapshot();
          })
          .catch(() => {
            setError(
              "Could not load monitoring overview. The database is busy — click Refresh to retry."
            );
          })
          .finally(() => setLoading(false)),
        apiFetch<{ total: number; items: JobListItem[] }>(
          "/api/v1/jobs?limit=8&sort_by=score&status=open&location_eligibility=eligible&include_total=false",
          reqOpts
        )
          .then((jobsRes) => {
            snapshotRef.current.recentJobs = jobsRes.items;
            setRecentJobs(jobsRes.items);
            persistSnapshot();
          })
          .catch(() => {})
          .finally(() => setJobsLoading(false)),
      ]);
    },
    [persistSnapshot]
  );

  const loadJobsTabAux = useCallback(
    async (forceRefresh = false) => {
      if (!forceRefresh && jobsAuxLoaded.current) return;
      setForgeRunsLoading(true);
      setForgeRunsError(null);
      await Promise.allSettled([
        forgeApi
          .listRuns({ include_summary: false })
          .then((tRuns) => {
            snapshotRef.current.tailorRuns = tRuns;
            setTailorRuns(tRuns);
            persistSnapshot();
          })
          .catch(() => {
            setForgeRunsError("Could not load recent tailoring runs. Click Refresh to retry.");
          })
          .finally(() => setForgeRunsLoading(false)),
        forgeApi
          .listProfiles()
          .then((pList) => {
            snapshotRef.current.profiles = pList;
            setProfiles(pList);
            persistSnapshot();
          })
          .catch(() => {}),
        forgeApi
          .health()
          .then((fHealth) => {
            snapshotRef.current.forgeHealth = fHealth;
            setForgeHealth(fHealth);
            persistSnapshot();
          })
          .catch(() => {}),
      ]);
      jobsAuxLoaded.current = true;
    },
    [persistSnapshot]
  );

  const loadMonitoringRuns = useCallback(
    async (forceRefresh = false) => {
      if (!isAdmin) return;
      if (!forceRefresh && monitoringLoaded.current) return;
      const reqOpts: RequestInit = forceRefresh ? { cache: "reload" } : {};
      try {
        const runs = await apiFetch<MonitoringRun[]>(
          "/api/v1/monitoring/runs?limit=8",
          reqOpts
        );
        snapshotRef.current.recentRuns = runs;
        setRecentRuns(runs);
        persistSnapshot();
        monitoringLoaded.current = true;
      } catch {
        /* ignore — runs are supplementary */
      }
    },
    [isAdmin, persistSnapshot]
  );

  async function load(forceRefresh = false) {
    setRefreshKey((k) => k + 1);
    if (forceRefresh) {
      jobsAuxLoaded.current = false;
      monitoringLoaded.current = false;
    }
    await loadCore(forceRefresh);
    if (activeTab === "jobs" || forceRefresh) {
      await loadJobsTabAux(forceRefresh);
    }
    if ((activeTab === "monitoring" || forceRefresh) && isAdmin) {
      await loadMonitoringRuns(forceRefresh);
    }
  }

  useEffect(() => {
    const param = new URLSearchParams(window.location.search).get("tab");
    if (isOverviewTab(param)) {
      setActiveTab(param);
    }
    try {
      const raw = window.sessionStorage.getItem("infrahirejobs_overview_swr_v1");
      if (raw) {
        const cached = JSON.parse(raw) as {
          overview?: MonitoringOverview;
          recentJobs?: JobListItem[];
          recentRuns?: MonitoringRun[];
          tailorRuns?: RunListItem[];
          profiles?: VerifiedCareerProfile[];
          forgeHealth?: ForgeHealthResponse | null;
        };
        snapshotRef.current = { ...cached };
        if (cached.overview) {
          setOverview(cached.overview);
          setLoading(false);
        }
        if (cached.recentJobs) {
          setRecentJobs(cached.recentJobs);
          setJobsLoading(false);
        }
        if (cached.recentRuns) {
          setRecentRuns(cached.recentRuns);
          monitoringLoaded.current = true;
        }
        if (cached.tailorRuns) {
          setTailorRuns(cached.tailorRuns);
          setForgeRunsLoading(false);
          jobsAuxLoaded.current = true;
        }
        if (cached.profiles) setProfiles(cached.profiles);
        if (cached.forgeHealth !== undefined) setForgeHealth(cached.forgeHealth);
      }
    } catch {
      /* ignore storage errors */
    }
  }, []);

  useEffect(() => {
    void loadCore(false);
  }, [loadCore]);

  useEffect(() => {
    if (!isAdmin && activeTab === "monitoring") {
      setActiveTab("jobs");
      return;
    }
    if (activeTab === "jobs") {
      void loadJobsTabAux(false);
    } else if (activeTab === "monitoring" && isAdmin) {
      void loadMonitoringRuns(false);
    }
  }, [activeTab, isAdmin, loadJobsTabAux, loadMonitoringRuns]);

  function selectTab(tab: OverviewTab) {
    setActiveTab(tab);
    const url = new URL(window.location.href);
    url.searchParams.set("tab", tab);
    window.history.replaceState(null, "", url.toString());
  }

  function handleTabKeyDown(e: React.KeyboardEvent, idx: number) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const nextIdx =
      e.key === "ArrowRight"
        ? (idx + 1) % visibleTabs.length
        : (idx - 1 + visibleTabs.length) % visibleTabs.length;
    const nextTab = visibleTabs[nextIdx];
    selectTab(nextTab.id);
    document.getElementById(`overview-tab-${nextTab.id}`)?.focus();
  }

  const totalTailorRuns = tailorRuns.length;
  const avgCoverage =
    totalTailorRuns > 0
      ? tailorRuns.reduce((acc, r) => acc + r.coverage, 0) / totalTailorRuns
      : 0;
  const verifiedBullets = profiles.reduce((acc, p) => {
    const workCount = (p.work ?? []).reduce(
      (wa, w) => wa + (w.bullets ?? []).filter((b) => b.verified).length,
      0
    );
    const projCount = (p.projects ?? []).reduce(
      (pa, pr) => pa + (pr.bullets ?? []).filter((b) => b.verified).length,
      0
    );
    return acc + workCount + projCount;
  }, 0);

  const monitorOnline = Boolean(overview?.worker_heartbeat.alive);
  const processOnline = Boolean(
    overview?.worker_heartbeat.workers?.process.alive ?? monitorOnline
  );
  const workerStatusTone =
    monitorOnline && processOnline
      ? "online"
      : monitorOnline || processOnline
        ? "warn"
        : "offline";
  const workerStatusLabel =
    monitorOnline && processOnline
      ? "Workers online"
      : monitorOnline
        ? "Process worker offline"
        : processOnline
          ? "Monitor worker offline"
          : "Workers offline";

  const headerTabs = (
    <div
      role="tablist"
      aria-label="Overview sections"
      className="flex items-center gap-1 overflow-x-auto -mb-px"
    >
      {visibleTabs.map((tab, idx) => {
        const Icon = tab.icon;
        const selected = activeTab === tab.id;
        return (
          <button
            key={tab.id}
            id={`overview-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-controls={`overview-panel-${tab.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => selectTab(tab.id)}
            onKeyDown={(e) => handleTabKeyDown(e, idx)}
            className={`inline-flex items-center gap-2 px-3.5 py-2.5 text-[13px] font-medium whitespace-nowrap border-b-2 transition-colors duration-150 cursor-pointer ${selected
              ? "border-[var(--signal)] text-[var(--ink)]"
              : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)] hover:border-[var(--border-strong)]"
              }`}
          >
            <Icon
              className={`w-3.5 h-3.5 shrink-0 ${selected ? "text-[var(--signal)]" : "text-[var(--ink-muted)]"
                }`}
              aria-hidden="true"
            />
            <span>{tab.label}</span>
          </button>
        );
      })}
    </div>
  );

  return (
    <AppShell
      title="Overview"
      subtitle="24/7 career-page monitoring, 65%+ job matching, grounded resume tailoring, and referral outreach"
      tabs={headerTabs}
      actions={
        <>
          <Link href="/resume" className={buttonClasses("secondary", "sm")}>
            <FileText className="w-3.5 h-3.5" />
            Resume profile
          </Link>
          <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
            <FilePlus2 className="w-3.5 h-3.5" />
            New tailoring
          </Link>
          <Button variant="secondary" size="sm" onClick={() => void load(true)} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-5">
          {error}
        </StatusBanner>
      )}

      {activeTab === "jobs" && (
        <div
          role="tabpanel"
          id="overview-panel-jobs"
          aria-labelledby="overview-tab-jobs"
          className="w-full"
        >
          {/* Compact System Health Strip */}
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 px-1">
            {loading && !overview ? (
              <Skeleton className="h-5 w-80" />
            ) : (
              <div className="flex flex-wrap items-center gap-2.5 text-xs">
                {overview && (
                  <>
                    <StatusPill
                      status={workerStatusTone}
                      label={workerStatusLabel}
                    />
                    {overview.failing_sources > 0 && (
                      <Link
                        href="/companies"
                        className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-xs font-medium bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-[var(--status-danger-border)] hover:underline"
                      >
                        <AlertTriangle className="w-3 h-3" />
                        {overview.failing_sources} failing source
                        {overview.failing_sources === 1 ? "" : "s"}
                      </Link>
                    )}
                  </>
                )}
                {forgeHealth && (
                  <span className="font-mono text-[var(--ink-tertiary)] truncate max-w-full">
                    LLM: {forgeHealth.default_model || "unconfigured"} • LaTeX:{" "}
                    {forgeHealth.latex_compiler || "preview-only"}
                  </span>
                )}
              </div>
            )}
            {overview && (
              <span className="text-[11px] font-mono text-[var(--ink-muted)] tabular-nums shrink-0">
                Heartbeat {formatIST(overview.worker_heartbeat.last_heartbeat)}
              </span>
            )}
          </div>

          {/* KPI Summary Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 mb-6">
            {loading && !overview ? (
              Array.from({ length: 5 }).map((_, idx) => (
                <Card key={idx} className="p-4 sm:p-5">
                  <Skeleton className="h-3 w-20 mb-3" />
                  <Skeleton className="h-7 w-16" />
                </Card>
              ))
            ) : (
              <>
                <Link href="/jobs?min_score=65" className="block min-w-0 group">
                  <Card className="p-4 sm:p-5 h-full hover:border-[var(--border-strong)] transition-colors duration-150">
                    <div className="flex items-center justify-between gap-2 text-xs font-medium text-[var(--ink-muted)]">
                      <span className="truncate">65%+ matches</span>
                      <Activity className="w-4 h-4 text-[var(--signal)] shrink-0" />
                    </div>
                    <div className="mt-3 flex items-baseline justify-between gap-2">
                      <span className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight">
                        {overview?.high_match_jobs ?? 0}
                      </span>
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--signal-soft)] text-[var(--signal-hover)] border border-[var(--signal-border)] tabular-nums shrink-0">
                        {overview?.eligible_jobs ?? 0} eligible
                      </span>
                    </div>
                  </Card>
                </Link>

                <Link href="/jobs" className="block min-w-0 group">
                  <Card className="p-4 sm:p-5 h-full hover:border-[var(--border-strong)] transition-colors duration-150">
                    <div className="flex items-center justify-between gap-2 text-xs font-medium text-[var(--ink-muted)]">
                      <span className="truncate">Open roles</span>
                      <CheckCircle2 className="w-4 h-4 text-[var(--status-ok)] shrink-0" />
                    </div>
                    <div className="mt-3 flex items-baseline justify-between gap-2">
                      <span className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight">
                        {overview?.open_jobs ?? 0}
                      </span>
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border border-[var(--border)] tabular-nums shrink-0">
                        of {overview?.total_jobs ?? 0}
                      </span>
                    </div>
                  </Card>
                </Link>

                <Link href="/companies" className="block min-w-0 group">
                  <Card className="p-4 sm:p-5 h-full hover:border-[var(--border-strong)] transition-colors duration-150">
                    <div className="flex items-center justify-between gap-2 text-xs font-medium text-[var(--ink-muted)]">
                      <span className="truncate">Active sources</span>
                      <Building2 className="w-4 h-4 text-[var(--ink-tertiary)] shrink-0" />
                    </div>
                    <div className="mt-3 flex items-baseline justify-between gap-2">
                      <span className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight">
                        {overview ? `${overview.active_companies}/${overview.total_companies}` : "—"}
                      </span>
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border border-[var(--border)] tabular-nums shrink-0">
                        {overview?.alerts_sent_24h ?? 0} alerts
                      </span>
                    </div>
                  </Card>
                </Link>

                <Link href="/tailor/history" className="block min-w-0 group">
                  <Card className="p-4 sm:p-5 h-full hover:border-[var(--border-strong)] transition-colors duration-150">
                    <div className="flex items-center justify-between gap-2 text-xs font-medium text-[var(--ink-muted)]">
                      <span className="truncate">Tailoring runs</span>
                      <FolderKanban className="w-4 h-4 text-[var(--ink-tertiary)] shrink-0" />
                    </div>
                    <div className="mt-3 flex items-baseline justify-between gap-2">
                      <span className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight">
                        {totalTailorRuns}
                      </span>
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--signal-soft)] text-[var(--signal-hover)] border border-[var(--signal-border)] tabular-nums shrink-0">
                        {avgCoverage.toFixed(0)}% avg
                      </span>
                    </div>
                  </Card>
                </Link>

                <Link href="/resume" className="block min-w-0 group col-span-2 sm:col-span-1">
                  <Card className="p-4 sm:p-5 h-full hover:border-[var(--border-strong)] transition-colors duration-150">
                    <div className="flex items-center justify-between gap-2 text-xs font-medium text-[var(--ink-muted)]">
                      <span className="truncate">Verified bullets</span>
                      <Bell className="w-4 h-4 text-[var(--ink-tertiary)] shrink-0" />
                    </div>
                    <div className="mt-3 flex items-baseline justify-between gap-2">
                      <span className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight">
                        {verifiedBullets}
                      </span>
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border border-[var(--border)] tabular-nums shrink-0">
                        {profiles.length} profile{profiles.length === 1 ? "" : "s"}
                      </span>
                    </div>
                  </Card>
                </Link>
              </>
            )}
          </div>

          {/* Primary Focal Workspace: Top Matched Jobs & Recent Tailoring Runs */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 mb-6 items-start">
            <Card className="lg:col-span-7">
              <CardHeader
                title="Top matched jobs"
                description="Highest-scoring open roles against your active resume profile"
                action={
                  <Link
                    href="/jobs"
                    className="text-xs font-medium text-[var(--signal)] hover:text-[var(--signal-hover)] hover:underline inline-flex items-center gap-1"
                  >
                    View all jobs
                    <ArrowUpRight className="w-3.5 h-3.5" />
                  </Link>
                }
              />
              <div className="px-5 py-2">
                {jobsLoading && recentJobs.length === 0 ? (
                  <div className="py-4 space-y-3">
                    {Array.from({ length: 4 }).map((_, i) => (
                      <Skeleton key={i} className="h-12 w-full" />
                    ))}
                  </div>
                ) : recentJobs.length === 0 ? (
                  <EmptyState
                    title="No jobs discovered yet"
                    description="Enable at least one company source to start collecting open roles."
                    action={
                      <Link href="/companies" className={buttonClasses("secondary", "sm")}>
                        Manage companies
                      </Link>
                    }
                  />
                ) : (
                  <div className="divide-y divide-[var(--border)]">
                    {Array.from(new Map(recentJobs.map((j) => [j.id, j])).values()).map((job) => (
                      <div
                        key={job.id}
                        className="py-3.5 flex items-center justify-between gap-3 hover:bg-[var(--surface-subtle)]/55 -mx-3 px-3 rounded-[var(--radius-md)] transition-colors duration-150"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <Link
                              href={`/jobs/${job.id}`}
                              className="text-sm font-medium text-[var(--ink)] hover:text-[var(--signal)] truncate max-w-full"
                              title={job.title}
                            >
                              {job.title}
                            </Link>
                            <ScoreBadge score={job.latest_score} />
                            <EligibilityBadge status={job.location_eligibility} />
                          </div>
                          <div className="text-xs text-[var(--ink-muted)] mt-1 truncate">
                            <span className="font-medium text-[var(--ink-secondary)]">
                              {job.company_name}
                            </span>
                            <span className="mx-1.5 text-[var(--border-strong)]">·</span>
                            <span title={job.locations.join(", ") || "Location unknown"}>
                              {job.locations.join(", ") || "Location unknown"}
                            </span>
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <Link
                            href={`/jobs/${job.id}`}
                            className={buttonClasses("secondary", "sm")}
                          >
                            View
                          </Link>
                          <Link
                            href={`/tailor/new?jobId=${job.id}`}
                            className={buttonClasses("ghost", "sm")}
                          >
                            Tailor
                          </Link>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </Card>

            <div className="lg:col-span-5 space-y-6">
              <Card>
                <CardHeader
                  title="Recent tailoring runs"
                  description="Review diff highlights, edit structured bullets or raw LaTeX, and export clean PDFs"
                  action={
                    <Link
                      href="/tailor/history"
                      className="text-xs font-medium text-[var(--signal)] hover:text-[var(--signal-hover)] hover:underline"
                    >
                      All runs
                    </Link>
                  }
                />
                <div className="px-5 py-2">
                  {profiles.length > 0 && (() => {
                    const activeProfile = profiles.find((p) => p.is_active) ?? profiles[0];
                    return (
                      <Link
                        href="/resume"
                        className="my-2 px-3.5 py-2.5 rounded-[var(--radius-md)] bg-[var(--surface-subtle)] border border-[var(--border)] flex items-center justify-between gap-3 hover:border-[var(--border-strong)] transition-colors duration-150"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <FileText className="w-4 h-4 text-[var(--signal)] shrink-0" />
                          <div className="min-w-0">
                            <div className="text-xs font-semibold text-[var(--ink)] truncate">
                              {activeProfile.basics?.name || "Active profile"}
                            </div>
                            <div className="text-[11px] text-[var(--ink-muted)] truncate tabular-nums">
                              Base profile · {verifiedBullets} verified claims
                            </div>
                          </div>
                        </div>
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--signal-soft)] text-[var(--signal-hover)] border border-[var(--signal-border)] shrink-0">
                          Grounded
                        </span>
                      </Link>
                    );
                  })()}
                  {forgeRunsError && (
                    <StatusBanner tone="danger" className="my-3">
                      {forgeRunsError}
                    </StatusBanner>
                  )}
                  {forgeRunsLoading && tailorRuns.length === 0 ? (
                    <div className="py-4 space-y-3">
                      {Array.from({ length: 4 }).map((_, i) => (
                        <Skeleton key={i} className="h-12 w-full" />
                      ))}
                    </div>
                  ) : tailorRuns.length === 0 ? (
                    <EmptyState
                      title="No tailoring runs yet"
                      description="Import your verified resume on Resume Profile, then pick any 65%+ scraped job on New Tailoring."
                      action={
                        <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
                          <FilePlus2 className="w-3.5 h-3.5" />
                          New tailoring
                        </Link>
                      }
                    />
                  ) : (
                    <div className="divide-y divide-[var(--border)]">
                      {tailorRuns.slice(0, 5).map((r) => (
                        <div
                          key={r.run_id}
                          className="py-3 flex flex-wrap items-center justify-between gap-2.5"
                        >
                          <div className="min-w-0 flex-1">
                            <Link
                              href={
                                r.run_status === "running"
                                  ? `/tailor/runs/${encodeURIComponent(r.run_id)}/thinking`
                                  : `/tailor/runs/${encodeURIComponent(r.run_id)}`
                              }
                              className="font-semibold text-sm text-[var(--ink)] hover:text-[var(--signal)] inline-flex items-center gap-1 max-w-full"
                              title={r.title || "Untitled role"}
                            >
                              <span className="truncate">{r.title || "Untitled role"}</span>
                              <ArrowUpRight className="w-3.5 h-3.5 shrink-0" />
                            </Link>
                            <div className="text-xs text-[var(--ink-muted)] mt-0.5 truncate">
                              {r.company} · {formatIST(r.submitted_at)}
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5 text-xs font-mono tabular-nums shrink-0">
                            <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)]">
                              {r.coverage.toFixed(0)}%
                            </span>
                            <span
                              className={`px-2 py-0.5 rounded border font-semibold ${r.factual_status === "PASS"
                                ? "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border-[var(--status-ok-border)]"
                                : r.factual_status === "REVIEW_REQUIRED"
                                  ? "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border-[var(--status-warn-border)]"
                                  : "bg-[var(--status-danger-bg)] text-[var(--status-danger)] border-[var(--status-danger-border)]"
                                }`}
                            >
                              {r.factual_status}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </Card>

              <Card className="p-5 space-y-3.5">
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-[var(--signal)] uppercase tracking-wider">
                  <FileCode2 className="w-4 h-4" />
                  Resume Forge Grounding Policy
                </div>
                <p className="text-xs leading-relaxed text-[var(--ink-secondary)]">
                  Zero-fabrication enforcement active. Every tailored bullet is strictly grounded in
                  your verified engineering history, metrics, and production systems—never invented.
                </p>
                <Link
                  href="/tailor/new"
                  className={`${buttonClasses("primary", "sm")} w-full justify-center`}
                >
                  <FilePlus2 className="w-3.5 h-3.5" />
                  Start new tailoring
                </Link>
              </Card>
            </div>
          </div>
        </div>
      )}

      {activeTab === "outreach" && (
        <div
          role="tabpanel"
          id="overview-panel-outreach"
          aria-labelledby="overview-tab-outreach"
          className="w-full"
        >
          {/* Outreach & Referrals Workbench */}
          <OutreachOverviewSection refreshKey={refreshKey} />
        </div>
      )}

      {activeTab === "monitoring" && (
        <div
          role="tabpanel"
          id="overview-panel-monitoring"
          aria-labelledby="overview-tab-monitoring"
          className="w-full"
        >
          {/* Secondary Operations Row */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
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
                        className="py-3 flex items-center justify-between gap-3 text-sm"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="font-medium text-[var(--ink)] truncate">
                            {run.company_name || `Source #${run.company_source_id}`}
                          </div>
                          <div className="text-xs text-[var(--ink-muted)] tabular-nums mt-0.5">
                            {formatIST(run.started_at)}
                            <span className="mx-1.5 text-[var(--border-strong)]">/</span>
                            Found {run.jobs_discovered} (+{run.jobs_inserted} new)
                          </div>
                          {run.error_message && (
                            <div
                              className="text-xs text-[var(--status-danger)] truncate mt-1"
                              title={run.error_message}
                            >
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

            <Card className="p-6 flex flex-col justify-between gap-5">
              <div className="space-y-3">
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-[var(--signal)] uppercase tracking-wider">
                  <FileCode2 className="w-4 h-4" />
                  Resume Forge Grounding Policy
                </div>
                <h2 className="text-lg font-semibold text-[var(--ink)]">
                  Tailor. Verify. Export cleanly.
                </h2>
                <p className="text-sm text-[var(--ink-secondary)]">
                  Analyze any 65%+ scraped InfraHireJobs listing or pasted job description, clarify real
                  unstated experience through Loop B, and export clean LaTeX/PDF resumes with per-run
                  Git revision history.
                </p>
                <ul className="text-xs text-[var(--ink-secondary)] space-y-1.5 list-disc pl-4">
                  <li>Zero fabricated metrics, titles, or unverified skills</li>
                  <li>Bounded Loop A refinement (max 2 passes)</li>
                  <li>Review diff highlights separated cleanly from exportable Clean PDF</li>
                </ul>
              </div>
              <div className="flex flex-wrap items-center gap-2.5 pt-2 border-t border-[var(--border)]">
                <Link href="/tailor/new" className={buttonClasses("primary", "sm")}>
                  <FilePlus2 className="w-3.5 h-3.5" />
                  Start new tailoring
                </Link>
                <Link href="/tailor/history?tab=ready" className={buttonClasses("secondary", "sm")}>
                  <FolderKanban className="w-3.5 h-3.5" />
                  Ready 65%+ jobs
                </Link>
                <Link href="/resume" className={buttonClasses("secondary", "sm")}>
                  <FileText className="w-3.5 h-3.5" />
                  Manage resume
                </Link>
              </div>
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}
