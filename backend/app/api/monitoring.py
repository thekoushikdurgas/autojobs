"""Monitoring overview, worker health, and run history endpoints."""

from __future__ import annotations

import asyncio
import os
from datetime import timedelta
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
from app.services.cache import api_cache
from app.workers.scheduler_tasks import get_worker_heartbeat

router = APIRouter(prefix="/api/v1/monitoring", tags=["monitoring"])


def _inspect_active_workers() -> int:
    try:
        from app.workers.celery_app import celery_app

        inspected = celery_app.control.inspect(timeout=1.2).active() or {}
        return sum(len(tasks or []) for tasks in inspected.values())
    except Exception:
        return 0


@router.get("/overview")
async def api_overview(
    user: User = Depends(get_current_user),
) -> dict[str, object]:
    from app import database as db_module

    async def _load() -> dict[str, object]:
        since_24h = utcnow() - timedelta(hours=24)

        # Short-lived session: release the pool connection BEFORE Redis/Celery probes.
        # Combine all aggregate counts into a single SQL round-trip to minimize WAN/pool latency.
        async with db_module.AsyncSessionLocal() as db:
            row = (
                await db.execute(
                    select(
                        select(func.count(Company.id))
                        .scalar_subquery()
                        .label("total_companies"),
                        select(func.count(Company.id))
                        .where(Company.is_enabled.is_(True))
                        .scalar_subquery()
                        .label("active_companies"),
                        select(func.count(JobPosting.id))
                        .scalar_subquery()
                        .label("total_jobs"),
                        select(func.count(JobPosting.id))
                        .where(JobPosting.status == "open")
                        .scalar_subquery()
                        .label("open_jobs"),
                        select(func.count(JobPosting.id))
                        .where(
                            JobPosting.status == "open",
                            JobPosting.location_eligibility == "eligible",
                        )
                        .scalar_subquery()
                        .label("eligible_jobs"),
                        select(func.count(func.distinct(JobMatch.job_posting_id)))
                        .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
                        .where(
                            ResumeProfile.owner_id == user.id,
                            JobMatch.is_eligible_for_alert.is_(True),
                        )
                        .scalar_subquery()
                        .label("high_match_jobs"),
                        select(func.count(NotificationLog.id))
                        .where(
                            NotificationLog.owner_id == user.id,
                            NotificationLog.status == "sent",
                            NotificationLog.sent_at >= since_24h,
                        )
                        .scalar_subquery()
                        .label("alerts_24h"),
                        select(func.count(CompanySource.id))
                        .join(Company, CompanySource.company_id == Company.id)
                        .where(
                            Company.is_enabled.is_(True),
                            CompanySource.is_enabled.is_(True),
                            CompanySource.consecutive_failures > 0,
                        )
                        .scalar_subquery()
                        .label("failing_sources"),
                    )
                )
            ).one()
            total_companies = int(row.total_companies or 0)
            active_companies = int(row.active_companies or 0)
            total_jobs = int(row.total_jobs or 0)
            open_jobs = int(row.open_jobs or 0)
            eligible_jobs = int(row.eligible_jobs or 0)
            high_match_jobs = int(row.high_match_jobs or 0)
            alerts_24h = int(row.alerts_24h or 0)
            failing_sources = int(row.failing_sources or 0)
            await db.commit()

        async def _get_active_workers() -> int:
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(_inspect_active_workers),
                    timeout=1.5,
                )
            except Exception:
                return 0

        heartbeat, active_workers = await asyncio.gather(
            asyncio.to_thread(get_worker_heartbeat),
            _get_active_workers(),
        )

        return {
            "total_companies": total_companies,
            "active_companies": active_companies,
            "total_jobs": total_jobs,
            "open_jobs": open_jobs,
            "eligible_jobs": eligible_jobs,
            "high_match_jobs": high_match_jobs,
            "alerts_sent_24h": alerts_24h,
            "failing_sources": failing_sources,
            "worker_heartbeat": heartbeat,
            "worker_scaling": {
                "active_workers": active_workers,
                "min_workers": 0,
                "max_workers": total_companies,
                "cpu_count": os.cpu_count() or 1,
            },
        }

    # Align with HTTP middleware monitoring TTL so warm hits stay in-process.
    return await api_cache.get_or_load(f"monitoring:overview:{user.id}", 45.0, _load)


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
        selectinload(MonitoringRun.company_source)
        .load_only(
            CompanySource.id,
            CompanySource.company_id,
            CompanySource.source_type,
            CompanySource.source_url,
        )
        .selectinload(CompanySource.company)
        .load_only(Company.id, Company.name)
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

    async def _load_runs() -> list[MonitoringRunResponse]:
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
                source_url=r.company_source.source_url if r.company_source else None,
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

    cache_key = f"monitoring:runs:{limit}:{status_filter or ''}:{sort_key}:{sort_dir}"
    return await api_cache.get_or_load(cache_key, 10.0, _load_runs)
