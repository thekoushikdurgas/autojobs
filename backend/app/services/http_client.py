"""Pooled async HTTP client with SSRF redirect checks, Retry-After support, and bounded retries."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from app.config import settings
from app.services.url_safety import validate_public_url

logger = logging.getLogger(__name__)

_DEFAULT_WAIT = wait_exponential_jitter(initial=1.0, max=15.0, jitter=1.5)


class TransientHTTPError(Exception):
    """Raised for retryable HTTP statuses (429, 5xx) or network errors."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _parse_retry_after(header_val: str | None) -> float | None:
    if not header_val:
        return None
    try:
        secs = float(header_val.strip())
        if secs >= 0:
            return min(secs, 60.0)
    except ValueError:
        return None
    return None


def _wait_with_retry_after(retry_state: RetryCallState) -> float:
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    if isinstance(exc, TransientHTTPError) and exc.retry_after is not None:
        return exc.retry_after
    return _DEFAULT_WAIT(retry_state)


async def _validate_redirect(request: httpx.Request) -> None:
    validate_public_url(str(request.url), resolve_dns=settings.is_production)


_DEFAULT_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _effective_user_agent() -> str:
    ua = (settings.SCRAPER_USER_AGENT or "").strip()
    if not ua or "autojobsbot" in ua.lower():
        return _DEFAULT_BROWSER_UA
    return ua


def create_safe_client(timeout: float | None = None) -> httpx.AsyncClient:
    """Create a configured AsyncClient enforcing SSRF checks on every request/redirect."""
    return httpx.AsyncClient(
        follow_redirects=True,
        max_redirects=10,
        timeout=httpx.Timeout(timeout or settings.HTTP_TIMEOUT_SECONDS),
        headers={
            "User-Agent": _effective_user_agent(),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            "Accept-Language": "en-US,en;q=0.9",
        },
        event_hooks={"request": [_validate_redirect]},
        limits=httpx.Limits(max_connections=50, max_keepalive_connections=20),
    )


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=_wait_with_retry_after,
    retry=retry_if_exception_type((TransientHTTPError, httpx.TransportError, httpx.TimeoutException)),
)
async def safe_request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> httpx.Response:
    """Execute an SSRF-validated HTTP request with Retry-After and exponential backoff on 429/5xx."""
    validate_public_url(url, resolve_dns=settings.is_production)
    owns_client = client is None
    active_client = client or create_safe_client(timeout=timeout)
    try:
        response = await active_client.request(
            method.upper(),
            url,
            headers=headers,
            params=params,
            json=json_body,
        )
        if response.status_code == 429 or response.status_code >= 500:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            if response.status_code == 429 and retry_after is None:
                retry_after = 4.0
            # region agent log
            import json as _dbg_json, time as _dbg_time
            try:
                with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-2d4c55.log", "a", encoding="utf-8") as _df:
                    _df.write(_dbg_json.dumps({"sessionId": "2d4c55", "runId": "post-fix", "hypothesisId": "B,D", "location": "http_client.py:118", "message": "http_transient_status", "data": {"method": method, "url": url, "status": response.status_code, "retry_after": retry_after, "ua": active_client.headers.get("User-Agent"), "body_snippet": (response.text or "")[:180]}, "timestamp": int(_dbg_time.time() * 1000)}) + "\n")
            except Exception:
                pass
            # endregion
            raise TransientHTTPError(
                f"HTTP {response.status_code} from {url}",
                retry_after=retry_after,
            )
        if response.status_code >= 400:
            # region agent log
            import json as _dbg_json, time as _dbg_time
            try:
                with open(r"e:\durgas\durgas_ai\Autojobs\.cursor\debug-2d4c55.log", "a", encoding="utf-8") as _df:
                    _df.write(_dbg_json.dumps({"sessionId": "2d4c55", "runId": "post-fix", "hypothesisId": "A,D", "location": "http_client.py:130", "message": "http_4xx_status", "data": {"method": method, "url": url, "status": response.status_code, "final_url": str(response.url), "ua": active_client.headers.get("User-Agent"), "body_snippet": (response.text or "")[:200]}, "timestamp": int(_dbg_time.time() * 1000)}) + "\n")
            except Exception:
                pass
            # endregion
        response.raise_for_status()
        return response
    finally:
        if owns_client:
            await active_client.aclose()
