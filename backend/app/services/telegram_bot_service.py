"""Interactive Telegram bot command polling and handler service."""

from __future__ import annotations

import html
import logging
import re
from typing import Any

import httpx
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.logging_config import redact_secrets
from app.models.base import utcnow
from app.models.company import Company
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.models.monitoring import AppSetting
from app.models.notification import NotificationOutbox, TelegramCommandLog
from app.services.notification_service import (
    build_job_inline_keyboard,
    format_display_timestamp,
    send_telegram_message,
)
from app.services.settings_service import (
    find_user_id_by_telegram_chat_id,
    get_all_settings,
    list_configured_telegram_bot_targets,
)

logger = logging.getLogger(__name__)

TELEGRAM_LAST_UPDATE_ID_KEY = "telegram_last_update_id"
TELEGRAM_MAX_MESSAGE_CHARS = 3900

TELEGRAM_BOT_COMMANDS: list[dict[str, str]] = [
    {
        "command": "/latest",
        "syntax": "/latest [count]",
        "description": "Show the latest open eligible jobs with Job IDs and match scores.",
        "example": "/latest 10",
    },
    {
        "command": "/search",
        "syntax": "/search <keyword>",
        "description": "Search open jobs by role title or company name.",
        "example": "/search machine learning",
    },
    {
        "command": "/job",
        "syntax": "/job <id>  (or just #<id>)",
        "description": "Fetch full job details, skills breakdown, and quick action buttons.",
        "example": "/job 42",
    },
    {
        "command": "/tailor",
        "syntax": "/tailor <id> [force]",
        "description": "Tailor your resume for a job and send the PDF + LaTeX (.tex) to Telegram.",
        "example": "/tailor 42",
    },
    {
        "command": "/status",
        "syntax": "/status",
        "description": "Show live monitoring health, open/eligible jobs, tailoring runs, and outbox queue.",
        "example": "/status",
    },
    {
        "command": "/help",
        "syntax": "/help",
        "description": "List all interactive Telegram bot commands and usage tips.",
        "example": "/help",
    },
]


def parse_telegram_command(raw_text: str) -> tuple[str, list[str]]:
    """Parse an incoming Telegram message into (command, args).

    Supports:
    - /start, /help
    - /latest [count]
    - /job <id>
    - /tailor <id> [force]
    - Plain numeric job ID (e.g. "42" or "#42") -> ("job", ["42"])
    """
    text = (raw_text or "").strip()
    if not text:
        return "", []

    # Plain numeric job ID shortcut (e.g. "123" or "#123")
    if re.fullmatch(r"#?\d+", text):
        return "job", [text.lstrip("#")]

    parts = text.split()
    first = parts[0]
    if not first.startswith("/"):
        return "", []

    # Strip leading '/' and optional '@bot_username'
    cmd = first[1:].split("@", 1)[0].strip().lower()
    args = [p.strip() for p in parts[1:] if p.strip()]
    return cmd, args


def _chunk_text(text: str, max_len: int = TELEGRAM_MAX_MESSAGE_CHARS) -> list[str]:
    """Split a long message into Telegram-safe chunks on newline boundaries."""
    if len(text) <= max_len:
        return [text]
    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_len:
        split_at = remaining.rfind("\n", 0, max_len)
        if split_at <= 0:
            split_at = max_len
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks


def _format_help_message() -> str:
    return (
        "<b>AutoJobs Bot Commands</b>\n"
        "• <code>/latest</code> or <code>/latest 10</code> — Latest open eligible jobs with Job IDs\n"
        "• <code>/search &lt;query&gt;</code> — Search open jobs by title or company\n"
        "• <code>/job &lt;id&gt;</code> (or just send <code>&lt;id&gt;</code>) — Full job details &amp; match breakdown\n"
        "• <code>/tailor &lt;id&gt;</code> — Tailor resume for a job and send PDF + LaTeX (.tex)\n"
        "• <code>/tailor &lt;id&gt; force</code> — Force a fresh tailoring run even if one already exists\n"
        "• <code>/status</code> — Live monitoring, jobs, and tailoring summary\n"
        "• <code>/help</code> — Show this help message"
    )


async def _handle_status(db: AsyncSession) -> list[str]:
    active_companies = int(
        (
            await db.execute(select(func.count(Company.id)).where(Company.is_enabled.is_(True)))
        ).scalar()
        or 0
    )
    open_jobs = int(
        (
            await db.execute(select(func.count(JobPosting.id)).where(JobPosting.status == "open"))
        ).scalar()
        or 0
    )
    eligible_jobs = int(
        (
            await db.execute(
                select(func.count(JobPosting.id)).where(
                    JobPosting.status == "open",
                    JobPosting.location_eligibility == "eligible",
                )
            )
        ).scalar()
        or 0
    )
    tailor_completed = int(
        (
            await db.execute(
                select(func.count(TailoringRunModel.id)).where(
                    TailoringRunModel.run_status == "completed"
                )
            )
        ).scalar()
        or 0
    )
    tailor_running = int(
        (
            await db.execute(
                select(func.count(TailoringRunModel.id)).where(
                    TailoringRunModel.run_status == "running"
                )
            )
        ).scalar()
        or 0
    )
    outbox_pending = int(
        (
            await db.execute(
                select(func.count(NotificationOutbox.id)).where(
                    NotificationOutbox.status.in_(("pending", "failed"))
                )
            )
        ).scalar()
        or 0
    )
    return [
        "<b>AutoJobs System Status</b>\n"
        f"• <b>Active companies:</b> {active_companies}\n"
        f"• <b>Open jobs:</b> {open_jobs} ({eligible_jobs} eligible)\n"
        f"• <b>Tailored resumes:</b> {tailor_completed} completed, {tailor_running} running\n"
        f"• <b>Notification queue:</b> {outbox_pending} pending/retrying\n"
        "<i>Tip:</i> Use <code>/latest</code> or <code>/search &lt;keyword&gt;</code> to browse jobs."
    ]


async def _handle_search(
    db: AsyncSession,
    args: list[str],
    *,
    display_timezone: str,
) -> list[str]:
    query = " ".join(args).strip()
    if not query:
        return [
            "Usage: <code>/search &lt;keyword&gt;</code> (example: <code>/search machine learning</code>)"
        ]

    pattern = f"%{query}%"
    res = await db.execute(
        select(JobPosting)
        .join(Company, JobPosting.company_id == Company.id)
        .options(selectinload(JobPosting.company))
        .where(
            JobPosting.status == "open",
            or_(
                JobPosting.title.ilike(pattern),
                Company.name.ilike(pattern),
            ),
        )
        .order_by(desc(JobPosting.first_seen_at), desc(JobPosting.id))
        .limit(5)
    )
    jobs = list(res.scalars().all())
    if not jobs:
        return [f"No open jobs matched <code>{html.escape(query)}</code>."]

    lines = [f'<b>Search results for "{html.escape(query)}" ({len(jobs)})</b>', ""]
    for idx, job in enumerate(jobs, start=1):
        match_score = (
            await db.execute(
                select(JobMatch.total_score)
                .where(JobMatch.job_posting_id == job.id)
                .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
                .limit(1)
            )
        ).scalar_one_or_none()
        company = html.escape(job.company.name if job.company else f"Company #{job.company_id}")
        title = html.escape(job.title or "Untitled Role")
        locs = html.escape(", ".join((job.locations_json or [])[:2]) or "Unknown")
        score_txt = f"{float(match_score):.1f}%" if match_score is not None else "N/A"
        seen_txt = html.escape(format_display_timestamp(job.first_seen_at, display_timezone))
        lines.append(
            f"{idx}. <b>{company}</b> — {title}\n"
            f"   <b>Job ID:</b> <code>{job.id}</code> | <b>Match:</b> {score_txt} | {locs}\n"
            f"   <i>Seen:</i> {seen_txt}\n"
            f"   <code>/job {job.id}</code> | <code>/tailor {job.id}</code>"
        )
    return _chunk_text("\n".join(lines))


async def _handle_latest(
    db: AsyncSession,
    args: list[str],
    *,
    display_timezone: str,
) -> list[str]:
    count = 5
    if args:
        try:
            count = max(1, min(10, int(args[0])))
        except ValueError:
            count = 5

    res = await db.execute(
        select(JobPosting)
        .options(selectinload(JobPosting.company))
        .where(
            JobPosting.status == "open",
            JobPosting.location_eligibility == "eligible",
        )
        .order_by(desc(JobPosting.first_seen_at), desc(JobPosting.id))
        .limit(count)
    )
    jobs = list(res.scalars().all())
    if not jobs:
        return ["No open eligible jobs found yet."]

    lines = [f"<b>Latest {len(jobs)} Open Eligible Jobs</b>", ""]
    for idx, job in enumerate(jobs, start=1):
        match_score = (
            await db.execute(
                select(JobMatch.total_score)
                .where(JobMatch.job_posting_id == job.id)
                .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
                .limit(1)
            )
        ).scalar_one_or_none()

        company = html.escape(job.company.name if job.company else f"Company #{job.company_id}")
        title = html.escape(job.title or "Untitled Role")
        locs = html.escape(", ".join((job.locations_json or [])[:2]) or "Unknown")
        score_txt = f"{float(match_score):.1f}%" if match_score is not None else "N/A"
        seen_txt = html.escape(format_display_timestamp(job.first_seen_at, display_timezone))

        lines.append(
            f"{idx}. <b>{company}</b> — {title}\n"
            f"   <b>Job ID:</b> <code>{job.id}</code> | <b>Match:</b> {score_txt} | {locs}\n"
            f"   <i>Seen:</i> {seen_txt}\n"
            f"   <code>/job {job.id}</code> | <code>/tailor {job.id}</code>"
        )
    return _chunk_text("\n".join(lines))


async def _handle_job_detail(
    db: AsyncSession,
    job_id: int,
    *,
    display_timezone: str,
) -> tuple[list[str], dict[str, Any] | None]:
    res = await db.execute(
        select(JobPosting).options(selectinload(JobPosting.company)).where(JobPosting.id == job_id)
    )
    job = res.scalar_one_or_none()
    if job is None:
        return [f"Job ID <code>{job_id}</code> was not found."], None

    match = (
        await db.execute(
            select(JobMatch)
            .where(JobMatch.job_posting_id == job.id)
            .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
            .limit(1)
        )
    ).scalar_one_or_none()

    latest_run = (
        await db.execute(
            select(TailoringRunModel)
            .where(TailoringRunModel.job_posting_id == job.id)
            .order_by(desc(TailoringRunModel.started_at))
            .limit(1)
        )
    ).scalar_one_or_none()

    company = html.escape(job.company.name if job.company else f"Company #{job.company_id}")
    title = html.escape(job.title or "Untitled Role")
    locations = html.escape(", ".join(job.locations_json or []) or "Unknown")
    work_mode = html.escape((job.work_mode or "unknown").capitalize())
    exp = html.escape(job.experience_text or "Not specified")
    status_txt = html.escape((job.status or "open").upper())
    eligibility = html.escape(job.location_eligibility or "unknown")
    first_seen = html.escape(format_display_timestamp(job.first_seen_at, display_timezone))
    apply_url = job.apply_url or job.job_url or ""

    lines = [
        f"<b>Job Details — ID <code>{job.id}</code></b>",
        f"<b>{company}</b> — {title}",
        f"<b>Status:</b> {status_txt} | <b>Eligibility:</b> {eligibility}",
        f"<b>Location:</b> {locations} ({work_mode})",
        f"<b>Experience:</b> {exp}",
        f"<b>First seen:</b> {first_seen}",
    ]

    if match is not None:
        lines.append(
            f"<b>Match Score:</b> {match.total_score:.1f}% "
            f"(Skills {match.skills_score:.0f} | Resp {match.responsibilities_score:.0f} | "
            f"Exp {match.experience_score:.0f} | Title {match.title_score:.0f})"
        )
        matched_skills = ", ".join(match.matched_skills_json or []) or "None"
        missing_skills = ", ".join(match.missing_skills_json or []) or "None"
        lines.append(f"<b>Matched skills:</b> {html.escape(matched_skills)}")
        lines.append(f"<b>Missing/weak skills:</b> {html.escape(missing_skills)}")
        if match.mandatory_blockers_json:
            lines.append(
                f"<b>Blockers:</b> {html.escape('; '.join(match.mandatory_blockers_json))}"
            )
    else:
        lines.append("<b>Match Score:</b> Not scored yet")

    if latest_run is not None:
        cov = (
            f"{latest_run.coverage_score:.1f}%" if latest_run.coverage_score is not None else "N/A"
        )
        lines.append(
            f"<b>Tailoring:</b> {html.escape(latest_run.run_status)} "
            f"(Coverage: {cov}, PDF ready: {'Yes' if latest_run.pdf_ready else 'No'})"
        )
    else:
        lines.append("<b>Tailoring:</b> Not run yet")

    if apply_url:
        lines.append(f'<a href="{html.escape(apply_url, quote=True)}">Apply / View Job</a>')

    lines.append(f"<i>Run tailoring:</i> <code>/tailor {job.id}</code>")

    header_msg = "\n".join(lines)
    messages = _chunk_text(header_msg)

    desc_clean = (job.description or "").strip()
    if desc_clean:
        # Cap total description sent to Telegram at 6000 chars (at most 2 follow-up messages)
        truncated = False
        if len(desc_clean) > 6000:
            desc_clean = desc_clean[:6000].rstrip() + "..."
            truncated = True
        desc_block = (
            f"<b>Job Description (ID <code>{job.id}</code>):</b>\n{html.escape(desc_clean)}"
        )
        if truncated:
            desc_block += "\n<i>(Truncated for Telegram)</i>"
        messages.extend(_chunk_text(desc_block))

    markup = build_job_inline_keyboard(
        job.id,
        apply_url,
        include_details=False,
        include_force_tailor=(latest_run is not None),
    )
    return messages, markup


async def _handle_tailor(
    db: AsyncSession,
    job_id: int,
    *,
    owner_id: int | None = None,
    force_new: bool = False,
) -> list[str]:
    res = await db.execute(
        select(JobPosting).options(selectinload(JobPosting.company)).where(JobPosting.id == job_id)
    )
    job = res.scalar_one_or_none()
    if job is None:
        return [f"Job ID <code>{job_id}</code> was not found."]

    prof_stmt = select(VerifiedCareerProfileModel.id)
    if owner_id is not None:
        prof_stmt = prof_stmt.where(VerifiedCareerProfileModel.owner_id == owner_id)
    prof_res = await db.execute(
        prof_stmt.order_by(
            desc(VerifiedCareerProfileModel.is_active),
            desc(VerifiedCareerProfileModel.updated_at),
        ).limit(1)
    )
    if prof_res.scalar_one_or_none() is None:
        return [
            f"Cannot tailor resume for Job ID <code>{job_id}</code>: "
            "no active Resume Profile found. Upload your resume in the dashboard first."
        ]

    from app.workers.forge_tasks import tailor_job_posting

    tailor_job_posting.delay(
        job.id,
        owner_id=owner_id,
        trigger_source="telegram",
        force_new=force_new,
    )

    company = html.escape(job.company.name if job.company else f"Company #{job.company_id}")
    title = html.escape(job.title or "Untitled Role")
    mode_note = " (fresh run)" if force_new else ""
    return [
        f"<b>Tailoring started{mode_note}</b>\n"
        f"<b>Job ID:</b> <code>{job.id}</code>\n"
        f"<b>{company}</b> — {title}\n"
        "I will send the tailored resume PDF &amp; LaTeX (.tex) here as soon as it finishes."
    ]


async def handle_telegram_command(
    db: AsyncSession,
    text: str,
    *,
    token: str,
    chat_id: str,
    owner_id: int | None = None,
    display_timezone: str = "Asia/Kolkata",
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Parse and execute a single authorized Telegram command and send reply message(s)."""
    cmd, args = parse_telegram_command(text)
    if not cmd:
        return {"handled": False, "command": None}

    replies: list[str]
    reply_markup: dict[str, Any] | None = None
    is_unknown = False
    if cmd in ("start", "help"):
        replies = [_format_help_message()]
    elif cmd == "status":
        replies = await _handle_status(db)
    elif cmd == "search":
        replies = await _handle_search(db, args, display_timezone=display_timezone)
    elif cmd == "latest":
        replies = await _handle_latest(db, args, display_timezone=display_timezone)
    elif cmd == "job":
        if not args or not re.fullmatch(r"#?\d+", args[0]):
            replies = ["Usage: <code>/job &lt;job_id&gt;</code> (example: <code>/job 42</code>)"]
        else:
            replies, reply_markup = await _handle_job_detail(
                db, int(args[0].lstrip("#")), display_timezone=display_timezone
            )
    elif cmd == "tailor":
        if not args or not re.fullmatch(r"#?\d+", args[0]):
            replies = [
                "Usage: <code>/tailor &lt;job_id&gt;</code> or <code>/tailor &lt;job_id&gt; force</code>"
            ]
        else:
            job_id = int(args[0].lstrip("#"))
            force_new = any(a.lower() in ("force", "new", "fresh") for a in args[1:])
            replies = await _handle_tailor(db, job_id, owner_id=owner_id, force_new=force_new)
    else:
        is_unknown = True
        replies = [f"Unknown command <code>/{html.escape(cmd)}</code>.\n\n{_format_help_message()}"]

    sent_count = 0
    last_err: str | None = None
    for idx, msg in enumerate(replies):
        msg_markup = reply_markup if idx == 0 else None
        ok, _, _, err = await send_telegram_message(
            msg, token=token, chat_id=chat_id, reply_markup=msg_markup, client=client
        )
        if ok:
            sent_count += 1
        else:
            last_err = err
            logger.warning("[TelegramBot] Failed sending reply for /%s: %s", cmd, err)

    preview_raw = re.sub(r"<[^>]+>", " ", replies[0] if replies else "")
    preview_clean = " ".join(preview_raw.split())[:300] or None
    cmd_status = "failed" if (replies and sent_count == 0) else ("unknown" if is_unknown else "ok")
    db.add(
        TelegramCommandLog(
            owner_id=owner_id,
            chat_id=str(chat_id),
            command=f"/{cmd}",
            raw_text=(text or "")[:500],
            status=cmd_status,
            replies_sent=sent_count,
            response_preview=preview_clean,
            error_message=last_err[:500] if last_err else None,
            created_at=utcnow(),
        )
    )
    await db.flush()

    return {"handled": True, "command": cmd, "replies_sent": sent_count}


def _update_id_key(token: str, *, multi_target: bool) -> str:
    if not multi_target:
        return TELEGRAM_LAST_UPDATE_ID_KEY
    import hashlib

    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]
    return f"{TELEGRAM_LAST_UPDATE_ID_KEY}:{digest}"


async def _get_last_update_id(db: AsyncSession, key: str = TELEGRAM_LAST_UPDATE_ID_KEY) -> int:
    row = await db.get(AppSetting, key)
    if row is None or not isinstance(row.value_json, dict):
        return 0
    try:
        return int(row.value_json.get("value") or 0)
    except (TypeError, ValueError):
        return 0


async def _set_last_update_id(
    db: AsyncSession, update_id: int, key: str = TELEGRAM_LAST_UPDATE_ID_KEY
) -> None:
    row = await db.get(AppSetting, key)
    if row is None:
        db.add(
            AppSetting(
                key=key,
                value_json={"value": update_id},
                updated_at=utcnow(),
            )
        )
    else:
        row.value_json = {"value": update_id}
        row.updated_at = utcnow()
    await db.flush()


async def poll_and_process_telegram_updates(
    db: AsyncSession,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Poll Telegram getUpdates across all configured global/per-user bots and process authorized commands."""
    app_cfg = await get_all_settings(db)
    if not bool(app_cfg.get("telegram_bot_commands_enabled", True)):
        return {"status": "disabled", "processed": 0}

    targets = await list_configured_telegram_bot_targets(db)
    if not targets:
        return {"status": "unconfigured", "processed": 0}

    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=15.0)
    total_processed = 0
    last_max_uid = 0
    multi_target = len(targets) > 1
    display_tz = str(app_cfg.get("display_timezone") or "Asia/Kolkata")

    try:
        for target in targets:
            token = str(target["token"]).strip()
            if ":" not in token:
                continue
            allowed_chat_ids: set[str] = set(target["allowed_chat_ids"])
            chat_owners: dict[str, int] = dict(target["chat_owners"])
            offset_key = _update_id_key(token, multi_target=multi_target)
            last_update_id = await _get_last_update_id(db, offset_key)
            params: dict[str, Any] = {
                "timeout": 0,
                "limit": 20,
                "allowed_updates": '["message", "callback_query"]',
            }
            if last_update_id > 0:
                params["offset"] = last_update_id + 1

            url = f"https://api.telegram.org/bot{token}/getUpdates"
            try:
                resp = await active_client.get(url, params=params)
                if resp.status_code != 200:
                    logger.warning("[TelegramBot] getUpdates HTTP %s", resp.status_code)
                    if not multi_target:
                        return {
                            "status": "http_error",
                            "http_status": resp.status_code,
                            "processed": 0,
                        }
                    continue
                data = resp.json()
                if not data.get("ok"):
                    err = redact_secrets(str(data.get("description") or "ok=false")).replace(
                        token, "[REDACTED_TG_TOKEN]"
                    )
                    logger.warning("[TelegramBot] getUpdates error: %s", err)
                    if not multi_target:
                        return {"status": "api_error", "error": err, "processed": 0}
                    continue

                updates = data.get("result") or []
                if not updates:
                    continue

                max_update_id = last_update_id
                for upd in updates:
                    uid = int(upd.get("update_id") or 0)
                    if uid > max_update_id:
                        max_update_id = uid

                    cb = upd.get("callback_query")
                    if isinstance(cb, dict):
                        cb_id = str(cb.get("id") or "")
                        cb_msg = cb.get("message") or {}
                        cb_chat_id = str((cb_msg.get("chat") or {}).get("id") or "").strip()
                        cb_data = str(cb.get("data") or "").strip()
                        if cb_id:
                            try:
                                await active_client.post(
                                    f"https://api.telegram.org/bot{token}/answerCallbackQuery",
                                    json={"callback_query_id": cb_id},
                                )
                            except Exception:
                                pass
                        cb_owner_id = chat_owners.get(cb_chat_id)
                        if cb_owner_id is None:
                            cb_owner_id = await find_user_id_by_telegram_chat_id(db, cb_chat_id)
                        if cb_owner_id is None and cb_chat_id not in allowed_chat_ids:
                            logger.info(
                                "[TelegramBot] Ignoring callback from unauthorized chat_id=%s",
                                cb_chat_id,
                            )
                            continue
                        mapped_cmd = ""
                        if cb_data.startswith("job:"):
                            mapped_cmd = f"/job {cb_data.split(':', 1)[1]}"
                        elif cb_data.startswith("tailor_force:"):
                            mapped_cmd = f"/tailor {cb_data.split(':', 1)[1]} force"
                        elif cb_data.startswith("tailor:"):
                            mapped_cmd = f"/tailor {cb_data.split(':', 1)[1]}"
                        if mapped_cmd:
                            res = await handle_telegram_command(
                                db,
                                mapped_cmd,
                                token=token,
                                chat_id=cb_chat_id,
                                owner_id=cb_owner_id,
                                display_timezone=display_tz,
                                client=active_client,
                            )
                            if res.get("handled"):
                                total_processed += 1
                        continue

                    msg = upd.get("message") or {}
                    msg_chat_id = str((msg.get("chat") or {}).get("id") or "").strip()
                    text = str(msg.get("text") or "").strip()
                    if not text:
                        continue
                    msg_owner_id = chat_owners.get(msg_chat_id)
                    if msg_owner_id is None:
                        msg_owner_id = await find_user_id_by_telegram_chat_id(db, msg_chat_id)
                    if msg_owner_id is None and msg_chat_id not in allowed_chat_ids:
                        logger.info(
                            "[TelegramBot] Ignoring message from unauthorized chat_id=%s",
                            msg_chat_id,
                        )
                        continue

                    res = await handle_telegram_command(
                        db,
                        text,
                        token=token,
                        chat_id=msg_chat_id,
                        owner_id=msg_owner_id,
                        display_timezone=display_tz,
                        client=active_client,
                    )
                    if res.get("handled"):
                        total_processed += 1

                if max_update_id > last_update_id:
                    await _set_last_update_id(db, max_update_id, offset_key)
                    last_max_uid = max_update_id
            except Exception as exc:
                safe_err = redact_secrets(f"{type(exc).__name__}: {exc}").replace(
                    token, "[REDACTED_TG_TOKEN]"
                )
                logger.warning("[TelegramBot] Poll failed: %s", safe_err)
                if not multi_target:
                    return {"status": "error", "error": safe_err, "processed": 0}

        result: dict[str, Any] = {"status": "ok", "processed": total_processed}
        if last_max_uid > 0:
            result["last_update_id"] = last_max_uid
        return result
    finally:
        if owns_client:
            await active_client.aclose()
