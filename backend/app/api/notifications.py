"""Notification history, outbox retry, and Telegram test alert endpoints (strictly per-user)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.database import get_db
from app.models.auth import User
from app.models.base import utcnow
from app.models.job import JobPosting
from app.models.notification import NotificationLog, NotificationOutbox, TelegramCommandLog
from app.schemas import (
    NotificationLogResponse,
    NotificationOutboxResponse,
    TelegramCommandInfo,
    TelegramCommandLogResponse,
)
from app.services.notification_service import deliver_outbox_item, send_telegram_message
from app.services.settings_service import (
    get_all_settings,
    get_telegram_config_status,
    get_telegram_credentials,
)
from app.services.telegram_bot_service import TELEGRAM_BOT_COMMANDS

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


def _owner_filter(column, user: User):
    if user.role == "admin":
        return or_(column == user.id, column.is_(None))
    return column == user.id


@router.get("/logs", response_model=list[NotificationLogResponse])
async def api_list_notification_logs(
    limit: int = Query(default=100, ge=1, le=200),
    status_filter: str | None = Query(default=None, alias="status"),
    sort_by: str = Query(default="sent_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationLogResponse]:
    stmt = (
        select(NotificationLog)
        .options(selectinload(NotificationLog.outbox))
        .where(_owner_filter(NotificationLog.owner_id, user))
    )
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
    rows = list(res.scalars().all())

    # Batch-fetch job titles/companies for logs linked to a JobPosting
    job_ids = {r.job_posting_id for r in rows if r.job_posting_id is not None}
    jobs_by_id: dict[int, tuple[str | None, str | None]] = {}
    if job_ids:
        jres = await db.execute(
            select(JobPosting)
            .options(selectinload(JobPosting.company))
            .where(JobPosting.id.in_(job_ids))
        )
        for jp in jres.scalars().all():
            jobs_by_id[jp.id] = (jp.title, jp.company.name if jp.company else None)

    out: list[NotificationLogResponse] = []
    for row in rows:
        j_title: str | None = None
        c_name: str | None = None
        if row.job_posting_id is not None and row.job_posting_id in jobs_by_id:
            j_title, c_name = jobs_by_id[row.job_posting_id]
        elif row.outbox is not None and isinstance(row.outbox.payload_json, dict):
            j_title = row.outbox.payload_json.get("title")
            c_name = row.outbox.payload_json.get("company_name")
        out.append(
            NotificationLogResponse(
                id=row.id,
                outbox_id=row.outbox_id,
                job_posting_id=row.job_posting_id,
                job_title=j_title,
                company_name=c_name,
                channel=row.channel,
                status=row.status,
                http_status=row.http_status,
                external_message_id=row.external_message_id,
                error_message=row.error_message,
                sent_at=row.sent_at,
            )
        )
    return out


@router.get("/outbox", response_model=list[NotificationOutboxResponse])
async def api_list_outbox(
    limit: int = Query(default=100, ge=1, le=200),
    status_filter: str | None = Query(default=None, alias="status"),
    sort_by: str = Query(default="created_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationOutboxResponse]:
    stmt = select(NotificationOutbox).where(_owner_filter(NotificationOutbox.owner_id, user))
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


@router.get("/commands")
async def api_list_telegram_commands(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    """Return the list of available interactive Telegram bot commands."""
    app_cfg = await get_all_settings(db, user_id=user.id)
    return {
        "enabled": bool(app_cfg.get("telegram_bot_commands_enabled", True)),
        "commands": [TelegramCommandInfo(**c).model_dump() for c in TELEGRAM_BOT_COMMANDS],
    }


@router.get("/command-history", response_model=list[TelegramCommandLogResponse])
async def api_list_telegram_command_history(
    limit: int = Query(default=100, ge=1, le=200),
    status_filter: str | None = Query(default=None, alias="status"),
    command_filter: str | None = Query(default=None, alias="command"),
    sort_by: str = Query(default="created_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TelegramCommandLogResponse]:
    """Return interactive Telegram command history for the current user."""
    stmt = select(TelegramCommandLog).where(_owner_filter(TelegramCommandLog.owner_id, user))
    if status_filter:
        stmt = stmt.where(TelegramCommandLog.status == status_filter)
    if command_filter:
        stmt = stmt.where(TelegramCommandLog.command == command_filter)
    order_fn = asc if sort_dir == "asc" else desc
    sort_map = {
        "created_at": TelegramCommandLog.created_at,
        "command": func.lower(TelegramCommandLog.command),
        "status": func.lower(TelegramCommandLog.status),
        "replies_sent": TelegramCommandLog.replies_sent,
    }
    sort_col = sort_map.get(
        (sort_by or "created_at").strip().lower(), TelegramCommandLog.created_at
    )
    stmt = stmt.order_by(order_fn(sort_col).nullslast(), desc(TelegramCommandLog.id)).limit(limit)
    res = await db.execute(stmt)
    return [TelegramCommandLogResponse.model_validate(row) for row in res.scalars().all()]


@router.post("/outbox/{outbox_id}/retry")
async def api_retry_outbox(
    outbox_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    outbox = await db.get(NotificationOutbox, outbox_id)
    if outbox is None or (
        outbox.owner_id != user.id and not (user.role == "admin" and outbox.owner_id is None)
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outbox item not found")
    if outbox.status == "sent":
        return {"status": "already_sent", "outbox_id": outbox.id}
    outbox.status = "pending"
    outbox.next_retry_at = utcnow()
    await db.flush()

    result = await deliver_outbox_item(db, outbox.id)
    await db.commit()
    return {"outbox_id": outbox.id, **result}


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
