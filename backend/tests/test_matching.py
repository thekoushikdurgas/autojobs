"""Unit tests for explainable 35/30/20/15 weighted matching engine (PRD FR-07)."""

from app.services.matching_service import calculate_match_score


def test_weighted_formula_and_high_match():
    result = calculate_match_score(
        job_title="Backend Software Engineer",
        job_description=(
            "We are looking for a Backend Software Engineer with 2+ years of experience "
            "designing scalable microservices, REST APIs, and GraphQL services in Python, FastAPI, "
            "Golang, PostgreSQL, Docker, Kubernetes, and AWS. Experience integrating LLMs is a plus."
        ),
        job_required_skills=["Python", "FastAPI", "Golang", "PostgreSQL", "K8s", "AWS"],
        job_preferred_skills=["Docker", "LLM"],
        job_min_years=2.0,
        job_max_years=4.0,
        resume_skills=[
            "Python",
            "FastAPI",
            "Go",
            "PostgreSQL",
            "Kubernetes",
            "AWS",
            "Docker",
            "LLM Integration",
            "GraphQL",
            "Microservices",
            "REST APIs",
        ],
        resume_responsibilities=[
            "Design and build scalable backend REST APIs and microservices in Python, FastAPI, and Go",
            "Deploy containerized services on Docker, Kubernetes, and AWS",
        ],
        resume_target_titles=["Software Engineer", "Backend Software Engineer", "Python Developer"],
        resume_years_of_experience=2.5,
    )

    expected = round(
        0.35 * result.skills_score
        + 0.30 * result.responsibilities_score
        + 0.20 * result.experience_score
        + 0.15 * result.title_score,
        2,
    )
    assert result.total_score == expected
    assert result.total_score >= 75.0
    assert "go" in result.matched_skills
    assert "kubernetes" in result.matched_skills
    assert result.missing_skills == []
    assert result.mandatory_blockers == []


def test_missing_specialized_skill_and_seniority_blocker():
    result = calculate_match_score(
        job_title="Principal CUDA Graphics Architect",
        job_description="Requires 10+ years of experience in CUDA and C++ kernel optimization.",
        job_required_skills=["CUDA", "C++"],
        job_preferred_skills=[],
        job_min_years=10.0,
        job_max_years=None,
        resume_skills=["Python", "FastAPI", "PostgreSQL"],
        resume_responsibilities=["Built REST APIs in Python"],
        resume_target_titles=["Backend Software Engineer"],
        resume_years_of_experience=2.0,
    )

    assert result.total_score < 65.0
    assert "cuda" in result.missing_skills
    assert any("CUDA" in b for b in result.mandatory_blockers)
    assert any("10+ years" in b for b in result.mandatory_blockers)
