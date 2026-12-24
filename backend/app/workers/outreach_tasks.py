"""Celery tasks for bounded Gmail IMAP sync, weekly referral discovery, delivery, and follow-ups."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.mail.intelligence_service import process_synced_message
from app.mail.models import EmailAccount
from app.mail.sync_service import sync_email_account
from app.models.base import ensure_utc, utcnow
from app.outreach.campaign_service import expire_campaign
from app.outreach.delivery_service import (
    deliver_outreach_message,
    resurrect_transient_blocked_messages,
)
from app.outreach.followup_engine import process_due_followups
from app.outreach.models import OutreachCampaign, OutreachMessage
from app.outreach.referral_engine import run_referral_discovery
from app.outreach.reply_classifier import handle_inbound_reply_or_bounce
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


async def _sync_single_account_async(
    account_id: int, max_messages_per_folder: int = 75
) -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        acct = await db.get(EmailAccount, account_id)
        if acct is None or acct.status != "active":
            return {
                "account_id": account_id,
                "skipped": True,
                "reason": "inactive_or_missing",
            }
        try:
            async def _on_msg(session, msg, parsed, a):
                await process_synced_message(session, msg, parsed, a)

            async def _on_reply(session, msg, parsed, a):
                await handle_inbound_reply_or_bounce(session, msg, parsed, a)

            res = await sync_email_account(
                db,
                acct,
                max_messages_per_folder=max_messages_per_folder,
                on_message_synced=_on_msg,
                on_inbound_reply=_on_reply,
            )
            await db.commit()
            return {"account_id": acct.id, **res}
        except Exception as exc:
            logger.warning("Failed email sync for account_id=%s: %s", account_id, exc)
            await db.rollback()
            try:
                refreshed = await db.get(EmailAccount, account_id)
                if refreshed is not None:
                    refreshed.last_error = str(exc)[:1000]
                    await db.commit()
            except Exception:
                await db.rollback()
            return {"account_id": account_id, "error": str(exc)}


async def _sync_due_accounts_async() -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        acct_ids = [
            int(aid)
            for aid in (
                await db.execute(
                    select(EmailAccount.id)
                    .where(EmailAccount.status == "active")
                    .order_by(EmailAccount.id.asc())
                )
            )
            .scalars()
            .all()
        ]
    for aid in acct_ids:
        sync_email_account_task.delay(aid)
    return {"accounts_enqueued": len(acct_ids), "account_ids": acct_ids}


async def _run_due_campaigns_async() -> dict[str, Any]:
    now = utcnow()
    expired_count = 0
    discovered_count = 0
    queued_deliveries = 0

    async with AsyncSessionLocal() as db:
        active_camps = (
            await db.execute(
                select(OutreachCampaign).where(OutreachCampaign.status == "active")
            )
        ).scalars().all()
        for camp in active_camps:
            exp = ensure_utc(camp.expires_at)
            if exp is not None and now >= exp:
                await expire_campaign(db, camp, now=now)
                expired_count += 1
                continue

            if camp.campaign_type == "job_referral":
                nd = ensure_utc(camp.next_discovery_at)
                if nd is None or now >= nd:
                    res = await run_referral_discovery(db, camp.id, now=now)
                    if res.get("status") == "completed":
                        discovered_count += 1
                        for mid in res.get("auto_approved_message_ids") or []:
                            deliver_outreach_message_task.delay(mid)
                            queued_deliveries += 1
        await db.commit()
    return {
        "expired": expired_count,
        "discovered": discovered_count,
        "queued_deliveries": queued_deliveries,
    }


async def _execute_discovery_async(campaign_id: int, force: bool = False) -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        res = await run_referral_discovery(db, campaign_id, force=force)
        await db.commit()
        for mid in res.get("auto_approved_message_ids") or []:
            deliver_outreach_message_task.delay(mid)
        return res


async def _deliver_message_async(message_id: int) -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        res = await deliver_outreach_message(db, message_id)
        await db.commit()
        return res


async def _sweep_deliveries_async() -> int:
    now = utcnow()
    async with AsyncSessionLocal() as db:
        await resurrect_transient_blocked_messages(db)
        await db.commit()
        rows = (
            await db.execute(
                select(OutreachMessage)
                .where(OutreachMessage.status.in_(("approved", "queued", "retry_pending")))
                .limit(50)
            )
        ).scalars().all()
        enqueued = 0
        for msg in rows:
            if msg.status == "retry_pending" and msg.next_retry_at is not None:
                if ensure_utc(msg.next_retry_at) > now:
                    continue
            deliver_outreach_message_task.delay(msg.id)
            enqueued += 1
    return enqueued


async def _process_followups_async() -> dict[str, Any]:
    async with AsyncSessionLocal() as db:
        res = await process_due_followups(db)
        await db.commit()
        for mid in res.get("prepared_message_ids") or []:
            deliver_outreach_message_task.delay(mid)
        return res


@celery_app.task(name="app.workers.outreach_tasks.sync_due_email_accounts")
def sync_due_email_accounts() -> dict[str, Any]:
    return asyncio.run(_sync_due_accounts_async())


@celery_app.task(
    name="app.workers.outreach_tasks.sync_email_account_task",
    soft_time_limit=540,
    time_limit=600,
)
def sync_email_account_task(
    account_id: int, max_messages_per_folder: int = 75
) -> dict[str, Any]:
    return asyncio.run(
        _sync_single_account_async(
            account_id, max_messages_per_folder=max_messages_per_folder
        )
    )


@celery_app.task(name="app.workers.outreach_tasks.run_due_outreach_campaigns")
def run_due_outreach_campaigns() -> dict[str, Any]:
    return asyncio.run(_run_due_campaigns_async())


@celery_app.task(name="app.workers.outreach_tasks.execute_outreach_campaign_discovery")
def execute_outreach_campaign_discovery(campaign_id: int, force: bool = False) -> dict[str, Any]:
    return asyncio.run(_execute_discovery_async(campaign_id, force=force))


@celery_app.task(name="app.workers.outreach_tasks.deliver_outreach_message")
def deliver_outreach_message_task(message_id: int) -> dict[str, Any]:
    return asyncio.run(_deliver_message_async(message_id))


@celery_app.task(name="app.workers.outreach_tasks.sweep_approved_outreach_messages")
def sweep_approved_outreach_messages() -> int:
    return asyncio.run(_sweep_deliveries_async())


@celery_app.task(name="app.workers.outreach_tasks.process_due_followups_task")
def process_due_followups_task() -> dict[str, Any]:
    return asyncio.run(_process_followups_async())
