"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";
import { ArrowUpRight, Play, Plus, RefreshCw } from "lucide-react";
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

export default function CampaignsListPage() {
  const [campaigns, setCampaigns] = useState<OutreachCampaign[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);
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

  const hasFilter = Boolean(statusFilter || typeFilter || search.trim());

  return (
    <AppShell
      title="Outreach Campaigns"
      subtitle="Manage 30-day Job Referral cycles, Networking, Warm Outreach, Cold Outreach, and Partnerships"
      actions={
        <>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </Button>
          <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
            <Plus className="w-3.5 h-3.5" aria-hidden="true" />
            New campaign
          </Link>
        </>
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
              <div role="search">
                <Input
                  type="search"
                  aria-label="Filter campaigns by name or company"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search campaigns…"
                  className="w-48 h-9 text-xs"
                />
              </div>
              <Select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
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
                onChange={(e) => setTypeFilter(e.target.value)}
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
          <div tabIndex={0} role="region" aria-labelledby={tableTitleId} className="responsive-table-wrap">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                  <th scope="col" className="px-2.5 py-2.5">Campaign</th>
                  <th scope="col" className="px-2.5 py-2.5 whitespace-nowrap">Workflow</th>
                  <th scope="col" className="px-2.5 py-2.5 whitespace-nowrap">Sender Pool</th>
                  <th scope="col" className="px-2.5 py-2.5 whitespace-nowrap">Status</th>
                  <th scope="col" className="px-2.5 py-2.5 whitespace-nowrap" title="Recipients / Pending / Sent">Funnel</th>
                  <th scope="col" className="px-2.5 py-2.5 whitespace-nowrap">Expires</th>
                  <th scope="col" className="px-2.5 py-2.5 text-right whitespace-nowrap">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {visibleCampaigns.map((c) => (
                  <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                    <td className="px-2.5 py-3 min-w-0">
                      <Link
                        href={`/outreach/campaigns/${c.id}`}
                        className="font-medium text-[var(--ink)] hover:text-[var(--signal)]"
                      >
                        {c.name}
                      </Link>
                      <div className="text-xs text-[var(--ink-muted)] mt-0.5 truncate max-w-[180px]">
                        {c.company_names.join(", ") ||
                          (c.target_all_matching_companies ? "All matching companies" : "No company filter")}
                      </div>
                    </td>
                    <td className="px-2.5 py-3 text-xs">
                      <div className="capitalize font-medium text-[var(--ink)] whitespace-nowrap">
                        {c.campaign_type.replaceAll("_", " ")}
                      </div>
                      <div className="text-[11px] text-[var(--ink-muted)] whitespace-nowrap">
                        {c.sending_mode.replaceAll("_", " ")}
                        {c.auto_send_authorized ? ` • Auto ${c.auto_send_daily_limit}/d` : ""}
                      </div>
                    </td>
                    <td className="px-2.5 py-3 text-xs font-mono text-[var(--ink-secondary)]">
                      {c.sender_account_emails && c.sender_account_emails.length > 0 ? (
                        <span className="truncate block max-w-[140px]" title={c.sender_account_emails.join(", ")}>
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
                    <td className="px-2.5 py-3 text-xs font-mono tabular-nums whitespace-nowrap">
                      {c.recipient_count} / {c.pending_approval_count} / {c.sent_count}
                    </td>
                    <td className="px-2.5 py-3 text-xs font-mono text-[var(--ink-muted)] tabular-nums whitespace-nowrap">
                      {c.expires_at ? formatIST(c.expires_at) : "Not started"}
                    </td>
                    <td className="px-2.5 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        {c.status === "draft" ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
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
                            onClick={() => void handleRunNow(c)}
                          >
                            <Play className="w-3.5 h-3.5" aria-hidden="true" />
                            Run
                          </Button>
                        ) : null}
                        <Link
                          href={`/outreach/campaigns/${c.id}`}
                          className={buttonClasses("ghost", "sm")}
                        >
                          Open <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </AppShell>
  );
}
