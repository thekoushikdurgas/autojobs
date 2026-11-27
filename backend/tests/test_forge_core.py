"""Unit tests for the ported ResumeForge core engine (matcher, validator, LaTeX, gitdiff, pipeline)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.forge.analyzer import enforce_tier_gate
from app.forge.evaluator import apply_clarification_answers
from app.forge.gitdiff import GitDiffStore
from app.forge.jd_normalizer import normalize_jd_input
from app.forge.latex import (
    escape_latex,
    extract_plain_text,
    render_latex,
    strip_review_macros_for_clean,
    validate_sandbox_source,
)
from app.forge.llm_client import MockLLMClient
from app.forge.matcher import build_match_plan, classify_skills, contains_term
from app.forge.pipeline import PipelineOptions, execute_pipeline
from app.forge.schemas import (
    Basics,
    ClarificationAnswer,
    ClarificationQuestion,
    JobAnalysis,
    JobRequirement,
    SkillGroup,
    TailoredBullet,
    VerifiedBullet,
    VerifiedCareerProfile,
    WorkEntry,
)
from app.forge.validator import baseline_from_profile, evaluate_all, evaluate_latex_text


def _sample_profile() -> VerifiedCareerProfile:
    return VerifiedCareerProfile(
        id="prof-1",
        user_id="admin",
        basics=Basics(
            name="Asha Rao",
            headline="Backend Software Engineer",
            email="asha@example.com",
            location="Bengaluru, India",
            summary="Backend engineer building Go and PostgreSQL services.",
        ),
        work=[
            WorkEntry(
                id="work-1",
                company="Acme Pay",
                title="Software Engineer II",
                start_date="Jan 2023",
                end_date="Present",
                bullets=[
                    VerifiedBullet(
                        id="b-1",
                        entry_id="work-1",
                        text="Built Go settlement APIs backed by PostgreSQL and Redis handling 50k RPS with 99.95% uptime.",
                        technologies=["Go", "PostgreSQL", "Redis"],
                        impact_metric="50k RPS",
                        verified=True,
                    ),
                    VerifiedBullet(
                        id="b-2",
                        entry_id="work-1",
                        text="Reduced p99 latency by 40% via query indexing and connection pooling in Kubernetes.",
                        technologies=["PostgreSQL", "Kubernetes"],
                        impact_metric="40%",
                        verified=True,
                    ),
                ],
            )
        ],
        skills=[
            SkillGroup(category="Languages", items=["Go", "Python"]),
            SkillGroup(category="Data & Infra", items=["PostgreSQL", "Redis", "Docker"]),
        ],
    )


def test_matcher_boundary_and_three_buckets():
    assert contains_term("Built JavaScript apps", "JS")
    assert not contains_term("Built JavaScript apps", "Java")
    assert not contains_term("Worked at Google", "Go")
    assert contains_term("Deployed on k8s clusters", "Kubernetes")

    prof = _sample_profile()
    analysis = JobAnalysis(
        role_title="Senior Backend Engineer",
        mandatory_skills=["Go", "PostgreSQL", "Kubernetes", "Kafka"],
        preferred_skills=["Redis", "Terraform"],
        keywords=["Go", "PostgreSQL", "Kubernetes", "Kafka", "Redis"],
    )
    gaps = classify_skills(prof, analysis)
    assert "Go" in gaps.existing
    assert "PostgreSQL" in gaps.existing
    assert "Kubernetes" in gaps.supported_by_profile
    assert "Kafka" in gaps.gaps
    assert "Terraform" in gaps.gaps

    plan = build_match_plan(prof, analysis, max_per_entry=4)
    assert len(plan.selected_bullet_ids) == 2


def test_analyzer_inferred_tier_gate():
    analysis = JobAnalysis(
        requirements=[
            JobRequirement(id="r1", text="Kafka", importance="critical", evidence_tier="inferred"),
            JobRequirement(id="r2", text="Go", importance="critical", evidence_tier="stated"),
        ]
    )
    gated = enforce_tier_gate(analysis)
    assert gated.requirements[0].importance == "meaningful"
    assert gated.requirements[1].importance == "critical"


def test_validator_repairs_fabricated_numbers_and_unverified_skills():
    prof = _sample_profile()
    job = normalize_jd_input(
        job_id="job-1",
        user_id="admin",
        raw_text="Hiring Backend Software Engineer with Go, PostgreSQL, Redis, and Kubernetes experience.",
        company_override="Stripe",
        title_override="Backend Software Engineer",
    )
    analysis = JobAnalysis(
        role_title="Backend Software Engineer",
        mandatory_skills=["Go", "PostgreSQL", "Redis"],
        keywords=["Go", "PostgreSQL", "Redis"],
    )
    tailored = baseline_from_profile(prof, job)
    # Inject a fabricated number (999x) and an unverified skill (Rust)
    tailored.work[0].bullets[0].tailored_text = (
        "Built Go settlement APIs handling 999x traffic with PostgreSQL."
    )
    tailored.skills[0].items.append("Rust")
    # Inject a bullet with unknown provenance
    tailored.work[0].bullets.append(
        TailoredBullet(
            source_entry_id="work-1",
            source_bullet_id="b-fake",
            original_text="Fake",
            tailored_text="Invented bullet",
            change_type="reworded",
        )
    )

    report = evaluate_all(prof, analysis, tailored, repair=True)
    codes = {v.code for v in report.factual_confidence.violations}
    assert "novel_number" in codes
    assert "unverified_skill" in codes
    assert "missing_provenance" in codes
    # Repair restored original text, dropped fake bullet, removed Rust
    assert len(tailored.work[0].bullets) == 2
    assert "999x" not in tailored.work[0].bullets[0].tailored_text
    assert "Rust" not in tailored.skills[0].items


def test_loop_b_clarification_answers():
    prof = _sample_profile()
    qs = [
        ClarificationQuestion(
            id="q-1",
            requirement="Kafka",
            question="Have you used Kafka?",
            related_skills=["Kafka"],
            target_entry_id="work-1",
        ),
        ClarificationQuestion(
            id="q-2",
            requirement="Terraform",
            question="Have you used Terraform?",
            related_skills=["Terraform"],
        ),
    ]
    answers = [
        ClarificationAnswer(
            question_id="q-1",
            has_experience=True,
            confirmed_bullet="Operated Kafka event streams processing 10M events/day.",
            confirmed_skills=["Kafka"],
        ),
        ClarificationAnswer(question_id="q-2", has_experience=False),
    ]
    apply_clarification_answers(prof, qs, answers)
    assert any("Kafka" in b.text for b in prof.work[0].bullets)
    assert any(g.requirement == "Terraform" for g in prof.unpossessed_gaps)


def test_latex_escape_render_sandbox_and_gitdiff(tmp_path: Path):
    assert escape_latex("100% & $50 #1_test") == r"100\% \& \$50 \#1\_test"
    with pytest.raises(ValueError):
        validate_sandbox_source(r"\documentclass{article}\write18{rm -rf /}")

    prof = _sample_profile()
    job = normalize_jd_input(
        job_id="job-2",
        user_id="admin",
        raw_text="Backend engineer role requiring Go, PostgreSQL, Redis, Docker, and Kubernetes.",
        company_override="Acme",
        title_override="Backend Engineer",
    )
    tailored = baseline_from_profile(prof, job)
    tailored.work[0].bullets[0].tailored_text = (
        "Architected Go settlement APIs backed by PostgreSQL and Redis handling 50k RPS with 99.95% uptime."
    )
    tailored.work[0].bullets[0].change_type = "reworded"

    review_tex = render_latex(tailored, mode="review")
    clean_tex = render_latex(tailored, mode="clean")
    assert r"\rfAdded{" in review_tex
    assert r"\rfRemoved{" in review_tex
    assert r"\rfAdded{" not in clean_tex
    assert r"\rfRemoved{" not in clean_tex

    stripped = strip_review_macros_for_clean(review_tex)
    assert r"\rfRemoved{" not in stripped
    plain = extract_plain_text(review_tex)
    assert "PostgreSQL" in plain
    score = evaluate_latex_text(
        prof,
        JobAnalysis(role_title="Backend Engineer", mandatory_skills=["Go", "PostgreSQL"]),
        tailored,
        plain,
    )
    assert score.requirement_coverage.overall > 50.0

    # GitDiffStore commit, history, diff, rollback
    repo = GitDiffStore.open(tmp_path / "history")
    h1 = repo.commit_version(tailored.model_dump_json(), review_tex, clean_tex, "v1")
    h2 = repo.commit_version(
        tailored.model_dump_json(), review_tex + "\n% edit 2", clean_tex, "v2"
    )
    revs = repo.history()
    assert len(revs) == 2
    assert revs[0].hash == h2
    diff = repo.unified_diff(h1, h2)
    assert "% edit 2" in diff

    h3 = repo.rollback_to_revision(h1)
    assert h3 != h2
    _, restored_tex = repo.read_at_revision(h3)
    assert "% edit 2" not in restored_tex


@pytest.mark.asyncio
async def test_full_mock_pipeline(tmp_path: Path):
    prof = _sample_profile()
    job = normalize_jd_input(
        job_id="job-pipe",
        user_id="admin",
        raw_text="Looking for SDE II Backend Engineer with Go, PostgreSQL, Redis, Docker, and Kubernetes.",
        company_override="RazorEdge",
        title_override="SDE II Backend",
    )
    client = MockLLMClient(prof, job)
    events = []
    res = await execute_pipeline(
        client,
        prof,
        job,
        PipelineOptions(run_id="run-test-1", run_dir=tmp_path / "run-test-1", compile_pdf=False),
        trace_hook=lambda ev: events.append(ev),
    )
    assert res.run_id == "run-test-1"
    assert res.passes_used >= 1
    assert res.final_score.factual_confidence.status in ("PASS", "REVIEW_REQUIRED")
    assert Path(res.review_tex_path).exists()
    assert Path(res.clean_tex_path).exists()
    assert len(res.commit_hashes) >= 2
    assert len(events) >= 4
