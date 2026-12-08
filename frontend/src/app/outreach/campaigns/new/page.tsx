"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, Send, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import {
  Button,
  Card,
  CardHeader,
  FieldLabel,
  Input,
  Select,
  StatusBanner,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { ApiError, apiFetch } from "@/lib/api";
import { mailApi, outreachApi } from "@/lib/outreach-api";
import type {
  EmailAccount,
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

  const [accountId, setAccountId] = useState<number | "">("");
  const [resumeId, setResumeId] = useState<number | "">("");
  const [attachPdf, setAttachPdf] = useState(false);

  const [selectedCompanies, setSelectedCompanies] = useState<number[]>([]);
  const [targetAllCompanies, setTargetAllCompanies] = useState(false);

  const [minScore, setMinScore] = useState(65);
  const [maxJobAgeDays, setMaxJobAgeDays] = useState(30);
  const [weeklyIntervalDays, setWeeklyIntervalDays] = useState(7);
  const [lifetimeDays, setLifetimeDays] = useState(30);
  const [cooldownDays, setCooldownDays] = useState(30);

  const [followupEnabled, setFollowupEnabled] = useState(true);
  const [step1Enabled, setStep1Enabled] = useState(true);
  const [step2Enabled, setStep2Enabled] = useState(true);
  const [step3Enabled, setStep3Enabled] = useState(false);

  const [activateImmediately, setActivateImmediately] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const cidParam = Number(sp.get("companyId"));
    if (Number.isFinite(cidParam) && cidParam > 0) {
      setSelectedCompanies([cidParam]);
    }

    Promise.all([
      mailApi.listAccounts().catch(() => []),
      apiFetch<Company[]>("/api/v1/companies").catch(() => []),
      apiFetch<ResumeProfileOption[]>("/api/v1/resume/versions").catch(() => []),
    ]).then(([accts, comps, rps]) => {
      setAccounts(accts);
      if (accts.length > 0) setAccountId(accts[0].id);
      setCompanies(comps);
      setResumes(rps);
      const activeRes = rps.find((r) => r.is_active) || rps[0];
      if (activeRes) setResumeId(activeRes.id);
    });
  }, []);

  function toggleCompany(cid: number) {
    setSelectedCompanies((prev) =>
      prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid]
    );
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const camp = await outreachApi.createCampaign({
        name: name.trim(),
        campaign_type: campaignType,
        objective: objective.trim(),
        sending_mode: sendingMode,
        sender_email_account_id: accountId === "" ? null : accountId,
        resume_profile_id: resumeId === "" ? null : resumeId,
        attach_tailored_pdf: attachPdf,
        minimum_match_score: minScore,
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
      subtitle="Configure verified-employee targeting, match rules, approval gates, and conditional follow-ups"
      actions={
        <Link href="/outreach/campaigns" className={buttonClasses("secondary", "sm")}>
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to campaigns
        </Link>
      }
    >
      {error && (
        <StatusBanner tone="danger" className="mb-5">
          {error}
        </StatusBanner>
      )}

      <form onSubmit={handleSubmit} className="space-y-6 max-w-4xl">
        <Card>
          <CardHeader title="1. Campaign Identity & Sending Mode" />
          <div className="p-6 space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="mwg-field">
                <FieldLabel htmlFor="camp-name">Campaign name</FieldLabel>
                <Input
                  id="camp-name"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </div>
              <div>
                <FieldLabel htmlFor="camp-type">Campaign workflow</FieldLabel>
                <Select
                  id="camp-type"
                  value={campaignType}
                  onChange={(e) => setCampaignType(e.target.value as OutreachCampaignType)}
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
                  placeholder="Describe the goal and context for these outreach messages..."
                />
              </div>
            )}

            <fieldset className="space-y-2.5 rounded-[var(--radius-md)] border border-[var(--border)] p-4">
              <legend className="text-xs font-semibold px-1 text-[var(--ink)]">
                Delivery & Authorization Mode
              </legend>
              {(
                [
                  {
                    value: "manual_approval",
                    title: "Manual Approval (Recommended default)",
                    desc: "Every initial email and follow-up waits in your Approval Queue until you review and approve.",
                  },
                  {
                    value: "both",
                    title: "Hybrid (Both Manual + Authorized Auto)",
                    desc: "Allow automatic sending for compliant drafts when explicitly authorized, while manual edits stay human-gated.",
                  },
                  {
                    value: "authorized_automatic",
                    title: "Authorized Automatic Sending",
                    desc: "Automatically queue & send compliant drafts within your daily cap. Can be revoked in one click anytime.",
                  },
                ] as const
              ).map((opt) => (
                <label key={opt.value} className="flex items-start gap-2.5 text-xs cursor-pointer">
                  <input
                    type="radio"
                    name="sending_mode"
                    value={opt.value}
                    checked={sendingMode === opt.value}
                    onChange={() => setSendingMode(opt.value)}
                    className="accent-[var(--signal)] mt-0.5"
                  />
                  <span>
                    <strong className="text-[var(--ink)]">{opt.title}</strong>
                    <span className="block text-[var(--ink-muted)]">{opt.desc}</span>
                  </span>
                </label>
              ))}

              {sendingMode !== "manual_approval" && (
                <div className="mt-3 pt-3 border-t border-[var(--border)] space-y-2">
                  <div className="flex items-start gap-2 text-xs text-[var(--status-warn)]">
                    <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>
                      Automatic sending applies strictly to verified contacts, never sends twice for the same job/cooldown, and halts instantly upon reply, bounce, or revocation.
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
                      <FieldLabel htmlFor="auto-limit">Daily cap</FieldLabel>
                      <Input
                        id="auto-limit"
                        type="number"
                        min={1}
                        max={200}
                        value={dailyLimit}
                        onChange={(e) => setDailyLimit(Number(e.target.value))}
                        className="w-24 tabular-nums"
                      />
                    </div>
                  </div>
                </div>
              )}
            </fieldset>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <FieldLabel htmlFor="camp-sender">Sender Gmail account</FieldLabel>
                <Select
                  id="camp-sender"
                  value={accountId}
                  onChange={(e) => setAccountId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">Auto-select active Gmail</option>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.email_address} ({a.status})
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="camp-resume">Target Resume Profile</FieldLabel>
                <Select
                  id="camp-resume"
                  value={resumeId}
                  onChange={(e) => setResumeId(e.target.value ? Number(e.target.value) : "")}
                >
                  <option value="">Active user resume</option>
                  {resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      v{r.version} — {r.filename} {r.is_active ? "(active)" : ""}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] cursor-pointer">
              <input
                type="checkbox"
                checked={attachPdf}
                onChange={(e) => setAttachPdf(e.target.checked)}
                className="accent-[var(--signal)]"
              />
              Attach ResumeForge tailored <code className="font-mono">resume.clean.pdf</code> when a ready tailored run exists for the target job
            </label>
          </div>
        </Card>

        <Card>
          <CardHeader title="2. Target Companies" description="Select companies whose verified contacts and matching jobs participate in this campaign" />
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
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2 max-h-56 overflow-y-auto p-1">
                {companies.map((c) => (
                  <label
                    key={c.id}
                    className={`flex items-center gap-2 rounded-[var(--radius-sm)] border px-3 py-2 text-xs cursor-pointer ${
                      selectedCompanies.includes(c.id)
                        ? "border-[var(--signal)] bg-[var(--signal-soft)] text-[var(--ink)] font-medium"
                        : "border-[var(--border)] text-[var(--ink-secondary)]"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={selectedCompanies.includes(c.id)}
                      onChange={() => toggleCompany(c.id)}
                      className="accent-[var(--signal)]"
                    />
                    <span className="truncate">{c.name}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader title="3. Schedule, Matching Window & Follow-ups" />
          <div className="p-6 space-y-5">
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
              <div>
                <FieldLabel htmlFor="min-score">Min match %</FieldLabel>
                <Input
                  id="min-score"
                  type="number"
                  min={0}
                  max={100}
                  step={1}
                  value={minScore}
                  onChange={(e) => setMinScore(Number(e.target.value))}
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
                <FieldLabel htmlFor="wk-int">Discovery cadence (d)</FieldLabel>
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
                Enable conditional follow-ups in the same email thread (automatically stops on reply, bounce, unsubscribe, job closure, or Day 30 expiry)
              </label>
              {followupEnabled && (
                <div className="flex flex-wrap gap-4 pl-6 text-xs text-[var(--ink-secondary)]">
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={step1Enabled}
                      onChange={(e) => setStep1Enabled(e.target.checked)}
                      className="accent-[var(--signal)]"
                    />
                    Day 7 gentle follow-up
                  </label>
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={step2Enabled}
                      onChange={(e) => setStep2Enabled(e.target.checked)}
                      className="accent-[var(--signal)]"
                    />
                    Day 14 follow-up
                  </label>
                  <label className="flex items-center gap-1.5 cursor-pointer">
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

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[var(--border)] pt-4">
              <label className="flex items-center gap-2 text-xs font-medium text-[var(--ink)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={activateImmediately}
                  onChange={(e) => setActivateImmediately(e.target.checked)}
                  className="accent-[var(--signal)]"
                />
                Activate campaign and run Week 1 discovery immediately
              </label>

              <Button type="submit" variant="primary" disabled={submitting}>
                <Send className="w-4 h-4" />
                {submitting ? "Creating campaign…" : "Create Campaign"}
              </Button>
            </div>
          </div>
        </Card>
      </form>
    </AppShell>
  );
}
