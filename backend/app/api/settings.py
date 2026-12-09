"""Application settings endpoints (personal settings per user + system settings for admins)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.auth import User
from app.schemas import SettingsUpdateRequest
from app.services.cache import api_cache
from app.services.settings_service import get_all_settings, update_settings

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


@router.get("")
async def api_get_settings(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await api_cache.get_or_load(
        f"settings:{user.id}",
        30.0,
        lambda: get_all_settings(db, user_id=user.id),
    )


@router.patch("")
async def api_update_settings(
    body: SettingsUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    patch = body.model_dump(exclude_none=True)
    try:
        result = await update_settings(
            db,
            patch,
            user_id=user.id,
            is_admin=(user.role == "admin"),
        )
        await db.commit()
        api_cache.invalidate(f"settings:{user.id}")
        api_cache.invalidate_prefix("settings:")
        api_cache.invalidate_prefix("companies:")
        api_cache.invalidate_prefix("notifications:")
        return result
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
