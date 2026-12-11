"""Tests for RevAuto hybrid contact sync (mocked HTTP + import mapping)."""

from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.mail.models import CompanyDomain
from app.outreach.models import Contact, ContactEmail
from app.outreach.revauto_service import (
    RevAutoCreditCeilingError,
    build_company_filters,
    collect_contacts_for_company,
    collect_via_export,
    import_revauto_contacts_for_user,
    normalize_export_row,
    normalize_reveal_payload,
    normalize_search_row,
    select_company_domains,
)
from app.services.company_service import create_company


def test_build_company_filters_uses_company_domains_array():
    schema = {
        "filters": {
            "type": "object",
            "properties": {
                "companyDomains": {"type": "array"},
                "companyNames": {"type": "array"},
            },
        }
    }
    assert build_company_filters(
        schema, company_name="Acme", company_domain="acme.com"
    ) == {"companyDomains": ["acme.com"]}
    assert build_company_filters(schema, company_name="Acme", company_domain=None) == {
        "companyNames": ["Acme"]
    }
    # Do not invent unsupported keys like bare "domain"
    assert build_company_filters({"fields": ["domain"]}, company_name="Acme", company_domain="acme.com") is None


def test_select_company_domains_prefers_canonical_over_recruiter():
    picked = select_company_domains(
        "Salesforce",
        [
            "thesalesforcerecruiter.com",
            "jobsinsalesforce.com",
            "salesforce.com",
        ],
    )
    assert picked[0] == "salesforce.com"


def test_normalize_search_row_maps_masked_fields():
    row = normalize_search_row(
        {
            "identity": "id-1",
            "person_name": "Ada Lovelace",
            "person_title": "Engineer",
            "organization_name": "Analytical Engines",
            "domain": "analytical.example",
            "linkedin_slug": "ada-lovelace",
            "tier": "verified",
            "has_email": True,
        }
    )
    assert row["identity"] == "id-1"
    assert row["full_name"] == "Ada Lovelace"
    assert row["company_domain"] == "analytical.example"
    assert row["linkedin_url"] == "https://www.linkedin.com/in/ada-lovelace"
    assert row["email"] == ""


def test_normalize_reveal_and_export_rows():
    revealed = normalize_reveal_payload(
        {
            "slug": "ada-lovelace",
            "person": {
                "name": "Ada Lovelace",
                "title": "Engineer",
                "email": "ada@analytical.example",
                "linkedin_url": "https://www.linkedin.com/in/ada-lovelace",
            },
            "company": {"name": "Analytical Engines", "domain": "analytical.example"},
            "quality": {"grade": "verified"},
            "revealed": True,
        },
        fallback={"identity": "id-1"},
    )
    assert revealed["email"] == "ada@analytical.example"
    assert revealed["identity"] == "id-1"
    assert revealed["company_domain"] == "analytical.example"

    exported = normalize_export_row(
        {
            "Email": "bob@acme.com",
            "Name": "Bob Builder",
            "Title": "PM",
            "Company": "Acme",
            "Company Domain": "acme.com",
            "linkedin_slug": "bob-builder",
        }
    )
    assert exported["email"] == "bob@acme.com"
    assert exported["full_name"] == "Bob Builder"
    assert exported["company_domain"] == "acme.com"
    assert exported["linkedin_url"] == "https://www.linkedin.com/in/bob-builder"


@pytest.mark.asyncio
async def test_hybrid_uses_reveal_path_when_total_at_or_under_threshold(monkeypatch):
    monkeypatch.setattr(settings, "REVAUTO_API_KEY", "test-key")

    reveal_calls = {"n": 0}

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/filters":
            return httpx.Response(200, json={"fields": []})
        if path in ("/api/v1/search", "/api/agent/search"):
            body = json.loads(request.content.decode() or "{}")
            assert "filters" in body
            assert body["filters"] == {"companyDomains": ["acme.com"]}
            return httpx.Response(
                200,
                json={
                    "total": 2,
                    "totalIsExact": True,
                    "rows": [
                        {
                            "identity": "id-a",
                            "person_name": "A Person",
                            "organization_name": "Acme",
                            "domain": "acme.com",
                            "linkedin_slug": "a-person",
                            "tier": "verified",
                            "has_email": True,
                        },
                        {
                            "identity": "id-b",
                            "person_name": "B Person",
                            "organization_name": "Acme",
                            "domain": "acme.com",
                            "linkedin_slug": "b-person",
                            "tier": "verified",
                            "has_email": True,
                        },
                    ],
                },
            )
        if path == "/api/v1/contacts/reveal":
            reveal_calls["n"] += 1
            body = json.loads(request.content.decode() or "{}")
            identity = body.get("identity")
            email = "a@acme.com" if identity == "id-a" else "b@acme.com"
            return httpx.Response(
                200,
                json={
                    "found": True,
                    "slug": identity,
                    "person": {"name": identity, "email": email, "title": "Eng"},
                    "company": {"name": "Acme", "domain": "acme.com"},
                    "quality": {"grade": "verified"},
                    "revealed": True,
                    "metered": body.get("maxCharge", 1) == 1,
                },
            )
        if path == "/api/v1/exports":
            pytest.fail("export path should not run for small audiences")
        return httpx.Response(404, json={"error": "not found", "path": path})

    async with httpx.AsyncClient(
        base_url="https://revauto.test",
        transport=httpx.MockTransport(_handler),
        headers={"X-API-Key": "test-key", "Content-Type": "application/json"},
    ) as client:
        result = await collect_contacts_for_company(
            client,
            company_name="Acme",
            company_domain="acme.com",
            max_per_company=10,
            reveal_threshold=25,
            max_charge_per_company=10,
            filters_schema={
                "filters": {"properties": {"companyDomains": {"type": "array"}, "companyNames": {"type": "array"}}}
            },
        )

    assert result["path"] == "reveal"
    assert result["total"] == 2
    assert len(result["items"]) == 2
    assert {i["email"] for i in result["items"]} == {"a@acme.com", "b@acme.com"}
    assert reveal_calls["n"] >= 2


@pytest.mark.asyncio
async def test_hybrid_uses_export_path_when_total_above_threshold(monkeypatch):
    monkeypatch.setattr(settings, "REVAUTO_API_KEY", "test-key")
    state = {"confirmed": False}

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/filters":
            return httpx.Response(
                200,
                json={"filters": {"properties": {"companyDomains": {"type": "array"}}}},
            )
        if path in ("/api/v1/search", "/api/agent/search"):
            body = json.loads(request.content.decode() or "{}")
            assert body.get("filters") == {"companyDomains": ["big.co"]}
            return httpx.Response(
                200,
                json={
                    "total": 40,
                    "totalIsExact": True,
                    "audience": {"filters": {"companyDomains": ["big.co"]}},
                    "rows": [],
                },
            )
        if path == "/api/v1/exports":
            body = json.loads(request.content.decode() or "{}")
            assert body.get("filters") == {"companyDomains": ["big.co"]}
            assert body.get("limit") == 10
            assert body.get("scope") == "all"
            assert body.get("contact") == "email"
            assert body.get("columns") == "full"
            assert "request" not in body
            return httpx.Response(
                202,
                json={
                    "id": "job-1",
                    "state": "awaiting_confirmation",
                    "quotedCredits": 5,
                    "availableCredits": 100,
                    "creditsUnlimited": False,
                },
            )
        if path == "/api/v1/jobs/job-1":
            if state["confirmed"]:
                return httpx.Response(200, json={"id": "job-1", "state": "ready"})
            return httpx.Response(
                200, json={"id": "job-1", "state": "awaiting_confirmation", "quotedCredits": 5}
            )
        if path == "/api/v1/exports/job-1/confirm":
            body = json.loads(request.content.decode() or "{}")
            assert body.get("maxCharge") == 5
            state["confirmed"] = True
            return httpx.Response(200, json={"id": "job-1", "state": "ready"})
        if path == "/api/v1/jobs/job-1/download":
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {
                            "email": "one@big.co",
                            "person_name": "One",
                            "organization_name": "Big Co",
                            "domain": "big.co",
                            "identity": "r1",
                            "tier": "verified",
                        },
                        {
                            "email": "two@big.co",
                            "person_name": "Two",
                            "organization_name": "Big Co",
                            "domain": "big.co",
                            "identity": "r2",
                            "tier": "verified",
                        },
                    ]
                },
            )
        if path == "/api/v1/contacts/reveal":
            pytest.fail("reveal path should not run for large audiences")
        return httpx.Response(404, json={"error": "not found", "path": path})

    async with httpx.AsyncClient(
        base_url="https://revauto.test",
        transport=httpx.MockTransport(_handler),
        headers={"X-API-Key": "test-key", "Content-Type": "application/json"},
    ) as client:
        result = await collect_contacts_for_company(
            client,
            company_name="Big Co",
            company_domain="big.co",
            max_per_company=10,
            reveal_threshold=25,
            max_charge_per_company=25,
            filters_schema={"filters": {"properties": {"companyDomains": {"type": "array"}}}},
        )

    assert result["path"] == "export"
    assert state["confirmed"] is True
    assert len(result["items"]) == 2
    assert result["items"][0]["email"] == "one@big.co"


@pytest.mark.asyncio
async def test_export_refuses_when_quoted_credits_exceed_ceiling(monkeypatch):
    monkeypatch.setattr(settings, "REVAUTO_API_KEY", "test-key")

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/exports":
            return httpx.Response(
                202,
                json={
                    "id": "job-x",
                    "state": "awaiting_confirmation",
                    "quotedCredits": 99,
                    "availableCredits": 1000,
                    "creditsUnlimited": False,
                },
            )
        if path == "/api/v1/jobs/job-x":
            return httpx.Response(
                200, json={"id": "job-x", "state": "awaiting_confirmation", "quotedCredits": 99}
            )
        if path.endswith("/confirm"):
            pytest.fail("confirm must not run when ceiling is exceeded")
        return httpx.Response(404, json={"error": "not found"})

    async with httpx.AsyncClient(
        base_url="https://revauto.test",
        transport=httpx.MockTransport(_handler),
        headers={"X-API-Key": "test-key", "Content-Type": "application/json"},
    ) as client:
        with pytest.raises(RevAutoCreditCeilingError):
            await collect_via_export(
                client,
                company_name="Big Co",
                company_domain="big.co",
                search_result={
                    "audience": {"filters": {"companyDomains": ["big.co"]}},
                    "total": 99,
                    "totalIsExact": True,
                },
                max_per_company=50,
                max_charge_per_company=25,
            )


@pytest.mark.asyncio
async def test_import_revauto_contacts_links_company(db_session, monkeypatch):
    monkeypatch.setattr(settings, "REVAUTO_API_KEY", "test-key")
    comp = await create_company(
        db_session,
        name="RevCo",
        careers_url="https://revco.example/careers",
        source_type="greenhouse",
    )
    await db_session.commit()

    from app.services.auth_service import ensure_admin_user

    admin, _ = await ensure_admin_user(db_session, "admin", "SuperSecret123!")
    imp = await import_revauto_contacts_for_user(
        db_session,
        owner_id=admin.id,
        items=[
            {
                "email": "pat@revco.example",
                "full_name": "Pat Example",
                "title": "Recruiter",
                "company_name": "RevCo",
                "company_domain": "revco.example",
                "linkedin_url": "https://www.linkedin.com/in/pat-example",
                "identity": "rev-1",
                "source": "revauto_reveal",
            }
        ],
        target_company_id=comp.id,
        eligibility_status="verified",
    )
    assert imp["imported"] == 1
    await db_session.commit()

    saved_email = (
        await db_session.execute(
            select(ContactEmail).where(ContactEmail.normalized_email == "pat@revco.example")
        )
    ).scalar_one()
    saved_contact = await db_session.get(Contact, saved_email.contact_id)
    assert saved_contact is not None
    assert saved_contact.company_id == comp.id
    assert saved_contact.source == "revauto"
    assert saved_contact.eligibility_status == "verified"

    dom = (
        await db_session.execute(select(CompanyDomain).where(CompanyDomain.domain == "revco.example"))
    ).scalar_one_or_none()
    assert dom is not None
