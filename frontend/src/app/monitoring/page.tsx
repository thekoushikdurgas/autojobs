"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import {
  IndeterminateCheckbox,
  SelectionActionBar,
  SortableTh,
} from "@/components/ui/DataTable";
import { ErrorDetailButton } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Select,
  Skeleton,
  StatusBanner,
  StatusPill,
  TableSkeleton,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import {
  computeSelectionState,
  downloadCsv,
  toggleAllVisibleSelection,
  toggleRowSelection,
  toggleSort,
  type SortState,
} from "@/lib/table";
import type { MonitoringOverview, MonitoringRun } from "@/lib/types";

type MonitoringSortKey =
  | "company"
  | "adapter"
  | "started_at"
  | "duration_ms"
  | "jobs_discovered"
  | "status"
  | "error_message";

export default function MonitoringPage() {
  const [overview, setOverview] = useState<MonitoringOverview | null>(null);
  const [runs, setRuns] = useState<MonitoringRun[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sort, setSort] = useState<SortState<MonitoringSortKey> | null>({
    key: "started_at",
    direction: "desc",
  });
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const sp = new URLSearchParams();
      sp.set("limit", "100");
      if (statusFilter) sp.set("status", statusFilter);
      sp.set("sort_by", sort?.key ?? "started_at");
      sp.set("sort_dir", sort?.direction ?? "desc");
      const [ov, r] = await Promise.all([
        apiFetch<MonitoringOverview>("/api/v1/monitoring/overview"),
        apiFetch<MonitoringRun[]>(`/api/v1/monitoring/runs?${sp.toString()}`),
      ]);
      setOverview(ov);
      setRuns(r);
      setSelectedIds(new Set());
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load monitoring status and runs."
      );
    } finally {
      setLoading(false);
    }
  }, [statusFilter, sort]);

  useEffect(() => {
    void load();
  }, [load]);

  const runIds = useMemo(() => runs.map((r) => r.id), [runs]);
  const selectionState = useMemo(
    () => computeSelectionState(runIds, selectedIds),
    [runIds, selectedIds]
  );
  const selectedRuns = useMemo(
    () => runs.filter((r) => selectedIds.has(r.id)),
    [runs, selectedIds]
  );

  function handleExportSelected() {
    downloadCsv(
      "infrahirejobs-monitoring-runs.csv",
      [
        "Run ID",
        "Company",
        "Adapter",
        "Started (IST)",
        "Duration (ms)",
        "Discovered",
        "Inserted",
        "Updated",
        "Closed",
        "Reposted",
        "Status",
        "Error",
      ],
      selectedRuns.map((r) => [
        r.id,
        r.company_name || `Source #${r.company_source_id}`,
        r.source_type || "",
        formatIST(r.started_at),
        r.duration_ms ?? "",
        r.jobs_discovered,
        r.jobs_inserted,
        r.jobs_updated,
        r.jobs_closed,
        r.jobs_reposted,
        r.status,
        r.error_message || "",
      ])
    );
    toast.success(`Exported ${selectedRuns.length} monitoring runs to CSV.`);
  }

  return (
    <AppShell
      title="Monitoring & worker health"
      subtitle="Live Celery worker heartbeats, monitoring runs, and source errors"
      actions={
        <div className="flex items-center gap-2">
          <div className="w-36">
            <Select
              aria-label="Filter runs by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="py-1.5 text-xs"
            >
              <option value="">All runs</option>
              <option value="success">Success</option>
              <option value="failed">Failed</option>
              <option value="running">Running</option>
            </Select>
          </div>
          <Button variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-5">
          {error}
        </StatusBanner>
      )}

      {loading && !overview ? (
        <div className="mb-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Card key={i} className="p-5">
              <Skeleton className="h-3.5 w-24 mb-2" />
              <Skeleton className="h-6 w-32" />
            </Card>
          ))}
        </div>
      ) : (
        overview && (
          <div
            className={`mb-6 grid grid-cols-1 sm:grid-cols-2 ${
              overview.worker_scaling ? "lg:grid-cols-5" : "lg:grid-cols-4"
            } gap-4`}
          >
            <Card className="p-5 flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <div className="text-xs font-medium text-[var(--ink-muted)]">Monitor worker</div>
                <StatusPill
                  status={overview.worker_heartbeat.alive ? "online" : "offline"}
                  label={overview.worker_heartbeat.alive ? "Online" : "Offline"}
                />
              </div>
              <div className="text-[11px] font-mono text-[var(--ink-muted)] mt-3 tabular-nums">
                Heartbeat {formatIST(overview.worker_heartbeat.last_heartbeat)}
              </div>
            </Card>

            <Card className="p-5 flex flex-col justify-between">
              <div className="flex items-center justify-between gap-2">
                <div className="text-xs font-medium text-[var(--ink-muted)]">
                  Process &amp; notify worker
                </div>
                <StatusPill
                  status={overview.worker_heartbeat.workers?.process.alive ? "online" : "offline"}
                  label={overview.worker_heartbeat.workers?.process.alive ? "Online" : "Offline"}
                />
              </div>
              <div className="text-[11px] font-mono text-[var(--ink-muted)] mt-3 tabular-nums">
                Heartbeat {formatIST(overview.worker_heartbeat.workers?.process.last_heartbeat)}
              </div>
            </Card>

            <Card className="p-5 flex flex-col justify-between">
              <div className="text-xs font-medium text-[var(--ink-muted)]">Active companies</div>
              <div className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight mt-2">
                {overview.active_companies}{" "}
                <span className="text-base font-normal text-[var(--ink-muted)]">
                  / {overview.total_companies}
                </span>
              </div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-1.5 tabular-nums">
                {overview.total_companies > 0
                  ? `${((overview.active_companies / overview.total_companies) * 100).toFixed(1)}% active coverage`
                  : "No companies configured"}
              </div>
            </Card>

            <Card className="p-5 flex flex-col justify-between">
              <div className="text-xs font-medium text-[var(--ink-muted)]">Failing sources</div>
              <div
                className={`text-2xl font-semibold tabular-nums tracking-tight mt-2 ${
                  overview.failing_sources > 0
                    ? "text-[var(--status-danger)]"
                    : "text-[var(--ink)]"
                }`}
              >
                {overview.failing_sources}
              </div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-1.5">
                {overview.failing_sources > 0 ? "Requires attention" : "All sources healthy"}
              </div>
            </Card>

            {overview.worker_scaling && (
              <Card className="p-5 flex flex-col justify-between">
                <div className="text-xs font-medium text-[var(--ink-muted)]">Worker scaling</div>
                <div className="text-2xl font-semibold text-[var(--ink)] tabular-nums tracking-tight mt-2">
                  {overview.worker_scaling.active_workers}{" "}
                  <span className="text-base font-normal text-[var(--ink-muted)]">
                    / {overview.worker_scaling.min_workers}–{overview.worker_scaling.max_workers}
                  </span>
                </div>
                <div className="text-[11px] font-mono text-[var(--ink-muted)] mt-1.5 tabular-nums">
                  {overview.worker_scaling.cpu_count} vCPU autoscale
                </div>
              </Card>
            )}
          </div>
        )
      )}

      <Card className="overflow-hidden">
        <CardHeader
          title={`Monitoring runs (${runs.length})`}
          description="Recent source polls, adapter durations, and job delta counts"
        />
        <SelectionActionBar
          selectedCount={selectedRuns.length}
          onClear={() => setSelectedIds(new Set())}
        >
          <Button variant="secondary" size="sm" onClick={handleExportSelected}>
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </Button>
        </SelectionActionBar>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)]">
              <tr>
                <th scope="col" className="px-3 py-2.5 w-10 min-w-[40px] max-w-[40px]">
                  <IndeterminateCheckbox
                    checked={selectionState.allSelected}
                    indeterminate={selectionState.someSelected}
                    onChange={() =>
                      setSelectedIds((prev) => toggleAllVisibleSelection(prev, runIds))
                    }
                    ariaLabel="Select all monitoring runs"
                    disabled={runs.length === 0}
                  />
                </th>
                <SortableTh
                  label="Company"
                  direction={sort?.key === "company" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "company"))}
                  className="text-[11px] uppercase tracking-wider"
                />
                <SortableTh
                  label="Adapter"
                  direction={sort?.key === "adapter" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "adapter"))}
                  className="text-[11px] uppercase tracking-wider"
                />
                <SortableTh
                  label="Started (IST)"
                  direction={sort?.key === "started_at" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "started_at"))}
                  className="text-[11px] uppercase tracking-wider"
                />
                <SortableTh
                  label="Duration"
                  direction={sort?.key === "duration_ms" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "duration_ms"))}
                  className="text-[11px] uppercase tracking-wider"
                />
                <SortableTh
                  label="Counts"
                  direction={sort?.key === "jobs_discovered" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "jobs_discovered"))}
                  className="text-[11px] uppercase tracking-wider"
                />
                <SortableTh
                  label="Status"
                  direction={sort?.key === "status" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "status"))}
                  className="text-[11px] uppercase tracking-wider"
                />
                <SortableTh
                  label="Error"
                  direction={sort?.key === "error_message" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "error_message"))}
                  className="text-[11px] uppercase tracking-wider"
                />
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading && runs.length === 0 ? (
                <TableSkeleton rows={6} cols={8} />
              ) : runs.length === 0 ? (
                <tr>
                  <td colSpan={8}>
                    <EmptyState
                      title="No monitoring runs recorded yet"
                      description="Runs appear here once Celery beat schedules source checks."
                    />
                  </td>
                </tr>
              ) : (
                runs.map((r) => {
                  const isSelected = selectedIds.has(r.id);
                  return (
                    <tr
                      key={r.id}
                      className={`transition-colors duration-100 ${
                        isSelected
                          ? "bg-[var(--signal-soft)]/55 hover:bg-[var(--signal-soft)]/75"
                          : "hover:bg-[var(--surface-subtle)]/60"
                      }`}
                    >
                      <td className="px-3 py-2.5 w-10 min-w-[40px] max-w-[40px]">
                        <IndeterminateCheckbox
                          checked={isSelected}
                          onChange={() =>
                            setSelectedIds((prev) => toggleRowSelection(prev, r.id))
                          }
                          ariaLabel={`Select run #${r.id}`}
                        />
                      </td>
                      <td className="px-3 py-2.5 max-w-[180px]">
                        <div className="font-medium text-[var(--ink)] truncate">
                          {r.company_name || `Source #${r.company_source_id}`}
                        </div>
                        {r.source_url && (
                          <div className="font-mono text-[11px] text-[var(--ink-muted)] truncate">
                            {(() => {
                              try {
                                return new URL(r.source_url).hostname;
                              } catch {
                                return r.source_url;
                              }
                            })()}
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        {r.source_type ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-xs capitalize text-[var(--ink-secondary)]">
                            {r.source_type}
                          </span>
                        ) : (
                          <span className="font-mono text-xs text-[var(--ink-muted)]">—</span>
                        )}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-xs text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                        {formatIST(r.started_at)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-xs text-[var(--ink-secondary)] tabular-nums whitespace-nowrap">
                        {r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(1)}s` : "—"}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-xs text-[var(--ink-secondary)] tabular-nums whitespace-nowrap">
                        {r.jobs_discovered} (+{r.jobs_inserted} / ~{r.jobs_updated} / -
                        {r.jobs_closed} / ↻{r.jobs_reposted})
                      </td>
                      <td className="px-3 py-2.5">
                        <StatusPill status={r.status} />
                      </td>
                      <td className="px-3 py-2.5">
                        <ErrorDetailButton
                          error={r.error_message}
                          title={`Run #${r.id} error`}
                        />
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </AppShell>
  );
}
