"""Targeted tests for stale running run cleanup, factual_status default, worker timeout, and async compile."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.api.forge import (
    CreateRunRequest,
    TailorMatchedRequest,
    _cleanup_stale_running_runs,
    api_list_runs,
    api_start_run_async,
    api_tailor_matched_jobs,
)
from app.forge.latex import NoLatexCompilerError
from app.forge.schemas import TailoringRunResult, VerifiedCareerProfile
from app.models import Base
from app.models.auth import User
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.workers.forge_tasks import _run_locked_tailoring


async def _make_session() -> tuple[AsyncSession, object]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    session = factory()
    return session, engine


def _minimal_profile_dict(user_id: int = 1, profile_id: str = "prof-1") -> dict:
    return VerifiedCareerProfile(
        id=profile_id,
        user_id=f"user-{user_id}",
        basics={"name": "Test Candidate", "email": "test@example.com"},
    ).model_dump()


def _minimal_run_result(run_id: str, prof_dict: dict) -> TailoringRunResult:
    from app.forge.schemas import (
        CoverageBreakdown,
        EvaluatorReport,
        FactualConfidenceReport,
        JobAnalysis,
        JobPostingInput,
        MatchPlan,
        ResumeQualityReport,
        TailoredResume,
        ThreeScoreReport,
    )

    prof = VerifiedCareerProfile.model_validate(prof_dict)
    job = JobPostingInput(
        id="job-1",
        user_id=prof.user_id,
        company="Acme",
        title="Backend Engineer",
        raw_text="Build backend services in Python and FastAPI.",
    )
    analysis = JobAnalysis(role_title="Backend Engineer")
    eval_rep = EvaluatorReport(stage="initial", summary="ok")
    score = ThreeScoreReport(
        requirement_coverage=CoverageBreakdown(overall=80.0),
        resume_quality=ResumeQualityReport(score=85.0),
        factual_confidence=FactualConfidenceReport(status="PASS"),
    )
    tailored = TailoredResume(
        id="tr-1",
        profile_id=prof.id,
        job_id=job.id,
        summary="Experienced backend engineer.",
    )
    return TailoringRunResult(
        run_id=run_id,
        job=job,
        analysis=analysis,
        match_plan=MatchPlan(),
        initial_eval=eval_rep,
        final_eval=eval_rep,
        baseline_score=score,
        final_score=score,
        tailored_resume=tailored,
    )


async def _seed_core(db: AsyncSession) -> tuple[User, JobPosting, VerifiedCareerProfileModel]:
    user = User(username="tester", password_hash="x", role="admin")
    db.add(user)
    await db.flush()

    company = Company(name="Acme", slug="acme", careers_url="https://acme.example/jobs")
    db.add(company)
    await db.flush()

    source = CompanySource(
        company_id=company.id,
        source_type="greenhouse",
        source_url="https://boards.greenhouse.io/acme",
    )
    db.add(source)
    await db.flush()

    posting = JobPosting(
        company_id=company.id,
        company_source_id=source.id,
        source_job_id="job-1",
        fingerprint="fp-1",
        content_hash="ch-1",
        title="Backend Engineer",
        description="Build reliable distributed backend systems using Python, FastAPI, PostgreSQL, and Redis."
        * 3,
        status="open",
        location_eligibility="eligible",
    )
    db.add(posting)
    await db.flush()

    prof_dict = _minimal_profile_dict(user_id=user.id)
    prof_row = VerifiedCareerProfileModel(
        id="prof-1",
        owner_id=user.id,
        version=1,
        is_active=True,
        candidate_name="Test Candidate",
        profile_json=prof_dict,
    )
    db.add(prof_row)

    resume = ResumeProfile(
        owner_id=user.id,
        filename="Default",
        version=1,
        is_active=True,
        raw_text="Python FastAPI",
    )
    db.add(resume)
    await db.flush()

    match = JobMatch(
        job_posting_id=posting.id,
        resume_profile_id=resume.id,
        profile_version=1,
        total_score=80.0,
        skills_score=80.0,
        responsibilities_score=80.0,
        experience_score=80.0,
        title_score=80.0,
        is_eligible_for_alert=True,
    )
    db.add(match)
    await db.commit()
    loaded_posting = (
        await db.execute(
            select(JobPosting)
            .options(selectinload(JobPosting.company))
            .where(JobPosting.id == posting.id)
        )
    ).scalar_one()
    return user, loaded_posting, prof_row


@pytest.mark.asyncio
async def test_tailoring_run_model_factual_status_defaults_to_pending() -> None:
    db, engine = await _make_session()
    try:
        row = TailoringRunModel(
            id="run-default-test",
            company="Acme",
            title="Engineer",
            run_status="running",
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        assert row.factual_status == "PENDING"
    finally:
        await db.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_marks_stale_running_run_failed_and_proceeds(tmp_path: Path) -> None:
    db, engine = await _make_session()
    try:
        user, posting, prof_row = await _seed_core(db)
        stale_run = TailoringRunModel(
            id="run-stale-1",
            owner_id=user.id,
            profile_id=prof_row.id,
            job_posting_id=posting.id,
            company="Acme",
            title="Backend Engineer",
            run_status="running",
            started_at=utcnow() - timedelta(minutes=20),
        )
        db.add(stale_run)
        await db.commit()

        async def _fake_pipeline(_client, _prof, _job, opts, trace_hook=None):
            return _minimal_run_result(opts.run_id, prof_row.profile_json)

        with (
            patch("app.workers.forge_tasks.execute_pipeline", side_effect=_fake_pipeline),
            patch(
                "app.workers.forge_tasks.detect_compiler",
                side_effect=NoLatexCompilerError("no tex"),
            ),
            patch("app.workers.forge_tasks._run_dir", return_value=tmp_path),
            patch(
                "app.services.notification_service.deliver_tailored_run_to_telegram",
                new=AsyncMock(),
            ),
        ):
            res = await _run_locked_tailoring(
                db,
                posting=posting,
                prof_row=prof_row,
                effective_owner_id=user.id,
                desc_text=posting.description,
                daily_limit=10,
                trigger_source="auto_65",
                force_new=False,
                use_mock=True,
                model_override=None,
            )

        assert res["status"] == "completed"
        stale_row = await db.get(TailoringRunModel, "run-stale-1")
        assert stale_row is not None
        await db.refresh(stale_row)
        assert stale_row.run_status == "failed"
        assert stale_row.error_message == "Interrupted or timed out (stale running >15m)"
        assert stale_row.finished_at is not None

        # A fresh running run (<15m) should NOT be marked failed and should return already_exists
        fresh_run = TailoringRunModel(
            id="run-fresh-1",
            owner_id=user.id,
            profile_id=prof_row.id,
            job_posting_id=posting.id,
            company="Acme",
            title="Backend Engineer",
            run_status="running",
            started_at=utcnow() - timedelta(minutes=2),
        )
        db.add(fresh_run)
        await db.commit()

        res_dup = await _run_locked_tailoring(
            db,
            posting=posting,
            prof_row=prof_row,
            effective_owner_id=user.id,
            desc_text=posting.description,
            daily_limit=10,
            trigger_source="auto_65",
            force_new=False,
            use_mock=True,
            model_override=None,
        )
        assert res_dup["status"] == "already_exists"
        await db.refresh(fresh_run)
        assert fresh_run.run_status == "running"
    finally:
        await db.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_worker_uses_90s_timeout_for_openai_client(tmp_path: Path) -> None:
    db, engine = await _make_session()
    try:
        user, posting, prof_row = await _seed_core(db)
        mock_resolved = MagicMock()
        mock_client = MagicMock()
        mock_client.model_name.return_value = "test-model"

        async def _fake_pipeline(_client, _prof, _job, opts, trace_hook=None):
            return _minimal_run_result(opts.run_id, prof_row.profile_json)

        with (
            patch(
                "app.workers.forge_tasks.resolve_model_from_db",
                new=AsyncMock(return_value=mock_resolved),
            ),
            patch(
                "app.workers.forge_tasks.OpenAICompatibleClient",
                return_value=mock_client,
            ) as client_cls,
            patch("app.workers.forge_tasks.execute_pipeline", side_effect=_fake_pipeline),
            patch(
                "app.workers.forge_tasks.detect_compiler",
                side_effect=NoLatexCompilerError("no tex"),
            ),
            patch("app.workers.forge_tasks._run_dir", return_value=tmp_path),
            patch(
                "app.services.notification_service.deliver_tailored_run_to_telegram",
                new=AsyncMock(),
            ),
        ):
            res = await _run_locked_tailoring(
                db,
                posting=posting,
                prof_row=prof_row,
                effective_owner_id=user.id,
                desc_text=posting.description,
                daily_limit=10,
                trigger_source="manual",
                force_new=True,
                use_mock=False,
                model_override=None,
            )

        assert res["status"] == "completed"
        client_cls.assert_called_once_with(mock_resolved, timeout_s=90.0)
    finally:
        await db.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_api_cleanup_unblocks_list_tailor_matched_and_start() -> None:
    db, engine = await _make_session()
    try:
        user, posting, prof_row = await _seed_core(db)
        stale_run = TailoringRunModel(
            id="run-api-stale",
            owner_id=user.id,
            profile_id=prof_row.id,
            job_posting_id=posting.id,
            company="Acme",
            title="Backend Engineer",
            run_status="running",
            started_at=utcnow() - timedelta(minutes=20),
        )
        db.add(stale_run)
        await db.commit()

        # 1. api_list_runs cleans stale run so pending_65_jobs_count == 1
        list_res = await api_list_runs(
            status_filter=None,
            run_status=None,
            trigger_source=None,
            min_match_score=None,
            q=None,
            job_posting_id=None,
            include_summary=True,
            user=user,
            db=db,
        )
        assert list_res["summary"]["failed_count"] == 1
        assert list_res["summary"]["running_count"] == 0
        assert list_res["summary"]["pending_65_jobs_count"] == 1

        # Reset to stale running and test api_tailor_matched_jobs
        stale_run.run_status = "running"
        stale_run.finished_at = None
        stale_run.error_message = None
        await db.commit()

        with patch("app.workers.forge_tasks.tailor_job_posting") as mock_task:
            tm_res = await api_tailor_matched_jobs(
                TailorMatchedRequest(),
                user=user,
                db=db,
            )
        assert tm_res["count"] == 1
        assert tm_res["job_posting_ids"] == [posting.id]
        mock_task.delay.assert_called_once()

        # Reset to stale running and test api_start_run_async does NOT reuse stale run
        stale_run.run_status = "running"
        stale_run.finished_at = None
        stale_run.error_message = None
        await db.commit()

        created_tasks: list[asyncio.Task] = []
        orig_create_task = asyncio.create_task

        def _capture_task(coro):
            t = orig_create_task(coro)
            created_tasks.append(t)
            return t

        async def _fake_pipeline(_client, _prof, _job, opts, trace_hook=None):
            return _minimal_run_result(opts.run_id, prof_row.profile_json)

        with (
            patch("app.api.forge.asyncio.create_task", side_effect=_capture_task),
            patch("app.api.forge.execute_pipeline", side_effect=_fake_pipeline),
            patch("app.api.forge._try_compile_both", return_value=(False, None, "")),
            patch("app.api.forge.AsyncSessionLocal", return_value=db),
        ):
            # Prevent AsyncSessionLocal context manager from closing our test session prematurely
            db.__aenter__ = AsyncMock(return_value=db)
            db.__aexit__ = AsyncMock(return_value=False)
            start_res = await api_start_run_async(
                CreateRunRequest(
                    profile_id=prof_row.id,
                    job_posting_id=posting.id,
                    use_mock=True,
                    force_new=False,
                ),
                user=user,
                db=db,
            )
            assert start_res.get("reused") is not True
            assert start_res["run_id"] != "run-api-stale"
            for t in created_tasks:
                await t

        stale_row = await db.get(TailoringRunModel, "run-api-stale")
        assert stale_row is not None
        assert stale_row.run_status == "failed"

        # Verify _cleanup_stale_running_runs leaves fresh running runs untouched
        fresh_run = TailoringRunModel(
            id="run-api-fresh",
            owner_id=user.id,
            profile_id=prof_row.id,
            job_posting_id=posting.id,
            company="Acme",
            title="Backend Engineer",
            run_status="running",
            started_at=utcnow() - timedelta(minutes=2),
        )
        db.add(fresh_run)
        await db.commit()
        await _cleanup_stale_running_runs(db, user.id)
        await db.refresh(fresh_run)
        assert fresh_run.run_status == "running"
    finally:
        await db.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_api_start_run_async_uses_asyncio_to_thread_for_compile() -> None:
    db, engine = await _make_session()
    try:
        user, posting, prof_row = await _seed_core(db)
        created_tasks: list[asyncio.Task] = []
        orig_create_task = asyncio.create_task
        to_thread_calls: list[tuple] = []

        def _capture_task(coro):
            t = orig_create_task(coro)
            created_tasks.append(t)
            return t

        async def _fake_to_thread(fn, *args, **kwargs):
            to_thread_calls.append((fn, args, kwargs))
            return fn(*args, **kwargs)

        async def _fake_pipeline(_client, _prof, _job, opts, trace_hook=None):
            return _minimal_run_result(opts.run_id, prof_row.profile_json)

        def _fake_compile(run_id: str):
            return True, 1, ""

        db.__aenter__ = AsyncMock(return_value=db)
        db.__aexit__ = AsyncMock(return_value=False)

        with (
            patch("app.api.forge.asyncio.create_task", side_effect=_capture_task),
            patch("app.api.forge.asyncio.to_thread", side_effect=_fake_to_thread),
            patch("app.api.forge.execute_pipeline", side_effect=_fake_pipeline),
            patch("app.api.forge._try_compile_both", side_effect=_fake_compile) as compile_mock,
            patch("app.api.forge.AsyncSessionLocal", return_value=db),
            patch(
                "app.services.notification_service.deliver_tailored_run_to_telegram",
                new=AsyncMock(),
            ),
        ):
            start_res = await api_start_run_async(
                CreateRunRequest(
                    profile_id=prof_row.id,
                    job_posting_id=posting.id,
                    use_mock=True,
                    force_new=True,
                ),
                user=user,
                db=db,
            )
            for t in created_tasks:
                await t

        assert len(to_thread_calls) == 1
        assert to_thread_calls[0][0] is compile_mock
        assert to_thread_calls[0][1] == (start_res["run_id"],)
    finally:
        await db.close()
        await engine.dispose()
