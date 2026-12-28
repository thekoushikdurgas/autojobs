"""Unit tests for Phase E resume parsing, skill taxonomy, matching parity, and company 60+ metrics."""

from __future__ import annotations

import asyncio
import os
from datetime import timedelta
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:0/0")
os.environ.setdefault("APP_ENV", "test")

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.forge import sync_verified_profile_to_autojobs
from app.forge.schemas import (
    Basics,
    EducationEntry,
    ProjectEntry,
    SkillGroup,
    VerifiedBullet,
    VerifiedCareerProfile,
    WorkEntry,
)
from app.models.auth import User
from app.models.base import Base, utcnow
from app.models.company import Company, CompanySource
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.services.cache import api_cache
from app.services.matching_service import (
    MATCH_DESC_MAX_CHARS,
    calculate_match_score,
    compute_company_quality_metrics,
)
from app.services.resume_service import (
    parse_resume_text,
    trigger_rescore_and_invalidate_cache,
)
from app.services.skill_taxonomy import expand_resume_skills
from app.workers import process_tasks


async def _make_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


def test_parse_resume_text_extracts_expanded_skills_education_titles_and_yoe():
    raw = """
    Jane Doe
    Backend Engineer | Acme Corp
    2021 - Present
    - Architected distributed microservices using Python, FastAPI, PostgreSQL, Supabase, and Pandas.
    - Automated unit testing with GoogleTest and CI/CD pipelines on Bamboo.
    Education:
    B.Tech in Computer Science and Engineering, National Institute of Technology
    """
    parsed = parse_resume_text(raw)
    skills = set(parsed["skills"])
    assert {"python", "fastapi", "postgresql", "supabase", "pandas", "googletest", "ci/cd"}.issubset(skills)
    assert any("B.Tech" in e for e in parsed["education"])
    assert "Backend Engineer" in parsed["target_titles"]
    assert parsed["years_of_experience"] >= 4.0


def test_expand_resume_skills_normalizes_compound_phrases():
    expanded = expand_resume_skills(
        ["Python Backend Services", "LLM API Integration", "HTML5", "CSS3", "Go/Gin"]
    )
    assert {"python", "llm integration", "html5", "css3", "go"}.issubset(expanded)


def test_responsibility_stemming_and_8k_desc_clip():
    assert MATCH_DESC_MAX_CHARS == 8000
    res = calculate_match_score(
        job_title="Backend Software Engineer",
        job_description=(
            "We are architecting and optimizing scalable microservices with Python and PostgreSQL. "
            "Implementing automated deployments."
        ),
        job_required_skills=["Python", "PostgreSQL"],
        job_preferred_skills=[],
        job_min_years=2.0,
        job_max_years=5.0,
        resume_skills=["Python", "PostgreSQL"],
        resume_responsibilities=[
            "Architected and optimized microservice platforms and implemented automation."
        ],
        resume_target_titles=["Backend Software Engineer"],
        resume_years_of_experience=3.0,
    )
    assert res.responsibilities_score > 40.0
    assert res.total_score >= 70.0


def test_sync_verified_profile_preserves_project_tech_certs_and_awards():
    async def _run():
        engine, factory = await _make_session_factory()
        try:
            async with factory() as db:
                user = User(username="u1", password_hash="x", role="admin", is_active=True)
                db.add(user)
                await db.flush()

                prof = VerifiedCareerProfile(
                    id="prof-1",
                    user_id="u1",
                    basics=Basics(name="Jane Doe", headline="Backend Engineer"),
                    work=[
                        WorkEntry(
                            id="w1",
                            company="Acme",
                            title="Backend Engineer",
                            start_date="2022-01",
                            end_date="Present",
                            bullets=[
                                VerifiedBullet(
                                    id="b1",
                                    entry_id="w1",
                                    text="Built FastAPI services",
                                    source_quote="Built FastAPI services",
                                    verified=True,
                                )
                            ],
                        )
                    ],
                    projects=[
                        ProjectEntry(
                            id="p1",
                            name="VectorSearch",
                            technologies=["LangGraph", "OpenSearch"],
                            bullets=[],
                        )
                    ],
                    skills=[SkillGroup(category="Core", items=["Python", "FastAPI"])],
                    education=[EducationEntry(id="e1", institution="NIT", degree="B.Tech")],
                    certifications=["AWS Certified Developer"],
                    awards=["Hackathon Winner 2024"],
                )
                synced = await sync_verified_profile_to_autojobs(db, prof, owner_id=user.id)
                assert "LangGraph" in synced.skills_json
                assert "OpenSearch" in synced.skills_json
                assert "AWS Certified Developer" in synced.raw_text
                assert "Hackathon Winner 2024" in synced.raw_text
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_trigger_rescore_invalidates_cache_and_handles_broker_failure():
    api_cache.clear()
    api_cache.set("jobs:list:1:default", {"items": []}, ttl=60.0)
    api_cache.set("monitoring:overview:1", {"total": 1}, ttl=60.0)
    api_cache.set("companies:list", [], ttl=60.0)

    with patch("app.workers.process_tasks.rescore_all_open_jobs.delay", side_effect=RuntimeError("no redis")):
        queued = trigger_rescore_and_invalidate_cache(owner_id=1)

    assert queued is False
    assert api_cache.get("jobs:list:1:default") is not api_cache._store  # missing
    assert "jobs:list:1:default" not in api_cache._store
    assert "monitoring:overview:1" not in api_cache._store
    assert "companies:list" in api_cache._store


def test_compute_company_quality_metrics_and_backfill():
    async def _run():
        engine, factory = await _make_session_factory()
        try:
            async with factory() as db:
                user = User(username="u1", password_hash="x", role="admin", is_active=True)
                db.add(user)
                await db.flush()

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

                resume = ResumeProfile(
                    owner_id=user.id,
                    version=1,
                    is_active=True,
                    raw_text="Python FastAPI PostgreSQL Docker AWS Backend Engineer",
                    skills_json=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS"],
                    responsibilities_json=["Built scalable Python FastAPI microservices on AWS"],
                    target_titles_json=["Backend Engineer"],
                    years_of_experience=3.0,
                )
                db.add(resume)
                await db.flush()

                old_ts = utcnow() - timedelta(minutes=10)
                j1 = JobPosting(
                    company_id=comp.id,
                    company_source_id=src.id,
                    title="Backend Engineer",
                    description="Build Python FastAPI PostgreSQL Docker AWS services.",
                    apply_url="https://acme.test/1",
                    source_job_id="j1",
                    fingerprint="fp1",
                    content_hash="ch1",
                    location_eligibility="eligible",
                    status="open",
                    created_at=old_ts,
                )
                j2 = JobPosting(
                    company_id=comp.id,
                    company_source_id=src.id,
                    title="Principal CUDA Architect",
                    description="10+ years CUDA C++ kernel work.",
                    apply_url="https://acme.test/2",
                    source_job_id="j2",
                    fingerprint="fp2",
                    content_hash="ch2",
                    location_eligibility="eligible",
                    status="open",
                    created_at=old_ts,
                )
                j3 = JobPosting(
                    company_id=comp.id,
                    company_source_id=src.id,
                    title="US Only Role",
                    description="Python role",
                    apply_url="https://acme.test/3",
                    source_job_id="j3",
                    fingerprint="fp3",
                    content_hash="ch3",
                    location_eligibility="ineligible",
                    status="open",
                    created_at=old_ts,
                )
                db.add_all([j1, j2, j3])
                await db.commit()

                # Before backfill: 0 scored eligible jobs
                pre = await compute_company_quality_metrics(db, owner_id=user.id)
                assert len(pre) == 1
                assert pre[0]["open_jobs"] == 3
                assert pre[0]["eligible_jobs"] == 2
                assert pre[0]["scored_eligible_jobs"] == 0
                assert pre[0]["missing_score_count"] == 2
                assert pre[0]["high_match_60_pct"] == 0.0

            with patch.object(process_tasks, "AsyncSessionLocal", factory):
                recovered = await process_tasks._recover_pending_jobs_async()
            assert recovered == 2

            async with factory() as db:
                matches = list((await db.execute(select(JobMatch))).scalars().all())
                assert len(matches) == 2
                post = await compute_company_quality_metrics(db, owner_id=user.id)
                assert post[0]["scored_eligible_jobs"] == 2
                assert post[0]["missing_score_count"] == 0
                assert post[0]["matching_coverage_pct"] == 100.0
                assert post[0]["high_match_60_count"] == 1
                assert post[0]["high_match_60_pct"] == 50.0
        finally:
            await engine.dispose()

    asyncio.run(_run())
