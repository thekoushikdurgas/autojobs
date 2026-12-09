"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";
import {
  Activity,
  ArrowUpRight,
  Clock,
  Mail,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import {
  OutreachSignalStrip,
  QuotaMeter,
} from "@/components/outreach/OutreachPrimitives";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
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
import { mailApi, outreachApi } from "@/lib/outreach-api";
import type {
  EmailAccount,
  OutreachAnalytics,
  OutreachCampaign,
  OutreachOverview,
} from "@/lib/outreach-types";

export default function OutreachOverviewPage() {
  const [overview, setOverview] = useState<OutreachOverview | null>(null);
  const [campaigns, setCampaigns] = useState<OutreachCampaign[]>([]);
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [analytics, setAnalytics] = useState<OutreachAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [accountsLoaded, setAccountsLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
    if (ovRes.status === "fulfilled") setOverview(ovRes.value);
    else errors.push(ovRes.reason instanceof ApiError ? ovRes.reason.message : "overview");

    if (campsRes.status === "fulfilled") setCampaigns(campsRes.value);
    else errors.push(campsRes.reason instanceof ApiError ? campsRes.reason.message : "campaigns");

    if (acctsRes.status === "fulfilled") {
      setAccounts(acctsRes.value);
      setAccountsLoaded(true);
    } else {
      setAccountsLoaded(false);
      errors.push(acctsRes.reason instanceof ApiError ? acctsRes.reason.message : "Gmail accounts");
    }

    if (anaRes.status === "fulfilled") setAnalytics(anaRes.value);
    if (errors.length > 0) {
      setError(errors[0]);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const activeAccts = accounts.filter((a) => a.status === "active");
  const totalPoolCapacity = activeAccts.reduce((acc, a) => acc + a.daily_send_limit, 0);
  const accountStatsMap = new Map(
    (Array.isArray(analytics?.accounts) ? analytics.accounts : []).map((a) => [a.id, a])
  );
  const poolSentToday = activeAccts.reduce(
    (acc, a) => acc + (accountStatsMap.get(a.id)?.sent_24h ?? 0),
    0
  );

  return (
    <AppShell
      title="Outreach & Referrals"
      subtitle="Multi-Gmail referral engine, weekly 65%+ job matching, approval gates, and synced inbox intelligence"
      actions={
        <>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </Button>
          <Link href="/settings" className={buttonClasses("secondary", "sm")}>
            <Mail className="w-3.5 h-3.5" aria-hidden="true" />
            Gmail setup ({accounts.length})
          </Link>
          <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
            <Plus className="w-3.5 h-3.5" aria-hidden="true" />
            New campaign
          </Link>
        </>
      }
    >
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
              <div className="responsive-table-wrap">
                <table className="w-full">
                  <tbody>
                    <TableSkeleton rows={4} cols={6} />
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
              <div tabIndex={0} role="region" aria-labelledby={campTableTitleId} className="responsive-table-wrap">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                      <th scope="col" className="px-4 py-2.5">Campaign</th>
                      <th scope="col" className="px-4 py-2.5">Sender Pool</th>
                      <th scope="col" className="px-4 py-2.5">Status</th>
                      <th scope="col" className="px-4 py-2.5">Pending / Sent</th>
                      <th scope="col" className="px-4 py-2.5">Expires</th>
                      <th scope="col" className="px-4 py-2.5 text-right">Open</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {campaigns.slice(0, 8).map((c) => (
                      <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                        <td className="px-4 py-3 min-w-0">
                          <Link href={`/outreach/campaigns/${c.id}`} className="font-medium text-[var(--ink)] hover:text-[var(--signal)]">
                            {c.name}
                          </Link>
                          <div className="text-xs text-[var(--ink-muted)] mt-0.5 truncate max-w-xs">
                            {c.campaign_type.replaceAll("_", " ")} • {c.company_names.join(", ") || "All matching"}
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
            )}
          </Card>

          {/* Gmail Sending Pool Health Table (no nested cards) */}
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
            <div className="p-4 space-y-2.5 text-xs max-h-80 overflow-y-auto">
              {loading && !overview ? (
                <div className="space-y-2">
                  <Skeleton className="h-4 w-3/4" />
                  <Skeleton className="h-4 w-2/3" />
                </div>
              ) : (overview?.recent_audit || []).length === 0 ? (
                <p className="text-[var(--ink-muted)]">No audit events recorded yet.</p>
              ) : (
                overview!.recent_audit.map((ev) => (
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
    </AppShell>
  );
}
