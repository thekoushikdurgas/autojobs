"""PostgreSQL-backed LLM provider settings and encrypted API key store for ResumeForge."""

from __future__ import annotations

import copy
import os
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as env_settings
from app.models.base import utcnow
from app.models.monitoring import AppSetting, UserSetting
from app.services.settings_service import _decrypt_secret, _encrypt_secret
from app.services.url_safety import UnsafeURLError, validate_public_url

FORGE_LLM_CONFIG_KEY = "forge_llm_config"
FORGE_LLM_SECRETS_KEY = "forge_llm_secrets_enc"

# Substrings identifying non-chat / non-text-completion models returned by /v1/models
_NON_CHAT_MODEL_TOKENS = (
    "embed",
    "nvclip",
    "rerank",
    "nemoretriever",
    "nemoguard",
    "safety-guard",
    "content-safety",
    "moderation",
    "video-detector",
    "gliner",
    "whisper",
    "tts-",
    "dall-e",
    "imagen",
    "veo-",
    "transcribe",
    "riva-translate",
    "starcoder2",
    "ising-calibration",
    "babbage",
    "davinci",
    "aqa",
)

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


async def get_providers_config(db: AsyncSession, *, user_id: int | None = None) -> dict[str, Any]:
    """Load persisted providers config for a user (falling back to global/defaults)."""
    if user_id is not None:
        u_row = await db.get(UserSetting, (user_id, FORGE_LLM_CONFIG_KEY))
        if u_row and isinstance(u_row.value_json, dict) and "providers" in u_row.value_json:
            return copy.deepcopy(u_row.value_json)
    row = await db.get(AppSetting, FORGE_LLM_CONFIG_KEY)
    if row and isinstance(row.value_json, dict) and "providers" in row.value_json:
        return copy.deepcopy(row.value_json)
    return copy.deepcopy(DEFAULT_PROVIDERS_CONFIG)


async def save_providers_config(
    db: AsyncSession, cfg: dict[str, Any], *, user_id: int | None = None
) -> None:
    if user_id is not None:
        u_row = await db.get(UserSetting, (user_id, FORGE_LLM_CONFIG_KEY))
        if u_row is None:
            db.add(
                UserSetting(
                    user_id=user_id,
                    key=FORGE_LLM_CONFIG_KEY,
                    value_json=cfg,
                    updated_at=utcnow(),
                )
            )
        else:
            u_row.value_json = cfg
            u_row.updated_at = utcnow()
        await db.flush()
        return

    row = await db.get(AppSetting, FORGE_LLM_CONFIG_KEY)
    if row is None:
        db.add(AppSetting(key=FORGE_LLM_CONFIG_KEY, value_json=cfg, updated_at=utcnow()))
    else:
        row.value_json = cfg
        row.updated_at = utcnow()
    await db.flush()


async def _get_secrets_map(db: AsyncSession, *, user_id: int | None = None) -> dict[str, str]:
    row = (
        await db.get(UserSetting, (user_id, FORGE_LLM_SECRETS_KEY))
        if user_id is not None
        else await db.get(AppSetting, FORGE_LLM_SECRETS_KEY)
    )
    if not row or not isinstance(row.value_json, dict):
        return {}
    out: dict[str, str] = {}
    for env_key, enc_val in row.value_json.items():
        if isinstance(enc_val, str):
            dec = _decrypt_secret(enc_val)
            if dec:
                out[env_key] = dec
    return out


async def _get_key_pool_map(db: AsyncSession, *, user_id: int | None = None) -> dict[str, list[str]]:
    """Return decrypted key pools per env_key, merging legacy single-key and __KEYS list."""
    row = (
        await db.get(UserSetting, (user_id, FORGE_LLM_SECRETS_KEY))
        if user_id is not None
        else await db.get(AppSetting, FORGE_LLM_SECRETS_KEY)
    )
    if not row or not isinstance(row.value_json, dict):
        return {}
    out: dict[str, list[str]] = {}
    for k, enc_val in row.value_json.items():
        if k.endswith("__KEYS") and isinstance(enc_val, list):
            env_key = k[:-6]
            pool = out.setdefault(env_key, [])
            for item in enc_val:
                if isinstance(item, str):
                    dec = _decrypt_secret(item)
                    if dec and dec not in pool:
                        pool.append(dec)
        elif not k.endswith("__KEYS") and isinstance(enc_val, str):
            dec = _decrypt_secret(enc_val)
            if dec:
                pool = out.setdefault(k, [])
                if dec not in pool:
                    pool.append(dec)
    return out


async def save_provider_secret(
    db: AsyncSession, env_key: str, raw_secret: str, *, user_id: int | None = None
) -> None:
    secret = raw_secret.strip()
    if not secret:
        return
    if user_id is not None:
        u_row = await db.get(UserSetting, (user_id, FORGE_LLM_SECRETS_KEY))
        current: dict[str, Any] = (
            dict(u_row.value_json) if u_row and isinstance(u_row.value_json, dict) else {}
        )
        pool_key = f"{env_key}__KEYS"
        existing_pool = await _get_key_pool_map(db, user_id=user_id)
        keys = list(existing_pool.get(env_key, []))
        if secret not in keys:
            keys.append(secret)
        current[pool_key] = [_encrypt_secret(k) for k in keys]
        current[env_key] = _encrypt_secret(keys[0])
        if u_row is None:
            db.add(
                UserSetting(
                    user_id=user_id,
                    key=FORGE_LLM_SECRETS_KEY,
                    value_json=current,
                    updated_at=utcnow(),
                )
            )
        else:
            u_row.value_json = current
            u_row.updated_at = utcnow()
        await db.flush()
        return

    row = await db.get(AppSetting, FORGE_LLM_SECRETS_KEY)
    current = dict(row.value_json) if row and isinstance(row.value_json, dict) else {}
    pool_key = f"{env_key}__KEYS"
    existing_pool = await _get_key_pool_map(db)
    keys = list(existing_pool.get(env_key, []))
    if secret not in keys:
        keys.append(secret)
    current[pool_key] = [_encrypt_secret(k) for k in keys]
    current[env_key] = _encrypt_secret(keys[0])
    if row is None:
        db.add(AppSetting(key=FORGE_LLM_SECRETS_KEY, value_json=current, updated_at=utcnow()))
    else:
        row.value_json = current
        row.updated_at = utcnow()
    await db.flush()


async def delete_provider_secret(
    db: AsyncSession,
    env_key: str,
    *,
    user_id: int | None = None,
    index: int | None = None,
) -> None:
    row = (
        await db.get(UserSetting, (user_id, FORGE_LLM_SECRETS_KEY))
        if user_id is not None
        else await db.get(AppSetting, FORGE_LLM_SECRETS_KEY)
    )
    if not row or not isinstance(row.value_json, dict):
        return
    current = dict(row.value_json)
    pool_key = f"{env_key}__KEYS"
    if index is not None:
        existing_pool = await _get_key_pool_map(db, user_id=user_id)
        keys = list(existing_pool.get(env_key, []))
        if 0 <= index < len(keys):
            keys.pop(index)
        if keys:
            current[pool_key] = [_encrypt_secret(k) for k in keys]
            current[env_key] = _encrypt_secret(keys[0])
        else:
            current.pop(env_key, None)
            current.pop(pool_key, None)
    else:
        current.pop(env_key, None)
        current.pop(pool_key, None)
    row.value_json = current
    row.updated_at = utcnow()
    await db.flush()


async def resolve_api_keys(
    db: AsyncSession, api_key_env: str, *, user_id: int | None = None
) -> list[str]:
    if not api_key_env:
        return []
    merged: list[str] = []
    if user_id is not None:
        user_pool = await _get_key_pool_map(db, user_id=user_id)
        for k in user_pool.get(api_key_env, []):
            if k not in merged:
                merged.append(k)
    global_pool = await _get_key_pool_map(db)
    for k in global_pool.get(api_key_env, []):
        if k not in merged:
            merged.append(k)
    env_val = os.environ.get(api_key_env, "").strip()
    if env_val and env_val not in merged:
        merged.append(env_val)
    env_multi = os.environ.get(f"{api_key_env}S", "").strip()
    if env_multi:
        for k in env_multi.split(","):
            k = k.strip()
            if k and k not in merged:
                merged.append(k)
    return merged


async def resolve_api_key(db: AsyncSession, api_key_env: str, *, user_id: int | None = None) -> str:
    keys = await resolve_api_keys(db, api_key_env, user_id=user_id)
    return keys[0] if keys else ""


async def build_settings_response(
    db: AsyncSession, *, user_id: int | None = None
) -> dict[str, Any]:
    cfg = await get_providers_config(db, user_id=user_id)
    providers_dict: dict[str, Any] = cfg.get("providers", {})

    ollama = providers_dict.get("ollama", {})
    ollama_url = ollama.get("base_url", "http://localhost:11434/v1")
    num_ctx = float((ollama.get("extra_body") or {}).get("num_ctx", 8192))

    models: list[dict[str, Any]] = []
    providers: list[dict[str, Any]] = []

    for prov_name, prov in sorted(providers_dict.items()):
        api_key_env = str(prov.get("api_key_env") or "")
        keys = await resolve_api_keys(db, api_key_env, user_id=user_id) if api_key_env else []
        key_val = keys[0] if keys else ""
        has_key = (not api_key_env) or bool(keys)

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
                "has_api_key": bool(keys),
                "masked_api_key": mask_secret(key_val),
                "masked_api_keys": [mask_secret(k) for k in keys],
                "api_key_count": len(keys),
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
    user_id: int | None = None,
) -> dict[str, Any]:
    cfg = await get_providers_config(db, user_id=user_id)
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

    await save_providers_config(db, cfg, user_id=user_id)
    return await build_settings_response(db, user_id=user_id)


def _normalize_model_id(provider: str, raw_id: str) -> str:
    mid = (raw_id or "").strip()
    if provider == "gemini" and mid.startswith("models/"):
        mid = mid[len("models/") :]
    return mid


def _is_chat_capable_model(model_id: str, raw_entry: dict[str, Any] | None = None) -> bool:
    low = (model_id or "").strip().lower()
    if not low:
        return False
    for tok in _NON_CHAT_MODEL_TOKENS:
        if tok in low:
            return False
    if raw_entry and isinstance(raw_entry, dict):
        mtype = str(raw_entry.get("model_type") or "").strip().lower()
        if mtype in ("embedding", "rerank", "audio", "image", "video", "moderation"):
            return False
    return True


async def fetch_provider_models(
    provider: str,
    base_url: str,
    api_key: str = "",
    timeout_s: float = 15.0,
) -> tuple[list[dict[str, Any]], str | None]:
    """Query an OpenAI-compatible /models endpoint (or Ollama /api/tags) and return chat-capable models."""
    prov = (provider or "").strip().lower()
    clean_base = (base_url or "").strip().rstrip("/")
    if not clean_base:
        return [], "Provider base_url is empty"
    if prov != "ollama":
        try:
            clean_base = validate_public_url(
                clean_base, resolve_dns=env_settings.is_production
            ).rstrip("/")
        except UnsafeURLError as exc:
            return [], f"Unsafe provider base_url: {exc}"

    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key and api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    urls_to_try = [f"{clean_base}/models"]
    if prov == "ollama":
        ollama_root = clean_base[:-3] if clean_base.endswith("/v1") else clean_base
        urls_to_try.append(f"{ollama_root}/api/tags")

    last_err: str | None = None
    raw_items: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=timeout_s, follow_redirects=False) as client:
        for url in urls_to_try:
            try:
                resp = await client.get(url, headers=headers)
                if resp.status_code >= 400:
                    snippet = resp.text[:200].strip()
                    last_err = f"HTTP {resp.status_code} from {url}: {snippet}"
                    continue
                payload = resp.json()
                if isinstance(payload, dict) and isinstance(payload.get("data"), list):
                    raw_items = [x for x in payload["data"] if isinstance(x, dict)]
                    last_err = None
                    break
                if isinstance(payload, dict) and isinstance(payload.get("models"), list):
                    raw_items = [
                        {"id": x.get("name") or x.get("model") or x.get("id"), **x}
                        for x in payload["models"]
                        if isinstance(x, dict)
                    ]
                    last_err = None
                    break
                if isinstance(payload, list):
                    raw_items = [x for x in payload if isinstance(x, dict)]
                    last_err = None
                    break
                last_err = f"Unexpected JSON shape from {url}"
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"

    discovered: list[dict[str, Any]] = []
    seen: set[str] = set()
    filtered_out: list[str] = []
    for item in raw_items:
        raw_id = str(item.get("id") or item.get("name") or "").strip()
        mid = _normalize_model_id(prov, raw_id)
        if not mid or mid in seen:
            continue
        if not _is_chat_capable_model(mid, item):
            filtered_out.append(mid)
            continue
        seen.add(mid)
        discovered.append(
            {
                "id": mid,
                "supports_structured_output": bool(item.get("supports_structured_output", False)),
                "supports_thinking": bool(item.get("supports_thinking", False)),
                "context_window": item.get("context_window"),
            }
        )

    discovered.sort(key=lambda x: x["id"])
    return discovered, last_err


def _merge_discovered_models(
    entry: dict[str, Any],
    discovered: list[dict[str, Any]],
) -> list[str]:
    """Merge discovered chat models into provider entry['models'], preserving custom params."""
    models_map: dict[str, Any] = entry.setdefault("models", {})
    added: list[str] = []
    for item in discovered:
        mid = item["id"]
        if mid in models_map:
            continue
        params: dict[str, Any] = {
            "temperature": 0.1,
            "top_p": 0.9,
            "max_tokens": 16384 if item.get("supports_thinking") else 8192,
        }
        models_map[mid] = params
        added.append(mid)
    return added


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
    auto_fetch_models: bool = True,
    user_id: int | None = None,
) -> dict[str, Any]:
    prov_name = (provider or "nvidia").strip().lower()
    cfg = await get_providers_config(db, user_id=user_id)
    providers = cfg.setdefault("providers", {})
    entry: dict[str, Any] = copy.deepcopy(providers.get(prov_name) or {})
    entry.setdefault("models", {})

    if prov_name == "nvidia":
        entry.setdefault("base_url", "https://integrate.api.nvidia.com/v1")
        entry.setdefault("api_key_env", "NVIDIA_API_KEY")
        entry.setdefault("structured_output", "none")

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
        await save_provider_secret(db, entry["api_key_env"], api_key.strip(), user_id=user_id)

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

    model_sync: dict[str, Any] | None = None
    if auto_fetch_models:
        resolved_key = ""
        if api_key and api_key.strip():
            resolved_key = api_key.strip()
        elif entry.get("api_key_env"):
            resolved_key = await resolve_api_key(db, str(entry["api_key_env"]), user_id=user_id)
        should_fetch = bool(resolved_key) or prov_name == "ollama"
        if should_fetch:
            discovered, warn = await fetch_provider_models(
                prov_name, str(entry.get("base_url") or ""), resolved_key
            )
            added = _merge_discovered_models(entry, discovered)
            model_sync = {
                "provider": prov_name,
                "fetched_count": len(discovered),
                "added_count": len(added),
                "total_provider_models": len(entry.get("models") or {}),
                "warning": warn,
            }

    providers[prov_name] = entry
    await save_providers_config(db, cfg, user_id=user_id)
    resp = await build_settings_response(db, user_id=user_id)
    if model_sync is not None:
        resp["model_sync"] = model_sync
    return resp


async def sync_provider_models(
    db: AsyncSession, provider: str, *, user_id: int | None = None
) -> dict[str, Any]:
    """Explicitly refresh available chat models from a configured provider's /models endpoint."""
    prov_name = (provider or "").strip().lower()
    cfg = await get_providers_config(db, user_id=user_id)
    providers = cfg.setdefault("providers", {})
    entry = copy.deepcopy(providers.get(prov_name) or {})
    if not entry or not entry.get("base_url"):
        raise KeyError(f"provider {prov_name!r} is not configured")

    api_key_env = str(entry.get("api_key_env") or "")
    resolved_key = await resolve_api_key(db, api_key_env, user_id=user_id) if api_key_env else ""
    if api_key_env and not resolved_key:
        raise ValueError(
            f"Provider {prov_name!r} requires API key ({api_key_env}) before refreshing models"
        )

    discovered, warn = await fetch_provider_models(
        prov_name, str(entry.get("base_url") or ""), resolved_key
    )
    added = _merge_discovered_models(entry, discovered)
    providers[prov_name] = entry
    await save_providers_config(db, cfg, user_id=user_id)
    resp = await build_settings_response(db, user_id=user_id)
    resp["model_sync"] = {
        "provider": prov_name,
        "fetched_count": len(discovered),
        "added_count": len(added),
        "total_provider_models": len(entry.get("models") or {}),
        "warning": warn,
    }
    return resp


async def remove_provider_key(
    db: AsyncSession, provider: str, *, user_id: int | None = None, index: int | None = None
) -> dict[str, Any]:
    prov_name = provider.strip().lower()
    cfg = await get_providers_config(db, user_id=user_id)
    entry = cfg.get("providers", {}).get(prov_name)
    if not entry or not entry.get("api_key_env"):
        raise KeyError(f"provider {prov_name!r} has no api_key_env configured")
    await delete_provider_secret(db, entry["api_key_env"], user_id=user_id, index=index)
    return await build_settings_response(db, user_id=user_id)
