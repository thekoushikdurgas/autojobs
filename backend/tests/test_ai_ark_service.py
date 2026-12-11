"""Tests for AI Ark preview + export/single contact sync."""

from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.mail.models import CompanyDomain
from app.outreach.ai_ark_service import (
    AiArkCreditCeilingError,
    _preview_attempt_budget,
    build_people_filters,
    collect_contacts_for_company,
    collect_via_export_single,
    estimate_export_single_credits,
    get_ai_ark_api_keys,
    import_ai_ark_contacts_for_user,
    normalize_ai_ark_person,
)
from app.outreach.company_domain_match import select_company_domains
from app.outreach.models import Contact, ContactEmail
from app.services.company_service import create_company


def test_build_people_filters_uses_domain_array_shape():
    filters = build_people_filters(company_name="Acme", company_domains=["acme.com", "jobsacme.com"])
    assert filters["account"]["domain"] == {"any": {"include": ["acme.com"]}}


def test_normalize_ai_ark_person_from_v2_envelope():
    item = normalize_ai_ark_person(
        {
            "status": 200,
            "error": None,
            "data": {
                "id": "p1",
                "profile": {"full_name": "Pat Example", "title": "Engineer"},
                "link": {"linkedin": "https://www.linkedin.com/in/pat"},
                "company": {"name": "Acme", "link": {"domain": "https://acme.com"}},
                "email": {"state": "DONE", "output": [{"address": "pat@acme.com", "status": "VALID"}]},
            },
        }
    )
    assert item["email"] == "pat@acme.com"
    assert item["company_domain"] == "acme.com"
    assert item["full_name"] == "Pat Example"


def test_estimate_export_single_credits():
    assert estimate_export_single_credits(preview_pages=1, people=5) == 6.0


def test_preview_attempt_budget_never_exceeds_credit_room():
    # Regression: max_per_company=10000 must not request 100 preview pages on a 50-credit cap.
    assert _preview_attempt_budget(target=10000, max_credits_per_company=50) <= 49
    assert _preview_attempt_budget(target=2, max_credits_per_company=50) == 6


def test_get_ai_ark_api_keys_merges_manual_sources(monkeypatch):
    monkeypatch.setattr(settings, "AI_ARK_API_KEYS", "keyA, keyB")
    monkeypatch.setattr(settings, "AI_ARK_API_KEY", "keyA")
    monkeypatch.setattr(settings, "AI_ARK_API_KEY_2", "keyC")
    monkeypatch.setattr(settings, "AI_ARK_API_KEY_3", "")
    monkeypatch.setattr(settings, "AI_ARK_API_KEY_4", "")
    monkeypatch.setattr(settings, "AI_ARK_API_KEY_5", "")
    assert get_ai_ark_api_keys() == ["keyA", "keyB", "keyC"]


@pytest.mark.asyncio
async def test_collect_uses_export_single_not_async_jobs(monkeypatch):
    monkeypatch.setattr(settings, "AI_ARK_API_KEY", "test-key")
    export_calls = {"n": 0}

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/v1/payments/credits"):
            return httpx.Response(200, json={"total": 100})
        if path.endswith("/v1/people/preview"):
            body = json.loads(request.content.decode() or "{}")
            size = int(body.get("size") or 1)
            # First call in collect_contacts_for_company uses size=1 for count.
            if size == 1:
                return httpx.Response(
                    200,
                    json={
                        "totalElements": 2,
                        "content": [{"id": "a1", "profile": {}, "link": {}}],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "totalElements": 2,
                    "content": [
                        {"id": "a1", "profile": {"full_name": "A"}, "link": {}},
                        {"id": "a2", "profile": {"full_name": "B"}, "link": {}},
                    ],
                },
            )
        if path.endswith("/v2/people/export/single"):
            export_calls["n"] += 1
            body = json.loads(request.content.decode() or "{}")
            pid = body.get("id")
            return httpx.Response(
                200,
                json={
                    "status": 200,
                    "error": None,
                    "data": {
                        "id": pid,
                        "profile": {"full_name": pid, "title": "Eng"},
                        "company": {"name": "Acme", "link": {"domain": "acme.com"}},
                        "email": {"output": [{"address": f"{pid}@acme.com"}]},
                        "link": {"linkedin": f"https://www.linkedin.com/in/{pid}"},
                    },
                },
            )
        if "email-finder" in path or path.endswith("/v1/people/export"):
            pytest.fail("async email-finder/export jobs must not be used")
        return httpx.Response(404, json={"error": "not found", "path": path})

    async with httpx.AsyncClient(
        base_url="https://api.ai-ark.test/api/developer-portal",
        transport=httpx.MockTransport(_handler),
        headers={"X-TOKEN": "test-key", "Content-Type": "application/json"},
    ) as client:
        result = await collect_contacts_for_company(
            client,
            company_name="Acme",
            company_domain="acme.com",
            max_per_company=5,
            max_credits_per_company=20,
        )

    assert result["path"] == "export_single"
    assert result["total"] == 2
    assert export_calls["n"] >= 2
    assert {i["email"] for i in result["items"]} == {"a1@acme.com", "a2@acme.com"}


@pytest.mark.asyncio
async def test_export_single_respects_credit_ceiling(monkeypatch):
    monkeypatch.setattr(settings, "AI_ARK_API_KEY", "test-key")

    def _handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("should refuse before HTTP when credit ceiling is too low")

    async with httpx.AsyncClient(
        base_url="https://api.ai-ark.test/api/developer-portal",
        transport=httpx.MockTransport(_handler),
        headers={"X-TOKEN": "test-key"},
    ) as client:
        with pytest.raises(AiArkCreditCeilingError):
            await collect_via_export_single(
                client,
                filters={"account": {"domain": {"any": {"include": ["big.co"]}}}},
                max_per_company=100,
                max_credits_per_company=0.5,
            )


@pytest.mark.asyncio
async def test_export_single_oversamples_when_first_has_no_email(monkeypatch):
    """max_per_company=1 must still try later preview rows if the first lacks email."""
    monkeypatch.setattr(settings, "AI_ARK_API_KEY", "test-key")

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/v1/people/preview"):
            return httpx.Response(
                200,
                json={
                    "totalElements": 3,
                    "content": [
                        {"id": "no-mail", "profile": {"full_name": "A"}, "link": {}},
                        {"id": "has-mail", "profile": {"full_name": "B"}, "link": {}},
                        {"id": "extra", "profile": {"full_name": "C"}, "link": {}},
                    ],
                },
            )
        if path.endswith("/v2/people/export/single"):
            body = json.loads(request.content.decode() or "{}")
            pid = body.get("id")
            if pid == "no-mail":
                return httpx.Response(
                    200,
                    json={
                        "status": 200,
                        "error": None,
                        "data": {
                            "id": pid,
                            "profile": {"full_name": "A"},
                            "company": {"name": "Co", "link": {"domain": "co.com"}},
                            "email": {"output": []},
                        },
                    },
                )
            return httpx.Response(
                200,
                json={
                    "status": 200,
                    "error": None,
                    "data": {
                        "id": pid,
                        "profile": {"full_name": "B"},
                        "company": {"name": "Co", "link": {"domain": "co.com"}},
                        "email": {"output": [{"address": f"{pid}@co.com"}]},
                    },
                },
            )
        return httpx.Response(404, json={"error": "not found"})

    async with httpx.AsyncClient(
        base_url="https://api.ai-ark.test/api/developer-portal",
        transport=httpx.MockTransport(_handler),
        headers={"X-TOKEN": "test-key", "Content-Type": "application/json"},
    ) as client:
        items, meta = await collect_via_export_single(
            client,
            filters={"account": {"domain": {"any": {"include": ["co.com"]}}}},
            max_per_company=1,
            max_credits_per_company=10,
        )

    assert meta["export_attempts"] >= 2
    assert len(items) == 1
    assert items[0]["email"] == "has-mail@co.com"


@pytest.mark.asyncio
async def test_import_ai_ark_contacts_links_company(db_session, monkeypatch):
    monkeypatch.setattr(settings, "AI_ARK_API_KEY", "test-key")
    comp = await create_company(
        db_session,
        name="ArkCo",
        careers_url="https://arkco.example/careers",
        source_type="greenhouse",
    )
    await db_session.commit()

    from app.services.auth_service import ensure_admin_user

    admin, _ = await ensure_admin_user(db_session, "admin", "SuperSecret123!")
    imp = await import_ai_ark_contacts_for_user(
        db_session,
        owner_id=admin.id,
        items=[
            {
                "id": "ark-1",
                "email": "pat@arkco.example",
                "full_name": "Pat Example",
                "title": "Recruiter",
                "company_name": "ArkCo",
                "company_domain": "arkco.example",
                "linkedin_url": "https://www.linkedin.com/in/pat-example",
            }
        ],
        target_company_id=comp.id,
        eligibility_status="verified",
    )
    assert imp["imported"] == 1
    await db_session.commit()

    saved_email = (
        await db_session.execute(
            select(ContactEmail).where(ContactEmail.normalized_email == "pat@arkco.example")
        )
    ).scalar_one()
    saved_contact = await db_session.get(Contact, saved_email.contact_id)
    assert saved_contact is not None
    assert saved_contact.company_id == comp.id
    assert saved_contact.source == "ai_ark"

    dom = (
        await db_session.execute(select(CompanyDomain).where(CompanyDomain.domain == "arkco.example"))
    ).scalar_one_or_none()
    assert dom is not None


def test_shared_domain_match_still_ranks_salesforce():
    picked = select_company_domains(
        "Salesforce",
        ["thesalesforcerecruiter.com", "salesforce.com"],
    )
    assert picked[0] == "salesforce.com"
