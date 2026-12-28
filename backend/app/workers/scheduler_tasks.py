"""Celery Beat scheduler tasks: staggered company fan-out and worker heartbeats."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from datetime import timedelta

import redis
from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.job import JobPosting
from app.models.monitoring import MonitoringRun
from app.services.maintenance_service import (
    auto_close_stale_open_jobs,
    compute_effective_interval_seconds,
    reprobe_transient_paused_sources,
)
from app.services.settings_service import get_all_settings
from app.workers.celery_app import celery_app
from app.workers.monitor_tasks import monitor_company_source

logger = logging.getLogger(__name__)

HEARTBEAT_REDIS_KEY = "autojobs:worker:heartbeat"
PROCESS_HEARTBEAT_REDIS_KEY = "autojobs:worker:heartbeat:process"
QUEUED_LOCK_PREFIX = "autojobs:monitor:queued:"
STALE_RUN_MINUTES = 10
MAX_DISPATCH_PER_TICK = 40
MAX_WORKDAY_DISPATCH_PER_TICK = 3
WORKDAY_SOURCE_TYPES = {"workday", "nvidia"}
STRUCTURED_ATS_TYPES = {
    "nvidia",
    "google",
    "workday",
    "eightfold",
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
}


def _run_async(coro):
    return asyncio.run(coro)


_REDIS_POOL: redis.ConnectionPool | None = None


def _get_redis():
    global _REDIS_POOL
    try:
        if _REDIS_POOL is None:
            _REDIS_POOL = redis.ConnectionPool.from_url(
                settings.REDIS_URL,
                socket_connect_timeout=2,
                socket_timeout=2,
                max_connections=8,
            )
        return redis.Redis(connection_pool=_REDIS_POOL)
    except Exception:
        return None


def acquire_source_dispatch_lock(company_source_id: int, ttl_seconds: int = 180) -> bool:
    """Acquire Redis NX in-flight lock for a source; returns True if acquired or Redis unavailable."""
    client = _get_redis()
    if client is None:
        return True
    try:
        return bool(
            client.set(
                f"{QUEUED_LOCK_PREFIX}{company_source_id}",
                utcnow().isoformat(),
                nx=True,
                ex=max(30, int(ttl_seconds)),
            )
        )
    except Exception:
        return True


def clear_source_dispatch_lock(company_source_id: int) -> None:
    """Release the Redis in-flight dispatch lock once a source check completes."""
    client = _get_redis()
    if client is None:
        return
    try:
        client.delete(f"{QUEUED_LOCK_PREFIX}{company_source_id}")
    except Exception:
        pass


async def _dispatch_due_checks_async() -> int:
    now = utcnow()
    async with AsyncSessionLocal() as db:
        app_cfg = await get_all_settings(db)
        interval_sec = int(app_cfg.get("monitoring_interval_seconds", 300))

        reopened = await reprobe_transient_paused_sources(db, cooldown_hours=6, limit=5)
        if reopened:
            await db.commit()
            logger.info("[Scheduler] Half-open re-probe re-enabled sources: %s", reopened)

        result = await db.execute(
            select(CompanySource)
            .join(Company, CompanySource.company_id == Company.id)
            .options(selectinload(CompanySource.company))
            .where(Company.is_enabled.is_(True), CompanySource.is_enabled.is_(True))
        )
        sources = list(result.scalars().all())

    due_sources: list[CompanySource] = []
    for src in sources:
        if src.last_attempt_at is None:
            due_sources.append(src)
            continue
        elapsed = (now - src.last_attempt_at).total_seconds()
        effective_interval = compute_effective_interval_seconds(
            interval_sec,
            src.config_json,
            src.consecutive_failures,
        )
        if elapsed >= effective_interval:
            due_sources.append(src)

    if not due_sources:
        return 0

    def _backoff_mult(s: CompanySource) -> int:
        b = (s.config_json or {}).get("_adaptive_backoff")
        return int(b.get("multiplier", 1)) if isinstance(b, dict) else 1

    # Fair round-robin ordering: structured ATS adapters first, healthy 1x sources before backed-off sources, then oldest-attempted first.
    due_sources.sort(
        key=lambda s: (
            0 if s.source_type in STRUCTURED_ATS_TYPES else 1,
            _backoff_mult(s) > 1,
            s.consecutive_failures > 0,
            s.last_attempt_at.timestamp() if s.last_attempt_at else 0.0,
            s.id,
        )
    )
    # Cap concurrent Workday tenants per tick to avoid cross-tenant Cloudflare IP 429 bursts
    batch: list[CompanySource] = []
    workday_picked = 0
    for src in due_sources:
        if len(batch) >= MAX_DISPATCH_PER_TICK:
            break
        if src.source_type in WORKDAY_SOURCE_TYPES:
            if workday_picked >= MAX_WORKDAY_DISPATCH_PER_TICK:
                continue
            workday_picked += 1
        batch.append(src)

    redis_client = _get_redis()
    # Stagger checks across a window to prevent synchronized request bursts
    stagger_window = min(max(10, interval_sec // 3), 55)
    dispatched = 0
    workday_slot = 0
    for idx, src in enumerate(batch):
        if src.source_type in WORKDAY_SOURCE_TYPES:
            # Spread Workday tenants evenly (~18s apart) across the beat window
            countdown = int(
                workday_slot * max(15, stagger_window // max(1, workday_picked))
            ) + random.randint(0, 3)
            workday_slot += 1
        else:
            countdown = int((idx / max(1, len(batch))) * stagger_window) + random.randint(0, 3)
        if redis_client is not None:
            lock_key = f"{QUEUED_LOCK_PREFIX}{src.id}"
            lock_ttl = max(180, countdown + 180)
            try:
                acquired = redis_client.set(lock_key, now.isoformat(), nx=True, ex=lock_ttl)
                if not acquired:
                    continue
            except Exception:
                # Avoid blocking 40 * socket_timeout if Redis is unreachable
                redis_client = None
        monitor_company_source.apply_async(args=[src.id], countdown=countdown)
        dispatched += 1

    if dispatched:
        logger.info("[Scheduler] Dispatched %s due company source checks", dispatched)
    return dispatched


async def _reap_stale_runs_async() -> int:
    cutoff = utcnow() - timedelta(minutes=STALE_RUN_MINUTES)
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(MonitoringRun).where(
                MonitoringRun.status == "running",
                MonitoringRun.started_at <= cutoff,
            )
        )
        stale_runs = list(res.scalars().all())
        if not stale_runs:
            return 0
        now = utcnow()
        for run in stale_runs:
            run.status = "failed"
            run.finished_at = now
            run.error_message = "Marked failed after worker timeout or restart"
            clear_source_dispatch_lock(run.company_source_id)
        await db.commit()
    logger.warning("[Scheduler] Reaped %s stale monitoring runs", len(stale_runs))
    return len(stale_runs)


@celery_app.task(name="app.workers.scheduler_tasks.dispatch_due_checks")
def dispatch_due_checks() -> int:
    try:
        return _run_async(_dispatch_due_checks_async())
    except SoftTimeLimitExceeded:
        logger.warning("[Scheduler] dispatch_due_checks hit SoftTimeLimitExceeded")
        return 0


@celery_app.task(name="app.workers.scheduler_tasks.reap_stale_monitoring_runs")
def reap_stale_monitoring_runs() -> int:
    return _run_async(_reap_stale_runs_async())


async def _purge_expired_jobs_async(
    batch_size: int = 250,
    max_batches: int = 20,
    max_seconds: float = 80.0,
) -> int:
    t0 = time.monotonic()
    total_deleted = 0
    retention_days = 30

    async with AsyncSessionLocal() as db:
        app_cfg = await get_all_settings(db)
        retention_days = max(1, int(app_cfg.get("job_retention_days", 30)))
        closed_stale = await auto_close_stale_open_jobs(db, stale_days=retention_days)
        if closed_stale:
            await db.commit()
            logger.info(
                "[Maintenance] Auto-closed %s stale open jobs not seen in >%s days",
                closed_stale,
                retention_days,
            )

    cutoff = utcnow() - timedelta(days=retention_days)
    age_expr = func.coalesce(JobPosting.source_published_at, JobPosting.first_seen_at)

    for _ in range(max_batches):
        if (time.monotonic() - t0) >= max_seconds:
            break
        async with AsyncSessionLocal() as db:
            id_rows = list(
                (
                    await db.execute(
                        select(JobPosting.id)
                        .where(age_expr < cutoff, JobPosting.status != "open")
                        .order_by(JobPosting.id)
                        .limit(batch_size)
                    )
                )
                .scalars()
                .all()
            )
            if not id_rows:
                break
            await db.execute(delete(JobPosting).where(JobPosting.id.in_(id_rows)))
            await db.commit()
            total_deleted += len(id_rows)

    if total_deleted:
        logger.info("[Maintenance] Purged %s jobs older than %s days", total_deleted, retention_days)
    return total_deleted


@celery_app.task(name="app.workers.scheduler_tasks.purge_expired_jobs_task")
def purge_expired_jobs_task() -> int:
    try:
        return _run_async(_purge_expired_jobs_async())
    except SoftTimeLimitExceeded:
        logger.warning("[Maintenance] purge_expired_jobs_task hit SoftTimeLimitExceeded")
        return 0


async def _revalidate_and_discover_sources_async() -> dict[str, object]:
    from app.services.discovery_service import run_incremental_discovery_batch

    async with AsyncSessionLocal() as db:
        return await run_incremental_discovery_batch(
            db,
            revalidate_days=settings.CAREER_DISCOVERY_REVALIDATE_DAYS,
            batch_size=settings.DISCOVERY_BATCH_SIZE,
            auto_add=True,
        )


@celery_app.task(name="app.workers.scheduler_tasks.revalidate_and_discover_sources")
def revalidate_and_discover_sources() -> dict[str, object]:
    try:
        return _run_async(_revalidate_and_discover_sources_async())
    except SoftTimeLimitExceeded:
        logger.warning("[Discovery] revalidate_and_discover_sources hit SoftTimeLimitExceeded")
        return {"status": "timeout"}


@celery_app.task(name="app.workers.scheduler_tasks.record_heartbeat")
def record_heartbeat() -> str:
    ts = utcnow().isoformat()
    client = _get_redis()
    if client is not None:
        try:
            client.set(HEARTBEAT_REDIS_KEY, ts, ex=180)
        except Exception:
            logger.warning("[Heartbeat] Failed to write monitor heartbeat to Redis", exc_info=True)
        finally:
            try:
                client.close()
            except Exception:
                pass
    return ts


def touch_worker_heartbeats(queues: set[str] | list[str] | tuple[str, ...]) -> dict[str, str]:
    """Refresh Redis heartbeat keys for all queue groups served by the current worker."""
    qset = {str(q).strip().lower() for q in queues if q}
    ts = utcnow().isoformat()
    written: dict[str, str] = {}
    if not qset:
        return written
    client = _get_redis()
    if client is None:
        return written
    try:
        if "monitor" in qset:
            client.set(HEARTBEAT_REDIS_KEY, ts, ex=180)
            written["monitor"] = ts
        if "process" in qset or "notify" in qset:
            client.set(PROCESS_HEARTBEAT_REDIS_KEY, ts, ex=180)
            written["process"] = ts
    except Exception:
        logger.warning("[Heartbeat] Failed to refresh worker heartbeats in Redis", exc_info=True)
    finally:
        try:
            client.close()
        except Exception:
            pass
    return written


def get_worker_heartbeat() -> dict[str, object]:
    """Read monitor and process worker heartbeat timestamps from Redis."""
    client = None
    try:
        client = _get_redis()
        if client is None:
            raise RuntimeError("Redis client unavailable")
        raw_mon = client.get(HEARTBEAT_REDIS_KEY)
        raw_proc = client.get(PROCESS_HEARTBEAT_REDIS_KEY)
        mon_ts = raw_mon.decode("utf-8") if raw_mon else None
        proc_ts = raw_proc.decode("utf-8") if raw_proc else None
        return {
            "alive": bool(mon_ts),
            "last_heartbeat": mon_ts,
            "workers": {
                "monitor": {"alive": bool(mon_ts), "last_heartbeat": mon_ts},
                "process": {"alive": bool(proc_ts), "last_heartbeat": proc_ts},
            },
        }
    except Exception as exc:
        return {
            "alive": False,
            "last_heartbeat": None,
            "workers": {
                "monitor": {"alive": False, "last_heartbeat": None},
                "process": {"alive": False, "last_heartbeat": None},
            },
            "error": str(exc),
        }
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
