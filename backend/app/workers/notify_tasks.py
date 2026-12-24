"""Celery notification tasks: Telegram delivery and outbox retry sweeper."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import timedelta

import redis
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.base import utcnow
from app.models.notification import NotificationOutbox
from app.services.notification_service import (
    deliver_outbox_item,
    find_due_outbox_ids,
)
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

TELEGRAM_POLL_LOCK_KEY = "autojobs:telegram:poll_lock"
TELEGRAM_409_BACKOFF_KEY = "autojobs:telegram:409_backoff"
OUTBOX_LOCK_PREFIX = "autojobs:notify:outbox:"


def _get_redis() -> redis.Redis | None:
    try:
        return redis.Redis.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    except Exception:
        return None


def _acquire_lock(client: redis.Redis | None, key: str, ttl_seconds: int) -> str | None:
    if client is None:
        return "no-redis"
    token = uuid.uuid4().hex
    try:
        if client.set(key, token, nx=True, ex=ttl_seconds):
            return token
        return None
    except Exception:
        return "no-redis"


def _release_lock(client: redis.Redis | None, key: str, token: str | None) -> None:
    if client is None or not token or token == "no-redis":
        return
    try:
        # Only release if we still own the lock
        cur = client.get(key)
        if cur is not None and cur.decode("utf-8", errors="ignore") == token:
            client.delete(key)
    except Exception:
        pass
    finally:
        try:
            client.close()
        except Exception:
            pass


async def _has_prior_sent_notification(db, outbox: NotificationOutbox) -> bool:
    """Return True if another outbox row for the same (owner_id, job_posting_id, channel) was already sent."""
    if outbox.job_posting_id is None:
        return False
    event_type = str((outbox.payload_json or {}).get("event_type") or "new").lower()
    stmt = select(NotificationOutbox.id).where(
        NotificationOutbox.id != outbox.id,
        NotificationOutbox.job_posting_id == outbox.job_posting_id,
        NotificationOutbox.channel == outbox.channel,
        NotificationOutbox.status == "sent",
    )
    if outbox.owner_id is None:
        stmt = stmt.where(NotificationOutbox.owner_id.is_(None))
    else:
        stmt = stmt.where(NotificationOutbox.owner_id == outbox.owner_id)
    if event_type == "repost":
        stmt = stmt.where(NotificationOutbox.updated_at >= utcnow() - timedelta(hours=24))
    res = await db.execute(stmt.limit(1))
    return res.scalar_one_or_none() is not None


async def _deliver_async(outbox_id: int) -> dict[str, object]:
    async with AsyncSessionLocal() as db:
        outbox = await db.get(NotificationOutbox, outbox_id)
        if outbox is not None and outbox.status != "sent":
            if await _has_prior_sent_notification(db, outbox):
                outbox.status = "suppressed"
                outbox.last_error = "Suppressed duplicate notification for already-notified job"
                outbox.next_retry_at = None
                outbox.updated_at = utcnow()
                await db.commit()
                return {"status": "suppressed_duplicate", "outbox_id": outbox_id}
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
    client = _get_redis()
    lock_key = f"{OUTBOX_LOCK_PREFIX}{outbox_id}"
    token = _acquire_lock(client, lock_key, ttl_seconds=60)
    if token is None:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
        return {"status": "skipped_locked", "outbox_id": outbox_id}
    try:
        return asyncio.run(_deliver_async(outbox_id))
    finally:
        _release_lock(client, lock_key, token)


async def _poll_telegram_commands_async() -> dict[str, object]:
    from app.services.telegram_bot_service import poll_and_process_telegram_updates

    async with AsyncSessionLocal() as db:
        result = await poll_and_process_telegram_updates(db)
        await db.commit()
        return result


@celery_app.task(name="app.workers.notify_tasks.sweep_pending_outbox")
def sweep_pending_outbox() -> int:
    return asyncio.run(_sweep_async())


@celery_app.task(name="app.workers.notify_tasks.poll_telegram_commands")
def poll_telegram_commands() -> dict[str, object]:
    client = _get_redis()
    if client is not None:
        try:
            if client.get(TELEGRAM_409_BACKOFF_KEY):
                client.close()
                return {"status": "backoff_409", "processed": 0}
        except Exception:
            pass
    token = _acquire_lock(client, TELEGRAM_POLL_LOCK_KEY, ttl_seconds=60)
    if token is None:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
        return {"status": "skipped_locked", "processed": 0}
    try:
        result = asyncio.run(_poll_telegram_commands_async())
        if isinstance(result, dict) and result.get("http_status") == 409 and client is not None:
            try:
                client.set(TELEGRAM_409_BACKOFF_KEY, "1", ex=60)
            except Exception:
                pass
        return result
    except TimeoutError:
        return {"status": "timeout", "processed": 0}
    finally:
        _release_lock(client, TELEGRAM_POLL_LOCK_KEY, token)
