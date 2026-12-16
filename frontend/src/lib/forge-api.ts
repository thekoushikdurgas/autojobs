import { apiFetch } from "./api";
import type {
  ApplicationStatus,
  ClarificationAnswer,
  ForgeHealthResponse,
  ForgeSettingsResponse,
  LLMTestResponse,
  RunDetailResponse,
  RunListItem,
  RunListSummary,
  RunMeta,
  RunProgress,
  TailoredResume,
  VerifiedCareerProfile,
} from "./forge-types";

const BASE = "/api/v1/forge";

export const forgeApi = {
  health: () => apiFetch<ForgeHealthResponse>(`${BASE}/health`),

  getSettings: () => apiFetch<ForgeSettingsResponse>(`${BASE}/settings`),

  saveSettings: (payload: {
    default_model?: string;
    ollama_num_ctx?: number;
    temperature?: number;
  }) =>
    apiFetch<ForgeSettingsResponse>(`${BASE}/settings`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  saveProviderEndpoint: (payload: {
    provider: string;
    base_url?: string;
    api_key_env?: string;
    api_key?: string;
    structured_output?: string;
    add_model?: string;
    temperature?: number;
    max_tokens?: number;
    set_as_default?: boolean;
    auto_fetch_models?: boolean;
  }) =>
    apiFetch<ForgeSettingsResponse>(`${BASE}/settings/providers`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  refreshProviderModels: (provider: string) =>
    apiFetch<ForgeSettingsResponse>(
      `${BASE}/settings/providers/${encodeURIComponent(provider)}/refresh-models`,
      { method: "POST" }
    ),

  testLLM: (model?: string) =>
    apiFetch<LLMTestResponse>(`${BASE}/settings/test-llm`, {
      method: "POST",
      body: JSON.stringify({ model: model || null }),
    }),

  clearProviderKey: (provider: string, index?: number) => {
    const qs = index !== undefined ? `?index=${index}` : "";
    return apiFetch<ForgeSettingsResponse>(
      `${BASE}/settings/providers/${encodeURIComponent(provider)}/key${qs}`,
      { method: "DELETE" }
    );
  },

  listProfiles: async (): Promise<VerifiedCareerProfile[]> => {
    const data = await apiFetch<{ profiles: VerifiedCareerProfile[] | null }>(`${BASE}/profiles`);
    return data.profiles ?? [];
  },

  saveProfile: (id: string, profile: VerifiedCareerProfile) =>
    apiFetch<VerifiedCareerProfile>(`${BASE}/profiles/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(profile),
    }),

  importProfile: (payload: {
    profile_id?: string;
    candidate_name?: string;
    raw_content: string;
    auto_verify: boolean;
    analyze_with_llm?: boolean;
    model?: string;
    use_mock?: boolean;
  }) =>
    apiFetch<VerifiedCareerProfile>(`${BASE}/profiles/import`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  importProfilePDF: (payload: {
    file: File;
    candidate_name?: string;
    auto_verify: boolean;
    analyze_with_llm: boolean;
    model?: string;
    use_mock?: boolean;
  }) => {
    const fd = new FormData();
    fd.append("file", payload.file);
    if (payload.candidate_name?.trim()) fd.append("candidate_name", payload.candidate_name.trim());
    fd.append("auto_verify", payload.auto_verify ? "true" : "false");
    fd.append("analyze_with_llm", payload.analyze_with_llm ? "true" : "false");
    if (payload.model) fd.append("model", payload.model);
    if (payload.use_mock) fd.append("use_mock", "true");
    return apiFetch<VerifiedCareerProfile>(`${BASE}/profiles/import-pdf`, {
      method: "POST",
      body: fd,
    });
  },

  deleteProfile: (id: string) =>
    apiFetch<{ deleted: string }>(`${BASE}/profiles/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  activateProfile: (id: string) =>
    apiFetch<{
      activated: boolean;
      profile_id: string;
      autojobs_resume_id: number;
      autojobs_resume_version: number;
      skills_count: number;
    }>(`${BASE}/profiles/${encodeURIComponent(id)}/activate`, {
      method: "POST",
    }),

  syncProfileToAutojobs: (id: string) =>
    apiFetch<{
      synced: boolean;
      autojobs_resume_id: number;
      autojobs_resume_version: number;
      skills_count: number;
    }>(`${BASE}/profiles/${encodeURIComponent(id)}/sync-to-autojobs`, {
      method: "POST",
    }),

  listRuns: async (params?: {
    status?: string;
    run_status?: string;
    trigger_source?: string;
    min_match_score?: number;
    q?: string;
    job_posting_id?: number;
    include_summary?: boolean;
  }): Promise<RunListItem[]> => {
    const res = await forgeApi.listRunsWithSummary(params);
    return res.runs;
  },

  listRunsWithSummary: async (params?: {
    status?: string;
    run_status?: string;
    trigger_source?: string;
    min_match_score?: number;
    q?: string;
    job_posting_id?: number;
    include_summary?: boolean;
  }): Promise<{ runs: RunListItem[]; summary: RunListSummary }> => {
    const sp = new URLSearchParams();
    if (params?.status) sp.set("status", params.status);
    if (params?.run_status) sp.set("run_status", params.run_status);
    if (params?.trigger_source) sp.set("trigger_source", params.trigger_source);
    if (params?.min_match_score !== undefined) {
      sp.set("min_match_score", String(params.min_match_score));
    }
    if (params?.q) sp.set("q", params.q);
    if (params?.job_posting_id !== undefined) {
      sp.set("job_posting_id", String(params.job_posting_id));
    }
    if (params?.include_summary === false) {
      sp.set("include_summary", "false");
    }
    const qs = sp.toString();
    const data = await apiFetch<{ runs: RunListItem[] | null; summary?: RunListSummary }>(
      `${BASE}/runs${qs ? `?${qs}` : ""}`
    );
    return {
      runs: data.runs ?? [],
      summary: data.summary ?? {
        total_runs: (data.runs ?? []).length,
        completed_count: 0,
        running_count: 0,
        failed_count: 0,
        pdf_ready_count: 0,
        applied_count: 0,
        pending_65_jobs_count: 0,
      },
    };
  },

  tailorMatchedJobs: (payload: {
    job_posting_ids?: number[];
    limit?: number;
    min_score?: number;
    profile_id?: string;
    use_mock?: boolean;
  }) =>
    apiFetch<{ queued: boolean; count: number; job_posting_ids: number[] }>(
      `${BASE}/runs/tailor-matched`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  retryRun: (runId: string) =>
    apiFetch<{ run_id: string; status: string; model_used: string }>(
      `${BASE}/runs/${encodeURIComponent(runId)}/retry`,
      { method: "POST" }
    ),

  previewEval: (payload: {
    profile_id?: string;
    job_posting_id?: number | null;
    candidate_name?: string;
    resume_filename?: string;
    resume_base64?: string;
    resume_text?: string;
    company?: string;
    title?: string;
    source_url?: string;
    raw_jd: string;
    model?: string;
    use_mock: boolean;
  }) =>
    apiFetch<{
      profile?: VerifiedCareerProfile;
      job: RunDetailResponse["result"]["job"];
      analysis: RunDetailResponse["result"]["analysis"];
      match_plan: RunDetailResponse["result"]["match_plan"];
      baseline_score: RunDetailResponse["result"]["baseline_score"];
      initial_eval: RunDetailResponse["result"]["initial_eval"];
      model_used: string;
    }>(`${BASE}/runs/preview-eval`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  startRun: (payload: {
    profile_id?: string;
    job_posting_id?: number | null;
    candidate_name?: string;
    resume_filename?: string;
    resume_base64?: string;
    resume_text?: string;
    company?: string;
    title?: string;
    source_url?: string;
    raw_jd: string;
    model?: string;
    use_mock: boolean;
    clarification_answers?: ClarificationAnswer[];
  }) =>
    apiFetch<{ run_id: string; status: string; model_used: string }>(`${BASE}/runs/start`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteRun: (id: string) =>
    apiFetch<{ deleted: string }>(`${BASE}/runs/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  getRunProgress: (id: string) =>
    apiFetch<RunProgress>(`${BASE}/runs/${encodeURIComponent(id)}/progress`),

  getRun: (id: string) =>
    apiFetch<RunDetailResponse>(`${BASE}/runs/${encodeURIComponent(id)}`),

  updateRunStatus: (id: string, status: ApplicationStatus, notes?: string) =>
    apiFetch<RunMeta>(`${BASE}/runs/${encodeURIComponent(id)}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status, notes: notes ?? "" }),
    }),

  syncStructured: (id: string, tailored_resume: TailoredResume, commit_message?: string) =>
    apiFetch<RunDetailResponse>(`${BASE}/runs/${encodeURIComponent(id)}/sync-structured`, {
      method: "POST",
      body: JSON.stringify({ tailored_resume, commit_message: commit_message ?? "" }),
    }),

  syncLatex: (id: string, review_tex: string, commit_message?: string) =>
    apiFetch<RunDetailResponse>(`${BASE}/runs/${encodeURIComponent(id)}/sync-latex`, {
      method: "POST",
      body: JSON.stringify({ review_tex, commit_message: commit_message ?? "" }),
    }),

  compilePDF: (id: string, mode: "review" | "clean") =>
    apiFetch<{ compiler: string; pdf_path: string; log: string; duration: string }>(
      `${BASE}/runs/${encodeURIComponent(id)}/compile?mode=${mode}`,
      { method: "POST" }
    ),

  getDiff: (id: string, from?: string, to?: string) => {
    const sp = new URLSearchParams();
    if (from) sp.set("from", from);
    if (to) sp.set("to", to);
    const qs = sp.toString();
    return apiFetch<{ from: string; to: string; diff: string }>(
      `${BASE}/runs/${encodeURIComponent(id)}/diff${qs ? `?${qs}` : ""}`
    );
  },

  rollback: (id: string, target_rev: string) =>
    apiFetch<RunDetailResponse>(`${BASE}/runs/${encodeURIComponent(id)}/rollback`, {
      method: "POST",
      body: JSON.stringify({ target_rev }),
    }),

  pdfUrl: (id: string, mode: "review" | "clean", download = false, nonce = 0) =>
    `${BASE}/runs/${encodeURIComponent(id)}/pdf?mode=${mode}${download ? "&download=1" : ""}&v=${nonce}`,

  texUrl: (id: string, mode: "review" | "clean", download = false) =>
    `${BASE}/runs/${encodeURIComponent(id)}/tex?mode=${mode}${download ? "&download=1" : ""}`,
};
