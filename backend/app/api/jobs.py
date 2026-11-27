"""Job search, filtering, sorting, and detail API endpoints (SQL-backed pagination)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import String, asc, cast, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_admin
from app.database import get_db
from app.models.auth import AdminUser
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.schemas import (
    JobDetailResponse,
    JobEventResponse,
    JobListItem,
    JobMatchSummary,
    JobSnapshotResponse,
)

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.get("")
async def list_jobs(
    q: str | None = None,
    company_id: int | None = None,
    job_status: str | None = Query(default=None, alias="status"),
    location_eligibility: str | None = None,
    work_mode: str | None = None,
    min_score: float | None = None,
    reposted_only: bool = False,
    sort_by: str = Query(default="first_seen_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    # Latest match per job_posting_id via SQL window function (works on PostgreSQL and SQLite)
    ranked_matches = (
        select(
            JobMatch.job_posting_id.label("job_posting_id"),
            JobMatch.total_score.label("total_score"),
            JobMatch.is_eligible_for_alert.label("is_eligible_for_alert"),
            func.row_number()
            .over(
                partition_by=JobMatch.job_posting_id,
                order_by=(desc(JobMatch.scored_at), desc(JobMatch.id)),
            )
            .label("rn"),
        )
        .subquery("ranked_matches")
    )
    latest_match_sq = (
        select(
            ranked_matches.c.job_posting_id,
            ranked_matches.c.total_score,
            ranked_matches.c.is_eligible_for_alert,
        )
        .where(ranked_matches.c.rn == 1)
        .subquery("latest_match")
    )

    filters = []
    if q and q.strip():
        like = f"%{q.strip()}%"
        filters.append(or_(JobPosting.title.ilike(like), JobPosting.description.ilike(like)))
    if company_id is not None:
        filters.append(JobPosting.company_id == company_id)
    if job_status:
        filters.append(JobPosting.status == job_status)
    if location_eligibility:
        filters.append(JobPosting.location_eligibility == location_eligibility)
    if work_mode:
        filters.append(JobPosting.work_mode == work_mode)
    if reposted_only:
        filters.append(JobPosting.repost_of_job_id.is_not(None))
    if min_score is not None:
        filters.append(latest_match_sq.c.total_score >= min_score)

    count_stmt = (
        select(func.count(JobPosting.id))
        .select_from(JobPosting)
        .outerjoin(latest_match_sq, latest_match_sq.c.job_posting_id == JobPosting.id)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = int((await db.execute(count_stmt)).scalar() or 0)

    data_stmt = (
        select(
            JobPosting,
            latest_match_sq.c.total_score,
            latest_match_sq.c.is_eligible_for_alert,
        )
        .options(selectinload(JobPosting.company))
        .outerjoin(latest_match_sq, latest_match_sq.c.job_posting_id == JobPosting.id)
    )
    if filters:
        data_stmt = data_stmt.where(*filters)

    order_fn = asc if sort_dir == "asc" else desc
    sort_key = (sort_by or "first_seen_at").strip().lower()
    if sort_key in ("score", "latest_score"):
        data_stmt = data_stmt.order_by(
            order_fn(latest_match_sq.c.total_score).nullslast(),
            desc(JobPosting.first_seen_at),
            desc(JobPosting.id),
        )
    elif sort_key == "title":
        data_stmt = data_stmt.order_by(
            order_fn(func.lower(JobPosting.title)).nullslast(),
            desc(JobPosting.id),
        )
    elif sort_key == "location":
        data_stmt = data_stmt.order_by(
            order_fn(func.lower(cast(JobPosting.locations_json, String))).nullslast(),
            order_fn(func.lower(JobPosting.work_mode)).nullslast(),
            desc(JobPosting.id),
        )
    elif sort_key == "location_eligibility":
        data_stmt = data_stmt.order_by(
            order_fn(func.lower(JobPosting.location_eligibility)).nullslast(),
            desc(JobPosting.first_seen_at),
            desc(JobPosting.id),
        )
    elif sort_key == "status":
        data_stmt = data_stmt.order_by(
            order_fn(func.lower(JobPosting.status)).nullslast(),
            desc(JobPosting.first_seen_at),
            desc(JobPosting.id),
        )
    elif sort_key == "last_seen_at":
        data_stmt = data_stmt.order_by(
            order_fn(JobPosting.last_seen_at).nullslast(),
            desc(JobPosting.id),
        )
    else:
        data_stmt = data_stmt.order_by(
            order_fn(JobPosting.first_seen_at).nullslast(),
            desc(JobPosting.id),
        )

    data_stmt = data_stmt.offset(offset).limit(limit)
    rows = (await db.execute(data_stmt)).all()

    items: list[JobListItem] = []
    for job, score, is_eligible_for_alert in rows:
        items.append(
            JobListItem(
                id=job.id,
                company_id=job.company_id,
                company_name=job.company.name if job.company else f"Company #{job.company_id}",
                source_job_id=job.source_job_id,
                title=job.title,
                locations=job.locations_json,
                work_mode=job.work_mode,
                employment_type=job.employment_type,
                experience_text=job.experience_text,
                job_url=job.job_url,
                apply_url=job.apply_url,
                status=job.status,
                repost_of_job_id=job.repost_of_job_id,
                location_eligibility=job.location_eligibility,
                location_reason=job.location_reason,
                first_seen_at=job.first_seen_at,
                last_seen_at=job.last_seen_at,
                latest_score=float(score) if score is not None else None,
                is_eligible_for_alert=bool(is_eligible_for_alert) if is_eligible_for_alert is not None else False,
            )
        )

    return {"total": total, "items": [i.model_dump() for i in items]}


@router.get("/{job_id}", response_model=JobDetailResponse)
async def get_job_detail(
    job_id: int,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> JobDetailResponse:
    res = await db.execute(
        select(JobPosting)
        .options(
            selectinload(JobPosting.company),
            selectinload(JobPosting.matches),
            selectinload(JobPosting.snapshots),
            selectinload(JobPosting.events),
        )
        .where(JobPosting.id == job_id)
    )
    job = res.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    latest_match = job.matches[0] if job.matches else None
    return JobDetailResponse(
        id=job.id,
        company_id=job.company_id,
        company_name=job.company.name if job.company else f"Company #{job.company_id}",
        source_job_id=job.source_job_id,
        title=job.title,
        description=job.description,
        locations=job.locations_json,
        work_mode=job.work_mode,
        employment_type=job.employment_type,
        experience_text=job.experience_text,
        required_skills=job.required_skills_json,
        preferred_skills=job.preferred_skills_json,
        job_url=job.job_url,
        apply_url=job.apply_url,
        source_published_at=job.source_published_at,
        status=job.status,
        repost_of_job_id=job.repost_of_job_id,
        location_eligibility=job.location_eligibility,
        location_reason=job.location_reason,
        first_seen_at=job.first_seen_at,
        last_seen_at=job.last_seen_at,
        closed_at=job.closed_at,
        latest_score=latest_match.total_score if latest_match else None,
        is_eligible_for_alert=bool(latest_match.is_eligible_for_alert) if latest_match else False,
        latest_match=JobMatchSummary.model_validate(latest_match) if latest_match else None,
        snapshots=[JobSnapshotResponse.model_validate(s) for s in job.snapshots],
        events=[JobEventResponse.model_validate(e) for e in job.events],
    )
