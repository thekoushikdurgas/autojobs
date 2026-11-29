"""Tests for idempotent notification outbox, Telegram delivery, and failure retries."""

import httpx
import pytest
import respx
from sqlalchemy import select

from app.adapters.base import NormalizedJob
from app.config import settings
from app.models.job import JobEvent, JobPosting
from app.models.notification import NotificationLog, NotificationOutbox
from app.services.company_service import create_company
from app.services.job_ingestion_service import ingest_discovered_jobs
from app.services.matching_service import score_and_persist_job
from app.services.notification_service import (
    deliver_outbox_item,
    enqueue_job_notification_if_eligible,
)
from app.services.resume_service import get_active_resume


@pytest.mark.asyncio
async def test_notification_idempotency_and_telegram_retry(db_session, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "123456:TEST_BOT_TOKEN_SECRET")
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "999999")

    company = await create_company(
        db_session,
        name="Google",
        careers_url="https://www.google.com/about/careers/applications/jobs/results/",
        source_type="google",
    )
    job_norm = NormalizedJob(
        source_job_id="G-9001",
        title="Backend Software Engineer",
        description=(
            "2+ years experience in Python, FastAPI, Go, REST APIs, GraphQL, PostgreSQL, "
            "Docker, Kubernetes, AWS, Microservices, LLM Integration."
        ),
        locations=["Bengaluru, India"],
        work_mode="onsite",
        apply_url="https://careers.google.com/jobs/results/9001",
    ).finalize(company.slug)

    summary = await ingest_discovered_jobs(db_session, source=company.sources[0], jobs=[job_norm])
    event = await db_session.get(JobEvent, summary.created_event_ids[0])
    job = await db_session.get(JobPosting, event.job_posting_id)
    job.company = company
    job.location_eligibility = "eligible"
    resume = await get_active_resume(db_session)
    match = await score_and_persist_job(db_session, job=job, resume=resume, threshold=65.0)
    assert match.total_score >= 65.0

    # First enqueue succeeds; duplicate enqueue for same event returns None (idempotent)
    outbox1 = await enqueue_job_notification_if_eligible(
        db_session, job=job, event=event, match=match, threshold=65.0
    )
    outbox2 = await enqueue_job_notification_if_eligible(
        db_session, job=job, event=event, match=match, threshold=65.0
    )
    assert outbox1 is not None
    assert outbox2 is None

    tg_url = "https://api.telegram.org/bot123456:TEST_BOT_TOKEN_SECRET/sendMessage"

    # Attempt 1: simulated Telegram 500 -> marked failed with retry timestamp & logged
    with respx.mock:
        respx.post(tg_url).mock(return_value=httpx.Response(500, json={"ok": False}))
        res_fail = await deliver_outbox_item(db_session, outbox1.id)
        assert res_fail["status"] == "failed"

    outbox_row = await db_session.get(NotificationOutbox, outbox1.id)
    assert outbox_row.attempt_count == 1
    assert outbox_row.next_retry_at is not None

    # Attempt 2: Telegram 200 -> marked sent
    with respx.mock:
        respx.post(tg_url).mock(
            return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 4242}})
        )
        res_ok = await deliver_outbox_item(db_session, outbox1.id)
        assert res_ok["status"] == "sent"
        assert res_ok["message_id"] == "4242"

    # Attempt 3: already sent -> never sends a duplicate
    res_dup = await deliver_outbox_item(db_session, outbox1.id)
    assert res_dup["status"] == "already_sent"

    logs = (await db_session.execute(select(NotificationLog))).scalars().all()
    assert len(logs) == 2
    assert logs[0].status == "failed"
    assert logs[1].status == "sent"


@pytest.mark.asyncio
async def test_telegram_settings_encryption_precedence_and_redaction(db_session, monkeypatch):
    from app.models.monitoring import AppSetting
    from app.services.notification_service import send_telegram_message
    from app.services.settings_service import (
        TELEGRAM_BOT_TOKEN_KEY,
        get_all_settings,
        get_telegram_config_status,
        get_telegram_credentials,
        update_settings,
    )

    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "111111:ENV_TOKEN_SECRET_VALUE")
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "10001")

    # Env fallback when no DB overrides exist
    tok, cid = await get_telegram_credentials(db_session)
    assert tok == "111111:ENV_TOKEN_SECRET_VALUE"
    assert cid == "10001"
    status_env = await get_telegram_config_status(db_session)
    assert status_env["telegram_token_source"] == "env"
    assert status_env["telegram_chat_id_source"] == "env"
    assert status_env["telegram_chat_id"] == "10001"

    # Save UI overrides
    ui_token = "987654:UI_OVERRIDE_SECRET_TOKEN_XYZ"
    updated = await update_settings(
        db_session,
        {"telegram_bot_token": ui_token, "telegram_chat_id": "20002"},
    )
    assert ui_token not in str(updated)
    assert updated["telegram"]["telegram_token_configured"] is True
    assert updated["telegram"]["telegram_token_source"] == "ui"
    assert updated["telegram"]["telegram_chat_id_source"] == "ui"
    assert updated["telegram"]["telegram_chat_id"] == "20002"

    # Verify encrypted at rest in app_settings
    row = await db_session.get(AppSetting, TELEGRAM_BOT_TOKEN_KEY)
    assert row is not None
    stored_val = row.value_json["value"]
    assert stored_val != ui_token
    assert ui_token not in stored_val

    # Verify DB override precedence
    tok2, cid2 = await get_telegram_credentials(db_session)
    assert tok2 == ui_token
    assert cid2 == "20002"

    # Verify token redaction when send_telegram_message fails with DB token
    with respx.mock:
        respx.post(f"https://api.telegram.org/bot{ui_token}/sendMessage").mock(
            side_effect=httpx.ConnectError(f"failed calling bot{ui_token}")
        )
        ok, _, _, err = await send_telegram_message("hello", token=tok2, chat_id=cid2)
        assert ok is False
        assert err is not None
        assert ui_token not in err

    # Clear overrides -> reverts to env fallback
    cleared = await update_settings(
        db_session,
        {"clear_telegram_bot_token": True, "clear_telegram_chat_id": True},
    )
    assert cleared["telegram"]["telegram_token_source"] == "env"
    assert cleared["telegram"]["telegram_chat_id_source"] == "env"
    assert cleared["telegram"]["telegram_chat_id"] == "10001"

    # Never returns raw token in get_all_settings
    all_cfg = await get_all_settings(db_session)
    assert "ENV_TOKEN_SECRET_VALUE" not in str(all_cfg)


def test_format_telegram_message_includes_job_id_and_commands():
    from app.services.notification_service import format_telegram_message

    msg = format_telegram_message(
        {
            "job_id": 77,
            "company_name": "Acme",
            "title": "Senior ML Engineer",
            "match_score": 84.5,
            "locations": ["Bengaluru, India"],
            "work_mode": "hybrid",
            "matched_skills": ["Python", "PyTorch"],
            "missing_skills": ["CUDA"],
        }
    )
    assert "<b>Job ID:</b> <code>77</code>" in msg
    assert "/job 77" in msg
    assert "/tailor 77" in msg


def test_parse_telegram_command_variants():
    from app.services.telegram_bot_service import parse_telegram_command

    assert parse_telegram_command("/latest") == ("latest", [])
    assert parse_telegram_command("/latest@autojobs_bot 8") == ("latest", ["8"])
    assert parse_telegram_command("/job 42") == ("job", ["42"])
    assert parse_telegram_command("42") == ("job", ["42"])
    assert parse_telegram_command("#42") == ("job", ["42"])
    assert parse_telegram_command("/tailor 42 force") == ("tailor", ["42", "force"])
    assert parse_telegram_command("hello there") == ("", [])


@pytest.mark.asyncio
async def test_telegram_bot_commands_latest_job_tailor_and_auth(db_session, monkeypatch):
    from app.models.forge import VerifiedCareerProfileModel
    from app.services.telegram_bot_service import poll_and_process_telegram_updates
    from app.workers import forge_tasks

    token = "555555:BOT_CMD_TEST_TOKEN"
    chat_id = "777888"
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", chat_id)

    company = await create_company(
        db_session,
        name="NVIDIA",
        careers_url="https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite",
        source_type="workday",
    )
    job_norm = NormalizedJob(
        source_job_id="NV-101",
        title="Sr Machine Learning Engineer",
        description="Build large-scale ML systems with Python, PyTorch, FastAPI, Kubernetes, and AWS.",
        locations=["Bengaluru, India"],
        work_mode="hybrid",
        apply_url="https://nvidia.example.com/jobs/101",
    ).finalize(company.slug)

    summary = await ingest_discovered_jobs(db_session, source=company.sources[0], jobs=[job_norm])
    event = await db_session.get(JobEvent, summary.created_event_ids[0])
    job = await db_session.get(JobPosting, event.job_posting_id)
    job.company = company
    job.location_eligibility = "eligible"
    resume = await get_active_resume(db_session)
    await score_and_persist_job(db_session, job=job, resume=resume, threshold=65.0)

    # Seed an active VerifiedCareerProfile so /tailor dispatches
    db_session.add(
        VerifiedCareerProfileModel(
            id="prof-test-1",
            owner_id=None,
            candidate_name="Test User",
            is_active=True,
            profile_json={"id": "prof-test-1", "user_id": "u1", "basics": {"name": "Test User"}},
        )
    )
    await db_session.flush()

    dispatched: list[tuple[int, str, bool]] = []

    def fake_delay(job_posting_id, **kwargs):
        dispatched.append(
            (job_posting_id, kwargs.get("trigger_source", ""), bool(kwargs.get("force_new", False)))
        )

    monkeypatch.setattr(forge_tasks.tailor_job_posting, "delay", fake_delay)

    sent_texts: list[str] = []

    def capture_send(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content.decode("utf-8"))
        sent_texts.append(body["text"])
        return httpx.Response(200, json={"ok": True, "result": {"message_id": len(sent_texts)}})

    updates_payload = {
        "ok": True,
        "result": [
            # Unauthorized chat -> must be ignored
            {"update_id": 100, "message": {"chat": {"id": 111111}, "text": "/latest"}},
            # Authorized /latest -> includes Job ID
            {"update_id": 101, "message": {"chat": {"id": int(chat_id)}, "text": "/latest"}},
            # Authorized plain numeric job ID -> full details
            {"update_id": 102, "message": {"chat": {"id": int(chat_id)}, "text": str(job.id)}},
            # Authorized /tailor <id> -> dispatches Celery task
            {
                "update_id": 103,
                "message": {"chat": {"id": int(chat_id)}, "text": f"/tailor {job.id}"},
            },
        ],
    }

    with respx.mock:
        respx.get(f"https://api.telegram.org/bot{token}/getUpdates").mock(
            return_value=httpx.Response(200, json=updates_payload)
        )
        respx.post(f"https://api.telegram.org/bot{token}/sendMessage").mock(
            side_effect=capture_send
        )
        result = await poll_and_process_telegram_updates(db_session)

    assert result["status"] == "ok"
    assert result["processed"] == 3
    assert result["last_update_id"] == 103
    assert any(f"<code>{job.id}</code>" in t and "Latest" in t for t in sent_texts)
    assert any(f"Job Details — ID <code>{job.id}</code>" in t for t in sent_texts)
    assert any("Tailoring started" in t for t in sent_texts)
    assert dispatched == [(job.id, "telegram", False)]


@pytest.mark.asyncio
async def test_telegram_bot_status_search_and_inline_callbacks(db_session, monkeypatch):
    from app.models.forge import VerifiedCareerProfileModel
    from app.services.notification_service import build_job_inline_keyboard
    from app.services.telegram_bot_service import poll_and_process_telegram_updates
    from app.workers import forge_tasks

    kb = build_job_inline_keyboard(99, "https://example.com/apply")
    assert kb is not None
    assert kb["inline_keyboard"][0][0]["callback_data"] == "job:99"
    assert kb["inline_keyboard"][0][1]["callback_data"] == "tailor:99"
    assert kb["inline_keyboard"][1][0]["url"] == "https://example.com/apply"

    token = "666666:BOT_ENH_TEST_TOKEN"
    chat_id = "888999"
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", chat_id)

    company = await create_company(
        db_session,
        name="Stripe",
        careers_url="https://stripe.com/jobs",
        source_type="greenhouse",
    )
    job_norm = NormalizedJob(
        source_job_id="ST-202",
        title="Staff Backend Engineer",
        description="Distributed systems with Python, Go, PostgreSQL.",
        locations=["Remote, India"],
        work_mode="remote",
        apply_url="https://stripe.com/jobs/202",
    ).finalize(company.slug)

    summary = await ingest_discovered_jobs(db_session, source=company.sources[0], jobs=[job_norm])
    event = await db_session.get(JobEvent, summary.created_event_ids[0])
    job = await db_session.get(JobPosting, event.job_posting_id)
    job.company = company
    job.location_eligibility = "eligible"

    db_session.add(
        VerifiedCareerProfileModel(
            id="prof-test-2",
            owner_id=None,
            candidate_name="Test User",
            is_active=True,
            profile_json={"id": "prof-test-2", "user_id": "u1", "basics": {"name": "Test User"}},
        )
    )
    await db_session.flush()

    dispatched: list[tuple[int, bool]] = []
    monkeypatch.setattr(
        forge_tasks.tailor_job_posting,
        "delay",
        lambda jid, **kw: dispatched.append((jid, bool(kw.get("force_new", False)))),
    )

    sent_payloads: list[dict] = []

    def capture_send(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content.decode("utf-8"))
        sent_payloads.append(body)
        return httpx.Response(200, json={"ok": True, "result": {"message_id": len(sent_payloads)}})

    updates_payload = {
        "ok": True,
        "result": [
            {"update_id": 201, "message": {"chat": {"id": int(chat_id)}, "text": "/status"}},
            {"update_id": 202, "message": {"chat": {"id": int(chat_id)}, "text": "/search Stripe"}},
            {
                "update_id": 203,
                "callback_query": {
                    "id": "cb-1",
                    "message": {"chat": {"id": int(chat_id)}},
                    "data": f"job:{job.id}",
                },
            },
            {
                "update_id": 204,
                "callback_query": {
                    "id": "cb-2",
                    "message": {"chat": {"id": int(chat_id)}},
                    "data": f"tailor_force:{job.id}",
                },
            },
        ],
    }

    with respx.mock:
        respx.get(f"https://api.telegram.org/bot{token}/getUpdates").mock(
            return_value=httpx.Response(200, json=updates_payload)
        )
        respx.post(f"https://api.telegram.org/bot{token}/answerCallbackQuery").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )
        respx.post(f"https://api.telegram.org/bot{token}/sendMessage").mock(
            side_effect=capture_send
        )
        result = await poll_and_process_telegram_updates(db_session)

    assert result["status"] == "ok"
    assert result["processed"] == 4
    texts = [p["text"] for p in sent_payloads]
    assert any("AutoJobs System Status" in t for t in texts)
    assert any("Search results for" in t and f"<code>{job.id}</code>" in t for t in texts)
    assert any(
        f"Job Details — ID <code>{job.id}</code>" in p["text"] and "reply_markup" in p
        for p in sent_payloads
    )
    assert dispatched == [(job.id, True)]


