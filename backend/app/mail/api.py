"""FastAPI endpoints for connected Gmail/IMAP+SMTP accounts, synced threads, and email intelligence."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.config import settings as env_settings
from app.database import get_db
from app.mail.adapters import (
    GmailImapSmtpAdapter,
    MailAuthenticationError,
    MailProviderAdapter,
)
from app.mail.intelligence_service import (
    process_synced_message,
    register_company_domain,
    seed_company_domains_from_catalog,
)
from app.mail.models import (
    CompanyDomain,
    EmailAccount,
    EmailAttachment,
    EmailJobAssociation,
    EmailMessage,
    EmailParticipant,
    EmailThread,
)
from app.mail.schemas import (
    AssociationBulkReviewRequest,
    AssociationReviewRequest,
    CompanyDomainCreate,
    CompanyDomainResponse,
    EmailAccountConnectResponse,
    EmailAccountCreate,
    EmailAccountPatch,
    EmailAccountResponse,
    EmailAttachmentResponse,
    EmailFolderSummaryResponse,
    EmailJobAssociationResponse,
    EmailMessageResponse,
    EmailParticipantResponse,
    EmailThreadDetailResponse,
    EmailThreadSummaryResponse,
)
from app.mail.sync_service import (
    _encrypt_secret,
    build_connection_config,
    connect_email_account,
    sync_email_account,
)
from app.models.auth import User
from app.models.company import Company
from app.models.matching import JobMatch
from app.outreach.reply_classifier import handle_inbound_reply_or_bounce

router = APIRouter(prefix="/api/v1/email", tags=["email"])
logger = logging.getLogger(__name__)


def get_mail_adapter() -> MailProviderAdapter:
    return GmailImapSmtpAdapter()


def _try_enqueue_account_sync(account_id: int) -> bool:
    if env_settings.APP_ENV == "test":
        return False
    try:
        from app.workers.outreach_tasks import sync_email_account_task

        sync_email_account_task.delay(account_id)
        return True
    except Exception as exc:
        logger.debug("Skipping background sync enqueue for account_id=%s: %s", account_id, exc)
        return False


async def _user_account_emails(db: AsyncSession, owner_id: int) -> dict[int, str]:
    rows = (
        await db.execute(
            select(EmailAccount.id, EmailAccount.email_address).where(
                EmailAccount.owner_id == owner_id
            )
        )
    ).all()
    return {int(aid): str(addr) for aid, addr in rows}


def _apply_connection_check(acct: EmailAccount, check: Any) -> None:
    """SMTP success is enough to stay Active for outreach sending.

    IMAP failures are recorded as warnings so inbox sync can be fixed without
    blocking delivery when Gmail accepts the app password for SMTP only.
    """
    smtp_ok = bool(getattr(check, "smtp_ok", False))
    imap_ok = bool(getattr(check, "imap_ok", False))
    err = getattr(check, "error", None) or "Connection verification failed"
    if smtp_ok:
        acct.status = "active"
        acct.last_error = None if imap_ok else f"SMTP OK; IMAP unavailable: {err}"[:1000]
    else:
        acct.status = "auth_error"
        acct.last_error = err[:1000]


def _account_to_response(acct: EmailAccount) -> EmailAccountResponse:
    return EmailAccountResponse(
        id=acct.id,
        owner_id=acct.owner_id,
        provider=acct.provider,
        email_address=acct.email_address,
        display_name=acct.display_name,
        imap_host=acct.imap_host,
        imap_port=acct.imap_port,
        smtp_host=acct.smtp_host,
        smtp_port=acct.smtp_port,
        use_tls=acct.use_tls,
        sync_window_days=acct.sync_window_days,
        daily_send_limit=acct.daily_send_limit,
        status=acct.status,
        last_sync_at=acct.last_sync_at,
        last_error=acct.last_error,
        created_at=acct.created_at,
        updated_at=acct.updated_at,
    )


async def _load_job_match_scores(
    db: AsyncSession, job_ids: set[int]
) -> dict[int, float]:
    if not job_ids:
        return {}
    rows = (
        await db.execute(
            select(JobMatch.job_posting_id, func.max(JobMatch.total_score))
            .where(JobMatch.job_posting_id.in_(job_ids))
            .group_by(JobMatch.job_posting_id)
        )
    ).all()
    return {int(jid): float(score) for jid, score in rows if score is not None}


def _msg_to_response(
    msg: EmailMessage,
    company_names: dict[int, str],
    account_emails: dict[int, str] | None = None,
    job_match_scores: dict[int, float] | None = None,
) -> EmailMessageResponse:
    return EmailMessageResponse(
        id=msg.id,
        email_account_id=msg.email_account_id,
        account_email=(account_emails or {}).get(msg.email_account_id),
        thread_id=msg.thread_id,
        direction=msg.direction,
        folder_name=msg.folder_name,
        rfc_message_id=msg.rfc_message_id,
        in_reply_to=msg.in_reply_to,
        from_email=msg.from_email,
        from_name=msg.from_name,
        subject=msg.subject,
        snippet=msg.snippet,
        body_text=msg.body_text,
        body_html_sanitized=msg.body_html_sanitized,
        sent_at=msg.sent_at,
        received_at=msg.received_at,
        is_bounce=msg.is_bounce,
        is_auto_reply=msg.is_auto_reply,
        classification_status=msg.classification_status,
        email_category=msg.email_category,
        participants=[
            EmailParticipantResponse(
                id=p.id,
                role=p.role,
                email_address=p.email_address,
                normalized_email=p.normalized_email,
                display_name=p.display_name,
                domain=p.domain,
            )
            for p in msg.participants
        ],
        attachments=[
            EmailAttachmentResponse(
                id=a.id,
                filename=a.filename,
                content_type=a.content_type,
                size_bytes=a.size_bytes,
                downloadable=bool(a.local_path or (a.imap_part_id and msg.imap_uid)),
            )
            for a in msg.attachments
        ],
        associations=[
            EmailJobAssociationResponse(
                id=assoc.id,
                email_message_id=assoc.email_message_id,
                email_account_id=msg.email_account_id,
                account_email=(account_emails or {}).get(msg.email_account_id),
                company_id=assoc.company_id,
                company_name=company_names.get(assoc.company_id) if assoc.company_id else None,
                job_posting_id=assoc.job_posting_id,
                job_title_snapshot=assoc.job_title_snapshot,
                match_score=(
                    (job_match_scores or {}).get(assoc.job_posting_id)
                    if assoc.job_posting_id
                    else None
                ),
                extracted_req_id=assoc.extracted_req_id,
                extracted_event_type=assoc.extracted_event_type,
                confidence=assoc.confidence,
                match_reason=assoc.match_reason,
                review_status=assoc.review_status,
            )
            for assoc in msg.associations
        ],
    )


async def _get_owned_account(
    db: AsyncSession, account_id: int, owner_id: int
) -> EmailAccount:
    acct = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.id == account_id,
                EmailAccount.owner_id == owner_id,
            )
        )
    ).scalar_one_or_none()
    if acct is None:
        raise HTTPException(status_code=404, detail="Email account not found")
    return acct


@router.get("/accounts", response_model=list[EmailAccountResponse])
async def list_email_accounts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EmailAccountResponse]:
    rows = (
        (
            await db.execute(
                select(EmailAccount)
                .where(EmailAccount.owner_id == user.id)
                .order_by(EmailAccount.id.asc())
            )
        )
        .scalars()
        .all()
    )
    return [_account_to_response(a) for a in rows]


@router.post("/accounts", response_model=EmailAccountConnectResponse, status_code=201)
async def create_or_connect_email_account(
    payload: EmailAccountCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> EmailAccountConnectResponse:
    try:
        account, folders = await connect_email_account(
            db,
            owner_id=user.id,
            email_address=str(payload.email_address),
            app_password=payload.app_password,
            display_name=payload.display_name,
            provider=payload.provider,
            imap_host=payload.imap_host,
            imap_port=payload.imap_port,
            smtp_host=payload.smtp_host,
            smtp_port=payload.smtp_port,
            use_tls=payload.use_tls,
            sync_window_days=payload.sync_window_days,
            daily_send_limit=payload.daily_send_limit,
            verify_connection=payload.verify_connection,
            adapter=adapter,
        )
    except (ValueError, MailAuthenticationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if env_settings.APP_ENV != "test":
        await db.commit()
    _try_enqueue_account_sync(account.id)
    return EmailAccountConnectResponse(
        account=_account_to_response(account),
        discovered_folders=folders,
    )


@router.post("/accounts/test-all")
async def test_all_email_accounts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> dict[str, Any]:
    accts = (
        (
            await db.execute(
                select(EmailAccount)
                .where(EmailAccount.owner_id == user.id)
                .order_by(EmailAccount.id.asc())
            )
        )
        .scalars()
        .all()
    )

    async def _check_one(acct: EmailAccount):
        cfg = build_connection_config(acct)
        try:
            return acct, await adapter.test_connection(cfg)
        except Exception as exc:
            return acct, exc

    checks = await asyncio.gather(*[_check_one(a) for a in accts])
    results: list[dict[str, Any]] = []
    ok_count = 0
    for acct, check in checks:
        if isinstance(check, Exception):
            acct.last_error = str(check)[:1000]
            results.append(
                {
                    "account_id": acct.id,
                    "email_address": acct.email_address,
                    "ok": False,
                    "imap_ok": False,
                    "smtp_ok": False,
                    "error": str(check),
                }
            )
        else:
            _apply_connection_check(acct, check)
            if check.smtp_ok:
                ok_count += 1
            results.append(
                {
                    "account_id": acct.id,
                    "email_address": acct.email_address,
                    "ok": check.ok,
                    "imap_ok": check.imap_ok,
                    "smtp_ok": check.smtp_ok,
                    "error": check.error,
                }
            )
    await db.flush()
    return {"total": len(accts), "ok_count": ok_count, "results": results}


@router.post("/accounts/sync-all")
async def sync_all_email_accounts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    accts = (
        (
            await db.execute(
                select(EmailAccount)
                .where(EmailAccount.owner_id == user.id, EmailAccount.status == "active")
                .order_by(EmailAccount.id.asc())
            )
        )
        .scalars()
        .all()
    )
    if env_settings.APP_ENV != "test":
        await db.commit()
    queued_ids: list[int] = []
    for acct in accts:
        if _try_enqueue_account_sync(acct.id):
            queued_ids.append(acct.id)
    return {
        "active_accounts": len(accts),
        "queued": len(queued_ids),
        "account_ids": [a.id for a in accts],
        "emails": [a.email_address for a in accts],
    }


@router.post("/accounts/{account_id}/test")
async def test_email_account(
    account_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> dict[str, Any]:
    acct = await _get_owned_account(db, account_id, user.id)
    cfg = build_connection_config(acct)
    check = await adapter.test_connection(cfg)
    _apply_connection_check(acct, check)
    await db.flush()
    return {
        "ok": check.ok,
        "imap_ok": check.imap_ok,
        "smtp_ok": check.smtp_ok,
        "folders": check.folders,
        "error": check.error,
        "status": acct.status,
    }


@router.patch("/accounts/{account_id}", response_model=EmailAccountResponse)
async def patch_email_account(
    account_id: int,
    payload: EmailAccountPatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> EmailAccountResponse:
    acct = await _get_owned_account(db, account_id, user.id)
    if payload.display_name is not None:
        from app.mail.parser import _strip_header_newlines

        acct.display_name = _strip_header_newlines(payload.display_name) or None
    if payload.sync_window_days is not None:
        acct.sync_window_days = payload.sync_window_days
    if payload.daily_send_limit is not None:
        acct.daily_send_limit = payload.daily_send_limit
    if payload.status is not None:
        if payload.status == "active" and acct.status == "auth_error":
            raise HTTPException(
                status_code=400,
                detail="Reconnect this Gmail with a valid app password before resuming. Resume cannot clear an auth error.",
            )
        acct.status = payload.status
    if payload.imap_host is not None:
        acct.imap_host = payload.imap_host.strip() or "imap.gmail.com"
    if payload.imap_port is not None:
        acct.imap_port = payload.imap_port
    if payload.smtp_host is not None:
        acct.smtp_host = payload.smtp_host.strip() or "smtp.gmail.com"
    if payload.smtp_port is not None:
        acct.smtp_port = payload.smtp_port
    if payload.use_tls is not None:
        acct.use_tls = payload.use_tls
    if payload.app_password is not None:
        clean_secret = payload.app_password.strip()
        if not clean_secret:
            raise HTTPException(status_code=400, detail="App password is required")
        acct.encrypted_credential = _encrypt_secret(clean_secret)
        cfg = build_connection_config(acct)
        check = await adapter.test_connection(cfg)
        _apply_connection_check(acct, check)
        if not check.smtp_ok:
            await db.commit()
            raise HTTPException(status_code=400, detail=acct.last_error)
    await db.flush()
    return _account_to_response(acct)


@router.delete("/accounts/{account_id}")
async def delete_email_account(
    account_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    acct = await _get_owned_account(db, account_id, user.id)
    await db.delete(acct)
    await db.flush()
    return {"deleted": True, "id": account_id}


@router.post("/accounts/{account_id}/sync")
async def sync_email_account_endpoint(
    account_id: int,
    max_messages_per_folder: int = Query(default=200, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> dict[str, Any]:
    acct = await _get_owned_account(db, account_id, user.id)

    async def _on_msg(session, msg, parsed, a):
        await process_synced_message(session, msg, parsed, a)

    async def _on_reply(session, msg, parsed, a):
        await handle_inbound_reply_or_bounce(session, msg, parsed, a)

    result = await sync_email_account(
        db,
        acct,
        adapter=adapter,
        max_messages_per_folder=max_messages_per_folder,
        on_message_synced=_on_msg,
        on_inbound_reply=_on_reply,
    )
    return {
        "account_id": acct.id,
        "status": acct.status,
        "last_error": acct.last_error,
        **result,
    }


@router.get("/folders", response_model=list[EmailFolderSummaryResponse])
async def list_email_folders(
    account_id: int | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EmailFolderSummaryResponse]:
    stmt = select(
        EmailMessage.folder_name,
        func.count(EmailMessage.id),
        func.count(func.distinct(EmailMessage.thread_id)),
    ).where(EmailMessage.owner_id == user.id)
    if account_id is not None:
        stmt = stmt.where(EmailMessage.email_account_id == account_id)
    stmt = stmt.group_by(EmailMessage.folder_name).order_by(
        desc(func.count(EmailMessage.id)), EmailMessage.folder_name.asc()
    )
    rows = (await db.execute(stmt)).all()
    return [
        EmailFolderSummaryResponse(
            folder_name=str(fname or "INBOX"),
            message_count=int(mcnt),
            thread_count=int(tcnt),
        )
        for fname, mcnt, tcnt in rows
    ]


@router.get("/threads", response_model=list[EmailThreadSummaryResponse])
async def list_threads(
    account_id: int | None = None,
    folder_name: str | None = None,
    category: str | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EmailThreadSummaryResponse]:
    # Avoid deep selectinload of every message+participants+associations (was multi-minute
    # on WAN and triggered "connection is closed" after idle-in-transaction kills).
    stmt = (
        select(EmailThread)
        .options(
            selectinload(EmailThread.messages).load_only(
                EmailMessage.id,
                EmailMessage.thread_id,
                EmailMessage.subject,
                EmailMessage.snippet,
                EmailMessage.direction,
                EmailMessage.from_email,
                EmailMessage.from_name,
                EmailMessage.email_category,
                EmailMessage.folder_name,
                EmailMessage.sent_at,
                EmailMessage.received_at,
            )
        )
        .where(EmailThread.owner_id == user.id)
    )
    if account_id is not None:
        stmt = stmt.where(EmailThread.email_account_id == account_id)
    if folder_name and folder_name.strip():
        folder_subq = select(EmailMessage.thread_id).where(
            EmailMessage.owner_id == user.id,
            EmailMessage.folder_name == folder_name.strip(),
        )
        stmt = stmt.where(EmailThread.id.in_(folder_subq))
    if category and category.strip():
        cat_subq = select(EmailMessage.thread_id).where(
            EmailMessage.owner_id == user.id,
            EmailMessage.email_category == category.strip(),
        )
        stmt = stmt.where(EmailThread.id.in_(cat_subq))
    if q and q.strip():
        needle = f"%{q.strip()}%"
        msg_subq = select(EmailMessage.thread_id).where(
            EmailMessage.owner_id == user.id,
            or_(
                EmailMessage.subject.ilike(needle),
                EmailMessage.from_email.ilike(needle),
                EmailMessage.snippet.ilike(needle),
            ),
        )
        stmt = stmt.where(
            or_(
                EmailThread.subject_normalized.ilike(needle),
                EmailThread.id.in_(msg_subq),
            )
        )
    stmt = stmt.order_by(desc(EmailThread.last_message_at)).offset(offset).limit(limit)
    threads = (await db.execute(stmt)).scalars().unique().all()

    # Batch-load participants / associations only for messages on this page of threads.
    message_ids = [m.id for t in threads for m in t.messages]
    participants_by_msg: dict[int, list[str]] = {}
    company_ids: set[int] = set()
    jobs_by_msg: dict[int, set[int]] = {}
    companies_by_msg: dict[int, set[int]] = {}
    if message_ids:
        for mid, email in (
            await db.execute(
                select(
                    EmailParticipant.email_message_id,
                    EmailParticipant.normalized_email,
                ).where(
                    EmailParticipant.email_message_id.in_(message_ids),
                    EmailParticipant.normalized_email.is_not(None),
                )
            )
        ).all():
            participants_by_msg.setdefault(int(mid), []).append(str(email))

        for mid, cid, jid in (
            await db.execute(
                select(
                    EmailJobAssociation.email_message_id,
                    EmailJobAssociation.company_id,
                    EmailJobAssociation.job_posting_id,
                ).where(EmailJobAssociation.email_message_id.in_(message_ids))
            )
        ).all():
            mid_i = int(mid)
            if cid is not None:
                company_ids.add(int(cid))
                companies_by_msg.setdefault(mid_i, set()).add(int(cid))
            if jid is not None:
                jobs_by_msg.setdefault(mid_i, set()).add(int(jid))

    company_names: dict[int, str] = {}
    if company_ids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(company_ids)))
        ).all():
            company_names[cid] = cname

    acct_emails = await _user_account_emails(db, user.id)
    items: list[EmailThreadSummaryResponse] = []
    for t in threads:
        msgs = sorted(t.messages, key=lambda m: m.id)
        if category and not any(m.email_category == category for m in msgs):
            continue
        latest = msgs[-1] if msgs else None
        participants = sorted(
            {
                email
                for m in msgs
                for email in participants_by_msg.get(m.id, [])
                if email
            }
        )
        linked_companies = sorted(
            {
                company_names[cid]
                for m in msgs
                for cid in companies_by_msg.get(m.id, set())
                if cid in company_names
            }
        )
        linked_jobs = sorted(
            {jid for m in msgs for jid in jobs_by_msg.get(m.id, set())}
        )
        items.append(
            EmailThreadSummaryResponse(
                id=t.id,
                email_account_id=t.email_account_id,
                account_email=acct_emails.get(t.email_account_id),
                subject=(latest.subject if latest else t.subject_normalized) or "(no subject)",
                snippet=latest.snippet if latest else "",
                last_message_at=t.last_message_at,
                message_count=len(msgs) or t.message_count,
                latest_direction=latest.direction if latest else None,
                latest_from_email=latest.from_email if latest else None,
                latest_sender_name=latest.from_name if latest else None,
                email_category=latest.email_category if latest else None,
                folders=sorted({m.folder_name for m in msgs if m.folder_name}),
                participants=participants[:12],
                linked_companies=linked_companies,
                linked_job_ids=linked_jobs,
            )
        )
    return items


@router.get("/threads/{thread_id}", response_model=EmailThreadDetailResponse)
async def get_thread_detail(
    thread_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmailThreadDetailResponse:
    thread = (
        await db.execute(
            select(EmailThread)
            .options(
                selectinload(EmailThread.messages).selectinload(EmailMessage.participants),
                selectinload(EmailThread.messages).selectinload(EmailMessage.attachments),
                selectinload(EmailThread.messages).selectinload(EmailMessage.associations),
            )
            .where(EmailThread.id == thread_id, EmailThread.owner_id == user.id)
        )
    ).scalar_one_or_none()
    if thread is None:
        raise HTTPException(status_code=404, detail="Email thread not found")

    company_ids = {
        a.company_id
        for m in thread.messages
        for a in m.associations
        if a.company_id is not None
    }
    company_names: dict[int, str] = {}
    if company_ids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(company_ids)))
        ).all():
            company_names[cid] = cname

    acct_emails = await _user_account_emails(db, user.id)
    job_ids = {
        a.job_posting_id
        for m in thread.messages
        for a in m.associations
        if a.job_posting_id is not None
    }
    job_match_scores = await _load_job_match_scores(db, job_ids)
    msgs = sorted(thread.messages, key=lambda m: (m.sent_at or m.created_at, m.id))
    return EmailThreadDetailResponse(
        id=thread.id,
        email_account_id=thread.email_account_id,
        account_email=acct_emails.get(thread.email_account_id),
        subject_normalized=thread.subject_normalized,
        last_message_at=thread.last_message_at,
        message_count=len(msgs),
        messages=[_msg_to_response(m, company_names, acct_emails, job_match_scores) for m in msgs],
    )


@router.get("/messages", response_model=list[EmailMessageResponse])
async def list_messages(
    account_id: int | None = None,
    folder_name: str | None = None,
    direction: str | None = None,
    category: str | None = None,
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EmailMessageResponse]:
    stmt = (
        select(EmailMessage)
        .options(
            selectinload(EmailMessage.participants),
            selectinload(EmailMessage.attachments),
            selectinload(EmailMessage.associations),
        )
        .where(EmailMessage.owner_id == user.id)
    )
    if account_id is not None:
        stmt = stmt.where(EmailMessage.email_account_id == account_id)
    if folder_name and folder_name.strip():
        stmt = stmt.where(EmailMessage.folder_name == folder_name.strip())
    if direction:
        stmt = stmt.where(EmailMessage.direction == direction)
    if category:
        stmt = stmt.where(EmailMessage.email_category == category)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                EmailMessage.subject.ilike(needle),
                EmailMessage.from_email.ilike(needle),
                EmailMessage.snippet.ilike(needle),
            )
        )
    stmt = stmt.order_by(desc(EmailMessage.sent_at), desc(EmailMessage.id)).offset(offset).limit(limit)
    rows = (await db.execute(stmt)).scalars().unique().all()

    company_ids = {
        a.company_id for m in rows for a in m.associations if a.company_id is not None
    }
    company_names: dict[int, str] = {}
    if company_ids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(company_ids)))
        ).all():
            company_names[cid] = cname

    acct_emails = await _user_account_emails(db, user.id)
    job_ids = {
        a.job_posting_id
        for m in rows
        for a in m.associations
        if a.job_posting_id is not None
    }
    job_match_scores = await _load_job_match_scores(db, job_ids)
    return [_msg_to_response(m, company_names, acct_emails, job_match_scores) for m in rows]


@router.get("/attachments/{attachment_id}/download")
async def download_email_attachment(
    attachment_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> Response:
    att = (
        await db.execute(
            select(EmailAttachment)
            .join(EmailMessage, EmailAttachment.email_message_id == EmailMessage.id)
            .options(selectinload(EmailAttachment.message))
            .where(EmailAttachment.id == attachment_id, EmailMessage.owner_id == user.id)
        )
    ).scalar_one_or_none()
    if att is None or att.message is None:
        raise HTTPException(status_code=404, detail="Attachment not found")

    if att.local_path:
        base_dir = Path(env_settings.FORGE_DATA_DIR).resolve()
        candidate = Path(att.local_path).resolve()
        if str(candidate).startswith(str(base_dir)) and candidate.is_file():
            return Response(
                content=candidate.read_bytes(),
                media_type=att.content_type or "application/octet-stream",
                headers={"Content-Disposition": f'attachment; filename="{att.filename}"'},
            )

    msg = att.message
    if att.imap_part_id and msg.imap_uid:
        acct = await _get_owned_account(db, msg.email_account_id, user.id)
        fetched = await adapter.fetch_attachment(
            build_connection_config(acct),
            folder_name=msg.folder_name,
            imap_uid=msg.imap_uid,
            part_id=att.imap_part_id,
        )
        if fetched is not None:
            fname, ctype, raw_bytes = fetched
            return Response(
                content=raw_bytes,
                media_type=ctype or att.content_type,
                headers={"Content-Disposition": f'attachment; filename="{fname or att.filename}"'},
            )

    raise HTTPException(status_code=404, detail="Attachment bytes unavailable")


@router.get("/domains", response_model=list[CompanyDomainResponse])
async def list_company_domains(
    company_id: int | None = None,
    verification_status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyDomainResponse]:
    stmt = select(CompanyDomain).where(CompanyDomain.is_active.is_(True))
    if company_id is not None:
        stmt = stmt.where(CompanyDomain.company_id == company_id)
    if verification_status:
        stmt = stmt.where(CompanyDomain.verification_status == verification_status)
    stmt = stmt.order_by(CompanyDomain.company_id.asc(), CompanyDomain.domain.asc())
    rows = (await db.execute(stmt)).scalars().all()

    cids = {r.company_id for r in rows}
    cnames: dict[int, str] = {}
    if cids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(cids)))
        ).all():
            cnames[cid] = cname

    return [
        CompanyDomainResponse(
            id=r.id,
            company_id=r.company_id,
            company_name=cnames.get(r.company_id),
            domain=r.domain,
            domain_type=r.domain_type,
            verification_status=r.verification_status,
            source=r.source,
            confidence_score=r.confidence_score,
            first_seen_at=r.first_seen_at,
            last_seen_at=r.last_seen_at,
            is_active=r.is_active,
        )
        for r in rows
    ]


@router.post("/domains", response_model=CompanyDomainResponse, status_code=201)
async def create_company_domain(
    payload: CompanyDomainCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CompanyDomainResponse:
    comp = await db.get(Company, payload.company_id)
    if comp is None:
        raise HTTPException(status_code=404, detail="Company not found")
    try:
        dom = await register_company_domain(
            db,
            company_id=payload.company_id,
            domain=payload.domain,
            domain_type=payload.domain_type,
            verification_status=payload.verification_status,
            source="manual",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CompanyDomainResponse(
        id=dom.id,
        company_id=dom.company_id,
        company_name=comp.name,
        domain=dom.domain,
        domain_type=dom.domain_type,
        verification_status=dom.verification_status,
        source=dom.source,
        confidence_score=dom.confidence_score,
        first_seen_at=dom.first_seen_at,
        last_seen_at=dom.last_seen_at,
        is_active=dom.is_active,
    )


@router.delete("/domains/{domain_id}")
async def delete_company_domain(
    domain_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    dom = await db.get(CompanyDomain, domain_id)
    if dom is None:
        raise HTTPException(status_code=404, detail="Company domain not found")
    dom.is_active = False
    await db.flush()
    return {"deleted": True, "id": domain_id}


@router.post("/domains/seed")
async def seed_domains_endpoint(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    added = await seed_company_domains_from_catalog(db)
    return {"added": added}


@router.get("/associations", response_model=list[EmailJobAssociationResponse])
async def list_email_job_associations(
    review_status: str | None = None,
    account_id: int | None = None,
    company_id: int | None = None,
    job_posting_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EmailJobAssociationResponse]:
    stmt = (
        select(EmailJobAssociation)
        .options(selectinload(EmailJobAssociation.message))
        .where(EmailJobAssociation.owner_id == user.id)
    )
    if account_id is not None:
        stmt = stmt.join(
            EmailMessage, EmailJobAssociation.email_message_id == EmailMessage.id
        ).where(EmailMessage.email_account_id == account_id)
    if review_status:
        stmt = stmt.where(EmailJobAssociation.review_status == review_status)
    if company_id is not None:
        stmt = stmt.where(EmailJobAssociation.company_id == company_id)
    if job_posting_id is not None:
        stmt = stmt.where(EmailJobAssociation.job_posting_id == job_posting_id)
    stmt = stmt.order_by(desc(EmailJobAssociation.id)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    cids = {r.company_id for r in rows if r.company_id is not None}
    cnames: dict[int, str] = {}
    if cids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(cids)))
        ).all():
            cnames[cid] = cname
    acct_emails = await _user_account_emails(db, user.id)
    job_ids = {r.job_posting_id for r in rows if r.job_posting_id is not None}
    job_match_scores = await _load_job_match_scores(db, job_ids)

    return [
        EmailJobAssociationResponse(
            id=r.id,
            email_message_id=r.email_message_id,
            email_account_id=r.message.email_account_id if r.message else None,
            account_email=(
                acct_emails.get(r.message.email_account_id) if r.message else None
            ),
            company_id=r.company_id,
            company_name=cnames.get(r.company_id) if r.company_id else None,
            job_posting_id=r.job_posting_id,
            job_title_snapshot=r.job_title_snapshot,
            match_score=(
                job_match_scores.get(r.job_posting_id) if r.job_posting_id else None
            ),
            extracted_req_id=r.extracted_req_id,
            extracted_event_type=r.extracted_event_type,
            confidence=r.confidence,
            match_reason=r.match_reason,
            review_status=r.review_status,
            email_subject=r.message.subject if r.message else None,
            from_email=r.message.from_email if r.message else None,
            sent_at=r.message.sent_at if r.message else None,
        )
        for r in rows
    ]


@router.post("/associations/bulk-review")
async def bulk_review_email_job_associations(
    payload: AssociationBulkReviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = update(EmailJobAssociation).where(EmailJobAssociation.owner_id == user.id)
    if payload.dismiss_generic:
        target_status = "rejected"
        stmt = stmt.where(
            EmailJobAssociation.review_status == "pending_review",
            EmailJobAssociation.job_posting_id.is_(None),
            or_(
                EmailJobAssociation.extracted_event_type.is_(None),
                EmailJobAssociation.extracted_event_type.in_(
                    ("generic", "bounce", "auto_reply")
                ),
            ),
        )
    else:
        ids = list(dict.fromkeys(payload.association_ids or []))
        if not ids:
            raise HTTPException(
                status_code=400,
                detail="Provide association_ids or set dismiss_generic=true",
            )
        target_status = "verified" if payload.action == "verify" else "rejected"
        stmt = stmt.where(EmailJobAssociation.id.in_(ids))
    res = await db.execute(stmt.values(review_status=target_status))
    await db.flush()
    return {"updated": int(res.rowcount or 0), "review_status": target_status}


@router.post("/associations/{assoc_id}/review", response_model=EmailJobAssociationResponse)
async def review_email_job_association(
    assoc_id: int,
    payload: AssociationReviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmailJobAssociationResponse:
    assoc = (
        await db.execute(
            select(EmailJobAssociation)
            .options(selectinload(EmailJobAssociation.message))
            .where(EmailJobAssociation.id == assoc_id, EmailJobAssociation.owner_id == user.id)
        )
    ).scalar_one_or_none()
    if assoc is None:
        raise HTTPException(status_code=404, detail="Email job association not found")

    if payload.action == "verify":
        assoc.review_status = "verified"
        if payload.job_posting_id is not None:
            assoc.job_posting_id = payload.job_posting_id
    else:
        assoc.review_status = "rejected"
    await db.flush()

    cname = None
    if assoc.company_id:
        comp = await db.get(Company, assoc.company_id)
        cname = comp.name if comp else None
    acct_emails = await _user_account_emails(db, user.id)
    job_match_scores = (
        await _load_job_match_scores(db, {assoc.job_posting_id})
        if assoc.job_posting_id is not None
        else {}
    )

    return EmailJobAssociationResponse(
        id=assoc.id,
        email_message_id=assoc.email_message_id,
        email_account_id=assoc.message.email_account_id if assoc.message else None,
        account_email=(
            acct_emails.get(assoc.message.email_account_id) if assoc.message else None
        ),
        company_id=assoc.company_id,
        company_name=cname,
        job_posting_id=assoc.job_posting_id,
        job_title_snapshot=assoc.job_title_snapshot,
        match_score=(
            job_match_scores.get(assoc.job_posting_id) if assoc.job_posting_id else None
        ),
        extracted_req_id=assoc.extracted_req_id,
        extracted_event_type=assoc.extracted_event_type,
        confidence=assoc.confidence,
        match_reason=assoc.match_reason,
        review_status=assoc.review_status,
        email_subject=assoc.message.subject if assoc.message else None,
        from_email=assoc.message.from_email if assoc.message else None,
        sent_at=assoc.message.sent_at if assoc.message else None,
    )
