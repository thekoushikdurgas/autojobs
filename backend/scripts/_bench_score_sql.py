"""Profile score-list SQL with EXPLAIN."""
from __future__ import annotations

import asyncio
import time

from sqlalchemy import text

from app.database import AsyncSessionLocal


async def main() -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(text("select 1"))
        sql = """
        EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
        SELECT jp.id, jm.total_score
        FROM job_postings jp
        JOIN job_matches jm ON jm.job_posting_id = jp.id
        WHERE jm.resume_profile_id = (
          SELECT id FROM resume_profiles
          WHERE owner_id = 2 AND is_active = true
          ORDER BY version DESC LIMIT 1
        )
        ORDER BY jm.total_score DESC, jp.id DESC
        LIMIT 50
        """
        t0 = time.perf_counter()
        rows = (await db.execute(text(sql))).all()
        print({"explain_ms": round((time.perf_counter() - t0) * 1000)})
        for r in rows:
            print(r[0])


if __name__ == "__main__":
    asyncio.run(main())
