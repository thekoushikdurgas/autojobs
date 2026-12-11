"""Tests for OpenSearch contacts/companies/priority query & import integration."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.mail.models import CompanyDomain
from app.outreach.models import Contact, ContactEmail
from app.outreach.opensearch_service import (
    fetch_priority_contacts,
    get_opensearch_status,
    import_opensearch_contacts_for_user,
    search_opensearch_companies,
    search_opensearch_contacts,
)
from app.services.company_service import create_company


def _mock_opensearch_transport() -> httpx.MockTransport:
    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/":
            return httpx.Response(200, json={"cluster_name": "os-prod", "version": {"number": "3.6.0"}})
        if path == "/_cat/indices":
            return httpx.Response(
                200,
                json=[
                    {"index": "priority_job_contacts", "health": "green", "status": "open", "docs.count": "18651", "store.size": "3mb"},
                    {"index": "contacts_index", "health": "green", "status": "open", "docs.count": "47835541", "store.size": "72.9gb"},
                    {"index": "companies_index", "health": "green", "status": "open", "docs.count": "5490347", "store.size": "4.9gb"},
                ],
            )
        if path == "/contacts_index/_search":
            return httpx.Response(
                200,
                json={
                    "hits": {
                        "hits": [
                            {
                                "_source": {
                                    "uuid": "c-uuid-1",
                                    "first_name": "ananya",
                                    "last_name": "sharma",
                                    "email": "ananya.sharma@nutanix.com",
                                    "email_status": "verified",
                                    "title": "Staff Software Engineer",
                                    "seniority": "senior",
                                    "departments": ["engineering"],
                                    "company_id": "comp-uuid-1",
                                    "company_name": "Nutanix",
                                    "company_normalized_domain": "nutanix.com",
                                    "company_website": "https://nutanix.com",
                                    "linkedin_url": "https://linkedin.com/in/ananya",
                                    "country": "india",
                                    "ai_score": 88,
                                    "lead_score": 92,
                                }
                            }
                        ]
                    }
                },
            )
        if path == "/priority_job_contacts/_search":
            return httpx.Response(
                200,
                json={
                    "hits": {
                        "hits": [
                            {
                                "_source": {
                                    "company_uuid": "comp-uuid-1",
                                    "contact_uuid": "c-uuid-1",
                                    "linkedin_job_id": "4436016833",
                                    "matched_keywords": ["distributed", "python"],
                                    "priority_rank": 1,
                                    "priority_score": 95,
                                }
                            }
                        ]
                    }
                },
            )
        if path == "/linkedin_companies_index/_search":
            return httpx.Response(
                200,
                json={
                    "hits": {
                        "hits": [
                            {
                                "_source": {
                                    "company_uuid": "comp-uuid-1",
                                    "name": "Nutanix",
                                    "website": "https://nutanix.com",
                                }
                            }
                        ]
                    }
                },
            )
        if path == "/companies_index/_search":
            return httpx.Response(
                200,
                json={
                    "hits": {
                        "hits": [
                            {
                                "_source": {
                                    "uuid": "comp-uuid-1",
                                    "name": "Nutanix",
                                    "normalized_domain": "nutanix.com",
                                    "website": "https://nutanix.com",
                                    "employees_count": 6500,
                                    "industries": ["enterprise software"],
                                    "country": "united states",
                                }
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    return httpx.MockTransport(_handler)


@pytest.mark.asyncio
async def test_opensearch_queries_and_contact_import(api_client, db_session, monkeypatch):
    old_conn = settings.OPEN_SEARCH_CONNECTION
    monkeypatch.setattr(settings, "OPEN_SEARCH_CONNECTION", "https://opensearch.local:9200")
    try:
        async with httpx.AsyncClient(
            base_url="https://opensearch.local:9200", transport=_mock_opensearch_transport()
        ) as mock_client:
            status = await get_opensearch_status(client=mock_client)
            assert status["connected"] is True
            assert status["version"] == "3.6.0"
            assert len(status["indexes"]) == 3

            res = await search_opensearch_contacts(
                company_domain="nutanix.com", verified_only=True, client=mock_client
            )
            assert res["count"] == 1
            hit = res["items"][0]
            assert hit["full_name"] == "Ananya Sharma"
            assert hit["email"] == "ananya.sharma@nutanix.com"

            prio = await fetch_priority_contacts(q="python", client=mock_client)
            assert prio["count"] == 1
            assert prio["items"][0]["priority_score"] == 95
            assert prio["items"][0]["email"] == "ananya.sharma@nutanix.com"

            comps = await search_opensearch_companies(q="Nutanix", client=mock_client)
            assert comps["count"] == 1
            assert comps["items"][0]["domain"] == "nutanix.com"

        # Seed company Nutanix and verify import links company & domain cleanly
        comp = await create_company(
            db_session,
            name="Nutanix",
            careers_url="https://nutanix.com/careers",
            source_type="greenhouse",
        )
        await db_session.commit()

        from app.services.auth_service import ensure_admin_user

        admin, _ = await ensure_admin_user(db_session, "admin", "SuperSecret123!")
        imp = await import_opensearch_contacts_for_user(
            db_session,
            owner_id=admin.id,
            items=[hit],
            eligibility_status="verified",
        )
        assert imp["imported"] == 1

        saved_email = (
            await db_session.execute(
                select(ContactEmail).where(ContactEmail.normalized_email == "ananya.sharma@nutanix.com")
            )
        ).scalar_one()
        saved_contact = await db_session.get(Contact, saved_email.contact_id)
        assert saved_contact is not None
        assert saved_contact.company_id == comp.id
        assert saved_contact.source == "opensearch"
        assert saved_contact.eligibility_status == "verified"

        dom = (
            await db_session.execute(select(CompanyDomain).where(CompanyDomain.domain == "nutanix.com"))
        ).scalar_one_or_none()
        assert dom is not None
    finally:
        monkeypatch.setattr(settings, "OPEN_SEARCH_CONNECTION", old_conn)


@pytest.mark.asyncio
async def test_opensearch_templates_sequences_and_placeholder_rendering(monkeypatch) -> None:
    from app.outreach.opensearch_service import (
        get_opensearch_sequence_detail,
        search_opensearch_sequences,
        search_opensearch_templates,
    )
    from app.outreach.personalizer import render_template_placeholders

    old_conn = settings.OPEN_SEARCH_CONNECTION
    monkeypatch.setattr(settings, "OPEN_SEARCH_CONNECTION", "https://os.example.test:9200")
    try:
        async def _handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            if path == "/templates-v1/_search":
                return httpx.Response(
                    200,
                    json={
                        "hits": {
                            "hits": [
                                {
                                    "_id": "ce-system-referral-alternate",
                                    "_source": {
                                        "id": "ce-system-referral-alternate",
                                        "name": "Referral Template",
                                        "subject": "Referral request — {{.JobTitle}} at {{.JobCompany}}",
                                        "s3_key": "campaign-templates/email/ce-system-referral-alternate.json",
                                        "status": "active",
                                    },
                                }
                            ]
                        }
                    },
                )
            if path == "/sequences-v1/_search":
                return httpx.Response(
                    200,
                    json={
                        "hits": {
                            "hits": [
                                {
                                    "_id": "seq-1",
                                    "_source": {
                                        "id": "seq-1",
                                        "name": "referral sequence",
                                        "channel": "email",
                                        "status": "active",
                                    },
                                }
                            ]
                        }
                    },
                )
            if path == "/sequence-steps-v1/_search":
                return httpx.Response(
                    200,
                    json={
                        "hits": {
                            "hits": [
                                {
                                    "_id": "st-1",
                                    "_source": {
                                        "id": "st-1",
                                        "sequence_id": "seq-1",
                                        "step_order": 1,
                                        "step_type": "email",
                                        "condition": "always",
                                        "delay_amount": 3,
                                        "delay_unit": "days",
                                        "delay_seconds": 259200,
                                        "template_id": "ce-system-referral-alternate",
                                    },
                                }
                            ]
                        }
                    },
                )
            return httpx.Response(404, json={})

        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(base_url="https://os.example.test:9200", transport=transport) as client:
            tpls = await search_opensearch_templates(q="referral", client=client)
            assert tpls["count"] == 1
            seqs = await search_opensearch_sequences(q="referral", client=client)
            assert seqs["count"] == 1
            detail = await get_opensearch_sequence_detail("seq-1", client=client)
            assert detail["name"] == "referral sequence"
            assert detail["steps"][0]["delay_days"] == 3
            assert detail["steps"][0]["subject"] == "Referral request — {{.JobTitle}} at {{.JobCompany}}"

        rendered = render_template_placeholders(
            "Referral request — {{.JobTitle}} at {{.JobCompany}}",
            {"JobTitle": "Staff Engineer", "JobCompany": "Nvidia"},
        )
        assert rendered == "Referral request — Staff Engineer at Nvidia"
    finally:
        monkeypatch.setattr(settings, "OPEN_SEARCH_CONNECTION", old_conn)


@pytest.mark.asyncio
async def test_upsert_contact_recovers_from_unique_email_race(db_session, monkeypatch):
    """Concurrent inserts hitting uq_owner_contact_email must merge instead of failing the batch."""
    from app.outreach import contact_service as cs
    from app.outreach.contact_service import upsert_contact
    from app.services.auth_service import ensure_admin_user

    admin, _ = await ensure_admin_user(db_session, "admin", "SuperSecret123!")
    first, created = await upsert_contact(
        db_session,
        owner_id=admin.id,
        email="race@example.com",
        full_name="First Writer",
        source="opensearch",
        eligibility_status="verified",
    )
    assert created is True
    await db_session.commit()

    real_find = cs._find_contact_email
    calls = {"n": 0}

    async def flaky_find(db, *, owner_id: int, normalized_email: str):
        calls["n"] += 1
        if calls["n"] == 1:
            return None
        return await real_find(db, owner_id=owner_id, normalized_email=normalized_email)

    monkeypatch.setattr(cs, "_find_contact_email", flaky_find)
    second, created2 = await upsert_contact(
        db_session,
        owner_id=admin.id,
        email="race@example.com",
        full_name="Second Writer",
        source="opensearch",
        eligibility_status="verified",
    )
    assert created2 is False
    assert second.id == first.id
    assert calls["n"] >= 2


@pytest.mark.asyncio
async def test_sync_tracked_company_contacts_releases_db_before_http(db_session, monkeypatch):
    """Regression: OpenSearch pagination must not hold a DB transaction (pool/idle timeouts)."""
    from app.outreach.opensearch_service import sync_tracked_company_contacts
    from app.services.auth_service import ensure_admin_user
    from app.services.company_service import create_company

    admin, _ = await ensure_admin_user(db_session, "admin", "SuperSecret123!")
    comp = await create_company(
        db_session,
        name="SyncCo",
        careers_url="https://syncco.example/careers",
        source_type="greenhouse",
    )
    await db_session.commit()

    commits: list[str] = []
    original_commit = db_session.commit

    async def tracking_commit():
        commits.append("commit")
        return await original_commit()

    monkeypatch.setattr(db_session, "commit", tracking_commit)

    async def _handler(request: httpx.Request) -> httpx.Response:
        # HTTP must only run after the metadata commit released the connection.
        assert commits, "expected DB commit before OpenSearch HTTP"
        if request.url.path.endswith("/contacts_index/_search"):
            return httpx.Response(
                200,
                json={
                    "hits": {
                        "hits": [
                            {
                                "_source": {
                                    "uuid": "sync-1",
                                    "first_name": "Sam",
                                    "last_name": "Sync",
                                    "email": "sam.sync@syncco.example",
                                    "email_status": "verified",
                                    "title": "Engineer",
                                    "company_name": "SyncCo",
                                    "company_normalized_domain": "syncco.example",
                                }
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404, json={})

    old_conn = settings.OPEN_SEARCH_CONNECTION
    monkeypatch.setattr(settings, "OPEN_SEARCH_CONNECTION", "https://opensearch.local:9200")
    try:
        async with httpx.AsyncClient(
            base_url="https://opensearch.local:9200",
            transport=httpx.MockTransport(_handler),
        ) as mock_client:
            result = await sync_tracked_company_contacts(
                db_session,
                owner_id=admin.id,
                company_ids=[comp.id],
                max_per_company=5,
                verified_email_only=True,
                client=mock_client,
            )
        assert result["companies_checked"] == 1
        assert result["imported"] >= 1
        assert len(commits) >= 2  # metadata release + import commit
    finally:
        monkeypatch.setattr(settings, "OPEN_SEARCH_CONNECTION", old_conn)
