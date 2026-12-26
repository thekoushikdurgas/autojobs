"""Targeted tests for structured ATS adapter fixes (Workday headers/warmup & time budgets)."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.adapters.ats import GreenhouseAdapter, SmartRecruitersAdapter
from app.adapters.eightfold import EightfoldCareerAdapter
from app.adapters.google import GoogleCareerAdapter
from app.adapters.nvidia import NvidiaCareerAdapter
from app.adapters.workday import WorkdayCareerAdapter
from app.services.http_client import TransientHTTPError


def _make_response(
    status_code: int = 200,
    json_data: object | None = None,
    text: str = "",
    headers: dict[str, str] | None = None,
):
    raw_bytes = (
        json.dumps(json_data).encode("utf-8")
        if json_data is not None
        else text.encode("utf-8")
    )
    resp = SimpleNamespace(
        status_code=status_code,
        content=raw_bytes,
        text=raw_bytes.decode("utf-8", errors="ignore"),
        headers=headers or {"content-type": "application/json" if json_data is not None else "text/html"},
    )

    def _json():
        if json_data is None:
            raise ValueError("No JSON")
        return json_data

    resp.json = _json
    return resp


class _FakeClient:
    def __init__(self, cookies: dict[str, str] | None = None, warmup_status: int = 200):
        self.cookies = dict(cookies or {})
        self.warmup_status = warmup_status
        self.warmup_calls: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url: str, headers=None):
        self.warmup_calls.append(url)
        self.cookies.setdefault("CALYPSO_CSRF_TOKEN", "csrf-abc-123")
        return _make_response(status_code=self.warmup_status, text="<html>ok</html>")


@pytest.mark.asyncio
async def test_workday_headers_csrf_and_empty_200_retry_succeeds():
    adapter = WorkdayCareerAdapter(
        "https://acme.wd5.myworkdayjobs.com/en-US/External",
        config={"fetch_details": False, "max_pages": 1},
    )
    fake_client = _FakeClient()
    captured_headers: list[dict[str, str]] = []
    calls = 0

    async def fake_safe_request(method, url, *, headers=None, params=None, json_body=None, timeout=None, client=None):
        nonlocal calls
        calls += 1
        captured_headers.append(dict(headers or {}))
        if calls == 1:
            return _make_response(status_code=200, text="<html>WAF</html>")
        return _make_response(
            status_code=200,
            json_data={"total": 1, "jobPostings": [{"title": "Backend Engineer", "externalPath": "/job/1"}]},
        )

    with (
        patch("app.adapters.workday.create_safe_client", return_value=fake_client),
        patch("app.adapters.workday.safe_request", side_effect=fake_safe_request),
        patch("app.adapters.workday.asyncio.sleep", new=AsyncMock()),
    ):
        result = await adapter.fetch_jobs()

    assert len(result.raw_content["jobPostings"]) == 1
    assert len(fake_client.warmup_calls) == 2
    assert captured_headers[0]["X-Requested-With"] == "XMLHttpRequest"
    assert captured_headers[0]["Accept"] == "application/json"
    assert captured_headers[0]["X-CALYPSO-CSRF-TOKEN"] == "csrf-abc-123"


@pytest.mark.asyncio
async def test_workday_persistent_non_json_200_raises_diagnostic_error():
    adapter = WorkdayCareerAdapter(
        "https://acme.wd5.myworkdayjobs.com/en-US/External",
        config={"fetch_details": False, "max_pages": 1},
    )
    fake_client = _FakeClient()

    async def fake_safe_request(*args, **kwargs):
        return _make_response(status_code=200, text="<html>blocked</html>")

    with (
        patch("app.adapters.workday.create_safe_client", return_value=fake_client),
        patch("app.adapters.workday.safe_request", side_effect=fake_safe_request),
        patch("app.adapters.workday.asyncio.sleep", new=AsyncMock()),
    ):
        with pytest.raises(TransientHTTPError, match="content-type=text/html"):
            await adapter.fetch_jobs()


@pytest.mark.asyncio
async def test_workday_and_nvidia_time_budget_returns_partial_jobs():
    adapter = NvidiaCareerAdapter(
        "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
        config={"fetch_details": True, "max_pages": 3, "page_size": 1, "time_budget_seconds": 0.2},
    )
    fake_client = _FakeClient()

    async def fake_safe_request(method, url, **kwargs):
        if method == "POST":
            return _make_response(
                status_code=200,
                json_data={
                    "total": 10,
                    "jobPostings": [{"title": "CUDA Engineer", "externalPath": "/job/cuda"}],
                },
            )
        await asyncio.sleep(1.0)
        return _make_response(status_code=200, json_data={"jobPostingInfo": {"title": "CUDA"}})

    with (
        patch("app.adapters.workday.create_safe_client", return_value=fake_client),
        patch("app.adapters.workday.safe_request", side_effect=fake_safe_request),
    ):
        result = await adapter.fetch_jobs()

    assert len(result.raw_content["jobPostings"]) >= 1
    assert result.raw_content["jobPostings"][0]["title"] == "CUDA Engineer"


@pytest.mark.asyncio
async def test_greenhouse_falls_back_to_content_false_on_timeout():
    adapter = GreenhouseAdapter(
        "https://boards.greenhouse.io/anthropic",
        config={"time_budget_seconds": 10.0},
    )
    seen_urls: list[str] = []

    async def fake_safe_request(method, url, **kwargs):
        seen_urls.append(url)
        if "content=true" in url:
            raise asyncio.TimeoutError("slow payload")
        return _make_response(status_code=200, json_data={"jobs": [{"id": 1, "title": "Researcher"}]})

    with patch("app.adapters.ats.safe_request", side_effect=fake_safe_request):
        result = await adapter.fetch_jobs()

    assert len(seen_urls) == 2
    assert "content=false" in seen_urls[1]
    assert result.raw_content["jobs"][0]["title"] == "Researcher"


@pytest.mark.asyncio
async def test_smartrecruiters_time_budget_cancels_slow_details_and_returns_jobs():
    adapter = SmartRecruitersAdapter(
        "https://careers.smartrecruiters.com/BoschGroup",
        config={"fetch_details": True, "max_detail_fetches": 2, "time_budget_seconds": 6.2},
    )
    fake_client = _FakeClient()

    async def fake_safe_request(method, url, **kwargs):
        if "postings?" in url:
            return _make_response(
                status_code=200,
                json_data={
                    "content": [
                        {"id": "1", "name": "Fast Job", "ref": "https://api.smartrecruiters.com/1"},
                        {"id": "2", "name": "Slow Job", "ref": "https://api.smartrecruiters.com/2"},
                    ]
                },
            )
        if url.endswith("/1"):
            return _make_response(status_code=200, json_data={"applyUrl": "https://apply/1"})
        await asyncio.sleep(10.0)
        return _make_response(status_code=200, json_data={"applyUrl": "https://apply/2"})

    with (
        patch("app.services.http_client.create_safe_client", return_value=fake_client),
        patch("app.adapters.ats.safe_request", side_effect=fake_safe_request),
    ):
        result = await adapter.fetch_jobs()

    content = result.raw_content["content"]
    assert len(content) == 2
    assert content[0].get("_detail", {}).get("applyUrl") == "https://apply/1"


@pytest.mark.asyncio
async def test_google_time_budget_returns_partial_pages_on_timeout():
    adapter = GoogleCareerAdapter(
        "https://www.google.com/about/careers/applications/jobs/results/",
        config={"max_pages": 3, "time_budget_seconds": 0.3},
    )
    fake_client = _FakeClient()
    page1_html = '<a href="/about/careers/applications/jobs/results/12345"><h2>SWE</h2></a>'
    calls = 0

    async def fake_safe_request(method, url, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return _make_response(status_code=200, text=page1_html, headers={"content-type": "text/html"})
        await asyncio.sleep(1.0)
        return _make_response(status_code=200, text=page1_html, headers={"content-type": "text/html"})

    with (
        patch("app.adapters.google.create_safe_client", return_value=fake_client),
        patch("app.adapters.google.safe_request", side_effect=fake_safe_request),
    ):
        result = await adapter.fetch_jobs()

    jobs = adapter.extract_jobs(result.raw_content)
    assert len(jobs) == 1
    assert jobs[0]["title"] == "SWE"


@pytest.mark.asyncio
async def test_eightfold_time_budget_returns_partial_positions():
    adapter = EightfoldCareerAdapter(
        "https://paypal.eightfold.ai/careers",
        config={"max_pages": 3, "fetch_details": True, "time_budget_seconds": 0.25},
    )
    fake_client = _FakeClient()

    async def fake_safe_request(method, url, **kwargs):
        if "/search?" in url:
            return _make_response(
                status_code=200,
                json_data={"data": {"count": 10, "positions": [{"id": "99", "name": "PM"}]}},
            )
        await asyncio.sleep(1.0)
        return _make_response(status_code=200, json_data={"data": {"jobDescription": "desc"}})

    with (
        patch("app.adapters.eightfold.create_safe_client", return_value=fake_client),
        patch("app.adapters.eightfold.safe_request", side_effect=fake_safe_request),
    ):
        result = await adapter.fetch_jobs()

    assert len(result.raw_content["positions"]) >= 1
    assert result.raw_content["positions"][0]["name"] == "PM"
