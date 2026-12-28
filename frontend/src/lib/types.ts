export type UserRole = "admin" | "user";

export interface User {
  id: number;
  username: string;
  email?: string | null;
  full_name?: string | null;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export type AdminUser = User;

export interface CompanySource {
  id: number;
  company_id: number;
  source_type: string;
  source_url: string;
  config_json: Record<string, unknown>;
  is_enabled: boolean;
  last_attempt_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  consecutive_failures: number;
  last_raw_html_hash: string | null;
  last_listing_hash: string | null;
  poll_interval_seconds?: number | null;
  base_interval_seconds?: number;
  effective_interval_seconds?: number;
  backoff_multiplier?: number;
  unproductive_streak?: number;
  backoff_reason?: string | null;
  next_run_at?: string | null;
  open_jobs_count?: number;
}

export interface Company {
  id: number;
  name: string;
  slug: string;
  careers_url: string;
  is_enabled: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
  total_jobs_count?: number;
  sources: CompanySource[];
}

export interface CompanySourceCreatePayload {
  source_url: string;
  source_type?: string | null;
  config_json?: Record<string, unknown>;
  poll_interval_seconds?: number | null;
  is_enabled?: boolean;
}

export interface CompanySourceUpdatePayload {
  source_url?: string | null;
  source_type?: string | null;
  config_json?: Record<string, unknown> | null;
  poll_interval_seconds?: number | null;
  is_enabled?: boolean | null;
}

export interface DiscoveredCareerSource {
  source_url: string;
  source_type: string;
  confidence: string | number;
  discovered_from: string;
  redirected_from?: string | null;
  final_url?: string | null;
  portal_category?: string | null;
  ownership_verified?: boolean;
}

export interface RejectedCareerSource {
  source_url: string;
  source_type: string;
  discovered_from: string;
  reason: string;
}

export interface UnsupportedAtsSource {
  source_url: string;
  source_type: string;
  confidence: string | number;
  discovered_from: string;
}

export interface DiscoverCompanySourcesResponse {
  company_id: number;
  discovered: DiscoveredCareerSource[];
  rejected_sources?: RejectedCareerSource[];
  detected_unsupported_ats?: UnsupportedAtsSource[];
  redirect_detected?: boolean;
  redirected_from?: string | null;
  final_url?: string | null;
  added_source_ids: number[];
}

export interface DiscoverCompanySourcesBatchPayload {
  company_ids?: number[] | null;
  batch_size?: number | null;
  revalidate_days?: number | null;
  auto_add?: boolean;
}

export interface DiscoverCompanySourcesBatchResponse {
  processed_companies: number;
  newly_discovered_sources_added?: number;
  results: Array<Record<string, unknown>>;
}

export interface CompanyQualityMetric {
  company_id: number;
  company_name: string;
  company_slug: string;
  open_jobs: number;
  eligible_jobs: number;
  scored_eligible_jobs: number;
  high_match_60_count: number;
  high_match_65_count: number;
  high_match_80_count: number;
  missing_score_count: number;
  matching_coverage_pct: number;
  high_match_60_pct: number;
}

export interface ImportReport {
  total_rows: number;
  imported_count: number;
  duplicate_count: number;
  invalid_count: number;
  imported: Array<{ row: number; id: number; name: string }>;
  skipped_duplicates: Array<{ row: number; name: string; careers_url: string }>;
  invalid_rows: Array<{ row: number; name?: string; reason: string }>;
}

export interface JobMatch {
  id: number;
  profile_version: number;
  total_score: number;
  skills_score: number;
  responsibilities_score: number;
  experience_score: number;
  title_score: number;
  matched_skills_json: string[];
  missing_skills_json: string[];
  mandatory_blockers_json: string[];
  explanation_json: {
    formula?: string;
    weighted_contributions?: Record<string, number>;
    priority_tier?: string;
  };
  is_eligible_for_alert: boolean;
  scored_at: string;
}

export interface JobSnapshot {
  id: number;
  title: string;
  description: string | null;
  locations_json: string[];
  work_mode: string;
  apply_url: string | null;
  content_hash: string;
  captured_at: string;
}

export interface JobEvent {
  id: number;
  event_type: string;
  details_json: Record<string, unknown>;
  created_at: string;
}

export interface LatestTailoringRunSummary {
  run_id: string;
  run_status: string;
  coverage_score: number;
  quality_score: number;
  factual_status: string;
  pdf_ready: boolean;
}

export interface JobListItem {
  id: number;
  company_id: number;
  company_name: string;
  source_job_id: string | null;
  title: string;
  locations: string[];
  work_mode: string;
  employment_type: string | null;
  experience_text: string | null;
  job_url: string | null;
  apply_url: string | null;
  status: string;
  repost_of_job_id: number | null;
  location_eligibility: string;
  location_reason: string | null;
  first_seen_at: string;
  last_seen_at: string;
  latest_score: number | null;
  is_eligible_for_alert: boolean;
  latest_tailoring_run?: LatestTailoringRunSummary | null;
}

export interface JobDetail extends JobListItem {
  description: string | null;
  required_skills: string[];
  preferred_skills: string[];
  source_published_at: string | null;
  closed_at: string | null;
  latest_match: JobMatch | null;
  snapshots: JobSnapshot[];
  events: JobEvent[];
}

export interface WorkerBeat {
  alive: boolean;
  last_heartbeat: string | null;
}

export interface MonitoringOverview {
  total_companies: number;
  active_companies: number;
  total_jobs: number;
  open_jobs: number;
  eligible_jobs: number;
  high_match_jobs: number;
  alerts_sent_24h: number;
  failing_sources: number;
  worker_heartbeat: {
    alive: boolean;
    last_heartbeat: string | null;
    workers?: {
      monitor: WorkerBeat;
      process: WorkerBeat;
    };
    error?: string;
  };
  worker_scaling?: {
    active_workers: number;
    min_workers: number;
    max_workers: number;
    cpu_count: number;
  };
}

export interface MonitoringRun {
  id: number;
  company_source_id: number;
  company_name: string | null;
  source_type: string | null;
  source_url?: string | null;
  status: string;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  jobs_discovered: number;
  jobs_inserted: number;
  jobs_updated: number;
  jobs_closed: number;
  jobs_reposted: number;
  error_message: string | null;
}

export interface NotificationLog {
  id: number;
  outbox_id: number | null;
  job_posting_id: number | null;
  job_title?: string | null;
  company_name?: string | null;
  channel: string;
  status: string;
  http_status: number | null;
  external_message_id: string | null;
  error_message: string | null;
  sent_at: string;
}

export interface TelegramCommandInfo {
  command: string;
  syntax: string;
  description: string;
  example: string;
}

export interface TelegramCommandLog {
  id: number;
  owner_id: number | null;
  chat_id: string;
  command: string;
  raw_text: string;
  status: string;
  replies_sent: number;
  response_preview: string | null;
  error_message: string | null;
  created_at: string;
}

export interface NotificationOutbox {
  id: number;
  job_event_id: number | null;
  job_posting_id: number | null;
  channel: string;
  idempotency_key: string;
  payload_json: Record<string, unknown>;
  status: string;
  attempt_count: number;
  max_attempts?: number;
  next_retry_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface TelegramConfigStatus {
  telegram_token_configured: boolean;
  telegram_chat_id_configured: boolean;
  telegram_token_source: "ui" | "env" | "none";
  telegram_chat_id_source: "ui" | "env" | "none";
  telegram_chat_id: string;
}

export interface AppSettings {
  monitoring_interval_seconds: number;
  match_threshold: number;
  score_weights: {
    skills: number;
    responsibilities: number;
    experience: number;
    title: number;
  };
  location_policy: {
    include_india: boolean;
    include_worldwide_remote: boolean;
    exclude_non_india_onsite_hybrid: boolean;
    unknown_location_policy: "needs_review" | "ineligible" | "eligible";
    custom_allowed_locations: string[];
  };
  closure_confirmation_runs: number;
  notify_on_material_update: boolean;
  notify_on_tailoring_complete?: boolean;
  telegram_bot_commands_enabled?: boolean;
  display_timezone: string;
  telegram?: TelegramConfigStatus;
}
