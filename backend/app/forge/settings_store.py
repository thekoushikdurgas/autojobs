"""PostgreSQL-backed LLM provider settings and encrypted API key store for ResumeForge."""

from __future__ import annotations

import copy
import os
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as env_settings
from app.models.base import utcnow
from app.models.monitoring import AppSetting
from app.services.settings_service import _decrypt_secret, _encrypt_secret

FORGE_LLM_CONFIG_KEY = "forge_llm_config"
FORGE_LLM_SECRETS_KEY = "forge_llm_secrets_enc"

DEFAULT_PROVIDERS_CONFIG: dict[str, Any] = {
    "default_model": env_settings.FORGE_DEFAULT_MODEL or "qwen2.5:7b",
    "providers": {
        "gemini": {
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "api_key_env": "GEMINI_API_KEY",
            "structured_output": "json_schema",
            "models": {
                "gemini-2.5-flash": {"temperature": 0.1, "top_p": 0.9},
                "gemini-2.5-pro": {"temperature": 0.1, "top_p": 0.9},
            },
        },
        "nvidia": {
            "base_url": "https://integrate.api.nvidia.com/v1",
            "api_key_env": "NVIDIA_API_KEY",
            "structured_output": "none",
            "models": {
                "minimaxai/minimax-m3.1-flash": {
                    "max_tokens": 16384,
                    "temperature": 0.1,
                    "top_p": 0.9,
                },
                "mistralai/mistral-large-4-1t-a52b": {
                    "max_tokens": 16384,
                    "temperature": 0.1,
                    "top_p": 0.9,
                },
                "nvidia/nemotron-3-ultra-550b-a55b": {
                    "max_tokens": 16384,
                    "temperature": 0.1,
                    "top_p": 0.9,
                    "extra_body": {"reasoning_budget": 2048},
                },
                "nvidia/nemotron-3.5-bolt-e4b": {
                    "max_tokens": 4096,
                    "temperature": 0.1,
                    "top_p": 0.9,
                },
                "nvidia/nemotron-3.5-lightning-30b-a3b": {
                    "max_tokens": 16384,
                    "temperature": 0.1,
                    "top_p": 0.9,
                    "extra_body": {"reasoning_budget": 2048},
                },
            },
        },
        "ollama": {
            "base_url": "http://localhost:11434/v1",
            "api_key_env": "",
            "structured_output": "json_schema",
            "extra_body": {"num_ctx": 8192},
            "models": {
                "gemma3:4b": {"temperature": 0, "top_p": 0.9},
                "qwen2.5:7b": {"temperature": 0, "top_p": 0.9},
                "qwen3:4b": {"temperature": 0, "top_p": 0.9},
            },
        },
        "openai": {
            "base_url": "https://api.openai.com/v1",
            "api_key_env": "OPENAI_API_KEY",
            "structured_output": "json_schema",
            "models": {
                "gpt-4o-mini": {"temperature": 0.1, "top_p": 0.9},
            },
        },
    },
}


def mask_secret(val: str) -> str:
    v = val.strip()
    if not v:
        return ""
    if len(v) <= 8:
        return "****"
    return f"{v[:4]}****{v[-4:]}"


async def get_providers_config(db: AsyncSession) -> dict[str, Any]:
    """Load persisted providers config or return a deep copy of defaults."""
    row = await db.get(AppSetting, FORGE_LLM_CONFIG_KEY)
    if row and isinstance(row.value_json, dict) and "providers" in row.value_json:
        return copy.deepcopy(row.value_json)
    return copy.deepcopy(DEFAULT_PROVIDERS_CONFIG)


async def save_providers_config(db: AsyncSession, cfg: dict[str, Any]) -> None:
    row = await db.get(AppSetting, FORGE_LLM_CONFIG_KEY)
    if row is None:
        db.add(AppSetting(key=FORGE_LLM_CONFIG_KEY, value_json=cfg, updated_at=utcnow()))
    else:
        row.value_json = cfg
        row.updated_at = utcnow()
    await db.flush()


async def _get_secrets_map(db: AsyncSession) -> dict[str, str]:
    row = await db.get(AppSetting, FORGE_LLM_SECRETS_KEY)
    if not row or not isinstance(row.value_json, dict):
        return {}
    out: dict[str, str] = {}
    for env_key, enc_val in row.value_json.items():
        if isinstance(enc_val, str):
            dec = _decrypt_secret(enc_val)
            if dec:
                out[env_key] = dec
    return out


async def save_provider_secret(db: AsyncSession, env_key: str, raw_secret: str) -> None:
    row = await db.get(AppSetting, FORGE_LLM_SECRETS_KEY)
    current: dict[str, Any] = dict(row.value_json) if row and isinstance(row.value_json, dict) else {}
    current[env_key] = _encrypt_secret(raw_secret.strip())
    if row is None:
        db.add(AppSetting(key=FORGE_LLM_SECRETS_KEY, value_json=current, updated_at=utcnow()))
    else:
        row.value_json = current
        row.updated_at = utcnow()
    await db.flush()


async def delete_provider_secret(db: AsyncSession, env_key: str) -> None:
    row = await db.get(AppSetting, FORGE_LLM_SECRETS_KEY)
    if not row or not isinstance(row.value_json, dict):
        return
    current = dict(row.value_json)
    current.pop(env_key, None)
    row.value_json = current
    row.updated_at = utcnow()
    await db.flush()


async def resolve_api_key(db: AsyncSession, api_key_env: str) -> str:
    if not api_key_env:
        return ""
    secrets_map = await _get_secrets_map(db)
    if secrets_map.get(api_key_env):
        return secrets_map[api_key_env]
    return os.environ.get(api_key_env, "").strip()


async def build_settings_response(db: AsyncSession) -> dict[str, Any]:
    cfg = await get_providers_config(db)
    secrets_map = await _get_secrets_map(db)
    providers_dict: dict[str, Any] = cfg.get("providers", {})

    ollama = providers_dict.get("ollama", {})
    ollama_url = ollama.get("base_url", "http://localhost:11434/v1")
    num_ctx = float((ollama.get("extra_body") or {}).get("num_ctx", 8192))

    models: list[dict[str, Any]] = []
    providers: list[dict[str, Any]] = []

    for prov_name, prov in sorted(providers_dict.items()):
        api_key_env = str(prov.get("api_key_env") or "")
        key_val = ""
        if api_key_env:
            key_val = secrets_map.get(api_key_env) or os.environ.get(api_key_env, "").strip()
        has_key = (not api_key_env) or bool(key_val)

        prov_model_names: list[str] = []
        for m_name, m_params in sorted((prov.get("models") or {}).items()):
            prov_model_names.append(m_name)
            models.append(
                {
                    "model": m_name,
                    "provider": prov_name,
                    "base_url": prov.get("base_url", ""),
                    "temperature": (m_params or {}).get("temperature"),
                    "has_api_key": has_key,
                }
            )

        providers.append(
            {
                "name": prov_name,
                "base_url": prov.get("base_url", ""),
                "api_key_env": api_key_env,
                "structured_output": prov.get("structured_output", "json_schema"),
                "has_api_key": bool(key_val),
                "masked_api_key": mask_secret(key_val),
                "models": prov_model_names,
            }
        )

    models.sort(key=lambda x: x["model"])
    return {
        "default_model": cfg.get("default_model", "qwen2.5:7b"),
        "ollama_url": ollama_url,
        "ollama_num_ctx": num_ctx,
        "models": models,
        "providers": providers,
    }


async def update_forge_settings(
    db: AsyncSession,
    *,
    default_model: str | None = None,
    ollama_num_ctx: float | None = None,
    temperature: float | None = None,
) -> dict[str, Any]:
    cfg = await get_providers_config(db)
    if default_model and default_model.strip():
        cfg["default_model"] = default_model.strip()

    ollama = cfg.get("providers", {}).get("ollama")
    if isinstance(ollama, dict):
        if ollama_num_ctx is not None and 2048 <= ollama_num_ctx <= 32768:
            extra = dict(ollama.get("extra_body") or {})
            extra["num_ctx"] = ollama_num_ctx
            ollama["extra_body"] = extra
        if temperature is not None and 0.0 <= temperature <= 1.0:
            for params in (ollama.get("models") or {}).values():
                if isinstance(params, dict):
                    params["temperature"] = temperature
        cfg["providers"]["ollama"] = ollama

    await save_providers_config(db, cfg)
    return await build_settings_response(db)


async def upsert_provider_endpoint(
    db: AsyncSession,
    *,
    provider: str,
    base_url: str | None = None,
    api_key_env: str | None = None,
    api_key: str | None = None,
    structured_output: str | None = None,
    add_model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    set_as_default: bool = False,
) -> dict[str, Any]:
    prov_name = (provider or "nvidia").strip().lower()
    cfg = await get_providers_config(db)
    providers = cfg.setdefault("providers", {})
    entry: dict[str, Any] = copy.deepcopy(providers.get(prov_name) or {})
    entry.setdefault("models", {})

    if prov_name == "nvidia":
        entry.setdefault("base_url", "https://integrate.api.nvidia.com/v1")
        entry.setdefault("api_key_env", "NVIDIA_API_KEY")
        entry.setdefault("structured_output", "json_object")

    if base_url and base_url.strip():
        entry["base_url"] = base_url.strip().rstrip("/")
    if api_key_env and api_key_env.strip():
        entry["api_key_env"] = api_key_env.strip()
    elif not entry.get("api_key_env") and prov_name != "ollama":
        entry["api_key_env"] = prov_name.replace("-", "_").upper() + "_API_KEY"
    if structured_output and structured_output.strip():
        entry["structured_output"] = structured_output.strip()

    if not entry.get("base_url"):
        raise ValueError("base_url is required for custom providers")

    if api_key and api_key.strip() and entry.get("api_key_env"):
        await save_provider_secret(db, entry["api_key_env"], api_key.strip())

    if add_model and add_model.strip():
        model_id = add_model.strip()
        temp = 0.1
        if temperature is not None and 0.0 <= temperature <= 1.0:
            temp = temperature
        max_tok = max_tokens if (max_tokens and max_tokens > 0) else 4096
        entry["models"][model_id] = {
            "temperature": temp,
            "top_p": 0.9,
            "max_tokens": max_tok,
        }
        if set_as_default:
            cfg["default_model"] = model_id

    providers[prov_name] = entry
    await save_providers_config(db, cfg)
    return await build_settings_response(db)


async def remove_provider_key(db: AsyncSession, provider: str) -> dict[str, Any]:
    prov_name = provider.strip().lower()
    cfg = await get_providers_config(db)
    entry = cfg.get("providers", {}).get(prov_name)
    if not entry or not entry.get("api_key_env"):
        raise KeyError(f"provider {prov_name!r} has no api_key_env configured")
    await delete_provider_secret(db, entry["api_key_env"])
    return await build_settings_response(db)
