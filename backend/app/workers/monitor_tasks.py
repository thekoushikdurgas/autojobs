"""Celery monitoring task: isolated per-company extraction and ingestion."""

from __future__ import annotations

import asyncio
import logging
import time

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.adapters.registry import get_adapter
from app.database import AsyncSessionLocal
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.monitoring import MonitoringRun
from app.services.job_ingestion_service import ingest_discovered_jobs
from app.services.maintenance_service import (
    get_source_base_interval_seconds,
    should_auto_pause_source,
    update_adaptive_backoff,
)
from app.services.settings_service import get_all_settings
from app.workers.celery_app import celery_app
from app.workers.process_tasks import process_job_event

logger = logging.getLogger(__name__)

# Keep adapter HTTP/browser fetch safely below Celery's 120s soft time limit
# so timeouts are caught cleanly inside the coroutine instead of interrupting
# the asyncio event loop and leaving MonitoringRun rows stuck in "running".
ADAPTER_FETCH_TIMEOUT_SECONDS = 75


async def _mark_source_run_failed_async(
    company_source_id: int,
    error_msg: str,
    *,
    run_id: int | None = None,
) -> int:
    """Mark orphaned 'running' MonitoringRun row(s) for a source as 'failed'."""
    now = utcnow()
    updated = 0
    async with AsyncSessionLocal() as db:
        stmt = select(MonitoringRun).where(
            MonitoringRun.company_source_id == company_source_id,
            MonitoringRun.status == "running",
        )
        if run_id is not None:
            stmt = stmt.where(MonitoringRun.id == run_id)
        runs = list((await db.execute(stmt)).scalars().all())
        for run in runs:
            run.status = "failed"
            run.finished_at = now
            run.error_message = error_msg[:2000]
            updated += 1
        source = await db.get(CompanySource, company_source_id)
        if source is not None:
            source.last_error = error_msg[:2000]
            source.consecutive_failures = (source.consecutive_failures or 0) + 1
        await db.commit()
    return updated


async def _monitor_source_async(company_source_id: int) -> dict[str, int | str]:
    t0 = time.monotonic()
    started = utcnow()
    event_ids: list[int] = []

    # Phase 1: Load source metadata, record "running" MonitoringRun, and release
    # the DB connection BEFORE network I/O so Postgres never sees an
    # idle-in-transaction session during long scrapes.
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(CompanySource)
            .options(selectinload(CompanySource.company).selectinload(Company.sources))
            .where(CompanySource.id == company_source_id)
        )
        source = res.scalar_one_or_none()
        if source is None:
            return {"status": "missing"}

        app_cfg = await get_all_settings(db)
        closure_runs = int(app_cfg.get("closure_confirmation_runs", 3))
        retention_days = int(app_cfg.get("job_retention_days", 30))
        auto_pause_hard = bool(app_cfg.get("auto_pause_on_hard_error", True))
        auto_pause_transient = int(app_cfg.get("auto_pause_transient_failures", 3))
        base_interval_sec = int(app_cfg.get("monitoring_interval_seconds", 300))

        source_type = source.source_type
        source_url = source.source_url
        config_json = dict(source.config_json or {})
        company_slug = source.company.slug if source.company else "company"

        run = MonitoringRun(
            company_source_id=source.id,
            status="running",
            started_at=started,
        )
        db.add(run)
        source.last_attempt_at = started
        await db.commit()
        run_id = run.id

    # Phase 2: Perform network/browser scraping with NO open DB session/transaction.
    fetch_error: Exception | None = None
    jobs = []
    raw_hash = ""
    try:
        adapter = get_adapter(source_type, source_url, config_json)
        jobs, raw_hash = await asyncio.wait_for(
            adapter.run(company_slug),
            timeout=ADAPTER_FETCH_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        fetch_error = TimeoutError(
            f"Adapter fetch timed out after {ADAPTER_FETCH_TIMEOUT_SECONDS}s ({source_type})"
        )
        fetch_error.__cause__ = exc
    except Exception as exc:
        fetch_error = exc

    # Phase 3: Re-open a fresh DB session to persist ingestion results or failure.
    try:
        async with AsyncSessionLocal() as db:
            res = await db.execute(
                select(CompanySource)
                .options(selectinload(CompanySource.company).selectinload(Company.sources))
                .where(CompanySource.id == company_source_id)
            )
            source = res.scalar_one_or_none()
            run = await db.get(MonitoringRun, run_id)
            if source is None or run is None:
                return {"status": "missing"}

            try:
                if fetch_error is not None:
                    raise fetch_error

                summary = await ingest_discovered_jobs(
                    db,
                    source=source,
                    jobs=jobs,
                    raw_html_hash=raw_hash,
                    closure_confirmation_runs=closure_runs,
                    retention_days=retention_days,
                )

                finished = utcnow()
                run.status = "success"
                run.finished_at = finished
                run.duration_ms = int((time.monotonic() - t0) * 1000)
                run.jobs_discovered = summary.jobs_discovered
                run.jobs_inserted = summary.jobs_inserted
                run.jobs_updated = summary.jobs_updated
                run.jobs_closed = summary.jobs_closed
                run.jobs_reposted = summary.jobs_reposted

                source.last_success_at = finished
                source.last_error = None
                source.consecutive_failures = 0
                source_base_interval = get_source_base_interval_seconds(
                    source.config_json, base_interval_sec
                )
                source.config_json = update_adaptive_backoff(
                    source.config_json,
                    jobs_discovered=summary.jobs_discovered,
                    failed=False,
                    base_interval_sec=source_base_interval,
                )
                event_ids = summary.created_event_ids
                await db.commit()

                logger.info(
                    "[Monitor] %s (%s): discovered=%s inserted=%s updated=%s closed=%s reposted=%s",
                    source.company.name,
                    source.source_type,
                    summary.jobs_discovered,
                    summary.jobs_inserted,
                    summary.jobs_updated,
                    summary.jobs_closed,
                    summary.jobs_reposted,
                )
            except Exception as exc:
                finished = utcnow()
                err_msg = f"{type(exc).__name__}: {exc}"
                run.status = "failed"
                run.finished_at = finished
                run.duration_ms = int((time.monotonic() - t0) * 1000)
                run.error_message = err_msg[:2000]

                source.last_error = err_msg[:2000]
                source.consecutive_failures = (source.consecutive_failures or 0) + 1
                source_base_interval = get_source_base_interval_seconds(
                    source.config_json, base_interval_sec
                )
                source.config_json = update_adaptive_backoff(
                    source.config_json,
                    jobs_discovered=0,
                    failed=True,
                    rate_limited=("429" in err_msg),
                    base_interval_sec=source_base_interval,
                )

                should_pause, pause_reason = should_auto_pause_source(
                    source.last_error,
                    source.consecutive_failures,
                    auto_pause_on_hard_error=auto_pause_hard,
                    transient_failure_threshold=auto_pause_transient,
                    source_type=source.source_type,
                    never_succeeded=(source.last_success_at is None),
                )
                if should_pause:
                    source.is_enabled = False
                    if pause_reason != "hard_error":
                        cfg = dict(source.config_json or {})
                        backoff = (
                            dict(cfg.get("_adaptive_backoff") or {})
                            if isinstance(cfg.get("_adaptive_backoff"), dict)
                            else {}
                        )
                        backoff["paused_reason"] = pause_reason
                        backoff["paused_at"] = finished.isoformat()
                        cfg["_adaptive_backoff"] = backoff
                        source.config_json = cfg
                    if source.company is not None and not any(
                        s.is_enabled for s in source.company.sources
                    ):
                        source.company.is_enabled = False
                    logger.warning(
                        "[Monitor] Auto-paused company '%s' (source_id=%s, reason=%s): %s",
                        source.company.name if source.company else "?",
                        source.id,
                        pause_reason,
                        err_msg[:200],
                    )

                await db.commit()
                logger.error(
                    "[Monitor] Source %s (%s) failed: %s",
                    source.id,
                    source.source_type,
                    err_msg,
                )
                return {"status": "failed", "error": err_msg}
    except SoftTimeLimitExceeded:
        await _mark_source_run_failed_async(
            company_source_id,
            "SoftTimeLimitExceeded",
            run_id=run_id,
        )
        logger.error(
            "[Monitor] Source %s hit Celery SoftTimeLimitExceeded",
            company_source_id,
        )
        return {"status": "failed", "error": "SoftTimeLimitExceeded"}
    finally:
        from app.workers.scheduler_tasks import clear_source_dispatch_lock

        clear_source_dispatch_lock(company_source_id)

    # Dispatch downstream processing after DB commit so workers see committed rows
    for event_id in event_ids:
        process_job_event.delay(event_id)

    return {"status": "success", "events_dispatched": len(event_ids)}


@celery_app.task(
    name="app.workers.monitor_tasks.monitor_company_source",
    bind=True,
    max_retries=2,
    default_retry_delay=30,
)
def monitor_company_source(self, company_source_id: int) -> dict[str, int | str]:
    try:
        return asyncio.run(_monitor_source_async(company_source_id))
    except SoftTimeLimitExceeded:
        from app.workers.scheduler_tasks import clear_source_dispatch_lock

        clear_source_dispatch_lock(company_source_id)
        try:
            asyncio.run(
                _mark_source_run_failed_async(
                    company_source_id,
                    "SoftTimeLimitExceeded",
                )
            )
        except Exception:
            logger.exception(
                "[Monitor] Failed marking MonitoringRun failed after SoftTimeLimitExceeded for source %s",
                company_source_id,
            )
        logger.error(
            "[Monitor] Source %s hit Celery SoftTimeLimitExceeded",
            company_source_id,
        )
        return {"status": "failed", "error": "SoftTimeLimitExceeded"}
