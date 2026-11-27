"""Job posting, snapshot, and lifecycle event models."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, utcnow

if TYPE_CHECKING:
    from app.models.company import Company
    from app.models.matching import JobMatch


class JobPosting(Base, TimestampMixin):
    __tablename__ = "job_postings"
    __table_args__ = (
        Index(
            "uq_source_job_id_not_null",
            "company_source_id",
            "source_job_id",
            unique=True,
            sqlite_where=text("source_job_id IS NOT NULL"),
            postgresql_where=text("source_job_id IS NOT NULL"),
        ),
        Index("ix_job_source_fingerprint", "company_source_id", "fingerprint"),
        Index("ix_job_status_first_seen", "status", "first_seen_at"),
        Index("ix_job_location_eligibility", "location_eligibility"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_source_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("company_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )

    source_job_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    locations_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    work_mode: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    employment_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    experience_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    experience_min_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    experience_max_years: Mapped[float | None] = mapped_column(Float, nullable=True)
    required_skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    job_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    apply_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    missing_run_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False, index=True)
    repost_of_job_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="SET NULL"), nullable=True
    )

    location_eligibility: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )
    location_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    company: Mapped["Company"] = relationship(back_populates="jobs")  # type: ignore[name-defined]
    snapshots: Mapped[list["JobSnapshot"]] = relationship(
        back_populates="job_posting",
        cascade="all, delete-orphan",
        order_by="JobSnapshot.captured_at.desc()",
    )
    events: Mapped[list["JobEvent"]] = relationship(
        back_populates="job_posting",
        cascade="all, delete-orphan",
        order_by="JobEvent.created_at.desc()",
    )
    matches: Mapped[list["JobMatch"]] = relationship(  # type: ignore[name-defined]
        back_populates="job_posting",
        cascade="all, delete-orphan",
        order_by="JobMatch.scored_at.desc()",
    )


class JobSnapshot(Base):
    __tablename__ = "job_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_posting_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    locations_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    work_mode: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    apply_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    job_posting: Mapped["JobPosting"] = relationship(back_populates="snapshots")


class JobEvent(Base):
    __tablename__ = "job_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_posting_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    job_posting: Mapped["JobPosting"] = relationship(back_populates="events")
