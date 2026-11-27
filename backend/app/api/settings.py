"""Application settings endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin
from app.database import get_db
from app.models.auth import AdminUser
from app.schemas import SettingsUpdateRequest
from app.services.settings_service import get_all_settings, update_settings

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


@router.get("")
async def api_get_settings(
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await get_all_settings(db)


@router.patch("")
async def api_update_settings(
    body: SettingsUpdateRequest,
    _admin: AdminUser = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    patch = body.model_dump(exclude_none=True)
    try:
        return await update_settings(db, patch)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
