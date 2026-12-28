"""Celery job-processing tasks: location filtering, multi-user resume scoring, and outbox enqueueing."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

import redis
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.auth import User
from app.models.base import utcnow
from app.models.job import JobEvent, JobPosting
from app.models.matching import ResumeProfile
from app.models.notification import NotificationOutbox
from app.services.location_filter_service import evaluate_location
from app.services.matching_service import score_and_persist_job
from app.services.notification_service import enqueue_job_notification_if_eligible
from app.services.resume_service import get_active_resume
from app.services.settings_service import get_all_settings
from app.workers.celery_app import celery_app
from app.workers.notify_tasks import deliver_notification

logger = logging.getLogger(__name__)
PROCESS_HEARTBEAT_REDIS_KEY = "autojobs:worker:heartbeat:process"


async def _get_active_forge_unpossessed_gaps(db, *, owner_id: int | None = None) -> list[str]:
    """Read locked unpossessed_gaps from the active ResumeForge VerifiedCareerProfile."""
    from app.models.forge import VerifiedCareerProfileModel

    stmt = select(VerifiedCareerProfileModel.profile_json)
    if owner_id is not None:
        stmt = stmt.where(VerifiedCareerProfileModel.owner_id == owner_id)
    row = (
        await db.execute(
            stmt.order_by(
                desc(VerifiedCareerProfileModel.is_active),
                desc(VerifiedCareerProfileModel.updated_at),
            ).limit(1)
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


async def _load_active_resumes_for_fanout(db) -> list[ResumeProfile]:
    """Return one active ResumeProfile per active user (plus any legacy unowned active profile)."""
    res = await db.execute(
        select(ResumeProfile)
        .outerjoin(User, ResumeProfile.owner_id == User.id)
        .where(
            ResumeProfile.is_active.is_(True),
            or_(ResumeProfile.owner_id.is_(None), User.is_active.is_(True)),
        )
        .order_by(ResumeProfile.owner_id, desc(ResumeProfile.version))
    )
    by_owner: dict[int | None, ResumeProfile] = {}
    for prof in res.scalars().all():
        if prof.owner_id not in by_owner:
            by_owner[prof.owner_id] = prof
    return list(by_owner.values())


async def _process_job_event_async(job_event_id: int) -> dict[str, object]:
    outbox_ids: list[int] = []
    auto_tailor_targets: list[tuple[int, int | None]] = []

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
        global_cfg = await get_all_settings(db)
        location_policy = global_cfg["location_policy"]

        # Step 1: Hard location eligibility filter (shared globally on JobPosting)
        eligibility, reason = evaluate_location(
            locations=job.locations_json,
            work_mode=job.work_mode,
            title=job.title,
            description=job.description,
            policy=location_policy,
        )
        job.location_eligibility = eligibility
        job.location_reason = reason

        # Step 2: Per-user resume matching, notifications, and auto-tailoring fan-out
        if eligibility == "eligible":
            resumes = await _load_active_resumes_for_fanout(db)
            for resume in resumes:
                owner_id = resume.owner_id
                user_cfg = await get_all_settings(db, user_id=owner_id)
                unpossessed_gaps = await _get_active_forge_unpossessed_gaps(db, owner_id=owner_id)
                match = await score_and_persist_job(
                    db,
                    job=job,
                    resume=resume,
                    unpossessed_gaps=unpossessed_gaps,
                    weights=user_cfg["score_weights"],
                    threshold=float(user_cfg["match_threshold"]),
                )
                # Step 3: Enqueue per-user idempotent Telegram notification if eligible
                # Guard against duplicate outbox rows for the same (owner_id, job_posting_id)
                dup_stmt = select(NotificationOutbox.id).where(
                    NotificationOutbox.job_posting_id == job.id,
                    NotificationOutbox.channel == "telegram",
                    NotificationOutbox.status.in_(("pending", "processing", "sent")),
                )
                if owner_id is None:
                    dup_stmt = dup_stmt.where(NotificationOutbox.owner_id.is_(None))
                else:
                    dup_stmt = dup_stmt.where(NotificationOutbox.owner_id == owner_id)
                if event.event_type == "repost":
                    dup_stmt = dup_stmt.where(
                        NotificationOutbox.updated_at >= utcnow() - timedelta(hours=24)
                    )
                already_queued = (await db.execute(dup_stmt.limit(1))).scalar_one_or_none()
                outbox = None
                if already_queued is None:
                    outbox = await enqueue_job_notification_if_eligible(
                        db,
                        job=job,
                        event=event,
                        match=match,
                        owner_id=owner_id,
                        threshold=float(user_cfg["match_threshold"]),
                        notify_on_update=bool(user_cfg.get("notify_on_material_update", False)),
                        display_timezone=str(user_cfg.get("display_timezone", "Asia/Kolkata")),
                    )
                if outbox is not None:
                    outbox_ids.append(outbox.id)

                # Step 4: Auto-tailor >= min_score eligible jobs if enabled for this user
                auto_tailor_enabled = bool(user_cfg.get("auto_tailor_enabled", False))
                auto_tailor_min_score = float(
                    user_cfg.get("auto_tailor_min_score", user_cfg.get("match_threshold", 65.0))
                )
                skip_on_blockers = bool(user_cfg.get("auto_tailor_skip_on_blockers", True))
                has_blockers = bool(match.mandatory_blockers_json)
                if (
                    auto_tailor_enabled
                    and event.event_type in ("new", "repost")
                    and match.total_score >= auto_tailor_min_score
                    and (not skip_on_blockers or not has_blockers)
                    and len((job.description or "").strip()) >= 150
                ):
                    auto_tailor_targets.append((job.id, owner_id))

        await db.commit()

    for oid in outbox_ids:
        deliver_notification.delay(oid)

    if auto_tailor_targets:
        from app.workers.forge_tasks import tailor_job_posting

        for jid, owner_id in auto_tailor_targets:
            tailor_job_posting.delay(jid, owner_id=owner_id)

    return {
        "status": "processed",
        "location_eligibility": eligibility,
        "outbox_id": outbox_ids[0] if outbox_ids else None,
        "outbox_ids": outbox_ids,
        "auto_tailor_queued": bool(auto_tailor_targets),
    }


def _score_job_batch(
    args: tuple[
        list[tuple[int, str, str | None, list[str], list[str], float | None, float | None]],
        object,
        dict[str, float] | None,
        float,
        int,
        int,
        object,
    ],
) -> list[dict[str, object]]:
    """Score a batch of eligible jobs against a prepared resume (picklable for ProcessPoolExecutor)."""
    from app.services.matching_service import (
        calculate_match_score_prepared_job,
        prepare_job,
    )

    batch, prepared_resume, score_weights, threshold, resume_id, resume_version, now = args
    inserts: list[dict[str, object]] = []
    for job_id, title, description, req_skills, pref_skills, min_years, max_years in batch:
        prepared_job = prepare_job(
            title=title,
            description=description,
            required_skills=req_skills,
            preferred_skills=pref_skills,
            min_years=min_years,
            max_years=max_years,
        )
        breakdown = calculate_match_score_prepared_job(
            prepared_job=prepared_job,
            prepared_resume=prepared_resume,
            weights=score_weights,
        )
        inserts.append(
            {
                "job_posting_id": job_id,
                "resume_profile_id": resume_id,
                "profile_version": resume_version,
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
    return inserts


async def _rescore_all_open_jobs_async(owner_id: int | None = None) -> int:
    import os
    import time
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

    from sqlalchemy import case, delete, func, insert, update

    from app.models.matching import JobMatch
    from app.services.matching_service import MATCH_DESC_MAX_CHARS, prepare_resume

    t0 = time.perf_counter()
    total_scored = 0
    async with AsyncSessionLocal() as db:
        global_cfg = await get_all_settings(db)
        location_policy = global_cfg["location_policy"]
        now = utcnow()

        if owner_id is not None:
            single_resume = await get_active_resume(db, owner_id=owner_id)
            resumes = [single_resume] if single_resume is not None else []
        else:
            resumes = await _load_active_resumes_for_fanout(db)

        if not resumes:
            return 0

        loc_updates: list[dict[str, object]] = []
        eligible_ids: list[int] = []

        if owner_id is None:
            # Global rescore: refresh shared location_eligibility across all open jobs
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
        else:
            # Per-user rescore: read already-evaluated eligible open jobs without touching global location flags
            elig_id_res = await db.execute(
                select(JobPosting.id).where(
                    JobPosting.status == "open",
                    JobPosting.location_eligibility == "eligible",
                )
            )
            eligible_ids = [int(i) for i in elig_id_res.scalars().all()]

        # Fetch full descriptions once for all location-eligible jobs
        chunk_size = 2500
        eligible_jobs = []
        for i in range(0, len(eligible_ids), chunk_size):
            batch_ids = eligible_ids[i : i + chunk_size]
            elig_res = await db.execute(
                select(
                    JobPosting.id,
                    JobPosting.title,
                    # Clip in SQL to cut wire/CPU cost on multi-KB JDs (matcher clips again defensively).
                    func.left(JobPosting.description, MATCH_DESC_MAX_CHARS).label("description"),
                    JobPosting.required_skills_json,
                    JobPosting.preferred_skills_json,
                    JobPosting.experience_min_years,
                    JobPosting.experience_max_years,
                ).where(JobPosting.id.in_(batch_ids))
            )
            eligible_jobs.extend(elig_res.all())

        # Batched bulk UPDATE for global location_eligibility changes
        if loc_updates:
            upd_stmt = update(JobPosting)
            for i in range(0, len(loc_updates), chunk_size):
                await db.execute(upd_stmt, loc_updates[i : i + chunk_size])

        # Convert to lightweight picklable tuples once for parallel batch scoring
        job_tuples = [
            (
                row.id,
                row.title,
                row.description,
                row.required_skills_json or [],
                row.preferred_skills_json or [],
                row.experience_min_years,
                row.experience_max_years,
            )
            for row in eligible_jobs
        ]
        batch_size = 500
        job_batches = [
            job_tuples[i : i + batch_size] for i in range(0, len(job_tuples), batch_size)
        ]
        max_workers = min(os.cpu_count() or 2, 4)
        # ProcessPool spawn+import is expensive on Windows; prefer threads unless large Linux batch.
        use_process_pool = (
            os.name != "nt"
            and len(job_tuples) >= 2000
            and len(job_batches) > 1
            and max_workers > 1
        )
        use_thread_pool = (
            not use_process_pool and len(job_batches) > 1 and max_workers > 1
        )

        # Score eligible jobs per active resume
        for resume in resumes:
            user_cfg = await get_all_settings(db, user_id=resume.owner_id)
            score_weights = user_cfg["score_weights"]
            threshold = float(user_cfg["match_threshold"])
            unpossessed_gaps = await _get_active_forge_unpossessed_gaps(
                db, owner_id=resume.owner_id
            )
            prepared_resume = prepare_resume(
                skills=resume.skills_json,
                responsibilities=resume.responsibilities_json,
                target_titles=resume.target_titles_json,
                years_of_experience=resume.years_of_experience,
                raw_text=resume.raw_text,
                unpossessed_gaps=unpossessed_gaps,
            )

            batch_args = [
                (batch, prepared_resume, score_weights, threshold, resume.id, resume.version, now)
                for batch in job_batches
            ]
            match_inserts: list[dict[str, object]] = []
            if use_process_pool:
                try:
                    with ProcessPoolExecutor(max_workers=max_workers) as pool:
                        for batch_result in pool.map(_score_job_batch, batch_args):
                            match_inserts.extend(batch_result)
                except Exception as exc:
                    # Fallback for daemonic worker processes that cannot spawn children
                    logger.debug("[Rescore] ProcessPoolExecutor unavailable (%s), using threads", exc)
                    with ThreadPoolExecutor(max_workers=max_workers) as pool:
                        for batch_result in pool.map(_score_job_batch, batch_args):
                            match_inserts.extend(batch_result)
            elif use_thread_pool:
                with ThreadPoolExecutor(max_workers=max_workers) as pool:
                    for batch_result in pool.map(_score_job_batch, batch_args):
                        match_inserts.extend(batch_result)
            else:
                for args in batch_args:
                    match_inserts.extend(_score_job_batch(args))

            await db.execute(delete(JobMatch).where(JobMatch.resume_profile_id == resume.id))
            if match_inserts:
                ins_stmt = insert(JobMatch)
                for i in range(0, len(match_inserts), chunk_size):
                    await db.execute(ins_stmt, match_inserts[i : i + chunk_size])
                total_scored += len(match_inserts)

        await db.commit()

    elapsed_ms = (time.perf_counter() - t0) * 1000
    logger.info(
        "[Rescore] Scored %d matches across %d resumes (owner_id=%s, loc_updates=%d) in %.1fms",
        total_scored,
        len(resumes),
        owner_id,
        len(loc_updates),
        elapsed_ms,
    )
    return total_scored


@celery_app.task(
    name="app.workers.process_tasks.process_job_event",
    bind=True,
    max_retries=3,
    default_retry_delay=20,
)
def process_job_event(self, job_event_id: int) -> dict[str, object]:
    return asyncio.run(_process_job_event_async(job_event_id))


@celery_app.task(name="app.workers.process_tasks.rescore_all_open_jobs")
def rescore_all_open_jobs(owner_id: int | None = None) -> int:
    return asyncio.run(_rescore_all_open_jobs_async(owner_id=owner_id))


@celery_app.task(name="app.workers.process_tasks.record_process_heartbeat")
def record_process_heartbeat() -> str:
    ts = utcnow().isoformat()
    client = None
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=5, socket_timeout=5
        )
        client.set(PROCESS_HEARTBEAT_REDIS_KEY, ts, ex=180)
    except Exception:
        logger.warning("[Heartbeat] Failed to write process heartbeat to Redis", exc_info=True)
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
    return ts


async def _recover_pending_jobs_async() -> int:
    """Re-enqueue jobs left in location_eligibility='pending' and backfill unscored eligible open jobs."""
    from app.models.matching import JobMatch

    cutoff = utcnow() - timedelta(minutes=2)
    event_ids: list[int] = []
    backfilled = 0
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

        # Backfill open eligible jobs missing a JobMatch for any active resume
        resumes = await _load_active_resumes_for_fanout(db)
        if resumes:
            target_resume_ids = [r.id for r in resumes]
            fully_scored_subq = (
                select(JobMatch.job_posting_id)
                .where(JobMatch.resume_profile_id.in_(target_resume_ids))
                .group_by(JobMatch.job_posting_id)
                .having(
                    func.count(func.distinct(JobMatch.resume_profile_id))
                    >= len(target_resume_ids)
                )
            )
            missing_jobs = list(
                (
                    await db.execute(
                        select(JobPosting)
                        .where(
                            JobPosting.status == "open",
                            JobPosting.location_eligibility == "eligible",
                            JobPosting.created_at <= cutoff,
                            ~JobPosting.id.in_(fully_scored_subq),
                        )
                        .order_by(desc(JobPosting.first_seen_at))
                        .limit(100)
                    )
                )
                .scalars()
                .all()
            )
            if missing_jobs:
                for resume in resumes:
                    user_cfg = await get_all_settings(db, user_id=resume.owner_id)
                    unpossessed_gaps = await _get_active_forge_unpossessed_gaps(
                        db, owner_id=resume.owner_id
                    )
                    for job in missing_jobs:
                        await score_and_persist_job(
                            db,
                            job=job,
                            resume=resume,
                            unpossessed_gaps=unpossessed_gaps,
                            weights=user_cfg["score_weights"],
                            threshold=float(user_cfg["match_threshold"]),
                        )
                        backfilled += 1
                await db.commit()

    for ev_id in event_ids:
        process_job_event.delay(ev_id)
    if event_ids or backfilled:
        logger.info(
            "[Recovery] Re-enqueued %s pending job events; backfilled %s missing matches",
            len(event_ids),
            backfilled,
        )
    return len(event_ids) + backfilled


@celery_app.task(name="app.workers.process_tasks.recover_pending_jobs")
def recover_pending_jobs() -> int:
    return asyncio.run(_recover_pending_jobs_async())


async def _process_unscored_jobs_batch_async(
    limit: int = 100,
    concurrency: int = 10,
    resume_profile_id: int | None = None,
) -> dict[str, int]:
    """Score up to `limit` unscored open jobs in parallel (default 100 jobs/batch)."""
    from app.models.matching import JobMatch

    async with AsyncSessionLocal() as db:
        if resume_profile_id is not None:
            target_resume_ids = [resume_profile_id]
        else:
            resumes = await _load_active_resumes_for_fanout(db)
            target_resume_ids = [r.id for r in resumes]

        if not target_resume_ids:
            return {"queued": 0, "processed": 0, "errors": 0}

        fully_scored_subq = (
            select(JobMatch.job_posting_id)
            .where(JobMatch.resume_profile_id.in_(target_resume_ids))
            .group_by(JobMatch.job_posting_id)
            .having(
                func.count(func.distinct(JobMatch.resume_profile_id))
                >= len(target_resume_ids)
            )
        )
        res = await db.execute(
            select(JobPosting.id)
            .where(
                JobPosting.status == "open",
                JobPosting.location_eligibility.in_(("eligible", "pending")),
                ~JobPosting.id.in_(fully_scored_subq),
            )
            .order_by(desc(JobPosting.first_seen_at))
            .limit(limit)
        )
        job_ids = list(res.scalars().all())
        event_ids: list[int] = []
        for job_id in job_ids:
            ev_id = (
                await db.execute(
                    select(JobEvent.id)
                    .where(
                        JobEvent.job_posting_id == job_id,
                        JobEvent.event_type.in_(("new", "repost", "update")),
                    )
                    .order_by(desc(JobEvent.created_at))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if ev_id is not None:
                event_ids.append(ev_id)

    if not event_ids:
        return {"queued": 0, "processed": 0, "errors": 0}

    sem = asyncio.Semaphore(max(1, concurrency))

    async def _run_one(ev_id: int) -> bool:
        async with sem:
            try:
                await _process_job_event_async(ev_id)
                return True
            except Exception as exc:
                logger.warning("[BatchScore] Failed job_event_id=%s: %s", ev_id, exc)
                return False

    results = await asyncio.gather(*(_run_one(ev_id) for ev_id in event_ids))
    processed = sum(1 for ok in results if ok)
    errors = len(results) - processed
    logger.info(
        "[BatchScore] Batch complete: queued=%s processed=%s errors=%s",
        len(event_ids),
        processed,
        errors,
    )
    return {"queued": len(event_ids), "processed": processed, "errors": errors}


@celery_app.task(name="app.workers.process_tasks.process_unscored_jobs_batch")
def process_unscored_jobs_batch(limit: int = 100, concurrency: int = 10) -> dict[str, int]:
    return asyncio.run(_process_unscored_jobs_batch_async(limit=limit, concurrency=concurrency))
