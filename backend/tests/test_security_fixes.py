"""Regression tests for SSRF protection on Forge LLM provider base_url."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.forge.llm_client import ChatRequest, OpenAICompatibleClient, ResolvedModel
from app.forge.settings_store import fetch_provider_models
from app.services.url_safety import UnsafeURLError


def test_fetch_provider_models_blocks_ssrf_for_external_provider():
    with patch("app.forge.settings_store.httpx.AsyncClient") as mock_client:
        models, err = asyncio.run(
            fetch_provider_models("openai", "http://169.254.169.254/latest/meta-data")
        )
    assert models == []
    assert err is not None and "Unsafe provider base_url" in err
    mock_client.assert_not_called()


def test_fetch_provider_models_allows_local_ollama():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"data": [{"id": "qwen2.5:7b"}]}

    mock_http = AsyncMock()
    mock_http.get = AsyncMock(return_value=mock_resp)
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=None)

    with patch("app.forge.settings_store.httpx.AsyncClient", return_value=mock_http):
        models, err = asyncio.run(
            fetch_provider_models("ollama", "http://127.0.0.1:11434/v1")
        )
    assert err is None
    assert [m["id"] for m in models] == ["qwen2.5:7b"]


def test_llm_client_complete_json_blocks_ssrf_for_external_provider():
    resolved = ResolvedModel(
        provider_name="openai",
        model_name="gpt-4o-mini",
        base_url="http://169.254.169.254/latest/meta-data",
        api_key="test-key",
    )
    client = OpenAICompatibleClient(resolved, max_retries=1)
    req = ChatRequest(
        system_prompt="Return JSON",
        user_prompt="Hello",
        schema_name="llm_ping",
    )
    with patch("app.forge.llm_client.httpx.AsyncClient") as mock_http:
        with pytest.raises(UnsafeURLError):
            asyncio.run(client.complete_json(req))
    mock_http.assert_not_called()


def test_llm_client_complete_json_allows_local_ollama():
    resolved = ResolvedModel(
        provider_name="ollama",
        model_name="qwen2.5:7b",
        base_url="http://127.0.0.1:11434/v1",
        api_key="",
    )
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [{"finish_reason": "stop", "message": {"content": '{"ok": true}'}}]
    }
    mock_http = AsyncMock()
    mock_http.post = AsyncMock(return_value=mock_resp)
    mock_http.__aenter__ = AsyncMock(return_value=mock_http)
    mock_http.__aexit__ = AsyncMock(return_value=None)

    client = OpenAICompatibleClient(resolved, max_retries=1)
    req = ChatRequest(
        system_prompt="Return JSON",
        user_prompt="Hello",
        schema_name="llm_ping",
    )
    with patch("app.forge.llm_client.httpx.AsyncClient", return_value=mock_http):
        out = asyncio.run(client.complete_json(req))
    assert out == '{"ok": true}'
