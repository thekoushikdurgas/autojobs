"""Admin bootstrap CLI: seed initial admin user, settings, resume profile, and initial companies."""

from __future__ import annotations

import argparse
import asyncio
import logging

from app.config import settings
from app.database import AsyncSessionLocal, engine
from app.logging_config import configure_logging
from app.models import Base
from app.services.auth_service import ensure_admin_user
from app.services.company_catalog import (
    activate_all_inactive_companies,
    import_from_job_scraper_sqlite,
    probe_ats_for_targets,
    remediate_failing_sources,
)
from app.services.company_service import create_company
from app.services.maintenance_service import auto_pause_failing_companies, purge_expired_jobs
from app.services.resume_service import ensure_default_resume
from app.services.settings_service import ensure_default_settings, get_all_settings

logger = logging.getLogger(__name__)

INITIAL_COMPANIES = [
    {
        "name": "NVIDIA",
        "careers_url": "https://nvidia.wd5.myworkdayjobs.com/en-US/NVIDIAExternalCareerSite",
        "source_type": "nvidia",
        "notes": "Initial v1 target company (Workday JSON API)",
    },
    {
        "name": "Google",
        "careers_url": "https://www.google.com/about/careers/applications/jobs/results/",
        "source_type": "google",
        "notes": "Initial v1 target company (Google Careers)",
    },
]


async def _seed_all(
    username: str,
    password: str,
    seed_companies: bool,
    reset_password: bool = False,
) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        user, created = await ensure_admin_user(
            db, username, password, reset_password=reset_password
        )
        status_label = (
            "created" if created else ("password updated" if reset_password else "exists")
        )
        logger.info("[CLI] Admin user '%s' %s", user.username, status_label)

        await ensure_default_settings(db)
        profile = await ensure_default_resume(db, owner_id=user.id)
        logger.info("[CLI] Active resume profile ready (version=%s)", profile.version)

        if seed_companies:
            for item in INITIAL_COMPANIES:
                try:
                    company = await create_company(
                        db,
                        name=item["name"],
                        careers_url=item["careers_url"],
                        source_type=item["source_type"],
                        notes=item["notes"],
                        owner_id=user.id,
                    )
                    logger.info("[CLI] Seeded initial company: %s", company.name)
                except ValueError:
                    logger.info("[CLI] Initial company already exists: %s", item["name"])

        await db.commit()
    await engine.dispose()


async def _import_job_scraper(sqlite_path: str | None, include_paused: bool) -> None:
    async with AsyncSessionLocal() as db:
        from sqlalchemy import select

        from app.models.auth import AdminUser

        admin = (await db.execute(select(AdminUser).limit(1))).scalar_one_or_none()
        report = await import_from_job_scraper_sqlite(
            db,
            sqlite_path=sqlite_path,
            owner_id=admin.id if admin else None,
            include_paused_catalog=include_paused,
        )
        await db.commit()
        logger.info("[CLI] job_scraper import complete: %s", report)
    await engine.dispose()


async def _activate_all(probe_ats: bool) -> None:
    from sqlalchemy import select

    from app.models.company import Company

    pre_discovered = {}
    if probe_ats:
        async with AsyncSessionLocal() as db:
            targets = [
                (r[0], r[1], r[2])
                for r in (
                    await db.execute(
                        select(Company.id, Company.slug, Company.careers_url)
                        .where(Company.is_enabled.is_(False))
                        .order_by(Company.id)
                    )
                ).all()
            ]
        logger.info("[CLI] Probing public ATS APIs for %s inactive companies...", len(targets))
        pre_discovered = await probe_ats_for_targets(targets, concurrency=40)
        logger.info("[CLI] Auto-discovered %s live public ATS boards", len(pre_discovered))

    async with AsyncSessionLocal() as db:
        report = await activate_all_inactive_companies(
            db,
            probe_ats=False,
            pre_discovered=pre_discovered,
        )
        await db.commit()
        logger.info("[CLI] activate-all complete: %s", report)
    await engine.dispose()


async def _pause_errored() -> None:
    async with AsyncSessionLocal() as db:
        app_cfg = await get_all_settings(db)
        report = await auto_pause_failing_companies(
            db,
            auto_pause_on_hard_error=bool(app_cfg.get("auto_pause_on_hard_error", True)),
            transient_failure_threshold=int(app_cfg.get("auto_pause_transient_failures", 3)),
        )
        await db.commit()
        logger.info("[CLI] pause-errored complete: %s", report)
    await engine.dispose()


async def _purge_old_jobs(days: int) -> None:
    async with AsyncSessionLocal() as db:
        deleted = await purge_expired_jobs(db, retention_days=days)
        await db.commit()
        logger.info("[CLI] purge-old-jobs complete: deleted=%s (retention_days=%s)", deleted, days)
    await engine.dispose()


async def _remediate_sources(dry_run: bool, delete_defunct: bool, probe_ats: bool) -> None:
    from sqlalchemy import select

    from app.models.company import Company, CompanySource

    pre_discovered: dict[int, tuple[str, str, dict]] | None = None
    if probe_ats:
        async with AsyncSessionLocal() as db:
            targets = [
                (r[0], r[1], r[2])
                for r in (
                    await db.execute(
                        select(Company.id, Company.name, Company.careers_url)
                        .join(CompanySource, CompanySource.company_id == Company.id)
                        .where(
                            CompanySource.source_type == "generic_html",
                            CompanySource.last_error.is_not(None),
                            CompanySource.last_error != "",
                        )
                        .order_by(Company.id)
                    )
                ).all()
            ]
        logger.info(
            "[CLI] Probing public ATS APIs for %s failing generic_html sources...", len(targets)
        )
        pre_discovered = await probe_ats_for_targets(targets, concurrency=40)
        logger.info(
            "[CLI] Auto-discovered %s live public ATS boards for failing sources",
            len(pre_discovered),
        )

    async with AsyncSessionLocal() as db:
        report = await remediate_failing_sources(
            db,
            dry_run=dry_run,
            delete_defunct=delete_defunct,
            pre_discovered=pre_discovered,
        )
        if not dry_run:
            await db.commit()
        logger.info("[CLI] remediate-sources (dry_run=%s) complete: %s", dry_run, report)
    await engine.dispose()


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="AutoJobs v1 management CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    seed_cmd = sub.add_parser(
        "seed-admin", help="Create initial admin, settings, resume, and starter companies"
    )
    seed_cmd.add_argument("--username", default=settings.ADMIN_USERNAME)
    seed_cmd.add_argument("--password", default=settings.ADMIN_PASSWORD)
    seed_cmd.add_argument("--with-companies", action="store_true", default=True)
    seed_cmd.add_argument(
        "--reset-password",
        action="store_true",
        default=False,
        help="Reset the admin password hash to --password if the user already exists",
    )

    imp_cmd = sub.add_parser(
        "import-job-scraper",
        help="Import verified ATS companies + Fortune 1000 catalog from docs/job_scraper/jobs_history.db",
    )
    imp_cmd.add_argument("--sqlite", default=None, help="Path to jobs_history.db")
    imp_cmd.add_argument(
        "--verified-only",
        action="store_true",
        default=False,
        help="Only import live-verified active ATS companies",
    )

    act_cmd = sub.add_parser(
        "activate-all",
        help="Probe public ATS APIs for inactive companies and activate all of them cleanly",
    )
    act_cmd.add_argument(
        "--no-probe",
        action="store_true",
        default=False,
        help="Skip live ATS probing and activate immediately",
    )

    sub.add_parser(
        "pause-errored",
        help="Auto-pause active companies with permanent errors or >=3 transient failures",
    )

    purge_cmd = sub.add_parser(
        "purge-old-jobs",
        help="Delete jobs older than N days from PostgreSQL in safe batches",
    )
    purge_cmd.add_argument(
        "--days", type=int, default=30, help="Retention window in days (default: 30)"
    )

    rem_cmd = sub.add_parser(
        "remediate-sources",
        help="Migrate curated ATS sources, probe failing generic_html boards, disable/delete defunct domains, and auto-pause hard failures",
    )
    rem_cmd.add_argument(
        "--dry-run", action="store_true", default=False, help="Report actions without writing to DB"
    )
    rem_cmd.add_argument(
        "--delete-defunct",
        action="store_true",
        default=False,
        help="Delete confirmed acquired/defunct companies instead of disabling",
    )
    rem_cmd.add_argument(
        "--no-probe", action="store_true", default=False, help="Skip live public ATS probing"
    )

    args = parser.parse_args()
    if args.command == "seed-admin":
        if not args.password or len(args.password) < 8:
            raise SystemExit("ADMIN_PASSWORD must be provided and at least 8 characters long.")
        asyncio.run(
            _seed_all(
                args.username,
                args.password,
                args.with_companies,
                reset_password=args.reset_password,
            )
        )
    elif args.command == "import-job-scraper":
        asyncio.run(
            _import_job_scraper(
                args.sqlite,
                include_paused=not args.verified_only,
            )
        )
    elif args.command == "activate-all":
        asyncio.run(_activate_all(probe_ats=not args.no_probe))
    elif args.command == "pause-errored":
        asyncio.run(_pause_errored())
    elif args.command == "purge-old-jobs":
        asyncio.run(_purge_old_jobs(args.days))
    elif args.command == "remediate-sources":
        asyncio.run(
            _remediate_sources(
                dry_run=args.dry_run,
                delete_defunct=args.delete_defunct,
                probe_ats=not args.no_probe,
            )
        )


if __name__ == "__main__":
    main()
