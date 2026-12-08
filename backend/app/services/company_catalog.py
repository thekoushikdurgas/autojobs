"""Curated live-verified ATS catalog and importer for docs/job_scraper SQLite data."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any

from slugify import slugify
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.company import Company, CompanySource


def _slugify_company_name(name: str) -> str:
    return slugify(name) or "company"


logger = logging.getLogger(__name__)

# Live-verified public ATS endpoints (tested HTTP 200 with real open postings).
VERIFIED_ATS_CATALOG: list[dict[str, Any]] = [
    # --- Existing Core Targets ---
    {
        "name": "NVIDIA",
        "domain": "nvidia.com",
        "careers_url": "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
        "source_type": "nvidia",
        "config_json": {"max_pages": 2, "enrich_details": True},
        "notes": "Priority Tech | Verified ATS (Workday)",
    },
    {
        "name": "Google",
        "domain": "google.com",
        "careers_url": "https://www.google.com/about/careers/applications/jobs/results/",
        "source_type": "google",
        "config_json": {},
        "notes": "Priority Tech | Verified ATS (Google Careers)",
    },
    # --- Workday (Fortune 1000 & Priority Tech) ---
    {
        "name": "Salesforce",
        "domain": "salesforce.com",
        "careers_url": "https://salesforce.wd12.myworkdayjobs.com/External_Career_Site",
        "source_type": "workday",
        "config_json": {"max_pages": 2, "enrich_details": False},
        "notes": "Priority Tech | Verified ATS (Workday)",
    },
    {
        "name": "Adobe",
        "domain": "adobe.com",
        "careers_url": "https://adobe.wd5.myworkdayjobs.com/external_experienced",
        "source_type": "workday",
        "config_json": {"max_pages": 2, "enrich_details": False},
        "notes": "Priority Tech | Verified ATS (Workday)",
    },
    {
        "name": "MasterCard",
        "domain": "mastercard.com",
        "careers_url": "https://mastercard.wd1.myworkdayjobs.com/CorporateCareers",
        "source_type": "workday",
        "config_json": {"max_pages": 2, "enrich_details": False},
        "notes": "Fortune 1000 | Verified ATS (Workday)",
    },
    {
        "name": "Autodesk",
        "domain": "autodesk.com",
        "careers_url": "https://autodesk.wd1.myworkdayjobs.com/Ext",
        "source_type": "workday",
        "config_json": {"max_pages": 2, "enrich_details": False},
        "notes": "Fortune 1000 | Verified ATS (Workday)",
    },
    {
        "name": "PayPal",
        "domain": "paypal.com",
        "careers_url": "https://paypal.wd1.myworkdayjobs.com/jobs",
        "source_type": "workday",
        "config_json": {"max_pages": 2, "enrich_details": False},
        "notes": "Fortune 1000 | Verified ATS (Workday)",
    },
    {
        "name": "Workday",
        "domain": "workday.com",
        "careers_url": "https://workday.wd5.myworkdayjobs.com/Workday",
        "source_type": "workday",
        "config_json": {"max_pages": 2, "enrich_details": False},
        "notes": "Enterprise SaaS | Verified ATS (Workday)",
    },
    # --- Greenhouse (High-Hiring Tech & India/Remote Friendly) ---
    {
        "name": "Stripe",
        "domain": "stripe.com",
        "careers_url": "https://boards.greenhouse.io/stripe",
        "source_type": "greenhouse",
        "config_json": {"board_token": "stripe"},
        "notes": "Priority Tech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Databricks",
        "domain": "databricks.com",
        "careers_url": "https://boards.greenhouse.io/databricks",
        "source_type": "greenhouse",
        "config_json": {"board_token": "databricks"},
        "notes": "AI/Data | Verified ATS (Greenhouse)",
    },
    {
        "name": "Anthropic",
        "domain": "anthropic.com",
        "careers_url": "https://boards.greenhouse.io/anthropic",
        "source_type": "greenhouse",
        "config_json": {"board_token": "anthropic"},
        "notes": "AI Lab | Verified ATS (Greenhouse)",
    },
    {
        "name": "Cloudflare",
        "domain": "cloudflare.com",
        "careers_url": "https://boards.greenhouse.io/cloudflare",
        "source_type": "greenhouse",
        "config_json": {"board_token": "cloudflare"},
        "notes": "Cloud Infrastructure | Verified ATS (Greenhouse)",
    },
    {
        "name": "MongoDB",
        "domain": "mongodb.com",
        "careers_url": "https://boards.greenhouse.io/mongodb",
        "source_type": "greenhouse",
        "config_json": {"board_token": "mongodb"},
        "notes": "Database/Cloud | Verified ATS (Greenhouse)",
    },
    {
        "name": "Coinbase",
        "domain": "coinbase.com",
        "careers_url": "https://boards.greenhouse.io/coinbase",
        "source_type": "greenhouse",
        "config_json": {"board_token": "coinbase"},
        "notes": "Fintech/Remote | Verified ATS (Greenhouse)",
    },
    {
        "name": "GitLab",
        "domain": "gitlab.com",
        "careers_url": "https://boards.greenhouse.io/gitlab",
        "source_type": "greenhouse",
        "config_json": {"board_token": "gitlab"},
        "notes": "DevTools/All-Remote | Verified ATS (Greenhouse)",
    },
    {
        "name": "Airbnb",
        "domain": "airbnb.com",
        "careers_url": "https://boards.greenhouse.io/airbnb",
        "source_type": "greenhouse",
        "config_json": {"board_token": "airbnb"},
        "notes": "Tech/Marketplace | Verified ATS (Greenhouse)",
    },
    {
        "name": "Pinterest",
        "domain": "pinterest.com",
        "careers_url": "https://boards.greenhouse.io/pinterest",
        "source_type": "greenhouse",
        "config_json": {"board_token": "pinterest"},
        "notes": "Consumer Tech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Robinhood",
        "domain": "robinhood.com",
        "careers_url": "https://boards.greenhouse.io/robinhood",
        "source_type": "greenhouse",
        "config_json": {"board_token": "robinhood"},
        "notes": "Fintech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Reddit",
        "domain": "reddit.com",
        "careers_url": "https://boards.greenhouse.io/reddit",
        "source_type": "greenhouse",
        "config_json": {"board_token": "reddit"},
        "notes": "Consumer Tech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Lyft",
        "domain": "lyft.com",
        "careers_url": "https://boards.greenhouse.io/lyft",
        "source_type": "greenhouse",
        "config_json": {"board_token": "lyft"},
        "notes": "Mobility Tech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Figma",
        "domain": "figma.com",
        "careers_url": "https://boards.greenhouse.io/figma",
        "source_type": "greenhouse",
        "config_json": {"board_token": "figma"},
        "notes": "Design/Web Tech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Twilio",
        "domain": "twilio.com",
        "careers_url": "https://boards.greenhouse.io/twilio",
        "source_type": "greenhouse",
        "config_json": {"board_token": "twilio"},
        "notes": "Cloud Communications | Verified ATS (Greenhouse)",
    },
    {
        "name": "Vercel",
        "domain": "vercel.com",
        "careers_url": "https://boards.greenhouse.io/vercel",
        "source_type": "greenhouse",
        "config_json": {"board_token": "vercel"},
        "notes": "Developer Cloud | Verified ATS (Greenhouse)",
    },
    {
        "name": "Dropbox",
        "domain": "dropbox.com",
        "careers_url": "https://boards.greenhouse.io/dropbox",
        "source_type": "greenhouse",
        "config_json": {"board_token": "dropbox"},
        "notes": "Virtual-First Tech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Discord",
        "domain": "discord.com",
        "careers_url": "https://boards.greenhouse.io/discord",
        "source_type": "greenhouse",
        "config_json": {"board_token": "discord"},
        "notes": "Consumer Tech | Verified ATS (Greenhouse)",
    },
    {
        "name": "Razorpay",
        "domain": "razorpay.com",
        "careers_url": "https://boards.greenhouse.io/razorpaysoftwareprivatelimited",
        "source_type": "greenhouse",
        "config_json": {"board_token": "razorpaysoftwareprivatelimited"},
        "notes": "India Fintech | Verified ATS (Greenhouse)",
    },
    # --- Ashby ---
    {
        "name": "OpenAI",
        "domain": "openai.com",
        "careers_url": "https://jobs.ashbyhq.com/openai",
        "source_type": "ashby",
        "config_json": {"organization": "openai"},
        "notes": "AI Lab | Verified ATS (Ashby)",
    },
    {
        "name": "Ramp",
        "domain": "ramp.com",
        "careers_url": "https://jobs.ashbyhq.com/ramp",
        "source_type": "ashby",
        "config_json": {"organization": "ramp"},
        "notes": "Fintech | Verified ATS (Ashby)",
    },
    {
        "name": "Notion",
        "domain": "notion.so",
        "careers_url": "https://jobs.ashbyhq.com/notion",
        "source_type": "ashby",
        "config_json": {"organization": "notion"},
        "notes": "Productivity Tech | Verified ATS (Ashby)",
    },
    {
        "name": "Perplexity",
        "domain": "perplexity.ai",
        "careers_url": "https://jobs.ashbyhq.com/perplexity",
        "source_type": "ashby",
        "config_json": {"organization": "perplexity"},
        "notes": "AI Search | Verified ATS (Ashby)",
    },
    {
        "name": "Linear",
        "domain": "linear.app",
        "careers_url": "https://jobs.ashbyhq.com/linear",
        "source_type": "ashby",
        "config_json": {"organization": "linear"},
        "notes": "DevTools/Remote | Verified ATS (Ashby)",
    },
    # --- Lever ---
    {
        "name": "Palantir",
        "domain": "palantir.com",
        "careers_url": "https://jobs.lever.co/palantir",
        "source_type": "lever",
        "config_json": {"company_slug": "palantir"},
        "notes": "Data/AI Platforms | Verified ATS (Lever)",
    },
    {
        "name": "Spotify",
        "domain": "spotify.com",
        "careers_url": "https://jobs.lever.co/spotify",
        "source_type": "lever",
        "config_json": {"company_slug": "spotify"},
        "notes": "Consumer Tech | Verified ATS (Lever)",
    },
    # --- SmartRecruiters ---
    {
        "name": "ServiceNow",
        "domain": "servicenow.com",
        "careers_url": "https://careers.smartrecruiters.com/ServiceNow",
        "source_type": "smartrecruiters",
        "config_json": {"company_identifier": "ServiceNow"},
        "notes": "Enterprise SaaS | Verified ATS (SmartRecruiters)",
    },
    {
        "name": "Bosch",
        "domain": "bosch.com",
        "careers_url": "https://careers.smartrecruiters.com/BoschGroup",
        "source_type": "smartrecruiters",
        "config_json": {"company_identifier": "BoschGroup"},
        "notes": "Global Engineering/India Hub | Verified ATS (SmartRecruiters)",
    },
]


def _normalize_domain(domain: str | None) -> str:
    if not domain:
        return ""
    d = domain.strip().lower()
    for prefix in ("https://", "http://", "www."):
        if d.startswith(prefix):
            d = d[len(prefix) :]
    return d.split("/")[0].strip()


async def import_from_job_scraper_sqlite(
    db: AsyncSession,
    *,
    sqlite_path: str | Path | None = None,
    owner_id: int | None = None,
    include_paused_catalog: bool = True,
) -> dict[str, int]:
    """Import verified active ATS companies + enriched Fortune 1000 catalog from jobs_history.db."""
    existing_rows = (
        (await db.execute(select(Company).options(selectinload(Company.sources)))).scalars().all()
    )

    by_slug: dict[str, Company] = {c.slug: c for c in existing_rows}
    by_name_lower: dict[str, Company] = {c.name.strip().lower(): c for c in existing_rows}
    seen_domains: set[str] = set()

    # Load SQLite Fortune 1000 rank/priority metadata if provided
    sqlite_rows: list[tuple[str, str, int | None, int]] = []
    sqlite_meta_by_slug: dict[str, tuple[int | None, int, str]] = {}
    if sqlite_path and Path(sqlite_path).exists():
        conn = sqlite3.connect(str(sqlite_path))
        try:
            sqlite_rows = conn.execute(
                "SELECT name, domain, rank, is_priority FROM companies ORDER BY COALESCE(rank, 999999), id"
            ).fetchall()
            for r_name, r_domain, r_rank, r_prio in sqlite_rows:
                if r_name:
                    sqlite_meta_by_slug[_slugify_company_name(r_name)] = (
                        r_rank,
                        int(r_prio or 0),
                        _normalize_domain(r_domain),
                    )
        finally:
            conn.close()

    verified_created = 0
    verified_updated = 0
    catalog_created = 0
    skipped_duplicates = 0

    # 1. Upsert all live-verified ATS companies as ACTIVE
    for entry in VERIFIED_ATS_CATALOG:
        name = entry["name"]
        slug = _slugify_company_name(name)
        domain = _normalize_domain(entry.get("domain"))
        if domain:
            seen_domains.add(domain)

        meta = sqlite_meta_by_slug.get(slug)
        notes = entry["notes"]
        if meta and meta[0]:
            notes = f"Fortune #{meta[0]} | {notes}"

        existing = by_slug.get(slug) or by_name_lower.get(name.lower())
        if existing is not None:
            existing.careers_url = entry["careers_url"]
            existing.is_enabled = True
            existing.notes = notes
            if existing.sources:
                src = existing.sources[0]
                src.source_type = entry["source_type"]
                src.source_url = entry["careers_url"]
                src.config_json = dict(entry["config_json"])
                src.is_enabled = True
            else:
                db.add(
                    CompanySource(
                        company_id=existing.id,
                        source_type=entry["source_type"],
                        source_url=entry["careers_url"],
                        config_json=dict(entry["config_json"]),
                        is_enabled=True,
                    )
                )
            verified_updated += 1
        else:
            company = Company(
                owner_id=owner_id,
                name=name,
                slug=slug,
                careers_url=entry["careers_url"],
                is_enabled=True,
                notes=notes,
            )
            db.add(company)
            await db.flush()
            db.add(
                CompanySource(
                    company_id=company.id,
                    source_type=entry["source_type"],
                    source_url=entry["careers_url"],
                    config_json=dict(entry["config_json"]),
                    is_enabled=True,
                )
            )
            by_slug[slug] = company
            by_name_lower[name.lower()] = company
            verified_created += 1

    # 2. Import remaining companies from docs/job_scraper/jobs_history.db as enriched PAUSED catalog
    if include_paused_catalog and sqlite_rows:
        for r_name, r_domain, r_rank, r_prio in sqlite_rows:
            clean_name = (r_name or "").strip()
            domain = _normalize_domain(r_domain)
            if not clean_name or not domain:
                continue
            slug = _slugify_company_name(clean_name)
            if slug in by_slug or clean_name.lower() in by_name_lower or domain in seen_domains:
                skipped_duplicates += 1
                continue

            seen_domains.add(domain)
            careers_url = f"https://{domain}/careers"
            rank_part = f"Fortune #{r_rank} | " if r_rank else ""
            prio_part = "Priority | " if r_prio else ""
            notes = (
                f"{rank_part}{prio_part}domain: {domain} | "
                "Cataloged from job_scraper (add verified ATS URL & enable to monitor)"
            )
            company = Company(
                owner_id=owner_id,
                name=clean_name,
                slug=slug,
                careers_url=careers_url,
                is_enabled=False,
                notes=notes,
            )
            db.add(company)
            await db.flush()
            db.add(
                CompanySource(
                    company_id=company.id,
                    source_type="generic_html",
                    source_url=careers_url,
                    config_json={},
                    is_enabled=False,
                )
            )
            by_slug[slug] = company
            by_name_lower[clean_name.lower()] = company
            catalog_created += 1

    await db.flush()
    return {
        "verified_active_created": verified_created,
        "verified_active_updated": verified_updated,
        "catalog_paused_created": catalog_created,
        "skipped_duplicates": skipped_duplicates,
        "total_companies": len(by_slug),
    }


async def _probe_public_ats_for_company(
    client,
    slug: str,
    domain_root: str,
) -> tuple[str, str, dict[str, Any]] | None:
    """Fast probe of public Greenhouse / Lever / Ashby APIs for a company slug/domain."""
    candidates: list[str] = []
    for tok in (domain_root, slug, slug.replace("-", "")):
        t = (tok or "").strip().lower()
        if t and len(t) >= 2 and t not in candidates:
            candidates.append(t)

    for tok in candidates[:2]:
        # Greenhouse
        try:
            r = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{tok}/jobs")
            if r.status_code == 200:
                jobs = r.json().get("jobs") or []
                if len(jobs) > 0:
                    return (
                        "greenhouse",
                        f"https://boards.greenhouse.io/{tok}",
                        {"board_token": tok},
                    )
        except Exception:
            pass

        # Lever
        try:
            r = await client.get(f"https://api.lever.co/v0/postings/{tok}?mode=json")
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list) and len(data) > 0:
                    return (
                        "lever",
                        f"https://jobs.lever.co/{tok}",
                        {"company_slug": tok},
                    )
        except Exception:
            pass

        # Ashby
        try:
            r = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{tok}")
            if r.status_code == 200:
                jobs = r.json().get("jobs") or []
                if len(jobs) > 0:
                    return (
                        "ashby",
                        f"https://jobs.ashbyhq.com/{tok}",
                        {"organization": tok},
                    )
        except Exception:
            pass

        # SmartRecruiters
        try:
            r = await client.get(
                f"https://api.smartrecruiters.com/v1/companies/{tok}/postings?limit=1"
            )
            if r.status_code == 200:
                content = r.json().get("content") or []
                if len(content) > 0:
                    return (
                        "smartrecruiters",
                        f"https://careers.smartrecruiters.com/{tok}",
                        {"company_identifier": tok},
                    )
        except Exception:
            pass
    return None


async def probe_ats_for_targets(
    targets: list[tuple[int, str, str]],
    *,
    concurrency: int = 40,
) -> dict[int, tuple[str, str, dict[str, Any]]]:
    """Run public ATS discovery outside any open DB transaction."""
    import asyncio
    from urllib.parse import urlparse

    import httpx

    discovered: dict[int, tuple[str, str, dict[str, Any]]] = {}
    if not targets:
        return discovered

    sem = asyncio.Semaphore(concurrency)

    async def _check_one(
        client: httpx.AsyncClient, comp_id: int, slug: str, careers_url: str
    ) -> None:
        host = (urlparse(careers_url).hostname or "").lower().removeprefix("www.")
        domain_root = host.split(".")[0] if host else ""
        async with sem:
            found = await _probe_public_ats_for_company(client, slug, domain_root)
            if found is not None:
                discovered[comp_id] = found

    async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
        await asyncio.gather(*(_check_one(client, cid, slug, url) for cid, slug, url in targets))

    return discovered


async def activate_all_inactive_companies(
    db: AsyncSession,
    *,
    probe_ats: bool = True,
    concurrency: int = 35,
    pre_discovered: dict[int, tuple[str, str, dict[str, Any]]] | None = None,
) -> dict[str, int]:
    """Discover public ATS endpoints for inactive companies and activate all of them cleanly."""
    rows = (
        (
            await db.execute(
                select(Company)
                .options(selectinload(Company.sources))
                .where(Company.is_enabled.is_(False))
                .order_by(Company.id)
            )
        )
        .scalars()
        .all()
    )

    upgraded_counts = {"greenhouse": 0, "lever": 0, "ashby": 0}
    if pre_discovered is not None:
        discovered = pre_discovered
    elif probe_ats and rows:
        targets = [(c.id, c.slug, c.careers_url) for c in rows]
        discovered = await probe_ats_for_targets(targets, concurrency=concurrency)
    else:
        discovered = {}

    activated = 0
    for comp in rows:
        comp.is_enabled = True
        found = discovered.get(comp.id)
        if found is not None:
            stype, url, cfg = found
            comp.careers_url = url
            upgraded_counts[stype] = upgraded_counts.get(stype, 0) + 1
            if comp.notes and "Cataloged from job_scraper" in comp.notes:
                comp.notes = comp.notes.replace(
                    "Cataloged from job_scraper (add verified ATS URL & enable to monitor)",
                    f"Auto-discovered ATS ({stype})",
                )
            if comp.sources:
                src = comp.sources[0]
                src.source_type = stype
                src.source_url = url
                src.config_json = cfg
                src.is_enabled = True
            else:
                db.add(
                    CompanySource(
                        company_id=comp.id,
                        source_type=stype,
                        source_url=url,
                        config_json=cfg,
                        is_enabled=True,
                    )
                )
        else:
            if comp.notes and "(add verified ATS URL & enable to monitor)" in comp.notes:
                comp.notes = comp.notes.replace(
                    "(add verified ATS URL & enable to monitor)",
                    "(Active generic_html)",
                )
            for src in comp.sources:
                src.is_enabled = True
        activated += 1

    # Also ensure any remaining disabled sources on already-active companies are enabled
    disabled_sources = (
        (await db.execute(select(CompanySource).where(CompanySource.is_enabled.is_(False))))
        .scalars()
        .all()
    )
    for src in disabled_sources:
        src.is_enabled = True

    await db.flush()
    return {
        "activated_companies": activated,
        "upgraded_greenhouse": upgraded_counts["greenhouse"],
        "upgraded_lever": upgraded_counts["lever"],
        "upgraded_ashby": upgraded_counts["ashby"],
        "activated_generic_html": activated - sum(upgraded_counts.values()),
    }


# Curated ATS / canonical domain migrations for known failing Fortune 500 sources
CURATED_SOURCE_MIGRATIONS: dict[str, dict[str, Any]] = {
    "intel": {
        "careers_url": "https://intel.wd1.myworkdayjobs.com/External",
        "source_type": "workday",
        "notes": "Migrated from intel.com/careers to Workday CXS",
    },
    "walmart": {
        "careers_url": "https://careers.walmart.com/us/en/home",
        "source_type": "generic_html",
        "notes": "Migrated from WalmartExternal (422) to careers.walmart.com",
    },
    "cardinal-health": {
        "careers_url": "https://cardinalhealth.wd1.myworkdayjobs.com/EXT",
        "source_type": "workday",
        "notes": "Migrated from cardinal.com/careers to Workday CXS",
    },
    "mcdonald-s": {
        "careers_url": "https://careers.mcdonalds.com",
        "source_type": "generic_html",
        "notes": "Migrated from aboutmcdonalds.com/careers to careers.mcdonalds.com",
    },
    "anthem": {
        "careers_url": "https://elevancehealth.wd1.myworkdayjobs.com/EXT",
        "source_type": "workday",
        "notes": "Rebranded from Anthem to Elevance Health (Workday CXS)",
    },
    "amerisourcebergen": {
        "careers_url": "https://myhrabc.wd5.myworkdayjobs.com/Global",
        "source_type": "workday",
        "notes": "Rebranded from AmerisourceBergen to Cencora (Workday CXS)",
    },
    "paypal": {
        "careers_url": "https://paypal.eightfold.ai/careers",
        "source_type": "eightfold",
        "notes": "PayPal Eightfold PCSX API",
    },
}

# Confirmed acquired / retired domains that should be paused or deleted
DEFUNCT_DOMAINS: set[str] = {
    "21cf.com",
    "twc.com",
    "searsholdings.com",
    "tsocorp.com",
    "emc.com",
    "anadarko.com",
    "trw.com",
    "wabco-auto.com",
    "techdata.com",
    "maximintegrated.com",
    "timewarner.com",
    "aschulman.com",
    "aglresources.com",
    "ahgp.com",
    "aointl.com",
}


async def remediate_failing_sources(
    db: AsyncSession,
    *,
    dry_run: bool = False,
    delete_defunct: bool = False,
    pre_discovered: dict[int, tuple[str, str, dict[str, Any]]] | None = None,
) -> dict[str, int]:
    """Remediate failing company_sources via curated ATS migrations, ATS probing,
    defunct-domain cleanup, and auto-pausing remaining hard failures."""
    from urllib.parse import urlparse

    from app.services.maintenance_service import auto_pause_failing_companies

    rows = (
        (
            await db.execute(
                select(Company).options(selectinload(Company.sources)).order_by(Company.id)
            )
        )
        .scalars()
        .all()
    )

    migrated_curated = 0
    upgraded_probed = 0
    defunct_handled = 0

    for comp in rows:
        if not comp.sources:
            continue
        src = comp.sources[0]
        slug = (comp.slug or "").lower()
        host = (urlparse(src.source_url or comp.careers_url or "").hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]

        # 1. Defunct / acquired domain cleanup (skip already-disabled unless deleting)
        if host in DEFUNCT_DOMAINS:
            already_disabled = (not comp.is_enabled) and all(not s.is_enabled for s in comp.sources)
            if delete_defunct or not already_disabled:
                defunct_handled += 1
                if not dry_run:
                    if delete_defunct:
                        await db.delete(comp)
                    else:
                        comp.is_enabled = False
                        for s in comp.sources:
                            s.is_enabled = False
                        comp.notes = (
                            f"Defunct/acquired domain ({host}) — disabled by remediate-sources"
                        )
            continue

        # 2. Curated ATS / canonical URL migrations
        curated = CURATED_SOURCE_MIGRATIONS.get(slug)
        if curated is not None and (
            src.last_error
            or src.source_url != curated["careers_url"]
            or src.source_type != curated["source_type"]
        ):
            migrated_curated += 1
            if not dry_run:
                comp.careers_url = curated["careers_url"]
                comp.is_enabled = True
                comp.notes = curated["notes"]
                src.source_url = curated["careers_url"]
                src.source_type = curated["source_type"]
                src.is_enabled = True
                src.last_error = None
                src.consecutive_failures = 0
            continue

        # 3. Auto-discovered public ATS upgrades for failing generic_html sources
        if pre_discovered and comp.id in pre_discovered and src.source_type == "generic_html":
            stype, url, cfg = pre_discovered[comp.id]
            upgraded_probed += 1
            if not dry_run:
                comp.careers_url = url
                comp.is_enabled = True
                src.source_type = stype
                src.source_url = url
                src.config_json = cfg
                src.is_enabled = True
                src.last_error = None
                src.consecutive_failures = 0

    paused_report = {"paused_sources": 0, "paused_companies": 0}
    if not dry_run:
        await db.flush()
        paused_report = await auto_pause_failing_companies(
            db,
            auto_pause_on_hard_error=True,
            transient_failure_threshold=3,
        )

    return {
        "migrated_curated": migrated_curated,
        "upgraded_probed": upgraded_probed,
        "defunct_handled": defunct_handled,
        "paused_sources": paused_report.get("paused_sources", 0),
        "paused_companies": paused_report.get("paused_companies", 0),
    }
