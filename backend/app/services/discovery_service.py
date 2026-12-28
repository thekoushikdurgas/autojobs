"""Career page and ATS URL discovery service with SSRF protection and ownership verification."""

from __future__ import annotations

import asyncio
import html
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.services.company_service import _infer_source_type, add_company_source
from app.services.http_client import create_safe_client
from app.services.url_safety import UnsafeURLError, canonicalize_url, validate_public_url

logger = logging.getLogger(__name__)

_ATS_URL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("workday", re.compile(r"https?://[a-z0-9.-]+\.myworkdayjobs\.com/[^\s\"'<>)]+", re.I)),
    (
        "workday",
        re.compile(r"https?://[a-z0-9.-]+\.myworkdaysite\.com/recruiting/[^\s\"'<>)]+", re.I),
    ),
    ("eightfold", re.compile(r"https?://[a-z0-9.-]+\.eightfold\.ai[^\s\"'<>)]*", re.I)),
    (
        "greenhouse",
        re.compile(
            r"https?://(?:boards|job-boards)(?:-api)?\.greenhouse\.io/[a-z0-9_-]+",
            re.I,
        ),
    ),
    ("lever", re.compile(r"https?://jobs\.lever\.co/[a-z0-9_-]+", re.I)),
    ("ashby", re.compile(r"https?://jobs\.ashbyhq\.com/[a-z0-9_-]+", re.I)),
    (
        "smartrecruiters",
        re.compile(r"https?://(?:careers|jobs)\.smartrecruiters\.com/[a-z0-9_-]+", re.I),
    ),
)

_UNSUPPORTED_ATS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("icims", re.compile(r"https?://[a-z0-9.-]+\.icims\.com[^\s\"'<>)]*", re.I)),
    (
        "oraclecloud",
        re.compile(
            r"https?://[a-z0-9.-]+\.fa\.[a-z0-9.-]+\.oraclecloud\.com/hcmUI/CandidateExperience[^\s\"'<>)]*",
            re.I,
        ),
    ),
    (
        "successfactors",
        re.compile(r"https?://career[0-9]*\.successfactors\.(?:com|eu)[^\s\"'<>)]*", re.I),
    ),
    ("phenom", re.compile(r"https?://[a-z0-9.-]+\.phenompeople\.com[^\s\"'<>)]*", re.I)),
    ("taleo", re.compile(r"https?://[a-z0-9.-]+\.taleo\.net[^\s\"'<>)]*", re.I)),
)

_UNRELATED_JOB_BOARD_DOMAINS: frozenset[str] = frozenset(
    {
        "indeed.com",
        "linkedin.com",
        "glassdoor.com",
        "ziprecruiter.com",
        "monster.com",
        "simplyhired.com",
        "dice.com",
        "wellfound.com",
        "angel.co",
        "careerbuilder.com",
        "snagajob.com",
        "builtin.com",
        "levels.fyi",
    }
)

_GENERIC_COMPANY_TOKENS: frozenset[str] = frozenset(
    {
        "inc",
        "corp",
        "corporation",
        "llc",
        "ltd",
        "limited",
        "plc",
        "co",
        "company",
        "cos",
        "group",
        "holdings",
        "holding",
        "international",
        "global",
        "technologies",
        "technology",
        "tech",
        "systems",
        "solutions",
        "services",
        "enterprises",
        "industries",
        "financial",
        "insurance",
        "the",
        "and",
    }
)

_CAREER_LINK_KEYWORDS = ("career", "jobs", "openings", "positions", "join-us", "work-with-us")


@dataclass(frozen=True)
class DiscoveredSource:
    source_url: str
    source_type: str
    confidence: str
    discovered_from: str
    redirected_from: str | None = None
    final_url: str | None = None
    portal_category: str = "general"
    ownership_verified: bool = True


@dataclass(frozen=True)
class RejectedSource:
    source_url: str
    source_type: str
    discovered_from: str
    reason: str


@dataclass(frozen=True)
class SourceHealthResult:
    source_url: str
    status: str
    http_status: int | None = None
    redirected_from: str | None = None
    final_url: str | None = None
    redirect_detected: bool = False
    error: str | None = None


@dataclass
class DiscoveryReport:
    discovered: list[DiscoveredSource] = field(default_factory=list)
    rejected: list[RejectedSource] = field(default_factory=list)
    detected_unsupported_ats: list[DiscoveredSource] = field(default_factory=list)
    redirect_detected: bool = False
    redirected_from: str | None = None
    final_url: str | None = None


def _extract_apex_domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().strip(".")
    for prefix in ("www.", "careers.", "jobs.", "apply."):
        if host.startswith(prefix):
            host = host[len(prefix) :]
            break
    return host


def _classify_portal_category(url: str) -> str:
    low = url.lower()
    if any(k in low for k in ("intern", "university", "graduate", "student", "campus", "early-career")):
        return "graduate_internship"
    if any(k in low for k in ("engineering", "tech-careers", "/tech", "developers")):
        return "engineering_tech"
    if any(k in low for k in ("/en/", "/us/", "/global/", "/emea/", "/apac/")):
        return "regional"
    return "general"


def _company_brand_tokens(company_name: str, reference_url: str = "") -> set[str]:
    tokens: set[str] = set()
    for part in re.findall(r"[a-z0-9]+", (company_name or "").lower()):
        if len(part) >= 2 and part not in _GENERIC_COMPANY_TOKENS:
            tokens.add(part)
    compact = "".join(
        p for p in re.findall(r"[a-z0-9]+", (company_name or "").lower()) if p not in _GENERIC_COMPANY_TOKENS
    )
    if len(compact) >= 2:
        tokens.add(compact)
    if reference_url:
        apex = _extract_apex_domain(reference_url)
        if apex:
            root_label = apex.split(".")[0]
            if len(root_label) >= 2:
                tokens.add(root_label)
    return tokens


def _token_matches(tok: str, text: str) -> bool:
    if len(tok) >= 3:
        return tok in text
    return bool(re.search(rf"(?:^|[^a-z0-9]){re.escape(tok)}(?:[^a-z0-9]|$)", text))


def _extract_ats_tenant(url: str, source_type: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = [p.lower() for p in (parsed.path or "").split("/") if p]
    if source_type in ("workday", "eightfold", "icims", "phenom"):
        return host.split(".")[0] if host else ""
    if source_type in ("greenhouse", "lever", "ashby", "smartrecruiters") and parts:
        return parts[0]
    return host


def verify_source_ownership(
    url: str,
    company_name: str = "",
    *,
    reference_url: str = "",
    source_type: str | None = None,
) -> tuple[bool, str | None]:
    """Verify a discovered URL belongs to the target company and not an unrelated board/tenant."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().strip(".")
    if not host:
        return False, "invalid_hostname"

    for board_domain in _UNRELATED_JOB_BOARD_DOMAINS:
        if host == board_domain or host.endswith(f".{board_domain}"):
            return False, f"unrelated_job_board:{board_domain}"

    stype = source_type or _infer_source_type(company_name, url)
    tokens = _company_brand_tokens(company_name, reference_url)
    if not tokens:
        return True, None

    if stype != "generic_html" or any(
        pat_type for pat_type, pat in _UNSUPPORTED_ATS_PATTERNS if pat.match(url)
    ):
        tenant = _extract_ats_tenant(url, stype)
        haystack = f"{tenant} {url.lower()}"
        if any(_token_matches(tok, haystack) or (len(tenant) >= 2 and tenant in tok and len(tok) <= len(tenant) + 4) for tok in tokens):
            return True, None
        return False, f"ats_tenant_ownership_mismatch:{tenant or host}"

    ref_apex = _extract_apex_domain(reference_url) if reference_url else ""
    cand_apex = _extract_apex_domain(url)
    if ref_apex and (cand_apex == ref_apex or host.endswith(f".{ref_apex}")):
        return True, None
    if any(_token_matches(tok, host) for tok in tokens):
        return True, None
    return False, f"domain_ownership_mismatch:{host}"


def _build_candidate_urls(base_url: str, *, include_extended: bool = False) -> list[str]:
    candidates: list[str] = [base_url.strip()]
    domain = _extract_apex_domain(base_url)
    if domain and "." in domain and not any(
        ats in domain
        for ats in (
            "myworkdayjobs.com",
            "myworkdaysite.com",
            "eightfold.ai",
            "greenhouse.io",
            "lever.co",
            "ashbyhq.com",
            "smartrecruiters.com",
        )
    ):
        candidates.extend(
            [
                f"https://careers.{domain}",
                f"https://jobs.{domain}",
                f"https://{domain}/careers",
                f"https://{domain}/jobs",
            ]
        )
        if include_extended:
            candidates.extend(
                [
                    f"https://www.{domain}/careers",
                    f"https://{domain}/en/careers",
                    f"https://{domain}/global/en/careers",
                    f"https://{domain}/careers/engineering",
                    f"https://{domain}/careers/students",
                    f"https://{domain}/careers/university",
                    f"https://{domain}/internships",
                ]
            )
    deduped: list[str] = []
    seen: set[str] = set()
    for url in candidates:
        canon = canonicalize_url(url)
        if canon and canon not in seen:
            seen.add(canon)
            deduped.append(url)
    return deduped


def _normalize_discovered_ats_url(url: str, source_type: str) -> str:
    """Normalize deep-link ATS URLs (e.g. Workday /job/.../apply) to their board root."""
    if source_type != "workday":
        return url
    parsed = urlparse(url)
    path = parsed.path or ""
    if "/job/" in path:
        board_path = path.split("/job/", 1)[0].rstrip("/") or "/"
        return urlunparse((parsed.scheme, parsed.netloc, board_path, "", "", ""))
    return url


def _extract_from_html_with_rejections(
    html_text: str,
    page_url: str,
    company_name: str = "",
    *,
    reference_url: str = "",
) -> tuple[list[DiscoveredSource], list[RejectedSource], list[DiscoveredSource]]:
    found: dict[str, DiscoveredSource] = {}
    rejected: dict[str, RejectedSource] = {}
    unsupported: dict[str, DiscoveredSource] = {}
    ref = reference_url or page_url

    def _record(raw_url: str, confidence: str, *, allow_unsupported: bool = True) -> None:
        cleaned = html.unescape(raw_url).strip().rstrip(".,;\"'\\")
        if not cleaned or cleaned.startswith(("javascript:", "mailto:", "tel:", "#")):
            return
        for sep in ('"', "'", "\\"):
            if sep in cleaned:
                cleaned = cleaned.split(sep, 1)[0]
        abs_url = urljoin(page_url, cleaned)
        try:
            valid = validate_public_url(abs_url, resolve_dns=settings.is_production)
        except UnsafeURLError as exc:
            canon_bad = canonicalize_url(abs_url) or abs_url
            rejected.setdefault(
                canon_bad,
                RejectedSource(
                    source_url=abs_url,
                    source_type="unsafe",
                    discovered_from=page_url,
                    reason=f"unsafe_url:{exc}",
                ),
            )
            return

        stype = _infer_source_type(company_name, valid)
        unsup_type = None
        if stype == "generic_html":
            for utype, upat in _UNSUPPORTED_ATS_PATTERNS:
                if upat.match(valid):
                    unsup_type = utype
                    break
            if unsup_type is None:
                # Check if it's an unrelated job board link we should explicitly reject
                host = (urlparse(valid).hostname or "").lower().strip(".")
                for bd in _UNRELATED_JOB_BOARD_DOMAINS:
                    if host == bd or host.endswith(f".{bd}"):
                        canon_rj = canonicalize_url(valid)
                        rejected.setdefault(
                            canon_rj,
                            RejectedSource(
                                source_url=valid,
                                source_type="unrelated_board",
                                discovered_from=page_url,
                                reason=f"unrelated_job_board:{bd}",
                            ),
                        )
                        return
                return

        effective_type = unsup_type or stype
        valid = _normalize_discovered_ats_url(valid, effective_type)
        canon = canonicalize_url(valid)
        ok, reason = verify_source_ownership(
            valid,
            company_name,
            reference_url=ref,
            source_type=effective_type,
        )
        if not ok:
            rejected.setdefault(
                canon,
                RejectedSource(
                    source_url=valid,
                    source_type=effective_type,
                    discovered_from=page_url,
                    reason=reason or "ownership_verification_failed",
                ),
            )
            return

        item = DiscoveredSource(
            source_url=valid,
            source_type=effective_type,
            confidence=confidence,
            discovered_from=page_url,
            portal_category=_classify_portal_category(valid),
            ownership_verified=True,
        )
        if unsup_type and allow_unsupported:
            unsupported.setdefault(canon, item)
        elif not unsup_type:
            found.setdefault(canon, item)

    for _stype, pat in _ATS_URL_PATTERNS:
        for match in pat.findall(html_text):
            _record(match, "high")

    for _utype, pat in _UNSUPPORTED_ATS_PATTERNS:
        for match in pat.findall(html_text):
            _record(match, "medium")

    soup = BeautifulSoup(html_text, "lxml")
    for tag_name, attr in (("a", "href"), ("iframe", "src")):
        for el in soup.find_all(tag_name):
            val = el.get(attr)
            if isinstance(val, str) and val.strip():
                _record(val, "high")

    return list(found.values()), list(rejected.values()), list(unsupported.values())


def extract_ats_urls_from_html(
    html_text: str, page_url: str, company_name: str = ""
) -> list[DiscoveredSource]:
    """Scan HTML links, iframes, and inline scripts/text for verified structured ATS URLs."""
    found, _rejected, _unsupported = _extract_from_html_with_rejections(
        html_text, page_url, company_name, reference_url=page_url
    )
    return found


async def check_source_health(
    source_url: str,
    *,
    timeout_seconds: float = 8.0,
) -> SourceHealthResult:
    """Perform a lightweight HTTP health and redirect check for an existing source URL."""
    try:
        validate_public_url(source_url, resolve_dns=settings.is_production)
    except UnsafeURLError as exc:
        return SourceHealthResult(source_url=source_url, status="unsafe_url", error=str(exc))

    try:
        async with create_safe_client(timeout=timeout_seconds) as client:
            resp = await client.get(source_url)
        final_url = str(resp.url)
        redirect_detected = canonicalize_url(final_url) != canonicalize_url(source_url)
        if resp.status_code in (403, 429):
            status_label = "waf_blocked"
        elif resp.status_code >= 400:
            status_label = "http_error"
        elif redirect_detected:
            status_label = "redirected"
        else:
            status_label = "healthy"
        return SourceHealthResult(
            source_url=source_url,
            status=status_label,
            http_status=resp.status_code,
            redirected_from=source_url if redirect_detected else None,
            final_url=final_url,
            redirect_detected=redirect_detected,
        )
    except Exception as exc:
        return SourceHealthResult(
            source_url=source_url,
            status="unreachable",
            error=f"{type(exc).__name__}: {str(exc)[:200]}",
        )


async def discover_career_sources_detailed(
    base_url: str,
    *,
    company_name: str = "",
    max_candidates: int = 8,
    timeout_seconds: float = 10.0,
    include_extended_paths: bool = True,
) -> DiscoveryReport:
    """Probe career URLs, verify ownership, detect redirects, and return discovered + rejected sources."""
    validate_public_url(base_url, resolve_dns=settings.is_production)

    report = DiscoveryReport()
    discovered_map: dict[str, DiscoveredSource] = {}
    rejected_map: dict[str, RejectedSource] = {}
    unsupported_map: dict[str, DiscoveredSource] = {}

    direct_type = _infer_source_type(company_name, base_url)
    if direct_type != "generic_html":
        ok, reason = verify_source_ownership(
            base_url, company_name, reference_url=base_url, source_type=direct_type
        )
        canon = canonicalize_url(base_url)
        if ok:
            discovered_map[canon] = DiscoveredSource(
                source_url=base_url,
                source_type=direct_type,
                confidence="high",
                discovered_from=base_url,
                portal_category=_classify_portal_category(base_url),
                ownership_verified=True,
            )
        else:
            rejected_map[canon] = RejectedSource(
                source_url=base_url,
                source_type=direct_type,
                discovered_from=base_url,
                reason=reason or "ownership_verification_failed",
            )

    candidates = _build_candidate_urls(base_url, include_extended=include_extended_paths)[:max_candidates]
    sem = asyncio.Semaphore(3)
    base_canon = canonicalize_url(base_url)

    async def _probe(client, url: str) -> None:
        async with sem:
            try:
                validate_public_url(url, resolve_dns=settings.is_production)
                resp = await client.get(url)
                final_url = str(resp.url)
                validate_public_url(final_url, resolve_dns=settings.is_production)
                redirected = canonicalize_url(final_url) != canonicalize_url(url)
                if canonicalize_url(url) == base_canon and redirected:
                    report.redirect_detected = True
                    report.redirected_from = url
                    report.final_url = final_url

                final_type = _infer_source_type(company_name, final_url)
                if final_type != "generic_html":
                    norm_final = _normalize_discovered_ats_url(final_url, final_type)
                    canon = canonicalize_url(norm_final)
                    ok, reason = verify_source_ownership(
                        norm_final, company_name, reference_url=base_url, source_type=final_type
                    )
                    if ok:
                        discovered_map.setdefault(
                            canon,
                            DiscoveredSource(
                                source_url=norm_final,
                                source_type=final_type,
                                confidence="high",
                                discovered_from=url,
                                redirected_from=url if redirected else None,
                                final_url=final_url if redirected else None,
                                portal_category=_classify_portal_category(norm_final),
                                ownership_verified=True,
                            ),
                        )
                    else:
                        rejected_map.setdefault(
                            canon,
                            RejectedSource(
                                source_url=norm_final,
                                source_type=final_type,
                                discovered_from=url,
                                reason=reason or "ownership_verification_failed",
                            ),
                        )

                if resp.status_code < 400 and "text/html" in (
                    resp.headers.get("content-type") or ""
                ).lower():
                    found, rej, unsup = _extract_from_html_with_rejections(
                        resp.text, final_url, company_name, reference_url=base_url
                    )
                    for item in found:
                        discovered_map.setdefault(canonicalize_url(item.source_url), item)
                    for r_item in rej:
                        rejected_map.setdefault(canonicalize_url(r_item.source_url) or r_item.source_url, r_item)
                    for u_item in unsup:
                        unsupported_map.setdefault(canonicalize_url(u_item.source_url), u_item)
            except Exception as exc:
                logger.debug("[Discovery] Probe skipped for %s: %s", url, exc)

    async with create_safe_client(timeout=timeout_seconds) as client:
        await asyncio.gather(*(_probe(client, u) for u in candidates))

    report.discovered = list(discovered_map.values())
    report.rejected = list(rejected_map.values())
    report.detected_unsupported_ats = list(unsupported_map.values())
    return report


async def discover_career_sources(
    base_url: str,
    *,
    company_name: str = "",
    max_candidates: int = 5,
    timeout_seconds: float = 10.0,
) -> list[DiscoveredSource]:
    """Probe candidate career URLs and inspect redirects/HTML/iframes for verified ATS portals."""
    report = await discover_career_sources_detailed(
        base_url,
        company_name=company_name,
        max_candidates=max_candidates,
        timeout_seconds=timeout_seconds,
        include_extended_paths=False,
    )
    return report.discovered


async def run_incremental_discovery_batch(
    db: AsyncSession,
    *,
    revalidate_days: int = 14,
    batch_size: int = 25,
    company_ids: list[int] | None = None,
    auto_add: bool = True,
) -> dict[str, Any]:
    """Run incremental career discovery and source health revalidation on a bounded batch."""
    from app.models.company import Company, CompanySource

    cutoff = datetime.now(timezone.utc) - timedelta(days=revalidate_days)
    stmt = select(Company).options(selectinload(Company.sources)).where(Company.is_enabled.is_(True))
    if company_ids:
        stmt = stmt.where(Company.id.in_(company_ids))
    else:
        stmt = (
            stmt.where(
                or_(
                    ~Company.sources.any(),
                    Company.sources.any(
                        or_(
                            CompanySource.last_attempt_at.is_(None),
                            CompanySource.last_attempt_at < cutoff,
                            CompanySource.consecutive_failures > 0,
                        )
                    ),
                )
            )
            .order_by(Company.id.asc())
            .limit(batch_size)
        )

    companies = list((await db.execute(stmt)).scalars().all())

    selected: list[Company] = []
    for comp in companies:
        if company_ids:
            selected.append(comp)
            continue
        if not comp.sources:
            selected.append(comp)
            continue
        needs_reval = any(
            (s.last_attempt_at is None)
            or (
                s.last_attempt_at.replace(tzinfo=timezone.utc)
                if s.last_attempt_at.tzinfo is None
                else s.last_attempt_at
            )
            < cutoff
            or s.consecutive_failures > 0
            for s in comp.sources
        )
        if needs_reval:
            selected.append(comp)
        if len(selected) >= batch_size:
            break

    sem = asyncio.Semaphore(5)

    async def _process(comp: Company) -> dict[str, Any]:
        async with sem:
            try:
                report = await discover_career_sources_detailed(
                    comp.careers_url,
                    company_name=comp.name,
                    max_candidates=8,
                    timeout_seconds=8.0,
                )
                return {"company": comp, "report": report, "error": None}
            except Exception as exc:
                return {"company": comp, "report": None, "error": str(exc)}

    outcomes = await asyncio.gather(*(_process(c) for c in selected))

    newly_added = 0
    rejected_total = 0
    redirects_total = 0
    company_results: list[dict[str, Any]] = []

    for out in outcomes:
        comp = out["company"]
        rep: DiscoveryReport | None = out["report"]
        added_ids: list[int] = []
        if rep is None:
            company_results.append({"company_id": comp.id, "name": comp.name, "error": out["error"]})
            continue
        rejected_total += len(rep.rejected)
        if rep.redirect_detected:
            redirects_total += 1
        if auto_add and rep.discovered:
            for item in rep.discovered:
                try:
                    src = await add_company_source(
                        db, comp, source_url=item.source_url, source_type=item.source_type
                    )
                    comp.sources.append(src)
                    added_ids.append(src.id)
                    newly_added += 1
                except ValueError:
                    continue
        company_results.append(
            {
                "company_id": comp.id,
                "name": comp.name,
                "discovered_count": len(rep.discovered),
                "added_source_ids": added_ids,
                "rejected_count": len(rep.rejected),
                "redirect_detected": rep.redirect_detected,
                "final_url": rep.final_url,
            }
        )

    if newly_added:
        await db.commit()

    return {
        "processed_companies": len(selected),
        "newly_discovered_sources_added": newly_added,
        "rejected_sources_count": rejected_total,
        "redirects_detected": redirects_total,
        "results": company_results,
    }
