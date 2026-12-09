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
  Select,
  StatusBanner,
  StatusPill,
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

  return (
    <AppShell
      title="Outreach Campaigns"
      subtitle="Manage 30-day Job Referral cycles, Networking, Warm Outreach, Cold Outreach, and Partnerships"
      actions={
        <>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()}>
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
          <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
            <Plus className="w-3.5 h-3.5" />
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
          title={<span id={tableTitleId}>All Campaigns ({campaigns.length})</span>}
          action={
            <div className="flex flex-wrap items-center gap-2">
              <Select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-36"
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
                className="w-44"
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
          <div className="p-6 text-xs text-[var(--ink-muted)]">Loading campaigns…</div>
        ) : campaigns.length === 0 ? (
          <EmptyState
            title={
              statusFilter || typeFilter
                ? "No campaigns match this filter"
                : "No outreach campaigns yet"
            }
            description={
              statusFilter || typeFilter
                ? "Try clearing your active status or workflow filters to see all campaigns."
                : "Create a new campaign to match high-scoring open roles with verified company contacts across your Gmail pool."
            }
            action={
              <div className="flex items-center gap-2">
                {(statusFilter || typeFilter) && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setStatusFilter("");
                      setTypeFilter("");
                    }}
                  >
                    Clear filters
                  </Button>
                )}
                <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
                  <Plus className="w-3.5 h-3.5" />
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
                  <th scope="col" className="px-4 py-3">Campaign</th>
                  <th scope="col" className="px-4 py-3">Type</th>
                  <th scope="col" className="px-4 py-3">Sending Mode</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3">Recipients / Pending / Sent</th>
                  <th scope="col" className="px-4 py-3">Expires (IST)</th>
                  <th scope="col" className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {campaigns.map((c) => (
                  <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                    <td className="px-4 py-3">
                      <Link
                        href={`/outreach/campaigns/${c.id}`}
                        className="font-medium text-[var(--ink)] hover:text-[var(--signal)]"
                      >
                        {c.name}
                      </Link>
                      <div className="text-xs text-[var(--ink-muted)] mt-0.5">
                        {c.company_names.join(", ") || (c.target_all_matching_companies ? "All matching companies" : "No company filter")}
                        {" • "}
                        Sender:{" "}
                        {c.sender_account_emails && c.sender_account_emails.length > 0
                          ? c.sender_account_emails.join(", ")
                          : "All active Gmails (auto-balanced)"}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs capitalize">{c.campaign_type.replace("_", " ")}</td>
                    <td className="px-4 py-3 text-xs">
                      <div>{c.sending_mode.replace("_", " ")}</div>
                      {c.auto_send_authorized && (
                        <span className="text-[11px] text-[var(--status-ok)] font-medium">
                          Auto-send authorized ({c.auto_send_daily_limit}/d)
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <StatusPill status={c.status} />
                    </td>
                    <td className="px-4 py-3 text-xs font-mono tabular-nums">
                      {c.recipient_count} / {c.pending_approval_count} / {c.sent_count}
                    </td>
                    <td className="px-4 py-3 text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                      {c.expires_at ? formatIST(c.expires_at) : "Not started"}
                    </td>
                    <td className="px-4 py-3 text-right">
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
                            <Play className="w-3.5 h-3.5" />
                            Run
                          </Button>
                        ) : null}
                        <Link
                          href={`/outreach/campaigns/${c.id}`}
                          className={buttonClasses("ghost", "sm")}
                        >
                          Open <ArrowUpRight className="w-3.5 h-3.5" />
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
