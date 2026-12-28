"""FastAPI endpoints for contacts, suppressions, campaigns, approvals, follow-ups, and analytics."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.config import settings as env_settings
from app.database import get_db
from app.mail.adapters import MailProviderAdapter
from app.mail.api import get_mail_adapter
from app.mail.models import EmailAccount, EmailJobAssociation, EmailMessage
from app.models.auth import User
from app.models.base import utcnow
from app.models.company import Company
from app.models.matching import ResumeProfile
from app.outreach.campaign_service import (
    activate_campaign,
    approve_message,
    authorize_auto_send,
    cancel_campaign,
    create_campaign,
    pause_campaign,
    record_audit,
    reject_message,
    resume_campaign,
    revoke_auto_send,
)
from app.outreach.contact_service import (
    add_suppression,
    get_contact_timeline,
    import_contacts_csv,
    promote_contact,
    reject_contact,
    revoke_suppression,
    upsert_contact,
)
from app.outreach.delivery_service import deliver_outreach_message
from app.outreach.followup_engine import cancel_pending_followups, process_due_followups
from app.outreach.models import (
    Contact,
    ContactEmail,
    OutreachAuditLog,
    OutreachCampaign,
    OutreachCampaignCompany,
    OutreachCampaignRun,
    OutreachFollowup,
    OutreachMessage,
    OutreachOutcome,
    OutreachRecipient,
    OutreachSuppression,
    ReferralCampaignJobMatch,
)
from app.outreach.opensearch_service import (
    OpenSearchError,
    fetch_priority_contacts,
    get_autojobs_company_opensearch_counts,
    get_opensearch_sequence_detail,
    get_opensearch_status,
    import_opensearch_contacts_for_user,
    search_opensearch_companies,
    search_opensearch_contacts,
    search_opensearch_sequences,
    search_opensearch_templates,
    sync_tracked_company_contacts,
)
from app.outreach.personalizer import _render_html_from_text, generate_personalized_draft
from app.outreach.policy_engine import OutreachPolicyEngine, compute_payload_hash
from app.outreach.referral_engine import run_referral_discovery
from app.outreach.schemas import (
    ApproveBatchRequest,
    AuthorizeAutoSendRequest,
    CampaignCreate,
    CampaignPatch,
    CampaignReplyResponse,
    CampaignResponse,
    ContactBulkDecisionRequest,
    ContactBulkRequest,
    ContactCreate,
    ContactEmailResponse,
    ContactEvidenceResponse,
    ContactPatch,
    ContactPromoteRequest,
    ContactResponse,
    ContactTimelineResponse,
    GenerateMessagesRequest,
    MessageDecisionRequest,
    OpenSearchCompanySyncRequest,
    OpenSearchImportRequest,
    OutreachAuditLogResponse,
    OutreachCampaignRunResponse,
    OutreachFollowupListResponse,
    OutreachFollowupResponse,
    OutreachMessagePatch,
    OutreachMessageResponse,
    OutreachOutcomeCreate,
    OutreachOutcomeResponse,
    OutreachRecipientResponse,
    ReferralJobMatchResponse,
    SendBatchRequest,
    SuppressionCreate,
    SuppressionResponse,
)

router = APIRouter(prefix="/api/v1/outreach", tags=["outreach"])
logger = logging.getLogger(__name__)


def _try_enqueue_outreach_deliveries(message_ids: list[int]) -> int:
    if env_settings.APP_ENV == "test" or not message_ids:
        return 0
    try:
        from app.workers.outreach_tasks import deliver_outreach_message_task

        for mid in message_ids:
            deliver_outreach_message_task.delay(int(mid))
        return len(message_ids)
    except Exception as exc:
        logger.debug("Skipping outreach delivery enqueue: %s", exc)
        return 0


async def _get_owned_campaign(
    db: AsyncSession, campaign_id: int, owner_id: int
) -> OutreachCampaign:
    camp = (
        await db.execute(
            select(OutreachCampaign)
            .options(selectinload(OutreachCampaign.companies))
            .where(
                OutreachCampaign.id == campaign_id,
                OutreachCampaign.owner_id == owner_id,
            )
        )
    ).scalar_one_or_none()
    if camp is None:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return camp


async def _get_owned_contact(
    db: AsyncSession, contact_id: int, owner_id: int
) -> Contact:
    contact = (
        await db.execute(
            select(Contact)
            .options(selectinload(Contact.emails))
            .where(Contact.id == contact_id, Contact.owner_id == owner_id)
        )
    ).scalar_one_or_none()
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact


async def _get_owned_message(
    db: AsyncSession, message_id: int, owner_id: int
) -> OutreachMessage:
    msg = (
        await db.execute(
            select(OutreachMessage).where(
                OutreachMessage.id == message_id,
                OutreachMessage.owner_id == owner_id,
            )
        )
    ).scalar_one_or_none()
    if msg is None:
        raise HTTPException(status_code=404, detail="Outreach message not found")
    return msg


def _contact_to_response(
    c: Contact,
    company_names: dict[int, str],
    suppressed_emails: set[str],
) -> ContactResponse:
    emails = [
        ContactEmailResponse(
            id=ce.id,
            email=ce.email,
            normalized_email=ce.normalized_email,
            is_primary=ce.is_primary,
            verification_status=ce.verification_status,
            verified_at=ce.verified_at,
        )
        for ce in c.emails
    ]
    is_sup = any(ce.normalized_email in suppressed_emails for ce in c.emails)
    return ContactResponse(
        id=c.id,
        owner_id=c.owner_id,
        company_id=c.company_id,
        company_name=company_names.get(c.company_id) if c.company_id else None,
        full_name=c.full_name,
        first_name=c.first_name,
        job_title=c.job_title,
        department=c.department,
        linkedin_url=c.linkedin_url,
        source=c.source,
        eligibility_status=c.eligibility_status,
        relationship_label=c.relationship_label,
        notes=c.notes,
        last_contacted_at=c.last_contacted_at,
        emails=emails,
        is_suppressed=is_sup,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


async def _build_campaign_responses(
    db: AsyncSession, campaigns: list[OutreachCampaign]
) -> list[CampaignResponse]:
    if not campaigns:
        return []
    camp_ids = [c.id for c in campaigns]
    cids = {cc.company_id for c in campaigns for cc in c.companies}
    company_names: dict[int, str] = {}
    if cids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(cids)))
        ).all():
            company_names[cid] = cname

    rec_counts = dict(
        (
            await db.execute(
                select(OutreachRecipient.campaign_id, func.count(OutreachRecipient.id))
                .where(OutreachRecipient.campaign_id.in_(camp_ids))
                .group_by(OutreachRecipient.campaign_id)
            )
        ).all()
    )
    replied_counts = dict(
        (
            await db.execute(
                select(OutreachRecipient.campaign_id, func.count(OutreachRecipient.id))
                .where(
                    OutreachRecipient.campaign_id.in_(camp_ids),
                    OutreachRecipient.reply_received_at.isnot(None),
                )
                .group_by(OutreachRecipient.campaign_id)
            )
        ).all()
    )
    pending_counts = dict(
        (
            await db.execute(
                select(OutreachMessage.campaign_id, func.count(OutreachMessage.id))
                .where(
                    OutreachMessage.campaign_id.in_(camp_ids),
                    OutreachMessage.status == "needs_approval",
                )
                .group_by(OutreachMessage.campaign_id)
            )
        ).all()
    )
    sent_counts = dict(
        (
            await db.execute(
                select(OutreachMessage.campaign_id, func.count(OutreachMessage.id))
                .where(
                    OutreachMessage.campaign_id.in_(camp_ids),
                    OutreachMessage.status == "sent",
                )
                .group_by(OutreachMessage.campaign_id)
            )
        ).all()
    )
    approved_counts = dict(
        (
            await db.execute(
                select(OutreachMessage.campaign_id, func.count(OutreachMessage.id))
                .where(
                    OutreachMessage.campaign_id.in_(camp_ids),
                    OutreachMessage.status.in_(("approved", "queued", "retry_pending")),
                )
                .group_by(OutreachMessage.campaign_id)
            )
        ).all()
    )
    resume_ids = {c.resume_profile_id for c in campaigns if c.resume_profile_id is not None}
    resume_filenames: dict[int, str | None] = {}
    if resume_ids:
        for rid, fname in (
            await db.execute(
                select(ResumeProfile.id, ResumeProfile.filename).where(
                    ResumeProfile.id.in_(resume_ids)
                )
            )
        ).all():
            resume_filenames[int(rid)] = fname
    owner_ids = {c.owner_id for c in campaigns}
    acct_emails = {
        int(aid): str(addr)
        for aid, addr in (
            await db.execute(
                select(EmailAccount.id, EmailAccount.email_address).where(
                    EmailAccount.owner_id.in_(owner_ids)
                )
            )
        ).all()
    }

    out: list[CampaignResponse] = []
    for c in campaigns:
        comp_ids = [cc.company_id for cc in c.companies]
        raw_sids = list(getattr(c, "sender_account_ids_json", None) or [])
        sids = list(
            dict.fromkeys(
                [int(x) for x in raw_sids if int(x) > 0]
                or ([c.sender_email_account_id] if c.sender_email_account_id else [])
            )
        )
        out.append(
            CampaignResponse(
                id=c.id,
                campaign_code=f"CMP-{c.id}",
                owner_id=c.owner_id,
                name=c.name,
                campaign_type=c.campaign_type,
                objective=c.objective,
                description=c.description,
                status=c.status,
                sending_mode=c.sending_mode,
                sender_email_account_id=c.sender_email_account_id,
                sender_email_account_ids=sids,
                sender_account_emails=[
                    acct_emails[sid] for sid in sids if sid in acct_emails
                ],
                resume_profile_id=c.resume_profile_id,
                attached_resume_filename=(
                    resume_filenames.get(c.resume_profile_id)
                    if c.resume_profile_id is not None
                    else None
                ),
                attach_tailored_pdf=c.attach_tailored_pdf,
                timezone=c.timezone,
                minimum_match_score=c.minimum_match_score,
                maximum_match_score=c.maximum_match_score,
                max_job_age_days=c.max_job_age_days,
                weekly_interval_days=c.weekly_interval_days,
                campaign_lifetime_days=c.campaign_lifetime_days,
                recipient_cooldown_days=c.recipient_cooldown_days,
                location_scope=c.location_scope,
                target_all_matching_companies=c.target_all_matching_companies,
                followup_policy_json=c.followup_policy_json or {},
                started_at=c.started_at,
                expires_at=c.expires_at,
                completed_at=c.completed_at,
                last_discovery_at=c.last_discovery_at,
                next_discovery_at=c.next_discovery_at,
                auto_send_authorized=c.auto_send_authorized,
                auto_send_authorized_at=c.auto_send_authorized_at,
                auto_send_revoked_at=c.auto_send_revoked_at,
                auto_send_daily_limit=c.auto_send_daily_limit,
                company_ids=comp_ids,
                company_names=[company_names[cid] for cid in comp_ids if cid in company_names],
                recipient_count=int(rec_counts.get(c.id, 0)),
                discovered_count=int(rec_counts.get(c.id, 0)),
                pending_approval_count=int(pending_counts.get(c.id, 0)),
                approved_count=int(approved_counts.get(c.id, 0)),
                sent_count=int(sent_counts.get(c.id, 0)),
                replied_count=int(replied_counts.get(c.id, 0)),
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
        )
    return out


# ---------------- Overview ----------------


@router.get("/overview")
async def outreach_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    counts = (
        await db.execute(
            select(
                select(func.count(EmailAccount.id))
                .where(
                    EmailAccount.owner_id == user.id,
                    EmailAccount.status == "active",
                )
                .scalar_subquery()
                .label("active_accounts"),
                select(func.count(OutreachCampaign.id))
                .where(
                    OutreachCampaign.owner_id == user.id,
                    OutreachCampaign.status == "active",
                )
                .scalar_subquery()
                .label("active_campaigns"),
                select(func.count(OutreachMessage.id))
                .where(
                    OutreachMessage.owner_id == user.id,
                    OutreachMessage.status == "needs_approval",
                )
                .scalar_subquery()
                .label("pending_approvals"),
                select(func.count(Contact.id))
                .where(
                    Contact.owner_id == user.id,
                    Contact.eligibility_status == "pending_review",
                )
                .scalar_subquery()
                .label("pending_review_contacts"),
                select(func.count(Contact.id))
                .where(
                    Contact.owner_id == user.id,
                    Contact.eligibility_status == "verified",
                )
                .scalar_subquery()
                .label("verified_contacts"),
                select(func.count(OutreachMessage.id))
                .where(
                    OutreachMessage.owner_id == user.id,
                    OutreachMessage.status == "sent",
                )
                .scalar_subquery()
                .label("sent_messages"),
                select(func.count(OutreachRecipient.id))
                .where(
                    OutreachRecipient.owner_id == user.id,
                    OutreachRecipient.reply_received_at.isnot(None),
                )
                .scalar_subquery()
                .label("replies_received"),
                select(func.count(OutreachFollowup.id))
                .where(
                    OutreachFollowup.owner_id == user.id,
                    OutreachFollowup.status.in_(("planned", "due", "needs_approval")),
                )
                .scalar_subquery()
                .label("due_followups"),
                select(func.count(OutreachOutcome.id))
                .where(
                    OutreachOutcome.owner_id == user.id,
                    OutreachOutcome.outcome_type.in_(("referral_offered", "referral_submitted")),
                )
                .scalar_subquery()
                .label("referrals_recorded"),
                select(func.count(EmailJobAssociation.id))
                .where(
                    EmailJobAssociation.owner_id == user.id,
                    EmailJobAssociation.review_status == "pending_review",
                )
                .scalar_subquery()
                .label("ambiguous_email_links"),
            )
        )
    ).one()

    active_accounts = int(counts.active_accounts or 0)
    active_campaigns = int(counts.active_campaigns or 0)
    pending_approvals = int(counts.pending_approvals or 0)
    pending_review_contacts = int(counts.pending_review_contacts or 0)
    verified_contacts = int(counts.verified_contacts or 0)
    sent_messages = int(counts.sent_messages or 0)
    replies_received = int(counts.replies_received or 0)
    due_followups = int(counts.due_followups or 0)
    referrals_recorded = int(counts.referrals_recorded or 0)
    ambiguous_email_links = int(counts.ambiguous_email_links or 0)

    recent_audit = (
        (
            await db.execute(
                select(OutreachAuditLog)
                .where(OutreachAuditLog.owner_id == user.id)
                .order_by(desc(OutreachAuditLog.id))
                .limit(12)
            )
        )
        .scalars()
        .all()
    )

    return {
        "active_email_accounts": active_accounts,
        "active_campaigns": active_campaigns,
        "pending_approvals": pending_approvals,
        "pending_review_contacts": pending_review_contacts,
        "verified_contacts": verified_contacts,
        "sent_messages": sent_messages,
        "replies_received": replies_received,
        "due_followups": due_followups,
        "referrals_recorded": referrals_recorded,
        "ambiguous_email_links": ambiguous_email_links,
        "recent_audit": [
            {
                "id": a.id,
                "campaign_id": a.campaign_id,
                "event_type": a.event_type,
                "summary": a.summary,
                "created_at": a.created_at,
            }
            for a in recent_audit
        ],
    }


# ---------------- Contacts & Suppressions ----------------


@router.get("/contacts/counts")
async def get_contact_counts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    rows = (
        await db.execute(
            select(Contact.eligibility_status, func.count(Contact.id))
            .where(Contact.owner_id == user.id)
            .group_by(Contact.eligibility_status)
        )
    ).all()
    by_status = {str(k): int(v) for k, v in rows}
    sup_count = int(
        (
            await db.execute(
                select(func.count(OutreachSuppression.id)).where(
                    OutreachSuppression.owner_id == user.id
                )
            )
        ).scalar()
        or 0
    )
    total = sum(by_status.values())
    return {
        "total": total,
        "verified": by_status.get("verified", 0),
        "pending_review": by_status.get("pending_review", 0),
        "rejected": by_status.get("rejected", 0),
        "suppressed": sup_count,
    }


@router.get("/contacts", response_model=list[ContactResponse])
async def list_contacts(
    company_id: int | None = None,
    eligibility_status: str | None = None,
    source: str | None = None,
    q: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ContactResponse]:
    stmt = (
        select(Contact)
        .options(selectinload(Contact.emails))
        .where(Contact.owner_id == user.id)
    )
    if company_id is not None:
        stmt = stmt.where(Contact.company_id == company_id)
    if eligibility_status:
        stmt = stmt.where(Contact.eligibility_status == eligibility_status)
    if source:
        stmt = stmt.where(Contact.source == source)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        email_subq = select(ContactEmail.contact_id).where(
            ContactEmail.owner_id == user.id,
            ContactEmail.normalized_email.ilike(needle),
        )
        stmt = stmt.where(
            or_(
                Contact.full_name.ilike(needle),
                Contact.job_title.ilike(needle),
                Contact.id.in_(email_subq),
            )
        )
    stmt = stmt.order_by(desc(Contact.id)).offset(offset).limit(limit)
    contacts = (await db.execute(stmt)).scalars().unique().all()

    cids = {c.company_id for c in contacts if c.company_id is not None}
    company_names: dict[int, str] = {}
    if cids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(cids)))
        ).all():
            company_names[cid] = cname

    # Only check suppressions for emails on this page (not the full DNC table).
    page_emails = {
        ce.normalized_email for c in contacts for ce in (c.emails or []) if ce.normalized_email
    }
    sup_emails: set[str] = set()
    if page_emails:
        sup_emails = {
            row[0]
            for row in (
                await db.execute(
                    select(OutreachSuppression.normalized_email).where(
                        OutreachSuppression.owner_id == user.id,
                        OutreachSuppression.normalized_email.in_(page_emails),
                    )
                )
            ).all()
            if row[0]
        }
    return [_contact_to_response(c, company_names, sup_emails) for c in contacts]


@router.post("/contacts", response_model=ContactResponse, status_code=201)
async def create_contact_endpoint(
    payload: ContactCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContactResponse:
    if payload.company_id is not None:
        comp = await db.get(Company, payload.company_id)
        if comp is None:
            raise HTTPException(status_code=404, detail="Company not found")
    try:
        contact, _ = await upsert_contact(
            db,
            owner_id=user.id,
            email=str(payload.email),
            full_name=payload.full_name,
            company_id=payload.company_id,
            job_title=payload.job_title,
            department=payload.department,
            linkedin_url=payload.linkedin_url,
            source="user_supplied",
            eligibility_status="verified",
            relationship_label=payload.relationship_label,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await _load_contact_response(db, contact.id, user.id)


async def _load_contact_response(
    db: AsyncSession, contact_id: int, owner_id: int
) -> ContactResponse:
    c = await _get_owned_contact(db, contact_id, owner_id)
    cnames: dict[int, str] = {}
    if c.company_id:
        comp = await db.get(Company, c.company_id)
        if comp:
            cnames[comp.id] = comp.name
    sup_emails = {
        r.normalized_email
        for r in (
            await db.execute(
                select(OutreachSuppression).where(OutreachSuppression.owner_id == owner_id)
            )
        )
        .scalars()
        .all()
    }
    return _contact_to_response(c, cnames, sup_emails)


@router.patch("/contacts/{contact_id}", response_model=ContactResponse)
async def patch_contact_endpoint(
    contact_id: int,
    payload: ContactPatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContactResponse:
    c = await _get_owned_contact(db, contact_id, user.id)
    if payload.full_name is not None:
        c.full_name = payload.full_name.strip()
        c.first_name = (c.full_name.split()[0] if c.full_name else c.first_name)[:120]
    if payload.company_id is not None:
        comp = await db.get(Company, payload.company_id)
        if comp is None:
            raise HTTPException(status_code=404, detail="Company not found")
        c.company_id = payload.company_id
    if payload.job_title is not None:
        c.job_title = payload.job_title.strip() or None
    if payload.department is not None:
        c.department = payload.department.strip() or None
    if payload.linkedin_url is not None:
        c.linkedin_url = payload.linkedin_url.strip() or None
    if payload.relationship_label is not None:
        c.relationship_label = payload.relationship_label
    if payload.notes is not None:
        c.notes = payload.notes
    await db.flush()
    return await _load_contact_response(db, c.id, user.id)


@router.post("/contacts/import")
async def import_contacts_file_endpoint(
    file: UploadFile = File(...),
    default_company_id: int | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    raw = await file.read()
    if len(raw) > env_settings.MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds max allowed size")
    try:
        return await import_contacts_csv(
            db,
            owner_id=user.id,
            raw_bytes=raw,
            filename=file.filename or "contacts.csv",
            default_company_id=default_company_id,
        )
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/contacts/bulk")
async def import_contacts_bulk_endpoint(
    payload: ContactBulkRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    raw_json = json.dumps(
        [item.model_dump(mode="json") for item in payload.contacts]
    ).encode("utf-8")
    try:
        return await import_contacts_csv(
            db,
            owner_id=user.id,
            raw_bytes=raw_json,
            filename="bulk.json",
            default_company_id=payload.default_company_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/contacts/{contact_id}/promote", response_model=ContactResponse)
async def promote_contact_endpoint(
    contact_id: int,
    payload: ContactPromoteRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContactResponse:
    c = await _get_owned_contact(db, contact_id, user.id)
    target_comp_id = payload.company_id if payload else None
    if target_comp_id is not None:
        comp = await db.get(Company, target_comp_id)
        if comp is None:
            raise HTTPException(status_code=404, detail="Company not found")
    await promote_contact(db, c, company_id=target_comp_id)
    return await _load_contact_response(db, c.id, user.id)


@router.post("/contacts/{contact_id}/reject", response_model=ContactResponse)
async def reject_contact_endpoint(
    contact_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContactResponse:
    c = await _get_owned_contact(db, contact_id, user.id)
    await reject_contact(db, c)
    return await _load_contact_response(db, c.id, user.id)


@router.post("/contacts/bulk-decision")
async def bulk_decide_contacts_endpoint(
    payload: ContactBulkDecisionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    from sqlalchemy import func as sa_func
    from sqlalchemy import update

    if payload.company_id is not None:
        comp = await db.get(Company, payload.company_id)
        if comp is None:
            raise HTTPException(status_code=404, detail="Company not found")
    ids = list(dict.fromkeys(payload.contact_ids))
    if not ids:
        return {"updated": 0, "action": payload.action}

    matched_ids = list(
        (
            await db.execute(
                select(Contact.id).where(Contact.owner_id == user.id, Contact.id.in_(ids))
            )
        )
        .scalars()
        .all()
    )
    if not matched_ids:
        return {"updated": 0, "action": payload.action}

    now = utcnow()
    if payload.action == "promote":
        contact_vals: dict[str, Any] = {"eligibility_status": "verified", "updated_at": now}
        if payload.company_id is not None:
            contact_vals["company_id"] = payload.company_id
        await db.execute(
            update(Contact).where(Contact.id.in_(matched_ids)).values(**contact_vals)
        )
        await db.execute(
            update(ContactEmail)
            .where(ContactEmail.contact_id.in_(matched_ids))
            .values(
                verification_status="verified",
                verified_at=sa_func.coalesce(ContactEmail.verified_at, now),
            )
        )
    else:
        await db.execute(
            update(Contact)
            .where(Contact.id.in_(matched_ids))
            .values(eligibility_status="rejected", updated_at=now)
        )

    await db.commit()
    return {"updated": len(matched_ids), "action": payload.action}


@router.get("/contacts/{contact_id}/timeline", response_model=ContactTimelineResponse)
async def contact_timeline_endpoint(
    contact_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ContactTimelineResponse:
    try:
        data = await get_contact_timeline(db, owner_id=user.id, contact_id=contact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Contact not found") from exc

    contact_resp = await _load_contact_response(db, contact_id, user.id)
    evidence = [
        ContactEvidenceResponse(
            id=ev.id,
            evidence_type=ev.evidence_type,
            source_type=ev.source_type,
            source_reference=ev.source_reference,
            summary=ev.summary,
            confidence=ev.confidence,
            observed_at=ev.observed_at,
        )
        for ev in data["contact"].evidence
    ]
    return ContactTimelineResponse(
        contact=contact_resp,
        is_suppressed=data["is_suppressed"],
        evidence=evidence,
        timeline=data["timeline"],
    )


@router.get("/suppressions", response_model=list[SuppressionResponse])
async def list_suppressions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SuppressionResponse]:
    rows = (
        (
            await db.execute(
                select(OutreachSuppression)
                .where(OutreachSuppression.owner_id == user.id)
                .order_by(desc(OutreachSuppression.id))
            )
        )
        .scalars()
        .all()
    )
    return [
        SuppressionResponse(
            id=r.id,
            owner_id=r.owner_id,
            contact_id=r.contact_id,
            normalized_email=r.normalized_email,
            reason=r.reason,
            source=r.source,
            notes=r.notes,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/suppressions", response_model=SuppressionResponse, status_code=201)
async def create_suppression_endpoint(
    payload: SuppressionCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SuppressionResponse:
    try:
        sup = await add_suppression(
            db,
            owner_id=user.id,
            email=str(payload.email),
            reason=payload.reason,
            source="manual",
            notes=payload.notes,
            created_by_id=user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return SuppressionResponse(
        id=sup.id,
        owner_id=sup.owner_id,
        contact_id=sup.contact_id,
        normalized_email=sup.normalized_email,
        reason=sup.reason,
        source=sup.source,
        notes=sup.notes,
        created_at=sup.created_at,
    )


@router.delete("/suppressions/{suppression_id}")
async def delete_suppression_endpoint(
    suppression_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = (
        await db.execute(
            select(OutreachSuppression).where(
                OutreachSuppression.id == suppression_id,
                OutreachSuppression.owner_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Suppression entry not found")
    revoked = await revoke_suppression(db, owner_id=user.id, email=row.normalized_email)
    return {"deleted": revoked, "id": suppression_id}


# ---------------- Campaigns ----------------


@router.get("/campaigns", response_model=list[CampaignResponse])
async def list_campaigns(
    status: str | None = None,
    campaign_type: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CampaignResponse]:
    stmt = (
        select(OutreachCampaign)
        .options(selectinload(OutreachCampaign.companies))
        .where(OutreachCampaign.owner_id == user.id)
    )
    if status:
        stmt = stmt.where(OutreachCampaign.status == status)
    if campaign_type:
        stmt = stmt.where(OutreachCampaign.campaign_type == campaign_type)
    stmt = stmt.order_by(desc(OutreachCampaign.id))
    rows = (await db.execute(stmt)).scalars().all()
    return await _build_campaign_responses(db, list(rows))


@router.post("/campaigns", response_model=CampaignResponse, status_code=201)
async def create_campaign_endpoint(
    payload: CampaignCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    requested_acct_ids = list(
        dict.fromkeys(
            [int(x) for x in payload.sender_email_account_ids if int(x) > 0]
            + (
                [int(payload.sender_email_account_id)]
                if payload.sender_email_account_id is not None
                else []
            )
        )
    )
    if requested_acct_ids:
        owned_ids = set(
            (
                await db.execute(
                    select(EmailAccount.id).where(
                        EmailAccount.owner_id == user.id,
                        EmailAccount.id.in_(requested_acct_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        if len(owned_ids) != len(requested_acct_ids):
            raise HTTPException(status_code=404, detail="Sender email account not found")

    try:
        camp = await create_campaign(
            db,
            owner_id=user.id,
            name=payload.name,
            campaign_type=payload.campaign_type,
            objective=payload.objective,
            description=payload.description,
            sending_mode=payload.sending_mode,
            sender_email_account_id=payload.sender_email_account_id,
            sender_email_account_ids=payload.sender_email_account_ids,
            resume_profile_id=payload.resume_profile_id,
            attach_tailored_pdf=payload.attach_tailored_pdf,
            timezone_name=payload.timezone,
            minimum_match_score=payload.minimum_match_score,
            maximum_match_score=payload.maximum_match_score,
            max_job_age_days=payload.max_job_age_days,
            weekly_interval_days=payload.weekly_interval_days,
            campaign_lifetime_days=payload.campaign_lifetime_days,
            recipient_cooldown_days=payload.recipient_cooldown_days,
            location_scope=payload.location_scope,
            target_all_matching_companies=payload.target_all_matching_companies,
            company_ids=payload.company_ids,
            followup_policy=payload.followup_policy,
            auto_send_daily_limit=payload.auto_send_daily_limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    camp = await _get_owned_campaign(db, camp.id, user.id)
    return (await _build_campaign_responses(db, [camp]))[0]


@router.get("/campaigns/{campaign_id}", response_model=CampaignResponse)
async def get_campaign_endpoint(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    return (await _build_campaign_responses(db, [camp]))[0]


@router.patch("/campaigns/{campaign_id}", response_model=CampaignResponse)
async def patch_campaign_endpoint(
    campaign_id: int,
    payload: CampaignPatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    if payload.sender_email_account_ids is not None:
        clean_sids = list(
            dict.fromkeys(int(x) for x in payload.sender_email_account_ids if int(x) > 0)
        )
        if clean_sids:
            owned_ids = set(
                (
                    await db.execute(
                        select(EmailAccount.id).where(
                            EmailAccount.owner_id == user.id,
                            EmailAccount.id.in_(clean_sids),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if len(owned_ids) != len(clean_sids):
                raise HTTPException(status_code=404, detail="Sender email account not found")
        camp.sender_account_ids_json = clean_sids
        camp.sender_email_account_id = clean_sids[0] if len(clean_sids) == 1 else None
    elif payload.sender_email_account_id is not None:
        acct = (
            await db.execute(
                select(EmailAccount).where(
                    EmailAccount.id == payload.sender_email_account_id,
                    EmailAccount.owner_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if acct is None:
            raise HTTPException(status_code=404, detail="Sender email account not found")
        camp.sender_email_account_id = payload.sender_email_account_id
        camp.sender_account_ids_json = [payload.sender_email_account_id]
    if payload.resume_profile_id is not None:
        rp = await db.get(ResumeProfile, payload.resume_profile_id)
        if rp is None or (rp.owner_id is not None and rp.owner_id != user.id):
            raise HTTPException(status_code=404, detail="Resume profile not found")
        camp.resume_profile_id = payload.resume_profile_id
    if payload.name is not None:
        camp.name = payload.name.strip()
    if payload.objective is not None:
        camp.objective = payload.objective.strip()
    if payload.description is not None:
        camp.description = payload.description
    if payload.sending_mode is not None:
        camp.sending_mode = payload.sending_mode
    if payload.attach_tailored_pdf is not None:
        camp.attach_tailored_pdf = payload.attach_tailored_pdf
    if payload.minimum_match_score is not None:
        camp.minimum_match_score = payload.minimum_match_score
    if "maximum_match_score" in payload.model_fields_set:
        camp.maximum_match_score = payload.maximum_match_score
    if camp.maximum_match_score is not None and camp.maximum_match_score < camp.minimum_match_score:
        raise HTTPException(
            status_code=422,
            detail="maximum_match_score must be >= minimum_match_score",
        )
    if payload.max_job_age_days is not None:
        camp.max_job_age_days = payload.max_job_age_days
    if payload.weekly_interval_days is not None:
        camp.weekly_interval_days = payload.weekly_interval_days
    if payload.recipient_cooldown_days is not None:
        camp.recipient_cooldown_days = payload.recipient_cooldown_days
    if payload.location_scope is not None:
        camp.location_scope = payload.location_scope
    if payload.target_all_matching_companies is not None:
        camp.target_all_matching_companies = payload.target_all_matching_companies
    if payload.auto_send_daily_limit is not None:
        camp.auto_send_daily_limit = payload.auto_send_daily_limit
    if payload.followup_policy is not None:
        merged = dict(camp.followup_policy_json or {})
        merged.update(payload.followup_policy)
        camp.followup_policy_json = merged
    if payload.company_ids is not None:
        existing_links = (
            await db.execute(
                select(OutreachCampaignCompany).where(
                    OutreachCampaignCompany.campaign_id == camp.id
                )
            )
        ).scalars().all()
        for link in existing_links:
            await db.delete(link)
        await db.flush()
        for cid in dict.fromkeys(payload.company_ids):
            db.add(
                OutreachCampaignCompany(
                    owner_id=user.id, campaign_id=camp.id, company_id=int(cid)
                )
            )

    await db.flush()
    camp = await _get_owned_campaign(db, camp.id, user.id)
    return (await _build_campaign_responses(db, [camp]))[0]


@router.post("/campaigns/{campaign_id}/activate", response_model=CampaignResponse)
async def activate_campaign_endpoint(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    try:
        await activate_campaign(db, camp, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    camp = await _get_owned_campaign(db, camp.id, user.id)
    return (await _build_campaign_responses(db, [camp]))[0]


@router.post("/campaigns/{campaign_id}/pause", response_model=CampaignResponse)
async def pause_campaign_endpoint(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    try:
        await pause_campaign(db, camp, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return (await _build_campaign_responses(db, [camp]))[0]


@router.post("/campaigns/{campaign_id}/resume", response_model=CampaignResponse)
async def resume_campaign_endpoint(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    try:
        await resume_campaign(db, camp, actor_user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return (await _build_campaign_responses(db, [camp]))[0]


@router.post("/campaigns/{campaign_id}/cancel", response_model=CampaignResponse)
async def cancel_campaign_endpoint(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    await cancel_campaign(db, camp, actor_user_id=user.id)
    return (await _build_campaign_responses(db, [camp]))[0]


@router.delete("/campaigns/{campaign_id}")
async def delete_campaign_endpoint(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, object]:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    await db.delete(camp)
    await db.commit()
    return {"deleted": True, "id": campaign_id}


@router.post("/campaigns/{campaign_id}/authorize-auto", response_model=CampaignResponse)
async def authorize_auto_send_endpoint(
    campaign_id: int,
    payload: AuthorizeAutoSendRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    await authorize_auto_send(
        db,
        camp,
        actor_user_id=user.id,
        daily_limit=payload.daily_limit if payload else None,
        reason=(payload.reason if payload else "Explicit user authorization"),
    )
    return (await _build_campaign_responses(db, [camp]))[0]


@router.post("/campaigns/{campaign_id}/revoke-auto", response_model=CampaignResponse)
async def revoke_auto_send_endpoint(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CampaignResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    await revoke_auto_send(db, camp, actor_user_id=user.id)
    return (await _build_campaign_responses(db, [camp]))[0]


@router.post("/campaigns/{campaign_id}/run-discovery")
async def run_discovery_endpoint(
    campaign_id: int,
    force: bool = Query(default=False),
    use_llm: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    return await run_referral_discovery(db, camp.id, force=force, use_llm=use_llm)


@router.post("/campaigns/{campaign_id}/messages/generate")
async def generate_messages_endpoint(
    campaign_id: int,
    payload: GenerateMessagesRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    use_llm = payload.use_llm if payload else False
    force = payload.force if payload else True

    if camp.campaign_type == "job_referral":
        return await run_referral_discovery(db, camp.id, force=force, use_llm=use_llm)

    if camp.status != "active":
        raise HTTPException(status_code=400, detail="Campaign must be active before generating messages")

    target_cids = [cc.company_id for cc in camp.companies]
    contact_stmt = (
        select(Contact)
        .options(selectinload(Contact.emails))
        .where(
            Contact.owner_id == user.id,
            Contact.eligibility_status == "verified",
            Contact.relationship_label != "do_not_contact",
        )
    )
    if payload and payload.contact_ids:
        contact_stmt = contact_stmt.where(Contact.id.in_(payload.contact_ids))
    elif target_cids:
        contact_stmt = contact_stmt.where(Contact.company_id.in_(target_cids))

    contacts = (await db.execute(contact_stmt.limit(100))).scalars().unique().all()
    resume = await db.get(ResumeProfile, camp.resume_profile_id) if camp.resume_profile_id else None
    policy_engine = OutreachPolicyEngine()
    sender_name = (user.full_name or user.username) if user else "Applicant"

    created_ids: list[int] = []
    auto_approved_ids: list[int] = []
    blocked = 0

    for contact in contacts:
        primary_ce = next((e for e in contact.emails if e.is_primary), None) or (
            contact.emails[0] if contact.emails else None
        )
        if primary_ce is None:
            continue
        rec = (
            await db.execute(
                select(OutreachRecipient).where(
                    OutreachRecipient.campaign_id == camp.id,
                    OutreachRecipient.normalized_email == primary_ce.normalized_email,
                )
            )
        ).scalar_one_or_none()
        if rec is None:
            rec = OutreachRecipient(
                owner_id=user.id,
                campaign_id=camp.id,
                contact_id=contact.id,
                normalized_email=primary_ce.normalized_email,
                company_id=contact.company_id,
                status="pending",
            )
            db.add(rec)
            await db.flush()

        existing_msg = (
            await db.execute(
                select(OutreachMessage).where(
                    OutreachMessage.recipient_id == rec.id,
                    OutreachMessage.sequence_step == 0,
                )
            )
        ).scalar_one_or_none()
        if existing_msg is not None:
            continue

        exec_mode = (
            "authorized_automatic"
            if (
                camp.sending_mode in ("authorized_automatic", "both")
                and camp.auto_send_authorized
                and camp.auto_send_revoked_at is None
            )
            else "manual_approval"
        )
        decision = await policy_engine.evaluate_send(
            db,
            campaign=camp,
            recipient=rec,
            contact=contact,
            job=None,
            sequence_step=0,
            execution_mode=exec_mode,
            require_send_auth=(exec_mode == "authorized_automatic"),
        )
        if not decision.allowed or decision.email_account is None:
            blocked += 1
            continue

        company = await db.get(Company, contact.company_id) if contact.company_id else None
        draft = await generate_personalized_draft(
            db,
            campaign=camp,
            contact=contact,
            company=company,
            job=None,
            resume=resume,
            job_match=None,
            sender_name=sender_name,
            use_llm=use_llm,
        )
        init_status = (
            "approved"
            if (exec_mode == "authorized_automatic" and not draft.warnings)
            else "needs_approval"
        )
        msg = OutreachMessage(
            owner_id=user.id,
            campaign_id=camp.id,
            recipient_id=rec.id,
            email_account_id=decision.email_account.id,
            sequence_step=0,
            message_kind="initial",
            execution_mode=exec_mode,
            status=init_status,
            subject=draft.subject[:1024],
            body_text=draft.body_text,
            body_html=draft.body_html,
            fact_refs_json=draft.fact_refs,
            warnings_json=draft.warnings,
            payload_hash=compute_payload_hash(draft.subject, draft.body_text),
            idempotency_key=f"msg:{camp.id}:{rec.id}:step0",
        )
        db.add(msg)
        await db.flush()
        created_ids.append(msg.id)
        if init_status == "approved":
            auto_approved_ids.append(msg.id)

    await db.flush()
    return {
        "status": "completed",
        "messages_created": len(created_ids),
        "created_message_ids": created_ids,
        "auto_approved_message_ids": auto_approved_ids,
        "messages_blocked": blocked,
    }


@router.get("/campaigns/{campaign_id}/matches", response_model=list[ReferralJobMatchResponse])
async def list_campaign_matches(
    campaign_id: int,
    eligibility_status: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ReferralJobMatchResponse]:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    stmt = select(ReferralCampaignJobMatch).where(
        ReferralCampaignJobMatch.campaign_id == camp.id,
        ReferralCampaignJobMatch.owner_id == user.id,
    )
    if eligibility_status:
        stmt = stmt.where(ReferralCampaignJobMatch.eligibility_status == eligibility_status)
    stmt = stmt.order_by(desc(ReferralCampaignJobMatch.match_score), desc(ReferralCampaignJobMatch.id))
    rows = (await db.execute(stmt)).scalars().all()
    return [
        ReferralJobMatchResponse(
            id=r.id,
            campaign_id=r.campaign_id,
            job_posting_id=r.job_posting_id,
            company_id=r.company_id,
            company_name_snapshot=r.company_name_snapshot,
            job_title_snapshot=r.job_title_snapshot,
            job_url_snapshot=r.job_url_snapshot,
            match_score=r.match_score,
            score_evidence_json=r.score_evidence_json or {},
            job_posted_at_snapshot=r.job_posted_at_snapshot,
            eligibility_status=r.eligibility_status,
            ineligibility_reason=r.ineligibility_reason,
            evaluated_at=r.evaluated_at,
        )
        for r in rows
    ]


@router.post("/campaigns/{campaign_id}/matches/{match_id}/exclude")
async def exclude_campaign_match(
    campaign_id: int,
    match_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    jm = (
        await db.execute(
            select(ReferralCampaignJobMatch).where(
                ReferralCampaignJobMatch.id == match_id,
                ReferralCampaignJobMatch.campaign_id == camp.id,
                ReferralCampaignJobMatch.owner_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if jm is None:
        raise HTTPException(status_code=404, detail="Campaign job match not found")

    jm.eligibility_status = "excluded"
    jm.ineligibility_reason = "Excluded by user"
    if jm.job_posting_id is not None:
        recs = (
            await db.execute(
                select(OutreachRecipient).where(
                    OutreachRecipient.campaign_id == camp.id,
                    OutreachRecipient.selected_job_id == jm.job_posting_id,
                    OutreachRecipient.status == "pending",
                )
            )
        ).scalars().all()
        for r in recs:
            r.status = "excluded"
            r.eligibility_reason = "Job excluded by user"
    await db.flush()
    return {"excluded": True, "id": jm.id}


@router.get("/campaigns/{campaign_id}/recipients", response_model=list[OutreachRecipientResponse])
async def list_campaign_recipients(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OutreachRecipientResponse]:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    rows = (
        await db.execute(
            select(OutreachRecipient)
            .where(OutreachRecipient.campaign_id == camp.id, OutreachRecipient.owner_id == user.id)
            .order_by(desc(OutreachRecipient.id))
        )
    ).scalars().all()
    contact_ids = {r.contact_id for r in rows}
    cids = {r.company_id for r in rows if r.company_id}
    contact_names: dict[int, str] = {}
    if contact_ids:
        for cid, fname in (
            await db.execute(select(Contact.id, Contact.full_name).where(Contact.id.in_(contact_ids)))
        ).all():
            contact_names[cid] = fname
    company_names: dict[int, str] = {}
    if cids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(cids)))
        ).all():
            company_names[cid] = cname

    return [
        OutreachRecipientResponse(
            id=r.id,
            campaign_id=r.campaign_id,
            contact_id=r.contact_id,
            normalized_email=r.normalized_email,
            contact_name=contact_names.get(r.contact_id, ""),
            company_id=r.company_id,
            company_name=company_names.get(r.company_id) if r.company_id else None,
            selected_job_id=r.selected_job_id,
            selected_job_title_snapshot=r.selected_job_title_snapshot,
            status=r.status,
            eligibility_reason=r.eligibility_reason,
            relevance_score=r.relevance_score,
            email_thread_id=r.email_thread_id,
            first_contacted_at=r.first_contacted_at,
            last_contacted_at=r.last_contacted_at,
            next_followup_at=r.next_followup_at,
            sequence_step=r.sequence_step,
            reply_received_at=r.reply_received_at,
            cooldown_until=r.cooldown_until,
        )
        for r in rows
    ]


@router.get("/campaigns/{campaign_id}/replies", response_model=list[CampaignReplyResponse])
async def list_campaign_replies(
    campaign_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CampaignReplyResponse]:
    """Inbound emails on threads tied to this campaign's recipients."""
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    recipients = (
        await db.execute(
            select(OutreachRecipient).where(
                OutreachRecipient.campaign_id == camp.id,
                OutreachRecipient.owner_id == user.id,
                OutreachRecipient.email_thread_id.is_not(None),
            )
        )
    ).scalars().all()
    if not recipients:
        return []

    thread_to_rec: dict[int, OutreachRecipient] = {}
    for rec in recipients:
        tid = rec.email_thread_id
        if tid is not None and tid not in thread_to_rec:
            thread_to_rec[tid] = rec

    thread_ids = list(thread_to_rec.keys())
    inbound = (
        await db.execute(
            select(EmailMessage)
            .where(
                EmailMessage.owner_id == user.id,
                EmailMessage.thread_id.in_(thread_ids),
                or_(
                    EmailMessage.direction == "inbound",
                    EmailMessage.is_bounce.is_(True),
                    EmailMessage.is_auto_reply.is_(True),
                ),
            )
            .order_by(desc(EmailMessage.sent_at), desc(EmailMessage.id))
            .offset(offset)
            .limit(limit)
        )
    ).scalars().all()
    if not inbound:
        return []

    contact_ids = {r.contact_id for r in thread_to_rec.values()}
    company_ids = {r.company_id for r in thread_to_rec.values() if r.company_id}
    contact_names: dict[int, str] = {}
    if contact_ids:
        for cid, fname in (
            await db.execute(select(Contact.id, Contact.full_name).where(Contact.id.in_(contact_ids)))
        ).all():
            contact_names[cid] = fname
    company_names: dict[int, str] = {}
    if company_ids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(company_ids)))
        ).all():
            company_names[cid] = cname

    items: list[CampaignReplyResponse] = []
    for msg in inbound:
        rec = thread_to_rec.get(msg.thread_id)
        items.append(
            CampaignReplyResponse(
                id=msg.id,
                campaign_id=camp.id,
                thread_id=msg.thread_id,
                direction=msg.direction,
                from_email=msg.from_email,
                from_name=msg.from_name,
                subject=msg.subject or "",
                snippet=msg.snippet or "",
                body_text=msg.body_text or "",
                sent_at=msg.sent_at,
                received_at=msg.received_at,
                is_bounce=bool(msg.is_bounce),
                is_auto_reply=bool(msg.is_auto_reply),
                classification_status=msg.classification_status or "unclear",
                email_category=msg.email_category,
                recipient_id=rec.id if rec else None,
                recipient_email=rec.normalized_email if rec else "",
                recipient_name=(contact_names.get(rec.contact_id, "") if rec else ""),
                company_name=(
                    company_names.get(rec.company_id)
                    if rec and rec.company_id is not None
                    else None
                ),
                job_title_snapshot=rec.selected_job_title_snapshot if rec else None,
            )
        )
    return items


# ---------------- Messages & Approvals ----------------


async def _hydrate_messages(
    db: AsyncSession, msgs: list[OutreachMessage]
) -> list[OutreachMessageResponse]:
    if not msgs:
        return []
    rec_ids = {m.recipient_id for m in msgs}
    recs = {
        r.id: r
        for r in (
            await db.execute(select(OutreachRecipient).where(OutreachRecipient.id.in_(rec_ids)))
        )
        .scalars()
        .all()
    }
    contact_ids = {r.contact_id for r in recs.values()}
    company_ids = {r.company_id for r in recs.values() if r.company_id}
    contact_names: dict[int, str] = {}
    if contact_ids:
        for cid, fname in (
            await db.execute(select(Contact.id, Contact.full_name).where(Contact.id.in_(contact_ids)))
        ).all():
            contact_names[cid] = fname
    company_names: dict[int, str] = {}
    if company_ids:
        for cid, cname in (
            await db.execute(select(Company.id, Company.name).where(Company.id.in_(company_ids)))
        ).all():
            company_names[cid] = cname
    acct_ids = {m.email_account_id for m in msgs if m.email_account_id is not None}
    acct_emails: dict[int, str] = {}
    if acct_ids:
        for aid, addr in (
            await db.execute(
                select(EmailAccount.id, EmailAccount.email_address).where(
                    EmailAccount.id.in_(acct_ids)
                )
            )
        ).all():
            acct_emails[int(aid)] = str(addr)

    out: list[OutreachMessageResponse] = []
    for m in msgs:
        rec = recs.get(m.recipient_id)
        out.append(
            OutreachMessageResponse(
                id=m.id,
                campaign_id=m.campaign_id,
                recipient_id=m.recipient_id,
                recipient_email=rec.normalized_email if rec else "",
                recipient_name=contact_names.get(rec.contact_id, "") if rec else "",
                company_name=company_names.get(rec.company_id) if (rec and rec.company_id) else None,
                email_account_id=m.email_account_id,
                sender_email_address=acct_emails.get(m.email_account_id) if m.email_account_id else None,
                email_thread_id=m.email_thread_id,
                email_message_id=m.email_message_id,
                job_posting_id=m.job_posting_id,
                job_title_snapshot=rec.selected_job_title_snapshot if rec else None,
                sequence_step=m.sequence_step,
                message_kind=m.message_kind,
                execution_mode=m.execution_mode,
                status=m.status,
                subject=m.subject,
                body_text=m.body_text,
                body_html=m.body_html,
                fact_refs_json=m.fact_refs_json or [],
                warnings_json=m.warnings_json or [],
                approved_by_id=m.approved_by_id,
                approved_at=m.approved_at,
                sent_at=m.sent_at,
                error_message=m.error_message,
                attempt_count=m.attempt_count,
                created_at=m.created_at,
            )
        )
    return out


@router.get("/messages", response_model=list[OutreachMessageResponse])
async def list_outreach_messages(
    campaign_id: int | None = None,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OutreachMessageResponse]:
    stmt = select(OutreachMessage).where(OutreachMessage.owner_id == user.id)
    if campaign_id is not None:
        stmt = stmt.where(OutreachMessage.campaign_id == campaign_id)
    if status:
        stmt = stmt.where(OutreachMessage.status == status)
    stmt = stmt.order_by(desc(OutreachMessage.id)).offset(offset).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return await _hydrate_messages(db, list(rows))


@router.patch("/messages/{message_id}", response_model=OutreachMessageResponse)
async def edit_outreach_message(
    message_id: int,
    payload: OutreachMessagePatch,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OutreachMessageResponse:
    msg = await _get_owned_message(db, message_id, user.id)
    if msg.status in ("sent", "sending"):
        raise HTTPException(status_code=400, detail="Cannot edit a sent message")
    if payload.subject is not None:
        msg.subject = payload.subject.strip()
    if payload.body_text is not None:
        msg.body_text = payload.body_text
        msg.body_html = _render_html_from_text(payload.body_text)
    msg.payload_hash = compute_payload_hash(msg.subject, msg.body_text)
    if msg.status == "approved":
        # Require re-approval after edit
        msg.status = "needs_approval"
        msg.approved_by_id = None
        msg.approved_at = None
    await db.flush()
    return (await _hydrate_messages(db, [msg]))[0]


@router.post("/messages/{message_id}/approve", response_model=OutreachMessageResponse)
async def approve_outreach_message(
    message_id: int,
    payload: MessageDecisionRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OutreachMessageResponse:
    msg = await _get_owned_message(db, message_id, user.id)
    try:
        await approve_message(
            db, msg, actor_user_id=user.id, reason=(payload.reason if payload else "")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return (await _hydrate_messages(db, [msg]))[0]


@router.post("/messages/approve-batch")
async def approve_messages_batch(
    payload: ApproveBatchRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(OutreachMessage).where(
        OutreachMessage.owner_id == user.id,
        OutreachMessage.status.in_(("draft", "needs_approval", "blocked")),
    )
    if payload.message_ids:
        stmt = stmt.where(OutreachMessage.id.in_(payload.message_ids))
    rows = (await db.execute(stmt)).scalars().all()
    approved_ids: list[int] = []
    for msg in rows:
        await approve_message(db, msg, actor_user_id=user.id, reason=payload.reason)
        approved_ids.append(msg.id)
    return {"approved_count": len(approved_ids), "approved_ids": approved_ids}


@router.post("/messages/send-batch")
async def send_messages_batch(
    payload: SendBatchRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> dict[str, Any]:
    """Deliver approved/queued/retry_pending messages through the normal policy gate."""
    stmt = select(OutreachMessage).where(
        OutreachMessage.owner_id == user.id,
        OutreachMessage.status.in_(("approved", "queued", "retry_pending")),
    )
    if payload.message_ids:
        stmt = stmt.where(OutreachMessage.id.in_(payload.message_ids))
    rows = (await db.execute(stmt.order_by(OutreachMessage.id.asc()))).scalars().all()

    results: list[dict[str, Any]] = []
    sent_ids: list[int] = []
    failed_ids: list[int] = []
    for msg in rows:
        outcome = await deliver_outreach_message(db, msg.id, adapter=adapter)
        status = str(outcome.get("status") or "")
        entry = {"message_id": msg.id, **outcome}
        results.append(entry)
        if status == "sent":
            sent_ids.append(msg.id)
        elif status not in ("already_sent", "locked", "missing"):
            failed_ids.append(msg.id)

    return {
        "attempted_count": len(rows),
        "sent_count": len(sent_ids),
        "failed_count": len(failed_ids),
        "sent_ids": sent_ids,
        "failed_ids": failed_ids,
        "results": results,
    }


@router.post("/messages/{message_id}/reject", response_model=OutreachMessageResponse)
async def reject_outreach_message(
    message_id: int,
    payload: MessageDecisionRequest | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OutreachMessageResponse:
    msg = await _get_owned_message(db, message_id, user.id)
    try:
        await reject_message(
            db, msg, actor_user_id=user.id, reason=(payload.reason if payload else "")
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return (await _hydrate_messages(db, [msg]))[0]


@router.post("/messages/{message_id}/send")
async def send_outreach_message_endpoint(
    message_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    adapter: MailProviderAdapter = Depends(get_mail_adapter),
) -> dict[str, Any]:
    msg = await _get_owned_message(db, message_id, user.id)
    return await deliver_outreach_message(db, msg.id, adapter=adapter)


# ---------------- Follow-ups & Outcomes ----------------


def _resolve_followup_delay_days(policy: dict[str, Any] | None, sequence_step: int) -> int:
    for step_cfg in (policy or {}).get("steps") or []:
        if not isinstance(step_cfg, dict):
            continue
        try:
            if int(step_cfg.get("step", 0)) == sequence_step and step_cfg.get("delay_days") is not None:
                val = int(step_cfg["delay_days"])
                if val > 0:
                    return val
        except (TypeError, ValueError):
            continue
    return {1: 7, 2: 14, 3: 21}.get(sequence_step, max(7, sequence_step * 7))


@router.get("/followups", response_model=OutreachFollowupListResponse)
async def list_followups(
    campaign_id: int | None = None,
    status: str | None = None,
    limit: int = Query(default=25, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OutreachFollowupListResponse:
    filters = [OutreachFollowup.owner_id == user.id]
    if campaign_id is not None:
        filters.append(OutreachFollowup.campaign_id == campaign_id)
    if status:
        filters.append(OutreachFollowup.status == status)

    total = int(
        (await db.execute(select(func.count(OutreachFollowup.id)).where(*filters))).scalar() or 0
    )
    status_rows = (
        await db.execute(
            select(OutreachFollowup.status, func.count(OutreachFollowup.id))
            .where(OutreachFollowup.owner_id == user.id)
            .group_by(OutreachFollowup.status)
        )
    ).all()
    status_counts = {str(st): int(n) for st, n in status_rows}

    stmt = (
        select(OutreachFollowup)
        .where(*filters)
        .order_by(OutreachFollowup.due_at.asc(), OutreachFollowup.id.asc())
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()

    camp_ids = {r.campaign_id for r in rows}
    rec_ids = {r.recipient_id for r in rows}
    camp_rows = (
        (
            await db.execute(
                select(
                    OutreachCampaign.id,
                    OutreachCampaign.name,
                    OutreachCampaign.followup_policy_json,
                ).where(OutreachCampaign.id.in_(camp_ids))
            )
        ).all()
        if camp_ids
        else []
    )
    camp_names = {int(cid): str(cname) for cid, cname, _ in camp_rows}
    camp_policies = {int(cid): (policy or {}) for cid, _, policy in camp_rows}
    recs = (
        {
            r.id: r
            for r in (
                await db.execute(select(OutreachRecipient).where(OutreachRecipient.id.in_(rec_ids)))
            )
            .scalars()
            .all()
        }
        if rec_ids
        else {}
    )
    contact_ids = {r.contact_id for r in recs.values()}
    contact_names = (
        dict(
            (
                await db.execute(
                    select(Contact.id, Contact.full_name).where(Contact.id.in_(contact_ids))
                )
            ).all()
        )
        if contact_ids
        else {}
    )

    items = [
        OutreachFollowupResponse(
            id=f.id,
            campaign_id=f.campaign_id,
            campaign_name=camp_names.get(f.campaign_id, ""),
            recipient_id=f.recipient_id,
            recipient_email=recs[f.recipient_id].normalized_email if f.recipient_id in recs else "",
            recipient_name=(
                contact_names.get(recs[f.recipient_id].contact_id, "")
                if f.recipient_id in recs
                else ""
            ),
            sequence_step=f.sequence_step,
            delay_days=_resolve_followup_delay_days(
                camp_policies.get(f.campaign_id), f.sequence_step
            ),
            due_at=f.due_at,
            status=f.status,
            stop_reason=f.stop_reason,
            approval_required=f.approval_required,
            outreach_message_id=f.outreach_message_id,
            email_thread_id=f.email_thread_id,
            sent_at=f.sent_at,
            cancelled_at=f.cancelled_at,
        )
        for f in rows
    ]
    return OutreachFollowupListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        status_counts=status_counts,
    )


@router.post("/followups/process")
async def process_due_followups_endpoint(
    campaign_id: int | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if campaign_id is not None:
        await _get_owned_campaign(db, campaign_id, user.id)
    res = await process_due_followups(db, campaign_id=campaign_id, owner_id=user.id)
    queued = _try_enqueue_outreach_deliveries(list(res.get("prepared_message_ids") or []))
    res["queued_deliveries"] = queued
    return res


@router.post("/followups/{followup_id}/cancel")
async def cancel_followup_endpoint(
    followup_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    fu = (
        await db.execute(
            select(OutreachFollowup).where(
                OutreachFollowup.id == followup_id,
                OutreachFollowup.owner_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if fu is None:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    if fu.status in ("sent", "cancelled", "expired"):
        return {"cancelled": 0, "status": fu.status}
    fu.status = "cancelled"
    fu.stop_reason = "cancelled_by_user"
    fu.cancelled_at = utcnow()
    if fu.outreach_message_id:
        msg = await db.get(OutreachMessage, fu.outreach_message_id)
        if msg and msg.status not in ("sent", "sending"):
            msg.status = "cancelled"
    await db.flush()
    return {"cancelled": 1, "id": fu.id}


@router.post("/campaigns/{campaign_id}/outcomes", response_model=OutreachOutcomeResponse, status_code=201)
async def create_outcome_endpoint(
    campaign_id: int,
    payload: OutreachOutcomeCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OutreachOutcomeResponse:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    row = OutreachOutcome(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=payload.recipient_id,
        contact_id=payload.contact_id,
        company_id=payload.company_id,
        job_posting_id=payload.job_posting_id,
        outcome_type=payload.outcome_type,
        status=payload.status,
        notes=payload.notes,
        source="manual",
        occurred_at=utcnow(),
    )
    db.add(row)
    await db.flush()
    if payload.recipient_id and payload.outcome_type in (
        "referral_offered",
        "referral_submitted",
        "interview_requested",
        "rejected",
    ):
        await cancel_pending_followups(
            db, recipient_id=payload.recipient_id, reason=f"outcome_{payload.outcome_type}"
        )
    await record_audit(
        db,
        owner_id=user.id,
        campaign_id=camp.id,
        actor_user_id=user.id,
        event_type="outcome.recorded",
        entity_type="outreach_outcome",
        entity_id=row.id,
        summary=f"Recorded outcome '{row.outcome_type}'",
    )
    return OutreachOutcomeResponse(
        id=row.id,
        campaign_id=row.campaign_id,
        recipient_id=row.recipient_id,
        contact_id=row.contact_id,
        company_id=row.company_id,
        job_posting_id=row.job_posting_id,
        outcome_type=row.outcome_type,
        status=row.status,
        notes=row.notes,
        source=row.source,
        occurred_at=row.occurred_at,
    )


@router.get("/campaigns/{campaign_id}/outcomes", response_model=list[OutreachOutcomeResponse])
async def list_campaign_outcomes(
    campaign_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OutreachOutcomeResponse]:
    camp = await _get_owned_campaign(db, campaign_id, user.id)
    rows = (
        await db.execute(
            select(OutreachOutcome)
            .where(OutreachOutcome.campaign_id == camp.id, OutreachOutcome.owner_id == user.id)
            .order_by(desc(OutreachOutcome.occurred_at))
        )
    ).scalars().all()
    return [
        OutreachOutcomeResponse(
            id=r.id,
            campaign_id=r.campaign_id,
            recipient_id=r.recipient_id,
            contact_id=r.contact_id,
            company_id=r.company_id,
            job_posting_id=r.job_posting_id,
            outcome_type=r.outcome_type,
            status=r.status,
            notes=r.notes,
            source=r.source,
            occurred_at=r.occurred_at,
        )
        for r in rows
    ]


# ---------------- Runs, Audit & Analytics ----------------


@router.get("/runs", response_model=list[OutreachCampaignRunResponse])
async def list_campaign_runs(
    campaign_id: int | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OutreachCampaignRunResponse]:
    stmt = select(OutreachCampaignRun).where(OutreachCampaignRun.owner_id == user.id)
    if campaign_id is not None:
        stmt = stmt.where(OutreachCampaignRun.campaign_id == campaign_id)
    stmt = stmt.order_by(desc(OutreachCampaignRun.id)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        OutreachCampaignRunResponse(
            id=r.id,
            campaign_id=r.campaign_id,
            run_type=r.run_type,
            scheduled_for=r.scheduled_for,
            started_at=r.started_at,
            finished_at=r.finished_at,
            status=r.status,
            jobs_scanned=r.jobs_scanned,
            jobs_eligible=r.jobs_eligible,
            recipients_eligible=r.recipients_eligible,
            messages_created=r.messages_created,
            messages_sent=r.messages_sent,
            messages_blocked=r.messages_blocked,
            error_summary=r.error_summary,
        )
        for r in rows
    ]


@router.get("/audit", response_model=list[OutreachAuditLogResponse])
async def list_audit_logs(
    campaign_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=300),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[OutreachAuditLogResponse]:
    stmt = select(OutreachAuditLog).where(OutreachAuditLog.owner_id == user.id)
    if campaign_id is not None:
        stmt = stmt.where(OutreachAuditLog.campaign_id == campaign_id)
    stmt = stmt.order_by(desc(OutreachAuditLog.id)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        OutreachAuditLogResponse(
            id=r.id,
            campaign_id=r.campaign_id,
            actor_user_id=r.actor_user_id,
            event_type=r.event_type,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            summary=r.summary,
            metadata_json=r.metadata_json or {},
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/analytics")
async def outreach_analytics(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    msg_rows = (
        await db.execute(
            select(OutreachMessage.status, func.count(OutreachMessage.id))
            .where(OutreachMessage.owner_id == user.id)
            .group_by(OutreachMessage.status)
        )
    ).all()
    by_msg_status = {str(k): int(v) for k, v in msg_rows}

    outcome_rows = (
        await db.execute(
            select(OutreachOutcome.outcome_type, func.count(OutreachOutcome.id))
            .where(OutreachOutcome.owner_id == user.id)
            .group_by(OutreachOutcome.outcome_type)
        )
    ).all()
    by_outcome = {str(k): int(v) for k, v in outcome_rows}

    rec_total = int(
        (
            await db.execute(
                select(func.count(OutreachRecipient.id)).where(
                    OutreachRecipient.owner_id == user.id
                )
            )
        ).scalar()
        or 0
    )
    replied_total = int(
        (
            await db.execute(
                select(func.count(OutreachRecipient.id)).where(
                    OutreachRecipient.owner_id == user.id,
                    OutreachRecipient.reply_received_at.isnot(None),
                )
            )
        ).scalar()
        or 0
    )
    sent_total = by_msg_status.get("sent", 0)
    reply_rate = round((replied_total / sent_total) * 100.0, 1) if sent_total > 0 else 0.0

    # Keep normalization referenced cleanly if callers check suppressed count
    sup_total = int(
        (
            await db.execute(
                select(func.count(OutreachSuppression.id)).where(
                    OutreachSuppression.owner_id == user.id
                )
            )
        ).scalar()
        or 0
    )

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
    acct_msg_rows = (
        await db.execute(
            select(
                OutreachMessage.email_account_id,
                OutreachMessage.status,
                func.count(OutreachMessage.id),
            )
            .where(
                OutreachMessage.owner_id == user.id,
                OutreachMessage.email_account_id.isnot(None),
            )
            .group_by(OutreachMessage.email_account_id, OutreachMessage.status)
        )
    ).all()
    since_24h = utcnow() - timedelta(hours=24)
    acct_24h_rows = (
        await db.execute(
            select(OutreachMessage.email_account_id, func.count(OutreachMessage.id))
            .where(
                OutreachMessage.owner_id == user.id,
                OutreachMessage.email_account_id.isnot(None),
                OutreachMessage.status.in_(("sent", "sending")),
                OutreachMessage.sent_at >= since_24h,
            )
            .group_by(OutreachMessage.email_account_id)
        )
    ).all()
    acct_reply_rows = (
        await db.execute(
            select(
                OutreachRecipient.sender_email_account_id,
                func.count(OutreachRecipient.id),
            )
            .where(
                OutreachRecipient.owner_id == user.id,
                OutreachRecipient.sender_email_account_id.isnot(None),
                OutreachRecipient.reply_received_at.isnot(None),
            )
            .group_by(OutreachRecipient.sender_email_account_id)
        )
    ).all()
    msg_stats: dict[int, dict[str, int]] = {}
    for aid, st, cnt in acct_msg_rows:
        if aid is not None:
            msg_stats.setdefault(int(aid), {})[str(st)] = int(cnt)
    sent_24h_map = {int(aid): int(cnt) for aid, cnt in acct_24h_rows if aid is not None}
    reply_map = {int(aid): int(cnt) for aid, cnt in acct_reply_rows if aid is not None}

    accounts_breakdown = []
    for a in accts:
        sent_cnt = msg_stats.get(a.id, {}).get("sent", 0)
        sent_24h_cnt = sent_24h_map.get(a.id, 0)
        replied_cnt = reply_map.get(a.id, 0)
        acct_reply_rate = round((replied_cnt / sent_cnt) * 100, 1) if sent_cnt > 0 else 0.0
        acct_quota_status = (
            "Near Limit"
            if a.daily_send_limit and (sent_24h_cnt / a.daily_send_limit) >= 0.85
            else "Healthy"
        )
        accounts_breakdown.append(
            {
                "id": a.id,
                "email_address": a.email_address,
                "status": a.status,
                "daily_send_limit": a.daily_send_limit,
                "last_sync_at": a.last_sync_at,
                "last_error": a.last_error,
                "drafted_count": sum(
                    msg_stats.get(a.id, {}).get(k, 0)
                    for k in ("needs_approval", "approved", "queued", "retry_pending")
                ),
                "sent_count": sent_cnt,
                "sent_24h": sent_24h_cnt,
                "failed_count": msg_stats.get(a.id, {}).get("failed", 0),
                "replied_count": replied_cnt,
                "reply_rate_pct": acct_reply_rate,
                "quota_status": acct_quota_status,
            }
        )

    return {
        "messages_by_status": by_msg_status,
        "outcomes_by_type": by_outcome,
        "recipients_total": rec_total,
        "replied_total": replied_total,
        "sent_total": sent_total,
        "reply_rate_pct": reply_rate,
        "suppressed_total": sup_total,
        "accounts": accounts_breakdown,
    }


# ---------------- OpenSearch Directory Integration ----------------


@router.get("/opensearch/status")
async def opensearch_status_endpoint(
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _ = user
    try:
        return await asyncio.wait_for(get_opensearch_status(), timeout=1.8)
    except TimeoutError:
        return {
            "configured": True,
            "connected": False,
            "error": "OpenSearch status check timed out",
            "indexes": [],
        }


@router.get("/opensearch/contacts")
async def opensearch_search_contacts_endpoint(
    mode: str = Query(default="contacts", pattern="^(contacts|priority)$"),
    q: str | None = None,
    company_name: str | None = None,
    company_domain: str | None = None,
    title: str | None = None,
    country: str | None = None,
    verified_only: bool = False,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _ = user
    try:
        if mode == "priority":
            return await fetch_priority_contacts(q=q, limit=limit, offset=offset)
        return await search_opensearch_contacts(
            q=q,
            company_name=company_name,
            company_domain=company_domain,
            title=title,
            country=country,
            verified_only=verified_only,
            limit=limit,
            offset=offset,
        )
    except OpenSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenSearch query failed: {exc}") from exc


@router.get("/opensearch/companies")
async def opensearch_search_companies_endpoint(
    q: str | None = None,
    domain: str | None = None,
    index_name: str = Query(default="companies_index"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _ = user
    try:
        return await search_opensearch_companies(
            q=q, domain=domain, index_name=index_name, limit=limit, offset=offset
        )
    except OpenSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenSearch company query failed: {exc}") from exc


@router.post("/opensearch/import")
async def opensearch_import_contacts_endpoint(
    payload: OpenSearchImportRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if payload.target_company_id is not None:
        comp = await db.get(Company, payload.target_company_id)
        if comp is None:
            raise HTTPException(status_code=404, detail="Target company not found")
    return await import_opensearch_contacts_for_user(
        db,
        owner_id=user.id,
        items=[it.model_dump() for it in payload.items],
        target_company_id=payload.target_company_id,
        eligibility_status=payload.eligibility_status,
    )


@router.get("/opensearch/company-counts")
async def opensearch_company_counts_endpoint(
    q: str | None = None,
    verified_only: bool = True,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await get_autojobs_company_opensearch_counts(
            db, q=q, verified_only=verified_only, limit=limit, offset=offset
        )
    except OpenSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenSearch company counts failed: {exc}") from exc


@router.post("/opensearch/sync-company-contacts")
async def opensearch_sync_company_contacts_endpoint(
    payload: OpenSearchCompanySyncRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await sync_tracked_company_contacts(
            db,
            owner_id=user.id,
            company_ids=payload.company_ids,
            include_all_companies=payload.include_all_companies,
            max_per_company=payload.max_per_company,
            verified_email_only=payload.verified_email_only,
        )
    except OpenSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenSearch sync failed: {exc}") from exc


@router.get("/opensearch/templates")
async def opensearch_templates_endpoint(
    q: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await search_opensearch_templates(q=q, limit=limit)
    except OpenSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenSearch templates query failed: {exc}") from exc


@router.get("/opensearch/sequences")
async def opensearch_sequences_endpoint(
    q: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await search_opensearch_sequences(q=q, limit=limit)
    except OpenSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenSearch sequences query failed: {exc}") from exc


@router.get("/opensearch/sequences/{sequence_id}")
async def opensearch_sequence_detail_endpoint(
    sequence_id: str,
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return await get_opensearch_sequence_detail(sequence_id)
    except OpenSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenSearch sequence detail failed: {exc}") from exc
