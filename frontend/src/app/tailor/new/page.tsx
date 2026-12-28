"use client";

import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Briefcase,
  CheckCircle2,
  ExternalLink,
  FileText,
  Play,
  Search,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/shell/AppShell";
import { ScoreBar } from "@/components/ui/ScoreBar";
import { ScoreBadge } from "@/components/ui/ScoreBadge";
import { SegmentedTabs } from "@/components/ui/overlays";
import {
  Button,
  Card,
  CardHeader,
  FieldLabel,
  Input,
  Select,
  Skeleton,
  StatusBanner,
  Textarea,
  buttonClasses,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { forgeApi } from "@/lib/forge-api";
import type {
  ClarificationAnswer,
  ClarificationQuestion,
  ForgeHealthResponse,
  JobAnalysis,
  MatchPlan,
  ThreeScoreReport,
  VerifiedCareerProfile,
} from "@/lib/forge-types";
import type { JobDetail, JobListItem } from "@/lib/types";

function arrayBufferToBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function buildScrapedJDText(job: JobDetail): string {
  const base = (job.description || "").trim();
  const meta: string[] = [];
  if (job.locations?.length) meta.push(`Location: ${job.locations.join(", ")}`);
  if (job.work_mode && job.work_mode !== "unknown") meta.push(`Work mode: ${job.work_mode}`);
  if (job.experience_text) meta.push(`Experience: ${job.experience_text}`);
  if (job.required_skills?.length) meta.push(`Required skills: ${job.required_skills.join(", ")}`);
  if (job.preferred_skills?.length) meta.push(`Preferred skills: ${job.preferred_skills.join(", ")}`);
  if (!base) return meta.join("\n");
  if (meta.length > 0 && job.required_skills?.length && !base.includes("Required skills:")) {
    return `${base}\n\n${meta.join("\n")}`;
  }
  return base;
}

function NewTailoringInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialJobIdParam = searchParams.get("jobId");
  const initialJobId =
    initialJobIdParam && Number.isFinite(Number(initialJobIdParam))
      ? Number(initialJobIdParam)
      : null;

  const [profiles, setProfiles] = useState<VerifiedCareerProfile[]>([]);
  const [health, setHealth] = useState<ForgeHealthResponse | null>(null);
  const [profileId, setProfileId] = useState("");
  const [candidateName, setCandidateName] = useState("");
  const [uploadedResume, setUploadedResume] = useState<{
    name: string;
    base64: string;
    sizeKB: number;
  } | null>(null);

  // Scraped-job picker state
  const [selectedJobId, setSelectedJobId] = useState<number | null>(initialJobId);
  const [selectedJobDetail, setSelectedJobDetail] = useState<JobDetail | null>(null);
  const [scrapedJobs, setScrapedJobs] = useState<JobListItem[]>([]);
  const [loadingJobs, setLoadingJobs] = useState(false);
  const [jobScope, setJobScope] = useState<"high" | "all">("high");
  const [jobSearch, setJobSearch] = useState("");

  const [company, setCompany] = useState("");
  const [title, setTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [rawJD, setRawJD] = useState("");
  const [model, setModel] = useState("");
  const [useMock, setUseMock] = useState(false);

  const [loadingInit, setLoadingInit] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [prefillBanner, setPrefillBanner] = useState<string | null>(null);

  const [preview, setPreview] = useState<{
    analysis: JobAnalysis;
    match_plan: MatchPlan;
    baseline_score: ThreeScoreReport;
    questions: ClarificationQuestion[];
    model_used: string;
  } | null>(null);
  const [answers, setAnswers] = useState<Record<string, ClarificationAnswer>>({});

  const loadScrapedJobDetail = useCallback(async (jobId: number) => {
    setError(null);
    try {
      const job = await apiFetch<JobDetail>(`/api/v1/jobs/${jobId}`);
      setSelectedJobId(job.id);
      setSelectedJobDetail(job);
      setCompany(job.company_name || "");
      setTitle(job.title || "");
      setSourceUrl(job.apply_url || job.job_url || "");
      setRawJD(buildScrapedJDText(job));
      setPreview(null);
      setAnswers({});
      const scoreText =
        job.latest_match?.total_score != null
          ? ` (${job.latest_match.total_score.toFixed(1)}% match)`
          : "";
      setPrefillBanner(
        `Loaded scraped job #${job.id}: ${job.title} at ${job.company_name}${scoreText}`
      );
    } catch {
      setError(`Could not load scraped job #${jobId}.`);
    }
  }, []);

  const fetchScrapedJobs = useCallback(async (scope: "high" | "all", search: string) => {
    setLoadingJobs(true);
    try {
      const sp = new URLSearchParams({
        status: "open",
        sort_by: "score",
        sort_dir: "desc",
        limit: "50",
      });
      if (scope === "high") {
        sp.set("location_eligibility", "eligible");
        sp.set("min_score", "65");
      }
      if (search.trim()) {
        sp.set("q", search.trim());
      }
      const res = await apiFetch<{ total: number; items: JobListItem[] }>(
        `/api/v1/jobs?${sp.toString()}`
      );
      setScrapedJobs(res.items ?? []);
    } catch {
      setScrapedJobs([]);
    } finally {
      setLoadingJobs(false);
    }
  }, []);

  useEffect(() => {
    const tasks: Promise<unknown>[] = [
      forgeApi.listProfiles().then((profList) => {
        setProfiles(profList);
        if (profList.length > 0) {
          const active = profList.find((p) => p.is_active) ?? profList[0];
          setProfileId(active.id);
          if (active.basics.name?.trim()) {
            setCandidateName(active.basics.name.trim());
          }
        }
      }),
      forgeApi.health().then((h) => {
        setHealth(h);
        if (h.default_model) setModel(h.default_model);
      }),
    ];

    if (initialJobId) {
      tasks.push(loadScrapedJobDetail(initialJobId));
    }

    Promise.all(tasks)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoadingInit(false));
  }, [initialJobId, loadScrapedJobDetail]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void fetchScrapedJobs(jobScope, jobSearch);
    }, 200);
    return () => window.clearTimeout(timer);
  }, [jobScope, jobSearch, fetchScrapedJobs]);

  function clearScrapedJob() {
    setSelectedJobId(null);
    setSelectedJobDetail(null);
    setPrefillBanner(null);
    setPreview(null);
    setAnswers({});
  }

  function loadSampleJD() {
    clearScrapedJob();
    setCompany("RazorEdge FinTech");
    setTitle("Software Development Engineer II - Backend Platform");
    setRawJD(
      "About the Role:\nWe are hiring an SDE II to design, scale, and operate high-throughput payment and settlement backend services.\n\nRequired Qualifications:\n- 3+ years of backend software engineering experience in Python or Go.\n- Strong production ownership of relational databases (PostgreSQL) and distributed caching (Redis).\n- Hands-on experience building event-driven streaming pipelines using Apache Kafka.\n- Experience operating containerized microservices in Kubernetes and Docker with observability (Prometheus/Grafana).\n\nPreferred Qualifications:\n- Experience with gRPC service contracts and AWS infrastructure."
    );
    toast.info("Loaded sample backend JD.");
  }

  async function handleResumeUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    const buf = await file.arrayBuffer();
    setUploadedResume({
      name: file.name,
      base64: arrayBufferToBase64(buf),
      sizeKB: Math.max(1, Math.round(buf.byteLength / 1024)),
    });
    setPreview(null);
  }

  async function handleJDFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setRawJD(text);
  }

  function buildPayload() {
    return {
      profile_id: uploadedResume ? undefined : profileId || undefined,
      job_posting_id: selectedJobId,
      candidate_name: candidateName.trim() || undefined,
      resume_filename: uploadedResume?.name,
      resume_base64: uploadedResume?.base64,
      company: company.trim() || undefined,
      title: title.trim() || undefined,
      source_url: sourceUrl.trim() || undefined,
      raw_jd: rawJD,
      model: model || undefined,
      use_mock: useMock,
    };
  }

  async function handlePreviewEval(e: React.FormEvent) {
    e.preventDefault();
    if (!uploadedResume && !profileId) {
      setError("Upload a resume PDF/DOCX/TXT or select a saved verified profile first.");
      return;
    }
    if (!selectedJobId && rawJD.trim().length < 20) {
      setError("Pick a scraped job or paste a complete job description (at least 20 characters).");
      return;
    }
    setAnalyzing(true);
    setError(null);
    try {
      const res = await forgeApi.previewEval(buildPayload());
      const qs = res.initial_eval.clarification_questions ?? [];
      setPreview({
        analysis: res.analysis,
        match_plan: res.match_plan,
        baseline_score: res.baseline_score,
        questions: qs,
        model_used: res.model_used,
      });
      const initAnswers: Record<string, ClarificationAnswer> = {};
      for (const q of qs) {
        initAnswers[q.id] = {
          question_id: q.id,
          has_experience: false,
          target_entry_id: q.target_entry_id ?? "",
          confirmed_bullet: "",
          confirmed_skills: q.related_skills ?? [],
        };
      }
      setAnswers(initAnswers);
      toast.success("Baseline evaluation complete.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview evaluation failed");
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleStartRun() {
    if (!uploadedResume && !profileId) {
      setError("Upload a resume or select a saved verified profile first.");
      return;
    }
    if (!selectedJobId && rawJD.trim().length < 20) {
      setError("Pick a scraped job or paste a complete job description (at least 20 characters).");
      return;
    }
    setStarting(true);
    setError(null);
    try {
      const clarification_answers = Object.values(answers);
      const started = await forgeApi.startRun({
        ...buildPayload(),
        clarification_answers,
      });
      router.push(`/tailor/runs/${encodeURIComponent(started.run_id)}/thinking`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start tailoring run");
      setStarting(false);
    }
  }

  const scrapedDescShort =
    selectedJobDetail !== null && (selectedJobDetail.description || "").trim().length < 100;

  return (
    <AppShell
      title="New tailoring"
      subtitle="Pick a 65%+ scraped job or paste a JD, clarify real experience via Loop B, and generate a grounded tailored resume"
      actions={
        <Button variant="secondary" size="sm" onClick={loadSampleJD}>
          <FileText className="w-3.5 h-3.5" />
          Load sample JD
        </Button>
      }
    >
      {prefillBanner && (
        <StatusBanner tone="info" className="mb-4">
          {prefillBanner}
        </StatusBanner>
      )}
      {error && (
        <StatusBanner tone="danger" className="mb-4">
          {error}
        </StatusBanner>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        <Card className="lg:col-span-2">
          <CardHeader
            title="1. Source profile & target job description"
            description="Every tailored bullet is strictly grounded to your verified profile"
            action={
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--signal-soft)] border border-[var(--signal-border)] font-mono text-[10px] tracking-wider text-[var(--signal)]">
                  /tailor/new
                </span>
                <span className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-[10px] tracking-wider uppercase text-[var(--ink-muted)]">
                  Grounded Mode
                </span>
              </div>
            }
          />
          <form onSubmit={handlePreviewEval} className="p-6 space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <FieldLabel htmlFor="forge-profile" className="mb-0 whitespace-nowrap">
                    Verified career profile
                  </FieldLabel>
                  {profiles.length === 0 && (
                    <Link
                      href="/resume"
                      className="text-xs text-[var(--signal)] hover:underline whitespace-nowrap"
                    >
                      Import on Resume Profile
                    </Link>
                  )}
                </div>
                <Select
                  id="forge-profile"
                  value={profileId}
                  onChange={(e) => {
                    setProfileId(e.target.value);
                    const found = profiles.find((p) => p.id === e.target.value);
                    if (found?.basics.name) setCandidateName(found.basics.name);
                  }}
                  disabled={loadingInit || Boolean(uploadedResume)}
                >
                  {profiles.length === 0 ? (
                    <option value="">No saved profiles — upload a resume below</option>
                  ) : (
                    profiles.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.basics.name || p.id} (v{p.version}){p.is_active ? " • Active" : ""}
                      </option>
                    ))
                  )}
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="forge-name">Candidate name</FieldLabel>
                <Input
                  id="forge-name"
                  value={candidateName}
                  onChange={(e) => setCandidateName(e.target.value)}
                  placeholder="Full name for LaTeX header"
                />
              </div>
            </div>

            <div className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] p-4 bg-[var(--surface-subtle)]/50 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-8 h-8 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] flex items-center justify-center shrink-0 text-[var(--ink-muted)]">
                  <FileText className="w-4 h-4" aria-hidden="true" />
                </div>
                <div className="text-xs text-[var(--ink-secondary)] min-w-0">
                  {uploadedResume ? (
                    <span className="font-medium text-[var(--ink)]">
                      Uploaded: {uploadedResume.name} ({uploadedResume.sizeKB} KB)
                    </span>
                  ) : (
                    <>
                      <div className="font-medium text-[var(--ink)]">Upload or replace source resume</div>
                      <div className="text-[11px] text-[var(--ink-muted)]">Supports .pdf, .docx, .txt (max 10 MB)</div>
                    </>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2">
                {uploadedResume && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setUploadedResume(null)}
                  >
                    <X className="w-3.5 h-3.5" />
                    Clear
                  </Button>
                )}
                <label className={buttonClasses("secondary", "sm")}>
                  <Upload className="w-3.5 h-3.5" />
                  Upload resume
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt,.md"
                    className="hidden"
                    onChange={handleResumeUpload}
                  />
                </label>
              </div>
            </div>

            {/* Searchable Scraped Jobs Picker */}
            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]/40 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="inline-flex items-center gap-2 text-xs font-semibold text-[var(--ink)]">
                  <Briefcase className="w-3.5 h-3.5 text-[var(--signal)]" />
                  Pick from scraped InfraHireJobs listings
                </div>
                <div className="flex items-center gap-2">
                  <SegmentedTabs
                    ariaLabel="Scraped job match filter"
                    value={jobScope}
                    onChange={setJobScope}
                    options={[
                      { value: "high", label: "≥ 65% Matched" },
                      { value: "all", label: "All Open Jobs" },
                    ]}
                  />
                  {selectedJobId && (
                    <Button type="button" variant="ghost" size="sm" onClick={clearScrapedJob}>
                      <X className="w-3.5 h-3.5" />
                      Clear
                    </Button>
                  )}
                </div>
              </div>

              <div className="relative">
                <Search className="w-3.5 h-3.5 text-[var(--ink-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <Input
                  aria-label="Filter scraped jobs"
                  value={jobSearch}
                  onChange={(e) => setJobSearch(e.target.value)}
                  placeholder="Filter scraped jobs by title, company, or location..."
                  className="pl-8 text-xs"
                />
              </div>

              <div className="max-h-52 overflow-y-auto rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] divide-y divide-[var(--border)]">
                {loadingJobs ? (
                  <div className="p-3 space-y-2">
                    <Skeleton className="h-10 w-full" />
                    <Skeleton className="h-10 w-full" />
                    <Skeleton className="h-10 w-full" />
                  </div>
                ) : scrapedJobs.length === 0 ? (
                  <div className="p-4 text-xs text-[var(--ink-muted)] text-center">
                    {jobScope === "high"
                      ? "No ≥ 65% matched jobs found. Switch to All Open Jobs or paste a JD below."
                      : "No open scraped jobs found."}
                  </div>
                ) : (
                  scrapedJobs.map((j) => {
                    const isPicked = selectedJobId === j.id;
                    return (
                      <button
                        key={j.id}
                        type="button"
                        onClick={() => void loadScrapedJobDetail(j.id)}
                        className={`w-full text-left px-3 py-2.5 flex items-center justify-between gap-3 text-xs transition-colors cursor-pointer ${
                          isPicked
                            ? "bg-[var(--signal-soft)] border-l-2 border-l-[var(--signal)]"
                            : "hover:bg-[var(--surface-subtle)]/70"
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0 flex-1">
                          <div className="shrink-0">
                            <ScoreBadge score={j.latest_score} />
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="font-medium text-[var(--ink)] truncate">
                              {j.title} <span className="text-[var(--ink-muted)] font-normal">• {j.company_name}</span>
                            </div>
                            {j.latest_tailoring_run && (
                              <div className="text-[11px] text-[var(--ink-muted)] truncate mt-0.5">
                                Tailored ({j.latest_tailoring_run.run_status})
                              </div>
                            )}
                          </div>
                        </div>
                        <div className="shrink-0 text-[11px] text-[var(--ink-muted)] truncate max-w-[140px]">
                          {j.locations?.[0] || "Remote / Flexible"}
                        </div>
                      </button>
                    );
                  })
                )}
              </div>

              {selectedJobDetail && (
                <div className="rounded-[var(--radius-md)] border border-[var(--signal-border)] bg-[var(--surface)] p-3.5 space-y-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <ScoreBadge score={selectedJobDetail.latest_match?.total_score ?? null} />
                      <span className="font-semibold text-[var(--ink)] truncate">
                        {selectedJobDetail.company_name} — {selectedJobDetail.title}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Link
                        href={`/jobs/${selectedJobDetail.id}`}
                        className="text-[var(--signal)] hover:underline"
                      >
                        Job #{selectedJobDetail.id}
                      </Link>
                      {(selectedJobDetail.apply_url || selectedJobDetail.job_url) && (
                        <a
                          href={selectedJobDetail.apply_url || selectedJobDetail.job_url || "#"}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[var(--signal)] hover:underline"
                        >
                          Apply
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>
                  <div className="text-[var(--ink-muted)]">
                    {(selectedJobDetail.locations || []).join(", ") || "Location unknown"} •{" "}
                    {selectedJobDetail.work_mode}
                    {selectedJobDetail.experience_text
                      ? ` • ${selectedJobDetail.experience_text}`
                      : ""}
                  </div>
                  {selectedJobDetail.latest_match && (
                    <div className="space-y-1.5 pt-1 border-t border-[var(--border)]">
                      {selectedJobDetail.latest_match.matched_skills_json.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[11px] text-[var(--ink-muted)] font-medium mr-0.5">
                            Matched:
                          </span>
                          {selectedJobDetail.latest_match.matched_skills_json.slice(0, 8).map((s) => (
                            <span
                              key={s}
                              className="px-1.5 py-0.5 rounded bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)]"
                            >
                              {s}
                            </span>
                          ))}
                        </div>
                      )}
                      {selectedJobDetail.latest_match.missing_skills_json.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[11px] text-[var(--ink-muted)] font-medium mr-0.5">
                            Missing:
                          </span>
                          {selectedJobDetail.latest_match.missing_skills_json.slice(0, 6).map((s) => (
                            <span
                              key={s}
                              className="px-1.5 py-0.5 rounded bg-[var(--status-warn-bg)] text-[var(--status-warn)] border border-[var(--status-warn-border)]"
                            >
                              {s}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                  {selectedJobDetail.latest_match &&
                    selectedJobDetail.latest_match.mandatory_blockers_json.length > 0 && (
                      <div className="text-[var(--status-danger)]">
                        Blockers:{" "}
                        {selectedJobDetail.latest_match.mandatory_blockers_json.join("; ")}
                      </div>
                    )}
                  {scrapedDescShort && (
                    <div className="text-[var(--status-warn)]">
                      Scraped description is short — verify or paste the complete JD below before
                      tailoring.
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <FieldLabel htmlFor="forge-company">Company</FieldLabel>
                <Input
                  id="forge-company"
                  value={company}
                  onChange={(e) => setCompany(e.target.value)}
                  placeholder="e.g. NVIDIA"
                />
              </div>
              <div>
                <FieldLabel htmlFor="forge-title">Role title</FieldLabel>
                <Input
                  id="forge-title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Senior Backend Engineer"
                />
              </div>
              <div>
                <FieldLabel htmlFor="forge-url">Job URL (optional)</FieldLabel>
                <Input
                  id="forge-url"
                  value={sourceUrl}
                  onChange={(e) => setSourceUrl(e.target.value)}
                  placeholder="https://..."
                />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <FieldLabel htmlFor="forge-jd" className="mb-0">
                  Job description
                </FieldLabel>
                <label className="text-xs text-[var(--signal)] hover:underline cursor-pointer">
                  Load .txt/.md file
                  <input
                    type="file"
                    accept=".txt,.md"
                    className="hidden"
                    onChange={handleJDFile}
                  />
                </label>
              </div>
              <Textarea
                id="forge-jd"
                rows={9}
                value={rawJD}
                onChange={(e) => setRawJD(e.target.value)}
                placeholder="Select a scraped job above or paste the full job description here..."
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-end">
              <div>
                <FieldLabel htmlFor="forge-model">LLM model</FieldLabel>
                <Select
                  id="forge-model"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  disabled={useMock}
                >
                  {health?.models && health.models.length > 0 ? (
                    <>
                      {health.models.some((m) => m.has_api_key) && (
                        <optgroup label="Ready (API key configured / local)">
                          {health.models
                            .filter((m) => m.has_api_key)
                            .map((m) => (
                              <option key={`${m.provider}:${m.model}`} value={m.model}>
                                {m.model} ({m.provider})
                              </option>
                            ))}
                        </optgroup>
                      )}
                      {health.models.some((m) => !m.has_api_key) && (
                        <optgroup label="Missing API key">
                          {health.models
                            .filter((m) => !m.has_api_key)
                            .map((m) => (
                              <option key={`${m.provider}:${m.model}`} value={m.model}>
                                {m.model} ({m.provider} • no key)
                              </option>
                            ))}
                        </optgroup>
                      )}
                    </>
                  ) : (
                    (health?.available_models ?? []).map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))
                  )}
                </Select>
              </div>
              <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] pb-2 cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={useMock}
                  onChange={(e) => setUseMock(e.target.checked)}
                  className="accent-[var(--signal)] w-4 h-4"
                />
                Use offline deterministic mock (no LLM call required)
              </label>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-3 pt-3 border-t border-[var(--border)]">
              <Button type="submit" variant="secondary" disabled={analyzing || starting}>
                <Sparkles className="w-4 h-4" />
                {analyzing ? "Evaluating JD..." : "Preview eval & Loop B"}
              </Button>
              <Button
                type="button"
                variant="primary"
                disabled={starting || analyzing}
                onClick={handleStartRun}
              >
                <Play className="w-4 h-4" />
                {starting ? "Starting pipeline..." : "Generate tailored resume"}
              </Button>
            </div>
          </form>
        </Card>

        {/* Right: Preview Evaluation & Loop B Clarification */}
        <div className="space-y-6 lg:sticky lg:top-24">
          <Card>
            <CardHeader
              title="2. Baseline & Loop B"
              description="Preview deterministic coverage and clarify missing critical skills before generating"
              action={
                <span
                  className={`inline-flex items-center gap-1.5 font-mono text-[10px] tracking-wider uppercase ${
                    preview ? "text-[var(--signal)] font-semibold" : "text-[var(--ink-muted)]"
                  }`}
                >
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      preview ? "bg-[var(--signal)]" : "bg-[var(--ink-muted)]/50"
                    }`}
                  />
                  Live Eval
                </span>
              }
            />
            <div className="p-5 space-y-4">
              {!preview ? (
                <div className="space-y-4">
                  {selectedJobDetail?.latest_match ? (
                    <div className="space-y-3">
                      <ScoreBar
                        label="Baseline match"
                        value={selectedJobDetail.latest_match.total_score}
                      />
                      {(() => {
                        const matched = selectedJobDetail.latest_match.matched_skills_json.length;
                        const missing = selectedJobDetail.latest_match.missing_skills_json.length;
                        const total = matched + missing;
                        const skillPct = total > 0 ? Math.round((matched / total) * 100) : 0;
                        return total > 0 ? (
                          <ScoreBar
                            label={`Skill overlap (${matched}/${total})`}
                            value={skillPct}
                          />
                        ) : null;
                      })()}
                    </div>
                  ) : null}
                  <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                    Click <strong>Preview eval &amp; Loop B</strong> to inspect baseline coverage,
                    3-bucket skill gaps, and optional clarification questions — or click{" "}
                    <strong>Generate tailored resume</strong> to run immediately.
                  </p>
                </div>
              ) : (
                <>
                  <div className="space-y-2.5">
                    <ScoreBar
                      label="Baseline match (coverage)"
                      value={preview.baseline_score.requirement_coverage.overall}
                    />
                    <ScoreBar
                      label="Resume quality"
                      value={preview.baseline_score.resume_quality.score}
                    />
                  </div>

                  <div className="space-y-2 text-xs">
                    <div>
                      <div className="font-semibold text-[var(--ink)] mb-1">
                        Existing skills ({preview.match_plan.skill_gaps.existing.length})
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {preview.match_plan.skill_gaps.existing.map((s) => (
                          <span
                            key={s}
                            className="px-2 py-0.5 rounded bg-[var(--status-ok-bg)] text-[var(--status-ok)] border border-[var(--status-ok-border)]"
                          >
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>

                    {preview.match_plan.skill_gaps.gaps.length > 0 && (
                      <div>
                        <div className="font-semibold text-[var(--ink)] mb-1">
                          Skill gaps ({preview.match_plan.skill_gaps.gaps.length})
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {preview.match_plan.skill_gaps.gaps.map((s) => (
                            <span
                              key={s}
                              className="px-2 py-0.5 rounded bg-[var(--status-warn-bg)] text-[var(--status-warn)] border border-[var(--status-warn-border)]"
                            >
                              {s}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  {preview.questions.length > 0 ? (
                    <div className="pt-3 border-t border-[var(--border)] space-y-3">
                      <div className="text-xs font-semibold text-[var(--ink)]">
                        Loop B clarification questions ({preview.questions.length})
                      </div>
                      {preview.questions.map((q) => {
                        const ans = answers[q.id];
                        return (
                          <div
                            key={q.id}
                            className="rounded-[var(--radius-md)] border border-[var(--border)] p-3 space-y-2 text-xs"
                          >
                            <div className="font-medium text-[var(--ink)]">{q.requirement}</div>
                            <p className="text-[var(--ink-secondary)]">{q.question}</p>
                            <label className="flex items-center gap-2 cursor-pointer select-none">
                              <input
                                type="checkbox"
                                checked={Boolean(ans?.has_experience)}
                                className="accent-[var(--signal)] w-4 h-4"
                                onChange={(e) =>
                                  setAnswers((prev) => ({
                                    ...prev,
                                    [q.id]: {
                                      ...prev[q.id],
                                      has_experience: e.target.checked,
                                    },
                                  }))
                                }
                              />
                              <span>Yes, I have verified experience with this</span>
                            </label>
                            {ans?.has_experience && (
                              <Textarea
                                rows={2}
                                value={ans.confirmed_bullet || ""}
                                onChange={(e) =>
                                  setAnswers((prev) => ({
                                    ...prev,
                                    [q.id]: {
                                      ...prev[q.id],
                                      confirmed_bullet: e.target.value,
                                    },
                                  }))
                                }
                                placeholder="Describe what you built and the measurable impact..."
                              />
                            )}
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 text-xs text-[var(--status-ok)]">
                      <CheckCircle2 className="w-4 h-4" />
                      No missing critical clarifications needed.
                    </div>
                  )}
                </>
              )}
            </div>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}

export default function NewTailoringPage() {
  return (
    <Suspense fallback={null}>
      <NewTailoringInner />
    </Suspense>
  );
}
