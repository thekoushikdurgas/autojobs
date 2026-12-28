"""Company and career-source management including validated CSV/JSON import."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from slugify import slugify
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from app.models.company import Company, CompanySource
from app.services.maintenance_service import (
    compute_effective_interval_seconds,
    get_source_base_interval_seconds,
    reset_adaptive_backoff,
)
from app.services.url_safety import UnsafeURLError, canonicalize_url, validate_public_url

VALID_SOURCE_TYPES = {
    "nvidia",
    "google",
    "workday",
    "eightfold",
    "greenhouse",
    "lever",
    "ashby",
    "smartrecruiters",
    "generic_json",
    "generic_html",
    "playwright",
}


def _infer_source_type(name: str, url: str, explicit: str | None = None) -> str:
    if explicit and explicit.strip().lower() in VALID_SOURCE_TYPES:
        return explicit.strip().lower()
    lowered = f"{name} {url}".lower()
    if "eightfold.ai" in lowered:
        return "eightfold"
    if "nvidia" in lowered:
        return "nvidia"
    if (
        "google.com/about/careers" in lowered
        or "careers.google.com" in lowered
        or name.strip().lower() == "google"
    ):
        return "google"
    if "myworkdayjobs.com" in lowered or "myworkdaysite.com" in lowered:
        return "workday"
    if "greenhouse.io" in lowered:
        return "greenhouse"
    if "lever.co" in lowered:
        return "lever"
    if "ashbyhq.com" in lowered:
        return "ashby"
    if "smartrecruiters.com" in lowered:
        return "smartrecruiters"
    return "generic_html"


async def list_companies(
    db: AsyncSession, *, include_config: bool = False
) -> list[Company]:
    source_cols = [
        CompanySource.id,
        CompanySource.company_id,
        CompanySource.source_type,
        CompanySource.source_url,
        CompanySource.is_enabled,
        CompanySource.last_attempt_at,
        CompanySource.last_success_at,
        CompanySource.last_error,
        CompanySource.consecutive_failures,
        CompanySource.last_raw_html_hash,
        CompanySource.last_listing_hash,
    ]
    if include_config:
        source_cols.append(CompanySource.config_json)

    result = await db.execute(
        select(Company)
        .options(
            load_only(
                Company.id,
                Company.name,
                Company.slug,
                Company.careers_url,
                Company.is_enabled,
                Company.notes,
                Company.created_at,
                Company.updated_at,
            ),
            selectinload(Company.sources).load_only(*source_cols),
        )
        .order_by(Company.name.asc())
    )
    return list(result.scalars().all())


async def get_company(db: AsyncSession, company_id: int) -> Company | None:
    result = await db.execute(
        select(Company).options(selectinload(Company.sources)).where(Company.id == company_id)
    )
    return result.scalar_one_or_none()


async def create_company(
    db: AsyncSession,
    *,
    name: str,
    careers_url: str,
    source_type: str | None = None,
    config_json: dict[str, Any] | None = None,
    poll_interval_seconds: int | None = None,
    is_enabled: bool = True,
    notes: str | None = None,
    owner_id: int | None = None,
) -> Company:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Company name is required")

    valid_url = validate_public_url(careers_url)
    base_slug = slugify(clean_name) or "company"

    existing = await db.execute(select(Company).where(Company.slug == base_slug))
    if existing.scalar_one_or_none() is not None:
        raise ValueError(f"Company with slug '{base_slug}' already exists")

    canon_new = canonicalize_url(valid_url)
    existing_urls = (
        await db.execute(select(CompanySource.source_url))
    ).scalars().all()
    if any(canonicalize_url(u) == canon_new for u in existing_urls):
        raise ValueError(f"Careers URL '{valid_url}' is already registered")

    resolved_type = _infer_source_type(clean_name, valid_url, source_type)

    company = Company(
        owner_id=owner_id,
        name=clean_name,
        slug=base_slug,
        careers_url=valid_url,
        is_enabled=is_enabled,
        notes=notes,
    )
    db.add(company)
    await db.flush()

    source_cfg = dict(config_json or {})
    if poll_interval_seconds is not None:
        source_cfg["poll_interval_seconds"] = int(poll_interval_seconds)
    if "_adaptive_backoff" not in source_cfg:
        source_cfg = reset_adaptive_backoff(
            source_cfg,
            base_interval_sec=get_source_base_interval_seconds(source_cfg, 300),
            reason="init",
        )

    source = CompanySource(
        company_id=company.id,
        source_type=resolved_type,
        source_url=valid_url,
        config_json=source_cfg,
        is_enabled=is_enabled,
    )
    db.add(source)
    await db.flush()
    return await get_company(db, company.id)  # type: ignore[return-value]


async def update_company(
    db: AsyncSession,
    company: Company,
    *,
    name: str | None = None,
    careers_url: str | None = None,
    is_enabled: bool | None = None,
    notes: str | None = None,
    source_type: str | None = None,
    config_json: dict[str, Any] | None = None,
    poll_interval_seconds: int | None = None,
) -> Company:
    if name is not None:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Company name cannot be empty")
        company.name = clean_name
    if careers_url is not None:
        valid_url = validate_public_url(careers_url)
        company.careers_url = valid_url
        if company.sources:
            company.sources[0].source_url = valid_url
    if notes is not None:
        company.notes = notes
    if source_type is not None and company.sources:
        st = source_type.strip().lower()
        if st not in VALID_SOURCE_TYPES:
            raise ValueError(f"Invalid source_type: {source_type}")
        company.sources[0].source_type = st
    if config_json is not None and company.sources:
        prev_cfg = dict(company.sources[0].config_json or {})
        merged_cfg = dict(config_json)
        # Preserve internal adaptive backoff state and individual interval unless explicitly overwritten
        if "_adaptive_backoff" not in merged_cfg and "_adaptive_backoff" in prev_cfg:
            merged_cfg["_adaptive_backoff"] = prev_cfg["_adaptive_backoff"]
        if (
            "poll_interval_seconds" not in merged_cfg
            and poll_interval_seconds is None
            and "poll_interval_seconds" in prev_cfg
        ):
            merged_cfg["poll_interval_seconds"] = prev_cfg["poll_interval_seconds"]
        company.sources[0].config_json = merged_cfg
    if poll_interval_seconds is not None:
        for src in company.sources:
            cfg = dict(src.config_json or {})
            cfg["poll_interval_seconds"] = int(poll_interval_seconds)
            prev_backoff = cfg.get("_adaptive_backoff")
            streak = (
                int(prev_backoff.get("unproductive_streak", 0))
                if isinstance(prev_backoff, dict)
                else 0
            )
            eff = compute_effective_interval_seconds(
                int(poll_interval_seconds), cfg, src.consecutive_failures or 0
            )
            mult = int(prev_backoff.get("multiplier", 1)) if isinstance(prev_backoff, dict) else 1
            cfg["_adaptive_backoff"] = {
                "unproductive_streak": streak,
                "multiplier": mult,
                "base_interval_seconds": int(poll_interval_seconds),
                "effective_interval_seconds": eff,
                "reason": "interval_updated",
            }
            src.config_json = cfg
    if is_enabled is not None:
        company.is_enabled = is_enabled
        for src in company.sources:
            src.is_enabled = is_enabled
            if is_enabled:
                src.consecutive_failures = 0
                src.last_error = None
                src.config_json = reset_adaptive_backoff(
                    src.config_json,
                    base_interval_sec=get_source_base_interval_seconds(src.config_json, 300),
                    reason="reset_reenabled",
                )

    await db.flush()
    return await get_company(db, company.id)  # type: ignore[return-value]


async def add_company_source(
    db: AsyncSession,
    company: Company,
    *,
    source_url: str,
    source_type: str | None = None,
    config_json: dict[str, Any] | None = None,
    poll_interval_seconds: int | None = None,
    is_enabled: bool = True,
) -> CompanySource:
    """Attach an additional career-page source to an existing Company."""
    valid_url = validate_public_url(source_url)
    canon_new = canonicalize_url(valid_url)
    for existing_src in company.sources or []:
        if canonicalize_url(existing_src.source_url) == canon_new:
            raise ValueError(f"Source URL already registered for {company.name}: {valid_url}")
    other_urls = (
        await db.execute(
            select(CompanySource.source_url).where(CompanySource.company_id != company.id)
        )
    ).scalars().all()
    if any(canonicalize_url(u) == canon_new for u in other_urls):
        raise ValueError(f"Source URL '{valid_url}' is already registered on another company")

    resolved_type = _infer_source_type(company.name, valid_url, source_type)
    source_cfg = dict(config_json or {})
    if poll_interval_seconds is not None:
        source_cfg["poll_interval_seconds"] = int(poll_interval_seconds)
    if "_adaptive_backoff" not in source_cfg:
        source_cfg = reset_adaptive_backoff(
            source_cfg,
            base_interval_sec=get_source_base_interval_seconds(source_cfg, 300),
            reason="init",
        )

    source = CompanySource(
        company_id=company.id,
        source_type=resolved_type,
        source_url=valid_url,
        config_json=source_cfg,
        is_enabled=is_enabled,
    )
    db.add(source)
    await db.flush()
    return source


async def update_company_source(
    db: AsyncSession,
    company: Company,
    source_id: int,
    *,
    source_url: str | None = None,
    source_type: str | None = None,
    config_json: dict[str, Any] | None = None,
    poll_interval_seconds: int | None = None,
    is_enabled: bool | None = None,
) -> CompanySource:
    """Update a specific CompanySource belonging to a Company."""
    source = next((s for s in (company.sources or []) if s.id == source_id), None)
    if source is None:
        raise ValueError(f"Source {source_id} not found for company {company.id}")

    old_url = source.source_url
    if source_url is not None:
        valid_url = validate_public_url(source_url)
        canon_new = canonicalize_url(valid_url)
        for other in company.sources or []:
            if other.id != source_id and canonicalize_url(other.source_url) == canon_new:
                raise ValueError(f"Source URL already registered for {company.name}: {valid_url}")
        other_company_urls = (
            await db.execute(
                select(CompanySource.source_url).where(CompanySource.company_id != company.id)
            )
        ).scalars().all()
        if any(canonicalize_url(u) == canon_new for u in other_company_urls):
            raise ValueError(f"Source URL '{valid_url}' is already registered on another company")
        source.source_url = valid_url
        if company.careers_url == old_url:
            company.careers_url = valid_url

    if source_type is not None:
        st = source_type.strip().lower()
        if st not in VALID_SOURCE_TYPES:
            raise ValueError(f"Invalid source_type: {source_type}")
        source.source_type = st

    if config_json is not None:
        prev_cfg = dict(source.config_json or {})
        merged_cfg = dict(config_json)
        if "_adaptive_backoff" not in merged_cfg and "_adaptive_backoff" in prev_cfg:
            merged_cfg["_adaptive_backoff"] = prev_cfg["_adaptive_backoff"]
        if (
            "poll_interval_seconds" not in merged_cfg
            and poll_interval_seconds is None
            and "poll_interval_seconds" in prev_cfg
        ):
            merged_cfg["poll_interval_seconds"] = prev_cfg["poll_interval_seconds"]
        source.config_json = merged_cfg

    if poll_interval_seconds is not None:
        cfg = dict(source.config_json or {})
        cfg["poll_interval_seconds"] = int(poll_interval_seconds)
        prev_backoff = cfg.get("_adaptive_backoff")
        streak = (
            int(prev_backoff.get("unproductive_streak", 0))
            if isinstance(prev_backoff, dict)
            else 0
        )
        eff = compute_effective_interval_seconds(
            int(poll_interval_seconds), cfg, source.consecutive_failures or 0
        )
        mult = int(prev_backoff.get("multiplier", 1)) if isinstance(prev_backoff, dict) else 1
        cfg["_adaptive_backoff"] = {
            "unproductive_streak": streak,
            "multiplier": mult,
            "base_interval_seconds": int(poll_interval_seconds),
            "effective_interval_seconds": eff,
            "reason": "interval_updated",
        }
        source.config_json = cfg

    if is_enabled is not None:
        source.is_enabled = is_enabled
        if is_enabled:
            source.consecutive_failures = 0
            source.last_error = None
            source.config_json = reset_adaptive_backoff(
                source.config_json,
                base_interval_sec=get_source_base_interval_seconds(source.config_json, 300),
                reason="reset_reenabled",
            )
            company.is_enabled = True
        elif not any(s.is_enabled for s in (company.sources or [])):
            company.is_enabled = False

    await db.flush()
    return source


async def delete_company_source(
    db: AsyncSession,
    company: Company,
    source_id: int,
) -> None:
    """Remove a CompanySource while ensuring at least one source remains on the Company."""
    sources = list(company.sources or [])
    target = next((s for s in sources if s.id == source_id), None)
    if target is None:
        raise ValueError(f"Source {source_id} not found for company {company.id}")
    if len(sources) <= 1:
        raise ValueError("Cannot delete the last remaining source for a company")

    await db.delete(target)
    await db.flush()
    remaining = [s for s in sources if s.id != source_id]
    if remaining and company.careers_url == target.source_url:
        company.careers_url = remaining[0].source_url
    await db.flush()


async def import_companies_payload(
    db: AsyncSession,
    *,
    filename: str,
    raw_bytes: bytes,
    owner_id: int | None = None,
) -> dict[str, Any]:
    """Parse and import companies from CSV or JSON, preserving valid rows when others fail."""
    text = raw_bytes.decode("utf-8-sig", errors="replace").strip()
    if not text:
        raise ValueError("Uploaded file is empty")

    rows: list[tuple[int, dict[str, Any]]] = []
    lower_name = (filename or "").lower()
    if lower_name.endswith(".json") or text.startswith("[") or text.startswith("{"):
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "companies" in parsed:
            parsed = parsed["companies"]
        if not isinstance(parsed, list):
            raise ValueError("JSON import must be an array of company objects")
        for idx, item in enumerate(parsed, start=1):
            if not isinstance(item, dict):
                rows.append((idx, {"__invalid__": "Row is not a JSON object"}))
            else:
                rows.append((idx, item))
    else:
        reader = csv.DictReader(io.StringIO(text))
        for idx, item in enumerate(reader, start=2):
            rows.append(
                (idx, {str(k).strip().lower(): v for k, v in item.items() if k is not None})
            )

    existing_companies = await db.execute(select(Company.id, Company.slug, Company.careers_url))
    slug_to_company_id: dict[str, int] = {}
    seen_urls: set[str] = set()
    for cid, slug, url in existing_companies.all():
        slug_to_company_id[slug] = cid
        seen_urls.add(canonicalize_url(url))

    existing_sources = await db.execute(select(CompanySource.source_url))
    for (s_url,) in existing_sources.all():
        seen_urls.add(canonicalize_url(s_url))

    imported: list[dict[str, Any]] = []
    skipped_duplicates: list[dict[str, Any]] = []
    invalid_rows: list[dict[str, Any]] = []

    for row_num, raw in rows:
        if "__invalid__" in raw:
            invalid_rows.append({"row": row_num, "reason": raw["__invalid__"]})
            continue

        name = str(raw.get("name") or raw.get("company") or raw.get("company_name") or "").strip()
        careers_url = str(
            raw.get("careers_url") or raw.get("source_url") or raw.get("url") or ""
        ).strip()
        source_type = str(raw.get("source_type") or "").strip() or None
        notes = str(raw.get("notes") or "").strip() or None
        raw_enabled = raw.get("is_enabled", True)
        is_enabled = (
            raw_enabled
            if isinstance(raw_enabled, bool)
            else str(raw_enabled).strip().lower() not in ("false", "0", "no", "paused")
        )

        config_json: dict[str, Any] = {}
        raw_cfg = raw.get("config_json") or raw.get("config")
        if isinstance(raw_cfg, dict):
            config_json = raw_cfg
        elif isinstance(raw_cfg, str) and raw_cfg.strip():
            try:
                config_json = json.loads(raw_cfg)
            except json.JSONDecodeError:
                invalid_rows.append({"row": row_num, "name": name, "reason": "Invalid config_json"})
                continue

        if not name:
            invalid_rows.append({"row": row_num, "reason": "Missing required field: name"})
            continue
        if not careers_url:
            invalid_rows.append(
                {"row": row_num, "name": name, "reason": "Missing required field: careers_url"}
            )
            continue

        try:
            valid_url = validate_public_url(careers_url)
        except UnsafeURLError as exc:
            invalid_rows.append({"row": row_num, "name": name, "reason": str(exc)})
            continue

        if source_type and source_type.lower() not in VALID_SOURCE_TYPES:
            invalid_rows.append(
                {
                    "row": row_num,
                    "name": name,
                    "reason": f"Invalid source_type '{source_type}'. Allowed: {sorted(VALID_SOURCE_TYPES)}",
                }
            )
            continue

        slug = slugify(name) or "company"
        canon_url = canonicalize_url(valid_url)
        if canon_url in seen_urls:
            skipped_duplicates.append({"row": row_num, "name": name, "careers_url": valid_url})
            continue

        if slug in slug_to_company_id:
            existing_company = await get_company(db, slug_to_company_id[slug])
            if existing_company is not None:
                new_src = await add_company_source(
                    db,
                    existing_company,
                    source_url=valid_url,
                    source_type=source_type,
                    config_json=config_json,
                    is_enabled=is_enabled,
                )
                seen_urls.add(canon_url)
                imported.append(
                    {
                        "row": row_num,
                        "id": existing_company.id,
                        "name": existing_company.name,
                        "source_id": new_src.id,
                        "added_source": True,
                    }
                )
                continue

        company = await create_company(
            db,
            name=name,
            careers_url=valid_url,
            source_type=source_type,
            config_json=config_json,
            is_enabled=is_enabled,
            notes=notes,
            owner_id=owner_id,
        )
        slug_to_company_id[slug] = company.id
        seen_urls.add(canon_url)
        imported.append({"row": row_num, "id": company.id, "name": company.name})

    return {
        "total_rows": len(rows),
        "imported_count": len(imported),
        "duplicate_count": len(skipped_duplicates),
        "invalid_count": len(invalid_rows),
        "imported": imported,
        "skipped_duplicates": skipped_duplicates,
        "invalid_rows": invalid_rows,
    }
