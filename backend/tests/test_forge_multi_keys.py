import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.forge.settings_store import (
    build_settings_response,
    delete_provider_secret,
    resolve_api_key,
    resolve_api_keys,
    save_provider_secret,
)
from app.models import Base


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_multi_api_keys_per_provider(db_session: AsyncSession):
    # Add two distinct keys and one duplicate
    await save_provider_secret(db_session, "NVIDIA_API_KEY", "nvapi-first-1111", user_id=1)
    await save_provider_secret(db_session, "NVIDIA_API_KEY", "nvapi-second-2222", user_id=1)
    await save_provider_secret(db_session, "NVIDIA_API_KEY", "nvapi-first-1111", user_id=1)

    keys = await resolve_api_keys(db_session, "NVIDIA_API_KEY", user_id=1)
    assert keys == ["nvapi-first-1111", "nvapi-second-2222"]
    assert await resolve_api_key(db_session, "NVIDIA_API_KEY", user_id=1) == "nvapi-first-1111"

    resp = await build_settings_response(db_session, user_id=1)
    nvidia = next(p for p in resp["providers"] if p["name"] == "nvidia")
    assert nvidia["has_api_key"] is True
    assert nvidia["api_key_count"] == 2
    assert len(nvidia["masked_api_keys"]) == 2
    assert nvidia["masked_api_keys"][0].endswith("1111")
    assert nvidia["masked_api_keys"][1].endswith("2222")

    # Remove first key by index
    await delete_provider_secret(db_session, "NVIDIA_API_KEY", user_id=1, index=0)
    keys_after = await resolve_api_keys(db_session, "NVIDIA_API_KEY", user_id=1)
    assert keys_after == ["nvapi-second-2222"]
    assert await resolve_api_key(db_session, "NVIDIA_API_KEY", user_id=1) == "nvapi-second-2222"

    # Clear all keys
    await delete_provider_secret(db_session, "NVIDIA_API_KEY", user_id=1, index=None)
    assert await resolve_api_keys(db_session, "NVIDIA_API_KEY", user_id=1) == []


@pytest.mark.asyncio
async def test_llm_client_rotates_api_keys_on_429(monkeypatch):
    from app.forge.llm_client import ChatRequest, OpenAICompatibleClient, ResolvedModel

    seen_auth_headers: list[str] = []

    class FakeResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        def json(self):
            return self._payload

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None, headers=None):
            seen_auth_headers.append((headers or {}).get("Authorization", ""))
            if len(seen_auth_headers) == 1:
                return FakeResp(429, {"error": "rate limit"})
            return FakeResp(
                200,
                {
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": '{"ok": true}'},
                        }
                    ]
                },
            )

    monkeypatch.setattr("app.forge.llm_client.httpx.AsyncClient", FakeAsyncClient)

    resolved = ResolvedModel(
        provider_name="nvidia",
        model_name="meta/llama-3.3-70b-instruct",
        base_url="https://integrate.api.nvidia.com/v1",
        api_key="nvapi-key-1",
        api_keys=["nvapi-key-1", "nvapi-key-2"],
    )
    client = OpenAICompatibleClient(resolved, max_retries=3)
    out = await client.complete_json(
        ChatRequest(
            system_prompt="Return JSON",
            user_prompt="ping",
            schema_name="ping_schema",
            json_schema={"type": "object", "properties": {"ok": {"type": "boolean"}}},
        )
    )
    assert out == '{"ok": true}'
    assert seen_auth_headers == ["Bearer nvapi-key-1", "Bearer nvapi-key-2"]
