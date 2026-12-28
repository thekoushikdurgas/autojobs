export interface EmailAccount {
  id: number;
  owner_id: number;
  provider: string;
  email_address: string;
  display_name: string | null;
  imap_host: string;
  imap_port: number;
  smtp_host: string;
  smtp_port: number;
  use_tls: boolean;
  sync_window_days: number;
  daily_send_limit: number;
  status: string;
  last_sync_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface EmailParticipant {
  id: number;
  role: string;
  email_address: string;
  normalized_email: string;
  display_name: string | null;
  domain: string;
}

export interface EmailAttachment {
  id: number;
  filename: string;
  content_type: string;
  size_bytes: number;
  downloadable: boolean;
}

export interface EmailJobAssociation {
  id: number;
  email_message_id: number;
  email_account_id?: number | null;
  account_email?: string | null;
  company_id: number | null;
  company_name?: string | null;
  job_posting_id: number | null;
  job_title_snapshot: string | null;
  extracted_req_id: string | null;
  extracted_event_type: string | null;
  confidence: number;
  match_reason: string;
  review_status: string;
  match_score?: number | null;
  email_subject?: string | null;
  from_email?: string | null;
  sent_at?: string | null;
}

export interface EmailMessageItem {
  id: number;
  email_account_id: number;
  account_email?: string | null;
  thread_id: number;
  direction: string;
  folder_name: string;
  rfc_message_id: string | null;
  in_reply_to: string | null;
  from_email: string;
  from_name: string | null;
  subject: string;
  snippet: string;
  body_text: string;
  body_html_sanitized: string | null;
  sent_at: string | null;
  received_at: string | null;
  is_bounce: boolean;
  is_auto_reply: boolean;
  classification_status: string;
  email_category: string | null;
  participants: EmailParticipant[];
  attachments: EmailAttachment[];
  associations: EmailJobAssociation[];
}

export interface EmailFolderSummary {
  folder_name: string;
  message_count: number;
  thread_count: number;
}

export interface EmailThreadSummary {
  id: number;
  email_account_id: number;
  account_email?: string | null;
  subject: string;
  snippet: string;
  last_message_at: string;
  message_count: number;
  latest_direction: string | null;
  latest_from_email: string | null;
  latest_sender_name?: string | null;
  email_category: string | null;
  folders?: string[];
  participants: string[];
  linked_companies: string[];
  linked_job_ids: number[];
}

export interface EmailThreadDetail {
  id: number;
  email_account_id: number;
  account_email?: string | null;
  subject_normalized: string;
  last_message_at: string;
  message_count: number;
  messages: EmailMessageItem[];
}

export interface CompanyDomain {
  id: number;
  company_id: number;
  company_name?: string | null;
  domain: string;
  domain_type: string;
  verification_status: string;
  source: string;
  confidence_score: number;
  first_seen_at: string;
  last_seen_at: string;
  is_active: boolean;
}

export interface ContactEmailItem {
  id: number;
  email: string;
  normalized_email: string;
  is_primary: boolean;
  verification_status: string;
  verified_at: string | null;
}

export interface OutreachContact {
  id: number;
  owner_id: number;
  company_id: number | null;
  company_name?: string | null;
  full_name: string;
  first_name: string;
  job_title: string | null;
  department: string | null;
  linkedin_url: string | null;
  source: string;
  eligibility_status: string;
  relationship_label: string;
  notes: string | null;
  last_contacted_at: string | null;
  emails: ContactEmailItem[];
  is_suppressed: boolean;
  created_at: string;
  updated_at: string;
}

export interface ContactTimelineItem {
  kind: string;
  event_type: string;
  occurred_at: string;
  summary: string;
  source?: string;
  thread_id?: number;
  message_id?: number;
  category?: string | null;
}

export interface ContactTimelineResponse {
  contact: OutreachContact;
  is_suppressed: boolean;
  evidence: Array<{
    id: number;
    evidence_type: string;
    source_type: string;
    source_reference: string | null;
    summary: string;
    confidence: number;
    observed_at: string;
  }>;
  timeline: ContactTimelineItem[];
}

export interface OutreachSuppression {
  id: number;
  owner_id: number;
  contact_id: number | null;
  normalized_email: string;
  reason: string;
  source: string;
  notes: string | null;
  created_at: string;
}

export type OutreachCampaignType =
  | "job_referral"
  | "networking"
  | "warm_outreach"
  | "cold_outreach"
  | "business_partnership";

export type OutreachSendingMode =
  | "manual_approval"
  | "authorized_automatic"
  | "both";

export interface OutreachCampaign {
  id: number;
  campaign_code?: string;
  owner_id: number;
  name: string;
  campaign_type: OutreachCampaignType;
  objective: string;
  description: string | null;
  status: string;
  sending_mode: OutreachSendingMode;
  sender_email_account_id: number | null;
  sender_email_account_ids?: number[];
  sender_account_emails?: string[];
  resume_profile_id: number | null;
  attached_resume_filename?: string | null;
  attach_tailored_pdf: boolean;
  timezone: string;
  minimum_match_score: number;
  maximum_match_score?: number | null;
  max_job_age_days: number;
  weekly_interval_days: number;
  campaign_lifetime_days: number;
  recipient_cooldown_days: number;
  location_scope: string;
  target_all_matching_companies: boolean;
  followup_policy_json: Record<string, unknown>;
  started_at: string | null;
  expires_at: string | null;
  completed_at: string | null;
  last_discovery_at: string | null;
  next_discovery_at: string | null;
  auto_send_authorized: boolean;
  auto_send_authorized_at: string | null;
  auto_send_revoked_at: string | null;
  auto_send_daily_limit: number;
  company_ids: number[];
  company_names: string[];
  recipient_count: number;
  discovered_count?: number;
  approved_count?: number;
  pending_approval_count: number;
  sent_count: number;
  replied_count: number;
  created_at: string;
  updated_at: string;
}

export interface ReferralCampaignJobMatch {
  id: number;
  campaign_id: number;
  job_posting_id: number | null;
  company_id: number | null;
  company_name_snapshot: string;
  job_title_snapshot: string;
  job_url_snapshot: string | null;
  match_score: number;
  score_evidence_json: Record<string, unknown>;
  job_posted_at_snapshot: string | null;
  eligibility_status: string;
  ineligibility_reason: string | null;
  evaluated_at: string;
}

export interface OutreachRecipient {
  id: number;
  campaign_id: number;
  contact_id: number;
  normalized_email: string;
  contact_name: string;
  company_id: number | null;
  company_name: string | null;
  selected_job_id: number | null;
  selected_job_title_snapshot: string | null;
  status: string;
  eligibility_reason: string | null;
  relevance_score: number;
  email_thread_id: number | null;
  first_contacted_at: string | null;
  last_contacted_at: string | null;
  next_followup_at: string | null;
  sequence_step: number;
  reply_received_at: string | null;
  cooldown_until: string | null;
}

export interface OutreachMessage {
  id: number;
  campaign_id: number;
  recipient_id: number;
  recipient_email: string;
  recipient_name: string;
  company_name: string | null;
  email_account_id: number | null;
  sender_email_address?: string | null;
  email_thread_id: number | null;
  email_message_id: number | null;
  job_posting_id: number | null;
  job_title_snapshot: string | null;
  sequence_step: number;
  message_kind: string;
  execution_mode: string;
  status: string;
  subject: string;
  body_text: string;
  body_html: string | null;
  fact_refs_json: string[];
  warnings_json: string[];
  approved_by_id: number | null;
  approved_at: string | null;
  sent_at: string | null;
  error_message: string | null;
  attempt_count: number;
  created_at: string;
}

export interface CampaignReply {
  id: number;
  campaign_id: number;
  thread_id: number;
  direction: string;
  from_email: string;
  from_name: string | null;
  subject: string;
  snippet: string;
  body_text: string;
  sent_at: string | null;
  received_at: string | null;
  is_bounce: boolean;
  is_auto_reply: boolean;
  classification_status: string;
  email_category: string | null;
  recipient_id: number | null;
  recipient_email: string;
  recipient_name: string;
  company_name: string | null;
  job_title_snapshot: string | null;
}

export interface OutreachFollowup {
  id: number;
  campaign_id: number;
  campaign_name: string;
  recipient_id: number;
  recipient_email: string;
  recipient_name: string;
  sequence_step: number;
  delay_days?: number;
  due_at: string;
  status: string;
  stop_reason: string | null;
  approval_required: boolean;
  outreach_message_id: number | null;
  email_thread_id: number | null;
  sent_at: string | null;
  cancelled_at: string | null;
}

export interface OutreachFollowupList {
  items: OutreachFollowup[];
  total: number;
  limit: number;
  offset: number;
  status_counts: Record<string, number>;
}

export interface OutreachOutcome {
  id: number;
  campaign_id: number;
  recipient_id: number | null;
  contact_id: number | null;
  company_id: number | null;
  job_posting_id: number | null;
  outcome_type: string;
  status: string;
  notes: string | null;
  source: string;
  occurred_at: string;
}

export interface OutreachCampaignRun {
  id: number;
  campaign_id: number;
  run_type: string;
  scheduled_for: string | null;
  started_at: string;
  finished_at: string | null;
  status: string;
  jobs_scanned: number;
  jobs_eligible: number;
  recipients_eligible: number;
  messages_created: number;
  messages_sent: number;
  messages_blocked: number;
  error_summary: string | null;
}

export interface OutreachAuditLog {
  id: number;
  campaign_id: number | null;
  actor_user_id: number | null;
  event_type: string;
  entity_type: string;
  entity_id: string | null;
  summary: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface OutreachOverview {
  active_email_accounts: number;
  active_campaigns: number;
  pending_approvals: number;
  pending_review_contacts: number;
  verified_contacts: number;
  sent_messages: number;
  replies_received: number;
  due_followups: number;
  referrals_recorded: number;
  ambiguous_email_links: number;
  recent_audit: Array<{
    id: number;
    campaign_id: number | null;
    event_type: string;
    summary: string;
    created_at: string;
  }>;
}

export interface OutreachContactCounts {
  total: number;
  verified: number;
  pending_review: number;
  rejected: number;
  suppressed: number;
}

export interface OutreachAccountAnalytics {
  id: number;
  email_address: string;
  status: string;
  daily_send_limit: number;
  last_sync_at: string | null;
  last_error: string | null;
  drafted_count: number;
  sent_count: number;
  sent_24h: number;
  failed_count: number;
  replied_count: number;
  reply_rate_pct?: number;
  quota_status?: string;
}

export interface OutreachAnalytics {
  messages_by_status: Record<string, number>;
  outcomes_by_type: Record<string, number>;
  recipients_total: number;
  replied_total: number;
  sent_total: number;
  reply_rate_pct: number;
  suppressed_total: number;
  accounts?: OutreachAccountAnalytics[];
}

export interface ResumeProfileOption {
  id: number;
  version: number;
  filename: string;
  is_active: boolean;
}

export interface OpenSearchIndexStat {
  index: string;
  health?: string | null;
  status?: string | null;
  docs_count: number;
  store_size?: string | null;
}

export interface OpenSearchStatus {
  configured: boolean;
  connected: boolean;
  cluster_name?: string | null;
  version?: string | null;
  error?: string | null;
  indexes: OpenSearchIndexStat[];
}

export interface OpenSearchContactHit {
  uuid: string;
  full_name: string;
  first_name: string;
  last_name: string;
  email: string;
  email_status: string | null;
  title: string | null;
  seniority: string | null;
  departments: string[];
  company_id: string | null;
  company_name: string | null;
  company_domain: string | null;
  company_website: string | null;
  linkedin_url: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  ai_score: number;
  lead_score: number;
  source_index: string;
  priority_score?: number | null;
  priority_rank?: number | null;
  matched_keywords?: string[];
}

export interface OpenSearchCompanyHit {
  uuid: string;
  name: string;
  domain: string | null;
  website: string | null;
  linkedin_url: string | null;
  employees_count: number | null;
  industries: string[];
  country: string | null;
  source_index: string;
}

export interface OpenSearchTemplateHit {
  id: string;
  name: string;
  subject: string;
  preview_text: string;
  body_type: string;
  channel: string;
  s3_key: string | null;
  status: string;
  updated_at: string | null;
}

export interface OpenSearchSequenceHit {
  id: string;
  name: string;
  channel: string;
  status: string;
  updated_at: string | null;
}

export interface OpenSearchSequenceStep {
  id: string;
  step_order: number;
  step_type: string;
  condition: string;
  delay_amount: number;
  delay_unit: string;
  delay_days: number;
  template_id: string | null;
  template_name: string | null;
  subject: string | null;
  s3_key: string | null;
}

export interface OpenSearchSequenceDetail {
  id: string;
  name: string;
  channel: string;
  status: string;
  steps: OpenSearchSequenceStep[];
}
