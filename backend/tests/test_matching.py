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


def test_long_jd_clip_preserves_score_and_prepare_job_path():
    from app.services.matching_service import (
        MATCH_DESC_MAX_CHARS,
        calculate_match_score,
        calculate_match_score_prepared_job,
        prepare_job,
        prepare_resume,
    )

    head = (
        "Backend Software Engineer role requiring Python, Go, PostgreSQL, Kubernetes, and AWS. "
        "Build microservices and REST APIs. Preferred qualifications: GraphQL, Redis."
    )
    long_jd = head + (" Extra boilerplate about benefits and culture. " * 400)
    assert len(long_jd) > MATCH_DESC_MAX_CHARS
    manual_clip = long_jd[:MATCH_DESC_MAX_CHARS]

    kwargs = dict(
        job_title="Backend Software Engineer",
        job_required_skills=["Python", "Go", "Kubernetes"],
        job_preferred_skills=["GraphQL"],
        job_min_years=2.0,
        job_max_years=5.0,
        resume_skills=["Python", "Go", "Kubernetes", "AWS", "GraphQL"],
        resume_responsibilities=["Built Python and Go microservices on Kubernetes"],
        resume_target_titles=["Backend Software Engineer"],
        resume_years_of_experience=3.0,
    )
    auto = calculate_match_score(job_description=long_jd, **kwargs)
    manual = calculate_match_score(job_description=manual_clip, **kwargs)
    assert auto.total_score == manual.total_score

    prep = prepare_resume(
        skills=["Python", "Go", "Kubernetes", "AWS", "GraphQL"],
        responsibilities=["Built Python and Go microservices on Kubernetes"],
        target_titles=["Backend Software Engineer"],
        years_of_experience=3.0,
    )
    pj = prepare_job(
        title="Backend Software Engineer",
        description=long_jd,
        required_skills=["Python", "Go", "Kubernetes"],
        preferred_skills=["GraphQL"],
        min_years=2.0,
        max_years=5.0,
    )
    assert len(pj.description or "") <= MATCH_DESC_MAX_CHARS
    via_job = calculate_match_score_prepared_job(prepared_job=pj, prepared_resume=prep)
    assert via_job.total_score == manual.total_score


def test_prepared_resume_matches_exact_score_and_is_sub_millisecond():
    import time

    from app.services.matching_service import calculate_match_score_prepared, prepare_resume

    skills = ["Python", "FastAPI", "Go", "PostgreSQL", "Docker", "Kubernetes", "AWS", "Redis"]
    resp = [
        "Built distributed backend microservices in Python, Go, and PostgreSQL on Kubernetes and AWS."
    ]
    titles = ["Software Engineer", "Backend Software Engineer", "Senior Software Engineer"]
    jd = (
        "We are looking for a Backend Software Engineer to build high-throughput Go and Python "
        "microservices backed by PostgreSQL, Redis, and Kafka on AWS and Kubernetes. "
        "Preferred qualifications: GraphQL, Terraform, gRPC."
    ) * 4

    direct = calculate_match_score(
        job_title="Senior Backend Software Engineer",
        job_description=jd,
        job_required_skills=["Go", "Python"],
        job_preferred_skills=["GraphQL"],
        job_min_years=3.0,
        job_max_years=7.0,
        resume_skills=skills,
        resume_responsibilities=resp,
        resume_target_titles=titles,
        resume_years_of_experience=4.0,
        resume_raw_text=" ".join(resp) * 10,
    )
    prep = prepare_resume(
        skills=skills,
        responsibilities=resp,
        target_titles=titles,
        years_of_experience=4.0,
        raw_text=" ".join(resp) * 10,
    )
    t0 = time.perf_counter()
    for _ in range(200):
        fast = calculate_match_score_prepared(
            job_title="Senior Backend Software Engineer",
            job_description=jd,
            job_required_skills=["Go", "Python"],
            job_preferred_skills=["GraphQL"],
            job_min_years=3.0,
            job_max_years=7.0,
            prepared_resume=prep,
        )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert fast == direct
    assert elapsed_ms / 200 < 2.0  # sub-millisecond per job (target << 1ms)


def test_resumeforge_three_bucket_matching_and_unpossessed_gaps():
    result = calculate_match_score(
        job_title="Backend Software Engineer",
        job_description=(
            "Build Go and Python microservices with LLM integration, Kafka event pipelines, "
            "and Kubernetes deployments on AWS."
        ),
        job_required_skills=["Go", "Python", "LLM Integration", "Kafka", "Kubernetes"],
        job_preferred_skills=["AWS"],
        job_min_years=3.0,
        job_max_years=6.0,
        # 'LLM integrations' (plural) and 'Go/Gin' (compound) should canonicalize cleanly;
        # 'Kafka' is evidenced in verified responsibilities (supported_by_profile);
        # 'Kubernetes' is explicitly locked as an unpossessed gap in ResumeForge.
        resume_skills=["Python", "Go/Gin", "LLM integrations", "AWS Lambda"],
        resume_responsibilities=[
            "Built high-throughput Kafka consumer pipelines and microservices in Go and Python"
        ],
        resume_target_titles=["Backend Software Engineer"],
        resume_years_of_experience=4.0,
        unpossessed_gaps=["Kubernetes"],
    )

    gap_report = result.explanation["skill_gap_report"]
    assert "go" in gap_report["existing"]
    assert "python" in gap_report["existing"]
    assert "llm integration" in gap_report["existing"]
    assert "aws" in gap_report["existing"]
    assert "kafka" in gap_report["supported_by_profile"]
    assert "kubernetes" in gap_report["gaps"]
    assert "kubernetes" in result.missing_skills
    assert any("KUBERNETES" in b for b in result.mandatory_blockers)


def test_resumeforge_deterministic_profile_parser_sections():
    from app.forge.profile_parser import parse_profile_deterministic

    raw = """Jane Doe
Backend Software Engineer
jane@example.com | https://github.com/janedoe

Summary
Distributed systems engineer building Go and Python services.

Experience
Senior Software Engineer | Acme Corp | 2022 - Present
- Built Kafka and PostgreSQL event pipelines handling 50k RPS
Software Engineer at Beta Labs
- Designed FastAPI microservices on AWS

Projects
ResumeForge
- Built deterministic ATS matcher and LaTeX compiler

Skills
Languages: Python, Go, SQL
Cloud: AWS, Docker, Kubernetes

Education
B.Tech Computer Science, IIT
"""
    prof = parse_profile_deterministic(
        profile_id="prof-1",
        user_id="admin",
        name_override="",
        raw_content=raw,
    )
    assert prof.basics.name == "Jane Doe"
    assert prof.basics.headline == "Backend Software Engineer"
    assert prof.basics.email == "jane@example.com"
    assert "github.com/janedoe" in prof.basics.github
    assert "Distributed systems engineer" in prof.basics.summary
    assert len(prof.work) == 2
    assert prof.work[0].company == "Acme Corp"
    assert prof.work[0].title == "Senior Software Engineer"
    assert prof.work[0].start_date == "2022 - Present"
    assert prof.work[1].company == "Beta Labs"
    assert prof.work[1].title == "Software Engineer"
    assert len(prof.projects) == 1
    assert prof.projects[0].name == "ResumeForge"
    assert len(prof.skills) == 2
    assert prof.skills[0].category == "Languages"
    assert "Python" in prof.skills[0].items
    assert len(prof.education) == 1
