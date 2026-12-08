"""SQLAlchemy ORM models for company domains, connected email accounts, threads, and messages."""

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


class CompanyDomain(Base, TimestampMixin):
    """Corporate domain registry mapping email/web domains to canonical companies."""

    __tablename__ = "company_domains"
    __table_args__ = (
        UniqueConstraint("company_id", "domain", name="uq_company_domain"),
        Index("ix_company_domains_domain_status", "domain", "verification_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    domain_type: Mapped[str] = mapped_column(String(32), default="primary", nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)


class EmailAccount(Base, TimestampMixin):
    """Per-user connected Gmail/IMAP+SMTP account with Fernet-encrypted credentials."""

    __tablename__ = "email_accounts"
    __table_args__ = (
        UniqueConstraint("owner_id", "email_address", name="uq_owner_email_account"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), default="gmail_app_password", nullable=False)
    email_address: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    imap_host: Mapped[str] = mapped_column(String(255), default="imap.gmail.com", nullable=False)
    imap_port: Mapped[int] = mapped_column(Integer, default=993, nullable=False)
    smtp_host: Mapped[str] = mapped_column(String(255), default="smtp.gmail.com", nullable=False)
    smtp_port: Mapped[int] = mapped_column(Integer, default=465, nullable=False)
    use_tls: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    encrypted_credential: Mapped[str] = mapped_column(Text, nullable=False)
    sync_window_days: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    daily_send_limit: Mapped[int] = mapped_column(Integer, default=50, nullable=False)

    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    sync_states: Mapped[list["EmailSyncState"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )


class EmailSyncState(Base, TimestampMixin):
    """Per-folder IMAP UID and UIDVALIDITY sync checkpoint."""

    __tablename__ = "email_sync_states"
    __table_args__ = (
        UniqueConstraint("email_account_id", "folder_name", name="uq_account_sync_folder"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    folder_name: Mapped[str] = mapped_column(String(160), nullable=False)
    uidvalidity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_uid: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    account: Mapped["EmailAccount"] = relationship(back_populates="sync_states")


class EmailThread(Base, TimestampMixin):
    """Conversation thread grouping inbound and outbound messages."""

    __tablename__ = "email_threads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_normalized: Mapped[str] = mapped_column(String(512), default="", nullable=False, index=True)
    provider_thread_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    root_message_id: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
    message_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    messages: Mapped[list["EmailMessage"]] = relationship(
        back_populates="thread",
        cascade="all, delete-orphan",
        order_by="EmailMessage.sent_at.asc()",
    )


class EmailMessage(Base, TimestampMixin):
    """Canonical synced or sent email message with RFC headers and deduplication keys."""

    __tablename__ = "email_messages"
    __table_args__ = (
        Index(
            "uq_email_msg_rfc_id_not_null",
            "owner_id",
            "email_account_id",
            "rfc_message_id",
            unique=True,
            sqlite_where=text("rfc_message_id IS NOT NULL"),
            postgresql_where=text("rfc_message_id IS NOT NULL"),
        ),
        Index(
            "ix_email_msg_account_fingerprint",
            "email_account_id",
            "fallback_fingerprint",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email_account_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    thread_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_threads.id", ondelete="CASCADE"), nullable=False, index=True
    )

    direction: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    folder_name: Mapped[str] = mapped_column(String(160), default="INBOX", nullable=False)
    imap_uid: Mapped[int | None] = mapped_column(Integer, nullable=True)

    rfc_message_id: Mapped[str | None] = mapped_column(String(512), nullable=True)
    fallback_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    in_reply_to: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    references_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    from_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    from_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reply_to_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    return_path_email: Mapped[str | None] = mapped_column(String(320), nullable=True)

    subject: Mapped[str] = mapped_column(String(1024), default="", nullable=False)
    snippet: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    body_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    body_html_sanitized: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_headers_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    is_bounce: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_auto_reply: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    classification_status: Mapped[str] = mapped_column(
        String(32), default="unclassified", nullable=False
    )
    email_category: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    thread: Mapped["EmailThread"] = relationship(back_populates="messages")
    participants: Mapped[list["EmailParticipant"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )
    attachments: Mapped[list["EmailAttachment"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )
    associations: Mapped[list["EmailJobAssociation"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class EmailParticipant(Base):
    """Normalized From/To/CC/BCC/Reply-To participant extracted from an email message."""

    __tablename__ = "email_participants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email_message_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    email_address: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    message: Mapped["EmailMessage"] = relationship(back_populates="participants")


class EmailAttachment(Base):
    """Attachment metadata (inbound fetched on demand via IMAP; outbound optional local ref)."""

    __tablename__ = "email_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email_message_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(160), default="application/octet-stream", nullable=False
    )
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imap_part_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    message: Mapped["EmailMessage"] = relationship(back_populates="attachments")


class EmailJobAssociation(Base, TimestampMixin):
    """Many-to-many association linking synced emails to companies and job postings."""

    __tablename__ = "email_job_associations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email_message_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("email_messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    job_posting_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    job_title_snapshot: Mapped[str | None] = mapped_column(String(512), nullable=True)
    extracted_req_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    extracted_event_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    match_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(32), default="auto_linked", nullable=False, index=True
    )

    message: Mapped["EmailMessage"] = relationship(back_populates="associations")
