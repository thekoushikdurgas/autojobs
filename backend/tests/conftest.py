"""Shared pytest fixtures using an isolated async in-memory SQLite database."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["REDIS_URL"] = "redis://127.0.0.1:0/0"
os.environ["APP_ENV"] = "test"
os.environ["COOKIE_SECURE"] = "false"
os.environ["DEBUG"] = "true"

from app.database import get_db
from app.main import app
from app.models import Base
from app.services.auth_service import ensure_admin_user, reset_memory_rate_limiter
from app.services.cache import api_cache
from app.services.resume_service import ensure_default_resume
from app.services.settings_service import ensure_default_settings


@pytest_asyncio.fixture(autouse=True)
async def _clear_api_cache():
    api_cache.clear()
    yield
    api_cache.clear()


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        await ensure_default_settings(session)
        await ensure_default_resume(session)
        await session.commit()
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def api_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    reset_memory_rate_limiter()
    admin, _ = await ensure_admin_user(db_session, "admin", "SuperSecret123!")
    # Assign the seeded default resume to the test admin so per-user resume/match queries find it
    from sqlalchemy import update

    from app.models.matching import ResumeProfile

    await db_session.execute(
        update(ResumeProfile).where(ResumeProfile.owner_id.is_(None)).values(owner_id=admin.id)
    )
    await db_session.commit()

    async def _override_get_db():
        try:
            yield db_session
            await db_session.commit()
        except Exception:
            await db_session.rollback()
            raise

    # Auth/overview open short-lived sessions via AsyncSessionLocal (not Depends(get_db)).
    # Point that factory at the same in-memory test session so tables resolve.
    from contextlib import asynccontextmanager

    import app.database as database_module

    @asynccontextmanager
    async def _shared_session_factory():
        try:
            yield db_session
        finally:
            pass

    previous_factory = database_module.AsyncSessionLocal
    database_module.AsyncSessionLocal = _shared_session_factory  # type: ignore[assignment]

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        database_module.AsyncSessionLocal = previous_factory
        app.dependency_overrides.clear()
