"""Job ingestion, deduplication, snapshot history, closure confirmation, and repost detection."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.base import NormalizedJob, compute_listing_hash, normalize_text
from app.models.base import utcnow
from app.models.company import Company, CompanySource
from app.models.job import JobEvent, JobPosting, JobSnapshot

logger = logging.getLogger(__name__)


@dataclass
class IngestionSummary:
    jobs_discovered: int = 0
    jobs_inserted: int = 0
    jobs_updated: int = 0
    jobs_closed: int = 0
    jobs_reposted: int = 0
    created_event_ids: list[int] = field(default_factory=list)


def _locations_overlap(locs_a: list[str], locs_b: list[str]) -> bool:
    if not locs_a or not locs_b:
        return True
    set_a = {normalize_text(x) for x in locs_a if x}
    set_b = {normalize_text(x) for x in locs_b if x}
    return bool(set_a & set_b)


async def _find_repost_parent(
    db: AsyncSession,
    *,
    company_id: int,
    company_source_id: int,
    job: NormalizedJob,
) -> JobPosting | None:
    """Detect whether a newly discovered job is a genuine repost of a previously closed job."""
    result = await db.execute(
        select(JobPosting)
        .where(
            JobPosting.company_id == company_id,
            JobPosting.status == "closed",
        )
        .order_by(JobPosting.closed_at.desc())
        .limit(100)
    )
    closed_jobs = result.scalars().all()
    norm_title = normalize_text(job.title)

    for prev in closed_jobs:
        if prev.fingerprint == job.fingerprint:
            return prev
        if (
            prev.company_source_id == company_source_id
            and normalize_text(prev.title) == norm_title
            and _locations_overlap(prev.locations_json, job.locations)
        ):
            return prev
    return None


async def ingest_discovered_jobs(
    db: AsyncSession,
    *,
    source: CompanySource,
    jobs: list[NormalizedJob],
    raw_html_hash: str | None = None,
    closure_confirmation_runs: int = 3,
    retention_days: int | None = 30,
) -> IngestionSummary:
    """Persist all discovered jobs before filtering, updating history, closures, and reposts."""
    now = utcnow()
    retention_cutoff = (
        now - timedelta(days=retention_days)
        if retention_days is not None and retention_days > 0
        else None
    )
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        await db.execute(
            select(Company.id).where(Company.id == source.company_id).with_for_update()
        )
        await db.execute(
            select(CompanySource.id).where(CompanySource.id == source.id).with_for_update()
        )

    summary = IngestionSummary(jobs_discovered=len(jobs))
    source.last_raw_html_hash = raw_html_hash
    source.last_listing_hash = compute_listing_hash(jobs)

    # Load all currently open postings for this source
    open_res = await db.execute(
        select(JobPosting).where(
            JobPosting.company_source_id == source.id,
            JobPosting.status == "open",
        )
    )
    open_jobs = list(open_res.scalars().all())
    open_by_source_id: dict[str, JobPosting] = {
        j.source_job_id: j for j in open_jobs if j.source_job_id
    }
    open_by_fingerprint: dict[str, JobPosting] = {j.fingerprint: j for j in open_jobs}
    seen_open_ids: set[int] = set()

    # Also load open jobs from *other* sources of the same company for cross-source deduplication
    other_open_res = await db.execute(
        select(JobPosting).where(
            JobPosting.company_id == source.company_id,
            JobPosting.company_source_id != source.id,
            JobPosting.status == "open",
        )
    )
    other_open_jobs = list(other_open_res.scalars().all())
    other_by_fingerprint: dict[str, JobPosting] = {j.fingerprint: j for j in other_open_jobs}
    other_by_title: dict[str, list[JobPosting]] = {}
    for oj in other_open_jobs:
        other_by_title.setdefault(normalize_text(oj.title), []).append(oj)

    # Also check closed jobs by source_job_id to detect same-ID reopen/repost
    closed_res = await db.execute(
        select(JobPosting).where(
            JobPosting.company_source_id == source.id,
            JobPosting.status == "closed",
        )
    )
    closed_by_source_id: dict[str, JobPosting] = {
        j.source_job_id: j for j in closed_res.scalars().all() if j.source_job_id
    }

    for job in jobs:
        existing: JobPosting | None = None
        if job.source_job_id and job.source_job_id in open_by_source_id:
            existing = open_by_source_id[job.source_job_id]
        elif job.fingerprint in open_by_fingerprint:
            existing = open_by_fingerprint[job.fingerprint]

        if existing is not None:
            seen_open_ids.add(existing.id)
            existing.last_seen_at = now
            existing.missing_run_count = 0

            # Detect material change
            if existing.content_hash != job.content_hash:
                loc_changed = (
                    job.locations and job.locations != existing.locations_json
                ) or job.work_mode != existing.work_mode
                existing.title = job.title
                existing.description = job.description or existing.description
                existing.locations_json = job.locations or existing.locations_json
                existing.work_mode = job.work_mode
                existing.employment_type = job.employment_type or existing.employment_type
                existing.experience_text = job.experience_text or existing.experience_text
                existing.experience_min_years = (
                    job.experience_min_years
                    if job.experience_min_years is not None
                    else existing.experience_min_years
                )
                existing.experience_max_years = (
                    job.experience_max_years
                    if job.experience_max_years is not None
                    else existing.experience_max_years
                )
                if job.required_skills:
                    existing.required_skills_json = job.required_skills
                if job.preferred_skills:
                    existing.preferred_skills_json = job.preferred_skills
                if job.source_published_at is not None:
                    existing.source_published_at = job.source_published_at
                existing.apply_url = job.apply_url or existing.apply_url
                existing.job_url = job.job_url or existing.job_url
                existing.content_hash = job.content_hash
                existing.raw_metadata_json = job.raw_metadata
                if loc_changed:
                    existing.location_eligibility = "pending"

                db.add(
                    JobSnapshot(
                        job_posting_id=existing.id,
                        title=existing.title,
                        description=existing.description,
                        locations_json=existing.locations_json,
                        work_mode=existing.work_mode,
                        apply_url=existing.apply_url,
                        content_hash=existing.content_hash,
                        captured_at=now,
                    )
                )
                ev = JobEvent(
                    job_posting_id=existing.id,
                    event_type="update",
                    details_json={"content_hash": existing.content_hash},
                    created_at=now,
                )
                db.add(ev)
                await db.flush()
                summary.jobs_updated += 1
                summary.created_event_ids.append(ev.id)
            continue

        # Cross-source deduplication: skip inserting if already open on another source for this company
        cross_dup: JobPosting | None = other_by_fingerprint.get(job.fingerprint)
        if cross_dup is None:
            for cand in other_by_title.get(normalize_text(job.title), ()):
                if (
                    job.source_job_id
                    and cand.source_job_id
                    and job.source_job_id == cand.source_job_id
                ) or (
                    job.locations
                    and cand.locations_json
                    and _locations_overlap(cand.locations_json, job.locations)
                ):
                    cross_dup = cand
                    break
        if cross_dup is not None:
            last_seen_dt = (
                cross_dup.last_seen_at
                if cross_dup.last_seen_at.tzinfo is not None
                else cross_dup.last_seen_at.replace(tzinfo=timezone.utc)
            )
            if last_seen_dt < now:
                cross_dup.last_seen_at = now
            continue

        # Not currently open — skip postings already older than retention window so
        # purged >30-day-old jobs are not re-imported on the next scrape.
        if retention_cutoff is not None and job.source_published_at is not None:
            pub_dt = (
                job.source_published_at
                if job.source_published_at.tzinfo is not None
                else job.source_published_at.replace(tzinfo=timezone.utc)
            )
            if pub_dt < retention_cutoff:
                continue

        # Not currently open — check if this is a genuine repost of a closed job
        repost_parent: JobPosting | None = None
        reopened_same_id = False
        if job.source_job_id and job.source_job_id in closed_by_source_id:
            repost_parent = closed_by_source_id[job.source_job_id]
            reopened_same_id = True
        else:
            repost_parent = await _find_repost_parent(
                db,
                company_id=source.company_id,
                company_source_id=source.id,
                job=job,
            )

        if reopened_same_id and repost_parent is not None:
            # Same unique (company_source_id, source_job_id) reopened after closure:
            # preserve prior snapshots and emit a new repost event.
            repost_parent.status = "open"
            repost_parent.closed_at = None
            repost_parent.missing_run_count = 0
            repost_parent.last_seen_at = now
            repost_parent.title = job.title
            repost_parent.description = job.description or repost_parent.description
            repost_parent.locations_json = job.locations or repost_parent.locations_json
            repost_parent.work_mode = job.work_mode
            repost_parent.employment_type = job.employment_type or repost_parent.employment_type
            repost_parent.experience_text = job.experience_text or repost_parent.experience_text
            repost_parent.experience_min_years = (
                job.experience_min_years
                if job.experience_min_years is not None
                else repost_parent.experience_min_years
            )
            repost_parent.experience_max_years = (
                job.experience_max_years
                if job.experience_max_years is not None
                else repost_parent.experience_max_years
            )
            if job.required_skills:
                repost_parent.required_skills_json = job.required_skills
            if job.preferred_skills:
                repost_parent.preferred_skills_json = job.preferred_skills
            if job.source_published_at is not None:
                repost_parent.source_published_at = job.source_published_at
            repost_parent.content_hash = job.content_hash
            repost_parent.apply_url = job.apply_url or repost_parent.apply_url
            repost_parent.job_url = job.job_url or repost_parent.job_url
            repost_parent.raw_metadata_json = job.raw_metadata
            repost_parent.location_eligibility = "pending"

            db.add(
                JobSnapshot(
                    job_posting_id=repost_parent.id,
                    title=repost_parent.title,
                    description=repost_parent.description,
                    locations_json=repost_parent.locations_json,
                    work_mode=repost_parent.work_mode,
                    apply_url=repost_parent.apply_url,
                    content_hash=repost_parent.content_hash,
                    captured_at=now,
                )
            )
            ev = JobEvent(
                job_posting_id=repost_parent.id,
                event_type="repost",
                details_json={"reopened_same_source_job_id": True},
                created_at=now,
            )
            db.add(ev)
            await db.flush()
            seen_open_ids.add(repost_parent.id)
            summary.jobs_reposted += 1
            summary.created_event_ids.append(ev.id)
            continue

        # Brand new JobPosting row (either fresh or repost with new source_job_id)
        new_posting = JobPosting(
            company_id=source.company_id,
            company_source_id=source.id,
            source_job_id=job.source_job_id,
            fingerprint=job.fingerprint,
            content_hash=job.content_hash,
            title=job.title,
            description=job.description,
            locations_json=job.locations,
            work_mode=job.work_mode,
            employment_type=job.employment_type,
            experience_text=job.experience_text,
            experience_min_years=job.experience_min_years,
            experience_max_years=job.experience_max_years,
            required_skills_json=job.required_skills,
            preferred_skills_json=job.preferred_skills,
            job_url=job.job_url,
            apply_url=job.apply_url,
            source_published_at=job.source_published_at,
            first_seen_at=now,
            last_seen_at=now,
            status="open",
            repost_of_job_id=repost_parent.id if repost_parent else None,
            location_eligibility="pending",
            raw_metadata_json=job.raw_metadata,
        )
        db.add(new_posting)
        await db.flush()

        db.add(
            JobSnapshot(
                job_posting_id=new_posting.id,
                title=new_posting.title,
                description=new_posting.description,
                locations_json=new_posting.locations_json,
                work_mode=new_posting.work_mode,
                apply_url=new_posting.apply_url,
                content_hash=new_posting.content_hash,
                captured_at=now,
            )
        )
        event_type = "repost" if repost_parent is not None else "new"
        ev = JobEvent(
            job_posting_id=new_posting.id,
            event_type=event_type,
            details_json={
                "repost_of_job_id": repost_parent.id if repost_parent else None,
                "source_job_id": new_posting.source_job_id,
            },
            created_at=now,
        )
        db.add(ev)
        await db.flush()

        if new_posting.source_job_id:
            open_by_source_id[new_posting.source_job_id] = new_posting
        open_by_fingerprint[new_posting.fingerprint] = new_posting
        seen_open_ids.add(new_posting.id)

        if event_type == "repost":
            summary.jobs_reposted += 1
        else:
            summary.jobs_inserted += 1
        summary.created_event_ids.append(ev.id)

    # Multi-run closure confirmation (never close jobs when extraction returned 0 items)
    if jobs:
        for open_job in open_jobs:
            if open_job.id in seen_open_ids:
                continue
            open_job.missing_run_count += 1
            if open_job.missing_run_count >= max(1, closure_confirmation_runs):
                open_job.status = "closed"
                open_job.closed_at = now
                ev = JobEvent(
                    job_posting_id=open_job.id,
                    event_type="close",
                    details_json={"missing_run_count": open_job.missing_run_count},
                    created_at=now,
                )
                db.add(ev)
                summary.jobs_closed += 1

    await db.flush()
    return summary
