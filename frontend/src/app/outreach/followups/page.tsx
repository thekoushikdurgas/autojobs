"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";
import { Activity, Ban, Mail, Play, RefreshCw, Send, Sparkles, X } from "lucide-react";
import { Pagination, SortableTh } from "@/components/ui/DataTable";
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
  StatusBanner,
  StatusPill,
  TableSkeleton,
} from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { outreachApi } from "@/lib/outreach-api";
import type { OutreachAnalytics, OutreachFollowup } from "@/lib/outreach-types";
import { sortRows, toggleSort, type SortState } from "@/lib/table";

export default function FollowupsAnalyticsPage() {
  const [followups, setFollowups] = useState<OutreachFollowup[]>([]);
  const [followupTotal, setFollowupTotal] = useState(0);
  const [statusCounts, setStatusCounts] = useState<Record<string, number>>({});
  const [analytics, setAnalytics] = useState<OutreachAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  // Default to planned: nearly all scheduled rows live here until Day 7/14/21 sends.
  const [statusFilter, setStatusFilter] = useState("planned");
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [acctSort, setAcctSort] = useState<SortState<"email" | "status" | "quota" | "drafted" | "sent" | "replied" | "failed"> | null>(null);
  const [acctPage, setAcctPage] = useState(0);
  const [acctPageSize, setAcctPageSize] = useState(10);
  const [fuSort, setFuSort] = useState<SortState<"campaign" | "recipient" | "step" | "due" | "status" | "reason"> | null>(null);
  const [fuPage, setFuPage] = useState(0);
  const [fuPageSize, setFuPageSize] = useState(25);
  const tableTitleId = useId();
  const acctTableTitleId = useId();

  const load = useCallback(
    async (opts?: { refresh?: boolean }) => {
      setLoading(true);
      try {
        const refresh = Boolean(opts?.refresh);
        const offset = fuPage * fuPageSize;
        const [fuPageData, ana] = await Promise.all([
          outreachApi.listFollowups(
            {
              status: statusFilter || undefined,
              limit: fuPageSize,
              offset,
            },
            { refresh }
          ),
          outreachApi.analytics({ refresh }),
        ]);
        setFollowups(fuPageData.items);
        setFollowupTotal(fuPageData.total);
        setStatusCounts(fuPageData.status_counts || {});
        setAnalytics(ana);
      } catch (err) {
        setBanner({
          tone: "danger",
          text: err instanceof ApiError ? err.message : "Failed to load follow-ups.",
        });
      } finally {
        setLoading(false);
      }
    },
    [statusFilter, fuPage, fuPageSize]
  );

  useEffect(() => {
    void load({ refresh: true });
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
      await load({ refresh: true });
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
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => void load({ refresh: true })}
            disabled={loading}
          >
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

      <nav aria-label="Breadcrumb" className="mb-4 flex items-center gap-1.5 text-xs text-[var(--ink-muted)]">
        <Link href="/outreach/campaigns" className="hover:text-[var(--signal)] transition-colors">
          Outreach &amp; Referrals
        </Link>
        <span aria-hidden="true">/</span>
        <span className="font-medium text-[var(--ink)]">Follow-ups</span>
      </nav>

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

      {Array.isArray(analytics?.accounts) && analytics.accounts.length > 0 && (() => {
        const sortedAccounts = sortRows(analytics.accounts, acctSort, {
          email: (a) => a.email_address,
          status: (a) => a.status,
          quota: (a) => a.sent_24h,
          drafted: (a) => a.drafted_count,
          sent: (a) => a.sent_count,
          replied: (a) => a.replied_count,
          failed: (a) => a.failed_count,
        });
        const acctTotalPages = Math.max(1, Math.ceil(sortedAccounts.length / acctPageSize));
        const safeAcctPage = Math.min(acctPage, acctTotalPages - 1);
        const pagedAccounts = sortedAccounts.slice(
          safeAcctPage * acctPageSize,
          (safeAcctPage + 1) * acctPageSize
        );
        return (
          <Card className="overflow-hidden mb-6">
            <CardHeader
              title={<span id={acctTableTitleId}>Per-Gmail Account Performance ({analytics.accounts.length})</span>}
              description="24-hour quota consumption, drafted queue depth, deliveries, and reply attribution across connected Gmails"
            />
            <div tabIndex={0} role="region" aria-labelledby={acctTableTitleId} className="responsive-table-wrap">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                    <SortableTh
                      label="Gmail Account"
                      direction={acctSort?.key === "email" ? acctSort.direction : null}
                      onSort={() => {
                        setAcctSort((s) => toggleSort(s, "email"));
                        setAcctPage(0);
                      }}
                    />
                    <SortableTh
                      label="Status"
                      direction={acctSort?.key === "status" ? acctSort.direction : null}
                      onSort={() => {
                        setAcctSort((s) => toggleSort(s, "status"));
                        setAcctPage(0);
                      }}
                    />
                    <SortableTh
                      label="Daily Quota (24h)"
                      direction={acctSort?.key === "quota" ? acctSort.direction : null}
                      onSort={() => {
                        setAcctSort((s) => toggleSort(s, "quota"));
                        setAcctPage(0);
                      }}
                    />
                    <SortableTh
                      label="Drafted / Queued"
                      align="right"
                      direction={acctSort?.key === "drafted" ? acctSort.direction : null}
                      onSort={() => {
                        setAcctSort((s) => toggleSort(s, "drafted"));
                        setAcctPage(0);
                      }}
                    />
                    <SortableTh
                      label="Sent Total"
                      align="right"
                      direction={acctSort?.key === "sent" ? acctSort.direction : null}
                      onSort={() => {
                        setAcctSort((s) => toggleSort(s, "sent"));
                        setAcctPage(0);
                      }}
                    />
                    <SortableTh
                      label="Replies"
                      align="right"
                      direction={acctSort?.key === "replied" ? acctSort.direction : null}
                      onSort={() => {
                        setAcctSort((s) => toggleSort(s, "replied"));
                        setAcctPage(0);
                      }}
                    />
                      <th scope="col" className="px-4 py-3 font-semibold text-right">Reply Rate</th>
                      <SortableTh
                        label="Failed"
                      align="right"
                      direction={acctSort?.key === "failed" ? acctSort.direction : null}
                      onSort={() => {
                        setAcctSort((s) => toggleSort(s, "failed"));
                        setAcctPage(0);
                      }}
                    />
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)]">
                  {pagedAccounts.map((a) => (
                    <tr key={a.id} className="hover:bg-[var(--surface-subtle)]/40">
                      <td className="px-4 py-3 font-mono text-xs font-medium text-[var(--ink)]">
                        {a.email_address}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusPill status={a.status} />
                          {a.quota_status && (
                            <span
                              className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                                a.quota_status === "Near Limit"
                                  ? "bg-[var(--status-warn-bg)] text-[var(--status-warn)] border border-[var(--status-warn-border)]"
                                  : "bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)]"
                              }`}
                            >
                              {a.quota_status}
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <QuotaMeter
                          used={a.sent_24h}
                          limit={a.daily_send_limit}
                          label={`${a.sent_24h} / ${a.daily_send_limit}`}
                        />
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">{a.drafted_count}</td>
                      <td className="px-4 py-3 text-right font-mono text-xs tabular-nums">{a.sent_count}</td>
                      <td className="px-4 py-3 text-right font-mono text-xs tabular-nums text-[var(--signal)] font-semibold">
                        {a.replied_count}
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs tabular-nums text-[var(--signal)] font-semibold">
                        {a.reply_rate_pct ?? (a.sent_count > 0 ? Number(((a.replied_count / a.sent_count) * 100).toFixed(1)) : 0)}%
                      </td>
                      <td className="px-4 py-3 text-right font-mono text-xs tabular-nums text-[var(--ink-muted)]">
                        {a.failed_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={safeAcctPage}
              totalPages={acctTotalPages}
              pageSize={acctPageSize}
              onPageSizeChange={(next) => {
                setAcctPageSize(next);
                setAcctPage(0);
              }}
              onPageChange={setAcctPage}
              summary={`Showing ${safeAcctPage * acctPageSize + 1}–${Math.min(
                (safeAcctPage + 1) * acctPageSize,
                sortedAccounts.length
              )} of ${sortedAccounts.length} accounts`}
              className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
            />
          </Card>
        );
      })()}

      <Card className="overflow-hidden">
        <CardHeader
          title={
            <span id={tableTitleId}>
              Scheduled &amp; Historical Follow-ups ({followupTotal}
              {statusFilter ? ` ${statusFilter.replace(/_/g, " ")}` : ""})
            </span>
          }
          description="Day 7/14/21 same-thread steps (not initial outreach). Automatically cancels on reply, bounce, unsubscribe, closed job, or Day 30 expiry."
          action={
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Filter follow-up status">
              {[
                { value: "", label: "All", count: Object.values(statusCounts).reduce((a, b) => a + b, 0) || followupTotal },
                { value: "planned", label: "Planned", count: statusCounts.planned ?? 0 },
                { value: "needs_approval", label: "Needs approval", count: statusCounts.needs_approval ?? 0 },
                { value: "queued", label: "Queued", count: statusCounts.queued ?? 0 },
                { value: "sent", label: "Sent", count: statusCounts.sent ?? 0 },
                { value: "cancelled", label: "Cancelled", count: statusCounts.cancelled ?? 0 },
              ].map((opt) => {
                const active = statusFilter === opt.value;
                return (
                  <button
                    key={opt.value || "all"}
                    type="button"
                    onClick={() => {
                      setStatusFilter(opt.value);
                      setFuPage(0);
                    }}
                    className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer tabular-nums ${
                      active
                        ? "bg-[var(--signal)] text-white"
                        : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] hover:text-[var(--ink)]"
                    }`}
                  >
                    {opt.label} ({opt.count})
                  </button>
                );
              })}
            </div>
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
            title={
              statusFilter
                ? `No “${statusFilter.replace(/_/g, " ")}” follow-ups`
                : "No follow-ups scheduled yet"
            }
            description={
              statusFilter === "sent"
                ? "“Follow-up sent” means the Day 7/14/21 follow-up email was delivered — not the initial outreach. Switch to Planned to see upcoming steps."
                : statusFilter === "planned"
                  ? "No upcoming follow-ups are scheduled. They appear automatically after initial outreach delivery."
                  : statusFilter
                    ? "Nothing matches this filter. Try Planned (upcoming) or All statuses — initial outreach sends do not appear here."
                    : "Follow-ups are scheduled automatically after initial outreach delivery."
            }
          />
        ) : (() => {
          const sortedFollowups = sortRows(followups, fuSort, {
            campaign: (f) => f.campaign_name || `Campaign #${f.campaign_id}`,
            recipient: (f) => f.recipient_name || f.recipient_email,
            step: (f) => f.sequence_step,
            due: (f) => f.due_at,
            status: (f) => f.status,
            reason: (f) => f.stop_reason || "",
          });
          const fuTotalPages = Math.max(1, Math.ceil(followupTotal / fuPageSize));
          const safeFuPage = Math.min(fuPage, fuTotalPages - 1);
          const rangeStart = followupTotal === 0 ? 0 : safeFuPage * fuPageSize + 1;
          const rangeEnd = Math.min((safeFuPage + 1) * fuPageSize, followupTotal);
          return (
            <>
              <div tabIndex={0} role="region" aria-labelledby={tableTitleId} className="responsive-table-wrap">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
                      <SortableTh
                        label="Campaign"
                        direction={fuSort?.key === "campaign" ? fuSort.direction : null}
                        onSort={() => {
                          setFuSort((s) => toggleSort(s, "campaign"));
                        }}
                      />
                      <SortableTh
                        label="Recipient"
                        direction={fuSort?.key === "recipient" ? fuSort.direction : null}
                        onSort={() => {
                          setFuSort((s) => toggleSort(s, "recipient"));
                        }}
                      />
                      <SortableTh
                        label="Step"
                        direction={fuSort?.key === "step" ? fuSort.direction : null}
                        onSort={() => {
                          setFuSort((s) => toggleSort(s, "step"));
                        }}
                      />
                      <SortableTh
                        label="Due (IST)"
                        direction={fuSort?.key === "due" ? fuSort.direction : null}
                        onSort={() => {
                          setFuSort((s) => toggleSort(s, "due"));
                        }}
                      />
                      <SortableTh
                        label="Status"
                        direction={fuSort?.key === "status" ? fuSort.direction : null}
                        onSort={() => {
                          setFuSort((s) => toggleSort(s, "status"));
                        }}
                      />
                      <SortableTh
                        label="Stop / Reason"
                        direction={fuSort?.key === "reason" ? fuSort.direction : null}
                        onSort={() => {
                          setFuSort((s) => toggleSort(s, "reason"));
                        }}
                      />
                      <th scope="col" className="px-4 py-3 font-semibold text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border)]">
                    {sortedFollowups.map((f) => (
                      <tr key={f.id} className="hover:bg-[var(--surface-subtle)]/40">
                        <td className="px-4 py-3">
                          <Link href={`/outreach/campaigns/${f.campaign_id}`} className="text-[var(--signal)] hover:underline font-medium">
                            {f.campaign_name || `Campaign #${f.campaign_id}`}
                          </Link>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-medium text-[var(--ink)]">{f.recipient_name || f.recipient_email}</div>
                          <div className="text-xs font-mono text-[var(--ink-muted)]">{f.recipient_email}</div>
                        </td>
                        <td className="px-4 py-3 font-mono text-xs tabular-nums">
                          <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] text-[var(--ink-secondary)]">
                            Step {f.sequence_step} · Day {f.delay_days ?? (f.sequence_step === 1 ? 7 : f.sequence_step === 2 ? 14 : 21)}
                          </span>
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-[var(--ink-muted)] tabular-nums">
                          {formatIST(f.due_at)}
                        </td>
                        <td className="px-4 py-3"><StatusPill status={f.status} /></td>
                        <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">{f.stop_reason || "—"}</td>
                        <td className="px-4 py-3 text-right">
                          {["planned", "due", "needs_approval", "queued"].includes(f.status) && (
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              onClick={async () => {
                                await outreachApi.cancelFollowup(f.id);
                                await load({ refresh: true });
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
              <Pagination
                page={safeFuPage}
                totalPages={fuTotalPages}
                pageSize={fuPageSize}
                onPageSizeChange={(next) => {
                  setFuPageSize(next);
                  setFuPage(0);
                }}
                onPageChange={setFuPage}
                summary={`Showing ${rangeStart}–${rangeEnd} of ${followupTotal} follow-ups`}
                className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
              />
            </>
          );
        })()}
      </Card>
    </AppShell>
  );
}
