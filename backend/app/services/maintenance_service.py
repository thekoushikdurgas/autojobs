"""Maintenance services: smart auto-pause of failing companies and 30-day job purging."""

from __future__ import annotations

import logging
import re
from datetime import timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.job import JobEvent, JobPosting

logger = logging.getLogger(__name__)

BACKOFF_STREAK_STEP = 5
MAX_BACKOFF_MULTIPLIER = 64
MIN_POLL_INTERVAL_SEC = 30
MAX_EFFECTIVE_INTERVAL_SEC = 86400  # 24 hours


def get_source_base_interval_seconds(
    config_json: dict | None,
    global_default_sec: int = 300,
) -> int:
    """Resolve a company source's individual base scrape interval.

    Uses ``config_json["poll_interval_seconds"]`` when configured on the source,
    falling back to the global ``monitoring_interval_seconds`` setting.
    """
    raw = (config_json or {}).get("poll_interval_seconds")
    if raw is not None:
        try:
            return min(MAX_EFFECTIVE_INTERVAL_SEC, max(MIN_POLL_INTERVAL_SEC, int(raw)))
        except (TypeError, ValueError):
            pass
    return min(
        MAX_EFFECTIVE_INTERVAL_SEC, max(MIN_POLL_INTERVAL_SEC, int(global_default_sec or 300))
    )


def compute_effective_interval_seconds(
    base_interval_sec: int,
    config_json: dict | None,
    consecutive_failures: int = 0,
) -> int:
    """Compute per-source scrape interval with individual base + adaptive exponential backoff.

    Every 5 consecutive unproductive runs (0 jobs discovered, failed, or 429 rate-limited)
    doubles the company's polling interval (1x -> 2x -> 4x -> 8x -> ... up to 64x / 24h max).
    Once jobs are discovered again, the streak resets to 0 (1x individual base interval).
    """
    base = get_source_base_interval_seconds(config_json, base_interval_sec)
    backoff = (config_json or {}).get("_adaptive_backoff")
    streak = int(backoff.get("unproductive_streak", 0)) if isinstance(backoff, dict) else 0
    step_power = max(0, streak) // BACKOFF_STREAK_STEP
    multiplier = min(MAX_BACKOFF_MULTIPLIER, 2**step_power)
    effective = min(MAX_EFFECTIVE_INTERVAL_SEC, base * multiplier)
    if consecutive_failures > 0 and multiplier == 1:
        # Short failure jitter before hitting the 5-run doubling threshold
        extra = min(3600, (2 ** min(consecutive_failures, 6)) * 30)
        effective = min(MAX_EFFECTIVE_INTERVAL_SEC, effective + extra)
    return effective


def reset_adaptive_backoff(
    config_json: dict | None,
    *,
    base_interval_sec: int = 300,
    reason: str = "reset_manual",
) -> dict:
    """Return a new config_json copy with _adaptive_backoff reset to initial 1x state."""
    cfg = dict(config_json or {})
    base = get_source_base_interval_seconds(cfg, base_interval_sec)
    cfg["_adaptive_backoff"] = {
        "unproductive_streak": 0,
        "multiplier": 1,
        "base_interval_seconds": base,
        "effective_interval_seconds": base,
        "reason": reason,
    }
    return cfg


def update_adaptive_backoff(
    config_json: dict | None,
    *,
    jobs_discovered: int,
    failed: bool,
    rate_limited: bool = False,
    base_interval_sec: int = 300,
) -> dict:
    """Return a new config_json copy with updated _adaptive_backoff metadata."""
    cfg = dict(config_json or {})
    prev = cfg.get("_adaptive_backoff")
    prev_streak = int(prev.get("unproductive_streak", 0)) if isinstance(prev, dict) else 0
    base = get_source_base_interval_seconds(cfg, base_interval_sec)

    if not failed and jobs_discovered > 0:
        # Jobs discovered again -> reset interval back to initial state (1x)
        cfg["_adaptive_backoff"] = {
            "unproductive_streak": 0,
            "multiplier": 1,
            "base_interval_seconds": base,
            "effective_interval_seconds": base,
            "reason": "reset_jobs_found",
        }
        return cfg

    next_streak = prev_streak + 1
    multiplier = min(MAX_BACKOFF_MULTIPLIER, 2 ** (next_streak // BACKOFF_STREAK_STEP))
    effective = min(MAX_EFFECTIVE_INTERVAL_SEC, base * multiplier)
    reason = "rate_limited_429" if rate_limited else ("failed" if failed else "zero_jobs")
    cfg["_adaptive_backoff"] = {
        "unproductive_streak": next_streak,
        "multiplier": multiplier,
        "base_interval_seconds": base,
        "effective_interval_seconds": effective,
        "reason": reason,
    }
    return cfg


_HARD_ERROR_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(400|401|403|404|405|406|410|422|451|522|526)\b"),
    re.compile(
        r"bad request|forbidden|not found|method not allowed|not acceptable|gone|unauthorized|unprocessable",
        re.IGNORECASE,
    ),
    re.compile(r"TooManyRedirects|too many redirects|\b307\b|\b308\b", re.IGNORECASE),
    re.compile(
        r"name or service not known|getaddrinfo|nodename nor servname|no address associated with hostname|errno -5|errno -2",
        re.IGNORECASE,
    ),
    re.compile(
        r"certificate_verify_failed|tlsv1_unrecognized_name|sslv3_alert_handshake_failure|sslerror|ssl:",
        re.IGNORECASE,
    ),
    re.compile(r"UnsafeURLError", re.IGNORECASE),
)

_GENERIC_UNVERIFIED_HARD_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"ConnectTimeout|ReadTimeout|TimeoutError|ConnectError|ReadError|All connection attempts failed|RemoteProtocolError|HTTP (500|502|503|504)",
        re.IGNORECASE,
    ),
)


def is_hard_source_error(error_message: str | None) -> bool:
    """Return True if an error indicates a permanent/hard failure (400/403/404/410/422/DNS/SSL)."""
    if not error_message:
        return False
    return any(p.search(error_message) for p in _HARD_ERROR_PATTERNS)


def should_auto_pause_source(
    error_message: str | None,
    consecutive_failures: int,
    *,
    auto_pause_on_hard_error: bool = True,
    transient_failure_threshold: int = 3,
    source_type: str = "",
    never_succeeded: bool = False,
) -> tuple[bool, str | None]:
    """Determine if a source should be auto-paused and return (should_pause, reason)."""
    hard_match = is_hard_source_error(error_message)
    result: tuple[bool, str | None]
    if error_message and ("429" in error_message or "too many requests" in error_message.lower()):
        # Rate-limited structured ATS sources should back off exponentially rather than pause.
        # Unverified generic_html pages that repeatedly 429 are WAF bot-blocks and should pause after threshold.
        if (
            auto_pause_on_hard_error
            and source_type == "generic_html"
            and never_succeeded
            and consecutive_failures >= max(3, int(transient_failure_threshold))
        ):
            result = (True, "unverified_generic_html_waf_429")
        else:
            result = (False, None)
    elif auto_pause_on_hard_error and hard_match:
        result = (True, "hard_error")
    elif (
        auto_pause_on_hard_error
        and source_type == "generic_html"
        and never_succeeded
        and error_message
        and any(p.search(error_message) for p in _GENERIC_UNVERIFIED_HARD_PATTERNS)
    ):
        result = (True, "unverified_generic_html_error")
    elif consecutive_failures >= max(1, int(transient_failure_threshold)):
        result = (True, f"consecutive_failures>={transient_failure_threshold}")
    else:
        result = (False, None)
    return result


async def auto_pause_failing_companies(
    db: AsyncSession,
    *,
    auto_pause_on_hard_error: bool = True,
    transient_failure_threshold: int = 3,
) -> dict[str, int]:
    """Sweep active sources with errors and pause those meeting the auto-pause policy."""
    rows = (
        (
            await db.execute(
                select(CompanySource)
                .join(Company, CompanySource.company_id == Company.id)
                .options(selectinload(CompanySource.company).selectinload(Company.sources))
                .where(
                    CompanySource.is_enabled.is_(True),
                    CompanySource.consecutive_failures > 0,
                )
            )
        )
        .scalars()
        .all()
    )

    paused_sources = 0
    paused_companies = 0
    hard_paused = 0
    transient_paused = 0

    for src in rows:
        should_pause, reason = should_auto_pause_source(
            src.last_error,
            src.consecutive_failures or 0,
            auto_pause_on_hard_error=auto_pause_on_hard_error,
            transient_failure_threshold=transient_failure_threshold,
            source_type=src.source_type,
            never_succeeded=(src.last_success_at is None),
        )
        if not should_pause:
            continue

        src.is_enabled = False
        paused_sources += 1
        if reason == "hard_error":
            hard_paused += 1
        else:
            transient_paused += 1
            cfg = dict(src.config_json or {})
            backoff = dict(cfg.get("_adaptive_backoff") or {}) if isinstance(cfg.get("_adaptive_backoff"), dict) else {}
            backoff["paused_reason"] = reason
            backoff["paused_at"] = utcnow().isoformat()
            cfg["_adaptive_backoff"] = backoff
            src.config_json = cfg

        company = src.company
        if company is not None and company.is_enabled:
            if not any(s.is_enabled for s in company.sources):
                company.is_enabled = False
                paused_companies += 1

    await db.flush()
    return {
        "paused_sources": paused_sources,
        "paused_companies": paused_companies,
        "hard_error_paused": hard_paused,
        "transient_paused": transient_paused,
    }


async def purge_expired_jobs(
    db: AsyncSession,
    *,
    retention_days: int = 30,
    batch_size: int = 500,
) -> int:
    """Delete inactive JobPosting rows older than `retention_days` in safe batches.

    Age is evaluated as COALESCE(source_published_at, first_seen_at) < now() - retention_days,
    and only inactive rows with `status != 'open'` are deleted.
    Cascades cleanly to job_snapshots, job_events, job_matches, and notification_outbox
    while notification_logs.job_posting_id is safely set to NULL.
    """
    days = max(1, int(retention_days))
    cutoff = utcnow() - timedelta(days=days)
    age_expr = func.coalesce(JobPosting.source_published_at, JobPosting.first_seen_at)

    total_deleted = 0
    while True:
        id_rows = (
            (
                await db.execute(
                    select(JobPosting.id)
                    .where(age_expr < cutoff, JobPosting.status != "open")
                    .order_by(JobPosting.id)
                    .limit(batch_size)
                )
            )
            .scalars()
            .all()
        )
        if not id_rows:
            break
        await db.execute(delete(JobPosting).where(JobPosting.id.in_(id_rows)))
        await db.flush()
        total_deleted += len(id_rows)

    return total_deleted


async def auto_close_stale_open_jobs(
    db: AsyncSession,
    *,
    stale_days: int = 30,
    batch_size: int = 500,
) -> int:
    """Close open JobPosting rows not seen in > `stale_days` (e.g. paused/0-job sources)."""
    days = max(1, int(stale_days))
    now = utcnow()
    cutoff = now - timedelta(days=days)
    total_closed = 0

    while True:
        stale_rows = list(
            (
                await db.execute(
                    select(JobPosting)
                    .where(
                        JobPosting.status == "open",
                        JobPosting.last_seen_at < cutoff,
                    )
                    .order_by(JobPosting.id)
                    .limit(batch_size)
                )
            )
            .scalars()
            .all()
        )
        if not stale_rows:
            break
        for job in stale_rows:
            job.status = "closed"
            job.closed_at = now
            db.add(
                JobEvent(
                    job_posting_id=job.id,
                    event_type="close",
                    details_json={"reason": f"stale_not_seen_{days}d"},
                    created_at=now,
                )
            )
        await db.flush()
        total_closed += len(stale_rows)
        if len(stale_rows) < batch_size:
            break

    return total_closed


async def reprobe_transient_paused_sources(
    db: AsyncSession,
    *,
    cooldown_hours: int = 6,
    limit: int = 5,
) -> list[int]:
    """Half-open circuit breaker: re-enable a few transient-paused sources after cooldown."""
    now = utcnow()
    cutoff = now - timedelta(hours=max(1, int(cooldown_hours)))
    rows = list(
        (
            await db.execute(
                select(CompanySource)
                .options(selectinload(CompanySource.company))
                .where(
                    CompanySource.is_enabled.is_(False),
                    CompanySource.consecutive_failures > 0,
                )
                .order_by(CompanySource.last_attempt_at.asc().nullsfirst())
            )
        )
        .scalars()
        .all()
    )

    reopened_ids: list[int] = []
    for src in rows:
        if len(reopened_ids) >= limit:
            break
        if is_hard_source_error(src.last_error):
            continue
        if src.last_attempt_at is not None:
            attempt_dt = (
                src.last_attempt_at
                if src.last_attempt_at.tzinfo is not None
                else src.last_attempt_at.replace(tzinfo=timezone.utc)
            )
            if attempt_dt > cutoff:
                continue
        cfg = dict(src.config_json or {})
        backoff = dict(cfg.get("_adaptive_backoff") or {}) if isinstance(cfg.get("_adaptive_backoff"), dict) else {}
        if backoff.get("paused_reason") == "hard_error":
            continue
        backoff["reason"] = "half_open_reprobe"
        backoff.pop("paused_at", None)
        cfg["_adaptive_backoff"] = backoff
        src.config_json = cfg
        src.is_enabled = True
        src.consecutive_failures = 0
        if src.company is not None and not src.company.is_enabled:
            src.company.is_enabled = True
        reopened_ids.append(src.id)

    if reopened_ids:
        await db.flush()
    return reopened_ids
