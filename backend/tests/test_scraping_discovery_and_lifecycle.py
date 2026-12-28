"""Tests for multi-source CRUD, ATS discovery, SPA/soft-block detection, cross-source dedup, retention, and pagination."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import httpx
import pytest
import respx
from sqlalchemy import select

from app.adapters.ats import SmartRecruitersAdapter
from app.adapters.base import EmptyOrBlockedScrapeError, NormalizedJob
from app.adapters.generic import GenericHtmlAdapter
from app.models.base import utcnow
from app.models.job import JobPosting
from app.services.company_service import (
    add_company_source,
    create_company,
)
from app.services.discovery_service import discover_career_sources, extract_ats_urls_from_html
from app.services.job_ingestion_service import ingest_discovered_jobs
from app.services.maintenance_service import (
    auto_close_stale_open_jobs,
    purge_expired_jobs,
    reprobe_transient_paused_sources,
)


@pytest.mark.asyncio
async def test_multi_source_api_and_csv_import(api_client, db_session):
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200

    # Import CSV with two distinct career URLs for the same company
    csv_body = (
        "name,careers_url,source_type\n"
        "Acme Corp,https://boards.greenhouse.io/acme-eng,greenhouse\n"
        "Acme Corp,https://jobs.lever.co/acme-gtm,lever\n"
        "Acme Corp,https://boards.greenhouse.io/acme-eng,greenhouse\n"
    )
    imp = await api_client.post(
        "/api/v1/companies/import",
        files={"file": ("multi.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert imp.status_code == 200
    data = imp.json()
    assert data["imported_count"] == 2
    assert data["duplicate_count"] == 1
    assert data["imported"][1]["added_source"] is True

    company_id = data["imported"][0]["id"]

    # Add a 3rd source via POST /sources
    add_res = await api_client.post(
        f"/api/v1/companies/{company_id}/sources",
        json={
            "source_url": "https://jobs.ashbyhq.com/acme-ai",
            "poll_interval_seconds": 600,
        },
    )
    assert add_res.status_code == 201
    src3 = add_res.json()
    assert src3["source_type"] == "ashby"
    assert src3["poll_interval_seconds"] == 600

    # Update the 3rd source via PATCH /sources/{id}
    patch_res = await api_client.patch(
        f"/api/v1/companies/{company_id}/sources/{src3['id']}",
        json={"is_enabled": False, "poll_interval_seconds": 900},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["is_enabled"] is False
    assert patch_res.json()["poll_interval_seconds"] == 900

    # Delete the 3rd source via DELETE /sources/{id}
    del_res = await api_client.delete(f"/api/v1/companies/{company_id}/sources/{src3['id']}")
    assert del_res.status_code == 204


@pytest.mark.asyncio
async def test_career_discovery_html_and_endpoint(api_client):
    html = """
    <html><body>
      <a href="https://boards.greenhouse.io/exampleco">Engineering Jobs</a>
      <iframe src="https://exampleco.wd5.myworkdayjobs.com/External/job/Austin-TX/SWE_R123/apply"></iframe>
      <a href="http://127.0.0.1/internal-admin">Internal</a>
    </body></html>
    """
    extracted = extract_ats_urls_from_html(html, "https://exampleco.com/careers", "ExampleCo")
    types = {d.source_type for d in extracted}
    assert types == {"greenhouse", "workday"}
    assert all("127.0.0.1" not in d.source_url for d in extracted)
    wd_urls = [d.source_url for d in extracted if d.source_type == "workday"]
    assert wd_urls == ["https://exampleco.wd5.myworkdayjobs.com/External"]

    with respx.mock:
        respx.get("https://exampleco.com/careers").mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text=html,
            )
        )
        respx.get("https://careers.exampleco.com").mock(return_value=httpx.Response(404))
        respx.get("https://jobs.exampleco.com").mock(return_value=httpx.Response(404))
        respx.get("https://exampleco.com/jobs").mock(return_value=httpx.Response(404))

        found = await discover_career_sources("https://exampleco.com/careers", company_name="ExampleCo")
        assert {d.source_type for d in found} == {"greenhouse", "workday"}

        login = await api_client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "SuperSecret123!"},
        )
        assert login.status_code == 200
        comp = await api_client.post(
            "/api/v1/companies",
            json={"name": "ExampleCo", "careers_url": "https://exampleco.com/careers"},
        )
        assert comp.status_code == 201
        cid = comp.json()["id"]

        disc = await api_client.post(f"/api/v1/companies/{cid}/discover-sources?auto_add=true")
        assert disc.status_code == 200
        body = disc.json()
        assert len(body["discovered"]) == 2
        assert len(body["added_source_ids"]) == 2


@pytest.mark.asyncio
async def test_generic_html_spa_and_soft_block_raise_error():
    adapter = GenericHtmlAdapter(
        "https://spa.example.com/careers",
        config={"playwright_fallback": False},
    )

    with respx.mock:
        respx.get("https://spa.example.com/careers").mock(
            return_value=httpx.Response(
                200,
                text="<html><body><div id='root'></div><script src='/app.js'></script></body></html>",
            )
        )
        with pytest.raises(EmptyOrBlockedScrapeError) as exc_info:
            await adapter.run("spa-example")
        assert exc_info.value.reason == "spa_shell"

        respx.get("https://spa.example.com/careers").mock(
            return_value=httpx.Response(
                200,
                text="<html><title>Attention Required! | Cloudflare</title><body>cf-browser-verification</body></html>",
            )
        )
        with pytest.raises(EmptyOrBlockedScrapeError) as exc_info2:
            await adapter.run("spa-example")
        assert exc_info2.value.reason == "soft_block"


@pytest.mark.asyncio
async def test_cross_source_dedup_and_30d_stale_closure(db_session):
    company = await create_company(
        db_session,
        name="MultiPortal Inc",
        careers_url="https://boards.greenhouse.io/multiportal",
        source_type="greenhouse",
    )
    src1 = company.sources[0]
    src2 = await add_company_source(
        db_session,
        company,
        source_url="https://jobs.lever.co/multiportal",
        source_type="lever",
    )

    job_s1 = NormalizedJob(
        source_job_id="GH-1",
        title="Staff Backend Engineer",
        description="Python and PostgreSQL.",
        locations=["Bengaluru, India"],
        work_mode="hybrid",
        apply_url="https://boards.greenhouse.io/multiportal/jobs/1",
    ).finalize(company.slug)

    job_s2_dup = NormalizedJob(
        source_job_id="LV-99",
        title="Staff Backend Engineer",
        description="Python and PostgreSQL.",
        locations=["Bengaluru, India"],
        work_mode="hybrid",
        apply_url="https://jobs.lever.co/multiportal/99",
    ).finalize(company.slug)

    s1 = await ingest_discovered_jobs(db_session, source=src1, jobs=[job_s1])
    assert s1.jobs_inserted == 1

    # Second source has same title + location -> cross-source deduplicated
    s2 = await ingest_discovered_jobs(db_session, source=src2, jobs=[job_s2_dup])
    assert s2.jobs_inserted == 0

    all_jobs = (await db_session.execute(select(JobPosting))).scalars().all()
    assert len(all_jobs) == 1

    # Age the open job > 30 days without being seen -> auto_close_stale_open_jobs closes it -> purge deletes it
    old_ts = utcnow() - timedelta(days=35)
    all_jobs[0].first_seen_at = old_ts
    all_jobs[0].last_seen_at = old_ts
    await db_session.flush()

    closed_count = await auto_close_stale_open_jobs(db_session, stale_days=30)
    assert closed_count == 1
    assert all_jobs[0].status == "closed"

    purged = await purge_expired_jobs(db_session, retention_days=30)
    assert purged == 1
    remaining = (await db_session.execute(select(JobPosting))).scalars().all()
    assert remaining == []


@pytest.mark.asyncio
async def test_smartrecruiters_pagination_and_half_open_reprobe(db_session):
    adapter = SmartRecruitersAdapter(
        "https://careers.smartrecruiters.com/Acme",
        config={"fetch_details": False, "max_pages": 2},
    )
    page0 = [{"id": f"id-{i}", "name": f"Role {i}"} for i in range(100)]
    page1 = [{"id": "id-100", "name": "Role 100"}]

    with respx.mock:
        respx.get("https://api.smartrecruiters.com/v1/companies/Acme/postings?limit=100").mock(
            return_value=httpx.Response(200, json={"totalFound": 101, "content": page0})
        )
        respx.get(
            "https://api.smartrecruiters.com/v1/companies/Acme/postings?limit=100&offset=100"
        ).mock(return_value=httpx.Response(200, json={"totalFound": 101, "content": page1}))

        jobs, _ = await adapter.run("acme")
        assert len(jobs) == 101

    # Half-open re-probe re-enables transient-paused source after cooldown, skips hard error
    comp = await create_company(
        db_session,
        name="TransientCo",
        careers_url="https://transient.example.com/careers",
        source_type="workday",
        is_enabled=False,
    )
    src = comp.sources[0]
    src.consecutive_failures = 3
    src.last_error = "ReadTimeout: timed out"
    src.last_attempt_at = utcnow() - timedelta(hours=8)
    src.config_json = {"_adaptive_backoff": {"paused_reason": "consecutive_failures>=3"}}
    await db_session.flush()

    reopened = await reprobe_transient_paused_sources(db_session, cooldown_hours=6, limit=5)
    assert reopened == [src.id]
    assert src.is_enabled is True
    assert src.consecutive_failures == 0


@pytest.mark.asyncio
async def test_check_now_respects_dispatch_lock(api_client):
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200
    comp = await api_client.post(
        "/api/v1/companies",
        json={"name": "LockCo", "careers_url": "https://boards.greenhouse.io/lockco"},
    )
    assert comp.status_code == 201
    cid = comp.json()["id"]

    with (
        patch("app.workers.scheduler_tasks.acquire_source_dispatch_lock", side_effect=[True, False]),
        patch("app.workers.monitor_tasks.monitor_company_source.delay") as mock_delay,
    ):
        r1 = await api_client.post(f"/api/v1/companies/{cid}/check-now")
        r2 = await api_client.post(f"/api/v1/companies/{cid}/check-now")
        assert r1.status_code == 200
        assert len(r1.json()["queued_source_ids"]) == 1
        assert r2.status_code == 200
        assert r2.json()["queued_source_ids"] == []
        assert len(r2.json()["skipped_already_queued_ids"]) == 1
        assert mock_delay.call_count == 1

    # Broker offline should not crash check-now with 500
    with (
        patch("app.workers.scheduler_tasks.acquire_source_dispatch_lock", return_value=True),
        patch("app.workers.scheduler_tasks.clear_source_dispatch_lock") as mock_clear,
        patch(
            "app.workers.monitor_tasks.monitor_company_source.delay",
            side_effect=RuntimeError("Broker offline"),
        ),
    ):
        r3 = await api_client.post(f"/api/v1/companies/{cid}/check-now")
        assert r3.status_code == 200
        body3 = r3.json()
        assert body3["queued_source_ids"] == []
        assert body3["broker_unavailable"] is True
        assert len(body3["failed_to_queue_ids"]) == 1
        assert mock_clear.call_count == 1
