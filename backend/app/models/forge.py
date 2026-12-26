"""SQLAlchemy models for ResumeForge verified career profiles and tailoring runs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, utcnow


class VerifiedCareerProfileModel(Base, TimestampMixin):
    __tablename__ = "verified_career_profiles"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    candidate_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    profile_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class TailoringRunModel(Base, TimestampMixin):
    __tablename__ = "tailoring_runs"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    profile_id: Mapped[str | None] = mapped_column(
        String(120),
        ForeignKey("verified_career_profiles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    job_posting_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("job_postings.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    company: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), default="", nullable=False)

    # Application tracking status: Saved | Applied | Interview | Offer | Rejected
    application_status: Mapped[str] = mapped_column(
        String(32), default="Saved", nullable=False, index=True
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Execution status: running | completed | failed
    run_status: Mapped[str] = mapped_column(
        String(32), default="running", nullable=False, index=True
    )
    current_stage: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    model_used: Mapped[str] = mapped_column(String(160), default="", nullable=False)

    coverage_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    factual_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    passes_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Auto-link & PDF metadata
    trigger_source: Mapped[str] = mapped_column(
        String(32), default="manual", nullable=False, index=True
    )
    match_score_snapshot: Mapped[float | None] = mapped_column(Float, nullable=True)
    pdf_ready: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pdf_page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    compile_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    events_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
