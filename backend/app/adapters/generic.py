"""Generic JSON and HTML career-page adapters for scaling to 200+ companies."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import ssl
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.adapters.base import (
    BaseCareerAdapter,
    EmptyOrBlockedScrapeError,
    FetchResult,
    NormalizedJob,
)
from app.services.http_client import create_safe_client, safe_request
from app.services.url_safety import UnsafeURLError

logger = logging.getLogger(__name__)

_ISSUER_ERR = "unable to get local issuer certificate"


def _is_missing_issuer(exc: BaseException) -> bool:
    cur: BaseException | None = exc
    while cur is not None:
        if _ISSUER_ERR in str(cur) and isinstance(
            cur, (ssl.SSLCertVerificationError, httpx.ConnectError)
        ):
            return True
        cur = cur.__cause__ or cur.__context__
    return False


def _toggle_www(url: str) -> str:
    p = urlparse(url)
    host = p.netloc
    host = host[4:] if host.lower().startswith("www.") else "www." + host
    return p._replace(netloc=host).geturl()


def _unwrap(exc: BaseException) -> BaseException:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


async def _fetch_once(url: str, client: httpx.AsyncClient | None = None) -> httpx.Response:
    try:
        return await safe_request("GET", url, client=client)
    except BaseExceptionGroup as eg:  # asyncio.TaskGroup leak
        raise _unwrap(eg) from None
    except httpx.InvalidURL as exc:
        raise ValueError(f"Invalid careers URL {url!r}: {exc}") from exc
    except UnsafeURLError as exc:
        raise ValueError(f"Invalid or unsafe careers URL {url!r}: {exc}") from exc


_MAX_REDIRECT_HOPS = 10


async def _fetch_with_redirects(
    url: str, client: httpx.AsyncClient | None = None
) -> httpx.Response:
    """Fetch URL, following 3xx Location headers with SSRF checks, then falling back to www-toggle."""
    current_url = url
    seen: set[str] = {current_url}
    for _ in range(_MAX_REDIRECT_HOPS):
        try:
            return await _fetch_once(current_url, client=client)
        except httpx.TooManyRedirects:
            break
        except httpx.HTTPStatusError as exc:
            if not exc.response.is_redirect:
                raise
            location = (exc.response.headers.get("location") or "").strip()
            if not location:
                break
            base_url = str(exc.response.url) if exc.response.url else current_url
            next_url = urljoin(base_url, location)
            if next_url in seen:
                break
            seen.add(next_url)
            logger.info(
                "Following %s redirect from %s to %s",
                exc.response.status_code,
                current_url,
                next_url,
            )
            current_url = next_url
    logger.warning("Redirect failure for %s; retrying with www toggled", url)
    return await _fetch_once(_toggle_www(url), client=client)


async def fetch_html_response(url: str) -> httpx.Response:
    """GET with clean errors, Location/www-toggle on 3xx failures, and CA-chain-tolerant SSL retry."""
    try:
        return await _fetch_with_redirects(url)
    except Exception as exc:
        if not _is_missing_issuer(exc):
            raise
        logger.warning("Missing intermediate CA for %s; retrying once with verify=False", url)
        base = create_safe_client()
        client = httpx.AsyncClient(
            verify=False,  # noqa: S501  only for 'unable to get local issuer certificate'
            follow_redirects=True,
            max_redirects=10,
            timeout=base.timeout,
            headers=base.headers,
            event_hooks=base.event_hooks,
        )
        await base.aclose()
        async with client:
            return await _fetch_with_redirects(url, client)


def _dig(obj: Any, dotted_path: str | None) -> Any:
    if not dotted_path:
        return obj
    cur = obj
    for part in dotted_path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


class GenericJsonAdapter(BaseCareerAdapter):
    """Config-driven JSON feed adapter (works with Greenhouse, Lever, Ashby, custom JSON)."""

    source_type = "generic_json"

    async def fetch_jobs(self) -> FetchResult:
        resp = await safe_request("GET", self.source_url)
        raw_hash = hashlib.sha256(resp.content).hexdigest()
        return FetchResult(raw_content=resp.json(), raw_html_hash=raw_hash)

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        items_path = self.config.get("items_path")
        data = _dig(raw_content, items_path) if items_path else raw_content
        if isinstance(data, dict):
            for fallback_key in ("jobs", "postings", "results", "data", "items"):
                if isinstance(data.get(fallback_key), list):
                    return list(data[fallback_key])
            return []
        return list(data) if isinstance(data, list) else []

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        fields = self.config.get("fields") or {}
        title = str(_dig(raw_job, fields.get("title", "title")) or "Untitled Role").strip()
        job_id = _dig(raw_job, fields.get("id", "id"))
        desc = _dig(raw_job, fields.get("description", "description")) or _dig(raw_job, "content")
        if isinstance(desc, str):
            from app.adapters.base import clean_html_text

            desc = clean_html_text(desc)

        raw_loc = _dig(raw_job, fields.get("location", "location"))
        locations: list[str] = []
        if isinstance(raw_loc, str) and raw_loc.strip():
            locations = [raw_loc.strip()]
        elif isinstance(raw_loc, dict) and raw_loc.get("name"):
            locations = [str(raw_loc["name"]).strip()]
        elif isinstance(raw_loc, list):
            for entry in raw_loc:
                if isinstance(entry, str) and entry.strip():
                    locations.append(entry.strip())
                elif isinstance(entry, dict) and entry.get("name"):
                    locations.append(str(entry["name"]).strip())

        job_url = (
            _dig(raw_job, fields.get("url", "absolute_url"))
            or raw_job.get("hostedUrl")
            or raw_job.get("url")
        )
        if isinstance(job_url, str) and job_url.startswith("/"):
            job_url = urljoin(self.source_url, job_url)

        return NormalizedJob(
            source_job_id=str(job_id).strip() if job_id is not None else None,
            title=title,
            description=str(desc) if desc else None,
            locations=locations,
            job_url=str(job_url) if job_url else self.source_url,
            apply_url=str(job_url) if job_url else self.source_url,
            raw_metadata={"adapter": "generic_json"},
        )


_JUNK_TITLES = {
    "view details",
    "get details",
    "learn more",
    "read more",
    "apply",
    "apply now",
    "advt",
    "advt.",
    "the tenneco way",
    "careers",
    "jobs",
    "search jobs",
    "view all",
    "see all",
    "explore",
    "join us",
    "sign in",
    "log in",
    "login",
    "home",
    "about",
    "about us",
    "contact",
    "contact us",
    "privacy",
    "privacy policy",
    "terms",
    "cookie policy",
    "marketing",
    "sales",
    "finance",
    "administration",
    "human resources",
    "services",
    "facilities",
    "information technology",
    "engineering",
    "legal",
    "operations",
    "customer support",
    "all jobs",
    "open positions",
    "job search",
    "career opportunities",
    "working here",
    "life at",
    "benefits",
    "culture",
    "students",
    "internships",
    "early careers",
    "experienced hires",
    "faq",
}

_URL_LOC_RE = re.compile(r"/job/([a-z][a-z0-9-]{1,40})/[^/]+", re.IGNORECASE)


def _extract_location_from_url(url: str) -> list[str]:
    parsed = urlparse(url)
    m = _URL_LOC_RE.search(parsed.path)
    if not m:
        return []
    slug = m.group(1).strip("-")
    if (
        not slug
        or slug.isdigit()
        or slug.lower() in {"detail", "details", "apply", "view", "search", "en", "us"}
    ):
        return []
    return [" ".join(part.capitalize() for part in slug.split("-"))]


def _extract_jsonld_jobs(soup: BeautifulSoup, source_url: str) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        candidates: list[dict[str, Any]] = []
        if isinstance(data, dict):
            if isinstance(data.get("@graph"), list):
                candidates.extend(x for x in data["@graph"] if isinstance(x, dict))
            else:
                candidates.append(data)
        elif isinstance(data, list):
            candidates.extend(x for x in data if isinstance(x, dict))
        for item in candidates:
            t = item.get("@type")
            types = [t] if isinstance(t, str) else (t if isinstance(t, list) else [])
            if "JobPosting" not in types:
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                continue
            desc = item.get("description")
            if isinstance(desc, str):
                from app.adapters.base import clean_html_text

                desc = clean_html_text(desc)
            locs: list[str] = []
            raw_jl = item.get("jobLocation")
            jl_list = (
                raw_jl
                if isinstance(raw_jl, list)
                else ([raw_jl] if isinstance(raw_jl, dict) else [])
            )
            for jl in jl_list:
                if not isinstance(jl, dict):
                    continue
                addr = jl.get("address")
                if isinstance(addr, dict):
                    parts = [
                        str(addr.get(k)).strip()
                        for k in ("addressLocality", "addressRegion", "addressCountry")
                        if addr.get(k)
                    ]
                    if parts:
                        locs.append(", ".join(parts))
                elif isinstance(addr, str) and addr.strip():
                    locs.append(addr.strip())
            if (
                str(item.get("jobLocationType") or "").upper() == "TELECOMMUTE"
                and "Remote" not in locs
            ):
                locs.append("Remote")
            ident = item.get("identifier")
            job_id = ident.get("value") if isinstance(ident, dict) else ident
            job_url = str(item.get("url") or source_url).strip()
            jobs.append(
                {
                    "id": str(job_id) if job_id else None,
                    "title": title,
                    "locations": locs,
                    "job_url": urljoin(source_url, job_url) if job_url else source_url,
                    "description": str(desc).strip() if desc else None,
                }
            )
    return jobs


_SOFT_BLOCK_MARKERS = (
    "cf-browser-verification",
    "attention required! | cloudflare",
    "g-recaptcha",
    "hcaptcha",
    "enable javascript and cookies to continue",
    "checking your browser before accessing",
    "pardon our interruption",
)

_SPA_SHELL_MARKERS = (
    'id="root"></div>',
    'id="app"></div>',
    'id="__next"></div>',
    "you need to enable javascript to run this app",
    "__next_data__",
)


def _detect_spa_or_block(html_text: str) -> str | None:
    """Detect whether an HTTP 200 HTML payload is a WAF soft-block or JS-only SPA shell."""
    low = html_text.lower()
    if any(marker in low for marker in _SOFT_BLOCK_MARKERS):
        return "soft_block"
    soup = BeautifulSoup(html_text, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    visible_len = len(soup.get_text(" ", strip=True))
    if "access denied" in low and visible_len < 400:
        return "soft_block"
    if any(marker in low for marker in _SPA_SHELL_MARKERS) and visible_len < 600:
        return "spa_shell"
    if visible_len < 200 and "<script" in low:
        return "spa_shell"
    return None


class GenericHtmlAdapter(BaseCareerAdapter):
    """Config-driven CSS-selector HTML career page adapter."""

    source_type = "generic_html"

    async def fetch_jobs(self) -> FetchResult:
        resp = await fetch_html_response(self.source_url)
        raw_hash = hashlib.sha256(resp.content).hexdigest()
        return FetchResult(raw_content=resp.text, raw_html_hash=raw_hash)

    async def run(self, company_slug: str) -> tuple[list[NormalizedJob], str]:
        fetched = await self.fetch_jobs()
        raw_jobs = self.extract_jobs(fetched.raw_content)
        if not raw_jobs and self.source_type == "generic_html" and isinstance(fetched.raw_content, str):
            issue = _detect_spa_or_block(fetched.raw_content)
            if issue == "soft_block":
                raise EmptyOrBlockedScrapeError(
                    f"HTTP 200 soft-block/CAPTCHA detected on {self.source_url}",
                    reason="soft_block",
                )
            if issue == "spa_shell" and self.config.get("playwright_fallback", True):
                try:
                    from app.adapters.playwright_adapter import PlaywrightHtmlAdapter

                    pw_jobs, pw_hash = await PlaywrightHtmlAdapter(
                        self.source_url, self.config
                    ).run(company_slug)
                    if pw_jobs:
                        return pw_jobs, pw_hash
                except Exception as exc:
                    logger.debug("[GenericHtml] Playwright fallback unavailable/empty: %s", exc)
                raise EmptyOrBlockedScrapeError(
                    f"JS SPA shell detected with 0 jobs on {self.source_url}",
                    reason="spa_shell",
                )
            if not self.config.get("allow_zero_jobs", False):
                raise EmptyOrBlockedScrapeError(
                    f"generic_html extracted 0 jobs from {self.source_url}",
                    reason=issue or "empty_html_extraction",
                )
        normalized = [
            self.normalize_job(item, company_slug).finalize(company_slug) for item in raw_jobs
        ]
        return normalized, fetched.raw_html_hash

    def extract_jobs(self, raw_content: Any) -> list[dict[str, Any]]:
        if not isinstance(raw_content, str):
            return []
        soup = BeautifulSoup(raw_content, "lxml")

        # 1. Prefer structured JSON-LD JobPosting schema if present on the page
        if not self.config.get("item_selector"):
            jsonld_jobs = _extract_jsonld_jobs(soup, self.source_url)
            if jsonld_jobs:
                return jsonld_jobs

        item_selector = (
            self.config.get("item_selector")
            or "a[href*='job'], a[href*='career'], .job-listing, .opening"
        )
        title_selector = self.config.get("title_selector")
        location_selector = self.config.get("location_selector")
        link_selector = self.config.get("link_selector")
        using_default_selector = not bool(self.config.get("item_selector"))

        results: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for el in soup.select(item_selector)[:200]:
            link_el = (
                el.select_one(link_selector)
                if link_selector
                else (el if el.name == "a" else el.find("a"))
            )
            href = str(link_el.get("href") or "").strip() if link_el else ""
            if href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            full_url = urljoin(self.source_url, href) if href else self.source_url
            if href and full_url in seen_urls:
                continue
            if href:
                seen_urls.add(full_url)

            title_el = el.select_one(title_selector) if title_selector else el
            title = title_el.get_text(" ", strip=True) if title_el else ""
            if not title or len(title) < 3:
                continue
            if using_default_selector:
                low_title = " ".join(title.lower().split()).strip(" .:-–—•|")
                if low_title in _JUNK_TITLES or len(title) < 5 or len(title) > 140:
                    continue
                if "jobfamilygroup=" in full_url.lower() or full_url.rstrip(
                    "/"
                ) == self.source_url.rstrip("/"):
                    continue

            locations: list[str] = []
            if location_selector:
                loc_el = el.select_one(location_selector)
                if loc_el and loc_el.get_text(strip=True):
                    locations.append(loc_el.get_text(" ", strip=True))
            if not locations and full_url:
                locations = _extract_location_from_url(full_url)

            desc_text = el.get_text(" ", strip=True)
            if el.name == "a" and el.parent is not None and len(desc_text) < 60:
                parent_text = el.parent.get_text(" ", strip=True)
                if len(desc_text) < len(parent_text) <= 1000:
                    desc_text = parent_text

            results.append(
                {
                    "id": el.get("data-job-id") or el.get("id"),
                    "title": title,
                    "locations": locations,
                    "job_url": full_url,
                    "description": desc_text,
                }
            )
        return results

    def normalize_job(self, raw_job: dict[str, Any], company_slug: str) -> NormalizedJob:
        return NormalizedJob(
            source_job_id=self.get_source_job_id(raw_job),
            title=str(raw_job.get("title") or "Untitled Role").strip(),
            description=raw_job.get("description"),
            locations=list(raw_job.get("locations") or []),
            job_url=raw_job.get("job_url") or self.source_url,
            apply_url=raw_job.get("job_url") or self.source_url,
            raw_metadata={"adapter": "generic_html"},
        )
