"""Tests for store-before-filter, deduplication, snapshots, closure confirmation, and reposts."""

import pytest
from sqlalchemy import select

from app.adapters.base import NormalizedJob
from app.models.job import JobEvent, JobPosting, JobSnapshot
from app.services.company_service import create_company
from app.services.job_ingestion_service import ingest_discovered_jobs


@pytest.mark.asyncio
async def test_dedup_update_closure_and_repost_lifecycle(db_session):
    company = await create_company(
        db_session,
        name="NVIDIA",
        careers_url="https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
        source_type="nvidia",
    )
    source = company.sources[0]

    job_v1 = NormalizedJob(
        source_job_id="NV-1001",
        title="Backend Software Engineer",
        description="Build Python and Go services in Bengaluru.",
        locations=["Bengaluru, India"],
        work_mode="onsite",
        apply_url="https://nvidia.com/jobs/NV-1001",
    ).finalize(company.slug)

    # 1. First discovery -> inserted + 1 snapshot + 'new' event
    s1 = await ingest_discovered_jobs(
        db_session, source=source, jobs=[job_v1], closure_confirmation_runs=2
    )
    assert s1.jobs_inserted == 1
    assert len(s1.created_event_ids) == 1

    # 2. Exact duplicate next run -> no insert, no update
    s2 = await ingest_discovered_jobs(
        db_session, source=source, jobs=[job_v1], closure_confirmation_runs=2
    )
    assert s2.jobs_inserted == 0
    assert s2.jobs_updated == 0
    assert s2.created_event_ids == []

    # 3. Material description update -> 1 update + 2nd snapshot
    job_v2 = NormalizedJob(
        source_job_id="NV-1001",
        title="Backend Software Engineer",
        description="Build Python, FastAPI, Kubernetes, and Go services in Bengaluru.",
        locations=["Bengaluru, India"],
        work_mode="onsite",
        apply_url="https://nvidia.com/jobs/NV-1001",
    ).finalize(company.slug)
    s3 = await ingest_discovered_jobs(
        db_session, source=source, jobs=[job_v2], closure_confirmation_runs=2
    )
    assert s3.jobs_updated == 1

    snaps = (await db_session.execute(select(JobSnapshot))).scalars().all()
    assert len(snaps) == 2

    # 4. Missing for 1 run (with another job present so run is non-empty) -> NOT closed yet
    other_job = NormalizedJob(
        source_job_id="NV-2002",
        title="Platform Engineer",
        description="Cloud platform role.",
        locations=["Santa Clara, USA"],
        work_mode="onsite",
        apply_url="https://nvidia.com/jobs/NV-2002",
    ).finalize(company.slug)
    s4 = await ingest_discovered_jobs(
        db_session, source=source, jobs=[other_job], closure_confirmation_runs=2
    )
    assert s4.jobs_closed == 0

    # 5. Missing for 2nd consecutive run -> confirmed closed
    s5 = await ingest_discovered_jobs(
        db_session, source=source, jobs=[other_job], closure_confirmation_runs=2
    )
    assert s5.jobs_closed == 1

    # 6. Reposted later with a NEW source_job_id -> preserves old closed job, creates repost linked to it
    repost_job = NormalizedJob(
        source_job_id="NV-3003",
        title="Backend Software Engineer",
        description="Build Python, FastAPI, Kubernetes, and Go services in Bengaluru.",
        locations=["Bengaluru, India"],
        work_mode="onsite",
        apply_url="https://nvidia.com/jobs/NV-3003",
    ).finalize(company.slug)
    s6 = await ingest_discovered_jobs(
        db_session, source=source, jobs=[other_job, repost_job], closure_confirmation_runs=2
    )
    assert s6.jobs_reposted == 1

    postings = (
        (await db_session.execute(select(JobPosting).order_by(JobPosting.id))).scalars().all()
    )
    assert len(postings) == 3
    repost_row = [p for p in postings if p.source_job_id == "NV-3003"][0]
    original_row = [p for p in postings if p.source_job_id == "NV-1001"][0]
    assert original_row.status == "closed"
    assert repost_row.status == "open"
    assert repost_row.repost_of_job_id == original_row.id

    events = (await db_session.execute(select(JobEvent))).scalars().all()
    assert any(e.event_type == "repost" and e.job_posting_id == repost_row.id for e in events)
