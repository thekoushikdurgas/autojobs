"""RevAuto hybrid contact sync: free search, reveal for small audiences, export for large."""

from __future__ import annotations

import asyncio
import csv
import io
import logging
import uuid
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
from app.outreach.company_domain_match import score_company_domain, select_company_domains
from app.outreach.contact_service import upsert_contact

logger = logging.getLogger(__name__)

DEFAULT_REVEAL_THRESHOLD = 25
DEFAULT_MAX_CHARGE_PER_COMPANY = 25
_MAX_COUNT_PROGRESS_ATTEMPTS = 8
_EXPORT_POLL_ATTEMPTS = 60
_EXPORT_POLL_SLEEP_S = 2.0


class RevAutoError(RuntimeError):
    """Raised when RevAuto is unconfigured or returns a non-retryable error."""


class RevAutoCreditCeilingError(RevAutoError):
    """Raised when a quoted export would exceed the configured credit ceiling."""


def is_revauto_configured() -> bool:
    return bool((settings.REVAUTO_API_KEY or "").strip())


def _base_url() -> str:
    return (settings.REVAUTO_BASE_URL or "https://revauto.ai").strip().rstrip("/")


def _api_key() -> str:
    key = (settings.REVAUTO_API_KEY or "").strip()
    if not key:
        raise RevAutoError("RevAuto is not configured (REVAUTO_API_KEY missing).")
    return key


def _build_client(timeout_s: float = 45.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=_base_url(),
        headers={
            "X-API-Key": _api_key(),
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


async def _request_json(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    paid: bool = False,
    max_attempts: int = 3,
) -> Any:
    """HTTP helper. Retries free reads on 429/5xx; paid calls are not retried on ambiguity."""
    last_exc: BaseException | None = None
    for attempt in range(max_attempts):
        try:
            response = await client.request(
                method, path, json=json_body, params=params, headers=headers
            )
        except httpx.HTTPError as exc:
            last_exc = exc
            if paid or attempt >= max_attempts - 1:
                raise RevAutoError(f"RevAuto transport error on {method} {path}: {exc}") from exc
            await asyncio.sleep(min(30.0, 1.0 * (2**attempt)))
            continue

        if response.status_code == 429:
            body: dict[str, Any] = {}
            try:
                body = response.json()
            except Exception:
                body = {}
            err = str(body.get("error") or "")
            if err in ("quota_exceeded", "fair_use_limit", "integration_budget_exceeded") or paid:
                raise RevAutoError(f"RevAuto {err or 'rate_limited'} on {method} {path}")
            if attempt >= max_attempts - 1:
                raise RevAutoError(f"RevAuto rate_limited on {method} {path}")
            await asyncio.sleep(_retry_after_seconds(response, attempt))
            continue

        if response.status_code >= 500:
            if paid or attempt >= max_attempts - 1:
                raise RevAutoError(f"RevAuto server error {response.status_code} on {method} {path}")
            await asyncio.sleep(_retry_after_seconds(response, attempt))
            continue

        if response.status_code >= 400:
            detail = ""
            try:
                detail = str(response.json())
            except Exception:
                detail = (response.text or "")[:300]
            raise RevAutoError(f"RevAuto HTTP {response.status_code} on {method} {path}: {detail}")

        if not response.content:
            return {}
        content_type = (response.headers.get("content-type") or "").lower()
        if "json" in content_type or response.text[:1] in ("{", "["):
            return response.json()
        return {"raw": response.text, "content_type": content_type}

    assert last_exc is not None
    raise RevAutoError(f"RevAuto request failed: {last_exc}") from last_exc


async def check_connection(client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    owns = client is None
    active = client or _build_client(timeout_s=15.0)
    try:
        data = await _request_json(active, "GET", "/api/v1/connection", paid=False)
        if isinstance(data, dict):
            data.setdefault("configured", True)
            return data
        return {"configured": True, "raw": data}
    finally:
        if owns:
            await active.aclose()


async def get_filters(client: httpx.AsyncClient) -> dict[str, Any]:
    data = await _request_json(client, "GET", "/api/v1/filters", paid=False)
    return data if isinstance(data, dict) else {}


def _filter_property_keys(filters_schema: dict[str, Any]) -> set[str]:
    """Return exact supported filter field names from GET /api/v1/filters."""
    filters = filters_schema.get("filters")
    if isinstance(filters, dict):
        props = filters.get("properties")
        if isinstance(props, dict):
            return {str(k) for k in props.keys()}
    # Tolerate flattened test doubles: {"fields": ["companyDomains", ...]}
    fields = filters_schema.get("fields")
    if isinstance(fields, list):
        return {str(x) for x in fields if isinstance(x, str)}
    if isinstance(fields, dict):
        return {str(k) for k in fields.keys()}
    return set()


def build_company_filters(
    filters_schema: dict[str, Any],
    *,
    company_name: str,
    company_domain: str | None = None,
    company_domains: list[str] | None = None,
) -> dict[str, Any] | None:
    """Build a RevAuto filters object using only documented property keys."""
    keys = _filter_property_keys(filters_schema)
    out: dict[str, Any] = {}
    raw_domains: list[str] | list[dict[str, Any]]
    if company_domains:
        raw_domains = list(company_domains)
    elif company_domain:
        raw_domains = [company_domain]
    else:
        raw_domains = []
    domains = select_company_domains(company_name, raw_domains)
    name = (company_name or "").strip()

    use_domains = bool(domains) and "companyDomains" in keys
    # Require a strong canonical match (exact/near label). Weak substring hosts
    # like adobeautosales.com should not beat companyNames=["Adobe"].
    if use_domains and name and "companyNames" in keys:
        if score_company_domain(company_name, domains[0]) < 70.0:
            use_domains = False
    if use_domains:
        out["companyDomains"] = domains
    elif name and "companyNames" in keys:
        out["companyNames"] = [name]
    elif domains and "companyDomains" in keys:
        out["companyDomains"] = domains[:1]
    return out or None


def build_audience_query(
    *, company_name: str, company_domain: str | None, company_domains: list[str] | None = None
) -> str:
    name = (company_name or "").strip()
    domains = select_company_domains(company_name, company_domains or ([company_domain] if company_domain else []))
    dom = domains[0] if domains else (company_domain or "").strip()
    if dom and name:
        return f"people at {name} company domain {dom}"
    if dom:
        return f"people at company domain {dom}"
    return f"people at {name}"


async def search_audience(
    client: httpx.AsyncClient,
    *,
    query: str | None = None,
    filters: dict[str, Any] | None = None,
    limit: int = 25,
    progress_only: bool = False,
) -> dict[str, Any]:
    if bool(query) == bool(filters):
        raise RevAutoError("Send exactly one of query or filters to RevAuto search.")
    body: dict[str, Any] = {"limit": max(1, min(25, int(limit)))}
    if query:
        body["query"] = query
    else:
        body["filters"] = filters
    if progress_only:
        body["progressOnly"] = True
    # Prefer versioned search when available; fall back to agent search for transport/404 only.
    try:
        data = await _request_json(client, "POST", "/api/v1/search", json_body=body, paid=False)
    except RevAutoError as exc:
        msg = str(exc).lower()
        if "invalid_audience" in msg or "http 400" in msg or "http 422" in msg:
            raise
        data = await _request_json(client, "POST", "/api/agent/search", json_body=body, paid=False)
    if not isinstance(data, dict):
        raise RevAutoError("RevAuto search returned a non-object payload.")
    return data


async def search_until_exact(
    client: httpx.AsyncClient,
    *,
    company_name: str,
    company_domain: str | None = None,
    company_domains: list[str] | None = None,
    limit: int = 25,
    allow_partial: bool = False,
    filters_schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run free search and optionally progressOnly until totalIsExact or attempts exhausted."""
    schema = filters_schema if filters_schema is not None else await get_filters(client)
    filters = build_company_filters(
        schema,
        company_name=company_name,
        company_domain=company_domain,
        company_domains=company_domains,
    )
    query: str | None = None if filters else build_audience_query(
        company_name=company_name,
        company_domain=company_domain,
        company_domains=company_domains,
    )

    try:
        result = await search_audience(
            client, query=query, filters=filters, limit=limit, progress_only=False
        )
    except RevAutoError as exc:
        # Bad/unsupported filters → fall back to natural-language query once.
        if filters is not None and ("invalid_audience" in str(exc).lower() or "http 400" in str(exc).lower()):
            query = build_audience_query(
                company_name=company_name,
                company_domain=company_domain,
                company_domains=company_domains,
            )
            filters = None
            result = await search_audience(
                client, query=query, filters=None, limit=limit, progress_only=False
            )
        else:
            raise
    attempts = 0
    while not bool(result.get("totalIsExact")) and attempts < _MAX_COUNT_PROGRESS_ATTEMPTS:
        audience_filters = None
        audience = result.get("audience")
        if isinstance(audience, dict):
            audience_filters = audience.get("filters")
        if not isinstance(audience_filters, dict):
            audience_filters = result.get("filters") if isinstance(result.get("filters"), dict) else filters
        if not isinstance(audience_filters, dict):
            break
        attempts += 1
        result = await search_audience(
            client,
            filters=audience_filters,
            limit=limit,
            progress_only=True,
        )
    if not bool(result.get("totalIsExact")) and not allow_partial:
        raise RevAutoError(
            f"RevAuto count not exact for company={company_name!r} domain={company_domain!r}; "
            "pass allow_partial_export to proceed."
        )
    return result


def _linkedin_url_from_slug(slug: str | None) -> str | None:
    s = (slug or "").strip().strip("/")
    if not s:
        return None
    if s.startswith("http"):
        return s
    return f"https://www.linkedin.com/in/{s}"


def normalize_search_row(row: dict[str, Any]) -> dict[str, Any]:
    slug = str(row.get("linkedin_slug") or "").strip() or None
    identity = str(row.get("identity") or "").strip() or None
    return {
        "identity": identity,
        "linkedin_slug": slug,
        "linkedin_url": _linkedin_url_from_slug(slug),
        "full_name": str(row.get("person_name") or "").strip() or None,
        "title": str(row.get("person_title") or "").strip() or None,
        "seniority": str(row.get("person_seniority") or "").strip() or None,
        "company_name": str(row.get("organization_name") or "").strip() or None,
        "company_domain": normalize_domain(str(row.get("domain") or "")) or None,
        "tier": str(row.get("tier") or "").strip() or None,
        "email": "",
        "has_email": bool(row.get("has_email")),
        "source": "revauto_search",
    }


def normalize_reveal_payload(data: dict[str, Any], *, fallback: dict[str, Any] | None = None) -> dict[str, Any]:
    person = data.get("person") if isinstance(data.get("person"), dict) else {}
    company = data.get("company") if isinstance(data.get("company"), dict) else {}
    fb = fallback or {}
    email = normalize_email(str(person.get("email") or fb.get("email") or "")) or ""
    linkedin = str(person.get("linkedin_url") or fb.get("linkedin_url") or "").strip() or None
    slug = str(data.get("slug") or fb.get("linkedin_slug") or "").strip() or None
    if not linkedin:
        linkedin = _linkedin_url_from_slug(slug)
    domain = normalize_domain(str(company.get("domain") or fb.get("company_domain") or "")) or None
    if not domain and email and "@" in email:
        cand = email.rsplit("@", 1)[1]
        if not is_public_email_domain(cand):
            domain = cand
    identity = str(fb.get("identity") or data.get("identity") or slug or email or "").strip()
    return {
        "identity": identity or None,
        "linkedin_slug": slug,
        "linkedin_url": linkedin,
        "full_name": str(person.get("name") or fb.get("full_name") or "").strip() or None,
        "title": str(person.get("title") or fb.get("title") or "").strip() or None,
        "seniority": str(person.get("seniority") or fb.get("seniority") or "").strip() or None,
        "company_name": str(company.get("name") or fb.get("company_name") or "").strip() or None,
        "company_domain": domain,
        "tier": str((data.get("quality") or {}).get("grade") if isinstance(data.get("quality"), dict) else fb.get("tier") or "")
        or None,
        "email": email,
        "phone": str(person.get("phone") or "").strip() or None,
        "revealed": bool(data.get("revealed")),
        "source": "revauto_reveal",
    }


def normalize_export_row(row: dict[str, Any]) -> dict[str, Any]:
    """Map export CSV/JSON columns (tolerant of naming variants) into import items."""
    def _get(*keys: str) -> str:
        for k in keys:
            if k in row and row[k] not in (None, ""):
                return str(row[k]).strip()
            # case-insensitive
            for rk, rv in row.items():
                if str(rk).lower() == k.lower() and rv not in (None, ""):
                    return str(rv).strip()
        return ""

    email = normalize_email(_get("email", "person_email", "work_email", "Email")) or ""
    slug = _get("linkedin_slug", "slug", "linkedin") or None
    linkedin = _get("linkedin_url", "person_linkedin_url", "LinkedIn URL") or _linkedin_url_from_slug(slug)
    domain = normalize_domain(_get("domain", "company_domain", "organization_domain", "Company Domain")) or None
    if not domain and email and "@" in email:
        cand = email.rsplit("@", 1)[1]
        if not is_public_email_domain(cand):
            domain = cand
    identity = _get("identity", "id", "record_id") or slug or email
    return {
        "identity": identity or None,
        "linkedin_slug": slug,
        "linkedin_url": linkedin or None,
        "full_name": _get("person_name", "name", "full_name", "Name") or None,
        "title": _get("person_title", "title", "job_title", "Title") or None,
        "seniority": _get("person_seniority", "seniority") or None,
        "company_name": _get("organization_name", "company_name", "company", "Company") or None,
        "company_domain": domain,
        "tier": _get("tier", "quality", "grade") or None,
        "email": email,
        "source": "revauto_export",
    }


async def reveal_contact(
    client: httpx.AsyncClient,
    *,
    identity: str | None = None,
    linkedin_slug: str | None = None,
    max_charge: int = 1,
) -> dict[str, Any]:
    max_charge = 1 if int(max_charge) else 0
    if identity:
        data = await _request_json(
            client,
            "POST",
            "/api/v1/contacts/reveal",
            json_body={"identity": identity, "maxCharge": max_charge},
            paid=True,
        )
        if isinstance(data, dict):
            return data
        raise RevAutoError("RevAuto reveal returned a non-object payload.")
    slug = (linkedin_slug or "").strip()
    if not slug:
        raise RevAutoError("reveal_contact requires identity or linkedin_slug.")
    url = _linkedin_url_from_slug(slug) or slug
    data = await _request_json(
        client,
        "POST",
        "/api/lookup",
        json_body={"url": url, "maxCharge": max_charge},
        paid=True,
    )
    if isinstance(data, dict):
        return data
    raise RevAutoError("RevAuto lookup returned a non-object payload.")


async def collect_via_reveal(
    client: httpx.AsyncClient,
    *,
    search_result: dict[str, Any],
    max_per_company: int,
    max_charge_per_company: int,
    verified_email_only: bool = True,
) -> list[dict[str, Any]]:
    rows = search_result.get("rows") if isinstance(search_result.get("rows"), list) else []
    collected: list[dict[str, Any]] = []
    charge_used = 0
    for raw in rows:
        if len(collected) >= max_per_company:
            break
        if not isinstance(raw, dict):
            continue
        base = normalize_search_row(raw)
        if verified_email_only and base.get("tier") and str(base["tier"]).lower() not in (
            "verified",
            "extrapolated",
            "",
        ):
            # Keep verified-ish tiers; still attempt reveal when tier missing.
            if str(base["tier"]).lower() in ("linkedin_only", "ungraded"):
                # Allow if has_email flag says enrichment exists.
                if not base.get("has_email"):
                    continue
        identity = base.get("identity")
        slug = base.get("linkedin_slug")
        if not identity and not slug:
            continue
        # Prefer no-charge delivery first when identity is known.
        revealed: dict[str, Any] | None = None
        if identity:
            try:
                revealed = await reveal_contact(client, identity=str(identity), max_charge=0)
            except RevAutoError:
                revealed = None
        if revealed is None or not (
            isinstance(revealed.get("person"), dict) and revealed["person"].get("email")
        ):
            if charge_used >= max_charge_per_company:
                break
            try:
                if identity:
                    revealed = await reveal_contact(client, identity=str(identity), max_charge=1)
                else:
                    revealed = await reveal_contact(client, linkedin_slug=str(slug), max_charge=1)
            except RevAutoError as exc:
                logger.warning("RevAuto reveal skipped: %s", exc)
                continue
            if bool(revealed.get("metered")):
                charge_used += 1
        item = normalize_reveal_payload(revealed, fallback=base)
        if not item.get("email"):
            continue
        if verified_email_only:
            grade = str(item.get("tier") or "").lower()
            if grade in ("linkedin_only",):
                continue
        collected.append(item)
    return collected


def _parse_download_payload(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("rows", "records", "contacts", "data", "items"):
        val = payload.get(key)
        if isinstance(val, list):
            return [r for r in val if isinstance(r, dict)]
    raw = payload.get("raw")
    if isinstance(raw, str) and raw.strip():
        # CSV body
        reader = csv.DictReader(io.StringIO(raw))
        return [dict(r) for r in reader]
    # Nested download URL only — caller should have fetched content already.
    return []


async def _fetch_download_content(client: httpx.AsyncClient, job_id: str) -> list[dict[str, Any]]:
    # Prefer authenticated download endpoint.
    response = await client.get(f"/api/v1/jobs/{job_id}/download")
    if response.status_code >= 400:
        detail = ""
        try:
            detail = str(response.json())
        except Exception:
            detail = (response.text or "")[:300]
        raise RevAutoError(f"RevAuto download failed HTTP {response.status_code}: {detail}")

    content_type = (response.headers.get("content-type") or "").lower()
    if "json" in content_type:
        data = response.json()
        rows = _parse_download_payload(data)
        if rows:
            return rows
        # Signed URL wrapper
        url = None
        if isinstance(data, dict):
            url = data.get("url") or data.get("downloadUrl") or data.get("download_url")
        if isinstance(url, str) and url.startswith("http"):
            file_resp = await client.get(url)
            if file_resp.status_code >= 400:
                raise RevAutoError(f"RevAuto signed download failed HTTP {file_resp.status_code}")
            text = file_resp.text
            if text.lstrip().startswith("{") or text.lstrip().startswith("["):
                return _parse_download_payload(file_resp.json())
            return _parse_download_payload({"raw": text})
        return []
    return _parse_download_payload({"raw": response.text})


def _export_row_limit(*, max_per_company: int, max_charge_per_company: int, search_total: int) -> int:
    """OpenAPI ExportRequest.limit must be 1..50000."""
    caps = [50000]
    if max_per_company > 0:
        caps.append(int(max_per_company))
    if max_charge_per_company > 0:
        caps.append(int(max_charge_per_company))
    if search_total > 0:
        caps.append(int(search_total))
    return max(1, min(caps))


async def collect_via_export(
    client: httpx.AsyncClient,
    *,
    company_name: str,
    company_domain: str | None,
    search_result: dict[str, Any],
    max_per_company: int,
    max_charge_per_company: int,
    verified_email_only: bool = True,
    company_domains: list[str] | None = None,
) -> list[dict[str, Any]]:
    audience_filters = None
    audience = search_result.get("audience")
    if isinstance(audience, dict) and isinstance(audience.get("filters"), dict):
        audience_filters = audience["filters"]
    if audience_filters is None and isinstance(search_result.get("filters"), dict):
        audience_filters = search_result["filters"]
    if not isinstance(audience_filters, dict) or not audience_filters:
        audience_filters = build_company_filters(
            {"filters": {"properties": {"companyDomains": {}, "companyNames": {}}}},
            company_name=company_name,
            company_domain=company_domain,
            company_domains=company_domains,
        )
    if not isinstance(audience_filters, dict) or not audience_filters:
        raise RevAutoError(
            f"Cannot export for {company_name!r}: RevAuto export requires filters "
            "(no usable companyDomains/companyNames)."
        )

    search_total = int(search_result.get("total") or 0)
    limit = _export_row_limit(
        max_per_company=max_per_company,
        max_charge_per_company=max_charge_per_company,
        search_total=search_total,
    )
    # OpenAPI ExportRequest: flat body with required filters/limit/scope/contact/columns.
    request_body: dict[str, Any] = {
        "filters": audience_filters,
        "limit": limit,
        "scope": "all",
        "contact": "email" if verified_email_only else "all",
        "columns": "full",
    }

    idem = f"autojobs-{uuid.uuid4().hex}"
    created = await _request_json(
        client,
        "POST",
        "/api/v1/exports",
        json_body=request_body,
        headers={"Idempotency-Key": idem[:100]},
        paid=False,
    )
    if not isinstance(created, dict):
        raise RevAutoError("RevAuto export create returned a non-object payload.")
    job_id = str(created.get("id") or created.get("jobId") or created.get("job_id") or "").strip()
    if not job_id:
        raise RevAutoError("RevAuto export create missing job id.")

    avail = created.get("availableCredits")
    if avail is not None and not created.get("creditsUnlimited"):
        try:
            if int(avail) <= 0 and max_charge_per_company > 0:
                raise RevAutoCreditCeilingError(
                    f"RevAuto availableCredits={avail}; cannot confirm export (top up credits)."
                )
        except RevAutoCreditCeilingError:
            raise
        except (TypeError, ValueError):
            pass

    status: dict[str, Any] = created
    for _ in range(_EXPORT_POLL_ATTEMPTS):
        state = str(status.get("status") or status.get("state") or "").lower()
        if state in ("awaiting_confirmation", "awaiting-confirmation", "quoted", "ready_to_confirm"):
            break
        if state in ("ready", "completed", "complete", "downloadable"):
            break
        if state in ("failed", "cancelled", "canceled", "error"):
            raise RevAutoError(
                f"RevAuto export job {job_id} failed with status={state} error={status.get('error')}"
            )
        await asyncio.sleep(_EXPORT_POLL_SLEEP_S)
        polled = await _request_json(client, "GET", f"/api/v1/jobs/{job_id}", paid=False)
        if isinstance(polled, dict):
            status = polled
    else:
        raise RevAutoError(f"RevAuto export job {job_id} timed out waiting for confirmation/ready.")

    quoted = status.get("quotedCredits")
    if quoted is None:
        quoted = status.get("quoted_credits")
    if quoted is None and isinstance(status.get("quote"), dict):
        quoted = status["quote"].get("credits") or status["quote"].get("quotedCredits")
    try:
        quoted_n = int(quoted) if quoted is not None else 0
    except (TypeError, ValueError):
        quoted_n = 0

    state = str(status.get("status") or status.get("state") or "").lower()
    if state in ("awaiting_confirmation", "awaiting-confirmation", "quoted", "ready_to_confirm"):
        if quoted_n > max_charge_per_company:
            raise RevAutoCreditCeilingError(
                f"quotedCredits={quoted_n} exceeds max_charge_per_company={max_charge_per_company}"
            )
        confirm_charge = (
            min(quoted_n, max_charge_per_company)
            if quoted_n > 0
            else min(limit, max_charge_per_company)
        )
        status = await _request_json(
            client,
            "POST",
            f"/api/v1/exports/{job_id}/confirm",
            json_body={"maxCharge": confirm_charge},
            paid=True,
        )
        if not isinstance(status, dict):
            status = {}

    for _ in range(_EXPORT_POLL_ATTEMPTS):
        state = str(status.get("status") or status.get("state") or "").lower()
        if state in ("ready", "completed", "complete", "downloadable", "succeeded"):
            break
        if state in ("failed", "cancelled", "canceled", "error"):
            raise RevAutoError(
                f"RevAuto export job {job_id} failed after confirm status={state} error={status.get('error')}"
            )
        await asyncio.sleep(_EXPORT_POLL_SLEEP_S)
        polled = await _request_json(client, "GET", f"/api/v1/jobs/{job_id}", paid=False)
        if isinstance(polled, dict):
            status = polled
    else:
        raise RevAutoError(f"RevAuto export job {job_id} timed out waiting for download.")

    raw_rows = await _fetch_download_content(client, job_id)
    collected: list[dict[str, Any]] = []
    for raw in raw_rows:
        if len(collected) >= max_per_company:
            break
        item = normalize_export_row(raw)
        if not item.get("email"):
            continue
        if verified_email_only:
            grade = str(item.get("tier") or "").lower()
            if grade in ("linkedin_only",):
                continue
        collected.append(item)
    return collected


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


async def import_revauto_contacts_for_user(
    db: AsyncSession,
    *,
    owner_id: int,
    items: list[dict[str, Any]],
    target_company_id: int | None = None,
    eligibility_status: str = "verified",
) -> dict[str, int]:
    """Import RevAuto contacts into Outreach contacts (email-keyed upsert)."""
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
                db, company_id=cid, domain=dom, source="revauto", verification_status="inferred"
            )
        ref = str(item.get("identity") or item.get("linkedin_slug") or email)
        _, created = await upsert_contact(
            db,
            owner_id=owner_id,
            email=email,
            full_name=str(item.get("full_name") or "").strip() or None,
            company_id=cid,
            job_title=str(item.get("title") or "").strip() or None,
            linkedin_url=str(item.get("linkedin_url") or "").strip() or None,
            source="revauto",
            eligibility_status=eligibility_status,
            relationship_label="cold",
            evidence_summary=f"Imported from RevAuto ({item.get('source') or 'revauto'})",
            evidence_source_ref=f"revauto:{ref}",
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
    max_charge_per_company: int = DEFAULT_MAX_CHARGE_PER_COMPANY,
    verified_email_only: bool = True,
    allow_partial_export: bool = False,
    dry_run: bool = False,
    filters_schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Hybrid collect: search → reveal if small, else export. Returns path metadata + items."""
    selected = select_company_domains(
        company_name, company_domains or ([company_domain] if company_domain else [])
    )
    primary_domain = selected[0] if selected else company_domain
    search_result = await search_until_exact(
        client,
        company_name=company_name,
        company_domain=primary_domain,
        company_domains=selected or company_domains,
        limit=25,
        allow_partial=allow_partial_export or dry_run,
        filters_schema=filters_schema,
    )
    total = int(search_result.get("total") or 0)
    exact = bool(search_result.get("totalIsExact"))
    if total <= 0:
        path = "empty"
    elif total <= reveal_threshold:
        path = "reveal"
    else:
        path = "export"
    meta = {
        "path": path,
        "total": total,
        "total_is_exact": exact,
        "company_name": company_name,
        "company_domain": primary_domain,
        "company_domains": selected,
    }
    if dry_run or path == "empty":
        return {**meta, "items": [], "imported_preview": min(total, max_per_company)}

    if path == "reveal":
        items = await collect_via_reveal(
            client,
            search_result=search_result,
            max_per_company=max_per_company,
            max_charge_per_company=max_charge_per_company,
            verified_email_only=verified_email_only,
        )
    else:
        items = await collect_via_export(
            client,
            company_name=company_name,
            company_domain=primary_domain,
            company_domains=selected,
            search_result=search_result,
            max_per_company=max_per_company,
            max_charge_per_company=max_charge_per_company,
            verified_email_only=verified_email_only,
        )
    return {**meta, "items": items}


async def sync_tracked_company_contacts_revauto(
    db: AsyncSession,
    *,
    owner_id: int,
    company_ids: list[int] | None = None,
    include_all_companies: bool = False,
    max_per_company: int = 15,
    reveal_threshold: int = DEFAULT_REVEAL_THRESHOLD,
    max_charge_per_company: int = DEFAULT_MAX_CHARGE_PER_COMPANY,
    verified_email_only: bool = True,
    require_domain: bool = False,
    allow_partial_export: bool = False,
    dry_run: bool = False,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Pull contacts from RevAuto for Autojobs companies via hybrid reveal/export."""
    if not is_revauto_configured() and client is None:
        raise RevAutoError("RevAuto is not configured (REVAUTO_API_KEY missing).")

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

    company_meta: list[tuple[int, str, list[dict[str, Any]]]] = [
        (int(c.id), str(c.name), domains_by_comp.get(int(c.id), [])) for c in companies
    ]
    if require_domain:
        company_meta = [(cid, name, doms) for cid, name, doms in company_meta if doms]

    await db.commit()

    owns_client = client is None
    active_client = client or _build_client(timeout_s=60.0)
    collected_by_company: list[tuple[int, list[dict[str, Any]], dict[str, Any]]] = []
    details: list[dict[str, Any]] = []
    try:
        try:
            filters_schema = await get_filters(active_client)
        except RevAutoError:
            filters_schema = {}
        for cid, cname, dom_rows in company_meta:
            try:
                selected = select_company_domains(cname, dom_rows)
                result = await collect_contacts_for_company(
                    active_client,
                    company_name=cname,
                    company_domain=selected[0] if selected else None,
                    company_domains=selected,
                    max_per_company=max_per_company,
                    reveal_threshold=reveal_threshold,
                    max_charge_per_company=max_charge_per_company,
                    verified_email_only=verified_email_only,
                    allow_partial_export=allow_partial_export,
                    dry_run=dry_run,
                    filters_schema=filters_schema,
                )
                details.append(
                    {
                        "company_id": cid,
                        **{
                            k: result[k]
                            for k in ("path", "total", "total_is_exact", "company_domain", "company_domains")
                            if k in result
                        },
                    }
                )
                collected_by_company.append((cid, list(result.get("items") or []), result))
            except Exception as exc:
                logger.warning("RevAuto company fetch skipped company_id=%s: %s", cid, exc)
                details.append({"company_id": cid, "error": f"{type(exc).__name__}: {exc}"})
                # CLI syncs one company per call — surface the failure for state/retry.
                if company_ids is not None and len(target_ids) == 1:
                    raise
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
            imp = await import_revauto_contacts_for_user(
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
            logger.warning("RevAuto company sync skipped company_id=%s: %s", cid, exc)
            try:
                await db.rollback()
            except Exception:
                logger.exception("RevAuto company sync rollback failed company_id=%s", cid)
            continue

    return {
        "companies_checked": checked_count,
        "imported": total_imported,
        "skipped": total_skipped,
        "details": details,
    }
