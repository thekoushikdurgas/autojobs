"""Eightfold AI PCSX JSON career-page adapter (e.g. https://paypal.eightfold.ai/careers)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

from app.adapters.base import BaseCareerAdapter, FetchResult, NormalizedJob
from app.services.http_client import TransientHTTPError, create_safe_client, safe_request

logger = logging.getLogger(__name__)


def _strip_html(raw: str | None) -> str | None:
    from app.adapters.base import clean_html_text

    return clean_html_text(raw)


def _parse_unix_ts(val: Any) -> datetime | None:
    if val is None:
        return None
    try:
        ts = float(val)
        if ts > 1e12:
            ts /= 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return None


def _derive_eightfold_params(source_url: str, config: dict[str, Any]) -> tuple[str, str]:
    """Return (origin, domain) for an Eightfold career portal URL."""
    parsed = urlparse(source_url.strip())
    scheme = parsed.scheme or "https"
    host = parsed.netloc
    origin = f"{scheme}://{host}" if host else "https://eightfold.ai"

    domain = str(config.get("domain") or "").strip()
    if not domain:
        qs = parse_qs(parsed.query)
        if qs.get("domain"):
            domain = str(qs["domain"][0]).strip()
    if not domain and host:
        tenant = host.split(".")[0].strip().lower()
        if tenant and tenant not in ("www", "careers", "jobs", "apply"):
            domain = f"{tenant}.com"
    return origin, domain


class EightfoldCareerAdapter(BaseCareerAdapter):
    """Reusable Eightfold AI PCSX public JSON API adapter with position_details enrichment."""

    source_type = "eightfold"

    async def _fetch_detail(
        self,
        client,
        origin: str,
        domain: str,
        position_id: str,
        sem: asyncio.Semaphore,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, Any] | None:
        if not position_id:
            return None
        params = urlencode({"position_id": position_id, "domain": domain, "hl": "en"})
        detail_url = f"{origin}/api/pcsx/position_details?{params}"
        hdrs = {"Accept": "application/json"}
        if extra_headers:
            hdrs.update(extra_headers)
        async with sem:
            try:
                await asyncio.sleep(0.15)
                resp = await safe_request(
                    "GET",
                    detail_url,
                    headers=hdrs,
                    client=client,
                )
                payload = resp.json()
                data = payload.get("data") if isinstance(payload, dict) else None
                return data if isinstance(data, dict) else None
            except Exception as exc:
                logger.debug("[Eightfold] Detail fetch skipped for %s: %s", position_id, exc)
                return None

    async def fetch_jobs(self) -> FetchResult:
        origin, domain = _derive_eightfold_params(self.source_url, self.config)
        max_pages = max(1, min(int(self.config.get("max_pages", 8)), 15))
        query = str(self.config.get("query", ""))
        location = str(self.config.get("location", ""))
        sort_by = str(self.config.get("sort_by", "relevance"))

        # Support both fetch_details and enrich_details config keys
        if "enrich_details" in self.config:
            fetch_details = bool(self.config.get("enrich_details"))
        else:
            fetch_details = bool(self.config.get("fetch_details", True))
        max_detail_fetches = max(0, int(self.config.get("max_detail_fetches", 40)))
        deadline = time.monotonic() + float(self.config.get("time_budget_seconds", 55.0))

        def remaining() -> float:
            return max(0.0, deadline - time.monotonic())

        positions: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        start = 0

        ef_headers = {
            "Accept": "application/json",
            "Origin": origin,
            "Referer": f"{origin}/careers",
            "X-Requested-With": "XMLHttpRequest",
        }

        async with create_safe_client() as client:
            for page in range(max_pages):
                if page > 0:
                    if remaining() < 5.0:
                        logger.warning(
                            "[Eightfold] Time budget hit for %s; keeping %d positions",
                            origin,
                            len(positions),
                        )
                        break
                    await asyncio.sleep(0.2)
                params = urlencode(
                    {
                        "domain": domain,
                        "query": query,
                        "location": location,
                        "start": start,
                        "sort_by": sort_by,
                    }
                )
                search_url = f"{origin}/api/pcsx/search?{params}"
                try:
                    resp = await asyncio.wait_for(
                        safe_request(
                            "GET",
                            search_url,
                            headers=ef_headers,
                            client=client,
                        ),
                        timeout=max(1.0, remaining()),
                    )
                except (asyncio.TimeoutError, TransientHTTPError):
                    if positions:
                        logger.warning(
                            "[Eightfold] Timeout/transient error on page %d for %s; keeping %d positions",
                            page,
                            origin,
                            len(positions),
                        )
                        break
                    raise
                payload = resp.json()
                data = payload.get("data") if isinstance(payload, dict) else None
                if not isinstance(data, dict):
                    break
                batch = data.get("positions") or []
                if not batch:
                    break
                for item in batch:
                    if not isinstance(item, dict):
                        continue
                    pid = str(item.get("id") or "")
                    if pid and pid in seen_ids:
                        continue
                    if pid:
                        seen_ids.add(pid)
                    positions.append(item)
                total = int(data.get("count") or 0)
                start += len(batch)
                if total and len(positions) >= total:
                    break

            if fetch_details and positions and max_detail_fetches > 0 and remaining() > 6.0:
                sem = asyncio.Semaphore(4)
                targets = positions[:max_detail_fetches]
                detail_tasks = [
                    asyncio.create_task(
                        self._fetch_detail(
                            client,
                            origin,
                            domain,
                            str(p.get("id") or ""),
                            sem,
                            extra_headers=ef_headers,
                        )
                    )
                    for p in targets
                ]
                _, pending = await asyncio.wait(
                    detail_tasks,
                    timeout=max(1.0, remaining() - 3.0),
                )
                if pending:
                    logger.warning(
                        "[Eightfold] Detail enrichment time budget hit (%d/%d pending)",
                        len(pending),
                        len(detail_tasks),
                    )
                    for t in pending:
                        t.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)
                for pos, task in zip(targets, detail_tasks):
                    if task.done() and not task.cancelled() and not task.exception():
                        detail = task.result()
                        if isinstance(detail, dict):
                            pos["_detail"] = detail

        raw_hash = hashlib.sha256(
            json.dumps(positions, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        return FetchResult(
            raw_content={"positions": positions, "origin": origin}, raw_html_hash=raw_hash
        )

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        if isinstance(raw_content, dict):
            return list(raw_content.get("positions") or [])
        if isinstance(raw_content, list):
            return list(raw_content)
        return []

    def get_source_job_id(self, raw_job: dict[str, Any]) -> str | None:
        detail = raw_job.get("_detail") if isinstance(raw_job.get("_detail"), dict) else {}
        val = (
            detail.get("displayJobId")
            or raw_job.get("displayJobId")
            or detail.get("atsJobId")
            or raw_job.get("atsJobId")
            or raw_job.get("id")
        )
        return str(val).strip() if val is not None and str(val).strip() else None

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        origin, _ = _derive_eightfold_params(self.source_url, self.config)
        detail = raw_job.get("_detail") if isinstance(raw_job.get("_detail"), dict) else {}

        title = str(detail.get("name") or raw_job.get("name") or "Untitled Role").strip()

        raw_locs = (
            detail.get("standardizedLocations")
            or raw_job.get("standardizedLocations")
            or detail.get("locations")
            or raw_job.get("locations")
            or []
        )
        locations: list[str] = []
        for loc in raw_locs:
            s = str(loc).strip()
            if s and s not in locations:
                locations.append(s)

        work_opt = str(
            detail.get("workLocationOption") or raw_job.get("workLocationOption") or ""
        ).lower()
        if "remote" in work_opt:
            work_mode = "remote"
        elif "hybrid" in work_opt:
            work_mode = "hybrid"
        elif "onsite" in work_opt or "on-site" in work_opt or "on_site" in work_opt:
            work_mode = "onsite"
        else:
            work_mode = "unknown"

        pos_url = str(detail.get("publicUrl") or raw_job.get("positionUrl") or "").strip()
        if pos_url.startswith("/"):
            pos_url = urljoin(origin + "/", pos_url.lstrip("/"))
        job_url = pos_url or self.source_url

        raw_desc = (
            detail.get("jobDescription")
            or raw_job.get("jobDescription")
            or raw_job.get("description")
        )
        description = _strip_html(str(raw_desc)) if raw_desc else None

        published_at = _parse_unix_ts(
            detail.get("postedTs")
            or raw_job.get("postedTs")
            or detail.get("creationTs")
            or raw_job.get("creationTs")
        )

        emp_type = detail.get("efcustomTextTimeType") or raw_job.get("efcustomTextTimeType")
        if isinstance(emp_type, list):
            emp_type = ", ".join(str(x) for x in emp_type if x) or None

        return NormalizedJob(
            source_job_id=self.get_source_job_id(raw_job),
            title=title,
            description=description,
            locations=locations,
            work_mode=work_mode,
            employment_type=str(emp_type) if emp_type else None,
            job_url=job_url,
            apply_url=job_url,
            source_published_at=published_at,
            raw_metadata={
                "adapter": "eightfold",
                "eightfold_id": raw_job.get("id"),
                "department": detail.get("department") or raw_job.get("department"),
                "workLocationOption": work_opt or None,
            },
        )
