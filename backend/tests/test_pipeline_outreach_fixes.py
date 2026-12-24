"""Targeted tests for Outreach campaign, delivery, follow-up, reply, and OpenSearch status fixes."""

from __future__ import annotations

import asyncio
import inspect
import os
import time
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
from app.mail.models import EmailAccount, EmailAttachment, EmailMessage, EmailThread
from app.mail.parser import ParsedEmail
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.outreach import api as outreach_api, delivery_service
from app.outreach.campaign_service import activate_campaign, create_campaign
from app.outreach.contact_service import upsert_contact
from app.outreach.delivery_service import (
    TAILORED_PDF_NOT_READY,
    resurrect_transient_blocked_messages,
)
from app.outreach.followup_engine import process_due_followups
from app.outreach.models import (
    OutreachFollowup,
    OutreachMessage,
    OutreachRecipient,
)
from app.outreach.referral_engine import run_referral_discovery
from app.outreach.reply_classifier import handle_inbound_reply_or_bounce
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


async def _seed_email_account(db: AsyncSession, owner_id: int, email: str = "sender@example.com") -> EmailAccount:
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
async def test_referral_discovery_reactivates_cancelled_initial_message(db_session: AsyncSession):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "ref_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    acct = await _seed_email_account(db_session, user.id)

    comp = await create_company(
        db_session,
        name="Acme Corp",
        careers_url="https://acme.example.com/careers",
        source_type="greenhouse",
    )
    job = JobPosting(
        company_id=comp.id,
        company_source_id=comp.sources[0].id,
        source_job_id="ACME-1",
        fingerprint="fp-acme-1",
        content_hash="ch-acme-1",
        title="Software Engineer",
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
            total_score=88.0,
            skills_score=90,
            responsibilities_score=88,
            experience_score=85,
            title_score=90,
        )
    )
    await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=comp.id,
        full_name="Jane Recruiter",
        email="jane@acme.example.com",
        eligibility_status="verified",
    )

    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Acme Referral",
        campaign_type="job_referral",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[comp.id],
    )
    await activate_campaign(db_session, campaign=camp, actor_user_id=user.id)

    res1 = await run_referral_discovery(db_session, campaign_id=camp.id, use_llm=False, now=now)
    assert res1["messages_created"] == 1

    msg = (
        await db_session.execute(
            select(OutreachMessage).where(OutreachMessage.campaign_id == camp.id)
        )
    ).scalar_one()
    msg_id = msg.id
    msg.status = "cancelled"
    await db_session.flush()

    res2 = await run_referral_discovery(
        db_session, campaign_id=camp.id, force=True, use_llm=False, now=now + timedelta(minutes=5)
    )
    assert res2["messages_created"] == 1
    await db_session.refresh(msg)
    assert msg.id == msg_id
    assert msg.status == "needs_approval"


@pytest.mark.asyncio
async def test_resurrect_transient_blocked_messages_includes_tailored_pdf_not_ready(
    db_session: AsyncSession,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "pdf_user", "StrongPass123!")
    acct = await _seed_email_account(db_session, user.id, "pdfsender@example.com")
    comp = await create_company(
        db_session,
        name="Beta Inc",
        careers_url="https://beta.example.com/careers",
        source_type="greenhouse",
    )
    contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=comp.id,
        full_name="Bob Contact",
        email="bob@beta.example.com",
        eligibility_status="verified",
    )
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Beta Referral",
        campaign_type="job_referral",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[comp.id],
    )
    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        normalized_email="bob@beta.example.com",
        company_id=comp.id,
        status="drafted",
    )
    db_session.add(rec)
    await db_session.flush()

    msg = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        sequence_step=0,
        message_kind="initial",
        execution_mode="manual_approval",
        status="blocked",
        subject="Hello",
        body_text="Body",
        payload_hash="hash-pdf-1",
        error_message=f"{TAILORED_PDF_NOT_READY}: Tailored resume PDF is not ready yet for this job",
        idempotency_key="pdf-blocked-msg-1",
    )
    db_session.add(msg)
    await db_session.flush()

    resurrected = await resurrect_transient_blocked_messages(db_session, owner_id=user.id, now=now)
    await db_session.refresh(msg)
    assert resurrected == 1
    assert msg.status == "retry_pending"
    assert msg.next_retry_at is not None


@pytest.mark.asyncio
async def test_process_due_followups_skip_locked_and_existing_msg_status_mapping(
    db_session: AsyncSession,
):
    assert "with_for_update(skip_locked=True)" in inspect.getsource(process_due_followups)

    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "fu_user", "StrongPass123!")
    acct = await _seed_email_account(db_session, user.id, "fusender@example.com")
    comp = await create_company(
        db_session,
        name="Gamma LLC",
        careers_url="https://gamma.example.com/careers",
        source_type="greenhouse",
    )
    contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=comp.id,
        full_name="Sam Contact",
        email="sam@gamma.example.com",
        eligibility_status="verified",
    )
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Gamma Referral",
        campaign_type="cold_outreach",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[comp.id],
    )
    await activate_campaign(db_session, campaign=camp, actor_user_id=user.id)

    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        normalized_email="sam@gamma.example.com",
        company_id=comp.id,
        status="contacted",
    )
    db_session.add(rec)
    await db_session.flush()

    parent_msg = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        sequence_step=0,
        message_kind="initial",
        execution_mode="manual_approval",
        status="sent",
        subject="Intro",
        body_text="Hello",
        payload_hash="hash-parent-1",
        idempotency_key="fu-parent-1",
    )
    existing_sent = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        sequence_step=1,
        message_kind="followup",
        execution_mode="manual_approval",
        status="sent",
        subject="Re: Intro",
        body_text="Follow up 1",
        payload_hash="hash-fu-1",
        idempotency_key=f"msg:followup:{rec.id}:1",
    )
    existing_failed = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        sequence_step=2,
        message_kind="followup",
        execution_mode="manual_approval",
        status="failed",
        subject="Re: Intro",
        body_text="Follow up 2",
        payload_hash="hash-fu-2",
        idempotency_key=f"msg:followup:{rec.id}:2",
    )
    db_session.add_all([parent_msg, existing_sent, existing_failed])
    await db_session.flush()

    fu1 = OutreachFollowup(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        parent_outreach_message_id=parent_msg.id,
        sequence_step=1,
        due_at=now - timedelta(hours=1),
        status="planned",
        idempotency_key=f"followup:{rec.id}:1",
    )
    fu2 = OutreachFollowup(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        parent_outreach_message_id=parent_msg.id,
        sequence_step=2,
        due_at=now - timedelta(minutes=30),
        status="planned",
        idempotency_key=f"followup:{rec.id}:2",
    )
    db_session.add_all([fu1, fu2])
    await db_session.flush()

    await process_due_followups(db_session, owner_id=user.id, now=now)
    await db_session.refresh(fu1)
    await db_session.refresh(fu2)
    assert fu1.status == "sent"
    assert fu1.outreach_message_id == existing_sent.id
    assert fu2.status == "failed"
    assert fu2.outreach_message_id == existing_failed.id


@pytest.mark.asyncio
async def test_ooo_reply_defers_followups_without_cancelling_or_marking_replied(
    db_session: AsyncSession,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "ooo_user", "StrongPass123!")
    acct = await _seed_email_account(db_session, user.id, "ooosender@example.com")
    comp = await create_company(
        db_session,
        name="Delta Co",
        careers_url="https://delta.example.com/careers",
        source_type="greenhouse",
    )
    contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=comp.id,
        full_name="Alex Delta",
        email="alex@delta.example.com",
        eligibility_status="verified",
    )
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Delta Referral",
        campaign_type="cold_outreach",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[comp.id],
    )
    thread = EmailThread(
        owner_id=user.id,
        email_account_id=acct.id,
        subject_normalized="intro",
    )
    db_session.add(thread)
    await db_session.flush()

    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        normalized_email="alex@delta.example.com",
        company_id=comp.id,
        email_thread_id=thread.id,
        status="contacted",
    )
    db_session.add(rec)
    await db_session.flush()

    parent_msg = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        email_thread_id=thread.id,
        sequence_step=0,
        message_kind="initial",
        execution_mode="manual_approval",
        status="sent",
        subject="Intro",
        body_text="Hello",
        payload_hash="hash-ooo-parent",
        idempotency_key="ooo-parent-1",
    )
    db_session.add(parent_msg)
    await db_session.flush()

    fu = OutreachFollowup(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        parent_outreach_message_id=parent_msg.id,
        email_thread_id=thread.id,
        sequence_step=1,
        due_at=now + timedelta(days=1),
        status="planned",
        idempotency_key=f"followup:{rec.id}:1",
    )
    inbound_em = EmailMessage(
        owner_id=user.id,
        email_account_id=acct.id,
        thread_id=thread.id,
        direction="inbound",
        folder_name="INBOX",
        fallback_fingerprint="fp-ooo-1",
        from_email="alex@delta.example.com",
        subject="Automatic reply: Out of Office",
        body_text="I am currently out of office and will return next week.",
        rfc_message_id="<ooo-1@delta.example.com>",
    )
    db_session.add_all([fu, inbound_em])
    await db_session.flush()

    parsed = ParsedEmail(
        rfc_message_id="<ooo-1@delta.example.com>",
        fallback_fingerprint="fp-ooo-1",
        in_reply_to=None,
        references=[],
        from_email="alex@delta.example.com",
        from_name="Alex Delta",
        reply_to_email=None,
        return_path_email=None,
        subject=inbound_em.subject,
        subject_normalized="automatic reply: out of office",
        snippet="I am currently out of office",
        body_text=inbound_em.body_text or "",
        body_html_sanitized=None,
        sent_at=now,
        is_auto_reply=True,
    )
    res = await handle_inbound_reply_or_bounce(
        db_session,
        account=acct,
        email_message=inbound_em,
        parsed=parsed,
        use_llm=False,
    )
    await db_session.refresh(rec)
    await db_session.refresh(fu)

    assert res["intent"] == "ooo"
    assert res["cancelled_followups"] == 0
    assert res["deferred_followups"] == 1
    assert rec.status == "contacted"
    assert rec.reply_received_at is None
    assert fu.status == "planned"
    due_at = fu.due_at if fu.due_at.tzinfo else fu.due_at.replace(tzinfo=timezone.utc)
    assert due_at >= now + timedelta(days=7)


@pytest.mark.asyncio
async def test_opensearch_status_endpoint_fails_fast_on_timeout(monkeypatch):
    async def _slow_status():
        await asyncio.sleep(5.0)
        return {"configured": True, "connected": True, "indexes": []}

    monkeypatch.setattr(outreach_api, "get_opensearch_status", _slow_status)

    t0 = time.monotonic()
    res = await outreach_api.opensearch_status_endpoint(user=object())
    elapsed = time.monotonic() - t0

    assert elapsed < 2.5
    assert res == {
        "configured": True,
        "connected": False,
        "error": "OpenSearch status check timed out",
        "indexes": [],
    }


@pytest.mark.asyncio
async def test_deliver_outreach_message_deduplicates_resume_pdf_attachment(
    db_session: AsyncSession, tmp_path, monkeypatch
):
    from app.mail.send_service import SendAndRecordOutcome

    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "att_user", "StrongPass123!")
    acct = await _seed_email_account(db_session, user.id, "attsender@example.com")
    comp = await create_company(
        db_session,
        name="Epsilon Co",
        careers_url="https://epsilon.example.com/careers",
        source_type="greenhouse",
    )
    contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        company_id=comp.id,
        full_name="Pat Epsilon",
        email="pat@epsilon.example.com",
        eligibility_status="verified",
    )
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="Epsilon Referral",
        campaign_type="cold_outreach",
        sending_mode="manual_approval",
        sender_email_account_id=acct.id,
        company_ids=[comp.id],
        attach_tailored_pdf=True,
    )
    await activate_campaign(db_session, campaign=camp, actor_user_id=user.id)

    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        normalized_email="pat@epsilon.example.com",
        company_id=comp.id,
        status="drafted",
    )
    db_session.add(rec)
    await db_session.flush()

    msg = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        sequence_step=0,
        message_kind="initial",
        execution_mode="manual_approval",
        status="approved",
        subject="Hello",
        body_text="Body",
        payload_hash="hash-att-1",
        approved_by_id=user.id,
        approved_at=now,
        idempotency_key="att-dedup-msg-1",
    )
    db_session.add(msg)
    await db_session.flush()

    pdf_file = tmp_path / "resume.clean.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 dummy")

    async def _fake_pdf_path(_db, _run_id):
        return str(pdf_file), "resume.pdf"

    async def _fake_send(db, **kwargs):
        thread = EmailThread(
            owner_id=user.id,
            email_account_id=acct.id,
            subject_normalized="hello",
        )
        db.add(thread)
        await db.flush()
        em = EmailMessage(
            owner_id=user.id,
            email_account_id=acct.id,
            thread_id=thread.id,
            direction="outbound",
            folder_name="[Gmail]/Sent Mail",
            fallback_fingerprint="fp-att-1",
            from_email=acct.email_address,
            subject="Hello",
            body_text="Body",
            rfc_message_id=kwargs.get("rfc_message_id") or "<att-1@example.com>",
        )
        db.add(em)
        await db.flush()
        # Simulate send_and_record_email creating duplicate EmailAttachment rows
        db.add_all(
            [
                EmailAttachment(
                    email_message_id=em.id,
                    filename="resume.pdf",
                    content_type="application/pdf",
                    size_bytes=pdf_file.stat().st_size,
                    local_path=str(pdf_file),
                ),
                EmailAttachment(
                    email_message_id=em.id,
                    filename="resume.pdf",
                    content_type="application/pdf",
                    size_bytes=pdf_file.stat().st_size,
                    local_path=str(pdf_file),
                ),
            ]
        )
        await db.flush()
        return SendAndRecordOutcome(
            ok=True,
            ambiguous=False,
            reconciled_from_sent=False,
            rfc_message_id=em.rfc_message_id or "<att-1@example.com>",
            email_message=em,
        )

    from app.outreach.policy_engine import OutreachPolicyEngine, PolicyDecision

    async def _allow_send(*_args, **_kwargs):
        return PolicyDecision(allowed=True, email_account=acct)

    monkeypatch.setattr(OutreachPolicyEngine, "evaluate_send", _allow_send)
    monkeypatch.setattr(delivery_service, "_ensure_tailored_pdf_path", _fake_pdf_path)
    monkeypatch.setattr(delivery_service, "send_and_record_email", _fake_send)

    res = await delivery_service.deliver_outreach_message(db_session, msg.id, now=now)
    assert res["status"] == "sent", res

    atts = (
        (
            await db_session.execute(
                select(EmailAttachment).where(EmailAttachment.email_message_id == msg.email_message_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(atts) == 1
    assert atts[0].filename == "resume.pdf"
