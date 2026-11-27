"""Authentication, password hashing, JWT cookies, and login rate limiting."""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.auth import AdminUser
from app.models.base import utcnow

logger = logging.getLogger(__name__)

# In-memory fallback rate limiter for environments without Redis (e.g. unit tests).
_MEMORY_ATTEMPTS: dict[str, list[float]] = defaultdict(list)


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: int, username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "username": username, "exp": expire}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, str] | None:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        if not payload.get("sub"):
            return None
        return payload
    except JWTError:
        return None


def _get_redis_client():
    try:
        import redis

        client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
        client.ping()
        return client
    except Exception:
        return None


def check_login_rate_limit(key: str) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds)."""
    window = settings.LOGIN_WINDOW_SECONDS
    max_attempts = settings.LOGIN_MAX_ATTEMPTS

    client = _get_redis_client()
    if client is not None:
        redis_key = f"autojobs:login_fail:{key}"
        try:
            count = int(client.get(redis_key) or 0)
            if count >= max_attempts:
                ttl = int(client.ttl(redis_key) or window)
                return False, max(1, ttl)
            return True, 0
        except Exception:
            pass

    now = time.monotonic()
    recent = [ts for ts in _MEMORY_ATTEMPTS[key] if now - ts < window]
    _MEMORY_ATTEMPTS[key] = recent
    if len(recent) >= max_attempts:
        retry_after = int(window - (now - recent[0]))
        return False, max(1, retry_after)
    return True, 0


def record_login_failure(key: str) -> None:
    window = settings.LOGIN_WINDOW_SECONDS
    client = _get_redis_client()
    if client is not None:
        redis_key = f"autojobs:login_fail:{key}"
        try:
            pipe = client.pipeline()
            pipe.incr(redis_key)
            pipe.expire(redis_key, window)
            pipe.execute()
            return
        except Exception:
            pass
    _MEMORY_ATTEMPTS[key].append(time.monotonic())


def clear_login_failures(key: str) -> None:
    client = _get_redis_client()
    if client is not None:
        try:
            client.delete(f"autojobs:login_fail:{key}")
        except Exception:
            pass
    _MEMORY_ATTEMPTS.pop(key, None)


def reset_memory_rate_limiter() -> None:
    _MEMORY_ATTEMPTS.clear()


async def authenticate_admin(
    db: AsyncSession, username: str, password: str
) -> AdminUser | None:
    result = await db.execute(
        select(AdminUser).where(AdminUser.username == username.strip())
    )
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    user.last_login_at = utcnow()
    await db.flush()
    return user


async def ensure_admin_user(
    db: AsyncSession,
    username: str,
    password: str,
    *,
    reset_password: bool = False,
) -> tuple[AdminUser, bool]:
    """Create or update the single admin user. Returns (user, created)."""
    result = await db.execute(select(AdminUser).where(AdminUser.username == username.strip()))
    existing = result.scalar_one_or_none()
    if existing is not None:
        if reset_password:
            existing.password_hash = hash_password(password)
            existing.is_active = True
            await db.flush()
        return existing, False
    user = AdminUser(
        username=username.strip(),
        password_hash=hash_password(password),
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return user, True
