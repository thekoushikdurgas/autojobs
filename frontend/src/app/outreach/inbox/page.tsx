"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Check, Download, Mail, RefreshCw, X } from "lucide-react";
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
import type {
  EmailAccount,
  EmailJobAssociation,
  EmailThreadDetail,
  EmailThreadSummary,
} from "@/lib/outreach-types";

export default function InboxIntelligencePage() {
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [threads, setThreads] = useState<EmailThreadSummary[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState<number | null>(null);
  const [threadDetail, setThreadDetail] = useState<EmailThreadDetail | null>(null);
  const [pendingLinks, setPendingLinks] = useState<EmailJobAssociation[]>([]);

  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [syncing, setSyncing] = useState(false);
  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const [accts, ths, assocs] = await Promise.all([
        mailApi.listAccounts(),
        mailApi.listThreads({
          category: category || undefined,
          q: search || undefined,
          limit: 60,
        }),
        mailApi.listAssociations({ review_status: "pending_review" }),
      ]);
      setAccounts(accts);
      setThreads(ths);
      setPendingLinks(assocs);
      if (ths.length > 0 && selectedThreadId === null) {
        setSelectedThreadId(ths[0].id);
      }
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Failed to load inbox intelligence.",
      });
    }
  }, [category, search, selectedThreadId]);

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
      let total = 0;
      for (const acct of accounts.filter((a) => a.status === "active")) {
        const res = await mailApi.syncAccount(acct.id);
        total += Number(res.synced ?? 0);
      }
      setBanner({ tone: "ok", text: `Synced connected Gmail accounts (${total} new emails parsed).` });
      await load();
    } catch (err) {
      setBanner({ tone: "danger", text: err instanceof ApiError ? err.message : "Sync failed." });
    } finally {
      setSyncing(false);
    }
  }

  return (
    <AppShell
      title="Inbox & Email Intelligence"
      subtitle="Synced Gmail threads, corporate domain linking, ambiguous job verification, and on-demand attachments"
      actions={
        <>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()}>
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={syncing || accounts.length === 0}
            onClick={() => void handleSyncAll()}
          >
            <Mail className="w-3.5 h-3.5" />
            {syncing ? "Syncing…" : "Sync Gmail Now"}
          </Button>
        </>
      }
    >
      {banner && <StatusBanner tone={banner.tone} className="mb-5">{banner.text}</StatusBanner>}

      {pendingLinks.length > 0 && (
        <Card className="mb-6">
          <CardHeader
            title={`Ambiguous Email → Job Associations (${pendingLinks.length})`}
            description="Multiple open company jobs matched or need confirmation before linking permanently."
          />
          <div className="divide-y divide-[var(--border)]">
            {pendingLinks.map((assoc) => (
              <div key={assoc.id} className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs">
                <div>
                  <div className="font-medium text-[var(--ink)]">{assoc.email_subject || "(no subject)"}</div>
                  <div className="text-[var(--ink-muted)] mt-0.5">
                    From <span className="font-mono">{assoc.from_email}</span> • {assoc.company_name || "Unknown Co."} →{" "}
                    <strong>{assoc.job_title_snapshot || `Job #${assoc.job_posting_id}`}</strong> ({assoc.match_reason})
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    onClick={async () => {
                      await mailApi.reviewAssociation(assoc.id, "verify", assoc.job_posting_id);
                      await load();
                    }}
                  >
                    <Check className="w-3.5 h-3.5" />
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
                    <X className="w-3.5 h-3.5" />
                    Dismiss
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Thread List */}
        <Card className="overflow-hidden">
          <CardHeader title={`Threads (${threads.length})`} />
          <div className="p-3 border-b border-[var(--border)] space-y-2">
            <div role="search">
              <Input
                type="search"
                aria-label="Search threads by subject"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search subject..."
              />
            </div>
            <Select
              aria-label="Filter by email category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="">All categories</option>
              <option value="referral_reply">Referral replies</option>
              <option value="recruiter_outreach">Recruiter outreach</option>
              <option value="interview_invite">Interview invites</option>
              <option value="application_ack">Application acks</option>
              <option value="bounce">Bounces</option>
            </Select>
          </div>
          <div className="divide-y divide-[var(--border)] max-h-[600px] overflow-y-auto">
            {threads.length === 0 ? (
              <EmptyState title="No synced threads" description="Connect Gmail in Settings and click Sync Gmail Now." />
            ) : (
              threads.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSelectedThreadId(t.id)}
                  className={`w-full text-left p-3.5 transition-colors ${
                    selectedThreadId === t.id
                      ? "bg-[var(--signal-soft)]"
                      : "hover:bg-[var(--surface-subtle)]/60"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-[var(--ink)] truncate">{t.subject}</span>
                    <span className="font-mono text-[11px] text-[var(--ink-muted)] shrink-0">
                      {t.message_count}
                    </span>
                  </div>
                  <div className="text-xs text-[var(--ink-secondary)] truncate mt-0.5">{t.snippet || "—"}</div>
                  <div className="flex flex-wrap items-center gap-1.5 mt-1.5 text-[11px]">
                    {t.linked_companies.map((cn) => (
                      <span key={cn} className="px-1.5 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[var(--ink)]">
                        {cn}
                      </span>
                    ))}
                    {t.email_category && <StatusPill status="active" label={t.email_category.replace("_", " ")} />}
                  </div>
                </button>
              ))
            )}
          </div>
        </Card>

        {/* Right: Thread Reader */}
        <Card className="lg:col-span-2">
          <CardHeader
            title={threadDetail ? threadDetail.subject_normalized || "Conversation" : "Select a thread"}
            description={threadDetail ? `${threadDetail.message_count} message(s) • updated ${formatIST(threadDetail.last_message_at)}` : undefined}
          />
          {!threadDetail ? (
            <EmptyState title="Choose an email thread on the left" />
          ) : (
            <div className="p-5 space-y-4">
              {threadDetail.messages.map((m) => (
                <div key={m.id} className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--canvas)] p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <span className="font-semibold text-[var(--ink)]">{m.from_name || m.from_email}</span>{" "}
                      <span className="font-mono text-[var(--ink-muted)]">&lt;{m.from_email}&gt;</span>
                      <span className="ml-2 px-2 py-0.5 rounded bg-[var(--surface-subtle)] text-[11px]">{m.direction}</span>
                    </div>
                    <span className="font-mono text-[var(--ink-muted)]">
                      {m.sent_at ? formatIST(m.sent_at) : "—"}
                    </span>
                  </div>
                  <div className="text-sm font-medium text-[var(--ink)]">{m.subject}</div>
                  <pre className="whitespace-pre-wrap font-sans text-xs text-[var(--ink-secondary)] leading-relaxed">
                    {m.body_text}
                  </pre>

                  {m.attachments.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-2 border-t border-[var(--border)]">
                      {m.attachments.map((att) => (
                        <a
                          key={att.id}
                          href={`/api/v1/email/attachments/${att.id}/download`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-[var(--border)] bg-[var(--surface)] text-xs hover:border-[var(--signal)]"
                        >
                          <Download className="w-3.5 h-3.5 text-[var(--signal)]" />
                          {att.filename} ({Math.max(1, Math.round(att.size_bytes / 1024))} KB)
                        </a>
                      ))}
                    </div>
                  )}

                  {m.associations.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-2 border-t border-[var(--border)] text-[11px]">
                      {m.associations.map((a) => (
                        <Link
                          key={a.id}
                          href={a.job_posting_id ? `/jobs/${a.job_posting_id}` : "/jobs"}
                          className="px-2 py-0.5 rounded-full bg-[var(--signal-soft)] text-[var(--signal)] hover:underline"
                        >
                          Linked: {a.company_name || "Company"} {a.job_title_snapshot ? `— ${a.job_title_snapshot}` : ""}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </AppShell>
  );
}
