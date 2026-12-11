"""Resumable CLI to pull AI Ark contacts for Autojobs companies (preview + export/single).

Usage (from backend/):
  .venv/Scripts/python.exe scripts/pull_ai_ark_contacts.py --owner-id 1 --dry-run
  .venv/Scripts/python.exe scripts/pull_ai_ark_contacts.py --owner-id 1 --max-per-company 5 --max-credits-per-company 20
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
from app.outreach.ai_ark_service import (  # noqa: E402
    DEFAULT_MAX_CREDITS_PER_COMPANY,
    DEFAULT_MAX_PER_COMPANY,
    DEFAULT_REVEAL_THRESHOLD,
    AiArkError,
    get_ai_ark_api_keys,
    is_ai_ark_configured,
    mask_ai_ark_key,
    select_api_key_with_credits,
    sync_tracked_company_contacts_ai_ark,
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
    "http 409",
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
    if any(
        marker in msg
        for marker in (
            "creditceiling",
            "not enough credits",
            "http 402",
            "http 400",
            "http 401",
            "http 403",
            "http 422",
            "invalid_api_key",
            "missing",
            "webhook_url",
        )
    ):
        return False
    return any(marker in msg for marker in _TRANSIENT_MARKERS)


def _cap_concurrency(requested: int) -> int:
    requested = max(1, requested)
    hard_cap = max(1, min(4, int(settings.DB_POOL_SIZE or 10)))
    if requested > hard_cap:
        sys.stdout.write(
            f"[AI Ark Pull] Capping concurrency from {requested} to {hard_cap} "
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
    max_credits_per_company: float,
    require_domain: bool,
    dry_run: bool,
    max_attempts: int = 3,
) -> dict:
    last_exc: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            async with AsyncSessionLocal() as db:
                res = await sync_tracked_company_contacts_ai_ark(
                    db,
                    owner_id=owner_id,
                    company_ids=[company_id],
                    include_all_companies=False,
                    max_per_company=max_per_company,
                    reveal_threshold=reveal_threshold,
                    max_credits_per_company=max_credits_per_company,
                    require_domain=require_domain,
                    dry_run=dry_run,
                )
                await db.commit()
                return res
        except Exception as exc:
            last_exc = exc
            if isinstance(exc, AiArkError) and not _is_transient(exc):
                raise
            if not _is_transient(exc) or attempt >= max_attempts:
                raise
            delay = min(30.0, 1.5**attempt)
            sys.stderr.write(
                f"[AI Ark Pull] retry {attempt}/{max_attempts} company_id={company_id} "
                f"after {type(exc).__name__}: {exc} (sleep {delay:.1f}s)\n"
            )
            await asyncio.sleep(delay)
    assert last_exc is not None
    raise last_exc


async def _run(args: argparse.Namespace) -> int:
    if not is_ai_ark_configured():
        sys.stderr.write(
            "ERROR: No AI Ark API key configured.\n"
            "Set one of:\n"
            "  AI_ARK_API_KEY=your_key\n"
            "  AI_ARK_API_KEYS=key1,key2,key3\n"
            "  AI_ARK_API_KEY_2=... / AI_ARK_API_KEY_3=... (optional extras)\n"
        )
        return 1

    keys = get_ai_ark_api_keys()
    try:
        active_key, credits, probe_rows = await select_api_key_with_credits(min_credits=2.0)
    except AiArkError as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 1
    sys.stdout.write(
        f"[AI Ark Pull] keys={len(keys)} active={mask_ai_ark_key(active_key)} "
        f"credits={credits if credits is not None else '?'} "
        f"probed={[{'key': r['key'], 'credits': r['credits']} for r in probe_rows]}\n"
    )
    if credits is not None and credits < 2 and not args.dry_run:
        sys.stderr.write(
            f"ERROR: Active AI Ark key has credits={credits} (need ≥2). "
            f"Top up or add another key via AI_ARK_API_KEYS / AI_ARK_API_KEY_2.\n"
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
    max_per_company = args.max_per_company if args.max_per_company > 0 else DEFAULT_MAX_PER_COMPANY
    concurrency = _cap_concurrency(args.concurrency)
    batch_size = max(1, args.batch_size)
    if args.max_per_company <= 0:
        sys.stdout.write(
            f"[AI Ark Pull] Using default max_per_company={max_per_company} "
            f"(pass --max-per-company to override; large values burn credits fast).\n"
        )
    sys.stdout.write(
        f"[AI Ark Pull] owner_id={owner_id} companies={total} skipped_from_state={skipped_from_state} "
        f"max_per_company={max_per_company} reveal_threshold={args.reveal_threshold} "
        f"max_credits_per_company={args.max_credits_per_company} concurrency={concurrency} "
        f"batch_size={batch_size} require_domain={args.require_domain} "
        f"dry_run={args.dry_run} state_file={state_path}\n"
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
                    max_credits_per_company=args.max_credits_per_company,
                    require_domain=args.require_domain,
                    dry_run=args.dry_run,
                )
                imported = int(res.get("imported", 0))
                skipped = int(res.get("skipped", 0))
                path = None
                preview_total = None
                details = res.get("details") or []
                if details and isinstance(details[0], dict):
                    path = details[0].get("path")
                    if details[0].get("total") is not None:
                        preview_total = details[0].get("total")
                extra = f" preview_total={preview_total}" if preview_total is not None else ""
                if args.dry_run:
                    extra += " (dry-run: no export/import)"
                sys.stdout.write(
                    f"[{idx}/{total}] id={cid} ({cname}): path={path or '-'} "
                    f"imported={imported} skipped={skipped}{extra}\n"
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
        f"[AI Ark Pull] Done. imported={total_imported} skipped={total_skipped} errors={total_errors}\n"
    )
    return 0 if total_errors == 0 else 2


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pull AI Ark contacts for Autojobs companies (preview + export/single)."
    )
    parser.add_argument("--owner-id", type=int, default=None, help="User ID that owns imported contacts.")
    parser.add_argument("--start-id", type=int, default=1, help="Resume from this company ID (inclusive).")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of companies to process.")
    parser.add_argument(
        "--max-per-company",
        type=int,
        default=0,
        help=f"Max contacts to import per company (0 = default {DEFAULT_MAX_PER_COMPANY}; also capped by --max-credits-per-company).",
    )
    parser.add_argument(
        "--reveal-threshold",
        type=int,
        default=DEFAULT_REVEAL_THRESHOLD,
        help="Compatibility flag; enrichment always uses export/single after preview.",
    )
    parser.add_argument(
        "--max-credits-per-company",
        type=float,
        default=DEFAULT_MAX_CREDITS_PER_COMPANY,
        help="Hard estimated-credit ceiling per company.",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="Companies to sync concurrently (capped; default 1 for paid safety).",
    )
    parser.add_argument("--batch-size", type=int, default=10, help="Batch size for parallel execution.")
    parser.add_argument(
        "--all-emails",
        action="store_true",
        help="Reserved for compatibility; AI Ark returns BounceBan-verified emails.",
    )
    parser.add_argument("--require-domain", action="store_true", help="Skip companies without an active CompanyDomain.")
    parser.add_argument("--dry-run", action="store_true", help="Preview/count only; no export/single/import.")
    parser.add_argument("--state-file", default=str(DEFAULT_STATE_FILE), help="JSON state file for resume.")
    parser.add_argument("--reset-state", action="store_true", help="Ignore existing state and start fresh.")
    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
