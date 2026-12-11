"""Resumable CLI to pull RevAuto contacts for Autojobs companies (hybrid reveal/export).

Usage (from backend/):
  .venv/Scripts/python.exe scripts/pull_revauto_contacts.py --owner-id 1 --dry-run
  .venv/Scripts/python.exe scripts/pull_revauto_contacts.py --owner-id 1 --max-charge-per-company 25
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("DB_USE_NULL_POOL", "true")

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import asc, select  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import AsyncSessionLocal  # noqa: E402
# Import app.models.* before app.mail.models to avoid circular import via models.__init__.
from app.models.auth import User  # noqa: E402
from app.models.company import Company  # noqa: E402
from app.mail.models import CompanyDomain  # noqa: E402
from app.outreach.revauto_service import (  # noqa: E402
    DEFAULT_MAX_CHARGE_PER_COMPANY,
    DEFAULT_REVEAL_THRESHOLD,
    RevAutoError,
    is_revauto_configured,
    sync_tracked_company_contacts_revauto,
)

DEFAULT_STATE_FILE = Path(__file__).with_suffix(".state.json")

_TRANSIENT_MARKERS = (
    "timeout",
    "queuepool",
    "connection is closed",
    "connection was closed",
    "not yet accepting connections",
    "idle-in-transaction",
    "pendingrollback",
    "server closed the connection",
    "cannot switch to state",
    "rate_limited",
)


def _load_state(path: Path) -> dict:
    if not path.exists():
        return {"completed": {}, "failed": {}}
    try:
        import json

        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("completed", {})
            data.setdefault("failed", {})
            return data
    except Exception as exc:
        sys.stderr.write(f"WARNING: Could not read state file {path}: {exc}\n")
    return {"completed": {}, "failed": {}}


def _save_state(path: Path, state: dict) -> None:
    import json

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


def _is_transient(exc: BaseException) -> bool:
    msg = f"{type(exc).__name__}: {exc}".lower()
    # Never treat credit / auth / validation as transient.
    if any(
        marker in msg
        for marker in (
            "quota_exceeded",
            "fair_use_limit",
            "integration_budget_exceeded",
            "creditceiling",
            "quotedcredits",
            "availablecredits",
            "job_unavailable",
            "invalid_audience",
            "invalid_api_key",
            "missing_api_key",
            "insufficient_scope",
            "http 400",
            "http 401",
            "http 403",
            "http 422",
        )
    ):
        return False
    return any(marker in msg for marker in _TRANSIENT_MARKERS)


def _cap_concurrency(requested: int) -> int:
    """Paid RevAuto paths stay low-concurrency by default."""
    requested = max(1, requested)
    hard_cap = max(1, min(4, int(settings.DB_POOL_SIZE or 10)))
    if requested > hard_cap:
        sys.stdout.write(
            f"[RevAuto Pull] Capping concurrency from {requested} to {hard_cap} "
            f"(safe CLI limit; DB_POOL_SIZE={settings.DB_POOL_SIZE})\n"
        )
        return hard_cap
    return requested


async def _sync_with_retries(
    *,
    owner_id: int,
    company_id: int,
    max_per_company: int,
    reveal_threshold: int,
    max_charge_per_company: int,
    verified_email_only: bool,
    require_domain: bool,
    allow_partial_export: bool,
    dry_run: bool,
    max_attempts: int = 3,
) -> dict:
    last_exc: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            async with AsyncSessionLocal() as db:
                res = await sync_tracked_company_contacts_revauto(
                    db,
                    owner_id=owner_id,
                    company_ids=[company_id],
                    include_all_companies=False,
                    max_per_company=max_per_company,
                    reveal_threshold=reveal_threshold,
                    max_charge_per_company=max_charge_per_company,
                    verified_email_only=verified_email_only,
                    require_domain=require_domain,
                    allow_partial_export=allow_partial_export,
                    dry_run=dry_run,
                )
                await db.commit()
                return res
        except Exception as exc:
            last_exc = exc
            # Paid / credit failures must not be blindly retried.
            if isinstance(exc, RevAutoError) and not _is_transient(exc):
                raise
            if not _is_transient(exc) or attempt >= max_attempts:
                raise
            delay = min(30.0, 1.5**attempt)
            sys.stderr.write(
                f"[RevAuto Pull] retry {attempt}/{max_attempts} company_id={company_id} "
                f"after {type(exc).__name__}: {exc} (sleep {delay:.1f}s)\n"
            )
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc


async def _run(args: argparse.Namespace) -> int:
    if not is_revauto_configured():
        sys.stderr.write(
            "ERROR: REVAUTO_API_KEY is not set. Configure it in the environment "
            "(required even for --dry-run search/count).\n"
        )
        return 1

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
        companies = list((await db.execute(stmt)).all())

        if args.require_domain and companies:
            ids = [int(cid) for cid, _ in companies]
            domained = set(
                (
                    await db.execute(
                        select(CompanyDomain.company_id).where(
                            CompanyDomain.company_id.in_(ids),
                            CompanyDomain.is_active.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
            companies = [(cid, cname) for cid, cname in companies if int(cid) in {int(x) for x in domained}]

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
    concurrency = _cap_concurrency(args.concurrency)
    batch_size = max(1, args.batch_size)
    sys.stdout.write(
        f"[RevAuto Pull] owner_id={owner_id} companies={total} skipped_from_state={skipped_from_state} "
        f"max_per_company={max_per_company} reveal_threshold={args.reveal_threshold} "
        f"max_charge_per_company={args.max_charge_per_company} concurrency={concurrency} "
        f"batch_size={batch_size} verified_only={not args.all_emails} "
        f"require_domain={args.require_domain} dry_run={args.dry_run} state_file={state_path}\n"
    )

    total_imported = 0
    total_skipped = 0
    total_errors = 0
    sem = asyncio.Semaphore(concurrency)

    async def _process_one(idx: int, cid: int, cname: str) -> tuple[int, str, int, int, int, str | None, str | None]:
        async with sem:
            try:
                res = await _sync_with_retries(
                    owner_id=owner_id,
                    company_id=cid,
                    max_per_company=max_per_company,
                    reveal_threshold=args.reveal_threshold,
                    max_charge_per_company=args.max_charge_per_company,
                    verified_email_only=not args.all_emails,
                    require_domain=args.require_domain,
                    allow_partial_export=args.allow_partial_export,
                    dry_run=args.dry_run,
                )
                imported = int(res.get("imported", 0))
                skipped = int(res.get("skipped", 0))
                path = None
                details = res.get("details") or []
                if details and isinstance(details[0], dict):
                    path = details[0].get("path")
                sys.stdout.write(
                    f"[{idx}/{total}] id={cid} ({cname}): path={path or '-'} "
                    f"imported={imported} skipped={skipped}\n"
                )
                return cid, cname, imported, skipped, 0, None, path
            except Exception as exc:
                err_detail = f"{type(exc).__name__}: {exc}" if str(exc) else repr(exc)
                sys.stderr.write(f"[{idx}/{total}] id={cid} ({cname}): ERROR {err_detail}\n")
                return cid, cname, 0, 0, 1, err_detail, None

    for start in range(0, total, batch_size):
        chunk = companies[start : start + batch_size]
        results = await asyncio.gather(
            *(_process_one(start + offset + 1, cid, cname) for offset, (cid, cname) in enumerate(chunk))
        )
        for cid, cname, imp, skp, err, err_msg, path in results:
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
                        "path": path,
                    }
                    failed_map.pop(key, None)
                else:
                    failed_map[key] = {"name": cname, "error": err_msg or "unknown error"}
        if not args.dry_run:
            _save_state(state_path, state)

    sys.stdout.write(
        f"[RevAuto Pull] Done. imported={total_imported} skipped={total_skipped} errors={total_errors}\n"
    )
    return 0 if total_errors == 0 else 2


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pull RevAuto contacts for Autojobs companies (hybrid reveal/export)."
    )
    parser.add_argument("--owner-id", type=int, default=None, help="User ID that owns imported contacts.")
    parser.add_argument("--start-id", type=int, default=1, help="Resume from this company ID (inclusive).")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of companies to process.")
    parser.add_argument(
        "--max-per-company",
        type=int,
        default=0,
        help="Max contacts to import per company (0 = all found, up to 10000).",
    )
    parser.add_argument(
        "--reveal-threshold",
        type=int,
        default=DEFAULT_REVEAL_THRESHOLD,
        help="Use reveal path when exact total <= this value (else export).",
    )
    parser.add_argument(
        "--max-charge-per-company",
        type=int,
        default=DEFAULT_MAX_CHARGE_PER_COMPANY,
        help="Hard credit ceiling per company for reveal/export confirm.",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="Companies to sync concurrently (capped; default 1 for paid safety).",
    )
    parser.add_argument("--batch-size", type=int, default=10, help="Batch size for parallel execution.")
    parser.add_argument("--all-emails", action="store_true", help="Include non-verified email tiers when present.")
    parser.add_argument("--require-domain", action="store_true", help="Skip companies without an active CompanyDomain.")
    parser.add_argument(
        "--allow-partial-export",
        action="store_true",
        help="Allow paid path when RevAuto totalIsExact is still false.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Search/count only; no reveal/export/import.")
    parser.add_argument("--state-file", default=str(DEFAULT_STATE_FILE), help="JSON state file for resume.")
    parser.add_argument("--reset-state", action="store_true", help="Ignore existing state and start fresh.")
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
