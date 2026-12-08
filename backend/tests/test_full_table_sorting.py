"""Tests verifying full-dataset SQL sorting (before offset/limit) across all table APIs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import Company, CompanySource
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.models.monitoring import MonitoringRun
from app.models.notification import NotificationLog, NotificationOutbox


async def _login(client: AsyncClient) -> None:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert res.status_code == 200


@pytest.mark.asyncio
async def test_jobs_full_dataset_sorting_across_pages_and_nulls_last(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await _login(api_client)
    now = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)

    company = Company(name="Acme Corp", slug="acme-corp", careers_url="https://acme.example/jobs")
    db_session.add(company)
    await db_session.flush()
    source = CompanySource(
        company_id=company.id,
        source_type="greenhouse",
        source_url="https://acme.example/jobs",
    )
    db_session.add(source)
    await db_session.flush()

    resume = (await db_session.execute(ResumeProfile.__table__.select())).first()
    assert resume is not None

    specs = [
        ("Zeta Backend Engineer", 45.0, now - timedelta(hours=3), "open"),
        ("Alpha Frontend Engineer", 92.5, now - timedelta(hours=1), "closed"),
        ("Beta Platform Engineer", None, now - timedelta(hours=2), "open"),
        ("Gamma AI Engineer", 78.0, now - timedelta(hours=4), "open"),
    ]
    for idx, (title, score, seen_at, st) in enumerate(specs, start=1):
        job = JobPosting(
            company_id=company.id,
            company_source_id=source.id,
            source_job_id=f"ext-{idx}",
            fingerprint=f"fp-{idx}",
            content_hash=f"ch-{idx}",
            title=title,
            locations_json=["Bengaluru, India"],
            work_mode="remote",
            location_eligibility="eligible",
            status=st,
            first_seen_at=seen_at,
            last_seen_at=seen_at,
        )
        db_session.add(job)
        await db_session.flush()
        if score is not None:
            db_session.add(
                JobMatch(
                    job_posting_id=job.id,
                    resume_profile_id=resume.id,
                    profile_version=1,
                    total_score=score,
                    skills_score=score,
                    responsibilities_score=score,
                    experience_score=score,
                    title_score=score,
                    is_eligible_for_alert=score >= 65.0,
                )
            )
    await db_session.commit()

    # Sort by title ascending across full dataset with limit=2
    p1 = await api_client.get("/api/v1/jobs?sort_by=title&sort_dir=asc&limit=2&offset=0")
    p2 = await api_client.get("/api/v1/jobs?sort_by=title&sort_dir=asc&limit=2&offset=2")
    assert p1.status_code == 200 and p2.status_code == 200
    assert [j["title"] for j in p1.json()["items"]] == [
        "Alpha Frontend Engineer",
        "Beta Platform Engineer",
    ]
    assert [j["title"] for j in p2.json()["items"]] == [
        "Gamma AI Engineer",
        "Zeta Backend Engineer",
    ]

    # Sort by latest_score ascending: NULL score must remain last across full dataset
    res_asc = await api_client.get("/api/v1/jobs?sort_by=latest_score&sort_dir=asc&limit=4")
    assert res_asc.status_code == 200
    assert [j["latest_score"] for j in res_asc.json()["items"]] == [45.0, 78.0, 92.5, None]

    # Sort by latest_score descending: NULL score must also remain last
    res_desc = await api_client.get("/api/v1/jobs?sort_by=latest_score&sort_dir=desc&limit=4")
    assert res_desc.status_code == 200
    assert [j["latest_score"] for j in res_desc.json()["items"]] == [92.5, 78.0, 45.0, None]


@pytest.mark.asyncio
async def test_monitoring_and_company_runs_full_dataset_sorting(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await _login(api_client)
    now = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)

    c_z = Company(name="Zephyr Labs", slug="zephyr-labs", careers_url="https://zephyr.example")
    c_a = Company(name="Apex Systems", slug="apex-systems", careers_url="https://apex.example")
    db_session.add_all([c_z, c_a])
    await db_session.flush()

    s_z = CompanySource(company_id=c_z.id, source_type="workday", source_url=c_z.careers_url)
    s_a = CompanySource(company_id=c_a.id, source_type="ashby", source_url=c_a.careers_url)
    db_session.add_all([s_z, s_a])
    await db_session.flush()

    db_session.add_all(
        [
            MonitoringRun(
                company_source_id=s_z.id,
                status="success",
                started_at=now - timedelta(minutes=30),
                duration_ms=500,
                jobs_discovered=10,
                jobs_inserted=2,
            ),
            MonitoringRun(
                company_source_id=s_z.id,
                status="failed",
                started_at=now - timedelta(minutes=20),
                duration_ms=None,
                jobs_discovered=0,
                jobs_inserted=0,
                error_message="Timeout",
            ),
            MonitoringRun(
                company_source_id=s_z.id,
                status="success",
                started_at=now - timedelta(minutes=10),
                duration_ms=120,
                jobs_discovered=42,
                jobs_inserted=8,
            ),
            MonitoringRun(
                company_source_id=s_a.id,
                status="success",
                started_at=now - timedelta(minutes=5),
                duration_ms=300,
                jobs_discovered=25,
                jobs_inserted=5,
            ),
        ]
    )
    await db_session.commit()

    # Company detail runs: sort by duration_ms asc with limit=3 (nulls last)
    r_dur = await api_client.get(
        f"/api/v1/companies/{c_z.id}/runs?sort_by=duration_ms&sort_dir=asc&limit=3"
    )
    assert r_dur.status_code == 200
    assert [r["duration_ms"] for r in r_dur.json()] == [120, 500, None]

    # Monitoring runs: sort by company asc with limit=2 picks Apex before Zephyr across full table
    r_co = await api_client.get("/api/v1/monitoring/runs?sort_by=company&sort_dir=asc&limit=2")
    assert r_co.status_code == 200
    assert r_co.json()[0]["company_name"] == "Apex Systems"
    assert r_co.json()[1]["company_name"] == "Zephyr Labs"

    # Monitoring runs: sort by jobs_discovered desc with limit=2 picks 42 then 25 before limit
    r_jobs = await api_client.get(
        "/api/v1/monitoring/runs?sort_by=jobs_discovered&sort_dir=desc&limit=2"
    )
    assert r_jobs.status_code == 200
    assert [r["jobs_discovered"] for r in r_jobs.json()] == [42, 25]


@pytest.mark.asyncio
async def test_notifications_outbox_and_logs_full_dataset_sorting(
    api_client: AsyncClient, db_session: AsyncSession
) -> None:
    await _login(api_client)
    now = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)

    company = Company(name="Nova", slug="nova", careers_url="https://nova.example")
    db_session.add(company)
    await db_session.flush()
    source = CompanySource(
        company_id=company.id, source_type="lever", source_url=company.careers_url
    )
    db_session.add(source)
    await db_session.flush()

    j1 = JobPosting(
        company_id=company.id,
        company_source_id=source.id,
        source_job_id="n1",
        fingerprint="fp-n1",
        content_hash="ch-n1",
        title="Zebra Architect",
    )
    j2 = JobPosting(
        company_id=company.id,
        company_source_id=source.id,
        source_job_id="n2",
        fingerprint="fp-n2",
        content_hash="ch-n2",
        title="Aardvark Engineer",
    )
    db_session.add_all([j1, j2])
    await db_session.flush()

    admin_id = (await api_client.get("/api/v1/auth/me")).json()["id"]
    db_session.add_all(
        [
            NotificationOutbox(
                owner_id=admin_id,
                job_posting_id=j1.id,
                channel="telegram",
                idempotency_key="k1",
                status="failed",
                attempt_count=5,
                payload_json={"title": "Zebra Architect"},
                created_at=now - timedelta(minutes=10),
            ),
            NotificationOutbox(
                owner_id=admin_id,
                job_posting_id=j2.id,
                channel="telegram",
                idempotency_key="k2",
                status="sent",
                attempt_count=1,
                payload_json={"title": "Aardvark Engineer"},
                created_at=now - timedelta(minutes=20),
            ),
        ]
    )
    db_session.add_all(
        [
            NotificationLog(
                owner_id=admin_id,
                channel="telegram",
                status="failed",
                http_status=None,
                sent_at=now - timedelta(minutes=15),
            ),
            NotificationLog(
                owner_id=admin_id,
                channel="telegram",
                status="failed",
                http_status=500,
                sent_at=now - timedelta(minutes=10),
            ),
            NotificationLog(
                owner_id=admin_id,
                channel="telegram",
                status="sent",
                http_status=200,
                sent_at=now - timedelta(minutes=5),
            ),
        ]
    )
    await db_session.commit()

    # Outbox sorted by job title asc with limit=1 must pick Aardvark Engineer even though created earlier
    o_res = await api_client.get("/api/v1/notifications/outbox?sort_by=job&sort_dir=asc&limit=1")
    assert o_res.status_code == 200
    assert o_res.json()[0]["job_posting_id"] == j2.id

    # Logs sorted by http_status asc must place NULL last
    l_res = await api_client.get(
        "/api/v1/notifications/logs?sort_by=http_status&sort_dir=asc&limit=3"
    )
    assert l_res.status_code == 200
    assert [item["http_status"] for item in l_res.json()] == [200, 500, None]
