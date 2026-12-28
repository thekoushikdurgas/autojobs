"""Pydantic v2 request and response schemas for Mail APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.mail.parser import normalize_email


def _validate_email_address(value: str) -> str:
    norm = normalize_email(value)
    if not norm:
        raise ValueError("Invalid email address")
    return norm


EmailString = Annotated[str, AfterValidator(_validate_email_address)]


class EmailAccountCreate(BaseModel):
    email_address: EmailString
    app_password: str = Field(..., min_length=6, max_length=256)
    display_name: str | None = Field(default=None, max_length=255)
    provider: str = Field(default="gmail_app_password", max_length=32)
    imap_host: str = Field(default="imap.gmail.com", max_length=255)
    imap_port: int = Field(default=993, ge=1, le=65535)
    smtp_host: str = Field(default="smtp.gmail.com", max_length=255)
    smtp_port: int = Field(default=465, ge=1, le=65535)
    use_tls: bool = True
    sync_window_days: int = Field(default=90, ge=0, le=3650)
    daily_send_limit: int = Field(default=50, ge=1, le=200)
    verify_connection: bool = True


class EmailAccountPatch(BaseModel):
    display_name: str | None = Field(default=None, max_length=255)
    sync_window_days: int | None = Field(default=None, ge=0, le=3650)
    daily_send_limit: int | None = Field(default=None, ge=1, le=200)
    status: str | None = Field(default=None, pattern="^(active|paused)$")
    app_password: str | None = Field(default=None, min_length=6, max_length=256)
    imap_host: str | None = Field(default=None, max_length=255)
    imap_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_host: str | None = Field(default=None, max_length=255)
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    use_tls: bool | None = None


class EmailAccountResponse(BaseModel):
    id: int
    owner_id: int
    provider: str
    email_address: str
    display_name: str | None
    imap_host: str
    imap_port: int
    smtp_host: str
    smtp_port: int
    use_tls: bool
    sync_window_days: int
    daily_send_limit: int
    status: str
    last_sync_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class EmailAccountConnectResponse(BaseModel):
    account: EmailAccountResponse
    discovered_folders: list[str] = Field(default_factory=list)


class EmailParticipantResponse(BaseModel):
    id: int
    role: str
    email_address: str
    normalized_email: str
    display_name: str | None
    domain: str


class EmailAttachmentResponse(BaseModel):
    id: int
    filename: str
    content_type: str
    size_bytes: int
    downloadable: bool = False


class EmailJobAssociationResponse(BaseModel):
    id: int
    email_message_id: int
    email_account_id: int | None = None
    account_email: str | None = None
    company_id: int | None
    company_name: str | None = None
    job_posting_id: int | None
    job_title_snapshot: str | None
    match_score: float | None = None
    extracted_req_id: str | None
    extracted_event_type: str | None
    confidence: float
    match_reason: str
    review_status: str
    email_subject: str | None = None
    from_email: str | None = None
    sent_at: datetime | None = None


class EmailMessageResponse(BaseModel):
    id: int
    email_account_id: int
    account_email: str | None = None
    thread_id: int
    direction: str
    folder_name: str
    rfc_message_id: str | None
    in_reply_to: str | None
    from_email: str
    from_name: str | None
    subject: str
    snippet: str
    body_text: str
    body_html_sanitized: str | None
    sent_at: datetime | None
    received_at: datetime | None
    is_bounce: bool
    is_auto_reply: bool
    classification_status: str
    email_category: str | None
    participants: list[EmailParticipantResponse] = Field(default_factory=list)
    attachments: list[EmailAttachmentResponse] = Field(default_factory=list)
    associations: list[EmailJobAssociationResponse] = Field(default_factory=list)


class EmailFolderSummaryResponse(BaseModel):
    folder_name: str
    message_count: int
    thread_count: int


class EmailThreadSummaryResponse(BaseModel):
    id: int
    email_account_id: int
    account_email: str | None = None
    subject: str
    snippet: str
    last_message_at: datetime
    message_count: int
    latest_direction: str | None = None
    latest_from_email: str | None = None
    latest_sender_name: str | None = None
    email_category: str | None = None
    folders: list[str] = Field(default_factory=list)
    participants: list[str] = Field(default_factory=list)
    linked_companies: list[str] = Field(default_factory=list)
    linked_job_ids: list[int] = Field(default_factory=list)


class EmailThreadDetailResponse(BaseModel):
    id: int
    email_account_id: int
    account_email: str | None = None
    subject_normalized: str
    last_message_at: datetime
    message_count: int
    messages: list[EmailMessageResponse]


class CompanyDomainCreate(BaseModel):
    company_id: int
    domain: str = Field(..., min_length=3, max_length=255)
    domain_type: str = Field(default="primary", max_length=32)
    verification_status: str = Field(default="verified", pattern="^(verified|inferred|pending)$")


class CompanyDomainResponse(BaseModel):
    id: int
    company_id: int
    company_name: str | None = None
    domain: str
    domain_type: str
    verification_status: str
    source: str
    confidence_score: float
    first_seen_at: datetime
    last_seen_at: datetime
    is_active: bool


class AssociationReviewRequest(BaseModel):
    action: str = Field(..., pattern="^(verify|reject)$")
    job_posting_id: int | None = None


class AssociationBulkReviewRequest(BaseModel):
    action: str = Field(..., pattern="^(verify|reject)$")
    association_ids: list[int] | None = None
    dismiss_generic: bool = False
