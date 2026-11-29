"""Comprehensive tests for multi-user registration, RBAC, per-user isolation, and worker fan-out."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models.auth import User
from app.models.company import Company, CompanySource
from app.models.job import JobEvent, JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.models.notification import NotificationLog, NotificationOutbox
from app.services.auth_service import reset_memory_rate_limiter
from app.services.matching_service import score_and_persist_job
from app.services.notification_service import enqueue_job_notification_if_eligible


async def _new_client() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://testserver")


@pytest.mark.asyncio
async def test_registration_login_by_email_and_profile_update(api_client: AsyncClient):
    reset_memory_rate_limiter()

    # 1. Weak password rejected
    weak = await api_client.post(
        "/api/v1/auth/register",
        json={
            "username": "alice",
            "email": "alice@example.com",
            "password": "short",
            "full_name": "Alice Dev",
        },
    )
    assert weak.status_code == 422

    # 2. Valid registration creates role='user' and sets session cookie
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={
            "username": "alice",
            "email": "Alice@Example.com",
            "password": "Password123!",
            "full_name": "Alice Dev",
            "role": "admin",  # must be ignored
        },
    )
    assert reg.status_code == 201, reg.text
    body = reg.json()
    assert body["username"] == "alice"
    assert body["email"] == "alice@example.com"
    assert body["full_name"] == "Alice Dev"
    assert body["role"] == "user"
    assert "autojobs_session" in reg.cookies

    # 3. Duplicate username or email rejected
    dup_user = await api_client.post(
        "/api/v1/auth/register",
        json={"username": "ALICE", "email": "other@example.com", "password": "Password123!"},
    )
    assert dup_user.status_code == 400

    dup_email = await api_client.post(
        "/api/v1/auth/register",
        json={"username": "alice2", "email": "alice@example.com", "password": "Password123!"},
    )
    assert dup_email.status_code == 400

    # 4. Logout then login by email (case-insensitive)
    await api_client.post("/api/v1/auth/logout")
    me_unauth = await api_client.get("/api/v1/auth/me")
    assert me_unauth.status_code == 401

    login_email = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "ALICE@example.com", "password": "Password123!"},
    )
    assert login_email.status_code == 200
    assert login_email.json()["username"] == "alice"
    assert login_email.json()["role"] == "user"

    # 5. Self profile update
    upd = await api_client.patch(
        "/api/v1/auth/me",
        json={"full_name": "Alice Updated"},
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Alice Updated"


@pytest.mark.asyncio
async def test_rbac_admin_vs_standard_user_and_user_management(api_client: AsyncClient):
    reset_memory_rate_limiter()

    # Register a standard user on a separate client
    async with await _new_client() as user_client:
        reg = await user_client.post(
            "/api/v1/auth/register",
            json={"username": "bob", "email": "bob@example.com", "password": "Password123!"},
        )
        assert reg.status_code == 201
        bob_id = reg.json()["id"]

        # Standard user can read companies & jobs
        assert (await user_client.get("/api/v1/companies")).status_code == 200
        assert (await user_client.get("/api/v1/jobs")).status_code == 200
        assert (await user_client.get("/api/v1/monitoring/overview")).status_code == 200

        # Standard user is blocked (403) from admin-only routes
        assert (
            await user_client.post(
                "/api/v1/companies",
                json={"name": "Acme", "careers_url": "https://boards.greenhouse.io/acme"},
            )
        ).status_code == 403
        assert (await user_client.get("/api/v1/monitoring/runs")).status_code == 403
        assert (await user_client.get("/api/v1/users")).status_code == 403
        assert (
            await user_client.patch(
                "/api/v1/settings",
                json={"monitoring_interval_seconds": 600},
            )
        ).status_code == 403

        # Standard user CAN update personal settings
        ok_settings = await user_client.patch(
            "/api/v1/settings",
            json={"match_threshold": 77.5, "display_timezone": "UTC"},
        )
        assert ok_settings.status_code == 200
        assert ok_settings.json()["match_threshold"] == 77.5
        assert ok_settings.json()["display_timezone"] == "UTC"

    # Admin logs in on api_client and manages users
    admin_login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert admin_login.status_code == 200
    assert admin_login.json()["role"] == "admin"
    admin_id = admin_login.json()["id"]

    # Admin cannot demote/deactivate the last active admin
    cant_demote = await api_client.patch(f"/api/v1/users/{admin_id}", json={"role": "user"})
    assert cant_demote.status_code == 400

    # Admin can list users and promote/disable bob
    users_resp = await api_client.get("/api/v1/users")
    assert users_resp.status_code == 200
    assert len(users_resp.json()) >= 2

    promoted = await api_client.patch(f"/api/v1/users/{bob_id}", json={"role": "admin"})
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "admin"

    disabled = await api_client.patch(
        f"/api/v1/users/{bob_id}", json={"role": "user", "is_active": False}
    )
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False

    # Disabled user cannot log in
    async with await _new_client() as disabled_client:
        login_fail = await disabled_client.post(
            "/api/v1/auth/login",
            json={"username": "bob", "password": "Password123!"},
        )
        assert login_fail.status_code == 401


@pytest.mark.asyncio
async def test_shared_companies_jobs_and_strict_per_user_isolation(
    api_client: AsyncClient,
    db_session: AsyncSession,
):
    reset_memory_rate_limiter()

    # Seed one shared company & one shared job posting
    comp = Company(
        name="SharedCorp",
        slug="sharedcorp",
        careers_url="https://boards.greenhouse.io/sharedcorp",
        is_enabled=True,
    )
    db_session.add(comp)
    await db_session.flush()
    src = CompanySource(
        company_id=comp.id,
        source_type="greenhouse",
        source_url="https://boards.greenhouse.io/sharedcorp",
        config_json={},
        is_enabled=True,
    )
    db_session.add(src)
    await db_session.flush()
    job = JobPosting(
        company_id=comp.id,
        company_source_id=src.id,
        source_job_id="shared-py-1",
        title="Backend Python Engineer",
        description="Build Python FastAPI PostgreSQL Docker Kubernetes microservices in Bengaluru, India.",
        locations_json=["Bengaluru, India"],
        work_mode="hybrid",
        required_skills_json=["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes"],
        preferred_skills_json=[],
        job_url="https://boards.greenhouse.io/sharedcorp/jobs/1",
        status="open",
        location_eligibility="eligible",
        fingerprint="fp-shared-1",
        content_hash="hash-shared-1",
        first_seen_at=datetime.now(timezone.utc),
        last_seen_at=datetime.now(timezone.utc),
    )
    db_session.add(job)
    await db_session.flush()
    job_id = job.id
    ev = JobEvent(
        job_posting_id=job_id,
        event_type="new",
        details_json={},
    )
    db_session.add(ev)
    await db_session.flush()
    ev_id = ev.id
    await db_session.commit()

    # Create User A (Python engineer) and User B (Frontend designer)
    async with await _new_client() as client_a, await _new_client() as client_b:
        reg_a = await client_a.post(
            "/api/v1/auth/register",
            json={"username": "user_a", "email": "a@example.com", "password": "Password123!"},
        )
        reg_b = await client_b.post(
            "/api/v1/auth/register",
            json={"username": "user_b", "email": "b@example.com", "password": "Password123!"},
        )
        assert reg_a.status_code == 201 and reg_b.status_code == 201
        user_a_id = reg_a.json()["id"]
        user_b_id = reg_b.json()["id"]

        # Both see the exact same shared company & job
        comps_a = (await client_a.get("/api/v1/companies")).json()
        comps_b = (await client_b.get("/api/v1/companies")).json()
        assert [c["id"] for c in comps_a] == [c["id"] for c in comps_b]

        jobs_a_before = (await client_a.get("/api/v1/jobs")).json()
        jobs_b_before = (await client_b.get("/api/v1/jobs")).json()
        assert jobs_a_before["total"] == 1
        assert jobs_b_before["total"] == 1
        assert jobs_a_before["items"][0]["latest_score"] is None
        assert jobs_b_before["items"][0]["latest_score"] is None

        # User A creates Python resume; User B creates Figma/Design resume
        res_a = await client_a.post(
            "/api/v1/resume",
            json={
                "raw_text": "Python FastAPI PostgreSQL Docker Kubernetes backend engineer",
                "skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes"],
                "responsibilities": ["Build Python FastAPI microservices"],
                "target_titles": ["Backend Python Engineer"],
                "years_of_experience": 4.0,
                "education": ["B.Tech CS"],
            },
        )
        res_b = await client_b.post(
            "/api/v1/resume",
            json={
                "raw_text": "Graphic designer using Photoshop and Illustrator",
                "skills": ["Photoshop", "Illustrator", "Figma"],
                "responsibilities": ["Design marketing posters"],
                "target_titles": ["Graphic Designer"],
                "years_of_experience": 1.0,
                "education": ["BA Design"],
            },
        )
        assert res_a.status_code == 201 and res_b.status_code == 201
        res_a_id = res_a.json()["id"]
        res_b_id = res_b.json()["id"]

        # Resumes are strictly isolated
        assert len((await client_a.get("/api/v1/resume/versions")).json()) == 1
        assert (await client_a.get("/api/v1/resume")).json()["id"] == res_a_id
        assert (await client_b.get("/api/v1/resume")).json()["id"] == res_b_id
        # Cross-user resume activation returns 404
        assert (await client_a.post(f"/api/v1/resume/{res_b_id}/activate")).status_code == 404

        # Bulk-rescore for each user independently
        assert (
            await client_a.post("/api/v1/jobs/bulk-rescore", json={"job_ids": [job_id]})
        ).status_code == 200
        assert (
            await client_b.post("/api/v1/jobs/bulk-rescore", json={"job_ids": [job_id]})
        ).status_code == 200

        # Same job, DIFFERENT per-user match scores!
        detail_a = (await client_a.get(f"/api/v1/jobs/{job_id}")).json()
        detail_b = (await client_b.get(f"/api/v1/jobs/{job_id}")).json()
        assert detail_a["latest_score"] is not None
        assert detail_b["latest_score"] is not None
        assert detail_a["latest_score"] > detail_b["latest_score"]

        # Personal settings are isolated
        await client_a.patch("/api/v1/settings", json={"match_threshold": 82.0})
        await client_b.patch("/api/v1/settings", json={"match_threshold": 55.0})
        assert (await client_a.get("/api/v1/settings")).json()["match_threshold"] == 82.0
        assert (await client_b.get("/api/v1/settings")).json()["match_threshold"] == 55.0

        # Forge profiles are isolated
        fp_a = await client_a.post(
            "/api/v1/forge/profiles/import",
            json={
                "candidate_name": "User A",
                "raw_content": "User A\nPython Engineer\nSkills: Python, FastAPI",
                "auto_verify": True,
                "analyze_with_llm": False,
            },
        )
        assert fp_a.status_code == 200
        fp_a_id = fp_a.json()["id"]
        assert len((await client_a.get("/api/v1/forge/profiles")).json()["profiles"]) == 1
        assert len((await client_b.get("/api/v1/forge/profiles")).json()["profiles"]) == 0
        assert (await client_b.get(f"/api/v1/forge/profiles/{fp_a_id}")).status_code == 404
        assert (await client_b.delete(f"/api/v1/forge/profiles/{fp_a_id}")).status_code == 404

        # Notifications outbox & logs are isolated per user (and idempotency keys are per-user)
        from sqlalchemy.orm import selectinload

        job_fresh = (
            await db_session.execute(
                select(JobPosting)
                .options(selectinload(JobPosting.company))
                .where(JobPosting.id == job_id)
            )
        ).scalar_one()
        ev_fresh = await db_session.get(JobEvent, ev_id)
        prof_a = await db_session.get(ResumeProfile, res_a_id)
        prof_b = await db_session.get(ResumeProfile, res_b_id)
        assert prof_a is not None and prof_b is not None and ev_fresh is not None
        m_a = await score_and_persist_job(db_session, job=job_fresh, resume=prof_a, threshold=10.0)
        m_b = await score_and_persist_job(db_session, job=job_fresh, resume=prof_b, threshold=10.0)
        ob_a = await enqueue_job_notification_if_eligible(
            db_session, job=job_fresh, event=ev_fresh, match=m_a, owner_id=user_a_id, threshold=10.0
        )
        ob_b = await enqueue_job_notification_if_eligible(
            db_session, job=job_fresh, event=ev_fresh, match=m_b, owner_id=user_b_id, threshold=10.0
        )
        assert ob_a is not None and ob_b is not None
        assert ob_a.id != ob_b.id
        db_session.add(
            NotificationLog(
                owner_id=user_a_id,
                outbox_id=ob_a.id,
                job_posting_id=job_id,
                channel="telegram",
                status="sent",
            )
        )
        await db_session.commit()

        outbox_a = (await client_a.get("/api/v1/notifications/outbox")).json()
        outbox_b = (await client_b.get("/api/v1/notifications/outbox")).json()
        assert [o["id"] for o in outbox_a] == [ob_a.id]
        assert [o["id"] for o in outbox_b] == [ob_b.id]
        # User B cannot retry User A's outbox item
        assert (await client_b.post(f"/api/v1/notifications/outbox/{ob_a.id}/retry")).status_code == 404

        logs_a = (await client_a.get("/api/v1/notifications/logs")).json()
        logs_b = (await client_b.get("/api/v1/notifications/logs")).json()
        assert len(logs_a) == 1
        assert len(logs_b) == 0
