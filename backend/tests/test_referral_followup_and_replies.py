"""Phase 4 & 5 tests: frozen-clock 30d referral cadence, top-job cooldown, follow-ups, replies, and expiry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage as StdEmailMessage

import pytest
from sqlalchemy import select

from app.mail.adapters import FetchedRawMessage
from app.mail.models import EmailMessage
from app.mail.sync_service import connect_email_account, sync_email_account
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.outreach.campaign_service import activate_campaign, authorize_auto_send, create_campaign
from app.outreach.contact_service import is_email_suppressed, upsert_contact
from app.outreach.delivery_service import deliver_outreach_message
from app.outreach.followup_engine import cancel_pending_followups, process_due_followups
from app.outreach.models import (
    OutreachFollowup,
    OutreachMessage,
    OutreachOutcome,
    OutreachRecipient,
    ReferralCampaignJobMatch,
)
from app.outreach.referral_engine import run_referral_discovery
from app.outreach.reply_classifier import handle_inbound_reply_or_bounce
from app.services.auth_service import ensure_admin_user
from app.services.company_service import create_company
from app.services.resume_service import ensure_default_resume
from tests.test_mail_sync_and_send import FakeMailAdapter


@pytest.mark.asyncio
async def test_frozen_clock_weekly_referral_top_job_followup_and_fixed_30d_expiry(db_session):
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    user, _ = await ensure_admin_user(db_session, "refuser", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    adapter = FakeMailAdapter()
    acct, _ = await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="koushik@gmail.com",
        app_password="abcd efgh ijkl mnop",
        display_name="Koushik",
        adapter=adapter,
    )

    comp = await create_company(
        db_session, name="Nvidia", careers_url="https://nvidia.com/careers", source_type="nvidia"
    )
    # Two qualifying jobs at Nvidia (92% and 78%), plus one 60% job
    j_high = JobPosting(
        company_id=comp.id,
        company_source_id=comp.sources[0].id,
        source_job_id="NV-92",
        fingerprint="nv-92",
        content_hash="ch-92",
        title="Senior Python Backend Engineer",
        status="open",
        location_eligibility="eligible",
        source_published_at=t0 - timedelta(days=5),
    )
    j_mid = JobPosting(
        company_id=comp.id,
        company_source_id=comp.sources[0].id,
        source_job_id="NV-78",
        fingerprint="nv-78",
        content_hash="ch-78",
        title="Software Engineer",
        status="open",
        location_eligibility="eligible",
        source_published_at=t0 - timedelta(days=3),
    )
    j_low = JobPosting(
        company_id=comp.id,
        company_source_id=comp.sources[0].id,
        source_job_id="NV-60",
        fingerprint="nv-60",
        content_hash="ch-60",
        title="Kernel Graphics Architect",
        status="open",
        location_eligibility="eligible",
        source_published_at=t0 - timedelta(days=2),
    )
    db_session.add_all([j_high, j_mid, j_low])
    await db_session.flush()

    db_session.add_all(
        [
            JobMatch(
                job_posting_id=j_high.id,
                resume_profile_id=resume.id,
                profile_version=resume.version,
                total_score=92.0,
                skills_score=95,
                responsibilities_score=90,
                experience_score=90,
                title_score=90,
            ),
            JobMatch(
                job_posting_id=j_mid.id,
                resume_profile_id=resume.id,
                profile_version=resume.version,
                total_score=78.0,
                skills_score=80,
                responsibilities_score=75,
                experience_score=80,
                title_score=75,
            ),
            JobMatch(
                job_posting_id=j_low.id,
                resume_profile_id=resume.id,
                profile_version=resume.version,
                total_score=60.0,
                skills_score=60,
                responsibilities_score=60,
                experience_score=60,
                title_score=60,
            ),
        ]
    )
    await db_session.flush()

    # Two verified employees + one imap_discovered pending_review employee
    emp1, _ = await upsert_contact(
        db_session, owner_id=user.id, email="emp1@nvidia.com", full_name="Emp One", company_id=comp.id, source="user_supplied"
    )
    emp2, _ = await upsert_contact(
        db_session, owner_id=user.id, email="emp2@nvidia.com", full_name="Emp Two", company_id=comp.id, source="csv_import"
    )
    await upsert_contact(
        db_session, owner_id=user.id, email="unconfirmed@nvidia.com", full_name="Pending", company_id=comp.id, source="imap_discovered"
    )

    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Dec 2026 Referrals",
        campaign_type="job_referral",
        sending_mode="authorized_automatic",
        sender_email_account_id=acct.id,
        resume_profile_id=resume.id,
        company_ids=[comp.id],
    )
    await activate_campaign(db_session, camp, actor_user_id=user.id, now=t0)
    await authorize_auto_send(db_session, camp, actor_user_id=user.id, now=t0)
    original_expiry = camp.expires_at
    assert original_expiry == t0 + timedelta(days=30)

    # Week 1 discovery at T0
    disc1 = await run_referral_discovery(db_session, camp.id, now=t0)
    assert disc1["status"] == "completed"
    assert disc1["jobs_eligible"] == 2
    assert disc1["messages_created"] == 2  # emp1 + emp2; unconfirmed excluded; 1 top job each

    # Running discovery again in the same week slot is idempotent (already_ran)
    disc_dup = await run_referral_discovery(db_session, camp.id, now=t0 + timedelta(hours=1))
    assert disc_dup["status"] == "already_ran"

    # Deliver both initial messages at T0
    for mid in disc1["auto_approved_message_ids"]:
        dres = await deliver_outreach_message(db_session, mid, adapter=adapter, now=t0)
        assert dres["status"] == "sent"

    # Verify both recipients selected highest-scoring job (NV-92) and have Day 7 & Day 14 follow-ups
    recs = (
        await db_session.execute(
            select(OutreachRecipient).where(OutreachRecipient.campaign_id == camp.id)
        )
    ).scalars().all()
    assert len(recs) == 2
    assert all(r.selected_job_id == j_high.id for r in recs)

    fus = (
        await db_session.execute(select(OutreachFollowup).where(OutreachFollowup.campaign_id == camp.id))
    ).scalars().all()
    assert len(fus) == 4  # 2 steps (Day 7 & Day 14) x 2 recipients

    # Day 3: emp1 replies offering a referral -> cancels emp1's pending follow-ups!
    emp1_rec = next(r for r in recs if r.normalized_email == "emp1@nvidia.com")
    emp2_rec = next(r for r in recs if r.normalized_email == "emp2@nvidia.com")
    emp1_initial = (
        await db_session.execute(
            select(OutreachMessage).where(OutreachMessage.recipient_id == emp1_rec.id)
        )
    ).scalar_one()

    reply_msg = StdEmailMessage()
    reply_msg["Message-ID"] = "<reply-emp1@nvidia.com>"
    reply_msg["In-Reply-To"] = emp1_initial.rfc_message_id
    reply_msg["From"] = "Emp One <emp1@nvidia.com>"
    reply_msg["To"] = "koushik@gmail.com"
    reply_msg["Subject"] = f"Re: {emp1_initial.subject}"
    reply_msg.set_content("Happy to refer you! I submitted your referral today.")
    adapter.inbox_messages.append(FetchedRawMessage(uid=1, raw_bytes=reply_msg.as_bytes()))

    async def _inbound_hook(db, em, parsed, a):
        await handle_inbound_reply_or_bounce(db, em, parsed, a)

    await sync_email_account(db_session, acct, adapter=adapter, on_inbound_reply=_inbound_hook)

    emp1_fus = (
        await db_session.execute(
            select(OutreachFollowup).where(OutreachFollowup.recipient_id == emp1_rec.id)
        )
    ).scalars().all()
    assert all(f.status == "cancelled" for f in emp1_fus)

    outcomes = (
        await db_session.execute(select(OutreachOutcome).where(OutreachOutcome.campaign_id == camp.id))
    ).scalars().all()
    assert any(o.outcome_type == "referral_offered" for o in outcomes)

    # Day 7 (Week 2): New 95% job appears, PLUS Day 7 follow-up runs for emp2 ONLY
    t_week2 = t0 + timedelta(days=7)
    j_new_w2 = JobPosting(
        company_id=comp.id,
        company_source_id=comp.sources[0].id,
        source_job_id="NV-95",
        fingerprint="nv-95",
        content_hash="ch-95",
        title="Staff Distributed Systems Engineer",
        status="open",
        location_eligibility="eligible",
        source_published_at=t_week2 - timedelta(days=1),
    )
    db_session.add(j_new_w2)
    await db_session.flush()
    db_session.add(
        JobMatch(
            job_posting_id=j_new_w2.id,
            resume_profile_id=resume.id,
            profile_version=resume.version,
            total_score=95.0,
            skills_score=95,
            responsibilities_score=95,
            experience_score=95,
            title_score=95,
        )
    )
    await db_session.flush()

    disc2 = await run_referral_discovery(db_session, camp.id, now=t_week2)
    assert disc2["status"] == "completed"
    # New discovery does NOT extend expires_at!
    assert camp.expires_at == original_expiry
    # Existing contacted emp1 & emp2 do NOT get re-emailed initial outreach weekly
    assert disc2["messages_created"] == 0

    # Process Day 7 due follow-ups: emp2 step 1 is prepared & sent in original thread
    fu_res = await process_due_followups(db_session, campaign_id=camp.id, now=t_week2)
    assert len(fu_res["prepared_message_ids"]) == 1
    fu_msg_id = fu_res["prepared_message_ids"][0]
    fu_deliver = await deliver_outreach_message(db_session, fu_msg_id, adapter=adapter, now=t_week2)
    assert fu_deliver["status"] == "sent"
    assert fu_deliver["email_thread_id"] == emp2_rec.email_thread_id

    fu_em = (
        await db_session.execute(
            select(EmailMessage).where(
                EmailMessage.id == (await db_session.get(OutreachMessage, fu_msg_id)).email_message_id
            )
        )
    ).scalar_one()
    assert fu_em.in_reply_to is not None
    assert fu_em.subject.startswith("Re:")

    # Day 14: job closes before follow-up -> cancels emp2 step 2!
    t_week3 = t0 + timedelta(days=14)
    j_high.status = "closed"
    await db_session.flush()
    fu_res2 = await process_due_followups(db_session, campaign_id=camp.id, now=t_week3)
    assert fu_res2["cancelled"] >= 1

    # Day 30: Campaign expires, stops discovery, preserves history
    t_exp = t0 + timedelta(days=30)
    disc_exp = await run_referral_discovery(db_session, camp.id, now=t_exp)
    assert disc_exp["status"] == "expired"
    assert camp.status == "expired"
    # Match & outcome history preserved
    rcm_count = len(
        (
            await db_session.execute(
                select(ReferralCampaignJobMatch).where(
                    ReferralCampaignJobMatch.campaign_id == camp.id
                )
            )
        )
        .scalars()
        .all()
    )
    assert rcm_count == 4


@pytest.mark.asyncio
async def test_bounce_suppresses_and_cancels_followups(db_session):
    t0 = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
    user, _ = await ensure_admin_user(db_session, "bncuser", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    adapter = FakeMailAdapter()
    acct, _ = await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="bnc@gmail.com",
        app_password="abcd efgh ijkl mnop",
        adapter=adapter,
    )
    comp = await create_company(
        db_session, name="BounceCo", careers_url="https://bounceco.com/jobs", source_type="greenhouse"
    )
    job = JobPosting(
        company_id=comp.id,
        company_source_id=comp.sources[0].id,
        fingerprint="fp-bnc-1",
        content_hash="ch-bnc-1",
        title="Backend Dev",
        status="open",
        location_eligibility="eligible",
        source_published_at=t0 - timedelta(days=1),
    )
    db_session.add(job)
    await db_session.flush()
    db_session.add(
        JobMatch(
            job_posting_id=job.id,
            resume_profile_id=resume.id,
            profile_version=resume.version,
            total_score=85.0,
            skills_score=85,
            responsibilities_score=85,
            experience_score=85,
            title_score=85,
        )
    )
    await upsert_contact(
        db_session, owner_id=user.id, email="bad@bounceco.com", full_name="Bad", company_id=comp.id
    )
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="BounceCamp",
        sending_mode="authorized_automatic",
        sender_email_account_id=acct.id,
        resume_profile_id=resume.id,
        company_ids=[comp.id],
    )
    await activate_campaign(db_session, camp, actor_user_id=user.id, now=t0)
    await authorize_auto_send(db_session, camp, actor_user_id=user.id, now=t0)
    disc = await run_referral_discovery(db_session, camp.id, now=t0)
    await deliver_outreach_message(db_session, disc["auto_approved_message_ids"][0], adapter=adapter, now=t0)

    # DSN bounce arrives
    dsn = StdEmailMessage()
    dsn["Message-ID"] = "<dsn-1@googlemail.com>"
    dsn["From"] = "Mail Delivery Subsystem <mailer-daemon@googlemail.com>"
    dsn["To"] = "bnc@gmail.com"
    dsn["X-Failed-Recipients"] = "bad@bounceco.com"
    dsn["Subject"] = "Delivery Status Notification (Failure)"
    dsn.set_content("550 5.1.1 The email account bad@bounceco.com does not exist.")
    adapter.inbox_messages.append(FetchedRawMessage(uid=99, raw_bytes=dsn.as_bytes()))

    async def _hook(db, em, parsed, a):
        await handle_inbound_reply_or_bounce(db, em, parsed, a)

    await sync_email_account(db_session, acct, adapter=adapter, on_inbound_reply=_hook)
    assert await is_email_suppressed(db_session, owner_id=user.id, normalized_email="bad@bounceco.com")
    fus = (
        await db_session.execute(select(OutreachFollowup).where(OutreachFollowup.campaign_id == camp.id))
    ).scalars().all()
    assert all(f.status == "cancelled" for f in fus)
    assert await cancel_pending_followups(db_session, campaign_id=camp.id) == 0
