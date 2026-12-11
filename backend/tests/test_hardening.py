"""Tests for Phase 1-3 hardening: ATS adapters, Workday detail fetch, AF_initDataCallback,
Telegram secret redaction, stale outbox recovery, material-update alerts, SQL pagination,
and resume version activation.
"""

from datetime import timedelta

import httpx
import pytest
import respx

from app.adapters.ats import (
    AshbyAdapter,
    GreenhouseAdapter,
    LeverAdapter,
    SmartRecruitersAdapter,
)
from app.adapters.base import NormalizedJob
from app.adapters.google import GoogleCareerAdapter
from app.adapters.nvidia import NvidiaCareerAdapter
from app.config import settings
from app.models.base import utcnow
from app.models.job import JobEvent, JobPosting
from app.models.notification import NotificationLog, NotificationOutbox
from app.services.company_service import _infer_source_type, create_company
from app.services.job_ingestion_service import ingest_discovered_jobs
from app.services.matching_service import score_and_persist_job
from app.services.notification_service import (
    deliver_outbox_item,
    enqueue_job_notification_if_eligible,
    find_due_outbox_ids,
)
from app.services.resume_service import get_active_resume


@pytest.mark.asyncio
async def test_nvidia_workday_detail_enrichment():
    adapter = NvidiaCareerAdapter(
        "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
        config={"max_pages": 1, "fetch_details": True},
    )
    list_url = "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs"
    detail_url = (
        "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite"
        "/job/Bengaluru-India/Backend-Engineer_JR999"
    )

    with respx.mock:
        respx.post(list_url).mock(
            return_value=httpx.Response(
                200,
                json={
                    "total": 1,
                    "jobPostings": [
                        {
                            "title": "Backend Software Engineer",
                            "locationsText": "Bengaluru, India",
                            "externalPath": "/job/Bengaluru-India/Backend-Engineer_JR999",
                            "bulletFields": ["JR999"],
                            "postedOn": "Posted Today",
                        }
                    ],
                },
            )
        )
        respx.get(detail_url).mock(
            return_value=httpx.Response(
                200,
                json={
                    "jobPostingInfo": {
                        "jobReqId": "JR999",
                        "title": "Backend Software Engineer",
                        "jobDescription": "<p>Build Python, FastAPI, and Kubernetes microservices. 2+ years experience.</p>",
                        "location": "Bengaluru, India",
                        "additionalLocations": ["Hyderabad, India"],
                        "timeType": "Full time",
                        "remoteType": "Hybrid",
                    }
                },
            )
        )
        jobs, _ = await adapter.run("nvidia")

    assert len(jobs) == 1
    job = jobs[0]
    assert job.source_job_id == "JR999"
    assert "FastAPI" in (job.description or "")
    assert job.work_mode == "hybrid"
    assert job.employment_type == "Full time"
    assert "Bengaluru, India" in job.locations
    assert "Hyderabad, India" in job.locations


def test_google_af_init_data_callback_extraction():
    adapter = GoogleCareerAdapter("https://www.google.com/about/careers/applications/jobs/results/")
    html = """
    <html><body>
    <script>
    AF_initDataCallback({key: 'ds:1', hash: '1', data:[[["987654321","Software Engineer, Cloud","https://www.google.com/about/careers/applications/jobs/results/987654321",[["Bengaluru, India"]],"Build scalable Python and Go microservices on Google Cloud with 3+ years experience."]]], sideChannel: {}});
    </script>
    </body></html>
    """
    raw = adapter.extract_jobs(html)
    assert len(raw) == 1
    norm = adapter.normalize_job(raw[0], "google").finalize("google")
    assert norm.source_job_id == "987654321"
    assert norm.title == "Software Engineer, Cloud"
    assert norm.locations == ["Bengaluru, India"]
    assert "Python and Go" in (norm.description or "")


def test_ats_adapters_and_url_inference():
    assert _infer_source_type("Stripe", "https://boards.greenhouse.io/stripe") == "greenhouse"
    assert _infer_source_type("Netflix", "https://jobs.lever.co/netflix") == "lever"
    assert _infer_source_type("Linear", "https://jobs.ashbyhq.com/linear") == "ashby"
    assert (
        _infer_source_type("Bosch", "https://jobs.smartrecruiters.com/BoschGroup")
        == "smartrecruiters"
    )
    assert (
        _infer_source_type(
            "Adobe", "https://adobe.wd5.myworkdayjobs.com/en-US/external_experienced"
        )
        == "workday"
    )

    gh = GreenhouseAdapter("https://boards.greenhouse.io/acme")
    gh_norm = gh.normalize_job(
        {
            "id": 101,
            "title": "Python Backend Engineer",
            "location": {"name": "Bengaluru, India"},
            "content": "<p>Python, FastAPI, PostgreSQL</p>",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
        },
        "acme",
    ).finalize("acme")
    assert gh_norm.source_job_id == "101"
    assert "FastAPI" in (gh_norm.description or "")

    lv = LeverAdapter("https://jobs.lever.co/acme")
    lv_norm = lv.normalize_job(
        {
            "id": "lev-1",
            "text": "Platform Engineer",
            "categories": {"location": "Remote", "commitment": "Full-time"},
            "workplaceType": "remote",
            "descriptionPlain": "Kubernetes and Go",
            "hostedUrl": "https://jobs.lever.co/acme/lev-1",
        },
        "acme",
    ).finalize("acme")
    assert lv_norm.work_mode == "remote"
    assert lv_norm.source_job_id == "lev-1"

    ash = AshbyAdapter("https://jobs.ashbyhq.com/acme")
    ash_norm = ash.normalize_job(
        {
            "id": "ash-1",
            "title": "AI Software Engineer",
            "location": "Worldwide",
            "isRemote": True,
            "descriptionPlain": "LLM integration with Python",
            "jobUrl": "https://jobs.ashbyhq.com/acme/ash-1",
        },
        "acme",
    ).finalize("acme")
    assert ash_norm.work_mode == "remote"

    sr = SmartRecruitersAdapter("https://jobs.smartrecruiters.com/Acme")
    sr_norm = sr.normalize_job(
        {
            "id": "sr-1",
            "name": "Software Engineer",
            "location": {"city": "Pune", "country": "India", "remote": False},
            "company": {"identifier": "Acme"},
        },
        "acme",
    ).finalize("acme")
    assert sr_norm.locations == ["Pune, India"]


@pytest.mark.asyncio
async def test_telegram_error_redacts_bot_token_and_recovers_stale_processing(
    db_session, monkeypatch
):
    secret_token = "987654321:AABBCCDDEEFFGGHHIIJJKKLLMMNNOOPP"
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", secret_token)
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "111222")

    outbox = NotificationOutbox(
        channel="telegram",
        idempotency_key="test:redact:1",
        payload_json={"company_name": "NVIDIA", "title": "Backend Engineer", "match_score": 82.0},
        status="pending",
        attempt_count=0,
    )
    db_session.add(outbox)
    await db_session.flush()

    tg_url = f"https://api.telegram.org/bot{secret_token}/sendMessage"
    with respx.mock:
        respx.post(tg_url).mock(side_effect=httpx.ConnectError(f"Connection refused for {tg_url}"))
        res = await deliver_outbox_item(db_session, outbox.id)

    assert res["status"] == "failed"
    assert secret_token not in (res["error"] or "")
    refreshed = await db_session.get(NotificationOutbox, outbox.id)
    assert secret_token not in (refreshed.last_error or "")

    # Simulate stale processing row left by crashed worker > 5 min ago
    refreshed.status = "processing"
    refreshed.updated_at = utcnow() - timedelta(minutes=10)
    await db_session.flush()

    due_ids = await find_due_outbox_ids(db_session)
    assert outbox.id in due_ids


@pytest.mark.asyncio
async def test_material_update_transition_enqueues_once(db_session):
    company = await create_company(
        db_session,
        name="NVIDIA",
        careers_url="https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
        source_type="nvidia",
    )
    job_norm = NormalizedJob(
        source_job_id="NV-UPD-1",
        title="Backend Software Engineer",
        description="Python FastAPI Go REST APIs GraphQL PostgreSQL Docker Kubernetes AWS Microservices LLM Integration 2+ years experience",
        locations=["Bengaluru, India"],
        work_mode="onsite",
    ).finalize(company.slug)
    summary = await ingest_discovered_jobs(db_session, source=company.sources[0], jobs=[job_norm])
    ev_new = await db_session.get(JobEvent, summary.created_event_ids[0])
    job = await db_session.get(JobPosting, ev_new.job_posting_id)
    job.company = company
    job.location_eligibility = "eligible"

    resume = await get_active_resume(db_session)
    match = await score_and_persist_job(db_session, job=job, resume=resume, threshold=65.0)

    # Simulate an 'update' event on a job that has NEVER been notified before (notify_on_update=False)
    ev_upd1 = JobEvent(job_posting_id=job.id, event_type="update", details_json={})
    db_session.add(ev_upd1)
    await db_session.flush()

    outbox1 = await enqueue_job_notification_if_eligible(
        db_session, job=job, event=ev_upd1, match=match, threshold=65.0, notify_on_update=False
    )
    assert outbox1 is not None

    # A second 'update' event on the same already-notified posting should NOT enqueue a duplicate
    ev_upd2 = JobEvent(job_posting_id=job.id, event_type="update", details_json={})
    db_session.add(ev_upd2)
    await db_session.flush()

    outbox2 = await enqueue_job_notification_if_eligible(
        db_session, job=job, event=ev_upd2, match=match, threshold=65.0, notify_on_update=False
    )
    assert outbox2 is None


@pytest.mark.asyncio
async def test_sql_jobs_pagination_and_resume_version_activation(api_client):
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200

    # Create a second resume version, then re-activate version 1
    v_list_before = (await api_client.get("/api/v1/resume/versions")).json()
    v1_id = v_list_before[0]["id"]

    v2 = (
        await api_client.post(
            "/api/v1/resume",
            json={
                "raw_text": "Updated resume text",
                "skills": ["Python", "Go"],
                "responsibilities": ["Built APIs"],
                "target_titles": ["Backend Engineer"],
                "years_of_experience": 3.0,
                "education": ["B.Tech CS"],
            },
        )
    ).json()
    assert v2["is_active"] is True
    assert v2["education_json"] == ["B.Tech CS"]

    act = await api_client.post(f"/api/v1/resume/{v1_id}/activate")
    assert act.status_code == 200
    assert act.json()["id"] == v1_id
    assert act.json()["is_active"] is True

    # Verify /api/v1/jobs SQL endpoint works cleanly with filters & pagination
    jobs_resp = await api_client.get("/api/v1/jobs?limit=10&offset=0&sort_by=score")
    assert jobs_resp.status_code == 200
    assert "total" in jobs_resp.json()
    assert "items" in jobs_resp.json()


@pytest.mark.asyncio
async def test_ensure_admin_user_reset_password(db_session):
    from app.services.auth_service import authenticate_admin, ensure_admin_user

    user, created = await ensure_admin_user(db_session, "admin_reset_test", "OldPassword123!")
    assert created is True
    assert await authenticate_admin(db_session, "admin_reset_test", "OldPassword123!") is not None

    # Without reset_password=True, existing password hash is preserved
    _, created2 = await ensure_admin_user(db_session, "admin_reset_test", "NewPassword456!")
    assert created2 is False
    assert await authenticate_admin(db_session, "admin_reset_test", "OldPassword123!") is not None
    assert await authenticate_admin(db_session, "admin_reset_test", "NewPassword456!") is None

    # With reset_password=True, password hash is updated
    _, created3 = await ensure_admin_user(
        db_session, "admin_reset_test", "NewPassword456!", reset_password=True
    )
    assert created3 is False
    assert await authenticate_admin(db_session, "admin_reset_test", "OldPassword123!") is None
    assert await authenticate_admin(db_session, "admin_reset_test", "NewPassword456!") is not None


@pytest.mark.asyncio
async def test_import_from_job_scraper_sqlite(db_session, tmp_path):
    import sqlite3

    from app.services.company_catalog import VERIFIED_ATS_CATALOG, import_from_job_scraper_sqlite

    sqlite_file = tmp_path / "jobs_history.db"
    conn = sqlite3.connect(str(sqlite_file))
    conn.execute(
        "CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT, domain TEXT, rank INTEGER, is_priority INTEGER)"
    )
    conn.executemany(
        "INSERT INTO companies (name, domain, rank, is_priority) VALUES (?, ?, ?, ?)",
        [
            ("Nvidia", "nvidia.com", 553, 1),  # duplicates verified NVIDIA
            ("Acme Corp", "acme.example.com", 999, 0),
            ("Beta Industries", "beta.example.com", 1000, 0),
        ],
    )
    conn.commit()
    conn.close()

    report1 = await import_from_job_scraper_sqlite(db_session, sqlite_path=sqlite_file)
    assert report1["verified_active_created"] == len(VERIFIED_ATS_CATALOG)
    assert report1["catalog_paused_created"] == 2
    assert report1["skipped_duplicates"] == 1

    # Re-running is idempotent: no duplicate rows created
    report2 = await import_from_job_scraper_sqlite(db_session, sqlite_path=sqlite_file)
    assert report2["verified_active_created"] == 0
    assert report2["catalog_paused_created"] == 0


@pytest.mark.asyncio
async def test_auto_pause_hard_and_transient_errors(db_session):
    from app.services.maintenance_service import (
        auto_pause_failing_companies,
        is_hard_source_error,
    )

    assert is_hard_source_error("HTTPStatusError: Client error '403 Forbidden'") is True
    assert is_hard_source_error("HTTPStatusError: Client error '404 Not Found'") is True
    assert is_hard_source_error("ConnectError: [Errno -2] Name or service not known") is True
    assert is_hard_source_error("ConnectError: [SSL: CERTIFICATE_VERIFY_FAILED]") is True
    assert is_hard_source_error("ReadTimeout: timed out") is False
    assert is_hard_source_error("HTTPStatusError: Server error '503 Service Unavailable'") is False

    c_hard = await create_company(
        db_session,
        name="HardErrCo",
        careers_url="https://harderr.example.com/careers",
        source_type="generic_html",
    )
    c_hard.sources[0].consecutive_failures = 1
    c_hard.sources[0].last_error = "HTTPStatusError: Client error '403 Forbidden'"

    c_trans1 = await create_company(
        db_session,
        name="Trans1Co",
        careers_url="https://trans1.example.com/careers",
        source_type="generic_html",
    )
    c_trans1.sources[0].last_success_at = utcnow()
    c_trans1.sources[0].consecutive_failures = 1
    c_trans1.sources[0].last_error = "ReadTimeout: timed out"

    c_trans3 = await create_company(
        db_session,
        name="Trans3Co",
        careers_url="https://trans3.example.com/careers",
        source_type="generic_html",
    )
    c_trans3.sources[0].consecutive_failures = 3
    c_trans3.sources[0].last_error = "ConnectTimeout: timed out"
    await db_session.flush()

    report = await auto_pause_failing_companies(
        db_session, auto_pause_on_hard_error=True, transient_failure_threshold=3
    )
    assert report["paused_companies"] == 2
    assert report["hard_error_paused"] == 1
    assert report["transient_paused"] == 1
    assert c_hard.is_enabled is False
    assert c_hard.sources[0].is_enabled is False
    assert c_trans1.is_enabled is True
    assert c_trans3.is_enabled is False


@pytest.mark.asyncio
async def test_purge_expired_jobs_and_ingestion_retention_guard(db_session):
    from datetime import timedelta

    from sqlalchemy import select

    from app.models.base import utcnow
    from app.models.job import JobPosting
    from app.services.maintenance_service import purge_expired_jobs

    company = await create_company(
        db_session,
        name="RetentionCo",
        careers_url="https://boards.greenhouse.io/retentionco",
        source_type="greenhouse",
    )
    src = company.sources[0]
    now = utcnow()

    old_job = NormalizedJob(
        source_job_id="OLD-1",
        title="Legacy Engineer",
        description="Old role",
        locations=["Bengaluru, India"],
        source_published_at=now - timedelta(days=45),
    ).finalize(company.slug)
    fresh_job = NormalizedJob(
        source_job_id="FRESH-1",
        title="Current Engineer",
        description="Fresh role",
        locations=["Bengaluru, India"],
        source_published_at=now - timedelta(days=5),
    ).finalize(company.slug)

    # 1. Ingestion guard skips >30-day-old postings on insert
    summary = await ingest_discovered_jobs(
        db_session, source=src, jobs=[old_job, fresh_job], retention_days=30
    )
    assert summary.jobs_inserted == 1

    # 2. Seed an already-stored >30-day-old open job (must be kept) and closed job (must be purged) + audit log
    aged_open = JobPosting(
        company_id=company.id,
        company_source_id=src.id,
        source_job_id="AGED-OPEN-1",
        fingerprint="aged-fp-open-1",
        content_hash="aged-ch-open-1",
        title="Aged Open Role",
        status="open",
        first_seen_at=now - timedelta(days=40),
        last_seen_at=now - timedelta(days=1),
        source_published_at=now - timedelta(days=40),
    )
    aged = JobPosting(
        company_id=company.id,
        company_source_id=src.id,
        source_job_id="AGED-DB-1",
        fingerprint="aged-fp-1",
        content_hash="aged-ch-1",
        title="Aged Role",
        status="closed",
        first_seen_at=now - timedelta(days=40),
        last_seen_at=now - timedelta(days=1),
        source_published_at=now - timedelta(days=40),
    )
    db_session.add_all([aged_open, aged])
    await db_session.flush()
    log = NotificationLog(job_posting_id=aged.id, status="sent", channel="telegram")
    db_session.add(log)
    await db_session.flush()

    deleted = await purge_expired_jobs(db_session, retention_days=30, batch_size=10)
    assert deleted == 1

    remaining_ids = [
        r.source_job_id for r in (await db_session.execute(select(JobPosting))).scalars().all()
    ]
    assert "FRESH-1" in remaining_ids
    assert "AGED-OPEN-1" in remaining_ids
    assert "AGED-DB-1" not in remaining_ids
    # Audit log row is preserved
    refreshed_log = await db_session.get(NotificationLog, log.id)
    assert refreshed_log is not None


def test_hard_source_error_covers_406_redirects_and_cloudflare_52x():
    from app.services.maintenance_service import is_hard_source_error

    assert is_hard_source_error("HTTPStatusError: Client error '406 Not Acceptable'") is True
    assert is_hard_source_error("TooManyRedirects: Exceeded maximum redirects") is True
    assert (
        is_hard_source_error("TransientHTTPError: HTTP 522 from https://baxter.com/careers") is True
    )
    assert (
        is_hard_source_error(
            "TransientHTTPError: HTTP 526 from https://maximintegrated.com/careers"
        )
        is True
    )
    assert is_hard_source_error("HTTP 429 Too Many Requests") is False


@pytest.mark.asyncio
async def test_remediate_failing_sources_dry_run_and_apply(db_session):
    from app.models.company import Company, CompanySource
    from app.services.company_catalog import remediate_failing_sources

    intel = Company(
        name="Intel", slug="intel", careers_url="https://intel.com/careers", is_enabled=False
    )
    fox = Company(name="21CF", slug="21cf", careers_url="https://21cf.com/careers", is_enabled=True)
    db_session.add_all([intel, fox])
    await db_session.flush()

    intel_src = CompanySource(
        company_id=intel.id,
        source_type="generic_html",
        source_url="https://intel.com/careers",
        is_enabled=False,
        last_error="ConnectTimeout",
        consecutive_failures=3,
    )
    fox_src = CompanySource(
        company_id=fox.id,
        source_type="generic_html",
        source_url="https://21cf.com/careers",
        is_enabled=True,
        last_error="Errno -2 Name or service not known",
        consecutive_failures=2,
    )
    db_session.add_all([intel_src, fox_src])
    await db_session.flush()

    dry = await remediate_failing_sources(db_session, dry_run=True)
    assert dry["migrated_curated"] == 1
    assert dry["defunct_handled"] == 1
    assert intel_src.source_type == "generic_html"
    assert fox.is_enabled is True

    applied = await remediate_failing_sources(db_session, dry_run=False)
    assert applied["migrated_curated"] == 1
    assert applied["defunct_handled"] == 1
    assert intel_src.source_type == "workday"
    assert intel_src.last_error is None
    assert intel.is_enabled is True
    assert fox.is_enabled is False
    assert fox_src.is_enabled is False

    # Idempotent: already-migrated Intel should not re-count as a curated migration
    # once source_url/type match curated and last_error is cleared.
    second = await remediate_failing_sources(db_session, dry_run=False)
    assert second["migrated_curated"] == 0
    assert second["defunct_handled"] == 0


@pytest.mark.asyncio
async def test_auto_pause_unverified_generic_html_waf_429_like_ametek(db_session):
    """Never-succeeded generic_html stuck on HTTP 429 pauses after threshold (Ametek-shaped)."""
    from app.services.maintenance_service import (
        auto_pause_failing_companies,
        should_auto_pause_source,
    )

    pause, reason = should_auto_pause_source(
        "TransientHTTPError: HTTP 429 from https://ametek.com/careers",
        3,
        source_type="generic_html",
        never_succeeded=True,
    )
    assert pause is True
    assert reason == "unverified_generic_html_waf_429"

    co = await create_company(
        db_session,
        name="AmetekLike",
        careers_url="https://ametek-like.example.com/careers",
        source_type="generic_html",
    )
    co.sources[0].consecutive_failures = 3
    co.sources[0].last_success_at = None
    co.sources[
        0
    ].last_error = "TransientHTTPError: HTTP 429 from https://ametek-like.example.com/careers"
    await db_session.flush()

    report = await auto_pause_failing_companies(
        db_session, auto_pause_on_hard_error=True, transient_failure_threshold=3
    )
    assert report["paused_companies"] >= 1
    assert co.is_enabled is False
    assert co.sources[0].is_enabled is False


@pytest.mark.asyncio
async def test_check_now_enqueues_source_ids(api_client, db_session, monkeypatch):
    from app.services.company_service import create_company

    company = await create_company(
        db_session,
        name="CheckNowCo",
        careers_url="https://checknow.example.com/careers",
        source_type="generic_html",
    )
    await db_session.commit()

    queued: list[int] = []

    class _FakeDelay:
        @staticmethod
        def delay(source_id: int) -> None:
            queued.append(source_id)

    monkeypatch.setattr("app.workers.monitor_tasks.monitor_company_source", _FakeDelay)

    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200

    resp = await api_client.post(f"/api/v1/companies/{company.id}/check-now")
    assert resp.status_code == 200
    body = resp.json()
    assert body["queued_source_ids"] == [company.sources[0].id]
    assert queued == [company.sources[0].id]


@pytest.mark.asyncio
async def test_http_response_cache_hit_and_mutation_invalidation(api_client):
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200

    first = await api_client.get("/api/v1/companies")
    assert first.status_code == 200
    assert first.headers.get("X-Cache") == "MISS"

    second = await api_client.get("/api/v1/companies")
    assert second.status_code == 200
    assert second.headers.get("X-Cache") == "HIT"

    # Browser fetch cache:"no-store" sends Cache-Control: no-cache; that must NOT bypass.
    cc_probe = await api_client.get(
        "/api/v1/companies",
        headers={"Cache-Control": "no-cache"},
    )
    assert cc_probe.status_code == 200
    assert cc_probe.headers.get("X-Cache") == "HIT"

    # Intentional refresh uses X-AutoJobs-Refresh (or ?refresh=1).
    refreshed = await api_client.get(
        "/api/v1/companies",
        headers={"X-AutoJobs-Refresh": "1"},
    )
    assert refreshed.status_code == 200
    assert refreshed.headers.get("X-Cache") == "BYPASS"

    created = await api_client.post(
        "/api/v1/companies",
        json={
            "name": "CacheInvalidationCo",
            "careers_url": "https://boards.greenhouse.io/cacheco",
            "source_type": "greenhouse",
        },
    )
    assert created.status_code == 201

    after_mutation = await api_client.get("/api/v1/companies")
    assert after_mutation.status_code == 200
    assert after_mutation.headers.get("X-Cache") == "MISS"
    assert any(c["name"] == "CacheInvalidationCo" for c in after_mutation.json())
