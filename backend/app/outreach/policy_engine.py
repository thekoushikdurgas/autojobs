"""Deterministic Outreach policy, eligibility, deduplication, cooldown, and quota engine."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.mail.models import EmailAccount
from app.models.base import ensure_utc, utcnow
from app.models.job import JobPosting
from app.outreach.contact_service import is_email_suppressed
from app.outreach.models import (
    Contact,
    OutreachCampaign,
    OutreachMessage,
    OutreachRecipient,
    ReferralCampaignJobMatch,
)

OUTREACH_CAMPAIGN_NOT_ACTIVE = "OUTREACH_CAMPAIGN_NOT_ACTIVE"
OUTREACH_CAMPAIGN_EXPIRED = "OUTREACH_CAMPAIGN_EXPIRED"
OUTREACH_AUTHORIZATION_REQUIRED = "OUTREACH_AUTHORIZATION_REQUIRED"
OUTREACH_RECIPIENT_SUPPRESSED = "OUTREACH_RECIPIENT_SUPPRESSED"
OUTREACH_RECIPIENT_INELIGIBLE = "OUTREACH_RECIPIENT_INELIGIBLE"
OUTREACH_DUPLICATE_PREVENTED = "OUTREACH_DUPLICATE_PREVENTED"
OUTREACH_COOLDOWN_ACTIVE = "OUTREACH_COOLDOWN_ACTIVE"
OUTREACH_JOB_NOT_ACTIVE = "OUTREACH_JOB_NOT_ACTIVE"
OUTREACH_JOB_TOO_OLD = "OUTREACH_JOB_TOO_OLD"
OUTREACH_MATCH_BELOW_THRESHOLD = "OUTREACH_MATCH_BELOW_THRESHOLD"
OUTREACH_SENDER_UNAVAILABLE = "OUTREACH_SENDER_UNAVAILABLE"
OUTREACH_PROVIDER_QUOTA = "OUTREACH_PROVIDER_QUOTA"

# Short-lived gates: message should retry later, not die as permanent blocked.
# Cooldown is multi-week — keep those as blocked (not rapid retry).
TRANSIENT_POLICY_CODES = frozenset(
    {
        OUTREACH_PROVIDER_QUOTA,
        OUTREACH_SENDER_UNAVAILABLE,
    }
)


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    code: str | None = None
    reason: str | None = None
    email_account: EmailAccount | None = None


def compute_payload_hash(subject: str, body_text: str) -> str:
    seed = f"{subject.strip()}\n---\n{body_text.strip()}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


async def resolve_sender_account(
    db: AsyncSession,
    *,
    owner_id: int,
    preferred_account_id: int | None,
    allowed_account_ids: list[int] | None = None,
    now: datetime | None = None,
) -> EmailAccount | None:
    if preferred_account_id is not None:
        acct = await db.get(EmailAccount, preferred_account_id)
        if acct is not None and acct.owner_id == owner_id and acct.status == "active":
            return acct

    stmt = select(EmailAccount).where(
        EmailAccount.owner_id == owner_id,
        EmailAccount.status == "active",
    )
    scoped = stmt
    if allowed_account_ids:
        scoped = stmt.where(EmailAccount.id.in_(allowed_account_ids))
    candidates = list(
        (await db.execute(scoped.order_by(EmailAccount.id.asc()))).scalars().all()
    )
    # Dedicated mailbox auth_error should not freeze the whole campaign.
    if not candidates and allowed_account_ids:
        candidates = list(
            (await db.execute(stmt.order_by(EmailAccount.id.asc()))).scalars().all()
        )
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    current_now = ensure_utc(now) or utcnow()
    since_24h = current_now - timedelta(hours=24)
    cand_ids = [c.id for c in candidates]
    load_stmt = (
        select(OutreachMessage.email_account_id, func.count(OutreachMessage.id))
        .where(
            OutreachMessage.email_account_id.in_(cand_ids),
            or_(
                and_(
                    OutreachMessage.status.in_(("sending", "sent")),
                    OutreachMessage.sent_at >= since_24h,
                ),
                and_(
                    OutreachMessage.status.in_(
                        ("needs_approval", "approved", "queued")
                    ),
                    OutreachMessage.created_at >= since_24h,
                ),
            ),
        )
        .group_by(OutreachMessage.email_account_id)
    )
    load_by_acct = {
        int(aid): int(cnt)
        for aid, cnt in (await db.execute(load_stmt)).all()
        if aid is not None
    }
    under_limit = [
        c for c in candidates if load_by_acct.get(c.id, 0) < c.daily_send_limit
    ]
    pool = under_limit if under_limit else candidates
    return min(pool, key=lambda c: (load_by_acct.get(c.id, 0), c.id))


class OutreachPolicyEngine:
    """Authoritative deterministic gate executed at draft validation and immediately before send."""

    async def evaluate_send(
        self,
        db: AsyncSession,
        *,
        campaign: OutreachCampaign,
        recipient: OutreachRecipient,
        contact: Contact,
        job: JobPosting | None = None,
        sequence_step: int = 0,
        execution_mode: str | None = None,
        message: OutreachMessage | None = None,
        require_send_auth: bool = True,
        now: datetime | None = None,
    ) -> PolicyDecision:
        current_now = ensure_utc(now) or utcnow()
        mode = execution_mode or campaign.sending_mode

        # 1. Ownership isolation
        if campaign.owner_id != recipient.owner_id or campaign.owner_id != contact.owner_id:
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_RECIPIENT_INELIGIBLE,
                reason="Ownership mismatch between campaign, recipient, and contact",
            )

        # 2. Campaign active & fixed expiry
        if campaign.status != "active":
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_CAMPAIGN_NOT_ACTIVE,
                reason=f"Campaign status is '{campaign.status}', expected 'active'",
            )
        exp = ensure_utc(campaign.expires_at)
        if exp is not None and current_now >= exp:
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_CAMPAIGN_EXPIRED,
                reason="Campaign has reached its fixed 30-day expiration",
            )

        # 3. Sender account health, pool load-balancing & ownership
        pinned_id = (
            (message.email_account_id if message else None)
            or recipient.sender_email_account_id
        )
        allowed_ids = [
            int(x)
            for x in (getattr(campaign, "sender_account_ids_json", None) or [])
            if int(x) > 0
        ]
        if (
            pinned_id is None
            and not allowed_ids
            and campaign.sender_email_account_id is not None
        ):
            pinned_id = campaign.sender_email_account_id
        sender_acct = await resolve_sender_account(
            db,
            owner_id=campaign.owner_id,
            preferred_account_id=pinned_id,
            allowed_account_ids=allowed_ids or None,
            now=current_now,
        )
        if sender_acct is None:
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_SENDER_UNAVAILABLE,
                reason="No active connected Gmail account is available for this user",
            )

        # 4. Daily per-account & campaign send limits
        since_24h = current_now - timedelta(hours=24)
        acct_sent_24h = int(
            (
                await db.execute(
                    select(func.count(OutreachMessage.id)).where(
                        OutreachMessage.email_account_id == sender_acct.id,
                        OutreachMessage.status.in_(("sent", "sending")),
                        OutreachMessage.sent_at >= since_24h,
                    )
                )
            ).scalar()
            or 0
        )
        if acct_sent_24h >= sender_acct.daily_send_limit:
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_PROVIDER_QUOTA,
                reason=f"Daily sending limit ({sender_acct.daily_send_limit}) reached for {sender_acct.email_address}",
            )

        # 5. Contact eligibility & status
        if contact.eligibility_status != "verified":
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_RECIPIENT_INELIGIBLE,
                reason=f"Contact eligibility is '{contact.eligibility_status}' (must be verified)",
            )
        if contact.relationship_label == "do_not_contact":
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_RECIPIENT_SUPPRESSED,
                reason="Contact is marked do_not_contact",
            )
        if recipient.status in ("excluded", "suppressed", "stopped"):
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_RECIPIENT_INELIGIBLE,
                reason=f"Recipient status is '{recipient.status}'",
            )

        # 6. Global user suppression
        sup = await is_email_suppressed(
            db, owner_id=campaign.owner_id, normalized_email=recipient.normalized_email
        )
        if sup is not None:
            return PolicyDecision(
                allowed=False,
                code=OUTREACH_RECIPIENT_SUPPRESSED,
                reason=f"Recipient email is suppressed ({sup.reason})",
            )

        # 7. Cross-account duplicate prevention & per-recipient cooldown for initial outreach
        if sequence_step == 0:
            active_msg_states = ("sending", "sent", "queued")
            dup_stmt = (
                select(OutreachMessage.id)
                .join(OutreachRecipient, OutreachMessage.recipient_id == OutreachRecipient.id)
                .join(OutreachCampaign, OutreachMessage.campaign_id == OutreachCampaign.id)
                .where(
                    OutreachMessage.owner_id == campaign.owner_id,
                    OutreachCampaign.campaign_type == campaign.campaign_type,
                    OutreachRecipient.normalized_email == recipient.normalized_email,
                    OutreachMessage.sequence_step == 0,
                    OutreachMessage.status.in_(active_msg_states),
                )
            )
            if message is not None:
                dup_stmt = dup_stmt.where(OutreachMessage.id != message.id)
            if recipient.selected_job_id is not None:
                dup_stmt_job = dup_stmt.where(
                    OutreachMessage.job_posting_id == recipient.selected_job_id
                )
                if (await db.execute(dup_stmt_job.limit(1))).scalar_one_or_none() is not None:
                    return PolicyDecision(
                        allowed=False,
                        code=OUTREACH_DUPLICATE_PREVENTED,
                        reason="Initial outreach already sent/queued for this recipient and job",
                    )

            cooldown_days = max(0, int(campaign.recipient_cooldown_days))
            if cooldown_days > 0:
                cooldown_cutoff = current_now - timedelta(days=cooldown_days)
                cool_stmt = (
                    select(OutreachMessage.id)
                    .join(OutreachRecipient, OutreachMessage.recipient_id == OutreachRecipient.id)
                    .where(
                        OutreachMessage.owner_id == campaign.owner_id,
                        OutreachRecipient.normalized_email == recipient.normalized_email,
                        OutreachMessage.sequence_step == 0,
                        OutreachMessage.status.in_(("sending", "sent")),
                        OutreachMessage.sent_at >= cooldown_cutoff,
                    )
                )
                if message is not None:
                    cool_stmt = cool_stmt.where(OutreachMessage.id != message.id)
                if (await db.execute(cool_stmt.limit(1))).scalar_one_or_none() is not None:
                    return PolicyDecision(
                        allowed=False,
                        code=OUTREACH_COOLDOWN_ACTIVE,
                        reason=f"Recipient contacted within {cooldown_days}-day cooldown window",
                    )

        # 8. Job referral eligibility checks
        target_job = job
        if target_job is None and recipient.selected_job_id is not None:
            target_job = await db.get(JobPosting, recipient.selected_job_id)

        if campaign.campaign_type == "job_referral" and recipient.selected_job_id is not None:
            if target_job is None or target_job.status != "open":
                return PolicyDecision(
                    allowed=False,
                    code=OUTREACH_JOB_NOT_ACTIVE,
                    reason="Target job posting is closed or unavailable",
                )
            posted_at = ensure_utc(target_job.source_published_at or target_job.first_seen_at)
            age_cutoff = current_now - timedelta(days=campaign.max_job_age_days)
            if posted_at is None or posted_at < age_cutoff:
                return PolicyDecision(
                    allowed=False,
                    code=OUTREACH_JOB_TOO_OLD,
                    reason=f"Target job exceeds {campaign.max_job_age_days}-day age window",
                )
            jm = (
                await db.execute(
                    select(ReferralCampaignJobMatch).where(
                        ReferralCampaignJobMatch.campaign_id == campaign.id,
                        ReferralCampaignJobMatch.job_posting_id == target_job.id,
                    )
                )
            ).scalar_one_or_none()
            if jm is None or jm.match_score < campaign.minimum_match_score:
                return PolicyDecision(
                    allowed=False,
                    code=OUTREACH_MATCH_BELOW_THRESHOLD,
                    reason=f"Resume match score is below {campaign.minimum_match_score:.1f}%",
                )

        # 9. Explicit sending mode & authorization check (for actual delivery)
        if require_send_auth:
            if mode == "manual_approval":
                if message is None or message.approved_by_id is None:
                    return PolicyDecision(
                        allowed=False,
                        code=OUTREACH_AUTHORIZATION_REQUIRED,
                        reason="Manual approval is required before sending",
                    )
                expected_hash = compute_payload_hash(message.subject, message.body_text)
                if message.payload_hash != expected_hash:
                    return PolicyDecision(
                        allowed=False,
                        code=OUTREACH_AUTHORIZATION_REQUIRED,
                        reason="Message content changed after approval; re-approval required",
                    )
            elif mode == "authorized_automatic":
                if (
                    campaign.sending_mode not in ("authorized_automatic", "both")
                    or not campaign.auto_send_authorized
                    or campaign.auto_send_revoked_at is not None
                ):
                    return PolicyDecision(
                        allowed=False,
                        code=OUTREACH_AUTHORIZATION_REQUIRED,
                        reason="Explicit automatic-sending authorization is not active",
                    )
                camp_sent_24h = int(
                    (
                        await db.execute(
                            select(func.count(OutreachMessage.id)).where(
                                OutreachMessage.campaign_id == campaign.id,
                                OutreachMessage.execution_mode == "authorized_automatic",
                                OutreachMessage.status.in_(("sent", "sending")),
                                OutreachMessage.sent_at >= since_24h,
                            )
                        )
                    ).scalar()
                    or 0
                )
                if camp_sent_24h >= campaign.auto_send_daily_limit:
                    return PolicyDecision(
                        allowed=False,
                        code=OUTREACH_PROVIDER_QUOTA,
                        reason=f"Campaign automatic daily limit ({campaign.auto_send_daily_limit}) reached",
                    )
            else:
                return PolicyDecision(
                    allowed=False,
                    code=OUTREACH_AUTHORIZATION_REQUIRED,
                    reason=f"Unsupported execution_mode: {mode}",
                )

        return PolicyDecision(allowed=True, email_account=sender_acct)
