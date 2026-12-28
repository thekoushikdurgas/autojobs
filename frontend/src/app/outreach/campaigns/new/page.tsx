"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, Building2, Calendar, CheckCircle2, Mail, Send, ShieldAlert, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
  Card,
  CardHeader,
  FieldLabel,
  Input,
  Select,
  StatusBanner,
  StatusPill,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { mailApi, outreachApi } from "@/lib/outreach-api";
import type {
  EmailAccount,
  OpenSearchSequenceDetail,
  OpenSearchSequenceHit,
  OpenSearchTemplateHit,
  OutreachCampaignType,
  OutreachSendingMode,
  ResumeProfileOption,
} from "@/lib/outreach-types";
import type { Company } from "@/lib/types";

export default function NewCampaignPage() {
  const router = useRouter();
  const [accounts, setAccounts] = useState<EmailAccount[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [resumes, setResumes] = useState<ResumeProfileOption[]>([]);

  const [name, setName] = useState("30-Day Engineering Referral Campaign");
  const [campaignType, setCampaignType] = useState<OutreachCampaignType>("job_referral");
  const [objective, setObjective] = useState("");
  const [sendingMode, setSendingMode] = useState<OutreachSendingMode>("manual_approval");
  const [authorizeAutoImmediately, setAuthorizeAutoImmediately] = useState(false);
  const [dailyLimit, setDailyLimit] = useState(25);

  const [useAllActiveSenders, setUseAllActiveSenders] = useState(true);
  const [selectedAccountIds, setSelectedAccountIds] = useState<number[]>([]);
  const [resumeId, setResumeId] = useState<number | "">("");
  const [attachPdf, setAttachPdf] = useState(false);

  const [selectedCompanies, setSelectedCompanies] = useState<number[]>([]);
  const [companySearch, setCompanySearch] = useState("");
  const [targetAllCompanies, setTargetAllCompanies] = useState(false);

  const [minScore, setMinScore] = useState(65);
  const [maxScore, setMaxScore] = useState<string>("");
  const [maxJobAgeDays, setMaxJobAgeDays] = useState(30);
  const [weeklyIntervalDays, setWeeklyIntervalDays] = useState(7);
  const [lifetimeDays, setLifetimeDays] = useState(30);
  const [cooldownDays, setCooldownDays] = useState(30);

  const [followupEnabled, setFollowupEnabled] = useState(true);
  const [step1Enabled, setStep1Enabled] = useState(true);
  const [step2Enabled, setStep2Enabled] = useState(true);
  const [step3Enabled, setStep3Enabled] = useState(false);

  const [osTemplates, setOsTemplates] = useState<OpenSearchTemplateHit[]>([]);
  const [osSequences, setOsSequences] = useState<OpenSearchSequenceHit[]>([]);
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>("");
  const [customTemplateSubject, setCustomTemplateSubject] = useState<string>("");
  const [selectedSequenceId, setSelectedSequenceId] = useState<string>("");
  const [sequenceDetail, setSequenceDetail] = useState<OpenSearchSequenceDetail | null>(null);

  const [activateImmediately, setActivateImmediately] = useState(true);
  const [loadingSetup, setLoadingSetup] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const cidParam = Number(sp.get("companyId"));
    if (Number.isFinite(cidParam) && cidParam > 0) {
      setSelectedCompanies([cidParam]);
    }

    Promise.allSettled([
      mailApi.listAccounts(),
      apiFetch<Company[]>("/api/v1/companies"),
      apiFetch<ResumeProfileOption[]>("/api/v1/resume/versions"),
      outreachApi.searchOpenSearchTemplates({ limit: 30 }),
      outreachApi.searchOpenSearchSequences({ limit: 25 }),
    ]).then(([acctsRes, compsRes, rpsRes, tplRes, seqRes]) => {
      const errs: string[] = [];
      if (acctsRes.status === "fulfilled") {
        setAccounts(acctsRes.value);
        setSelectedAccountIds(acctsRes.value.filter((a) => a.status === "active").map((a) => a.id));
      } else {
        errs.push(acctsRes.reason instanceof ApiError ? acctsRes.reason.message : "Gmail accounts");
      }

      if (compsRes.status === "fulfilled") {
        setCompanies(compsRes.value);
      } else {
        errs.push(compsRes.reason instanceof ApiError ? `Companies (${compsRes.reason.message})` : "companies");
      }

      if (rpsRes.status === "fulfilled") {
        setResumes(rpsRes.value);
        const activeRes = rpsRes.value.find((r) => r.is_active) || rpsRes.value[0];
        if (activeRes) setResumeId(activeRes.id);
      }

      if (tplRes.status === "fulfilled") {
        setOsTemplates(tplRes.value.items || []);
      }
      if (seqRes.status === "fulfilled") {
        setOsSequences(seqRes.value.items || []);
      }

      if (errs.length > 0) setError(errs[0]);
      setLoadingSetup(false);
    });
  }, []);

  function toggleAccount(aid: number) {
    setSelectedAccountIds((prev) =>
      prev.includes(aid) ? prev.filter((id) => id !== aid) : [...prev, aid]
    );
  }

  function toggleCompany(cid: number) {
    setSelectedCompanies((prev) =>
      prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]
    );
  }

  const activeAccounts = accounts.filter((a) => a.status === "active");
  const poolAccounts = useAllActiveSenders
    ? activeAccounts
    : accounts.filter((a) => selectedAccountIds.includes(a.id));
  const poolDailyCap = poolAccounts.reduce((sum, a) => sum + a.daily_send_limit, 0);
  const filteredCompanies = companySearch.trim()
    ? companies.filter((c) =>
        c.name.toLowerCase().includes(companySearch.trim().toLowerCase())
      )
    : companies;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!useAllActiveSenders && selectedAccountIds.length === 0) {
      setError("Select at least one Gmail account or choose Auto-balance across all active Gmails.");
      return;
    }
    const parsedMaxScore = maxScore.trim() === "" ? null : Number(maxScore);
    if (parsedMaxScore !== null && (!Number.isFinite(parsedMaxScore) || parsedMaxScore < minScore)) {
      setError("Max match % must be blank or greater than or equal to Min match %.");
      return;
    }
    setSubmitting(true);
    setError(null);
    const senderPoolIds = useAllActiveSenders ? [] : selectedAccountIds;
    try {
      const camp = await outreachApi.createCampaign({
        name: name.trim(),
        campaign_type: campaignType,
        objective: objective.trim(),
        sending_mode: sendingMode,
        sender_email_account_id: senderPoolIds.length === 1 ? senderPoolIds[0] : null,
        sender_email_account_ids: senderPoolIds,
        resume_profile_id: resumeId === "" ? null : resumeId,
        attach_tailored_pdf: attachPdf,
        minimum_match_score: minScore,
        maximum_match_score: parsedMaxScore,
        max_job_age_days: maxJobAgeDays,
        weekly_interval_days: weeklyIntervalDays,
        campaign_lifetime_days: lifetimeDays,
        recipient_cooldown_days: cooldownDays,
        target_all_matching_companies: targetAllCompanies,
        company_ids: selectedCompanies,
        auto_send_daily_limit: dailyLimit,
        followup_policy: {
          enabled: followupEnabled,
          same_thread: true,
          stop_on_reply: true,
          require_approval: sendingMode === "manual_approval",
          opensearch_template_id: selectedTemplateId || null,
          template_subject: customTemplateSubject.trim() || null,
          opensearch_sequence_id: selectedSequenceId || null,
          steps: [
            { step: 1, delay_days: 7, enabled: step1Enabled },
            { step: 2, delay_days: 14, enabled: step2Enabled },
            { step: 3, delay_days: 21, enabled: step3Enabled },
          ],
        },
      });

      if (activateImmediately) {
        await outreachApi.activateCampaign(camp.id);
        if (
          authorizeAutoImmediately &&
          (sendingMode === "authorized_automatic" || sendingMode === "both")
        ) {
          await outreachApi.authorizeAutoSend(camp.id, {
            daily_limit: dailyLimit,
            reason: "Authorized at campaign creation",
          });
        }
        if (campaignType === "job_referral") {
          await outreachApi.runDiscovery(camp.id, true, false);
        }
      }
      router.push(`/outreach/campaigns/${camp.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create campaign.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell
      title="New Outreach Campaign"
      subtitle="Configure verified-employee targeting, multi-Gmail round-robin pooling, approval gates, and follow-ups"
      actions={
        <Link href="/outreach/campaigns" className={buttonClasses("secondary", "sm")}>
          <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" />
          Back to campaigns
        </Link>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-5">
          {error}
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
        <span className="font-medium text-[var(--ink)]">New Campaign</span>
      </nav>

      <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_320px] gap-6 items-start">
        <div className="space-y-6 min-w-0">
          {/* Identity & Workflow */}
          <Card>
            <CardHeader
              title={
                <span className="inline-flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-[var(--signal)] shrink-0" aria-hidden="true" />
                  <span>Campaign Identity &amp; Authorization</span>
                </span>
              }
              action={
                <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[11px] font-mono font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                  Step 01
                </span>
              }
            />
            <div className="p-6 space-y-5">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="mwg-field">
                  <FieldLabel htmlFor="camp-name">Campaign name</FieldLabel>
                  <Input
                    id="camp-name"
                    name="name"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="camp-type">Campaign workflow</FieldLabel>
                  <Select
                    id="camp-type"
                    name="campaign_type"
                    value={campaignType}
                    onChange={(e) => setCampaignType(e.target.value as OutreachCampaignType)}
                    className="h-10"
                  >
                    <option value="job_referral">Job Referral (65% / 30-day / weekly)</option>
                    <option value="networking">Networking</option>
                    <option value="warm_outreach">Warm Outreach</option>
                    <option value="cold_outreach">Cold Outreach</option>
                    <option value="business_partnership">Business Partnership</option>
                  </Select>
                </div>
              </div>

              {campaignType !== "job_referral" && (
                <div>
                  <FieldLabel htmlFor="camp-objective">Campaign objective</FieldLabel>
                  <Textarea
                    id="camp-objective"
                    rows={3}
                    value={objective}
                    onChange={(e) => setObjective(e.target.value)}
                    placeholder="Describe the goal and context for these outreach messages…"
                  />
                </div>
              )}

              <div className="border-t border-[var(--border)] pt-4 space-y-2.5">
                <div className="text-xs font-semibold text-[var(--ink)]">
                  Delivery &amp; Approval Mode
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                  {(
                    [
                      {
                        value: "manual_approval",
                        title: "Manual Approval (Recommended)",
                        desc: "Every initial email and follow-up waits in your Approval Queue until you approve.",
                      },
                      {
                        value: "both",
                        title: "Hybrid (Manual + Authorized Auto)",
                        desc: "Automatically queue compliant drafts within your daily cap when explicitly authorized.",
                      },
                      {
                        value: "authorized_automatic",
                        title: "Authorized Automatic Sending",
                        desc: "Send policy-compliant drafts automatically within cap; revocable anytime in one click.",
                      },
                    ] as const
                  ).map((opt) => {
                    const checked = sendingMode === opt.value;
                    return (
                      <label
                        key={opt.value}
                        className={`flex items-start gap-2.5 rounded-[var(--radius-md)] border px-3.5 py-3 text-xs cursor-pointer transition-colors duration-150 ${
                          checked
                            ? "border-[var(--signal)] bg-[var(--signal-soft)]/50 ring-1 ring-[var(--signal-border)]"
                            : "border-[var(--border)] hover:bg-[var(--surface-subtle)]/50"
                        }`}
                      >
                        <input
                          type="radio"
                          name="sending_mode"
                          value={opt.value}
                          checked={checked}
                          onChange={() => setSendingMode(opt.value)}
                          className="accent-[var(--signal)] mt-0.5 shrink-0"
                        />
                        <span>
                          <strong className="text-[var(--ink)]">{opt.title}</strong>
                          <span className="block text-[var(--ink-muted)] mt-0.5">{opt.desc}</span>
                        </span>
                      </label>
                    );
                  })}
                </div>

                {sendingMode !== "manual_approval" && (
                  <div className="mt-3 rounded-[var(--radius-md)] border border-[var(--status-warn-border)] bg-[var(--status-warn-bg)]/50 p-3.5 space-y-2">
                    <div className="flex items-start gap-2 text-xs text-[var(--status-warn)]">
                      <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
                      <span>
                        Automatic sending applies strictly to verified contacts, enforces job/cooldown deduplication, and halts on reply, bounce, or revocation.
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-4">
                      <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink)] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={authorizeAutoImmediately}
                          onChange={(e) => setAuthorizeAutoImmediately(e.target.checked)}
                          className="accent-[var(--signal)]"
                        />
                        Explicitly authorize automatic sending now
                      </label>
                      <div className="flex items-center gap-2">
                        <FieldLabel htmlFor="auto-limit" className="mb-0">
                          Daily cap
                        </FieldLabel>
                        <Input
                          id="auto-limit"
                          type="number"
                          min={1}
                          max={200}
                          value={dailyLimit}
                          onChange={(e) => setDailyLimit(Number(e.target.value))}
                          className="w-24 h-9 tabular-nums"
                        />
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <div className="border-t border-[var(--border)] pt-4 space-y-3">
                <div>
                  <FieldLabel htmlFor="camp-resume">Target Resume Profile</FieldLabel>
                  <Select
                    id="camp-resume"
                    value={resumeId}
                    onChange={(e) => setResumeId(e.target.value ? Number(e.target.value) : "")}
                    className="h-10 max-w-md"
                  >
                    <option value="">Active user resume</option>
                    {resumes.map((r) => (
                      <option key={r.id} value={r.id}>
                        v{r.version} — {r.filename} {r.is_active ? "(active)" : ""}
                      </option>
                    ))}
                  </Select>
                </div>
                <label className="flex items-start gap-2.5 text-xs text-[var(--ink-secondary)] cursor-pointer leading-relaxed">
                  <input
                    type="checkbox"
                    checked={attachPdf}
                    onChange={(e) => setAttachPdf(e.target.checked)}
                    className="mt-0.5 accent-[var(--signal)] shrink-0"
                  />
                  <span>
                    Attach ResumeForge tailored <code className="font-mono">resume.clean.pdf</code> when ready for the target job
                  </span>
                </label>
              </div>
            </div>
          </Card>

          {/* Multi-Gmail Pool Selection */}
          <Card>
            <CardHeader
              title={
                <span className="inline-flex items-center gap-2">
                  <Mail className="w-4 h-4 text-[var(--signal)] shrink-0" aria-hidden="true" />
                  <span>
                    {loadingSetup && accounts.length === 0
                      ? "Sender Gmail Pool (loading…)"
                      : `Sender Gmail Pool (${poolAccounts.length} Gmail${poolAccounts.length === 1 ? "" : "s"} • ${poolDailyCap}/day capacity)`}
                  </span>
                </span>
              }
              description="Drafts and initial sends distribute round-robin by lowest 24h load; same-thread follow-ups stay pinned to each recipient's original Gmail"
              action={
                <div className="flex items-center gap-2">
                  {!loadingSetup && accounts.length === 0 ? (
                    <Link href="/settings" className="text-xs font-medium text-[var(--signal)] hover:underline">
                      Connect Gmail accounts →
                    </Link>
                  ) : null}
                  <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[11px] font-mono font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                    Step 02
                  </span>
                </div>
              }
            />
            <div className="p-6 space-y-4">
              <div
                role="group"
                aria-label="Sender pool selection mode"
                className="inline-flex rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]/75 p-1 text-xs"
              >
                <button
                  type="button"
                  aria-pressed={useAllActiveSenders}
                  onClick={() => setUseAllActiveSenders(true)}
                  className={`px-3 py-1.5 rounded-[var(--radius-sm)] font-medium transition-colors cursor-pointer ${
                    useAllActiveSenders
                      ? "bg-[var(--surface)] text-[var(--ink)] shadow-[var(--shadow-xs)]"
                      : "text-[var(--ink-secondary)] hover:text-[var(--ink)]"
                  }`}
                >
                  All active Gmails ({activeAccounts.length} auto-balanced)
                </button>
                <button
                  type="button"
                  aria-pressed={!useAllActiveSenders}
                  onClick={() => setUseAllActiveSenders(false)}
                  className={`px-3 py-1.5 rounded-[var(--radius-sm)] font-medium transition-colors cursor-pointer ${
                    !useAllActiveSenders
                      ? "bg-[var(--surface)] text-[var(--ink)] shadow-[var(--shadow-xs)]"
                      : "text-[var(--ink-secondary)] hover:text-[var(--ink)]"
                  }`}
                >
                  Choose specific accounts
                </button>
              </div>

              {accounts.length > 0 && (
                <div className="space-y-3 border-t border-[var(--border)] pt-3">
                  {!useAllActiveSenders && (
                    <div className="flex items-center gap-2 text-xs">
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        onClick={() => setSelectedAccountIds(activeAccounts.map((a) => a.id))}
                      >
                        Select all active ({activeAccounts.length})
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        onClick={() => setSelectedAccountIds([])}
                      >
                        Clear
                      </Button>
                    </div>
                  )}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {accounts.map((a) => {
                      const checked = useAllActiveSenders
                        ? a.status === "active"
                        : selectedAccountIds.includes(a.id);
                      return (
                        <label
                          key={a.id}
                          className={`flex items-center justify-between gap-2 rounded-[var(--radius-sm)] border px-3 py-2 text-xs transition-colors duration-150 ${
                            useAllActiveSenders ? "cursor-default" : "cursor-pointer"
                          } ${
                            checked
                              ? "border-[var(--signal)] bg-[var(--signal-soft)] text-[var(--ink)] font-medium"
                              : "border-[var(--border)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)]/50"
                          }`}
                        >
                          <span className="flex items-center gap-2 min-w-0">
                            <input
                              type="checkbox"
                              checked={checked}
                              disabled={useAllActiveSenders}
                              onChange={() => toggleAccount(a.id)}
                              className="accent-[var(--signal)] shrink-0"
                            />
                            <span className="truncate font-mono">{a.email_address}</span>
                          </span>
                          <span className="text-[11px] font-mono text-[var(--ink-muted)] shrink-0 tabular-nums">
                            {a.daily_send_limit}/d • {a.status}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          </Card>

          {/* Target Companies */}
          <Card>
            <CardHeader
              title={
                <span className="inline-flex items-center gap-2">
                  <Building2 className="w-4 h-4 text-[var(--signal)] shrink-0" aria-hidden="true" />
                  <span>Target Companies</span>
                </span>
              }
              description="Choose tracked companies whose open matching roles and verified employees participate"
              action={
                <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[11px] font-mono font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                  Step 03
                </span>
              }
            />
            <div className="p-6 space-y-4">
              <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={targetAllCompanies}
                  onChange={(e) => setTargetAllCompanies(e.target.checked)}
                  className="accent-[var(--signal)]"
                />
                Include ALL companies with qualifying jobs (&gt;= {minScore}% match) and verified contacts
              </label>

              {!targetAllCompanies && (
                <div className="space-y-3 border-t border-[var(--border)] pt-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div role="search" className="w-full sm:w-72">
                      <Input
                        type="search"
                        aria-label="Filter companies by name"
                        value={companySearch}
                        onChange={(e) => setCompanySearch(e.target.value)}
                        placeholder={`Search ${companies.length} companies…`}
                      />
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="text-[var(--ink-muted)] tabular-nums">
                        {selectedCompanies.length} selected • showing {filteredCompanies.length} of {companies.length}
                      </span>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          setSelectedCompanies((prev) =>
                            Array.from(
                              new Set([...prev, ...filteredCompanies.slice(0, 200).map((c) => c.id)])
                            )
                          )
                        }
                      >
                        Select matching
                      </Button>
                      {selectedCompanies.length > 0 && (
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={() => setSelectedCompanies([])}
                        >
                          Clear
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2 max-h-60 overflow-y-auto p-0.5">
                    {filteredCompanies.slice(0, 200).map((c) => (
                      <label
                        key={c.id}
                        className={`flex items-center gap-2 rounded-[var(--radius-sm)] border px-3 py-2 text-xs cursor-pointer transition-colors duration-150 ${
                          selectedCompanies.includes(c.id)
                            ? "border-[var(--signal)] bg-[var(--signal-soft)] text-[var(--ink)] font-medium"
                            : "border-[var(--border)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)]/50"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={selectedCompanies.includes(c.id)}
                          onChange={() => toggleCompany(c.id)}
                          className="accent-[var(--signal)] shrink-0"
                        />
                        <span className="truncate">{c.name}</span>
                      </label>
                    ))}
                    {filteredCompanies.length > 200 && (
                      <div className="col-span-full text-xs text-[var(--ink-muted)] px-1 py-1">
                        Showing first 200 matches — type in the search box to narrow down.
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          </Card>

          {/* Schedule & Follow-up Cadence */}
          <Card>
            <CardHeader
              title={
                <span className="inline-flex items-center gap-2">
                  <Calendar className="w-4 h-4 text-[var(--signal)] shrink-0" aria-hidden="true" />
                  <span>Matching Window &amp; Follow-ups</span>
                </span>
              }
              action={
                <span className="px-2 py-0.5 rounded bg-[var(--surface-subtle)] border border-[var(--border)] text-[11px] font-mono font-medium uppercase tracking-wider text-[var(--ink-muted)]">
                  Step 04
                </span>
              }
            />
            <div className="p-6 space-y-5">
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                <div>
                  <FieldLabel htmlFor="min-score">Min match %</FieldLabel>
                  <Input
                    id="min-score"
                    type="number"
                    min={0}
                    max={100}
                    step="any"
                    value={minScore}
                    onChange={(e) => setMinScore(Number(e.target.value))}
                    className="tabular-nums"
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="max-score">Max match %</FieldLabel>
                  <Input
                    id="max-score"
                    type="number"
                    min={0}
                    max={100}
                    step="any"
                    placeholder="No cap"
                    value={maxScore}
                    onChange={(e) => setMaxScore(e.target.value)}
                    className="tabular-nums"
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="job-age">Max job age (d)</FieldLabel>
                  <Input
                    id="job-age"
                    type="number"
                    min={1}
                    max={365}
                    value={maxJobAgeDays}
                    onChange={(e) => setMaxJobAgeDays(Number(e.target.value))}
                    className="tabular-nums"
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="wk-int">Discovery (d)</FieldLabel>
                  <Input
                    id="wk-int"
                    type="number"
                    min={1}
                    max={90}
                    value={weeklyIntervalDays}
                    onChange={(e) => setWeeklyIntervalDays(Number(e.target.value))}
                    className="tabular-nums"
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="life-days">Fixed expiry (d)</FieldLabel>
                  <Input
                    id="life-days"
                    type="number"
                    min={1}
                    max={365}
                    value={lifetimeDays}
                    onChange={(e) => setLifetimeDays(Number(e.target.value))}
                    className="tabular-nums"
                  />
                </div>
                <div>
                  <FieldLabel htmlFor="cool-days">Cooldown (d)</FieldLabel>
                  <Input
                    id="cool-days"
                    type="number"
                    min={0}
                    max={365}
                    value={cooldownDays}
                    onChange={(e) => setCooldownDays(Number(e.target.value))}
                    className="tabular-nums"
                  />
                </div>
              </div>

              <div className="space-y-2 border-t border-[var(--border)] pt-4">
                <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink)] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={followupEnabled}
                    onChange={(e) => setFollowupEnabled(e.target.checked)}
                    className="accent-[var(--signal)]"
                  />
                  Enable conditional same-thread follow-ups (stops on reply, bounce, unsubscribe, closed job, or expiry)
                </label>
                {followupEnabled && (
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pl-6 text-xs text-[var(--ink-secondary)]">
                    <label
                      className={`flex items-center gap-2 rounded-[var(--radius-md)] border px-3 py-2 cursor-pointer transition-colors ${
                        step1Enabled
                          ? "border-[var(--signal-border)] bg-[var(--signal-soft)]/60 text-[var(--ink)] font-medium"
                          : "border-[var(--border)] hover:bg-[var(--surface-subtle)]/50"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={step1Enabled}
                        onChange={(e) => setStep1Enabled(e.target.checked)}
                        className="accent-[var(--signal)]"
                      />
                      Day 7 gentle follow-up
                    </label>
                    <label
                      className={`flex items-center gap-2 rounded-[var(--radius-md)] border px-3 py-2 cursor-pointer transition-colors ${
                        step2Enabled
                          ? "border-[var(--signal-border)] bg-[var(--signal-soft)]/60 text-[var(--ink)] font-medium"
                          : "border-[var(--border)] hover:bg-[var(--surface-subtle)]/50"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={step2Enabled}
                        onChange={(e) => setStep2Enabled(e.target.checked)}
                        className="accent-[var(--signal)]"
                      />
                      Day 14 follow-up
                    </label>
                    <label
                      className={`flex items-center gap-2 rounded-[var(--radius-md)] border px-3 py-2 cursor-pointer transition-colors ${
                        step3Enabled
                          ? "border-[var(--signal-border)] bg-[var(--signal-soft)]/60 text-[var(--ink)] font-medium"
                          : "border-[var(--border)] hover:bg-[var(--surface-subtle)]/50"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={step3Enabled}
                        onChange={(e) => setStep3Enabled(e.target.checked)}
                        className="accent-[var(--signal)]"
                      />
                      Day 21 final nudge
                    </label>
                  </div>
                )}
              </div>

              {(osTemplates.length > 0 || osSequences.length > 0) && (
                <div className="space-y-3 border-t border-[var(--border)] pt-4">
                  <div className="text-xs font-medium text-[var(--ink)]">
                    OpenSearch Sequence &amp; Subject Template (optional)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <FieldLabel htmlFor="os-tpl">Template (`templates-v1`)</FieldLabel>
                      <Select
                        id="os-tpl"
                        value={selectedTemplateId}
                        onChange={(e) => {
                          const tid = e.target.value;
                          setSelectedTemplateId(tid);
                          const hit = osTemplates.find((t) => t.id === tid);
                          if (hit?.subject) setCustomTemplateSubject(hit.subject);
                        }}
                        className="h-9 text-xs"
                      >
                        <option value="">Default grounded referral subject</option>
                        {osTemplates.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name} {t.subject ? `— ${t.subject}` : ""}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div>
                      <FieldLabel htmlFor="os-seq">Sequence (`sequences-v1`)</FieldLabel>
                      <Select
                        id="os-seq"
                        value={selectedSequenceId}
                        onChange={async (e) => {
                          const sid = e.target.value;
                          setSelectedSequenceId(sid);
                          if (!sid) {
                            setSequenceDetail(null);
                            return;
                          }
                          try {
                            const detail = await outreachApi.getOpenSearchSequenceDetail(sid);
                            setSequenceDetail(detail);
                            const firstSubj = detail.steps.find((s) => s.subject)?.subject;
                            if (firstSubj && !customTemplateSubject) {
                              setCustomTemplateSubject(firstSubj);
                            }
                          } catch {
                            setSequenceDetail(null);
                          }
                        }}
                        className="h-9 text-xs"
                      >
                        <option value="">Standard 3-step Day 7 / 14 / 21</option>
                        {osSequences.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name} ({s.status})
                          </option>
                        ))}
                      </Select>
                    </div>
                  </div>
                  <div>
                    <FieldLabel htmlFor="tpl-subj">Subject template (supports {"{{.JobTitle}}"}, {"{{.JobCompany}}"})</FieldLabel>
                    <Input
                      id="tpl-subj"
                      value={customTemplateSubject}
                      onChange={(e) => setCustomTemplateSubject(e.target.value)}
                      placeholder="Referral request — {{.JobTitle}} at {{.JobCompany}}"
                      className="h-9 text-xs font-mono"
                    />
                  </div>
                  {sequenceDetail && sequenceDetail.steps.length > 0 && (
                    <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)]/50 p-3 space-y-1.5 text-[11px]">
                      <div className="font-medium text-[var(--ink)]">
                        Imported Steps ({sequenceDetail.steps.length})
                      </div>
                      {sequenceDetail.steps.map((st) => (
                        <div key={st.id || st.step_order} className="text-[var(--ink-secondary)] font-mono">
                          Step {st.step_order}: +{st.delay_days}d ({st.condition}) → {st.template_name || st.template_id || "default"}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </Card>
        </div>

        {/* Sticky Live Campaign Brief Rail */}
        <aside className="lg:sticky lg:top-20 space-y-4">
          <Card>
            <CardHeader
              title="Campaign Brief"
              description="Live configuration summary"
              action={<StatusPill status="draft" label="Draft" />}
            />
            <div className="p-5 space-y-4 text-xs">
              <div className="space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[var(--ink-muted)]">Workflow</span>
                  <span className="font-medium text-[var(--ink)] capitalize text-right">
                    {campaignType.replaceAll("_", " ")}
                  </span>
                </div>
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[var(--ink-muted)]">Safety Gate</span>
                  <span className="font-medium text-[var(--ink)] text-right">
                    {sendingMode === "manual_approval"
                      ? "Human approval"
                      : authorizeAutoImmediately
                        ? `Auto (${dailyLimit}/d)`
                        : "Auto paused until auth"}
                  </span>
                </div>
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[var(--ink-muted)] inline-flex items-center gap-1">
                    <Mail className="w-3.5 h-3.5" aria-hidden="true" />
                    Sender Pool
                  </span>
                  <span className="font-mono font-medium text-[var(--signal)] text-right tabular-nums">
                    {poolAccounts.length} Gmail{poolAccounts.length === 1 ? "" : "s"} ({poolDailyCap}/d)
                  </span>
                </div>
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[var(--ink-muted)] inline-flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" aria-hidden="true" />
                    Targeting
                  </span>
                  <span className="font-medium text-[var(--ink)] text-right tabular-nums">
                    {targetAllCompanies
                      ? maxScore.trim() !== ""
                        ? `All matching (${minScore}–${maxScore}%)`
                        : `All matching (≥${minScore}%)`
                      : `${selectedCompanies.length} compan${selectedCompanies.length === 1 ? "y" : "ies"}`}
                  </span>
                </div>
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[var(--ink-muted)] inline-flex items-center gap-1">
                    <Calendar className="w-3.5 h-3.5" aria-hidden="true" />
                    Window
                  </span>
                  <span className="font-mono text-[var(--ink)] text-right tabular-nums">
                    {lifetimeDays}d fixed • every {weeklyIntervalDays}d
                  </span>
                </div>
              </div>

              <div className="border-t border-[var(--border)] pt-4 space-y-3">
                <label className="flex items-start gap-2 text-xs font-medium text-[var(--ink)] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={activateImmediately}
                    onChange={(e) => setActivateImmediately(e.target.checked)}
                    className="accent-[var(--signal)] mt-0.5 shrink-0"
                  />
                  <span>Activate campaign and run Week 1 discovery immediately</span>
                </label>

                <Button type="submit" variant="primary" disabled={submitting} className="w-full justify-center">
                  <Send className="w-4 h-4" aria-hidden="true" />
                  {submitting ? "Creating campaign…" : "Create Campaign"}
                </Button>
              </div>
            </div>
          </Card>
        </aside>
      </form>
    </AppShell>
  );
}
