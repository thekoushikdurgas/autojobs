"""Tests for worker heartbeat refresh across combined/split topologies and /monitoring/overview API."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.workers.celery_app import _extract_worker_queues
from app.workers.scheduler_tasks import (
    HEARTBEAT_REDIS_KEY,
    PROCESS_HEARTBEAT_REDIS_KEY,
    get_worker_heartbeat,
    touch_worker_heartbeats,
)


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}
        self.ttls: dict[str, int | None] = {}
        self.closed = False

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.store[key] = value.encode("utf-8")
        self.ttls[key] = ex
        return True

    def get(self, key: str) -> bytes | None:
        return self.store.get(key)

    def close(self) -> None:
        self.closed = True


def test_extract_worker_queues_from_task_consumer_and_fallback():
    sender_prod = SimpleNamespace(
        task_consumer=SimpleNamespace(
            queues=[
                SimpleNamespace(name="monitor"),
                SimpleNamespace(name="process"),
                SimpleNamespace(name="notify"),
                SimpleNamespace(name="forge"),
            ]
        )
    )
    assert _extract_worker_queues(sender_prod) == {"monitor", "process", "notify", "forge"}

    sender_fallback = SimpleNamespace(
        app=SimpleNamespace(amqp=SimpleNamespace(queues={"monitor": object()}))
    )
    assert _extract_worker_queues(sender_fallback) == {"monitor"}


def test_touch_worker_heartbeats_combined_and_split(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr("app.workers.scheduler_tasks._get_redis", lambda: fake)
    monkeypatch.setattr("app.workers.scheduler_tasks.redis.Redis.from_url", lambda *a, **kw: fake)

    # 1. Monitor-only worker writes only monitor heartbeat
    written_mon = touch_worker_heartbeats({"monitor"})
    assert "monitor" in written_mon and "process" not in written_mon
    assert HEARTBEAT_REDIS_KEY in fake.store
    assert PROCESS_HEARTBEAT_REDIS_KEY not in fake.store
    assert fake.ttls[HEARTBEAT_REDIS_KEY] == 180
    assert fake.closed is True

    # 2. Combined prod worker (monitor + process + notify + forge) writes BOTH heartbeats
    fake.store.clear()
    fake.closed = False
    written_all = touch_worker_heartbeats({"monitor", "process", "notify", "forge"})
    assert {"monitor", "process"}.issubset(written_all.keys())
    assert fake.ttls[HEARTBEAT_REDIS_KEY] == 180
    assert fake.ttls[PROCESS_HEARTBEAT_REDIS_KEY] == 180

    hb = get_worker_heartbeat()
    assert hb["alive"] is True
    assert hb["workers"]["monitor"]["alive"] is True
    assert hb["workers"]["process"]["alive"] is True


@pytest.mark.asyncio
async def test_monitoring_overview_api_returns_online_workers(api_client, monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr("app.workers.scheduler_tasks._get_redis", lambda: fake)
    monkeypatch.setattr("app.workers.scheduler_tasks.redis.Redis.from_url", lambda *a, **kw: fake)

    # Simulate combined production worker refreshing both heartbeats
    touch_worker_heartbeats({"monitor", "process", "notify", "forge"})

    login = await api_client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "SuperSecret123!"},
    )
    assert login.status_code == 200

    ov = await api_client.get("/api/v1/monitoring/overview")
    assert ov.status_code == 200
    body = ov.json()
    assert body["worker_heartbeat"]["alive"] is True
    assert body["worker_heartbeat"]["workers"]["monitor"]["alive"] is True
    assert body["worker_heartbeat"]["workers"]["process"]["alive"] is True
    assert body["worker_heartbeat"]["workers"]["process"]["last_heartbeat"] is not None
