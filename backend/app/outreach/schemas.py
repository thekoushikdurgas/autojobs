"""Pydantic v2 request and response schemas for Outreach APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.mail.schemas import EmailString


class ContactCreate(BaseModel):
    email: EmailString
    full_name: str | None = Field(default=None, max_length=200)
    company_id: int | None = None
    job_title: str | None = Field(default=None, max_length=255)
    department: str | None = Field(default=None, max_length=160)
    linkedin_url: str | None = Field(default=None, max_length=1024)
    relationship_label: str = Field(
        default="unknown",
        pattern="^(unknown|cold|warm|recruiter|referrer|active_conversation|do_not_contact)$",
    )
    notes: str | None = None


class ContactPatch(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    company_id: int | None = None
    job_title: str | None = Field(default=None, max_length=255)
    department: str | None = Field(default=None, max_length=160)
    linkedin_url: str | None = Field(default=None, max_length=1024)
    relationship_label: str | None = Field(
        default=None,
        pattern="^(unknown|cold|warm|recruiter|referrer|active_conversation|do_not_contact)$",
    )
    notes: str | None = None


class ContactBulkItem(BaseModel):
    email: EmailString
    full_name: str | None = None
    company_id: int | None = None
    company_name: str | None = None
    job_title: str | None = None
    department: str | None = None
    linkedin_url: str | None = None
    notes: str | None = None


class ContactBulkRequest(BaseModel):
    default_company_id: int | None = None
    contacts: list[ContactBulkItem] = Field(..., min_length=1, max_length=500)


class ContactPromoteRequest(BaseModel):
    company_id: int | None = None


class ContactBulkDecisionRequest(BaseModel):
    contact_ids: list[int] = Field(..., min_length=1, max_length=200)
    action: str = Field(..., pattern="^(promote|reject)$")
    company_id: int | None = None


class ContactEmailResponse(BaseModel):
    id: int
    email: str
    normalized_email: str
    is_primary: bool
    verification_status: str
    verified_at: datetime | None


class ContactResponse(BaseModel):
    id: int
    owner_id: int
    company_id: int | None
    company_name: str | None = None
    full_name: str
    first_name: str
    job_title: str | None
    department: str | None
    linkedin_url: str | None
    source: str
    eligibility_status: str
    relationship_label: str
    notes: str | None
    last_contacted_at: datetime | None
    emails: list[ContactEmailResponse] = Field(default_factory=list)
    is_suppressed: bool = False
    created_at: datetime
    updated_at: datetime


class ContactEvidenceResponse(BaseModel):
    id: int
    evidence_type: str
    source_type: str
    source_reference: str | None
    summary: str
    confidence: float
    observed_at: datetime


class ContactTimelineResponse(BaseModel):
    contact: ContactResponse
    is_suppressed: bool
    evidence: list[ContactEvidenceResponse] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)


class SuppressionCreate(BaseModel):
    email: EmailString
    reason: str = Field(
        default="manual",
        pattern="^(manual|unsubscribe|objection|bounce|do_not_contact|spam_complaint)$",
    )
    notes: str | None = None


class SuppressionResponse(BaseModel):
    id: int
    owner_id: int
    contact_id: int | None
    normalized_email: str
    reason: str
    source: str
    notes: str | None
    created_at: datetime


class CampaignCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    campaign_type: str = Field(
        default="job_referral",
        pattern="^(job_referral|networking|warm_outreach|cold_outreach|business_partnership)$",
    )
    objective: str = Field(default="", max_length=2000)
    description: str | None = None
    sending_mode: str = Field(
        default="manual_approval",
        pattern="^(manual_approval|authorized_automatic|both)$",
    )
    sender_email_account_id: int | None = None
    sender_email_account_ids: list[int] = Field(default_factory=list)
    resume_profile_id: int | None = None
    attach_tailored_pdf: bool = False
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    minimum_match_score: float = Field(default=65.0, ge=0.0, le=100.0)
    maximum_match_score: float | None = Field(default=None, ge=0.0, le=100.0)
    max_job_age_days: int = Field(default=30, ge=1, le=365)
    weekly_interval_days: int = Field(default=7, ge=1, le=90)
    campaign_lifetime_days: int = Field(default=30, ge=1, le=365)
    recipient_cooldown_days: int = Field(default=30, ge=0, le=365)
    location_scope: str = Field(default="eligible_only", pattern="^(eligible_only|all)$")
    target_all_matching_companies: bool = False
    company_ids: list[int] = Field(default_factory=list)
    followup_policy: dict[str, Any] | None = None
    auto_send_daily_limit: int = Field(default=25, ge=1, le=200)


class CampaignPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    objective: str | None = Field(default=None, max_length=2000)
    description: str | None = None
    sending_mode: str | None = Field(
        default=None, pattern="^(manual_approval|authorized_automatic|both)$"
    )
    sender_email_account_id: int | None = None
    sender_email_account_ids: list[int] | None = None
    resume_profile_id: int | None = None
    attach_tailored_pdf: bool | None = None
    minimum_match_score: float | None = Field(default=None, ge=0.0, le=100.0)
    maximum_match_score: float | None = Field(default=None, ge=0.0, le=100.0)
    max_job_age_days: int | None = Field(default=None, ge=1, le=365)
    weekly_interval_days: int | None = Field(default=None, ge=1, le=90)
    recipient_cooldown_days: int | None = Field(default=None, ge=0, le=365)
    location_scope: str | None = Field(default=None, pattern="^(eligible_only|all)$")
    target_all_matching_companies: bool | None = None
    company_ids: list[int] | None = None
    followup_policy: dict[str, Any] | None = None
    auto_send_daily_limit: int | None = Field(default=None, ge=1, le=200)


class AuthorizeAutoSendRequest(BaseModel):
    daily_limit: int | None = Field(default=None, ge=1, le=200)
    reason: str = Field(default="Explicit user authorization", max_length=500)


class GenerateMessagesRequest(BaseModel):
    contact_ids: list[int] | None = None
    use_llm: bool = False
    force: bool = False


class CampaignResponse(BaseModel):
    id: int
    campaign_code: str = ""
    owner_id: int
    name: str
    campaign_type: str
    objective: str
    description: str | None
    status: str
    sending_mode: str
    sender_email_account_id: int | None
    sender_email_account_ids: list[int] = Field(default_factory=list)
    sender_account_emails: list[str] = Field(default_factory=list)
    resume_profile_id: int | None
    attached_resume_filename: str | None = None
    attach_tailored_pdf: bool
    timezone: str
    minimum_match_score: float
    maximum_match_score: float | None = None
    max_job_age_days: int
    weekly_interval_days: int
    campaign_lifetime_days: int
    recipient_cooldown_days: int
    location_scope: str
    target_all_matching_companies: bool
    followup_policy_json: dict[str, Any]
    started_at: datetime | None
    expires_at: datetime | None
    completed_at: datetime | None
    last_discovery_at: datetime | None
    next_discovery_at: datetime | None
    auto_send_authorized: bool
    auto_send_authorized_at: datetime | None
    auto_send_revoked_at: datetime | None
    auto_send_daily_limit: int
    company_ids: list[int] = Field(default_factory=list)
    company_names: list[str] = Field(default_factory=list)
    recipient_count: int = 0
    discovered_count: int = 0
    pending_approval_count: int = 0
    approved_count: int = 0
    sent_count: int = 0
    replied_count: int = 0
    created_at: datetime
    updated_at: datetime


class ReferralJobMatchResponse(BaseModel):
    id: int
    campaign_id: int
    job_posting_id: int | None
    company_id: int | None
    company_name_snapshot: str
    job_title_snapshot: str
    job_url_snapshot: str | None
    match_score: float
    score_evidence_json: dict[str, Any]
    job_posted_at_snapshot: datetime | None
    eligibility_status: str
    ineligibility_reason: str | None
    evaluated_at: datetime


class OutreachMessagePatch(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=1024)
    body_text: str | None = Field(default=None, min_length=1, max_length=50000)


class MessageDecisionRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


class ApproveBatchRequest(BaseModel):
    message_ids: list[int] | None = None
    reason: str = Field(default="Batch approved", max_length=500)


class SendBatchRequest(BaseModel):
    message_ids: list[int] | None = None


class OutreachRecipientResponse(BaseModel):
    id: int
    campaign_id: int
    contact_id: int
    normalized_email: str
    contact_name: str = ""
    company_id: int | None
    company_name: str | None = None
    selected_job_id: int | None
    selected_job_title_snapshot: str | None
    status: str
    eligibility_reason: str | None
    relevance_score: float
    email_thread_id: int | None
    first_contacted_at: datetime | None
    last_contacted_at: datetime | None
    next_followup_at: datetime | None
    sequence_step: int
    reply_received_at: datetime | None
    cooldown_until: datetime | None


class CampaignReplyResponse(BaseModel):
    """Inbound email linked to a campaign recipient thread (reply / bounce / OOO)."""

    id: int
    campaign_id: int
    thread_id: int
    direction: str
    from_email: str
    from_name: str | None = None
    subject: str
    snippet: str
    body_text: str
    sent_at: datetime | None = None
    received_at: datetime | None = None
    is_bounce: bool = False
    is_auto_reply: bool = False
    classification_status: str
    email_category: str | None = None
    recipient_id: int | None = None
    recipient_email: str = ""
    recipient_name: str = ""
    company_name: str | None = None
    job_title_snapshot: str | None = None


class OutreachMessageResponse(BaseModel):
    id: int
    campaign_id: int
    recipient_id: int
    recipient_email: str = ""
    recipient_name: str = ""
    company_name: str | None = None
    email_account_id: int | None
    sender_email_address: str | None = None
    email_thread_id: int | None
    email_message_id: int | None
    job_posting_id: int | None
    job_title_snapshot: str | None = None
    sequence_step: int
    message_kind: str
    execution_mode: str
    status: str
    subject: str
    body_text: str
    body_html: str | None
    fact_refs_json: list[str]
    warnings_json: list[str]
    approved_by_id: int | None
    approved_at: datetime | None
    sent_at: datetime | None
    error_message: str | None
    attempt_count: int
    created_at: datetime


class OutreachFollowupResponse(BaseModel):
    id: int
    campaign_id: int
    campaign_name: str = ""
    recipient_id: int
    recipient_email: str = ""
    recipient_name: str = ""
    sequence_step: int
    delay_days: int = 0
    due_at: datetime
    status: str
    stop_reason: str | None
    approval_required: bool
    outreach_message_id: int | None
    email_thread_id: int | None
    sent_at: datetime | None
    cancelled_at: datetime | None


class OutreachFollowupListResponse(BaseModel):
    items: list[OutreachFollowupResponse]
    total: int
    limit: int
    offset: int
    status_counts: dict[str, int] = {}


class OutreachOutcomeCreate(BaseModel):
    recipient_id: int | None = None
    contact_id: int | None = None
    company_id: int | None = None
    job_posting_id: int | None = None
    outcome_type: str = Field(
        ...,
        pattern="^(referral_offered|referral_submitted|interview_requested|recruiter_handoff|reply_positive|rejected|no_opportunity|other)$",
    )
    status: str = Field(default="recorded", max_length=32)
    notes: str | None = None


class OutreachOutcomeResponse(BaseModel):
    id: int
    campaign_id: int
    recipient_id: int | None
    contact_id: int | None
    company_id: int | None
    job_posting_id: int | None
    outcome_type: str
    status: str
    notes: str | None
    source: str
    occurred_at: datetime


class OutreachCampaignRunResponse(BaseModel):
    id: int
    campaign_id: int
    run_type: str
    scheduled_for: datetime | None
    started_at: datetime
    finished_at: datetime | None
    status: str
    jobs_scanned: int
    jobs_eligible: int
    recipients_eligible: int
    messages_created: int
    messages_sent: int
    messages_blocked: int
    error_summary: str | None


class OutreachAuditLogResponse(BaseModel):
    id: int
    campaign_id: int | None
    actor_user_id: int | None
    event_type: str
    entity_type: str
    entity_id: str | None
    summary: str
    metadata_json: dict[str, Any]
    created_at: datetime


class OpenSearchImportItem(BaseModel):
    uuid: str = ""
    email: str
    full_name: str | None = None
    title: str | None = None
    linkedin_url: str | None = None
    company_name: str | None = None
    company_domain: str | None = None
    source_index: str | None = "contacts_index"


class OpenSearchImportRequest(BaseModel):
    items: list[OpenSearchImportItem] = Field(..., min_length=1, max_length=200)
    target_company_id: int | None = None
    eligibility_status: str = Field(default="verified", pattern="^(verified|pending_review)$")


class OpenSearchCompanySyncRequest(BaseModel):
    company_ids: list[int] | None = None
    include_all_companies: bool = False
    max_per_company: int = Field(default=15, ge=1, le=50)
    verified_email_only: bool = True
