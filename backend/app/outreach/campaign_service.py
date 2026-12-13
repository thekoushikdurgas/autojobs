"""Outreach campaign lifecycle, approvals, automatic-send authorization, and audit logs."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import ensure_utc, utcnow
from app.models.forge import TailoringRunModel
from app.models.matching import ResumeProfile
from app.outreach.models import (
    OutreachApproval,
    OutreachAuditLog,
    OutreachCampaign,
    OutreachCampaignCompany,
    OutreachFollowup,
    OutreachMessage,
)
from app.outreach.policy_engine import compute_payload_hash
from app.services.resume_service import get_active_resume

VALID_CAMPAIGN_TYPES = frozenset(
    {"job_referral", "networking", "warm_outreach", "cold_outreach", "business_partnership"}
)
VALID_SENDING_MODES = frozenset({"manual_approval", "authorized_automatic", "both"})

DEFAULT_REFERRAL_FOLLOWUP_POLICY: dict[str, Any] = {
    "enabled": True,
    "same_thread": True,
    "stop_on_reply": True,
    "require_approval": False,
    "steps": [
        {"step": 1, "delay_days": 7, "enabled": True},
        {"step": 2, "delay_days": 14, "enabled": True},
        {"step": 3, "delay_days": 21, "enabled": False},
    ],
}


async def record_audit(
    db: AsyncSession,
    *,
    owner_id: int,
    event_type: str,
    entity_type: str,
    entity_id: str | int | None,
    summary: str,
    campaign_id: int | None = None,
    actor_user_id: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> OutreachAuditLog:
    row = OutreachAuditLog(
        owner_id=owner_id,
        campaign_id=campaign_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        summary=summary[:512],
        metadata_json=metadata or {},
    )
    db.add(row)
    await db.flush()
    return row


async def create_campaign(
    db: AsyncSession,
    *,
    owner_id: int,
    name: str,
    campaign_type: str = "job_referral",
    objective: str = "",
    description: str | None = None,
    sending_mode: str = "manual_approval",
    sender_email_account_id: int | None = None,
    sender_email_account_ids: list[int] | None = None,
    resume_profile_id: int | None = None,
    attach_tailored_pdf: bool = False,
    timezone_name: str = "Asia/Kolkata",
    minimum_match_score: float = 65.0,
    maximum_match_score: float | None = None,
    max_job_age_days: int = 30,
    weekly_interval_days: int = 7,
    campaign_lifetime_days: int = 30,
    recipient_cooldown_days: int = 30,
    location_scope: str = "eligible_only",
    target_all_matching_companies: bool = False,
    company_ids: list[int] | None = None,
    followup_policy: dict[str, Any] | None = None,
    auto_send_daily_limit: int = 25,
) -> OutreachCampaign:
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Campaign name is required")
    ctype = (campaign_type or "job_referral").strip().lower()
    if ctype not in VALID_CAMPAIGN_TYPES:
        raise ValueError(f"Unsupported campaign_type: {campaign_type}")
    smode = (sending_mode or "manual_approval").strip().lower()
    if smode not in VALID_SENDING_MODES:
        raise ValueError(f"Unsupported sending_mode: {sending_mode}")

    if resume_profile_id is None and ctype == "job_referral":
        active_res = await get_active_resume(db, owner_id=owner_id)
        if active_res is not None:
            resume_profile_id = active_res.id
    elif resume_profile_id is not None:
        rp = await db.get(ResumeProfile, resume_profile_id)
        if rp is None or (rp.owner_id is not None and rp.owner_id != owner_id):
            raise ValueError("Resume profile not found for this user")

    if maximum_match_score is not None and float(maximum_match_score) < float(minimum_match_score):
        raise ValueError("maximum_match_score must be >= minimum_match_score")

    policy = dict(DEFAULT_REFERRAL_FOLLOWUP_POLICY)
    if followup_policy:
        policy.update(followup_policy)

    sender_ids = list(
        dict.fromkeys(int(x) for x in (sender_email_account_ids or []) if int(x) > 0)
    )
    if sender_email_account_id is not None and not sender_ids:
        sender_ids = [int(sender_email_account_id)]
    primary_sender_id = (
        sender_ids[0] if len(sender_ids) == 1 else sender_email_account_id if not sender_ids else None
    )

    # Campaign creation NEVER auto-authorizes automatic sending.
    campaign = OutreachCampaign(
        owner_id=owner_id,
        name=clean_name,
        campaign_type=ctype,
        objective=objective.strip(),
        description=description,
        status="draft",
        sending_mode=smode,
        sender_email_account_id=primary_sender_id,
        sender_account_ids_json=sender_ids,
        resume_profile_id=resume_profile_id,
        attach_tailored_pdf=bool(attach_tailored_pdf),
        timezone=timezone_name or "Asia/Kolkata",
        minimum_match_score=float(minimum_match_score),
        maximum_match_score=float(maximum_match_score) if maximum_match_score is not None else None,
        max_job_age_days=int(max_job_age_days),
        weekly_interval_days=int(weekly_interval_days),
        campaign_lifetime_days=int(campaign_lifetime_days),
        recipient_cooldown_days=int(recipient_cooldown_days),
        location_scope=location_scope,
        target_all_matching_companies=bool(target_all_matching_companies),
        followup_policy_json=policy,
        auto_send_authorized=False,
        auto_send_daily_limit=max(1, min(200, int(auto_send_daily_limit))),
    )
    db.add(campaign)
    await db.flush()

    for cid in dict.fromkeys(company_ids or []):
        db.add(
            OutreachCampaignCompany(
                owner_id=owner_id,
                campaign_id=campaign.id,
                company_id=int(cid),
            )
        )

    await record_audit(
        db,
        owner_id=owner_id,
        campaign_id=campaign.id,
        actor_user_id=owner_id,
        event_type="campaign.created",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary=f"Created {ctype} campaign '{clean_name}' (mode={smode})",
    )
    await db.flush()
    return campaign


async def activate_campaign(
    db: AsyncSession,
    campaign: OutreachCampaign,
    *,
    actor_user_id: int,
    now: datetime | None = None,
) -> OutreachCampaign:
    current_now = ensure_utc(now) or utcnow()
    if campaign.status in ("completed", "expired", "cancelled"):
        raise ValueError(f"Cannot activate campaign in terminal status '{campaign.status}'")
    if campaign.campaign_type == "job_referral" and campaign.resume_profile_id is None:
        raise ValueError("Job referral campaign requires a selected resume profile")

    if campaign.started_at is None:
        campaign.started_at = current_now
        campaign.expires_at = current_now + timedelta(days=campaign.campaign_lifetime_days)
        campaign.next_discovery_at = current_now
    else:
        exp = ensure_utc(campaign.expires_at)
        if exp is not None and current_now >= exp:
            campaign.status = "expired"
            await db.flush()
            raise ValueError("Campaign has already passed its fixed expiration window")

    campaign.status = "active"
    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        actor_user_id=actor_user_id,
        event_type="campaign.activated",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary=f"Activated campaign (expires_at={campaign.expires_at.isoformat() if campaign.expires_at else ''})",
    )
    await db.flush()
    return campaign


async def pause_campaign(
    db: AsyncSession, campaign: OutreachCampaign, *, actor_user_id: int
) -> OutreachCampaign:
    if campaign.status != "active":
        raise ValueError("Only active campaigns can be paused")
    campaign.status = "paused"
    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        actor_user_id=actor_user_id,
        event_type="campaign.paused",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary="Campaign paused by user",
    )
    await db.flush()
    return campaign


async def resume_campaign(
    db: AsyncSession,
    campaign: OutreachCampaign,
    *,
    actor_user_id: int,
    now: datetime | None = None,
) -> OutreachCampaign:
    current_now = ensure_utc(now) or utcnow()
    if campaign.status != "paused":
        raise ValueError("Only paused campaigns can be resumed")
    exp = ensure_utc(campaign.expires_at)
    if exp is not None and current_now >= exp:
        campaign.status = "expired"
        await db.flush()
        raise ValueError("Cannot resume an expired campaign")
    campaign.status = "active"
    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        actor_user_id=actor_user_id,
        event_type="campaign.resumed",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary="Campaign resumed",
    )
    await db.flush()
    return campaign


async def _cancel_unsent_campaign_work(
    db: AsyncSession, campaign_id: int, *, reason: str, now: datetime
) -> None:
    msg_rows = (
        await db.execute(
            select(OutreachMessage).where(
                OutreachMessage.campaign_id == campaign_id,
                OutreachMessage.status.in_(
                    ("draft", "validating", "needs_approval", "approved", "queued", "retry_pending")
                ),
            )
        )
    ).scalars().all()
    for m in msg_rows:
        m.status = "cancelled"
        m.error_message = reason

    fu_rows = (
        await db.execute(
            select(OutreachFollowup).where(
                OutreachFollowup.campaign_id == campaign_id,
                OutreachFollowup.status.in_(("planned", "due", "validating", "needs_approval", "queued")),
            )
        )
    ).scalars().all()
    for f in fu_rows:
        f.status = "cancelled" if reason != "campaign_expired" else "expired"
        f.stop_reason = reason
        f.cancelled_at = now


async def cancel_campaign(
    db: AsyncSession,
    campaign: OutreachCampaign,
    *,
    actor_user_id: int,
    now: datetime | None = None,
) -> OutreachCampaign:
    current_now = ensure_utc(now) or utcnow()
    if campaign.status in ("completed", "expired", "cancelled"):
        return campaign
    campaign.status = "cancelled"
    campaign.completed_at = current_now
    await _cancel_unsent_campaign_work(db, campaign.id, reason="campaign_cancelled", now=current_now)
    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        actor_user_id=actor_user_id,
        event_type="campaign.cancelled",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary="Campaign cancelled and pending work halted",
    )
    await db.flush()
    return campaign


async def expire_campaign(
    db: AsyncSession,
    campaign: OutreachCampaign,
    *,
    now: datetime | None = None,
) -> OutreachCampaign:
    current_now = ensure_utc(now) or utcnow()
    if campaign.status in ("expired", "completed", "cancelled"):
        return campaign
    campaign.status = "expired"
    campaign.completed_at = current_now
    await _cancel_unsent_campaign_work(db, campaign.id, reason="campaign_expired", now=current_now)
    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        event_type="campaign.expired",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary="Campaign reached fixed 30-day expiry; future discovery and follow-ups stopped",
    )
    await db.flush()
    return campaign


async def authorize_auto_send(
    db: AsyncSession,
    campaign: OutreachCampaign,
    *,
    actor_user_id: int,
    daily_limit: int | None = None,
    reason: str = "Explicit user authorization",
    now: datetime | None = None,
) -> OutreachCampaign:
    current_now = ensure_utc(now) or utcnow()
    if campaign.sending_mode == "manual_approval":
        campaign.sending_mode = "both"
    if daily_limit is not None:
        campaign.auto_send_daily_limit = max(1, min(200, int(daily_limit)))
    campaign.auto_send_authorized = True
    campaign.auto_send_authorized_at = current_now
    campaign.auto_send_revoked_at = None

    db.add(
        OutreachApproval(
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            target_type="auto_send_authorization",
            target_id=campaign.id,
            approver_id=actor_user_id,
            decision="authorized",
            decision_reason=reason,
            policy_snapshot_json={
                "sending_mode": campaign.sending_mode,
                "daily_limit": campaign.auto_send_daily_limit,
                "minimum_match_score": campaign.minimum_match_score,
                "max_job_age_days": campaign.max_job_age_days,
                "expires_at": campaign.expires_at.isoformat() if campaign.expires_at else None,
            },
            decided_at=current_now,
        )
    )
    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        actor_user_id=actor_user_id,
        event_type="campaign.auto_send_authorized",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary=f"Authorized automatic sending (daily_limit={campaign.auto_send_daily_limit})",
    )
    # Backfill: drafts created before authorization stay stuck at needs_approval otherwise.
    await promote_pending_for_auto_send(db, campaign, now=current_now)
    await db.flush()
    return campaign


async def promote_pending_for_auto_send(
    db: AsyncSession,
    campaign: OutreachCampaign,
    *,
    now: datetime | None = None,
) -> list[int]:
    """Promote eligible needs_approval drafts to approved automatic sends.

    Mirrors revoke_auto_send (which demotes approved automatic messages). Eligibility
    matches referral discovery: empty/null warnings, sender assigned, and tailored PDF
    ready when the campaign requires it.
    """
    if not campaign.auto_send_authorized or campaign.auto_send_revoked_at is not None:
        return []
    if campaign.sending_mode not in ("authorized_automatic", "both"):
        return []

    current_now = ensure_utc(now) or utcnow()
    pending = (
        await db.execute(
            select(OutreachMessage).where(
                OutreachMessage.campaign_id == campaign.id,
                OutreachMessage.status == "needs_approval",
                OutreachMessage.email_account_id.is_not(None),
            )
        )
    ).scalars().all()

    promoted_ids: list[int] = []
    for msg in pending:
        warnings = [w for w in (msg.warnings_json or []) if w]
        pdf_warning = any("pdf not ready" in str(w).lower() for w in warnings)
        other_warnings = [
            w for w in warnings if "pdf not ready" not in str(w).lower()
        ]
        if other_warnings:
            continue
        if campaign.attach_tailored_pdf and not msg.tailoring_run_id:
            job_id = msg.job_posting_id
            run_id = None
            if job_id is not None:
                run_id = (
                    await db.execute(
                        select(TailoringRunModel.id)
                        .where(
                            TailoringRunModel.owner_id == campaign.owner_id,
                            TailoringRunModel.job_posting_id == job_id,
                            TailoringRunModel.run_status == "completed",
                        )
                        .order_by(
                            desc(TailoringRunModel.pdf_ready),
                            desc(TailoringRunModel.started_at),
                        )
                        .limit(1)
                    )
                ).scalar_one_or_none()
            if not run_id:
                continue
            msg.tailoring_run_id = run_id
        elif pdf_warning and not msg.tailoring_run_id:
            continue
        msg.status = "approved"
        msg.execution_mode = "authorized_automatic"
        msg.approved_at = current_now
        msg.payload_hash = compute_payload_hash(msg.subject, msg.body_text)
        promoted_ids.append(msg.id)

    if promoted_ids:
        await record_audit(
            db,
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            event_type="campaign.auto_send_backfill_approved",
            entity_type="outreach_campaign",
            entity_id=campaign.id,
            summary=f"Promoted {len(promoted_ids)} pending drafts after auto-send authorization",
        )
    await db.flush()
    return promoted_ids


async def revoke_auto_send(
    db: AsyncSession,
    campaign: OutreachCampaign,
    *,
    actor_user_id: int,
    reason: str = "User revoked automatic sending",
    now: datetime | None = None,
) -> OutreachCampaign:
    current_now = ensure_utc(now) or utcnow()
    campaign.auto_send_authorized = False
    campaign.auto_send_revoked_at = current_now

    # Downgrade any unsent automatic messages waiting in queue back to needs_approval
    queued_auto = (
        await db.execute(
            select(OutreachMessage).where(
                OutreachMessage.campaign_id == campaign.id,
                OutreachMessage.execution_mode == "authorized_automatic",
                OutreachMessage.status.in_(("approved", "queued")),
            )
        )
    ).scalars().all()
    for m in queued_auto:
        m.execution_mode = "manual_approval"
        m.status = "needs_approval"

    db.add(
        OutreachApproval(
            owner_id=campaign.owner_id,
            campaign_id=campaign.id,
            target_type="auto_send_authorization",
            target_id=campaign.id,
            approver_id=actor_user_id,
            decision="revoked",
            decision_reason=reason,
            decided_at=current_now,
        )
    )
    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        actor_user_id=actor_user_id,
        event_type="campaign.auto_send_revoked",
        entity_type="outreach_campaign",
        entity_id=campaign.id,
        summary="Revoked automatic sending authorization",
    )
    await db.flush()
    return campaign


async def approve_message(
    db: AsyncSession,
    message: OutreachMessage,
    *,
    actor_user_id: int,
    reason: str = "",
    now: datetime | None = None,
) -> OutreachMessage:
    current_now = ensure_utc(now) or utcnow()
    if message.status in ("sent", "sending", "cancelled"):
        raise ValueError(f"Cannot approve message in status '{message.status}'")
    payload_hash = compute_payload_hash(message.subject, message.body_text)
    message.payload_hash = payload_hash
    message.approved_by_id = actor_user_id
    message.approved_at = current_now
    message.status = "approved"
    message.execution_mode = "manual_approval"

    db.add(
        OutreachApproval(
            owner_id=message.owner_id,
            campaign_id=message.campaign_id,
            target_type="message",
            target_id=message.id,
            approver_id=actor_user_id,
            decision="approved",
            decision_reason=reason or None,
            payload_hash=payload_hash,
            decided_at=current_now,
        )
    )
    await record_audit(
        db,
        owner_id=message.owner_id,
        campaign_id=message.campaign_id,
        actor_user_id=actor_user_id,
        event_type="message.approved",
        entity_type="outreach_message",
        entity_id=message.id,
        summary=f"Approved message #{message.id}",
    )
    await db.flush()
    return message


async def reject_message(
    db: AsyncSession,
    message: OutreachMessage,
    *,
    actor_user_id: int,
    reason: str = "",
    now: datetime | None = None,
) -> OutreachMessage:
    current_now = ensure_utc(now) or utcnow()
    if message.status in ("sent", "sending"):
        raise ValueError("Cannot reject an already sent message")
    message.status = "cancelled"
    message.error_message = reason or "Rejected by reviewer"
    db.add(
        OutreachApproval(
            owner_id=message.owner_id,
            campaign_id=message.campaign_id,
            target_type="message",
            target_id=message.id,
            approver_id=actor_user_id,
            decision="rejected",
            decision_reason=reason or None,
            decided_at=current_now,
        )
    )
    await record_audit(
        db,
        owner_id=message.owner_id,
        campaign_id=message.campaign_id,
        actor_user_id=actor_user_id,
        event_type="message.rejected",
        entity_type="outreach_message",
        entity_id=message.id,
        summary=f"Rejected message #{message.id}",
    )
    await db.flush()
    return message
