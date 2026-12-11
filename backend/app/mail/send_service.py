"""Idempotent SMTP sending, Sent-folder append, and timeout reconciliation."""

from __future__ import annotations

import logging
import mimetypes
import re
import uuid
from dataclasses import dataclass
from email.message import EmailMessage as StdEmailMessage
from email.utils import formataddr, formatdate
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.logging_config import redact_secrets
from app.mail.adapters import (
    GmailImapSmtpAdapter,
    MailProviderAdapter,
    SendResult,
)
from app.mail.models import EmailAccount, EmailAttachment, EmailMessage
from app.mail.parser import normalize_email, parse_rfc_email_message
from app.mail.sync_service import build_connection_config, persist_parsed_email
from app.models.base import utcnow

logger = logging.getLogger(__name__)


def generate_rfc_message_id(sender_email: str) -> str:
    domain = "autojobs.local"
    if "@" in sender_email:
        dom = sender_email.rsplit("@", 1)[1].strip().lower()
        if dom:
            domain = dom
    return f"<{uuid.uuid4().hex}.{int(utcnow().timestamp())}@{domain}>"


def _clean_header(value: str | None) -> str:
    return re.sub(r"[\r\n]+", " ", value or "").strip()


def build_mime_message(
    *,
    from_email: str,
    from_name: str | None,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
    cc_emails: list[str] | None = None,
    in_reply_to: str | None = None,
    references: list[str] | None = None,
    rfc_message_id: str | None = None,
    attachment_path: str | None = None,
    attachment_filename: str | None = None,
) -> tuple[bytes, str, list[str]]:
    """Construct an RFC 5322 MIME payload returning `(raw_bytes, message_id, envelope_recipients)`."""
    msg = StdEmailMessage()
    clean_from_email = _clean_header(from_email)
    clean_from_name = _clean_header(from_name) or None
    clean_to_email = _clean_header(to_email)
    clean_cc = [_clean_header(c) for c in (cc_emails or []) if _clean_header(c)]
    msg_id = _clean_header(rfc_message_id) or generate_rfc_message_id(clean_from_email)
    msg["Message-ID"] = msg_id
    msg["Date"] = formatdate(localtime=False)
    msg["From"] = formataddr((clean_from_name, clean_from_email)) if clean_from_name else clean_from_email
    msg["To"] = clean_to_email
    if clean_cc:
        msg["Cc"] = ", ".join(clean_cc)
    msg["Subject"] = _clean_header(subject)
    if in_reply_to:
        msg["In-Reply-To"] = _clean_header(in_reply_to)
    if references:
        msg["References"] = " ".join(_clean_header(r) for r in references if _clean_header(r))

    msg.set_content(body_text or "")
    if body_html and body_html.strip():
        msg.add_alternative(body_html, subtype="html")

    if attachment_path:
        path = Path(attachment_path)
        if path.is_file():
            ctype, _ = mimetypes.guess_type(str(path))
            maintype, subtype = (ctype or "application/pdf").split("/", 1)
            msg.add_attachment(
                path.read_bytes(),
                maintype=maintype,
                subtype=subtype,
                filename=attachment_filename or path.name,
            )

    envelope = [clean_to_email] + clean_cc
    return msg.as_bytes(), msg_id, envelope


@dataclass
class SendAndRecordOutcome:
    ok: bool
    ambiguous: bool
    reconciled_from_sent: bool
    rfc_message_id: str
    email_message: EmailMessage | None = None
    error: str | None = None


async def reconcile_sent_message(
    account: EmailAccount,
    *,
    rfc_message_id: str,
    adapter: MailProviderAdapter | None = None,
    sent_folder: str = "[Gmail]/Sent Mail",
) -> bool:
    """Verify whether an ambiguous SMTP send actually reached Gmail Sent Mail."""
    active_adapter = adapter or GmailImapSmtpAdapter()
    cfg = build_connection_config(account)
    return await active_adapter.find_sent_by_message_id(
        cfg, folder_name=sent_folder, rfc_message_id=rfc_message_id
    )


async def send_and_record_email(
    db: AsyncSession,
    *,
    account: EmailAccount,
    to_email: str,
    subject: str,
    body_text: str,
    body_html: str | None = None,
    cc_emails: list[str] | None = None,
    bcc_emails: list[str] | None = None,
    in_reply_to: str | None = None,
    references: list[str] | None = None,
    explicit_thread_id: int | None = None,
    rfc_message_id: str | None = None,
    attachment_path: str | None = None,
    attachment_filename: str | None = None,
    adapter: MailProviderAdapter | None = None,
    sent_folder: str = "[Gmail]/Sent Mail",
) -> SendAndRecordOutcome:
    """Send a personalized message via SMTP, reconcile timeouts, append Sent Mail, and persist."""
    norm_to = normalize_email(to_email)
    if not norm_to:
        raise ValueError("Valid recipient email address is required")

    norm_cc = [e for e in (normalize_email(x) for x in (cc_emails or [])) if e]
    norm_bcc = [e for e in (normalize_email(x) for x in (bcc_emails or [])) if e]

    active_adapter = adapter or GmailImapSmtpAdapter()
    cfg = build_connection_config(account)
    if not cfg.effective_secret:
        return SendAndRecordOutcome(
            ok=False,
            ambiguous=False,
            reconciled_from_sent=False,
            rfc_message_id=rfc_message_id or "",
            error="Account credential is missing or invalid",
        )

    raw_mime, msg_id, header_recipients = build_mime_message(
        from_email=account.email_address,
        from_name=account.display_name,
        to_email=norm_to,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        cc_emails=norm_cc,
        in_reply_to=in_reply_to,
        references=references,
        rfc_message_id=rfc_message_id,
        attachment_path=attachment_path,
        attachment_filename=attachment_filename,
    )
    envelope = header_recipients + [b for b in norm_bcc if b not in header_recipients]

    result: SendResult = await active_adapter.send_message(
        cfg,
        raw_mime=raw_mime,
        from_addr=_clean_header(account.email_address),
        recipients=[_clean_header(r) for r in envelope if _clean_header(r)],
        rfc_message_id=msg_id,
    )

    reconciled = False
    if not result.accepted and result.ambiguous:
        reconciled = await active_adapter.find_sent_by_message_id(
            cfg, folder_name=sent_folder, rfc_message_id=msg_id
        )
        if not reconciled:
            return SendAndRecordOutcome(
                ok=False,
                ambiguous=True,
                reconciled_from_sent=False,
                rfc_message_id=msg_id,
                error=redact_secrets(result.error, extra_secrets=(cfg.secret,)),
            )

    if not result.accepted and not reconciled:
        safe_err = redact_secrets(result.error, extra_secrets=(cfg.secret,))
        if "authentication" in safe_err.lower() or "535" in safe_err:
            account.status = "auth_error"
            account.last_error = safe_err
            await db.flush()
        return SendAndRecordOutcome(
            ok=False,
            ambiguous=False,
            reconciled_from_sent=False,
            rfc_message_id=msg_id,
            error=safe_err,
        )

    if not reconciled:
        await active_adapter.append_sent(cfg, folder_name=sent_folder, raw_mime=raw_mime)

    parsed = parse_rfc_email_message(raw_mime)
    email_msg, _created = await persist_parsed_email(
        db,
        account=account,
        parsed=parsed,
        folder_name=sent_folder,
        imap_uid=None,
        direction="outbound",
        explicit_thread_id=explicit_thread_id,
        extra_bcc=norm_bcc,
    )
    if attachment_path and Path(attachment_path).is_file():
        db.add(
            EmailAttachment(
                email_message_id=email_msg.id,
                filename=attachment_filename or Path(attachment_path).name,
                content_type="application/pdf",
                size_bytes=Path(attachment_path).stat().st_size,
                local_path=attachment_path,
            )
        )
    await db.flush()

    return SendAndRecordOutcome(
        ok=True,
        ambiguous=False,
        reconciled_from_sent=reconciled,
        rfc_message_id=msg_id,
        email_message=email_msg,
    )
