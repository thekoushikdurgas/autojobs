"""Targeted tests for bounce/SMTP-5xx -> Suppressed/DNC fixes."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage as StdEmailMessage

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
from app.mail.models import EmailAccount, EmailMessage, EmailThread
from app.mail.parser import ParsedEmail, parse_rfc_email_message
from app.mail.send_service import SendAndRecordOutcome
from app.outreach import delivery_service
from app.outreach.campaign_service import activate_campaign, create_campaign
from app.outreach.contact_service import add_suppression, upsert_contact
from app.outreach.delivery_service import deliver_outreach_message
from app.outreach.models import (
    ContactEmail,
    OutreachFollowup,
    OutreachMessage,
    OutreachRecipient,
    OutreachSuppression,
)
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


async def _get_contact_email(db: AsyncSession, owner_id: int, email: str) -> ContactEmail:
    row = (
        await db.execute(
            select(ContactEmail).where(
                ContactEmail.owner_id == owner_id,
                ContactEmail.normalized_email == email,
            )
        )
    ).scalar_one()
    return row


@pytest.mark.asyncio
async def test_add_suppression_updates_contact_and_contact_email_states(
    db_session: AsyncSession,
):
    user, _ = await ensure_admin_user(db_session, "sup_user", "StrongPass123!")
    comp = await create_company(
        db_session,
        name="Sup Co",
        careers_url="https://sup.example.com/careers",
        source_type="greenhouse",
    )

    # 1) Bounce on primary email -> do_not_contact + suppressed + bounced
    c1, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="primary-bounce@sup.example.com",
        full_name="Primary Bounce",
        company_id=comp.id,
        source="user_supplied",
        eligibility_status="verified",
    )
    ce1 = await _get_contact_email(db_session, user.id, "primary-bounce@sup.example.com")
    await add_suppression(
        db_session,
        owner_id=user.id,
        email="primary-bounce@sup.example.com",
        reason="bounce",
        source="imap_dsn",
    )
    await db_session.refresh(c1)
    await db_session.refresh(ce1)
    assert c1.relationship_label == "do_not_contact"
    assert c1.eligibility_status == "suppressed"
    assert ce1.verification_status == "bounced"

    # 2) Secondary email bounces while primary stays verified -> contact remains verified
    c2, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="keep-primary@sup.example.com",
        full_name="Multi Email",
        company_id=comp.id,
        source="user_supplied",
        eligibility_status="verified",
    )
    ce2_primary = await _get_contact_email(db_session, user.id, "keep-primary@sup.example.com")
    ce2_secondary = ContactEmail(
        owner_id=user.id,
        contact_id=c2.id,
        email="alt-bounce@sup.example.com",
        normalized_email="alt-bounce@sup.example.com",
        is_primary=False,
        verification_status="verified",
    )
    db_session.add(ce2_secondary)
    await db_session.flush()

    await add_suppression(
        db_session,
        owner_id=user.id,
        email="alt-bounce@sup.example.com",
        reason="bounce",
        source="smtp_5xx",
    )
    await db_session.refresh(c2)
    await db_session.refresh(ce2_primary)
    await db_session.refresh(ce2_secondary)
    assert ce2_secondary.verification_status == "bounced"
    assert ce2_primary.verification_status == "verified"
    assert c2.eligibility_status == "verified"
    assert c2.relationship_label == "do_not_contact"

    # 3) Manual suppression on primary email -> suppressed without changing relationship_label
    c3, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="manual-sup@sup.example.com",
        full_name="Manual Sup",
        company_id=comp.id,
        source="user_supplied",
        eligibility_status="verified",
    )
    ce3 = await _get_contact_email(db_session, user.id, "manual-sup@sup.example.com")
    await add_suppression(
        db_session,
        owner_id=user.id,
        email="manual-sup@sup.example.com",
        reason="manual",
        source="manual",
    )
    await db_session.refresh(c3)
    await db_session.refresh(ce3)
    assert ce3.verification_status == "suppressed"
    assert c3.eligibility_status == "suppressed"
    assert c3.relationship_label == "unknown"


def test_parse_rfc_email_message_extracts_delivery_status_recipients():
    msg = StdEmailMessage()
    msg["From"] = "Mail Delivery Subsystem <mailer-daemon@googlemail.com>"
    msg["To"] = "sender@example.com"
    msg["Subject"] = "Delivery Status Notification (Failure)"
    msg.set_content("Your message could not be delivered.")
    msg.add_alternative(
        "Reporting-MTA: dns; googlemail.com\n"
        "Final-Recipient: rfc822; bad.user@target.example.com\n"
        "Original-Recipient: rfc822; orig.user@target.example.com\n"
        "Action: failed\n"
        "Status: 5.1.1\n",
        subtype="plain",
    )
    # Convert to multipart/report with message/delivery-status
    raw = (
        b"From: Mail Delivery Subsystem <mailer-daemon@googlemail.com>\r\n"
        b"To: sender@example.com\r\n"
        b"Subject: Delivery Status Notification (Failure)\r\n"
        b"MIME-Version: 1.0\r\n"
        b'Content-Type: multipart/report; report-type=delivery-status; boundary="b1"\r\n\r\n'
        b"--b1\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Delivery to the following recipient failed permanently.\r\n\r\n"
        b"--b1\r\n"
        b"Content-Type: message/delivery-status\r\n\r\n"
        b"Reporting-MTA: dns; mx.example.com\r\n\r\n"
        b"Final-Recipient: rfc822; bad.user@target.example.com\r\n"
        b"Original-Recipient: rfc822; orig.user@target.example.com\r\n"
        b"Action: failed\r\n"
        b"Status: 5.1.1\r\n\r\n"
        b"--b1--\r\n"
    )
    parsed = parse_rfc_email_message(raw)
    assert parsed.is_bounce is True
    assert parsed.failed_recipients == [
        "bad.user@target.example.com",
        "orig.user@target.example.com",
    ]


@pytest.mark.asyncio
async def test_bounce_without_thread_match_suppresses_from_delivery_status_and_body(
    db_session: AsyncSession,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "dsn_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    acct = await _seed_email_account(db_session, user.id, email="sender@example.com")
    comp = await create_company(
        db_session,
        name="DSN Co",
        careers_url="https://dsn.example.com/careers",
        source_type="greenhouse",
    )

    c1, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="ghost@dsn.example.com",
        full_name="Ghost User",
        company_id=comp.id,
        source="user_supplied",
        eligibility_status="verified",
    )
    ce1 = await _get_contact_email(db_session, user.id, "ghost@dsn.example.com")
    c2, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="reject550@dsn.example.com",
        full_name="Reject User",
        company_id=comp.id,
        source="user_supplied",
        eligibility_status="verified",
    )
    ce2 = await _get_contact_email(db_session, user.id, "reject550@dsn.example.com")

    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="DSN Campaign",
        company_ids=[comp.id],
        sender_email_account_id=acct.id,
        resume_profile_id=resume.id,
    )
    await activate_campaign(db_session, camp, actor_user_id=user.id)

    rec1 = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=c1.id,
        company_id=comp.id,
        normalized_email="ghost@dsn.example.com",
        status="contacted",
    )
    rec2 = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=c2.id,
        company_id=comp.id,
        normalized_email="reject550@dsn.example.com",
        status="contacted",
    )
    db_session.add_all([rec1, rec2])
    await db_session.flush()

    parent_msg1 = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec1.id,
        email_account_id=acct.id,
        sequence_step=0,
        subject="Initial 1",
        body_text="Hello 1",
        status="sent",
        execution_mode="manual",
        idempotency_key="dsn-parent-1",
    )
    parent_msg2 = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec2.id,
        email_account_id=acct.id,
        sequence_step=0,
        subject="Initial 2",
        body_text="Hello 2",
        status="sent",
        execution_mode="manual",
        idempotency_key="dsn-parent-2",
    )
    db_session.add_all([parent_msg1, parent_msg2])
    await db_session.flush()

    fu1 = OutreachFollowup(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec1.id,
        parent_outreach_message_id=parent_msg1.id,
        sequence_step=1,
        due_at=now + timedelta(days=3),
        status="planned",
        idempotency_key="dsn-fu-1",
    )
    fu2 = OutreachFollowup(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec2.id,
        parent_outreach_message_id=parent_msg2.id,
        sequence_step=1,
        due_at=now + timedelta(days=3),
        status="planned",
        idempotency_key="dsn-fu-2",
    )
    db_session.add_all([fu1, fu2])
    await db_session.flush()

    # Unrelated thread (does NOT match rec1.email_thread_id or rec2.email_thread_id)
    bounce_thread = EmailThread(
        owner_id=user.id,
        email_account_id=acct.id,
        subject_normalized="delivery status notification (failure)",
        last_message_at=now,
    )
    db_session.add(bounce_thread)
    await db_session.flush()

    # Case A: failed_recipients populated from delivery-status (no X-Failed-Recipients, no thread match)
    em1 = EmailMessage(
        owner_id=user.id,
        email_account_id=acct.id,
        thread_id=bounce_thread.id,
        direction="inbound",
        fallback_fingerprint="fp-dsn-1",
        from_email="mailer-daemon@googlemail.com",
        subject="Delivery Status Notification (Failure)",
        body_text="Delivery failed.",
        sent_at=now,
    )
    db_session.add(em1)
    await db_session.flush()

    parsed1 = ParsedEmail(
        rfc_message_id="<dsn1@googlemail.com>",
        fallback_fingerprint="fp-dsn-1",
        in_reply_to=None,
        references=[],
        from_email="mailer-daemon@googlemail.com",
        from_name="Mail Delivery Subsystem",
        reply_to_email=None,
        return_path_email=None,
        subject="Delivery Status Notification (Failure)",
        subject_normalized="delivery status notification (failure)",
        snippet="Delivery failed.",
        body_text="Delivery failed.",
        body_html_sanitized=None,
        sent_at=now,
        is_bounce=True,
        failed_recipients=["ghost@dsn.example.com"],
        raw_headers={},
    )
    res1 = await handle_inbound_reply_or_bounce(db_session, em1, parsed1, acct)
    assert res1["is_bounce"] is True
    assert res1["cancelled_followups"] == 1

    await db_session.refresh(rec1)
    await db_session.refresh(fu1)
    await db_session.refresh(c1)
    await db_session.refresh(ce1)
    assert rec1.status == "suppressed"
    assert fu1.status == "cancelled"
    assert c1.relationship_label == "do_not_contact"
    assert c1.eligibility_status == "suppressed"
    assert ce1.verification_status == "bounced"

    # Case B: body text fallback ("550 ... <email>") with empty failed_recipients and no thread match
    em2 = EmailMessage(
        owner_id=user.id,
        email_account_id=acct.id,
        thread_id=bounce_thread.id,
        direction="inbound",
        fallback_fingerprint="fp-dsn-2",
        from_email="mailer-daemon@mx.example.com",
        subject="Undelivered Mail Returned to Sender",
        body_text=(
            "Address not found\n"
            "From: sender@example.com\n"
            "550 5.1.1 <reject550@dsn.example.com>: Recipient address rejected: User unknown\n"
        ),
        sent_at=now,
    )
    db_session.add(em2)
    await db_session.flush()

    parsed2 = ParsedEmail(
        rfc_message_id="<dsn2@mx.example.com>",
        fallback_fingerprint="fp-dsn-2",
        in_reply_to=None,
        references=[],
        from_email="mailer-daemon@mx.example.com",
        from_name="MAILER-DAEMON",
        reply_to_email=None,
        return_path_email=None,
        subject="Undelivered Mail Returned to Sender",
        subject_normalized="undelivered mail returned to sender",
        snippet="Address not found",
        body_text=em2.body_text,
        body_html_sanitized=None,
        sent_at=now,
        is_bounce=True,
        failed_recipients=[],
        raw_headers={},
    )
    res2 = await handle_inbound_reply_or_bounce(db_session, em2, parsed2, acct)
    assert res2["is_bounce"] is True
    assert res2["cancelled_followups"] == 1

    await db_session.refresh(rec2)
    await db_session.refresh(fu2)
    await db_session.refresh(c2)
    await db_session.refresh(ce2)
    assert rec2.status == "suppressed"
    assert fu2.status == "cancelled"
    assert c2.relationship_label == "do_not_contact"
    assert c2.eligibility_status == "suppressed"
    assert ce2.verification_status == "bounced"

    # Self and mailer-daemon must never be suppressed
    sups = (
        (
            await db_session.execute(
                select(OutreachSuppression).where(OutreachSuppression.owner_id == user.id)
            )
        )
        .scalars()
        .all()
    )
    sup_emails = {s.normalized_email for s in sups}
    assert sup_emails == {"ghost@dsn.example.com", "reject550@dsn.example.com"}


@pytest.mark.asyncio
async def test_delivery_service_permanent_5xx_suppresses_and_skips_retry(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "smtp_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    acct = await _seed_email_account(db_session, user.id, email="sender@example.com")
    comp = await create_company(
        db_session,
        name="SMTP Co",
        careers_url="https://smtp.example.com/careers",
        source_type="greenhouse",
    )
    contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="bad550@smtp.example.com",
        full_name="Bad Recipient",
        company_id=comp.id,
        source="user_supplied",
        eligibility_status="verified",
    )
    ce = await _get_contact_email(db_session, user.id, "bad550@smtp.example.com")
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="SMTP 5xx Campaign",
        company_ids=[comp.id],
        sender_email_account_id=acct.id,
        resume_profile_id=resume.id,
        attach_tailored_pdf=False,
    )
    await activate_campaign(db_session, camp, actor_user_id=user.id)

    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        company_id=comp.id,
        normalized_email="bad550@smtp.example.com",
        status="queued",
    )
    db_session.add(rec)
    await db_session.flush()

    msg = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        sequence_step=0,
        subject="Hello",
        body_text="Checking in",
        status="approved",
        execution_mode="manual_approval",
        approved_by_id=user.id,
        approved_at=now,
        idempotency_key="smtp-5xx-msg-1",
    )
    db_session.add(msg)
    await db_session.flush()

    fu = OutreachFollowup(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        parent_outreach_message_id=msg.id,
        sequence_step=1,
        due_at=now + timedelta(days=3),
        status="planned",
        idempotency_key="smtp-5xx-fu-1",
    )
    db_session.add(fu)
    await db_session.flush()

    from app.outreach.policy_engine import OutreachPolicyEngine, PolicyDecision

    async def _allow_send(*_args, **_kwargs):
        return PolicyDecision(allowed=True, email_account=acct)

    async def _fake_send(*_args, **_kwargs):
        return SendAndRecordOutcome(
            ok=False,
            ambiguous=False,
            reconciled_from_sent=False,
            rfc_message_id="<5xx@example.com>",
            error="550 5.1.1 <bad550@smtp.example.com>: Recipient address rejected: User unknown",
        )

    monkeypatch.setattr(OutreachPolicyEngine, "evaluate_send", _allow_send)
    monkeypatch.setattr(delivery_service, "send_and_record_email", _fake_send)

    res = await deliver_outreach_message(db_session, msg.id, now=now)
    assert res["status"] == "failed"
    assert res["suppressed"] is True

    await db_session.refresh(msg)
    await db_session.refresh(rec)
    await db_session.refresh(fu)
    await db_session.refresh(contact)
    await db_session.refresh(ce)

    assert msg.status == "failed"
    assert msg.next_retry_at is None
    assert rec.status == "suppressed"
    assert fu.status == "cancelled"
    assert contact.relationship_label == "do_not_contact"
    assert contact.eligibility_status == "suppressed"
    assert ce.verification_status == "bounced"

    sup = (
        await db_session.execute(
            select(OutreachSuppression).where(
                OutreachSuppression.owner_id == user.id,
                OutreachSuppression.normalized_email == "bad550@smtp.example.com",
            )
        )
    ).scalar_one_or_none()
    assert sup is not None
    assert sup.reason == "bounce"
    assert sup.source == "smtp_5xx"


@pytest.mark.asyncio
async def test_delivery_service_transient_error_still_retries_without_suppressing(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    now = datetime.now(timezone.utc)
    user, _ = await ensure_admin_user(db_session, "smtp_tmp_user", "StrongPass123!")
    resume = await ensure_default_resume(db_session, owner_id=user.id)
    acct = await _seed_email_account(db_session, user.id, email="sender@example.com")
    comp = await create_company(
        db_session,
        name="Tmp Co",
        careers_url="https://tmp.example.com/careers",
        source_type="greenhouse",
    )
    contact, _ = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="temp421@tmp.example.com",
        full_name="Temp Recipient",
        company_id=comp.id,
        source="user_supplied",
        eligibility_status="verified",
    )
    ce = await _get_contact_email(db_session, user.id, "temp421@tmp.example.com")
    camp = await create_campaign(
        db_session,
        owner_id=user.id,
        name="SMTP 421 Campaign",
        company_ids=[comp.id],
        sender_email_account_id=acct.id,
        resume_profile_id=resume.id,
        attach_tailored_pdf=False,
    )
    await activate_campaign(db_session, camp, actor_user_id=user.id)

    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        company_id=comp.id,
        normalized_email="temp421@tmp.example.com",
        status="queued",
    )
    db_session.add(rec)
    await db_session.flush()

    msg = OutreachMessage(
        owner_id=user.id,
        campaign_id=camp.id,
        recipient_id=rec.id,
        email_account_id=acct.id,
        sequence_step=0,
        subject="Hello",
        body_text="Checking in",
        status="approved",
        execution_mode="manual_approval",
        approved_by_id=user.id,
        approved_at=now,
        idempotency_key="smtp-421-msg-1",
    )
    db_session.add(msg)
    await db_session.flush()

    from app.outreach.policy_engine import OutreachPolicyEngine, PolicyDecision

    async def _allow_send(*_args, **_kwargs):
        return PolicyDecision(allowed=True, email_account=acct)

    async def _fake_send(*_args, **_kwargs):
        return SendAndRecordOutcome(
            ok=False,
            ambiguous=False,
            reconciled_from_sent=False,
            rfc_message_id="<421@example.com>",
            error="421 4.4.2 Connection timed out",
        )

    monkeypatch.setattr(OutreachPolicyEngine, "evaluate_send", _allow_send)
    monkeypatch.setattr(delivery_service, "send_and_record_email", _fake_send)

    res = await deliver_outreach_message(db_session, msg.id, now=now)
    assert res["status"] == "retry_pending"
    assert res["suppressed"] is False

    await db_session.refresh(msg)
    await db_session.refresh(rec)
    await db_session.refresh(contact)
    await db_session.refresh(ce)

    assert msg.status == "retry_pending"
    assert msg.next_retry_at is not None
    assert rec.status == "queued"
    assert contact.eligibility_status == "verified"
    assert ce.verification_status == "verified"
