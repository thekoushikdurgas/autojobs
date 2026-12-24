"""Email account management and bounded UID/UIDVALIDITY IMAP synchronization."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.logging_config import redact_secrets
from app.mail.adapters import (
    GmailImapSmtpAdapter,
    MailAuthenticationError,
    MailConnectionConfig,
    MailProviderAdapter,
)
from app.mail.models import (
    EmailAccount,
    EmailAttachment,
    EmailMessage,
    EmailParticipant,
    EmailSyncState,
    EmailThread,
)
from app.mail.parser import (
    ParsedEmail,
    _strip_header_newlines,
    normalize_email,
    parse_rfc_email_message,
)
from app.models.base import ensure_utc, utcnow
from app.services.settings_service import _decrypt_secret, _encrypt_secret

logger = logging.getLogger(__name__)

DEFAULT_SYNC_FOLDERS = ("INBOX", "[Gmail]/Sent Mail", "[Gmail]/All Mail")


def _select_sync_folders(discovered_folders: list[str], sent_folder: str) -> list[str]:
    """Order all selectable folders for sync: INBOX, Sent, custom labels, Spam, All Mail."""
    skip_tokens = ("trash", "/bin", "deleted items", "deleted messages", "drafts", "outbox")
    inbox: list[str] = []
    sent: list[str] = []
    custom: list[str] = []
    spam: list[str] = []
    all_mail: list[str] = []
    seen: set[str] = set()

    for raw in ["INBOX", sent_folder, *discovered_folders]:
        name = (raw or "").strip()
        if not name or name in seen:
            continue
        low = name.lower()
        if low in ("[gmail]", "[google mail]") or any(tok in low for tok in skip_tokens):
            continue
        seen.add(name)
        if low == "inbox":
            inbox.append(name)
        elif name == sent_folder or "sent" in low:
            sent.append(name)
        elif "all mail" in low or low == "archive":
            all_mail.append(name)
        elif "spam" in low or "junk" in low:
            spam.append(name)
        else:
            custom.append(name)

    return inbox + sent + custom + spam + all_mail

InboundHook = Callable[[AsyncSession, EmailMessage, ParsedEmail, EmailAccount], Awaitable[None]]


def build_connection_config(account: EmailAccount) -> MailConnectionConfig:
    secret = _decrypt_secret(account.encrypted_credential)
    return MailConnectionConfig(
        provider=account.provider,
        email_address=account.email_address,
        secret=secret,
        imap_host=account.imap_host,
        imap_port=account.imap_port,
        smtp_host=account.smtp_host,
        smtp_port=account.smtp_port,
        use_tls=account.use_tls,
    )


async def connect_email_account(
    db: AsyncSession,
    *,
    owner_id: int,
    email_address: str,
    app_password: str,
    display_name: str | None = None,
    provider: str = "gmail_app_password",
    imap_host: str = "imap.gmail.com",
    imap_port: int = 993,
    smtp_host: str = "smtp.gmail.com",
    smtp_port: int = 465,
    use_tls: bool = True,
    sync_window_days: int = 90,
    daily_send_limit: int = 50,
    verify_connection: bool = True,
    adapter: MailProviderAdapter | None = None,
) -> tuple[EmailAccount, list[str]]:
    """Validate, encrypt, and persist a per-user connected email account."""
    norm_email = normalize_email(email_address)
    if not norm_email:
        raise ValueError("Valid email address is required")
    clean_secret = (app_password or "").strip()
    if not clean_secret:
        raise ValueError("App password / credential is required")
    if sync_window_days < 0 or sync_window_days > 3650:
        raise ValueError("sync_window_days must be between 0 (all) and 3650")
    if daily_send_limit < 1 or daily_send_limit > 500:
        raise ValueError("daily_send_limit must be between 1 and 500")

    discovered_folders: list[str] = list(DEFAULT_SYNC_FOLDERS)
    if verify_connection:
        active_adapter = adapter or GmailImapSmtpAdapter()
        cfg = MailConnectionConfig(
            provider=provider,
            email_address=norm_email,
            secret=clean_secret,
            imap_host=imap_host.strip() or "imap.gmail.com",
            imap_port=int(imap_port),
            smtp_host=smtp_host.strip() or "smtp.gmail.com",
            smtp_port=int(smtp_port),
            use_tls=bool(use_tls),
        )
        check = await active_adapter.test_connection(cfg)
        if not check.ok:
            raise ValueError(check.error or "Failed to authenticate IMAP/SMTP connection")
        if check.folders:
            discovered_folders = check.folders

    existing = (
        await db.execute(
            select(EmailAccount).where(
                EmailAccount.owner_id == owner_id,
                EmailAccount.email_address == norm_email,
            )
        )
    ).scalar_one_or_none()

    enc_secret = _encrypt_secret(clean_secret)
    if existing is None:
        account = EmailAccount(
            owner_id=owner_id,
            provider=provider,
            email_address=norm_email,
            display_name=_strip_header_newlines(display_name) or None,
            imap_host=imap_host.strip() or "imap.gmail.com",
            imap_port=int(imap_port),
            smtp_host=smtp_host.strip() or "smtp.gmail.com",
            smtp_port=int(smtp_port),
            use_tls=bool(use_tls),
            encrypted_credential=enc_secret,
            sync_window_days=int(sync_window_days),
            daily_send_limit=int(daily_send_limit),
            status="active",
            last_error=None,
        )
        db.add(account)
        await db.flush()
    else:
        existing.provider = provider
        if display_name is not None:
            existing.display_name = _strip_header_newlines(display_name) or None
        existing.imap_host = imap_host.strip() or "imap.gmail.com"
        existing.imap_port = int(imap_port)
        existing.smtp_host = smtp_host.strip() or "smtp.gmail.com"
        existing.smtp_port = int(smtp_port)
        existing.use_tls = bool(use_tls)
        existing.encrypted_credential = enc_secret
        existing.sync_window_days = int(sync_window_days)
        existing.daily_send_limit = int(daily_send_limit)
        existing.status = "active"
        existing.last_error = None
        account = existing
        await db.flush()

    return account, discovered_folders


def _resolve_sent_folder(available_folders: list[str] | None) -> str:
    if not available_folders:
        return "[Gmail]/Sent Mail"
    for cand in ("[Gmail]/Sent Mail", "[Google Mail]/Sent Mail", "Sent", "Sent Items"):
        if cand in available_folders:
            return cand
    for f in available_folders:
        if "sent" in f.lower():
            return f
    return "[Gmail]/Sent Mail"


async def resolve_or_create_thread(
    db: AsyncSession,
    *,
    owner_id: int,
    email_account_id: int,
    parsed: ParsedEmail,
    explicit_thread_id: int | None = None,
    account_email: str | None = None,
) -> EmailThread:
    """Resolve existing thread via In-Reply-To / References / normalized subject, or create one."""
    if explicit_thread_id is not None:
        thread = await db.get(EmailThread, explicit_thread_id)
        if thread is not None and thread.owner_id == owner_id:
            return thread

    lookup_ids: list[str] = []
    if parsed.in_reply_to:
        lookup_ids.append(parsed.in_reply_to)
    for ref in reversed(parsed.references):
        if ref not in lookup_ids:
            lookup_ids.append(ref)

    if lookup_ids:
        msg_row = (
            await db.execute(
                select(EmailMessage)
                .where(
                    EmailMessage.owner_id == owner_id,
                    EmailMessage.email_account_id == email_account_id,
                    EmailMessage.rfc_message_id.in_(lookup_ids),
                )
                .order_by(desc(EmailMessage.id))
                .limit(1)
            )
        ).scalar_one_or_none()
        if msg_row is not None:
            thread = await db.get(EmailThread, msg_row.thread_id)
            if thread is not None:
                return thread

    if parsed.subject_normalized and len(parsed.subject_normalized) >= 4:
        cand_threads = (
            (
                await db.execute(
                    select(EmailThread)
                    .where(
                        EmailThread.owner_id == owner_id,
                        EmailThread.email_account_id == email_account_id,
                        EmailThread.subject_normalized == parsed.subject_normalized,
                    )
                    .order_by(desc(EmailThread.last_message_at))
                    .limit(5)
                )
            )
            .scalars()
            .all()
        )
        if cand_threads:
            self_email = normalize_email(account_email)
            incoming_addrs = {
                p.normalized_email
                for p in parsed.participants
                if p.normalized_email and p.normalized_email != self_email
            }
            if incoming_addrs:
                for cand in cand_threads:
                    part_res = await db.execute(
                        select(EmailParticipant.normalized_email)
                        .join(EmailMessage, EmailParticipant.email_message_id == EmailMessage.id)
                        .where(EmailMessage.thread_id == cand.id)
                    )
                    thread_addrs = {
                        addr for addr in part_res.scalars().all() if addr and addr != self_email
                    }
                    if incoming_addrs & thread_addrs:
                        return cand

    thread = EmailThread(
        owner_id=owner_id,
        email_account_id=email_account_id,
        subject_normalized=parsed.subject_normalized or parsed.subject[:512],
        root_message_id=parsed.rfc_message_id or (parsed.references[0] if parsed.references else None),
        last_message_at=parsed.sent_at or utcnow(),
        message_count=0,
    )
    db.add(thread)
    await db.flush()
    return thread


async def persist_parsed_email(
    db: AsyncSession,
    *,
    account: EmailAccount,
    parsed: ParsedEmail,
    folder_name: str,
    imap_uid: int | None,
    direction: str,
    explicit_thread_id: int | None = None,
    extra_bcc: list[str] | None = None,
) -> tuple[EmailMessage, bool]:
    """Deduplicate and store parsed email, participants, and attachment metadata.

    Returns `(message, created)`.
    """
    existing: EmailMessage | None = None
    if parsed.rfc_message_id:
        existing = (
            await db.execute(
                select(EmailMessage).where(
                    EmailMessage.owner_id == account.owner_id,
                    EmailMessage.email_account_id == account.id,
                    EmailMessage.rfc_message_id == parsed.rfc_message_id,
                )
            )
        ).scalar_one_or_none()
    else:
        existing = (
            await db.execute(
                select(EmailMessage).where(
                    EmailMessage.email_account_id == account.id,
                    EmailMessage.fallback_fingerprint == parsed.fallback_fingerprint,
                )
            )
        ).scalar_one_or_none()

    if existing is not None:
        if imap_uid is not None and existing.imap_uid is None:
            existing.imap_uid = imap_uid
            existing.folder_name = folder_name
        return existing, False

    thread = await resolve_or_create_thread(
        db,
        owner_id=account.owner_id,
        email_account_id=account.id,
        parsed=parsed,
        explicit_thread_id=explicit_thread_id,
        account_email=account.email_address,
    )

    now = utcnow()
    msg_dt = parsed.sent_at or now
    email_msg = EmailMessage(
        owner_id=account.owner_id,
        email_account_id=account.id,
        thread_id=thread.id,
        direction=direction,
        folder_name=folder_name,
        imap_uid=imap_uid,
        rfc_message_id=parsed.rfc_message_id,
        fallback_fingerprint=parsed.fallback_fingerprint,
        in_reply_to=parsed.in_reply_to,
        references_json=parsed.references,
        from_email=parsed.from_email,
        from_name=parsed.from_name,
        reply_to_email=parsed.reply_to_email,
        return_path_email=parsed.return_path_email,
        subject=parsed.subject,
        snippet=parsed.snippet,
        body_text=parsed.body_text,
        body_html_sanitized=parsed.body_html_sanitized,
        raw_headers_json=parsed.raw_headers,
        sent_at=msg_dt,
        received_at=now if direction == "inbound" else msg_dt,
        is_bounce=parsed.is_bounce,
        is_auto_reply=parsed.is_auto_reply,
        classification_status="unclassified",
    )
    db.add(email_msg)
    await db.flush()

    seen_participants = set()
    for p in parsed.participants:
        seen_participants.add((p.role, p.normalized_email))
        db.add(
            EmailParticipant(
                owner_id=account.owner_id,
                email_message_id=email_msg.id,
                role=p.role,
                email_address=p.email_address,
                normalized_email=p.normalized_email,
                display_name=p.display_name,
                domain=p.domain,
            )
        )

    for bcc_raw in extra_bcc or []:
        norm_bcc = normalize_email(bcc_raw)
        if norm_bcc and ("bcc", norm_bcc) not in seen_participants:
            seen_participants.add(("bcc", norm_bcc))
            db.add(
                EmailParticipant(
                    owner_id=account.owner_id,
                    email_message_id=email_msg.id,
                    role="bcc",
                    email_address=norm_bcc,
                    normalized_email=norm_bcc,
                    display_name=None,
                    domain=norm_bcc.rsplit("@", 1)[1],
                )
            )

    for att in parsed.attachments:
        db.add(
            EmailAttachment(
                email_message_id=email_msg.id,
                filename=att.filename,
                content_type=att.content_type,
                size_bytes=att.size_bytes,
                imap_part_id=att.imap_part_id,
            )
        )

    thread.message_count = int(thread.message_count or 0) + 1
    aware_last = ensure_utc(thread.last_message_at)
    aware_msg = ensure_utc(msg_dt)
    if aware_last is None or (aware_msg is not None and aware_msg > aware_last):
        thread.last_message_at = aware_msg or now
    await db.flush()
    return email_msg, True


async def sync_email_account(
    db: AsyncSession,
    account: EmailAccount,
    *,
    adapter: MailProviderAdapter | None = None,
    max_messages_per_folder: int = 200,
    on_message_synced: InboundHook | None = None,
    on_inbound_reply: InboundHook | None = None,
) -> dict[str, Any]:
    """Perform bounded incremental IMAP sync for INBOX and Sent Mail for one EmailAccount."""
    active_adapter = adapter or GmailImapSmtpAdapter()
    cfg = build_connection_config(account)
    if not cfg.effective_secret:
        account.status = "auth_error"
        account.last_error = "Stored credential could not be decrypted"
        await db.flush()
        return {"status": "auth_error", "synced": 0, "skipped": 0}

    now = utcnow()
    since_date = (
        now - timedelta(days=account.sync_window_days) if account.sync_window_days > 0 else None
    )

    try:
        folders = await active_adapter.discover_folders(cfg)
    except MailAuthenticationError as exc:
        # Keep Active when SMTP still works; IMAP-only failures must not block sending.
        account.last_error = (
            "SMTP may still work; IMAP sync failed: "
            + redact_secrets(str(exc), extra_secrets=(cfg.secret,))
        )[:1000]
        await db.flush()
        return {
            "status": "imap_auth_error",
            "synced": 0,
            "skipped": 0,
            "error": account.last_error,
        }
    except Exception:
        folders = list(DEFAULT_SYNC_FOLDERS)

    sent_folder = _resolve_sent_folder(folders)
    target_folders = _select_sync_folders(folders, sent_folder)

    total_synced = 0
    total_skipped = 0
    folder_reports: list[dict[str, Any]] = []

    for folder in target_folders:
        state = (
            await db.execute(
                select(EmailSyncState).where(
                    EmailSyncState.email_account_id == account.id,
                    EmailSyncState.folder_name == folder,
                )
            )
        ).scalar_one_or_none()
        if state is None:
            state = EmailSyncState(
                email_account_id=account.id,
                folder_name=folder,
                uidvalidity=None,
                last_uid=0,
            )
            db.add(state)
            await db.flush()

        try:
            res = await active_adapter.sync_folder(
                cfg,
                folder_name=folder,
                uidvalidity=state.uidvalidity,
                last_uid=state.last_uid,
                since_date=since_date if state.last_uid == 0 else None,
                max_messages=max_messages_per_folder,
            )
        except MailAuthenticationError as exc:
            account.last_error = (
                "SMTP may still work; IMAP sync failed: "
                + redact_secrets(str(exc), extra_secrets=(cfg.secret,))
            )[:1000]
            await db.flush()
            return {
                "status": "imap_auth_error",
                "synced": total_synced,
                "error": account.last_error,
            }
        except Exception as exc:
            safe_err = redact_secrets(str(exc), extra_secrets=(cfg.secret,))
            account.last_error = safe_err
            folder_reports.append({"folder": folder, "error": safe_err})
            continue

        folder_synced = 0
        folder_skipped = 0
        for raw_item in res.messages:
            try:
                parsed = parse_rfc_email_message(raw_item.raw_bytes)
            except Exception as exc:
                # One corrupt/spam message must not abort the whole account sync
                # or stamp a misleading last_error (e.g. CR/LF in From display-name).
                logger.warning(
                    "Skipping unreadable IMAP message account_id=%s folder=%s uid=%s: %s",
                    account.id,
                    folder,
                    raw_item.uid,
                    redact_secrets(str(exc), extra_secrets=(cfg.secret,)),
                )
                total_skipped += 1
                folder_skipped += 1
                continue
            is_sent_folder = folder == sent_folder or "sent" in folder.lower()
            direction = (
                "outbound"
                if is_sent_folder or parsed.from_email == account.email_address
                else "inbound"
            )
            try:
                async with db.begin_nested():
                    msg_row, created = await persist_parsed_email(
                        db,
                        account=account,
                        parsed=parsed,
                        folder_name=folder,
                        imap_uid=raw_item.uid,
                        direction=direction,
                    )
                    if created:
                        if on_message_synced is not None:
                            await on_message_synced(db, msg_row, parsed, account)
                        if direction == "inbound" and on_inbound_reply is not None:
                            await on_inbound_reply(db, msg_row, parsed, account)
            except Exception as exc:
                logger.warning(
                    "Skipping failed IMAP message persistence account_id=%s folder=%s uid=%s: %s",
                    account.id,
                    folder,
                    raw_item.uid,
                    redact_secrets(str(exc), extra_secrets=(cfg.secret,)),
                )
                total_skipped += 1
                folder_skipped += 1
                continue

            if created:
                total_synced += 1
                folder_synced += 1
            else:
                total_skipped += 1
                folder_skipped += 1

        state.uidvalidity = res.uidvalidity
        state.last_uid = max(state.last_uid, res.highest_uid)
        state.last_synced_at = utcnow()
        folder_reports.append(
            {
                "folder": folder,
                "synced": folder_synced,
                "skipped": folder_skipped,
                "highest_uid": state.last_uid,
            }
        )

    account.status = "active"
    account.last_sync_at = utcnow()
    account.last_error = None
    await db.flush()
    return {
        "status": "ok",
        "synced": total_synced,
        "skipped": total_skipped,
        "folders": folder_reports,
    }
