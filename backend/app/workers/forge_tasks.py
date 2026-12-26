"""Celery worker tasks for automated ResumeForge tailoring on >= 65% matched jobs."""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from datetime import timedelta
from pathlib import Path

import redis
from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.orm import selectinload

from app.config import settings as env_settings
from app.database import AsyncSessionLocal
from app.forge.jd_normalizer import normalize_jd_input
from app.forge.latex import NoLatexCompilerError, compile_to_pdf, detect_compiler
from app.forge.llm_client import (
    LLMClient,
    MockLLMClient,
    OpenAICompatibleClient,
    resolve_model_from_db,
)
from app.forge.pipeline import PipelineOptions, execute_pipeline
from app.forge.schemas import TraceEvent, VerifiedCareerProfile
from app.models.base import utcnow
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.services.settings_service import get_all_settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

MIN_AUTO_TAILOR_JD_LENGTH = 150
FORGE_LOCK_PREFIX = "autojobs:forge:lock"
FORGE_LOCK_TTL_SECONDS = 360


def _get_redis() -> redis.Redis | None:
    try:
        return redis.Redis.from_url(
            env_settings.REDIS_URL,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    except Exception:
        return None


def _acquire_lock(client: redis.Redis | None, key: str, ttl_seconds: int) -> str | None:
    if client is None:
        return "no-redis"
    token = uuid.uuid4().hex
    try:
        if client.set(key, token, nx=True, ex=ttl_seconds):
            return token
        return None
    except Exception:
        return "no-redis"


def _release_lock(client: redis.Redis | None, key: str, token: str | None) -> None:
    if client is None:
        return
    try:
        if token and token != "no-redis":
            cur = client.get(key)
            if cur is not None:
                cur_val = cur.decode("utf-8", errors="ignore") if isinstance(cur, bytes) else str(cur)
                if cur_val == token:
                    client.delete(key)
    except Exception:
        pass
    finally:
        try:
            client.close()
        except Exception:
            pass


def _run_dir(run_id: str) -> Path:
    base = Path(env_settings.FORGE_DATA_DIR)
    base.mkdir(parents=True, exist_ok=True)
    return base / "runs" / Path(run_id).name


def _safe_filename(name: str, company: str, role: str) -> str:
    raw = f"{name}_{company}_{role}".strip()
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", raw).strip("_")
    return f"{cleaned[:90] or 'tailored_resume'}.pdf"


async def _notify_telegram_status(db, text: str, *, user_id: int | None = None) -> None:
    """Best-effort helper to send a status/error message back to Telegram."""
    try:
        from app.services.notification_service import send_telegram_message
        from app.services.settings_service import get_telegram_credentials

        tg_token, tg_chat_id = await get_telegram_credentials(db, user_id=user_id)
        if tg_token and tg_chat_id:
            await send_telegram_message(text, token=tg_token, chat_id=tg_chat_id)
    except Exception as exc:
        logger.warning("[ForgeWorker] Telegram status message failed: %s", exc)


async def _tailor_job_posting_async(
    job_posting_id: int,
    *,
    profile_id: str | None = None,
    owner_id: int | None = None,
    trigger_source: str = "auto_65",
    force_new: bool = False,
    use_mock: bool = False,
    model_override: str | None = None,
) -> dict[str, object]:
    async with AsyncSessionLocal() as db:
        app_cfg = await get_all_settings(db, user_id=owner_id)
        daily_limit = int(app_cfg.get("auto_tailor_daily_limit", 10))

        # Load JobPosting + Company
        job_res = await db.execute(
            select(JobPosting)
            .options(selectinload(JobPosting.company))
            .where(JobPosting.id == job_posting_id)
        )
        posting = job_res.scalar_one_or_none()
        if posting is None:
            return {"status": "missing_job", "job_posting_id": job_posting_id}

        desc_text = (posting.description or "").strip()
        if trigger_source == "auto_65" and len(desc_text) < MIN_AUTO_TAILOR_JD_LENGTH:
            logger.info(
                "[ForgeWorker] Skipping job #%s (%s): JD too short (%s chars)",
                posting.id,
                posting.title,
                len(desc_text),
            )
            return {"status": "skipped_short_jd", "job_posting_id": job_posting_id}

        # Resolve target VerifiedCareerProfile (explicit or active/latest for owner_id)
        prof_row: VerifiedCareerProfileModel | None = None
        if profile_id:
            candidate = await db.get(VerifiedCareerProfileModel, profile_id)
            if candidate is not None and (owner_id is None or candidate.owner_id == owner_id):
                prof_row = candidate
        if prof_row is None:
            prof_stmt = select(VerifiedCareerProfileModel)
            if owner_id is not None:
                prof_stmt = prof_stmt.where(VerifiedCareerProfileModel.owner_id == owner_id)
            prof_res = await db.execute(
                prof_stmt.order_by(
                    desc(VerifiedCareerProfileModel.is_active),
                    desc(VerifiedCareerProfileModel.updated_at),
                ).limit(1)
            )
            prof_row = prof_res.scalar_one_or_none()
        if prof_row is None:
            logger.warning(
                "[ForgeWorker] No VerifiedCareerProfile found (owner_id=%s); skipping job #%s",
                owner_id,
                posting.id,
            )
            if trigger_source == "telegram":
                await _notify_telegram_status(
                    db,
                    f"Tailoring failed for Job ID <code>{posting.id}</code>: "
                    "no active Resume Profile found.",
                    user_id=owner_id,
                )
            return {"status": "missing_profile", "job_posting_id": job_posting_id}

        effective_owner_id = owner_id if owner_id is not None else prof_row.owner_id
        lock_key = f"{FORGE_LOCK_PREFIX}:{posting.id}:{prof_row.id}"
        redis_client = _get_redis()
        lock_token = _acquire_lock(redis_client, lock_key, FORGE_LOCK_TTL_SECONDS)
        if lock_token is None:
            logger.info(
                "[ForgeWorker] Skipping job #%s profile %s: concurrent run lock held (%s)",
                posting.id,
                prof_row.id,
                lock_key,
            )
            if trigger_source == "telegram":
                await _notify_telegram_status(
                    db,
                    f"A tailoring run for Job ID <code>{posting.id}</code> is already in progress. "
                    "You will receive the files when it finishes.",
                    user_id=effective_owner_id,
                )
            if redis_client is not None:
                try:
                    redis_client.close()
                except Exception:
                    pass
            return {
                "status": "locked",
                "job_posting_id": posting.id,
                "profile_id": prof_row.id,
            }

        try:
            return await _run_locked_tailoring(
                db,
                posting=posting,
                prof_row=prof_row,
                effective_owner_id=effective_owner_id,
                desc_text=desc_text,
                daily_limit=daily_limit,
                trigger_source=trigger_source,
                force_new=force_new,
                use_mock=use_mock,
                model_override=model_override,
            )
        finally:
            _release_lock(redis_client, lock_key, lock_token)


async def _run_locked_tailoring(
    db,
    *,
    posting: JobPosting,
    prof_row: VerifiedCareerProfileModel,
    effective_owner_id: int | None,
    desc_text: str,
    daily_limit: int,
    trigger_source: str,
    force_new: bool,
    use_mock: bool,
model_override: str | None,
) -> dict[str, object]:
    # Auto-mark stale running runs (>15m) as failed before checking existing runs
    now = utcnow()
    stale_cutoff = now - timedelta(minutes=15)
    stale_stmt = (
        update(TailoringRunModel)
        .where(
            TailoringRunModel.run_status == "running",
            TailoringRunModel.started_at < stale_cutoff,
        )
        .values(
            run_status="failed",
            error_message="Interrupted or timed out (stale running >15m)",
            finished_at=now,
        )
    )
    if effective_owner_id is not None:
        stale_stmt = stale_stmt.where(TailoringRunModel.owner_id == effective_owner_id)
    await db.execute(stale_stmt)
    await db.commit()

    # Idempotency check: skip if a running or completed run already exists for this user/profile
    if not force_new:
        dup_stmt = select(TailoringRunModel).where(
            TailoringRunModel.job_posting_id == posting.id,
            TailoringRunModel.profile_id == prof_row.id,
            TailoringRunModel.run_status.in_(("running", "completed")),
        )
        if effective_owner_id is not None:
            dup_stmt = dup_stmt.where(TailoringRunModel.owner_id == effective_owner_id)
        dup_res = await db.execute(
            dup_stmt.order_by(desc(TailoringRunModel.started_at)).limit(1)
        )
        dup = dup_res.scalar_one_or_none()
        if dup is not None:
            if trigger_source == "telegram":
                if dup.run_status == "completed":
                    try:
                        from app.services.notification_service import (
                            deliver_tailored_run_to_telegram,
                        )

                        prof_existing = VerifiedCareerProfile.model_validate(
                            prof_row.profile_json
                        )
                        await deliver_tailored_run_to_telegram(
                            db,
                            run_dir=str(_run_dir(dup.id)),
                            candidate_name=prof_existing.basics.name or "Resume",
                            company=dup.company
                            or (posting.company.name if posting.company else ""),
                            title=dup.title or posting.title,
                            job_posting_id=posting.id,
                            coverage_score=dup.coverage_score,
                            quality_score=dup.quality_score,
                            match_score=dup.match_score_snapshot,
                            source_url=dup.source_url or posting.apply_url or posting.job_url,
                            force_deliver=True,
                            user_id=effective_owner_id,
                        )
                        await _notify_telegram_status(
                            db,
                            f"Re-sent existing tailored resume for Job ID <code>{posting.id}</code>. "
                            f"Use <code>/tailor {posting.id} force</code> to generate a fresh version.",
                            user_id=effective_owner_id,
                        )
                    except Exception as tg_exc:
                        logger.warning(
                            "[ForgeWorker] Re-delivery to Telegram failed for %s: %s",
                            dup.id,
                            tg_exc,
                        )
                else:
                    await _notify_telegram_status(
                        db,
                        f"A tailoring run for Job ID <code>{posting.id}</code> is already in progress. "
                        "You will receive the files when it finishes.",
                        user_id=effective_owner_id,
                    )
            return {
                "status": "already_exists",
                "run_id": dup.id,
                "existing_run_status": dup.run_status,
            }

    # Enforce daily cap for automated runs per user
    if trigger_source == "auto_65":
        day_ago = utcnow() - timedelta(hours=24)
        cap_stmt = select(func.count(TailoringRunModel.id)).where(
            TailoringRunModel.trigger_source == "auto_65",
            TailoringRunModel.started_at >= day_ago,
        )
        if effective_owner_id is not None:
            cap_stmt = cap_stmt.where(TailoringRunModel.owner_id == effective_owner_id)
        today_count = int((await db.execute(cap_stmt)).scalar() or 0)
        if today_count >= daily_limit:
            logger.info(
                "[ForgeWorker] Daily auto-tailor cap reached (%s/%s) for owner=%s; skipping job #%s",
                today_count,
                daily_limit,
                effective_owner_id,
                posting.id,
            )
            return {"status": "daily_limit_reached", "count": today_count, "limit": daily_limit}

    # Latest match score snapshot for this user
    match_stmt = select(JobMatch.total_score).where(JobMatch.job_posting_id == posting.id)
    if effective_owner_id is not None:
        match_stmt = match_stmt.join(
            ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id
        ).where(ResumeProfile.owner_id == effective_owner_id)
    match_score = (
        await db.execute(
            match_stmt.order_by(desc(JobMatch.scored_at), desc(JobMatch.id)).limit(1)
        )
    ).scalar_one_or_none()

    prof = VerifiedCareerProfile.model_validate(prof_row.profile_json)
    company_name = posting.company.name if posting.company else f"Company #{posting.company_id}"
    source_url = posting.apply_url or posting.job_url or ""

    meta_lines: list[str] = []
    if posting.locations_json:
        meta_lines.append(f"Location: {', '.join(posting.locations_json)}")
    if posting.work_mode and posting.work_mode != "unknown":
        meta_lines.append(f"Work mode: {posting.work_mode}")
    if posting.experience_text:
        meta_lines.append(f"Experience: {posting.experience_text}")
    if posting.required_skills_json:
        meta_lines.append(f"Required skills: {', '.join(posting.required_skills_json)}")
    if posting.preferred_skills_json:
        meta_lines.append(f"Preferred skills: {', '.join(posting.preferred_skills_json)}")

    combined_jd = desc_text
    if meta_lines:
        combined_jd = (
            f"{combined_jd}\n\n" + "\n".join(meta_lines)
            if combined_jd
            else "\n".join(meta_lines)
        )

    job_input = normalize_jd_input(
        job_id=f"job-{posting.id}",
        user_id=prof.user_id,
        raw_text=combined_jd,
        company_override=company_name,
        title_override=posting.title,
        source_url=source_url,
    )
    if posting.locations_json and not job_input.location:
        job_input.location = ", ".join(posting.locations_json[:3])

    client: LLMClient
    if use_mock:
        client = MockLLMClient(prof, job_input)
    else:
        try:
            resolved = await resolve_model_from_db(
                db, model_override, user_id=effective_owner_id
            )
            client = OpenAICompatibleClient(resolved, timeout_s=90.0)
        except ValueError as exc:
            logger.warning(
                "[ForgeWorker] LLM not configured (%s); cannot auto-tailor job #%s",
                exc,
                posting.id,
            )
            if trigger_source == "telegram":
                await _notify_telegram_status(
                    db,
                    f"Tailoring failed for Job ID <code>{posting.id}</code>: "
                    "LLM provider is not configured in Settings.",
                    user_id=effective_owner_id,
                )
            return {"status": "llm_unconfigured", "error": str(exc)}

    run_id = f"run-{time.time_ns()}"
    row = TailoringRunModel(
        id=run_id,
        owner_id=effective_owner_id,
        profile_id=prof.id,
        job_posting_id=posting.id,
        company=job_input.company,
        title=job_input.title,
        source_url=job_input.source_url,
        application_status="Saved",
        run_status="running",
        current_stage=1,
        model_used=client.model_name(),
        trigger_source=trigger_source,
        match_score_snapshot=float(match_score) if match_score is not None else None,
        events_json=[],
        started_at=utcnow(),
    )
    db.add(row)
    await db.commit()

    events: list[dict[str, object]] = []

    def collect_event(ev: TraceEvent) -> None:
        events.append(ev.model_dump())

    rdir = _run_dir(run_id)
    try:
        res = await execute_pipeline(
            client,
            prof,
            job_input,
            PipelineOptions(
                run_id=run_id,
                run_dir=rdir,
                compile_pdf=False,
            ),
            trace_hook=collect_event,
        )

        pdf_ready = False
        pdf_page_count: int | None = None
        compile_errors: list[str] = []
        try:
            info = detect_compiler()
        except NoLatexCompilerError as exc:
            compile_errors.append(str(exc))
            info = None

        if info is not None:
            for mode in ("review", "clean"):
                tex_path = rdir / f"resume.{mode}.tex"
                if not tex_path.exists():
                    continue
                try:
                    comp = compile_to_pdf(
                        tex_path.read_text(encoding="utf-8"),
                        f"resume.{mode}",
                        rdir,
                        compiler_override=info.name,
                    )
                    if mode == "clean":
                        pdf_ready = True
                        pdf_page_count = comp.page_count
                except Exception as exc:
                    logger.warning(
                        "[ForgeWorker] %s LaTeX compile failed for %s: %s",
                        mode,
                        run_id,
                        exc,
                    )
                    compile_errors.append(f"{mode}: {exc}")

        compile_error: str | None = "; ".join(compile_errors) if compile_errors else None

        res.pdf_ready = pdf_ready
        res.pdf_page_count = pdf_page_count
        res.compile_error = compile_error

        row.run_status = "completed"
        row.current_stage = 4
        row.coverage_score = res.final_score.requirement_coverage.overall
        row.quality_score = res.final_score.resume_quality.score
        row.factual_status = res.final_score.factual_confidence.status
        row.passes_used = res.passes_used
        row.pdf_ready = pdf_ready
        row.pdf_page_count = pdf_page_count
        row.compile_error = compile_error
        row.result_json = res.model_dump()
        row.events_json = events
        row.finished_at = utcnow()
        supersede_stmt = (
            update(TailoringRunModel)
            .where(
                TailoringRunModel.job_posting_id == posting.id,
                TailoringRunModel.profile_id == prof.id,
                TailoringRunModel.run_status == "failed",
                TailoringRunModel.id != run_id,
                or_(
                    TailoringRunModel.finished_at.is_(None),
                    TailoringRunModel.finished_at < now,
                ),
            )
            .values(run_status="superseded")
        )
        if effective_owner_id is not None:
            supersede_stmt = supersede_stmt.where(
                TailoringRunModel.owner_id == effective_owner_id
            )
        else:
            supersede_stmt = supersede_stmt.where(TailoringRunModel.owner_id.is_(None))
        await db.execute(supersede_stmt)
        await db.commit()

        # Deliver tailored resume PDF & LaTeX (.tex) to Telegram if enabled in settings
        try:
            from app.services.notification_service import deliver_tailored_run_to_telegram

            await deliver_tailored_run_to_telegram(
                db,
                run_dir=str(rdir),
                candidate_name=prof.basics.name or "Resume",
                company=job_input.company,
                title=job_input.title,
                job_posting_id=posting.id,
                coverage_score=res.final_score.requirement_coverage.overall,
                quality_score=res.final_score.resume_quality.score,
                match_score=match_score,
                source_url=source_url,
                force_deliver=(trigger_source == "telegram"),
                user_id=effective_owner_id,
            )
        except Exception as tg_exc:
            logger.warning(
                "[ForgeWorker] Telegram delivery skipped/failed for %s: %s", run_id, tg_exc
            )

        logger.info(
            "[ForgeWorker] Completed run %s for job #%s (%s) cov=%.1f%% pdf_ready=%s",
            run_id,
            posting.id,
            job_input.title,
            res.final_score.requirement_coverage.overall,
            pdf_ready,
        )
        return {
            "status": "completed",
            "run_id": run_id,
            "pdf_ready": pdf_ready,
            "coverage": res.final_score.requirement_coverage.overall,
        }
    except SoftTimeLimitExceeded:
        logger.warning(
            "[ForgeWorker] Run %s hit Celery SoftTimeLimitExceeded for job #%s",
            run_id,
            posting.id,
        )
        row.run_status = "failed"
        row.error_message = "SoftTimeLimitExceeded: tailoring run exceeded worker soft time limit"
        row.events_json = events
        row.finished_at = utcnow()
        await db.commit()
        if trigger_source == "telegram":
            await _notify_telegram_status(
                db,
                f"<b>Tailoring timed out</b> for Job ID <code>{posting.id}</code>\n"
                "Reason: Exceeded worker time limit.",
                user_id=effective_owner_id,
            )
        return {"status": "failed", "run_id": run_id, "error": "SoftTimeLimitExceeded"}
    except Exception as exc:
        logger.exception("[ForgeWorker] Run %s failed for job #%s", run_id, posting.id)
        row.run_status = "failed"
        row.error_message = str(exc)[:2000]
        row.events_json = events
        row.finished_at = utcnow()
        await db.commit()
        if trigger_source == "telegram":
            import html as _html

            await _notify_telegram_status(
                db,
                f"<b>Tailoring failed</b> for Job ID <code>{posting.id}</code>\n"
                f"Reason: {_html.escape(str(exc)[:300])}",
                user_id=effective_owner_id,
            )
        return {"status": "failed", "run_id": run_id, "error": str(exc)}


@celery_app.task(
    name="app.workers.forge_tasks.tailor_job_posting",
    bind=True,
    max_retries=1,
    default_retry_delay=60,
    soft_time_limit=270,
    time_limit=300,
)
def tailor_job_posting(
    self,
    job_posting_id: int,
    profile_id: str | None = None,
    owner_id: int | None = None,
    trigger_source: str = "auto_65",
    force_new: bool = False,
    use_mock: bool = False,
    model_override: str | None = None,
) -> dict[str, object]:
    try:
        return asyncio.run(
            _tailor_job_posting_async(
                job_posting_id,
                profile_id=profile_id,
                owner_id=owner_id,
                trigger_source=trigger_source,
                force_new=force_new,
                use_mock=use_mock,
                model_override=model_override,
            )
        )
    except SoftTimeLimitExceeded:
        logger.warning(
            "[ForgeWorker] tailor_job_posting hit Celery SoftTimeLimitExceeded for job #%s",
            job_posting_id,
        )
        return {
            "status": "failed",
            "job_posting_id": job_posting_id,
            "error": "SoftTimeLimitExceeded",
        }
    except Exception as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        logger.exception(
            "[ForgeWorker] tailor_job_posting failed after retries for job #%s",
            job_posting_id,
        )
        return {
            "status": "failed",
            "job_posting_id": job_posting_id,
            "error": str(exc),
        }
