"""AutoJobs v1 FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.companies import router as companies_router
from app.api.forge import router as forge_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.monitoring import router as monitoring_router
from app.api.notifications import router as notifications_router
from app.api.public import router as public_router
from app.api.resume import router as resume_router
from app.api.settings import router as settings_router
from app.api.users import router as users_router
from app.config import assert_secure_secret_key, settings
from app.database import AsyncSessionLocal, engine
from app.logging_config import configure_logging
from app.mail.api import router as mail_router
from app.models import Base
from app.outreach.api import router as outreach_router
from app.services.auth_service import decode_access_token
from app.services.cache import api_cache
from app.services.settings_service import ensure_default_settings

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    assert_secure_secret_key()
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with AsyncSessionLocal() as db:
            await ensure_default_settings(db)
            await db.commit()
        logger.info("[Startup] AutoJobs API ready (env=%s)", settings.APP_ENV)
    except Exception:
        logger.exception("[Startup] Database initialization failed")
    yield
    await engine.dispose()
    logger.info("[Shutdown] Database engine disposed")


app = FastAPI(
    title=f"{settings.APP_NAME} API",
    version="1.0.0",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-AutoJobs-Refresh"],
)

_UNCACHED_SUFFIXES = ("/progress", "/pdf", "/tex", "/diff", "/download")
_DOMAIN_TTL: dict[str, float] = {
    "public": 120.0,
    "companies": 300.0,
    "settings": 60.0,
    "users": 60.0,
    "resume": 45.0,
    "monitoring": 45.0,
    "jobs": 45.0,
    "notifications": 45.0,
    "forge": 45.0,
    "outreach": 45.0,
    "email": 45.0,
    "auth": 45.0,
}


def _extract_user_scope(request: Request) -> str | None:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()
    if not token:
        return None
    payload = decode_access_token(token)
    if payload is None or "sub" not in payload:
        return None
    return str(payload["sub"])


@app.middleware("http")
async def http_response_cache_middleware(request: Request, call_next) -> Response:
    path = request.url.path
    if not path.startswith("/api/v1/") or path.startswith("/api/v1/health"):
        return await call_next(request)

    parts = path.removeprefix("/api/v1/").split("/", 1)
    domain = parts[0]

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        response = await call_next(request)
        if response.status_code < 400:
            api_cache.invalidate_prefix(f"http:{domain}:")
            if domain in ("companies", "jobs", "resume", "settings", "notifications"):
                api_cache.invalidate_prefix("http:monitoring:")
            if domain in ("companies", "jobs"):
                api_cache.invalidate_prefix("http:public:")
            if domain in ("auth", "users"):
                api_cache.invalidate_prefix("http:auth:")
                api_cache.invalidate_prefix("http:users:")
            if domain == "email":
                api_cache.invalidate_prefix("http:outreach:")
        return response

    if request.method != "GET" or path.endswith(_UNCACHED_SUFFIXES):
        return await call_next(request)

    ttl = _DOMAIN_TTL.get(domain)
    if ttl is None:
        return await call_next(request)

    user_scope = _extract_user_scope(request)
    if user_scope is None:
        return await call_next(request)

    # Only intentional refresh bypasses server HTTP cache. Do NOT treat browser
    # Cache-Control: no-cache (from fetch cache:"no-store") as a bypass — that
    # forced every Overview GET onto the cold WAN DB path and exhausted the pool.
    bypass = request.headers.get("x-autojobs-refresh", "").lower() in ("1", "true") or (
        request.query_params.get("refresh") in ("1", "true")
    )
    cache_key = f"http:{domain}:{user_scope}:{path}?{request.url.query}"

    if not bypass:
        cached = api_cache.get(cache_key)
        if isinstance(cached, bytes):
            return Response(
                content=cached,
                status_code=200,
                media_type="application/json",
                headers={"X-Cache": "HIT"},
            )

    async def _load_and_buffer() -> tuple[int, bytes, dict[str, str], str]:
        response = await call_next(request)
        media = response.headers.get("content-type") or ""
        body = b"".join([chunk async for chunk in response.body_iterator])
        headers = dict(response.headers)
        headers.pop("content-length", None)
        return response.status_code, body, headers, media

    if bypass:
        # Force-refresh must not join a non-bypass in-flight loader.
        status_code, body, headers, media = await _load_and_buffer()
    else:
        # Single-flight per cache key so Overview stampedes share one cold DB load.
        status_code, body, headers, media = await api_cache.get_or_load(
            f"inflight:{cache_key}",
            0.0,  # do not persist inflight wrapper; we set the real key below
            _load_and_buffer,
        )

    if status_code == 200 and "application/json" in media:
        if not bypass:
            api_cache.set(cache_key, body, ttl=ttl)
        headers = {**headers, "X-Cache": "MISS" if not bypass else "BYPASS"}
        return Response(
            content=body,
            status_code=200,
            media_type="application/json",
            headers=headers,
        )
    return Response(content=body, status_code=status_code, media_type=media or None, headers=headers)

def _timeout_503(request: Request, exc: BaseException) -> Response:
    return Response(
        content='{"detail":"Database temporarily unavailable, please retry"}',
        status_code=503,
        media_type="application/json",
        headers={"Retry-After": "2"},
    )


@app.exception_handler(TimeoutError)
async def builtin_timeout_handler(request: Request, exc: TimeoutError) -> Response:
    """Map asyncpg connect timeouts to a retryable 503."""
    return _timeout_503(request, exc)


try:
    from sqlalchemy.exc import InterfaceError as SAInterfaceError
    from sqlalchemy.exc import OperationalError as SAOperationalError
    from sqlalchemy.exc import TimeoutError as SATimeoutError
except ImportError:  # pragma: no cover
    SAInterfaceError = None  # type: ignore[misc, assignment]
    SAOperationalError = None  # type: ignore[misc, assignment]
    SATimeoutError = None  # type: ignore[misc, assignment]

if SATimeoutError is not None:

    @app.exception_handler(SATimeoutError)
    async def sa_timeout_handler(request: Request, exc: BaseException) -> Response:
        """Map SQLAlchemy QueuePool checkout timeouts to a retryable 503."""
        return _timeout_503(request, exc)


def _is_transient_db_disconnect(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(
        token in msg
        for token in (
            "connection is closed",
            "connectiondoesnotexist",
            "server closed the connection",
            "connection was closed",
            "broken pipe",
            "could not connect",
        )
    )


if SAInterfaceError is not None:

    @app.exception_handler(SAInterfaceError)
    async def sa_interface_handler(request: Request, exc: BaseException) -> Response:
        """Stale pooled sockets after long WAN queries → retryable 503."""
        return _timeout_503(request, exc)


if SAOperationalError is not None:

    @app.exception_handler(SAOperationalError)
    async def sa_operational_handler(request: Request, exc: BaseException) -> Response:
        """Only map disconnect-class OperationalErrors; others stay as 500 JSON."""
        if _is_transient_db_disconnect(exc):
            return _timeout_503(request, exc)
        logger.exception("Database OperationalError on %s", request.url.path)
        return Response(
            content='{"detail":"Database error"}',
            status_code=500,
            media_type="application/json",
        )


app.include_router(health_router)
app.include_router(public_router)
app.include_router(auth_router)
app.include_router(companies_router)
app.include_router(jobs_router)
app.include_router(resume_router)
app.include_router(monitoring_router)
app.include_router(notifications_router)
app.include_router(settings_router)
app.include_router(forge_router)
app.include_router(users_router)
app.include_router(mail_router)
app.include_router(outreach_router)
