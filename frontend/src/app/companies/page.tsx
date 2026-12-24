"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Download, Pause, Play, Plus, RefreshCw, Search, Upload } from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import {
  IndeterminateCheckbox,
  Pagination,
  SelectionActionBar,
  SortableTh,
} from "@/components/ui/DataTable";
import { Drawer, ErrorDetailButton, SegmentedTabs } from "@/components/ui/overlays";
import {
  Button,
  Card,
  EmptyState,
  FieldLabel,
  Input,
  Select,
  StatusBanner,
  StatusPill,
  TableSkeleton,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { useAuthOrFetch } from "@/lib/auth";
import { formatIST } from "@/lib/format";
import {
  computeSelectionState,
  downloadCsv,
  sortRows,
  toggleAllVisibleSelection,
  toggleRowSelection,
  toggleSort,
  type SortState,
} from "@/lib/table";
import { companyHasLiveError } from "@/lib/company-status";
import type { Company, ImportReport } from "@/lib/types";

const PAGE_SIZE = 50;

type CompanySortKey = "name" | "adapter" | "status" | "last_success_at" | "last_error";

function getCompanyStatus(company: Company): {
  status: "active" | "paused" | "no_source";
  label: string;
} {
  if (!company.is_enabled) {
    return { status: "paused", label: "Paused" };
  }
  if (company.sources.length === 0) {
    return { status: "no_source", label: "No source" };
  }
  return { status: "active", label: "Active" };
}

export default function CompaniesPage() {
  const { isAdmin } = useAuthOrFetch();
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetchErr, setFetchErr] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"active" | "paused" | "error" | "all">("active");
  const [adapterFilter, setAdapterFilter] = useState("");
  const [page, setPage] = useState(0);
  const [sort, setSort] = useState<SortState<CompanySortKey> | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [bulkBusy, setBulkBusy] = useState(false);
  const [rowBusyId, setRowBusyId] = useState<number | null>(null);

  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState("");
  const [careersUrl, setCareersUrl] = useState("");
  const [sourceType, setSourceType] = useState("");
  const [configText, setConfigText] = useState("{}");
  const [notes, setNotes] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [savingNew, setSavingNew] = useState(false);
  const [importReport, setImportReport] = useState<ImportReport | null>(null);

  async function load(silent = false) {
    if (!silent) setLoading(true);
    setFetchErr(null);
    try {
      const data = await apiFetch<Company[]>("/api/v1/companies");
      setCompanies(data);
      try {
        window.sessionStorage.setItem("autojobs_companies_swr_v1", JSON.stringify(data));
      } catch {
        /* ignore storage errors */
      }
    } catch (err) {
      if (!silent) {
        setFetchErr(err instanceof ApiError ? err.message : "Failed to load monitored companies.");
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let hasCached = false;
    try {
      const cached = window.sessionStorage.getItem("autojobs_companies_swr_v1");
      if (cached) {
        const parsed = JSON.parse(cached) as Company[];
        if (Array.isArray(parsed)) {
          setCompanies(parsed);
          setLoading(false);
          hasCached = true;
        }
      }
    } catch {
      /* ignore storage errors */
    }
    void load(hasCached);
  }, []);

  const activeCount = useMemo(() => companies.filter((c) => c.is_enabled).length, [companies]);
  const pausedCount = companies.length - activeCount;
  // Errors chip = live failures only (enabled company + enabled source), not paused sticky history.
  const errorCount = useMemo(() => companies.filter(companyHasLiveError).length, [companies]);

  const statusScopedCompanies = useMemo(() => {
    return companies.filter((c) => {
      if (statusFilter === "active" && !c.is_enabled) return false;
      if (statusFilter === "paused" && c.is_enabled) return false;
      if (statusFilter === "error" && !companyHasLiveError(c)) return false;
      return true;
    });
  }, [companies, statusFilter]);

  const adapterCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const c of statusScopedCompanies) {
      const srcType = c.sources[0]?.source_type || "";
      if (srcType) {
        counts[srcType] = (counts[srcType] ?? 0) + 1;
      }
    }
    return counts;
  }, [statusScopedCompanies]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const base = companies
      .filter((c) => {
        if (statusFilter === "active" && !c.is_enabled) return false;
        if (statusFilter === "paused" && c.is_enabled) return false;
        if (statusFilter === "error" && !companyHasLiveError(c)) return false;
        const src = c.sources[0];
        const srcType = src?.source_type || "";
        if (adapterFilter && srcType !== adapterFilter) return false;
        if (q) {
          const hay =
            `${c.name} ${c.careers_url} ${c.notes || ""} ${srcType} ${src?.last_error || ""}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (statusFilter === "error") {
          const fa = a.sources[0]?.consecutive_failures ?? 0;
          const fb = b.sources[0]?.consecutive_failures ?? 0;
          if (fa !== fb) return fb - fa;
        }
        if (a.is_enabled !== b.is_enabled) return a.is_enabled ? -1 : 1;
        return a.name.localeCompare(b.name);
      });

    return sortRows(base, sort, {
      name: (c) => c.name,
      adapter: (c) => c.sources[0]?.source_type || "",
      status: (c) => getCompanyStatus(c).label,
      last_success_at: (c) => c.sources[0]?.last_success_at ?? null,
      last_error: (c) => c.sources[0]?.last_error ?? null,
    });
  }, [companies, search, statusFilter, adapterFilter, sort]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const paged = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const pagedIds = useMemo(() => paged.map((c) => c.id), [paged]);
  const selectionState = useMemo(
    () => computeSelectionState(pagedIds, selectedIds),
    [pagedIds, selectedIds]
  );

  const selectedCompanies = useMemo(
    () => filtered.filter((c) => selectedIds.has(c.id)),
    [filtered, selectedIds]
  );

  useEffect(() => {
    setPage(0);
    setSelectedIds(new Set());
  }, [search, statusFilter, adapterFilter]);

  useEffect(() => {
    setPage(0);
  }, [sort]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    let parsedConfig: Record<string, unknown> = {};
    if (configText.trim()) {
      try {
        parsedConfig = JSON.parse(configText);
      } catch {
        setFormError("Source Config JSON must be valid JSON (e.g. {})");
        return;
      }
    }
    setSavingNew(true);
    try {
      await apiFetch("/api/v1/companies", {
        method: "POST",
        body: JSON.stringify({
          name,
          careers_url: careersUrl,
          source_type: sourceType || null,
          config_json: parsedConfig,
          notes: notes || null,
        }),
      });
      const addedName = name;
      setName("");
      setCareersUrl("");
      setSourceType("");
      setConfigText("{}");
      setNotes("");
      setShowAdd(false);
      toast.success(`Added ${addedName} to monitoring sources.`);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to add company");
    } finally {
      setSavingNew(false);
    }
  }

  async function handleToggle(company: Company) {
    setRowBusyId(company.id);
    try {
      await apiFetch(`/api/v1/companies/${company.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled: !company.is_enabled }),
      });
      toast.success(`${company.is_enabled ? "Paused" : "Resumed"} ${company.name}.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : `Failed to update ${company.name}.`);
    } finally {
      setRowBusyId(null);
    }
  }

  async function handleCheckNow(company: Company) {
    setRowBusyId(company.id);
    try {
      await apiFetch(`/api/v1/companies/${company.id}/check-now`, { method: "POST" });
      toast.success(`Queued immediate monitoring check for ${company.name}.`);
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : `Failed to queue check for ${company.name}.`);
    } finally {
      setRowBusyId(null);
    }
  }

  async function handleBulkCheckNow() {
    if (selectedCompanies.length === 0) return;
    setBulkBusy(true);
    try {
      await Promise.all(
        selectedCompanies.map((c) =>
          apiFetch(`/api/v1/companies/${c.id}/check-now`, { method: "POST" })
        )
      );
      toast.success(
        `Queued immediate monitoring check for ${selectedCompanies.length} selected ${selectedCompanies.length === 1 ? "company" : "companies"
        }.`
      );
      setSelectedIds(new Set());
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Failed to queue bulk checks.");
    } finally {
      setBulkBusy(false);
    }
  }

  async function handleBulkSetEnabled(enabled: boolean) {
    if (selectedCompanies.length === 0) return;
    setBulkBusy(true);
    try {
      await Promise.all(
        selectedCompanies.map((c) =>
          apiFetch(`/api/v1/companies/${c.id}`, {
            method: "PATCH",
            body: JSON.stringify({ is_enabled: enabled }),
          })
        )
      );
      toast.success(
        `${enabled ? "Resumed" : "Paused"} ${selectedCompanies.length} selected ${selectedCompanies.length === 1 ? "company" : "companies"
        }.`
      );
      setSelectedIds(new Set());
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Failed to update selected companies.");
    } finally {
      setBulkBusy(false);
    }
  }

  function handleExportSelected() {
    downloadCsv(
      "autojobs-selected-companies.csv",
      ["ID", "Company", "Careers URL", "Adapter", "Status", "Last Success (IST)", "Last Error"],
      selectedCompanies.map((c) => {
        const src = c.sources[0];
        return [
          c.id,
          c.name,
          c.careers_url,
          src?.source_type || "",
          getCompanyStatus(c).label,
          formatIST(src?.last_success_at),
          src?.last_error || "",
        ];
      })
    );
    toast.success(`Exported ${selectedCompanies.length} companies to CSV.`);
  }

  function handleDownloadSampleCsv() {
    downloadCsv(
      "sample.csv",
      ["name", "careers_url", "source_type", "is_enabled", "notes", "config_json"],
      [
        ["Stripe", "https://boards.greenhouse.io/stripe", "greenhouse", true, "Payments infrastructure", "{}"],
        ["Netflix", "https://jobs.lever.co/netflix", "lever", true, "Streaming engineering roles", "{}"],
        ["Linear", "https://jobs.ashbyhq.com/linear", "", true, "Leave source_type blank to auto-detect from URL", "{}"],
      ]
    );
  }

  async function handleImport(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    setImportReport(null);
    try {
      const report = await apiFetch<ImportReport>("/api/v1/companies/import", {
        method: "POST",
        body: fd,
      });
      setImportReport(report);
      toast.success(`Imported ${report.imported_count} company sources.`);
      await load();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Import failed");
    } finally {
      e.target.value = "";
    }
  }

  return (
    <AppShell
      title="Companies"
      subtitle={
        isAdmin
          ? "Manage monitored career-page sources manually or via CSV / JSON bulk import"
          : "Browse shared monitored companies and career-page sources"
      }
      actions={
        isAdmin ? (
          <>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={handleDownloadSampleCsv}
              title="Download sample.csv template for bulk import"
            >
              <Download className="w-3.5 h-3.5" />
              Sample CSV
            </Button>
            <label className={buttonClasses("secondary", "sm")}>
              <Upload className="w-3.5 h-3.5" />
              Import CSV/JSON
              <input type="file" accept=".csv,.json" className="hidden" onChange={handleImport} />
            </label>
            <Button variant="primary" size="sm" onClick={() => setShowAdd(true)}>
              <Plus className="w-3.5 h-3.5" />
              Add company
            </Button>
          </>
        ) : undefined
      }
    >
      {fetchErr && (
        <StatusBanner tone="danger" className="mb-5">
          {fetchErr}
        </StatusBanner>
      )}

      {importReport && (
        <Card className="mb-6 p-4 text-sm space-y-2">
          <div className="font-semibold text-[var(--ink)] tabular-nums">
            Import summary: {importReport.imported_count} imported, {importReport.duplicate_count}{" "}
            duplicates skipped, {importReport.invalid_count} invalid rows
          </div>
          {importReport.invalid_rows.length > 0 && (
            <ul className="list-disc pl-5 text-[var(--status-danger)] text-xs space-y-1">
              {importReport.invalid_rows.map((row, idx) => (
                <li key={idx}>
                  Row {row.row} {row.name ? `(${row.name})` : ""}: {row.reason}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {/* Filter Bar */}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SegmentedTabs
          ariaLabel="Company status filter"
          value={statusFilter}
          onChange={setStatusFilter}
          options={[
            { value: "active", label: `Active (${activeCount})` },
            { value: "paused", label: `Paused (${pausedCount})` },
            { value: "error", label: `Errors (${errorCount})`, tone: errorCount > 0 ? "danger" : "default" },
            { value: "all", label: `All (${companies.length})` },
          ]}
        />

        <div className="relative flex-1 min-w-[220px]">
          <Search
            className="w-4 h-4 text-[var(--ink-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
            aria-hidden="true"
          />
          <Input
            aria-label="Search companies"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search companies, domains, adapters..."
            className="pl-9"
          />
        </div>

        <div className="w-full sm:w-52">
          <Select
            aria-label="Filter by adapter"
            value={adapterFilter}
            onChange={(e) => setAdapterFilter(e.target.value)}
          >
            <option value="">All adapters ({statusScopedCompanies.length})</option>
            {[
              "greenhouse",
              "workday",
              "eightfold",
              "ashby",
              "lever",
              "smartrecruiters",
              "nvidia",
              "google",
              "generic_html",
            ].map((adapter) => (
              <option key={adapter} value={adapter}>
                {adapter} ({adapterCounts[adapter] ?? 0})
              </option>
            ))}
          </Select>
        </div>
      </div>

      {/* Table */}
      <Card className="overflow-hidden">
        <SelectionActionBar
          selectedCount={selectedCompanies.length}
          totalSelectableCount={filtered.length}
          onSelectAllTotal={() => setSelectedIds(new Set(filtered.map((c) => c.id)))}
          onClear={() => setSelectedIds(new Set())}
        >
          <Button variant="secondary" size="sm" disabled={bulkBusy} onClick={handleBulkCheckNow}>
            <RefreshCw className={`w-3.5 h-3.5 ${bulkBusy ? "animate-spin" : ""}`} />
            Check now
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={bulkBusy}
            onClick={() => handleBulkSetEnabled(false)}
          >
            <Pause className="w-3.5 h-3.5" />
            Pause
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={bulkBusy}
            onClick={() => handleBulkSetEnabled(true)}
          >
            <Play className="w-3.5 h-3.5" />
            Resume
          </Button>
          <Button variant="secondary" size="sm" onClick={handleExportSelected}>
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </Button>
        </SelectionActionBar>

        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-[var(--surface-subtle)] border-b border-[var(--border)] text-xs font-medium text-[var(--ink-secondary)]">
              <tr>
                <th scope="col" className="px-2.5 py-2.5 w-9 min-w-[36px] max-w-[36px]">
                  <IndeterminateCheckbox
                    checked={selectionState.allSelected}
                    indeterminate={selectionState.someSelected}
                    onChange={() =>
                      setSelectedIds((prev) => toggleAllVisibleSelection(prev, pagedIds))
                    }
                    ariaLabel="Select all companies on this page"
                    disabled={paged.length === 0}
                  />
                </th>
                <SortableTh
                  label="Company"
                  direction={sort?.key === "name" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "name"))}
                />
                <SortableTh
                  label="Adapter"
                  direction={sort?.key === "adapter" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "adapter"))}
                />
                <SortableTh
                  label="Status"
                  direction={sort?.key === "status" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "status"))}
                />
                <SortableTh
                  label="Last success"
                  direction={sort?.key === "last_success_at" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "last_success_at"))}
                />
                <SortableTh
                  label="Last error"
                  direction={sort?.key === "last_error" ? sort.direction : null}
                  onSort={() => setSort((s) => toggleSort(s, "last_error"))}
                />
                <th scope="col" className="px-2.5 py-2.5 font-medium text-right whitespace-nowrap">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border)]">
              {loading ? (
                <TableSkeleton rows={6} cols={7} />
              ) : paged.length === 0 ? (
                <tr>
                  <td colSpan={7}>
                    <EmptyState
                      title="No companies match this filter"
                      description="Switch status tabs, clear search text, or add a new company source."
                      action={
                        <Button variant="primary" size="sm" onClick={() => setShowAdd(true)}>
                          <Plus className="w-3.5 h-3.5" />
                          Add company
                        </Button>
                      }
                    />
                  </td>
                </tr>
              ) : (
                paged.map((c) => {
                  const src = c.sources[0];
                  const isSelected = selectedIds.has(c.id);
                  const isBusy = rowBusyId === c.id;
                  return (
                    <tr
                      key={c.id}
                      className={`transition-colors duration-100 ${isSelected
                          ? "bg-[var(--signal-soft)]/55 hover:bg-[var(--signal-soft)]/75"
                          : "hover:bg-[var(--surface-subtle)]/60"
                        }`}
                    >
                      <td className="px-2.5 py-3 w-9 min-w-[36px] max-w-[36px]">
                        <IndeterminateCheckbox
                          checked={isSelected}
                          onChange={() => setSelectedIds((prev) => toggleRowSelection(prev, c.id))}
                          ariaLabel={`Select ${c.name}`}
                        />
                      </td>
                      <td className="px-2.5 py-3 max-w-[200px]">
                        <Link
                          href={`/companies/${c.id}`}
                          className="font-medium text-[var(--ink)] hover:text-[var(--signal)] hover:underline block truncate"
                          title={c.name}
                        >
                          {c.name}
                        </Link>
                        <div
                          className="text-xs text-[var(--ink-muted)] truncate mt-0.5"
                          title={c.careers_url}
                        >
                          {c.careers_url}
                        </div>
                      </td>
                      <td className="px-2.5 py-3 font-mono text-xs text-[var(--ink-secondary)]">
                        {src?.source_type || "—"}
                      </td>
                      <td className="px-2.5 py-3">
                        <StatusPill {...getCompanyStatus(c)} />
                      </td>
                      <td className="px-2.5 py-3 font-mono text-xs text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                        {formatIST(src?.last_success_at)}
                      </td>
                      <td className="px-2.5 py-3">
                        <ErrorDetailButton
                          error={src?.last_error}
                          title={`Last error — ${c.name}`}
                        />
                      </td>
                      <td className="px-2.5 py-3 text-right">
                        {isAdmin ? (
                          <div className="inline-flex items-center gap-1.5">
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => handleCheckNow(c)}
                              title="Run check now"
                              aria-label={`Run check now for ${c.name}`}
                              className="px-2"
                            >
                              <RefreshCw className={`w-3.5 h-3.5 ${isBusy ? "animate-spin" : ""}`} />
                            </Button>
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => handleToggle(c)}
                              title={c.is_enabled ? "Pause monitoring" : "Resume monitoring"}
                              aria-label={c.is_enabled ? `Pause ${c.name}` : `Resume ${c.name}`}
                              className="px-2"
                            >
                              {c.is_enabled ? (
                                <Pause className="w-3.5 h-3.5" />
                              ) : (
                                <Play className="w-3.5 h-3.5" />
                              )}
                            </Button>
                          </div>
                        ) : (
                          <Link
                            href={`/jobs?company_id=${c.id}`}
                            className="text-xs font-medium text-[var(--signal)] hover:underline"
                          >
                            View jobs
                          </Link>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </Card>

      <Pagination
        page={page}
        totalPages={totalPages}
        summary={`Showing ${filtered.length === 0 ? 0 : page * PAGE_SIZE + 1}–${Math.min(
          (page + 1) * PAGE_SIZE,
          filtered.length
        )} of ${filtered.length} companies`}
        onPageChange={setPage}
      />

      {/* Add Company Drawer */}
      <Drawer
        open={showAdd}
        onClose={() => setShowAdd(false)}
        title="Add company source"
        description="AutoJobs detects common ATS adapters automatically from the careers URL"
        maxWidth="max-w-lg"
      >
        <form onSubmit={handleCreate} className="p-5 space-y-4">
          <div>
            <FieldLabel htmlFor="co-name">Company name</FieldLabel>
            <Input
              id="co-name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. NVIDIA"
            />
          </div>
          <div>
            <FieldLabel htmlFor="co-url">Careers URL</FieldLabel>
            <Input
              id="co-url"
              required
              type="url"
              value={careersUrl}
              onChange={(e) => setCareersUrl(e.target.value)}
              placeholder="https://..."
            />
          </div>
          <div>
            <FieldLabel htmlFor="co-adapter">Adapter type</FieldLabel>
            <Select
              id="co-adapter"
              value={sourceType}
              onChange={(e) => setSourceType(e.target.value)}
            >
              <option value="">Auto-detect from URL</option>
              <option value="nvidia">nvidia (Workday JSON)</option>
              <option value="google">google (Google Careers)</option>
              <option value="workday">workday (Workday CXS)</option>
              <option value="eightfold">eightfold (Eightfold PCSX API)</option>
              <option value="greenhouse">greenhouse (Board API)</option>
              <option value="lever">lever (Postings API)</option>
              <option value="ashby">ashby (Posting API)</option>
              <option value="smartrecruiters">smartrecruiters (API)</option>
              <option value="generic_json">generic_json</option>
              <option value="generic_html">generic_html</option>
              <option value="playwright">playwright (JS render)</option>
            </Select>
          </div>
          <div>
            <FieldLabel htmlFor="co-notes">Notes</FieldLabel>
            <Input
              id="co-notes"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Optional notes"
            />
          </div>
          <div>
            <FieldLabel htmlFor="co-config">Adapter config JSON (optional)</FieldLabel>
            <Input
              id="co-config"
              value={configText}
              onChange={(e) => setConfigText(e.target.value)}
              placeholder='{"max_pages": 5}'
              className="font-mono text-xs"
            />
          </div>

          {formError && <StatusBanner tone="danger">{formError}</StatusBanner>}

          <div className="flex justify-end gap-2 pt-2 border-t border-[var(--border)]">
            <Button type="button" variant="secondary" size="sm" onClick={() => setShowAdd(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={savingNew}>
              {savingNew ? "Saving..." : "Save company"}
            </Button>
          </div>
        </form>
      </Drawer>
    </AppShell>
  );
}
