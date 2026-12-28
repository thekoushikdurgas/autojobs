"""First-class public ATS JSON adapters (Greenhouse, Lever, Ashby, SmartRecruiters)."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from app.adapters.base import BaseCareerAdapter, FetchResult, NormalizedJob, clean_html_text
from app.services.http_client import TransientHTTPError, safe_request

logger = logging.getLogger(__name__)


def _strip_html(val: str | None) -> str | None:
    return clean_html_text(val)


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None


class GreenhouseAdapter(BaseCareerAdapter):
    """Greenhouse Job Board public API adapter (boards-api.greenhouse.io)."""

    source_type = "greenhouse"

    def _resolve_api_url(self) -> str:
        if self.config.get("api_url"):
            return str(self.config["api_url"])
        token = str(self.config.get("board_token") or "").strip()
        if not token:
            parsed = urlparse(self.source_url)
            if "boards-api.greenhouse.io" in parsed.netloc:
                return self.source_url
            parts = [p for p in parsed.path.split("/") if p]
            token = parts[0] if parts else ""
        if not token:
            raise ValueError(
                "Greenhouse adapter requires a board token in URL or config_json.board_token"
            )
        return f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"

    async def fetch_jobs(self) -> FetchResult:
        api_url = self._resolve_api_url()
        time_budget = float(self.config.get("time_budget_seconds", 55.0))
        deadline = time.monotonic() + time_budget

        if "content=true" in api_url:
            primary_timeout = max(5.0, time_budget * 0.7)
            try:
                resp = await asyncio.wait_for(
                    safe_request("GET", api_url, timeout=min(30.0, primary_timeout)),
                    timeout=primary_timeout,
                )
            except (asyncio.TimeoutError, TransientHTTPError) as exc:
                remaining = max(1.0, deadline - time.monotonic())
                if remaining <= 2.0:
                    raise TimeoutError(
                        f"Greenhouse fetch exceeded {time_budget}s time budget for {api_url}"
                    ) from exc
                fallback_url = api_url.replace("content=true", "content=false")
                logger.warning(
                    "[Greenhouse] Full-content fetch timed out/failed (%s); falling back to %s",
                    exc,
                    fallback_url,
                )
                resp = await asyncio.wait_for(
                    safe_request("GET", fallback_url, timeout=remaining),
                    timeout=remaining,
                )
        else:
            resp = await asyncio.wait_for(
                safe_request("GET", api_url, timeout=min(30.0, time_budget)),
                timeout=max(1.0, time_budget),
            )
        return FetchResult(
            raw_content=resp.json(), raw_html_hash=hashlib.sha256(resp.content).hexdigest()
        )

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        if isinstance(raw_content, dict):
            return list(raw_content.get("jobs") or [])
        return list(raw_content) if isinstance(raw_content, list) else []

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        loc_obj = raw_job.get("location") or {}
        loc_name = loc_obj.get("name") if isinstance(loc_obj, dict) else str(loc_obj or "")
        locations = [loc_name.strip()] if loc_name and loc_name.strip() else []
        job_url = raw_job.get("absolute_url") or self.source_url
        return NormalizedJob(
            source_job_id=str(raw_job["id"]) if raw_job.get("id") is not None else None,
            title=str(raw_job.get("title") or "Untitled Role").strip(),
            description=_strip_html(raw_job.get("content") or raw_job.get("description")),
            locations=locations,
            job_url=str(job_url),
            apply_url=str(job_url),
            source_published_at=_parse_iso(
                raw_job.get("updated_at") or raw_job.get("first_published")
            ),
            raw_metadata={
                "adapter": "greenhouse",
                "internal_job_id": raw_job.get("internal_job_id"),
            },
        )


class LeverAdapter(BaseCareerAdapter):
    """Lever public postings JSON API adapter (api.lever.co)."""

    source_type = "lever"

    def _resolve_api_url(self) -> str:
        if self.config.get("api_url"):
            return str(self.config["api_url"])
        slug = str(self.config.get("company_slug") or "").strip()
        if not slug:
            parsed = urlparse(self.source_url)
            if "api.lever.co" in parsed.netloc:
                return self.source_url
            parts = [p for p in parsed.path.split("/") if p]
            slug = parts[0] if parts else ""
        if not slug:
            raise ValueError(
                "Lever adapter requires a company slug in URL or config_json.company_slug"
            )
        return f"https://api.lever.co/v0/postings/{slug}?mode=json"

    async def fetch_jobs(self) -> FetchResult:
        time_budget = float(self.config.get("time_budget_seconds", 55.0))
        resp = await asyncio.wait_for(
            safe_request("GET", self._resolve_api_url(), timeout=min(30.0, time_budget)),
            timeout=max(1.0, time_budget),
        )
        return FetchResult(
            raw_content=resp.json(), raw_html_hash=hashlib.sha256(resp.content).hexdigest()
        )

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        return list(raw_content) if isinstance(raw_content, list) else []

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        cats = raw_job.get("categories") or {}
        locations: list[str] = []
        if isinstance(cats, dict):
            if cats.get("location"):
                locations.append(str(cats["location"]).strip())
            for loc in cats.get("allLocations") or []:
                s = str(loc).strip()
                if s and s not in locations:
                    locations.append(s)

        parts = [
            str(raw_job.get("descriptionPlain") or _strip_html(raw_job.get("description")) or "")
        ]
        for lst in raw_job.get("lists") or []:
            if isinstance(lst, dict):
                heading = str(lst.get("text") or "").strip()
                body = _strip_html(lst.get("content")) or ""
                if heading or body:
                    parts.append(f"{heading}\n{body}".strip())
        if raw_job.get("additionalPlain"):
            parts.append(str(raw_job["additionalPlain"]))
        description = "\n\n".join(p for p in parts if p).strip() or None

        workplace = str(raw_job.get("workplaceType") or "").lower()
        work_mode = workplace if workplace in ("remote", "hybrid", "onsite") else "unknown"

        created_ms = raw_job.get("createdAt")
        published = (
            datetime.fromtimestamp(float(created_ms) / 1000.0, tz=timezone.utc)
            if isinstance(created_ms, (int, float))
            else None
        )
        hosted_url = raw_job.get("hostedUrl") or self.source_url
        apply_url = raw_job.get("applyUrl") or hosted_url

        return NormalizedJob(
            source_job_id=str(raw_job["id"]) if raw_job.get("id") else None,
            title=str(raw_job.get("text") or raw_job.get("title") or "Untitled Role").strip(),
            description=description,
            locations=locations,
            work_mode=work_mode,
            employment_type=cats.get("commitment") if isinstance(cats, dict) else None,
            job_url=str(hosted_url),
            apply_url=str(apply_url),
            source_published_at=published,
            raw_metadata={
                "adapter": "lever",
                "team": cats.get("team") if isinstance(cats, dict) else None,
            },
        )


class AshbyAdapter(BaseCareerAdapter):
    """Ashby public posting API adapter (api.ashbyhq.com)."""

    source_type = "ashby"

    def _resolve_api_url(self) -> str:
        if self.config.get("api_url"):
            return str(self.config["api_url"])
        org = str(self.config.get("organization") or "").strip()
        if not org:
            parsed = urlparse(self.source_url)
            if "api.ashbyhq.com" in parsed.netloc:
                return self.source_url
            parts = [p for p in parsed.path.split("/") if p]
            org = parts[0] if parts else ""
        if not org:
            raise ValueError(
                "Ashby adapter requires an organization slug in URL or config_json.organization"
            )
        return f"https://api.ashbyhq.com/posting-api/job-board/{org}?includeCompensation=true"

    async def fetch_jobs(self) -> FetchResult:
        time_budget = float(self.config.get("time_budget_seconds", 55.0))
        resp = await asyncio.wait_for(
            safe_request("GET", self._resolve_api_url(), timeout=min(30.0, time_budget)),
            timeout=max(1.0, time_budget),
        )
        return FetchResult(
            raw_content=resp.json(), raw_html_hash=hashlib.sha256(resp.content).hexdigest()
        )

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        if isinstance(raw_content, dict):
            return list(raw_content.get("jobs") or [])
        return list(raw_content) if isinstance(raw_content, list) else []

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        locations: list[str] = []
        if raw_job.get("location"):
            locations.append(str(raw_job["location"]).strip())
        for sec in raw_job.get("secondaryLocations") or []:
            if isinstance(sec, dict) and sec.get("location"):
                loc = str(sec["location"]).strip()
                if loc and loc not in locations:
                    locations.append(loc)

        wp = str(raw_job.get("workplaceType") or "").lower()
        if raw_job.get("isRemote") is True or wp == "remote":
            work_mode = "remote"
        elif wp == "hybrid":
            work_mode = "hybrid"
        elif wp == "onsite":
            work_mode = "onsite"
        else:
            work_mode = "unknown"

        description = raw_job.get("descriptionPlain") or _strip_html(raw_job.get("descriptionHtml"))
        job_url = raw_job.get("jobUrl") or self.source_url
        apply_url = raw_job.get("applyUrl") or job_url

        return NormalizedJob(
            source_job_id=str(raw_job["id"]) if raw_job.get("id") else None,
            title=str(raw_job.get("title") or "Untitled Role").strip(),
            description=str(description) if description else None,
            locations=locations,
            work_mode=work_mode,
            employment_type=raw_job.get("employmentType"),
            job_url=str(job_url),
            apply_url=str(apply_url),
            source_published_at=_parse_iso(raw_job.get("publishedAt")),
            raw_metadata={"adapter": "ashby", "department": raw_job.get("department")},
        )


class SmartRecruitersAdapter(BaseCareerAdapter):
    """SmartRecruiters public postings API adapter (api.smartrecruiters.com)."""

    source_type = "smartrecruiters"

    def _resolve_api_url(self) -> str:
        if self.config.get("api_url"):
            return str(self.config["api_url"])
        slug = str(self.config.get("company_identifier") or "").strip()
        if not slug:
            parsed = urlparse(self.source_url)
            if "api.smartrecruiters.com" in parsed.netloc:
                return self.source_url
            parts = [p for p in parsed.path.split("/") if p]
            slug = parts[0] if parts else ""
        if not slug:
            raise ValueError(
                "SmartRecruiters adapter requires company identifier in URL or config_json"
            )
        return f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100"

    async def _fetch_posting_detail(self, client, ref_url: str, sem) -> dict[str, Any] | None:
        if not ref_url:
            return None
        import asyncio as _asyncio

        async with sem:
            try:
                await _asyncio.sleep(0.1)
                resp = await safe_request("GET", ref_url, timeout=15.0, client=client)
                data = resp.json()
                return data if isinstance(data, dict) else None
            except Exception:
                return None

    async def fetch_jobs(self) -> FetchResult:
        from app.services.http_client import create_safe_client

        fetch_details = bool(self.config.get("fetch_details", True))
        max_detail_fetches = max(0, int(self.config.get("max_detail_fetches", 60)))
        max_pages = max(1, min(int(self.config.get("max_pages", 3)), 10))
        deadline = time.monotonic() + float(self.config.get("time_budget_seconds", 55.0))

        def remaining() -> float:
            return max(0.0, deadline - time.monotonic())

        base_list_url = self._resolve_api_url()
        postings: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        raw_hash = ""
        payload: dict[str, Any] = {"content": []}

        async with create_safe_client(timeout=15.0) as client:
            for page in range(max_pages):
                if page > 0 and remaining() < 6.0:
                    break
                offset = page * 100
                page_url = (
                    base_list_url
                    if page == 0
                    else f"{base_list_url}{'&' if '?' in base_list_url else '?'}offset={offset}"
                )
                list_timeout = max(5.0, min(25.0, remaining()))
                try:
                    resp = await asyncio.wait_for(
                        safe_request("GET", page_url, timeout=15.0, client=client),
                        timeout=list_timeout,
                    )
                except (asyncio.TimeoutError, TransientHTTPError):
                    if postings:
                        break
                    raise
                page_payload = resp.json()
                if page == 0:
                    raw_hash = hashlib.sha256(resp.content).hexdigest()
                    if isinstance(page_payload, dict):
                        payload = dict(page_payload)
                batch = (
                    page_payload.get("content") or []
                    if isinstance(page_payload, dict)
                    else (page_payload if isinstance(page_payload, list) else [])
                )
                if not batch:
                    break
                for item in batch:
                    if not isinstance(item, dict):
                        continue
                    jid = str(item.get("id") or "")
                    if jid and jid in seen_ids:
                        continue
                    if jid:
                        seen_ids.add(jid)
                    postings.append(item)
                total_found = (
                    int(page_payload.get("totalFound") or 0)
                    if isinstance(page_payload, dict)
                    else 0
                )
                if (total_found and len(postings) >= total_found) or len(batch) < 100:
                    break

            payload["content"] = postings

            if fetch_details and postings and max_detail_fetches > 0 and remaining() > 6.0:
                targets = [
                    p
                    for p in postings[:max_detail_fetches]
                    if isinstance(p, dict) and p.get("ref") and not isinstance(p.get("jobAd"), dict)
                ]
                if targets:
                    sem = asyncio.Semaphore(4)
                    tasks = [
                        asyncio.create_task(self._fetch_posting_detail(client, str(p["ref"]), sem))
                        for p in targets
                    ]
                    _, pending = await asyncio.wait(
                        tasks,
                        timeout=max(1.0, remaining() - 3.0),
                    )
                    if pending:
                        logger.warning(
                            "[SmartRecruiters] Detail enrichment time budget hit (%d/%d pending)",
                            len(pending),
                            len(tasks),
                        )
                        for t in pending:
                            t.cancel()
                        await asyncio.gather(*pending, return_exceptions=True)
                    for posting, task in zip(targets, tasks):
                        if task.done() and not task.cancelled() and not task.exception():
                            detail = task.result()
                            if isinstance(detail, dict):
                                posting["_detail"] = detail

        return FetchResult(raw_content=payload, raw_html_hash=raw_hash)

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        if isinstance(raw_content, dict):
            return list(raw_content.get("content") or [])
        return list(raw_content) if isinstance(raw_content, list) else []

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        detail = raw_job.get("_detail") if isinstance(raw_job.get("_detail"), dict) else {}
        loc = detail.get("location") or raw_job.get("location") or {}
        locations: list[str] = []
        work_mode = "unknown"
        if isinstance(loc, dict):
            parts = [str(loc.get(k)).strip() for k in ("city", "region", "country") if loc.get(k)]
            if parts:
                locations.append(", ".join(parts))
            if loc.get("remote") is True:
                work_mode = "remote"
            elif loc.get("hybrid") is True:
                work_mode = "hybrid"

        emp = detail.get("typeOfEmployment") or raw_job.get("typeOfEmployment") or {}
        emp_label = emp.get("label") if isinstance(emp, dict) else None
        job_url = raw_job.get("ref") or self.source_url
        company_id = (
            (raw_job.get("company") or {}).get("identifier")
            if isinstance(raw_job.get("company"), dict)
            else None
        )
        if company_id and raw_job.get("id"):
            job_url = f"https://jobs.smartrecruiters.com/{company_id}/{raw_job['id']}"
        apply_url = str(detail.get("applyUrl") or job_url)

        job_ad = (
            detail.get("jobAd") if isinstance(detail.get("jobAd"), dict) else raw_job.get("jobAd")
        )
        desc_parts: list[str] = []
        if isinstance(job_ad, dict):
            sections = job_ad.get("sections") or {}
            if isinstance(sections, dict):
                for sec_key in (
                    "jobDescription",
                    "qualifications",
                    "additionalInformation",
                    "companyDescription",
                ):
                    sec = sections.get(sec_key)
                    if isinstance(sec, dict) and sec.get("text"):
                        cleaned = _strip_html(str(sec["text"]))
                        if cleaned:
                            desc_parts.append(cleaned)
        description = "\n\n".join(desc_parts) if desc_parts else None

        return NormalizedJob(
            source_job_id=str(raw_job["id"]) if raw_job.get("id") else None,
            title=str(raw_job.get("name") or raw_job.get("title") or "Untitled Role").strip(),
            description=description,
            locations=locations,
            work_mode=work_mode,
            employment_type=emp_label,
            job_url=str(job_url),
            apply_url=apply_url,
            source_published_at=_parse_iso(raw_job.get("releasedDate")),
            raw_metadata={"adapter": "smartrecruiters"},
        )
