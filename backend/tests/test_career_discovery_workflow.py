"""Tests for career discovery ownership verification, rejected sources, canonical URL dedup, redirects, and batch revalidation."""

from __future__ import annotations

import httpx
import pytest
import respx

from app.services.company_service import add_company_source, create_company
from app.services.discovery_service import (
    discover_career_sources_detailed,
    verify_source_ownership,
)


def test_ownership_verification_rejects_unrelated_and_mismatched_tenants():
    ok_wd, reason_wd = verify_source_ownership(
        "https://acme.wd5.myworkdayjobs.com/External",
        "Acme Corporation",
        reference_url="https://acme.com/careers",
    )
    assert ok_wd is True
    assert reason_wd is None

    ok_board, reason_board = verify_source_ownership(
        "https://www.indeed.com/cmp/Acme",
        "Acme Corporation",
        reference_url="https://acme.com/careers",
    )
    assert ok_board is False
    assert reason_board == "unrelated_job_board:indeed.com"

    ok_other, reason_other = verify_source_ownership(
        "https://othercorp.wd5.myworkdayjobs.com/External",
        "Acme Corporation",
        reference_url="https://acme.com/careers",
    )
    assert ok_other is False
    assert reason_other is not None and "ats_tenant_ownership_mismatch" in reason_other


@pytest.mark.asyncio
async def test_canonical_url_dedup_and_duplicate_company_prevention(db_session):
    c1 = await create_company(
        db_session,
        name="CanonicalCo",
        careers_url="https://boards.greenhouse.io/canonicalco",
    )
    assert c1.id is not None

    # Duplicate slug rejected
    with pytest.raises(ValueError, match="already exists"):
        await create_company(
            db_session,
            name="CanonicalCo",
            careers_url="https://jobs.lever.co/canonicalco",
        )

    # Canonical URL duplicate (with trailing slash + tracking query param) rejected on new company
    with pytest.raises(ValueError, match="already registered"):
        await create_company(
            db_session,
            name="CanonicalCo Two",
            careers_url="https://boards.greenhouse.io/canonicalco/?utm_source=linkedin",
        )

    # Canonical URL duplicate rejected on add_company_source
    c2 = await create_company(
        db_session,
        name="SecondCo",
        careers_url="https://jobs.lever.co/secondco",
    )
    with pytest.raises(ValueError, match="already registered"):
        await add_company_source(
            db_session,
            c2,
            source_url="https://boards.greenhouse.io/canonicalco/?ref=test",
        )


@pytest.mark.asyncio
async def test_discover_sources_api_returns_rejected_and_redirect_metadata(api_client):
    html = """
    <html><body>
      <a href="https://acme.wd5.myworkdayjobs.com/External">Acme Careers</a>
      <a href="https://www.linkedin.com/company/acme/jobs">LinkedIn</a>
      <a href="https://unrelated.wd1.myworkdayjobs.com/External">Partner Jobs</a>
    </body></html>
    """
    with respx.mock:
        respx.get("https://acme.com/careers").mock(
            return_value=httpx.Response(
                301,
                headers={"Location": "https://careers.acme.com/"},
            )
        )
        respx.get("https://careers.acme.com/").mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text=html,
            )
        )
        respx.get("https://careers.acme.com").mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text=html,
            )
        )
        respx.get("https://jobs.acme.com").mock(return_value=httpx.Response(404))
        respx.get("https://acme.com/jobs").mock(return_value=httpx.Response(404))
        respx.get("https://www.acme.com/careers").mock(return_value=httpx.Response(404))
        respx.get("https://acme.com/en/careers").mock(return_value=httpx.Response(404))
        respx.get("https://acme.com/global/en/careers").mock(return_value=httpx.Response(404))
        respx.get("https://acme.com/careers/engineering").mock(return_value=httpx.Response(404))

        report = await discover_career_sources_detailed(
            "https://acme.com/careers",
            company_name="Acme",
        )
        assert report.redirect_detected is True
        assert report.redirected_from == "https://acme.com/careers"
        assert report.final_url == "https://careers.acme.com/"
        assert len(report.discovered) == 1
        assert report.discovered[0].source_type == "workday"
        assert len(report.rejected) == 2

        login = await api_client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "SuperSecret123!"},
        )
        assert login.status_code == 200
        comp = await api_client.post(
            "/api/v1/companies",
            json={"name": "Acme", "careers_url": "https://acme.com/careers"},
        )
        assert comp.status_code == 201
        cid = comp.json()["id"]

        disc = await api_client.post(f"/api/v1/companies/{cid}/discover-sources?auto_add=true")
        assert disc.status_code == 200
        body = disc.json()
        assert body["redirect_detected"] is True
        assert body["final_url"] == "https://careers.acme.com/"
        assert len(body["discovered"]) == 1
        assert len(body["rejected_sources"]) == 2
        assert len(body["added_source_ids"]) == 1

        # Incremental batch discovery endpoint
        batch_res = await api_client.post(
            "/api/v1/companies/discover-batch",
            json={"company_ids": [cid], "auto_add": False},
        )
        assert batch_res.status_code == 200
        batch_body = batch_res.json()
        assert batch_body["processed_companies"] == 1
        assert batch_body["rejected_sources_count"] >= 2


@pytest.mark.asyncio
async def test_myworkdaysite_discovery_and_patch_cross_company_dedup(api_client):
    from app.services.discovery_service import extract_ats_urls_from_html

    extracted = extract_ats_urls_from_html(
        '<a href="https://acme.myworkdaysite.com/recruiting/acme/jobs">Jobs</a>',
        "https://acme.com/careers",
        "Acme",
    )
    assert len(extracted) == 1
    assert extracted[0].source_type == "workday"

    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200

    c1 = await api_client.post(
        "/api/v1/companies",
        json={"name": "OwnerOne", "careers_url": "https://boards.greenhouse.io/ownerone"},
    )
    c2 = await api_client.post(
        "/api/v1/companies",
        json={"name": "OwnerTwo", "careers_url": "https://boards.greenhouse.io/ownertwo"},
    )
    assert c1.status_code == 201 and c2.status_code == 201
    c2_data = c2.json()
    c2_src_id = c2_data["sources"][0]["id"]

    # PATCH source URL to another company's canonical URL must fail with 400
    patch_dup = await api_client.patch(
        f"/api/v1/companies/{c2_data['id']}/sources/{c2_src_id}",
        json={"source_url": "https://boards.greenhouse.io/ownerone/?utm_source=x"},
    )
    assert patch_dup.status_code == 400
    assert "already registered" in patch_dup.json()["detail"].lower()
