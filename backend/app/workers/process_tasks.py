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


async def _process_job_event_async(job_event_id: int) -> dict[str, object]:
    outbox_id: int | None = None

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
                match = await score_and_persist_job(
                    db,
                    job=job,
                    resume=resume,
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

        await db.commit()

    if outbox_id is not None:
        deliver_notification.delay(outbox_id)

    return {
        "status": "processed",
        "location_eligibility": eligibility,
        "outbox_id": outbox_id,
    }


async def _rescore_all_open_jobs_async() -> int:
    async with AsyncSessionLocal() as db:
        app_cfg = await get_all_settings(db)
        resume = await get_active_resume(db)
        if resume is None:
            return 0
        res = await db.execute(
            select(JobPosting).where(JobPosting.status == "open")
        )
        jobs = list(res.scalars().all())
        count = 0
        for job in jobs:
            eligibility, reason = evaluate_location(
                locations=job.locations_json,
                work_mode=job.work_mode,
                title=job.title,
                description=job.description,
                policy=app_cfg["location_policy"],
            )
            job.location_eligibility = eligibility
            job.location_reason = reason
            if eligibility == "eligible":
                await score_and_persist_job(
                    db,
                    job=job,
                    resume=resume,
                    weights=app_cfg["score_weights"],
                    threshold=float(app_cfg["match_threshold"]),
                )
                count += 1
        await db.commit()
    return count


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
