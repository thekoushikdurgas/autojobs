"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Download, Mail, RefreshCw, Search, X } from "lucide-react";
import { Pagination, SortableTh } from "@/components/ui/DataTable";
import { OutreachTabs } from "@/components/outreach/OutreachPrimitives";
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
} from "@/components/ui/primitives";
import { ApiError } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { mailApi } from "@/lib/outreach-api";
import { sortRows, toggleSort, type SortState } from "@/lib/table";
import type {
  EmailAccount,
  EmailFolderSummary,
  EmailJobAssociation,
  EmailThreadDetail,
  EmailThreadSummary,
} from "@/lib/outreach-types";

function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const ms = new Date(iso).getTime();
  if (Number.isNaN(ms)) return "";
  const diffMin = Math.floor((Date.now() - ms) / 60000);
  if (diffMin < 1) return "just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  return `${diffDay}d ago`;
}

export default function InboxIntelligencePage() {
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [folders, setFolders] = useState<EmailFolderSummary[]>([]);
  const [threads, setThreads] = useState<EmailThreadSummary[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<number | null>(null);
  const [threadDetail, setThreadDetail] = useState<EmailThreadDetail | null>(null);
  const [pendingLinks, setPendingLinks] = useState<EmailJobAssociation[]>([]);

  const [viewTab, setViewTab] = useState<"threads" | "links">("threads");
  const [accountFilter, setAccountFilter] = useState<string>("");
  const [folderFilter, setFolderFilter] = useState<string>("");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [threadSort, setThreadSort] = useState<"recent" | "messages" | "subject">("recent");
  const [threadsPage, setThreadsPage] = useState(0);
  const [threadsPageSize, setThreadsPageSize] = useState(50);
  const [hasMoreThreads, setHasMoreThreads] = useState(false);
  const [linksSort, setLinksSort] = useState<SortState<"subject" | "sender" | "company" | "reason"> | null>(null);
  const [linksPage, setLinksPage] = useState(0);
  const [linksPageSize, setLinksPageSize] = useState(25);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);
  const syncTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (syncTimerRef.current) clearTimeout(syncTimerRef.current);
    };
  }, []);

  const load = useCallback(async () => {
    const acctId = accountFilter ? Number(accountFilter) : undefined;
    setLoading(true);
    const [acctsRes, fldsRes, thsRes, assocsRes] = await Promise.allSettled([
      mailApi.listAccounts(),
      mailApi.listFolders({ account_id: acctId }),
      mailApi.listThreads({
        account_id: acctId,
        folder_name: folderFilter || undefined,
        category: category || undefined,
        q: search || undefined,
        limit: threadsPageSize,
        offset: threadsPage * threadsPageSize,
      }),
      mailApi.listAssociations({
        review_status: "pending_review",
        account_id: acctId,
        limit: 200,
      }),
    ]);
    const errors: string[] = [];

    if (acctsRes.status === "fulfilled") setAccounts(acctsRes.value);
    else errors.push(acctsRes.reason instanceof ApiError ? acctsRes.reason.message : "accounts");

    if (fldsRes.status === "fulfilled") {
      setFolders(Array.isArray(fldsRes.value) ? fldsRes.value : []);
    }

    if (thsRes.status === "fulfilled") {
      const ths = Array.isArray(thsRes.value) ? thsRes.value : [];
      setThreads(ths);
      setHasMoreThreads(ths.length === threadsPageSize);
      if (ths.length > 0 && (selectedThreadId === null || !ths.some((t) => t.id === selectedThreadId))) {
        setSelectedThreadId(ths[0].id);
      } else if (ths.length === 0) {
        setSelectedThreadId(null);
      }
    } else {
      errors.push(thsRes.reason instanceof ApiError ? thsRes.reason.message : "threads");
    }

    if (assocsRes.status === "fulfilled") setPendingLinks(Array.isArray(assocsRes.value) ? assocsRes.value : []);
    else errors.push(assocsRes.reason instanceof ApiError ? assocsRes.reason.message : "associations");

    if (errors.length > 0) {
      setBanner({
        tone: "danger",
        text: errors[0],
      });
    }
    setLoading(false);
  }, [accountFilter, folderFilter, category, search, selectedThreadId, threadsPage, threadsPageSize]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (selectedThreadId === null) {
      setThreadDetail(null);
      return;
    }
    mailApi.getThread(selectedThreadId).then(setThreadDetail).catch(() => setThreadDetail(null));
  }, [selectedThreadId]);

  async function handleSyncAll() {
    setSyncing(true);
    setBanner(null);
    try {
      const res = await mailApi.syncAllAccounts();
      setBanner({
        tone: "ok",
        text: `Queued background sync across all folders for ${res.active_accounts} active Gmail account(s). Refreshing…`,
      });
      await load();
      if (syncTimerRef.current) clearTimeout(syncTimerRef.current);
      syncTimerRef.current = setTimeout(() => {
        void load();
      }, 5000);
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Sync failed." });
    } finally {
      setSyncing(false);
    }
  }

  async function handleDismissGeneric() {
    setSyncing(true);
    try {
      const res = await mailApi.bulkReviewAssociations({
        action: "reject",
        dismiss_generic: true,
      });
      setBanner({
        tone: "ok",
        text: `Dismissed ${res.updated} generic / unlinked pending associations.`,
      });
      await load();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Failed to dismiss links." });
    } finally {
      setSyncing(false);
    }
  }

  return (
    <AppShell
      title="Inbox & Email Intelligence"
      subtitle="All-folder Gmail threads across connected accounts, corporate domain linking, and job-signal verification"
      actions={
        <>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()}>
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            Refresh
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={syncing || accounts.length === 0}
            onClick={() => void handleSyncAll()}
          >
            <Mail className="w-3.5 h-3.5" aria-hidden="true" />
            {syncing ? "Syncing…" : "Sync Gmail Now"}
          </Button>
        </>
      }
    >
      {banner && <StatusBanner tone={banner.tone} className="mb-5">{banner.text}</StatusBanner>}

      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <OutreachTabs
          ariaLabel="Inbox views"
          activeKey={viewTab}
          onChange={setViewTab}
          items={[
            { key: "threads", label: `Inbox Threads (${threads.length})` },
            { key: "links", label: `Ambiguous Job Links (${pendingLinks.length})` },
          ]}
        />

        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Filter by Gmail account"
            value={accountFilter}
            onChange={(e) => setAccountFilter(e.target.value)}
            className="w-56 h-9 text-xs"
          >
            <option value="">All Gmail accounts ({accounts.length})</option>
            {accounts.map((a) => (
              <option key={a.id} value={String(a.id)}>
                {a.email_address}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Filter by IMAP folder"
            value={folderFilter}
            onChange={(e) => setFolderFilter(e.target.value)}
            className="w-52 h-9 text-xs"
          >
            <option value="">All IMAP folders ({folders.length})</option>
            {folders.map((f) => (
              <option key={f.folder_name} value={f.folder_name}>
                {f.folder_name} ({f.message_count})
              </option>
            ))}
          </Select>
        </div>
      </div>

      {viewTab === "links" && (
        <Card className="mb-6 overflow-hidden">
          <CardHeader
            title={`Ambiguous Email → Job Associations (${pendingLinks.length})`}
            description="Job-signal messages whose company or job opening needs confirmation before permanent linking."
            action={
              pendingLinks.length > 0 && (
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={syncing}
                    onClick={() => void handleDismissGeneric()}
                  >
                    Dismiss generic noise
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={syncing}
                    onClick={async () => {
                      await mailApi.bulkReviewAssociations({
                        action: "reject",
                        association_ids: pendingLinks.map((p) => p.id),
                      });
                      await load();
                    }}
                  >
                    Dismiss all shown
                  </Button>
                </div>
              )
            }
          />
          {pendingLinks.length === 0 ? (
            <EmptyState
              title="No ambiguous email links to review"
              description="Only job-relevant messages with uncertain company or job matches enter this review queue."
            />
          ) : (() => {
            const sortedLinks = sortRows(pendingLinks, linksSort, {
              subject: (a) => a.email_subject || "(no subject)",
              sender: (a) => a.from_email,
              company: (a) => a.company_name || a.job_title_snapshot || "",
              reason: (a) => a.match_reason,
            });
            const linksTotalPages = Math.max(1, Math.ceil(sortedLinks.length / linksPageSize));
            const safeLinksPage = Math.min(linksPage, linksTotalPages - 1);
            const pagedLinks = sortedLinks.slice(
              safeLinksPage * linksPageSize,
              (safeLinksPage + 1) * linksPageSize
            );
            return (
            <>
            <div tabIndex={0} role="region" aria-label="Ambiguous email job associations" className="responsive-table-wrap">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                    <SortableTh
                      label="Subject"
                      direction={linksSort?.key === "subject" ? linksSort.direction : null}
                      onSort={() => {
                        setLinksSort((s) => toggleSort(s, "subject"));
                        setLinksPage(0);
                      }}
                    />
                    <SortableTh
                      label="Sender"
                      direction={linksSort?.key === "sender" ? linksSort.direction : null}
                      onSort={() => {
                        setLinksSort((s) => toggleSort(s, "sender"));
                        setLinksPage(0);
                      }}
                    />
                    <SortableTh
                      label="Company / Job"
                      direction={linksSort?.key === "company" ? linksSort.direction : null}
                      onSort={() => {
                        setLinksSort((s) => toggleSort(s, "company"));
                        setLinksPage(0);
                      }}
                    />
                    <SortableTh
                      label="Match Reason"
                      direction={linksSort?.key === "reason" ? linksSort.direction : null}
                      onSort={() => {
                        setLinksSort((s) => toggleSort(s, "reason"));
                        setLinksPage(0);
                      }}
                    />
                    <th scope="col" className="px-4 py-3 font-medium text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border)] text-xs">
                  {pagedLinks.map((assoc) => (
                    <tr key={assoc.id} className="hover:bg-[var(--surface-subtle)]/35">
                      <td className="px-4 py-3 min-w-0">
                        <div className="font-medium text-[var(--ink)]">{assoc.email_subject || "(no subject)"}</div>
                        {assoc.account_email && (
                          <span className="mt-1 inline-block px-1.5 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-[10px] text-[var(--ink-muted)]">
                            {assoc.account_email}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono text-[var(--ink-secondary)]">
                        {assoc.from_email}
                      </td>
                      <td className="px-4 py-3">
                        <div className="text-[var(--ink-muted)]">{assoc.company_name || "Unmatched domain"}</div>
                        <div className="font-semibold text-[var(--ink-secondary)] flex flex-wrap items-center gap-1.5">
                          <span>
                            {assoc.job_title_snapshot ||
                              (assoc.job_posting_id ? `Job #${assoc.job_posting_id}` : "Needs company/job mapping")}
                          </span>
                          {assoc.match_score != null && (
                            <span className="px-1.5 py-0.5 rounded bg-[var(--signal-soft)] text-[var(--signal)] border border-[var(--signal-border)] font-mono text-[10px] tabular-nums">
                              {assoc.match_score.toFixed(0)}% match
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-[var(--ink-muted)]">{assoc.match_reason}</td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-2">
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
                            onClick={async () => {
                              await mailApi.reviewAssociation(assoc.id, "verify", assoc.job_posting_id);
                              await load();
                            }}
                          >
                            <Check className="w-3.5 h-3.5" aria-hidden="true" />
                            Confirm link
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            onClick={async () => {
                              await mailApi.reviewAssociation(assoc.id, "reject");
                              await load();
                            }}
                          >
                            <X className="w-3.5 h-3.5" aria-hidden="true" />
                            Dismiss
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={safeLinksPage}
              totalPages={linksTotalPages}
              pageSize={linksPageSize}
              onPageSizeChange={(next) => {
                setLinksPageSize(next);
                setLinksPage(0);
              }}
              onPageChange={setLinksPage}
              summary={`Showing ${safeLinksPage * linksPageSize + 1}–${Math.min(
                (safeLinksPage + 1) * linksPageSize,
                sortedLinks.length
              )} of ${sortedLinks.length} links`}
              className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
            />
            </>
            );
          })()}
        </Card>
      )}

      {viewTab === "threads" && (
        <div className="grid grid-cols-1 lg:grid-cols-[370px_minmax(0,1fr)] gap-5 items-start">
          {/* Left: Master Thread List */}
          <Card className="overflow-hidden">
            <CardHeader title={`Threads (${threads.length})`} />
            <div className="p-3 border-b border-[var(--border)] bg-[var(--surface-subtle)]/35 space-y-2">
              <div role="search" className="relative">
                <Search className="w-3.5 h-3.5 text-[var(--ink-muted)] absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
                <Input
                  type="search"
                  aria-label="Search threads"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setThreadsPage(0);
                  }}
                  placeholder="Search subject, sender, or snippet…"
                  className="h-9 pl-8 text-xs"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Select
                  aria-label="Filter by email category"
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setThreadsPage(0);
                  }}
                  className="h-9 text-xs"
                >
                <option value="">All categories</option>
                <option value="offer">Offers</option>
                <option value="interview_invitation">Interview invites</option>
                <option value="assessment">Assessments</option>
                <option value="referral_offered">Referral offered</option>
                <option value="recruiter_outreach">Recruiter outreach</option>
                <option value="application_confirmation">Application confirmations</option>
                <option value="rejection">Rejections</option>
                <option value="bounce">Bounces</option>
                <option value="auto_reply">Auto-replies</option>
                <option value="generic">General</option>
              </Select>
                <Select
                  aria-label="Sort threads"
                  value={threadSort}
                  onChange={(e) => setThreadSort(e.target.value as "recent" | "messages" | "subject")}
                  className="h-9 text-xs"
                >
                  <option value="recent">Sort: Most recent</option>
                  <option value="messages">Sort: Most messages</option>
                  <option value="subject">Sort: Subject A–Z</option>
                </Select>
              </div>
            </div>
            <div className="divide-y divide-[var(--border)] max-h-[640px] overflow-y-auto">
              {loading && threads.length === 0 ? (
                <div className="p-4 space-y-3">
                  {Array.from({ length: 4 }).map((_, i) => (
                    <div key={i} className="space-y-1.5">
                      <div className="h-3.5 w-3/4 rounded bg-[var(--surface-subtle)] animate-pulse" />
                      <div className="h-3 w-1/2 rounded bg-[var(--surface-subtle)] animate-pulse" />
                    </div>
                  ))}
                </div>
              ) : threads.length === 0 ? (
                <EmptyState title="No synced threads" description="Connect Gmail in Settings and click Sync Gmail Now." />
              ) : (
                sortRows(
                  threads,
                  threadSort === "messages"
                    ? { key: "messages", direction: "desc" }
                    : threadSort === "subject"
                      ? { key: "subject", direction: "asc" }
                      : null,
                  {
                    messages: (t) => t.message_count,
                    subject: (t) => t.subject,
                  }
                ).map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setSelectedThreadId(t.id)}
                    className={`relative w-full text-left p-3.5 transition-colors duration-150 ${
                      selectedThreadId === t.id
                        ? "bg-[var(--signal-soft)]/70"
                        : "hover:bg-[var(--surface-subtle)]/60"
                    }`}
                  >
                    {selectedThreadId === t.id && (
                      <span
                        className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-[var(--signal)]"
                        aria-hidden="true"
                      />
                    )}
                    <div className="flex items-center justify-between gap-2 text-xs min-w-0">
                      <span className="font-semibold text-[var(--ink)] truncate min-w-0">
                        {t.latest_sender_name || t.latest_from_email || t.subject}
                      </span>
                      <span className="font-mono text-[11px] text-[var(--ink-muted)] shrink-0 tabular-nums">
                        {formatRelativeTime(t.last_message_at) || `${t.message_count}`}
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2 text-xs text-[var(--ink-secondary)] mt-0.5">
                      <span className="truncate font-medium">{t.subject}</span>
                      <span className="font-mono text-[10px] text-[var(--ink-muted)] shrink-0 tabular-nums">
                        {t.message_count} msg
                      </span>
                    </div>
                    <div className="text-xs text-[var(--ink-muted)] truncate mt-0.5">{t.snippet || "—"}</div>
                    <div className="flex flex-wrap items-center gap-1.5 mt-2 text-[11px]">
                      {t.account_email && (
                        <span className="px-1.5 py-0.5 rounded bg-[var(--surface)] border border-[var(--border)] font-mono text-[10px] text-[var(--ink-muted)] truncate max-w-[170px]">
                          {t.account_email}
                        </span>
                      )}
                      {(t.folders || []).slice(0, 2).map((fname) => (
                        <span key={fname} className="px-1.5 py-0.5 rounded bg-[var(--surface-subtle)] font-mono text-[10px] text-[var(--ink-secondary)]">
                          {fname}
                        </span>
                      ))}
                      {t.linked_companies.map((cn) => (
                        <span key={cn} className="px-1.5 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink)]">
                          {cn}
                        </span>
                      ))}
                      {t.email_category && t.email_category !== "generic" && (
                        <StatusPill status={t.email_category === "bounce" ? "failed" : "active"} label={t.email_category.replaceAll("_", " ")} />
                      )}
                    </div>
                  </button>
                ))
              )}
            </div>
            {threads.length > 0 && (
              <Pagination
                page={threadsPage}
                totalPages={hasMoreThreads ? threadsPage + 2 : threadsPage + 1}
                pageSize={threadsPageSize}
                pageSizeOptions={[25, 50, 100]}
                onPageSizeChange={(next) => {
                  setThreadsPageSize(next);
                  setThreadsPage(0);
                }}
                onPageChange={setThreadsPage}
                summary={`Showing ${threadsPage * threadsPageSize + 1}–${
                  threadsPage * threadsPageSize + threads.length
                }`}
                className="p-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
              />
            )}
          </Card>

          {/* Right: Calm Thread Reader Workspace */}
          <Card className="min-h-[540px]">
            <CardHeader
              title={threadDetail ? threadDetail.subject_normalized || "Conversation" : "Select a thread"}
              description={
                threadDetail
                  ? `${threadDetail.message_count} message(s)${threadDetail.account_email ? ` • ${threadDetail.account_email}` : ""} • updated ${formatIST(threadDetail.last_message_at)}`
                  : "Choose a conversation on the left to read full messages, folders, and attachments."
              }
              action={
                threadDetail
                  ? (() => {
                      const uniqueAssocs = Array.from(
                        new Map(
                          threadDetail.messages
                            .flatMap((m) => m.associations)
                            .map((a) => [`${a.company_name || ""}:${a.job_posting_id || a.id}`, a])
                        ).values()
                      );
                      if (uniqueAssocs.length === 0) return null;
                      return (
                        <div className="flex flex-wrap items-center gap-1.5">
                          {uniqueAssocs.map((a) => (
                            <Link
                              key={a.id}
                              href={a.job_posting_id ? `/jobs/${a.job_posting_id}` : "/jobs"}
                              className="px-2.5 py-1 rounded-full bg-[var(--signal-soft)] text-[var(--signal)] border border-[var(--signal-border)] text-[11px] font-medium hover:underline tabular-nums"
                            >
                              Linked: {a.company_name || "Company"}
                              {a.job_title_snapshot ? ` — ${a.job_title_snapshot}` : ""}
                              {a.match_score != null ? ` (${a.match_score.toFixed(0)}%)` : ""}
                            </Link>
                          ))}
                        </div>
                      );
                    })()
                  : undefined
              }
            />
            {!threadDetail ? (
              <EmptyState title="No thread selected" />
            ) : (
              <div className="p-5 space-y-4 bg-[var(--surface-subtle)]/25">
                {threadDetail.messages.map((m) => {
                  const senderLabel = (m.from_name || m.from_email || "?").trim();
                  const initials = senderLabel
                    .split(/[\s._@-]+/)
                    .filter(Boolean)
                    .slice(0, 2)
                    .map((p) => p[0]?.toUpperCase() ?? "")
                    .join("") || "?";
                  const isInbound = m.direction === "inbound";

                  return (
                    <article
                      key={m.id}
                      className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-5 shadow-[var(--shadow-xs)] space-y-3"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3 text-xs">
                        <div className="flex items-start gap-3 min-w-0">
                          <div
                            aria-hidden="true"
                            className={`w-9 h-9 rounded-full flex items-center justify-center text-xs font-semibold shrink-0 border ${
                              isInbound
                                ? "bg-[var(--signal-soft)] text-[var(--signal)] border-[var(--signal-border)]"
                                : "bg-[var(--surface-subtle)] text-[var(--ink-secondary)] border-[var(--border)]"
                            }`}
                          >
                            {initials}
                          </div>
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                              <span className="font-semibold text-[var(--ink)]">{m.from_name || m.from_email}</span>
                              <span className="font-mono text-[var(--ink-muted)] truncate">&lt;{m.from_email}&gt;</span>
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] text-[11px] capitalize">
                                {m.direction}
                              </span>
                              <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] font-mono text-[10px] text-[var(--ink-muted)]">
                                {m.folder_name}
                              </span>
                              {m.account_email && (
                                <span className="px-2 py-0.5 rounded bg-[var(--signal-soft)] text-[var(--signal)] font-mono text-[10px]">
                                  {m.account_email}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>
                        <span className="font-mono text-[var(--ink-muted)] tabular-nums shrink-0">
                          {m.sent_at ? formatIST(m.sent_at) : "—"}
                        </span>
                      </div>
                      <h3 className="text-sm font-semibold text-[var(--ink)]">{m.subject}</h3>
                      <pre className="whitespace-pre-wrap font-sans text-[13px] text-[var(--ink-secondary)] leading-relaxed max-w-[70ch]">
                        {m.body_text}
                      </pre>

                      {m.attachments.length > 0 && (
                        <div className="flex flex-wrap gap-2 pt-2.5 border-t border-[var(--border)]">
                          {m.attachments.map((att) => (
                            <a
                              key={att.id}
                              href={`/api/v1/email/attachments/${att.id}/download`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]/50 text-xs font-mono hover:border-[var(--signal)] transition-colors"
                            >
                              <Download className="w-3.5 h-3.5 text-[var(--signal)]" aria-hidden="true" />
                              {att.filename} ({Math.max(1, Math.round(att.size_bytes / 1024))} KB)
                            </a>
                          ))}
                        </div>
                      )}

                      {m.associations.length > 0 && (
                        <div className="flex flex-wrap gap-2 pt-2.5 border-t border-[var(--border)] text-[11px]">
                          {m.associations.map((a) => (
                            <Link
                              key={a.id}
                              href={a.job_posting_id ? `/jobs/${a.job_posting_id}` : "/jobs"}
                              className="px-2.5 py-1 rounded-full bg-[var(--signal-soft)] text-[var(--signal)] border border-[var(--signal-border)] hover:underline"
                            >
                              Linked: {a.company_name || "Company"} {a.job_title_snapshot ? `— ${a.job_title_snapshot}` : ""}
                              {a.match_score != null ? ` (${a.match_score.toFixed(0)}%)` : ""}
                            </Link>
                          ))}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </Card>
        </div>
      )}
    </AppShell>
  );
}
