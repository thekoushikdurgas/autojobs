"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";
import { Activity, Ban, Mail, Play, RefreshCw, Send, Sparkles, X } from "lucide-react";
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
  Select,
  StatusBanner,
  StatusPill,
  TableSkeleton,
} from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { outreachApi } from "@/lib/outreach-api";
import type { OutreachAnalytics, OutreachFollowup } from "@/lib/outreach-types";

export default function FollowupsAnalyticsPage() {
  const [followups, setFollowups] = useState<OutreachFollowup[]>([]);
  const [analytics, setAnalytics] = useState<OutreachAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const tableTitleId = useId();
  const acctTableTitleId = useId();

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [fuRows, ana] = await Promise.all([
        outreachApi.listFollowups({ status: statusFilter || undefined }),
        outreachApi.analytics(),
      ]);
      setFollowups(fuRows);
      setAnalytics(ana);
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to load follow-ups.",
      });
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleProcessDue() {
    setBusy(true);
    setBanner(null);
    try {
      const res = await outreachApi.processFollowups();
      const prepared = Array.isArray(res.prepared_message_ids) ? res.prepared_message_ids.length : 0;
      const cancelled = Number(res.cancelled ?? 0);
      setBanner({
        tone: "ok",
        text: `Evaluated ${Number(res.evaluated ?? 0)} due follow-ups: ${prepared} prepared, ${cancelled} stopped automatically.`,
      });
      await load();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Failed to evaluate follow-ups." });
    } finally {
      setBusy(false);
    }
  }

  const referralsTotal =
    (analytics?.outcomes_by_type?.referral_offered ?? 0) +
    (analytics?.outcomes_by_type?.referral_submitted ?? 0);

  return (
    <AppShell
      title="Follow-ups & Outcomes Analytics"
      subtitle="Conditional same-thread follow-ups (Day 7 / 14 / 21), stop conditions, reply rates, and per-Gmail quotas"
      actions={
        <>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </Button>
          <Button type="button" variant="primary" size="sm" disabled={busy} onClick={() => void handleProcessDue()}>
            <Play className="w-3.5 h-3.5" aria-hidden="true" />
            Evaluate Due Follow-ups
          </Button>
        </>
      }
    >
      {banner && <StatusBanner tone={banner.tone} className="mb-5">{banner.text}</StatusBanner>}

      <OutreachSignalStrip
        loading={loading && !analytics}
        headerLeft={
          <>
            <StatusPill status="active" label="Same-thread conditional engine" />
            <span className="font-mono text-[var(--ink-tertiary)] tabular-nums">
              {analytics?.recipients_total ?? 0} total recipients tracked
            </span>
          </>
        }
        metrics={[
          {
            label: "Sent total",
            value: analytics?.sent_total ?? 0,
            hint: "delivered messages",
            icon: <Send className="w-3.5 h-3.5 text-[var(--signal)]" />,
          },
          {
            label: "Replies",
            value: analytics?.replied_total ?? 0,
            hint: "auto-stops follow-ups",
            icon: <Mail className="w-3.5 h-3.5 text-[var(--signal)]" />,
          },
          {
            label: "Reply rate",
            value: `${analytics?.reply_rate_pct ?? 0}%`,
            hint: "replied / delivered",
            icon: <Activity className="w-3.5 h-3.5 text-[var(--signal)]" />,
            tone: "signal",
          },
          {
            label: "Referrals",
            value: referralsTotal,
            hint: "offered & submitted",
            icon: <Sparkles className="w-3.5 h-3.5 text-[var(--status-ok)]" />,
            tone: referralsTotal > 0 ? "ok" : "default",
          },
          {
            label: "Suppressed emails",
            value: analytics?.suppressed_total ?? 0,
            hint: "globally DNC blocked",
            icon: <Ban className="w-3.5 h-3.5 text-[var(--ink-muted)]" />,
          },
        ]}
      />

      {Array.isArray(analytics?.accounts) && analytics.accounts.length > 0 && (
        <Card className="overflow-hidden mb-6">
          <CardHeader
            title={<span id={acctTableTitleId}>Per-Gmail Account Performance ({analytics.accounts.length})</span>}
            description="24-hour quota consumption, drafted queue depth, deliveries, and reply attribution across connected Gmails"
          />
          <div tabIndex={0} role="region" aria-labelledby={acctTableTitleId} className="responsive-table-wrap">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                  <th scope="col" className="px-4 py-2.5">Gmail Account</th>
                  <th scope="col" className="px-4 py-2.5">Status</th>
                  <th scope="col" className="px-4 py-2.5">Daily Quota (24h)</th>
                  <th scope="col" className="px-4 py-2.5">Drafted / Queued</th>
                  <th scope="col" className="px-4 py-2.5">Sent Total</th>
                  <th scope="col" className="px-4 py-2.5">Replies</th>
                  <th scope="col" className="px-4 py-2.5">Failed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {analytics.accounts.map((a) => (
                  <tr key={a.id} className="hover:bg-[var(--surface-subtle)]/40">
                    <td className="px-4 py-3 font-mono text-xs font-medium text-[var(--ink)]">
                      {a.email_address}
                    </td>
                    <td className="px-4 py-3">
                      <StatusPill status={a.status} />
                    </td>
                    <td className="px-4 py-3">
                      <QuotaMeter
                        used={a.sent_24h}
                        limit={a.daily_send_limit}
                        label={`${a.sent_24h} / ${a.daily_send_limit}`}
                      />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs tabular-nums">{a.drafted_count}</td>
                    <td className="px-4 py-3 font-mono text-xs tabular-nums">{a.sent_count}</td>
                    <td className="px-4 py-3 font-mono text-xs tabular-nums text-[var(--signal)] font-semibold">
                      {a.replied_count}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                      {a.failed_count}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Card className="overflow-hidden">
        <CardHeader
          title={<span id={tableTitleId}>Scheduled &amp; Historical Follow-ups ({followups.length})</span>}
          description="Automatically cancels on reply, bounce, unsubscribe, closed job, or Day 30 campaign expiry"
          action={
            <Select
              aria-label="Filter follow-up status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="w-40 h-9 text-xs"
            >
              <option value="">All statuses</option>
              <option value="planned">Planned</option>
              <option value="needs_approval">Needs approval</option>
              <option value="queued">Queued</option>
              <option value="sent">Sent</option>
              <option value="cancelled">Cancelled</option>
              <option value="expired">Expired</option>
            </Select>
          }
        />

        {loading && followups.length === 0 ? (
          <div className="responsive-table-wrap">
            <table className="w-full">
              <tbody>
                <TableSkeleton rows={4} cols={7} />
              </tbody>
            </table>
          </div>
        ) : followups.length === 0 ? (
          <EmptyState
            title="No follow-ups scheduled yet"
            description="Follow-ups are scheduled automatically after initial outreach delivery."
          />
        ) : (
          <div tabIndex={0} role="region" aria-labelledby={tableTitleId} className="responsive-table-wrap">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                  <th scope="col" className="px-4 py-2.5">Campaign</th>
                  <th scope="col" className="px-4 py-2.5">Recipient</th>
                  <th scope="col" className="px-4 py-2.5">Step</th>
                  <th scope="col" className="px-4 py-2.5">Due (IST)</th>
                  <th scope="col" className="px-4 py-2.5">Status</th>
                  <th scope="col" className="px-4 py-2.5">Stop / Reason</th>
                  <th scope="col" className="px-4 py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {followups.map((f) => (
                  <tr key={f.id} className="hover:bg-[var(--surface-subtle)]/40">
                    <td className="px-4 py-2.5">
                      <Link href={`/outreach/campaigns/${f.campaign_id}`} className="text-[var(--signal)] hover:underline font-medium">
                        {f.campaign_name || `Campaign #${f.campaign_id}`}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5">
                      <div className="font-medium text-[var(--ink)]">{f.recipient_name || f.recipient_email}</div>
                      <div className="text-xs font-mono text-[var(--ink-muted)]">{f.recipient_email}</div>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs">
                      <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] text-[var(--ink-secondary)]">
                        Step {f.sequence_step}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-[var(--ink-muted)] tabular-nums">
                      {formatIST(f.due_at)}
                    </td>
                    <td className="px-4 py-2.5"><StatusPill status={f.status} /></td>
                    <td className="px-4 py-2.5 text-xs text-[var(--ink-muted)]">{f.stop_reason || "—"}</td>
                    <td className="px-4 py-2.5 text-right">
                      {["planned", "due", "needs_approval", "queued"].includes(f.status) && (
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={async () => {
                            await outreachApi.cancelFollowup(f.id);
                            await load();
                          }}
                        >
                          <X className="w-3.5 h-3.5" aria-hidden="true" />
                          Cancel
                        </Button>
                      )}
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
