"""Targeted hardening tests for core Forge pipeline fixes."""

from __future__ import annotations

import asyncio
import json
import os
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:0/0")
os.environ.setdefault("APP_ENV", "test")

from app.forge.generator import _assemble_tailored
from app.forge.latex import escape_latex, render_latex
from app.forge.llm_client import (
    ChatRequest,
    OpenAICompatibleClient,
    ResolvedModel,
    _extract_json_and_thinking,
)
from app.forge.schemas import (
    Basics,
    ClarificationQuestion,
    EvaluatorFinding,
    EvaluatorReport,
    JobAnalysis,
    JobPostingInput,
    JobRequirement,
    ProjectEntry,
    TailoredBullet,
    TailoredResume,
    TailoredWorkEntry,
    VerifiedBullet,
    VerifiedCareerProfile,
    WorkEntry,
)
from app.forge.validator import _score_quality_units, _validate_factual_confidence


def test_schemas_coerce_null_and_missing_keys():
    req = JobRequirement.model_validate({"id": None, "text": None, "jd_signal": None, "category": None})
    assert req.id == ""
    assert req.text == ""
    assert req.jd_signal == ""
    assert req.category == "other"

    req_missing = JobRequirement.model_validate({})
    assert req_missing.id == ""
    assert req_missing.text == ""

    analysis = JobAnalysis.model_validate(
        {
            "job_id": None,
            "role_title": None,
            "seniority": None,
            "mandatory_skills": None,
            "preferred_skills": None,
            "responsibilities": None,
            "keywords": None,
            "requirements": None,
        }
    )
    assert analysis.job_id == ""
    assert analysis.role_title == ""
    assert analysis.seniority == ""
    assert analysis.mandatory_skills == []
    assert analysis.preferred_skills == []
    assert analysis.responsibilities == []
    assert analysis.keywords == []
    assert analysis.requirements == []

    finding = EvaluatorFinding.model_validate(
        {"requirement": None, "status": None, "action_note": None, "fixable_by_ai": None}
    )
    assert finding.requirement == ""
    assert finding.status == "partial"
    assert finding.action_note == ""
    assert finding.fixable_by_ai is True
    assert EvaluatorFinding.model_validate({}).requirement == ""

    question = ClarificationQuestion.model_validate(
        {
            "id": None,
            "requirement": None,
            "question": None,
            "related_skills": None,
            "target_entry_id": None,
        }
    )
    assert question.id == ""
    assert question.requirement == ""
    assert question.question == ""
    assert question.related_skills == []
    assert question.target_entry_id == ""
    assert ClarificationQuestion.model_validate({}).question == ""

    report = EvaluatorReport.model_validate(
        {
            "stage": None,
            "summary": None,
            "strengths": None,
            "findings": None,
            "clarification_questions": None,
        }
    )
    assert report.stage == "initial"
    assert report.summary == ""
    assert report.strengths == []
    assert report.findings == []
    assert report.clarification_questions == []


def test_assemble_tailored_accepts_empty_entry_id_on_source_bullets():
    profile = VerifiedCareerProfile(
        id="prof-1",
        basics=Basics(name="Alex", summary="Backend engineer."),
        work=[
            WorkEntry(
                id="work-1",
                company="Acme",
                title="Engineer",
                bullets=[
                    VerifiedBullet(id="wb-1", entry_id="", text="Built FastAPI services."),
                    VerifiedBullet(id="wb-other", entry_id="work-2", text="Wrong entry."),
                ],
            )
        ],
        projects=[
            ProjectEntry(
                id="proj-1",
                name="Forge",
                bullets=[
                    VerifiedBullet(id="pb-1", entry_id="", text="Built PDF pipeline."),
                ],
            )
        ],
    )
    job = JobPostingInput(id="job-1", company="Beta", title="Backend Engineer", raw_text="Python FastAPI")

    raw_out = {
        "summary": "Backend engineer specializing in FastAPI.",
        "skills": [],
        "work": [
            {
                "source_entry_id": "work-1",
                "bullets": [
                    {"source_bullet_id": "wb-1", "tailored_text": "Built FastAPI services for APIs."},
                    {"source_bullet_id": "wb-other", "tailored_text": "Should be ignored."},
                ],
            }
        ],
        "projects": [
            {
                "source_entry_id": "proj-1",
                "bullets": [
                    {"source_bullet_id": "pb-1", "tailored_text": "Built automated PDF pipeline."},
                ],
            }
        ],
    }

    tailored = _assemble_tailored(raw_out, profile, job, pass_num=1)
    assert [b.source_bullet_id for b in tailored.work[0].bullets] == ["wb-1"]
    assert tailored.work[0].bullets[0].tailored_text == "Built FastAPI services for APIs."
    assert tailored.work[0].bullets[0].change_type == "reworded"
    assert [b.source_bullet_id for b in tailored.projects[0].bullets] == ["pb-1"]
    assert tailored.projects[0].bullets[0].tailored_text == "Built automated PDF pipeline."


def test_validator_zero_bullets_quality_and_repaired_factual_status():
    assert _score_quality_units([]).score == 0.0

    profile = VerifiedCareerProfile(
        id="prof-1",
        basics=Basics(name="Alex", summary="Backend engineer."),
        work=[
            WorkEntry(
                id="work-1",
                company="Acme",
                title="Engineer",
                bullets=[
                    VerifiedBullet(id="wb-1", entry_id="work-1", text="Built FastAPI services."),
                ],
            )
        ],
    )

    # 1. Blocked violation that reverts bullet (1 verified bullet remains) -> REVIEW_REQUIRED
    tailored_reverted = TailoredResume(
        id="t-1",
        profile_id="prof-1",
        job_id="job-1",
        work=[
            TailoredWorkEntry(
                source_entry_id="work-1",
                company="Acme",
                title="Engineer",
                bullets=[
                    TailoredBullet(
                        source_entry_id="work-1",
                        source_bullet_id="wb-1",
                        original_text="Built FastAPI services.",
                        tailored_text="Built FastAPI services handling 99% uptime.",
                    )
                ],
            )
        ],
    )
    rep_reverted = _validate_factual_confidence(profile, tailored_reverted, repair=True)
    assert rep_reverted.status == "REVIEW_REQUIRED"
    assert any(v.blocked for v in rep_reverted.violations)
    assert len(tailored_reverted.work[0].bullets) == 1

    # 2. Blocked violation that drops the only bullet (0 verified bullets remain) -> REJECTED
    tailored_dropped = TailoredResume(
        id="t-2",
        profile_id="prof-1",
        job_id="job-1",
        work=[
            TailoredWorkEntry(
                source_entry_id="work-1",
                company="Acme",
                title="Engineer",
                bullets=[
                    TailoredBullet(
                        source_entry_id="work-1",
                        source_bullet_id="nonexistent-id",
                        original_text="Fake",
                        tailored_text="Fake",
                    )
                ],
            )
        ],
    )
    rep_dropped = _validate_factual_confidence(profile, tailored_dropped, repair=True)
    assert rep_dropped.status == "REJECTED"
    assert len(tailored_dropped.work[0].bullets) == 0


def test_extract_json_repairs_fenced_block_with_trailing_comma():
    raw = 'Here is the result:\n```json\n{"a": 1, "b": [2,],}\n```\nNote: {extra prose braces}'
    json_str, _ = _extract_json_and_thinking(raw)
    assert json.loads(json_str) == {"a": 1, "b": [2]}


def test_llm_client_bumps_max_tokens_on_length_finish_reason():
    async def _run() -> None:
        resolved = ResolvedModel(
            provider_name="test-prov",
            model_name="test-model",
            base_url="https://api.example.com/v1",
            api_key="sk-test",
            params={"max_tokens": 2048},
        )
        client = OpenAICompatibleClient(resolved, max_retries=2)
        seen_max_tokens: list[int | None] = []

        resp1 = MagicMock()
        resp1.status_code = 200
        resp1.json.return_value = {
            "choices": [
                {
                    "finish_reason": "length",
                    "message": {"content": '{"summary": "truncated'},
                }
            ]
        }

        resp2 = MagicMock()
        resp2.status_code = 200
        resp2.json.return_value = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": '{"summary": "complete"}'},
                }
            ]
        }

        async def _fake_post(url, json=None, headers=None):
            seen_max_tokens.append(json.get("max_tokens"))
            return resp1 if len(seen_max_tokens) == 1 else resp2

        mock_http = MagicMock()
        mock_http.__aenter__ = AsyncMock(return_value=mock_http)
        mock_http.__aexit__ = AsyncMock(return_value=None)
        mock_http.post = AsyncMock(side_effect=_fake_post)

        with (
            patch("app.forge.llm_client.httpx.AsyncClient", return_value=mock_http),
            patch("app.forge.llm_client.asyncio.sleep", AsyncMock()),
        ):
            out = await client.complete_json(
                ChatRequest(system_prompt="sys", user_prompt="usr", schema_name="test")
            )

        assert json.loads(out) == {"summary": "complete"}
        assert seen_max_tokens == [2048, 4096]

    asyncio.run(_run())


def test_latex_strips_control_and_zero_width_chars_and_collapses_newlines():
    dirty = "Built\x00\x07\x0b\x0c\x1f API\u200b\u200c\u200d\ufeff & UI"
    assert escape_latex(dirty) == r"Built API \& UI"

    resume = TailoredResume(
        id="t-1",
        profile_id="prof-1",
        job_id="job-1",
        basics=Basics(name="Alex"),
        summary="New\n\nsummary",
        original_summary="Old\n\nsummary",
        work=[
            TailoredWorkEntry(
                source_entry_id="w-1",
                company="Acme",
                title="Engineer",
                bullets=[
                    TailoredBullet(
                        source_entry_id="w-1",
                        source_bullet_id="b-1",
                        original_text="Line one\n\nLine two",
                        tailored_text="New one\n\nNew two",
                        change_type="reworded",
                    )
                ],
            )
        ],
    )
    tex = render_latex(resume, mode="review")
    assert r"\rfRemoved{Old summary}" in tex
    assert r"\rfAdded{New summary}" in tex
    assert r"\rfRemoved{Line one Line two}" in tex
    assert r"\rfAdded{New one New two}" in tex
