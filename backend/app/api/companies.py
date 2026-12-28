"""Company and career-source management API endpoints."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.config import settings
from app.database import get_db
from app.models.auth import User
from app.models.job import JobPosting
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
    add_company_source,
    create_company,
    delete_company_source,
    get_company,
    import_companies_payload,
    list_companies,
    update_company,
    update_company_source,
)
from app.services.discovery_service import (
    discover_career_sources_detailed,
    run_incremental_discovery_batch,
)
from app.services.settings_service import get_all_settings
from app.services.url_safety import UnsafeURLError

router = APIRouter(prefix="/api/v1/companies", tags=["companies"])


class CompanySourceCreateRequest(BaseModel):
    source_url: str = Field(..., min_length=8, max_length=1024)
    source_type: str | None = None
    config_json: dict[str, Any] = Field(default_factory=dict)
    poll_interval_seconds: int | None = Field(default=None, ge=30, le=86400)
    is_enabled: bool = True


class CompanySourceUpdateRequest(BaseModel):
    source_url: str | None = Field(default=None, min_length=8, max_length=1024)
    source_type: str | None = None
    config_json: dict[str, Any] | None = None
    poll_interval_seconds: int | None = Field(default=None, ge=30, le=86400)
    is_enabled: bool | None = None


class DiscoverBatchRequest(BaseModel):
    company_ids: list[int] | None = None
    batch_size: int | None = Field(default=None, ge=1, le=100)
    revalidate_days: int | None = Field(default=None, ge=1, le=365)
    auto_add: bool = True


async def _load_company_job_counts(
    db: AsyncSession, company_ids: list[int], source_ids: list[int]
) -> tuple[dict[int, int], dict[int, int]]:
    company_counts: dict[int, int] = {}
    if company_ids:
        rows = (
            await db.execute(
                select(JobPosting.company_id, func.count(JobPosting.id))
                .where(JobPosting.company_id.in_(company_ids))
                .group_by(JobPosting.company_id)
            )
        ).all()
        company_counts = {int(cid): int(cnt) for cid, cnt in rows}
    source_open_counts: dict[int, int] = {}
    if source_ids:
        rows = (
            await db.execute(
                select(JobPosting.company_source_id, func.count(JobPosting.id))
                .where(
                    JobPosting.company_source_id.in_(source_ids),
                    JobPosting.status == "open",
                )
                .group_by(JobPosting.company_source_id)
            )
        ).all()
        source_open_counts = {int(sid): int(cnt) for sid, cnt in rows}
    return company_counts, source_open_counts


def _company_to_response(
    company: Any,
    global_interval_sec: int,
    *,
    include_config: bool = True,
    company_job_counts: dict[int, int] | None = None,
    source_open_job_counts: dict[int, int] | None = None,
) -> CompanyResponse:
    """Serialize Company while injecting global default base interval for sources without one."""
    c_counts = company_job_counts or {}
    s_counts = source_open_job_counts or {}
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
                open_jobs_count=s_counts.get(src.id, 0),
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
            total_jobs_count=c_counts.get(company.id, 0),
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
    resp = CompanyResponse.model_validate(company)
    resp.total_jobs_count = c_counts.get(company.id, 0)
    for src_resp in resp.sources:
        src_resp.open_jobs_count = s_counts.get(src_resp.id, 0)
    return resp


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
        company_ids = [c.id for c in companies]
        source_ids = [s.id for c in companies for s in (getattr(c, "sources", []) or [])]
        company_job_counts, source_open_job_counts = await _load_company_job_counts(
            db, company_ids, source_ids
        )
        return [
            _company_to_response(
                c,
                global_interval,
                include_config=include_config,
                company_job_counts=company_job_counts,
                source_open_job_counts=source_open_job_counts,
            )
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


@router.post("/discover-batch")
async def api_discover_companies_batch(
    body: DiscoverBatchRequest | None = None,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    req = body or DiscoverBatchRequest()
    result = await run_incremental_discovery_batch(
        db,
        revalidate_days=req.revalidate_days or settings.CAREER_DISCOVERY_REVALIDATE_DAYS,
        batch_size=req.batch_size or settings.DISCOVERY_BATCH_SIZE,
        company_ids=req.company_ids,
        auto_add=req.auto_add,
    )
    if result.get("newly_discovered_sources_added"):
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
    source_ids = [s.id for s in (getattr(company, "sources", []) or [])]
    company_job_counts, source_open_job_counts = await _load_company_job_counts(
        db, [company.id], source_ids
    )
    return _company_to_response(
        company,
        global_interval,
        company_job_counts=company_job_counts,
        source_open_job_counts=source_open_job_counts,
    )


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
    source_ids = [s.id for s in (getattr(updated, "sources", []) or [])]
    company_job_counts, source_open_job_counts = await _load_company_job_counts(
        db, [updated.id], source_ids
    )
    return _company_to_response(
        updated,
        global_interval,
        company_job_counts=company_job_counts,
        source_open_job_counts=source_open_job_counts,
    )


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


@router.post("/{company_id}/sources", response_model=CompanySourceResponse, status_code=status.HTTP_201_CREATED)
async def api_add_company_source(
    company_id: int,
    body: CompanySourceCreateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CompanySourceResponse:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    try:
        src = await add_company_source(
            db,
            company,
            source_url=body.source_url,
            source_type=body.source_type,
            config_json=body.config_json,
            poll_interval_seconds=body.poll_interval_seconds,
            is_enabled=body.is_enabled,
        )
    except (ValueError, UnsafeURLError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    await db.commit()
    api_cache.invalidate_prefix("companies:")
    api_cache.invalidate_prefix("monitoring:")
    _, source_open_job_counts = await _load_company_job_counts(db, [], [src.id])
    resp = CompanySourceResponse.model_validate(src)
    resp.open_jobs_count = source_open_job_counts.get(src.id, 0)
    return resp


@router.patch("/{company_id}/sources/{source_id}", response_model=CompanySourceResponse)
async def api_update_company_source(
    company_id: int,
    source_id: int,
    body: CompanySourceUpdateRequest,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> CompanySourceResponse:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    try:
        src = await update_company_source(
            db,
            company,
            source_id,
            source_url=body.source_url,
            source_type=body.source_type,
            config_json=body.config_json,
            poll_interval_seconds=body.poll_interval_seconds,
            is_enabled=body.is_enabled,
        )
    except (ValueError, UnsafeURLError) as exc:
        code = status.HTTP_404_NOT_FOUND if "not found" in str(exc).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(exc))
    await db.commit()
    api_cache.invalidate_prefix("companies:")
    api_cache.invalidate_prefix("monitoring:")
    _, source_open_job_counts = await _load_company_job_counts(db, [], [src.id])
    resp = CompanySourceResponse.model_validate(src)
    resp.open_jobs_count = source_open_job_counts.get(src.id, 0)
    return resp


@router.delete(
    "/{company_id}/sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def api_delete_company_source(
    company_id: int,
    source_id: int,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    try:
        await delete_company_source(db, company, source_id)
    except ValueError as exc:
        code = status.HTTP_404_NOT_FOUND if "not found" in str(exc).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=str(exc))
    await db.commit()
    api_cache.invalidate_prefix("companies:")
    api_cache.invalidate_prefix("monitoring:")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{company_id}/discover-sources")
async def api_discover_company_sources(
    company_id: int,
    auto_add: bool = Query(default=False),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    company = await get_company(db, company_id)
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    try:
        report = await discover_career_sources_detailed(
            company.careers_url,
            company_name=company.name,
        )
    except UnsafeURLError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    added_source_ids: list[int] = []
    if auto_add and report.discovered:
        for item in report.discovered:
            try:
                src = await add_company_source(
                    db,
                    company,
                    source_url=item.source_url,
                    source_type=item.source_type,
                )
                added_source_ids.append(src.id)
                company.sources.append(src)
            except ValueError:
                continue
        if added_source_ids:
            await db.commit()
            api_cache.invalidate_prefix("companies:")
            api_cache.invalidate_prefix("monitoring:")

    return {
        "company_id": company.id,
        "discovered": [
            {
                "source_url": d.source_url,
                "source_type": d.source_type,
                "confidence": d.confidence,
                "discovered_from": d.discovered_from,
                "redirected_from": d.redirected_from,
                "final_url": d.final_url,
                "portal_category": d.portal_category,
                "ownership_verified": d.ownership_verified,
            }
            for d in report.discovered
        ],
        "rejected_sources": [
            {
                "source_url": r.source_url,
                "source_type": r.source_type,
                "discovered_from": r.discovered_from,
                "reason": r.reason,
            }
            for r in report.rejected
        ],
        "detected_unsupported_ats": [
            {
                "source_url": u.source_url,
                "source_type": u.source_type,
                "confidence": u.confidence,
                "discovered_from": u.discovered_from,
            }
            for u in report.detected_unsupported_ats
        ],
        "redirect_detected": report.redirect_detected,
        "redirected_from": report.redirected_from,
        "final_url": report.final_url,
        "added_source_ids": added_source_ids,
    }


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
    from app.workers.scheduler_tasks import (
        acquire_source_dispatch_lock,
        clear_source_dispatch_lock,
    )

    await db.commit()
    enqueued: list[int] = []
    skipped: list[int] = []
    failed_to_queue: list[int] = []
    for source in company.sources:
        if not acquire_source_dispatch_lock(source.id):
            skipped.append(source.id)
            continue
        try:
            monitor_company_source.delay(source.id)
            enqueued.append(source.id)
        except Exception:
            clear_source_dispatch_lock(source.id)
            failed_to_queue.append(source.id)
    return {
        "queued_source_ids": enqueued,
        "skipped_already_queued_ids": skipped,
        "failed_to_queue_ids": failed_to_queue,
        "broker_unavailable": bool(failed_to_queue),
    }
