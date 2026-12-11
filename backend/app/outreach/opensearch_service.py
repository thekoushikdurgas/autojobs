"""OpenSearch integration for querying external contact/company indexes and importing into Outreach."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.mail.intelligence_service import register_company_domain
from app.mail.models import CompanyDomain
from app.mail.parser import is_public_email_domain, normalize_domain, normalize_email
from app.models.company import Company
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.outreach.contact_service import upsert_contact

logger = logging.getLogger(__name__)

OPENSEARCH_TRACKED_INDEXES = (
    "priority_job_contacts",
    "contacts_index",
    "contacts_index_v1",
    "contact_index_reaction",
    "contact_index_post",
    "contact_index_comment",
    "apify_company_contacts",
    "linkedin_companies_index",
    "indeed_companies_index",
    "companies_index",
    "ark_companies_index",
)


class OpenSearchError(RuntimeError):
    """Raised when OpenSearch is unconfigured or returns an error."""


def _resolve_base_url() -> str:
    conn = (settings.OPEN_SEARCH_CONNECTION or "").strip().rstrip("/")
    if conn:
        return conn
    host = (settings.OPEN_SEARCH_HOST or "").strip()
    if not host:
        return ""
    scheme = "https" if settings.OPEN_SEARCH_SSL else "http"
    return f"{scheme}://{host}:{int(settings.OPEN_SEARCH_PORT or 9200)}"


def is_opensearch_configured() -> bool:
    return bool(_resolve_base_url())


def _build_client(timeout_s: float = 15.0) -> httpx.AsyncClient:
    base_url = _resolve_base_url()
    if not base_url:
        raise OpenSearchError("OpenSearch is not configured (OPEN_SEARCH_CONNECTION / OPEN_SEARCH_HOST missing).")
    auth: tuple[str, str] | None = None
    if settings.OPEN_SEARCH_AUTH and settings.OPEN_SEARCH_USERNAME:
        auth = (settings.OPEN_SEARCH_USERNAME, settings.OPEN_SEARCH_PASSWORD or "")
    return httpx.AsyncClient(
        base_url=base_url,
        auth=auth,
        verify=not settings.OPEN_SEARCH_SSL_SKIP_VERIFY,
        timeout=timeout_s,
        trust_env=False,
    )


def _format_name(first: str | None, last: str | None) -> str:
    full = f"{(first or '').strip()} {(last or '').strip()}".strip()
    if full and full.islower():
        return full.title()
    return full


def _normalize_contact_hit(src: dict[str, Any], *, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    email_norm = normalize_email(str(src.get("email") or "")) or ""
    domain = normalize_domain(str(src.get("company_normalized_domain") or ""))
    if not domain and email_norm and "@" in email_norm:
        cand = email_norm.rsplit("@", 1)[1]
        if not is_public_email_domain(cand):
            domain = cand
    full_name = _format_name(src.get("first_name"), src.get("last_name"))
    depts = src.get("departments")
    item: dict[str, Any] = {
        "uuid": str(src.get("uuid") or src.get("contact_uuid") or ""),
        "full_name": full_name,
        "first_name": str(src.get("first_name") or "").strip(),
        "last_name": str(src.get("last_name") or "").strip(),
        "email": email_norm,
        "email_status": str(src.get("email_status") or "").strip() or None,
        "title": str(src.get("title") or "").strip() or None,
        "seniority": str(src.get("seniority") or "").strip() or None,
        "departments": depts if isinstance(depts, list) else [],
        "company_id": str(src.get("company_id") or "").strip() or None,
        "company_name": str(src.get("company_name") or "").strip() or None,
        "company_domain": domain or None,
        "company_website": str(src.get("company_website") or "").strip() or None,
        "linkedin_url": str(src.get("linkedin_url") or "").strip() or None,
        "city": str(src.get("city") or "").strip() or None,
        "state": str(src.get("state") or "").strip() or None,
        "country": str(src.get("country") or "").strip() or None,
        "ai_score": float(src.get("ai_score") or 0),
        "lead_score": float(src.get("lead_score") or 0),
        "source_index": "contacts_index",
    }
    if extra:
        item.update(extra)
    return item


async def get_opensearch_status(client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """Return OpenSearch cluster connectivity and document counts for tracked indexes."""
    if not is_opensearch_configured() and client is None:
        return {"configured": False, "connected": False, "indexes": []}

    owns_client = client is None
    active_client = client or _build_client(timeout_s=10.0)
    try:
        root_resp = await active_client.get("/")
        root_resp.raise_for_status()
        root_data = root_resp.json()

        cat_resp = await active_client.get(
            "/_cat/indices",
            params={"format": "json", "h": "index,health,status,docs.count,store.size"},
        )
        indexes: list[dict[str, Any]] = []
        if cat_resp.status_code == 200:
            by_name = {row.get("index"): row for row in cat_resp.json() if row.get("index")}
            for name in OPENSEARCH_TRACKED_INDEXES:
                row = by_name.get(name)
                if row:
                    indexes.append(
                        {
                            "index": name,
                            "health": row.get("health"),
                            "status": row.get("status"),
                            "docs_count": int(row.get("docs.count") or 0),
                            "store_size": row.get("store.size"),
                        }
                    )
        return {
            "configured": True,
            "connected": True,
            "cluster_name": root_data.get("cluster_name"),
            "version": (root_data.get("version") or {}).get("number"),
            "indexes": indexes,
        }
    except Exception as exc:
        logger.warning("OpenSearch status check failed: %s", exc)
        return {
            "configured": True,
            "connected": False,
            "error": str(exc)[:300],
            "indexes": [],
        }
    finally:
        if owns_client:
            await active_client.aclose()


async def search_opensearch_contacts(
    *,
    q: str | None = None,
    company_name: str | None = None,
    company_domain: str | None = None,
    title: str | None = None,
    country: str | None = None,
    verified_only: bool = False,
    only_with_email: bool = True,
    limit: int = 25,
    offset: int = 0,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Query `contacts_index` with domain/company/title/text filters."""
    must: list[dict[str, Any]] = []
    must_not: list[dict[str, Any]] = []

    if only_with_email:
        must.append({"exists": {"field": "email"}})
    if verified_only:
        must.append({"match": {"email_status": "verified"}})
    if company_domain and company_domain.strip():
        dom = normalize_domain(company_domain) or company_domain.strip().lower()
        must.append({"match_phrase": {"company_normalized_domain": dom}})
    if company_name and company_name.strip():
        must.append({"match_phrase": {"company_name": company_name.strip()}})
    if title and title.strip():
        must.append({"match": {"title": {"query": title.strip(), "operator": "and"}}})
    if country and country.strip():
        must.append({"match_phrase": {"country": country.strip()}})
    if q and q.strip():
        must.append(
            {
                "multi_match": {
                    "query": q.strip(),
                    "fields": ["first_name^2", "last_name^2", "title^2", "company_name^2", "email"],
                }
            }
        )

    has_narrow_filter = bool(
        (company_domain and company_domain.strip())
        or (company_name and company_name.strip())
    )
    body: dict[str, Any] = {
        "from": max(0, int(offset)),
        "size": max(1, min(100, int(limit))),
        "track_total_hits": False,
        "query": {"bool": {"must": must or [{"match_all": {}}], "must_not": must_not}},
    }
    if has_narrow_filter:
        body["sort"] = [{"lead_score": {"order": "desc"}}, {"ai_score": {"order": "desc"}}]

    owns_client = client is None
    active_client = client or _build_client(timeout_s=25.0)
    try:
        resp = await active_client.post("/contacts_index/_search", json=body)
        resp.raise_for_status()
        data = resp.json()
        hits = data.get("hits", {}).get("hits", [])
        items = [_normalize_contact_hit(h.get("_source") or {}) for h in hits]
        if only_with_email:
            items = [i for i in items if i["email"] and "@" in i["email"]]
        return {"items": items, "count": len(items), "mode": "contacts"}
    finally:
        if owns_client:
            await active_client.aclose()


async def fetch_priority_contacts(
    *,
    q: str | None = None,
    company_uuid: str | None = None,
    linkedin_job_id: str | None = None,
    limit: int = 25,
    offset: int = 0,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Query `priority_job_contacts` and hydrate details from `contacts_index` & companies."""
    must: list[dict[str, Any]] = []
    if company_uuid and company_uuid.strip():
        must.append({"term": {"company_uuid.keyword": company_uuid.strip()}})
    if linkedin_job_id and linkedin_job_id.strip():
        must.append({"term": {"linkedin_job_id.keyword": linkedin_job_id.strip()}})
    if q and q.strip():
        must.append({"match": {"matched_keywords": q.strip()}})

    body: dict[str, Any] = {
        "from": max(0, int(offset)),
        "size": max(1, min(100, int(limit))),
        "query": {"bool": {"must": must or [{"match_all": {}}]}},
        "sort": [{"priority_score": {"order": "desc"}}],
    }

    owns_client = client is None
    active_client = client or _build_client(timeout_s=15.0)
    try:
        p_resp = await active_client.post("/priority_job_contacts/_search", json=body)
        p_resp.raise_for_status()
        p_hits = [h.get("_source") or {} for h in p_resp.json().get("hits", {}).get("hits", [])]
        if not p_hits:
            return {"items": [], "count": 0, "mode": "priority"}

        contact_uuids = list({str(h.get("contact_uuid") or "") for h in p_hits if h.get("contact_uuid")})
        company_uuids = list({str(h.get("company_uuid") or "") for h in p_hits if h.get("company_uuid")})

        contacts_by_uuid: dict[str, dict[str, Any]] = {}
        if contact_uuids:
            c_resp = await active_client.post(
                "/contacts_index/_search",
                json={"size": len(contact_uuids), "query": {"terms": {"uuid.keyword": contact_uuids}}},
            )
            if c_resp.status_code == 200:
                for ch in c_resp.json().get("hits", {}).get("hits", []):
                    src = ch.get("_source") or {}
                    if src.get("uuid"):
                        contacts_by_uuid[str(src["uuid"])] = src

            # Fallback to contacts_index_v1 for contacts missing from contacts_index
            missing = [u for u in contact_uuids if u not in contacts_by_uuid]
            if missing:
                v1_resp = await active_client.post(
                    "/contacts_index_v1/_search",
                    json={"size": len(missing), "query": {"terms": {"contact_uuid.keyword": missing}}},
                )
                if v1_resp.status_code == 200:
                    for vh in v1_resp.json().get("hits", {}).get("hits", []):
                        vsrc = vh.get("_source") or {}
                        cu = str(vsrc.get("contact_uuid") or "")
                        if cu:
                            contacts_by_uuid[cu] = {
                                "uuid": cu,
                                "linkedin_url": vsrc.get("linkedin_url"),
                                "first_name": (vsrc.get("raw_payload") or {}).get("name") or "",
                            }

        companies_by_uuid: dict[str, dict[str, Any]] = {}
        if company_uuids:
            lc_resp = await active_client.post(
                "/linkedin_companies_index/_search",
                json={"size": len(company_uuids), "query": {"terms": {"company_uuid.keyword": company_uuids}}},
            )
            if lc_resp.status_code == 200:
                for lh in lc_resp.json().get("hits", {}).get("hits", []):
                    lsrc = lh.get("_source") or {}
                    if lsrc.get("company_uuid"):
                        companies_by_uuid[str(lsrc["company_uuid"])] = lsrc

        items: list[dict[str, Any]] = []
        for ph in p_hits:
            cu = str(ph.get("contact_uuid") or "")
            comp_u = str(ph.get("company_uuid") or "")
            c_src = dict(contacts_by_uuid.get(cu) or {"uuid": cu, "company_id": comp_u})
            comp_src = companies_by_uuid.get(comp_u) or {}
            if not c_src.get("company_name") and comp_src.get("name"):
                c_src["company_name"] = comp_src.get("name")
            if not c_src.get("company_website") and comp_src.get("website"):
                c_src["company_website"] = comp_src.get("website")
            items.append(
                _normalize_contact_hit(
                    c_src,
                    extra={
                        "source_index": "priority_job_contacts",
                        "priority_score": ph.get("priority_score"),
                        "priority_rank": ph.get("priority_rank"),
                        "linkedin_job_id": ph.get("linkedin_job_id"),
                        "matched_keywords": ph.get("matched_keywords") or [],
                    },
                )
            )
        return {"items": items, "count": len(items), "mode": "priority"}
    finally:
        if owns_client:
            await active_client.aclose()


async def search_opensearch_companies(
    *,
    q: str | None = None,
    domain: str | None = None,
    index_name: str = "companies_index",
    limit: int = 25,
    offset: int = 0,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Search `companies_index`, `linkedin_companies_index`, or `ark_companies_index`."""
    allowed = ("companies_index", "linkedin_companies_index", "ark_companies_index", "indeed_companies_index")
    target_idx = index_name if index_name in allowed else "companies_index"
    must: list[dict[str, Any]] = []

    if domain and domain.strip():
        dom = normalize_domain(domain) or domain.strip().lower()
        if target_idx == "ark_companies_index":
            must.append({"match_phrase": {"link.domain": dom}})
        elif target_idx == "companies_index":
            must.append({"match_phrase": {"normalized_domain": dom}})
        else:
            must.append({"match": {"website": dom}})
    if q and q.strip():
        if target_idx == "ark_companies_index":
            must.append({"match": {"summary.name": q.strip()}})
        else:
            must.append({"match": {"name": q.strip()}})

    body: dict[str, Any] = {
        "from": max(0, int(offset)),
        "size": max(1, min(100, int(limit))),
        "track_total_hits": False,
        "query": {"bool": {"must": must or [{"match_all": {}}]}},
    }

    owns_client = client is None
    active_client = client or _build_client(timeout_s=15.0)
    try:
        resp = await active_client.post(f"/{target_idx}/_search", json=body)
        resp.raise_for_status()
        hits = resp.json().get("hits", {}).get("hits", [])
        items: list[dict[str, Any]] = []
        for h in hits:
            src = h.get("_source") or {}
            if target_idx == "ark_companies_index":
                summary = src.get("summary") or {}
                link = src.get("link") or {}
                loc = (src.get("location") or {}).get("headquarter") or {}
                items.append(
                    {
                        "uuid": str(src.get("id") or h.get("_id") or ""),
                        "name": summary.get("name") or summary.get("legal_name") or "",
                        "domain": link.get("domain"),
                        "website": link.get("website"),
                        "linkedin_url": None,
                        "employees_count": None,
                        "industries": src.get("industries") or [],
                        "country": loc.get("country"),
                        "source_index": target_idx,
                    }
                )
            else:
                items.append(
                    {
                        "uuid": str(src.get("uuid") or src.get("company_uuid") or src.get("id") or ""),
                        "name": src.get("name") or "",
                        "domain": src.get("normalized_domain") or normalize_domain(str(src.get("website") or "")),
                        "website": src.get("website") or src.get("companyPageUrl"),
                        "linkedin_url": src.get("linkedin_url"),
                        "employees_count": src.get("employees_count"),
                        "industries": src.get("industries") or ([src["industry"]] if src.get("industry") else []),
                        "country": src.get("country"),
                        "source_index": target_idx,
                    }
                )
        return {"items": items, "count": len(items), "index_name": target_idx}
    finally:
        if owns_client:
            await active_client.aclose()


async def _resolve_company_id(
    db: AsyncSession, *, company_domain: str | None, company_name: str | None
) -> int | None:
    if company_domain:
        dom = normalize_domain(company_domain)
        if dom:
            cd = (
                await db.execute(
                    select(CompanyDomain.company_id)
                    .where(CompanyDomain.domain == dom, CompanyDomain.is_active.is_(True))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if cd is not None:
                return int(cd)
    if company_name and company_name.strip():
        comp_id = (
            await db.execute(
                select(Company.id)
                .where(func.lower(Company.name) == company_name.strip().lower())
                .limit(1)
            )
        ).scalar_one_or_none()
        if comp_id is not None:
            return int(comp_id)
    return None


async def import_opensearch_contacts_for_user(
    db: AsyncSession,
    *,
    owner_id: int,
    items: list[dict[str, Any]],
    target_company_id: int | None = None,
    eligibility_status: str = "verified",
) -> dict[str, int]:
    """Import selected OpenSearch contacts into the user's Postgres Outreach contacts."""
    imported = 0
    skipped = 0
    for item in items:
        email = normalize_email(str(item.get("email") or ""))
        if not email:
            skipped += 1
            continue
        dom = normalize_domain(str(item.get("company_domain") or ""))
        comp_name = str(item.get("company_name") or "").strip() or None
        cid = target_company_id or await _resolve_company_id(
            db, company_domain=dom, company_name=comp_name
        )
        if cid is not None and dom and not is_public_email_domain(dom):
            await register_company_domain(
                db, company_id=cid, domain=dom, source="opensearch", verification_status="inferred"
            )
        _, created = await upsert_contact(
            db,
            owner_id=owner_id,
            email=email,
            full_name=str(item.get("full_name") or "").strip() or None,
            company_id=cid,
            job_title=str(item.get("title") or "").strip() or None,
            linkedin_url=str(item.get("linkedin_url") or "").strip() or None,
            source="opensearch",
            eligibility_status=eligibility_status,
            relationship_label="cold",
            evidence_summary=f"Imported from OpenSearch ({item.get('source_index') or 'contacts_index'})",
            evidence_source_ref=f"opensearch:{item.get('uuid') or email}",
        )
        if created or email:
            imported += 1
    await db.flush()
    return {"imported": imported, "skipped": skipped}


async def _collect_opensearch_contacts_for_company(
    *,
    company_name: str,
    company_domain: str | None,
    max_per_company: int,
    verified_email_only: bool,
    client: httpx.AsyncClient,
) -> list[dict[str, Any]]:
    """Paginate OpenSearch for one company. No DB session is held during HTTP I/O."""
    target_cap = max(1, min(10000, int(max_per_company)))
    collected: list[dict[str, Any]] = []
    use_name_fallback = False
    offset = 0
    while len(collected) < target_cap and offset < 10000:
        page_limit = min(100, target_cap - len(collected))
        res = await search_opensearch_contacts(
            company_domain=None if use_name_fallback else company_domain,
            company_name=company_name if (use_name_fallback or not company_domain) else None,
            verified_only=verified_email_only,
            only_with_email=True,
            limit=page_limit,
            offset=offset,
            client=client,
        )
        batch = res["items"]
        if not batch and offset == 0 and company_domain and not use_name_fallback:
            use_name_fallback = True
            continue
        if not batch:
            break
        collected.extend(batch)
        if len(batch) < page_limit:
            break
        offset += len(batch)
    return collected


async def sync_tracked_company_contacts(
    db: AsyncSession,
    *,
    owner_id: int,
    company_ids: list[int] | None = None,
    include_all_companies: bool = False,
    max_per_company: int = 15,
    verified_email_only: bool = True,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Pull top contacts from OpenSearch for tracked Autojobs companies (or >=65% job companies).

    DB work and OpenSearch HTTP are intentionally separated so connections are not held
    idle during long network pagination (avoids idle-in-transaction kills + pool exhaustion).
    """
    if include_all_companies:
        rows = (await db.execute(select(Company.id).order_by(Company.name.asc()))).scalars().all()
        target_ids = [int(x) for x in rows]
    elif company_ids:
        target_ids = list(dict.fromkeys(int(x) for x in company_ids))[:20]
    else:
        rows = (
            (
                await db.execute(
                    select(JobPosting.company_id)
                    .join(JobMatch, JobMatch.job_posting_id == JobPosting.id)
                    .where(JobPosting.status == "open", JobMatch.total_score >= 65.0)
                    .distinct()
                    .limit(8)
                )
            )
            .scalars()
            .all()
        )
        target_ids = [int(x) for x in rows]

    if not target_ids:
        return {"companies_checked": 0, "imported": 0, "skipped": 0}

    companies = (
        (await db.execute(select(Company).where(Company.id.in_(target_ids)))).scalars().all()
    )
    domain_rows = (
        await db.execute(
            select(CompanyDomain.company_id, CompanyDomain.domain).where(
                CompanyDomain.company_id.in_(target_ids),
                CompanyDomain.is_active.is_(True),
            )
        )
    ).all()
    domain_by_comp: dict[int, str] = {}
    for cid, dom in domain_rows:
        if int(cid) not in domain_by_comp and dom:
            domain_by_comp[int(cid)] = str(dom)

    company_meta = [(int(c.id), str(c.name), domain_by_comp.get(int(c.id))) for c in companies]

    # Release the checked-out connection before OpenSearch HTTP (can take minutes).
    await db.commit()

    owns_client = client is None
    active_client = client or _build_client(timeout_s=45.0)
    collected_by_company: list[tuple[int, list[dict[str, Any]]]] = []
    try:
        for cid, cname, dom in company_meta:
            try:
                collected = await _collect_opensearch_contacts_for_company(
                    company_name=cname,
                    company_domain=dom,
                    max_per_company=max_per_company,
                    verified_email_only=verified_email_only,
                    client=active_client,
                )
                collected_by_company.append((cid, collected))
            except Exception as exc:
                logger.warning(
                    "OpenSearch company fetch skipped company_id=%s: %s", cid, exc
                )
                continue
    finally:
        if owns_client:
            await active_client.aclose()

    total_imported = 0
    total_skipped = 0
    checked_count = 0
    for cid, collected in collected_by_company:
        try:
            # Fresh short transaction per company (connection not held during HTTP above).
            imp = await import_opensearch_contacts_for_user(
                db,
                owner_id=owner_id,
                items=collected,
                target_company_id=cid,
                eligibility_status="verified",
            )
            await db.commit()
            total_imported += imp["imported"]
            total_skipped += imp["skipped"]
            checked_count += 1
        except Exception as exc:
            logger.warning("OpenSearch company sync skipped company_id=%s: %s", cid, exc)
            try:
                await db.rollback()
            except Exception:
                logger.exception(
                    "OpenSearch company sync rollback failed company_id=%s", cid
                )
            continue

    return {
        "companies_checked": checked_count,
        "imported": total_imported,
        "skipped": total_skipped,
    }



async def get_autojobs_company_opensearch_counts(
    db: AsyncSession,
    *,
    q: str | None = None,
    verified_only: bool = True,
    limit: int = 25,
    offset: int = 0,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Return AutoJobs tracked companies with their live contact counts from OpenSearch."""
    import json

    from sqlalchemy import func as sa_func

    base_q = select(Company)
    count_q = select(sa_func.count(Company.id))
    if q and q.strip():
        like = f"%{q.strip()}%"
        base_q = base_q.where(Company.name.ilike(like))
        count_q = count_q.where(Company.name.ilike(like))

    total_companies = int((await db.execute(count_q)).scalar_one() or 0)
    companies = (
        (await db.execute(base_q.order_by(Company.name.asc()).limit(limit).offset(offset)))
        .scalars()
        .all()
    )
    if not companies:
        return {"total_companies": total_companies, "items": []}

    comp_ids = [c.id for c in companies]
    dom_rows = (
        await db.execute(
            select(CompanyDomain.company_id, CompanyDomain.domain).where(
                CompanyDomain.company_id.in_(comp_ids),
                CompanyDomain.is_active.is_(True),
            )
        )
    ).all()
    domain_by_comp: dict[int, str] = {}
    for cid, dom in dom_rows:
        if cid not in domain_by_comp and dom:
            domain_by_comp[int(cid)] = str(dom)

    ndjson_lines: list[str] = []
    for comp in companies:
        dom = domain_by_comp.get(comp.id)
        must: list[dict[str, Any]] = [{"exists": {"field": "email"}}]
        if verified_only:
            must.append({"match": {"email_status": "verified"}})
        if dom:
            must.append({"match_phrase": {"company_normalized_domain": normalize_domain(dom) or dom.lower()}})
        else:
            must.append({"match_phrase": {"company_name": comp.name}})
        ndjson_lines.append(json.dumps({"index": "contacts_index"}))
        ndjson_lines.append(
            json.dumps({"size": 0, "track_total_hits": True, "query": {"bool": {"must": must}}})
        )

    owns_client = client is None
    active_client = client or _build_client(timeout_s=15.0)
    counts: list[int] = [0] * len(companies)
    try:
        resp = await active_client.post(
            "/_msearch",
            content="\n".join(ndjson_lines) + "\n",
            headers={"Content-Type": "application/x-ndjson"},
        )
        if resp.status_code < 400:
            responses = resp.json().get("responses", [])
            for idx, r in enumerate(responses[: len(companies)]):
                total_obj = r.get("hits", {}).get("total", {})
                counts[idx] = int(total_obj.get("value", 0) if isinstance(total_obj, dict) else (total_obj or 0))
    finally:
        if owns_client:
            await active_client.aclose()

    items = [
        {
            "company_id": comp.id,
            "company_name": comp.name,
            "domain": domain_by_comp.get(comp.id),
            "opensearch_contacts_count": counts[idx],
        }
        for idx, comp in enumerate(companies)
    ]
    return {"total_companies": total_companies, "items": items}


async def search_opensearch_templates(
    *,
    q: str | None = None,
    limit: int = 25,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Query templates-v1 index for email subjects and template metadata."""
    must: list[dict[str, Any]] = []
    if q and q.strip():
        must.append(
            {
                "multi_match": {
                    "query": q.strip(),
                    "fields": ["name^3", "subject^2", "id", "category"],
                }
            }
        )
    body = {
        "size": max(1, min(100, int(limit))),
        "track_total_hits": False,
        "sort": [{"updated_at": {"order": "desc", "unmapped_type": "date"}}],
        "query": {"bool": {"must": must}} if must else {"match_all": {}},
    }
    owns_client = client is None
    active_client = client or _build_client(timeout_s=12.0)
    try:
        r = await active_client.post("/templates-v1/_search", json=body)
        if r.status_code >= 400:
            raise OpenSearchError(f"OpenSearch templates query failed ({r.status_code})")
        hits = r.json().get("hits", {}).get("hits", [])
        items = []
        for h in hits:
            src = h.get("_source") or {}
            items.append(
                {
                    "id": str(src.get("id") or h.get("_id") or ""),
                    "name": src.get("name") or "Untitled template",
                    "subject": src.get("subject") or "",
                    "preview_text": src.get("preview_text") or "",
                    "body_type": src.get("body_type") or "html",
                    "channel": src.get("channel") or "email",
                    "s3_key": src.get("s3_key"),
                    "status": src.get("status") or "active",
                    "updated_at": src.get("updated_at"),
                }
            )
        return {"count": len(items), "items": items}
    finally:
        if owns_client:
            await active_client.aclose()


async def search_opensearch_sequences(
    *,
    q: str | None = None,
    limit: int = 25,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Query sequences-v1 index for email outreach sequences."""
    must: list[dict[str, Any]] = []
    if q and q.strip():
        must.append(
            {
                "multi_match": {
                    "query": q.strip(),
                    "fields": ["name^3", "status", "channel", "id"],
                }
            }
        )
    body = {
        "size": max(1, min(100, int(limit))),
        "track_total_hits": False,
        "sort": [{"updated_at": {"order": "desc", "unmapped_type": "date"}}],
        "query": {"bool": {"must": must}} if must else {"match_all": {}},
    }
    owns_client = client is None
    active_client = client or _build_client(timeout_s=12.0)
    try:
        r = await active_client.post("/sequences-v1/_search", json=body)
        if r.status_code >= 400:
            raise OpenSearchError(f"OpenSearch sequences query failed ({r.status_code})")
        hits = r.json().get("hits", {}).get("hits", [])
        items = []
        for h in hits:
            src = h.get("_source") or {}
            items.append(
                {
                    "id": str(src.get("id") or h.get("_id") or ""),
                    "name": src.get("name") or "Untitled sequence",
                    "channel": src.get("channel") or "email",
                    "status": src.get("status") or "active",
                    "updated_at": src.get("updated_at"),
                }
            )
        return {"count": len(items), "items": items}
    finally:
        if owns_client:
            await active_client.aclose()


async def get_opensearch_sequence_detail(
    sequence_id: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Fetch a sequence, its ordered steps from sequence-steps-v1, and linked templates-v1 metadata."""
    sid = sequence_id.strip()
    owns_client = client is None
    active_client = client or _build_client(timeout_s=12.0)
    try:
        seq_res = await active_client.post(
            "/sequences-v1/_search",
            json={
                "size": 1,
                "query": {
                    "bool": {
                        "should": [
                            {"term": {"id.keyword": sid}},
                            {"term": {"id": sid}},
                            {"match_phrase": {"id": sid}},
                        ],
                        "minimum_should_match": 1,
                    }
                },
            },
        )
        seq_hits = seq_res.json().get("hits", {}).get("hits", []) if seq_res.status_code < 400 else []
        seq_src = (seq_hits[0].get("_source") if seq_hits else None) or {"id": sid, "name": sid, "status": "unknown"}

        steps_res = await active_client.post(
            "/sequence-steps-v1/_search",
            json={
                "size": 25,
                "sort": [{"step_order": {"order": "asc", "unmapped_type": "integer"}}],
                "query": {
                    "bool": {
                        "should": [
                            {"term": {"sequence_id.keyword": sid}},
                            {"term": {"sequence_id": sid}},
                            {"match_phrase": {"sequence_id": sid}},
                        ],
                        "minimum_should_match": 1,
                    }
                },
            },
        )
        step_hits = steps_res.json().get("hits", {}).get("hits", []) if steps_res.status_code < 400 else []
        raw_steps = [h.get("_source") or {} for h in step_hits]

        tpl_ids = list(
            {
                str(s.get("template_id") or (s.get("branches") or {}).get("default", {}).get("template_id") or "").strip()
                for s in raw_steps
            }
            - {""}
        )
        tpl_map: dict[str, dict[str, Any]] = {}
        if tpl_ids:
            tpl_res = await active_client.post(
                "/templates-v1/_search",
                json={
                    "size": len(tpl_ids),
                    "query": {
                        "bool": {
                            "should": [
                                {"terms": {"id.keyword": tpl_ids}},
                                {"terms": {"id": tpl_ids}},
                            ],
                            "minimum_should_match": 1,
                        }
                    },
                },
            )
            if tpl_res.status_code < 400:
                for h in tpl_res.json().get("hits", {}).get("hits", []):
                    src = h.get("_source") or {}
                    tid = str(src.get("id") or h.get("_id") or "")
                    if tid:
                        tpl_map[tid] = src

        steps = []
        for s in raw_steps:
            tid = str(
                s.get("template_id")
                or (s.get("branches") or {}).get("default", {}).get("template_id")
                or ""
            ).strip()
            tpl = tpl_map.get(tid) or {}
            delay_amt = int(s.get("delay_amount") or 0)
            delay_unit = str(s.get("delay_unit") or "days")
            delay_sec = int(s.get("delay_seconds") or 0)
            delay_days = max(0, round(delay_sec / 86400)) if delay_sec else (delay_amt if delay_unit.startswith("day") else 0)
            steps.append(
                {
                    "id": str(s.get("id") or ""),
                    "step_order": int(s.get("step_order") or 1),
                    "step_type": s.get("step_type") or "email",
                    "condition": s.get("condition") or "always",
                    "delay_amount": delay_amt,
                    "delay_unit": delay_unit,
                    "delay_days": delay_days,
                    "template_id": tid or None,
                    "template_name": tpl.get("name"),
                    "subject": tpl.get("subject"),
                    "s3_key": tpl.get("s3_key"),
                }
            )

        return {
            "id": str(seq_src.get("id") or sid),
            "name": seq_src.get("name") or "Untitled sequence",
            "channel": seq_src.get("channel") or "email",
            "status": seq_src.get("status") or "active",
            "steps": steps,
        }
    finally:
        if owns_client:
            await active_client.aclose()
