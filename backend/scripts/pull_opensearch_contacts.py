"""Resumable CLI script to pull OpenSearch contacts for all AutoJobs companies one by one.

Usage (from backend/):
  .venv/Scripts/python.exe scripts/pull_opensearch_contacts.py --owner-id 1
  .venv/Scripts/python.exe scripts/pull_opensearch_contacts.py --owner-id 1 --start-id 500 --concurrency 8 --batch-size 25
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import asc, select

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import settings  # noqa: E402
from app.database import AsyncSessionLocal, _use_null_pool  # noqa: E402
from app.models.auth import User  # noqa: E402
from app.models.company import Company  # noqa: E402
from app.outreach.opensearch_service import sync_tracked_company_contacts  # noqa: E402


DEFAULT_STATE_FILE = Path(__file__).with_suffix(".state.json")


def _load_state(path: Path) -> dict:
    if not path.exists():
        return {"completed": {}, "failed": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("completed", {})
            data.setdefault("failed", {})
            return data
    except Exception as exc:
        sys.stderr.write(f"WARNING: Could not read state file {path}: {exc}\n")
    return {"completed": {}, "failed": {}}


def _save_state(path: Path, state: dict) -> None:
    completed = state.get("completed", {})
    failed = state.get("failed", {})
    sorted_completed = dict(
        sorted(
            completed.items(),
            key=lambda item: (
                int(item[1].get("contacts_count", item[1].get("imported", 0) + item[1].get("skipped", 0)))
                if isinstance(item[1], dict)
                else 0,
                int(item[0]) if str(item[0]).isdigit() else 0,
            ),
        )
    )
    state["completed"] = sorted_completed
    total_imported = sum(int(v.get("imported", 0)) for v in sorted_completed.values() if isinstance(v, dict))
    total_skipped = sum(int(v.get("skipped", 0)) for v in sorted_completed.values() if isinstance(v, dict))
    state["summary"] = {
        "completed_companies": len(sorted_completed),
        "failed_companies": len(failed),
        "total_imported": total_imported,
        "total_skipped": total_skipped,
        "total_contacts": total_imported + total_skipped,
    }
    state["updated_at"] = datetime.now(timezone.utc).isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp_path.replace(path)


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

    state_path = Path(args.state_file)
    state = {"completed": {}, "failed": {}} if args.reset_state else _load_state(state_path)
    completed_map: dict = state["completed"]
    failed_map: dict = state["failed"]

    if not args.reset_state and completed_map:
        before = len(companies)
        companies = [(cid, cname) for cid, cname in companies if str(cid) not in completed_map]
        skipped_from_state = before - len(companies)
    else:
        skipped_from_state = 0

    total = len(companies)
    max_per_company = args.max_per_company if args.max_per_company > 0 else 10000
    concurrency = max(1, args.concurrency)
    if not _use_null_pool():
        max_db_conns = max(1, settings.DB_POOL_SIZE + settings.DB_MAX_OVERFLOW - 2)
        if concurrency > max_db_conns:
            sys.stdout.write(
                f"[OpenSearch Pull] Capping concurrency from {concurrency} to {max_db_conns} "
                f"(DB pool limit: size={settings.DB_POOL_SIZE} overflow={settings.DB_MAX_OVERFLOW})\n"
            )
            concurrency = max_db_conns
    batch_size = max(1, args.batch_size)
    sys.stdout.write(
        f"[OpenSearch Pull] owner_id={owner_id} companies={total} skipped_from_state={skipped_from_state} "
        f"max_per_company={max_per_company} concurrency={concurrency} batch_size={batch_size} "
        f"verified_only={not args.all_emails} state_file={state_path}\n"
    )

    total_imported = 0
    total_skipped = 0
    total_errors = 0
    sem = asyncio.Semaphore(concurrency)

    async def _process_one(idx: int, cid: int, cname: str) -> tuple[int, str, int, int, int, str | None]:
        if args.dry_run:
            sys.stdout.write(f"[{idx}/{total}] DRY-RUN company_id={cid} name={cname}\n")
            return cid, cname, 0, 0, 0, None
        async with sem:
            try:
                async with AsyncSessionLocal() as db:
                    try:
                        res = await sync_tracked_company_contacts(
                            db,
                            owner_id=owner_id,
                            company_ids=[cid],
                            include_all_companies=False,
                            max_per_company=max_per_company,
                            verified_email_only=not args.all_emails,
                        )
                        await db.commit()
                    except Exception:
                        await db.rollback()
                        raise
                imported = int(res.get("imported", 0))
                skipped = int(res.get("skipped", 0))
                sys.stdout.write(
                    f"[{idx}/{total}] id={cid} ({cname}): imported={imported} skipped={skipped}\n"
                )
                return cid, cname, imported, skipped, 0, None
            except Exception as exc:
                err_detail = f"{type(exc).__name__}: {exc}" if str(exc) else repr(exc)
                sys.stderr.write(f"[{idx}/{total}] id={cid} ({cname}): ERROR {err_detail}\n")
                return cid, cname, 0, 0, 1, err_detail

    for start in range(0, total, batch_size):
        chunk = companies[start : start + batch_size]
        results = await asyncio.gather(
            *(_process_one(start + offset + 1, cid, cname) for offset, (cid, cname) in enumerate(chunk))
        )
        for cid, cname, imp, skp, err, err_msg in results:
            total_imported += imp
            total_skipped += skp
            total_errors += err
            if not args.dry_run:
                key = str(cid)
                if err == 0:
                    completed_map[key] = {
                        "name": cname,
                        "imported": imp,
                        "skipped": skp,
                        "contacts_count": imp + skp,
                    }
                    failed_map.pop(key, None)
                else:
                    failed_map[key] = {"name": cname, "error": err_msg or "unknown error"}
        if not args.dry_run:
            _save_state(state_path, state)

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
    parser.add_argument("--state-file", default=str(DEFAULT_STATE_FILE), help="Path to JSON state file for resuming across runs.")
    parser.add_argument("--reset-state", action="store_true", help="Ignore existing state file and start fresh.")
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
