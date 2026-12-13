"""Phase 6 tests: Mail & Outreach REST APIs, multi-user isolation, and Alembic 0006 migration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage as StdEmailMessage
from pathlib import Path

import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import inspect

from alembic import command
from app.config import settings
from app.mail.adapters import FetchedRawMessage
from app.mail.api import get_mail_adapter
from app.main import app
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.services.auth_service import reset_memory_rate_limiter
from app.services.company_service import create_company
from app.services.resume_service import ensure_default_resume
from tests.test_mail_sync_and_send import FakeMailAdapter


async def _register_client(username: str, email: str) -> tuple[AsyncClient, int]:
    reset_memory_rate_limiter()
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "email": email,
            "password": "StrongPassword123!",
            "full_name": username.title(),
        },
    )
    assert resp.status_code in (200, 201), resp.text
    user_id = resp.json()["id"]
    return client, user_id


@pytest.mark.asyncio
async def test_outreach_rest_lifecycle_and_owner_isolation(api_client, db_session):
    adapter = FakeMailAdapter()
    app.dependency_overrides[get_mail_adapter] = lambda: adapter

    try:
        alice_client, alice_id = await _register_client("alice_outreach", "alice.outreach@example.com")
        bob_client, bob_id = await _register_client("bob_outreach", "bob.outreach@example.com")

        try:
            # 1. Seed a shared company, open qualifying job (<30d), and resume match (>=65%) for Alice
            alice_resume = await ensure_default_resume(db_session, owner_id=alice_id)
            comp = await create_company(
                db_session,
                name="Acme Cloud",
                careers_url="https://acmecloud.com/careers",
                source_type="greenhouse",
            )
            now = datetime.now(timezone.utc)
            job = JobPosting(
                company_id=comp.id,
                company_source_id=comp.sources[0].id,
                source_job_id="ACME-101",
                fingerprint="fp-acme-api-1",
                content_hash="ch-acme-api-1",
                title="Staff Platform Engineer",
                status="open",
                location_eligibility="eligible",
                source_published_at=now - timedelta(days=2),
            )
            db_session.add(job)
            await db_session.flush()
            db_session.add(
                JobMatch(
                    job_posting_id=job.id,
                    resume_profile_id=alice_resume.id,
                    profile_version=alice_resume.version,
                    total_score=88.5,
                    skills_score=90,
                    responsibilities_score=88,
                    experience_score=85,
                    title_score=90,
                )
            )
            alice_resume_id = alice_resume.id
            comp_id = comp.id
            await db_session.commit()

            # 2. Seed & create corporate domain
            seed_res = await alice_client.post("/api/v1/email/domains/seed")
            assert seed_res.status_code == 200
            dom_res = await alice_client.post(
                "/api/v1/email/domains",
                json={"company_id": comp_id, "domain": "acmecloud.com"},
            )
            assert dom_res.status_code == 201

            # 3. Connect Alice's Gmail account and ensure secret never leaks in payload
            secret_pwd = "abcd efgh ijkl mnop"
            conn_res = await alice_client.post(
                "/api/v1/email/accounts",
                json={
                    "email_address": "alice@gmail.com",
                    "app_password": secret_pwd,
                    "display_name": "Alice Gmail",
                },
            )
            assert conn_res.status_code == 201, conn_res.text
            assert secret_pwd not in conn_res.text
            assert "encrypted_credential" not in conn_res.text
            acct_id = conn_res.json()["account"]["id"]

            # Bob cannot see or test Alice's email account
            assert len((await bob_client.get("/api/v1/email/accounts")).json()) == 0
            assert (await bob_client.post(f"/api/v1/email/accounts/{acct_id}/test")).status_code == 404

            # 4. Sync inbound email from discovered employee -> Pending Review contact
            inbound = StdEmailMessage()
            inbound["Message-ID"] = "<disc-1@acmecloud.com>"
            inbound["From"] = "Priya Nair <priya@acmecloud.com>"
            inbound["To"] = "alice@gmail.com"
            inbound["Subject"] = "Staff Platform Engineer req ACME-101 at Acme Cloud"
            inbound.set_content("We are hiring for Staff Platform Engineer at Acme Cloud.")
            adapter.inbox_messages.append(FetchedRawMessage(uid=10, raw_bytes=inbound.as_bytes()))

            sync_res = await alice_client.post(f"/api/v1/email/accounts/{acct_id}/sync")
            assert sync_res.status_code == 200
            assert sync_res.json()["synced"] >= 1

            pending_contacts = (
                await alice_client.get("/api/v1/outreach/contacts?eligibility_status=pending_review")
            ).json()
            assert len(pending_contacts) == 1
            priya_id = pending_contacts[0]["id"]
            assert pending_contacts[0]["source"] == "imap_discovered"

            # Promote Priya so she becomes campaign-eligible
            prom_res = await alice_client.post(
                f"/api/v1/outreach/contacts/{priya_id}/promote",
                json={"company_id": comp_id},
            )
            assert prom_res.status_code == 200
            assert prom_res.json()["eligibility_status"] == "verified"

            # 5. CSV import employee contact (verified immediately) + manual suppression
            csv_bytes = b"email,full_name,job_title,company\neng@acmecloud.com,Rahul Roy,Senior Engineer,Acme Cloud\n"
            imp_res = await alice_client.post(
                "/api/v1/outreach/contacts/import",
                files={"file": ("employees.csv", csv_bytes, "text/csv")},
            )
            assert imp_res.status_code == 200
            assert imp_res.json()["imported_count"] == 1

            # Bob cannot view Alice's contacts or threads
            assert len((await bob_client.get("/api/v1/outreach/contacts")).json()) == 0
            assert (await bob_client.get(f"/api/v1/outreach/contacts/{priya_id}/timeline")).status_code == 404
            alice_threads = (await alice_client.get("/api/v1/email/threads")).json()
            assert len(alice_threads) >= 1
            assert (await bob_client.get(f"/api/v1/email/threads/{alice_threads[0]['id']}")).status_code == 404

            # 6. Create & activate Referral Campaign in manual_approval mode first
            camp_res = await alice_client.post(
                "/api/v1/outreach/campaigns",
                json={
                    "name": "Q4 Referral Sprint",
                    "campaign_type": "job_referral",
                    "sending_mode": "manual_approval",
                    "sender_email_account_id": acct_id,
                    "resume_profile_id": alice_resume_id,
                    "company_ids": [comp_id],
                },
            )
            assert camp_res.status_code == 201, camp_res.text
            camp_id = camp_res.json()["id"]
            assert (await alice_client.post(f"/api/v1/outreach/campaigns/{camp_id}/activate")).status_code == 200

            # Run discovery -> drafts created in needs_approval for Priya & Rahul
            disc_res = await alice_client.post(f"/api/v1/outreach/campaigns/{camp_id}/run-discovery")
            assert disc_res.status_code == 200
            assert disc_res.json()["messages_created"] == 2

            msgs = (await alice_client.get(f"/api/v1/outreach/messages?campaign_id={camp_id}")).json()
            assert len(msgs) == 2
            assert all(m["status"] == "needs_approval" for m in msgs)

            # Bob cannot edit, approve, or view Alice's campaign or messages
            assert (await bob_client.get(f"/api/v1/outreach/campaigns/{camp_id}")).status_code == 404
            assert (
                await bob_client.post(f"/api/v1/outreach/messages/{msgs[0]['id']}/approve")
            ).status_code == 404

            # Batch approve & send first message
            batch_res = await alice_client.post(
                "/api/v1/outreach/messages/approve-batch",
                json={"message_ids": [msgs[0]["id"]]},
            )
            assert batch_res.status_code == 200
            assert batch_res.json()["approved_count"] == 1

            send_res = await alice_client.post(f"/api/v1/outreach/messages/{msgs[0]['id']}/send")
            assert send_res.status_code == 200
            assert send_res.json()["status"] == "sent"

            # Record outcome and verify analytics + followups
            out_res = await alice_client.post(
                f"/api/v1/outreach/campaigns/{camp_id}/outcomes",
                json={
                    "recipient_id": msgs[0]["recipient_id"],
                    "outcome_type": "referral_submitted",
                    "notes": "Submitted inside workday portal",
                },
            )
            assert out_res.status_code == 201

            analytics = (await alice_client.get("/api/v1/outreach/analytics")).json()
            assert analytics["sent_total"] == 1
            assert analytics["outcomes_by_type"].get("referral_submitted") == 1

            overview = (await alice_client.get("/api/v1/outreach/overview")).json()
            assert overview["referrals_recorded"] == 1

            # 7. Non-referral campaign type (networking) works end-to-end
            net_camp = (
                await alice_client.post(
                    "/api/v1/outreach/campaigns",
                    json={
                        "name": "Engineering Coffee Chats",
                        "campaign_type": "networking",
                        "objective": "Discuss distributed storage engineering trends",
                        "sending_mode": "both",
                        "sender_email_account_id": acct_id,
                        "company_ids": [comp_id],
                    },
                )
            ).json()
            assert (
                await alice_client.post(f"/api/v1/outreach/campaigns/{net_camp['id']}/activate")
            ).status_code == 200
            gen_res = await alice_client.post(
                f"/api/v1/outreach/campaigns/{net_camp['id']}/messages/generate",
                json={"contact_ids": [priya_id]},
            )
            assert gen_res.status_code == 200
            assert gen_res.json()["messages_created"] == 1
        finally:
            await alice_client.aclose()
            await bob_client.aclose()
    finally:
        app.dependency_overrides.pop(get_mail_adapter, None)


def test_alembic_0006_migration_upgrade_and_downgrade(tmp_path: Path):
    """Verify Alembic 0006 applies cleanly and reverses without leaving dangling tables."""
    from sqlalchemy import create_engine

    from app.models import Base

    db_file = tmp_path / "alembic_0006_test.db"
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    outreach_table_names = {
        "outreach_audit_logs",
        "outreach_idempotency",
        "outreach_campaign_runs",
        "outreach_outcomes",
        "outreach_approvals",
        "outreach_followups",
        "outreach_messages",
        "outreach_recipients",
        "referral_campaign_job_matches",
        "outreach_campaign_companies",
        "outreach_campaigns",
        "outreach_relationship_events",
        "outreach_contact_evidence",
        "outreach_suppressions",
        "contact_emails",
        "contacts",
        "email_job_associations",
        "email_attachments",
        "email_participants",
        "email_messages",
        "email_threads",
        "email_sync_states",
        "email_accounts",
        "company_domains",
    }

    old_sync_url = settings.SYNC_DATABASE_URL
    settings.SYNC_DATABASE_URL = f"sqlite:///{db_file.as_posix()}"
    try:
        # Seed pre-0006 schema (existing 0004 uses Postgres-only ALTER TABLE ADD CONSTRAINT)
        seed_eng = create_engine(settings.SYNC_DATABASE_URL)
        try:
            pre_tables = [
                t for name, t in Base.metadata.tables.items() if name not in outreach_table_names
            ]
            Base.metadata.create_all(seed_eng, tables=pre_tables)
        finally:
            seed_eng.dispose()

        command.stamp(cfg, "0005_telegram_command_logs")
        command.upgrade(cfg, "head")

        eng = create_engine(settings.SYNC_DATABASE_URL)
        try:
            tables = set(inspect(eng).get_table_names())
        finally:
            eng.dispose()
        assert outreach_table_names.issubset(tables)

        command.downgrade(cfg, "0005_telegram_command_logs")
        eng2 = create_engine(settings.SYNC_DATABASE_URL)
        try:
            tables_after = set(inspect(eng2).get_table_names())
        finally:
            eng2.dispose()
        assert outreach_table_names.isdisjoint(tables_after)
        assert "admin_users" in tables_after
    finally:
        settings.SYNC_DATABASE_URL = old_sync_url


@pytest.mark.asyncio
async def test_multi_gmail_bulk_actions_and_analytics(api_client, db_session):
    from app.mail.models import EmailJobAssociation, EmailMessage, EmailThread
    from app.outreach.models import Contact, ContactEmail

    adapter = FakeMailAdapter()
    app.dependency_overrides[get_mail_adapter] = lambda: adapter
    try:
        client, uid = await _register_client("multiuser", "multi@example.com")
        try:
            a1 = (
                await client.post(
                    "/api/v1/email/accounts",
                    json={
                        "email_address": "pool1@gmail.com",
                        "app_password": "abcd efgh ijkl mnop",
                    },
                )
            ).json()["account"]
            a2 = (
                await client.post(
                    "/api/v1/email/accounts",
                    json={
                        "email_address": "pool2@gmail.com",
                        "app_password": "qrst uvwx yzab cdef",
                    },
                )
            ).json()["account"]

            test_all = await client.post("/api/v1/email/accounts/test-all")
            assert test_all.status_code == 200
            assert test_all.json()["total"] == 2
            assert test_all.json()["ok_count"] == 2

            sync_all = await client.post("/api/v1/email/accounts/sync-all")
            assert sync_all.status_code == 200
            assert sync_all.json()["active_accounts"] == 2

            # Seed generic pending association + 2 pending contacts for bulk actions
            thr = EmailThread(
                owner_id=uid,
                email_account_id=a1["id"],
                subject_normalized="Weekly News",
                last_message_at=datetime.now(timezone.utc),
                message_count=1,
            )
            db_session.add(thr)
            await db_session.flush()
            em = EmailMessage(
                owner_id=uid,
                email_account_id=a1["id"],
                thread_id=thr.id,
                direction="inbound",
                folder_name="INBOX",
                fallback_fingerprint="fp-multi-news-1",
                from_email="news@example.org",
                subject="Weekly News",
                snippet="Hi",
                body_text="Hi",
                email_category="generic",
            )
            db_session.add(em)
            await db_session.flush()
            db_session.add(
                EmailJobAssociation(
                    owner_id=uid,
                    email_message_id=em.id,
                    extracted_event_type="generic",
                    confidence=0.2,
                    match_reason="unknown_domain:example.org",
                    review_status="pending_review",
                )
            )
            c1 = Contact(
                owner_id=uid,
                full_name="Bulk One",
                first_name="Bulk",
                source="imap_discovered",
                eligibility_status="pending_review",
            )
            c2 = Contact(
                owner_id=uid,
                full_name="Bulk Two",
                first_name="Bulk",
                source="imap_discovered",
                eligibility_status="pending_review",
            )
            db_session.add_all([c1, c2])
            await db_session.flush()
            db_session.add_all(
                [
                    ContactEmail(
                        owner_id=uid,
                        contact_id=c1.id,
                        email="bulk1@corp.com",
                        normalized_email="bulk1@corp.com",
                        is_primary=True,
                    ),
                    ContactEmail(
                        owner_id=uid,
                        contact_id=c2.id,
                        email="bulk2@corp.com",
                        normalized_email="bulk2@corp.com",
                        is_primary=True,
                    ),
                ]
            )
            await db_session.commit()

            threads_res = await client.get("/api/v1/email/threads")
            assert threads_res.status_code == 200
            assert threads_res.json()[0]["account_email"] == "pool1@gmail.com"
            assert threads_res.json()[0]["folders"] == ["INBOX"]

            folders_res = await client.get("/api/v1/email/folders")
            assert folders_res.status_code == 200
            assert folders_res.json()[0]["folder_name"] == "INBOX"
            assert folders_res.json()[0]["message_count"] == 1

            by_folder = await client.get(
                "/api/v1/email/threads",
                params={"folder_name": "INBOX", "q": "news@example.org", "category": "generic"},
            )
            assert by_folder.status_code == 200
            assert len(by_folder.json()) == 1

            dismiss_res = await client.post(
                "/api/v1/email/associations/bulk-review",
                json={"action": "reject", "dismiss_generic": True},
            )
            assert dismiss_res.status_code == 200
            assert dismiss_res.json()["updated"] == 1

            bulk_promote = await client.post(
                "/api/v1/outreach/contacts/bulk-decision",
                json={"contact_ids": [c1.id, c2.id], "action": "promote"},
            )
            assert bulk_promote.status_code == 200
            assert bulk_promote.json()["updated"] == 2

            counts = (await client.get("/api/v1/outreach/contacts/counts")).json()
            assert counts["verified"] == 2
            assert counts["pending_review"] == 0

            # Search + offset pagination work cleanly in SQL
            search_res = await client.get(
                "/api/v1/outreach/contacts", params={"q": "bulk2@corp.com"}
            )
            assert len(search_res.json()) == 1
            assert search_res.json()[0]["full_name"] == "Bulk Two"

            # Create multi-Gmail campaign & check analytics breakdown
            await ensure_default_resume(db_session, owner_id=uid)
            await db_session.commit()
            camp_res = await client.post(
                "/api/v1/outreach/campaigns",
                json={
                    "name": "Dual Gmail Campaign",
                    "campaign_type": "job_referral",
                    "sending_mode": "manual_approval",
                    "sender_email_account_ids": [a1["id"], a2["id"]],
                    "target_all_matching_companies": True,
                },
            )
            assert camp_res.status_code == 201, camp_res.text
            camp_data = camp_res.json()
            assert camp_data["sender_email_account_ids"] == [a1["id"], a2["id"]]
            assert camp_data["sender_account_emails"] == ["pool1@gmail.com", "pool2@gmail.com"]

            analytics = (await client.get("/api/v1/outreach/analytics")).json()
            assert len(analytics["accounts"]) == 2
            assert {a["email_address"] for a in analytics["accounts"]} == {
                "pool1@gmail.com",
                "pool2@gmail.com",
            }
        finally:
            await client.aclose()
    finally:
        app.dependency_overrides.pop(get_mail_adapter, None)


@pytest.mark.asyncio
async def test_patch_email_account_imap_smtp_and_credential(api_client, db_session):
    from sqlalchemy import select

    from app.mail.models import EmailAccount
    from app.services.settings_service import _decrypt_secret

    adapter = FakeMailAdapter()
    app.dependency_overrides[get_mail_adapter] = lambda: adapter
    try:
        alice_client, _alice_id = await _register_client("alice_patch", "alice.patch@example.com")
        bob_client, _bob_id = await _register_client("bob_patch", "bob.patch@example.com")
        try:
            original_pwd = "abcd efgh ijkl mnop"
            conn_res = await alice_client.post(
                "/api/v1/email/accounts",
                json={
                    "email_address": "alice.patch@gmail.com",
                    "app_password": original_pwd,
                    "display_name": "Alice Patch",
                    "verify_connection": False,
                },
            )
            assert conn_res.status_code == 201, conn_res.text
            acct_id = conn_res.json()["account"]["id"]

            before = (
                await db_session.execute(select(EmailAccount).where(EmailAccount.id == acct_id))
            ).scalar_one()
            enc_before = before.encrypted_credential

            # Bob cannot patch Alice's account
            bob_patch = await bob_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={"imap_host": "imap.evil.com"},
            )
            assert bob_patch.status_code == 404

            # PATCH IMAP/SMTP/settings without app_password leaves credential unchanged
            patch_res = await alice_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={
                    "display_name": "Alice Edited",
                    "sync_window_days": 30,
                    "daily_send_limit": 25,
                    "imap_host": "imap.custom.example",
                    "imap_port": 994,
                    "smtp_host": "smtp.custom.example",
                    "smtp_port": 587,
                    "use_tls": True,
                },
            )
            assert patch_res.status_code == 200, patch_res.text
            body = patch_res.json()
            assert body["display_name"] == "Alice Edited"
            assert body["sync_window_days"] == 30
            assert body["daily_send_limit"] == 25
            assert body["imap_host"] == "imap.custom.example"
            assert body["imap_port"] == 994
            assert body["smtp_host"] == "smtp.custom.example"
            assert body["smtp_port"] == 587
            assert body["use_tls"] is True
            assert "encrypted_credential" not in patch_res.text
            assert original_pwd not in patch_res.text

            await db_session.refresh(before)
            assert before.encrypted_credential == enc_before
            assert _decrypt_secret(before.encrypted_credential) == original_pwd

            # Rotating app_password updates credential and clears last_error
            before.last_error = "stale error"
            await db_session.commit()

            new_pwd = "qrst uvwx yzab cdef"
            rot_res = await alice_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={"app_password": new_pwd},
            )
            assert rot_res.status_code == 200, rot_res.text
            assert rot_res.json()["last_error"] is None
            assert rot_res.json()["status"] == "active"

            await db_session.refresh(before)
            assert before.encrypted_credential != enc_before
            assert _decrypt_secret(before.encrypted_credential) == new_pwd

            # SMTP-only success keeps Active so outreach can still send.
            adapter.fail_imap = True
            adapter.fail_smtp = False
            adapter.fail_auth = False
            smtp_only_pwd = "smtp only pass word"
            smtp_only = await alice_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={"app_password": smtp_only_pwd},
            )
            assert smtp_only.status_code == 200, smtp_only.text
            assert smtp_only.json()["status"] == "active"
            assert smtp_only.json()["last_error"]
            assert "IMAP" in (smtp_only.json()["last_error"] or "")

            adapter.fail_auth = True
            adapter.fail_imap = False
            before.status = "auth_error"
            await db_session.commit()
            bad_pwd = "zzzz aaaa bbbb cccc"
            bad_res = await alice_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={"app_password": bad_pwd},
            )
            assert bad_res.status_code == 400, bad_res.text
            await db_session.refresh(before)
            assert before.status == "auth_error"
            assert before.last_error
            assert _decrypt_secret(before.encrypted_credential) == bad_pwd

            resume_res = await alice_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={"status": "active"},
            )
            assert resume_res.status_code == 400, resume_res.text

            # Restore a working credential so host-default assertions stay clean.
            adapter.fail_auth = False
            restore = await alice_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={"app_password": new_pwd},
            )
            assert restore.status_code == 200, restore.text

            # Empty host strips back to Gmail defaults
            host_res = await alice_client.patch(
                f"/api/v1/email/accounts/{acct_id}",
                json={"imap_host": "   ", "smtp_host": ""},
            )
            assert host_res.status_code == 200, host_res.text
            assert host_res.json()["imap_host"] == "imap.gmail.com"
            assert host_res.json()["smtp_host"] == "smtp.gmail.com"
        finally:
            await alice_client.aclose()
            await bob_client.aclose()
    finally:
        app.dependency_overrides.pop(get_mail_adapter, None)
