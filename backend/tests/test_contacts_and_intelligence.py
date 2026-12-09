"""Phase 2 tests: contacts, CSV import, suppressions, and email-to-company/job intelligence."""

from __future__ import annotations

from email.message import EmailMessage as StdEmailMessage

import pytest
from sqlalchemy import select

from app.mail.intelligence_service import (
    process_synced_message,
    register_company_domain,
    seed_company_domains_from_catalog,
)
from app.mail.models import CompanyDomain, EmailJobAssociation
from app.mail.parser import parse_rfc_email_message
from app.mail.sync_service import connect_email_account, persist_parsed_email
from app.models.job import JobPosting
from app.outreach.contact_service import (
    add_suppression,
    get_contact_timeline,
    import_contacts_csv,
    is_email_suppressed,
    promote_contact,
    upsert_contact,
)
from app.outreach.models import Contact
from app.services.auth_service import ensure_admin_user
from app.services.company_service import create_company


@pytest.mark.asyncio
async def test_contact_eligibility_promotion_csv_and_suppression(db_session):
    user, _ = await ensure_admin_user(db_session, "crmuser", "StrongPass123!")
    comp = await create_company(
        db_session,
        name="Google",
        careers_url="https://careers.google.com/jobs",
        source_type="google",
    )
    seeded = await seed_company_domains_from_catalog(db_session)
    assert seeded == 1

    # 1. IMAP-discovered contact enters pending_review
    imap_contact, created = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="alice@google.com",
        full_name="Alice Google",
        company_id=comp.id,
        source="imap_discovered",
    )
    assert created is True
    assert imap_contact.eligibility_status == "pending_review"

    # Second IMAP scan never downgrades promoted verified contact
    await promote_contact(db_session, imap_contact)
    assert imap_contact.eligibility_status == "verified"
    same_contact, created2 = await upsert_contact(
        db_session,
        owner_id=user.id,
        email="ALICE@google.com",
        source="imap_discovered",
    )
    assert created2 is False
    assert same_contact.id == imap_contact.id
    assert same_contact.eligibility_status == "verified"

    # 2. CSV import validates rows, resolves company from domain, and sets verified
    csv_bytes = (
        "email,full_name,title,department\n"
        "bob@google.com,Bob Builder,Staff Engineer,Engineering\n"
        "invalid-email,Broken Row,Engineer,Eng\n"
    ).encode("utf-8")
    report = await import_contacts_csv(db_session, owner_id=user.id, raw_bytes=csv_bytes)
    assert report["imported_count"] == 1
    assert report["invalid_count"] == 1
    bob = await db_session.get(Contact, report["imported"][0]["contact_id"])
    assert bob is not None
    assert bob.company_id == comp.id
    assert bob.eligibility_status == "verified"

    # 3. Suppression sets do_not_contact and blocks lookup
    await add_suppression(
        db_session, owner_id=user.id, email="bob@google.com", reason="unsubscribe", source="reply"
    )
    assert await is_email_suppressed(db_session, owner_id=user.id, normalized_email="BOB@google.com")
    await db_session.refresh(bob)
    assert bob.relationship_label == "do_not_contact"

    tl = await get_contact_timeline(db_session, owner_id=user.id, contact_id=bob.id)
    assert tl["is_suppressed"] is True
    assert len(tl["timeline"]) >= 1


@pytest.mark.asyncio
async def test_email_intelligence_extracts_from_to_cc_domains_and_ambiguous_jobs(db_session):
    user, _ = await ensure_admin_user(db_session, "inteluser", "StrongPass123!")
    nvidia = await create_company(
        db_session,
        name="NVIDIA",
        careers_url="https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
        source_type="nvidia",
    )
    # Workday host is ignored by seed; explicitly register verified corporate domain
    assert await seed_company_domains_from_catalog(db_session) == 0
    await register_company_domain(db_session, company_id=nvidia.id, domain="nvidia.com")

    j1 = JobPosting(
        company_id=nvidia.id,
        company_source_id=nvidia.sources[0].id,
        source_job_id="REQ-7788",
        fingerprint="fp-nv-1",
        content_hash="ch-nv-1",
        title="Backend Software Engineer",
        status="open",
    )
    j2 = JobPosting(
        company_id=nvidia.id,
        company_source_id=nvidia.sources[0].id,
        source_job_id="REQ-9999",
        fingerprint="fp-nv-2",
        content_hash="ch-nv-2",
        title="Backend Software Engineer",
        status="open",
    )
    db_session.add_all([j1, j2])
    await db_session.flush()

    acct, _ = await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="me@gmail.com",
        app_password="abcd efgh ijkl mnop",
        verify_connection=False,
    )

    # Email 1: Exact REQ-7788 match -> auto_linked
    raw1 = StdEmailMessage()
    raw1["Message-ID"] = "<nv-1@nvidia.com>"
    raw1["From"] = "Priya <priya@nvidia.com>"
    raw1["To"] = "me@gmail.com"
    raw1["Cc"] = "recruiting@nvidia.com, outside@unknowncorp.io"
    raw1["Subject"] = "Interview invitation for Backend Software Engineer (REQ-7788)"
    raw1.set_content("Hi, let us schedule an interview for REQ-7788.")
    p1 = parse_rfc_email_message(raw1.as_bytes())
    msg1, _ = await persist_parsed_email(
        db_session, account=acct, parsed=p1, folder_name="INBOX", imap_uid=1, direction="inbound"
    )
    res1 = await process_synced_message(db_session, msg1, p1, acct)
    assert nvidia.id in res1["companies_matched"]
    assert "unknowncorp.io" in res1["unknown_domains"]
    assert res1["discovered_contacts"] >= 2

    # Discovered contacts must stay pending_review
    contacts = (
        await db_session.execute(select(Contact).where(Contact.owner_id == user.id))
    ).scalars().all()
    assert all(c.eligibility_status == "pending_review" for c in contacts)

    assoc1 = (
        await db_session.execute(
            select(EmailJobAssociation).where(EmailJobAssociation.email_message_id == msg1.id)
        )
    ).scalars().all()
    assert any(a.job_posting_id == j1.id and a.review_status == "auto_linked" for a in assoc1)
    assert any(a.match_reason == "unknown_domain:unknowncorp.io" and a.review_status == "pending_review" for a in assoc1)

    # Email 2: Ambiguous title matching both j1 and j2 -> pending_review
    raw2 = StdEmailMessage()
    raw2["Message-ID"] = "<nv-2@nvidia.com>"
    raw2["From"] = "Priya <priya@nvidia.com>"
    raw2["To"] = "me@gmail.com"
    raw2["Subject"] = "Application received for Backend Software Engineer"
    raw2.set_content("Thank you for applying to Backend Software Engineer.")
    p2 = parse_rfc_email_message(raw2.as_bytes())
    msg2, _ = await persist_parsed_email(
        db_session, account=acct, parsed=p2, folder_name="INBOX", imap_uid=2, direction="inbound"
    )
    await process_synced_message(db_session, msg2, p2, acct)
    assoc2 = (
        await db_session.execute(
            select(EmailJobAssociation).where(EmailJobAssociation.email_message_id == msg2.id)
        )
    ).scalars().all()
    assert len(assoc2) == 2
    assert all(a.review_status == "pending_review" for a in assoc2)
    assert (await db_session.execute(select(CompanyDomain))).scalars().all()


@pytest.mark.asyncio
async def test_intelligence_ignores_owned_accounts_automated_and_generic_unknown_domains(
    db_session,
):
    from app.outreach.models import Contact
    from app.services.auth_service import ensure_admin_user
    from tests.test_mail_sync_and_send import FakeMailAdapter

    user, _ = await ensure_admin_user(db_session, "noise_user", "StrongPass123!")
    adapter = FakeMailAdapter()
    acct1, _ = await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="primary.me@gmail.com",
        app_password="abcd efgh ijkl mnop",
        adapter=adapter,
    )
    await connect_email_account(
        db_session,
        owner_id=user.id,
        email_address="secondary.me@gmail.com",
        app_password="qrst uvwx yzab cdef",
        adapter=adapter,
    )

    raw = StdEmailMessage()
    raw["Message-ID"] = "<noise-1@somebrand.com>"
    raw["From"] = "Newsletter <newsletter@somebrand.com>"
    raw["To"] = "primary.me@gmail.com"
    raw["Cc"] = "secondary.me@gmail.com, no-reply@tracker.io"
    raw["Subject"] = "Weekly engineering newsletter"
    raw.set_content("Read articles from this week. Unsubscribe anytime.")
    parsed = parse_rfc_email_message(raw.as_bytes())
    msg, _ = await persist_parsed_email(
        db_session,
        account=acct1,
        parsed=parsed,
        folder_name="INBOX",
        imap_uid=99,
        direction="inbound",
    )
    await process_synced_message(db_session, msg, parsed, acct1)

    contacts = (
        (await db_session.execute(select(Contact).where(Contact.owner_id == user.id)))
        .scalars()
        .all()
    )
    assert contacts == []
    assocs = (
        (
            await db_session.execute(
                select(EmailJobAssociation).where(
                    EmailJobAssociation.email_message_id == msg.id
                )
            )
        )
        .scalars()
        .all()
    )
    assert assocs == []
