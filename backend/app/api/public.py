"""Public unauthenticated catalog & search endpoints for jobs, companies, and job titles."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.adapters.base import clean_html_text
from app.database import get_db
from app.models.company import Company, CompanySource
from app.models.job import JobPosting
from app.services.cache import api_cache

router = APIRouter(prefix="/api/v1/public", tags=["public"])

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify_title(title: str) -> str:
    """Normalize a job title into a deterministic URL-safe slug."""
    slug = _SLUG_RE.sub("-", (title or "").strip().lower()).strip("-")
    return slug or "untitled"


_NOISE_TITLES: frozenset[str] = frozenset(
    {
        "view file",
        "english",
        "हिन्दी",
        "download",
        "detailed advertisement",
        "view jobs",
        "apply",
        "apply now",
        "read more",
        "learn more",
        "menu",
        "home",
        "careers",
        "search",
    }
)
_NOISE_TITLE_SLUGS: frozenset[str] = frozenset(
    {slugify_title(t) for t in _NOISE_TITLES} | {"untitled"}
)


def _is_noise_title(title: str) -> bool:
    """Return True for obvious scraped UI or language-switcher noise titles."""
    cleaned = (title or "").strip().lower()
    if not cleaned or cleaned in _NOISE_TITLES:
        return True
    return slugify_title(cleaned) in _NOISE_TITLE_SLUGS


def build_job_slug(title: str, company_slug: str, job_id: int) -> str:
    """Build a descriptive, collision-free job URL slug ending in -{job_id}."""
    t_slug = slugify_title(title)[:64].strip("-") or "role"
    c_slug = slugify_title(company_slug)[:40].strip("-") or "company"
    return f"{t_slug}-at-{c_slug}-{job_id}"


_JOB_ID_SUFFIX_RE = re.compile(r"(?:^|-)(\d+)$")


def parse_job_id_from_slug(job_ref: str) -> int | None:
    """Extract numeric job ID from either '35744' or 'title-at-company-35744'."""
    m = _JOB_ID_SUFFIX_RE.search((job_ref or "").strip())
    if not m:
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


def _serialize_public_job_item(job: JobPosting, company: Company) -> dict[str, Any]:
    return {
        "id": job.id,
        "slug": build_job_slug(job.title, company.slug, job.id),
        "title": job.title,
        "title_slug": slugify_title(job.title),
        "company_id": company.id,
        "company_name": company.name,
        "company_slug": company.slug,
        "locations": job.locations_json or [],
        "work_mode": job.work_mode,
        "employment_type": job.employment_type,
        "experience_text": job.experience_text,
        "required_skills": (job.required_skills_json or [])[:12],
        "status": job.status,
        "first_seen_at": job.first_seen_at.isoformat() if job.first_seen_at else None,
        "last_seen_at": job.last_seen_at.isoformat() if job.last_seen_at else None,
        "job_url": job.job_url,
        "apply_url": job.apply_url,
    }


_PUBLIC_JOB_LOAD_ONLY = (
    JobPosting.id,
    JobPosting.company_id,
    JobPosting.title,
    JobPosting.locations_json,
    JobPosting.work_mode,
    JobPosting.employment_type,
    JobPosting.experience_text,
    JobPosting.required_skills_json,
    JobPosting.status,
    JobPosting.first_seen_at,
    JobPosting.last_seen_at,
    JobPosting.job_url,
    JobPosting.apply_url,
)


def _aggregate_titles(rows: list[tuple[str, int, str, str]]) -> list[dict[str, Any]]:
    """Group (title, company_id, company_name, company_slug) rows by normalized title slug."""
    buckets: dict[str, dict[str, Any]] = {}
    for title, cid, cname, cslug in rows:
        if _is_noise_title(title):
            continue
        slug = slugify_title(title)
        entry = buckets.get(slug)
        if entry is None:
            entry = {
                "title": title.strip(),
                "slug": slug,
                "open_jobs_count": 0,
                "companies_map": {},
                "_title_counts": Counter(),
            }
            buckets[slug] = entry
        entry["open_jobs_count"] += 1
        entry["_title_counts"][title.strip()] += 1
        entry["companies_map"][cid] = {"id": cid, "name": cname, "slug": cslug}

    result: list[dict[str, Any]] = []
    for entry in buckets.values():
        canonical_title = entry["_title_counts"].most_common(1)[0][0]
        companies = sorted(entry["companies_map"].values(), key=lambda c: c["name"].lower())
        result.append(
            {
                "title": canonical_title,
                "slug": entry["slug"],
                "open_jobs_count": entry["open_jobs_count"],
                "company_count": len(companies),
                "companies": companies[:6],
            }
        )
    result.sort(key=lambda item: (-item["open_jobs_count"], item["title"].lower()))
    return result


@router.get("/stats")
async def public_stats(
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Return lightweight cached catalog totals for public landing and browse pages."""

    async def _load() -> dict[str, int]:
        open_jobs_count = int(
            await db.scalar(
                select(func.count(JobPosting.id))
                .select_from(JobPosting)
                .join(Company, JobPosting.company_id == Company.id)
                .where(Company.is_enabled.is_(True), JobPosting.status == "open")
            )
            or 0
        )
        active_companies_count = int(
            await db.scalar(
                select(func.count(Company.id)).where(Company.is_enabled.is_(True))
            )
            or 0
        )
        active_sources_count = int(
            await db.scalar(
                select(func.count(CompanySource.id))
                .select_from(CompanySource)
                .join(Company, CompanySource.company_id == Company.id)
                .where(Company.is_enabled.is_(True), CompanySource.is_enabled.is_(True))
            )
            or 0
        )
        return {
            "open_jobs_count": open_jobs_count,
            "active_companies_count": active_companies_count,
            "active_sources_count": active_sources_count,
        }

    return await api_cache.get_or_load("public:stats", 120.0, _load)


@router.get("/search")
async def public_search(
    q: str | None = None,
    type: Literal["all", "jobs", "companies", "titles"] = Query(default="all"),
    work_mode: str | None = None,
    job_status: Literal["open", "all"] = Query(default="open", alias="status"),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Unified public search across jobs, companies, and job titles."""
    term = (q or "").strip()
    cache_key = f"public:search:{term.lower()}:{type}:{work_mode or ''}:{job_status}:{limit}:{offset}"

    async def _load() -> dict[str, Any]:
        like = f"%{term}%" if term else None

        jobs_payload: dict[str, Any] = {"total": 0, "items": []}
        companies_payload: dict[str, Any] = {"total": 0, "items": []}
        titles_payload: dict[str, Any] = {"total": 0, "items": []}

        if type in ("all", "jobs"):
            filters = [Company.is_enabled.is_(True)]
            if job_status == "open":
                filters.append(JobPosting.status == "open")
            if work_mode:
                filters.append(JobPosting.work_mode == work_mode)
            if like:
                filters.append(
                    or_(
                        JobPosting.title.ilike(like),
                        Company.name.ilike(like),
                        JobPosting.description.ilike(like),
                    )
                )
            total = int(
                await db.scalar(
                    select(func.count(JobPosting.id))
                    .select_from(JobPosting)
                    .join(Company, JobPosting.company_id == Company.id)
                    .where(*filters)
                )
                or 0
            )
            rows = (
                await db.execute(
                    select(JobPosting, Company)
                    .join(Company, JobPosting.company_id == Company.id)
                    .options(load_only(*_PUBLIC_JOB_LOAD_ONLY))
                    .where(*filters)
                    .order_by(desc(JobPosting.first_seen_at), desc(JobPosting.id))
                    .offset(offset if type == "jobs" else 0)
                    .limit(limit if type == "jobs" else min(limit, 12))
                )
            ).all()
            jobs_payload = {
                "total": total,
                "items": [_serialize_public_job_item(job, co) for job, co in rows],
            }

        if type in ("all", "companies"):
            c_filters = [Company.is_enabled.is_(True)]
            if like:
                c_filters.append(Company.name.ilike(like))
            c_total = int(
                await db.scalar(select(func.count(Company.id)).where(*c_filters)) or 0
            )
            open_count_expr = func.coalesce(
                func.sum(case((JobPosting.status == "open", 1), else_=0)), 0
            ).label("open_jobs_count")
            c_rows = (
                await db.execute(
                    select(
                        Company.id,
                        Company.name,
                        Company.slug,
                        Company.careers_url,
                        open_count_expr,
                        func.count(JobPosting.id).label("total_jobs_count"),
                    )
                    .outerjoin(JobPosting, JobPosting.company_id == Company.id)
                    .where(*c_filters)
                    .group_by(Company.id)
                    .order_by(desc(open_count_expr), Company.name.asc())
                    .offset(offset if type == "companies" else 0)
                    .limit(limit if type == "companies" else min(limit, 12))
                )
            ).all()
            companies_payload = {
                "total": c_total,
                "items": [
                    {
                        "id": r.id,
                        "name": r.name,
                        "slug": r.slug,
                        "careers_url": r.careers_url,
                        "open_jobs_count": int(r.open_jobs_count or 0),
                        "total_jobs_count": int(r.total_jobs_count or 0),
                    }
                    for r in c_rows
                ],
            }

        if type in ("all", "titles"):
            t_filters = [Company.is_enabled.is_(True)]
            if job_status == "open":
                t_filters.append(JobPosting.status == "open")
            if work_mode:
                t_filters.append(JobPosting.work_mode == work_mode)
            if like:
                t_filters.append(JobPosting.title.ilike(like))
            t_rows = (
                await db.execute(
                    select(JobPosting.title, Company.id, Company.name, Company.slug)
                    .join(Company, JobPosting.company_id == Company.id)
                    .where(*t_filters)
                )
            ).all()
            aggregated = _aggregate_titles([(r[0], r[1], r[2], r[3]) for r in t_rows])
            t_offset = offset if type == "titles" else 0
            t_limit = limit if type == "titles" else min(limit, 12)
            titles_payload = {
                "total": len(aggregated),
                "items": aggregated[t_offset : t_offset + t_limit],
            }

        return {
            "query": term,
            "jobs": jobs_payload,
            "companies": companies_payload,
            "titles": titles_payload,
        }

    return await api_cache.get_or_load(cache_key, 60.0, _load)


@router.get("/jobs")
async def public_list_jobs(
    q: str | None = None,
    company_slug: str | None = None,
    work_mode: str | None = None,
    job_status: Literal["open", "all"] = Query(default="open", alias="status"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List public job postings."""
    term = (q or "").strip()
    cache_key = (
        f"public:jobs:{term.lower()}:{company_slug or ''}:{work_mode or ''}:{job_status}:{limit}:{offset}"
    )

    async def _load() -> dict[str, Any]:
        filters = [Company.is_enabled.is_(True)]
        if job_status == "open":
            filters.append(JobPosting.status == "open")
        if company_slug:
            filters.append(Company.slug == company_slug)
        if work_mode:
            filters.append(JobPosting.work_mode == work_mode)
        if term:
            like = f"%{term}%"
            filters.append(
                or_(
                    JobPosting.title.ilike(like),
                    Company.name.ilike(like),
                    JobPosting.description.ilike(like),
                )
            )

        total = int(
            await db.scalar(
                select(func.count(JobPosting.id))
                .select_from(JobPosting)
                .join(Company, JobPosting.company_id == Company.id)
                .where(*filters)
            )
            or 0
        )
        rows = (
            await db.execute(
                select(JobPosting, Company)
                .join(Company, JobPosting.company_id == Company.id)
                .options(load_only(*_PUBLIC_JOB_LOAD_ONLY))
                .where(*filters)
                .order_by(desc(JobPosting.first_seen_at), desc(JobPosting.id))
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return {
            "total": total,
            "items": [_serialize_public_job_item(job, co) for job, co in rows],
        }

    return await api_cache.get_or_load(cache_key, 60.0, _load)


@router.get("/jobs/{job_ref}")
async def public_get_job(
    job_ref: str,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get a single public job posting by ID or slug with company info and related roles."""
    job_id = parse_job_id_from_slug(job_ref)
    if job_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    cache_key = f"public:job:{job_id}"

    async def _load() -> dict[str, Any] | None:
        row = (
            await db.execute(
                select(JobPosting, Company)
                .join(Company, JobPosting.company_id == Company.id)
                .where(JobPosting.id == job_id, Company.is_enabled.is_(True))
            )
        ).first()
        if row is None:
            return None
        job, company = row

        related_rows = (
            await db.execute(
                select(JobPosting, Company)
                .join(Company, JobPosting.company_id == Company.id)
                .options(load_only(*_PUBLIC_JOB_LOAD_ONLY))
                .where(
                    Company.is_enabled.is_(True),
                    JobPosting.status == "open",
                    JobPosting.id != job.id,
                    or_(
                        JobPosting.company_id == company.id,
                        JobPosting.title.ilike(f"%{job.title.split(' ')[0]}%"),
                    ),
                )
                .order_by(
                    desc(JobPosting.company_id == company.id),
                    desc(JobPosting.first_seen_at),
                )
                .limit(6)
            )
        ).all()

        return {
            **_serialize_public_job_item(job, company),
            "company_careers_url": company.careers_url,
            "description": clean_html_text(job.description) if job.description else None,
            "preferred_skills": job.preferred_skills_json or [],
            "experience_min_years": job.experience_min_years,
            "experience_max_years": job.experience_max_years,
            "related_jobs": [_serialize_public_job_item(r_job, r_co) for r_job, r_co in related_rows],
        }

    result = await api_cache.get_or_load(cache_key, 120.0, _load)
    if result is None:
        api_cache.invalidate(cache_key)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    return result


@router.get("/companies")
async def public_list_companies(
    q: str | None = None,
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List enabled companies with open and total job counts."""
    term = (q or "").strip()
    cache_key = f"public:companies:{term.lower()}:{limit}:{offset}"

    async def _load() -> dict[str, Any]:
        filters = [Company.is_enabled.is_(True)]
        if term:
            filters.append(Company.name.ilike(f"%{term}%"))

        total = int(await db.scalar(select(func.count(Company.id)).where(*filters)) or 0)
        open_count_expr = func.coalesce(
            func.sum(case((JobPosting.status == "open", 1), else_=0)), 0
        ).label("open_jobs_count")
        rows = (
            await db.execute(
                select(
                    Company.id,
                    Company.name,
                    Company.slug,
                    Company.careers_url,
                    open_count_expr,
                    func.count(JobPosting.id).label("total_jobs_count"),
                )
                .outerjoin(JobPosting, JobPosting.company_id == Company.id)
                .where(*filters)
                .group_by(Company.id)
                .order_by(desc(open_count_expr), Company.name.asc())
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return {
            "total": total,
            "items": [
                {
                    "id": r.id,
                    "name": r.name,
                    "slug": r.slug,
                    "careers_url": r.careers_url,
                    "open_jobs_count": int(r.open_jobs_count or 0),
                    "total_jobs_count": int(r.total_jobs_count or 0),
                }
                for r in rows
            ],
        }

    return await api_cache.get_or_load(cache_key, 120.0, _load)


@router.get("/companies/{slug_or_id}")
async def public_get_company(
    slug_or_id: str,
    job_status: Literal["open", "all"] = Query(default="open", alias="status"),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get a single company profile with its open jobs and job titles."""
    cache_key = f"public:company:{slug_or_id}:{job_status}:{limit}:{offset}"

    async def _load() -> dict[str, Any] | None:
        if slug_or_id.isdigit():
            cond = and_(
                Company.is_enabled.is_(True),
                or_(Company.slug == slug_or_id, Company.id == int(slug_or_id)),
            )
        else:
            cond = and_(Company.is_enabled.is_(True), Company.slug == slug_or_id)

        company = await db.scalar(select(Company).where(cond))
        if company is None:
            return None

        job_filters = [JobPosting.company_id == company.id]
        if job_status == "open":
            job_filters.append(JobPosting.status == "open")

        jobs = (
            await db.execute(
                select(JobPosting)
                .options(load_only(*_PUBLIC_JOB_LOAD_ONLY))
                .where(*job_filters)
                .order_by(desc(JobPosting.first_seen_at), desc(JobPosting.id))
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()

        open_count = int(
            await db.scalar(
                select(func.count(JobPosting.id)).where(
                    JobPosting.company_id == company.id,
                    JobPosting.status == "open",
                )
            )
            or 0
        )
        total_count = int(
            await db.scalar(
                select(func.count(JobPosting.id)).where(JobPosting.company_id == company.id)
            )
            or 0
        )

        titles = _aggregate_titles(
            [(j.title, company.id, company.name, company.slug) for j in jobs]
        )

        return {
            "company": {
                "id": company.id,
                "name": company.name,
                "slug": company.slug,
                "careers_url": company.careers_url,
                "open_jobs_count": open_count,
                "total_jobs_count": total_count,
            },
            "titles": titles,
            "jobs_total": open_count if job_status == "open" else total_count,
            "jobs": [_serialize_public_job_item(j, company) for j in jobs],
        }

    result = await api_cache.get_or_load(cache_key, 120.0, _load)
    if result is None:
        api_cache.invalidate(cache_key)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return result


@router.get("/titles")
async def public_list_titles(
    q: str | None = None,
    job_status: Literal["open", "all"] = Query(default="open", alias="status"),
    limit: int = Query(default=60, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List distinct job titles with open job counts and hiring companies."""
    term = (q or "").strip()
    cache_key = f"public:titles:{term.lower()}:{job_status}:{limit}:{offset}"

    async def _load() -> dict[str, Any]:
        filters = [Company.is_enabled.is_(True)]
        if job_status == "open":
            filters.append(JobPosting.status == "open")
        if term:
            filters.append(JobPosting.title.ilike(f"%{term}%"))

        rows = (
            await db.execute(
                select(JobPosting.title, Company.id, Company.name, Company.slug)
                .join(Company, JobPosting.company_id == Company.id)
                .where(*filters)
            )
        ).all()
        aggregated = _aggregate_titles([(r[0], r[1], r[2], r[3]) for r in rows])
        return {
            "total": len(aggregated),
            "items": aggregated[offset : offset + limit],
        }

    return await api_cache.get_or_load(cache_key, 300.0, _load)


@router.get("/titles/{title_slug}")
async def public_get_title(
    title_slug: str,
    job_status: Literal["open", "all"] = Query(default="open", alias="status"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get a single job title page with matching jobs, hiring companies, and top skills."""
    cache_key = f"public:title:{title_slug}:{job_status}"

    async def _load() -> dict[str, Any] | None:
        filters = [Company.is_enabled.is_(True)]
        if job_status == "open":
            filters.append(JobPosting.status == "open")

        id_title_rows = (
            await db.execute(
                select(JobPosting.id, JobPosting.title)
                .join(Company, JobPosting.company_id == Company.id)
                .where(*filters)
                .order_by(desc(JobPosting.first_seen_at), desc(JobPosting.id))
            )
        ).all()

        matched_rows = [
            (jid, title) for jid, title in id_title_rows if slugify_title(title) == title_slug
        ]
        if not matched_rows:
            return None

        matched_ids = [jid for jid, _ in matched_rows]
        title_counts = Counter(title.strip() for _, title in matched_rows)
        canonical_title = title_counts.most_common(1)[0][0]

        top_rows = (
            await db.execute(
                select(JobPosting, Company)
                .join(Company, JobPosting.company_id == Company.id)
                .options(
                    load_only(
                        JobPosting.id,
                        JobPosting.company_id,
                        JobPosting.title,
                        JobPosting.locations_json,
                        JobPosting.work_mode,
                        JobPosting.employment_type,
                        JobPosting.experience_text,
                        JobPosting.required_skills_json,
                        JobPosting.status,
                        JobPosting.first_seen_at,
                        JobPosting.last_seen_at,
                        JobPosting.job_url,
                        JobPosting.apply_url,
                    )
                )
                .where(JobPosting.id.in_(matched_ids[:100]))
                .order_by(desc(JobPosting.first_seen_at), desc(JobPosting.id))
            )
        ).all()

        if len(matched_ids) <= 100:
            agg_rows = [
                (co.id, co.name, co.slug, job.required_skills_json, job.work_mode)
                for job, co in top_rows
            ]
        else:
            agg_rows = (
                await db.execute(
                    select(
                        Company.id,
                        Company.name,
                        Company.slug,
                        JobPosting.required_skills_json,
                        JobPosting.work_mode,
                    )
                    .join(Company, JobPosting.company_id == Company.id)
                    .where(JobPosting.id.in_(matched_ids))
                )
            ).all()

        companies_map: dict[int, dict[str, Any]] = {}
        skills_counter: Counter[str] = Counter()
        work_modes_counter: Counter[str] = Counter()

        for cid, cname, cslug, req_skills, work_mode in agg_rows:
            co_entry = companies_map.get(cid)
            if co_entry is None:
                co_entry = {"id": cid, "name": cname, "slug": cslug, "open_jobs_count": 0}
                companies_map[cid] = co_entry
            co_entry["open_jobs_count"] += 1
            for skill in req_skills or []:
                if skill:
                    skills_counter[skill] += 1
            if work_mode:
                work_modes_counter[work_mode] += 1

        companies = sorted(
            companies_map.values(), key=lambda c: (-c["open_jobs_count"], c["name"].lower())
        )

        return {
            "title": canonical_title,
            "slug": title_slug,
            "open_jobs_count": len(matched_ids),
            "company_count": len(companies),
            "companies": companies,
            "top_skills": [s for s, _ in skills_counter.most_common(15)],
            "work_modes": [
                {"mode": mode, "count": count} for mode, count in work_modes_counter.most_common()
            ],
            "jobs": [_serialize_public_job_item(job, co) for job, co in top_rows],
        }

    result = await api_cache.get_or_load(cache_key, 300.0, _load)
    if result is None:
        api_cache.invalidate(cache_key)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Job title not found"
        )
    return result


@router.get("/sitemap-data")
async def public_sitemap_data(
    limit: int = Query(default=49000, ge=1, le=50000),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return compact identifiers for all public jobs, companies, and job titles for sitemap.xml."""
    company_rows = (
        await db.execute(
            select(Company.slug, Company.updated_at)
            .where(Company.is_enabled.is_(True))
            .order_by(Company.id.asc())
        )
    ).all()

    job_rows = (
        await db.execute(
            select(
                JobPosting.id,
                JobPosting.title,
                Company.slug,
                JobPosting.last_seen_at,
                JobPosting.first_seen_at,
            )
            .join(Company, JobPosting.company_id == Company.id)
            .where(Company.is_enabled.is_(True), JobPosting.status == "open")
            .order_by(desc(JobPosting.id))
            .limit(limit)
        )
    ).all()

    seen_title_slugs: set[str] = set()
    title_slugs: list[str] = []
    jobs_out: list[dict[str, Any]] = []

    for jid, title, company_slug, last_seen, first_seen in job_rows:
        mod = last_seen or first_seen
        jobs_out.append(
            {
                "id": jid,
                "slug": build_job_slug(title, company_slug, jid),
                "lastmod": mod.isoformat() if mod else None,
            }
        )
        if not _is_noise_title(title):
            tslug = slugify_title(title)
            if tslug not in seen_title_slugs:
                seen_title_slugs.add(tslug)
                title_slugs.append(tslug)

    return {
        "jobs": jobs_out,
        "companies": [
            {
                "slug": slug,
                "lastmod": updated_at.isoformat() if updated_at else None,
            }
            for slug, updated_at in company_rows
        ],
        "titles": title_slugs,
    }


@router.get("/sitemap-index")
async def public_sitemap_index(
    chunk_size: int = Query(default=2000, ge=100, le=10000),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return counts and page counts for building a chunked sitemap index."""
    cache_key = f"public:sitemap-index:{chunk_size}"

    async def _load() -> dict[str, Any]:
        companies_total = int(
            await db.scalar(
                select(func.count(Company.id)).where(Company.is_enabled.is_(True))
            )
            or 0
        )
        jobs_total = int(
            await db.scalar(
                select(func.count(JobPosting.id))
                .select_from(JobPosting)
                .join(Company, JobPosting.company_id == Company.id)
                .where(Company.is_enabled.is_(True), JobPosting.status == "open")
            )
            or 0
        )
        title_rows = (
            await db.execute(
                select(JobPosting.title)
                .join(Company, JobPosting.company_id == Company.id)
                .where(Company.is_enabled.is_(True), JobPosting.status == "open")
            )
        ).scalars().all()
        titles_total = len(
            {slugify_title(t) for t in title_rows if not _is_noise_title(t)}
        )

        def _pages(total: int) -> int:
            return max(1, (total + chunk_size - 1) // chunk_size) if total > 0 else 0

        return {
            "chunk_size": chunk_size,
            "companies_total": companies_total,
            "companies_pages": _pages(companies_total),
            "titles_total": titles_total,
            "titles_pages": _pages(titles_total),
            "jobs_total": jobs_total,
            "jobs_pages": _pages(jobs_total),
        }

    return await api_cache.get_or_load(cache_key, 300.0, _load)


@router.get("/sitemap-chunk")
async def public_sitemap_chunk(
    type: Literal["companies", "titles", "jobs"] = Query(...),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=2000, ge=1, le=10000),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return one paginated chunk of public URLs for child XML sitemaps."""
    cache_key = f"public:sitemap-chunk:{type}:{page}:{limit}"

    async def _load() -> dict[str, Any]:
        offset = (page - 1) * limit

        if type == "companies":
            rows = (
                await db.execute(
                    select(Company.slug, Company.updated_at)
                    .where(Company.is_enabled.is_(True))
                    .order_by(Company.id.asc())
                    .offset(offset)
                    .limit(limit)
                )
            ).all()
            return {
                "type": "companies",
                "page": page,
                "items": [
                    {
                        "slug": slug,
                        "lastmod": updated_at.isoformat() if updated_at else None,
                    }
                    for slug, updated_at in rows
                ],
            }

        if type == "titles":
            title_rows = (
                await db.execute(
                    select(JobPosting.title)
                    .join(Company, JobPosting.company_id == Company.id)
                    .where(Company.is_enabled.is_(True), JobPosting.status == "open")
                    .order_by(desc(JobPosting.id))
                )
            ).scalars().all()
            seen: set[str] = set()
            ordered_slugs: list[str] = []
            for t in title_rows:
                if _is_noise_title(t):
                    continue
                s = slugify_title(t)
                if s not in seen:
                    seen.add(s)
                    ordered_slugs.append(s)
            chunk = ordered_slugs[offset : offset + limit]
            return {
                "type": "titles",
                "page": page,
                "items": [{"slug": s, "lastmod": None} for s in chunk],
            }

        job_rows = (
            await db.execute(
                select(
                    JobPosting.id,
                    JobPosting.title,
                    Company.slug,
                    JobPosting.last_seen_at,
                    JobPosting.first_seen_at,
                )
                .join(Company, JobPosting.company_id == Company.id)
                .where(Company.is_enabled.is_(True), JobPosting.status == "open")
                .order_by(desc(JobPosting.id))
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return {
            "type": "jobs",
            "page": page,
            "items": [
                {
                    "id": jid,
                    "slug": build_job_slug(title, company_slug, jid),
                    "lastmod": (last_seen or first_seen).isoformat()
                    if (last_seen or first_seen)
                    else None,
                }
                for jid, title, company_slug, last_seen, first_seen in job_rows
            ],
        }

    return await api_cache.get_or_load(cache_key, 300.0, _load)
