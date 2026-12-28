"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useId, useState } from "react";
import {
  ArrowLeft,
  Check,
  CheckCheck,
  Eye,
  Pause,
  Play,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  OutreachTabs,
  QuotaMeter,
} from "@/components/outreach/OutreachPrimitives";
import { Pagination, SortableTh } from "@/components/ui/DataTable";
import { AppShell } from "@/components/shell/AppShell";
import { ConfirmDialog, Drawer } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  EmptyState,
  Input,
  Select,
  StatusBanner,
  StatusPill,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { outreachApi } from "@/lib/outreach-api";
import { sortRows, toggleSort, type SortState } from "@/lib/table";
import type {
  CampaignReply,
  OutreachAuditLog,
  OutreachCampaign,
  OutreachCampaignRun,
  OutreachMessage,
  OutreachOutcome,
  OutreachRecipient,
  ReferralCampaignJobMatch,
} from "@/lib/outreach-types";

const QUEUE_STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  needs_approval: "Needs approval",
  blocked: "Blocked",
  approved: "Approved",
  queued: "Queued",
  retry_pending: "Retry pending",
  sending: "Sending",
  sent: "Sent",
  failed: "Failed",
  cancelled: "Cancelled",
};

const REPLY_INTENT_LABELS: Record<string, string> = {
  bounce: "Bounce",
  auto_reply: "Auto-reply / OOO",
  positive: "Positive",
  referral_offered: "Referral offered",
  info_requested: "Info requested",
  redirect: "Redirect",
  no_opportunity: "No opportunity",
  rejection: "Rejection",
  objection: "Objection",
  unsubscribe: "Unsubscribe",
  ooo: "Out of office",
  unclear: "Unclear",
};

function replyIntentKey(r: CampaignReply): string {
  if (r.is_bounce) return "bounce";
  if (r.is_auto_reply) return "auto_reply";
  return (r.classification_status || "unclear").toLowerCase();
}

export default function CampaignDetailPage() {
  const params = useParams<{ id: string }>();
  const campaignId = Number(params?.id);

  const [campaign, setCampaign] = useState<OutreachCampaign | null>(null);
  const [matches, setMatches] = useState<ReferralCampaignJobMatch[]>([]);
  const [recipients, setRecipients] = useState<OutreachRecipient[]>([]);
  const [messages, setMessages] = useState<OutreachMessage[]>([]);
  const [replies, setReplies] = useState<CampaignReply[]>([]);
  const [runs, setRuns] = useState<OutreachCampaignRun[]>([]);
  const [audit, setAudit] = useState<OutreachAuditLog[]>([]);
  const [outcomes, setOutcomes] = useState<OutreachOutcome[]>([]);

  const [tab, setTab] = useState<"queue" | "replies" | "jobs" | "recipients" | "audit">("queue");
  const [queueStatusFilter, setQueueStatusFilter] = useState<string>("");
  const [replyIntentFilter, setReplyIntentFilter] = useState<string>("");
  const [editingMsgId, setEditingMsgId] = useState<number | null>(null);
  const [editSubject, setEditSubject] = useState("");
  const [editBody, setEditBody] = useState("");
  const [previewMsg, setPreviewMsg] = useState<OutreachMessage | null>(null);
  const [previewReply, setPreviewReply] = useState<CampaignReply | null>(null);

  const [outcomeRecipientId, setOutcomeRecipientId] = useState<string>("");
  const [outcomeType, setOutcomeType] = useState("referral_submitted");
  const [outcomeNotes, setOutcomeNotes] = useState("");

  const [banner, setBanner] = useState<{ tone: "ok" | "danger" | "info"; text: string } | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [confirmSendAll, setConfirmSendAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [jobsSort, setJobsSort] = useState<SortState<"company" | "role" | "score" | "status" | "reason"> | null>(null);
  const [jobsPage, setJobsPage] = useState(0);
  const [jobsPageSize, setJobsPageSize] = useState(25);
  const [recSort, setRecSort] = useState<SortState<"employee" | "job" | "status" | "contacted" | "reply"> | null>(null);
  const [recPage, setRecPage] = useState(0);
  const [recPageSize, setRecPageSize] = useState(25);
  const tableTitleId = useId();

  const load = useCallback(async () => {
    if (!Number.isFinite(campaignId)) return;
    const [cRes, mRes, recsRes, msgsRes, pendingMsgsRes, repliesRes, rnsRes, audRes, outsRes] =
      await Promise.allSettled([
        outreachApi.getCampaign(campaignId),
        outreachApi.listCampaignMatches(campaignId),
        outreachApi.listCampaignRecipients(campaignId),
        outreachApi.listMessages({ campaign_id: campaignId }),
        apiFetch<OutreachMessage[]>(
          `/api/v1/outreach/messages?campaign_id=${campaignId}&status=needs_approval&limit=200`
        ),
        outreachApi.listCampaignReplies(campaignId),
        outreachApi.listRuns(campaignId),
        outreachApi.listAudit(campaignId),
        outreachApi.listOutcomes(campaignId),
      ]);

    const failedSections: string[] = [];
    if (cRes.status === "fulfilled") setCampaign(cRes.value);
    else failedSections.push("campaign");

    if (mRes.status === "fulfilled") setMatches(mRes.value);
    else failedSections.push("job matches");

    if (recsRes.status === "fulfilled") setRecipients(recsRes.value);
    else failedSections.push("recipients");

    if (msgsRes.status === "fulfilled" || pendingMsgsRes.status === "fulfilled") {
      const byId = new Map<number, OutreachMessage>();
      if (msgsRes.status === "fulfilled") {
        for (const msg of msgsRes.value) byId.set(msg.id, msg);
      }
      if (pendingMsgsRes.status === "fulfilled") {
        for (const msg of pendingMsgsRes.value) {
          if (!byId.has(msg.id)) byId.set(msg.id, msg);
        }
      }
      setMessages(Array.from(byId.values()));
    }
    if (msgsRes.status === "rejected") failedSections.push("messages");
    if (pendingMsgsRes.status === "rejected") failedSections.push("pending approvals");

    if (repliesRes.status === "fulfilled") {
      setReplies(Array.isArray(repliesRes.value) ? repliesRes.value : []);
    } else failedSections.push("replies");

    if (rnsRes.status === "fulfilled") setRuns(rnsRes.value);
    else failedSections.push("runs");

    if (audRes.status === "fulfilled") setAudit(audRes.value);
    else failedSections.push("audit");

    if (outsRes.status === "fulfilled") setOutcomes(outsRes.value);
    else failedSections.push("outcomes");

    if (failedSections.length > 0) {
      const firstErr = [
        cRes,
        mRes,
        recsRes,
        msgsRes,
        pendingMsgsRes,
        repliesRes,
        rnsRes,
        audRes,
        outsRes,
      ].find(
        (r): r is PromiseRejectedResult => r.status === "rejected"
      );
      const detail =
        firstErr?.reason instanceof ApiError ? firstErr.reason.message : "Failed to load data.";
      setBanner({
        tone: cRes.status === "rejected" ? "danger" : "info",
        text:
          cRes.status === "rejected"
            ? detail
            : `Loaded campaign details, but ${failedSections.join(", ")} could not be refreshed (${detail}).`,
      });
    }
  }, [campaignId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function runAction(fn: () => Promise<unknown>, okMsg: string) {
    setBusy(true);
    setBanner(null);
    try {
      await fn();
      setBanner({ tone: "ok", text: okMsg });
      await load();
    } catch (err) {
      setBanner({
        tone: "danger",
        text: err instanceof ApiError ? err.message : "Action failed.",
      });
    } finally {
      setBusy(false);
    }
  }

  const queueStatusCounts = messages.reduce<Record<string, number>>((acc, m) => {
    const key = m.status || "unknown";
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});
  const filteredMessages = queueStatusFilter
    ? messages.filter((m) => m.status === queueStatusFilter)
    : messages;

  // Match backend approve-batch / send-batch eligible statuses (scoped to visible filter).
  const approvableMessages = filteredMessages.filter((m) =>
    ["draft", "needs_approval", "blocked"].includes(m.status)
  );
  const sendableMessages = filteredMessages.filter((m) =>
    ["approved", "queued", "retry_pending"].includes(m.status)
  );

  const replyIntentCounts = replies.reduce<Record<string, number>>((acc, r) => {
    const key = replyIntentKey(r);
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});
  const filteredReplies = replyIntentFilter
    ? replies.filter((r) => replyIntentKey(r) === replyIntentFilter)
    : replies;

  const lifetimeDays = campaign?.campaign_lifetime_days || 30;
  let elapsedDays = 0;
  if (campaign?.started_at) {
    const startMs = new Date(campaign.started_at).getTime();
    if (Number.isFinite(startMs)) {
      elapsedDays = Math.max(0, Math.min(lifetimeDays, Math.floor((Date.now() - startMs) / 86400000)));
    }
  }

  return (
    <AppShell
      title={campaign ? campaign.name : `Campaign #${params?.id}`}
      subtitle={
        campaign
          ? `${campaign.campaign_type.replaceAll("_", " ")} • ${campaign.sending_mode.replaceAll("_", " ")} • ${campaign.company_names.join(", ") || "All matching"}`
          : undefined
      }
      actions={
        <>
          {campaign && (
            <span className="px-2.5 py-1 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-[11px] font-medium text-[var(--ink-secondary)] tabular-nums">
              {campaign.campaign_code || `CMP-${campaign.id}`}
            </span>
          )}
          <Link href="/outreach/campaigns" className={buttonClasses("secondary", "sm")}>
            <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
            Campaigns
          </Link>
          <Button type="button" variant="secondary" size="sm" onClick={() => void load()}>
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            Refresh
          </Button>
          {campaign?.status === "draft" && (
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={busy}
              onClick={() =>
                void runAction(
                  () => outreachApi.activateCampaign(campaignId),
                  "Campaign activated with fixed 30-day window."
                )
              }
            >
              <Play className="w-3.5 h-3.5" aria-hidden="true" />
              Activate
            </Button>
          )}
          {campaign?.status === "active" && (
            <>
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={busy}
                onClick={() =>
                  void runAction(
                    () =>
                      campaign.campaign_type === "job_referral"
                        ? outreachApi.runDiscovery(campaignId, true, false)
                        : outreachApi.generateMessages(campaignId, { force: true }),
                    "Discovery / draft generation finished."
                  )
                }
              >
                <Send className="w-3.5 h-3.5" aria-hidden="true" />
                {campaign.campaign_type === "job_referral" ? "Run Discovery Now" : "Generate Drafts"}
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy}
                onClick={() =>
                  void runAction(() => outreachApi.pauseCampaign(campaignId), "Campaign paused.")
                }
              >
                <Pause className="w-3.5 h-3.5" aria-hidden="true" />
                Pause
              </Button>
            </>
          )}
          {campaign?.status === "paused" && (
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={busy}
              onClick={() =>
                void runAction(() => outreachApi.resumeCampaign(campaignId), "Campaign resumed.")
              }
            >
              <Play className="w-3.5 h-3.5" aria-hidden="true" />
              Resume
            </Button>
          )}
        </>
      }
    >
      {banner && (
        <StatusBanner tone={banner.tone} className="mb-5">
          {banner.text}
        </StatusBanner>
      )}

      <nav aria-label="Breadcrumb" className="mb-4 flex items-center gap-1.5 text-xs text-[var(--ink-muted)]">
        <Link href="/outreach/campaigns" className="hover:text-[var(--signal)] transition-colors">
          Outreach &amp; Referrals
        </Link>
        <span aria-hidden="true">/</span>
        <Link href="/outreach/campaigns" className="hover:text-[var(--signal)] transition-colors">
          Campaigns
        </Link>
        <span aria-hidden="true">/</span>
        <span className="font-mono font-medium text-[var(--ink)]">
          {campaign?.campaign_code || `CMP-${params?.id}`}
        </span>
      </nav>

      {campaign && (
        <div className="space-y-6">
          {/* Unified Governance & 30d Window Card */}
          <Card className="overflow-hidden">
            <div className="px-5 py-3.5 border-b border-[var(--border)] bg-[var(--surface-subtle)]/50 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="text-xs font-semibold text-[var(--ink)]">
                  Governance &amp; 30d Window
                </span>
                <StatusPill status={campaign.status} />
                <span className="px-2 py-0.5 rounded bg-[var(--surface)] border border-[var(--border)] text-[11px] font-mono text-[var(--ink-secondary)] tabular-nums">
                  {campaign.maximum_match_score != null
                    ? `${campaign.minimum_match_score}–${campaign.maximum_match_score}% match`
                    : `≥${campaign.minimum_match_score}% match`}{" "}
                  • ≤{campaign.max_job_age_days}d jobs • every {campaign.weekly_interval_days}d
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  disabled={
                    busy ||
                    approvableMessages.length === 0 ||
                    ["cancelled", "expired"].includes(campaign.status)
                  }
                  onClick={() =>
                    void runAction(
                      () => outreachApi.approveBatch(approvableMessages.map((m) => m.id)),
                      `Auto-approved ${approvableMessages.length} pending message${approvableMessages.length === 1 ? "" : "s"} for this campaign.`
                    )
                  }
                >
                  <CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />
                  Auto Approve ({approvableMessages.length})
                </Button>
                {campaign.auto_send_authorized ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="danger"
                    disabled={busy}
                    onClick={() =>
                      void runAction(
                        () => outreachApi.revokeAutoSend(campaignId),
                        "Automatic sending revoked; queued auto-drafts downgraded to manual approval."
                      )
                    }
                  >
                    <ShieldAlert className="w-3.5 h-3.5" aria-hidden="true" />
                    Revoke Auto-Send
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={busy || ["cancelled", "expired"].includes(campaign.status)}
                    onClick={() =>
                      void runAction(
                        () =>
                          outreachApi.authorizeAutoSend(campaignId, {
                            reason: "Authorized in cockpit",
                          }),
                        "Explicit automatic sending authorized within daily cap."
                      )
                    }
                  >
                    <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
                    Authorize Auto-Send
                  </Button>
                )}
                {!["cancelled", "expired"].includes(campaign.status) && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => setConfirmCancel(true)}
                  >
                    Cancel campaign
                  </Button>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[var(--border)] text-xs">
              <div className="p-4 space-y-1.5">
                <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)] block">
                  30-Day Window
                </span>
                <QuotaMeter
                  used={elapsedDays}
                  limit={lifetimeDays}
                  label={
                    campaign.started_at
                      ? `Day ${elapsedDays} of ${lifetimeDays}`
                      : `Fixed ${lifetimeDays}d on activation`
                  }
                />
                <span className="text-[11px] font-mono text-[var(--ink-muted)] tabular-nums block">
                  {campaign.expires_at ? `Expires ${formatIST(campaign.expires_at)}` : "Not started"}
                </span>
              </div>
              <div className="p-4 space-y-1.5">
                <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)] block">
                  Sender Gmails
                </span>
                <span className="text-[var(--ink)] font-medium block truncate tabular-nums" title={campaign.sender_account_emails?.join(", ") || "All active Gmails"}>
                  {campaign.sender_account_emails && campaign.sender_account_emails.length > 0
                    ? campaign.sender_account_emails.join(", ")
                    : "All active Gmails (auto-balanced)"}
                </span>
              </div>
              <div className="p-4 space-y-1.5">
                <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)] block">
                  PDF Attachment
                </span>
                <span className="text-[var(--ink)] font-medium block truncate" title={campaign.attached_resume_filename || undefined}>
                  {campaign.attach_tailored_pdf
                    ? campaign.attached_resume_filename
                      ? `Tailored PDF (${campaign.attached_resume_filename})`
                      : "Tailored PDF enabled"
                    : "Text / HTML only"}
                </span>
              </div>
              <div className="p-4 space-y-1.5">
                <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-muted)] block">
                  Funnel Progress
                </span>
                <span className="font-mono font-semibold text-[var(--ink)] tabular-nums block">
                  {campaign.discovered_count ?? campaign.recipient_count} discovered • {campaign.approved_count ?? 0} approved • {campaign.sent_count} sent • {campaign.replied_count} replies
                </span>
                <span className="text-[11px] font-mono text-[var(--ink-muted)] tabular-nums block">
                  {campaign.sent_count > 0
                    ? `${Math.round((campaign.replied_count / campaign.sent_count) * 100)}% reply rate`
                    : "0% reply rate"}
                </span>
              </div>
            </div>
          </Card>

          <OutreachTabs
            ariaLabel="Campaign workspace sections"
            activeKey={tab}
            onChange={setTab}
            items={[
              { key: "queue", label: `Messages & Approvals (${messages.length})` },
              { key: "replies", label: `Replies (${replies.length})` },
              { key: "jobs", label: `Qualifying Jobs (${matches.length})` },
              { key: "recipients", label: `Recipients & Outcomes (${recipients.length})` },
              { key: "audit", label: `Runs & Audit (${runs.length})` },
            ]}
          />

          {/* Tab 1: Approval & Delivery Queue */}
          {tab === "queue" && (
            <Card>
              <CardHeader
                title="Message Approval & Delivery Queue"
                description="Review, edit, approve, or deliver each draft through the pre-send policy & suppression gate"
                action={
                  <div className="flex flex-wrap items-center gap-2">
                    <Select
                      aria-label="Filter message status"
                      value={queueStatusFilter}
                      onChange={(e) => setQueueStatusFilter(e.target.value)}
                      className="w-52 h-9 text-xs"
                    >
                      <option value="">All statuses ({messages.length})</option>
                      {Object.keys(queueStatusCounts)
                        .sort((a, b) => a.localeCompare(b))
                        .map((status) => (
                          <option key={status} value={status}>
                            {QUEUE_STATUS_LABELS[status] || status.replaceAll("_", " ")} (
                            {queueStatusCounts[status]})
                          </option>
                        ))}
                    </Select>
                    {approvableMessages.length > 0 && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        onClick={() =>
                          void runAction(
                            () =>
                              outreachApi.approveBatch(approvableMessages.map((m) => m.id)),
                            `Approved ${approvableMessages.length} draft${approvableMessages.length === 1 ? "" : "s"}.`
                          )
                        }
                      >
                        <CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />
                        Approve all ({approvableMessages.length})
                      </Button>
                    )}
                    {sendableMessages.length > 0 && (
                      <Button
                        type="button"
                        size="sm"
                        variant="primary"
                        disabled={busy}
                        onClick={() => setConfirmSendAll(true)}
                      >
                        <Send className="w-3.5 h-3.5" aria-hidden="true" />
                        Send all ({sendableMessages.length})
                      </Button>
                    )}
                  </div>
                }
              />
              <div className="divide-y divide-[var(--border)]">
                {messages.length === 0 ? (
                  <EmptyState
                    title="No messages drafted yet"
                    description="Activate the campaign and click Run Discovery Now to match qualifying jobs with verified contacts."
                  />
                ) : filteredMessages.length === 0 ? (
                  <EmptyState
                    title="No messages match this filter"
                    description="Choose another status, or clear the filter to see the full queue."
                  />
                ) : (
                  filteredMessages.map((m) => {
                    const isEditing = editingMsgId === m.id;
                    return (
                      <div key={m.id} className="p-5 space-y-3">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="space-y-1 min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold text-sm text-[var(--ink)]">
                                To: {m.recipient_name || m.recipient_email}
                              </span>
                              <span className="font-mono text-xs text-[var(--ink-muted)]">
                                &lt;{m.recipient_email}&gt;
                              </span>
                              <StatusPill status={m.status} />
                              {m.sender_email_address && (
                                <span className="px-2 py-0.5 rounded bg-[var(--signal-soft)] text-[11px] font-mono text-[var(--signal)]">
                                  From: {m.sender_email_address}
                                </span>
                              )}
                              <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] text-[11px] font-mono text-[var(--ink-secondary)]">
                                {m.message_kind} • step {m.sequence_step}
                              </span>
                            </div>
                            <div className="text-xs text-[var(--ink)] font-medium truncate">
                              Subject: <span className="font-normal text-[var(--ink-secondary)]">{m.subject}</span>
                            </div>
                            {m.job_title_snapshot && (
                              <div className="text-xs text-[var(--ink-secondary)]">
                                Role: <strong>{m.job_title_snapshot}</strong> ({m.company_name || "—"})
                              </div>
                            )}
                            {m.warnings_json.length === 0 &&
                              !m.error_message &&
                              m.status !== "blocked" &&
                              m.status !== "failed" && (
                                <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)] text-[11px] font-medium">
                                  Cooldown &amp; suppression passed
                                </div>
                              )}
                            {m.warnings_json.length > 0 && (
                              <div className="text-xs text-[var(--status-warn)]">
                                Warnings: {m.warnings_json.join(" | ")}
                              </div>
                            )}
                            {m.error_message && (
                              <div className="text-xs text-[var(--status-danger)]">
                                Note: {m.error_message}
                              </div>
                            )}
                          </div>

                          <div className="flex flex-wrap items-center gap-2 shrink-0">
                            <Button
                              type="button"
                              size="sm"
                              variant="secondary"
                              onClick={() => setPreviewMsg(m)}
                              aria-label={`Preview email to ${m.recipient_name || m.recipient_email}`}
                            >
                              <Eye className="w-3.5 h-3.5" aria-hidden="true" />
                              Preview
                            </Button>
                            {!["sent", "sending", "cancelled"].includes(m.status) && !isEditing && (
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                onClick={() => {
                                  setEditingMsgId(m.id);
                                  setEditSubject(m.subject);
                                  setEditBody(m.body_text);
                                }}
                              >
                                Edit
                              </Button>
                            )}
                            {["draft", "needs_approval", "blocked"].includes(m.status) && (
                              <Button
                                type="button"
                                size="sm"
                                variant="primary"
                                disabled={busy}
                                onClick={() =>
                                  void runAction(
                                    () => outreachApi.approveMessage(m.id),
                                    `Approved draft #${m.id}.`
                                  )
                                }
                              >
                                <Check className="w-3.5 h-3.5" aria-hidden="true" />
                                Approve
                              </Button>
                            )}
                            {["approved", "queued", "retry_pending"].includes(m.status) && (
                              <Button
                                type="button"
                                size="sm"
                                variant="primary"
                                disabled={busy}
                                onClick={() =>
                                  void runAction(
                                    () => outreachApi.sendMessage(m.id),
                                    `Delivered message #${m.id} via Gmail SMTP.`
                                  )
                                }
                              >
                                <Send className="w-3.5 h-3.5" aria-hidden="true" />
                                Send now
                              </Button>
                            )}
                            {!["sent", "sending", "cancelled"].includes(m.status) && (
                              <Button
                                type="button"
                                size="sm"
                                variant="ghost"
                                disabled={busy}
                                onClick={() =>
                                  void runAction(
                                    () => outreachApi.rejectMessage(m.id),
                                    `Rejected message #${m.id}.`
                                  )
                                }
                              >
                                <X className="w-3.5 h-3.5" aria-hidden="true" />
                                Reject
                              </Button>
                            )}
                          </div>
                        </div>

                        {isEditing && (
                          <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--signal-border)] bg-[var(--surface-subtle)]/35 p-4">
                            <Input
                              value={editSubject}
                              onChange={(e) => setEditSubject(e.target.value)}
                              aria-label="Edit subject"
                            />
                            <Textarea
                              rows={6}
                              value={editBody}
                              onChange={(e) => setEditBody(e.target.value)}
                              aria-label="Edit email body"
                            />
                            <div className="flex justify-end gap-2">
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                onClick={() => setEditingMsgId(null)}
                              >
                                Cancel
                              </Button>
                              <Button
                                type="button"
                                size="sm"
                                variant="primary"
                                onClick={() => {
                                  setEditingMsgId(null);
                                  void runAction(
                                    () =>
                                      outreachApi.editMessage(m.id, {
                                        subject: editSubject,
                                        body_text: editBody,
                                      }),
                                    "Saved edits (re-approval applied)."
                                  );
                                }}
                              >
                                Save draft
                              </Button>
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </Card>
          )}

          {/* Tab: Inbound Replies */}
          {tab === "replies" && (
            <Card>
              <CardHeader
                title="Inbound Replies"
                description="Replies, bounces, and auto-replies synced onto this campaign’s outreach threads"
                action={
                  replies.length > 0 ? (
                    <Select
                      aria-label="Filter reply intent"
                      value={replyIntentFilter}
                      onChange={(e) => setReplyIntentFilter(e.target.value)}
                      className="w-52 h-9 text-xs"
                    >
                      <option value="">All intents ({replies.length})</option>
                      {Object.keys(replyIntentCounts)
                        .sort((a, b) => a.localeCompare(b))
                        .map((intent) => (
                          <option key={intent} value={intent}>
                            {REPLY_INTENT_LABELS[intent] || intent.replaceAll("_", " ")} (
                            {replyIntentCounts[intent]})
                          </option>
                        ))}
                    </Select>
                  ) : undefined
                }
              />
              <div className="divide-y divide-[var(--border)]">
                {replies.length === 0 ? (
                  <EmptyState
                    title="No replies yet"
                    description="When recipients respond on tracked threads, their inbound mail appears here with intent classification."
                  />
                ) : filteredReplies.length === 0 ? (
                  <EmptyState
                    title="No replies match this filter"
                    description="Choose another intent, or clear the filter to see every inbound reply."
                  />
                ) : (
                  filteredReplies.map((r) => {
                    const intentLabel = replyIntentKey(r);
                    return (
                      <div key={r.id} className="p-5 space-y-3">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="space-y-1 min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-semibold text-sm text-[var(--ink)]">
                                From: {r.from_name || r.from_email}
                              </span>
                              <span className="font-mono text-xs text-[var(--ink-muted)]">
                                &lt;{r.from_email}&gt;
                              </span>
                              <StatusPill status={intentLabel} />
                              {r.recipient_email && (
                                <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] text-[11px] font-mono text-[var(--ink-secondary)]">
                                  Thread: {r.recipient_name || r.recipient_email}
                                </span>
                              )}
                            </div>
                            <div className="text-sm text-[var(--ink)] font-medium truncate">
                              {r.subject || "(no subject)"}
                            </div>
                            {r.snippet && (
                              <div className="text-xs text-[var(--ink-secondary)] line-clamp-2">
                                {r.snippet}
                              </div>
                            )}
                            {r.job_title_snapshot && (
                              <div className="text-xs text-[var(--ink-secondary)]">
                                Role: <strong>{r.job_title_snapshot}</strong> (
                                {r.company_name || "—"})
                              </div>
                            )}
                            <div className="text-[11px] text-[var(--ink-muted)] tabular-nums">
                              {formatIST(r.sent_at || r.received_at)}
                            </div>
                          </div>
                          <div className="flex flex-wrap items-center gap-2 shrink-0">
                            <Button
                              type="button"
                              size="sm"
                              variant="secondary"
                              onClick={() => setPreviewReply(r)}
                              aria-label={`Preview reply from ${r.from_name || r.from_email}`}
                            >
                              <Eye className="w-3.5 h-3.5" aria-hidden="true" />
                              Preview
                            </Button>
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </Card>
          )}

          {/* Tab 2: Qualifying Jobs */}
          {tab === "jobs" && (() => {
            const sortedMatches = sortRows(matches, jobsSort, {
              company: (jm) => jm.company_name_snapshot,
              role: (jm) => jm.job_title_snapshot,
              score: (jm) => jm.match_score,
              status: (jm) => jm.eligibility_status,
              reason: (jm) => jm.ineligibility_reason || "Qualified",
            });
            const jobsTotalPages = Math.max(1, Math.ceil(sortedMatches.length / jobsPageSize));
            const safeJobsPage = Math.min(jobsPage, jobsTotalPages - 1);
            const pagedMatches = sortedMatches.slice(
              safeJobsPage * jobsPageSize,
              (safeJobsPage + 1) * jobsPageSize
            );
            return (
              <Card className="overflow-hidden">
                <CardHeader
                  title={<span id={tableTitleId}>Evaluated Jobs ({matches.length})</span>}
                  description="Historical and active job snapshots evaluated against the ≥65% match & ≤30-day age rule"
                />
                {matches.length === 0 ? (
                  <EmptyState title="No jobs evaluated yet" />
                ) : (
                  <>
                    <div tabIndex={0} role="region" aria-labelledby={tableTitleId} className="responsive-table-wrap">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                            <SortableTh
                              label="Company"
                              direction={jobsSort?.key === "company" ? jobsSort.direction : null}
                              onSort={() => {
                                setJobsSort((s) => toggleSort(s, "company"));
                                setJobsPage(0);
                              }}
                            />
                            <SortableTh
                              label="Role"
                              direction={jobsSort?.key === "role" ? jobsSort.direction : null}
                              onSort={() => {
                                setJobsSort((s) => toggleSort(s, "role"));
                                setJobsPage(0);
                              }}
                            />
                            <SortableTh
                              label="Match Score"
                              direction={jobsSort?.key === "score" ? jobsSort.direction : null}
                              onSort={() => {
                                setJobsSort((s) => toggleSort(s, "score"));
                                setJobsPage(0);
                              }}
                            />
                            <SortableTh
                              label="Status"
                              direction={jobsSort?.key === "status" ? jobsSort.direction : null}
                              onSort={() => {
                                setJobsSort((s) => toggleSort(s, "status"));
                                setJobsPage(0);
                              }}
                            />
                            <SortableTh
                              label="Reason"
                              direction={jobsSort?.key === "reason" ? jobsSort.direction : null}
                              onSort={() => {
                                setJobsSort((s) => toggleSort(s, "reason"));
                                setJobsPage(0);
                              }}
                            />
                            <th scope="col" className="px-4 py-3 font-medium text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[var(--border)]">
                          {pagedMatches.map((jm) => (
                            <tr key={jm.id} className="hover:bg-[var(--surface-subtle)]/40">
                              <td className="px-4 py-3 font-medium">{jm.company_name_snapshot}</td>
                              <td className="px-4 py-3">
                                {jm.job_posting_id ? (
                                  <Link href={`/jobs/${jm.job_posting_id}`} className="text-[var(--signal)] hover:underline">
                                    {jm.job_title_snapshot}
                                  </Link>
                                ) : (
                                  jm.job_title_snapshot
                                )}
                              </td>
                              <td className="px-4 py-3 font-mono tabular-nums">{jm.match_score.toFixed(1)}%</td>
                              <td className="px-4 py-3">
                                <StatusPill status={jm.eligibility_status === "eligible" ? "active" : "paused"} label={jm.eligibility_status} />
                              </td>
                              <td className="px-4 py-3 text-xs text-[var(--ink-muted)]">{jm.ineligibility_reason || "Qualified"}</td>
                              <td className="px-4 py-3 text-right">
                                {jm.eligibility_status === "eligible" && (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    onClick={() =>
                                      void runAction(
                                        () => outreachApi.excludeCampaignMatch(campaignId, jm.id),
                                        "Excluded job from future selections."
                                      )
                                    }
                                  >
                                    Exclude
                                  </Button>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <Pagination
                      page={safeJobsPage}
                      totalPages={jobsTotalPages}
                      pageSize={jobsPageSize}
                      onPageSizeChange={(next) => {
                        setJobsPageSize(next);
                        setJobsPage(0);
                      }}
                      onPageChange={setJobsPage}
                      summary={`Showing ${safeJobsPage * jobsPageSize + 1}–${Math.min(
                        (safeJobsPage + 1) * jobsPageSize,
                        sortedMatches.length
                      )} of ${sortedMatches.length} evaluated jobs`}
                      className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
                    />
                  </>
                )}
              </Card>
            );
          })()}

          {/* Tab 3: Recipients & Outcomes */}
          {tab === "recipients" && (() => {
            const sortedRecipients = sortRows(recipients, recSort, {
              employee: (r) => r.contact_name || r.normalized_email,
              job: (r) => r.selected_job_title_snapshot || "",
              status: (r) => r.status,
              contacted: (r) => r.last_contacted_at || "",
              reply: (r) => r.reply_received_at || "",
            });
            const recTotalPages = Math.max(1, Math.ceil(sortedRecipients.length / recPageSize));
            const safeRecPage = Math.min(recPage, recTotalPages - 1);
            const pagedRecipients = sortedRecipients.slice(
              safeRecPage * recPageSize,
              (safeRecPage + 1) * recPageSize
            );
            return (
              <div className="space-y-6">
                <Card className="overflow-hidden">
                  <CardHeader
                    title={`Campaign Recipients (${recipients.length})`}
                    description="One active outreach per verified employee per cooldown window"
                  />
                  {recipients.length === 0 ? (
                    <EmptyState title="No recipients paired yet" />
                  ) : (
                    <>
                      <div tabIndex={0} role="region" aria-label="Campaign recipients" className="responsive-table-wrap">
                        <table className="w-full text-sm">
                          <thead>
                            <tr className="border-b border-[var(--border)] bg-[var(--surface-subtle)] text-left text-xs font-medium text-[var(--ink-secondary)]">
                              <SortableTh
                                label="Employee"
                                direction={recSort?.key === "employee" ? recSort.direction : null}
                                onSort={() => {
                                  setRecSort((s) => toggleSort(s, "employee"));
                                  setRecPage(0);
                                }}
                              />
                              <SortableTh
                                label="Top Paired Job"
                                direction={recSort?.key === "job" ? recSort.direction : null}
                                onSort={() => {
                                  setRecSort((s) => toggleSort(s, "job"));
                                  setRecPage(0);
                                }}
                              />
                              <SortableTh
                                label="Status"
                                direction={recSort?.key === "status" ? recSort.direction : null}
                                onSort={() => {
                                  setRecSort((s) => toggleSort(s, "status"));
                                  setRecPage(0);
                                }}
                              />
                              <SortableTh
                                label="Last Contacted"
                                direction={recSort?.key === "contacted" ? recSort.direction : null}
                                onSort={() => {
                                  setRecSort((s) => toggleSort(s, "contacted"));
                                  setRecPage(0);
                                }}
                              />
                              <SortableTh
                                label="Reply"
                                direction={recSort?.key === "reply" ? recSort.direction : null}
                                onSort={() => {
                                  setRecSort((s) => toggleSort(s, "reply"));
                                  setRecPage(0);
                                }}
                              />
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--border)]">
                            {pagedRecipients.map((r) => (
                              <tr key={r.id} className="hover:bg-[var(--surface-subtle)]/40">
                                <td className="px-4 py-3">
                                  <div className="font-medium text-[var(--ink)]">{r.contact_name || r.normalized_email}</div>
                                  <div className="text-xs font-mono text-[var(--ink-muted)]">{r.normalized_email}</div>
                                </td>
                                <td className="px-4 py-3 text-xs">
                                  {r.selected_job_title_snapshot || "—"} ({r.company_name || "—"})
                                </td>
                                <td className="px-4 py-3"><StatusPill status={r.status} /></td>
                                <td className="px-4 py-3 text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                                  {r.last_contacted_at ? formatIST(r.last_contacted_at) : "—"}
                                </td>
                                <td className="px-4 py-3 text-xs font-mono text-[var(--ink-muted)] tabular-nums">
                                  {r.reply_received_at ? formatIST(r.reply_received_at) : "None"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <Pagination
                        page={safeRecPage}
                        totalPages={recTotalPages}
                        pageSize={recPageSize}
                        onPageSizeChange={(next) => {
                          setRecPageSize(next);
                          setRecPage(0);
                        }}
                        onPageChange={setRecPage}
                        summary={`Showing ${safeRecPage * recPageSize + 1}–${Math.min(
                          (safeRecPage + 1) * recPageSize,
                          sortedRecipients.length
                        )} of ${sortedRecipients.length} recipients`}
                        className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface-subtle)]/30"
                      />
                    </>
                  )}
                </Card>

                <Card>
                  <CardHeader
                    title={`Outcomes (${outcomes.length})`}
                    description="Log referral submissions, interviews, or recruiter handoffs (auto-stops remaining follow-ups)"
                  />
                  <div className="p-5 space-y-4">
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void runAction(
                          () =>
                            outreachApi.createOutcome(campaignId, {
                              recipient_id: outcomeRecipientId ? Number(outcomeRecipientId) : null,
                              outcome_type: outcomeType,
                              notes: outcomeNotes.trim() || null,
                            }),
                          "Recorded referral outcome."
                        );
                        setOutcomeNotes("");
                      }}
                      className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end"
                    >
                      <Select
                        aria-label="Recipient"
                        value={outcomeRecipientId}
                        onChange={(e) => setOutcomeRecipientId(e.target.value)}
                      >
                        <option value="">General campaign outcome</option>
                        {recipients.map((r) => (
                          <option key={r.id} value={r.id}>
                            {r.contact_name || r.normalized_email}
                          </option>
                        ))}
                      </Select>
                      <Select
                        aria-label="Outcome type"
                        value={outcomeType}
                        onChange={(e) => setOutcomeType(e.target.value)}
                      >
                        <option value="referral_offered">Referral offered</option>
                        <option value="referral_submitted">Referral submitted</option>
                        <option value="interview_requested">Interview requested</option>
                        <option value="recruiter_handoff">Recruiter handoff</option>
                        <option value="reply_positive">Positive reply</option>
                        <option value="rejected">Rejected / declined</option>
                      </Select>
                      <Input
                        aria-label="Outcome notes"
                        value={outcomeNotes}
                        onChange={(e) => setOutcomeNotes(e.target.value)}
                        placeholder="Optional notes or req link…"
                      />
                      <Button type="submit" variant="primary" disabled={busy}>
                        Record outcome
                      </Button>
                    </form>

                    <div className="space-y-2 text-xs">
                      {outcomes.map((o) => (
                        <div key={o.id} className="flex items-center justify-between border-b border-[var(--border)] pb-2">
                          <div>
                            <span className="font-semibold text-[var(--ink)]">{o.outcome_type.replaceAll("_", " ")}</span>{" "}
                            <span className="text-[var(--ink-muted)]">({o.source})</span>
                            {o.notes && <span className="ml-2 text-[var(--ink-secondary)]">— {o.notes}</span>}
                          </div>
                          <span className="font-mono text-[var(--ink-muted)] tabular-nums">{formatIST(o.occurred_at)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </Card>
              </div>
            );
          })()}

          {/* Tab 4: Runs & Audit */}
          {tab === "audit" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <Card>
                <CardHeader title="Weekly Discovery Runs" />
                <div className="divide-y divide-[var(--border)] text-xs">
                  {runs.length === 0 ? (
                    <div className="p-4 text-[var(--ink-muted)]">No runs executed yet.</div>
                  ) : (
                    runs.map((r) => (
                      <div key={r.id} className="p-4 space-y-1">
                        <div className="flex justify-between items-center">
                          <span className="font-semibold">{r.run_type} #{r.id}</span>
                          <StatusPill status={r.status} />
                        </div>
                        <div className="font-mono text-[var(--ink-muted)] tabular-nums">
                          Scanned {r.jobs_scanned} jobs → {r.jobs_eligible} eligible → {r.messages_created} drafts ({r.messages_blocked} blocked)
                        </div>
                        <div className="text-[var(--ink-muted)] tabular-nums">{formatIST(r.started_at)}</div>
                      </div>
                    ))
                  )}
                </div>
              </Card>

              <Card>
                <CardHeader title="Campaign Audit Trail" />
                <div className="p-4 space-y-2 text-xs max-h-96 overflow-y-auto">
                  {audit.map((a) => (
                    <div key={a.id} className="border-b border-[var(--border)] pb-2 last:border-0">
                      <div className="font-mono text-[var(--signal)]">{a.event_type}</div>
                      <div className="text-[var(--ink)]">{a.summary}</div>
                      <div className="text-[var(--ink-muted)] tabular-nums">{formatIST(a.created_at)}</div>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          )}
        </div>
      )}

      <Drawer
        open={previewReply !== null}
        onClose={() => setPreviewReply(null)}
        title="Inbound reply preview"
        description={
          previewReply
            ? `From: ${previewReply.from_name || previewReply.from_email}`
            : undefined
        }
        maxWidth="max-w-lg"
      >
        {previewReply && (
          <div className="p-5 space-y-4 text-sm">
            <div className="space-y-1 text-xs text-[var(--ink-muted)]">
              <div>
                From:{" "}
                <span className="text-[var(--ink)]">
                  {previewReply.from_name || previewReply.from_email}
                </span>{" "}
                <span className="font-mono">&lt;{previewReply.from_email}&gt;</span>
              </div>
              {previewReply.recipient_email && (
                <div>
                  Campaign contact:{" "}
                  <span className="text-[var(--ink)]">
                    {previewReply.recipient_name || previewReply.recipient_email}
                  </span>
                </div>
              )}
              {previewReply.job_title_snapshot && (
                <div>
                  Role:{" "}
                  <strong className="text-[var(--ink-secondary)]">
                    {previewReply.job_title_snapshot}
                  </strong>{" "}
                  ({previewReply.company_name || "—"})
                </div>
              )}
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <StatusPill
                  status={
                    previewReply.is_bounce
                      ? "bounce"
                      : previewReply.is_auto_reply
                        ? "auto_reply"
                        : previewReply.classification_status || "unclear"
                  }
                />
                <span className="tabular-nums">
                  {formatIST(previewReply.sent_at || previewReply.received_at)}
                </span>
              </div>
            </div>
            <div>
              <div className="text-[11px] uppercase tracking-wide text-[var(--ink-muted)] mb-1">
                Subject
              </div>
              <div className="font-medium text-[var(--ink)]">
                {previewReply.subject || "(no subject)"}
              </div>
            </div>
            <div>
              <div className="text-[11px] uppercase tracking-wide text-[var(--ink-muted)] mb-1">
                Body
              </div>
              <pre className="whitespace-pre-wrap text-sm text-[var(--ink-secondary)] leading-relaxed font-sans">
                {previewReply.body_text || previewReply.snippet || "(empty)"}
              </pre>
            </div>
          </div>
        )}
      </Drawer>

      <Drawer
        open={previewMsg !== null}
        onClose={() => setPreviewMsg(null)}
        title="Email template preview"
        description={
          previewMsg
            ? `To: ${previewMsg.recipient_name || previewMsg.recipient_email}`
            : undefined
        }
        maxWidth="max-w-lg"
      >
        {previewMsg && (
          <div className="p-5 space-y-4 text-sm">
            <div className="space-y-1 text-xs text-[var(--ink-muted)]">
              {previewMsg.sender_email_address && (
                <div>
                  From:{" "}
                  <span className="font-mono text-[var(--ink-secondary)]">
                    {previewMsg.sender_email_address}
                  </span>
                </div>
              )}
              <div>
                To:{" "}
                <span className="text-[var(--ink)]">
                  {previewMsg.recipient_name || previewMsg.recipient_email}
                </span>{" "}
                <span className="font-mono">&lt;{previewMsg.recipient_email}&gt;</span>
              </div>
              {previewMsg.job_title_snapshot && (
                <div>
                  Role:{" "}
                  <strong className="text-[var(--ink-secondary)]">
                    {previewMsg.job_title_snapshot}
                  </strong>{" "}
                  ({previewMsg.company_name || "—"})
                </div>
              )}
            </div>

            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--canvas)]/70 p-4 text-xs space-y-3">
              <div className="font-semibold text-sm text-[var(--ink)]">{previewMsg.subject}</div>
              <pre className="whitespace-pre-wrap font-sans text-[var(--ink-secondary)] leading-relaxed">
                {previewMsg.body_text}
              </pre>
              {previewMsg.fact_refs_json.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-[var(--border)]">
                  <span className="text-[11px] text-[var(--ink-muted)] mr-1">Facts:</span>
                  {previewMsg.fact_refs_json.map((ref) => (
                    <span
                      key={ref}
                      className="px-1.5 py-0.5 rounded bg-[var(--surface)] border border-[var(--border)] font-mono text-[10px] text-[var(--ink-muted)]"
                    >
                      {ref}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Drawer>

      <ConfirmDialog
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        onConfirm={() => {
          setConfirmCancel(false);
          void runAction(
            () => outreachApi.cancelCampaign(campaignId),
            "Campaign cancelled and unsent work halted."
          );
        }}
        title="Cancel this campaign?"
        description="Cancels all pending drafts and scheduled follow-ups while keeping sent history and outcomes intact."
        confirmLabel="Cancel campaign"
        tone="danger"
        busy={busy}
      />

      <ConfirmDialog
        open={confirmSendAll}
        onClose={() => setConfirmSendAll(false)}
        onConfirm={() => {
          const ids = sendableMessages.map((m) => m.id);
          setConfirmSendAll(false);
          void (async () => {
            setBusy(true);
            setBanner(null);
            try {
              const result = await outreachApi.sendBatch(ids);
              if (result.failed_count > 0) {
                setBanner({
                  tone: result.sent_count > 0 ? "info" : "danger",
                  text: `Sent ${result.sent_count} of ${result.attempted_count}; ${result.failed_count} blocked or failed policy checks.`,
                });
              } else {
                setBanner({
                  tone: "ok",
                  text: `Sent ${result.sent_count} message${result.sent_count === 1 ? "" : "s"} via Gmail SMTP.`,
                });
              }
              await load();
            } catch (err) {
              setBanner({
                tone: "danger",
                text: err instanceof ApiError ? err.message : "Send all failed.",
              });
            } finally {
              setBusy(false);
            }
          })();
        }}
        title={`Send ${sendableMessages.length} approved message${sendableMessages.length === 1 ? "" : "s"} now?`}
        description="Each message still passes the pre-send policy, suppression, and quota gate. Transient holds stay in retry_pending."
        confirmLabel="Send all now"
        tone="danger"
        busy={busy}
      />
    </AppShell>
  );
}
