"""Idempotent Outreach delivery service with pre-send policy revalidation and PDF attachment."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as env_settings
from app.forge.latex import compile_to_pdf, render_latex
from app.forge.schemas import TailoredResume
from app.mail.adapters import MailProviderAdapter
from app.mail.models import EmailAttachment, EmailMessage
from app.mail.send_service import generate_rfc_message_id, send_and_record_email
from app.models.base import ensure_utc, utcnow
from app.models.forge import TailoringRunModel
from app.models.job import JobPosting
from app.outreach.campaign_service import record_audit
from app.outreach.contact_service import add_suppression, record_relationship_event
from app.outreach.followup_engine import cancel_pending_followups, schedule_followups_for_recipient
from app.outreach.models import (
    Contact,
    OutreachCampaign,
    OutreachFollowup,
    OutreachMessage,
    OutreachRecipient,
)
from app.outreach.policy_engine import (
    OUTREACH_PROVIDER_QUOTA,
    OUTREACH_SENDER_UNAVAILABLE,
    TRANSIENT_POLICY_CODES,
    OutreachPolicyEngine,
)

MAX_SEND_ATTEMPTS = 3
TAILORED_PDF_NOT_READY = "TAILORED_PDF_NOT_READY"
_PERMANENT_SMTP_REJECTION_RE = re.compile(
    r"\b55[0-4]\b|user unknown|does not exist|no such user|invalid address|recipient address rejected",
    re.IGNORECASE,
)


def _is_permanent_smtp_rejection(error: str | None) -> bool:
    return bool(error and _PERMANENT_SMTP_REJECTION_RE.search(error))
_TRANSIENT_BLOCK_PREFIXES = (
    OUTREACH_PROVIDER_QUOTA,
    OUTREACH_SENDER_UNAVAILABLE,
    TAILORED_PDF_NOT_READY,
)


async def resurrect_transient_blocked_messages(
    db: AsyncSession,
    *,
    owner_id: int | None = None,
    limit: int = 200,
    now: datetime | None = None,
) -> int:
    """Move legacy quota/sender blocks back onto the retry sweep."""
    current_now = ensure_utc(now) or utcnow()
    stmt = select(OutreachMessage).where(
        OutreachMessage.status == "blocked",
        or_(
            *(
                OutreachMessage.error_message.startswith(prefix)
                for prefix in _TRANSIENT_BLOCK_PREFIXES
            )
        ),
    )
    if owner_id is not None:
        stmt = stmt.where(OutreachMessage.owner_id == owner_id)
    rows = (await db.execute(stmt.order_by(OutreachMessage.id.asc()).limit(limit))).scalars().all()
    for msg in rows:
        msg.status = "retry_pending"
        msg.next_retry_at = current_now
    if rows:
        await db.flush()
    return len(rows)


def _resolve_tailored_pdf_path(run_id: str | None) -> tuple[str | None, str | None]:
    if not run_id:
        return None, None
    pdf_path = Path(env_settings.FORGE_DATA_DIR) / "runs" / Path(run_id).name / "resume.clean.pdf"
    if pdf_path.is_file():
        return str(pdf_path), "resume.pdf"
    return None, None


async def _ensure_tailored_pdf_path(
    db: AsyncSession, run_id: str | None
) -> tuple[str | None, str | None]:
    """Return local resume.clean.pdf path, compiling it locally from TailoringRunModel if needed."""
    existing_path, existing_name = _resolve_tailored_pdf_path(run_id)
    if existing_path:
        return existing_path, existing_name
    if not run_id:
        return None, None
    run_row = await db.get(TailoringRunModel, run_id)
    if run_row is None or not isinstance(run_row.result_json, dict):
        return None, None
    raw_tailored = run_row.result_json.get("tailored_resume")
    if not raw_tailored:
        return None, None
    try:
        tailored = TailoredResume.model_validate(raw_tailored)
        rdir = Path(env_settings.FORGE_DATA_DIR) / "runs" / Path(run_row.id).name
        rdir.mkdir(parents=True, exist_ok=True)
        tex_path = rdir / "resume.clean.tex"
        tex_src = tex_path.read_text(encoding="utf-8") if tex_path.is_file() else render_latex(tailored, mode="clean")
        if not tex_path.is_file():
            tex_path.write_text(tex_src, encoding="utf-8")
        comp = await asyncio.to_thread(compile_to_pdf, tex_src, "resume.clean", rdir)
        run_row.pdf_ready = True
        run_row.pdf_page_count = comp.page_count
        run_row.compile_error = None
        await db.flush()
        return _resolve_tailored_pdf_path(run_row.id)
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Local PDF compilation failed for run_id=%s: %s", run_id, exc
        )
        return None, None


async def deliver_outreach_message(
    db: AsyncSession,
    message_id: int,
    *,
    adapter: MailProviderAdapter | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Claim an approved/queued OutreachMessage, re-run PolicyEngine, send via SMTP, and schedule follow-ups."""
    current_now = ensure_utc(now) or utcnow()
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    stmt = select(OutreachMessage).where(OutreachMessage.id == message_id)
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)
    message = (await db.execute(stmt)).scalar_one_or_none()
    if message is None:
        exists = await db.get(OutreachMessage, message_id)
        return {"status": "locked" if exists is not None else "missing"}

    if message.status == "sent":
        return {"status": "already_sent", "message_id": message.id}
    if message.status not in ("approved", "queued", "retry_pending"):
        return {"status": "not_sendable", "message_status": message.status}

    campaign = await db.get(OutreachCampaign, message.campaign_id)
    recipient = await db.get(OutreachRecipient, message.recipient_id)
    contact = await db.get(Contact, recipient.contact_id) if recipient else None
    if campaign is None or recipient is None or contact is None:
        message.status = "failed"
        message.error_message = "Missing campaign, recipient, or contact"
        await db.flush()
        return {"status": "failed", "reason": message.error_message}

    job = (
        await db.get(JobPosting, message.job_posting_id)
        if message.job_posting_id is not None
        else None
    )

    # Immediate pre-send revalidation
    policy = OutreachPolicyEngine()
    decision = await policy.evaluate_send(
        db,
        campaign=campaign,
        recipient=recipient,
        contact=contact,
        job=job,
        sequence_step=message.sequence_step,
        execution_mode=message.execution_mode,
        message=message,
        require_send_auth=True,
        now=current_now,
    )
    if not decision.allowed or decision.email_account is None:
        code = decision.code or "OUTREACH_POLICY_DENIED"
        message.error_message = f"{code}: {decision.reason}"
        if code in TRANSIENT_POLICY_CODES:
            # Quota / sender / cooldown clear with time — keep in sweep queue.
            message.status = "retry_pending"
            message.next_retry_at = current_now + timedelta(minutes=30)
            event_type = "message.retry_scheduled"
            summary = f"Transient policy hold on message #{message.id}: {code}"
            result_status = "retry_pending"
        else:
            message.status = "blocked"
            event_type = "message.blocked"
            summary = f"Pre-send policy blocked message #{message.id}: {code}"
            result_status = "blocked"
        await record_audit(
            db,
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            event_type=event_type,
            entity_type="outreach_message",
            entity_id=message.id,
            summary=summary,
        )
        await db.flush()
        return {"status": result_status, "code": code, "reason": decision.reason}

    # Optional tailored resume PDF attachment — resolve and verify BEFORE claiming send
    attach_path: str | None = None
    attach_name: str | None = None
    if message.sequence_step == 0 and campaign.attach_tailored_pdf:
        run_id = message.tailoring_run_id or recipient.tailoring_run_id
        if not run_id and message.job_posting_id is not None:
            run_id = (
                await db.execute(
                    select(TailoringRunModel.id)
                    .where(
                        TailoringRunModel.owner_id == campaign.owner_id,
                        TailoringRunModel.job_posting_id == message.job_posting_id,
                        TailoringRunModel.run_status == "completed",
                    )
                    .order_by(desc(TailoringRunModel.pdf_ready), desc(TailoringRunModel.started_at))
                    .limit(1)
                )
            ).scalar_one_or_none()
        attach_path, attach_name = await _ensure_tailored_pdf_path(db, run_id)
        if not attach_path:
            message.status = "blocked"
            message.error_message = (
                "TAILORED_PDF_NOT_READY: Tailored resume PDF is not ready yet for this job"
            )
            await record_audit(
                db,
                owner_id=campaign.owner_id,
                campaign_id=campaign.id,
                event_type="message.blocked",
                entity_type="outreach_message",
                entity_id=message.id,
                summary=f"Blocked message #{message.id}: tailored resume PDF not ready",
            )
            await db.flush()
            return {
                "status": "blocked",
                "code": "TAILORED_PDF_NOT_READY",
                "reason": message.error_message,
            }
        if run_id and message.tailoring_run_id is None:
            message.tailoring_run_id = run_id

    sender_acct = decision.email_account
    message.email_account_id = sender_acct.id
    message.status = "sending"
    message.attempt_count += 1
    if not message.rfc_message_id:
        message.rfc_message_id = generate_rfc_message_id(sender_acct.email_address)
    await db.flush()

    # Thread headers for follow-up replies
    in_reply_to: str | None = None
    references: list[str] = []
    explicit_thread_id: int | None = message.email_thread_id or recipient.email_thread_id
    if message.sequence_step > 0 and explicit_thread_id is not None:
        thread_msgs = (
            (
                await db.execute(
                    select(EmailMessage)
                    .where(EmailMessage.thread_id == explicit_thread_id)
                    .order_by(EmailMessage.sent_at.asc(), EmailMessage.id.asc())
                )
            )
            .scalars()
            .all()
        )
        ref_ids = [m.rfc_message_id for m in thread_msgs if m.rfc_message_id]
        if ref_ids:
            in_reply_to = ref_ids[-1]
            references = ref_ids[-5:]

    send_outcome = await send_and_record_email(
        db,
        account=sender_acct,
        to_email=recipient.normalized_email,
        subject=message.subject,
        body_text=message.body_text,
        body_html=message.body_html,
        in_reply_to=in_reply_to,
        references=references,
        explicit_thread_id=explicit_thread_id,
        rfc_message_id=message.rfc_message_id,
        attachment_path=attach_path,
        attachment_filename=attach_name,
        adapter=adapter,
    )

    if send_outcome.ok and send_outcome.email_message is not None:
        em = send_outcome.email_message
        if attach_path:
            att_rows = (
                (
                    await db.execute(
                        select(EmailAttachment)
                        .where(EmailAttachment.email_message_id == em.id)
                        .order_by(EmailAttachment.id.asc())
                    )
                )
                .scalars()
                .all()
            )
            seen_att: set[str] = set()
            for att in att_rows:
                if att.filename in seen_att:
                    await db.delete(att)
                else:
                    seen_att.add(att.filename)
        message.status = "sent"
        message.sent_at = current_now
        message.error_message = None
        message.email_message_id = em.id
        message.email_thread_id = em.thread_id
        message.rfc_message_id = em.rfc_message_id

        if recipient.first_contacted_at is None:
            recipient.first_contacted_at = current_now
        recipient.last_contacted_at = current_now
        recipient.sender_email_account_id = sender_acct.id
        recipient.email_thread_id = em.thread_id
        recipient.sequence_step = max(recipient.sequence_step, message.sequence_step)
        if message.sequence_step == 0:
            recipient.status = "contacted"
            recipient.cooldown_until = current_now + timedelta(
                days=max(0, int(campaign.recipient_cooldown_days))
            )
            await schedule_followups_for_recipient(
                db,
                campaign=campaign,
                recipient=recipient,
                initial_message=message,
                sent_at=current_now,
            )
        else:
            fu = (
                await db.execute(
                    select(OutreachFollowup).where(OutreachFollowup.outreach_message_id == message.id)
                )
            ).scalar_one_or_none()
            if fu is not None:
                fu.status = "sent"
                fu.sent_at = current_now

        contact.last_contacted_at = current_now
        campaign.last_sending_run_at = current_now
        await record_relationship_event(
            db,
            owner_id=campaign.owner_id,
            contact_id=contact.id,
            event_type="email_sent",
            source="outreach",
            related_company_id=recipient.company_id,
            related_campaign_id=campaign.id,
            summary=f"Sent {'initial' if message.sequence_step == 0 else f'follow-up #{message.sequence_step}'} email",
        )
        await record_audit(
            db,
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            event_type="message.sent",
            entity_type="outreach_message",
            entity_id=message.id,
            summary=f"Sent message #{message.id} ({message.execution_mode})",
            metadata={"reconciled_from_sent": send_outcome.reconciled_from_sent},
        )
        await db.flush()
        return {
            "status": "sent",
            "message_id": message.id,
            "email_thread_id": em.thread_id,
            "reconciled": send_outcome.reconciled_from_sent,
        }

    # Ambiguous or transient failure (or permanent 5xx recipient rejection)
    message.error_message = send_outcome.error or "SMTP send failed"
    message.failed_at = current_now
    is_perm_rejection = not send_outcome.ambiguous and _is_permanent_smtp_rejection(
        send_outcome.error
    )
    if is_perm_rejection:
        message.status = "failed"
        message.next_retry_at = None
        await add_suppression(
            db,
            owner_id=campaign.owner_id,
            email=recipient.normalized_email,
            reason="bounce",
            source="smtp_5xx",
            contact_id=contact.id,
            notes=message.error_message[:500],
        )
        recipient.status = "suppressed"
        await cancel_pending_followups(
            db, recipient_id=recipient.id, reason="bounce", now=current_now
        )
    elif message.attempt_count < MAX_SEND_ATTEMPTS:
        message.status = "retry_pending"
        message.next_retry_at = current_now + timedelta(minutes=5 * message.attempt_count)
    else:
        message.status = "failed"
        message.next_retry_at = None

    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        event_type="message.failed",
        entity_type="outreach_message",
        entity_id=message.id,
        summary=f"Send failed (status={message.status}, ambiguous={send_outcome.ambiguous})",
    )
    await db.flush()
    return {
        "status": message.status,
        "ambiguous": send_outcome.ambiguous,
        "error": message.error_message,
        "suppressed": is_perm_rejection,
    }
