"""Reusable Workday CXS JSON career-page adapter with detail-page enrichment."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import datetime
from typing import Any
from urllib.parse import urljoin, urlparse

from app.adapters.base import BaseCareerAdapter, FetchResult, NormalizedJob
from app.services.http_client import TransientHTTPError, create_safe_client, safe_request

logger = logging.getLogger(__name__)


def _derive_workday_urls(source_url: str, config: dict[str, Any]) -> tuple[str, str, str]:
    """Return (jobs_api_url, detail_api_base, portal_base) from a Workday URL or config."""
    api_url = str(config.get("api_url") or "").strip()
    portal_base = str(config.get("portal_base") or "").strip()

    if api_url:
        detail_base = api_url.rsplit("/jobs", 1)[0]
        return api_url, detail_base, portal_base or source_url.rstrip("/")

    parsed = urlparse(source_url.strip())
    host = parsed.netloc
    parts = [p for p in parsed.path.split("/") if p]
    # Strip optional locale prefix like en-US
    if parts and len(parts[0]) in (2, 5) and ("-" in parts[0] or parts[0].isalpha()):
        if parts[0].lower() in ("en-us", "en", "en-gb", "en-in"):
            parts = parts[1:]
    # Support *.myworkdaysite.com/recruiting/<tenant>/<site> URLs (e.g. Wells Fargo)
    if (
        "myworkdaysite.com" in host.lower()
        and len(parts) >= 3
        and parts[0].lower() == "recruiting"
    ):
        tenant = parts[1]
        site = parts[2]
    else:
        tenant = host.split(".")[0] if host else ""
        site = parts[0] if parts else "External"
    detail_base = f"https://{host}/wday/cxs/{tenant}/{site}"
    jobs_api = f"{detail_base}/jobs"
    return jobs_api, detail_base, portal_base or source_url.rstrip("/")


def _strip_html(raw: str | None) -> str | None:
    from app.adapters.base import clean_html_text

    return clean_html_text(raw)


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class WorkdayCareerAdapter(BaseCareerAdapter):
    """Generic Workday CXS JSON adapter (used directly or subclassed by NVIDIA, etc.)."""

    source_type = "workday"
    default_api_url: str | None = None
    default_portal_base: str | None = None

    def _resolve_endpoints(self) -> tuple[str, str, str]:
        cfg = dict(self.config)
        if not cfg.get("api_url") and self.default_api_url:
            cfg["api_url"] = self.default_api_url
        if not cfg.get("portal_base") and self.default_portal_base:
            cfg["portal_base"] = self.default_portal_base
        return _derive_workday_urls(self.source_url, cfg)

    async def _fetch_detail(
        self,
        client,
        detail_api_base: str,
        external_path: str,
        sem: asyncio.Semaphore,
        extra_headers: dict[str, str] | None = None,
        rate_limited_event: asyncio.Event | None = None,
    ) -> dict[str, Any] | None:
        if not external_path:
            return None
        if rate_limited_event is not None and rate_limited_event.is_set():
            return None
        detail_url = f"{detail_api_base.rstrip('/')}/{external_path.lstrip('/')}"
        async with sem:
            if rate_limited_event is not None and rate_limited_event.is_set():
                return None
            try:
                await asyncio.sleep(0.35)
                hdrs = {"Accept": "application/json", "Accept-Language": "en-US"}
                if extra_headers:
                    hdrs.update(extra_headers)
                resp = await safe_request(
                    "GET",
                    detail_url,
                    headers=hdrs,
                    client=client,
                )
                data = resp.json()
                return data.get("jobPostingInfo") if isinstance(data, dict) else None
            except TransientHTTPError as exc:
                if "429" in str(exc) and rate_limited_event is not None:
                    rate_limited_event.set()
                    logger.warning("[Workday] 429 during detail fetch; aborting remaining details for %s", detail_api_base)
                return None
            except Exception as exc:
                logger.debug("[Workday] Detail fetch skipped for %s: %s", external_path, exc)
                return None

    async def fetch_jobs(self) -> FetchResult:
        api_url, detail_api_base, portal_base = self._resolve_endpoints()
        parsed_api = urlparse(api_url)
        origin = f"{parsed_api.scheme}://{parsed_api.netloc}" if parsed_api.netloc else ""
        wd_headers: dict[str, str] = {"Accept-Language": "en-US"}
        if origin:
            wd_headers["Origin"] = origin
            wd_headers["Referer"] = portal_base or origin

        page_size = int(self.config.get("page_size", 20))
        max_pages = int(self.config.get("max_pages", 3))
        search_text = str(self.config.get("search_text", ""))
        if "enrich_details" in self.config:
            fetch_details = bool(self.config.get("enrich_details"))
        else:
            fetch_details = bool(self.config.get("fetch_details", True))
        max_detail_fetches = int(self.config.get("max_detail_fetches", 20))
        # region agent log
        import time as _dbg_time
        try:
            with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-2d4c55.log", "a", encoding="utf-8") as _df:
                _df.write(json.dumps({"sessionId": "2d4c55", "runId": "post-fix", "hypothesisId": "A,B", "location": "workday.py:137", "message": "workday_fetch_start", "data": {"source_url": self.source_url, "api_url": api_url, "config_enrich_details": self.config.get("enrich_details"), "config_fetch_details": self.config.get("fetch_details"), "effective_fetch_details": fetch_details, "max_pages": max_pages, "max_detail_fetches": max_detail_fetches}, "timestamp": int(_dbg_time.time() * 1000)}) + "\n")
        except Exception:
            pass
        # endregion

        postings: list[dict[str, Any]] = []
        async with create_safe_client() as client:
            # Warm up Cloudflare/Workday session cookies (__cf_bm, PLAY_SESSION, wday_vps_cookie)
            # before posting to the CXS JSON endpoint; even a non-200 warmup can establish __cf_bm.
            warmup_url = portal_base or origin
            if warmup_url:
                try:
                    await client.get(
                        warmup_url,
                        headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US"},
                    )
                    await asyncio.sleep(0.3)
                except Exception as exc:
                    logger.debug("[Workday] Session warmup skipped for %s: %s", warmup_url, exc)

            for page in range(max_pages):
                if page > 0:
                    await asyncio.sleep(0.5)
                payload = {
                    "appliedFacets": self.config.get("applied_facets", {}),
                    "limit": page_size,
                    "offset": page * page_size,
                    "searchText": search_text,
                }
                req_headers = {"Content-Type": "application/json", "Accept": "application/json"}
                req_headers.update(wd_headers)
                resp = await safe_request(
                    "POST",
                    api_url,
                    json_body=payload,
                    headers=req_headers,
                    client=client,
                )
                try:
                    data = resp.json() if resp.content and resp.content.strip() else None
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    if postings:
                        logger.warning(
                            "[Workday] Empty/non-JSON response on page %d for %s (keeping %d jobs)",
                            page,
                            api_url,
                            len(postings),
                        )
                        break
                    # Retry once after polite pause when Workday returns transient empty 200
                    await asyncio.sleep(1.5)
                    resp = await safe_request(
                        "POST",
                        api_url,
                        json_body=payload,
                        headers=req_headers,
                        client=client,
                    )
                    try:
                        data = resp.json() if resp.content and resp.content.strip() else None
                    except ValueError:
                        data = None
                    if not isinstance(data, dict):
                        raise TransientHTTPError(
                            f"Workday returned empty or non-JSON response (HTTP {resp.status_code}) from {api_url}"
                        )
                batch = data.get("jobPostings") or []
                if not batch:
                    break
                postings.extend(batch)
                total = int(data.get("total") or 0)
                if len(postings) >= total or len(batch) < page_size:
                    break

            if fetch_details and postings:
                sem = asyncio.Semaphore(2)
                rate_limited_event = asyncio.Event()
                targets = postings[:max_detail_fetches]
                detail_results = await asyncio.gather(
                    *(
                        self._fetch_detail(
                            client,
                            detail_api_base,
                            str(p.get("externalPath") or ""),
                            sem,
                            extra_headers=wd_headers,
                            rate_limited_event=rate_limited_event,
                        )
                        for p in targets
                    )
                )
                for posting, detail in zip(targets, detail_results):
                    if isinstance(detail, dict):
                        posting["_detail"] = detail

        raw_hash = hashlib.sha256(
            json.dumps(postings, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        return FetchResult(raw_content={"jobPostings": postings}, raw_html_hash=raw_hash)

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        if isinstance(raw_content, dict):
            return list(raw_content.get("jobPostings") or [])
        if isinstance(raw_content, list):
            return list(raw_content)
        return []

    def get_source_job_id(self, raw_job: dict[str, Any]) -> str | None:
        detail = raw_job.get("_detail") or {}
        if isinstance(detail, dict) and detail.get("jobReqId"):
            return str(detail["jobReqId"]).strip()
        bullets = raw_job.get("bulletFields") or []
        if bullets and isinstance(bullets[0], str) and bullets[0].strip():
            return bullets[0].strip()
        ext_path = str(raw_job.get("externalPath") or "").strip()
        if ext_path:
            return ext_path.rstrip("/").split("/")[-1]
        return super().get_source_job_id(raw_job)

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        _, _, portal_base = self._resolve_endpoints()
        detail = raw_job.get("_detail") if isinstance(raw_job.get("_detail"), dict) else {}

        title = str(detail.get("title") or raw_job.get("title") or "Untitled Role").strip()
        ext_path = str(raw_job.get("externalPath") or "").strip()
        job_url = (
            str(detail.get("externalUrl") or "").strip()
            or (urljoin(portal_base.rstrip("/") + "/", ext_path.lstrip("/")) if ext_path else self.source_url)
        )

        locations: list[str] = []
        primary_loc = detail.get("location") or raw_job.get("locationsText")
        if isinstance(primary_loc, str) and primary_loc.strip():
            if primary_loc.lower().strip() != "locations":
                locations.append(primary_loc.strip())
        for extra in detail.get("additionalLocations") or []:
            if isinstance(extra, str) and extra.strip() and extra.strip() not in locations:
                locations.append(extra.strip())
        if not locations and isinstance(raw_job.get("locations"), list):
            locations = [str(loc).strip() for loc in raw_job["locations"] if str(loc).strip()]

        raw_desc = (
            detail.get("jobDescription")
            or raw_job.get("description")
            or raw_job.get("jobDescription")
        )
        description = _strip_html(str(raw_desc)) if raw_desc else None

        remote_hint = str(detail.get("remoteType") or raw_job.get("locationsText") or "").lower()
        if "hybrid" in remote_hint:
            work_mode = "hybrid"
        elif "remote" in remote_hint:
            work_mode = "remote"
        else:
            work_mode = "unknown"

        published_at = _parse_iso_dt(detail.get("startDate") or detail.get("postedOn"))

        return NormalizedJob(
            source_job_id=self.get_source_job_id(raw_job),
            title=title,
            description=description,
            locations=locations,
            work_mode=work_mode,
            employment_type=detail.get("timeType") or raw_job.get("timeType"),
            job_url=job_url,
            apply_url=job_url,
            source_published_at=published_at,
            raw_metadata={
                "postedOn": raw_job.get("postedOn"),
                "bulletFields": raw_job.get("bulletFields"),
                "externalPath": ext_path,
                "remoteType": detail.get("remoteType"),
            },
        )
