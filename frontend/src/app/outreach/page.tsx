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
import { AppShell } from "@/components/shell/AppShell";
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
import { ApiError } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { mailApi, outreachApi } from "@/lib/outreach-api";
import type { EmailAccount, OutreachCampaign, OutreachOverview } from "@/lib/outreach-types";

export default function OutreachOverviewPage() {
  const [overview, setOverview] = useState<OutreachOverview | null>(null);
  const [campaigns, setCampaigns] = useState<OutreachCampaign[]>([]);
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const campTableTitleId = useId();

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, camps, accts] = await Promise.all([
        outreachApi.overview(),
        outreachApi.listCampaigns(),
        mailApi.listAccounts(),
      ]);
      setOverview(ov);
      setCampaigns(camps);
      setAccounts(accts);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load outreach overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <AppShell
      title="Outreach & Referrals"
      subtitle="Connected Gmail intelligence, weekly 65% job-referral engine, approval queues, and follow-ups"
      actions={
        <>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()}>
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
          <Link href="/settings" className={buttonClasses("secondary", "sm")}>
            <Mail className="w-3.5 h-3.5" />
            Gmail setup ({accounts.length})
          </Link>
          <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
            <Plus className="w-3.5 h-3.5" />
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

      {accounts.length === 0 && !loading && (
        <StatusBanner tone="info" className="mb-5">
          No Gmail account connected yet.{" "}
          <Link href="/settings" className="font-semibold underline">
            Connect Gmail with an App Password in Settings
          </Link>{" "}
          to sync company emails and send verified referral outreach.
        </StatusBanner>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4 mb-6">
        {loading && !overview ? (
          Array.from({ length: 6 }).map((_, idx) => (
            <Card key={idx} className="p-4">
              <Skeleton className="h-3 w-20 mb-2" />
              <Skeleton className="h-7 w-12" />
            </Card>
          ))
        ) : (
          <>
            <Card className="p-4">
              <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
                <Mail className="w-3.5 h-3.5 text-[var(--signal)]" />
                Active Gmail
              </div>
              <div className="mt-1 text-2xl font-semibold text-[var(--ink)] tabular-nums">
                {overview?.active_email_accounts ?? 0}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
                <Send className="w-3.5 h-3.5 text-[var(--signal)]" />
                Active campaigns
              </div>
              <div className="mt-1 text-2xl font-semibold text-[var(--ink)] tabular-nums">
                {overview?.active_campaigns ?? 0}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
                <ShieldCheck className="w-3.5 h-3.5 text-[var(--status-warn)]" />
                Needs approval
              </div>
              <div className="mt-1 text-2xl font-semibold text-[var(--ink)] tabular-nums">
                {overview?.pending_approvals ?? 0}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
                <UserCheck className="w-3.5 h-3.5 text-[var(--signal)]" />
                Pending contacts
              </div>
              <div className="mt-1 text-2xl font-semibold text-[var(--ink)] tabular-nums">
                {overview?.pending_review_contacts ?? 0}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-[var(--ink-muted)]" />
                Sent / Replies
              </div>
              <div className="mt-1 text-2xl font-semibold text-[var(--ink)] tabular-nums">
                {overview?.sent_messages ?? 0} / {overview?.replies_received ?? 0}
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-xs text-[var(--ink-muted)] flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-[var(--status-ok)]" />
                Referrals
              </div>
              <div className="mt-1 text-2xl font-semibold text-[var(--ink)] tabular-nums">
                {overview?.referrals_recorded ?? 0}
              </div>
            </Card>
          </>
        )}
      </div>

      {/* Main Content */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2 overflow-hidden">
          <CardHeader
            title={<span id={campTableTitleId}>Campaigns ({campaigns.length})</span>}
            description="30-day job-referral cycles, weekly discovery, approval queues, and follow-up tracks"
            action={
              <Link href="/outreach/campaigns" className="text-xs font-medium text-[var(--signal)] hover:underline">
                View all →
              </Link>
            }
          />
          {campaigns.length === 0 ? (
            <EmptyState
              title="No campaigns created yet"
              description="Start a 30-day weekly Job Referral campaign for companies with open roles >= 65% match."
              action={
                <Link href="/outreach/campaigns/new" className={buttonClasses("primary", "sm")}>
                  <Plus className="w-3.5 h-3.5" />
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
                    <th scope="col" className="px-4 py-2.5">Mode</th>
                    <th scope="col" className="px-4 py-2.5">Status</th>
                    <th scope="col" className="px-4 py-2.5">Pending / Sent</th>
                    <th scope="col" className="px-4 py-2.5">Expires</th>
                    <th scope="col" className="px-4 py-2.5 text-right">Open</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {campaigns.slice(0, 8).map((c) => (
                    <tr key={c.id} className="hover:bg-[var(--surface-subtle)]/40">
                      <td className="px-4 py-2.5">
                        <div className="font-medium text-[var(--ink)]">{c.name}</div>
                        <div className="text-xs text-[var(--ink-muted)]">
                          {c.campaign_type.replace("_", " ")} • {c.company_names.join(", ") || "All matching"}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 text-xs text-[var(--ink-secondary)]">
                        {c.sending_mode.replace("_", " ")}
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusPill status={c.status} />
                      </td>
                      <td className="px-4 py-2.5 text-xs font-mono tabular-nums">
                        {c.pending_approval_count} / {c.sent_count}
                      </td>
                      <td className="px-4 py-2.5 text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                        {c.expires_at ? formatIST(c.expires_at) : "—"}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <Link
                          href={`/outreach/campaigns/${c.id}`}
                          className="inline-flex items-center gap-1 text-xs font-medium text-[var(--signal)] hover:underline"
                        >
                          Cockpit <ArrowUpRight className="w-3.5 h-3.5" />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Quick Navigation" description="Jump directly to review queues" />
            <div className="p-4 space-y-2 text-xs">
              <Link
                href="/outreach/people"
                className="flex items-center justify-between p-3 rounded-[var(--radius-md)] border border-[var(--border)] hover:border-[var(--signal-border)] hover:bg-[var(--signal-soft)]/35"
              >
                <span className="font-medium text-[var(--ink)]">Pending review contacts</span>
                <span className="font-mono font-semibold text-[var(--signal)] tabular-nums">
                  {overview?.pending_review_contacts ?? 0}
                </span>
              </Link>
              <Link
                href="/outreach/inbox"
                className="flex items-center justify-between p-3 rounded-[var(--radius-md)] border border-[var(--border)] hover:border-[var(--signal-border)] hover:bg-[var(--signal-soft)]/35"
              >
                <span className="font-medium text-[var(--ink)]">Ambiguous email job links</span>
                <span className="font-mono font-semibold text-[var(--signal)] tabular-nums">
                  {overview?.ambiguous_email_links ?? 0}
                </span>
              </Link>
              <Link
                href="/outreach/followups"
                className="flex items-center justify-between p-3 rounded-[var(--radius-md)] border border-[var(--border)] hover:border-[var(--signal-border)] hover:bg-[var(--signal-soft)]/35"
              >
                <span className="font-medium text-[var(--ink)]">Follow-ups & outcomes</span>
                <span className="font-mono font-semibold text-[var(--signal)] tabular-nums">
                  {overview?.due_followups ?? 0}
                </span>
              </Link>
            </div>
          </Card>

          <Card>
            <CardHeader title="Recent Security & Campaign Audit" />
            <div className="p-4 space-y-2.5 text-xs max-h-80 overflow-y-auto">
              {(overview?.recent_audit || []).length === 0 ? (
                <p className="text-[var(--ink-muted)]">No audit events recorded yet.</p>
              ) : (
                overview!.recent_audit.map((ev) => (
                  <div key={ev.id} className="border-b border-[var(--border)] pb-2 last:border-0">
                    <div className="font-mono text-[11px] text-[var(--signal)]">{ev.event_type}</div>
                    <div className="text-[var(--ink)] mt-0.5">{ev.summary}</div>
                    <div className="text-[var(--ink-muted)] mt-0.5">{formatIST(ev.created_at)}</div>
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
