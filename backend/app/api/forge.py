"""FastAPI REST endpoints for ResumeForge tailoring, verified profiles, LaTeX/PDF, Git diff, and LLM settings."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import shutil
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, load_only, selectinload

from app.api.deps import get_current_user
from app.config import settings as env_settings
from app.database import AsyncSessionLocal, get_db
from app.forge.analyzer import analyze_jd
from app.forge.evaluator import evaluate_sde2
from app.forge.gitdiff import GitDiffStore
from app.forge.jd_normalizer import normalize_jd_input
from app.forge.latex import (
    NoLatexCompilerError,
    compile_to_pdf,
    detect_compiler,
    extract_plain_text,
    render_latex,
    strip_review_macros_for_clean,
    validate_sandbox_source,
)
from app.forge.llm_client import (
    LLMClient,
    MockLLMClient,
    OpenAICompatibleClient,
    resolve_model_from_db,
    test_llm_connection,
)
from app.forge.matcher import build_match_plan
from app.forge.pipeline import PipelineOptions, execute_pipeline, render_plain_resume_text
from app.forge.profile_parser import (
    extract_uploaded_resume_text,
    parse_profile_deterministic,
    parse_profile_with_llm,
)
from app.forge.schemas import (
    ApplicationStatus,
    ClarificationAnswer,
    JobPostingInput,
    RunMeta,
    RunProgress,
    TailoredResume,
    TailoringRunResult,
    TraceEvent,
    VerifiedCareerProfile,
    utc_iso,
)
from app.forge.settings_store import (
    build_settings_response,
    remove_provider_key,
    sync_provider_models,
    update_forge_settings,
    upsert_provider_endpoint,
)
from app.forge.validator import baseline_from_profile, evaluate_all, evaluate_latex_text
from app.models.auth import User
from app.models.base import utcnow
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
from app.models.job import JobPosting
from app.models.matching import JobMatch, ResumeProfile
from app.services.resume_service import create_resume_version

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/forge", tags=["forge"])

# In-memory live progress cache (mirrored to DB for restart resilience)
_LIVE_PROGRESS: dict[str, RunProgress] = {}


def _forge_data_dir() -> Path:
    p = Path(env_settings.FORGE_DATA_DIR)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _run_dir(run_id: str) -> Path:
    safe_id = Path(run_id).name
    return _forge_data_dir() / "runs" / safe_id


def _new_id(prefix: str) -> str:
    return f"{prefix}-{time.time_ns()}"


def _extract_resume_from_req(resume_base64: str, resume_filename: str, resume_text: str) -> str:
    if resume_base64.strip():
        try:
            raw = base64.b64decode(resume_base64.strip())
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid resume_base64: {exc}",
            )
        try:
            return extract_uploaded_resume_text(resume_filename or "resume.pdf", raw)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not extract text from uploaded resume: {exc}",
            )
    return resume_text.strip()


def _try_compile_both(run_id: str) -> tuple[bool, int | None, str]:
    try:
        info = detect_compiler()
    except NoLatexCompilerError as exc:
        return False, None, str(exc)
    rdir = _run_dir(run_id)
    pdf_ready = False
    pdf_page_count: int | None = None
    last_warn = ""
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
            last_warn = str(exc)
    return pdf_ready, pdf_page_count, last_warn


def _build_run_detail_payload(row: TailoringRunModel, compile_warn: str = "") -> dict[str, Any]:
    if not row.result_json:
        if row.run_status == "failed" and row.error_message:
            detail = f"Run {row.id} failed: {row.error_message}"
        else:
            detail = f"Run {row.id} has not completed yet (status={row.run_status})"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail,
        )
    rdir = _run_dir(row.id)
    review_path = rdir / "resume.review.tex"
    clean_path = rdir / "resume.clean.tex"
    review_tex = review_path.read_text(encoding="utf-8") if review_path.exists() else ""
    clean_tex = clean_path.read_text(encoding="utf-8") if clean_path.exists() else ""

    revs: list[dict[str, Any]] = []
    hist_dir = rdir / "history"
    if hist_dir.exists():
        try:
            revs = [r.model_dump() for r in GitDiffStore.open(hist_dir).history()]
        except Exception:
            revs = []

    comp_name = ""
    try:
        comp_name = detect_compiler().name
    except NoLatexCompilerError:
        comp_name = ""

    meta = RunMeta(
        run_id=row.id,
        status=row.application_status,  # type: ignore[arg-type]
        notes=row.notes or "",
        updated_at=row.updated_at.isoformat() if row.updated_at else utc_iso(),
        job_posting_id=row.job_posting_id,
    )
    return {
        "result": row.result_json,
        "meta": meta.model_dump(),
        "review_tex": review_tex,
        "clean_tex": clean_tex,
        "revisions": revs,
        "has_review_pdf": (rdir / "resume.review.pdf").exists(),
        "has_clean_pdf": (rdir / "resume.clean.pdf").exists(),
        "latex_compiler": comp_name,
        "compile_error": compile_warn or row.compile_error or "",
    }


def _append_progress_event(prog: RunProgress, ev: TraceEvent) -> None:
    if ev.step > prog.current_stage:
        prog.current_stage = ev.step
    if ev.status == "completed":
        for existing in prog.events:
            if (
                existing.phase == "milestone"
                and existing.status == "running"
                and ev.step >= existing.step
            ):
                existing.status = "completed"
    if ev.phase in ("llm_retry", "llm_done", "error"):
        for idx in range(len(prog.events) - 1, -1, -1):
            prev = prog.events[idx]
            if (
                prev.status == "running"
                and prev.phase in ("llm_start", "llm_retry")
                and prev.schema_name == ev.schema_name
                and prev.title == ev.title
            ):
                prog.events[idx] = ev
                return
    prog.events.append(ev)


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------


class ForgeSettingsUpdateRequest(BaseModel):
    default_model: str | None = None
    ollama_num_ctx: float | None = None
    temperature: float | None = None


class ProviderUpsertRequest(BaseModel):
    provider: str = "nvidia"
    base_url: str | None = None
    api_key_env: str | None = None
    api_key: str | None = None
    structured_output: str | None = None
    add_model: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    set_as_default: bool = False
    auto_fetch_models: bool = True


class TestLLMRequest(BaseModel):
    model: str | None = None


class ProfileImportRequest(BaseModel):
    profile_id: str = ""
    candidate_name: str = ""
    raw_content: str
    auto_verify: bool = True
    analyze_with_llm: bool = False
    model: str = ""
    use_mock: bool = False


class CreateRunRequest(BaseModel):
    profile_id: str = ""
    job_posting_id: int | None = None
    candidate_name: str = ""
    resume_filename: str = ""
    resume_base64: str = ""
    resume_text: str = ""
    company: str = ""
    title: str = ""
    source_url: str = ""
    raw_jd: str = ""
    model: str = ""
    use_mock: bool = False
    force_new: bool = False
    clarification_answers: list[ClarificationAnswer] = Field(default_factory=list)


class PatchRunStatusRequest(BaseModel):
    status: ApplicationStatus
    notes: str = ""


class SyncStructuredRequest(BaseModel):
    tailored_resume: TailoredResume
    commit_message: str = ""


class SyncLatexRequest(BaseModel):
    review_tex: str
    clean_tex: str = ""
    commit_message: str = ""


class RollbackRequest(BaseModel):
    target_rev: str


# ---------------------------------------------------------------------------
# Health & Settings
# ---------------------------------------------------------------------------


@router.get("/health")
async def forge_health(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    comp_name = ""
    try:
        comp_name = detect_compiler().name
    except NoLatexCompilerError:
        comp_name = ""

    settings_resp = await build_settings_response(db, user_id=user.id)
    default_model = str(settings_resp.get("default_model") or "unconfigured")
    models_meta = [
        {
            "model": m["model"],
            "provider": m["provider"],
            "has_api_key": bool(m.get("has_api_key")),
        }
        for m in (settings_resp.get("models") or [])
    ]
    default_provider = next((m["provider"] for m in models_meta if m["model"] == default_model), "")
    available_models = [m["model"] for m in models_meta]
    return {
        "status": "ok",
        "default_model": default_model,
        "default_provider": default_provider,
        "available_models": available_models,
        "models": models_meta,
        "latex_compiler": comp_name,
    }


@router.get("/settings")
async def api_get_forge_settings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await build_settings_response(db, user_id=user.id)


@router.put("/settings")
async def api_put_forge_settings(
    body: ForgeSettingsUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await update_forge_settings(
        db,
        default_model=body.default_model,
        ollama_num_ctx=body.ollama_num_ctx,
        temperature=body.temperature,
        user_id=user.id,
    )
    await db.commit()
    return res


@router.post("/settings/providers")
async def api_upsert_provider(
    body: ProviderUpsertRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = await upsert_provider_endpoint(
            db,
            provider=body.provider,
            base_url=body.base_url,
            api_key_env=body.api_key_env,
            api_key=body.api_key,
            structured_output=body.structured_output,
            add_model=body.add_model,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            set_as_default=body.set_as_default,
            auto_fetch_models=body.auto_fetch_models,
            user_id=user.id,
        )
        await db.commit()
        return res
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/settings/providers/{provider}/refresh-models")
async def api_refresh_provider_models(
    provider: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = await sync_provider_models(db, provider, user_id=user.id)
        await db.commit()
        return res
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/settings/test-llm")
async def api_test_llm(
    body: TestLLMRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await test_llm_connection(db, body.model, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/settings/providers/{provider}/key")
async def api_delete_provider_key(
    provider: str,
    index: int | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = await remove_provider_key(db, provider, user_id=user.id, index=index)
        await db.commit()
        return res
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


# ---------------------------------------------------------------------------
# Verified Career Profiles
# ---------------------------------------------------------------------------


def _estimate_years_of_experience(prof: VerifiedCareerProfile) -> float:
    if prof.years_of_experience is not None and prof.years_of_experience >= 0:
        return round(float(prof.years_of_experience), 1)
    import re
    from datetime import datetime

    years_found: list[int] = []
    has_present = False
    for w in prof.work:
        for dt_str in (w.start_date, w.end_date):
            if not dt_str:
                continue
            low = dt_str.strip().lower()
            if "present" in low or "current" in low:
                has_present = True
            for m in re.findall(r"\b((?:19|20)\d{2})\b", dt_str):
                years_found.append(int(m))
    if years_found:
        min_y = min(years_found)
        max_y = datetime.now().year if has_present else max(years_found)
        span = max(0.5, float(max_y - min_y))
        return round(min(40.0, span), 1)
    return max(1.0, float(len(prof.work) * 1.5))


async def sync_verified_profile_to_autojobs(
    db: AsyncSession,
    prof: VerifiedCareerProfile,
    owner_id: int | None,
):
    """Sync a ResumeForge VerifiedCareerProfile (work + projects + skills) into AutoJobs's active ResumeProfile."""
    from app.forge.matcher import flatten_profile_text

    seen_skills: set[str] = set()
    skills: list[str] = []
    for s in [*prof.all_skills(), *(t for pr in prof.projects for t in (pr.technologies or []))]:
        clean_s = s.strip()
        if clean_s and clean_s.lower() not in seen_skills:
            seen_skills.add(clean_s.lower())
            skills.append(clean_s)

    responsibilities = [
        b.text for w in prof.work for b in w.bullets if b.verified and b.text.strip()
    ] + [b.text for pr in prof.projects for b in pr.bullets if b.verified and b.text.strip()]
    explicit_titles = [t.strip() for t in (prof.target_titles or []) if t.strip()]
    derived_titles = [
        t.strip()
        for t in ([prof.basics.headline] + [w.title for w in prof.work])
        if t and t.strip()
    ]
    target_titles = list(dict.fromkeys(explicit_titles or derived_titles)) or ["Software Engineer"]
    education = [
        " - ".join(p for p in (ed.degree, ed.field, ed.institution) if p) for ed in prof.education
    ]
    raw_lines = [
        prof.basics.name,
        prof.basics.headline,
        prof.basics.summary,
        "Skills: " + ", ".join(skills),
        "Certifications: " + ", ".join(c.strip() for c in (prof.certifications or []) if c.strip())
        if prof.certifications
        else "",
        "Awards: " + ", ".join(a.strip() for a in (prof.awards or []) if a.strip())
        if prof.awards
        else "",
        flatten_profile_text(prof),
    ]
    return await create_resume_version(
        db,
        raw_text="\n".join(line for line in raw_lines if line),
        skills=skills,
        responsibilities=responsibilities,
        target_titles=target_titles,
        years_of_experience=_estimate_years_of_experience(prof),
        education=education,
        filename=f"forge-sync-{prof.id}.json",
        owner_id=owner_id,
    )


async def _set_active_verified_profile(db: AsyncSession, profile_id: str, owner_id: int) -> None:
    await db.execute(
        update(VerifiedCareerProfileModel)
        .where(VerifiedCareerProfileModel.owner_id == owner_id)
        .values(is_active=False)
    )
    await db.execute(
        update(VerifiedCareerProfileModel)
        .where(
            VerifiedCareerProfileModel.id == profile_id,
            VerifiedCareerProfileModel.owner_id == owner_id,
        )
        .values(is_active=True)
    )


@router.get("/profiles")
async def api_list_profiles(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        (
            await db.execute(
                select(VerifiedCareerProfileModel)
                .options(
                    load_only(
                        VerifiedCareerProfileModel.profile_json,
                        VerifiedCareerProfileModel.is_active,
                    )
                )
                .where(VerifiedCareerProfileModel.owner_id == user.id)
                .order_by(
                    desc(VerifiedCareerProfileModel.is_active),
                    desc(VerifiedCareerProfileModel.updated_at),
                )
            )
        )
        .scalars()
        .all()
    )
    return {"profiles": [{**r.profile_json, "is_active": bool(r.is_active)} for r in rows]}


@router.get("/profiles/{profile_id}")
async def api_get_profile(
    profile_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return {**row.profile_json, "is_active": bool(row.is_active)}


@router.put("/profiles/{profile_id}")
async def api_put_profile(
    profile_id: str,
    profile: VerifiedCareerProfile,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    profile.id = profile_id
    if not profile.user_id:
        profile.user_id = user.username
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if row is not None and row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    profile.version = (row.version + 1) if row else 1
    profile.updated_at = utc_iso()
    is_active = True if row is None else bool(row.is_active)
    profile.is_active = is_active
    payload = profile.model_dump()

    if row is None:
        await db.execute(
            update(VerifiedCareerProfileModel)
            .where(VerifiedCareerProfileModel.owner_id == user.id)
            .values(is_active=False)
        )
        row = VerifiedCareerProfileModel(
            id=profile_id,
            owner_id=user.id,
            version=profile.version,
            is_active=True,
            candidate_name=profile.basics.name,
            profile_json=payload,
        )
        db.add(row)
    else:
        row.version = profile.version
        row.candidate_name = profile.basics.name
        row.profile_json = payload
        row.updated_at = utcnow()
    await db.flush()
    if row.is_active:
        from app.services.resume_service import trigger_rescore_and_invalidate_cache

        await sync_verified_profile_to_autojobs(db, profile, user.id)
        await db.commit()
        trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return {**payload, "is_active": bool(row.is_active)}


@router.delete("/profiles/{profile_id}")
async def api_delete_profile(
    profile_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    was_active = bool(row.is_active)
    await db.delete(row)
    await db.flush()
    if was_active:
        next_row = (
            await db.execute(
                select(VerifiedCareerProfileModel)
                .options(
                    load_only(
                        VerifiedCareerProfileModel.profile_json,
                        VerifiedCareerProfileModel.is_active,
                    )
                )
                .where(VerifiedCareerProfileModel.owner_id == user.id)
                .order_by(desc(VerifiedCareerProfileModel.updated_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if next_row is not None:
            next_row.is_active = True
            await db.flush()
    return {"deleted": profile_id}


@router.post("/profiles/import")
async def api_import_profile(
    body: ProfileImportRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    pid = body.profile_id.strip() or _new_id("profile")
    try:
        if (
            body.analyze_with_llm
            and not body.use_mock
            and not body.raw_content.strip().startswith("{")
        ):
            resolved = await resolve_model_from_db(db, body.model, user_id=user.id)
            client = OpenAICompatibleClient(resolved)
            parsed = await parse_profile_with_llm(
                client=client,
                profile_id=pid,
                user_id=user.username,
                name_override=body.candidate_name,
                raw_text=body.raw_content,
                auto_verify=body.auto_verify,
            )
        else:
            parsed = parse_profile_deterministic(
                profile_id=pid,
                user_id=user.username,
                name_override=body.candidate_name,
                raw_content=body.raw_content,
                auto_verify=body.auto_verify,
            )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    await db.execute(
        update(VerifiedCareerProfileModel)
        .where(VerifiedCareerProfileModel.owner_id == user.id)
        .values(is_active=False)
    )
    parsed.is_active = True
    payload = parsed.model_dump()
    row = VerifiedCareerProfileModel(
        id=pid,
        owner_id=user.id,
        version=parsed.version,
        is_active=True,
        candidate_name=parsed.basics.name,
        profile_json=payload,
    )
    from app.services.resume_service import trigger_rescore_and_invalidate_cache

    db.add(row)
    await db.flush()
    await sync_verified_profile_to_autojobs(db, parsed, user.id)
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return {**payload, "is_active": True}


@router.post("/profiles/import-pdf")
async def api_import_profile_pdf(
    file: UploadFile = File(...),
    profile_id: str = Form(""),
    candidate_name: str = Form(""),
    auto_verify: str = Form("true"),
    analyze_with_llm: str = Form("true"),
    use_mock: str = Form("false"),
    model: str = Form(""),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    if len(raw_bytes) > 15 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Resume file exceeds 15 MB limit",
        )
    try:
        raw_text = extract_uploaded_resume_text(file.filename or "resume.pdf", raw_bytes)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    pid = profile_id.strip() or _new_id("profile")
    do_verify = auto_verify.lower() != "false"
    do_llm = analyze_with_llm.lower() != "false"
    is_mock = use_mock.lower() == "true"

    try:
        if do_llm and not is_mock and not raw_text.startswith("{"):
            resolved = await resolve_model_from_db(db, model, user_id=user.id)
            client = OpenAICompatibleClient(resolved)
            parsed = await parse_profile_with_llm(
                client=client,
                profile_id=pid,
                user_id=user.username,
                name_override=candidate_name,
                raw_text=raw_text,
                auto_verify=do_verify,
            )
        else:
            parsed = parse_profile_deterministic(
                profile_id=pid,
                user_id=user.username,
                name_override=candidate_name,
                raw_content=raw_text,
                auto_verify=do_verify,
            )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    await db.execute(
        update(VerifiedCareerProfileModel)
        .where(VerifiedCareerProfileModel.owner_id == user.id)
        .values(is_active=False)
    )
    parsed.is_active = True
    payload = parsed.model_dump()
    row = VerifiedCareerProfileModel(
        id=pid,
        owner_id=user.id,
        version=parsed.version,
        is_active=True,
        candidate_name=parsed.basics.name,
        profile_json=payload,
    )
    from app.services.resume_service import trigger_rescore_and_invalidate_cache

    db.add(row)
    await db.flush()
    await sync_verified_profile_to_autojobs(db, parsed, user.id)
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return {**payload, "is_active": True}


@router.post("/profiles/{profile_id}/activate")
async def api_activate_verified_profile(
    profile_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Set a VerifiedCareerProfile as active for both ResumeForge and AutoJobs 65% matching."""
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    await _set_active_verified_profile(db, profile_id, user.id)
    prof = VerifiedCareerProfile.model_validate(row.profile_json)
    prof.is_active = True
    row.profile_json = prof.model_dump()
    from app.services.resume_service import trigger_rescore_and_invalidate_cache

    created = await sync_verified_profile_to_autojobs(db, prof, user.id)
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return {
        "activated": True,
        "profile_id": profile_id,
        "autojobs_resume_id": created.id,
        "autojobs_resume_version": created.version,
        "skills_count": len(prof.all_skills()),
    }


@router.post("/profiles/{profile_id}/sync-to-autojobs")
async def api_sync_profile_to_autojobs(
    profile_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Bridge a ResumeForge VerifiedCareerProfile into AutoJobs's active ResumeProfile matcher."""
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    await _set_active_verified_profile(db, profile_id, user.id)
    prof = VerifiedCareerProfile.model_validate(row.profile_json)
    prof.is_active = True
    row.profile_json = prof.model_dump()
    from app.services.resume_service import trigger_rescore_and_invalidate_cache

    created = await sync_verified_profile_to_autojobs(db, prof, user.id)
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return {
        "synced": True,
        "autojobs_resume_id": created.id,
        "autojobs_resume_version": created.version,
        "skills_count": len(prof.all_skills()),
    }


# ---------------------------------------------------------------------------
# Tailoring Runs
# ---------------------------------------------------------------------------


async def hydrate_job_from_posting(
    db: AsyncSession,
    job_posting_id: int,
    *,
    user_id: str,
    owner_id: int | None = None,
    raw_jd_override: str = "",
    company_override: str = "",
    title_override: str = "",
    source_url_override: str = "",
) -> tuple[JobPostingInput, float | None]:
    """Load a scraped JobPosting + latest JobMatch from DB and construct a rich JobPostingInput."""
    res = await db.execute(
        select(JobPosting)
        .options(selectinload(JobPosting.company))
        .where(JobPosting.id == job_posting_id)
    )
    posting = res.scalar_one_or_none()
    if posting is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scraped job posting #{job_posting_id} not found",
        )

    match_stmt = select(JobMatch.total_score).where(JobMatch.job_posting_id == job_posting_id)
    if owner_id is not None:
        match_stmt = match_stmt.join(
            ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id
        ).where(ResumeProfile.owner_id == owner_id)
    match_res = await db.execute(
        match_stmt.order_by(desc(JobMatch.scored_at), desc(JobMatch.id)).limit(1)
    )
    match_score = match_res.scalar_one_or_none()

    company = company_override.strip() or (posting.company.name if posting.company else "")
    title = title_override.strip() or (posting.title or "")
    source_url = source_url_override.strip() or (posting.apply_url or posting.job_url or "")

    base_jd = raw_jd_override.strip() or (posting.description or "").strip()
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

    combined_jd = base_jd
    if meta_lines:
        meta_block = "\n".join(meta_lines)
        if not combined_jd:
            combined_jd = meta_block
        elif "Required skills:" not in combined_jd and posting.required_skills_json:
            combined_jd = f"{combined_jd}\n\n{meta_block}"

    if len(combined_jd.strip()) < 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Scraped job #{job_posting_id} has an empty or too-short description; "
                "paste the full job description to tailor."
            ),
        )

    job_input = normalize_jd_input(
        job_id=f"job-{job_posting_id}",
        user_id=user_id,
        raw_text=combined_jd,
        company_override=company,
        title_override=title,
        source_url=source_url,
    )
    if posting.locations_json and not job_input.location:
        job_input.location = ", ".join(posting.locations_json[:3])
    return job_input, (float(match_score) if match_score is not None else None)


async def _resolve_inputs(
    db: AsyncSession,
    user: User,
    req: CreateRunRequest,
) -> tuple[VerifiedCareerProfile, JobPostingInput, LLMClient, float | None]:
    resume_text = _extract_resume_from_req(req.resume_base64, req.resume_filename, req.resume_text)

    client: LLMClient | None = None
    if not req.use_mock:
        try:
            resolved = await resolve_model_from_db(db, req.model, user_id=user.id)
            client = OpenAICompatibleClient(resolved)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if resume_text:
        pid = _new_id("profile")
        if req.use_mock or client is None:
            prof = parse_profile_deterministic(
                profile_id=pid,
                user_id=user.username,
                name_override=req.candidate_name,
                raw_content=resume_text,
                auto_verify=True,
            )
        else:
            prof = await parse_profile_with_llm(
                client=client,
                profile_id=pid,
                user_id=user.username,
                name_override=req.candidate_name,
                raw_text=resume_text,
                auto_verify=True,
            )
        db.add(
            VerifiedCareerProfileModel(
                id=prof.id,
                owner_id=user.id,
                version=prof.version,
                candidate_name=prof.basics.name,
                profile_json=prof.model_dump(),
            )
        )
        await db.flush()
    else:
        if not req.profile_id.strip():
            # Fall back to active verified profile for THIS user if one exists
            active_res = await db.execute(
                select(VerifiedCareerProfileModel)
                .where(VerifiedCareerProfileModel.owner_id == user.id)
                .order_by(
                    desc(VerifiedCareerProfileModel.is_active),
                    desc(VerifiedCareerProfileModel.updated_at),
                )
                .limit(1)
            )
            row = active_res.scalar_one_or_none()
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Upload a resume PDF or select a verified profile_id",
                )
        else:
            row = await db.get(VerifiedCareerProfileModel, req.profile_id.strip())
            if not row or row.owner_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Profile {req.profile_id!r} not found",
                )
        prof = VerifiedCareerProfile.model_validate(row.profile_json)
        if req.candidate_name.strip():
            prof.basics.name = req.candidate_name.strip()
            row.candidate_name = prof.basics.name
            row.profile_json = prof.model_dump()
            await db.flush()

    match_score_snapshot: float | None = None
    if req.job_posting_id is not None:
        job, match_score_snapshot = await hydrate_job_from_posting(
            db,
            req.job_posting_id,
            user_id=prof.user_id,
            owner_id=user.id,
            raw_jd_override=req.raw_jd,
            company_override=req.company,
            title_override=req.title,
            source_url_override=req.source_url,
        )
    else:
        try:
            job = normalize_jd_input(
                job_id=_new_id("job"),
                user_id=prof.user_id,
                raw_text=req.raw_jd,
                company_override=req.company,
                title_override=req.title,
                source_url=req.source_url,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    active_client: LLMClient = (
        MockLLMClient(prof, job) if (req.use_mock or client is None) else client
    )
    return prof, job, active_client, match_score_snapshot


class TailorMatchedRequest(BaseModel):
    job_posting_ids: list[int] = Field(default_factory=list)
    limit: int = Field(default=5, ge=1, le=25)
    min_score: float = Field(default=65.0, ge=0.0, le=100.0)
    profile_id: str = ""
    use_mock: bool = False


async def _cleanup_stale_running_runs(db: AsyncSession, owner_id: int) -> None:
    """Mark stale running tailoring runs (>15m) as failed so they cannot block new runs."""
    now = utcnow()
    cutoff = now - timedelta(minutes=15)
    await db.execute(
        update(TailoringRunModel)
        .where(
            TailoringRunModel.owner_id == owner_id,
            TailoringRunModel.run_status == "running",
            TailoringRunModel.started_at < cutoff,
        )
        .values(
            run_status="failed",
            error_message="Interrupted or timed out (stale running >15m)",
            finished_at=now,
        )
    )
    await db.commit()


async def _supersede_resolved_failed_runs(db: AsyncSession, owner_id: int) -> None:
    """Mark failed tailoring runs as superseded when a completed run exists for the same job/profile."""
    completed = aliased(TailoringRunModel)
    resolved_exists = (
        select(completed.id)
        .where(
            completed.owner_id == TailoringRunModel.owner_id,
            completed.job_posting_id == TailoringRunModel.job_posting_id,
            or_(
                completed.profile_id == TailoringRunModel.profile_id,
                and_(completed.profile_id.is_(None), TailoringRunModel.profile_id.is_(None)),
            ),
            completed.run_status == "completed",
        )
        .exists()
    )
    await db.execute(
        update(TailoringRunModel)
        .where(
            TailoringRunModel.owner_id == owner_id,
            TailoringRunModel.run_status == "failed",
            TailoringRunModel.job_posting_id.is_not(None),
            resolved_exists,
        )
        .values(run_status="superseded")
    )
    await db.commit()


@router.get("/runs")
async def api_list_runs(
    status_filter: str | None = Query(default=None, alias="status"),
    run_status: str | None = Query(default=None),
    trigger_source: str | None = Query(default=None),
    min_match_score: float | None = Query(default=None),
    q: str | None = Query(default=None),
    job_posting_id: int | None = Query(default=None),
    include_summary: bool = Query(default=True),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await _cleanup_stale_running_runs(db, user.id)
    await _supersede_resolved_failed_runs(db, user.id)
    stmt = (
        select(
            TailoringRunModel,
            JobPosting.status.label("job_status"),
            JobPosting.apply_url.label("job_apply_url"),
            JobPosting.job_url.label("job_url"),
            JobPosting.locations_json.label("job_locations"),
            TailoringRunModel.result_json["remaining_gaps"].label("remaining_gaps"),
        )
        .options(
            load_only(
                TailoringRunModel.id,
                TailoringRunModel.company,
                TailoringRunModel.title,
                TailoringRunModel.started_at,
                TailoringRunModel.created_at,
                TailoringRunModel.application_status,
                TailoringRunModel.run_status,
                TailoringRunModel.current_stage,
                TailoringRunModel.coverage_score,
                TailoringRunModel.quality_score,
                TailoringRunModel.factual_status,
                TailoringRunModel.passes_used,
                TailoringRunModel.job_posting_id,
                TailoringRunModel.match_score_snapshot,
                TailoringRunModel.source_url,
                TailoringRunModel.trigger_source,
                TailoringRunModel.pdf_ready,
                TailoringRunModel.pdf_page_count,
                TailoringRunModel.error_message,
            )
        )
        .outerjoin(JobPosting, JobPosting.id == TailoringRunModel.job_posting_id)
        .where(TailoringRunModel.owner_id == user.id)
        .order_by(desc(TailoringRunModel.created_at))
    )
    if status_filter and status_filter.strip():
        stmt = stmt.where(TailoringRunModel.application_status == status_filter.strip())
    if run_status and run_status.strip():
        stmt = stmt.where(TailoringRunModel.run_status == run_status.strip())
    if trigger_source and trigger_source.strip():
        stmt = stmt.where(TailoringRunModel.trigger_source == trigger_source.strip())
    if job_posting_id is not None:
        stmt = stmt.where(TailoringRunModel.job_posting_id == job_posting_id)

    rows = (await db.execute(stmt)).all()

    # Fetch live match scores ONLY for runs missing match_score_snapshot (avoids 23k-row window scan)
    missing_job_ids = {
        r.job_posting_id
        for r, *_ in rows
        if r.job_posting_id is not None and r.match_score_snapshot is None
    }
    live_scores: dict[int, float] = {}
    if missing_job_ids:
        score_rows = (
            await db.execute(
                select(
                    JobMatch.job_posting_id,
                    JobMatch.total_score,
                )
                .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
                .where(
                    ResumeProfile.owner_id == user.id,
                    JobMatch.job_posting_id.in_(missing_job_ids),
                )
                .order_by(desc(JobMatch.scored_at), desc(JobMatch.id))
            )
        ).all()
        for jid, score in score_rows:
            if jid not in live_scores and score is not None:
                live_scores[jid] = float(score)

    q_low = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    for r, job_status, job_apply_url, job_url, job_locations, raw_gaps in rows:
        if q_low:
            hay = f"{r.company} {r.title} {r.id}".lower()
            if q_low not in hay:
                continue
        live_match_score = live_scores.get(r.job_posting_id) if r.job_posting_id else None
        effective_score = (
            float(r.match_score_snapshot)
            if r.match_score_snapshot is not None
            else live_match_score
        )
        if min_match_score is not None and (
            effective_score is None or effective_score < min_match_score
        ):
            continue
        remaining_gaps: list[str] = list(raw_gaps) if isinstance(raw_gaps, list) else []
        clean_pdf_exists = bool(r.pdf_ready) or (_run_dir(r.id) / "resume.clean.pdf").exists()
        items.append(
            {
                "run_id": r.id,
                "company": r.company,
                "title": r.title,
                "submitted_at": r.started_at.isoformat() if r.started_at else utc_iso(),
                "status": r.application_status,
                "run_status": r.run_status,
                "current_stage": r.current_stage,
                "coverage": r.coverage_score,
                "quality": r.quality_score,
                "factual_status": r.factual_status,
                "passes_used": r.passes_used,
                "remaining_gaps": remaining_gaps,
                "job_posting_id": r.job_posting_id,
                "job_match_score": effective_score,
                "job_status": job_status,
                "apply_url": job_apply_url or job_url or r.source_url or "",
                "locations": list(job_locations or []),
                "trigger_source": r.trigger_source or "manual",
                "pdf_ready": clean_pdf_exists,
                "pdf_page_count": r.pdf_page_count,
                "error_message": r.error_message,
            }
        )

    if not include_summary:
        return {
            "runs": items,
            "summary": {
                "total_runs": len(items),
                "completed_count": sum(1 for i in items if i["run_status"] == "completed"),
                "running_count": sum(1 for i in items if i["run_status"] == "running"),
                "failed_count": sum(1 for i in items if i["run_status"] == "failed"),
                "pdf_ready_count": sum(1 for i in items if i["pdf_ready"]),
                "applied_count": sum(
                    1 for i in items if i["status"] in ("Applied", "Interview", "Offer")
                ),
                "pending_65_jobs_count": 0,
            },
        }

    # Summary KPIs across all runs for THIS user + untailored >= 65% open eligible jobs
    all_runs_rows = (
        await db.execute(
            select(
                TailoringRunModel.run_status,
                TailoringRunModel.application_status,
                TailoringRunModel.pdf_ready,
            ).where(TailoringRunModel.owner_id == user.id)
        )
    ).all()
    tailored_job_ids_sq = (
        select(TailoringRunModel.job_posting_id)
        .where(
            TailoringRunModel.owner_id == user.id,
            TailoringRunModel.job_posting_id.is_not(None),
            TailoringRunModel.run_status.in_(("running", "completed")),
        )
        .distinct()
        .subquery("tailored_job_ids")
    )
    pending_65_count = int(
        (
            await db.execute(
                select(func.count(func.distinct(JobPosting.id)))
                .select_from(JobPosting)
                .join(JobMatch, JobMatch.job_posting_id == JobPosting.id)
                .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
                .outerjoin(
                    tailored_job_ids_sq,
                    tailored_job_ids_sq.c.job_posting_id == JobPosting.id,
                )
                .where(
                    ResumeProfile.owner_id == user.id,
                    JobPosting.status == "open",
                    JobPosting.location_eligibility == "eligible",
                    JobMatch.total_score >= 65.0,
                    tailored_job_ids_sq.c.job_posting_id.is_(None),
                )
            )
        ).scalar()
        or 0
    )

    summary = {
        "total_runs": len(all_runs_rows),
        "completed_count": sum(1 for rs, _, _ in all_runs_rows if rs == "completed"),
        "running_count": sum(1 for rs, _, _ in all_runs_rows if rs == "running"),
        "failed_count": sum(1 for rs, _, _ in all_runs_rows if rs == "failed"),
        "pdf_ready_count": sum(1 for _, _, pr in all_runs_rows if pr),
        "applied_count": sum(
            1 for _, app_s, _ in all_runs_rows if app_s in ("Applied", "Interview", "Offer")
        ),
        "pending_65_jobs_count": pending_65_count,
    }
    return {"runs": items, "summary": summary}


@router.post("/runs/tailor-matched", status_code=status.HTTP_202_ACCEPTED)
async def api_tailor_matched_jobs(
    body: TailorMatchedRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Queue one or more >= 65% matched scraped jobs for background ResumeForge tailoring."""
    from app.workers.forge_tasks import tailor_job_posting

    await _cleanup_stale_running_runs(db, user.id)
    target_ids = list(dict.fromkeys(body.job_posting_ids))
    if not target_ids:
        ranked_matches = (
            select(
                JobMatch.job_posting_id.label("job_posting_id"),
                JobMatch.total_score.label("total_score"),
                func.row_number()
                .over(
                    partition_by=JobMatch.job_posting_id,
                    order_by=(desc(JobMatch.scored_at), desc(JobMatch.id)),
                )
                .label("rn"),
            )
            .join(ResumeProfile, JobMatch.resume_profile_id == ResumeProfile.id)
            .where(ResumeProfile.owner_id == user.id)
            .subquery("tm_ranked_matches")
        )
        latest_match_sq = (
            select(
                ranked_matches.c.job_posting_id,
                ranked_matches.c.total_score,
            )
            .where(ranked_matches.c.rn == 1)
            .subquery("tm_latest_match")
        )
        tailored_sq = (
            select(TailoringRunModel.job_posting_id)
            .where(
                TailoringRunModel.owner_id == user.id,
                TailoringRunModel.job_posting_id.is_not(None),
                TailoringRunModel.run_status.in_(("running", "completed")),
            )
            .distinct()
            .subquery("tm_tailored")
        )
        res = await db.execute(
            select(JobPosting.id)
            .select_from(JobPosting)
            .join(latest_match_sq, latest_match_sq.c.job_posting_id == JobPosting.id)
            .outerjoin(tailored_sq, tailored_sq.c.job_posting_id == JobPosting.id)
            .where(
                JobPosting.status == "open",
                JobPosting.location_eligibility == "eligible",
                latest_match_sq.c.total_score >= body.min_score,
                tailored_sq.c.job_posting_id.is_(None),
            )
            .order_by(desc(latest_match_sq.c.total_score), desc(JobPosting.first_seen_at))
            .limit(body.limit)
        )
        target_ids = list(res.scalars().all())

    queued: list[int] = []
    for jid in target_ids:
        tailor_job_posting.delay(
            jid,
            profile_id=body.profile_id.strip() or None,
            owner_id=user.id,
            trigger_source="auto_65",
            use_mock=body.use_mock,
        )
        queued.append(jid)
    return {"queued": True, "count": len(queued), "job_posting_ids": queued}


@router.post("/runs/{run_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def api_retry_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Retry a failed tailoring run linked to a scraped job posting."""
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    if row.job_posting_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only runs linked to a scraped job posting can be retried automatically",
        )
    req = CreateRunRequest(
        profile_id=row.profile_id or "",
        job_posting_id=row.job_posting_id,
        company=row.company,
        title=row.title,
        source_url=row.source_url,
        raw_jd="",
        force_new=True,
    )
    return await api_start_run_async(req, user=user, db=db)


@router.post("/runs/preview-eval")
async def api_preview_eval(
    body: CreateRunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prof, job, client, _match_score = await _resolve_inputs(db, user, body)
    try:
        analysis = await analyze_jd(client, job)
        baseline = baseline_from_profile(prof, job)
        baseline_score = evaluate_all(prof, analysis, baseline, repair=False)
        plan = build_match_plan(prof, analysis, max_per_entry=4)
        initial_eval = await evaluate_sde2(
            client, "initial", prof, analysis, plan, render_plain_resume_text(baseline)
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    return {
        "profile": prof.model_dump(),
        "job": job.model_dump(),
        "analysis": analysis.model_dump(),
        "match_plan": plan.model_dump(),
        "baseline_score": baseline_score.model_dump(),
        "initial_eval": initial_eval.model_dump(),
        "model_used": client.model_name(),
    }


@router.post("/runs")
async def api_create_run_sync(
    body: CreateRunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prof, job, client, match_score_snapshot = await _resolve_inputs(db, user, body)
    run_id = _new_id("run")
    events: list[dict[str, Any]] = []

    def collect_event(ev: TraceEvent) -> None:
        events.append(ev.model_dump())

    try:
        res = await execute_pipeline(
            client,
            prof,
            job,
            PipelineOptions(
                run_id=run_id,
                run_dir=_run_dir(run_id),
                compile_pdf=False,
                clarification_answers=body.clarification_answers,
            ),
            trace_hook=collect_event,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    # Persist updated profile if Loop B clarified anything
    prof_row = await db.get(VerifiedCareerProfileModel, prof.id)
    if prof_row and prof_row.owner_id == user.id:
        prof_row.profile_json = prof.model_dump()
        prof_row.updated_at = utcnow()

    pdf_ready, pdf_page_count, compile_warn = _try_compile_both(run_id)
    row = TailoringRunModel(
        id=run_id,
        owner_id=user.id,
        profile_id=prof.id,
        job_posting_id=body.job_posting_id,
        company=job.company,
        title=job.title,
        source_url=job.source_url,
        application_status="Saved",
        run_status="completed",
        current_stage=4,
        model_used=client.model_name(),
        coverage_score=res.final_score.requirement_coverage.overall,
        quality_score=res.final_score.resume_quality.score,
        factual_status=res.final_score.factual_confidence.status,
        passes_used=res.passes_used,
        trigger_source="manual",
        match_score_snapshot=match_score_snapshot,
        pdf_ready=pdf_ready,
        pdf_page_count=pdf_page_count,
        compile_error=compile_warn or None,
        result_json=res.model_dump(),
        events_json=events,
        started_at=utcnow(),
        finished_at=utcnow(),
    )
    db.add(row)
    await db.flush()
    try:
        from app.services.notification_service import deliver_tailored_run_to_telegram

        await deliver_tailored_run_to_telegram(
            db,
            run_dir=str(_run_dir(run_id)),
            candidate_name=prof.basics.name or "Resume",
            company=job.company,
            title=job.title,
            coverage_score=res.final_score.requirement_coverage.overall,
            quality_score=res.final_score.resume_quality.score,
            match_score=match_score_snapshot,
            source_url=job.source_url,
            user_id=user.id,
        )
    except Exception as tg_exc:
        logger.warning("[Forge] Telegram delivery skipped/failed for %s: %s", run_id, tg_exc)
    return _build_run_detail_payload(row, compile_warn)


@router.post("/runs/start", status_code=status.HTTP_202_ACCEPTED)
async def api_start_run_async(
    body: CreateRunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prof, job, client, match_score_snapshot = await _resolve_inputs(db, user, body)

    await _cleanup_stale_running_runs(db, user.id)

    # Duplicate-run guard: reuse active running run for same (owner_id, job_posting_id, profile_id)
    if body.job_posting_id is not None and not body.force_new:
        existing_running = (
            await db.execute(
                select(TailoringRunModel)
                .where(
                    TailoringRunModel.owner_id == user.id,
                    TailoringRunModel.job_posting_id == body.job_posting_id,
                    TailoringRunModel.profile_id == prof.id,
                    TailoringRunModel.run_status == "running",
                )
                .order_by(desc(TailoringRunModel.started_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_running is not None:
            return {
                "run_id": existing_running.id,
                "status": existing_running.run_status,
                "model_used": existing_running.model_used,
                "reused": True,
            }

    run_id = _new_id("run")
    started_at = utc_iso()
    model_used = client.model_name()
    run_owner_id = user.id

    row = TailoringRunModel(
        id=run_id,
        owner_id=run_owner_id,
        profile_id=prof.id,
        job_posting_id=body.job_posting_id,
        company=job.company,
        title=job.title,
        source_url=job.source_url,
        application_status="Saved",
        run_status="running",
        current_stage=1,
        model_used=model_used,
        trigger_source="manual",
        match_score_snapshot=match_score_snapshot,
        events_json=[],
        started_at=utcnow(),
    )
    db.add(row)
    await db.commit()

    prog = RunProgress(
        run_id=run_id,
        company=job.company,
        title=job.title,
        model_used=model_used,
        status="running",
        current_stage=1,
        started_at=started_at,
        events=[],
    )
    _LIVE_PROGRESS[run_id] = prog

    async def _bg_worker() -> None:
        async def on_trace(ev: TraceEvent) -> None:
            _append_progress_event(prog, ev)

        try:
            res = await execute_pipeline(
                client,
                prof,
                job,
                PipelineOptions(
                    run_id=run_id,
                    run_dir=_run_dir(run_id),
                    compile_pdf=False,
                    clarification_answers=body.clarification_answers,
                ),
                trace_hook=on_trace,
            )
            pdf_ready, pdf_page_count, compile_warn = await asyncio.to_thread(
                _try_compile_both, run_id
            )

            for ev in prog.events:
                if ev.status == "running":
                    ev.status = "completed"

            async with AsyncSessionLocal() as bg_db:
                bg_row = await bg_db.get(TailoringRunModel, run_id)
                if bg_row:
                    bg_row.run_status = "completed"
                    bg_row.current_stage = 4
                    bg_row.coverage_score = res.final_score.requirement_coverage.overall
                    bg_row.quality_score = res.final_score.resume_quality.score
                    bg_row.factual_status = res.final_score.factual_confidence.status
                    bg_row.passes_used = res.passes_used
                    bg_row.pdf_ready = pdf_ready
                    bg_row.pdf_page_count = pdf_page_count
                    bg_row.compile_error = compile_warn or None
                    bg_row.result_json = res.model_dump()
                    bg_row.events_json = [e.model_dump() for e in prog.events]
                    bg_row.finished_at = utcnow()
                bg_prof = await bg_db.get(VerifiedCareerProfileModel, prof.id)
                if bg_prof:
                    bg_prof.profile_json = prof.model_dump()
                    bg_prof.updated_at = utcnow()
                await bg_db.commit()
                try:
                    from app.services.notification_service import deliver_tailored_run_to_telegram

                    await deliver_tailored_run_to_telegram(
                        bg_db,
                        run_dir=str(_run_dir(run_id)),
                        candidate_name=prof.basics.name or "Resume",
                        company=job.company,
                        title=job.title,
                        coverage_score=res.final_score.requirement_coverage.overall,
                        quality_score=res.final_score.resume_quality.score,
                        match_score=match_score_snapshot,
                        source_url=job.source_url,
                        user_id=run_owner_id,
                    )
                except Exception as tg_exc:
                    logger.warning(
                        "[Forge] Telegram delivery skipped/failed for %s: %s", run_id, tg_exc
                    )

            # Mark in-memory progress completed ONLY after DB commit succeeds so
            # immediate GET /runs/{run_id} never hits 409 Conflict.
            prog.current_stage = 4
            prog.finished_at = utc_iso()
            prog.status = "completed"
        except Exception as exc:
            logger.exception("[Forge] Background run %s failed", run_id)
            for ev in prog.events:
                if ev.status == "running":
                    ev.status = "failed"
            try:
                async with AsyncSessionLocal() as bg_db:
                    bg_row = await bg_db.get(TailoringRunModel, run_id)
                    if bg_row:
                        bg_row.run_status = "failed"
                        bg_row.error_message = str(exc)
                        bg_row.events_json = [e.model_dump() for e in prog.events]
                        bg_row.finished_at = utcnow()
                    await bg_db.commit()
            finally:
                prog.error = str(exc)
                prog.finished_at = utc_iso()
                prog.status = "failed"

    asyncio.create_task(_bg_worker())
    return {"run_id": run_id, "status": "running", "model_used": model_used}


@router.get("/runs/{run_id}/progress")
async def api_get_run_progress(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run progress not found")
    if run_id in _LIVE_PROGRESS:
        return _LIVE_PROGRESS[run_id].model_dump()
    return RunProgress(
        run_id=row.id,
        company=row.company,
        title=row.title,
        model_used=row.model_used,
        status=row.run_status,  # type: ignore[arg-type]
        current_stage=row.current_stage,
        started_at=row.started_at.isoformat() if row.started_at else utc_iso(),
        finished_at=row.finished_at.isoformat() if row.finished_at else "",
        events=[TraceEvent.model_validate(e) for e in (row.events_json or [])],
        error=row.error_message or "",
    ).model_dump()


@router.get("/runs/{run_id}")
async def api_get_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return _build_run_detail_payload(row)


@router.delete("/runs/{run_id}")
async def api_delete_run(
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    await db.delete(row)
    await db.flush()
    _LIVE_PROGRESS.pop(run_id, None)
    rdir = _run_dir(run_id)
    if rdir.exists():
        shutil.rmtree(rdir, ignore_errors=True)
    return {"deleted": run_id}


@router.patch("/runs/{run_id}/status")
async def api_patch_run_status(
    run_id: str,
    body: PatchRunStatusRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    row.application_status = body.status
    row.notes = body.notes
    row.updated_at = utcnow()
    await db.flush()
    return RunMeta(
        run_id=row.id,
        status=row.application_status,  # type: ignore[arg-type]
        notes=row.notes,
        updated_at=row.updated_at.isoformat(),
        job_posting_id=row.job_posting_id,
    ).model_dump()


@router.post("/runs/{run_id}/sync-structured")
async def api_sync_structured(
    run_id: str,
    body: SyncStructuredRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id or not row.result_json:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    res = TailoringRunResult.model_validate(row.result_json)
    prof_row = await db.get(VerifiedCareerProfileModel, res.tailored_resume.profile_id)
    if not prof_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    prof = VerifiedCareerProfile.model_validate(prof_row.profile_json)

    tailored = body.tailored_resume
    tailored.id = res.tailored_resume.id
    tailored.profile_id = res.tailored_resume.profile_id
    tailored.job_id = res.tailored_resume.job_id
    tailored.updated_at = utc_iso()

    score = evaluate_all(prof, res.analysis, tailored, repair=False)
    review_tex = render_latex(tailored, mode="review")
    clean_tex = render_latex(tailored, mode="clean")

    rdir = _run_dir(run_id)
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "resume.review.tex").write_text(review_tex, encoding="utf-8")
    (rdir / "resume.clean.tex").write_text(clean_tex, encoding="utf-8")

    msg = body.commit_message.strip() or (
        f"manual-edit: structured sync (cov={score.requirement_coverage.overall:.1f} qual={score.resume_quality.score:.1f})"
    )
    h = GitDiffStore.open(rdir / "history").commit_version(
        tailored.model_dump_json(indent=2), review_tex, clean_tex, msg
    )
    res.commit_hashes.append(h)
    res.tailored_resume = tailored
    res.final_score = score

    row.result_json = res.model_dump()
    row.coverage_score = score.requirement_coverage.overall
    row.quality_score = score.resume_quality.score
    row.factual_status = score.factual_confidence.status
    row.updated_at = utcnow()
    await db.flush()

    pdf_ready, pdf_page_count, compile_warn = _try_compile_both(run_id)
    row.pdf_ready = pdf_ready
    row.pdf_page_count = pdf_page_count
    row.compile_error = compile_warn or None
    await db.flush()
    return _build_run_detail_payload(row, compile_warn)


@router.post("/runs/{run_id}/sync-latex")
async def api_sync_latex(
    run_id: str,
    body: SyncLatexRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id or not row.result_json:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    try:
        validate_sandbox_source(body.review_tex)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    res = TailoringRunResult.model_validate(row.result_json)
    prof_row = await db.get(VerifiedCareerProfileModel, res.tailored_resume.profile_id)
    if not prof_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    prof = VerifiedCareerProfile.model_validate(prof_row.profile_json)

    plain = extract_plain_text(body.review_tex)
    score = evaluate_latex_text(prof, res.analysis, res.tailored_resume, plain)
    clean_tex = body.clean_tex.strip() or strip_review_macros_for_clean(body.review_tex)

    rdir = _run_dir(run_id)
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "resume.review.tex").write_text(body.review_tex, encoding="utf-8")
    (rdir / "resume.clean.tex").write_text(clean_tex, encoding="utf-8")

    msg = body.commit_message.strip() or (
        f"manual-edit: raw LaTeX edit (cov={score.requirement_coverage.overall:.1f} qual={score.resume_quality.score:.1f})"
    )
    h = GitDiffStore.open(rdir / "history").commit_version(
        res.tailored_resume.model_dump_json(indent=2), body.review_tex, clean_tex, msg
    )
    res.commit_hashes.append(h)
    res.final_score = score

    row.result_json = res.model_dump()
    row.coverage_score = score.requirement_coverage.overall
    row.quality_score = score.resume_quality.score
    row.factual_status = score.factual_confidence.status
    row.updated_at = utcnow()
    await db.flush()

    pdf_ready, pdf_page_count, compile_warn = _try_compile_both(run_id)
    row.pdf_ready = pdf_ready
    row.pdf_page_count = pdf_page_count
    row.compile_error = compile_warn or None
    await db.flush()
    return _build_run_detail_payload(row, compile_warn)


@router.post("/runs/{run_id}/compile")
async def api_compile_pdf(
    run_id: str,
    mode: str = Query(default="review"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    target_mode = "clean" if mode == "clean" else "review"
    rdir = _run_dir(run_id)
    tex_path = rdir / f"resume.{target_mode}.tex"
    if not tex_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="LaTeX file not found")
    try:
        comp = compile_to_pdf(
            tex_path.read_text(encoding="utf-8"),
            f"resume.{target_mode}",
            rdir,
        )
    except NoLatexCompilerError as exc:
        raise HTTPException(status_code=status.HTTP_424_FAILED_DEPENDENCY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    if target_mode == "clean":
        row.pdf_ready = True
        row.pdf_page_count = comp.page_count
        row.compile_error = None
        await db.commit()
    return {
        "compiler": comp.compiler,
        "pdf_path": comp.pdf_path,
        "log": comp.log,
        "duration": f"{comp.duration_ms}ms",
    }


@router.get("/runs/{run_id}/pdf")
async def api_download_pdf(
    run_id: str,
    mode: str = Query(default="clean"),
    download: str = Query(default="0"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    target_mode = "review" if mode == "review" else "clean"
    pdf_path = _run_dir(run_id) / f"resume.{target_mode}.pdf"
    if not pdf_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Compiled PDF for mode {target_mode!r} is not available",
        )
    headers = {}
    if download == "1":
        headers["Content-Disposition"] = f'attachment; filename="{run_id}-{target_mode}.pdf"'
    return FileResponse(path=pdf_path, media_type="application/pdf", headers=headers)


@router.get("/runs/{run_id}/tex")
async def api_download_tex(
    run_id: str,
    mode: str = Query(default="clean"),
    download: str = Query(default="0"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    target_mode = "review" if mode == "review" else "clean"
    tex_path = _run_dir(run_id) / f"resume.{target_mode}.tex"
    if not tex_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="LaTeX file not found")
    headers = {}
    if download == "1":
        headers["Content-Disposition"] = f'attachment; filename="{run_id}-{target_mode}.tex"'
    return FileResponse(
        path=tex_path, media_type="application/x-tex; charset=utf-8", headers=headers
    )


@router.get("/runs/{run_id}/diff")
async def api_unified_diff(
    run_id: str,
    from_rev: str = Query(default="", alias="from"),
    to_rev: str = Query(default="", alias="to"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    hist_dir = _run_dir(run_id) / "history"
    if not hist_dir.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Git history not found")
    git_store = GitDiffStore.open(hist_dir)
    if not from_rev or not to_rev:
        revs = git_store.history()
        if len(revs) < 2:
            return {"from": from_rev, "to": to_rev, "diff": ""}
        to_rev = revs[0].hash
        from_rev = revs[-1].hash
    try:
        diff_text = git_store.unified_diff(from_rev, to_rev)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"from": from_rev, "to": to_rev, "diff": diff_text}


@router.post("/runs/{run_id}/rollback")
async def api_rollback(
    run_id: str,
    body: RollbackRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or row.owner_id != user.id or not row.result_json:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    rdir = _run_dir(run_id)
    hist_dir = rdir / "history"
    if not hist_dir.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Git history not found")

    git_store = GitDiffStore.open(hist_dir)
    try:
        new_hash = git_store.rollback_to_revision(body.target_rev)
        raw_json, review_tex = git_store.read_at_revision(new_hash)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    restored = TailoredResume.model_validate(json.loads(raw_json))
    clean_tex = strip_review_macros_for_clean(review_tex)
    (rdir / "resume.review.tex").write_text(review_tex, encoding="utf-8")
    (rdir / "resume.clean.tex").write_text(clean_tex, encoding="utf-8")

    res = TailoringRunResult.model_validate(row.result_json)
    prof_row = await db.get(VerifiedCareerProfileModel, res.tailored_resume.profile_id)
    if prof_row:
        prof = VerifiedCareerProfile.model_validate(prof_row.profile_json)
        res.final_score = evaluate_all(prof, res.analysis, restored, repair=False)

    res.tailored_resume = restored
    res.commit_hashes.append(new_hash)
    row.result_json = res.model_dump()
    row.coverage_score = res.final_score.requirement_coverage.overall
    row.quality_score = res.final_score.resume_quality.score
    row.factual_status = res.final_score.factual_confidence.status
    row.updated_at = utcnow()
    await db.flush()

    pdf_ready, pdf_page_count, compile_warn = _try_compile_both(run_id)
    row.pdf_ready = pdf_ready
    row.pdf_page_count = pdf_page_count
    row.compile_error = compile_warn or None
    await db.flush()
    return _build_run_detail_payload(row, compile_warn)
