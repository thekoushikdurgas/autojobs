"""Celery monitoring task: isolated per-company extraction and ingestion."""

from __future__ import annotations

import asyncio
import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.adapters.registry import get_adapter
from app.database import AsyncSessionLocal
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.monitoring import MonitoringRun
from app.services.job_ingestion_service import ingest_discovered_jobs
from app.services.maintenance_service import should_auto_pause_source
from app.services.settings_service import get_all_settings
from app.workers.celery_app import celery_app
from app.workers.process_tasks import process_job_event

logger = logging.getLogger(__name__)


async def _monitor_source_async(company_source_id: int) -> dict[str, int | str]:
    t0 = time.monotonic()
    started = utcnow()
    event_ids: list[int] = []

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

        run = MonitoringRun(
            company_source_id=source.id,
            status="running",
            started_at=started,
        )
        db.add(run)
        source.last_attempt_at = started
        await db.commit()

        try:
            adapter = get_adapter(source.source_type, source.source_url, source.config_json)
            jobs, raw_hash = await adapter.run(source.company.slug)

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

            should_pause, pause_reason = should_auto_pause_source(
                source.last_error,
                source.consecutive_failures,
                auto_pause_on_hard_error=auto_pause_hard,
                transient_failure_threshold=auto_pause_transient,
            )
            if should_pause:
                source.is_enabled = False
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
    return asyncio.run(_monitor_source_async(company_source_id))
