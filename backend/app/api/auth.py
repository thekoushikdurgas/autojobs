"""Multi-user authentication, registration, and self-profile endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.config import settings
from app.database import get_db
from app.models.auth import User
from app.schemas import LoginRequest, ProfileUpdateRequest, RegisterRequest, UserResponse
from app.services.auth_service import (
    EMAIL_RE,
    authenticate_user,
    check_login_rate_limit,
    clear_login_failures,
    create_access_token,
    hash_password,
    record_login_failure,
    register_user,
    verify_password,
)
from app.services.cache import api_cache

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _client_host(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _client_key(request: Request, username: str) -> str:
    return f"{_client_host(request)}:{username.strip().lower()}"


def _set_session_cookie(response: Response, user: User) -> None:
    token = create_access_token(user.id, user.username, user.role)
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE or settings.is_production,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    rl_key = f"register:{_client_host(request)}"
    allowed, retry_after = check_login_rate_limit(rl_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many registration attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        user = await register_user(
            db,
            username=body.username,
            email=body.email,
            password=body.password,
            full_name=body.full_name,
        )
    except ValueError as exc:
        record_login_failure(rl_key)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    await db.commit()
    _set_session_cookie(response, user)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=UserResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    rl_key = _client_key(request, body.username)
    allowed, retry_after = check_login_rate_limit(rl_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    user = await authenticate_user(db, body.username, body.password)
    if user is None:
        record_login_failure(rl_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password",
        )

    clear_login_failures(rl_key)
    await db.commit()
    _set_session_cookie(response, user)
    return UserResponse.model_validate(user)


@router.post("/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
    )
    return {"ok": True}


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(user)


@router.patch("/me", response_model=UserResponse)
async def update_me(
    body: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    user = await db.get(User, current_user.id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found")
    if body.full_name is not None:
        user.full_name = body.full_name.strip() or None

    if body.email is not None:
        clean_email = body.email.strip().lower()
        if clean_email and not EMAIL_RE.match(clean_email):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please enter a valid email address.",
            )
        if clean_email:
            dup = (
                await db.execute(
                    select(User.id).where(
                        func.lower(User.email) == clean_email,
                        User.id != user.id,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="An account with that email already exists.",
                )
        user.email = clean_email or None

    if body.new_password is not None:
        if not body.current_password or not verify_password(
            body.current_password, user.password_hash
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )
        user.password_hash = hash_password(body.new_password)

    await db.commit()
    await db.refresh(user)
    api_cache.invalidate(f"auth:user:{user.id}")
    api_cache.invalidate("users:list")
    return UserResponse.model_validate(user)
