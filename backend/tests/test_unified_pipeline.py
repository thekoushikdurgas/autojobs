"""Tests for the unified AutoJobs + ResumeForge pipeline (Phases 1-7)."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as env_settings
from app.forge.matcher import contains_term
from app.models.company import Company, CompanySource
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.services.matching_service import calculate_match_score
from app.services.skill_taxonomy import canonical_skill


def test_shared_skill_taxonomy_and_empty_jd_hardening():
    assert canonical_skill("k8s") == "kubernetes"
    assert canonical_skill("golang") == "go"
    assert contains_term("Built RESTful APIs in FastAPI and K8s", "Kubernetes")
    assert contains_term("Built LLM pipelines with GenAI", "large language models")

    # Empty / sparse JD must not falsely clear 65%
    blank = calculate_match_score(
        job_title="Backend Software Engineer",
        job_description="",
        job_required_skills=[],
        job_preferred_skills=[],
        job_min_years=None,
        job_max_years=None,
        resume_skills=["Python", "FastAPI", "PostgreSQL"],
        resume_responsibilities=["Built APIs"],
        resume_target_titles=["Backend Software Engineer"],
        resume_years_of_experience=3.0,
    )
    assert blank.total_score < 65.0


@pytest.mark.asyncio
async def test_profile_auto_sync_and_scraped_job_hydration(
    api_client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(env_settings, "FORGE_DATA_DIR", str(tmp_path / "forge_data"))
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200

    # 1. Import profile via Forge -> should mark active & auto-sync to AutoJobs ResumeProfile
    imp = await api_client.post(
        "/api/v1/forge/profiles/import",
        json={
            "candidate_name": "Durga Prasad",
            "raw_content": (
                "Durga Prasad\nSenior Backend Engineer\n"
                "Skills: Python, FastAPI, PostgreSQL, Redis, Docker, Kubernetes\n"
                "Experience:\nBackend Engineer at Acme (2022 - Present)\n"
                "- Built high-throughput FastAPI microservices processing 50k RPS on Kubernetes.\n"
            ),
            "auto_verify": True,
            "analyze_with_llm": False,
        },
    )
    assert imp.status_code == 200, imp.text
    prof = imp.json()
    assert prof["is_active"] is True

    # Update years_of_experience and target_titles -> auto-syncs again
    prof["years_of_experience"] = 4.5
    prof["target_titles"] = ["Senior Backend Engineer", "SDE II"]
    saved = await api_client.put(f"/api/v1/forge/profiles/{prof['id']}", json=prof)
    assert saved.status_code == 200, saved.text

    active_resume = (
        await db_session.execute(
            select(ResumeProfile).where(ResumeProfile.is_active.is_(True))
        )
    ).scalar_one()
    assert active_resume.years_of_experience == 4.5
    assert "Senior Backend Engineer" in active_resume.target_titles_json

    # 2. Seed a scraped >= 65% job posting
    comp = Company(
        name="NVIDIA Test",
        slug="nvidia-test",
        careers_url="https://nvidia.wd5.myworkdayjobs.com/test",
        is_enabled=True,
    )
    db_session.add(comp)
    await db_session.flush()
    src = CompanySource(
        company_id=comp.id,
        source_type="workday",
        source_url="https://nvidia.wd5.myworkdayjobs.com/test",
        is_enabled=True,
    )
    db_session.add(src)
    await db_session.flush()

    posting = JobPosting(
        company_id=comp.id,
        company_source_id=src.id,
        source_job_id="NV-1001",
        fingerprint="fp-nv-1001",
        content_hash="hash-nv-1001",
        title="Senior Backend Engineer",
        description=(
            "Build distributed Python and FastAPI microservices using PostgreSQL, Redis, "
            "Docker, and Kubernetes for high-throughput developer platforms."
        ),
        locations_json=["Bengaluru, India"],
        work_mode="hybrid",
        required_skills_json=["Python", "FastAPI", "PostgreSQL", "Kubernetes"],
        preferred_skills_json=["Redis", "Docker"],
        job_url="https://nvidia.example.com/jobs/1001",
        apply_url="https://nvidia.example.com/apply/1001",
        status="open",
        location_eligibility="eligible",
    )
    db_session.add(posting)
    await db_session.flush()

    db_session.add(
        JobMatch(
            job_posting_id=posting.id,
            resume_profile_id=active_resume.id,
            profile_version=active_resume.version,
            total_score=82.5,
            skills_score=90.0,
            responsibilities_score=75.0,
            experience_score=85.0,
            title_score=100.0,
            matched_skills_json=["python", "fastapi", "postgresql", "kubernetes"],
            missing_skills_json=[],
            mandatory_blockers_json=[],
            explanation_json={},
            is_eligible_for_alert=True,
        )
    )
    await db_session.commit()

    # Untailored filter should include the job
    jobs_untailored = await api_client.get(
        "/api/v1/jobs?status=open&location_eligibility=eligible&min_score=65&tailored=untailored"
    )
    assert jobs_untailored.status_code == 200
    assert any(j["id"] == posting.id for j in jobs_untailored.json()["items"])

    # 3. Run Forge using ONLY job_posting_id (empty raw_jd) + mock LLM
    run_res = await api_client.post(
        "/api/v1/forge/runs",
        json={
            "job_posting_id": posting.id,
            "raw_jd": "",
            "use_mock": True,
        },
    )
    assert run_res.status_code == 200, run_res.text

    # 4. Verify enriched GET /api/v1/forge/runs & GET /api/v1/jobs
    runs_list = await api_client.get("/api/v1/forge/runs?min_match_score=65")
    assert runs_list.status_code == 200
    payload = runs_list.json()
    assert payload["summary"]["total_runs"] >= 1
    assert payload["runs"][0]["job_posting_id"] == posting.id
    assert payload["runs"][0]["job_match_score"] == 82.5
    assert payload["runs"][0]["apply_url"] == "https://nvidia.example.com/apply/1001"

    jobs_tailored = await api_client.get("/api/v1/jobs?tailored=tailored")
    assert jobs_tailored.status_code == 200
    matched_job = next(j for j in jobs_tailored.json()["items"] if j["id"] == posting.id)
    assert matched_job["latest_tailoring_run"] is not None
    assert matched_job["latest_tailoring_run"]["run_status"] == "completed"
