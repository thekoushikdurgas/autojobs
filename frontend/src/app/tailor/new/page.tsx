"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CheckCircle2, FileText, Play, Sparkles, Upload, X } from "lucide-react";
import { AppShell } from "@/components/shell/AppShell";
import { ForgeScoreBar } from "@/components/forge/ScoreBar";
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
import type { JobDetail } from "@/lib/types";

function arrayBufferToBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function NewTailoringInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const linkedJobIdParam = searchParams.get("jobId");
  const linkedJobId = linkedJobIdParam ? Number(linkedJobIdParam) : null;

  const [profiles, setProfiles] = useState<VerifiedCareerProfile[]>([]);
  const [health, setHealth] = useState<ForgeHealthResponse | null>(null);
  const [profileId, setProfileId] = useState("");
  const [candidateName, setCandidateName] = useState("");
  const [uploadedResume, setUploadedResume] = useState<{
    name: string;
    base64: string;
    sizeKB: number;
  } | null>(null);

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

  useEffect(() => {
    const tasks: Promise<unknown>[] = [
      forgeApi.listProfiles().then((profList) => {
        setProfiles(profList);
        if (profList.length > 0) {
          setProfileId(profList[0].id);
          if (profList[0].basics.name?.trim()) {
            setCandidateName(profList[0].basics.name.trim());
          }
        }
      }),
      forgeApi.health().then((h) => {
        setHealth(h);
        if (h.default_model) setModel(h.default_model);
      }),
    ];

    if (linkedJobId && Number.isFinite(linkedJobId)) {
      tasks.push(
        apiFetch<JobDetail>(`/api/v1/jobs/${linkedJobId}`)
          .then((job) => {
            setCompany(job.company_name || "");
            setTitle(job.title || "");
            setSourceUrl(job.apply_url || "");
            setRawJD(job.description || "");
            setPrefillBanner(`Pre-filled from AutoJobs listing #${job.id}: ${job.title} at ${job.company_name}`);
          })
          .catch(() => {
            /* ignore if job not found */
          })
      );
    }

    Promise.all(tasks)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoadingInit(false));
  }, [linkedJobId]);

  function loadSampleJD() {
    setCompany("RazorEdge FinTech");
    setTitle("Software Development Engineer II - Backend Platform");
    setRawJD(
      "About the Role:\nWe are hiring an SDE II to design, scale, and operate high-throughput payment and settlement backend services.\n\nRequired Qualifications:\n- 3+ years of backend software engineering experience in Python or Go.\n- Strong production ownership of relational databases (PostgreSQL) and distributed caching (Redis).\n- Hands-on experience building event-driven streaming pipelines using Apache Kafka.\n- Experience operating containerized microservices in Kubernetes and Docker with observability (Prometheus/Grafana).\n\nPreferred Qualifications:\n- Experience with gRPC service contracts and AWS infrastructure."
    );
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
      job_posting_id: linkedJobId && Number.isFinite(linkedJobId) ? linkedJobId : null,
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
    if (rawJD.trim().length < 20) {
      setError("Paste a complete job description (at least 20 characters).");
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
    if (rawJD.trim().length < 20) {
      setError("Paste a complete job description (at least 20 characters).");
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

  return (
    <AppShell
      title="New tailoring"
      subtitle="Evaluate a target job description against your verified career profile, answer Loop B clarifications, and generate a grounded tailored resume"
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
          />
          <form onSubmit={handlePreviewEval} className="p-6 space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <FieldLabel htmlFor="forge-profile">Verified career profile</FieldLabel>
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
                        {p.basics.name || p.id} (v{p.version})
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
              <div className="text-xs text-[var(--ink-secondary)]">
                {uploadedResume ? (
                  <span className="font-medium text-[var(--ink)]">
                    Uploaded: {uploadedResume.name} ({uploadedResume.sizeKB} KB)
                  </span>
                ) : (
                  "Or upload a fresh PDF / DOCX / TXT resume to parse and save as a new profile"
                )}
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
                <FieldLabel htmlFor="forge-jd">Job description</FieldLabel>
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
                placeholder="Paste the full job description here..."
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
                  {(health?.available_models ?? []).map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </Select>
              </div>
              <label className="flex items-center gap-2 text-xs text-[var(--ink-secondary)] pb-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={useMock}
                  onChange={(e) => setUseMock(e.target.checked)}
                />
                Use offline deterministic mock (no LLM call required)
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-2">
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
        <div className="space-y-6">
          <Card>
            <CardHeader
              title="2. Baseline & Loop B"
              description="Preview deterministic coverage and clarify missing critical skills before generating"
            />
            <div className="p-5 space-y-4">
              {!preview ? (
                <p className="text-xs text-[var(--ink-muted)] leading-relaxed">
                  Click <strong>Preview eval &amp; Loop B</strong> to inspect baseline coverage,
                  3-bucket skill gaps, and optional clarification questions — or click{" "}
                  <strong>Generate tailored resume</strong> to run immediately.
                </p>
              ) : (
                <>
                  <div className="space-y-2.5">
                    <ForgeScoreBar
                      label="Baseline coverage"
                      value={preview.baseline_score.requirement_coverage.overall}
                    />
                    <ForgeScoreBar
                      label="Baseline quality"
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
                            <label className="flex items-center gap-2 cursor-pointer">
                              <input
                                type="checkbox"
                                checked={Boolean(ans?.has_experience)}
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
