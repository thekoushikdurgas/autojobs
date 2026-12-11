"""Campaign inbound replies list endpoint."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.mail.models import EmailAccount, EmailMessage, EmailThread
from app.outreach.api import list_campaign_replies
from app.outreach.models import Contact, ContactEmail, OutreachCampaign, OutreachRecipient
from app.services.auth_service import ensure_admin_user


@pytest.mark.asyncio
async def test_list_campaign_replies_returns_inbound_on_recipient_threads(db_session) -> None:
    user, _ = await ensure_admin_user(db_session, "reply_owner", "StrongPass123!")

    acct = EmailAccount(
        owner_id=user.id,
        email_address="sender@gmail.com",
        encrypted_credential="enc-test",
    )
    db_session.add(acct)
    await db_session.flush()

    camp = OutreachCampaign(
        owner_id=user.id,
        name="Reply Camp",
        campaign_type="job_referral",
        objective="test",
        sending_mode="manual_approval",
        status="active",
        sender_email_account_id=acct.id,
    )
    db_session.add(camp)
    await db_session.flush()

    contact = Contact(
        owner_id=user.id,
        full_name="Priya Nair",
        first_name="Priya",
        source="manual",
        eligibility_status="verified",
    )
    db_session.add(contact)
    await db_session.flush()
    db_session.add(
        ContactEmail(
            owner_id=user.id,
            contact_id=contact.id,
            email="priya@acme.com",
            normalized_email="priya@acme.com",
            is_primary=True,
        )
    )

    thr = EmailThread(
        owner_id=user.id,
        email_account_id=acct.id,
        subject_normalized="referral inquiry",
        last_message_at=datetime.now(timezone.utc),
        message_count=2,
    )
    db_session.add(thr)
    await db_session.flush()

    rec = OutreachRecipient(
        owner_id=user.id,
        campaign_id=camp.id,
        contact_id=contact.id,
        normalized_email="priya@acme.com",
        status="replied",
        email_thread_id=thr.id,
        reply_received_at=datetime.now(timezone.utc),
    )
    db_session.add(rec)
    await db_session.flush()

    inbound = EmailMessage(
        owner_id=user.id,
        email_account_id=acct.id,
        thread_id=thr.id,
        direction="inbound",
        folder_name="INBOX",
        fallback_fingerprint="fp-reply-1",
        from_email="priya@acme.com",
        from_name="Priya Nair",
        subject="Re: Referral inquiry",
        snippet="Happy to help",
        body_text="Happy to help with a referral.",
        classification_status="referral_offered",
        sent_at=datetime.now(timezone.utc),
    )
    outbound = EmailMessage(
        owner_id=user.id,
        email_account_id=acct.id,
        thread_id=thr.id,
        direction="outbound",
        folder_name="[Gmail]/Sent Mail",
        fallback_fingerprint="fp-out-1",
        from_email="sender@gmail.com",
        subject="Referral inquiry",
        snippet="Would you refer me",
        body_text="Would you refer me?",
        sent_at=datetime.now(timezone.utc),
    )
    db_session.add_all([inbound, outbound])
    await db_session.flush()

    body = await list_campaign_replies(
        campaign_id=camp.id,
        limit=100,
        offset=0,
        user=user,
        db=db_session,
    )
    assert len(body) == 1
    assert body[0].id == inbound.id
    assert body[0].direction == "inbound"
    assert body[0].classification_status == "referral_offered"
    assert body[0].recipient_email == "priya@acme.com"
    assert body[0].from_email == "priya@acme.com"
