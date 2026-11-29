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
    try:
        async with AsyncSessionLocal() as db:
            result = await deliver_outbox_item(db, outbox_id)
            await db.commit()
            # region agent log
            try:
                import json as _dbg_json, time as _dbg_time
                with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-13ccb2.log", "a", encoding="utf-8") as _dbg_f:
                    _dbg_f.write(_dbg_json.dumps({"sessionId":"13ccb2","runId":"pre-fix","hypothesisId":"A,B,C","location":"workers/notify_tasks.py:_deliver_async:ok","message":"Worker delivered outbox","data":{"outbox_id":outbox_id,"result":result},"timestamp":int(_dbg_time.time()*1000)}) + "\n")
            except Exception:
                pass
            # endregion
            return result
    except Exception as exc:
        # region agent log
        try:
            import json as _dbg_json, time as _dbg_time
            with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-13ccb2.log", "a", encoding="utf-8") as _dbg_f:
                _dbg_f.write(_dbg_json.dumps({"sessionId":"13ccb2","runId":"pre-fix","hypothesisId":"B,C","location":"workers/notify_tasks.py:_deliver_async:err","message":"Worker _deliver_async raised","data":{"outbox_id":outbox_id,"error":f"{type(exc).__name__}: {exc}"},"timestamp":int(_dbg_time.time()*1000)}) + "\n")
        except Exception:
            pass
        # endregion
        raise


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
    # region agent log
    try:
        import json as _dbg_json, time as _dbg_time
        with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-13ccb2.log", "a", encoding="utf-8") as _dbg_f:
            _dbg_f.write(_dbg_json.dumps({"sessionId":"13ccb2","runId":"pre-fix","hypothesisId":"A","location":"workers/notify_tasks.py:deliver_notification:entry","message":"Celery task started","data":{"outbox_id":outbox_id,"task_id":getattr(self.request,"id",None)},"timestamp":int(_dbg_time.time()*1000)}) + "\n")
    except Exception:
        pass
    # endregion
    return asyncio.run(_deliver_async(outbox_id))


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
    return asyncio.run(_poll_telegram_commands_async())
