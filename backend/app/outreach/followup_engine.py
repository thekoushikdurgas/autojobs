"""Conditional, thread-aware follow-up scheduling, stop conditions, and drafting."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.mail.models import EmailMessage
from app.models.auth import User
from app.models.base import ensure_utc, utcnow
from app.models.company import Company
from app.models.job import JobPosting
from app.outreach.campaign_service import record_audit
from app.outreach.contact_service import is_email_suppressed
from app.outreach.models import (
    Contact,
    OutreachCampaign,
    OutreachFollowup,
    OutreachMessage,
    OutreachRecipient,
)
from app.outreach.personalizer import _render_html_from_text
from app.outreach.policy_engine import (
    TRANSIENT_POLICY_CODES,
    OutreachPolicyEngine,
    compute_payload_hash,
)


async def schedule_followups_for_recipient(
    db: AsyncSession,
    *,
    campaign: OutreachCampaign,
    recipient: OutreachRecipient,
    initial_message: OutreachMessage,
    sent_at: datetime,
) -> list[OutreachFollowup]:
    """Create planned follow-up steps bounded strictly before `campaign.expires_at`."""
    policy = campaign.followup_policy_json or {}
    if not policy.get("enabled", True):
        return []
    steps = policy.get("steps") or []
    exp = ensure_utc(campaign.expires_at)
    require_approval = bool(policy.get("require_approval", False)) or (
        campaign.sending_mode == "manual_approval"
    )
    created: list[OutreachFollowup] = []
    base_dt = ensure_utc(sent_at) or utcnow()

    for step_cfg in steps:
        if not isinstance(step_cfg, dict) or not step_cfg.get("enabled", True):
            continue
        step_num = int(step_cfg.get("step", 0))
        delay_days = int(step_cfg.get("delay_days", 0))
        if step_num <= 0 or delay_days <= 0:
            continue
        due_at = base_dt + timedelta(days=delay_days)
        if exp is not None and due_at >= exp:
            continue

        idem_key = f"followup:{recipient.id}:{step_num}"
        existing = (
            await db.execute(
                select(OutreachFollowup).where(OutreachFollowup.idempotency_key == idem_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue

        fu = OutreachFollowup(
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            recipient_id=recipient.id,
            parent_outreach_message_id=initial_message.id,
            email_thread_id=initial_message.email_thread_id,
            sequence_step=step_num,
            due_at=due_at,
            status="planned",
            approval_required=require_approval,
            idempotency_key=idem_key,
        )
        db.add(fu)
        created.append(fu)

    if created:
        recipient.next_followup_at = min(f.due_at for f in created)
    await db.flush()
    return created


async def cancel_pending_followups(
    db: AsyncSession,
    *,
    recipient_id: int | None = None,
    campaign_id: int | None = None,
    job_posting_id: int | None = None,
    reason: str = "cancelled",
    now: datetime | None = None,
) -> int:
    """Atomically cancel planned/due follow-ups and any unsent follow-up message drafts."""
    current_now = ensure_utc(now) or utcnow()
    stmt = select(OutreachFollowup).where(
        OutreachFollowup.status.in_(("planned", "due", "validating", "needs_approval", "queued"))
    )
    if recipient_id is not None:
        stmt = stmt.where(OutreachFollowup.recipient_id == recipient_id)
    if campaign_id is not None:
        stmt = stmt.where(OutreachFollowup.campaign_id == campaign_id)

    rows = (await db.execute(stmt)).scalars().all()
    if job_posting_id is not None and rows:
        rec_ids = {
            r.id
            for r in (
                await db.execute(
                    select(OutreachRecipient).where(
                        OutreachRecipient.selected_job_id == job_posting_id
                    )
                )
            )
            .scalars()
            .all()
        }
        rows = [r for r in rows if r.recipient_id in rec_ids]

    cancelled = 0
    recipient_ids_touched: set[int] = set()
    for fu in rows:
        fu.status = "expired" if reason == "campaign_expired" else "cancelled"
        fu.stop_reason = reason
        fu.cancelled_at = current_now
        recipient_ids_touched.add(fu.recipient_id)
        if fu.outreach_message_id is not None:
            msg = await db.get(OutreachMessage, fu.outreach_message_id)
            if msg is not None and msg.status in (
                "draft",
                "validating",
                "needs_approval",
                "approved",
                "queued",
                "retry_pending",
            ):
                msg.status = "cancelled"
                msg.error_message = reason
        cancelled += 1

    for rid in recipient_ids_touched:
        rec = await db.get(OutreachRecipient, rid)
        if rec is not None:
            rec.next_followup_at = None

    await db.flush()
    return cancelled


def _build_followup_body(
    *,
    contact: Contact,
    company: Company | None,
    job: JobPosting | None,
    step_num: int,
    sender_name: str,
) -> str:
    greeting = contact.first_name or contact.full_name or "there"
    company_name = company.name if company else "your team"
    role_title = job.title if job else "the open role"
    if step_num <= 1:
        return (
            f"Hi {greeting},\n\n"
            f"Just wanted to gently follow up on my earlier note regarding the {role_title} opening at {company_name}. "
            f"I know things get busy, so no rush at all—if you think my background could be a fit for a referral, "
            f"I would truly appreciate your help.\n\n"
            f"Thanks again,\n{sender_name}"
        )
    return (
        f"Hi {greeting},\n\n"
        f"Checking in one last time on the {role_title} role at {company_name}. "
        f"If now isn't a good time or another teammate handles referrals for this group, completely understand—thank you for your time either way!\n\n"
        f"Best,\n{sender_name}"
    )


async def process_due_followups(
    db: AsyncSession,
    *,
    campaign_id: int | None = None,
    owner_id: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate due planned follow-ups, enforce stop conditions, and prepare/queue messages."""
    current_now = ensure_utc(now) or utcnow()
    stmt = (
        select(OutreachFollowup)
        .where(
            OutreachFollowup.status == "planned",
            OutreachFollowup.due_at <= current_now,
        )
        .order_by(OutreachFollowup.due_at.asc(), OutreachFollowup.id.asc())
        .with_for_update(skip_locked=True)
        .limit(100)
    )
    if campaign_id is not None:
        stmt = stmt.where(OutreachFollowup.campaign_id == campaign_id)
    if owner_id is not None:
        stmt = stmt.where(OutreachFollowup.owner_id == owner_id)

    due_rows = (await db.execute(stmt)).scalars().all()
    policy_engine = OutreachPolicyEngine()

    prepared_message_ids: list[int] = []
    cancelled = 0
    blocked = 0

    for fu in due_rows:
        campaign = await db.get(OutreachCampaign, fu.campaign_id)
        recipient = await db.get(OutreachRecipient, fu.recipient_id)
        contact = await db.get(Contact, recipient.contact_id) if recipient else None
        parent_msg = await db.get(OutreachMessage, fu.parent_outreach_message_id)

        if campaign is None or recipient is None or contact is None or parent_msg is None:
            fu.status = "cancelled"
            fu.stop_reason = "missing_parent_record"
            fu.cancelled_at = current_now
            cancelled += 1
            continue

        # Terminal stop conditions
        exp = ensure_utc(campaign.expires_at)
        if campaign.status != "active" or (exp is not None and current_now >= exp):
            fu.status = "expired" if (exp is not None and current_now >= exp) else "cancelled"
            fu.stop_reason = (
                "campaign_expired"
                if (exp is not None and current_now >= exp)
                else f"campaign_{campaign.status}"
            )
            fu.cancelled_at = current_now
            cancelled += 1
            continue

        if recipient.reply_received_at is not None or recipient.status in (
            "replied",
            "stopped",
            "suppressed",
            "excluded",
        ):
            fu.status = "cancelled"
            fu.stop_reason = f"recipient_{recipient.status}"
            fu.cancelled_at = current_now
            cancelled += 1
            continue

        if await is_email_suppressed(
            db, owner_id=campaign.owner_id, normalized_email=recipient.normalized_email
        ):
            fu.status = "cancelled"
            fu.stop_reason = "recipient_suppressed"
            fu.cancelled_at = current_now
            cancelled += 1
            continue

        job = (
            await db.get(JobPosting, recipient.selected_job_id)
            if recipient.selected_job_id is not None
            else None
        )
        if campaign.campaign_type == "job_referral" and recipient.selected_job_id is not None:
            if job is None or job.status != "open":
                fu.status = "cancelled"
                fu.stop_reason = "job_closed"
                fu.cancelled_at = current_now
                cancelled += 1
                continue

        exec_mode = (
            "manual_approval"
            if (
                fu.approval_required
                or campaign.sending_mode == "manual_approval"
                or not campaign.auto_send_authorized
                or campaign.auto_send_revoked_at is not None
            )
            else "authorized_automatic"
        )
        decision = await policy_engine.evaluate_send(
            db,
            campaign=campaign,
            recipient=recipient,
            contact=contact,
            job=job,
            sequence_step=fu.sequence_step,
            execution_mode=exec_mode,
            require_send_auth=(exec_mode == "authorized_automatic"),
            now=current_now,
        )
        if not decision.allowed:
            if decision.code in TRANSIENT_POLICY_CODES:
                fu.stop_reason = decision.code or "policy_blocked"
                blocked += 1
                continue
            fu.status = "blocked"
            fu.stop_reason = decision.code or "policy_blocked"
            blocked += 1
            continue

        user = await db.get(User, campaign.owner_id)
        sender_name = (user.full_name or user.username) if user else "Applicant"
        company = await db.get(Company, recipient.company_id) if recipient.company_id else None

        base_subject = parent_msg.subject
        if not base_subject.lower().startswith("re:"):
            base_subject = f"Re: {base_subject}"
        body_text = _build_followup_body(
            contact=contact,
            company=company,
            job=job,
            step_num=fu.sequence_step,
            sender_name=sender_name,
        )

        # Ensure thread reference links back to original email_message
        thread_id = parent_msg.email_thread_id or recipient.email_thread_id
        if thread_id is None and parent_msg.email_message_id is not None:
            em = await db.get(EmailMessage, parent_msg.email_message_id)
            if em is not None:
                thread_id = em.thread_id

        idem_msg = f"msg:followup:{recipient.id}:{fu.sequence_step}"
        existing_msg = (
            await db.execute(
                select(OutreachMessage).where(OutreachMessage.idempotency_key == idem_msg)
            )
        ).scalar_one_or_none()
        if existing_msg is not None:
            fu.outreach_message_id = existing_msg.id
            status_map = {
                "sent": "sent",
                "failed": "failed",
                "cancelled": "cancelled",
                "blocked": "blocked",
                "approved": "queued",
                "queued": "queued",
                "sending": "queued",
                "retry_pending": "queued",
            }
            fu.status = status_map.get(existing_msg.status, "needs_approval")
            continue

        initial_status = "approved" if exec_mode == "authorized_automatic" else "needs_approval"
        msg = OutreachMessage(
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            recipient_id=recipient.id,
            email_account_id=decision.email_account.id if decision.email_account else None,
            email_thread_id=thread_id,
            job_posting_id=recipient.selected_job_id,
            sequence_step=fu.sequence_step,
            message_kind="followup",
            execution_mode=exec_mode,
            status=initial_status,
            subject=base_subject[:1024],
            body_text=body_text,
            body_html=_render_html_from_text(body_text),
            fact_refs_json=[f"parent_message:{parent_msg.id}"],
            payload_hash=compute_payload_hash(base_subject, body_text),
            idempotency_key=idem_msg,
        )
        db.add(msg)
        await db.flush()

        fu.outreach_message_id = msg.id
        fu.email_thread_id = thread_id
        fu.status = "queued" if initial_status == "approved" else "needs_approval"
        prepared_message_ids.append(msg.id)

        await record_audit(
            db,
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            event_type="followup.prepared",
            entity_type="outreach_followup",
            entity_id=fu.id,
            summary=f"Prepared follow-up step {fu.sequence_step} ({initial_status})",
        )

    await db.flush()
    return {
        "evaluated": len(due_rows),
        "prepared_message_ids": prepared_message_ids,
        "cancelled": cancelled,
        "blocked": blocked,
    }
