"""URL sanitization, canonicalization, and SSRF protection utilities."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_TRACKING_PREFIXES = ("utm_", "ref", "gh_src", "source", "clickid", "fbclid", "gclid", "mc_")
_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}


class UnsafeURLError(ValueError):
    """Raised when a URL fails scheme or SSRF host validation."""


def validate_public_url(url: str, *, resolve_dns: bool = False) -> str:
    """Validate that a URL is http(s) and does not point to private/internal networks."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise UnsafeURLError("URL is empty")

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        raise UnsafeURLError(f"Unsupported URL scheme: {parsed.scheme!r}")
    if not parsed.netloc or not parsed.hostname:
        raise UnsafeURLError("URL is missing a hostname")

    host = parsed.hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        raise UnsafeURLError(f"Blocked internal hostname: {host}")

    _reject_if_private_ip(host)

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(
                host, parsed.port or (443 if parsed.scheme == "https" else 80)
            )
            for info in infos:
                ip_str = info[4][0]
                _reject_if_private_ip(ip_str)
        except socket.gaierror:
            # Allow offline/DNS-less environments during import; fetch layer handles DNS errors.
            pass

    return cleaned


def _reject_if_private_ip(host_or_ip: str) -> None:
    try:
        ip = ipaddress.ip_address(host_or_ip)
    except ValueError:
        return
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        raise UnsafeURLError(f"Blocked non-public IP address: {host_or_ip}")


def canonicalize_url(url: str | None) -> str:
    """Strip tracking query parameters and fragments for stable deduplication."""
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        scheme = parsed.scheme.lower() or "https"
        netloc = parsed.netloc.lower()
        path = parsed.path.rstrip("/") or "/"
        kept_params = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if not any(k.lower().startswith(prefix) for prefix in _TRACKING_PREFIXES)
        ]
        kept_params.sort(key=lambda item: (item[0], item[1]))
        query = urlencode(kept_params)
        return urlunparse((scheme, netloc, path, "", query, ""))
    except Exception:
        return url.strip()
