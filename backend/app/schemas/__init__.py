"""Pydantic v2 request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=120)
    password: str = Field(..., min_length=1, max_length=256)


class AdminUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class CompanySourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    source_type: str
    source_url: str
    config_json: dict[str, Any]
    is_enabled: bool
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    consecutive_failures: int
    last_raw_html_hash: str | None = None
    last_listing_hash: str | None = None


class CompanyCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    careers_url: str = Field(..., min_length=8, max_length=1024)
    source_type: str | None = None
    config_json: dict[str, Any] = Field(default_factory=dict)
    is_enabled: bool = True
    notes: str | None = None


class CompanyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    careers_url: str | None = Field(default=None, min_length=8, max_length=1024)
    source_type: str | None = None
    config_json: dict[str, Any] | None = None
    is_enabled: bool | None = None
    notes: str | None = None


class CompanyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    careers_url: str
    is_enabled: bool
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
    sources: list[CompanySourceResponse] = Field(default_factory=list)


class JobMatchSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_version: int
    total_score: float
    skills_score: float
    responsibilities_score: float
    experience_score: float
    title_score: float
    matched_skills_json: list[str]
    missing_skills_json: list[str]
    mandatory_blockers_json: list[str]
    explanation_json: dict[str, Any]
    is_eligible_for_alert: bool
    scored_at: datetime


class JobSnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None = None
    locations_json: list[str]
    work_mode: str
    apply_url: str | None = None
    content_hash: str
    captured_at: datetime


class JobEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    details_json: dict[str, Any]
    created_at: datetime


class JobListItem(BaseModel):
    id: int
    company_id: int
    company_name: str
    source_job_id: str | None = None
    title: str
    locations: list[str]
    work_mode: str
    employment_type: str | None = None
    experience_text: str | None = None
    job_url: str | None = None
    apply_url: str | None = None
    status: str
    repost_of_job_id: int | None = None
    location_eligibility: str
    location_reason: str | None = None
    first_seen_at: datetime
    last_seen_at: datetime
    latest_score: float | None = None
    is_eligible_for_alert: bool = False


class JobDetailResponse(JobListItem):
    description: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    source_published_at: datetime | None = None
    closed_at: datetime | None = None
    latest_match: JobMatchSummary | None = None
    snapshots: list[JobSnapshotResponse] = Field(default_factory=list)
    events: list[JobEventResponse] = Field(default_factory=list)


class ResumeProfileCreateRequest(BaseModel):
    raw_text: str = ""
    skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    target_titles: list[str] = Field(default_factory=list)
    years_of_experience: float = Field(default=2.0, ge=0.0, le=50.0)
    education: list[str] = Field(default_factory=list)


class ResumeProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version: int
    is_active: bool
    filename: str | None = None
    raw_text: str
    skills_json: list[str]
    responsibilities_json: list[str]
    target_titles_json: list[str]
    years_of_experience: float
    education_json: list[str]
    created_at: datetime


class MonitoringRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_source_id: int
    company_name: str | None = None
    source_type: str | None = None
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    duration_ms: int | None = None
    jobs_discovered: int
    jobs_inserted: int
    jobs_updated: int
    jobs_closed: int
    jobs_reposted: int
    error_message: str | None = None


class NotificationLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    outbox_id: int | None = None
    job_posting_id: int | None = None
    channel: str
    status: str
    http_status: int | None = None
    external_message_id: str | None = None
    error_message: str | None = None
    sent_at: datetime


class NotificationOutboxResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_event_id: int | None = None
    job_posting_id: int | None = None
    channel: str
    idempotency_key: str
    payload_json: dict[str, Any]
    status: str
    attempt_count: int
    next_retry_at: datetime | None = None
    last_error: str | None = None
    created_at: datetime
    updated_at: datetime


class SettingsUpdateRequest(BaseModel):
    monitoring_interval_seconds: int | None = Field(default=None, ge=60, le=86400)
    match_threshold: float | None = Field(default=None, ge=0.0, le=100.0)
    score_weights: dict[str, float] | None = None
    location_policy: dict[str, Any] | None = None
    closure_confirmation_runs: int | None = Field(default=None, ge=1, le=20)
    notify_on_material_update: bool | None = None
    display_timezone: str | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    clear_telegram_bot_token: bool = False
    clear_telegram_chat_id: bool = False
