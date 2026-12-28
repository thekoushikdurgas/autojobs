"use client";

import Link from "next/link";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
  type RowSelectionState,
  type SortingState,
  type Updater,
} from "@tanstack/react-table";
import {
  Download,
  ExternalLink,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import {
  IndeterminateCheckbox,
  Pagination,
  SelectionActionBar,
  SortIcon,
} from "@/components/ui/DataTable";
import { EligibilityBadge, ScoreBadge } from "@/components/ui/ScoreBadge";
import {
  Button,
  Card,
  EmptyState,
  Input,
  Select,
  StatusBanner,
  StatusPill,
  TableSkeleton,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { downloadCsv } from "@/lib/table";
import type { Company, JobListItem } from "@/lib/types";

const PAGE_SIZE = 50;

function JobsPageInner() {
  const searchParams = useSearchParams();

  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [fetchErr, setFetchErr] = useState<string | null>(null);

  const [qInput, setQInput] = useState(() => searchParams.get("q") ?? "");
  const [q, setQ] = useState(() => searchParams.get("q") ?? "");
  const [companyId, setCompanyId] = useState(() => searchParams.get("company_id") ?? "");
  const [status, setStatus] = useState(() => searchParams.get("status") ?? "");
  const [eligibility, setEligibility] = useState(
    () => searchParams.get("location_eligibility") ?? ""
  );
  const [workMode, setWorkMode] = useState(() => searchParams.get("work_mode") ?? "");
  const [minScore, setMinScore] = useState(() => searchParams.get("min_score") ?? "");
  const [tailored, setTailored] = useState(() => searchParams.get("tailored") ?? "");
  const [repostedOnly, setRepostedOnly] = useState(
    () => searchParams.get("reposted_only") === "true"
  );
  const [sortBy, setSortBy] = useState(() => {
    const sb = searchParams.get("sort_by") ?? "first_seen_at";
    return sb === "latest_score" ? "score" : sb;
  });
  const [page, setPage] = useState(() => {
    const p = Number(searchParams.get("page") ?? "0");
    return Number.isFinite(p) && p >= 0 ? Math.floor(p) : 0;
  });

  const [sorting, setSorting] = useState<SortingState>(() => {
    const sb = searchParams.get("sort_by") ?? "first_seen_at";
    const sd = searchParams.get("sort_dir") !== "asc";
    return [{ id: sb === "score" ? "latest_score" : sb, desc: sd }];
  });
  const [rowSelection, setRowSelection] = useState<RowSelectionState>({});
  const [selectAllMatching, setSelectAllMatching] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);

  const initialSearchRef = useRef(searchParams.toString());

  useEffect(() => {
    try {
      const cachedCo = window.sessionStorage.getItem("autojobs_companies_swr_v1");
      if (cachedCo) {
        setCompanies(JSON.parse(cachedCo) as Company[]);
      }
      if (!initialSearchRef.current) {
        const cachedJobs = window.sessionStorage.getItem("autojobs_jobs_swr_v1");
        if (cachedJobs) {
          const parsed = JSON.parse(cachedJobs) as { total: number; items: JobListItem[] };
          if (Array.isArray(parsed.items)) {
            setJobs(parsed.items);
            setTotal(parsed.total ?? parsed.items.length);
            setLoading(false);
          }
        }
      }
    } catch {
      /* ignore storage errors */
    }
    // Companies list is shared/cached — load once on mount (not on every filter change).
    apiFetch<Company[]>("/api/v1/companies")
      .then((list) => {
        setCompanies(list);
        try {
          window.sessionStorage.setItem("autojobs_companies_swr_v1", JSON.stringify(list));
        } catch {
          /* ignore storage errors */
        }
      })
      .catch(() => { });
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(qInput);
      setPage((prev) => (qInput === q ? prev : 0));
    }, 300);
    return () => clearTimeout(timer);
  }, [qInput, q]);

  useEffect(() => {
    const sp = new URLSearchParams();
    if (q.trim()) sp.set("q", q.trim());
    if (companyId) sp.set("company_id", companyId);
    if (status) sp.set("status", status);
    if (eligibility) sp.set("location_eligibility", eligibility);
    if (workMode) sp.set("work_mode", workMode);
    if (minScore) sp.set("min_score", minScore);
    if (tailored) sp.set("tailored", tailored);
    if (repostedOnly) sp.set("reposted_only", "true");
    const activeSort = sorting[0];
    const effectiveSortBy = activeSort ? activeSort.id : sortBy;
    const effectiveSortDir = activeSort ? (activeSort.desc ? "desc" : "asc") : "desc";
    if (effectiveSortBy !== "first_seen_at") sp.set("sort_by", effectiveSortBy);
    if (effectiveSortDir !== "desc") sp.set("sort_dir", effectiveSortDir);
    if (page > 0) sp.set("page", String(page));

    const qs = sp.toString();
    const targetUrl = `/jobs${qs ? `?${qs}` : ""}`;
    if (typeof window !== "undefined" && window.location.pathname + window.location.search !== targetUrl) {
      window.history.replaceState(null, "", targetUrl);
    }
  }, [q, companyId, status, eligibility, workMode, minScore, tailored, repostedOnly, sortBy, sorting, page]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (companyId) params.set("company_id", companyId);
    if (status) params.set("status", status);
    if (eligibility) params.set("location_eligibility", eligibility);
    if (workMode) params.set("work_mode", workMode);
    if (minScore === "unscored") {
      params.set("unscored_only", "true");
    } else if (minScore) {
      params.set("min_score", minScore);
    }
    if (tailored) params.set("tailored", tailored);
    if (repostedOnly) params.set("reposted_only", "true");
    const activeSort = sorting[0];
    const effectiveSortBy = activeSort ? activeSort.id : sortBy;
    const effectiveSortDir = activeSort ? (activeSort.desc ? "desc" : "asc") : "desc";
    params.set("sort_by", effectiveSortBy);
    params.set("sort_dir", effectiveSortDir);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(page * PAGE_SIZE));

    setLoading(true);
    setFetchErr(null);
    setRowSelection({});
    setSelectAllMatching(false);
    apiFetch<{ total: number; items: JobListItem[] }>(`/api/v1/jobs?${params.toString()}`)
      .then((res) => {
        setJobs(res.items);
        setTotal(res.total);
        if (
          !q.trim() &&
          !companyId &&
          !status &&
          !eligibility &&
          !workMode &&
          !minScore &&
          !tailored &&
          !repostedOnly &&
          effectiveSortBy === "first_seen_at" &&
          effectiveSortDir === "desc" &&
          page === 0
        ) {
          try {
            window.sessionStorage.setItem("autojobs_jobs_swr_v1", JSON.stringify(res));
          } catch {
            /* ignore storage errors */
          }
        }
      })
      .catch((err) => {
        setFetchErr(err instanceof ApiError ? err.message : "Could not load discovered jobs.");
      })
      .finally(() => setLoading(false));
  }, [q, companyId, status, eligibility, workMode, minScore, tailored, repostedOnly, sortBy, sorting, page, reloadTick]);

  function handleSortingChange(updater: Updater<SortingState>) {
    setSorting((prev) => {
      const next = typeof updater === "function" ? updater(prev) : updater;
      if (next.length > 0) {
        const id = next[0].id;
        if (id === "latest_score") setSortBy("score");
        else setSortBy(id);
      } else {
        setSortBy("first_seen_at");
      }
      return next;
    });
    setPage(0);
  }

  const activeChips = useMemo(() => {
    const chips: Array<{ key: string; label: string; clear: () => void }> = [];
    if (q.trim()) {
      chips.push({
        key: "q",
        label: `Search: "${q.trim()}"`,
        clear: () => {
          setQInput("");
          setQ("");
          setPage(0);
        },
      });
    }
    if (companyId) {
      const co = companies.find((c) => String(c.id) === companyId);
      chips.push({
        key: "company",
        label: `Company: ${co?.name || `#${companyId}`}`,
        clear: () => {
          setCompanyId("");
          setPage(0);
        },
      });
    }
    if (eligibility) {
      chips.push({
        key: "eligibility",
        label: `Eligibility: ${eligibility.replace("_", " ")}`,
        clear: () => {
          setEligibility("");
          setPage(0);
        },
      });
    }
    if (workMode) {
      chips.push({
        key: "workMode",
        label: `Mode: ${workMode}`,
        clear: () => {
          setWorkMode("");
          setPage(0);
        },
      });
    }
    if (status) {
      chips.push({
        key: "status",
        label: `Status: ${status}`,
        clear: () => {
          setStatus("");
          setPage(0);
        },
      });
    }
    if (minScore) {
      chips.push({
        key: "minScore",
        label: minScore === "unscored" ? "Unscored only" : `Score >= ${minScore}%`,
        clear: () => {
          setMinScore("");
          setPage(0);
        },
      });
    }
    if (tailored) {
      chips.push({
        key: "tailored",
        label: tailored === "tailored" ? "Tailored only" : "Untailored only",
        clear: () => {
          setTailored("");
          setPage(0);
        },
      });
    }
    if (repostedOnly) {
      chips.push({
        key: "repost",
        label: "Reposts only",
        clear: () => {
          setRepostedOnly(false);
          setPage(0);
        },
      });
    }
    return chips;
  }, [q, companyId, companies, eligibility, workMode, status, minScore, tailored, repostedOnly]);

  function resetFilters() {
    setQInput("");
    setQ("");
    setCompanyId("");
    setStatus("");
    setEligibility("");
    setWorkMode("");
    setMinScore("");
    setTailored("");
    setRepostedOnly(false);
    setSortBy("first_seen_at");
    setSorting([{ id: "first_seen_at", desc: true }]);
    setRowSelection({});
    setSelectAllMatching(false);
    setPage(0);
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const columns = useMemo<ColumnDef<JobListItem>[]>(
    () => [
      {
        id: "select",
        enableSorting: false,
        header: ({ table }) => (
          <IndeterminateCheckbox
            checked={table.getIsAllRowsSelected()}
            indeterminate={table.getIsSomeRowsSelected()}
            onChange={table.getToggleAllRowsSelectedHandler() as () => void}
            ariaLabel="Select all jobs on this page"
            disabled={jobs.length === 0}
          />
        ),
        cell: ({ row }) => (
          <IndeterminateCheckbox
            checked={row.getIsSelected()}
            onChange={row.getToggleSelectedHandler() as () => void}
            ariaLabel={`Select ${row.original.title}`}
          />
        ),
      },
      {
        id: "title",
        header: "Role",
        accessorFn: (row) => `${row.title} ${row.company_name}`,
        cell: ({ row }) => (
          <div className="min-w-0 max-w-[190px]">
            <Link
              href={`/jobs/${row.original.id}`}
              title={row.original.title}
              className="font-medium text-[var(--ink)] hover:text-[var(--signal)] hover:underline line-clamp-2 break-words"
            >
              {row.original.title}
            </Link>
            <div className="text-xs text-[var(--ink-muted)] mt-0.5 flex items-center gap-1.5 min-w-0">
              <span className="truncate" title={row.original.company_name}>
                {row.original.company_name}
              </span>
              {row.original.repost_of_job_id && (
                <span className="px-1.5 py-0.5 rounded bg-[var(--signal-soft)] text-[var(--signal-hover)] text-[11px] font-medium whitespace-nowrap shrink-0">
                  Repost
                </span>
              )}
            </div>
          </div>
        ),
      },
      {
        id: "location",
        header: "Location",
        accessorFn: (row) => row.locations.join(", "),
        cell: ({ row }) => {
          const locText = row.original.locations.join(", ") || "Unknown";
          return (
            <div className="text-xs max-w-[115px]">
              <div className="text-[var(--ink)] truncate" title={locText}>
                {locText}
              </div>
              <div className="text-[var(--ink-muted)] capitalize mt-0.5">
                {row.original.work_mode}
              </div>
            </div>
          );
        },
      },
      {
        id: "location_eligibility",
        header: "Eligibility",
        accessorKey: "location_eligibility",
        cell: ({ row }) => <EligibilityBadge status={row.original.location_eligibility} />,
      },
      {
        id: "latest_score",
        header: "Score",
        accessorKey: "latest_score",
        cell: ({ row }) => <ScoreBadge score={row.original.latest_score} />,
      },
      {
        id: "status",
        header: "Status",
        accessorKey: "status",
        cell: ({ row }) => <StatusPill status={row.original.status} />,
      },
      {
        id: "tailoring",
        header: "Tailoring",
        enableSorting: false,
        cell: ({ row }) => {
          const run = row.original.latest_tailoring_run;
          if (!run) {
            return <span className="text-xs text-[var(--ink-muted)]">—</span>;
          }
          return (
            <Link
              href={`/tailor/runs/${run.run_id}`}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal-hover)] text-[11px] font-medium whitespace-nowrap hover:underline"
            >
              {run.pdf_ready ? "PDF ready" : "Tailored"}
            </Link>
          );
        },
      },
      {
        id: "first_seen_at",
        header: "Seen (IST)",
        accessorKey: "first_seen_at",
        cell: ({ row }) => (
          <span className="text-xs font-mono text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
            {formatIST(row.original.first_seen_at)}
          </span>
        ),
      },
      {
        id: "apply",
        header: "",
        enableSorting: false,
        cell: ({ row }) =>
          row.original.apply_url ? (
            <a
              href={row.original.apply_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--signal)] hover:text-[var(--signal-hover)] hover:underline whitespace-nowrap"
            >
              Apply
              <ExternalLink className="w-3 h-3" />
            </a>
          ) : null,
      },
    ],
    [jobs.length]
  );

  function handleRowSelectionChange(updater: Updater<RowSelectionState>) {
    setSelectAllMatching(false);
    setRowSelection(updater);
  }

  const table = useReactTable({
    data: jobs,
    columns,
    state: { sorting, rowSelection },
    getRowId: (row) => String(row.id),
    enableRowSelection: true,
    manualSorting: true,
    onSortingChange: handleSortingChange,
    onRowSelectionChange: handleRowSelectionChange,
    getCoreRowModel: getCoreRowModel(),
  });

  const selectedJobs = table.getSelectedRowModel().rows.map((r) => r.original);
  const effectiveSelectedCount = selectAllMatching ? total : selectedJobs.length;
  const highMatchOnPageCount = useMemo(
    () => jobs.filter((j) => j.latest_score != null && j.latest_score >= 65).length,
    [jobs]
  );
  const unscoredOnPageCount = useMemo(
    () => jobs.filter((j) => j.latest_score == null).length,
    [jobs]
  );

  function selectRowsByIds(ids: number[], allMatching = false) {
    const next: RowSelectionState = {};
    for (const id of ids) {
      next[String(id)] = true;
    }
    setRowSelection(next);
    setSelectAllMatching(allMatching);
  }

  function handleSelectPage() {
    selectRowsByIds(jobs.map((j) => j.id), false);
  }

  function handleSelectAllMatching() {
    selectRowsByIds(jobs.map((j) => j.id), total > jobs.length);
  }

  function handleSelectHighMatchOnPage() {
    selectRowsByIds(
      jobs.filter((j) => j.latest_score != null && j.latest_score >= 65).map((j) => j.id),
      false
    );
  }

  function handleSelectUnscoredOnPage() {
    selectRowsByIds(
      jobs.filter((j) => j.latest_score == null).map((j) => j.id),
      false
    );
  }

  function handleClearSelection() {
    setRowSelection({});
    setSelectAllMatching(false);
  }

  function handleQuickSelectChange(value: string) {
    if (value === "page") handleSelectPage();
    else if (value === "all") handleSelectAllMatching();
    else if (value === "high") handleSelectHighMatchOnPage();
    else if (value === "unscored") handleSelectUnscoredOnPage();
    else if (value === "clear") handleClearSelection();
  }

  function buildBulkPayload() {
    if (selectAllMatching) {
      return {
        select_all_matching: true,
        q: q.trim() || undefined,
        company_id: companyId ? Number(companyId) : undefined,
        status: status || undefined,
        location_eligibility: eligibility || undefined,
        work_mode: workMode || undefined,
        min_score: minScore && minScore !== "unscored" ? Number(minScore) : undefined,
        unscored_only: minScore === "unscored",
        reposted_only: repostedOnly,
      };
    }
    return { job_ids: selectedJobs.map((j) => j.id) };
  }

  async function handleExportSelected() {
    let exportRows = selectedJobs;
    if (selectAllMatching) {
      setBulkBusy(true);
      try {
        const params = new URLSearchParams();
        if (q.trim()) params.set("q", q.trim());
        if (companyId) params.set("company_id", companyId);
        if (status) params.set("status", status);
        if (eligibility) params.set("location_eligibility", eligibility);
        if (workMode) params.set("work_mode", workMode);
        if (minScore === "unscored") params.set("unscored_only", "true");
        else if (minScore) params.set("min_score", minScore);
        if (repostedOnly) params.set("reposted_only", "true");
        params.set("limit", "200");
        params.set("offset", "0");
        const res = await apiFetch<{ total: number; items: JobListItem[] }>(
          `/api/v1/jobs?${params.toString()}`
        );
        exportRows = res.items;
      } catch (err) {
        toast.error(err instanceof ApiError ? err.message : "Failed to fetch matching jobs for export.");
        return;
      } finally {
        setBulkBusy(false);
      }
    }

    downloadCsv(
      "infrahirejobs-selected-jobs.csv",
      [
        "ID",
        "Title",
        "Company",
        "Locations",
        "Work Mode",
        "Eligibility",
        "Match Score",
        "Status",
        "First Seen (IST)",
        "Apply URL",
      ],
      exportRows.map((j) => [
        j.id,
        j.title,
        j.company_name,
        j.locations.join("; "),
        j.work_mode,
        j.location_eligibility,
        j.latest_score != null ? j.latest_score.toFixed(1) : "",
        j.status,
        formatIST(j.first_seen_at),
        j.apply_url || "",
      ])
    );
    toast.success(
      `Exported ${exportRows.length} job${exportRows.length === 1 ? "" : "s"} to CSV${selectAllMatching && total > exportRows.length ? ` (first ${exportRows.length} of ${total})` : ""
      }.`
    );
  }

  async function handleBulkRescore() {
    if (effectiveSelectedCount === 0) return;
    setBulkBusy(true);
    try {
      const res = await apiFetch<{ scored: number; queued?: number }>("/api/v1/jobs/bulk-rescore", {
        method: "POST",
        body: JSON.stringify(buildBulkPayload()),
      });
      if (res.queued) {
        toast.success(`Queued ${res.queued} selected jobs for background re-scoring.`);
      } else {
        toast.success(`Re-scored ${res.scored} selected job${res.scored === 1 ? "" : "s"}.`);
      }
      handleClearSelection();
      setReloadTick((t) => t + 1);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Failed to re-score selected jobs.");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleBulkTailor() {
    if (effectiveSelectedCount === 0) return;
    setBulkBusy(true);
    try {
      const res = await apiFetch<{ queued: number }>("/api/v1/jobs/bulk-tailor", {
        method: "POST",
        body: JSON.stringify(buildBulkPayload()),
      });
      toast.success(
        `Queued ResumeForge tailoring for ${res.queued} selected job${res.queued === 1 ? "" : "s"}.`
      );
      handleClearSelection();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Failed to queue tailoring runs.");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleBulkNotify() {
    if (effectiveSelectedCount === 0) return;
    setBulkBusy(true);
    try {
      const res = await apiFetch<{ sent: number; failed: number }>("/api/v1/jobs/bulk-notify", {
        method: "POST",
        body: JSON.stringify(buildBulkPayload()),
      });
      toast.success(
        `Sent ${res.sent} Telegram alert${res.sent === 1 ? "" : "s"}${res.failed > 0 ? ` (${res.failed} failed)` : ""
        }.`
      );
      handleClearSelection();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Failed to send Telegram alerts.");
    } finally {
      setBulkBusy(false);
    }
  }

  return (
    <AppShell
      title="Discovered jobs"
      subtitle={
        loading
          ? "Loading discovered roles..."
          : `Showing ${jobs.length} of ${total} stored roles across monitored companies`
      }
      actions={
        activeChips.length > 0 ? (
          <Button variant="ghost" size="sm" onClick={resetFilters}>
            <RotateCcw className="w-3.5 h-3.5" />
            Reset filters ({activeChips.length})
          </Button>
        ) : undefined
      }
    >
      {fetchErr && (
        <StatusBanner tone="danger" className="mb-4">
          {fetchErr}
        </StatusBanner>
      )}

      {/* Filters Bar */}
      <Card className="mb-5 p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="relative">
            <Search
              className="w-4 h-4 text-[var(--ink-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <Input
              aria-label="Search jobs"
              value={qInput}
              onChange={(e) => setQInput(e.target.value)}
              placeholder="Search title or description..."
              className="pl-9"
            />
          </div>

          <Select
            aria-label="Filter by company"
            value={companyId}
            onChange={(e) => {
              setCompanyId(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All companies</option>
            {companies.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
              </option>
            ))}
          </Select>

          <Select
            aria-label="Filter by location eligibility"
            value={eligibility}
            onChange={(e) => {
              setEligibility(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All locations</option>
            <option value="eligible">Eligible (India / Remote)</option>
            <option value="ineligible">Ineligible</option>
            <option value="needs_review">Needs review</option>
            <option value="pending">Pending</option>
          </Select>

          <Select
            aria-label="Filter by work mode"
            value={workMode}
            onChange={(e) => {
              setWorkMode(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All work modes</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">Onsite</option>
            <option value="unknown">Unknown</option>
          </Select>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-center">
          <Select
            aria-label="Filter by status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="closed">Closed</option>
          </Select>

          <Select
            aria-label="Filter by minimum score"
            value={minScore}
            onChange={(e) => {
              setMinScore(e.target.value);
              setPage(0);
            }}
          >
            <option value="">Any score</option>
            <option value="80">80%+ (Excellent)</option>
            <option value="65">65%+ (Alert threshold)</option>
            <option value="50">50%+</option>
            <option value="unscored">Unscored</option>
          </Select>

          <Select
            aria-label="Sort jobs"
            value={sortBy}
            onChange={(e) => {
              const next = e.target.value;
              setSortBy(next);
              if (next === "score") {
                setSorting([{ id: "latest_score", desc: true }]);
              } else if (next === "first_seen_at") {
                setSorting([{ id: "first_seen_at", desc: true }]);
              } else if (next === "last_seen_at") {
                setSorting([]);
              } else {
                setSorting([{ id: next, desc: false }]);
              }
              setPage(0);
            }}
          >
            <option value="first_seen_at">Sort: Newest first</option>
            <option value="score">Sort: Highest match score</option>
            <option value="last_seen_at">Sort: Recently seen</option>
            <option value="title">Sort: Role (A–Z)</option>
            <option value="location">Sort: Location</option>
            <option value="location_eligibility">Sort: Eligibility</option>
            <option value="status">Sort: Status</option>
          </Select>

          <Select
            aria-label="Filter by tailoring"
            value={tailored}
            onChange={(e) => {
              setTailored(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All tailoring</option>
            <option value="tailored">Tailored only</option>
            <option value="untailored">Untailored only</option>
          </Select>

          <label className="inline-flex items-center gap-2 text-sm text-[var(--ink-secondary)] px-1 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={repostedOnly}
              onChange={(e) => {
                setRepostedOnly(e.target.checked);
                setPage(0);
              }}
              className="rounded border-[var(--border-strong)] accent-[var(--signal)] w-4 h-4"
            />
            Reposts only
          </label>
        </div>

        {activeChips.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pt-2.5 border-t border-[var(--border)]">
            <span className="text-xs font-medium text-[var(--ink-muted)] mr-1">Active:</span>
            {activeChips.map((chip) => (
              <button
                key={chip.key}
                type="button"
                onClick={chip.clear}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-[var(--signal-soft)] text-[var(--signal-hover)] border border-[var(--signal-border)] text-xs font-medium hover:bg-[var(--signal-soft)]/80 cursor-pointer"
              >
                <span>{chip.label}</span>
                <X className="w-3 h-3" aria-hidden="true" />
              </button>
            ))}
          </div>
        )}
      </Card>

      {/* TanStack Table */}
      <Card className="overflow-hidden">
        {effectiveSelectedCount === 0 && jobs.length > 0 && (
          <div className="px-4 py-2 border-b border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <Select
                aria-label="Quick select jobs"
                value=""
                onChange={(e) => handleQuickSelectChange(e.target.value)}
                className="w-[176px] h-[30px] py-0.5 px-2.5 text-xs"
              >
                <option value="" disabled>
                  Select jobs...
                </option>
                <option value="page">Select page ({jobs.length})</option>
                {total > jobs.length && (
                  <option value="all">Select all matching ({total})</option>
                )}
                {highMatchOnPageCount > 0 && (
                  <option value="high">Select ≥ 65% on page ({highMatchOnPageCount})</option>
                )}
                {unscoredOnPageCount > 0 && (
                  <option value="unscored">
                    Select unscored on page ({unscoredOnPageCount})
                  </option>
                )}
              </Select>
              {total > jobs.length && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={handleSelectAllMatching}
                  className="text-xs text-[var(--signal)] hover:text-[var(--signal-hover)]"
                >
                  Select all {total} matching
                </Button>
              )}
            </div>
            <span className="text-[var(--ink-muted)] tabular-nums">
              {jobs.length} on page · {total} total
            </span>
          </div>
        )}

        <SelectionActionBar
          selectedCount={effectiveSelectedCount}
          totalSelectableCount={selectAllMatching ? undefined : total}
          onSelectAllTotal={handleSelectAllMatching}
          onClear={handleClearSelection}
        >
          <Select
            aria-label="Change job selection"
            value=""
            onChange={(e) => handleQuickSelectChange(e.target.value)}
            className="w-[164px] h-[34px] py-1 px-2.5 text-xs bg-[var(--surface)]"
          >
            <option value="" disabled>
              Selection...
            </option>
            <option value="page">Page only ({jobs.length})</option>
            {total > jobs.length && (
              <option value="all">All matching ({total})</option>
            )}
            {highMatchOnPageCount > 0 && (
              <option value="high">≥ 65% on page ({highMatchOnPageCount})</option>
            )}
            {unscoredOnPageCount > 0 && (
              <option value="unscored">Unscored on page ({unscoredOnPageCount})</option>
            )}
            <option value="clear">Clear selection</option>
          </Select>
          <Button variant="secondary" size="sm" disabled={bulkBusy} onClick={handleBulkRescore}>
            <RefreshCw className={`w-3.5 h-3.5 ${bulkBusy ? "animate-spin" : ""}`} />
            Re-score
          </Button>
          <Button variant="primary" size="sm" disabled={bulkBusy} onClick={handleBulkTailor}>
            <Sparkles className="w-3.5 h-3.5" />
            Tailor resume
          </Button>
          <Button variant="secondary" size="sm" disabled={bulkBusy} onClick={handleBulkNotify}>
            <Send className="w-3.5 h-3.5" />
            Send Telegram
          </Button>
          <Button variant="secondary" size="sm" disabled={bulkBusy} onClick={handleExportSelected}>
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </Button>
        </SelectionActionBar>

        {/* Mobile Card View (< md) */}
        <div className="md:hidden divide-y divide-[var(--border)]">
          {loading && jobs.length === 0 ? (
            <div className="p-4 space-y-3">
              {Array.from({ length: 4 }).map((_, i) => (
                <div key={i} className="h-24 rounded-[var(--radius-md)] bg-[var(--surface-subtle)] animate-pulse" />
              ))}
            </div>
          ) : jobs.length === 0 ? (
            <div className="p-4">
              <EmptyState
                title="No jobs match your filters"
                description="Try clearing search keywords, company filters, or score thresholds."
              />
            </div>
          ) : (
            jobs.map((job) => (
              <div key={job.id} className="p-4 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <Link
                      href={`/jobs/${job.id}`}
                      className="text-sm font-semibold text-[var(--ink)] hover:text-[var(--signal)] line-clamp-2"
                    >
                      {job.title}
                    </Link>
                    <div className="text-xs text-[var(--ink-secondary)] mt-0.5">
                      {job.company_name} · {job.work_mode || "unknown"}
                    </div>
                  </div>
                  <ScoreBadge score={job.latest_score} />
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-1.5">
                    <EligibilityBadge status={job.location_eligibility} />
                    <StatusPill status={job.status} />
                  </div>
                  {job.apply_url && (
                    <a
                      href={job.apply_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-[var(--signal)] hover:underline"
                    >
                      Apply
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-[11px] uppercase tracking-wider font-semibold text-[var(--ink-muted)]">
              {table.getHeaderGroups().map((hg) => (
                <tr key={hg.id}>
                  {hg.headers.map((header) => {
                    const canSort = header.column.getCanSort();
                    const sorted = header.column.getIsSorted();
                    const ariaSort = canSort
                      ? sorted === "asc"
                        ? "ascending"
                        : sorted === "desc"
                          ? "descending"
                          : "none"
                      : undefined;

                    return (
                      <th
                        key={header.id}
                        scope="col"
                        aria-sort={ariaSort}
                        className={`px-3 py-2.5 font-semibold whitespace-nowrap ${header.id === "select" ? "w-9 min-w-[36px] max-w-[36px]" : ""
                          }`}
                      >
                        {canSort ? (
                          <button
                            type="button"
                            onClick={header.column.getToggleSortingHandler()}
                            className={`group inline-flex items-center gap-1.5 cursor-pointer select-none rounded-[var(--radius-sm)] py-0.5 -my-0.5 transition-colors duration-150 ${sorted
                              ? "text-[var(--ink)] font-semibold"
                              : "text-[var(--ink-secondary)] hover:text-[var(--ink)]"
                              }`}
                          >
                            <span>
                              {flexRender(header.column.columnDef.header, header.getContext())}
                            </span>
                            <SortIcon direction={sorted} />
                          </button>
                        ) : (
                          flexRender(header.column.columnDef.header, header.getContext())
                        )}
                      </th>
                    );
                  })}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <TableSkeleton rows={6} cols={columns.length} />
              ) : jobs.length === 0 ? (
                <tr>
                  <td colSpan={columns.length}>
                    <EmptyState
                      title="No jobs match the current filters"
                      description="Try clearing one or more filters to widen the results."
                      action={
                        activeChips.length > 0 ? (
                          <Button variant="secondary" size="sm" onClick={resetFilters}>
                            Reset filters
                          </Button>
                        ) : undefined
                      }
                    />
                  </td>
                </tr>
              ) : (
                table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className={`transition-colors duration-100 ${row.getIsSelected()
                      ? "bg-[var(--signal-soft)]/55 hover:bg-[var(--signal-soft)]/75"
                      : "hover:bg-[var(--surface-subtle)]/60"
                      }`}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-3 py-3 align-middle">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>

      <Pagination
        page={page}
        totalPages={totalPages}
        summary={loading ? "Loading..." : `Page ${page + 1} of ${totalPages} (${total} total)`}
        onPageChange={setPage}
      />
    </AppShell>
  );
}

export default function JobsPage() {
  return (
    <Suspense fallback={null}>
      <JobsPageInner />
    </Suspense>
  );
}
