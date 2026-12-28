"""Labelled positive (>= 60) and negative (< 60) matching test cases (anti-inflation guard)."""

from __future__ import annotations

import pytest

from app.services.matching_service import calculate_match_score

BASE_RESUME = {
    "resume_skills": [
        "Python",
        "FastAPI",
        "Go",
        "PostgreSQL",
        "Docker",
        "Kubernetes",
        "AWS",
        "React",
        "TypeScript",
        "LLM Integration",
        "REST APIs",
    ],
    "resume_responsibilities": [
        "Designed and built scalable backend REST APIs and microservices in Python, FastAPI, and Go.",
        "Managed PostgreSQL databases, Redis caching, and containerized deployments on Docker, Kubernetes, and AWS.",
        "Integrated LLM APIs and tool-calling workflows into production services.",
    ],
    "resume_target_titles": ["Software Engineer", "Backend Software Engineer"],
    "resume_years_of_experience": 3.0,
}


@pytest.mark.parametrize(
    "case_name,job_kwargs",
    [
        (
            "backend_python_go_swe",
            dict(
                job_title="Backend Software Engineer",
                job_description=(
                    "Build scalable distributed microservices and REST APIs using Python, FastAPI, Go, "
                    "PostgreSQL, Docker, and Kubernetes on AWS."
                ),
                job_required_skills=["Python", "Go", "PostgreSQL", "Docker", "AWS"],
                job_preferred_skills=["Kubernetes", "LLM"],
                job_min_years=2.0,
                job_max_years=5.0,
            ),
        ),
        (
            "sql_rdbms_implied_and_developer_title",
            dict(
                job_title="Software Developer (Backend APIs)",
                job_description=(
                    "Develop backend services using Python, SQL, PostgreSQL, and REST APIs. "
                    "Deploy containerized workloads with Docker."
                ),
                job_required_skills=["Python", "SQL", "REST APIs"],
                job_preferred_skills=["Docker"],
                job_min_years=2.0,
                job_max_years=4.0,
            ),
        ),
        (
            "ai_software_engineer_llm",
            dict(
                job_title="AI Software Engineer",
                job_description=(
                    "Integrate LLM APIs, tool calling, and backend Python FastAPI services with PostgreSQL "
                    "and Docker containers on AWS."
                ),
                job_required_skills=["Python", "FastAPI", "LLM Integration"],
                job_preferred_skills=["AWS", "Docker"],
                job_min_years=2.0,
                job_max_years=5.0,
            ),
        ),
        (
            "fullstack_react_ts_python",
            dict(
                job_title="Full Stack Software Engineer",
                job_description=(
                    "Build web applications with React, TypeScript, Python, FastAPI, and PostgreSQL "
                    "deployed via Docker."
                ),
                job_required_skills=["React", "TypeScript", "Python", "PostgreSQL"],
                job_preferred_skills=["Docker"],
                job_min_years=2.0,
                job_max_years=5.0,
            ),
        ),
    ],
)
def test_labelled_positive_cases_score_at_least_60(case_name: str, job_kwargs: dict):
    res = calculate_match_score(**job_kwargs, **BASE_RESUME)
    assert res.total_score >= 60.0, f"{case_name} scored {res.total_score} (< 60): {res}"


@pytest.mark.parametrize(
    "case_name,job_kwargs",
    [
        (
            "non_swe_account_executive",
            dict(
                job_title="Senior Account Executive, Enterprise Sales",
                job_description=(
                    "Drive enterprise SaaS quota attainment, cold outbound prospecting, Salesforce pipeline "
                    "management, and executive contract negotiation across EMEA."
                ),
                job_required_skills=["Salesforce", "Enterprise Sales", "Quota Attainment"],
                job_preferred_skills=["SaaS"],
                job_min_years=7.0,
                job_max_years=12.0,
            ),
        ),
        (
            "non_swe_finance_fpa",
            dict(
                job_title="Specialist - FP&A",
                job_description=(
                    "Manage quarterly financial planning, GAAP accounting close, variance analysis, "
                    "budget forecasting, and audit compliance."
                ),
                job_required_skills=["GAAP", "Financial Modeling", "SAP"],
                job_preferred_skills=[],
                job_min_years=5.0,
                job_max_years=8.0,
            ),
        ),
        (
            "over_seniority_principal_cuda",
            dict(
                job_title="Principal CUDA Graphics Architect",
                job_description=(
                    "Requires 10+ years of experience designing low-level CUDA kernels, C++ graphics drivers, "
                    "and Vulkan/DirectX GPU pipelines."
                ),
                job_required_skills=["CUDA", "C++", "Vulkan"],
                job_preferred_skills=[],
                job_min_years=10.0,
                job_max_years=None,
            ),
        ),
        (
            "mismatched_embedded_rust_firmware",
            dict(
                job_title="Staff Embedded Firmware Engineer",
                job_description=(
                    "Requires 8+ years building bare-metal RTOS firmware in Rust and C++ for ARM Cortex-M "
                    "microcontrollers, JTAG debugging, and SPI/I2C drivers."
                ),
                job_required_skills=["Rust", "C++", "Embedded", "RTOS"],
                job_preferred_skills=[],
                job_min_years=8.0,
                job_max_years=None,
            ),
        ),
    ],
)
def test_labelled_negative_cases_score_below_60(case_name: str, job_kwargs: dict):
    res = calculate_match_score(**job_kwargs, **BASE_RESUME)
    assert res.total_score < 60.0, f"{case_name} unexpectedly scored {res.total_score} (>= 60): {res}"


def test_absurd_scraped_experience_years_ignored():
    res = calculate_match_score(
        job_title="Software Engineer",
        job_description="Build Python and FastAPI backend services.",
        job_required_skills=["Python", "FastAPI"],
        job_preferred_skills=[],
        job_min_years=60.0,
        job_max_years=None,
        **BASE_RESUME,
    )
    assert not any("60+ years" in b for b in res.mandatory_blockers)
    assert res.total_score >= 60.0
