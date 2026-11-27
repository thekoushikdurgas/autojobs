"""Celery notification tasks: Telegram delivery and outbox retry sweeper."""

from __future__ import annotations

import asyncio
import logging

from app.database import AsyncSessionLocal
from app.services.notification_service import (
    deliver_outbox_item,
    find_due_outbox_ids,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _deliver_async(outbox_id: int) -> dict[str, object]:
    async with AsyncSessionLocal() as db:
        result = await deliver_outbox_item(db, outbox_id)
        await db.commit()
        return result


async def _sweep_async() -> int:
    async with AsyncSessionLocal() as db:
        ids = await find_due_outbox_ids(db)
    for outbox_id in ids:
        deliver_notification.delay(outbox_id)
    if ids:
        logger.info("[NotifySweeper] Re-enqueued %s pending/retryable outbox items", len(ids))
    return len(ids)


@celery_app.task(
    name="app.workers.notify_tasks.deliver_notification",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
def deliver_notification(self, outbox_id: int) -> dict[str, object]:
    return asyncio.run(_deliver_async(outbox_id))


@celery_app.task(name="app.workers.notify_tasks.sweep_pending_outbox")
def sweep_pending_outbox() -> int:
    return asyncio.run(_sweep_async())
