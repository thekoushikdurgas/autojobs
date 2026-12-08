"""Normalize raw pasted or scraped job descriptions into JobPostingInput."""

from __future__ import annotations

import re

from app.forge.schemas import JobPostingInput, utc_iso

_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_ROLE_LINE_RE = re.compile(r"(?im)^(?:job\s+title|title|role|position)\s*[:\-]\s*(.+)$")
_COMPANY_RE = re.compile(r"(?im)^(?:company|organization|employer)\s*[:\-]\s*(.+)$")
_LOCATION_RE = re.compile(r"(?im)^(?:location|work\s+mode)\s*[:\-]\s*(.+)$")


def clean_text(s: str) -> str:
    from app.adapters.base import clean_html_text

    normalized = clean_html_text(s)
    if normalized is not None:
        return normalized
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in s.split("\n")]
    joined = "\n".join(lines)
    return _MULTI_NEWLINE_RE.sub("\n\n", joined).strip()


def _extract_first(pattern: re.Pattern[str], text: str) -> str:
    m = pattern.search(text)
    if not m:
        return ""
    val = m.group(1).strip()
    return val[:100]


def _infer_title_from_first_lines(text: str) -> str:
    for line in text.split("\n"):
        line = line.strip().lstrip("#").strip()
        if not line or len(line) > 80:
            continue
        low = line.lower()
        if any(skip in low for skip in ("about us", "overview", "job description")):
            continue
        return line
    return "Software Engineer"


def _slug(company: str, title: str) -> str:
    raw = f"{company}-{title}".lower()
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    return slug or "job"


def normalize_jd_input(
    *,
    job_id: str,
    user_id: str,
    raw_text: str,
    company_override: str = "",
    title_override: str = "",
    source_url: str = "",
) -> JobPostingInput:
    cleaned = clean_text(raw_text)
    if len(cleaned) < 20:
        raise ValueError("Job description text is empty or too short; paste the full JD text")

    title = (
        title_override.strip()
        or _extract_first(_ROLE_LINE_RE, cleaned)
        or _infer_title_from_first_lines(cleaned)
    )
    company = company_override.strip() or _extract_first(_COMPANY_RE, cleaned) or "Unknown Company"
    location = _extract_first(_LOCATION_RE, cleaned)

    final_id = job_id.strip() or _slug(company, title)
    return JobPostingInput(
        id=final_id,
        user_id=user_id.strip() or "admin",
        company=company,
        title=title,
        location=location,
        source_url=source_url.strip(),
        raw_text=cleaned,
        submitted_at=utc_iso(),
    )
