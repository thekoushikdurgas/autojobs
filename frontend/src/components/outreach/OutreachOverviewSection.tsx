"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";
import {
  Activity,
  ArrowUpRight,
  Clock,
  Mail,
  Plus,
  Send,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import {
  OutreachSignalStrip,
  QuotaMeter,
} from "@/components/outreach/OutreachPrimitives";
import { Pagination, SortableTh } from "@/components/ui/DataTable";
import {
  Card,
  CardHeader,
  EmptyState,
  Skeleton,
  StatusBanner,
  StatusPill,
  TableSkeleton,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { outreachApi, mailApi } from "@/lib/outreach-api";
import { sortRows, toggleSort, type SortState } from "@/lib/table";
import type {
  EmailAccount,
  OutreachAnalytics,
  OutreachCampaign,
  OutreachOverview,
} from "@/lib/outreach-types";

export function OutreachOverviewSection({ refreshKey = 0 }: { refreshKey?: number }) {
  const [overview, setOverview] = useState<OutreachOverview | null>(null);
  const [campaigns, setCampaigns] = useState<OutreachCampaign[]>([]);
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [analytics, setAnalytics] = useState<OutreachAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [accountsLoaded, setAccountsLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [campSort, setCampSort] = useState<SortState<"name" | "sender" | "status" | "pending" | "expires"> | null>(null);
  const [campPage, setCampPage] = useState(0);
  const [campPageSize, setCampPageSize] = useState(10);
  const campTableTitleId = useId();

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [ovRes, campsRes, acctsRes, anaRes] = await Promise.allSettled([
      outreachApi.overview(),
      outreachApi.listCampaigns(),
      mailApi.listAccounts(),
      outreachApi.analytics(),
    ]);
    const errors: string[] = [];
    if (ovRes.status === "fulfilled") {
      setOverview(ovRes.value && typeof ovRes.value === "object" ? ovRes.value : null);
    } else {
      errors.push(ovRes.reason instanceof ApiError ? ovRes.reason.message : "outreach overview");
    }

    if (campsRes.status === "fulfilled") {
      setCampaigns(Array.isArray(campsRes.value) ? campsRes.value : []);
    } else {
      errors.push(campsRes.reason instanceof ApiError ? campsRes.reason.message : "campaigns");
    }

    if (acctsRes.status === "fulfilled") {
      setAccounts(Array.isArray(acctsRes.value) ? acctsRes.value : []);
      setAccountsLoaded(true);
    } else {
      setAccountsLoaded(false);
      errors.push(acctsRes.reason instanceof ApiError ? acctsRes.reason.message : "Gmail accounts");
    }

    if (anaRes.status === "fulfilled") {
      setAnalytics(anaRes.value ?? null);
    }
    if (errors.length > 0) {
      setError(errors[0]);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const activeAccts = accounts.filter((a) => a.status === "active");
  const totalPoolCapacity = activeAccts.reduce((acc, a) => acc + a.daily_send_limit, 0);
  const accountStatsMap = new Map(
    (Array.isArray(analytics?.accounts) ? analytics.accounts : []).map((a) => [a.id, a])
  );
  const poolSentToday = activeAccts.reduce(
    (acc, a) => acc + (accountStatsMap.get(a.id)?.sent_24h ?? 0),
    0
  );
  const recentAudit = Array.isArray(overview?.recent_audit) ? overview.recent_audit : [];

  const sortedCampaigns = sortRows(campaigns, campSort, {
    name: (c) => c.name,
    sender: (c) => c.sender_account_emails?.length ?? 0,
    status: (c) => c.status,
    pending: (c) => c.pending_approval_count,
    expires: (c) => c.expires_at ?? "",
  });
  const campTotalPages = Math.max(1, Math.ceil(sortedCampaigns.length / campPageSize));
  const safeCampPage = Math.min(campPage, campTotalPages - 1);
  const pagedCampaigns = sortedCampaigns.slice(
    safeCampPage * campPageSize,
    (safeCampPage + 1) * campPageSize
  );

  return (
    <section aria-labelledby="outreach-section-heading" className="mb-6">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="min-w-0">
          <h2 id="outreach-section-heading" className="text-base font-semibold text-[var(--ink)] tracking-tight">
            Outreach &amp; Referrals
          </h2>
          <p className="text-xs text-[var(--ink-muted)] mt-0.5">
            Multi-Gmail referral engine, weekly 65%+ job matching, approval gates, and synced inbox intelligence
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Link href="/settings" className={buttonClasses("secondary", "sm")}>
            <Mail className="w-3.5 h-3.5" aria-hidden="true" />
            Gmail setup ({accounts.length})
          </Link>
          <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
            <Plus className="w-3.5 h-3.5" aria-hidden="true" />
            New campaign
          </Link>
        </div>
      </div>

      {error && (
        <StatusBanner tone="danger" className="mb-5">
          {error}
        </StatusBanner>
      )}

      {accountsLoaded && accounts.length === 0 && !loading && (
        <StatusBanner tone="info" className="mb-5">
          No Gmail account connected yet.{" "}
          <Link href="/settings" className="font-semibold underline">
            Connect Gmail with an App Password in Settings
          </Link>{" "}
          to sync company emails and send verified referral outreach.
        </StatusBanner>
      )}

      <OutreachSignalStrip
        loading={loading && !overview}
        headerLeft={
          <>
            <StatusPill
              status={activeAccts.length > 0 ? "active" : "paused"}
              label={
                loading && !accountsLoaded
                  ? "Loading Gmail pool…"
                  : !accountsLoaded
                    ? "Gmail pool status unavailable"
                    : activeAccts.length > 0
                      ? `${activeAccts.length} of ${accounts.length} Gmail senders active`
                      : "No active Gmail senders"
              }
            />
            {totalPoolCapacity > 0 && (
              <span className="font-mono text-[var(--ink-tertiary)] tabular-nums">
                Today&apos;s pool usage: {poolSentToday} / {totalPoolCapacity} emails
              </span>
            )}
          </>
        }
        headerRight={
          <Link href="/outreach/followups" className="text-[var(--signal)] hover:underline">
            Per-account analytics →
          </Link>
        }
        metrics={[
          {
            label: "Active Gmail pool",
            value: overview?.active_email_accounts ?? 0,
            hint: `${totalPoolCapacity}/day combined limit`,
            icon: <Mail className="w-3.5 h-3.5 text-[var(--signal)]" />,
            tone: "signal",
            href: "/settings",
          },
          {
            label: "Active campaigns",
            value: overview?.active_campaigns ?? 0,
            hint: `${campaigns.length} total created`,
            icon: <Send className="w-3.5 h-3.5 text-[var(--signal)]" />,
            href: "/outreach/campaigns",
          },
          {
            label: "Needs approval",
            value: overview?.pending_approvals ?? 0,
            hint: "human-gated drafts",
            icon: <ShieldCheck className="w-3.5 h-3.5 text-[var(--status-warn)]" />,
            tone: (overview?.pending_approvals ?? 0) > 0 ? "warn" : "default",
            href: "/outreach/campaigns",
          },
          {
            label: "Pending contacts",
            value: overview?.pending_review_contacts ?? 0,
            hint: `${overview?.verified_contacts ?? 0} verified ready`,
            icon: <UserCheck className="w-3.5 h-3.5 text-[var(--signal)]" />,
            href: "/outreach/people",
          },
          {
            label: "Sent / Replies",
            value: `${overview?.sent_messages ?? 0} / ${overview?.replies_received ?? 0}`,
            hint: `${overview?.referrals_recorded ?? 0} referrals logged`,
            icon: <Activity className="w-3.5 h-3.5 text-[var(--status-ok)]" />,
            tone: (overview?.referrals_recorded ?? 0) > 0 ? "ok" : "default",
            href: "/outreach/followups",
          },
        ]}
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6 min-w-0">
          {/* Active Campaigns Workbench */}
          <Card className="overflow-hidden">
            <CardHeader
              title={<span id={campTableTitleId}>Campaigns ({campaigns.length})</span>}
              description="30-day referral cycles, weekly discovery, approval queues, and follow-up tracks"
              action={
                <Link href="/outreach/campaigns" className="text-xs font-medium text-[var(--signal)] hover:underline">
                  View all →
                </Link>
              }
            />
            {loading && campaigns.length === 0 ? (
              <div className="overflow-x-hidden">
                <table className="w-full table-fixed">
                  <tbody>
                    <TableSkeleton rows={4} cols={4} />
                  </tbody>
                </table>
              </div>
            ) : campaigns.length === 0 ? (
              <EmptyState
                title="No campaigns created yet"
                description="Start a 30-day weekly Job Referral campaign for companies with open roles >= 65% match."
                action={
                  <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
                    <Plus className="w-3.5 h-3.5" aria-hidden="true" />
                    Create referral campaign
                  </Link>
                }
              />
            ) : (
              <>
                <div tabIndex={0} role="region" aria-labelledby={campTableTitleId} className="responsive-table-wrap">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                        <SortableTh
                          label="Campaign"
                          direction={campSort?.key === "name" ? campSort.direction : null}
                          onSort={() => {
                            setCampSort((s) => toggleSort(s, "name"));
                            setCampPage(0);
                          }}
                        />
                        <SortableTh
                          label="Sender Pool"
                          direction={campSort?.key === "sender" ? campSort.direction : null}
                          onSort={() => {
                            setCampSort((s) => toggleSort(s, "sender"));
                            setCampPage(0);
                          }}
                        />
                        <SortableTh
                          label="Status"
                          direction={campSort?.key === "status" ? campSort.direction : null}
                          onSort={() => {
                            setCampSort((s) => toggleSort(s, "status"));
                            setCampPage(0);
                          }}
                        />
                        <SortableTh
                          label="Pending / Sent"
                          direction={campSort?.key === "pending" ? campSort.direction : null}
                          onSort={() => {
                            setCampSort((s) => toggleSort(s, "pending"));
                            setCampPage(0);
                          }}
                        />
                        <SortableTh
                          label="Expires"
                          direction={campSort?.key === "expires" ? campSort.direction : null}
                          onSort={() => {
                            setCampSort((s) => toggleSort(s, "expires"));
                            setCampPage(0);
                          }}
                        />
                        <th scope="col" className="px-4 py-3 font-medium text-right">Open</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {pagedCampaigns.map((c) => (
                        <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                          <td className="px-4 py-3 min-w-0">
                            <Link href={`/outreach/campaigns/${c.id}`} className="font-medium text-[var(--ink)] hover:text-[var(--signal)]">
                              {c.name}
                            </Link>
                            <div className="text-xs text-[var(--ink-muted)] mt-0.5 truncate max-w-xs">
                              {c.campaign_type.replaceAll("_", " ")} • {(c.company_names || []).join(", ") || "All matching"}
                            </div>
                          </td>
                          <td className="px-4 py-3 text-xs text-[var(--ink-secondary)]">
                            {c.sender_account_emails?.length
                              ? `${c.sender_account_emails.length} Gmail${c.sender_account_emails.length > 1 ? "s" : ""}`
                              : "All active Gmails"}
                          </td>
                          <td className="px-4 py-3">
                            <StatusPill status={c.status} />
                          </td>
                          <td className="px-4 py-3 text-xs font-mono tabular-nums">
                            {c.pending_approval_count} / {c.sent_count}
                          </td>
                          <td className="px-4 py-3 text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                            {c.expires_at ? formatIST(c.expires_at) : "—"}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <Link
                              href={`/outreach/campaigns/${c.id}`}
                              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--signal)] hover:underline"
                            >
                              Cockpit <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  page={safeCampPage}
                  totalPages={campTotalPages}
                  pageSize={campPageSize}
                  onPageSizeChange={(next) => {
                    setCampPageSize(next);
                    setCampPage(0);
                  }}
                  onPageChange={setCampPage}
                  summary={`Showing ${safeCampPage * campPageSize + 1}–${Math.min(
                    (safeCampPage + 1) * campPageSize,
                    sortedCampaigns.length
                  )} of ${sortedCampaigns.length} campaigns`}
                  className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
                />
              </>
            )}
          </Card>

          {/* Gmail Sending Pool Health Table */}
          {accounts.length > 0 && (
            <Card className="overflow-hidden">
              <CardHeader
                title={`Gmail Sending Pool (${activeAccts.length} active)`}
                description="Load-balanced sender accounts and bounded IMAP sync state"
                action={
                  <Link href="/settings" className="text-xs font-medium text-[var(--signal)] hover:underline">
                    Manage &amp; Sync →
                  </Link>
                }
              />
              <div className="divide-y divide-[var(--border)]">
                {accounts.map((a) => {
                  const stats = accountStatsMap.get(a.id);
                  return (
                    <div
                      key={a.id}
                      className="px-5 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                    >
                      <div className="min-w-0 flex items-center gap-2.5">
                        <Mail className="w-3.5 h-3.5 text-[var(--signal)] shrink-0" aria-hidden="true" />
                        <span className="font-mono font-medium text-[var(--ink)] truncate min-w-0">
                          {a.email_address}
                        </span>
                        <StatusPill status={a.status} />
                      </div>
                      <div className="flex flex-wrap items-center gap-5 shrink-0">
                        <QuotaMeter
                          used={stats?.sent_24h ?? 0}
                          limit={a.daily_send_limit}
                          label={`${stats?.sent_24h ?? 0}/${a.daily_send_limit} today`}
                        />
                        <div className="text-right font-mono text-[11px] text-[var(--ink-muted)] tabular-nums min-w-[115px]">
                          {a.last_sync_at ? formatIST(a.last_sync_at) : "Sync pending"}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}
        </div>

        {/* Right Rail: Action Queues & Security Audit */}
        <div className="space-y-6">
          <Card className="overflow-hidden">
            <CardHeader title="Review Queues" description="Items requiring confirmation before automation" />
            <div className="divide-y divide-[var(--border)] text-xs">
              <Link
                href="/outreach/people"
                className="flex items-center justify-between px-5 py-3.5 hover:bg-[var(--surface-subtle)]/50 transition-colors duration-150"
              >
                <div className="min-w-0">
                  <div className="font-medium text-[var(--ink)]">Pending contacts</div>
                  <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                    Promote IMAP contacts or import OpenSearch
                  </div>
                </div>
                <span
                  className={`font-mono font-semibold tabular-nums px-2 py-0.5 rounded-full ${
                    (overview?.pending_review_contacts ?? 0) > 0
                      ? "bg-[var(--signal-soft)] text-[var(--signal)]"
                      : "text-[var(--ink-muted)]"
                  }`}
                >
                  {loading && !overview ? "…" : overview?.pending_review_contacts ?? 0}
                </span>
              </Link>
              <Link
                href="/outreach/inbox"
                className="flex items-center justify-between px-5 py-3.5 hover:bg-[var(--surface-subtle)]/50 transition-colors duration-150"
              >
                <div className="min-w-0">
                  <div className="font-medium text-[var(--ink)]">Ambiguous job links</div>
                  <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                    Verify synced thread-to-job associations
                  </div>
                </div>
                <span
                  className={`font-mono font-semibold tabular-nums px-2 py-0.5 rounded-full ${
                    (overview?.ambiguous_email_links ?? 0) > 0
                      ? "bg-[var(--status-warn-bg)] text-[var(--status-warn)]"
                      : "text-[var(--ink-muted)]"
                  }`}
                >
                  {loading && !overview ? "…" : overview?.ambiguous_email_links ?? 0}
                </span>
              </Link>
              <Link
                href="/outreach/followups"
                className="flex items-center justify-between px-5 py-3.5 hover:bg-[var(--surface-subtle)]/50 transition-colors duration-150"
              >
                <div className="min-w-0">
                  <div className="font-medium text-[var(--ink)]">Follow-ups &amp; outcomes</div>
                  <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                    Conditional Day 7 / 14 / 21 thread nudges
                  </div>
                </div>
                <span className="font-mono font-semibold text-[var(--signal)] tabular-nums inline-flex items-center gap-1">
                  <Clock className="w-3 h-3" aria-hidden="true" />
                  {loading && !overview ? "…" : overview?.due_followups ?? 0}
                </span>
              </Link>
            </div>
          </Card>

          <Card>
            <CardHeader title="Security & Campaign Audit" />
            <div className="p-4 pb-5 space-y-2.5 text-xs max-h-80 overflow-y-auto">
              {loading && !overview ? (
                <div className="space-y-2">
                  <Skeleton className="h-4 w-3/4" />
                  <Skeleton className="h-4 w-2/3" />
                </div>
              ) : recentAudit.length === 0 ? (
                <p className="text-[var(--ink-muted)]">No audit events recorded yet.</p>
              ) : (
                recentAudit.map((ev) => (
                  <div key={ev.id} className="border-b border-[var(--border)] pb-2 last:border-0">
                    <div className="font-mono text-[11px] text-[var(--signal)]">{ev.event_type}</div>
                    <div className="text-[var(--ink)] mt-0.5">{ev.summary}</div>
                    <div className="text-[var(--ink-muted)] mt-0.5 tabular-nums">{formatIST(ev.created_at)}</div>
                  </div>
                ))
              )}
            </div>
          </Card>
        </div>
      </div>
    </section>
  );
}
