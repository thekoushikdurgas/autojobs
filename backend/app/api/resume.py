"""Resume profile upload, versioning, and re-scoring endpoints (strictly per-user)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.auth import User
from app.schemas import ResumeProfileCreateRequest, ResumeProfileResponse
from app.services.resume_service import (
    activate_resume_version,
    create_resume_version,
    extract_text_from_upload,
    get_active_resume,
    list_resume_versions,
    parse_resume_text,
    trigger_rescore_and_invalidate_cache,
)

router = APIRouter(prefix="/api/v1/resume", tags=["resume"])


@router.get("", response_model=ResumeProfileResponse | None)
async def api_get_active_resume(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeProfileResponse | None:
    profile = await get_active_resume(db, owner_id=user.id)
    return ResumeProfileResponse.model_validate(profile) if profile else None


@router.get("/versions", response_model=list[ResumeProfileResponse])
async def api_list_resume_versions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ResumeProfileResponse]:
    versions = await list_resume_versions(db, owner_id=user.id)
    return [ResumeProfileResponse.model_validate(v) for v in versions]


@router.post("", response_model=ResumeProfileResponse, status_code=status.HTTP_201_CREATED)
async def api_create_resume_version(
    body: ResumeProfileCreateRequest,
    user: User = Depends(get_current_user),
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
        owner_id=user.id,
    )
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return ResumeProfileResponse.model_validate(profile)


@router.post("/upload", response_model=ResumeProfileResponse, status_code=status.HTTP_201_CREATED)
async def api_upload_resume(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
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
        owner_id=user.id,
    )
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return ResumeProfileResponse.model_validate(profile)


@router.post("/{profile_id}/activate", response_model=ResumeProfileResponse)
async def api_activate_resume_version(
    profile_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeProfileResponse:
    profile = await activate_resume_version(db, profile_id, owner_id=user.id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Resume version not found"
        )
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return ResumeProfileResponse.model_validate(profile)


@router.post("/sync-from-forge", response_model=ResumeProfileResponse)
async def api_sync_resume_from_forge(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResumeProfileResponse:
    """Sync the active ResumeForge VerifiedCareerProfile into AutoJobs's active ResumeProfile and queue rescore."""
    from sqlalchemy import desc, select

    from app.api.forge import sync_verified_profile_to_autojobs
    from app.forge.schemas import VerifiedCareerProfile
    from app.models.forge import VerifiedCareerProfileModel

    row = (
        await db.execute(
            select(VerifiedCareerProfileModel)
            .where(VerifiedCareerProfileModel.owner_id == user.id)
            .order_by(
                desc(VerifiedCareerProfileModel.is_active),
                desc(VerifiedCareerProfileModel.updated_at),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No verified ResumeForge profile found to sync",
        )
    prof = VerifiedCareerProfile.model_validate(row.profile_json)
    synced = await sync_verified_profile_to_autojobs(db, prof, owner_id=user.id)
    await db.commit()
    trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return ResumeProfileResponse.model_validate(synced)


@router.post("/rescore")
async def api_trigger_rescore(
    user: User = Depends(get_current_user),
) -> dict[str, bool]:
    queued = trigger_rescore_and_invalidate_cache(owner_id=user.id)
    return {"queued": queued}
