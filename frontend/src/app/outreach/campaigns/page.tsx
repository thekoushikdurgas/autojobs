"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";
import { ArrowUpRight, CheckCheck, Play, Plus, RefreshCw, Search, Send, Trash2 } from "lucide-react";
import { Pagination, SortableTh } from "@/components/ui/DataTable";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Input,
  Select,
  StatusBanner,
  StatusPill,
  TableSkeleton,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { outreachApi } from "@/lib/outreach-api";
import type { OutreachCampaign } from "@/lib/outreach-types";
import { sortRows, toggleSort, type SortState } from "@/lib/table";

export default function CampaignsListPage() {
  const [campaigns, setCampaigns] = useState<OutreachCampaign[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);
  const [sort, setSort] = useState<SortState<"name" | "workflow" | "sender" | "status" | "funnel" | "expires"> | null>(null);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const tableTitleId = useId();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setCampaigns(
        await outreachApi.listCampaigns({
          status: statusFilter || undefined,
          campaign_type: typeFilter || undefined,
        })
      );
      setBanner((prev) => (prev?.tone === "danger" ? null : prev));
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to load campaigns.",
      });
    } finally {
      setLoading(false);
    }
  }, [statusFilter, typeFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleRunNow(c: OutreachCampaign) {
    setBusy(true);
    try {
      const res =
        c.campaign_type === "job_referral"
          ? await outreachApi.runDiscovery(c.id, true, false)
          : await outreachApi.generateMessages(c.id, { force: true });
      setBanner({
        tone: "ok",
        text: `Campaign "${c.name}" executed: ${Number(res.messages_created ?? 0)} drafts prepared.`,
      });
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Execution failed.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleRunDiscoveryAll() {
    const activeCampaigns = campaigns.filter((c) => c.status === "active");
    const targets = activeCampaigns.length > 0 ? activeCampaigns : campaigns;
    if (targets.length === 0) {
      setBanner({ tone: "info", text: "No campaigns available for discovery." });
      return;
    }

    setBusy(true);
    setBanner(null);
    let scanned = 0;
    let created = 0;
    let blocked = 0;
    let failed = 0;
    let firstError = "";

    try {
      for (const c of targets) {
        try {
          const res =
            c.campaign_type === "job_referral"
              ? await outreachApi.runDiscovery(c.id, true, false)
              : await outreachApi.generateMessages(c.id, { force: true });
          scanned += Number(res.jobs_scanned ?? 0);
          created += Number(res.messages_created ?? 0);
          blocked += Number(res.messages_blocked ?? 0);
        } catch (err) {
          failed += 1;
          if (!firstError) {
            firstError = err instanceof ApiError ? err.message : "Discovery failed.";
          }
        }
      }

      if (failed === targets.length) {
        setBanner({
          tone: "danger",
          text: `Discovery failed across all ${targets.length} campaign${targets.length === 1 ? "" : "s"}: ${firstError}`,
        });
      } else if (failed > 0) {
        setBanner({
          tone: "info",
          text: `Discovery ran for ${targets.length - failed}/${targets.length} campaigns: ${scanned} scanned, ${created} created, ${blocked} blocked (${failed} failed: ${firstError}).`,
        });
      } else {
        setBanner({
          tone: "ok",
          text: `Discovery finished for ${targets.length} campaign${targets.length === 1 ? "" : "s"}: ${scanned} scanned, ${created} created, ${blocked} blocked.`,
        });
      }
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Bulk discovery failed.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveAll() {
    const activeCampaigns = campaigns.filter((c) => c.status === "active");
    if (activeCampaigns.length === 0) {
      setBanner({ tone: "info", text: "No active campaigns to approve messages for." });
      return;
    }

    setBusy(true);
    setBanner(null);
    try {
      const lists = await Promise.all(
        activeCampaigns.map((c) =>
          outreachApi.listMessages({ campaign_id: c.id, status: "needs_approval" })
        )
      );
      const ids = Array.from(new Set(lists.flat().map((m) => m.id)));
      if (ids.length === 0) {
        setBanner({
          tone: "info",
          text: "No pending needs_approval messages across active campaigns.",
        });
        return;
      }

      const res = await outreachApi.approveBatch(ids);
      setBanner({
        tone: "ok",
        text: `Approved ${res.approved_count} pending message${res.approved_count === 1 ? "" : "s"} across ${activeCampaigns.length} active campaign${activeCampaigns.length === 1 ? "" : "s"}.`,
      });
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Bulk approval failed.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleSendAll() {
    const activeCampaigns = campaigns.filter((c) => c.status === "active");
    if (activeCampaigns.length === 0) {
      setBanner({ tone: "info", text: "No active campaigns to send messages for." });
      return;
    }
    if (
      !window.confirm(
        `Send all approved/queued messages across ${activeCampaigns.length} active campaign${activeCampaigns.length === 1 ? "" : "s"}? This dispatches real emails via Gmail SMTP.`
      )
    ) {
      return;
    }

    setBusy(true);
    setBanner(null);
    try {
      const lists = await Promise.all(
        activeCampaigns.map((c) => outreachApi.listMessages({ campaign_id: c.id }))
      );
      const sendableIds = Array.from(
        new Set(
          lists
            .flat()
            .filter((m) => ["approved", "queued", "retry_pending"].includes(m.status))
            .map((m) => m.id)
        )
      );
      if (sendableIds.length === 0) {
        setBanner({
          tone: "info",
          text: "No approved, queued, or retry-pending messages to send across active campaigns.",
        });
        return;
      }

      const res = await outreachApi.sendBatch(sendableIds);
      const blockedCount = res.results.filter((r) => r.status === "blocked").length;
      const failedCount = Math.max(0, res.failed_count - blockedCount);
      setBanner({
        tone: res.failed_count > 0 ? (res.sent_count > 0 ? "info" : "danger") : "ok",
        text: `Sent ${res.sent_count} of ${res.attempted_count} message${res.attempted_count === 1 ? "" : "s"} (${blockedCount} blocked, ${failedCount} failed).`,
      });
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Bulk send failed.",
      });
    } finally {
      setBusy(false);
    }
  }

  const visibleCampaigns = search.trim()
    ? campaigns.filter((c) => {
        const q = search.trim().toLowerCase();
        return (
          c.name.toLowerCase().includes(q) ||
          c.company_names.some((cn) => cn.toLowerCase().includes(q))
        );
      })
    : campaigns;

  const sortedCampaigns = sortRows(visibleCampaigns, sort, {
    name: (c) => c.name,
    workflow: (c) => c.campaign_type,
    sender: (c) => c.sender_account_emails?.length ?? 0,
    status: (c) => c.status,
    funnel: (c) => c.sent_count * 1000 + c.pending_approval_count,
    expires: (c) => c.expires_at ?? "",
  });

  const totalPages = Math.max(1, Math.ceil(sortedCampaigns.length / pageSize));
  const safePage = Math.min(page, totalPages - 1);
  const pagedCampaigns = sortedCampaigns.slice(
    safePage * pageSize,
    (safePage + 1) * pageSize
  );

  const hasFilter = Boolean(statusFilter || typeFilter || search.trim());

  const handleDelete = async (c: OutreachCampaign) => {
    if (!window.confirm(`Delete campaign "${c.name}"?`)) return;
    try {
      await outreachApi.deleteCampaign(c.id);
      setBanner({
        tone: "ok",
        text: `Deleted campaign "${c.name}".`,
      });
      await load();
    } catch (e) {
      setBanner({
        tone: "danger",
        text: e instanceof ApiError ? e.message : "Failed to delete campaign",
      });
    }
  };

  return (
    <AppShell
      title="Outreach Campaigns"
      subtitle="Manage 30-day Job Referral cycles, Networking, Warm Outreach, Cold Outreach, and Partnerships"
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => void handleRunDiscoveryAll()}
            disabled={busy || loading || campaigns.length === 0}
          >
            <Play className="w-3.5 h-3.5" aria-hidden="true" />
            Run discovery all
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => void handleApproveAll()}
            disabled={busy || loading || campaigns.length === 0}
          >
            <CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />
            Approve all
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => void handleSendAll()}
            disabled={busy || loading || campaigns.length === 0}
          >
            <Send className="w-3.5 h-3.5" aria-hidden="true" />
            Send all
          </Button>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()} disabled={busy || loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </Button>
          <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
            <Plus className="w-3.5 h-3.5" aria-hidden="true" />
            New campaign
          </Link>
        </div>
      }
    >
      {banner && (
        <StatusBanner tone={banner.tone} className="mb-5">
          {banner.text}
        </StatusBanner>
      )}

      <Card className="overflow-hidden">
        <CardHeader
          title={<span id={tableTitleId}>All Campaigns ({visibleCampaigns.length})</span>}
          action={
            <div className="flex flex-wrap items-center gap-2">
              <div role="search" className="relative">
                <Search className="w-3.5 h-3.5 text-[var(--ink-muted)] absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
                <Input
                  type="search"
                  aria-label="Filter campaigns by name or company"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(0);
                  }}
                  placeholder="Search campaigns…"
                  className="w-52 h-9 pl-8 text-xs"
                />
              </div>
              <Select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(0);
                }}
                className="w-36 h-9 text-xs"
              >
                <option value="">All statuses</option>
                <option value="draft">Draft</option>
                <option value="active">Active</option>
                <option value="paused">Paused</option>
                <option value="expired">Expired</option>
                <option value="cancelled">Cancelled</option>
              </Select>
              <Select
                aria-label="Filter by type"
                value={typeFilter}
                onChange={(e) => {
                  setTypeFilter(e.target.value);
                  setPage(0);
                }}
                className="w-44 h-9 text-xs"
              >
                <option value="">All types</option>
                <option value="job_referral">Job Referral</option>
                <option value="networking">Networking</option>
                <option value="warm_outreach">Warm Outreach</option>
                <option value="cold_outreach">Cold Outreach</option>
                <option value="business_partnership">Partnership</option>
              </Select>
            </div>
          }
        />

        {loading && campaigns.length === 0 ? (
          <div className="responsive-table-wrap">
            <table className="w-full text-sm">
              <tbody>
                <TableSkeleton rows={4} cols={6} />
              </tbody>
            </table>
          </div>
        ) : visibleCampaigns.length === 0 ? (
          <EmptyState
            title={hasFilter ? "No campaigns match this filter" : "No outreach campaigns yet"}
            description={
              hasFilter
                ? "Try clearing your active filters to see all campaigns."
                : "Create a campaign to match qualifying roles (>= 65% score, <= 30d old) and balance sending across your connected Gmail accounts."
            }
            action={
              <div className="flex items-center gap-2">
                {hasFilter && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setStatusFilter("");
                      setTypeFilter("");
                      setSearch("");
                      setPage(0);
                    }}
                  >
                    Clear filters
                  </Button>
                )}
                <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
                  <Plus className="w-3.5 h-3.5" aria-hidden="true" />
                  Create campaign
                </Link>
              </div>
            }
          />
        ) : (
          <>
            <div tabIndex={0} role="region" aria-labelledby={tableTitleId} className="responsive-table-wrap">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                    <SortableTh
                      label="Campaign"
                      direction={sort?.key === "name" ? sort.direction : null}
                      onSort={() => {
                        setSort((s) => toggleSort(s, "name"));
                        setPage(0);
                      }}
                    />
                    <SortableTh
                      label="Workflow"
                      direction={sort?.key === "workflow" ? sort.direction : null}
                      onSort={() => {
                        setSort((s) => toggleSort(s, "workflow"));
                        setPage(0);
                      }}
                    />
                    <SortableTh
                      label="Sender Pool"
                      direction={sort?.key === "sender" ? sort.direction : null}
                      onSort={() => {
                        setSort((s) => toggleSort(s, "sender"));
                        setPage(0);
                      }}
                    />
                    <SortableTh
                      label="Status"
                      direction={sort?.key === "status" ? sort.direction : null}
                      onSort={() => {
                        setSort((s) => toggleSort(s, "status"));
                        setPage(0);
                      }}
                    />
                    <SortableTh
                      label="Funnel"
                      direction={sort?.key === "funnel" ? sort.direction : null}
                      onSort={() => {
                        setSort((s) => toggleSort(s, "funnel"));
                        setPage(0);
                      }}
                    />
                    <SortableTh
                      label="Expires"
                      direction={sort?.key === "expires" ? sort.direction : null}
                      onSort={() => {
                        setSort((s) => toggleSort(s, "expires"));
                        setPage(0);
                      }}
                    />
                    <th scope="col" className="px-2.5 py-2.5 font-medium text-right whitespace-nowrap">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {pagedCampaigns.map((c) => (
                    <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                      <td className="px-2.5 py-3 min-w-[180px] max-w-[260px]">
                        <Link
                          href={`/outreach/campaigns/${c.id}`}
                          className="font-semibold text-[var(--ink)] hover:text-[var(--signal)] block truncate"
                          title={c.name}
                        >
                          {c.name}
                        </Link>
                        <div className="text-xs text-[var(--ink-muted)] mt-0.5 truncate">
                          {c.company_names.join(", ") ||
                            (c.target_all_matching_companies ? "All matching companies" : "No company filter")}
                        </div>
                      </td>
                      <td className="px-2.5 py-3 text-xs">
                        <span className="inline-flex items-center px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] capitalize font-medium text-[var(--ink)] whitespace-nowrap">
                          {c.campaign_type.replaceAll("_", " ")}
                        </span>
                        <div className="text-[11px] text-[var(--ink-muted)] whitespace-nowrap mt-1">
                          {c.sending_mode.replaceAll("_", " ")}
                          {c.auto_send_authorized ? ` • Auto ${c.auto_send_daily_limit}/d` : ""}
                        </div>
                      </td>
                      <td className="px-2.5 py-3 text-xs font-mono text-[var(--ink-secondary)]">
                        {c.sender_account_emails && c.sender_account_emails.length > 0 ? (
                          <span className="truncate block max-w-[150px]" title={c.sender_account_emails.join(", ")}>
                            {c.sender_account_emails.length === 1
                              ? c.sender_account_emails[0]
                              : `${c.sender_account_emails.length} Gmails selected`}
                          </span>
                        ) : (
                          <span className="font-sans text-[var(--ink-muted)] whitespace-nowrap">All active (balanced)</span>
                        )}
                      </td>
                      <td className="px-2.5 py-3 whitespace-nowrap">
                        <StatusPill status={c.status} />
                      </td>
                      <td className="px-2.5 py-3 text-xs font-mono tabular-nums whitespace-nowrap" title="Discovered / Pending approval / Sent">
                        <span>{c.recipient_count}</span>
                        <span className="text-[var(--ink-muted)]"> / </span>
                        <span>{c.pending_approval_count}</span>
                        <span className="text-[var(--ink-muted)]"> / </span>
                        <span className="font-semibold text-[var(--signal)]">{c.sent_count}</span>
                      </td>
                      <td className="px-2.5 py-3 text-xs font-mono text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                        {c.expires_at ? formatIST(c.expires_at) : "Not started"}
                      </td>
                      <td className="px-2.5 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center justify-end gap-1.5">
                          {c.status === "draft" ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="primary"
                              className="px-2.5"
                              onClick={async () => {
                                await outreachApi.activateCampaign(c.id);
                                await load();
                              }}
                            >
                              Activate
                            </Button>
                          ) : c.status === "active" ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="secondary"
                              className="px-2.5"
                              onClick={() => void handleRunNow(c)}
                            >
                              <Play className="w-3.5 h-3.5" aria-hidden="true" />
                              Run
                            </Button>
                          ) : null}
                          <Link
                            href={`/outreach/campaigns/${c.id}`}
                            className={`${buttonClasses("secondary", "sm")} px-2.5`}
                          >
                            Open <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                          </Link>
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleDelete(c)}
                            className="px-2 text-[var(--danger)] hover:text-[var(--danger)]"
                            aria-label={`Delete ${c.name}`}
                            title={`Delete ${c.name}`}
                          >
                            <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={safePage}
              totalPages={totalPages}
              pageSize={pageSize}
              onPageSizeChange={(next) => {
                setPageSize(next);
                setPage(0);
              }}
              onPageChange={setPage}
              summary={`Showing ${safePage * pageSize + 1}–${Math.min(
                (safePage + 1) * pageSize,
                sortedCampaigns.length
              )} of ${sortedCampaigns.length} campaigns`}
              className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
            />
          </>
        )}
      </Card>
    </AppShell>
  );
}
