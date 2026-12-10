"""Resumable CLI script to pull OpenSearch contacts for all AutoJobs companies one by one.

Usage (from backend/):
  .venv/Scripts/python.exe scripts/pull_opensearch_contacts.py --owner-id 1
  .venv/Scripts/python.exe scripts/pull_opensearch_contacts.py --owner-id 1 --start-id 500 --concurrency 8 --batch-size 25
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import asc, select

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import AsyncSessionLocal  # noqa: E402
from app.models.auth import User  # noqa: E402
from app.models.company import Company  # noqa: E402
from app.outreach.opensearch_service import sync_tracked_company_contacts  # noqa: E402


async def _run(args: argparse.Namespace) -> int:
    async with AsyncSessionLocal() as db:
        owner_id = args.owner_id
        if owner_id is None:
            owner_id = (
                await db.execute(select(User.id).where(User.is_active.is_(True)).order_by(asc(User.id)).limit(1))
            ).scalar_one_or_none()
        if owner_id is None:
            sys.stderr.write("ERROR: No active user found. Pass --owner-id explicitly.\n")
            return 1

        stmt = select(Company.id, Company.name).where(Company.id >= args.start_id).order_by(asc(Company.id))
        if args.limit is not None:
            stmt = stmt.limit(args.limit)
        companies = (await db.execute(stmt)).all()

    total = len(companies)
    max_per_company = args.max_per_company if args.max_per_company > 0 else 10000
    concurrency = max(1, args.concurrency)
    batch_size = max(1, args.batch_size)
    sys.stdout.write(
        f"[OpenSearch Pull] owner_id={owner_id} companies={total} max_per_company={max_per_company} "
        f"concurrency={concurrency} batch_size={batch_size} verified_only={not args.all_emails}\n"
    )

    total_imported = 0
    total_skipped = 0
    total_errors = 0
    sem = asyncio.Semaphore(concurrency)

    async def _process_one(idx: int, cid: int, cname: str) -> tuple[int, int, int]:
        if args.dry_run:
            sys.stdout.write(f"[{idx}/{total}] DRY-RUN company_id={cid} name={cname}\n")
            return 0, 0, 0
        async with sem:
            try:
                async with AsyncSessionLocal() as db:
                    res = await sync_tracked_company_contacts(
                        db,
                        owner_id=owner_id,
                        company_ids=[cid],
                        include_all_companies=False,
                        max_per_company=max_per_company,
                        verified_email_only=not args.all_emails,
                    )
                    await db.commit()
                imported = int(res.get("imported", 0))
                skipped = int(res.get("skipped", 0))
                sys.stdout.write(
                    f"[{idx}/{total}] id={cid} ({cname}): imported={imported} skipped={skipped}\n"
                )
                return imported, skipped, 0
            except Exception as exc:
                sys.stderr.write(f"[{idx}/{total}] id={cid} ({cname}): ERROR {exc}\n")
                return 0, 0, 1

    for start in range(0, total, batch_size):
        chunk = companies[start : start + batch_size]
        results = await asyncio.gather(
            *(_process_one(start + offset + 1, cid, cname) for offset, (cid, cname) in enumerate(chunk))
        )
        for imp, skp, err in results:
            total_imported += imp
            total_skipped += skp
            total_errors += err

    sys.stdout.write(
        f"[OpenSearch Pull] Done. imported={total_imported} skipped={total_skipped} errors={total_errors}\n"
    )
    return 0 if total_errors == 0 else 2


def main() -> int:
    parser = argparse.ArgumentParser(description="Pull OpenSearch contacts for all AutoJobs companies one by one.")
    parser.add_argument("--owner-id", type=int, default=None, help="User ID that owns the imported contacts (defaults to first active user).")
    parser.add_argument("--start-id", type=int, default=1, help="Resume from this company ID (inclusive).")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of companies to process.")
    parser.add_argument("--max-per-company", type=int, default=0, help="Max contacts to import per company (0 = all found, up to 10000).")
    parser.add_argument("--concurrency", type=int, default=6, help="Number of companies to sync concurrently.")
    parser.add_argument("--batch-size", type=int, default=25, help="Batch size for parallel execution.")
    parser.add_argument("--all-emails", action="store_true", help="Include unverified emails as well.")
    parser.add_argument("--dry-run", action="store_true", help="List companies without calling OpenSearch.")
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
