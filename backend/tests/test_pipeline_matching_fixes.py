"""Targeted regression tests for Job Discovery & Job-to-Resume Matching pipeline fixes."""

from __future__ import annotations

import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:0/0")
os.environ.setdefault("APP_ENV", "test")

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.auth import User
from app.models.base import Base
from app.models.company import Company, CompanySource
from app.models.job import JobEvent, JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.models.monitoring import MonitoringRun
from app.services.matching_service import score_and_persist_job
from app.workers import monitor_tasks, process_tasks, scheduler_tasks


async def _make_sqlite_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, factory


def test_monitor_soft_time_limit_in_phase3_increments_failures_once():
    """SoftTimeLimitExceeded inside _monitor_source_async must only increment consecutive_failures once."""

    async def _setup():
        engine, factory = await _make_sqlite_session_factory()
        async with factory() as db:
            comp = Company(name="Acme", slug="acme", careers_url="https://acme.test")
            db.add(comp)
            await db.flush()
            src = CompanySource(
                company_id=comp.id,
                source_type="greenhouse",
                source_url="https://boards.greenhouse.io/acme",
                consecutive_failures=0,
            )
            db.add(src)
            await db.commit()
            return engine, factory, src.id

    async def _verify(engine, factory, src_id):
        try:
            async with factory() as db:
                src = await db.get(CompanySource, src_id)
                assert src is not None
                assert src.consecutive_failures == 1
                assert src.last_error == "SoftTimeLimitExceeded"

                runs = list(
                    (
                        await db.execute(
                            select(MonitoringRun).where(
                                MonitoringRun.company_source_id == src_id
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(runs) == 1
                assert runs[0].status == "failed"
                assert runs[0].error_message == "SoftTimeLimitExceeded"
                assert runs[0].finished_at is not None
        finally:
            await engine.dispose()

    engine, factory, src_id = asyncio.run(_setup())
    fake_adapter = MagicMock()
    fake_adapter.run = AsyncMock(return_value=([], "hash123"))

    call_count = 0

    def _session_factory_with_phase3_timeout():
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise SoftTimeLimitExceeded()
        return factory()

    with (
        patch.object(monitor_tasks, "AsyncSessionLocal", _session_factory_with_phase3_timeout),
        patch.object(monitor_tasks, "get_adapter", return_value=fake_adapter),
        patch.object(scheduler_tasks, "clear_source_dispatch_lock") as mock_clear_lock,
    ):
        res = monitor_tasks.monitor_company_source(src_id)

    assert res == {"status": "failed", "error": "SoftTimeLimitExceeded"}
    mock_clear_lock.assert_called_with(src_id)
    asyncio.run(_verify(engine, factory, src_id))


def test_score_and_persist_job_upserts_without_duplicates():
    """Re-scoring the same (job, resume) updates the existing JobMatch row and collapses legacy duplicates."""

    async def _run():
        engine, factory = await _make_sqlite_session_factory()
        try:
            async with factory() as db:
                comp = Company(name="Acme", slug="acme", careers_url="https://acme.test")
                db.add(comp)
                await db.flush()
                src = CompanySource(
                    company_id=comp.id,
                    source_type="greenhouse",
                    source_url="https://boards.greenhouse.io/acme",
                )
                db.add(src)
                await db.flush()

                job = JobPosting(
                    company_id=comp.id,
                    company_source_id=src.id,
                    title="Backend Software Engineer",
                    description="Looking for Python and FastAPI experience.",
                    apply_url="https://acme.test/jobs/1",
                    source_job_id="job-1",
                    fingerprint="fp-1",
                    content_hash="ch-1",
                    location_eligibility="eligible",
                    required_skills_json=["Python", "FastAPI"],
                    preferred_skills_json=[],
                    status="open",
                )
                db.add(job)
                resume = ResumeProfile(
                    version=1,
                    is_active=True,
                    raw_text="Python developer",
                    skills_json=["Python"],
                    responsibilities_json=["Built REST APIs in Python"],
                    target_titles_json=["Backend Software Engineer"],
                    years_of_experience=3.0,
                )
                db.add(resume)
                await db.flush()

                first_match = await score_and_persist_job(
                    db, job=job, resume=resume, threshold=65.0
                )
                await db.commit()
                first_id = first_match.id
                first_score = first_match.total_score

                # Re-score with updated resume skills/version -> must update same row
                resume.version = 2
                resume.skills_json = ["Python", "FastAPI"]
                second_match = await score_and_persist_job(
                    db, job=job, resume=resume, threshold=65.0
                )
                await db.commit()

                rows = list(
                    (
                        await db.execute(
                            select(JobMatch).where(
                                JobMatch.job_posting_id == job.id,
                                JobMatch.resume_profile_id == resume.id,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(rows) == 1
                assert rows[0].id == first_id
                assert rows[0].profile_version == 2
                assert rows[0].total_score > first_score
                assert second_match.id == first_id

                # Simulate pre-existing duplicate row and verify re-score collapses it
                db.add(
                    JobMatch(
                        job_posting_id=job.id,
                        resume_profile_id=resume.id,
                        profile_version=1,
                        total_score=10.0,
                        skills_score=10.0,
                        responsibilities_score=10.0,
                        experience_score=10.0,
                        title_score=10.0,
                    )
                )
                await db.commit()

                await score_and_persist_job(db, job=job, resume=resume, threshold=65.0)
                await db.commit()

                rows_after = list(
                    (
                        await db.execute(
                            select(JobMatch).where(
                                JobMatch.job_posting_id == job.id,
                                JobMatch.resume_profile_id == resume.id,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                assert len(rows_after) == 1
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_process_unscored_jobs_batch_multi_user_and_skips_ineligible():
    """Batch scoring must include jobs missing a match for User B and skip ineligible/needs_review jobs."""

    async def _run():
        engine, factory = await _make_sqlite_session_factory()
        try:
            async with factory() as db:
                user_a = User(
                    username="user_a",
                    email="a@example.com",
                    password_hash="x",
                    role="user",
                    is_active=True,
                )
                user_b = User(
                    username="user_b",
                    email="b@example.com",
                    password_hash="x",
                    role="user",
                    is_active=True,
                )
                db.add_all([user_a, user_b])
                await db.flush()

                prof_a = ResumeProfile(owner_id=user_a.id, version=1, is_active=True)
                prof_b = ResumeProfile(owner_id=user_b.id, version=1, is_active=True)
                db.add_all([prof_a, prof_b])

                comp = Company(name="Acme", slug="acme", careers_url="https://acme.test")
                db.add(comp)
                await db.flush()
                src = CompanySource(
                    company_id=comp.id,
                    source_type="greenhouse",
                    source_url="https://boards.greenhouse.io/acme",
                )
                db.add(src)
                await db.flush()

                def _make_job(ext_id: str, eligibility: str) -> JobPosting:
                    return JobPosting(
                        company_id=comp.id,
                        company_source_id=src.id,
                        title=f"Engineer {ext_id}",
                        description="Python role",
                        apply_url=f"https://acme.test/jobs/{ext_id}",
                        source_job_id=ext_id,
                        fingerprint=f"fp-{ext_id}",
                        content_hash=f"ch-{ext_id}",
                        location_eligibility=eligibility,
                        status="open",
                    )

                job_a_only = _make_job("a-only", "eligible")
                job_both = _make_job("both", "eligible")
                job_ineligible = _make_job("ineligible", "ineligible")
                job_needs_review = _make_job("needs-review", "needs_review")
                job_pending = _make_job("pending", "pending")
                db.add_all(
                    [job_a_only, job_both, job_ineligible, job_needs_review, job_pending]
                )
                await db.flush()

                events = {}
                for key, job in [
                    ("a_only", job_a_only),
                    ("both", job_both),
                    ("ineligible", job_ineligible),
                    ("needs_review", job_needs_review),
                    ("pending", job_pending),
                ]:
                    ev = JobEvent(job_posting_id=job.id, event_type="new")
                    db.add(ev)
                    await db.flush()
                    events[key] = ev.id

                # job_a_only scored for prof_a only; job_both scored for both prof_a and prof_b
                for job_id, prof_id in [
                    (job_a_only.id, prof_a.id),
                    (job_both.id, prof_a.id),
                    (job_both.id, prof_b.id),
                ]:
                    db.add(
                        JobMatch(
                            job_posting_id=job_id,
                            resume_profile_id=prof_id,
                            profile_version=1,
                            total_score=80.0,
                            skills_score=80.0,
                            responsibilities_score=80.0,
                            experience_score=80.0,
                            title_score=80.0,
                        )
                    )
                await db.commit()

                prof_a_id = prof_a.id

            dispatched_all: list[int] = []

            async def _fake_process(ev_id: int):
                dispatched_all.append(ev_id)
                return {"status": "ok"}

            with (
                patch.object(process_tasks, "AsyncSessionLocal", factory),
                patch.object(
                    process_tasks, "_process_job_event_async", side_effect=_fake_process
                ),
            ):
                res_all = await process_tasks._process_unscored_jobs_batch_async(
                    limit=50, concurrency=2
                )

            assert res_all == {"queued": 2, "processed": 2, "errors": 0}
            assert set(dispatched_all) == {events["a_only"], events["pending"]}

            # Scoped to prof_a: job_a_only is already scored for prof_a, so only job_pending is queued
            dispatched_a: list[int] = []

            async def _fake_process_a(ev_id: int):
                dispatched_a.append(ev_id)
                return {"status": "ok"}

            with (
                patch.object(process_tasks, "AsyncSessionLocal", factory),
                patch.object(
                    process_tasks, "_process_job_event_async", side_effect=_fake_process_a
                ),
            ):
                res_a = await process_tasks._process_unscored_jobs_batch_async(
                    limit=50, concurrency=2, resume_profile_id=prof_a_id
                )

            assert res_a == {"queued": 1, "processed": 1, "errors": 0}
            assert dispatched_a == [events["pending"]]
        finally:
            await engine.dispose()

    asyncio.run(_run())
