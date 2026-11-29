"""Notification history, outbox retry, and Telegram test alert endpoints (strictly per-user)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.auth import User
from app.models.base import utcnow
from app.models.job import JobPosting
from app.models.notification import NotificationLog, NotificationOutbox
from app.schemas import NotificationLogResponse, NotificationOutboxResponse
from app.services.notification_service import send_telegram_message
from app.services.settings_service import get_telegram_config_status, get_telegram_credentials

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("/logs", response_model=list[NotificationLogResponse])
async def api_list_notification_logs(
    limit: int = Query(default=100, ge=1, le=200),
    status_filter: str | None = Query(default=None, alias="status"),
    sort_by: str = Query(default="sent_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationLogResponse]:
    stmt = select(NotificationLog).where(NotificationLog.owner_id == user.id)
    if status_filter:
        stmt = stmt.where(NotificationLog.status == status_filter)
    order_fn = asc if sort_dir == "asc" else desc
    sort_map = {
        "sent_at": NotificationLog.sent_at,
        "status": func.lower(NotificationLog.status),
        "http_status": NotificationLog.http_status,
        "external_message_id": func.lower(NotificationLog.external_message_id),
        "error_message": func.lower(NotificationLog.error_message),
    }
    sort_col = sort_map.get((sort_by or "sent_at").strip().lower(), NotificationLog.sent_at)
    stmt = stmt.order_by(order_fn(sort_col).nullslast(), desc(NotificationLog.id)).limit(limit)
    res = await db.execute(stmt)
    return [NotificationLogResponse.model_validate(row) for row in res.scalars().all()]


@router.get("/outbox", response_model=list[NotificationOutboxResponse])
async def api_list_outbox(
    limit: int = Query(default=100, ge=1, le=200),
    status_filter: str | None = Query(default=None, alias="status"),
    sort_by: str = Query(default="created_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationOutboxResponse]:
    stmt = select(NotificationOutbox).where(NotificationOutbox.owner_id == user.id)
    if status_filter:
        stmt = stmt.where(NotificationOutbox.status == status_filter)
    order_fn = asc if sort_dir == "asc" else desc
    sort_key = (sort_by or "created_at").strip().lower()
    if sort_key == "job":
        stmt = stmt.outerjoin(JobPosting, NotificationOutbox.job_posting_id == JobPosting.id)
        sort_col = func.lower(JobPosting.title)
    else:
        sort_map = {
            "status": func.lower(NotificationOutbox.status),
            "attempt_count": NotificationOutbox.attempt_count,
            "last_error": func.lower(NotificationOutbox.last_error),
            "created_at": NotificationOutbox.created_at,
        }
        sort_col = sort_map.get(sort_key, NotificationOutbox.created_at)
    stmt = stmt.order_by(order_fn(sort_col).nullslast(), desc(NotificationOutbox.id)).limit(limit)
    res = await db.execute(stmt)
    return [NotificationOutboxResponse.model_validate(row) for row in res.scalars().all()]


@router.get("/config-status")
async def api_telegram_status(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Report whether Telegram secrets are configured without ever returning the token."""
    return await get_telegram_config_status(db, user_id=user.id)


@router.post("/outbox/{outbox_id}/retry")
async def api_retry_outbox(
    outbox_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    outbox = await db.get(NotificationOutbox, outbox_id)
    # region agent log
    try:
        import json as _dbg_json, time as _dbg_time
        from app.config import settings as _dbg_settings
        with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-13ccb2.log", "a", encoding="utf-8") as _dbg_f:
            _dbg_f.write(_dbg_json.dumps({"sessionId":"13ccb2","runId":"pre-fix","hypothesisId":"A,C,D","location":"api/notifications.py:api_retry_outbox:entry","message":"Retry API called","data":{"outbox_id":outbox_id,"user_id":user.id,"found":outbox is not None,"outbox_owner_id":getattr(outbox,"owner_id",None),"status":getattr(outbox,"status",None),"attempts":getattr(outbox,"attempt_count",None),"broker_url":(_dbg_settings.CELERY_BROKER_URL or "").split("@")[-1]},"timestamp":int(_dbg_time.time()*1000)}) + "\n")
    except Exception:
        pass
    # endregion
    if outbox is None or outbox.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outbox item not found")
    if outbox.status == "sent":
        return {"status": "already_sent"}
    outbox.status = "pending"
    outbox.next_retry_at = utcnow()
    await db.commit()

    from app.workers.notify_tasks import deliver_notification

    try:
        async_res = deliver_notification.delay(outbox.id)
        # region agent log
        try:
            import json as _dbg_json, time as _dbg_time
            with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-13ccb2.log", "a", encoding="utf-8") as _dbg_f:
                _dbg_f.write(_dbg_json.dumps({"sessionId":"13ccb2","runId":"pre-fix","hypothesisId":"A,D","location":"api/notifications.py:api_retry_outbox:queued","message":"Celery delay succeeded","data":{"outbox_id":outbox.id,"task_id":getattr(async_res,"id",None)},"timestamp":int(_dbg_time.time()*1000)}) + "\n")
        except Exception:
            pass
        # endregion
    except Exception as exc:
        # region agent log
        try:
            import json as _dbg_json, time as _dbg_time
            with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-13ccb2.log", "a", encoding="utf-8") as _dbg_f:
                _dbg_f.write(_dbg_json.dumps({"sessionId":"13ccb2","runId":"pre-fix","hypothesisId":"A,D","location":"api/notifications.py:api_retry_outbox:delay_err","message":"Celery delay raised","data":{"outbox_id":outbox.id,"error":f"{type(exc).__name__}: {exc}"},"timestamp":int(_dbg_time.time()*1000)}) + "\n")
        except Exception:
            pass
        # endregion
        raise
    return {"status": "queued", "outbox_id": outbox.id}


@router.post("/test")
async def api_send_test_notification(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    token, chat_id = await get_telegram_credentials(db, user_id=user.id)
    ok, http_status, msg_id, error = await send_telegram_message(
        "<b>AutoJobs</b> — Test Telegram alert succeeded. Your 24/7 monitoring bot is connected.",
        token=token,
        chat_id=chat_id,
    )
    db.add(
        NotificationLog(
            owner_id=user.id,
            outbox_id=None,
            job_posting_id=None,
            channel="telegram",
            status="sent" if ok else "failed",
            http_status=http_status,
            external_message_id=msg_id,
            error_message=error,
            sent_at=utcnow(),
        )
    )
    await db.commit()
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=error or "Failed to send Telegram test message",
        )
    return {"ok": True, "message_id": msg_id}
