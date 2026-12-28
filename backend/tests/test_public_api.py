"""Tests for unauthenticated public catalog & search endpoints (/api/v1/public/*)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company, CompanySource
from app.models.job import JobPosting


@pytest.mark.asyncio
async def test_public_search_jobs_companies_and_titles(
    api_client: AsyncClient, db_session: AsyncSession
):
    enabled_co = Company(
        name="Acme Infra",
        slug="acme-infra",
        careers_url="https://acme.example.com/careers",
        is_enabled=True,
    )
    disabled_co = Company(
        name="Hidden Corp",
        slug="hidden-corp",
        careers_url="https://hidden.example.com/careers",
        is_enabled=False,
    )
    db_session.add_all([enabled_co, disabled_co])
    await db_session.flush()

    src_enabled = CompanySource(
        company_id=enabled_co.id,
        source_type="greenhouse",
        source_url="https://acme.example.com/careers",
        is_enabled=True,
    )
    src_disabled = CompanySource(
        company_id=disabled_co.id,
        source_type="greenhouse",
        source_url="https://hidden.example.com/careers",
        is_enabled=False,
    )
    db_session.add_all([src_enabled, src_disabled])
    await db_session.flush()

    j1 = JobPosting(
        company_id=enabled_co.id,
        company_source_id=src_enabled.id,
        source_job_id="j1",
        fingerprint="fp1",
        content_hash="ch1",
        title="Staff Backend Engineer",
        description="<p>Build distributed Python and Kubernetes systems.</p>",
        locations_json=["Remote"],
        work_mode="remote",
        required_skills_json=["Python", "Kubernetes"],
        status="open",
        job_url="https://acme.example.com/jobs/1",
    )
    j2 = JobPosting(
        company_id=disabled_co.id,
        company_source_id=src_disabled.id,
        source_job_id="j2",
        fingerprint="fp2",
        content_hash="ch2",
        title="Secret Role",
        description="Should not appear publicly",
        locations_json=["Remote"],
        work_mode="remote",
        status="open",
    )
    db_session.add_all([j1, j2])
    await db_session.commit()
    j1_id = j1.id

    # Unified search (unauthenticated)
    res = await api_client.get("/api/v1/public/search?q=Backend")
    assert res.status_code == 200
    body = res.json()
    assert body["jobs"]["total"] == 1
    assert body["jobs"]["items"][0]["title"] == "Staff Backend Engineer"
    assert body["titles"]["total"] == 1
    assert body["titles"]["items"][0]["slug"] == "staff-backend-engineer"

    # Disabled company and its jobs are excluded
    companies_res = await api_client.get("/api/v1/public/companies")
    assert companies_res.status_code == 200
    assert companies_res.json()["total"] == 1
    assert companies_res.json()["items"][0]["slug"] == "acme-infra"

    # Individual company page
    co_detail = await api_client.get("/api/v1/public/companies/acme-infra")
    assert co_detail.status_code == 200
    assert co_detail.json()["company"]["name"] == "Acme Infra"
    assert len(co_detail.json()["jobs"]) == 1

    # Individual job page (accessible by both slug and numeric ID, cleans HTML description)
    expected_slug = f"staff-backend-engineer-at-acme-infra-{j1_id}"
    assert body["jobs"]["items"][0]["slug"] == expected_slug
    job_detail_slug = await api_client.get(f"/api/v1/public/jobs/{expected_slug}")
    assert job_detail_slug.status_code == 200
    assert "Build distributed Python and Kubernetes systems." in job_detail_slug.json()["description"]

    job_detail = await api_client.get(f"/api/v1/public/jobs/{j1_id}")
    assert job_detail.status_code == 200
    assert job_detail.json()["slug"] == expected_slug

    # Individual job title page
    title_detail = await api_client.get("/api/v1/public/titles/staff-backend-engineer")
    assert title_detail.status_code == 200
    assert title_detail.json()["open_jobs_count"] == 1
    assert title_detail.json()["top_skills"] == ["Python", "Kubernetes"]

    # Disabled company returns 404
    hidden_res = await api_client.get("/api/v1/public/companies/hidden-corp")
    assert hidden_res.status_code == 404

    # Compact sitemap-data endpoint includes enabled company, open job, and title slug
    sm_res = await api_client.get("/api/v1/public/sitemap-data")
    assert sm_res.status_code == 200
    sm = sm_res.json()
    assert len(sm["jobs"]) == 1
    assert sm["jobs"][0]["id"] == j1_id
    assert sm["jobs"][0]["slug"] == expected_slug

    # Sitemap index & chunked endpoints
    idx_res = await api_client.get("/api/v1/public/sitemap-index?chunk_size=100")
    assert idx_res.status_code == 200
    idx = idx_res.json()
    assert idx["companies_pages"] == 1
    assert idx["titles_pages"] == 1
    assert idx["jobs_pages"] == 1

    chunk_res = await api_client.get("/api/v1/public/sitemap-chunk?type=jobs&page=1&limit=100")
    assert chunk_res.status_code == 200
    assert chunk_res.json()["items"][0]["slug"] == expected_slug
    assert [c["slug"] for c in sm["companies"]] == ["acme-infra"]
    assert sm["titles"] == ["staff-backend-engineer"]
