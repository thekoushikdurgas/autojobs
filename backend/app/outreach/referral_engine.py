"""Weekly 30-day / 65% job referral discovery engine with fixed expiry and top-job pairing."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, or_, select
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.mail.models import CompanyDomain
from app.mail.parser import (
    extract_company_domain_from_careers_url,
    is_ats_host,
    is_public_email_domain,
    normalize_domain,
)
from app.models.auth import User
from app.models.base import ensure_utc, utcnow
from app.models.company import Company
from app.models.forge import TailoringRunModel
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.outreach.campaign_service import expire_campaign, record_audit
from app.outreach.company_domain_match import score_company_domain
from app.outreach.models import (
    Contact,
    ContactEmail,
    OutreachCampaign,
    OutreachCampaignCompany,
    OutreachCampaignRun,
    OutreachMessage,
    OutreachRecipient,
    ReferralCampaignJobMatch,
)
from app.outreach.personalizer import generate_personalized_draft
from app.outreach.policy_engine import OutreachPolicyEngine, compute_payload_hash
from app.services.matching_service import score_and_persist_job
from app.services.settings_service import get_all_settings

_DISPOSABLE_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        "mailinator.com",
        "guerrillamail.com",
        "tempmail.com",
        "10minutemail.com",
        "yopmail.com",
        "trashmail.com",
        "sharklasers.com",
        "getnada.com",
        "dispostable.com",
        "throwawaymail.com",
    }
)

_ROLE_OR_NOREPLY_LOCAL_PARTS: frozenset[str] = frozenset(
    {
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "receipts",
        "support",
        "notifications",
        "announcements",
        "billing",
        "mailer-daemon",
        "postmaster",
        "bounce",
        "unsubscribe",
        "info",
        "hello",
        "contact",
        "sales",
        "marketing",
        "careers",
        "jobs",
        "hr",
        "recruiting",
        "talent",
        "team",
        "admin",
        "newsletter",
    }
)


def _is_role_or_noreply_email(email: str) -> bool:
    if not email or "@" not in email:
        return False
    local_part = email.rsplit("@", 1)[0].strip().lower()
    if not local_part:
        return False
    base = local_part.split("+", 1)[0]
    first_segment = base.split(".", 1)[0]
    return (
        local_part in _ROLE_OR_NOREPLY_LOCAL_PARTS
        or base in _ROLE_OR_NOREPLY_LOCAL_PARTS
        or first_segment in _ROLE_OR_NOREPLY_LOCAL_PARTS
    )


def _extract_email_domain(email: str | None) -> str:
    if not email or "@" not in email:
        return ""
    raw_dom = email.rsplit("@", 1)[-1].strip().lower()
    return normalize_domain(raw_dom) or raw_dom


def _is_freemail_or_disposable(domain: str) -> bool:
    dom = normalize_domain(domain) or domain.strip().lower()
    if not dom:
        return True
    return is_public_email_domain(dom) or dom in _DISPOSABLE_EMAIL_DOMAINS


def _email_matches_allowed_domains(email_domain: str, allowed_domains: set[str]) -> bool:
    return any(
        email_domain == allowed or email_domain.endswith(f".{allowed}")
        for allowed in allowed_domains
    )


async def _resolve_allowed_company_domains(
    db: AsyncSession,
    *,
    company_id: int,
    company: Company | None,
) -> set[str]:
    """Return trusted corporate domains for a company from CompanyDomain and careers_url."""
    domain_rows = (
        await db.execute(
            select(CompanyDomain).where(
                CompanyDomain.company_id == company_id,
                CompanyDomain.is_active.is_(True),
            )
        )
    ).scalars().all()

    allowed: set[str] = set()
    inferred_candidates: list[CompanyDomain] = []
    for row in domain_rows:
        dom = normalize_domain(row.domain)
        if not dom or _is_freemail_or_disposable(dom) or is_ats_host(dom):
            continue
        if row.verification_status == "verified" or row.domain_type == "primary":
            allowed.add(dom)
        else:
            inferred_candidates.append(row)

    careers_dom = extract_company_domain_from_careers_url(company.careers_url if company else None)
    if careers_dom and not _is_freemail_or_disposable(careers_dom) and not is_ats_host(careers_dom):
        allowed.add(careers_dom)

    # Fallback only to high-confidence name-matched inferred domains when no verified/primary/careers domain exists.
    if not allowed and company is not None:
        for row in inferred_candidates:
            dom = normalize_domain(row.domain)
            if not dom:
                continue
            sc = score_company_domain(
                company.name,
                dom,
                domain_type=row.domain_type or "",
                verification_status=row.verification_status or "",
                confidence_score=float(row.confidence_score or 0.0),
            )
            if sc >= 40.0:
                allowed.add(dom)

    return allowed


async def run_referral_discovery(
    db: AsyncSession,
    campaign_id: int,
    *,
    now: datetime | None = None,
    use_llm: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    """Run one locked weekly discovery pass for a JOB_REFERRAL campaign."""
    current_now = ensure_utc(now) or utcnow()
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    stmt = select(OutreachCampaign).where(OutreachCampaign.id == campaign_id)
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(nowait=True)
    try:
        campaign = (await db.execute(stmt)).scalar_one_or_none()
    except (OperationalError, DBAPIError):
        await db.rollback()
        return {"status": "already_running"}
    if campaign is None:
        return {"status": "missing"}

    if campaign.status != "active":
        return {"status": "skipped_not_active", "campaign_status": campaign.status}

    exp = ensure_utc(campaign.expires_at)
    if exp is not None and current_now >= exp:
        await expire_campaign(db, campaign, now=current_now)
        db.add(
            OutreachCampaignRun(
                owner_id=campaign.owner_id,
                campaign_id=campaign.id,
                run_type="expiry",
                scheduled_for=exp,
                started_at=current_now,
                finished_at=current_now,
                status="completed",
                idempotency_key=f"expiry:{campaign.id}:{int(exp.timestamp())}",
            )
        )
        await db.flush()
        return {"status": "expired"}

    started_at = ensure_utc(campaign.started_at) or current_now
    interval_sec = max(1, int(campaign.weekly_interval_days) * 86400)
    run_slot = int(max(0.0, (current_now - started_at).total_seconds()) // interval_sec)
    run_idem_key = (
        f"discovery:{campaign.id}:manual:{int(current_now.timestamp())}"
        if force
        else f"discovery:{campaign.id}:slot:{run_slot}"
    )

    existing_run = (
        await db.execute(
            select(OutreachCampaignRun).where(OutreachCampaignRun.idempotency_key == run_idem_key)
        )
    ).scalar_one_or_none()
    if existing_run is not None:
        return {"status": "already_ran", "run_id": existing_run.id}

    run_log = OutreachCampaignRun(
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        run_type="discovery",
        scheduled_for=campaign.next_discovery_at or current_now,
        started_at=current_now,
        status="running",
        idempotency_key=run_idem_key,
    )
    db.add(run_log)
    await db.flush()

    resume = (
        await db.get(ResumeProfile, campaign.resume_profile_id)
        if campaign.resume_profile_id is not None
        else None
    )
    if resume is None:
        run_log.status = "failed"
        run_log.error_summary = "No resume profile attached to campaign"
        run_log.finished_at = utcnow()
        await db.flush()
        return {"status": "failed", "reason": run_log.error_summary}

    user_cfg = await get_all_settings(db, user_id=campaign.owner_id)
    score_weights = user_cfg.get("score_weights")

    target_company_ids = list(
        (
            await db.execute(
                select(OutreachCampaignCompany.company_id).where(
                    OutreachCampaignCompany.campaign_id == campaign.id
                )
            )
        )
        .scalars()
        .all()
    )

    age_cutoff = current_now - timedelta(days=campaign.max_job_age_days)
    job_stmt = select(JobPosting).where(JobPosting.status == "open")
    if target_company_ids and not campaign.target_all_matching_companies:
        job_stmt = job_stmt.where(JobPosting.company_id.in_(target_company_ids))
    elif campaign.target_all_matching_companies:
        job_stmt = job_stmt.where(
            or_(
                JobPosting.source_published_at >= age_cutoff,
                JobPosting.first_seen_at >= age_cutoff,
            )
        )
        if campaign.location_scope == "eligible_only":
            job_stmt = job_stmt.where(JobPosting.location_eligibility == "eligible")
    open_jobs = (await db.execute(job_stmt.order_by(desc(JobPosting.first_seen_at)))).scalars().all()
    company_cache: dict[int, Company] = {}
    latest_match_by_job: dict[int, JobMatch] = {}
    existing_rcm_by_job: dict[int, ReferralCampaignJobMatch] = {}
    if open_jobs:
        comp_ids = {j.company_id for j in open_jobs if j.company_id is not None}
        if comp_ids:
            comp_rows = (
                await db.execute(select(Company).where(Company.id.in_(comp_ids)))
            ).scalars().all()
            for c in comp_rows:
                company_cache[c.id] = c

        job_ids = [j.id for j in open_jobs]
        m_rows = (
            await db.execute(
                select(JobMatch)
                .where(
                    JobMatch.job_posting_id.in_(job_ids),
                    JobMatch.resume_profile_id == resume.id,
                )
                .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
            )
        ).scalars().all()
        for m in m_rows:
            if m.job_posting_id not in latest_match_by_job:
                latest_match_by_job[m.job_posting_id] = m

        rcm_rows = (
            await db.execute(
                select(ReferralCampaignJobMatch).where(
                    ReferralCampaignJobMatch.campaign_id == campaign.id
                )
            )
        ).scalars().all()
        for rcm in rcm_rows:
            existing_rcm_by_job[rcm.job_posting_id] = rcm

    qualifying_jobs_by_company: dict[int, list[tuple[float, JobPosting, JobMatch]]] = {}

    jobs_scanned = 0
    jobs_eligible = 0
    inline_scored = 0
    max_inline_scores = 10

    for job in open_jobs:
        jobs_scanned += 1
        comp = company_cache.get(job.company_id)
        if comp is None:
            c = await db.get(Company, job.company_id)
            if c is not None:
                company_cache[job.company_id] = c
                comp = c
        comp_name = comp.name if comp else f"Company #{job.company_id}"

        posted_at = ensure_utc(job.source_published_at or job.first_seen_at)
        age_ok = posted_at is not None and posted_at >= age_cutoff
        loc_ok = (
            campaign.location_scope != "eligible_only"
            or job.location_eligibility == "eligible"
        )

        # Lookup latest preloaded JobMatch for this exact resume_profile_id, or score bounded inline
        match = latest_match_by_job.get(job.id)
        if match is None:
            if (not age_ok or not loc_ok) and (campaign.target_all_matching_companies or len(open_jobs) > 200):
                continue
            if inline_scored >= max_inline_scores:
                continue
            match = await score_and_persist_job(
                db,
                job=job,
                resume=resume,
                weights=score_weights,
                threshold=campaign.minimum_match_score,
            )
            latest_match_by_job[job.id] = match
            inline_scored += 1

        max_score = getattr(campaign, "maximum_match_score", None)
        score_ok = match.total_score >= campaign.minimum_match_score and (
            max_score is None or match.total_score <= max_score
        )

        if not age_ok:
            elig_status = "expired_age"
            inelig_reason = f"Posted more than {campaign.max_job_age_days} days ago"
        elif not loc_ok:
            elig_status = "location_ineligible"
            inelig_reason = f"location_eligibility={job.location_eligibility}"
        elif match.total_score < campaign.minimum_match_score:
            elig_status = "below_threshold"
            inelig_reason = f"Match score {match.total_score:.1f}% < {campaign.minimum_match_score:.1f}%"
        elif not score_ok and max_score is not None:
            elig_status = "above_max_threshold"
            inelig_reason = f"Match score {match.total_score:.1f}% > {max_score:.1f}%"
        else:
            elig_status = "eligible"
            inelig_reason = None

        existing_rcm = existing_rcm_by_job.get(job.id)

        evidence = {
            "total_score": match.total_score,
            "skills_score": match.skills_score,
            "responsibilities_score": match.responsibilities_score,
            "experience_score": match.experience_score,
            "title_score": match.title_score,
            "matched_skills": match.matched_skills_json,
            "missing_skills": match.missing_skills_json,
            "mandatory_blockers": match.mandatory_blockers_json,
            "profile_version": resume.version,
        }
        if existing_rcm is None:
            db.add(
                ReferralCampaignJobMatch(
                    owner_id=campaign.owner_id,
                    campaign_id=campaign.id,
                    job_posting_id=job.id,
                    company_id=job.company_id,
                    resume_profile_id=resume.id,
                    job_match_id=match.id,
                    match_score=match.total_score,
                    score_evidence_json=evidence,
                    job_posted_at_snapshot=posted_at,
                    job_title_snapshot=job.title,
                    company_name_snapshot=comp_name,
                    job_url_snapshot=job.apply_url or job.job_url,
                    eligibility_status=elig_status,
                    ineligibility_reason=inelig_reason,
                    evaluated_at=current_now,
                )
            )
        elif existing_rcm.eligibility_status != "excluded":
            existing_rcm.match_score = match.total_score
            existing_rcm.score_evidence_json = evidence
            existing_rcm.eligibility_status = elig_status
            existing_rcm.ineligibility_reason = inelig_reason
            existing_rcm.evaluated_at = current_now

        if elig_status == "eligible" and (
            existing_rcm is None or existing_rcm.eligibility_status != "excluded"
        ):
            jobs_eligible += 1
            qualifying_jobs_by_company.setdefault(job.company_id, []).append(
                (match.total_score, job, match)
            )

    await db.flush()

    # Sort each company's qualifying jobs highest match score first
    for cid in qualifying_jobs_by_company:
        qualifying_jobs_by_company[cid].sort(key=lambda tup: tup[0], reverse=True)

    user = await db.get(User, campaign.owner_id)
    sender_name = (user.full_name or user.username) if user else "Applicant"
    policy_engine = OutreachPolicyEngine()

    recipients_eligible = 0
    messages_created = 0
    messages_blocked = 0
    auto_approved_ids: list[int] = []

    for cid, scored_jobs in qualifying_jobs_by_company.items():
        top_score, top_job, top_match = scored_jobs[0]
        comp = company_cache.get(cid) or await db.get(Company, cid)

        contacts = (
            (
                await db.execute(
                    select(Contact)
                    .where(
                        Contact.owner_id == campaign.owner_id,
                        Contact.company_id == cid,
                        Contact.eligibility_status == "verified",
                        Contact.relationship_label != "do_not_contact",
                    )
                    .order_by(Contact.id.asc())
                )
            )
            .scalars()
            .all()
        )
        if not contacts:
            continue

        allowed_domains = await _resolve_allowed_company_domains(
            db, company_id=cid, company=comp
        )

        tailor_run_id: str | None = None
        if campaign.attach_tailored_pdf:
            tailor_run_id = (
                await db.execute(
                    select(TailoringRunModel.id)
                    .where(
                        TailoringRunModel.owner_id == campaign.owner_id,
                        TailoringRunModel.job_posting_id == top_job.id,
                        TailoringRunModel.run_status == "completed",
                    )
                    .order_by(desc(TailoringRunModel.pdf_ready), desc(TailoringRunModel.started_at))
                    .limit(1)
                )
            ).scalar_one_or_none()

        for contact in contacts:
            candidate_emails = (
                await db.execute(
                    select(ContactEmail.normalized_email)
                    .where(ContactEmail.contact_id == contact.id)
                    .order_by(desc(ContactEmail.is_primary), ContactEmail.id.asc())
                )
            ).scalars().all()
            primary_email: str | None = None
            for cand in candidate_emails:
                dom = _extract_email_domain(cand)
                if not dom or _is_freemail_or_disposable(dom):
                    continue
                if _is_role_or_noreply_email(cand):
                    continue
                if allowed_domains and not _email_matches_allowed_domains(dom, allowed_domains):
                    continue
                primary_email = cand
                break
            if not primary_email:
                continue

            rec = (
                await db.execute(
                    select(OutreachRecipient).where(
                        OutreachRecipient.campaign_id == campaign.id,
                        OutreachRecipient.normalized_email == primary_email,
                    )
                )
            ).scalar_one_or_none()
            if rec is None:
                rec = OutreachRecipient(
                    owner_id=campaign.owner_id,
                    campaign_id=campaign.id,
                    contact_id=contact.id,
                    normalized_email=primary_email,
                    company_id=cid,
                    selected_job_id=top_job.id,
                    selected_job_title_snapshot=top_job.title,
                    tailoring_run_id=tailor_run_id,
                    status="pending",
                    relevance_score=top_score,
                    sender_email_account_id=(
                        None
                        if len(getattr(campaign, "sender_account_ids_json", None) or []) > 1
                        else campaign.sender_email_account_id
                    ),
                )
                db.add(rec)
                await db.flush()

            # Do not generate a new initial message if recipient already has an initial message in this campaign
            existing_initial = (
                await db.execute(
                    select(OutreachMessage.id).where(
                        OutreachMessage.recipient_id == rec.id,
                        OutreachMessage.sequence_step == 0,
                        OutreachMessage.status != "cancelled",
                    )
                )
            ).scalar_one_or_none()
            if existing_initial is not None:
                continue

            use_auto = (
                campaign.sending_mode in ("authorized_automatic", "both")
                and campaign.auto_send_authorized
                and campaign.auto_send_revoked_at is None
            )
            exec_mode = "authorized_automatic" if use_auto else "manual_approval"

            decision = await policy_engine.evaluate_send(
                db,
                campaign=campaign,
                recipient=rec,
                contact=contact,
                job=top_job,
                sequence_step=0,
                execution_mode=exec_mode,
                require_send_auth=use_auto,
                now=current_now,
            )
            if not decision.allowed:
                rec.eligibility_reason = f"{decision.code}: {decision.reason}"
                if decision.code == "OUTREACH_RECIPIENT_SUPPRESSED":
                    rec.status = "suppressed"
                messages_blocked += 1
                continue

            recipients_eligible += 1
            draft = await generate_personalized_draft(
                db,
                campaign=campaign,
                contact=contact,
                company=comp,
                job=top_job,
                resume=resume,
                job_match=top_match,
                sender_name=sender_name,
                use_llm=use_llm,
            )
            draft_warnings = list(draft.warnings)
            missing_tailored_pdf = bool(campaign.attach_tailored_pdf and not tailor_run_id)
            if missing_tailored_pdf:
                draft_warnings.append("Tailored resume PDF not ready yet for this job")
            msg_idem = (
                f"initial:{campaign.owner_id}:{campaign.campaign_type}:{primary_email}:{top_job.id}:{campaign.id}"
            )
            msg_status = "approved" if (use_auto and not missing_tailored_pdf) else "needs_approval"
            if decision.email_account is not None and rec.sender_email_account_id is None:
                rec.sender_email_account_id = decision.email_account.id

            existing_by_idem = (
                await db.execute(
                    select(OutreachMessage).where(OutreachMessage.idempotency_key == msg_idem)
                )
            ).scalar_one_or_none()
            if existing_by_idem is not None:
                if existing_by_idem.status != "cancelled":
                    continue
                existing_by_idem.email_account_id = (
                    decision.email_account.id if decision.email_account else None
                )
                existing_by_idem.job_posting_id = top_job.id
                existing_by_idem.tailoring_run_id = tailor_run_id
                existing_by_idem.execution_mode = exec_mode
                existing_by_idem.status = msg_status
                existing_by_idem.subject = draft.subject
                existing_by_idem.body_text = draft.body_text
                existing_by_idem.body_html = draft.body_html
                existing_by_idem.fact_refs_json = draft.fact_refs
                existing_by_idem.warnings_json = draft_warnings
                existing_by_idem.payload_hash = compute_payload_hash(
                    draft.subject, draft.body_text
                )
                existing_by_idem.error_message = None
                existing_by_idem.attempt_count = 0
                existing_by_idem.next_retry_at = None
                msg = existing_by_idem
            else:
                msg = OutreachMessage(
                    owner_id=campaign.owner_id,
                    campaign_id=campaign.id,
                    recipient_id=rec.id,
                    email_account_id=decision.email_account.id if decision.email_account else None,
                    job_posting_id=top_job.id,
                    tailoring_run_id=tailor_run_id,
                    sequence_step=0,
                    message_kind="initial",
                    execution_mode=exec_mode,
                    status=msg_status,
                    subject=draft.subject,
                    body_text=draft.body_text,
                    body_html=draft.body_html,
                    fact_refs_json=draft.fact_refs,
                    warnings_json=draft_warnings,
                    payload_hash=compute_payload_hash(draft.subject, draft.body_text),
                    idempotency_key=msg_idem,
                )
                db.add(msg)
            await db.flush()
            rec.status = "drafted"
            messages_created += 1
            if msg_status == "approved":
                auto_approved_ids.append(msg.id)

    campaign.last_discovery_at = current_now
    next_disc = current_now + timedelta(days=campaign.weekly_interval_days)
    if exp is not None and next_disc > exp:
        next_disc = exp
    campaign.next_discovery_at = next_disc

    run_log.status = "completed"
    run_log.finished_at = utcnow()
    run_log.jobs_scanned = jobs_scanned
    run_log.jobs_eligible = jobs_eligible
    run_log.recipients_eligible = recipients_eligible
    run_log.messages_created = messages_created
    run_log.messages_blocked = messages_blocked

    await record_audit(
        db,
        owner_id=campaign.owner_id,
        campaign_id=campaign.id,
        event_type="campaign.discovery_completed",
        entity_type="outreach_campaign_run",
        entity_id=run_log.id,
        summary=(
            f"Scanned {jobs_scanned} jobs, eligible={jobs_eligible}, "
            f"drafts={messages_created}, blocked={messages_blocked}"
        ),
    )
    await db.flush()
    return {
        "status": "completed",
        "run_id": run_log.id,
        "jobs_scanned": jobs_scanned,
        "jobs_eligible": jobs_eligible,
        "recipients_eligible": recipients_eligible,
        "messages_created": messages_created,
        "messages_blocked": messages_blocked,
        "auto_approved_message_ids": auto_approved_ids,
    }
