"""Maintenance services: smart auto-pause of failing companies and 30-day job purging."""

from __future__ import annotations

import logging
import re
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.job import JobPosting

logger = logging.getLogger(__name__)

_HARD_ERROR_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(401|403|404|410|451)\b"),
    re.compile(r"forbidden|not found|gone|unauthorized", re.IGNORECASE),
    re.compile(r"name or service not known|getaddrinfo|nodename nor servname", re.IGNORECASE),
    re.compile(
        r"certificate_verify_failed|tlsv1_unrecognized_name|sslv3_alert_handshake_failure|sslerror|ssl:",
        re.IGNORECASE,
    ),
    re.compile(r"UnsafeURLError", re.IGNORECASE),
)


def is_hard_source_error(error_message: str | None) -> bool:
    """Return True if an error indicates a permanent/hard failure (403/404/410/DNS/SSL)."""
    if not error_message:
        return False
    return any(p.search(error_message) for p in _HARD_ERROR_PATTERNS)


def should_auto_pause_source(
    error_message: str | None,
    consecutive_failures: int,
    *,
    auto_pause_on_hard_error: bool = True,
    transient_failure_threshold: int = 3,
) -> tuple[bool, str | None]:
    """Determine if a source should be auto-paused and return (should_pause, reason)."""
    if auto_pause_on_hard_error and is_hard_source_error(error_message):
        return True, "hard_error"
    if consecutive_failures >= max(1, int(transient_failure_threshold)):
        return True, f"consecutive_failures>={transient_failure_threshold}"
    return False, None


async def auto_pause_failing_companies(
    db: AsyncSession,
    *,
    auto_pause_on_hard_error: bool = True,
    transient_failure_threshold: int = 3,
) -> dict[str, int]:
    """Sweep active sources with errors and pause those meeting the auto-pause policy."""
    rows = (
        await db.execute(
            select(CompanySource)
            .join(Company, CompanySource.company_id == Company.id)
            .options(selectinload(CompanySource.company).selectinload(Company.sources))
            .where(
                CompanySource.is_enabled.is_(True),
                CompanySource.consecutive_failures > 0,
            )
        )
    ).scalars().all()

    paused_sources = 0
    paused_companies = 0
    hard_paused = 0
    transient_paused = 0

    for src in rows:
        should_pause, reason = should_auto_pause_source(
            src.last_error,
            src.consecutive_failures or 0,
            auto_pause_on_hard_error=auto_pause_on_hard_error,
            transient_failure_threshold=transient_failure_threshold,
        )
        if not should_pause:
            continue

        src.is_enabled = False
        paused_sources += 1
        if reason == "hard_error":
            hard_paused += 1
        else:
            transient_paused += 1

        company = src.company
        if company is not None and company.is_enabled:
            if not any(s.is_enabled for s in company.sources):
                company.is_enabled = False
                paused_companies += 1

    await db.flush()
    return {
        "paused_sources": paused_sources,
        "paused_companies": paused_companies,
        "hard_error_paused": hard_paused,
        "transient_paused": transient_paused,
    }


async def purge_expired_jobs(
    db: AsyncSession,
    *,
    retention_days: int = 30,
    batch_size: int = 500,
) -> int:
    """Delete JobPosting rows older than `retention_days` in safe batches.

    Age is evaluated as COALESCE(source_published_at, first_seen_at) < now() - retention_days.
    Cascades cleanly to job_snapshots, job_events, job_matches, and notification_outbox
    while notification_logs.job_posting_id is safely set to NULL.
    """
    days = max(1, int(retention_days))
    cutoff = utcnow() - timedelta(days=days)
    age_expr = func.coalesce(JobPosting.source_published_at, JobPosting.first_seen_at)

    total_deleted = 0
    while True:
        id_rows = (
            await db.execute(
                select(JobPosting.id)
                .where(age_expr < cutoff)
                .order_by(JobPosting.id)
                .limit(batch_size)
            )
        ).scalars().all()
        if not id_rows:
            break
        await db.execute(delete(JobPosting).where(JobPosting.id.in_(id_rows)))
        await db.flush()
        total_deleted += len(id_rows)

    return total_deleted
