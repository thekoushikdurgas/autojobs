"""Targeted tests for API deduplication, overview query optimizations, and edge cases."""

from __future__ import annotations

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import User
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.models.monitoring import MonitoringRun


async def _login_admin(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert resp.status_code == 200, resp.text


@pytest.mark.asyncio
async def test_jobs_score_sort_deduplicates_multiple_matches(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await _login_admin(api_client)

    company = Company(name="Dedup Corp", slug="dedup-corp", careers_url="https://example.com/jobs")
    db_session.add(company)
    await db_session.flush()

    source = CompanySource(
        company_id=company.id,
        source_type="greenhouse",
        source_url="https://boards.greenhouse.io/dedup",
    )
    db_session.add(source)
    await db_session.flush()

    resume = (
        await db_session.execute(
            select(ResumeProfile).where(ResumeProfile.is_active.is_(True)).limit(1)
        )
    ).scalar_one()

    now = utcnow()
    j1 = JobPosting(
        company_id=company.id,
        company_source_id=source.id,
        source_job_id="j1",
        fingerprint="fp-1",
        content_hash="ch-1",
        title="Backend Engineer",
        status="open",
        location_eligibility="eligible",
        first_seen_at=now - timedelta(hours=2),
        last_seen_at=now,
    )
    j2 = JobPosting(
        company_id=company.id,
        company_source_id=source.id,
        source_job_id="j2",
        fingerprint="fp-2",
        content_hash="ch-2",
        title="Platform Engineer",
        status="open",
        location_eligibility="eligible",
        first_seen_at=now - timedelta(hours=1),
        last_seen_at=now,
    )
    db_session.add_all([j1, j2])
    await db_session.flush()

    # Insert multiple JobMatch rows for the SAME (job_posting_id, resume_profile_id)
    db_session.add_all(
        [
            JobMatch(
                job_posting_id=j1.id,
                resume_profile_id=resume.id,
                profile_version=resume.version,
                total_score=61.0,
                skills_score=60.0,
                responsibilities_score=60.0,
                experience_score=60.0,
                title_score=65.0,
                is_eligible_for_alert=False,
                scored_at=now - timedelta(hours=3),
            ),
            JobMatch(
                job_posting_id=j1.id,
                resume_profile_id=resume.id,
                profile_version=resume.version,
                total_score=88.5,
                skills_score=90.0,
                responsibilities_score=85.0,
                experience_score=90.0,
                title_score=88.0,
                is_eligible_for_alert=True,
                scored_at=now - timedelta(minutes=10),
            ),
            JobMatch(
                job_posting_id=j2.id,
                resume_profile_id=resume.id,
                profile_version=resume.version,
                total_score=74.0,
                skills_score=75.0,
                responsibilities_score=72.0,
                experience_score=75.0,
                title_score=74.0,
                is_eligible_for_alert=True,
                scored_at=now - timedelta(minutes=5),
            ),
        ]
    )
    await db_session.commit()

    # Hits prefer_score_first directly (len(rows) == limit == 2)
    resp = await api_client.get("/api/v1/jobs?limit=2&sort_by=score&include_total=false")
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    ids = [item["id"] for item in items]
    assert ids == [j1.id, j2.id]
    assert items[0]["latest_score"] == 88.5
    assert items[0]["is_eligible_for_alert"] is True

    # Hits prefer_score_first with min_score & include_total=true
    resp_total = await api_client.get(
        "/api/v1/jobs?limit=8&sort_by=score&min_score=50&include_total=true"
    )
    assert resp_total.status_code == 200, resp_total.text
    body = resp_total.json()
    assert body["total"] == 2
    assert [i["id"] for i in body["items"]] == [j1.id, j2.id]


@pytest.mark.asyncio
async def test_monitoring_overview_and_runs(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await _login_admin(api_client)

    company = Company(
        name="Metrics Corp",
        slug="metrics-corp",
        careers_url="https://example.com/careers",
        is_enabled=True,
    )
    db_session.add(company)
    await db_session.flush()

    source = CompanySource(
        company_id=company.id,
        source_type="lever",
        source_url="https://jobs.lever.co/metrics",
        is_enabled=True,
        consecutive_failures=2,
    )
    db_session.add(source)
    await db_session.flush()

    db_session.add(
        MonitoringRun(
            company_source_id=source.id,
            status="failed",
            duration_ms=120,
            error_message="timeout",
        )
    )
    await db_session.commit()

    ov = await api_client.get("/api/v1/monitoring/overview")
    assert ov.status_code == 200, ov.text
    ov_data = ov.json()
    assert ov_data["total_companies"] >= 1
    assert ov_data["active_companies"] >= 1
    assert ov_data["failing_sources"] >= 1
    assert "worker_scaling" in ov_data

    runs = await api_client.get("/api/v1/monitoring/runs?limit=10&sort_by=company&sort_dir=asc")
    assert runs.status_code == 200, runs.text
    runs_data = runs.json()
    assert len(runs_data) >= 1
    assert runs_data[0]["company_name"] == "Metrics Corp"
    assert runs_data[0]["source_type"] == "lever"


@pytest.mark.asyncio
async def test_forge_runs_and_profiles_and_company_edge_cases(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await _login_admin(api_client)

    admin = (await db_session.execute(select(User).where(User.username == "admin"))).scalar_one()

    db_session.add(
        VerifiedCareerProfileModel(
            id="prof-1",
            owner_id=admin.id,
            version=1,
            is_active=True,
            candidate_name="Test User",
            profile_json={"id": "prof-1", "basics": {"name": "Test User"}},
        )
    )
    db_session.add_all(
        [
            TailoringRunModel(
                id="run-with-gaps",
                owner_id=admin.id,
                company="Acme",
                title="SWE",
                run_status="completed",
                pdf_ready=True,
                result_json={"remaining_gaps": ["Kubernetes", "Go"], "large_payload": "x" * 500},
            ),
            TailoringRunModel(
                id="run-no-result",
                owner_id=admin.id,
                company="Beta",
                title="SRE",
                run_status="failed",
                pdf_ready=False,
                result_json=None,
            ),
        ]
    )
    no_src_company = Company(
        name="No Source Co",
        slug="no-source-co",
        careers_url="https://example.com/nosrc",
    )
    db_session.add(no_src_company)
    await db_session.commit()

    prof_resp = await api_client.get("/api/v1/forge/profiles")
    assert prof_resp.status_code == 200, prof_resp.text
    assert prof_resp.json()["profiles"][0]["id"] == "prof-1"

    runs_resp = await api_client.get("/api/v1/forge/runs?include_summary=false")
    assert runs_resp.status_code == 200, runs_resp.text
    runs_by_id = {r["run_id"]: r for r in runs_resp.json()["runs"]}
    assert runs_by_id["run-with-gaps"]["remaining_gaps"] == ["Kubernetes", "Go"]
    assert runs_by_id["run-no-result"]["remaining_gaps"] == []

    comp_resp = await api_client.get(f"/api/v1/companies/{no_src_company.id}")
    assert comp_resp.status_code == 200, comp_resp.text
    assert comp_resp.json()["sources"] == []

    missing_resp = await api_client.get("/api/v1/companies/999999")
    assert missing_resp.status_code == 404
