"""Targeted regression tests for worker, infra, mail, and notification fixes."""

from __future__ import annotations

import asyncio
import os
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:0/0")
os.environ.setdefault("APP_ENV", "test")

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.ats import SmartRecruitersAdapter
from app.mail.parser import parse_rfc_email_message
from app.models.base import Base, utcnow
from app.models.company import Company, CompanySource
from app.models.job import JobEvent, JobPosting
from app.models.monitoring import MonitoringRun
from app.models.notification import NotificationOutbox
from app.workers import monitor_tasks, notify_tasks, outreach_tasks, scheduler_tasks
from app.workers.celery_app import celery_app


async def _make_sqlite_session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, factory


def test_docker_compose_prod_and_celery_worker_config():
    compose_path = Path(__file__).resolve().parents[2] / "docker-compose.prod.yml"
    text = compose_path.read_text(encoding="utf-8")

    assert '"127.0.0.1:5432:5432"' in text
    assert '"127.0.0.1:6379:6379"' in text
    assert '--concurrency=${CELERY_WORKER_CONCURRENCY:-1}' in text
    assert "--max-tasks-per-child=25" in text
    assert "--max-memory-per-child=180000" in text
    assert 'MALLOC_ARENA_MAX: "2"' in text
    assert "--autoscale=" not in text

    assert celery_app.conf.worker_max_tasks_per_child == 25
    assert celery_app.conf.worker_max_memory_per_child == 180000
    assert celery_app.conf.worker_proc_alive_timeout == 60.0


def test_parse_rfc_email_message_strips_nul_bytes():
    raw = (
        b"From: Recruiter\x00 Name <recruiter@example.com>\r\n"
        b"To: candidate@example.com\r\n"
        b"Subject: Hello\x00 World\r\n"
        b"Message-ID: <msg-1\x00@example.com>\r\n"
        b"Content-Type: multipart/mixed; boundary=bnd\r\n"
        b"\r\n"
        b"--bnd\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n"
        b"\r\n"
        b"Body with\x00 nul byte\r\n"
        b"--bnd\r\n"
        b"Content-Type: text/html; charset=utf-8\r\n"
        b"\r\n"
        b"<p>Html\x00 body</p>\r\n"
        b"--bnd\r\n"
        b"Content-Type: application/pdf\r\n"
        b'Content-Disposition: attachment; filename="offer\x00.pdf"\r\n'
        b"\r\n"
        b"%PDF-1.4\r\n"
        b"--bnd--\r\n"
    )
    parsed = parse_rfc_email_message(raw)
    assert "\x00" not in parsed.subject
    assert "\x00" not in (parsed.from_name or "")
    assert "\x00" not in parsed.body_text
    assert "\x00" not in (parsed.body_html_sanitized or "")
    assert "\x00" not in parsed.snippet
    assert "\x00" not in (parsed.rfc_message_id or "")
    assert parsed.attachments and "\x00" not in parsed.attachments[0].filename
    for v in parsed.raw_headers.values():
        assert "\x00" not in str(v)


def test_sync_single_account_rolls_back_before_recording_error():
    mock_db = AsyncMock()
    mock_acct = MagicMock()
    mock_acct.id = 1
    mock_acct.status = "active"
    mock_db.get = AsyncMock(return_value=mock_acct)
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)

    with (
        patch.object(outreach_tasks, "AsyncSessionLocal", return_value=mock_ctx),
        patch.object(
            outreach_tasks,
            "sync_email_account",
            side_effect=RuntimeError("asyncpg.DataError: 0x00"),
        ),
    ):
        res = asyncio.run(outreach_tasks._sync_single_account_async(1))

    assert "error" in res
    mock_db.rollback.assert_awaited_once()
    mock_db.commit.assert_awaited_once()
    assert "0x00" in mock_acct.last_error


def test_monitor_soft_time_limit_marks_running_run_failed():
    async def _setup():
        engine, factory = await _make_sqlite_session_factory()
        async with factory() as db:
            comp = Company(name="Acme", slug="acme", careers_url="https://acme.test")
            db.add(comp)
            await db.flush()
            src = CompanySource(
                company_id=comp.id,
                source_type="smartrecruiters",
                source_url="https://jobs.smartrecruiters.com/Acme",
            )
            db.add(src)
            await db.flush()
            run = MonitoringRun(
                company_source_id=src.id,
                status="running",
                started_at=utcnow(),
            )
            db.add(run)
            await db.commit()
            return engine, factory, src.id, run.id

    async def _verify(engine, factory, run_id):
        try:
            async with factory() as db:
                updated_run = await db.get(MonitoringRun, run_id)
                assert updated_run is not None
                assert updated_run.status == "failed"
                assert updated_run.finished_at is not None
                assert updated_run.error_message == "SoftTimeLimitExceeded"
        finally:
            await engine.dispose()

    engine, factory, src_id, run_id = asyncio.run(_setup())
    with (
        patch.object(monitor_tasks, "AsyncSessionLocal", factory),
        patch.object(
            monitor_tasks,
            "_monitor_source_async",
            side_effect=SoftTimeLimitExceeded(),
        ),
        patch.object(scheduler_tasks, "clear_source_dispatch_lock"),
    ):
        res = monitor_tasks.monitor_company_source(src_id)

    assert res == {"status": "failed", "error": "SoftTimeLimitExceeded"}
    asyncio.run(_verify(engine, factory, run_id))


def test_adapter_timeout_and_smartrecruiters_detail_timeout():
    assert monitor_tasks.ADAPTER_FETCH_TIMEOUT_SECONDS < celery_app.conf.task_soft_time_limit

    adapter = SmartRecruitersAdapter(
        "https://jobs.smartrecruiters.com/Acme",
        {"company_identifier": "Acme", "fetch_details": True, "max_detail_fetches": 2},
    )
    listing_resp = MagicMock()
    listing_resp.json.return_value = {
        "content": [
            {"id": "1", "ref": "https://api.smartrecruiters.com/v1/companies/Acme/postings/1"},
        ]
    }
    listing_resp.content = b'{"content":[]}'

    async def _slow_wait_for(coro, timeout):
        coro.cancel()
        raise asyncio.TimeoutError()

    with (
        patch("app.adapters.ats.safe_request", AsyncMock(return_value=listing_resp)),
        patch("asyncio.wait_for", side_effect=_slow_wait_for),
    ):
        result = asyncio.run(adapter.fetch_jobs())

    assert len(result.raw_content["content"]) == 1


def test_purge_expired_jobs_batched_commits():
    async def _run():
        engine, factory = await _make_sqlite_session_factory()
        try:
            async with factory() as db:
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
                old_dt = utcnow() - timedelta(days=45)
                for i in range(5):
                    db.add(
                        JobPosting(
                            company_id=comp.id,
                            company_source_id=src.id,
                            title=f"Old Role {i}",
                            job_url=f"https://acme.test/jobs/{i}",
                            fingerprint=f"fp-{i}",
                            content_hash=f"ch-{i}",
                            status="closed",
                            first_seen_at=old_dt,
                            last_seen_at=old_dt,
                        )
                    )
                await db.commit()

            with (
                patch.object(scheduler_tasks, "AsyncSessionLocal", factory),
                patch.object(
                    scheduler_tasks,
                    "get_all_settings",
                    AsyncMock(return_value={"job_retention_days": 30}),
                ),
            ):
                deleted = await scheduler_tasks._purge_expired_jobs_async(
                    batch_size=2, max_batches=10, max_seconds=30.0
                )

            assert deleted == 5
            async with factory() as db:
                remaining = (await db.execute(select(JobPosting.id))).scalars().all()
                assert remaining == []
        finally:
            await engine.dispose()

    asyncio.run(_run())


def test_telegram_poll_distributed_lock_and_409_backoff():
    fake_redis = MagicMock()
    # Case 1: Lock already held -> skipped_locked
    fake_redis.get.return_value = None
    fake_redis.set.return_value = False
    with patch.object(notify_tasks, "_get_redis", return_value=fake_redis):
        res = notify_tasks.poll_telegram_commands()
    assert res == {"status": "skipped_locked", "processed": 0}

    # Case 2: 409 response sets backoff key, next call returns backoff_409
    fake_redis2 = MagicMock()
    fake_redis2.get.side_effect = [None, b"tok"]
    fake_redis2.set.return_value = True
    with (
        patch.object(notify_tasks, "_get_redis", return_value=fake_redis2),
        patch.object(
            notify_tasks,
            "_poll_telegram_commands_async",
            AsyncMock(return_value={"status": "http_error", "http_status": 409, "processed": 0}),
        ),
    ):
        res2 = notify_tasks.poll_telegram_commands()
    assert res2["http_status"] == 409
    assert any(
        call.args[0] == notify_tasks.TELEGRAM_409_BACKOFF_KEY
        for call in fake_redis2.set.call_args_list
    )

    fake_redis3 = MagicMock()
    fake_redis3.get.return_value = b"1"
    with patch.object(notify_tasks, "_get_redis", return_value=fake_redis3):
        res3 = notify_tasks.poll_telegram_commands()
    assert res3 == {"status": "backoff_409", "processed": 0}


def test_duplicate_outbox_notifications_suppressed():
    async def _run():
        engine, factory = await _make_sqlite_session_factory()
        try:
            async with factory() as db:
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
                job = JobPosting(
                    company_id=comp.id,
                    company_source_id=src.id,
                    title="Backend Engineer",
                    job_url="https://acme.test/jobs/32256",
                    fingerprint="fp-32256",
                    content_hash="ch-32256",
                    status="open",
                )
                db.add(job)
                await db.flush()
                ev1 = JobEvent(job_posting_id=job.id, event_type="new", details_json={})
                ev2 = JobEvent(job_posting_id=job.id, event_type="update", details_json={})
                db.add_all([ev1, ev2])
                await db.flush()
                sent_box = NotificationOutbox(
                    owner_id=None,
                    job_event_id=ev1.id,
                    job_posting_id=job.id,
                    channel="telegram",
                    idempotency_key=f"telegram:event:{ev1.id}",
                    payload_json={"job_id": job.id, "event_type": "new"},
                    status="sent",
                )
                dup_box = NotificationOutbox(
                    owner_id=None,
                    job_event_id=ev2.id,
                    job_posting_id=job.id,
                    channel="telegram",
                    idempotency_key=f"telegram:event:{ev2.id}",
                    payload_json={"job_id": job.id, "event_type": "update"},
                    status="pending",
                )
                db.add_all([sent_box, dup_box])
                await db.commit()
                dup_id = dup_box.id

            with (
                patch.object(notify_tasks, "AsyncSessionLocal", factory),
                patch.object(notify_tasks, "deliver_outbox_item", AsyncMock()) as mock_deliver,
            ):
                res = await notify_tasks._deliver_async(dup_id)

            assert res == {"status": "suppressed_duplicate", "outbox_id": dup_id}
            mock_deliver.assert_not_awaited()
            async with factory() as db:
                refreshed = await db.get(NotificationOutbox, dup_id)
                assert refreshed is not None
                assert refreshed.status == "suppressed"
        finally:
            await engine.dispose()

    asyncio.run(_run())
