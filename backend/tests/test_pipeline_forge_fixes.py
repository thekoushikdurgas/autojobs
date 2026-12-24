"""Targeted regression tests for Resume Tailoring (Forge) pipeline fixes."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:0/0")
os.environ.setdefault("APP_ENV", "test")

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.forge.schemas import EvaluatorReport, JobAnalysis
from app.models.auth import User
from app.models.base import Base
from app.models.company import Company, CompanySource
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobPosting
from app.workers import forge_tasks


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}
        self.seen_keys: list[str] = []

    def set(self, key: str, value: str, nx: bool = False, ex: int | None = None) -> bool:
        self.seen_keys.append(key)
        if nx and key in self.store:
            return False
        self.store[key] = value.encode("utf-8")
        return True

    def get(self, key: str) -> bytes | None:
        return self.store.get(key)

    def delete(self, key: str) -> int:
        return 1 if self.store.pop(key, None) is not None else 0

    def close(self) -> None:
        pass


async def _setup_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as db:
        user = User(
            username="forge-test",
            email="forge-test@example.com",
            password_hash="hashed",
            is_active=True,
        )
        db.add(user)
        await db.flush()

        company = Company(
            owner_id=user.id,
            name="Acme Corp",
            slug="acme-corp",
            careers_url="https://acme.example.com/jobs",
        )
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
            source_job_id="ext-forge-1",
            fingerprint="fp-forge-1",
            content_hash="hash-forge-1",
            title="Senior Backend Engineer",
            job_url="https://acme.example.com/jobs/1",
            description="Build distributed Python and FastAPI services at scale. " * 6,
            status="open",
        )
        db.add(posting)

        profile = VerifiedCareerProfileModel(
            id="prof-1",
            owner_id=user.id,
            candidate_name="Alex Tester",
            is_active=True,
            profile_json={
                "id": "prof-1",
                "user_id": str(user.id),
                "basics": {"name": "Alex Tester", "email": "alex@example.com"},
            },
        )
        db.add(profile)
        await db.commit()
        return engine, factory, user.id, posting.id, profile.id


def _fake_pipeline_result() -> SimpleNamespace:
    return SimpleNamespace(
        final_score=SimpleNamespace(
            requirement_coverage=SimpleNamespace(overall=88.5),
            resume_quality=SimpleNamespace(score=91.0),
            factual_confidence=SimpleNamespace(status="verified"),
        ),
        passes_used=1,
        pdf_ready=False,
        pdf_page_count=None,
        compile_error=None,
        model_dump=lambda: {"ok": True},
    )


def test_forge_concurrent_lock_prevents_duplicate_runs(tmp_path: Path):
    async def _run() -> None:
        engine, factory, owner_id, posting_id, profile_id = await _setup_db()
        fake_redis = _FakeRedis()
        pipeline_calls = 0

        async def _slow_pipeline(client, prof, job_input, opts, trace_hook=None):
            nonlocal pipeline_calls
            pipeline_calls += 1
            await asyncio.sleep(0.05)
            return _fake_pipeline_result()

        with (
            patch.object(forge_tasks, "AsyncSessionLocal", factory),
            patch.object(forge_tasks, "_get_redis", lambda: fake_redis),
            patch.object(
                forge_tasks, "get_all_settings", AsyncMock(return_value={"auto_tailor_daily_limit": 10})
            ),
            patch.object(forge_tasks, "execute_pipeline", side_effect=_slow_pipeline),
            patch.object(forge_tasks, "detect_compiler", side_effect=forge_tasks.NoLatexCompilerError("no tex")),
            patch.object(forge_tasks, "_run_dir", lambda rid: tmp_path / rid),
            patch("app.services.notification_service.deliver_tailored_run_to_telegram", AsyncMock()),
        ):
            r1, r2 = await asyncio.gather(
                forge_tasks._tailor_job_posting_async(
                    posting_id, owner_id=owner_id, use_mock=True
                ),
                forge_tasks._tailor_job_posting_async(
                    posting_id, owner_id=owner_id, use_mock=True
                ),
            )

        statuses = sorted([str(r1["status"]), str(r2["status"])])
        assert statuses == ["completed", "locked"]
        assert pipeline_calls == 1
        expected_key = f"autojobs:forge:lock:{posting_id}:{profile_id}"
        assert expected_key in fake_redis.seen_keys
        assert fake_redis.store == {}
        await engine.dispose()

    asyncio.run(_run())


def test_forge_soft_time_limit_marks_run_failed_and_releases_lock(tmp_path: Path):
    async def _run() -> None:
        engine, factory, owner_id, posting_id, profile_id = await _setup_db()
        fake_redis = _FakeRedis()

        async def _timeout_pipeline(client, prof, job_input, opts, trace_hook=None):
            raise SoftTimeLimitExceeded()

        with (
            patch.object(forge_tasks, "AsyncSessionLocal", factory),
            patch.object(forge_tasks, "_get_redis", lambda: fake_redis),
            patch.object(
                forge_tasks, "get_all_settings", AsyncMock(return_value={"auto_tailor_daily_limit": 10})
            ),
            patch.object(forge_tasks, "execute_pipeline", side_effect=_timeout_pipeline),
            patch.object(forge_tasks, "_run_dir", lambda rid: tmp_path / rid),
        ):
            res = await forge_tasks._tailor_job_posting_async(
                posting_id,
                profile_id=profile_id,
                owner_id=owner_id,
                use_mock=True,
            )

        assert res["status"] == "failed"
        assert res["error"] == "SoftTimeLimitExceeded"
        assert fake_redis.store == {}

        async with factory() as db:
            row = (await db.execute(select(TailoringRunModel))).scalar_one()
            assert row.run_status == "failed"
            assert row.error_message is not None
            assert "SoftTimeLimitExceeded" in row.error_message
            assert row.finished_at is not None
        await engine.dispose()

    asyncio.run(_run())


def test_forge_celery_task_soft_time_limit_does_not_retry():
    with patch.object(
        forge_tasks,
        "_tailor_job_posting_async",
        AsyncMock(side_effect=SoftTimeLimitExceeded()),
    ):
        res = forge_tasks.tailor_job_posting.run(42)

    assert res == {
        "status": "failed",
        "job_posting_id": 42,
        "error": "SoftTimeLimitExceeded",
    }


def test_forge_review_latex_failure_does_not_block_clean_pdf(tmp_path: Path):
    async def _run() -> None:
        engine, factory, owner_id, posting_id, profile_id = await _setup_db()
        fake_redis = _FakeRedis()

        async def _pipeline_writes_tex(client, prof, job_input, opts, trace_hook=None):
            opts.run_dir.mkdir(parents=True, exist_ok=True)
            (opts.run_dir / "resume.review.tex").write_text("\\documentclass{article}", encoding="utf-8")
            (opts.run_dir / "resume.clean.tex").write_text("\\documentclass{article}", encoding="utf-8")
            return _fake_pipeline_result()

        def _compile(tex: str, stem: str, out_dir: Path, compiler_override: str | None = None):
            if stem == "resume.review":
                raise RuntimeError("bad review macro")
            return SimpleNamespace(page_count=1)

        with (
            patch.object(forge_tasks, "AsyncSessionLocal", factory),
            patch.object(forge_tasks, "_get_redis", lambda: fake_redis),
            patch.object(
                forge_tasks, "get_all_settings", AsyncMock(return_value={"auto_tailor_daily_limit": 10})
            ),
            patch.object(forge_tasks, "execute_pipeline", side_effect=_pipeline_writes_tex),
            patch.object(forge_tasks, "detect_compiler", return_value=SimpleNamespace(name="pdflatex")),
            patch.object(forge_tasks, "compile_to_pdf", side_effect=_compile),
            patch.object(forge_tasks, "_run_dir", lambda rid: tmp_path / rid),
            patch("app.services.notification_service.deliver_tailored_run_to_telegram", AsyncMock()),
        ):
            res = await forge_tasks._tailor_job_posting_async(
                posting_id,
                profile_id=profile_id,
                owner_id=owner_id,
                use_mock=True,
            )

        assert res["status"] == "completed"
        assert res["pdf_ready"] is True

        async with factory() as db:
            row = (await db.execute(select(TailoringRunModel))).scalar_one()
            assert row.run_status == "completed"
            assert row.pdf_ready is True
            assert row.pdf_page_count == 1
            assert row.compile_error is not None
            assert "bad review macro" in row.compile_error
        await engine.dispose()

    asyncio.run(_run())


def test_forge_llm_schema_coercions_for_analysis_and_evaluator():
    analysis = JobAnalysis.model_validate(
        {
            "job_id": "job-1",
            "role_title": "Backend Engineer",
            "requirements": [
                {
                    "id": "req-1",
                    "text": "Python and FastAPI",
                    "importance": "critical|high|meaningful|preferred|low_signal",
                    "evidence_tier": "preferred",
                },
                {
                    "id": "req-2",
                    "text": "PostgreSQL",
                    "importance": "essential",
                    "evidence_tier": "explicit",
                },
            ],
        }
    )
    assert analysis.requirements[0].importance == "meaningful"
    assert analysis.requirements[0].evidence_tier == "inferred"
    assert analysis.requirements[1].importance == "critical"
    assert analysis.requirements[1].evidence_tier == "stated"

    report = EvaluatorReport.model_validate(
        {
            "stage": "initial",
            "summary": "Strong backend fit",
            "strengths": [
                {"title": "Python", "detail": "5+ years building APIs"},
                "Distributed systems experience",
            ],
            "findings": [
                {
                    "requirement": "Kubernetes",
                    "importance": "critical|high|meaningful|preferred|low_signal",
                    "status": "partial",
                }
            ],
            "clarification_questions": [
                {
                    "id": "q-1",
                    "requirement": "Kubernetes",
                    "question": "Have you managed EKS clusters?",
                    "target_entry_id": None,
                }
            ],
        }
    )
    assert report.strengths == [
        "Python: 5+ years building APIs",
        "Distributed systems experience",
    ]
    assert report.findings[0].importance == "meaningful"
    assert report.clarification_questions[0].target_entry_id == ""
