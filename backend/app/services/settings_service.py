"""Application settings service backed by the app_settings table."""

from __future__ import annotations

import base64
import hashlib
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as env_settings
from app.models.base import utcnow
from app.models.monitoring import AppSetting

TELEGRAM_BOT_TOKEN_KEY = "telegram_bot_token_enc"
TELEGRAM_CHAT_ID_KEY = "telegram_chat_id"

DEFAULT_APP_SETTINGS: dict[str, Any] = {
    "monitoring_interval_seconds": env_settings.DEFAULT_MONITORING_INTERVAL_SECONDS,
    "match_threshold": 65.0,
    "score_weights": {
        "skills": 0.35,
        "responsibilities": 0.30,
        "experience": 0.20,
        "title": 0.15,
    },
    "location_policy": {
        "include_india": True,
        "include_worldwide_remote": True,
        "exclude_non_india_onsite_hybrid": True,
        "unknown_location_policy": "needs_review",  # needs_review | ineligible | eligible
        "custom_allowed_locations": [],
    },
    "closure_confirmation_runs": 3,
    "notify_on_material_update": False,
    "notify_on_tailoring_complete": True,
    "telegram_bot_commands_enabled": True,
    "display_timezone": "Asia/Kolkata",
    "auto_pause_on_hard_error": True,
    "auto_pause_transient_failures": 3,
    "job_retention_days": 30,
    "auto_tailor_enabled": False,
    "auto_tailor_min_score": 65.0,
    "auto_tailor_daily_limit": 10,
    "auto_tailor_skip_on_blockers": True,
}


def _get_fernet() -> Fernet:
    key = base64.urlsafe_b64encode(
        hashlib.sha256((env_settings.SECRET_KEY or "dev-fallback").encode("utf-8")).digest()
    )
    return Fernet(key)


def _encrypt_secret(plaintext: str) -> str:
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def _decrypt_secret(ciphertext: str | None) -> str:
    if not ciphertext:
        return ""
    try:
        return _get_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8").strip()
    except (InvalidToken, ValueError):
        return ""


async def get_telegram_credentials(db: AsyncSession) -> tuple[str, str]:
    """Resolve (bot_token, chat_id) preferring DB overrides over .env defaults."""
    token_row = await db.get(AppSetting, TELEGRAM_BOT_TOKEN_KEY)
    chat_row = await db.get(AppSetting, TELEGRAM_CHAT_ID_KEY)

    db_token = _decrypt_secret((token_row.value_json or {}).get("value")) if token_row else ""
    db_chat_id = str((chat_row.value_json or {}).get("value") or "").strip() if chat_row else ""

    token = db_token or (env_settings.TELEGRAM_BOT_TOKEN or "").strip()
    chat_id = db_chat_id or (env_settings.TELEGRAM_CHAT_ID or "").strip()
    return token, chat_id


async def get_telegram_config_status(db: AsyncSession) -> dict[str, Any]:
    """Return Telegram configuration status without ever exposing the raw bot token."""
    token_row = await db.get(AppSetting, TELEGRAM_BOT_TOKEN_KEY)
    chat_row = await db.get(AppSetting, TELEGRAM_CHAT_ID_KEY)

    db_token = _decrypt_secret((token_row.value_json or {}).get("value")) if token_row else ""
    env_token = (env_settings.TELEGRAM_BOT_TOKEN or "").strip()
    db_chat_id = str((chat_row.value_json or {}).get("value") or "").strip() if chat_row else ""
    env_chat_id = (env_settings.TELEGRAM_CHAT_ID or "").strip()

    token_source = "ui" if db_token else ("env" if env_token else "none")
    chat_source = "ui" if db_chat_id else ("env" if env_chat_id else "none")
    effective_chat_id = db_chat_id or env_chat_id

    return {
        "telegram_token_configured": bool(db_token or env_token),
        "telegram_chat_id_configured": bool(effective_chat_id),
        "telegram_token_source": token_source,
        "telegram_chat_id_source": chat_source,
        "telegram_chat_id": effective_chat_id,
    }


async def get_all_settings(db: AsyncSession) -> dict[str, Any]:
    """Return merged default + persisted application settings."""
    result = await db.execute(select(AppSetting))
    rows = {row.key: row.value_json for row in result.scalars().all()}
    merged: dict[str, Any] = {}
    for key, default_val in DEFAULT_APP_SETTINGS.items():
        if key in rows and "value" in rows[key]:
            merged[key] = rows[key]["value"]
        else:
            merged[key] = default_val
    merged["telegram"] = await get_telegram_config_status(db)
    return merged


async def ensure_default_settings(db: AsyncSession) -> None:
    """Seed missing default settings rows into PostgreSQL."""
    result = await db.execute(select(AppSetting.key))
    existing = set(result.scalars().all())
    for key, val in DEFAULT_APP_SETTINGS.items():
        if key not in existing:
            db.add(AppSetting(key=key, value_json={"value": val}, updated_at=utcnow()))
    await db.flush()


async def update_settings(db: AsyncSession, patch: dict[str, Any]) -> dict[str, Any]:
    """Validate and persist updated settings keys."""
    if "score_weights" in patch:
        weights = patch["score_weights"]
        required_keys = {"skills", "responsibilities", "experience", "title"}
        if set(weights.keys()) != required_keys:
            raise ValueError(f"score_weights must contain exactly {sorted(required_keys)}")
        total = sum(float(v) for v in weights.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"score_weights must sum to 1.0 (got {total:.3f})")

    if "match_threshold" in patch:
        th = float(patch["match_threshold"])
        if not (0.0 <= th <= 100.0):
            raise ValueError("match_threshold must be between 0 and 100")

    if "monitoring_interval_seconds" in patch:
        interval = int(patch["monitoring_interval_seconds"])
        if interval < 60 or interval > 86400:
            raise ValueError("monitoring_interval_seconds must be between 60 and 86400")

    if "closure_confirmation_runs" in patch:
        runs = int(patch["closure_confirmation_runs"])
        if runs < 1 or runs > 20:
            raise ValueError("closure_confirmation_runs must be between 1 and 20")

    if "auto_pause_transient_failures" in patch:
        tf = int(patch["auto_pause_transient_failures"])
        if tf < 1 or tf > 20:
            raise ValueError("auto_pause_transient_failures must be between 1 and 20")

    if "job_retention_days" in patch:
        rd = int(patch["job_retention_days"])
        if rd < 1 or rd > 365:
            raise ValueError("job_retention_days must be between 1 and 365")

    if patch.get("clear_telegram_bot_token"):
        existing_tok = await db.get(AppSetting, TELEGRAM_BOT_TOKEN_KEY)
        if existing_tok is not None:
            await db.delete(existing_tok)
    elif "telegram_bot_token" in patch:
        raw_token = str(patch["telegram_bot_token"] or "").strip()
        if raw_token:
            enc = _encrypt_secret(raw_token)
            existing_tok = await db.get(AppSetting, TELEGRAM_BOT_TOKEN_KEY)
            if existing_tok is None:
                db.add(AppSetting(key=TELEGRAM_BOT_TOKEN_KEY, value_json={"value": enc}, updated_at=utcnow()))
            else:
                existing_tok.value_json = {"value": enc}
                existing_tok.updated_at = utcnow()

    if patch.get("clear_telegram_chat_id"):
        existing_chat = await db.get(AppSetting, TELEGRAM_CHAT_ID_KEY)
        if existing_chat is not None:
            await db.delete(existing_chat)
    elif "telegram_chat_id" in patch:
        raw_chat_id = str(patch["telegram_chat_id"] or "").strip()
        if raw_chat_id:
            existing_chat = await db.get(AppSetting, TELEGRAM_CHAT_ID_KEY)
            if existing_chat is None:
                db.add(AppSetting(key=TELEGRAM_CHAT_ID_KEY, value_json={"value": raw_chat_id}, updated_at=utcnow()))
            else:
                existing_chat.value_json = {"value": raw_chat_id}
                existing_chat.updated_at = utcnow()

    for key, val in patch.items():
        if key not in DEFAULT_APP_SETTINGS:
            continue
        existing = await db.get(AppSetting, key)
        if existing is None:
            db.add(AppSetting(key=key, value_json={"value": val}, updated_at=utcnow()))
        else:
            existing.value_json = {"value": val}
            existing.updated_at = utcnow()
    await db.flush()
    return await get_all_settings(db)
