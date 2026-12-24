"""Company and career-source management API endpoints."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models.auth import User
from app.models.monitoring import MonitoringRun
from app.schemas import (
    CompanyCreateRequest,
    CompanyResponse,
    CompanySourceResponse,
    CompanyUpdateRequest,
    MonitoringRunResponse,
)
from app.services.cache import api_cache
from app.services.company_service import (
    create_company,
    get_company,
    import_companies_payload,
    list_companies,
    update_company,
)
from app.services.settings_service import get_all_settings
from app.services.url_safety import UnsafeURLError

router = APIRouter(prefix="/api/v1/companies", tags=["companies"])


def _company_to_response(
    company: Any, global_interval_sec: int, *, include_config: bool = True
) -> CompanyResponse:
    """Serialize Company while injecting global default base interval for sources without one."""
    if not include_config:
        sources = [
            CompanySourceResponse(
                id=src.id,
                company_id=src.company_id,
                source_type=src.source_type,
                source_url=src.source_url,
                config_json={
                    "_adaptive_backoff": {"base_interval_seconds": global_interval_sec}
                },
                is_enabled=src.is_enabled,
                last_attempt_at=src.last_attempt_at,
                last_success_at=src.last_success_at,
                last_error=src.last_error,
                consecutive_failures=src.consecutive_failures,
                last_raw_html_hash=src.last_raw_html_hash,
                last_listing_hash=src.last_listing_hash,
            )
            for src in (getattr(company, "sources", []) or [])
        ]
        return CompanyResponse(
            id=company.id,
            name=company.name,
            slug=company.slug,
            careers_url=company.careers_url,
            is_enabled=company.is_enabled,
            notes=company.notes,
            created_at=company.created_at,
            updated_at=company.updated_at,
            sources=sources,
        )

    for src in getattr(company, "sources", []) or []:
        cfg = dict(src.config_json or {})
        backoff = (
            dict(cfg.get("_adaptive_backoff") or {})
            if isinstance(cfg.get("_adaptive_backoff"), dict)
            else {}
        )
        if "poll_interval_seconds" not in cfg and "base_interval_seconds" not in backoff:
            backoff["base_interval_seconds"] = global_interval_sec
            cfg["_adaptive_backoff"] = backoff
            # Attach transient copy on instance only for response serialization (no DB mutation)
            src.__dict__["config_json"] = cfg
    return CompanyResponse.model_validate(company)


@router.get("", response_model=list[CompanyResponse])
async def api_list_companies(
    include_config: bool = Query(default=False),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyResponse]:
    async def _load() -> list[CompanyResponse]:
        app_cfg = await get_all_settings(db)
        global_interval = int(app_cfg.get("monitoring_interval_seconds", 300))
        companies = await list_companies(db, include_config=include_config)
        return [
            _company_to_response(c, global_interval, include_config=include_config)
            for c in companies
        ]

    cache_key = "companies:list:full" if include_config else "companies:list"
    return await api_cache.get_or_load(cache_key, 300.0, _load)


@router.post("", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
async def api_create_company(
    body: CompanyCreateRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CompanyResponse:
    try:
        company = await create_company(
            db,
            name=body.name,
            careers_url=body.careers_url,
            source_type=body.source_type,
            config_json=body.config_json,
            poll_interval_seconds=body.poll_interval_seconds,
            is_enabled=body.is_enabled,
            notes=body.notes,
            owner_id=admin.id,
        )
    except (ValueError, UnsafeURLError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    app_cfg = await get_all_settings(db)
    global_interval = int(app_cfg.get("monitoring_interval_seconds", 300))
    await db.commit()
    api_cache.invalidate_prefix("companies:")
    api_cache.invalidate_prefix("monitoring:")
    return _company_to_response(company, global_interval)


@router.post("/import")
async def api_import_companies(
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    raw = await file.read()
    if len(raw) > settings.MAX_IMPORT_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Import file exceeds 10 MB limit",
        )
    try:
        result = await import_companies_payload(
            db,
            filename=file.filename or "companies.csv",
            raw_bytes=raw,
            owner_id=admin.id,
        )
    except (ValueError, UnsafeURLError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    await db.commit()
    api_cache.invalidate_prefix("companies:")
    api_cache.invalidate_prefix("monitoring:")
    return result


@router.get("/{company_id}", response_model=CompanyResponse)
async def api_get_company(
    company_id: int,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CompanyResponse:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    app_cfg = await get_all_settings(db)
    global_interval = int(app_cfg.get("monitoring_interval_seconds", 300))
    return _company_to_response(company, global_interval)


@router.patch("/{company_id}", response_model=CompanyResponse)
async def api_update_company(
    company_id: int,
    body: CompanyUpdateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CompanyResponse:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    try:
        updated = await update_company(
            db,
            company,
            name=body.name,
            careers_url=body.careers_url,
            is_enabled=body.is_enabled,
            notes=body.notes,
            source_type=body.source_type,
            config_json=body.config_json,
            poll_interval_seconds=body.poll_interval_seconds,
        )
    except (ValueError, UnsafeURLError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    app_cfg = await get_all_settings(db)
    global_interval = int(app_cfg.get("monitoring_interval_seconds", 300))
    await db.commit()
    api_cache.invalidate_prefix("companies:")
    api_cache.invalidate_prefix("monitoring:")
    return _company_to_response(updated, global_interval)


@router.delete(
    "/{company_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def api_delete_company(
    company_id: int,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    await db.delete(company)
    await db.commit()
    api_cache.invalidate_prefix("companies:")
    api_cache.invalidate_prefix("monitoring:")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{company_id}/runs", response_model=list[MonitoringRunResponse])
async def api_company_runs(
    company_id: int,
    limit: int = 30,
    sort_by: str = Query(default="started_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MonitoringRunResponse]:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    source_ids = [s.id for s in company.sources]
    if not source_ids:
        return []
    order_fn = asc if sort_dir == "asc" else desc
    sort_map = {
        "started_at": MonitoringRun.started_at,
        "status": func.lower(MonitoringRun.status),
        "duration_ms": MonitoringRun.duration_ms,
        "jobs_discovered": MonitoringRun.jobs_discovered,
        "jobs_inserted": MonitoringRun.jobs_inserted,
        "error_message": func.lower(MonitoringRun.error_message),
    }
    sort_col = sort_map.get((sort_by or "started_at").strip().lower(), MonitoringRun.started_at)
    result = await db.execute(
        select(MonitoringRun)
        .where(MonitoringRun.company_source_id.in_(source_ids))
        .order_by(order_fn(sort_col).nullslast(), desc(MonitoringRun.id))
        .limit(min(max(limit, 1), 100))
    )
    runs = result.scalars().all()
    src_map = {s.id: s.source_type for s in company.sources}
    return [
        MonitoringRunResponse(
            id=r.id,
            company_source_id=r.company_source_id,
            company_name=company.name,
            source_type=src_map.get(r.company_source_id),
            status=r.status,
            started_at=r.started_at,
            finished_at=r.finished_at,
            duration_ms=r.duration_ms,
            jobs_discovered=r.jobs_discovered,
            jobs_inserted=r.jobs_inserted,
            jobs_updated=r.jobs_updated,
            jobs_closed=r.jobs_closed,
            jobs_reposted=r.jobs_reposted,
            error_message=r.error_message,
        )
        for r in runs
    ]


@router.post("/{company_id}/check-now")
async def api_trigger_company_check(
    company_id: int,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    if not company.sources:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Company has no sources"
        )

    from app.workers.monitor_tasks import monitor_company_source

    await db.commit()
    enqueued: list[int] = []
    for source in company.sources:
        monitor_company_source.delay(source.id)
        enqueued.append(source.id)
    return {"queued_source_ids": enqueued}
