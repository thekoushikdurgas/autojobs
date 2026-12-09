"""Shared FastAPI dependencies (multi-user authentication, RBAC, and DB access)."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.auth import User
from app.services.auth_service import decode_access_token
from app.services.cache import api_cache


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    payload = decode_access_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session subject",
        )

    async def _load_user() -> User | None:
        row = await db.get(User, user_id)
        if row is None:
            return None
        return User(
            id=row.id,
            username=row.username,
            email=row.email,
            full_name=row.full_name,
            role=row.role,
            is_active=row.is_active,
            password_hash=row.password_hash,
            created_at=row.created_at,
        )

    try:
        user = await api_cache.get_or_load(f"auth:user:{user_id}", 30.0, _load_user)
    except TimeoutError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database temporarily unavailable, please retry",
        )
    if user is None or not user.is_active:
        api_cache.invalidate(f"auth:user:{user_id}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or disabled",
        )
    return user


async def require_admin(
    user: User = Depends(get_current_user),
) -> User:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )
    return user


# Fail-closed alias: any endpoint still referencing get_current_admin remains admin-only
get_current_admin = require_admin
