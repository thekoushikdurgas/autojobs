"""Celery job-processing tasks: location filtering, resume scoring, and outbox enqueueing."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

import redis
from sqlalchemy import desc, select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.base import utcnow
from app.models.job import JobEvent, JobPosting
from app.services.location_filter_service import evaluate_location
from app.services.matching_service import score_and_persist_job
from app.services.notification_service import enqueue_job_notification_if_eligible
from app.services.resume_service import get_active_resume
from app.services.settings_service import get_all_settings
from app.workers.celery_app import celery_app
from app.workers.notify_tasks import deliver_notification

logger = logging.getLogger(__name__)
PROCESS_HEARTBEAT_REDIS_KEY = "autojobs:worker:heartbeat:process"


async def _get_active_forge_unpossessed_gaps(db) -> list[str]:
    """Read locked unpossessed_gaps from the active ResumeForge VerifiedCareerProfile."""
    from app.models.forge import VerifiedCareerProfileModel

    row = (
        await db.execute(
            select(VerifiedCareerProfileModel.profile_json)
            .order_by(
                desc(VerifiedCareerProfileModel.is_active),
                desc(VerifiedCareerProfileModel.updated_at),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if not isinstance(row, dict):
        return []
    gaps = row.get("unpossessed_gaps") or []
    out: list[str] = []
    for g in gaps:
        if isinstance(g, dict) and g.get("requirement"):
            out.append(str(g["requirement"]).strip())
        elif isinstance(g, str) and g.strip():
            out.append(g.strip())
    return out


async def _process_job_event_async(job_event_id: int) -> dict[str, object]:
    outbox_id: int | None = None
    auto_tailor_job_id: int | None = None

    async with AsyncSessionLocal() as db:
        ev_res = await db.execute(
            select(JobEvent)
            .options(selectinload(JobEvent.job_posting).selectinload(JobPosting.company))
            .where(JobEvent.id == job_event_id)
        )
        event = ev_res.scalar_one_or_none()
        if event is None or event.job_posting is None:
            return {"status": "missing"}

        job = event.job_posting
        app_cfg = await get_all_settings(db)
        location_policy = app_cfg["location_policy"]

        # Step 1: Hard location eligibility filter (independent of resume score)
        eligibility, reason = evaluate_location(
            locations=job.locations_json,
            work_mode=job.work_mode,
            title=job.title,
            description=job.description,
            policy=location_policy,
        )
        job.location_eligibility = eligibility
        job.location_reason = reason

        # Step 2: Resume matching for location-eligible jobs
        match = None
        if eligibility == "eligible":
            resume = await get_active_resume(db)
            if resume is not None:
                unpossessed_gaps = await _get_active_forge_unpossessed_gaps(db)
                match = await score_and_persist_job(
                    db,
                    job=job,
                    resume=resume,
                    unpossessed_gaps=unpossessed_gaps,
                    weights=app_cfg["score_weights"],
                    threshold=float(app_cfg["match_threshold"]),
                )
                # Step 3: Enqueue idempotent Telegram notification if eligible
                outbox = await enqueue_job_notification_if_eligible(
                    db,
                    job=job,
                    event=event,
                    match=match,
                    threshold=float(app_cfg["match_threshold"]),
                    notify_on_update=bool(app_cfg.get("notify_on_material_update", False)),
                    display_timezone=str(app_cfg.get("display_timezone", "Asia/Kolkata")),
                )
                if outbox is not None:
                    outbox_id = outbox.id

                # Step 4: Auto-tailor >= min_score eligible jobs if enabled
                auto_tailor_enabled = bool(app_cfg.get("auto_tailor_enabled", False))
                auto_tailor_min_score = float(
                    app_cfg.get("auto_tailor_min_score", app_cfg.get("match_threshold", 65.0))
                )
                skip_on_blockers = bool(app_cfg.get("auto_tailor_skip_on_blockers", True))
                has_blockers = bool(match.mandatory_blockers_json)
                if (
                    auto_tailor_enabled
                    and event.event_type in ("new", "repost")
                    and match.total_score >= auto_tailor_min_score
                    and (not skip_on_blockers or not has_blockers)
                    and len((job.description or "").strip()) >= 150
                ):
                    auto_tailor_job_id = job.id

        await db.commit()

    if outbox_id is not None:
        deliver_notification.delay(outbox_id)

    if auto_tailor_job_id is not None:
        from app.workers.forge_tasks import tailor_job_posting

        tailor_job_posting.delay(auto_tailor_job_id)

    return {
        "status": "processed",
        "location_eligibility": eligibility,
        "outbox_id": outbox_id,
        "auto_tailor_queued": auto_tailor_job_id is not None,
    }


async def _rescore_all_open_jobs_async() -> int:
    import time

    from sqlalchemy import case, delete, func, insert, update

    from app.models.matching import JobMatch
    from app.services.matching_service import calculate_match_score_prepared, prepare_resume

    t0 = time.perf_counter()
    async with AsyncSessionLocal() as db:
        app_cfg = await get_all_settings(db)
        resume = await get_active_resume(db)
        if resume is None:
            return 0

        unpossessed_gaps = await _get_active_forge_unpossessed_gaps(db)
        prepared_resume = prepare_resume(
            skills=resume.skills_json,
            responsibilities=resume.responsibilities_json,
            target_titles=resume.target_titles_json,
            years_of_experience=resume.years_of_experience,
            raw_text=resume.raw_text,
            unpossessed_gaps=unpossessed_gaps,
        )
        location_policy = app_cfg["location_policy"]
        score_weights = app_cfg["score_weights"]
        threshold = float(app_cfg["match_threshold"])
        now = utcnow()

        # Phase 1: Lightweight metadata-only query (avoids reading ~37MB+ of TOASTed descriptions
        # for the ~90% of jobs that are non-remote / non-India ineligible).
        meta_res = await db.execute(
            select(
                JobPosting.id,
                JobPosting.title,
                JobPosting.locations_json,
                JobPosting.work_mode,
                JobPosting.location_eligibility,
                JobPosting.location_reason,
                case(
                    (JobPosting.work_mode == "remote", func.left(JobPosting.description, 1500)),
                    else_=None,
                ).label("remote_desc_prefix"),
            ).where(JobPosting.status == "open")
        )
        meta_rows = meta_res.all()

        loc_updates: list[dict[str, object]] = []
        eligible_ids: list[int] = []

        for row in meta_rows:
            eligibility, reason = evaluate_location(
                locations=row.locations_json,
                work_mode=row.work_mode,
                title=row.title,
                description=row.remote_desc_prefix,
                policy=location_policy,
            )
            if eligibility != row.location_eligibility or reason != row.location_reason:
                loc_updates.append(
                    {
                        "id": row.id,
                        "location_eligibility": eligibility,
                        "location_reason": reason,
                        "updated_at": now,
                    }
                )
            if eligibility == "eligible":
                eligible_ids.append(row.id)

        # Phase 2: Fetch full descriptions ONLY for location-eligible jobs (~10% of table)
        match_inserts: list[dict[str, object]] = []
        chunk_size = 1000
        for i in range(0, len(eligible_ids), chunk_size):
            batch_ids = eligible_ids[i : i + chunk_size]
            elig_res = await db.execute(
                select(
                    JobPosting.id,
                    JobPosting.title,
                    JobPosting.description,
                    JobPosting.required_skills_json,
                    JobPosting.preferred_skills_json,
                    JobPosting.experience_min_years,
                    JobPosting.experience_max_years,
                ).where(JobPosting.id.in_(batch_ids))
            )
            for row in elig_res.all():
                breakdown = calculate_match_score_prepared(
                    job_title=row.title,
                    job_description=row.description,
                    job_required_skills=row.required_skills_json or [],
                    job_preferred_skills=row.preferred_skills_json or [],
                    job_min_years=row.experience_min_years,
                    job_max_years=row.experience_max_years,
                    prepared_resume=prepared_resume,
                    weights=score_weights,
                )
                match_inserts.append(
                    {
                        "job_posting_id": row.id,
                        "resume_profile_id": resume.id,
                        "profile_version": resume.version,
                        "total_score": breakdown.total_score,
                        "skills_score": breakdown.skills_score,
                        "responsibilities_score": breakdown.responsibilities_score,
                        "experience_score": breakdown.experience_score,
                        "title_score": breakdown.title_score,
                        "matched_skills_json": breakdown.matched_skills,
                        "missing_skills_json": breakdown.missing_skills,
                        "mandatory_blockers_json": breakdown.mandatory_blockers,
                        "explanation_json": breakdown.explanation,
                        "is_eligible_for_alert": breakdown.total_score >= threshold,
                        "scored_at": now,
                    }
                )

        # Batched bulk UPDATE only for jobs whose location_eligibility/reason changed
        if loc_updates:
            upd_stmt = update(JobPosting)
            for i in range(0, len(loc_updates), chunk_size):
                await db.execute(upd_stmt, loc_updates[i : i + chunk_size])

        # Replace stale/duplicate JobMatch rows for this resume profile before bulk inserting fresh scores
        await db.execute(delete(JobMatch).where(JobMatch.resume_profile_id == resume.id))

        # Batched bulk INSERT for all eligible JobMatch rows (1 round-trip per 1,000 rows)
        if match_inserts:
            ins_stmt = insert(JobMatch)
            for i in range(0, len(match_inserts), chunk_size):
                await db.execute(ins_stmt, match_inserts[i : i + chunk_size])

        await db.commit()

    elapsed_ms = (time.perf_counter() - t0) * 1000
    logger.info(
        "[Rescore] Scored %d/%d open jobs (loc_updates=%d) in %.1fms",
        len(match_inserts),
        len(meta_rows),
        len(loc_updates),
        elapsed_ms,
    )
    return len(match_inserts)


@celery_app.task(
    name="app.workers.process_tasks.process_job_event",
    bind=True,
    max_retries=3,
    default_retry_delay=20,
)
def process_job_event(self, job_event_id: int) -> dict[str, object]:
    return asyncio.run(_process_job_event_async(job_event_id))


@celery_app.task(name="app.workers.process_tasks.rescore_all_open_jobs")
def rescore_all_open_jobs() -> int:
    return asyncio.run(_rescore_all_open_jobs_async())


@celery_app.task(name="app.workers.process_tasks.record_process_heartbeat")
def record_process_heartbeat() -> str:
    ts = utcnow().isoformat()
    try:
        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)
        client.set(PROCESS_HEARTBEAT_REDIS_KEY, ts, ex=180)
    except Exception:
        logger.warning("[Heartbeat] Failed to write process heartbeat to Redis", exc_info=True)
    return ts


async def _recover_pending_jobs_async() -> int:
    """Re-enqueue jobs left in location_eligibility='pending' after a worker crash."""
    cutoff = utcnow() - timedelta(minutes=2)
    event_ids: list[int] = []
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(JobPosting.id)
            .where(
                JobPosting.status == "open",
                JobPosting.location_eligibility == "pending",
                JobPosting.created_at <= cutoff,
            )
            .limit(100)
        )
        pending_job_ids = list(res.scalars().all())
        for job_id in pending_job_ids:
            ev_res = await db.execute(
                select(JobEvent.id)
                .where(
                    JobEvent.job_posting_id == job_id,
                    JobEvent.event_type.in_(("new", "repost", "update")),
                )
                .order_by(desc(JobEvent.created_at))
                .limit(1)
            )
            ev_id = ev_res.scalar_one_or_none()
            if ev_id is not None:
                event_ids.append(ev_id)

    for ev_id in event_ids:
        process_job_event.delay(ev_id)
    if event_ids:
        logger.info("[Recovery] Re-enqueued %s pending job events", len(event_ids))
    return len(event_ids)


@celery_app.task(name="app.workers.process_tasks.recover_pending_jobs")
def recover_pending_jobs() -> int:
    return asyncio.run(_recover_pending_jobs_async())
