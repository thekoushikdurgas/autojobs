"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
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
  RotateCcw,
  Search,
} from "lucide-react";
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
  StatusPill,
  TableSkeleton,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { downloadCsv } from "@/lib/table";
import type { Company, JobListItem } from "@/lib/types";

const PAGE_SIZE = 50;

export default function JobsPage() {
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  const [qInput, setQInput] = useState("");
  const [q, setQ] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [status, setStatus] = useState("");
  const [eligibility, setEligibility] = useState("");
  const [workMode, setWorkMode] = useState("");
  const [minScore, setMinScore] = useState("");
  const [repostedOnly, setRepostedOnly] = useState(false);
  const [sortBy, setSortBy] = useState("first_seen_at");
  const [page, setPage] = useState(0);

  const [sorting, setSorting] = useState<SortingState>([{ id: "first_seen_at", desc: true }]);
  const [rowSelection, setRowSelection] = useState<RowSelectionState>({});

  useEffect(() => {
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      const cid = sp.get("company_id");
      if (cid) setCompanyId(cid);
    }
    apiFetch<Company[]>("/api/v1/companies")
      .then(setCompanies)
      .catch(() => { });
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(qInput);
      setPage(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [qInput]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (companyId) params.set("company_id", companyId);
    if (status) params.set("status", status);
    if (eligibility) params.set("location_eligibility", eligibility);
    if (workMode) params.set("work_mode", workMode);
    if (minScore) params.set("min_score", minScore);
    if (repostedOnly) params.set("reposted_only", "true");
    const activeSort = sorting[0];
    const effectiveSortBy = activeSort ? activeSort.id : sortBy;
    const effectiveSortDir = activeSort ? (activeSort.desc ? "desc" : "asc") : "desc";
    params.set("sort_by", effectiveSortBy);
    params.set("sort_dir", effectiveSortDir);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(page * PAGE_SIZE));

    setLoading(true);
    setRowSelection({});
    apiFetch<{ total: number; items: JobListItem[] }>(`/api/v1/jobs?${params.toString()}`)
      .then((res) => {
        setJobs(res.items);
        setTotal(res.total);
      })
      .finally(() => setLoading(false));
  }, [q, companyId, status, eligibility, workMode, minScore, repostedOnly, sortBy, sorting, page]);

  function handleSortingChange(updater: Updater<SortingState>) {
    setSorting((prev) => {
      const next = typeof updater === "function" ? updater(prev) : updater;
      if (next.length > 0) {
        const id = next[0].id;
        if (id === "latest_score") setSortBy("score");
        else if (id === "first_seen_at") setSortBy("first_seen_at");
      } else {
        setSortBy("first_seen_at");
      }
      return next;
    });
    setPage(0);
  }

  const activeFilterCount = [
    qInput.trim(),
    companyId,
    status,
    eligibility,
    workMode,
    minScore,
    repostedOnly ? "1" : "",
  ].filter(Boolean).length;

  function resetFilters() {
    setQInput("");
    setQ("");
    setCompanyId("");
    setStatus("");
    setEligibility("");
    setWorkMode("");
    setMinScore("");
    setRepostedOnly(false);
    setSortBy("first_seen_at");
    setSorting([{ id: "first_seen_at", desc: true }]);
    setRowSelection({});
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
          <div className="min-w-[200px]">
            <Link
              href={`/jobs/${row.original.id}`}
              className="font-medium text-[var(--ink)] hover:text-[var(--signal)] hover:underline"
            >
              {row.original.title}
            </Link>
            <div className="text-xs text-[var(--ink-muted)] mt-0.5 flex items-center gap-1.5">
              <span>{row.original.company_name}</span>
              {row.original.repost_of_job_id && (
                <span className="px-1.5 py-0.25 rounded bg-[var(--signal-soft)] text-[var(--signal-hover)] text-[11px] font-medium">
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
        cell: ({ row }) => (
          <div className="text-xs">
            <div className="text-[var(--ink)]">
              {row.original.locations.join(", ") || "Unknown"}
            </div>
            <div className="text-[var(--ink-muted)] capitalize mt-0.5">
              {row.original.work_mode}
            </div>
          </div>
        ),
      },
      {
        id: "location_eligibility",
        header: "Eligibility",
        accessorKey: "location_eligibility",
        cell: ({ row }) => <EligibilityBadge status={row.original.location_eligibility} />,
      },
      {
        id: "latest_score",
        header: "Match score",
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
        id: "first_seen_at",
        header: "First seen (IST)",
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

  const table = useReactTable({
    data: jobs,
    columns,
    state: { sorting, rowSelection },
    getRowId: (row) => String(row.id),
    enableRowSelection: true,
    manualSorting: true,
    onSortingChange: handleSortingChange,
    onRowSelectionChange: setRowSelection,
    getCoreRowModel: getCoreRowModel(),
  });

  const selectedJobs = table.getSelectedRowModel().rows.map((r) => r.original);

  function handleExportSelected() {
    downloadCsv(
      "autojobs-selected-jobs.csv",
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
      selectedJobs.map((j) => [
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
  }

  return (
    <AppShell
      title="Discovered jobs"
      subtitle={`Showing ${jobs.length} of ${total} stored roles across monitored companies`}
      actions={
        activeFilterCount > 0 ? (
          <Button variant="ghost" size="sm" onClick={resetFilters}>
            <RotateCcw className="w-3.5 h-3.5" />
            Reset filters ({activeFilterCount})
          </Button>
        ) : undefined
      }
    >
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

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 items-center">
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
              } else {
                setSorting([]);
              }
              setPage(0);
            }}
          >
            <option value="first_seen_at">Sort: Newest first</option>
            <option value="score">Sort: Highest match score</option>
            <option value="last_seen_at">Sort: Recently seen</option>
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
      </Card>

      {/* TanStack Table */}
      <Card className="overflow-hidden">
        <SelectionActionBar
          selectedCount={selectedJobs.length}
          onClear={() => setRowSelection({})}
        >
          <Button variant="secondary" size="sm" onClick={handleExportSelected}>
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </Button>
        </SelectionActionBar>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-xs font-medium text-[var(--ink-secondary)]">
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
                        className={`px-4 py-3 font-medium whitespace-nowrap ${header.id === "select" ? "w-10" : ""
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
                        activeFilterCount > 0 ? (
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
                      <td key={cell.id} className="px-4 py-3.5 align-middle">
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

      {/* Pagination */}
      <Pagination
        page={page}
        totalPages={totalPages}
        summary={`Page ${page + 1} of ${totalPages} (${total} total)`}
        onPageChange={setPage}
      />
    </AppShell>
  );
}
