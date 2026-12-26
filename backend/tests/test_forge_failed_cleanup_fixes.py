"""Targeted tests for superseding resolved failed tailoring runs."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.api.forge import _supersede_resolved_failed_runs, api_list_runs
from app.forge.latex import NoLatexCompilerError
from app.forge.schemas import (
    CoverageBreakdown,
    EvaluatorReport,
    FactualConfidenceReport,
    JobAnalysis,
    JobPostingInput,
    MatchPlan,
    ResumeQualityReport,
    TailoredResume,
    TailoringRunResult,
    ThreeScoreReport,
    VerifiedCareerProfile,
)
from app.models import Base
from app.models.auth import User
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobPosting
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


async def _seed_fixtures(
    db: AsyncSession,
) -> tuple[
    User,
    User,
    JobPosting,
    JobPosting,
    VerifiedCareerProfileModel,
    VerifiedCareerProfileModel,
]:
    user1 = User(username="tester1", password_hash="x", role="admin")
    user2 = User(username="tester2", password_hash="x", role="admin")
    db.add_all([user1, user2])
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

    job1 = JobPosting(
        company_id=company.id,
        company_source_id=source.id,
        source_job_id="job-1",
        fingerprint="fp-1",
        content_hash="ch-1",
        title="Backend Engineer",
        description="Python FastAPI backend engineering role with distributed systems." * 3,
        status="open",
        location_eligibility="eligible",
    )
    job2 = JobPosting(
        company_id=company.id,
        company_source_id=source.id,
        source_job_id="job-2",
        fingerprint="fp-2",
        content_hash="ch-2",
        title="Staff Engineer",
        description="Staff Python engineering role with distributed systems." * 3,
        status="open",
        location_eligibility="eligible",
    )
    db.add_all([job1, job2])
    await db.flush()

    prof1 = VerifiedCareerProfileModel(
        id="prof-1",
        owner_id=user1.id,
        version=1,
        is_active=True,
        candidate_name="Test Candidate",
        profile_json=_minimal_profile_dict(user1.id, "prof-1"),
    )
    prof2 = VerifiedCareerProfileModel(
        id="prof-2",
        owner_id=user1.id,
        version=2,
        is_active=False,
        candidate_name="Test Candidate Alt",
        profile_json=_minimal_profile_dict(user1.id, "prof-2"),
    )
    db.add_all([prof1, prof2])
    await db.commit()
    loaded_job1 = (
        await db.execute(
            select(JobPosting)
            .options(selectinload(JobPosting.company))
            .where(JobPosting.id == job1.id)
        )
    ).scalar_one()
    return user1, user2, loaded_job1, job2, prof1, prof2


@pytest.mark.asyncio
async def test_api_list_runs_supersedes_resolved_failed_runs_and_updates_failed_count() -> None:
    db, engine = await _make_session()
    try:
        user1, user2, job1, job2, prof1, prof2 = await _seed_fixtures(db)
        now = utcnow()

        # Resolved failed run (same owner, job1, prof1 has a completed run) -> superseded
        resolved_failed = TailoringRunModel(
            id="run-failed-resolved",
            owner_id=user1.id,
            profile_id=prof1.id,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="failed",
            error_message="Transient timeout",
            started_at=now - timedelta(hours=2),
            finished_at=now - timedelta(hours=2),
        )
        completed_retry = TailoringRunModel(
            id="run-completed-retry",
            owner_id=user1.id,
            profile_id=prof1.id,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="completed",
            coverage_score=85.0,
            quality_score=90.0,
            factual_status="PASS",
            started_at=now - timedelta(hours=1),
            finished_at=now - timedelta(hours=1),
        )
        # Unresolved failed run for different profile on same job -> stays failed
        other_profile_failed = TailoringRunModel(
            id="run-failed-prof2",
            owner_id=user1.id,
            profile_id=prof2.id,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="failed",
            error_message="Still failing",
            started_at=now - timedelta(minutes=30),
            finished_at=now - timedelta(minutes=30),
        )
        # Unresolved failed run for job2 -> stays failed
        other_job_failed = TailoringRunModel(
            id="run-failed-job2",
            owner_id=user1.id,
            profile_id=prof1.id,
            job_posting_id=job2.id,
            company="Acme",
            title="Staff Engineer",
            run_status="failed",
            error_message="Still failing",
            started_at=now - timedelta(minutes=20),
            finished_at=now - timedelta(minutes=20),
        )
        # Unlinked failed run (job_posting_id=None) -> stays failed
        unlinked_failed = TailoringRunModel(
            id="run-failed-unlinked",
            owner_id=user1.id,
            profile_id=prof1.id,
            job_posting_id=None,
            company="ManualCo",
            title="Manual Role",
            run_status="failed",
            error_message="Manual failure",
            started_at=now - timedelta(minutes=15),
            finished_at=now - timedelta(minutes=15),
        )
        # Other user's failed run on job1/prof1 -> stays failed (owner isolation)
        other_user_failed = TailoringRunModel(
            id="run-failed-user2",
            owner_id=user2.id,
            profile_id=prof1.id,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="failed",
            error_message="Other user failure",
            started_at=now - timedelta(minutes=10),
            finished_at=now - timedelta(minutes=10),
        )
        db.add_all(
            [
                resolved_failed,
                completed_retry,
                other_profile_failed,
                other_job_failed,
                unlinked_failed,
                other_user_failed,
            ]
        )
        await db.commit()

        res = await api_list_runs(
            status_filter=None,
            run_status=None,
            trigger_source=None,
            min_match_score=None,
            q=None,
            job_posting_id=None,
            include_summary=True,
            user=user1,
            db=db,
        )

        assert res["summary"]["completed_count"] == 1
        assert res["summary"]["failed_count"] == 3

        failed_only = await api_list_runs(
            status_filter=None,
            run_status="failed",
            trigger_source=None,
            min_match_score=None,
            q=None,
            job_posting_id=None,
            include_summary=True,
            user=user1,
            db=db,
        )
        returned_failed_ids = {r["run_id"] for r in failed_only["runs"]}
        assert returned_failed_ids == {
            "run-failed-prof2",
            "run-failed-job2",
            "run-failed-unlinked",
        }

        await db.refresh(resolved_failed)
        await db.refresh(other_user_failed)
        assert resolved_failed.run_status == "superseded"
        assert other_user_failed.run_status == "failed"
    finally:
        await db.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_supersede_helper_handles_null_profile_ids() -> None:
    db, engine = await _make_session()
    try:
        user1, _, job1, _, _, _ = await _seed_fixtures(db)
        now = utcnow()
        failed_null_prof = TailoringRunModel(
            id="run-null-prof-failed",
            owner_id=user1.id,
            profile_id=None,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="failed",
            started_at=now - timedelta(hours=1),
        )
        completed_null_prof = TailoringRunModel(
            id="run-null-prof-completed",
            owner_id=user1.id,
            profile_id=None,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="completed",
            started_at=now,
        )
        db.add_all([failed_null_prof, completed_null_prof])
        await db.commit()

        await _supersede_resolved_failed_runs(db, user1.id)
        await db.refresh(failed_null_prof)
        assert failed_null_prof.run_status == "superseded"
    finally:
        await db.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_run_locked_tailoring_supersedes_prior_failed_runs_on_completion(
    tmp_path: Path,
) -> None:
    db, engine = await _make_session()
    try:
        user1, _, job1, job2, prof1, prof2 = await _seed_fixtures(db)
        now = utcnow()

        prior_failed_same = TailoringRunModel(
            id="run-prior-failed-same",
            owner_id=user1.id,
            profile_id=prof1.id,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="failed",
            error_message="Previous timeout",
            started_at=now - timedelta(hours=1),
        )
        prior_failed_other_job = TailoringRunModel(
            id="run-prior-failed-other-job",
            owner_id=user1.id,
            profile_id=prof1.id,
            job_posting_id=job2.id,
            company="Acme",
            title="Staff Engineer",
            run_status="failed",
            error_message="Other job failure",
            started_at=now - timedelta(hours=1),
        )
        prior_failed_other_prof = TailoringRunModel(
            id="run-prior-failed-other-prof",
            owner_id=user1.id,
            profile_id=prof2.id,
            job_posting_id=job1.id,
            company="Acme",
            title="Backend Engineer",
            run_status="failed",
            error_message="Other profile failure",
            started_at=now - timedelta(hours=1),
        )
        db.add_all([prior_failed_same, prior_failed_other_job, prior_failed_other_prof])
        await db.commit()

        async def _fake_pipeline(client, prof, job_input, opts, trace_hook=None):
            return _minimal_run_result(opts.run_id, prof1.profile_json)

        with (
            patch("app.workers.forge_tasks._run_dir", side_effect=lambda rid: tmp_path / rid),
            patch("app.workers.forge_tasks.execute_pipeline", side_effect=_fake_pipeline),
            patch("app.workers.forge_tasks.detect_compiler", side_effect=NoLatexCompilerError("none")),
            patch(
                "app.services.notification_service.deliver_tailored_run_to_telegram",
                new=AsyncMock(return_value=None),
            ),
            patch("app.workers.forge_tasks.logger", MagicMock()),
        ):
            result = await _run_locked_tailoring(
                db,
                posting=job1,
                prof_row=prof1,
                effective_owner_id=user1.id,
                desc_text=job1.description,
                daily_limit=10,
                trigger_source="auto_65",
                force_new=False,
                use_mock=True,
                model_override=None,
            )

        assert result["status"] == "completed"
        await db.refresh(prior_failed_same)
        await db.refresh(prior_failed_other_job)
        await db.refresh(prior_failed_other_prof)
        assert prior_failed_same.run_status == "superseded"
        assert prior_failed_other_job.run_status == "failed"
        assert prior_failed_other_prof.run_status == "failed"
    finally:
        await db.close()
        await engine.dispose()
