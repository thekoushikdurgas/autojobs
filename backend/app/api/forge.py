"""FastAPI REST endpoints for ResumeForge tailoring, verified profiles, LaTeX/PDF, Git diff, and LLM settings."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin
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
)
from app.forge.matcher import build_match_plan
from app.forge.pipeline import PipelineOptions, execute_pipeline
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
    get_providers_config,
    remove_provider_key,
    update_forge_settings,
    upsert_provider_endpoint,
)
from app.forge.validator import baseline_from_profile, evaluate_all, evaluate_latex_text
from app.models.auth import AdminUser
from app.models.base import utcnow
from app.models.forge import TailoringRunModel, VerifiedCareerProfileModel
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


def _extract_resume_from_req(
    resume_base64: str, resume_filename: str, resume_text: str
) -> str:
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


def _try_compile_both(run_id: str) -> str:
    try:
        info = detect_compiler()
    except NoLatexCompilerError as exc:
        return str(exc)
    rdir = _run_dir(run_id)
    for mode in ("review", "clean"):
        tex_path = rdir / f"resume.{mode}.tex"
        if not tex_path.exists():
            continue
        try:
            compile_to_pdf(
                tex_path.read_text(encoding="utf-8"),
                f"resume.{mode}",
                rdir,
                compiler_override=info.name,
            )
        except Exception as exc:
            return str(exc)
    return ""


def _build_run_detail_payload(
    row: TailoringRunModel, compile_warn: str = ""
) -> dict[str, Any]:
    if not row.result_json:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Run {row.id} has not completed yet (status={row.run_status})",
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
        "compile_error": compile_warn,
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
    raw_jd: str
    model: str = ""
    use_mock: bool = False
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
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    comp_name = ""
    try:
        comp_name = detect_compiler().name
    except NoLatexCompilerError:
        comp_name = ""

    cfg = await get_providers_config(db)
    default_model = str(cfg.get("default_model") or "unconfigured")
    default_provider = ""
    available_models: list[str] = []
    for p_name, prov in (cfg.get("providers") or {}).items():
        for m in (prov.get("models") or {}).keys():
            available_models.append(m)
            if m == default_model:
                default_provider = p_name
    available_models.sort()
    return {
        "status": "ok",
        "default_model": default_model,
        "default_provider": default_provider,
        "available_models": available_models,
        "latex_compiler": comp_name,
    }


@router.get("/settings")
async def api_get_forge_settings(
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await build_settings_response(db)


@router.put("/settings")
async def api_put_forge_settings(
    body: ForgeSettingsUpdateRequest,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await update_forge_settings(
        db,
        default_model=body.default_model,
        ollama_num_ctx=body.ollama_num_ctx,
        temperature=body.temperature,
    )


@router.post("/settings/providers")
async def api_upsert_provider(
    body: ProviderUpsertRequest,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await upsert_provider_endpoint(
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
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/settings/providers/{provider}/key")
async def api_delete_provider_key(
    provider: str,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await remove_provider_key(db, provider)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


# ---------------------------------------------------------------------------
# Verified Career Profiles
# ---------------------------------------------------------------------------


@router.get("/profiles")
async def api_list_profiles(
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(VerifiedCareerProfileModel).order_by(desc(VerifiedCareerProfileModel.updated_at))
        )
    ).scalars().all()
    return {"profiles": [r.profile_json for r in rows]}


@router.get("/profiles/{profile_id}")
async def api_get_profile(
    profile_id: str,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return row.profile_json


@router.put("/profiles/{profile_id}")
async def api_put_profile(
    profile_id: str,
    profile: VerifiedCareerProfile,
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    profile.id = profile_id
    if not profile.user_id:
        profile.user_id = admin.username
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    profile.version = (row.version + 1) if row else 1
    profile.updated_at = utc_iso()
    payload = profile.model_dump()

    if row is None:
        row = VerifiedCareerProfileModel(
            id=profile_id,
            owner_id=admin.id,
            version=profile.version,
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
    return payload


@router.delete("/profiles/{profile_id}")
async def api_delete_profile(
    profile_id: str,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    await db.delete(row)
    await db.flush()
    return {"deleted": profile_id}


@router.post("/profiles/import")
async def api_import_profile(
    body: ProfileImportRequest,
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    pid = body.profile_id.strip() or _new_id("profile")
    try:
        if body.analyze_with_llm and not body.use_mock and not body.raw_content.strip().startswith("{"):
            resolved = await resolve_model_from_db(db, body.model)
            client = OpenAICompatibleClient(resolved)
            parsed = await parse_profile_with_llm(
                client=client,
                profile_id=pid,
                user_id=admin.username,
                name_override=body.candidate_name,
                raw_text=body.raw_content,
                auto_verify=body.auto_verify,
            )
        else:
            parsed = parse_profile_deterministic(
                profile_id=pid,
                user_id=admin.username,
                name_override=body.candidate_name,
                raw_content=body.raw_content,
                auto_verify=body.auto_verify,
            )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    payload = parsed.model_dump()
    row = VerifiedCareerProfileModel(
        id=pid,
        owner_id=admin.id,
        version=parsed.version,
        candidate_name=parsed.basics.name,
        profile_json=payload,
    )
    db.add(row)
    await db.flush()
    return payload


@router.post("/profiles/import-pdf")
async def api_import_profile_pdf(
    file: UploadFile = File(...),
    profile_id: str = Form(""),
    candidate_name: str = Form(""),
    auto_verify: str = Form("true"),
    analyze_with_llm: str = Form("true"),
    use_mock: str = Form("false"),
    model: str = Form(""),
    admin: AdminUser = Depends(get_current_admin),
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
            resolved = await resolve_model_from_db(db, model)
            client = OpenAICompatibleClient(resolved)
            parsed = await parse_profile_with_llm(
                client=client,
                profile_id=pid,
                user_id=admin.username,
                name_override=candidate_name,
                raw_text=raw_text,
                auto_verify=do_verify,
            )
        else:
            parsed = parse_profile_deterministic(
                profile_id=pid,
                user_id=admin.username,
                name_override=candidate_name,
                raw_content=raw_text,
                auto_verify=do_verify,
            )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))

    payload = parsed.model_dump()
    row = VerifiedCareerProfileModel(
        id=pid,
        owner_id=admin.id,
        version=parsed.version,
        candidate_name=parsed.basics.name,
        profile_json=payload,
    )
    db.add(row)
    await db.flush()
    return payload


@router.post("/profiles/{profile_id}/sync-to-autojobs")
async def api_sync_profile_to_autojobs(
    profile_id: str,
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Bridge a ResumeForge VerifiedCareerProfile into AutoJobs's active ResumeProfile matcher."""
    row = await db.get(VerifiedCareerProfileModel, profile_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    prof = VerifiedCareerProfile.model_validate(row.profile_json)

    skills = prof.all_skills()
    responsibilities = [
        b.text for w in prof.work for b in w.bullets if b.verified and b.text.strip()
    ]
    target_titles = list(
        dict.fromkeys(
            t for t in ([prof.basics.headline] + [w.title for w in prof.work]) if t.strip()
        )
    )
    education = [
        " - ".join(p for p in (ed.degree, ed.field, ed.institution) if p)
        for ed in prof.education
    ]
    raw_lines = [
        prof.basics.name,
        prof.basics.headline,
        prof.basics.summary,
        "Skills: " + ", ".join(skills),
        *responsibilities,
    ]
    created = await create_resume_version(
        db,
        raw_text="\n".join(line for line in raw_lines if line),
        skills=skills,
        responsibilities=responsibilities,
        target_titles=target_titles or ["Software Engineer"],
        years_of_experience=max(1.0, float(len(prof.work) * 1.5)),
        education=education,
        filename=f"forge-sync-{prof.id}.json",
        owner_id=admin.id,
    )
    return {
        "synced": True,
        "autojobs_resume_id": created.id,
        "autojobs_resume_version": created.version,
        "skills_count": len(skills),
    }


# ---------------------------------------------------------------------------
# Tailoring Runs
# ---------------------------------------------------------------------------


async def _resolve_inputs(
    db: AsyncSession,
    admin: AdminUser,
    req: CreateRunRequest,
) -> tuple[VerifiedCareerProfile, JobPostingInput, LLMClient]:
    resume_text = _extract_resume_from_req(
        req.resume_base64, req.resume_filename, req.resume_text
    )

    client: LLMClient | None = None
    if not req.use_mock:
        try:
            resolved = await resolve_model_from_db(db, req.model)
            client = OpenAICompatibleClient(resolved)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if resume_text:
        pid = _new_id("profile")
        if req.use_mock or client is None:
            prof = parse_profile_deterministic(
                profile_id=pid,
                user_id=admin.username,
                name_override=req.candidate_name,
                raw_content=resume_text,
                auto_verify=True,
            )
        else:
            prof = await parse_profile_with_llm(
                client=client,
                profile_id=pid,
                user_id=admin.username,
                name_override=req.candidate_name,
                raw_text=resume_text,
                auto_verify=True,
            )
        db.add(
            VerifiedCareerProfileModel(
                id=prof.id,
                owner_id=admin.id,
                version=prof.version,
                candidate_name=prof.basics.name,
                profile_json=prof.model_dump(),
            )
        )
        await db.flush()
    else:
        if not req.profile_id.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Upload a resume PDF or select a verified profile_id",
            )
        row = await db.get(VerifiedCareerProfileModel, req.profile_id.strip())
        if not row:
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
    return prof, job, active_client


@router.get("/runs")
async def api_list_runs(
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    job_posting_id: int | None = Query(default=None),
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(TailoringRunModel).order_by(desc(TailoringRunModel.created_at))
    if status_filter and status_filter.strip():
        stmt = stmt.where(TailoringRunModel.application_status == status_filter.strip())
    if job_posting_id is not None:
        stmt = stmt.where(TailoringRunModel.job_posting_id == job_posting_id)

    rows = (await db.execute(stmt)).scalars().all()
    q_low = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    for r in rows:
        if q_low:
            hay = f"{r.company} {r.title} {r.id}".lower()
            if q_low not in hay:
                continue
        remaining_gaps: list[str] = []
        if isinstance(r.result_json, dict):
            remaining_gaps = list(r.result_json.get("remaining_gaps") or [])
        items.append(
            {
                "run_id": r.id,
                "company": r.company,
                "title": r.title,
                "submitted_at": r.started_at.isoformat() if r.started_at else utc_iso(),
                "status": r.application_status,
                "run_status": r.run_status,
                "coverage": r.coverage_score,
                "quality": r.quality_score,
                "factual_status": r.factual_status,
                "passes_used": r.passes_used,
                "remaining_gaps": remaining_gaps,
                "job_posting_id": r.job_posting_id,
            }
        )
    return {"runs": items}


@router.post("/runs/preview-eval")
async def api_preview_eval(
    body: CreateRunRequest,
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prof, job, client = await _resolve_inputs(db, admin, body)
    try:
        analysis = await analyze_jd(client, job)
        baseline = baseline_from_profile(prof, job)
        baseline_score = evaluate_all(prof, analysis, baseline, repair=False)
        plan = build_match_plan(prof, analysis, max_per_entry=4)
        initial_eval = await evaluate_sde2(
            client, "initial", prof, analysis, plan, prof.basics.summary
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
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prof, job, client = await _resolve_inputs(db, admin, body)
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
    if prof_row:
        prof_row.profile_json = prof.model_dump()
        prof_row.updated_at = utcnow()

    row = TailoringRunModel(
        id=run_id,
        owner_id=admin.id,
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
        result_json=res.model_dump(),
        events_json=events,
        started_at=utcnow(),
        finished_at=utcnow(),
    )
    db.add(row)
    await db.flush()
    compile_warn = _try_compile_both(run_id)
    return _build_run_detail_payload(row, compile_warn)


@router.post("/runs/start", status_code=status.HTTP_202_ACCEPTED)
async def api_start_run_async(
    body: CreateRunRequest,
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    prof, job, client = await _resolve_inputs(db, admin, body)
    run_id = _new_id("run")
    started_at = utc_iso()
    model_used = client.model_name()

    row = TailoringRunModel(
        id=run_id,
        owner_id=admin.id,
        profile_id=prof.id,
        job_posting_id=body.job_posting_id,
        company=job.company,
        title=job.title,
        source_url=job.source_url,
        application_status="Saved",
        run_status="running",
        current_stage=1,
        model_used=model_used,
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
            _try_compile_both(run_id)

            prog.status = "completed"
            prog.current_stage = 4
            prog.finished_at = utc_iso()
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
                    bg_row.result_json = res.model_dump()
                    bg_row.events_json = [e.model_dump() for e in prog.events]
                    bg_row.finished_at = utcnow()
                bg_prof = await bg_db.get(VerifiedCareerProfileModel, prof.id)
                if bg_prof:
                    bg_prof.profile_json = prof.model_dump()
                    bg_prof.updated_at = utcnow()
                await bg_db.commit()
        except Exception as exc:
            logger.exception("[Forge] Background run %s failed", run_id)
            prog.status = "failed"
            prog.error = str(exc)
            prog.finished_at = utc_iso()
            for ev in prog.events:
                if ev.status == "running":
                    ev.status = "failed"
            async with AsyncSessionLocal() as bg_db:
                bg_row = await bg_db.get(TailoringRunModel, run_id)
                if bg_row:
                    bg_row.run_status = "failed"
                    bg_row.error_message = str(exc)
                    bg_row.events_json = [e.model_dump() for e in prog.events]
                    bg_row.finished_at = utcnow()
                await bg_db.commit()

    asyncio.create_task(_bg_worker())
    return {"run_id": run_id, "status": "running", "model_used": model_used}


@router.get("/runs/{run_id}/progress")
async def api_get_run_progress(
    run_id: str,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if run_id in _LIVE_PROGRESS:
        return _LIVE_PROGRESS[run_id].model_dump()
    row = await db.get(TailoringRunModel, run_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run progress not found")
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
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
    return _build_run_detail_payload(row)


@router.delete("/runs/{run_id}")
async def api_delete_run(
    run_id: str,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = await db.get(TailoringRunModel, run_id)
    if not row:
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
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row:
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
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or not row.result_json:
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

    compile_warn = _try_compile_both(run_id)
    return _build_run_detail_payload(row, compile_warn)


@router.post("/runs/{run_id}/sync-latex")
async def api_sync_latex(
    run_id: str,
    body: SyncLatexRequest,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or not row.result_json:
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

    compile_warn = _try_compile_both(run_id)
    return _build_run_detail_payload(row, compile_warn)


@router.post("/runs/{run_id}/compile")
async def api_compile_pdf(
    run_id: str,
    mode: str = Query(default="review"),
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row:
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
    _admin: AdminUser = Depends(get_current_admin),
) -> FileResponse:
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
    _admin: AdminUser = Depends(get_current_admin),
) -> FileResponse:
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
    _admin: AdminUser = Depends(get_current_admin),
) -> dict[str, Any]:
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
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    row = await db.get(TailoringRunModel, run_id)
    if not row or not row.result_json:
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

    compile_warn = _try_compile_both(run_id)
    return _build_run_detail_payload(row, compile_warn)
