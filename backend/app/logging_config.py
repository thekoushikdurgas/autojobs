"""Structured logging with automatic secret redaction."""

from __future__ import annotations

import logging
import re
import sys

from app.config import settings

_TELEGRAM_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]{20,}")


def redact_secrets(text: str | None) -> str:
    """Strip Telegram bot tokens and SECRET_KEY from any log or persisted error string."""
    if not text:
        return ""
    redacted = _TELEGRAM_TOKEN_RE.sub("bot[REDACTED]", str(text))
    if settings.TELEGRAM_BOT_TOKEN:
        redacted = redacted.replace(settings.TELEGRAM_BOT_TOKEN, "[REDACTED_TG_TOKEN]")
    if settings.SECRET_KEY and len(settings.SECRET_KEY) >= 8:
        redacted = redacted.replace(settings.SECRET_KEY, "[REDACTED_SECRET]")
    return redacted


class SecretRedactionFilter(logging.Filter):
    """Redact bot tokens and SECRET_KEY from log records before emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = redact_secrets(msg)
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def configure_logging(level: str | None = None) -> None:
    """Configure root logging for API and Celery processes."""
    log_level = (level or settings.LOG_LEVEL or "INFO").upper()
    root = logging.getLogger()
    root.setLevel(log_level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    handler.addFilter(SecretRedactionFilter())

    root.handlers.clear()
    root.addHandler(handler)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
