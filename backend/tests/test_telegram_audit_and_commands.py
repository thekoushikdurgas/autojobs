"""End-to-end API & service tests for Telegram audit log visibility, UI-configured bot polling, and command history."""

from __future__ import annotations

import httpx
import pytest

from app.config import settings
from app.models.notification import NotificationLog, NotificationOutbox
from app.services.settings_service import update_settings
from app.services.telegram_bot_service import poll_and_process_telegram_updates


@pytest.mark.asyncio
async def test_ui_configured_telegram_bot_polling_and_command_history_api(
    api_client, db_session, monkeypatch
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "")

    # Login as seeded admin
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200
    me = (await api_client.get("/api/v1/auth/me")).json()
    admin_id = me["id"]

    # Configure Telegram credentials ONLY in per-user Settings UI (user_settings)
    await update_settings(
        db_session,
        {"telegram_bot_token": "999111:UI_ONLY_TOKEN", "telegram_chat_id": "5603215765"},
        user_id=admin_id,
        is_admin=True,
    )
    await db_session.commit()

    sent_messages: list[dict] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/getUpdates"):
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "result": [
                        {
                            "update_id": 7001,
                            "message": {
                                "chat": {"id": 5603215765},
                                "text": "/latest",
                            },
                        }
                    ],
                },
            )
        if request.url.path.endswith("/sendMessage"):
            sent_messages.append({"url": str(request.url), "body": request.content.decode("utf-8")})
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 888}})
        return httpx.Response(404, json={"ok": False})

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as mock_client:
        poll_res = await poll_and_process_telegram_updates(db_session, client=mock_client)
        await db_session.commit()

    assert poll_res["status"] == "ok"
    assert poll_res["processed"] == 1
    assert len(sent_messages) >= 1

    # Verify /api/v1/notifications/commands returns full command catalog
    cmd_resp = await api_client.get("/api/v1/notifications/commands")
    assert cmd_resp.status_code == 200
    cmd_data = cmd_resp.json()
    assert cmd_data["enabled"] is True
    cmd_names = {c["command"] for c in cmd_data["commands"]}
    assert {"/latest", "/search", "/job", "/tailor", "/status", "/help"}.issubset(cmd_names)

    # Verify /api/v1/notifications/command-history returns the executed /latest command
    hist_resp = await api_client.get("/api/v1/notifications/command-history")
    assert hist_resp.status_code == 200
    hist = hist_resp.json()
    assert len(hist) == 1
    assert hist[0]["command"] == "/latest"
    assert hist[0]["raw_text"] == "/latest"
    assert hist[0]["status"] == "ok"
    assert hist[0]["replies_sent"] >= 1


@pytest.mark.asyncio
async def test_delivery_audit_log_includes_legacy_unowned_for_admin_and_isolates_users(
    api_client, db_session
):
    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200
    admin_id = (await api_client.get("/api/v1/auth/me")).json()["id"]

    # Seed one owned outbox+log and one legacy unowned (owner_id=None) outbox+log
    ob_owned = NotificationOutbox(
        owner_id=admin_id,
        channel="telegram",
        idempotency_key="test:owned:1",
        payload_json={"title": "Senior ML Engineer", "company_name": "PayPal"},
        status="sent",
        attempt_count=1,
    )
    ob_legacy = NotificationOutbox(
        owner_id=None,
        channel="telegram",
        idempotency_key="test:legacy:2",
        payload_json={"title": "Lead Data Automation", "company_name": "Johnson & Johnson"},
        status="sent",
        attempt_count=1,
    )
    db_session.add_all([ob_owned, ob_legacy])
    await db_session.flush()

    db_session.add_all(
        [
            NotificationLog(
                owner_id=admin_id,
                outbox_id=ob_owned.id,
                channel="telegram",
                status="sent",
                http_status=200,
                external_message_id="501",
            ),
            NotificationLog(
                owner_id=None,
                outbox_id=ob_legacy.id,
                channel="telegram",
                status="sent",
                http_status=200,
                external_message_id="502",
            ),
        ]
    )
    await db_session.commit()

    # Admin sees BOTH owned and legacy unowned delivery logs with job_title & company_name
    admin_logs_resp = await api_client.get("/api/v1/notifications/logs")
    assert admin_logs_resp.status_code == 200
    admin_logs = admin_logs_resp.json()
    assert len(admin_logs) == 2
    by_msg = {row["external_message_id"]: row for row in admin_logs}
    assert by_msg["501"]["company_name"] == "PayPal"
    assert by_msg["501"]["job_title"] == "Senior ML Engineer"
    assert by_msg["502"]["company_name"] == "Johnson & Johnson"
    assert by_msg["502"]["job_title"] == "Lead Data Automation"

    # Regular non-admin user sees neither admin's nor legacy unowned logs
    reg = await api_client.post(
        "/api/v1/auth/register",
        json={
            "username": "regular_user",
            "password": "UserSecret123!",
            "email": "regular@example.com",
            "full_name": "Regular User",
        },
    )
    assert reg.status_code in (200, 201)
    user_logs = (await api_client.get("/api/v1/notifications/logs")).json()
    assert user_logs == []
