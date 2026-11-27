"""Resume profile upload, versioning, and re-scoring endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin
from app.database import get_db
from app.models.auth import AdminUser
from app.schemas import ResumeProfileCreateRequest, ResumeProfileResponse
from app.services.resume_service import (
    activate_resume_version,
    create_resume_version,
    extract_text_from_upload,
    get_active_resume,
    list_resume_versions,
    parse_resume_text,
)

router = APIRouter(prefix="/api/v1/resume", tags=["resume"])


@router.get("", response_model=ResumeProfileResponse | None)
async def api_get_active_resume(
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> ResumeProfileResponse | None:
    profile = await get_active_resume(db)
    return ResumeProfileResponse.model_validate(profile) if profile else None


@router.get("/versions", response_model=list[ResumeProfileResponse])
async def api_list_resume_versions(
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ResumeProfileResponse]:
    versions = await list_resume_versions(db)
    return [ResumeProfileResponse.model_validate(v) for v in versions]


@router.post("", response_model=ResumeProfileResponse, status_code=status.HTTP_201_CREATED)
async def api_create_resume_version(
    body: ResumeProfileCreateRequest,
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> ResumeProfileResponse:
    profile = await create_resume_version(
        db,
        raw_text=body.raw_text,
        skills=body.skills,
        responsibilities=body.responsibilities,
        target_titles=body.target_titles,
        years_of_experience=body.years_of_experience,
        education=body.education,
        owner_id=admin.id,
    )
    return ResumeProfileResponse.model_validate(profile)


@router.post("/upload", response_model=ResumeProfileResponse, status_code=status.HTTP_201_CREATED)
async def api_upload_resume(
    file: UploadFile = File(...),
    admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> ResumeProfileResponse:
    raw_bytes = await file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Resume file exceeds 5 MB limit",
        )
    try:
        text = extract_text_from_upload(file.filename or "resume.txt", raw_bytes)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not parse uploaded resume file: {exc}",
        )
    if not text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract text from uploaded resume",
        )
    parsed = parse_resume_text(text)
    profile = await create_resume_version(
        db,
        raw_text=text,
        skills=parsed["skills"],
        responsibilities=parsed["responsibilities"],
        target_titles=parsed["target_titles"],
        years_of_experience=parsed["years_of_experience"],
        education=parsed["education"],
        filename=file.filename,
        owner_id=admin.id,
    )
    return ResumeProfileResponse.model_validate(profile)


@router.post("/{profile_id}/activate", response_model=ResumeProfileResponse)
async def api_activate_resume_version(
    profile_id: int,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> ResumeProfileResponse:
    profile = await activate_resume_version(db, profile_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume version not found")
    return ResumeProfileResponse.model_validate(profile)


@router.post("/rescore")
async def api_trigger_rescore(
    _admin: AdminUser = Depends(get_current_admin),
) -> dict[str, bool]:
    from app.workers.process_tasks import rescore_all_open_jobs

    rescore_all_open_jobs.delay()
    return {"queued": True}
