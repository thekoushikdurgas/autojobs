"""Targeted tests for outreach contact-company domain matching and personalization quality."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["REDIS_URL"] = "redis://127.0.0.1:0/0"
os.environ["APP_ENV"] = "test"
os.environ["COOKIE_SECURE"] = "false"
os.environ["DEBUG"] = "true"

from app.models import Base  # noqa: I001 - must precede app.mail.models to avoid circular import
from app.mail.models import CompanyDomain, EmailAccount
from app.models.company import Company
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.outreach.api import list_outreach_messages
from app.outreach.campaign_service import activate_campaign, create_campaign
from app.outreach.contact_service import upsert_contact
from app.outreach.models import Contact, ContactEmail, OutreachMessage, OutreachRecipient
from app.outreach.personalizer import (
    build_deterministic_draft,
    format_skills_list,
    sanitize_contact_title,
)
from app.outreach.referral_engine import _is_role_or_noreply_email, run_referral_discovery
from app.services.auth_service import ensure_admin_user
from app.services.company_service import create_company
from app.services.resume_service import ensure_default_resume
from app.services.settings_service import ensure_default_settings


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        await ensure_default_settings(session)
        await ensure_default_resume(session)
        await session.commit()
        yield session

    await engine.dispose()


async def _seed_email_account(
    db: AsyncSession, owner_id: int, email: str = "sender@example.com"
) -> EmailAccount:
    acct = EmailAccount(
        owner_id=owner_id,
        provider="gmail",
        email_address=email,
        display_name="Sender",
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        imap_host="imap.gmail.com",
        imap_port=993,
        encrypted_credential="secret",
        status="active",
    )
    db.add(acct)
    await db.flush()
    return acct


@pytest.mark.asyncio
async def test_referral_discovery_filters_freemail_disposable_and_wrong_domain_contacts(
    db_session: AsyncSession,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "domain_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    acct = await _seed_email_account(db_session, user.id)

    vercel = await create_company(
        db_session,
        name="Vercel",
        careers_url="https://vercel.com/careers",
        source_type="greenhouse",
    )
    db_session.add(
        CompanyDomain(
            company_id=vercel.id,
            domain="vercel.com",
            domain_type="primary",
            verification_status="verified",
            source="manual",
            confidence_score=1.0,
            is_active=True,
        )
    )
    vercel_job = JobPosting(
        company_id=vercel.id,
        company_source_id=vercel.sources[0].id,
        source_job_id="VERCEL-1",
        fingerprint="fp-vercel-1",
        content_hash="ch-vercel-1",
        title="Backend Engineer",
        status="open",
        location_eligibility="eligible",
        source_published_at=now - timedelta(days=1),
    )
    db_session.add(vercel_job)
    await db_session.flush()
    db_session.add(
        JobMatch(
            job_posting_id=vercel_job.id,
            resume_profile_id=resume.id,
            profile_version=resume.version,
            total_score=85.0,
            skills_score=85,
            responsibilities_score=85,
            experience_score=85,
            title_score=85,
        )
    )

    # Bad contacts linked to Vercel: wrong domains + freemail + disposable
    for idx, bad_email in enumerate(
        [
            "alex@mongodb.com",
            "sam@harness.io",
            "pat@gmail.com",
            "kim@yahoo.com",
            "lee@outlook.com",
            "disp@mailinator.com",
            "fake@not-vercel.com",
        ]
    ):
        await upsert_contact(
            db_session,
            owner_id=user.id,
            company_id=vercel.id,
            full_name=f"Bad {idx}",
            email=bad_email,
            eligibility_status="verified",
        )

    # Valid corporate Vercel contact (and subdomain contact)
    await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=vercel.id,
        full_name="Valid Vercel",
        email="alice@vercel.com",
        eligibility_status="verified",
    )
    await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=vercel.id,
        full_name="Subdomain Vercel",
        email="bob@eng.vercel.com",
        eligibility_status="verified",
    )

    # Contact whose primary email is freemail, but secondary email is corporate @vercel.com
    multi_contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=vercel.id,
        full_name="Multi Email",
        email="multi@proton.me",
        eligibility_status="verified",
    )
    db_session.add(
        ContactEmail(
            owner_id=user.id,
            contact_id=multi_contact.id,
            email="multi@vercel.com",
            normalized_email="multi@vercel.com",
            is_primary=False,
            verification_status="verified",
        )
    )
    await db_session.flush()

    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Vercel Referral",
        campaign_type="job_referral",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[vercel.id],
    )
    await activate_campaign(db_session, campaign=camp, actor_user_id=user.id)

    res = await run_referral_discovery(db_session, campaign_id=camp.id, use_llm=False, now=now)
    assert res["messages_created"] == 3

    recipients = (
        (
            await db_session.execute(
                select(OutreachRecipient.normalized_email).where(
                    OutreachRecipient.campaign_id == camp.id
                )
            )
        )
        .scalars()
        .all()
    )
    assert set(recipients) == {"alice@vercel.com", "bob@eng.vercel.com", "multi@vercel.com"}


@pytest.mark.asyncio
async def test_referral_discovery_ignores_unrelated_inferred_domain_for_chevron(
    db_session: AsyncSession,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "chevron_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    acct = await _seed_email_account(db_session, user.id, "chevsender@example.com")

    chevron = await create_company(
        db_session,
        name="Chevron",
        careers_url="https://chevron.wd5.myworkdayjobs.com/jobs",
        source_type="workday",
    )
    db_session.add_all(
        [
            CompanyDomain(
                company_id=chevron.id,
                domain="chevron.com",
                domain_type="primary",
                verification_status="verified",
                source="manual",
                confidence_score=1.0,
                is_active=True,
            ),
            CompanyDomain(
                company_id=chevron.id,
                domain="texasindustrialchoice.com",
                domain_type="secondary",
                verification_status="inferred",
                source="ai_ark",
                confidence_score=0.4,
                is_active=True,
            ),
        ]
    )
    job = JobPosting(
        company_id=chevron.id,
        company_source_id=chevron.sources[0].id,
        source_job_id="CHEV-1",
        fingerprint="fp-chev-1",
        content_hash="ch-chev-1",
        title="Data Engineer",
        status="open",
        location_eligibility="eligible",
        source_published_at=now - timedelta(days=1),
    )
    db_session.add(job)
    await db_session.flush()
    db_session.add(
        JobMatch(
            job_posting_id=job.id,
            resume_profile_id=resume.id,
            profile_version=resume.version,
            total_score=82.0,
            skills_score=80,
            responsibilities_score=80,
            experience_score=85,
            title_score=83,
        )
    )

    await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=chevron.id,
        full_name="Wrong Domain",
        email="rep@texasindustrialchoice.com",
        eligibility_status="verified",
    )
    await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=chevron.id,
        full_name="Right Domain",
        email="eng@chevron.com",
        eligibility_status="verified",
    )

    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Chevron Referral",
        campaign_type="job_referral",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[chevron.id],
    )
    await activate_campaign(db_session, campaign=camp, actor_user_id=user.id)

    res = await run_referral_discovery(db_session, campaign_id=camp.id, use_llm=False, now=now)
    assert res["messages_created"] == 1

    msgs = (
        (
            await db_session.execute(
                select(OutreachRecipient.normalized_email)
                .join(OutreachMessage, OutreachMessage.recipient_id == OutreachRecipient.id)
                .where(OutreachMessage.campaign_id == camp.id)
            )
        )
        .scalars()
        .all()
    )
    assert msgs == ["eng@chevron.com"]


def test_personalizer_sanitizes_generic_titles_and_formats_skills():
    assert sanitize_contact_title("Owner") is None
    assert sanitize_contact_title("owner") is None
    assert sanitize_contact_title("Self-Employed") is None
    assert sanitize_contact_title("N/A") is None
    assert sanitize_contact_title("senior software engineer") == "Senior Software Engineer"
    assert sanitize_contact_title("Staff iOS Engineer") == "Staff iOS Engineer"

    assert format_skills_list(["javascript", "python", "sql", "SQL", "fastapi"]) == [
        "JavaScript",
        "Python",
        "SQL",
        "FastAPI",
    ]


@pytest.mark.asyncio
async def test_build_deterministic_draft_avoids_owner_title_and_formats_skills(
    db_session: AsyncSession,
):
    user, _ = await ensure_admin_user(db_session, "pers_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    resume.skills_json = ["javascript", "python", "sql"]
    resume.years_of_experience = 5

    comp = Company(
        name="Take-Two Interactive Software",
        slug="take-two-interactive-software",
        careers_url="https://www.take2games.com/careers",
    )
    contact = Contact(
        id=1,
        owner_id=user.id,
        company_id=1,
        full_name="Jordan Doe",
        first_name="Jordan",
        job_title="Owner",
        relationship_label="cold",
    )
    job = JobPosting(
        id=1,
        company_id=1,
        company_source_id=1,
        source_job_id="TT-42",
        fingerprint="fp-tt-42",
        content_hash="ch-tt-42",
        title="Backend Engineer",
        apply_url="https://www.take2games.com/jobs/42",
    )
    job_match = JobMatch(
        id=1,
        job_posting_id=1,
        resume_profile_id=resume.id,
        profile_version=resume.version,
        total_score=88.0,
        skills_score=90,
        responsibilities_score=85,
        experience_score=88,
        title_score=89,
        matched_skills_json=["javascript", "python", "sql"],
    )
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Take-Two Referral",
        campaign_type="job_referral",
        sending_mode="manual_approval",
    )

    draft = build_deterministic_draft(
        campaign=camp,
        contact=contact,
        company=comp,
        job=job,
        resume=resume,
        job_match=job_match,
        sender_name="Durga",
    )
    assert "Owner" not in draft.body_text
    assert "I noticed your team's work at Take-Two Interactive Software" in draft.body_text
    assert "JavaScript, Python, SQL" in draft.body_text
    assert "javascript, python, sql" not in draft.body_text


def test_is_role_or_noreply_email():
    for addr in [
        "noreply@acme.com",
        "No-Reply@acme.com",
        "donotreply@acme.com",
        "do-not-reply@acme.com",
        "receipts@acme.com",
        "support+vip@acme.com",
        "notifications.daily@acme.com",
        "announcements@acme.com",
        "billing@acme.com",
        "mailer-daemon@acme.com",
        "postmaster@acme.com",
        "bounce@acme.com",
        "unsubscribe@acme.com",
        "info@acme.com",
        "hello@acme.com",
        "contact@acme.com",
        "sales@acme.com",
        "marketing@acme.com",
        "careers@acme.com",
        "jobs@acme.com",
        "hr.team@acme.com",
        "recruiting+swe@acme.com",
        "talent@acme.com",
        "team@acme.com",
        "admin@acme.com",
        "newsletter@acme.com",
    ]:
        assert _is_role_or_noreply_email(addr) is True, addr

    for personal in [
        "alice@acme.com",
        "hroberts@acme.com",
        "teamurphy@acme.com",
        "steve.jobs@acme.com",
        "invalid-email",
        "",
    ]:
        assert _is_role_or_noreply_email(personal) is False, personal


@pytest.mark.asyncio
async def test_referral_discovery_excludes_role_and_noreply_emails(
    db_session: AsyncSession,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "role_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    acct = await _seed_email_account(db_session, user.id, "rolesender@example.com")

    comp = await create_company(
        db_session,
        name="RoleFilterCo",
        careers_url="https://rolefilter.com/careers",
        source_type="greenhouse",
    )
    db_session.add(
        CompanyDomain(
            company_id=comp.id,
            domain="rolefilter.com",
            domain_type="primary",
            verification_status="verified",
            source="manual",
            confidence_score=1.0,
            is_active=True,
        )
    )
    job = JobPosting(
        company_id=comp.id,
        company_source_id=comp.sources[0].id,
        source_job_id="RF-1",
        fingerprint="fp-rf-1",
        content_hash="ch-rf-1",
        title="Platform Engineer",
        status="open",
        location_eligibility="eligible",
        source_published_at=now - timedelta(days=1),
    )
    db_session.add(job)
    await db_session.flush()
    db_session.add(
        JobMatch(
            job_posting_id=job.id,
            resume_profile_id=resume.id,
            profile_version=resume.version,
            total_score=86.0,
            skills_score=86,
            responsibilities_score=86,
            experience_score=86,
            title_score=86,
        )
    )

    for idx, role_addr in enumerate(
        [
            "noreply@rolefilter.com",
            "support+us@rolefilter.com",
            "hr.recruiting@rolefilter.com",
        ]
    ):
        await upsert_contact(
            db_session,
            owner_id=user.id,
            company_id=comp.id,
            full_name=f"Role {idx}",
            email=role_addr,
            eligibility_status="verified",
        )

    await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=comp.id,
        full_name="Alice Real",
        email="alice@rolefilter.com",
        eligibility_status="verified",
    )

    # Contact with role primary email but valid personal secondary email
    fallback_contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=comp.id,
        full_name="Bob Fallback",
        email="careers@rolefilter.com",
        eligibility_status="verified",
    )
    db_session.add(
        ContactEmail(
            owner_id=user.id,
            contact_id=fallback_contact.id,
            email="bob@rolefilter.com",
            normalized_email="bob@rolefilter.com",
            is_primary=False,
            verification_status="verified",
        )
    )
    await db_session.flush()

    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="RoleFilter Referral",
        campaign_type="job_referral",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[comp.id],
    )
    await activate_campaign(db_session, campaign=camp, actor_user_id=user.id)

    res = await run_referral_discovery(db_session, campaign_id=camp.id, use_llm=False, now=now)
    assert res["messages_created"] == 2

    recipients = (
        (
            await db_session.execute(
                select(OutreachRecipient.normalized_email).where(
                    OutreachRecipient.campaign_id == camp.id
                )
            )
        )
        .scalars()
        .all()
    )
    assert set(recipients) == {"alice@rolefilter.com", "bob@rolefilter.com"}


@pytest.mark.asyncio
async def test_list_outreach_messages_respects_offset_pagination(
    db_session: AsyncSession,
):
    user, _ = await ensure_admin_user(db_session, "page_user", "StrongPass123!")
    acct = await _seed_email_account(db_session, user.id, "pagesender@example.com")
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Pagination Campaign",
        campaign_type="job_referral",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
    )
    contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=None,
        full_name="Target Person",
        email="target@example.com",
        eligibility_status="verified",
    )
    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        normalized_email="target@example.com",
        status="pending",
    )
    db_session.add(rec)
    await db_session.flush()

    created_ids: list[int] = []
    for i in range(3):
        msg = OutreachMessage(
            owner_id=user.id,
            campaign_id=camp.id,
            recipient_id=rec.id,
            email_account_id=acct.id,
            sequence_step=i,
            message_kind="initial" if i == 0 else "followup",
            execution_mode="manual_approval",
            status="pending_approval",
            subject=f"Subject {i}",
            body_text=f"Body {i}",
            idempotency_key=f"page-test-{i}",
        )
        db_session.add(msg)
        await db_session.flush()
        created_ids.append(msg.id)

    # Ordered by desc(OutreachMessage.id): [id2, id1, id0]
    page1 = await list_outreach_messages(
        campaign_id=camp.id, status=None, limit=2, offset=0, user=user, db=db_session
    )
    page2 = await list_outreach_messages(
        campaign_id=camp.id, status=None, limit=2, offset=1, user=user, db=db_session
    )
    page3 = await list_outreach_messages(
        campaign_id=camp.id, status=None, limit=2, offset=2, user=user, db=db_session
    )

    assert [m.id for m in page1] == [created_ids[2], created_ids[1]]
    assert [m.id for m in page2] == [created_ids[1], created_ids[0]]
    assert [m.id for m in page3] == [created_ids[0]]
