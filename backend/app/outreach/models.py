"""SQLAlchemy ORM models for canonical contacts, suppressions, campaigns, messages, follow-ups, and audits."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utcnow


class Contact(Base, TimestampMixin):
    """Per-user canonical person / employee contact record."""

    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    full_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    first_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    department: Mapped[str | None] = mapped_column(String(160), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    source: Mapped[str] = mapped_column(
        String(32), default="user_supplied", nullable=False, index=True
    )
    eligibility_status: Mapped[str] = mapped_column(
        String(32), default="verified", nullable=False, index=True
    )
    relationship_label: Mapped[str] = mapped_column(
        String(32), default="unknown", nullable=False, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_contacted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    emails: Mapped[list["ContactEmail"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan"
    )
    evidence: Mapped[list["OutreachContactEvidence"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan"
    )
    events: Mapped[list["OutreachRelationshipEvent"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan"
    )


class ContactEmail(Base, TimestampMixin):
    """Normalized email identities linked to a canonical Contact."""

    __tablename__ = "contact_emails"
    __table_args__ = (
        UniqueConstraint("owner_id", "normalized_email", name="uq_owner_contact_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    contact: Mapped["Contact"] = relationship(back_populates="emails")


class OutreachSuppression(Base, TimestampMixin):
    """Per-user do-not-contact, unsubscribe, objection, and bounce suppression registry."""

    __tablename__ = "outreach_suppressions"
    __table_args__ = (
        UniqueConstraint("owner_id", "normalized_email", name="uq_owner_suppression_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OutreachContactEvidence(Base, TimestampMixin):
    """Provenance-backed relationship or enrichment evidence for a contact."""

    __tablename__ = "outreach_contact_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    contact: Mapped["Contact"] = relationship(back_populates="evidence")


class OutreachRelationshipEvent(Base):
    """Unified timeline event on a canonical contact."""

    __tablename__ = "outreach_relationship_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    related_company_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    related_campaign_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)

    contact: Mapped["Contact"] = relationship(back_populates="events")


class OutreachCampaign(Base, TimestampMixin):
    """Outreach campaign state machine supporting Job Referrals and relationship workflows."""

    __tablename__ = "outreach_campaigns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    campaign_type: Mapped[str] = mapped_column(
        String(32), default="job_referral", nullable=False, index=True
    )
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False, index=True)
    sending_mode: Mapped[str] = mapped_column(
        String(32), default="manual_approval", nullable=False
    )

    sender_email_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="SET NULL"), nullable=True
    )
    sender_account_ids_json: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    resume_profile_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("resume_profiles.id", ondelete="SET NULL"), nullable=True
    )
    attach_tailored_pdf: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)

    minimum_match_score: Mapped[float] = mapped_column(Float, default=65.0, nullable=False)
    maximum_match_score: Mapped[float | None] = mapped_column(Float, nullable=True, default=None)
    max_job_age_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    weekly_interval_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    campaign_lifetime_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    recipient_cooldown_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    location_scope: Mapped[str] = mapped_column(
        String(32), default="eligible_only", nullable=False
    )
    target_all_matching_companies: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    followup_policy_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_discovery_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_discovery_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_sending_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    auto_send_authorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_send_authorized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    auto_send_revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    auto_send_daily_limit: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)

    companies: Mapped[list["OutreachCampaignCompany"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )
    recipients: Mapped[list["OutreachRecipient"]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class OutreachCampaignCompany(Base, TimestampMixin):
    """Explicit target companies attached to a campaign."""

    __tablename__ = "outreach_campaign_companies"
    __table_args__ = (
        UniqueConstraint("campaign_id", "company_id", name="uq_outreach_campaign_company"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )

    campaign: Mapped["OutreachCampaign"] = relationship(back_populates="companies")


class ReferralCampaignJobMatch(Base, TimestampMixin):
    """Snapshot of evaluated jobs per referral campaign with 65%/30-day audit evidence."""

    __tablename__ = "referral_campaign_job_matches"
    __table_args__ = (
        Index(
            "uq_referral_campaign_job_not_null",
            "campaign_id",
            "job_posting_id",
            unique=True,
            sqlite_where=text("job_posting_id IS NOT NULL"),
            postgresql_where=text("job_posting_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_posting_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    company_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    resume_profile_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("resume_profiles.id", ondelete="SET NULL"), nullable=True
    )
    job_match_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_matches.id", ondelete="SET NULL"), nullable=True
    )
    match_score: Mapped[float] = mapped_column(Float, nullable=False)
    score_evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    job_posted_at_snapshot: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    job_title_snapshot: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    company_name_snapshot: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    job_url_snapshot: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    eligibility_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    ineligibility_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class OutreachRecipient(Base, TimestampMixin):
    """Per-campaign recipient tracking, selected top job, and follow-up state."""

    __tablename__ = "outreach_recipients"
    __table_args__ = (
        UniqueConstraint("campaign_id", "normalized_email", name="uq_campaign_recipient_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    company_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    selected_job_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    selected_job_title_snapshot: Mapped[str | None] = mapped_column(String(512), nullable=True)
    tailoring_run_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("tailoring_runs.id", ondelete="SET NULL"), nullable=True
    )

    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    eligibility_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    sender_email_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="SET NULL"), nullable=True
    )
    email_thread_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_threads.id", ondelete="SET NULL"), nullable=True, index=True
    )

    first_contacted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_contacted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_followup_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sequence_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reply_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cooldown_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    campaign: Mapped["OutreachCampaign"] = relationship(back_populates="recipients")


class OutreachMessage(Base, TimestampMixin):
    """Outreach message draft, approval state, delivery status, and canonical thread reference."""

    __tablename__ = "outreach_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_recipients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email_account_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    email_thread_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_threads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    email_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_messages.id", ondelete="SET NULL"), nullable=True
    )
    job_posting_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="SET NULL"), nullable=True
    )
    tailoring_run_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("tailoring_runs.id", ondelete="SET NULL"), nullable=True
    )

    sequence_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    message_kind: Mapped[str] = mapped_column(String(32), default="initial", nullable=False)
    execution_mode: Mapped[str] = mapped_column(
        String(32), default="manual_approval", nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False, index=True)

    subject: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    body_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    fact_refs_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    warnings_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)

    rfc_message_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)

    approved_by_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


class OutreachFollowup(Base, TimestampMixin):
    """Scheduled conditional follow-up instance bound to an initial outreach recipient."""

    __tablename__ = "outreach_followups"
    __table_args__ = (
        UniqueConstraint("recipient_id", "sequence_step", name="uq_recipient_followup_step"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_recipients.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_outreach_message_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_messages.id", ondelete="CASCADE"), nullable=False
    )
    email_thread_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("email_threads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sequence_step: Mapped[int] = mapped_column(Integer, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="planned", nullable=False, index=True)
    stop_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approval_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    outreach_message_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("outreach_messages.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OutreachApproval(Base):
    """Immutable approval and automatic-sending authorization ledger."""

    __tablename__ = "outreach_approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approver_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    policy_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


class OutreachOutcome(Base, TimestampMixin):
    """Referral, interview, recruiter conversation, and opportunity outcomes."""

    __tablename__ = "outreach_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("outreach_recipients.id", ondelete="SET NULL"), nullable=True
    )
    contact_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True
    )
    company_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    job_posting_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="SET NULL"), nullable=True
    )
    tailoring_run_id: Mapped[str | None] = mapped_column(
        String(120), ForeignKey("tailoring_runs.id", ondelete="SET NULL"), nullable=True
    )
    outcome_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="recorded", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )


class OutreachCampaignRun(Base):
    """Weekly discovery and campaign execution run log."""

    __tablename__ = "outreach_campaign_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_type: Mapped[str] = mapped_column(String(32), default="discovery", nullable=False)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)

    jobs_scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    jobs_eligible: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recipients_eligible: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    messages_created: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    messages_sent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    messages_blocked: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)


class OutreachIdempotency(Base):
    """Generic operation idempotency registry scoped per user."""

    __tablename__ = "outreach_idempotency"
    __table_args__ = (
        UniqueConstraint(
            "owner_id", "operation_type", "idempotency_key", name="uq_outreach_idempotency"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    entity_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class OutreachAuditLog(Base):
    """Structured security and campaign audit log (never stores credentials or full bodies)."""

    __tablename__ = "outreach_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    campaign_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("outreach_campaigns.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    summary: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
