"""Job search, filtering, sorting, and detail API endpoints (SQL-backed pagination)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import String, and_, asc, cast, desc, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload, load_only, selectinload

from app.adapters.base import clean_html_text
from app.api.deps import get_current_user
from app.database import get_db
from app.models.auth import User
from app.models.company import Company
from app.models.forge import TailoringRunModel
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.schemas import (
    JobDetailResponse,
    JobEventResponse,
    JobListItem,
    JobMatchSummary,
    JobSnapshotResponse,
    LatestTailoringRunSummary,
)
from app.services.cache import api_cache

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.get("")
async def list_jobs(
    q: str | None = None,
    company_id: int | None = None,
    job_status: str | None = Query(default=None, alias="status"),
    location_eligibility: str | None = None,
    work_mode: str | None = None,
    min_score: float | None = None,
    unscored_only: bool = False,
    reposted_only: bool = False,
    tailored: Literal["all", "tailored", "untailored"] = Query(default="all"),
    sort_by: str = Query(default="first_seen_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    include_total: bool = Query(default=True),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    # Prefer active resume only — avoids windowing every historical resume version.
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
        .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
        .where(
            ResumeProfile.owner_id == user.id,
            ResumeProfile.is_active.is_(True),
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

    ranked_runs = (
        select(
            TailoringRunModel.job_posting_id.label("job_posting_id"),
            TailoringRunModel.id.label("run_id"),
            TailoringRunModel.run_status.label("run_status"),
            TailoringRunModel.coverage_score.label("coverage_score"),
            TailoringRunModel.quality_score.label("quality_score"),
            TailoringRunModel.factual_status.label("factual_status"),
            TailoringRunModel.pdf_ready.label("pdf_ready"),
            func.row_number()
            .over(
                partition_by=TailoringRunModel.job_posting_id,
                order_by=(desc(TailoringRunModel.started_at), desc(TailoringRunModel.id)),
            )
            .label("rn"),
        )
        .where(
            TailoringRunModel.job_posting_id.is_not(None),
            TailoringRunModel.owner_id == user.id,
        )
        .subquery("ranked_runs")
    )
    latest_run_sq = (
        select(
            ranked_runs.c.job_posting_id,
            ranked_runs.c.run_id,
            ranked_runs.c.run_status,
            ranked_runs.c.coverage_score,
            ranked_runs.c.quality_score,
            ranked_runs.c.factual_status,
            ranked_runs.c.pdf_ready,
        )
        .where(ranked_runs.c.rn == 1)
        .subquery("latest_run")
    )

    order_fn = asc if sort_dir == "asc" else desc
    sort_key = (sort_by or "first_seen_at").strip().lower()
    needs_match_join = sort_key in ("score", "latest_score") or min_score is not None or unscored_only
    needs_run_join = tailored != "all"

    job_list_load_only = load_only(
        JobPosting.id,
        JobPosting.company_id,
        JobPosting.source_job_id,
        JobPosting.title,
        JobPosting.locations_json,
        JobPosting.work_mode,
        JobPosting.employment_type,
        JobPosting.experience_text,
        JobPosting.job_url,
        JobPosting.apply_url,
        JobPosting.status,
        JobPosting.repost_of_job_id,
        JobPosting.location_eligibility,
        JobPosting.location_reason,
        JobPosting.first_seen_at,
        JobPosting.last_seen_at,
    )

    base_filters = []
    if q and q.strip():
        like = f"%{q.strip()}%"
        base_filters.append(or_(JobPosting.title.ilike(like), JobPosting.description.ilike(like)))
    if company_id is not None:
        base_filters.append(JobPosting.company_id == company_id)
    if job_status:
        base_filters.append(JobPosting.status == job_status)
    if location_eligibility:
        base_filters.append(JobPosting.location_eligibility == location_eligibility)
    if work_mode:
        base_filters.append(JobPosting.work_mode == work_mode)
    if reposted_only:
        base_filters.append(JobPosting.repost_of_job_id.is_not(None))

    filters = list(base_filters)
    if unscored_only:
        filters.append(latest_match_sq.c.total_score.is_(None))
    elif min_score is not None:
        filters.append(latest_match_sq.c.total_score >= min_score)
    if tailored == "tailored":
        filters.append(latest_run_sq.c.run_id.is_not(None))
    elif tailored == "untailored":
        filters.append(
            or_(
                latest_run_sq.c.run_id.is_(None),
                latest_run_sq.c.run_status == "failed",
            )
        )

    cache_key = (
        f"jobs:list:{user.id}:{q or ''}:{company_id}:{job_status or ''}:"
        f"{location_eligibility or ''}:{work_mode or ''}:{min_score}:"
        f"{unscored_only}:{reposted_only}:{tailored}:{sort_by}:{sort_dir}:{limit}:{offset}:{include_total}"
    )

    if not needs_match_join and not needs_run_join:
        fast_count_stmt = select(func.count(JobPosting.id)).select_from(JobPosting)
        if base_filters:
            fast_count_stmt = fast_count_stmt.where(*base_filters)

        fast_stmt = (
            select(JobPosting)
            .options(
                job_list_load_only,
                selectinload(JobPosting.company),
            )
        )
        if base_filters:
            fast_stmt = fast_stmt.where(*base_filters)
        if sort_key == "title":
            fast_stmt = fast_stmt.order_by(order_fn(func.lower(JobPosting.title)).nullslast(), desc(JobPosting.id))
        elif sort_key == "location":
            fast_stmt = fast_stmt.order_by(
                order_fn(func.lower(cast(JobPosting.locations_json, String))).nullslast(),
                order_fn(func.lower(JobPosting.work_mode)).nullslast(),
                desc(JobPosting.id),
            )
        elif sort_key == "location_eligibility":
            fast_stmt = fast_stmt.order_by(
                order_fn(func.lower(JobPosting.location_eligibility)).nullslast(),
                desc(JobPosting.first_seen_at),
                desc(JobPosting.id),
            )
        elif sort_key == "status":
            fast_stmt = fast_stmt.order_by(
                order_fn(func.lower(JobPosting.status)).nullslast(),
                desc(JobPosting.first_seen_at),
                desc(JobPosting.id),
            )
        elif sort_key == "last_seen_at":
            fast_stmt = fast_stmt.order_by(order_fn(JobPosting.last_seen_at).nullslast(), desc(JobPosting.id))
        else:
            fast_stmt = fast_stmt.order_by(order_fn(JobPosting.first_seen_at).nullslast(), desc(JobPosting.id))

        fast_stmt = fast_stmt.offset(offset).limit(limit)

        async def _load_fast() -> dict[str, object]:
            jobs_list = list((await db.execute(fast_stmt)).scalars().all())
            total = int((await db.execute(fast_count_stmt)).scalar() or 0) if include_total else len(jobs_list)
            page_ids = [j.id for j in jobs_list]
            match_map: dict[int, tuple[float | None, bool]] = {}
            run_map: dict[int, LatestTailoringRunSummary] = {}
            if page_ids:
                m_rows = (
                    await db.execute(
                        select(JobMatch.job_posting_id, JobMatch.total_score, JobMatch.is_eligible_for_alert)
                        .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
                        .where(
                            ResumeProfile.owner_id == user.id,
                            ResumeProfile.is_active.is_(True),
                            JobMatch.job_posting_id.in_(page_ids),
                        )
                        .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
                    )
                ).all()
                for jid, sc, elig in m_rows:
                    if jid not in match_map:
                        match_map[jid] = (float(sc) if sc is not None else None, bool(elig))

                r_rows = (
                    await db.execute(
                        select(
                            TailoringRunModel.job_posting_id,
                            TailoringRunModel.id,
                            TailoringRunModel.run_status,
                            TailoringRunModel.coverage_score,
                            TailoringRunModel.quality_score,
                            TailoringRunModel.factual_status,
                            TailoringRunModel.pdf_ready,
                        )
                        .where(
                            TailoringRunModel.owner_id == user.id,
                            TailoringRunModel.job_posting_id.in_(page_ids),
                        )
                        .order_by(desc(TailoringRunModel.started_at), desc(TailoringRunModel.id))
                    )
                ).all()
                for jid, rid, rstat, cov, qual, fact, pdf in r_rows:
                    if jid is not None and jid not in run_map:
                        run_map[jid] = LatestTailoringRunSummary(
                            run_id=str(rid),
                            run_status=str(rstat or "completed"),
                            coverage_score=float(cov or 0.0),
                            quality_score=float(qual or 0.0),
                            factual_status=str(fact or "PASS"),
                            pdf_ready=bool(pdf),
                        )

            items = [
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
                    latest_score=match_map[job.id][0] if job.id in match_map else None,
                    is_eligible_for_alert=match_map[job.id][1] if job.id in match_map else False,
                    latest_tailoring_run=run_map.get(job.id),
                )
                for job in jobs_list
            ]
            return {"total": total, "items": [i.model_dump() for i in items]}

        return await api_cache.get_or_load(cache_key, 30.0, _load_fast)

    # Score-first path: page from JobMatch (indexed by total_score) when the window
    # sits entirely inside scored rows. Pages that reach unscored (NULL) jobs fall
    # through to the outer-join path so nullslast semantics stay correct.
    prefer_score_first = (
        sort_key in ("score", "latest_score") and tailored == "all" and not unscored_only
    )
    if prefer_score_first:

        async def _load_score_first() -> dict[str, object] | None:
            # Pin to the single active resume (highest version) via scalar subquery,
            # and keep only the latest JobMatch per (job_posting_id, resume_profile_id)
            # so duplicate JobMatch rows never emit duplicate JobPosting items.
            active_resume_id = (
                select(ResumeProfile.id)
                .where(
                    ResumeProfile.owner_id == user.id,
                    ResumeProfile.is_active.is_(True),
                )
                .order_by(ResumeProfile.version.desc())
                .limit(1)
                .scalar_subquery()
            )
            newer_match = aliased(JobMatch)
            no_newer_match = ~exists(
                select(1).where(
                    newer_match.job_posting_id == JobMatch.job_posting_id,
                    newer_match.resume_profile_id == JobMatch.resume_profile_id,
                    or_(
                        newer_match.scored_at > JobMatch.scored_at,
                        and_(
                            newer_match.scored_at == JobMatch.scored_at,
                            newer_match.id > JobMatch.id,
                        ),
                    ),
                )
            )
            score_filters = [
                JobMatch.resume_profile_id == active_resume_id,
                no_newer_match,
            ]
            if min_score is not None:
                score_filters.append(JobMatch.total_score >= min_score)
            score_filters.extend(base_filters)

            rows = (
                await db.execute(
                    select(JobPosting, JobMatch.total_score, JobMatch.is_eligible_for_alert)
                    .options(
                        job_list_load_only,
                        joinedload(JobPosting.company).load_only(Company.id, Company.name),
                    )
                    .join(JobMatch, JobMatch.job_posting_id == JobPosting.id)
                    .where(*score_filters)
                    .order_by(
                        order_fn(JobMatch.total_score).nullslast(),
                        desc(JobPosting.first_seen_at),
                        desc(JobPosting.id),
                    )
                    .offset(offset)
                    .limit(limit)
                )
            ).all()

            # Short page without min_score ⇒ may need NULL-score rows (nullslast).
            if min_score is None and len(rows) < limit:
                return None

            if include_total:
                total_key = (
                    f"jobs:total:{user.id}:{q or ''}:{company_id}:{job_status or ''}:"
                    f"{location_eligibility or ''}:{work_mode or ''}:{reposted_only}"
                )
                if min_score is not None:
                    total_key += f":min:{min_score}"

                    async def _count_scored() -> object:
                        return int(
                            (
                                await db.execute(
                                    select(func.count())
                                    .select_from(JobMatch)
                                    .join(JobPosting, JobPosting.id == JobMatch.job_posting_id)
                                    .where(*score_filters)
                                )
                            ).scalar()
                            or 0
                        )

                    total = int(await api_cache.get_or_load(total_key, 60.0, _count_scored))
                else:

                    async def _count_jobs() -> object:
                        stmt = select(func.count(JobPosting.id))
                        if base_filters:
                            stmt = stmt.where(*base_filters)
                        return int((await db.execute(stmt)).scalar() or 0)

                    total = int(await api_cache.get_or_load(total_key, 60.0, _count_jobs))
            else:
                total = len(rows)

            page_ids = [job.id for job, _, _ in rows]
            run_map: dict[int, LatestTailoringRunSummary] = {}
            if page_ids:
                r_rows = (
                    await db.execute(
                        select(
                            TailoringRunModel.job_posting_id,
                            TailoringRunModel.id,
                            TailoringRunModel.run_status,
                            TailoringRunModel.coverage_score,
                            TailoringRunModel.quality_score,
                            TailoringRunModel.factual_status,
                            TailoringRunModel.pdf_ready,
                        )
                        .where(
                            TailoringRunModel.owner_id == user.id,
                            TailoringRunModel.job_posting_id.in_(page_ids),
                        )
                        .order_by(desc(TailoringRunModel.started_at), desc(TailoringRunModel.id))
                    )
                ).all()
                for jid, rid, rstat, cov, qual, fact, pdf in r_rows:
                    if jid is not None and jid not in run_map:
                        run_map[jid] = LatestTailoringRunSummary(
                            run_id=str(rid),
                            run_status=str(rstat or "completed"),
                            coverage_score=float(cov or 0.0),
                            quality_score=float(qual or 0.0),
                            factual_status=str(fact or "PASS"),
                            pdf_ready=bool(pdf),
                        )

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
                        is_eligible_for_alert=bool(is_eligible_for_alert)
                        if is_eligible_for_alert is not None
                        else False,
                        latest_tailoring_run=run_map.get(job.id),
                    )
                )
            return {"total": total, "items": [i.model_dump() for i in items]}

    count_stmt = select(func.count(JobPosting.id)).select_from(JobPosting)
    data_stmt = select(JobPosting).options(job_list_load_only, selectinload(JobPosting.company))

    if needs_match_join:
        count_stmt = count_stmt.outerjoin(
            latest_match_sq, latest_match_sq.c.job_posting_id == JobPosting.id
        )
        data_stmt = data_stmt.outerjoin(
            latest_match_sq, latest_match_sq.c.job_posting_id == JobPosting.id
        ).add_columns(
            latest_match_sq.c.total_score,
            latest_match_sq.c.is_eligible_for_alert,
        )
    if needs_run_join:
        count_stmt = count_stmt.outerjoin(
            latest_run_sq, latest_run_sq.c.job_posting_id == JobPosting.id
        )
        data_stmt = data_stmt.outerjoin(
            latest_run_sq, latest_run_sq.c.job_posting_id == JobPosting.id
        ).add_columns(
            latest_run_sq.c.run_id,
            latest_run_sq.c.run_status,
            latest_run_sq.c.coverage_score,
            latest_run_sq.c.quality_score,
            latest_run_sq.c.factual_status,
            latest_run_sq.c.pdf_ready,
        )

    if filters:
        count_stmt = count_stmt.where(*filters)
        data_stmt = data_stmt.where(*filters)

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

    async def _load() -> dict[str, object]:
        rows = (await db.execute(data_stmt)).all()
        total = (
            int((await db.execute(count_stmt)).scalar() or 0)
            if include_total
            else len(rows)
        )

        # Normalize row shape across optional match/run columns
        parsed: list[
            tuple[
                JobPosting,
                float | None,
                bool | None,
                object | None,
                object | None,
                object | None,
                object | None,
                object | None,
                object | None,
            ]
        ] = []
        for row in rows:
            if needs_match_join and needs_run_join:
                job, score, elig, run_id, run_status, cov, qual, fact, pdf = row
            elif needs_match_join:
                job, score, elig = row
                run_id = run_status = cov = qual = fact = pdf = None
            elif needs_run_join:
                job, run_id, run_status, cov, qual, fact, pdf = row
                score = elig = None
            else:
                job = row[0] if isinstance(row, tuple) else row
                score = elig = None
                run_id = run_status = cov = qual = fact = pdf = None
            parsed.append((job, score, elig, run_id, run_status, cov, qual, fact, pdf))

        page_ids = [p[0].id for p in parsed]
        run_map: dict[int, LatestTailoringRunSummary] = {}
        match_map: dict[int, tuple[float | None, bool]] = {}
        if page_ids and not needs_run_join:
            r_rows = (
                await db.execute(
                    select(
                        TailoringRunModel.job_posting_id,
                        TailoringRunModel.id,
                        TailoringRunModel.run_status,
                        TailoringRunModel.coverage_score,
                        TailoringRunModel.quality_score,
                        TailoringRunModel.factual_status,
                        TailoringRunModel.pdf_ready,
                    )
                    .where(
                        TailoringRunModel.owner_id == user.id,
                        TailoringRunModel.job_posting_id.in_(page_ids),
                    )
                    .order_by(desc(TailoringRunModel.started_at), desc(TailoringRunModel.id))
                )
            ).all()
            for jid, rid, rstat, cov, qual, fact, pdf in r_rows:
                if jid is not None and jid not in run_map:
                    run_map[jid] = LatestTailoringRunSummary(
                        run_id=str(rid),
                        run_status=str(rstat or "completed"),
                        coverage_score=float(cov or 0.0),
                        quality_score=float(qual or 0.0),
                        factual_status=str(fact or "PASS"),
                        pdf_ready=bool(pdf),
                    )
        if page_ids and not needs_match_join:
            m_rows = (
                await db.execute(
                    select(JobMatch.job_posting_id, JobMatch.total_score, JobMatch.is_eligible_for_alert)
                    .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
                    .where(
                        ResumeProfile.owner_id == user.id,
                        ResumeProfile.is_active.is_(True),
                        JobMatch.job_posting_id.in_(page_ids),
                    )
                    .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
                )
            ).all()
            for jid, sc, elig in m_rows:
                if jid not in match_map:
                    match_map[jid] = (float(sc) if sc is not None else None, bool(elig))

        items: list[JobListItem] = []
        for job, score, is_eligible_for_alert, run_id, run_status, cov_score, qual_score, fact_status, pdf_ready in parsed:
            if needs_run_join:
                latest_run = (
                    LatestTailoringRunSummary(
                        run_id=str(run_id),
                        run_status=str(run_status or "completed"),
                        coverage_score=float(cov_score or 0.0),
                        quality_score=float(qual_score or 0.0),
                        factual_status=str(fact_status or "PASS"),
                        pdf_ready=bool(pdf_ready),
                    )
                    if run_id is not None
                    else None
                )
            else:
                latest_run = run_map.get(job.id)

            if needs_match_join:
                latest_score = float(score) if score is not None else None
                eligible = (
                    bool(is_eligible_for_alert) if is_eligible_for_alert is not None else False
                )
            else:
                latest_score, eligible = match_map.get(job.id, (None, False))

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
                    latest_score=latest_score,
                    is_eligible_for_alert=eligible,
                    latest_tailoring_run=latest_run,
                )
            )

        return {"total": total, "items": [i.model_dump() for i in items]}

    async def _load_cached() -> dict[str, object]:
        if prefer_score_first:
            preferred = await _load_score_first()
            if preferred is not None:
                return preferred
        return await _load()

    return await api_cache.get_or_load(cache_key, 15.0, _load_cached)


class BulkJobIdsRequest(BaseModel):
    job_ids: list[int] = Field(default_factory=list, max_length=200)
    select_all_matching: bool = False
    q: str | None = None
    company_id: int | None = None
    status: str | None = None
    location_eligibility: str | None = None
    work_mode: str | None = None
    min_score: float | None = None
    unscored_only: bool = False
    reposted_only: bool = False


async def _resolve_bulk_job_ids(
    db: AsyncSession, body: BulkJobIdsRequest, *, owner_id: int, cap: int = 5000
) -> list[int]:
    if not body.select_all_matching:
        if not body.job_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="No job_ids provided"
            )
        return [int(i) for i in body.job_ids]

    ranked_matches = (
        select(
            JobMatch.job_posting_id.label("job_posting_id"),
            JobMatch.total_score.label("total_score"),
            func.row_number()
            .over(
                partition_by=JobMatch.job_posting_id,
                order_by=(desc(JobMatch.scored_at), desc(JobMatch.id)),
            )
            .label("rn"),
        )
        .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
        .where(
            ResumeProfile.owner_id == owner_id,
            ResumeProfile.is_active.is_(True),
        )
        .subquery("bulk_ranked_matches")
    )
    latest_match_sq = (
        select(
            ranked_matches.c.job_posting_id,
            ranked_matches.c.total_score,
        )
        .where(ranked_matches.c.rn == 1)
        .subquery("bulk_latest_match")
    )

    filters = []
    if body.q and body.q.strip():
        like = f"%{body.q.strip()}%"
        filters.append(or_(JobPosting.title.ilike(like), JobPosting.description.ilike(like)))
    if body.company_id is not None:
        filters.append(JobPosting.company_id == body.company_id)
    if body.status:
        filters.append(JobPosting.status == body.status)
    if body.location_eligibility:
        filters.append(JobPosting.location_eligibility == body.location_eligibility)
    if body.work_mode:
        filters.append(JobPosting.work_mode == body.work_mode)
    if body.reposted_only:
        filters.append(JobPosting.repost_of_job_id.is_not(None))
    if body.unscored_only:
        filters.append(latest_match_sq.c.total_score.is_(None))
    elif body.min_score is not None:
        filters.append(latest_match_sq.c.total_score >= body.min_score)

    stmt = (
        select(JobPosting.id)
        .outerjoin(latest_match_sq, latest_match_sq.c.job_posting_id == JobPosting.id)
        .order_by(desc(JobPosting.id))
        .limit(cap)
    )
    if filters:
        stmt = stmt.where(*filters)
    return [int(i) for i in (await db.execute(stmt)).scalars().all()]


@router.get("/company-quality-metrics")
async def api_company_quality_metrics(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, object]]:
    """Return per-company matching coverage and 60+/65+/80+ high-match percentages."""
    from app.services.matching_service import compute_company_quality_metrics

    return await api_cache.get_or_load(
        f"jobs:company_metrics:{user.id}",
        30.0,
        lambda: compute_company_quality_metrics(db, owner_id=user.id),
    )


@router.post("/bulk-rescore")
async def api_bulk_rescore_jobs(
    body: BulkJobIdsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Re-evaluate resume match score (and global location eligibility for admins) for selected jobs."""
    from app.services.location_filter_service import evaluate_location
    from app.services.matching_service import score_and_persist_job
    from app.services.resume_service import get_active_resume
    from app.services.settings_service import get_all_settings
    from app.workers.process_tasks import _get_active_forge_unpossessed_gaps

    resume = await get_active_resume(db, owner_id=user.id)
    if resume is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="No active resume profile found"
        )

    target_ids = await _resolve_bulk_job_ids(db, body, owner_id=user.id)
    if len(target_ids) > 100:
        from app.services.resume_service import trigger_rescore_and_invalidate_cache

        trigger_rescore_and_invalidate_cache(owner_id=user.id)
        return {"scored": 0, "queued": len(target_ids), "requested": len(target_ids)}

    app_cfg = await get_all_settings(db, user_id=user.id)
    location_policy = app_cfg["location_policy"]
    weights = app_cfg["score_weights"]
    threshold = float(app_cfg["match_threshold"])
    unpossessed_gaps = await _get_active_forge_unpossessed_gaps(db, owner_id=user.id)

    rows = (
        (await db.execute(select(JobPosting).where(JobPosting.id.in_(target_ids)))).scalars().all()
    )

    scored = 0
    for job in rows:
        if user.role == "admin":
            eligibility, reason = evaluate_location(
                locations=job.locations_json,
                work_mode=job.work_mode,
                title=job.title,
                description=job.description,
                policy=location_policy,
            )
            job.location_eligibility = eligibility
            job.location_reason = reason
        await score_and_persist_job(
            db,
            job=job,
            resume=resume,
            unpossessed_gaps=unpossessed_gaps,
            weights=weights,
            threshold=threshold,
        )
        scored += 1

    await db.commit()
    api_cache.invalidate_prefix("jobs:")
    api_cache.invalidate_prefix("monitoring:")
    return {"scored": scored, "requested": len(target_ids)}


@router.post("/bulk-tailor", status_code=status.HTTP_202_ACCEPTED)
async def api_bulk_tailor_jobs(
    body: BulkJobIdsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Queue ResumeForge tailoring jobs on the Celery forge worker for selected postings."""
    from app.workers.forge_tasks import tailor_job_posting

    target_ids = await _resolve_bulk_job_ids(db, body, owner_id=user.id, cap=200)
    rows = (
        (await db.execute(select(JobPosting.id).where(JobPosting.id.in_(target_ids))))
        .scalars()
        .all()
    )
    for jid in rows:
        tailor_job_posting.delay(int(jid), owner_id=user.id, trigger_source="manual")
    return {"queued": len(rows), "requested": len(target_ids)}


@router.post("/bulk-notify")
async def api_bulk_notify_jobs(
    body: BulkJobIdsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Send Telegram alerts immediately for selected jobs using the current user's credentials."""
    from app.services.notification_service import (
        format_display_timestamp,
        format_telegram_message,
        send_telegram_message,
    )
    from app.services.settings_service import get_all_settings, get_telegram_credentials

    tg_token, tg_chat_id = await get_telegram_credentials(db, user_id=user.id)
    if not tg_token or not tg_chat_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Telegram bot token or chat ID is not configured",
        )

    target_ids = await _resolve_bulk_job_ids(db, body, owner_id=user.id, cap=100)
    app_cfg = await get_all_settings(db, user_id=user.id)
    tz_name = str(app_cfg.get("display_timezone", "Asia/Kolkata"))

    rows = (
        (
            await db.execute(
                select(JobPosting)
                .options(selectinload(JobPosting.company))
                .where(JobPosting.id.in_(target_ids))
            )
        )
        .scalars()
        .all()
    )

    # Load this user's latest match per job
    match_rows = (
        (
            await db.execute(
                select(JobMatch)
                .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
                .where(
                    ResumeProfile.owner_id == user.id,
                    JobMatch.job_posting_id.in_(target_ids),
                )
                .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
            )
        )
        .scalars()
        .all()
    )
    latest_match_by_job: dict[int, JobMatch] = {}
    for m in match_rows:
        if m.job_posting_id not in latest_match_by_job:
            latest_match_by_job[m.job_posting_id] = m

    sent = 0
    failed = 0
    for job in rows:
        latest_match = latest_match_by_job.get(job.id)
        payload = {
            "event_type": "manual",
            "company_name": job.company.name if job.company else f"Company #{job.company_id}",
            "title": job.title,
            "locations": job.locations_json or [],
            "work_mode": job.work_mode,
            "experience_text": job.experience_text,
            "match_score": float(latest_match.total_score) if latest_match else 0.0,
            "matched_skills": (latest_match.matched_skills_json or []) if latest_match else [],
            "missing_skills": (latest_match.missing_skills_json or []) if latest_match else [],
            "mandatory_blockers": (latest_match.mandatory_blockers_json or [])
            if latest_match
            else [],
            "apply_url": job.apply_url or job.job_url,
            "job_url": job.job_url,
            "context_date": format_display_timestamp(job.first_seen_at, tz_name),
        }
        ok, _, _, _ = await send_telegram_message(
            format_telegram_message(payload),
            token=tg_token,
            chat_id=tg_chat_id,
        )
        if ok:
            sent += 1
        else:
            failed += 1

    return {"sent": sent, "failed": failed, "requested": len(target_ids)}


@router.get("/{job_id}", response_model=JobDetailResponse)
async def get_job_detail(
    job_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobDetailResponse:
    res = await db.execute(
        select(JobPosting)
        .options(
            selectinload(JobPosting.company),
            selectinload(JobPosting.snapshots),
            selectinload(JobPosting.events),
        )
        .where(JobPosting.id == job_id)
    )
    job = res.scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    latest_match = (
        await db.execute(
            select(JobMatch)
            .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
            .where(
                JobMatch.job_posting_id == job.id,
                ResumeProfile.owner_id == user.id,
            )
            .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    return JobDetailResponse(
        id=job.id,
        company_id=job.company_id,
        company_name=job.company.name if job.company else f"Company #{job.company_id}",
        source_job_id=job.source_job_id,
        title=job.title,
        description=clean_html_text(job.description),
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
