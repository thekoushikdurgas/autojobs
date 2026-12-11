"""AI Ark contact sync: People Preview → Export Single Person with Email (no async jobs)."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
# Import app.models.* before app.mail.* to avoid circular import via models.__init__.
from app.models.company import Company
from app.models.job import JobPosting
from app.models.matching import JobMatch
from app.mail.intelligence_service import register_company_domain
from app.mail.models import CompanyDomain
from app.mail.parser import is_public_email_domain, normalize_domain, normalize_email
from app.outreach.company_domain_match import select_company_domains
from app.outreach.contact_service import upsert_contact

logger = logging.getLogger(__name__)

DEFAULT_REVEAL_THRESHOLD = 25  # kept for CLI compat; caps preview page size preference
DEFAULT_MAX_CREDITS_PER_COMPANY = 50.0
DEFAULT_MAX_PER_COMPANY = 15
_MAX_PREVIEW_ATTEMPTS = 50


class AiArkError(RuntimeError):
    """Raised when AI Ark is unconfigured or returns a non-retryable error."""


class AiArkCreditCeilingError(AiArkError):
    """Raised when estimated or available credits exceed the configured ceiling."""


def get_ai_ark_api_keys() -> list[str]:
    """Collect API keys from AI_ARK_API_KEYS, AI_ARK_API_KEY, and AI_ARK_API_KEY_2..5."""
    keys: list[str] = []
    seen: set[str] = set()

    def _add(raw: str | None) -> None:
        if not raw:
            return
        for part in re.split(r"[\s,;]+", str(raw).strip()):
            token = part.strip()
            if token and token not in seen:
                seen.add(token)
                keys.append(token)

    _add(getattr(settings, "AI_ARK_API_KEYS", "") or "")
    _add(getattr(settings, "AI_ARK_API_KEY", "") or "")
    for idx in range(2, 6):
        _add(getattr(settings, f"AI_ARK_API_KEY_{idx}", "") or "")
        _add(os.environ.get(f"AI_ARK_API_KEY_{idx}", ""))
    return keys


def mask_ai_ark_key(key: str) -> str:
    token = (key or "").strip()
    if len(token) <= 8:
        return "***"
    return f"{token[:4]}…{token[-4:]}"


def is_ai_ark_configured() -> bool:
    return bool(get_ai_ark_api_keys())


def _base_url() -> str:
    return (settings.AI_ARK_BASE_URL or "https://api.ai-ark.com/api/developer-portal").strip().rstrip("/")


def _api_key() -> str:
    keys = get_ai_ark_api_keys()
    if not keys:
        raise AiArkError(
            "AI Ark is not configured (set AI_ARK_API_KEY or AI_ARK_API_KEYS)."
        )
    return keys[0]


def _build_client(timeout_s: float = 60.0, *, api_key: str | None = None) -> httpx.AsyncClient:
    token = (api_key or _api_key()).strip()
    return httpx.AsyncClient(
        base_url=_base_url(),
        headers={
            "X-TOKEN": token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        timeout=timeout_s,
        trust_env=False,
    )


def _retry_after_seconds(response: httpx.Response, attempt: int) -> float:
    raw = response.headers.get("Retry-After")
    if raw is not None:
        try:
            return max(0.0, float(raw))
        except ValueError:
            pass
    return min(30.0, 1.0 * (2**attempt))


def _safe_json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except Exception:
        return {"raw": (response.text or "")[:500]}


async def _request_json(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    paid: bool = False,
    max_attempts: int = 3,
    allow_404: bool = False,
) -> Any:
    last_exc: BaseException | None = None
    for attempt in range(max_attempts):
        try:
            response = await client.request(method, path, json=json_body, params=params)
        except httpx.HTTPError as exc:
            last_exc = exc
            if paid or attempt >= max_attempts - 1:
                raise AiArkError(f"AI Ark transport error on {method} {path}: {exc}") from exc
            await asyncio.sleep(min(30.0, 1.0 * (2**attempt)))
            continue

        if response.status_code == 404 and allow_404:
            return {"_status": 404, "raw": _safe_json(response)}

        if response.status_code == 429:
            if attempt >= max_attempts - 1:
                raise AiArkError(f"AI Ark rate_limited on {method} {path}")
            await asyncio.sleep(max(1.0, _retry_after_seconds(response, attempt)))
            continue

        if response.status_code == 402:
            raise AiArkCreditCeilingError(f"AI Ark HTTP 402 on {method} {path}: not enough credits")

        if response.status_code >= 500:
            if paid or attempt >= max_attempts - 1:
                raise AiArkError(f"AI Ark server error {response.status_code} on {method} {path}")
            await asyncio.sleep(_retry_after_seconds(response, attempt))
            continue

        if response.status_code >= 400:
            detail = _safe_json(response)
            raise AiArkError(f"AI Ark HTTP {response.status_code} on {method} {path}: {detail}")

        if not response.content:
            return {}
        return _safe_json(response)

    assert last_exc is not None
    raise AiArkError(f"AI Ark request failed: {last_exc}") from last_exc


def _domain_filter(values: list[str]) -> dict[str, Any]:
    """AI Ark account.domain uses location-style arrays, not industries mode/content objects."""
    return {"any": {"include": [str(v) for v in values if str(v).strip()]}}


def build_people_filters(
    *,
    company_name: str,
    company_domains: list[str] | None = None,
    company_domain: str | None = None,
) -> dict[str, Any]:
    """Build AI Ark people preview filters for one Autojobs company."""
    domains = select_company_domains(
        company_name, company_domains or ([company_domain] if company_domain else [])
    )
    account: dict[str, Any] = {}
    if domains:
        account["domain"] = _domain_filter(domains)
    return {"account": account} if account else {}


def estimate_export_single_credits(*, preview_pages: int, people: int) -> float:
    """Preview is 1 credit/page; export/single charges 1 only when an email is found (budget people)."""
    return float(max(0, preview_pages)) + float(max(0, people))


async def fetch_credits(client: httpx.AsyncClient) -> dict[str, Any]:
    data = await _request_json(client, "GET", "/v1/payments/credits", paid=False)
    return data if isinstance(data, dict) else {"raw": data}


def _available_credits(payload: dict[str, Any]) -> float | None:
    for key in ("total", "credits", "balance", "available", "remaining", "credit"):
        if key in payload and payload[key] is not None:
            try:
                return float(payload[key])
            except (TypeError, ValueError):
                continue
    data = payload.get("data")
    if isinstance(data, dict):
        return _available_credits(data)
    return None


async def probe_api_key_credits(api_key: str, *, timeout_s: float = 30.0) -> float | None:
    """Return available credits for one key, or None if the probe failed."""
    async with _build_client(timeout_s=timeout_s, api_key=api_key) as client:
        try:
            payload = await fetch_credits(client)
        except AiArkError as exc:
            logger.warning("AI Ark credit probe failed for %s: %s", mask_ai_ark_key(api_key), exc)
            return None
    return _available_credits(payload)


async def select_api_key_with_credits(
    *,
    min_credits: float = 2.0,
    keys: list[str] | None = None,
) -> tuple[str, float | None, list[dict[str, Any]]]:
    """Pick the first key with enough credits. Returns (key, credits, probe_rows)."""
    pool = keys if keys is not None else get_ai_ark_api_keys()
    if not pool:
        raise AiArkError("AI Ark is not configured (set AI_ARK_API_KEY or AI_ARK_API_KEYS).")
    rows: list[dict[str, Any]] = []
    fallback: tuple[str, float | None] | None = None
    for key in pool:
        avail = await probe_api_key_credits(key)
        rows.append({"key": mask_ai_ark_key(key), "credits": avail})
        if avail is None:
            if fallback is None:
                fallback = (key, None)
            continue
        if fallback is None or (fallback[1] is not None and avail > (fallback[1] or 0)):
            fallback = (key, avail)
        if avail >= min_credits:
            return key, avail, rows
    if fallback is not None:
        return fallback[0], fallback[1], rows
    return pool[0], None, rows


async def people_preview(
    client: httpx.AsyncClient,
    *,
    filters: dict[str, Any],
    page: int = 0,
    size: int = 1,
) -> dict[str, Any]:
    body = {**filters, "page": int(page), "size": max(1, min(100, int(size)))}
    data = await _request_json(client, "POST", "/v1/people/preview", json_body=body, paid=True)
    if not isinstance(data, dict):
        raise AiArkError("AI Ark people preview returned a non-object payload.")
    return data


def _total_elements(payload: dict[str, Any]) -> int:
    for key in ("totalElements", "total_elements", "total"):
        if key in payload and payload[key] is not None:
            try:
                return int(payload[key])
            except (TypeError, ValueError):
                continue
    return 0


def _emails_from_person(row: dict[str, Any]) -> list[str]:
    emails: list[str] = []
    email_obj = row.get("email")
    if isinstance(email_obj, dict):
        output = email_obj.get("output")
        if isinstance(output, list):
            for item in output:
                if isinstance(item, str):
                    emails.append(item)
                elif isinstance(item, dict):
                    for key in ("address", "email", "value"):
                        if item.get(key):
                            emails.append(str(item[key]))
                            break
        for key in ("address", "email", "value"):
            if email_obj.get(key):
                emails.append(str(email_obj[key]))
    elif isinstance(email_obj, str):
        emails.append(email_obj)
    if row.get("emails") and isinstance(row["emails"], list):
        for item in row["emails"]:
            if isinstance(item, str):
                emails.append(item)
            elif isinstance(item, dict):
                for key in ("address", "email"):
                    if item.get(key):
                        emails.append(str(item[key]))
                        break
    seen: set[str] = set()
    out: list[str] = []
    for raw in emails:
        norm = normalize_email(raw)
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def normalize_ai_ark_person(row: dict[str, Any]) -> dict[str, Any]:
    # v2 export/single wraps the person in {status, error, data}
    if isinstance(row.get("data"), dict) and ("profile" in row["data"] or "id" in row["data"]):
        row = row["data"]
    profile = row.get("profile") if isinstance(row.get("profile"), dict) else {}
    link = row.get("link") if isinstance(row.get("link"), dict) else {}
    company = row.get("company") if isinstance(row.get("company"), dict) else {}
    if not company and isinstance(row.get("account"), dict):
        company = row["account"]
    emails = _emails_from_person(row)
    domain = None
    company_link = company.get("link") if isinstance(company.get("link"), dict) else {}
    if company_link.get("domain"):
        domain = normalize_domain(str(company_link["domain"]))
    elif company.get("domain"):
        domain = normalize_domain(str(company["domain"]))
    full_name = (
        str(profile.get("full_name") or "").strip()
        or f"{profile.get('first_name') or ''} {profile.get('last_name') or ''}".strip()
        or None
    )
    person_id = str(
        row.get("id") or row.get("identifier") or (emails[0] if emails else "")
    ).strip()
    return {
        "id": person_id or None,
        "full_name": full_name,
        "title": str(profile.get("title") or profile.get("headline") or "").strip() or None,
        "linkedin_url": str(link.get("linkedin") or "").strip() or None,
        "company_name": str(company.get("name") or "").strip() or None,
        "company_domain": domain,
        "email": emails[0] if emails else "",
        "emails": emails,
        "source": "ai_ark",
    }


async def export_single_person(
    client: httpx.AsyncClient,
    *,
    person_id: str | None = None,
    linkedin_url: str | None = None,
) -> dict[str, Any] | None:
    """Enrich one person via /v2/people/export/single (sync, no webhook)."""
    body: dict[str, Any] = {}
    if person_id:
        body["id"] = person_id
    if linkedin_url:
        body["url"] = linkedin_url
    if not body:
        return None
    # Prefer Clay-compatible v2: 200 + data:null when not found (instead of 404).
    try:
        data = await _request_json(
            client, "POST", "/v2/people/export/single", json_body=body, paid=True, allow_404=True
        )
    except AiArkError:
        data = await _request_json(
            client, "POST", "/v1/people/export/single", json_body=body, paid=True, allow_404=True
        )
    if not isinstance(data, dict):
        return None
    if data.get("_status") == 404:
        return None
    if data.get("data") is None and data.get("status") in (200, None) and "error" in data:
        # v2 not-found envelope
        if data.get("error") or data.get("data") is None and data.get("status") != 200:
            if data.get("data") is None and not data.get("profile"):
                return None
    if isinstance(data.get("data"), dict):
        return data["data"]
    if data.get("profile") or data.get("id"):
        return data
    return None


async def collect_preview_people(
    client: httpx.AsyncClient,
    *,
    filters: dict[str, Any],
    max_people: int,
) -> tuple[int, list[dict[str, Any]], int]:
    """Page People Preview until max_people IDs collected. Returns (total, rows, pages_used)."""
    collected: list[dict[str, Any]] = []
    page = 0
    pages_used = 0
    total = 0
    while len(collected) < max_people:
        size = min(100, max_people - len(collected))
        preview = await people_preview(client, filters=filters, page=page, size=size)
        pages_used += 1
        if page == 0:
            total = _total_elements(preview)
        rows = preview.get("content") if isinstance(preview.get("content"), list) else []
        if not rows:
            break
        for row in rows:
            if isinstance(row, dict):
                collected.append(row)
                if len(collected) >= max_people:
                    break
        if len(rows) < size:
            break
        page += 1
        # Safety: don't burn endless preview credits
        if pages_used >= 20:
            break
    return total, collected, pages_used


def _clamp_people_to_credit_budget(*, max_per_company: int, max_credits_per_company: float) -> int:
    """Never request more people/pages than the per-company credit ceiling allows."""
    target = max(1, min(10000, int(max_per_company)))
    if max_credits_per_company < 1:
        raise AiArkCreditCeilingError(
            f"estimated credits exceed max_credits_per_company={max_credits_per_company}"
        )
    # Reserve ≥1 credit for preview; remaining budget caps enrich attempts.
    remain = max(0, int(float(max_credits_per_company) - 1.0))
    if remain < 1:
        raise AiArkCreditCeilingError(
            f"estimated credits exceed max_credits_per_company={max_credits_per_company}"
        )
    return max(1, min(target, remain))


def _preview_attempt_budget(*, target: int, max_credits_per_company: float) -> int:
    """How many preview rows to fetch (oversample for no-email misses), hard-capped by credits."""
    credit_room = max(1, int(float(max_credits_per_company) - 1.0))
    oversample = max(target, min(target * 3, _MAX_PREVIEW_ATTEMPTS))
    return max(1, min(oversample, credit_room, _MAX_PREVIEW_ATTEMPTS))


async def collect_via_export_single(
    client: httpx.AsyncClient,
    *,
    filters: dict[str, Any],
    max_per_company: int,
    max_credits_per_company: float,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Preview people for a company, then enrich each with export/single."""
    target = _clamp_people_to_credit_budget(
        max_per_company=max_per_company,
        max_credits_per_company=max_credits_per_company,
    )
    # Oversample preview IDs: some export/single calls return no email.
    # Keep trying until we hit `target` emails or the credit ceiling.
    attempt_budget = _preview_attempt_budget(
        target=target, max_credits_per_company=max_credits_per_company
    )
    total, preview_rows, pages_used = await collect_preview_people(
        client, filters=filters, max_people=attempt_budget
    )
    spent = float(pages_used)
    items: list[dict[str, Any]] = []
    attempts = 0
    for row in preview_rows:
        if len(items) >= target:
            break
        if spent + 1 > max_credits_per_company:
            break
        pid = str(row.get("id") or "").strip()
        linkedin = None
        link = row.get("link") if isinstance(row.get("link"), dict) else {}
        if link.get("linkedin"):
            linkedin = str(link["linkedin"])
        if not pid and not linkedin:
            continue
        try:
            enriched = await export_single_person(client, person_id=pid or None, linkedin_url=linkedin)
        except AiArkCreditCeilingError:
            raise
        except AiArkError as exc:
            logger.warning("AI Ark export/single skipped id=%s: %s", pid, exc)
            continue
        # Charge budget conservatively: count 1 per attempt (API only bills when found).
        spent += 1.0
        attempts += 1
        if not enriched:
            continue
        item = normalize_ai_ark_person(enriched)
        if item.get("email"):
            items.append(item)
    meta = {
        "path": "export_single",
        "total": total,
        "preview_rows": len(preview_rows),
        "preview_pages": pages_used,
        "export_attempts": attempts,
        "enriched": len(items),
        "credits_budgeted": spent,
    }
    return items, meta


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


async def import_ai_ark_contacts_for_user(
    db: AsyncSession,
    *,
    owner_id: int,
    items: list[dict[str, Any]],
    target_company_id: int | None = None,
    eligibility_status: str = "verified",
) -> dict[str, int]:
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
                db, company_id=cid, domain=dom, source="ai_ark", verification_status="inferred"
            )
        ref = str(item.get("id") or item.get("linkedin_url") or email)
        _, created = await upsert_contact(
            db,
            owner_id=owner_id,
            email=email,
            full_name=str(item.get("full_name") or "").strip() or None,
            company_id=cid,
            job_title=str(item.get("title") or "").strip() or None,
            linkedin_url=str(item.get("linkedin_url") or "").strip() or None,
            source="ai_ark",
            eligibility_status=eligibility_status,
            relationship_label="cold",
            evidence_summary="Imported from AI Ark",
            evidence_source_ref=f"ai_ark:{ref}",
        )
        if created or email:
            imported += 1
    await db.flush()
    return {"imported": imported, "skipped": skipped}


async def collect_contacts_for_company(
    client: httpx.AsyncClient,
    *,
    company_name: str,
    company_domain: str | None = None,
    company_domains: list[str] | None = None,
    max_per_company: int,
    reveal_threshold: int = DEFAULT_REVEAL_THRESHOLD,
    max_credits_per_company: float = DEFAULT_MAX_CREDITS_PER_COMPANY,
    dry_run: bool = False,
    check_balance: bool = True,
) -> dict[str, Any]:
    selected = select_company_domains(
        company_name, company_domains or ([company_domain] if company_domain else [])
    )
    primary = selected[0] if selected else company_domain
    filters = build_people_filters(
        company_name=company_name,
        company_domains=selected,
        company_domain=primary,
    )
    if not filters:
        return {
            "path": "empty",
            "total": 0,
            "company_name": company_name,
            "company_domain": primary,
            "company_domains": selected,
            "items": [],
        }

    # Cheap count: size=1 preview page (1 credit).
    preview = await people_preview(client, filters=filters, page=0, size=1)
    total = _total_elements(preview)
    path = "empty" if total <= 0 else "export_single"
    meta = {
        "path": path,
        "total": total,
        "company_name": company_name,
        "company_domain": primary,
        "company_domains": selected,
        "reveal_threshold": reveal_threshold,
    }
    if dry_run or path == "empty":
        return {**meta, "items": [], "imported_preview": min(total, max_per_company)}

    effective_max = min(max_per_company, total)
    effective_credits = float(max_credits_per_company)
    if check_balance:
        try:
            credits_payload = await fetch_credits(client)
            avail = _available_credits(credits_payload)
            # Count preview already spent 1 credit; tighten ceiling to remaining balance.
            if avail is not None:
                remaining = max(0.0, float(avail))
                if remaining < 1:
                    raise AiArkCreditCeilingError(
                        f"AI Ark available credits={avail}; need at least ~2 for preview+export/single"
                    )
                if remaining < effective_credits:
                    logger.warning(
                        "AI Ark credits=%.1f below max_credits_per_company=%.1f; "
                        "clamping company budget to remaining balance",
                        avail,
                        effective_credits,
                    )
                    effective_credits = remaining
            need = min(
                effective_credits,
                estimate_export_single_credits(
                    preview_pages=max(1, (_clamp_people_to_credit_budget(
                        max_per_company=effective_max,
                        max_credits_per_company=effective_credits,
                    ) + 99) // 100),
                    people=_clamp_people_to_credit_budget(
                        max_per_company=effective_max,
                        max_credits_per_company=effective_credits,
                    ),
                ),
            )
            if avail is not None and avail < need:
                logger.warning(
                    "AI Ark credits=%s below estimated need=%s; proceeding with clamped credit budget=%.1f",
                    avail,
                    need,
                    effective_credits,
                )
        except AiArkCreditCeilingError:
            raise
        except AiArkError as exc:
            logger.warning("AI Ark credit check skipped: %s", exc)

    items, collect_meta = await collect_via_export_single(
        client,
        filters=filters,
        max_per_company=effective_max,
        max_credits_per_company=effective_credits,
    )
    return {**meta, **collect_meta, "items": items}


async def sync_tracked_company_contacts_ai_ark(
    db: AsyncSession,
    *,
    owner_id: int,
    company_ids: list[int] | None = None,
    include_all_companies: bool = False,
    max_per_company: int = 15,
    reveal_threshold: int = DEFAULT_REVEAL_THRESHOLD,
    max_credits_per_company: float = DEFAULT_MAX_CREDITS_PER_COMPANY,
    require_domain: bool = False,
    dry_run: bool = False,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    if not is_ai_ark_configured() and client is None:
        raise AiArkError("AI Ark is not configured (set AI_ARK_API_KEY or AI_ARK_API_KEYS).")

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
        return {"companies_checked": 0, "imported": 0, "skipped": 0, "details": []}

    companies = (await db.execute(select(Company).where(Company.id.in_(target_ids)))).scalars().all()
    domain_rows = (
        await db.execute(
            select(
                CompanyDomain.company_id,
                CompanyDomain.domain,
                CompanyDomain.domain_type,
                CompanyDomain.verification_status,
                CompanyDomain.confidence_score,
            ).where(
                CompanyDomain.company_id.in_(target_ids),
                CompanyDomain.is_active.is_(True),
            )
        )
    ).all()
    domains_by_comp: dict[int, list[dict[str, Any]]] = {}
    for cid, dom, dtype, vstatus, conf in domain_rows:
        if not dom:
            continue
        domains_by_comp.setdefault(int(cid), []).append(
            {
                "domain": str(dom),
                "domain_type": str(dtype or ""),
                "verification_status": str(vstatus or ""),
                "confidence_score": float(conf or 0.0),
            }
        )

    company_meta = [
        (int(c.id), str(c.name), domains_by_comp.get(int(c.id), [])) for c in companies
    ]
    if require_domain:
        company_meta = [(cid, name, doms) for cid, name, doms in company_meta if doms]

    await db.commit()

    key_pool = get_ai_ark_api_keys()
    owns_client = client is None
    active_key: str | None = None
    active_client = client
    if owns_client:
        active_key, key_credits, probe_rows = await select_api_key_with_credits(min_credits=2.0)
        logger.info(
            "AI Ark using key %s (credits=%s); probed=%s",
            mask_ai_ark_key(active_key),
            key_credits,
            probe_rows,
        )
        active_client = _build_client(timeout_s=90.0, api_key=active_key)
    assert active_client is not None
    collected_by_company: list[tuple[int, list[dict[str, Any]], dict[str, Any]]] = []
    details: list[dict[str, Any]] = []
    try:
        for cid, cname, dom_rows in company_meta:
            selected = select_company_domains(cname, dom_rows)
            tried_keys: set[str] = set()
            last_exc: BaseException | None = None
            while True:
                try:
                    result = await collect_contacts_for_company(
                        active_client,
                        company_name=cname,
                        company_domain=selected[0] if selected else None,
                        company_domains=selected,
                        max_per_company=max_per_company,
                        reveal_threshold=reveal_threshold,
                        max_credits_per_company=max_credits_per_company,
                        dry_run=dry_run,
                    )
                    details.append(
                        {
                            "company_id": cid,
                            **{
                                k: result[k]
                                for k in (
                                    "path",
                                    "total",
                                    "company_domain",
                                    "company_domains",
                                    "enriched",
                                )
                                if k in result
                            },
                        }
                    )
                    collected_by_company.append((cid, list(result.get("items") or []), result))
                    last_exc = None
                    break
                except AiArkCreditCeilingError as exc:
                    last_exc = exc
                    if not owns_client or active_key is None:
                        break
                    tried_keys.add(active_key)
                    remaining = [k for k in key_pool if k not in tried_keys]
                    if not remaining:
                        break
                    nxt, nxt_credits, _ = await select_api_key_with_credits(
                        min_credits=2.0, keys=remaining
                    )
                    logger.warning(
                        "AI Ark key %s hit credit ceiling for company_id=%s; "
                        "failover to %s (credits=%s)",
                        mask_ai_ark_key(active_key),
                        cid,
                        mask_ai_ark_key(nxt),
                        nxt_credits,
                    )
                    await active_client.aclose()
                    active_key = nxt
                    active_client = _build_client(timeout_s=90.0, api_key=active_key)
                except Exception as exc:
                    last_exc = exc
                    break
            if last_exc is not None:
                logger.warning("AI Ark company fetch skipped company_id=%s: %s", cid, last_exc)
                details.append({"company_id": cid, "error": f"{type(last_exc).__name__}: {last_exc}"})
                if company_ids is not None and len(target_ids) == 1:
                    raise last_exc
                continue
    finally:
        if owns_client:
            await active_client.aclose()

    if dry_run:
        return {
            "companies_checked": len(collected_by_company),
            "imported": 0,
            "skipped": 0,
            "details": details,
            "dry_run": True,
        }

    total_imported = 0
    total_skipped = 0
    checked_count = 0
    for cid, collected, _meta in collected_by_company:
        try:
            imp = await import_ai_ark_contacts_for_user(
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
            logger.warning("AI Ark company sync skipped company_id=%s: %s", cid, exc)
            try:
                await db.rollback()
            except Exception:
                logger.exception("AI Ark company sync rollback failed company_id=%s", cid)
            continue

    return {
        "companies_checked": checked_count,
        "imported": total_imported,
        "skipped": total_skipped,
        "details": details,
    }
