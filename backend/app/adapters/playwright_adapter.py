"""Optional Playwright browser-rendered HTML adapter for JS-only career pages."""

from __future__ import annotations

import hashlib

from app.adapters.base import FetchResult
from app.adapters.generic import GenericHtmlAdapter
from app.config import settings
from app.services.url_safety import validate_public_url


class PlaywrightHtmlAdapter(GenericHtmlAdapter):
    """Renders JS-heavy career pages via Playwright when installed, then extracts via CSS selectors."""

    source_type = "playwright"

    async def fetch_jobs(self) -> FetchResult:
        validate_public_url(self.source_url, resolve_dns=settings.is_production)
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Playwright is not installed in this worker image. "
                "Install playwright + chromium or switch this company to an API/HTML adapter."
            ) from exc

        wait_selector = self.config.get("wait_selector")
        timeout_ms = int(self.config.get("timeout_ms", 25000))

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            try:
                page = await browser.new_page(user_agent=settings.SCRAPER_USER_AGENT)

                async def _ssrf_route_guard(route) -> None:
                    try:
                        validate_public_url(route.request.url, resolve_dns=settings.is_production)
                    except Exception:
                        await route.abort()
                        return
                    await route.continue_()

                await page.route("**/*", _ssrf_route_guard)
                await page.goto(self.source_url, wait_until="networkidle", timeout=timeout_ms)
                if wait_selector:
                    await page.wait_for_selector(str(wait_selector), timeout=timeout_ms)
                html = await page.content()
            finally:
                await browser.close()

        raw_hash = hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()
        return FetchResult(raw_content=html, raw_html_hash=raw_hash)
