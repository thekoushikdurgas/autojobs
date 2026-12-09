"""Async SQLAlchemy engine and session factory with Celery-safe pooling."""

from __future__ import annotations

import atexit
import os
import sys
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings

_is_celery = (
    bool(os.environ.get("CELERY_LOADER"))
    or "celery" in (sys.argv[0] or "").lower()
    or any("celery" in (arg or "").lower() for arg in sys.argv[1:3])
)


def _use_null_pool() -> bool:
    if _is_celery or settings.DATABASE_URL.startswith("sqlite"):
        return True
    flag = os.environ.get("DB_USE_NULL_POOL", "").lower()
    if flag in ("true", "1", "yes"):
        return True
    return False


def _build_engine_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {"echo": False}
    is_sqlite = settings.DATABASE_URL.startswith("sqlite")
    if not is_sqlite:
        connect_args: dict[str, Any] = {
            "timeout": float(max(15, settings.DB_POOL_TIMEOUT_SECONDS)),
            "server_settings": {
                "application_name": "autojobs-celery" if _is_celery else "autojobs-api",
                "idle_in_transaction_session_timeout": "60000",
            },
        }
        kwargs["connect_args"] = connect_args

    if _use_null_pool():
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_size"] = settings.DB_POOL_SIZE
        kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
        kwargs["pool_timeout"] = settings.DB_POOL_TIMEOUT_SECONDS
        kwargs["pool_pre_ping"] = True
        kwargs["pool_recycle"] = settings.DB_POOL_RECYCLE_SECONDS
    return kwargs


engine = create_async_engine(settings.DATABASE_URL, **_build_engine_kwargs())

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


def _dispose_engine_sync() -> None:
    try:
        engine.sync_engine.dispose()
    except Exception:
        pass


atexit.register(_dispose_engine_sync)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a transactional async DB session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
