"""Google Careers adapter (JSON, JSON-LD, AF_initDataCallback, and HTML extraction)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup

from app.adapters.base import BaseCareerAdapter, FetchResult, NormalizedJob
from app.services.http_client import TransientHTTPError, create_safe_client, safe_request

logger = logging.getLogger(__name__)

_GOOGLE_JOB_ID_RE = re.compile(r"/jobs/results/(\d+)")
_AF_INIT_DATA_RE = re.compile(
    r"AF_initDataCallback\(\{[^}]*?data:(\[[\s\S]*?\])\s*,\s*sideChannel:",
    re.MULTILINE,
)


def _strip_html(val: str | None) -> str | None:
    from app.adapters.base import clean_html_text

    return clean_html_text(val)


def _extract_af_init_jobs(html_text: str, base_url: str) -> list[dict[str, Any]]:
    """Parse Google Careers embedded AF_initDataCallback job arrays."""
    jobs: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for match in _AF_INIT_DATA_RE.finditer(html_text):
        raw_arr = match.group(1)
        try:
            data = json.loads(raw_arr)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, list) or not data:
            continue
        candidates = data[0] if isinstance(data[0], list) else data
        if not isinstance(candidates, list):
            continue

        for entry in candidates:
            if not isinstance(entry, list) or len(entry) < 3:
                continue
            job_id = str(entry[0]).strip() if entry[0] is not None else ""
            title = str(entry[1]).strip() if isinstance(entry[1], str) else ""
            apply_url = str(entry[2]).strip() if isinstance(entry[2], str) else ""
            if not job_id or not job_id.isdigit() or not title:
                continue
            if job_id in seen_ids:
                continue
            seen_ids.add(job_id)

            # Extract locations & text blocks defensively from nested arrays
            locations: list[str] = []
            text_parts: list[str] = []
            for item in entry[3:]:
                if isinstance(item, list):
                    for sub in item:
                        if isinstance(sub, list) and sub and isinstance(sub[0], str):
                            loc_str = sub[0].strip()
                            if loc_str and len(loc_str) < 120 and ("<" not in loc_str):
                                if loc_str not in locations:
                                    locations.append(loc_str)
                        elif isinstance(sub, str) and len(sub) > 40:
                            cleaned = _strip_html(sub)
                            if cleaned:
                                text_parts.append(cleaned)
                elif isinstance(item, str) and len(item) > 40:
                    cleaned = _strip_html(item)
                    if cleaned:
                        text_parts.append(cleaned)

            job_url = (
                apply_url
                if apply_url.startswith("http")
                else urljoin(base_url, f"/about/careers/applications/jobs/results/{job_id}")
            )
            jobs.append(
                {
                    "id": job_id,
                    "title": title,
                    "locations": locations[:10],
                    "description": "\n\n".join(text_parts) if text_parts else None,
                    "job_url": job_url,
                    "apply_url": apply_url if apply_url.startswith("http") else job_url,
                }
            )
    return jobs


def _with_page_param(url: str, page: int) -> str:
    if page <= 1:
        return url
    parsed = urlparse(url)
    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    params["page"] = str(page)
    return urlunparse(parsed._replace(query=urlencode(params)))


class GoogleCareerAdapter(BaseCareerAdapter):
    """Extracts structured job postings from Google Careers pages or JSON feeds."""

    source_type = "google"

    async def fetch_jobs(self) -> FetchResult:
        target_url = self.config.get("api_url") or self.source_url
        max_pages = max(1, min(int(self.config.get("max_pages", 3)), 10))
        deadline = time.monotonic() + float(self.config.get("time_budget_seconds", 55.0))

        def remaining() -> float:
            return max(0.0, deadline - time.monotonic())

        pages_content: list[Any] = []
        hasher = hashlib.sha256()

        async with create_safe_client() as client:
            for page in range(1, max_pages + 1):
                if page > 1 and remaining() < 5.0:
                    logger.warning(
                        "[Google] Time budget hit on page %d for %s; returning %d page(s)",
                        page,
                        target_url,
                        len(pages_content),
                    )
                    break
                page_url = _with_page_param(target_url, page)
                try:
                    resp = await asyncio.wait_for(
                        safe_request("GET", page_url, client=client),
                        timeout=max(1.0, remaining()),
                    )
                except (asyncio.TimeoutError, TransientHTTPError):
                    if pages_content:
                        logger.warning(
                            "[Google] Timeout/transient error on page %d for %s; keeping %d page(s)",
                            page,
                            target_url,
                            len(pages_content),
                        )
                        break
                    raise
                text = resp.text
                hasher.update(text.encode("utf-8", errors="ignore"))
                content_type = resp.headers.get("content-type", "").lower()
                if "application/json" in content_type or text.lstrip().startswith(("{", "[")):
                    try:
                        payload = resp.json()
                        pages_content.append(payload)
                        # Single JSON endpoint usually doesn't paginate via ?page=
                        break
                    except Exception:
                        pages_content.append(text)
                else:
                    pages_content.append(text)
                    # Stop paginating if page returned no jobs
                    if not self.extract_jobs(text):
                        break

        raw_content: Any = (
            pages_content[0] if len(pages_content) == 1 else {"__pages__": pages_content}
        )
        return FetchResult(raw_content=raw_content, raw_html_hash=hasher.hexdigest())

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        if isinstance(raw_content, dict) and "__pages__" in raw_content:
            merged: list[dict[str, Any]] = []
            seen: set[str] = set()
            for page_chunk in raw_content["__pages__"]:
                for item in self.extract_jobs(page_chunk):
                    key = self.get_source_job_id(item) or str(
                        item.get("job_url") or item.get("title")
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    merged.append(item)
            return merged

        if isinstance(raw_content, dict):
            return list(raw_content.get("jobs") or raw_content.get("results") or [])
        if isinstance(raw_content, list):
            return list(raw_content)
        if not isinstance(raw_content, str):
            return []

        soup = BeautifulSoup(raw_content, "lxml")
        extracted: list[dict[str, Any]] = []

        # 1. Prefer structured JSON-LD JobPosting blocks if present
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            try:
                payload = json.loads(script.string or "")
            except json.JSONDecodeError:
                continue
            items = payload if isinstance(payload, list) else [payload]
            for item in items:
                if isinstance(item, dict) and item.get("@type") == "JobPosting":
                    extracted.append(item)

        if extracted:
            return extracted

        # 2. Parse Google Careers AF_initDataCallback embedded job payload
        af_jobs = _extract_af_init_jobs(raw_content, self.source_url)
        if af_jobs:
            return af_jobs

        # 3. Fallback: parse Google Careers job result links/cards
        seen_urls: set[str] = set()
        for link in soup.select('a[href*="/jobs/results/"]'):
            href = str(link.get("href") or "").strip()
            if not href:
                continue
            full_url = urljoin(self.source_url, href)
            if full_url in seen_urls:
                continue
            seen_urls.add(full_url)

            card = link.find_parent(["li", "article", "div"])
            title_el = (card.find(["h2", "h3"]) if card else None) or link
            title = title_el.get_text(" ", strip=True)
            if not title or len(title) < 3:
                continue

            loc_texts: list[str] = []
            if card:
                for span in card.select('[class*="location"], [data-location], span'):
                    t = span.get_text(" ", strip=True)
                    if (
                        t
                        and ("," in t or "india" in t.lower() or "remote" in t.lower())
                        and len(t) < 100
                    ):
                        if t not in loc_texts:
                            loc_texts.append(t)

            extracted.append(
                {
                    "title": title,
                    "job_url": full_url,
                    "locations": loc_texts[:5],
                    "description": card.get_text(" ", strip=True) if card else None,
                }
            )
        return extracted

    def get_source_job_id(self, raw_job: dict[str, Any]) -> str | None:
        ident = raw_job.get("identifier")
        if isinstance(ident, dict) and ident.get("value"):
            return str(ident["value"]).strip()
        for key in ("id", "job_id", "source_job_id"):
            if raw_job.get(key):
                return str(raw_job[key]).strip()
        url = str(raw_job.get("apply_url") or raw_job.get("job_url") or raw_job.get("url") or "")
        match = _GOOGLE_JOB_ID_RE.search(url)
        if match:
            return match.group(1)
        return None

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        title = str(raw_job.get("title") or "Untitled Role").strip()
        job_url = raw_job.get("job_url") or raw_job.get("url") or self.source_url
        apply_url = raw_job.get("apply_url") or job_url

        locations: list[str] = []
        raw_locs = raw_job.get("locations") or raw_job.get("jobLocation") or []
        if isinstance(raw_locs, dict):
            raw_locs = [raw_locs]
        for loc in raw_locs:
            if isinstance(loc, str) and loc.strip():
                locations.append(loc.strip())
            elif isinstance(loc, dict):
                addr = loc.get("address") or loc
                parts = [
                    str(addr.get(k)).strip()
                    for k in ("addressLocality", "addressRegion", "addressCountry", "display")
                    if addr.get(k)
                ]
                if parts:
                    locations.append(", ".join(parts))

        description = _strip_html(raw_job.get("description"))

        work_mode = "unknown"
        if str(raw_job.get("jobLocationType", "")).upper() == "TELECOMMUTE":
            work_mode = "remote"

        return NormalizedJob(
            source_job_id=self.get_source_job_id(raw_job),
            title=title,
            description=description,
            locations=locations,
            work_mode=work_mode,
            employment_type=raw_job.get("employmentType") or raw_job.get("employment_type"),
            job_url=str(job_url),
            apply_url=str(apply_url),
            raw_metadata={"source": "google"},
        )
