"""Application configuration with environment validation and secret protection."""

from __future__ import annotations

import os
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_SECRET = "change-me-in-production-use-at-least-32-random-chars"


def _is_running_in_docker() -> bool:
    return os.path.exists("/.dockerenv") or os.environ.get("RUNNING_IN_DOCKER", "").lower() in (
        "true",
        "1",
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "AutoJobs"
    APP_ENV: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Auth & Security
    SECRET_KEY: str = _DEFAULT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    SESSION_COOKIE_NAME: str = "autojobs_session"
    COOKIE_SECURE: bool = False
    COOKIE_DOMAIN: str = ""
    CORS_ORIGINS: str = "http://localhost:3000"
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_WINDOW_SECONDS: int = 900  # 15 minutes

    # Admin bootstrap (used only by CLI seed-admin)
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = ""

    # PostgreSQL
    DATABASE_URL: str = "postgresql+asyncpg://postgres:autojobs_dev_pass@db:5432/autojobs"
    SYNC_DATABASE_URL: str = "postgresql://postgres:autojobs_dev_pass@db:5432/autojobs"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 10
    # Local→EC2 WAN often needs >30s to open overflow sockets under load.
    DB_POOL_TIMEOUT_SECONDS: int = 45
    DB_POOL_RECYCLE_SECONDS: int = 180
    # Must exceed slowest legitimate cold query (overview/jobs/email on WAN).
    DB_IDLE_SESSION_TIMEOUT_MS: int = 300000

    # Redis / Celery
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/2"

    # Telegram Bot (server secret only; never returned by API or logged)
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # Monitoring & HTTP defaults
    DEFAULT_MONITORING_INTERVAL_SECONDS: int = 300
    HTTP_TIMEOUT_SECONDS: int = 20
    SCRAPER_USER_AGENT: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    MAX_IMPORT_BYTES: int = 10 * 1024 * 1024  # 10 MB

    # Career Discovery & Source Health Revalidation
    CAREER_DISCOVERY_REVALIDATE_DAYS: int = 14
    SOURCE_HEALTH_CHECK_INTERVAL_HOURS: int = 24
    DISCOVERY_BATCH_SIZE: int = 20

    # ResumeForge (tailoring artifacts, LaTeX, per-run git history, default LLM)
    FORGE_DATA_DIR: str = "data/forge"
    FORGE_DEFAULT_MODEL: str = "qwen2.5:7b"

    # OpenSearch Contacts & Companies Directory (secrets via env only)
    OPEN_SEARCH_CONNECTION: str = ""
    OPEN_SEARCH_HOST: str = ""
    OPEN_SEARCH_PORT: int = 9200
    OPEN_SEARCH_USERNAME: str = ""
    OPEN_SEARCH_PASSWORD: str = ""
    OPEN_SEARCH_SSL: bool = True
    OPEN_SEARCH_AUTH: bool = True
    OPEN_SEARCH_SSL_SKIP_VERIFY: bool = True

    # RevAuto contact directory (secrets via env only — never commit real keys)
    REVAUTO_API_KEY: str = ""
    REVAUTO_BASE_URL: str = "https://revauto.ai"

    # AI Ark contact directory (secrets via env only — never commit real keys)
    # Prefer AI_ARK_API_KEYS for multiple tokens (comma/newline). Also reads
    # AI_ARK_API_KEY and AI_ARK_API_KEY_2..AI_ARK_API_KEY_5.
    AI_ARK_API_KEY: str = ""
    AI_ARK_API_KEYS: str = ""
    AI_ARK_API_KEY_2: str = ""
    AI_ARK_API_KEY_3: str = ""
    AI_ARK_API_KEY_4: str = ""
    AI_ARK_API_KEY_5: str = ""
    AI_ARK_BASE_URL: str = "https://api.ai-ark.com/api/developer-portal"

    def model_post_init(self, __context: Any) -> None:
        super().model_post_init(__context)
        keep_docker = os.environ.get("KEEP_DOCKER_HOSTNAMES", "").lower() in ("true", "1")
        if not _is_running_in_docker() and not keep_docker:
            for attr in ("DATABASE_URL", "SYNC_DATABASE_URL"):
                val = getattr(self, attr, "")
                if "@db:" in val:
                    setattr(self, attr, val.replace("@db:", "@localhost:"))
                elif "@db/" in val:
                    setattr(self, attr, val.replace("@db/", "@localhost/"))

            redis_host_port = os.environ.get("REDIS_HOST_PORT", "16379")
            for attr in ("REDIS_URL", "CELERY_BROKER_URL", "CELERY_RESULT_BACKEND"):
                val = getattr(self, attr, "")
                if "://redis:6379/" in val:
                    val = val.replace("://redis:6379/", f"://localhost:{redis_host_port}/")
                elif "://redis:" in val:
                    val = val.replace("://redis:", "://localhost:")
                elif "://redis/" in val:
                    val = val.replace("://redis/", f"://localhost:{redis_host_port}/")
                setattr(self, attr, val)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip() and o.strip() != "*"]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() in ("prod", "production")


settings = Settings()


def assert_secure_secret_key() -> None:
    """Fail fast in production if SECRET_KEY is default or too short."""
    if not settings.is_production:
        return
    if settings.SECRET_KEY == _DEFAULT_SECRET or len(settings.SECRET_KEY) < 32:
        raise RuntimeError(
            "Refusing to start in production with weak or default SECRET_KEY (need >=32 chars)."
        )
