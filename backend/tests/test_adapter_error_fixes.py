import ssl
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.adapters import generic
from app.adapters.generic import GenericHtmlAdapter, fetch_html_response

OK = httpx.Response(200, text="<html></html>", request=httpx.Request("GET", "https://a.com"))


def _redirect_err(status_code: int = 307, url: str = "https://a.com", location: str | None = None):
    req = httpx.Request("GET", url)
    headers = {"Location": location} if location is not None else {}
    return httpx.HTTPStatusError(
        str(status_code),
        request=req,
        response=httpx.Response(status_code, headers=headers, request=req),
    )


async def test_redirect_failure_retries_www_toggled():
    m = AsyncMock(side_effect=[_redirect_err(), OK])
    with patch.object(generic, "safe_request", m):
        assert await fetch_html_response("https://a.com/c") is OK
    assert m.call_args_list[1].args[1] == "https://www.a.com/c"


async def test_307_redirect_follows_location_with_ssrf_check():
    m = AsyncMock(
        side_effect=[
            _redirect_err(307, "https://www.cooperstandard.com/careers", "/careers/"),
            _redirect_err(308, "https://www.cooperstandard.com/careers/", "https://jobs.cooperstandard.com/"),
            OK,
        ]
    )
    with patch.object(generic, "safe_request", m):
        assert await fetch_html_response("https://www.cooperstandard.com/careers") is OK
    assert [c.args[1] for c in m.call_args_list] == [
        "https://www.cooperstandard.com/careers",
        "https://www.cooperstandard.com/careers/",
        "https://jobs.cooperstandard.com/",
    ]


async def test_307_redirect_loop_falls_back_to_www_toggle():
    m = AsyncMock(
        side_effect=[
            _redirect_err(307, "https://www.cooperstandard.com/careers", "https://www.cooperstandard.com/careers"),
            OK,
        ]
    )
    with patch.object(generic, "safe_request", m):
        assert await fetch_html_response("https://www.cooperstandard.com/careers") is OK
    assert m.call_args_list[1].args[1] == "https://cooperstandard.com/careers"


async def test_exception_group_unwrapped():
    m = AsyncMock(side_effect=ExceptionGroup("TaskGroup", [httpx.ReadTimeout("slow")]))
    with patch.object(generic, "safe_request", m), pytest.raises(httpx.ReadTimeout):
        await fetch_html_response("https://a.com")


async def test_bad_url_clean_error():
    with pytest.raises(ValueError, match="Invalid or unsafe careers URL"):
        await fetch_html_response("1:1:1:1:1:1:1:1")
    m = AsyncMock(side_effect=httpx.InvalidURL("bad"))
    with patch.object(generic, "safe_request", m), pytest.raises(ValueError, match="Invalid careers URL"):
        await fetch_html_response("https://a.com")


def _issuer_err():
    e = httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate")
    e.__cause__ = ssl.SSLCertVerificationError("unable to get local issuer certificate")
    return e


async def test_issuer_error_retries_insecure():
    m = AsyncMock(side_effect=[_issuer_err(), OK])
    with patch.object(generic, "safe_request", m):
        assert await fetch_html_response("https://a.com") is OK
    assert m.call_args_list[1].kwargs["client"] is not None


async def test_other_ssl_errors_not_retried():
    m = AsyncMock(side_effect=httpx.ConnectError("certificate has expired"))
    with patch.object(generic, "safe_request", m), pytest.raises(httpx.ConnectError):
        await fetch_html_response("https://a.com")
    assert m.call_count == 1


async def test_adapter_uses_helper():
    m = AsyncMock(return_value=OK)
    with patch.object(generic, "safe_request", m):
        r = await GenericHtmlAdapter("https://a.com", {}).fetch_jobs()
    assert r.raw_content == "<html></html>"
