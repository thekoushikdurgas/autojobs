"""AutoJobs v1 FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.companies import router as companies_router
from app.api.forge import router as forge_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.monitoring import router as monitoring_router
from app.api.notifications import router as notifications_router
from app.api.resume import router as resume_router
from app.api.settings import router as settings_router
from app.api.users import router as users_router
from app.config import assert_secure_secret_key, settings
from app.database import AsyncSessionLocal, engine
from app.logging_config import configure_logging
from app.mail.api import router as mail_router
from app.models import Base
from app.outreach.api import router as outreach_router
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
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(health_router)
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
