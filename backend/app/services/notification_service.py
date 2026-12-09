"""Idempotent notification outbox and Telegram Bot API delivery service."""

from __future__ import annotations

import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.logging_config import redact_secrets
from app.models.base import utcnow
from app.models.job import JobEvent, JobPosting
from app.models.matching import JobMatch
from app.models.notification import NotificationLog, NotificationOutbox

logger = logging.getLogger(__name__)

MAX_DELIVERY_ATTEMPTS = 5
STALE_PROCESSING_MINUTES = 5


def format_display_timestamp(dt: datetime | None, tz_name: str = "Asia/Kolkata") -> str:
    """Format a UTC datetime in the configured administrator timezone (default IST)."""
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    try:
        tz = ZoneInfo(tz_name or "Asia/Kolkata")
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
    local_dt = dt.astimezone(tz)
    return local_dt.strftime("%d %b %Y, %I:%M %p %Z")


def format_telegram_message(payload: dict[str, Any], *, job_posting_id: int | None = None) -> str:
    """Render an HTML-formatted Telegram job alert containing all PRD-required fields."""
    score = float(payload.get("match_score", 0.0))
    tier = "HIGH PRIORITY" if score >= 80.0 else "GOOD MATCH"
    event_type = str(payload.get("event_type", "new")).upper()
    job_id = payload.get("job_id") if payload.get("job_id") is not None else job_posting_id
    company = html.escape(str(payload.get("company_name", "Unknown")))
    title = html.escape(str(payload.get("title", "Untitled Role")))
    locations = ", ".join(payload.get("locations") or []) or "Unknown"
    work_mode = str(payload.get("work_mode") or "unknown").capitalize()
    exp = html.escape(str(payload.get("experience_text") or "Not specified"))
    matched = ", ".join(payload.get("matched_skills") or []) or "None listed"
    missing = ", ".join(payload.get("missing_skills") or []) or "None"
    blockers = payload.get("mandatory_blockers") or []
    apply_url = str(payload.get("apply_url") or payload.get("job_url") or "")
    context_ts = html.escape(str(payload.get("context_date") or ""))

    lines = [
        f"<b>[{tier} · {score:.1f}%]</b> ({event_type})",
        f"<b>{company}</b> — {title}",
    ]
    if job_id is not None:
        lines.append(f"<b>Job ID:</b> <code>{html.escape(str(job_id))}</code>")
    lines.extend(
        [
            f"<b>Location:</b> {html.escape(locations)} ({html.escape(work_mode)})",
            f"<b>Experience:</b> {exp}",
            f"<b>Matched skills:</b> {html.escape(matched)}",
            f"<b>Missing/weak skills:</b> {html.escape(missing)}",
        ]
    )
    if blockers:
        lines.append(f"<b>Blockers:</b> {html.escape('; '.join(blockers))}")
    if context_ts:
        label = "Reposted" if event_type == "REPOST" else "First seen"
        lines.append(f"<b>{label}:</b> {context_ts}")
    if apply_url:
        lines.append(f'<a href="{html.escape(apply_url, quote=True)}">Apply / View Job</a>')
    if job_id is not None:
        safe_id = html.escape(str(job_id))
        lines.append(
            f"<i>Commands:</i> <code>/job {safe_id}</code> | <code>/tailor {safe_id}</code>"
        )
    return "\n".join(lines)


async def enqueue_job_notification_if_eligible(
    db: AsyncSession,
    *,
    job: JobPosting,
    event: JobEvent,
    match: JobMatch,
    owner_id: int | None = None,
    threshold: float = 65.0,
    notify_on_update: bool = False,
    display_timezone: str = "Asia/Kolkata",
    allow_material_update_transition: bool = True,
) -> NotificationOutbox | None:
    """Create an idempotent outbox row if all PRD FR-08/FR-09 criteria pass."""
    if job.location_eligibility != "eligible":
        return None
    if match.total_score < threshold:
        return None
    if event.event_type not in ("new", "repost"):
        if event.event_type == "update":
            if not notify_on_update:
                if not allow_material_update_transition:
                    return None
                # PRD FR-09: allow alert on material update if this posting has NEVER been notified yet for this user
                prior_stmt = select(NotificationOutbox.id).where(
                    NotificationOutbox.job_posting_id == job.id,
                    NotificationOutbox.status.in_(("pending", "processing", "sent")),
                )
                if owner_id is not None:
                    prior_stmt = prior_stmt.where(NotificationOutbox.owner_id == owner_id)
                prior_sent = await db.execute(prior_stmt.limit(1))
                if prior_sent.scalar_one_or_none() is not None:
                    return None
        else:
            return None

    idempotency_key = (
        f"telegram:user:{owner_id}:event:{event.id}"
        if owner_id is not None
        else f"telegram:event:{event.id}"
    )
    existing = await db.execute(
        select(NotificationOutbox).where(NotificationOutbox.idempotency_key == idempotency_key)
    )
    if existing.scalar_one_or_none() is not None:
        return None

    company_name = job.company.name if job.company is not None else f"Company #{job.company_id}"
    context_dt = event.created_at if event.event_type == "repost" else job.first_seen_at
    payload = {
        "job_id": job.id,
        "company_name": company_name,
        "title": job.title,
        "locations": job.locations_json,
        "work_mode": job.work_mode,
        "match_score": match.total_score,
        "matched_skills": match.matched_skills_json,
        "missing_skills": match.missing_skills_json,
        "mandatory_blockers": match.mandatory_blockers_json,
        "experience_text": job.experience_text,
        "apply_url": job.apply_url or job.job_url,
        "job_url": job.job_url,
        "event_type": event.event_type,
        "context_date": format_display_timestamp(context_dt, display_timezone),
    }
    outbox = NotificationOutbox(
        owner_id=owner_id,
        job_event_id=event.id,
        job_posting_id=job.id,
        channel="telegram",
        idempotency_key=idempotency_key,
        payload_json=payload,
        status="pending",
        attempt_count=0,
    )
    db.add(outbox)
    await db.flush()
    return outbox


def build_job_inline_keyboard(
    job_id: int | None,
    apply_url: str | None = None,
    *,
    include_details: bool = True,
    include_force_tailor: bool = False,
) -> dict[str, Any] | None:
    """Build Telegram inline_keyboard markup for one-tap Details, Tailor, and Apply actions."""
    if job_id is None:
        return None
    row1: list[dict[str, str]] = []
    if include_details:
        row1.append({"text": "Full Details", "callback_data": f"job:{job_id}"})
    row1.append({"text": "Tailor Resume", "callback_data": f"tailor:{job_id}"})
    if include_force_tailor:
        row1.append({"text": "Force Re-Tailor", "callback_data": f"tailor_force:{job_id}"})

    rows: list[list[dict[str, str]]] = [row1]
    clean_url = (apply_url or "").strip()
    if clean_url.startswith(("http://", "https://")):
        rows.append([{"text": "Apply / View Job", "url": clean_url}])
    return {"inline_keyboard": rows}


async def send_telegram_message(
    text: str,
    *,
    token: str | None = None,
    chat_id: str | None = None,
    reply_markup: dict[str, Any] | None = None,
    client: httpx.AsyncClient | None = None,
) -> tuple[bool, int | None, str | None, str | None]:
    """Send a message via Telegram Bot API. Returns (ok, http_status, message_id, error)."""
    resolved_token = (token if token is not None else (settings.TELEGRAM_BOT_TOKEN or "")).strip()
    resolved_chat_id = (
        chat_id if chat_id is not None else (settings.TELEGRAM_CHAT_ID or "")
    ).strip()
    if not resolved_token or not resolved_chat_id:
        return False, None, None, "Telegram bot token or chat ID is not configured"
    from app.services.settings_service import is_valid_telegram_bot_token

    if not is_valid_telegram_bot_token(resolved_token):
        return False, None, None, "Invalid Telegram bot token format"

    def _redact(raw: str) -> str:
        out = redact_secrets(raw)
        if resolved_token:
            out = out.replace(resolved_token, "[REDACTED_TG_TOKEN]")
        return out

    url = f"https://api.telegram.org/bot{resolved_token}/sendMessage"
    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=15.0)
    try:
        body: dict[str, Any] = {
            "chat_id": resolved_chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup:
            body["reply_markup"] = reply_markup
        resp = await active_client.post(url, json=body)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("ok"):
                msg_id = str((data.get("result") or {}).get("message_id") or "")
                return True, 200, msg_id or None, None
            err = _redact(str(data.get("description") or "Telegram returned ok=false"))
            return False, 200, None, err
        return False, resp.status_code, None, f"Telegram API HTTP {resp.status_code}"
    except Exception as exc:
        safe_err = _redact(f"{type(exc).__name__}: {exc}")
        return False, None, None, safe_err
    finally:
        if owns_client:
            await active_client.aclose()


async def send_telegram_document(
    file_path: str,
    *,
    filename: str | None = None,
    caption: str = "",
    content_type: str | None = None,
    token: str | None = None,
    chat_id: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> tuple[bool, int | None, str | None, str | None]:
    """Send a PDF/LaTeX/document file via Telegram Bot API sendDocument."""
    resolved_token = (token if token is not None else (settings.TELEGRAM_BOT_TOKEN or "")).strip()
    resolved_chat_id = (
        chat_id if chat_id is not None else (settings.TELEGRAM_CHAT_ID or "")
    ).strip()
    if not resolved_token or not resolved_chat_id:
        return False, None, None, "Telegram bot token or chat ID is not configured"
    from app.services.settings_service import is_valid_telegram_bot_token

    if not is_valid_telegram_bot_token(resolved_token):
        return False, None, None, "Invalid Telegram bot token format"

    url = f"https://api.telegram.org/bot{resolved_token}/sendDocument"
    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=30.0)
    try:
        with open(file_path, "rb") as fh:
            data = fh.read()
        resolved_name = filename or "resume.pdf"
        resolved_ct = content_type or (
            "application/x-tex" if resolved_name.lower().endswith(".tex") else "application/pdf"
        )
        files = {"document": (resolved_name, data, resolved_ct)}
        form: dict[str, str] = {"chat_id": resolved_chat_id, "parse_mode": "HTML"}
        if caption:
            form["caption"] = caption[:1000]
        resp = await active_client.post(url, data=form, files=files)
        if resp.status_code == 200:
            payload = resp.json()
            if payload.get("ok"):
                msg_id = str((payload.get("result") or {}).get("message_id") or "")
                return True, 200, msg_id or None, None
            return False, 200, None, redact_secrets(str(payload.get("description") or "ok=false"))
        return False, resp.status_code, None, f"Telegram API HTTP {resp.status_code}"
    except Exception as exc:
        safe = redact_secrets(f"{type(exc).__name__}: {exc}").replace(
            resolved_token, "[REDACTED_TG_TOKEN]"
        )
        return False, None, None, safe
    finally:
        if owns_client:
            await active_client.aclose()


async def deliver_tailored_run_to_telegram(
    db: AsyncSession,
    *,
    run_dir: str,
    candidate_name: str,
    company: str,
    title: str,
    job_posting_id: int | None = None,
    coverage_score: float | None = None,
    quality_score: float | None = None,
    match_score: float | None = None,
    source_url: str | None = None,
    force_deliver: bool = False,
    user_id: int | None = None,
) -> dict[str, bool]:
    """If enabled in settings (or force_deliver=True), send the finished tailored resume PDF and LaTeX (.tex) to Telegram."""
    import re
    from pathlib import Path

    from app.services.settings_service import get_all_settings, get_telegram_credentials

    app_cfg = await get_all_settings(db, user_id=user_id)
    if not force_deliver and not bool(app_cfg.get("notify_on_tailoring_complete", True)):
        return {"pdf_sent": False, "tex_sent": False}

    tg_token, tg_chat_id = await get_telegram_credentials(db, user_id=user_id)
    if not tg_token or not tg_chat_id:
        return {"pdf_sent": False, "tex_sent": False}

    def _clean_part(val: str) -> str:
        s = re.sub(r"[^A-Za-z0-9]+", "_", (val or "").strip()).strip("_")
        return s[:40] or "Resume"

    base_name = f"{_clean_part(candidate_name)}_{_clean_part(company)}_{_clean_part(title)}"
    rdir = Path(run_dir)
    clean_pdf = rdir / "resume.clean.pdf"
    clean_tex = rdir / "resume.clean.tex"

    metrics: list[str] = []
    if match_score is not None:
        metrics.append(f"Match: {float(match_score):.1f}%")
    if coverage_score is not None:
        metrics.append(f"Coverage: {float(coverage_score):.1f}%")
    if quality_score is not None:
        metrics.append(f"Quality: {float(quality_score):.0f}")

    caption = (
        f"<b>Tailored Resume Ready</b>\n"
        f"<b>{html.escape(company or 'Company')}</b> — {html.escape(title or 'Role')}"
    )
    if job_posting_id is not None:
        caption += f"\n<b>Job ID:</b> <code>{job_posting_id}</code>"
    if metrics:
        caption += "\n" + " | ".join(metrics)
    if source_url:
        caption += f'\n<a href="{html.escape(source_url, quote=True)}">Apply / View Job</a>'

    pdf_sent = False
    tex_sent = False
    async with httpx.AsyncClient(timeout=30.0) as client:
        if clean_pdf.exists():
            ok, http_status, msg_id, err = await send_telegram_document(
                str(clean_pdf),
                filename=f"{base_name}.pdf",
                caption=caption,
                content_type="application/pdf",
                token=tg_token,
                chat_id=tg_chat_id,
                client=client,
            )
            pdf_sent = ok
            db.add(
                NotificationLog(
                    owner_id=user_id,
                    outbox_id=None,
                    job_posting_id=job_posting_id,
                    channel="telegram",
                    status="sent" if ok else "failed",
                    http_status=http_status,
                    external_message_id=msg_id,
                    error_message=err,
                    sent_at=utcnow(),
                )
            )
            if not ok:
                logger.warning("[Telegram] Tailored PDF delivery failed: %s", err)

        if clean_tex.exists():
            tex_caption = (
                f"<b>Tailored Resume LaTeX (.tex)</b>\n"
                f"<b>{html.escape(company or 'Company')}</b> — {html.escape(title or 'Role')}"
            )
            if job_posting_id is not None:
                tex_caption += f"\n<b>Job ID:</b> <code>{job_posting_id}</code>"
            ok, http_status, msg_id, err = await send_telegram_document(
                str(clean_tex),
                filename=f"{base_name}.tex",
                caption=tex_caption if pdf_sent else caption,
                content_type="application/x-tex",
                token=tg_token,
                chat_id=tg_chat_id,
                client=client,
            )
            tex_sent = ok
            db.add(
                NotificationLog(
                    owner_id=user_id,
                    outbox_id=None,
                    job_posting_id=job_posting_id,
                    channel="telegram",
                    status="sent" if ok else "failed",
                    http_status=http_status,
                    external_message_id=msg_id,
                    error_message=err,
                    sent_at=utcnow(),
                )
            )
            if not ok:
                logger.warning("[Telegram] Tailored LaTeX delivery failed: %s", err)

    return {"pdf_sent": pdf_sent, "tex_sent": tex_sent}


async def deliver_outbox_item(
    db: AsyncSession,
    outbox_id: int,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Attempt delivery of a single outbox row with row-level lock, idempotency, and retry backoff."""
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    stmt = select(NotificationOutbox).where(NotificationOutbox.id == outbox_id)
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    res = await db.execute(stmt)
    outbox = res.scalar_one_or_none()
    if outbox is None:
        # Either missing or currently locked by another worker on PostgreSQL
        exists = await db.get(NotificationOutbox, outbox_id)
        return {"status": "locked" if exists is not None else "missing"}

    if outbox.status == "sent":
        return {"status": "already_sent", "outbox_id": outbox.id}

    now = utcnow()
    stale_cutoff = now - timedelta(minutes=STALE_PROCESSING_MINUTES)
    if outbox.status == "processing" and outbox.updated_at is not None:
        updated = outbox.updated_at
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if updated > stale_cutoff:
            return {"status": "in_progress", "outbox_id": outbox.id}

    outbox.status = "processing"
    outbox.attempt_count += 1
    outbox.updated_at = now
    await db.flush()

    text = format_telegram_message(outbox.payload_json, job_posting_id=outbox.job_posting_id)
    resolved_job_id = outbox.payload_json.get("job_id") or outbox.job_posting_id
    apply_url = str(
        outbox.payload_json.get("apply_url") or outbox.payload_json.get("job_url") or ""
    )
    reply_markup = build_job_inline_keyboard(resolved_job_id, apply_url)
    from app.services.settings_service import get_telegram_credentials

    tg_token, tg_chat_id = await get_telegram_credentials(db, user_id=outbox.owner_id)
    ok, http_status, ext_msg_id, raw_error = await send_telegram_message(
        text, token=tg_token, chat_id=tg_chat_id, reply_markup=reply_markup, client=client
    )
    safe_error = redact_secrets(raw_error) if raw_error else None

    log_entry = NotificationLog(
        owner_id=outbox.owner_id,
        outbox_id=outbox.id,
        job_posting_id=outbox.job_posting_id,
        channel=outbox.channel,
        status="sent" if ok else "failed",
        http_status=http_status,
        external_message_id=ext_msg_id,
        error_message=safe_error,
        sent_at=utcnow(),
    )
    db.add(log_entry)

    if ok:
        outbox.status = "sent"
        outbox.last_error = None
        outbox.next_retry_at = None
        outbox.updated_at = utcnow()
        await db.flush()
        return {"status": "sent", "message_id": ext_msg_id}

    outbox.last_error = safe_error
    outbox.updated_at = utcnow()
    if outbox.attempt_count >= MAX_DELIVERY_ATTEMPTS:
        outbox.status = "dead"
        outbox.next_retry_at = None
    else:
        backoff_seconds = min(3600, (2**outbox.attempt_count) * 30)
        outbox.status = "failed"
        outbox.next_retry_at = utcnow() + timedelta(seconds=backoff_seconds)
    await db.flush()
    return {"status": outbox.status, "error": safe_error}


async def find_due_outbox_ids(db: AsyncSession, limit: int = 50) -> list[int]:
    """Return pending, retryable, or stale-processing outbox IDs ready for delivery."""
    now = utcnow()
    stale_cutoff = now - timedelta(minutes=STALE_PROCESSING_MINUTES)
    res = await db.execute(
        select(NotificationOutbox.id)
        .where(
            or_(
                NotificationOutbox.status == "pending",
                and_(
                    NotificationOutbox.status == "failed",
                    or_(
                        NotificationOutbox.next_retry_at.is_(None),
                        NotificationOutbox.next_retry_at <= now,
                    ),
                ),
                and_(
                    NotificationOutbox.status == "processing",
                    NotificationOutbox.updated_at <= stale_cutoff,
                ),
            )
        )
        .order_by(NotificationOutbox.created_at.asc())
        .limit(limit)
    )
    return list(res.scalars().all())
