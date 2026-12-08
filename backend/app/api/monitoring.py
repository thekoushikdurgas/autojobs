"""Monitoring overview, worker health, and run history endpoints."""

from __future__ import annotations

from datetime import timedelta
import os
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, require_admin
from app.database import get_db
from app.models.auth import User
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.models.monitoring import MonitoringRun
from app.models.notification import NotificationLog
from app.schemas import MonitoringRunResponse
from app.workers.scheduler_tasks import get_worker_heartbeat

router = APIRouter(prefix="/api/v1/monitoring", tags=["monitoring"])


@router.get("/overview")
async def api_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    since_24h = utcnow() - timedelta(hours=24)

    total_companies = int((await db.execute(select(func.count(Company.id)))).scalar() or 0)
    active_companies = int(
        (
            await db.execute(select(func.count(Company.id)).where(Company.is_enabled.is_(True)))
        ).scalar()
        or 0
    )
    total_jobs = int((await db.execute(select(func.count(JobPosting.id)))).scalar() or 0)
    open_jobs = int(
        (
            await db.execute(select(func.count(JobPosting.id)).where(JobPosting.status == "open"))
        ).scalar()
        or 0
    )
    eligible_jobs = int(
        (
            await db.execute(
                select(func.count(JobPosting.id)).where(
                    JobPosting.location_eligibility == "eligible",
                    JobPosting.status == "open",
                )
            )
        ).scalar()
        or 0
    )
    high_match_jobs = int(
        (
            await db.execute(
                select(func.count(func.distinct(JobMatch.job_posting_id)))
                .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
                .where(
                    ResumeProfile.owner_id == user.id,
                    JobMatch.is_eligible_for_alert.is_(True),
                )
            )
        ).scalar()
        or 0
    )
    alerts_24h = int(
        (
            await db.execute(
                select(func.count(NotificationLog.id)).where(
                    NotificationLog.owner_id == user.id,
                    NotificationLog.status == "sent",
                    NotificationLog.sent_at >= since_24h,
                )
            )
        ).scalar()
        or 0
    )
    failing_sources = int(
        (
            await db.execute(
                select(func.count(CompanySource.id))
                .join(Company, CompanySource.company_id == Company.id)
                .where(
                    Company.is_enabled.is_(True),
                    CompanySource.is_enabled.is_(True),
                    CompanySource.consecutive_failures > 0,
                )
            )
        ).scalar()
        or 0
    )

    active_workers = 0
    try:
        from app.workers.celery_app import celery_app

        inspected = celery_app.control.inspect(timeout=0.5).active() or {}
        active_workers = sum(len(tasks or []) for tasks in inspected.values())
    except Exception:
        active_workers = 0

    return {
        "total_companies": total_companies,
        "active_companies": active_companies,
        "total_jobs": total_jobs,
        "open_jobs": open_jobs,
        "eligible_jobs": eligible_jobs,
        "high_match_jobs": high_match_jobs,
        "alerts_sent_24h": alerts_24h,
        "failing_sources": failing_sources,
        "worker_heartbeat": get_worker_heartbeat(),
        "worker_scaling": {
            "active_workers": active_workers,
            "min_workers": 0,
            "max_workers": total_companies,
            "cpu_count": os.cpu_count() or 1,
        },
    }


@router.get("/runs", response_model=list[MonitoringRunResponse])
async def api_monitoring_runs(
    limit: int = Query(default=50, ge=1, le=200),
    status_filter: str | None = Query(default=None, alias="status"),
    sort_by: str = Query(default="started_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[MonitoringRunResponse]:
    stmt = select(MonitoringRun).options(
        selectinload(MonitoringRun.company_source).selectinload(CompanySource.company)
    )
    if status_filter:
        stmt = stmt.where(MonitoringRun.status == status_filter)

    order_fn = asc if sort_dir == "asc" else desc
    sort_key = (sort_by or "started_at").strip().lower()
    if sort_key == "company":
        stmt = stmt.outerjoin(
            CompanySource, MonitoringRun.company_source_id == CompanySource.id
        ).outerjoin(Company, CompanySource.company_id == Company.id)
        sort_col = func.lower(Company.name)
    elif sort_key == "adapter":
        stmt = stmt.outerjoin(CompanySource, MonitoringRun.company_source_id == CompanySource.id)
        sort_col = func.lower(CompanySource.source_type)
    else:
        sort_map = {
            "started_at": MonitoringRun.started_at,
            "duration_ms": MonitoringRun.duration_ms,
            "jobs_discovered": MonitoringRun.jobs_discovered,
            "status": func.lower(MonitoringRun.status),
            "error_message": func.lower(MonitoringRun.error_message),
        }
        sort_col = sort_map.get(sort_key, MonitoringRun.started_at)

    stmt = stmt.order_by(order_fn(sort_col).nullslast(), desc(MonitoringRun.id)).limit(limit)
    res = await db.execute(stmt)
    runs = res.scalars().all()
    return [
        MonitoringRunResponse(
            id=r.id,
            company_source_id=r.company_source_id,
            company_name=(
                r.company_source.company.name
                if r.company_source and r.company_source.company
                else None
            ),
            source_type=r.company_source.source_type if r.company_source else None,
            status=r.status,
            started_at=r.started_at,
            finished_at=r.finished_at,
            duration_ms=r.duration_ms,
            jobs_discovered=r.jobs_discovered,
            jobs_inserted=r.jobs_inserted,
            jobs_updated=r.jobs_updated,
            jobs_closed=r.jobs_closed,
            jobs_reposted=r.jobs_reposted,
            error_message=r.error_message,
        )
        for r in runs
    ]
