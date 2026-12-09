"""Application settings service split between global system settings (app_settings) and per-user settings (user_settings)."""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings as env_settings
from app.models.base import utcnow
from app.models.monitoring import AppSetting, UserSetting

TELEGRAM_BOT_TOKEN_KEY = "telegram_bot_token_enc"
TELEGRAM_CHAT_ID_KEY = "telegram_chat_id"
_TELEGRAM_TOKEN_RE = re.compile(r"^\d+:[A-Za-z0-9_-]{8,}$")


def is_valid_telegram_bot_token(token: str | None) -> bool:
    """Return True when token matches Telegram's '<bot_id>:<secret>' format."""
    return bool(token and _TELEGRAM_TOKEN_RE.match(token.strip()))

SYSTEM_SETTING_KEYS = frozenset(
    {
        "monitoring_interval_seconds",
        "location_policy",
        "closure_confirmation_runs",
        "telegram_bot_commands_enabled",
        "auto_pause_on_hard_error",
        "auto_pause_transient_failures",
        "job_retention_days",
    }
)

USER_SETTING_KEYS = frozenset(
    {
        "match_threshold",
        "score_weights",
        "notify_on_material_update",
        "notify_on_tailoring_complete",
        "display_timezone",
        "auto_tailor_enabled",
        "auto_tailor_min_score",
        "auto_tailor_daily_limit",
        "auto_tailor_skip_on_blockers",
    }
)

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


async def _get_setting_row(
    db: AsyncSession, key: str, user_id: int | None = None
) -> AppSetting | UserSetting | None:
    if user_id is not None:
        return await db.get(UserSetting, (user_id, key))
    return await db.get(AppSetting, key)


async def _upsert_user_setting(db: AsyncSession, user_id: int, key: str, value: Any) -> None:
    existing = await db.get(UserSetting, (user_id, key))
    if existing is None:
        db.add(
            UserSetting(user_id=user_id, key=key, value_json={"value": value}, updated_at=utcnow())
        )
    else:
        existing.value_json = {"value": value}
        existing.updated_at = utcnow()


async def _upsert_app_setting(db: AsyncSession, key: str, value: Any) -> None:
    existing = await db.get(AppSetting, key)
    if existing is None:
        db.add(AppSetting(key=key, value_json={"value": value}, updated_at=utcnow()))
    else:
        existing.value_json = {"value": value}
        existing.updated_at = utcnow()


async def get_telegram_credentials(
    db: AsyncSession, *, user_id: int | None = None
) -> tuple[str, str]:
    """Resolve (bot_token, chat_id) for a user (falling back to global/env only when user_id is None)."""
    if user_id is not None:
        token_row = await db.get(UserSetting, (user_id, TELEGRAM_BOT_TOKEN_KEY))
        chat_row = await db.get(UserSetting, (user_id, TELEGRAM_CHAT_ID_KEY))
        user_token = _decrypt_secret((token_row.value_json or {}).get("value")) if token_row else ""
        user_chat = str((chat_row.value_json or {}).get("value") or "").strip() if chat_row else ""
        if user_token or user_chat:
            # Allow a user to supply their own chat_id while reusing instance bot token if unset
            fallback_token = (env_settings.TELEGRAM_BOT_TOKEN or "").strip()
            if not user_token:
                global_tok_row = await db.get(AppSetting, TELEGRAM_BOT_TOKEN_KEY)
                global_tok = (
                    _decrypt_secret((global_tok_row.value_json or {}).get("value"))
                    if global_tok_row
                    else ""
                )
                fallback_token = global_tok or fallback_token
            return (user_token or fallback_token), user_chat
        return "", ""

    token_row = await db.get(AppSetting, TELEGRAM_BOT_TOKEN_KEY)
    chat_row = await db.get(AppSetting, TELEGRAM_CHAT_ID_KEY)

    db_token = _decrypt_secret((token_row.value_json or {}).get("value")) if token_row else ""
    db_chat_id = str((chat_row.value_json or {}).get("value") or "").strip() if chat_row else ""

    token = db_token or (env_settings.TELEGRAM_BOT_TOKEN or "").strip()
    chat_id = db_chat_id or (env_settings.TELEGRAM_CHAT_ID or "").strip()
    return token, chat_id


async def get_telegram_config_status(
    db: AsyncSession, *, user_id: int | None = None
) -> dict[str, Any]:
    """Return Telegram configuration status without ever exposing the raw bot token."""
    if user_id is not None:
        token_row = await db.get(UserSetting, (user_id, TELEGRAM_BOT_TOKEN_KEY))
        chat_row = await db.get(UserSetting, (user_id, TELEGRAM_CHAT_ID_KEY))
        db_token = _decrypt_secret((token_row.value_json or {}).get("value")) if token_row else ""
        db_chat_id = str((chat_row.value_json or {}).get("value") or "").strip() if chat_row else ""
        return {
            "telegram_token_configured": bool(db_token),
            "telegram_chat_id_configured": bool(db_chat_id),
            "telegram_token_source": "ui" if db_token else "none",
            "telegram_chat_id_source": "ui" if db_chat_id else "none",
            "telegram_chat_id": db_chat_id,
        }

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


async def find_user_id_by_telegram_chat_id(db: AsyncSession, chat_id: str) -> int | None:
    """Resolve a Telegram chat_id to the owning user_id (if configured in user_settings)."""
    clean = str(chat_id or "").strip()
    if not clean:
        return None
    res = await db.execute(select(UserSetting).where(UserSetting.key == TELEGRAM_CHAT_ID_KEY))
    for row in res.scalars().all():
        val = str((row.value_json or {}).get("value") or "").strip()
        if val == clean:
            return int(row.user_id)
    return None


async def list_configured_telegram_bot_targets(db: AsyncSession) -> list[dict[str, Any]]:
    """Return all distinct Telegram bot tokens + authorized chat_ids across global/env and per-user settings."""
    by_token: dict[str, dict[str, Any]] = {}

    def _register(token: str, chat_id: str, owner_id: int | None) -> None:
        tok = (token or "").strip()
        cid = (chat_id or "").strip()
        if not tok or not cid:
            return
        entry = by_token.setdefault(
            tok, {"token": tok, "allowed_chat_ids": set(), "chat_owners": {}}
        )
        entry["allowed_chat_ids"].add(cid)
        if owner_id is not None and cid not in entry["chat_owners"]:
            entry["chat_owners"][cid] = owner_id

    # 1. Global / env credentials
    global_tok, global_chat = await get_telegram_credentials(db, user_id=None)
    if global_tok and global_chat:
        _register(global_tok, global_chat, None)

    # 2. Per-user credentials saved via Settings UI (user_settings)
    user_rows = (
        (
            await db.execute(
                select(UserSetting).where(
                    UserSetting.key.in_((TELEGRAM_BOT_TOKEN_KEY, TELEGRAM_CHAT_ID_KEY))
                )
            )
        )
        .scalars()
        .all()
    )
    per_user: dict[int, dict[str, str]] = {}
    for row in user_rows:
        bucket = per_user.setdefault(int(row.user_id), {})
        raw_val = (row.value_json or {}).get("value")
        if row.key == TELEGRAM_BOT_TOKEN_KEY:
            bucket["token"] = _decrypt_secret(raw_val)
        elif row.key == TELEGRAM_CHAT_ID_KEY:
            bucket["chat_id"] = str(raw_val or "").strip()

    for uid, creds in per_user.items():
        tok = creds.get("token") or global_tok
        cid = creds.get("chat_id") or ""
        if tok and cid:
            _register(tok, cid, uid)

    return list(by_token.values())


async def get_all_settings(db: AsyncSession, *, user_id: int | None = None) -> dict[str, Any]:
    """Return merged default + system + per-user application settings."""
    sys_res = await db.execute(select(AppSetting))
    sys_rows = {row.key: row.value_json for row in sys_res.scalars().all()}

    user_rows: dict[str, dict[str, Any]] = {}
    if user_id is not None:
        u_res = await db.execute(select(UserSetting).where(UserSetting.user_id == user_id))
        user_rows = {row.key: row.value_json for row in u_res.scalars().all()}

    merged: dict[str, Any] = {}
    for key, default_val in DEFAULT_APP_SETTINGS.items():
        if user_id is not None and key in USER_SETTING_KEYS:
            if key in user_rows and "value" in user_rows[key]:
                merged[key] = user_rows[key]["value"]
            else:
                merged[key] = default_val
        elif key in sys_rows and "value" in sys_rows[key]:
            merged[key] = sys_rows[key]["value"]
        else:
            merged[key] = default_val

    merged["telegram"] = await get_telegram_config_status(db, user_id=user_id)
    return merged


async def ensure_default_settings(db: AsyncSession) -> None:
    """Seed missing default settings rows into PostgreSQL."""
    result = await db.execute(select(AppSetting.key))
    existing = set(result.scalars().all())
    for key, val in DEFAULT_APP_SETTINGS.items():
        if key not in existing:
            db.add(AppSetting(key=key, value_json={"value": val}, updated_at=utcnow()))
    await db.flush()


async def update_settings(
    db: AsyncSession,
    patch: dict[str, Any],
    *,
    user_id: int | None = None,
    is_admin: bool = True,
) -> dict[str, Any]:
    """Validate and persist updated settings keys (enforcing admin-only for system keys)."""
    if not is_admin:
        forbidden = sorted(k for k in patch.keys() if k in SYSTEM_SETTING_KEYS)
        if forbidden:
            raise PermissionError(
                f"Administrator access required to update system settings: {', '.join(forbidden)}"
            )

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

    # Telegram token
    if patch.get("clear_telegram_bot_token"):
        existing_tok = await _get_setting_row(db, TELEGRAM_BOT_TOKEN_KEY, user_id)
        if existing_tok is not None:
            await db.delete(existing_tok)
    elif "telegram_bot_token" in patch:
        raw_token = str(patch["telegram_bot_token"] or "").strip()
        if raw_token:
            if not is_valid_telegram_bot_token(raw_token):
                raise ValueError(
                    "Invalid Telegram bot token format (expected '<bot_id>:<secret>')"
                )
            enc = _encrypt_secret(raw_token)
            if user_id is not None:
                await _upsert_user_setting(db, user_id, TELEGRAM_BOT_TOKEN_KEY, enc)
            else:
                await _upsert_app_setting(db, TELEGRAM_BOT_TOKEN_KEY, enc)

    # Telegram chat_id
    if patch.get("clear_telegram_chat_id"):
        existing_chat = await _get_setting_row(db, TELEGRAM_CHAT_ID_KEY, user_id)
        if existing_chat is not None:
            await db.delete(existing_chat)
    elif "telegram_chat_id" in patch:
        raw_chat_id = str(patch["telegram_chat_id"] or "").strip()
        if raw_chat_id:
            if user_id is not None:
                await _upsert_user_setting(db, user_id, TELEGRAM_CHAT_ID_KEY, raw_chat_id)
            else:
                await _upsert_app_setting(db, TELEGRAM_CHAT_ID_KEY, raw_chat_id)

    for key, val in patch.items():
        if key not in DEFAULT_APP_SETTINGS:
            continue
        if key in USER_SETTING_KEYS and user_id is not None:
            await _upsert_user_setting(db, user_id, key, val)
        else:
            await _upsert_app_setting(db, key, val)

    await db.flush()
    return await get_all_settings(db, user_id=user_id)
