"""Admin-only user account management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import asc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin
from app.database import get_db
from app.models.auth import User
from app.schemas import AdminUserUpdateRequest, UserResponse
from app.services.cache import api_cache

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("", response_model=list[UserResponse])
async def api_list_users(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[UserResponse]:
    async def _load() -> list[UserResponse]:
        res = await db.execute(select(User).order_by(asc(User.id)))
        return [UserResponse.model_validate(u) for u in res.scalars().all()]

    return await api_cache.get_or_load("users:list", 30.0, _load)


@router.patch("/{user_id}", response_model=UserResponse)
async def api_update_user(
    user_id: int,
    body: AdminUserUpdateRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    target = await db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    demoting_admin = target.role == "admin" and body.role is not None and body.role != "admin"
    deactivating_admin = target.role == "admin" and target.is_active and body.is_active is False

    if demoting_admin or deactivating_admin:
        active_admin_count = int(
            (
                await db.execute(
                    select(func.count(User.id)).where(
                        User.role == "admin",
                        User.is_active.is_(True),
                    )
                )
            ).scalar()
            or 0
        )
        if active_admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot demote or deactivate the last active administrator.",
            )
        if target.id == admin.id and deactivating_admin:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own administrator account.",
            )

    if body.role is not None:
        target.role = body.role
    if body.is_active is not None:
        target.is_active = body.is_active
    if body.full_name is not None:
        target.full_name = body.full_name.strip() or None

    await db.commit()
    await db.refresh(target)
    api_cache.invalidate(f"auth:user:{user_id}")
    api_cache.invalidate("users:list")
    return UserResponse.model_validate(target)
