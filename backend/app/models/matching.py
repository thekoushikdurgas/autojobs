"""Resume profile and explainable job match models."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, utcnow

if TYPE_CHECKING:
    from app.models.job import JobPosting


class ResumeProfile(Base):
    __tablename__ = "resume_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)

    skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    responsibilities_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    target_titles_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    years_of_experience: Mapped[float] = mapped_column(Float, default=2.0, nullable=False)
    education_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class JobMatch(Base):
    __tablename__ = "job_matches"
    __table_args__ = (
        Index("ix_job_match_score", "total_score"),
        Index("ix_job_match_job_profile", "job_posting_id", "resume_profile_id"),
        # Speeds score-sorted job list: filter by resume then order by score.
        Index("ix_job_match_resume_score", "resume_profile_id", "total_score"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_posting_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    resume_profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("resume_profiles.id", ondelete="CASCADE"), nullable=False
    )
    profile_version: Mapped[int] = mapped_column(Integer, nullable=False)

    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    skills_score: Mapped[float] = mapped_column(Float, nullable=False)
    responsibilities_score: Mapped[float] = mapped_column(Float, nullable=False)
    experience_score: Mapped[float] = mapped_column(Float, nullable=False)
    title_score: Mapped[float] = mapped_column(Float, nullable=False)

    matched_skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_skills_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    mandatory_blockers_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    explanation_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    is_eligible_for_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    job_posting: Mapped["JobPosting"] = relationship(back_populates="matches")  # type: ignore[name-defined]
    resume_profile: Mapped["ResumeProfile"] = relationship()
