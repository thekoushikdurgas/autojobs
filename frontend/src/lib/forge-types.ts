export type Importance = "critical" | "high" | "meaningful" | "preferred" | "low_signal";
export type EvidenceTier = "stated" | "structural" | "inferred";
export type ChangeType = "unchanged" | "reworded" | "removed";
export type FactualStatus = "PASS" | "REVIEW_REQUIRED" | "REJECTED";
export type ApplicationStatus = "Saved" | "Applied" | "Interview" | "Offer" | "Rejected";

export interface VerifiedBullet {
  id: string;
  entry_id: string;
  text: string;
  technologies?: string[];
  impact_metric?: string;
  skills?: string[];
  verified: boolean;
  source_quote?: string;
  verified_at?: string;
  clarified_from?: string;
}

export interface WorkEntry {
  id: string;
  company: string;
  title: string;
  location?: string;
  start_date: string;
  end_date: string;
  bullets: VerifiedBullet[];
}

export interface ProjectEntry {
  id: string;
  name: string;
  role?: string;
  url?: string;
  start_date?: string;
  end_date?: string;
  technologies?: string[];
  bullets: VerifiedBullet[];
}

export interface EducationEntry {
  id: string;
  institution: string;
  degree: string;
  field?: string;
  start_date?: string;
  end_date?: string;
  score?: string;
}

export interface SkillGroup {
  category: string;
  items: string[];
}

export interface Basics {
  name: string;
  headline: string;
  email: string;
  phone?: string;
  location?: string;
  linkedin?: string;
  github?: string;
  portfolio?: string;
  summary?: string;
}

export interface UnpossessedGap {
  requirement: string;
  recorded_at: string;
}

export interface VerifiedCareerProfile {
  id: string;
  user_id: string;
  version: number;
  is_active?: boolean;
  updated_at: string;
  years_of_experience?: number | null;
  target_titles?: string[];
  basics: Basics;
  work: WorkEntry[];
  projects: ProjectEntry[];
  education: EducationEntry[];
  skills: SkillGroup[];
  certifications?: string[];
  awards?: string[];
  unpossessed_gaps?: UnpossessedGap[];
}

export interface ForgeJobPosting {
  id: string;
  user_id: string;
  company: string;
  title: string;
  location?: string;
  source_url?: string;
  raw_text: string;
  submitted_at: string;
}

export interface JobRequirement {
  id: string;
  text: string;
  importance: Importance;
  evidence_tier: EvidenceTier;
  jd_signal?: string;
  category?: string;
}

export interface JobAnalysis {
  job_id: string;
  role_title: string;
  seniority: string;
  mandatory_skills: string[];
  preferred_skills: string[];
  responsibilities: string[];
  keywords: string[];
  requirements: JobRequirement[];
}

export interface SkillGapReport {
  existing: string[];
  supported_by_profile: string[];
  gaps: string[];
}

export interface MatchPlan {
  skill_gaps: SkillGapReport;
  selected_bullet_ids: string[];
  prioritized_tech: string[];
}

export interface EvaluatorFinding {
  requirement: string;
  importance: Importance;
  status: string;
  action_note: string;
  fixable_by_ai: boolean;
}

export interface ClarificationQuestion {
  id: string;
  requirement: string;
  question: string;
  related_skills?: string[];
  target_entry_id?: string;
}

export interface ClarificationAnswer {
  question_id: string;
  has_experience: boolean;
  target_entry_id?: string;
  confirmed_bullet?: string;
  confirmed_skills?: string[];
  impact_metric?: string;
}

export interface EvaluatorReport {
  stage: string;
  summary: string;
  strengths: string[];
  findings: EvaluatorFinding[];
  clarification_questions?: ClarificationQuestion[];
}

export interface TailoredBullet {
  source_entry_id: string;
  source_bullet_id: string;
  original_text: string;
  tailored_text: string;
  change_type: ChangeType;
  selection_reason?: string;
  needs_review?: boolean;
  review_reason?: string;
}

export interface TailoredWorkEntry {
  source_entry_id: string;
  company: string;
  title: string;
  location?: string;
  start_date: string;
  end_date: string;
  bullets: TailoredBullet[];
  removed_bullets?: TailoredBullet[];
}

export interface TailoredProjectEntry {
  source_entry_id: string;
  name: string;
  role?: string;
  url?: string;
  start_date?: string;
  end_date?: string;
  bullets: TailoredBullet[];
  removed_bullets?: TailoredBullet[];
}

export interface TailoredResume {
  id: string;
  profile_id: string;
  job_id: string;
  pass_number: number;
  basics: Basics;
  summary: string;
  original_summary?: string;
  work: TailoredWorkEntry[];
  projects: TailoredProjectEntry[];
  education: EducationEntry[];
  skills: SkillGroup[];
  certifications?: string[];
  awards?: string[];
  updated_at: string;
}

export interface CoverageBreakdown {
  overall: number;
  keyword_match: number;
  skills_coverage: number;
  title_match: number | null;
  section_completeness: number;
  date_consistency: number | null;
  matched_keywords: string[];
  injectable_keywords: string[];
  missing_keywords: string[];
}

export interface QualityIssue {
  path: string;
  rule: string;
  severity: string;
  excerpt: string;
  message: string;
}

export interface FactualViolation {
  path: string;
  code: string;
  detail: string;
  blocked: boolean;
}

export interface ThreeScoreReport {
  requirement_coverage: CoverageBreakdown;
  resume_quality: {
    score: number;
    issues: QualityIssue[];
  };
  factual_confidence: {
    status: FactualStatus;
    violations: FactualViolation[];
    warnings?: string[];
  };
}

export interface TailoringRunResult {
  run_id: string;
  job: ForgeJobPosting;
  analysis: JobAnalysis;
  match_plan: MatchPlan;
  initial_eval: EvaluatorReport;
  baseline_score: ThreeScoreReport;
  tailored_resume: TailoredResume;
  final_score: ThreeScoreReport;
  final_eval: EvaluatorReport;
  remaining_gaps: string[];
  passes_used: number;
  review_tex_path?: string;
  clean_tex_path?: string;
  commit_hashes?: string[];
}

export interface RunMeta {
  run_id: string;
  status: ApplicationStatus;
  notes?: string;
  updated_at: string;
  job_posting_id?: number | null;
}

export interface GitRevision {
  hash: string;
  message: string;
  timestamp: string;
}

export interface RunDetailResponse {
  result: TailoringRunResult;
  meta: RunMeta;
  review_tex: string;
  clean_tex: string;
  revisions: GitRevision[];
  has_review_pdf: boolean;
  has_clean_pdf: boolean;
  latex_compiler: string;
  compile_error?: string;
}

export interface RunListItem {
  run_id: string;
  company: string;
  title: string;
  submitted_at: string;
  status: ApplicationStatus;
  run_status?: "running" | "completed" | "failed";
  current_stage?: number;
  coverage: number;
  quality: number;
  factual_status: FactualStatus;
  passes_used: number;
  remaining_gaps?: string[];
  job_posting_id?: number | null;
  job_match_score?: number | null;
  job_status?: string | null;
  apply_url?: string;
  locations?: string[];
  trigger_source?: "manual" | "auto_65" | string;
  pdf_ready?: boolean;
  pdf_page_count?: number | null;
  error_message?: string | null;
}

export interface RunListSummary {
  total_runs: number;
  completed_count: number;
  running_count: number;
  failed_count: number;
  pdf_ready_count: number;
  applied_count: number;
  pending_65_jobs_count: number;
}

export interface ForgeHealthModel {
  model: string;
  provider: string;
  has_api_key: boolean;
}

export interface ForgeHealthResponse {
  status: string;
  default_model: string;
  default_provider: string;
  available_models: string[];
  models?: ForgeHealthModel[];
  latex_compiler: string;
}

export interface ProviderSummary {
  name: string;
  base_url: string;
  api_key_env: string;
  structured_output: string;
  has_api_key: boolean;
  masked_api_key?: string;
  masked_api_keys?: string[];
  api_key_count?: number;
  models: string[];
}

export interface ModelSyncResult {
  provider: string;
  fetched_count: number;
  added_count: number;
  total_provider_models: number;
  warning?: string | null;
}

export interface ForgeSettingsResponse {
  default_model: string;
  ollama_url: string;
  ollama_num_ctx: number;
  models: Array<{
    model: string;
    provider: string;
    base_url: string;
    temperature?: number;
    has_api_key?: boolean;
  }>;
  providers: ProviderSummary[];
  model_sync?: ModelSyncResult | null;
}

export interface LLMTestResponse {
  ok: boolean;
  provider: string;
  model: string;
  latency_ms: number;
  parsed?: Record<string, unknown> | null;
  response_preview: string;
  thinking_preview?: string;
  error?: string | null;
}

export interface TraceEvent {
  timestamp: string;
  phase: string;
  step: number;
  title: string;
  status: string;
  schema_name?: string;
  model?: string;
  thinking?: string;
  detail?: string;
  duration_ms?: number;
}

export interface RunProgress {
  run_id: string;
  company: string;
  title: string;
  model_used?: string;
  status: "running" | "completed" | "failed";
  current_stage: number;
  started_at: string;
  finished_at?: string;
  events: TraceEvent[];
  error?: string;
}
