"""Email intelligence extraction: company domains, pending-review contacts, and job linking."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.mail.models import CompanyDomain, EmailAccount, EmailJobAssociation, EmailMessage
from app.mail.parser import (
    ParsedEmail,
    extract_company_domain_from_careers_url,
    extract_job_signals,
    is_ats_host,
    is_automated_email_address,
    is_public_email_domain,
    normalize_domain,
)
from app.models.base import utcnow
from app.models.company import Company
from app.models.job import JobPosting
from app.outreach.contact_service import upsert_contact

_TOKEN_RE = re.compile(r"[a-z0-9+#]{2,}")


async def register_company_domain(
    db: AsyncSession,
    *,
    company_id: int,
    domain: str,
    domain_type: str = "primary",
    verification_status: str = "verified",
    source: str = "manual",
    confidence_score: float = 1.0,
) -> CompanyDomain:
    norm = normalize_domain(domain)
    if not norm or is_public_email_domain(norm) or is_ats_host(norm):
        raise ValueError(f"Domain {domain!r} cannot be registered as a corporate domain")

    existing = (
        await db.execute(
            select(CompanyDomain).where(
                CompanyDomain.company_id == company_id,
                CompanyDomain.domain == norm,
            )
        )
    ).scalar_one_or_none()
    now = utcnow()
    if existing is not None:
        existing.last_seen_at = now
        if verification_status == "verified":
            existing.verification_status = "verified"
            existing.confidence_score = max(existing.confidence_score, confidence_score)
        existing.is_active = True
        await db.flush()
        return existing

    row = CompanyDomain(
        company_id=company_id,
        domain=norm,
        domain_type=domain_type,
        verification_status=verification_status,
        source=source,
        confidence_score=confidence_score,
        first_seen_at=now,
        last_seen_at=now,
        is_active=True,
    )
    db.add(row)
    await db.flush()
    return row


async def seed_company_domains_from_catalog(db: AsyncSession) -> int:
    """Derive verified corporate domains from existing `companies.careers_url` values."""
    companies = (await db.execute(select(Company))).scalars().all()
    added = 0
    for company in companies:
        dom = extract_company_domain_from_careers_url(company.careers_url)
        if not dom:
            continue
        existing = (
            await db.execute(
                select(CompanyDomain).where(
                    CompanyDomain.company_id == company.id,
                    CompanyDomain.domain == dom,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                CompanyDomain(
                    company_id=company.id,
                    domain=dom,
                    domain_type="primary",
                    verification_status="verified",
                    source="careers_url",
                    confidence_score=0.95,
                )
            )
            added += 1
    await db.flush()
    return added


async def _resolve_domain_to_company(
    db: AsyncSession, domain: str
) -> tuple[Company | None, CompanyDomain | None]:
    norm = normalize_domain(domain)
    if not norm or is_public_email_domain(norm) or is_ats_host(norm):
        return None, None

    cd = (
        await db.execute(
            select(CompanyDomain)
            .where(
                CompanyDomain.domain == norm,
                CompanyDomain.is_active.is_(True),
                CompanyDomain.verification_status != "rejected",
            )
            .order_by(desc(CompanyDomain.confidence_score), CompanyDomain.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if cd is not None:
        comp = await db.get(Company, cd.company_id)
        if comp is not None:
            cd.last_seen_at = utcnow()
            return comp, cd

    # Conservative heuristic: match exact slug prefix ONLY if unambiguous single company matches.
    root_label = norm.split(".")[0]
    if len(root_label) >= 3:
        cands = (
            (
                await db.execute(
                    select(Company).where(Company.slug == root_label).limit(2)
                )
            )
            .scalars()
            .all()
        )
        if len(cands) == 1:
            comp = cands[0]
            new_cd = CompanyDomain(
                company_id=comp.id,
                domain=norm,
                domain_type="inferred",
                verification_status="pending",
                source="imap",
                confidence_score=0.7,
            )
            db.add(new_cd)
            await db.flush()
            return comp, new_cd

    return None, None


async def _match_email_to_jobs(
    db: AsyncSession,
    *,
    company_id: int,
    subject: str,
    body_text: str,
    req_ids: list[str],
) -> tuple[list[JobPosting], str, float]:
    jobs = (
        (
            await db.execute(
                select(JobPosting)
                .where(JobPosting.company_id == company_id)
                .order_by(desc(JobPosting.status == "open"), desc(JobPosting.first_seen_at))
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    if not jobs:
        return [], "no_company_jobs", 0.0

    # 1. Exact Req / source_job_id match
    if req_ids:
        req_upper = {r.upper() for r in req_ids}
        req_bare = {r.split("-")[-1] for r in req_upper if "-" in r}
        exact_hits: list[JobPosting] = []
        for j in jobs:
            sid = (j.source_job_id or "").strip().upper()
            if sid and (sid in req_upper or sid in req_bare):
                exact_hits.append(j)
            elif any(r in (j.title or "").upper() or r in (j.job_url or "").upper() for r in req_upper):
                exact_hits.append(j)
        if exact_hits:
            return exact_hits, "req_id_match", 0.95

    # 2. Title match in subject/body
    combined_lower = f"{subject}\n{body_text[:1500]}".lower()
    subj_tokens = set(_TOKEN_RE.findall(subject.lower()))
    scored_hits: list[tuple[float, JobPosting]] = []
    for j in jobs:
        title_clean = (j.title or "").strip().lower()
        if not title_clean or len(title_clean) < 4:
            continue
        if title_clean in combined_lower:
            scored_hits.append((0.88, j))
            continue
        t_tokens = set(_TOKEN_RE.findall(title_clean))
        if len(t_tokens) >= 2:
            overlap = len(t_tokens & subj_tokens) / len(t_tokens)
            if overlap >= 0.75:
                scored_hits.append((0.75 * overlap, j))

    if not scored_hits:
        return [], "company_only", 0.5
    scored_hits.sort(key=lambda x: x[0], reverse=True)
    top_score = scored_hits[0][0]
    top_jobs = [j for sc, j in scored_hits if sc >= top_score - 0.05]
    return top_jobs, "title_match", top_score


async def process_synced_message(
    db: AsyncSession,
    message: EmailMessage,
    parsed: ParsedEmail,
    account: EmailAccount,
) -> dict[str, Any]:
    """Extract corporate domains, pending contacts, and company/job links from a synced email."""
    signals = extract_job_signals(
        parsed.subject,
        parsed.body_text,
        is_bounce=parsed.is_bounce,
        is_auto_reply=parsed.is_auto_reply,
    )
    message.email_category = signals["category"]
    message.classification_status = "signals_extracted"

    owner_emails = {
        row.lower()
        for row in (
            await db.execute(
                select(EmailAccount.email_address).where(EmailAccount.owner_id == account.owner_id)
            )
        )
        .scalars()
        .all()
    }
    owner_emails.add(account.email_address.lower())

    seen_domains: set[str] = set()
    matched_companies: dict[int, tuple[Company, CompanyDomain | None]] = {}
    unknown_corporate_domains: set[str] = set()
    discovered_contacts = 0

    for p in parsed.participants:
        if p.normalized_email in owner_emails:
            continue
        if is_automated_email_address(p.normalized_email):
            continue
        dom = p.domain
        if dom not in seen_domains and not is_public_email_domain(dom) and not is_ats_host(dom):
            seen_domains.add(dom)
            comp, cd = await _resolve_domain_to_company(db, dom)
            if comp is not None:
                matched_companies[comp.id] = (comp, cd)
            else:
                unknown_corporate_domains.add(dom)

        # Resolve participant's company (if corporate domain matched)
        part_comp_id = None
        if not is_public_email_domain(dom) and not is_ats_host(dom):
            comp, _ = await _resolve_domain_to_company(db, dom)
            if comp is not None:
                part_comp_id = comp.id

        if not parsed.is_bounce and not is_public_email_domain(dom):
            _, created = await upsert_contact(
                db,
                owner_id=account.owner_id,
                email=p.normalized_email,
                full_name=p.display_name,
                company_id=part_comp_id,
                source="imap_discovered",
                eligibility_status="pending_review",
                evidence_summary=(
                    f"Extracted from {p.role.upper()} header in {account.email_address}"
                ),
                evidence_source_ref=f"email_message:{message.id}",
            )
            if created:
                discovered_contacts += 1

    associations_created = 0
    for comp_id, (comp, cd) in matched_companies.items():
        job_hits, reason, conf = await _match_email_to_jobs(
            db,
            company_id=comp_id,
            subject=parsed.subject,
            body_text=parsed.body_text,
            req_ids=signals["req_ids"],
        )
        req_str = ", ".join(signals["req_ids"][:3]) or None
        is_verified_dom = cd is not None and cd.verification_status == "verified"

        if len(job_hits) == 1 and is_verified_dom and conf >= 0.8:
            j = job_hits[0]
            db.add(
                EmailJobAssociation(
                    owner_id=account.owner_id,
                    email_message_id=message.id,
                    company_id=comp.id,
                    job_posting_id=j.id,
                    job_title_snapshot=j.title,
                    extracted_req_id=req_str,
                    extracted_event_type=signals["category"],
                    confidence=conf,
                    match_reason=reason,
                    review_status="auto_linked",
                )
            )
            associations_created += 1
        elif len(job_hits) > 1:
            # Ambiguous multi-job match -> save for review rather than guessing one job.
            for j in job_hits[:5]:
                db.add(
                    EmailJobAssociation(
                        owner_id=account.owner_id,
                        email_message_id=message.id,
                        company_id=comp.id,
                        job_posting_id=j.id,
                        job_title_snapshot=j.title,
                        extracted_req_id=req_str,
                        extracted_event_type=signals["category"],
                        confidence=conf,
                        match_reason=f"ambiguous_{reason}",
                        review_status="pending_review",
                    )
                )
                associations_created += 1
        else:
            db.add(
                EmailJobAssociation(
                    owner_id=account.owner_id,
                    email_message_id=message.id,
                    company_id=comp.id,
                    job_posting_id=job_hits[0].id if len(job_hits) == 1 else None,
                    job_title_snapshot=job_hits[0].title if len(job_hits) == 1 else None,
                    extracted_req_id=req_str,
                    extracted_event_type=signals["category"],
                    confidence=conf if is_verified_dom else 0.5,
                    match_reason=reason,
                    review_status="auto_linked" if is_verified_dom else "pending_review",
                )
            )
            associations_created += 1

    has_job_signal = bool(signals["req_ids"] or signals["category"] != "generic")
    if has_job_signal and not parsed.is_bounce:
        for udom in sorted(unknown_corporate_domains):
            db.add(
                EmailJobAssociation(
                    owner_id=account.owner_id,
                    email_message_id=message.id,
                    company_id=None,
                    job_posting_id=None,
                    extracted_req_id=", ".join(signals["req_ids"][:3]) or None,
                    extracted_event_type=signals["category"],
                    confidence=0.4,
                    match_reason=f"unknown_domain:{udom}",
                    review_status="pending_review",
                )
            )
            associations_created += 1

    await db.flush()
    return {
        "companies_matched": list(matched_companies.keys()),
        "unknown_domains": sorted(unknown_corporate_domains),
        "discovered_contacts": discovered_contacts,
        "associations_created": associations_created,
    }
