"""Authentication, registration, password hashing, JWT cookies, and rate limiting."""

from __future__ import annotations

import logging
import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.auth import User
from app.models.base import utcnow

logger = logging.getLogger(__name__)
# In-memory fallback rate limiter for environments without Redis (e.g. unit tests).
_MEMORY_ATTEMPTS: dict[str, list[float]] = defaultdict(list)

USERNAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{2,31}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VALID_ROLES = ("admin", "user")


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: int, username: str, role: str = "user") -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "username": username, "role": role, "exp": expire}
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


async def authenticate_user(
    db: AsyncSession, identifier: str, password: str
) -> User | None:
    """Authenticate an active user by username or email (case-insensitive)."""
    ident = identifier.strip()
    if not ident:
        return None
    lowered = ident.lower()
    result = await db.execute(
        select(User).where(
            or_(
                func.lower(User.username) == lowered,
                func.lower(User.email) == lowered,
            )
        )
    )
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    user.last_login_at = utcnow()
    await db.flush()
    return user


# Backward-compatible alias
authenticate_admin = authenticate_user


async def register_user(
    db: AsyncSession,
    *,
    username: str,
    email: str,
    password: str,
    full_name: str | None = None,
) -> User:
    """Validate and register a new standard user (always role='user')."""
    clean_username = username.strip()
    clean_email = email.strip().lower()
    clean_name = (full_name or "").strip() or None

    if not USERNAME_RE.match(clean_username):
        raise ValueError(
            "Username must be 3-32 characters and start with a letter or number "
            "(letters, numbers, '.', '_', '-' allowed)."
        )
    if not EMAIL_RE.match(clean_email):
        raise ValueError("Please enter a valid email address.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")

    existing_username = (
        await db.execute(
            select(User.id).where(func.lower(User.username) == clean_username.lower())
        )
    ).scalar_one_or_none()
    if existing_username is not None:
        raise ValueError("That username is already taken.")

    existing_email = (
        await db.execute(
            select(User.id).where(func.lower(User.email) == clean_email)
        )
    ).scalar_one_or_none()
    if existing_email is not None:
        raise ValueError("An account with that email already exists.")

    user = User(
        username=clean_username,
        email=clean_email,
        full_name=clean_name,
        role="user",
        password_hash=hash_password(password),
        is_active=True,
        last_login_at=utcnow(),
    )
    db.add(user)
    await db.flush()
    return user


async def ensure_admin_user(
    db: AsyncSession,
    username: str,
    password: str,
    *,
    reset_password: bool = False,
    email: str | None = None,
) -> tuple[User, bool]:
    """Create or update an admin user. Returns (user, created)."""
    result = await db.execute(select(User).where(User.username == username.strip()))
    existing = result.scalar_one_or_none()
    if existing is not None:
        if existing.role != "admin":
            existing.role = "admin"
        if reset_password:
            existing.password_hash = hash_password(password)
            existing.is_active = True
        await db.flush()
        return existing, False
    user = User(
        username=username.strip(),
        email=email.strip().lower() if email else None,
        role="admin",
        password_hash=hash_password(password),
        is_active=True,
    )
    db.add(user)
    await db.flush()
    return user, True
