"""Benchmark job matching: DB scale + CPU hot path."""
from __future__ import annotations

import asyncio
import json
import time

import httpx
from sqlalchemy import text

from app.database import AsyncSessionLocal
from app.services.auth_service import create_access_token
from app.services.matching_service import (
    calculate_match_score_prepared,
    prepare_resume,
)


async def main() -> None:
    async with AsyncSessionLocal() as db:
        open_n = int(
            (await db.execute(text("SELECT count(*) FROM job_postings WHERE status = 'open'"))).scalar()
            or 0
        )
        elig = int(
            (
                await db.execute(
                    text(
                        "SELECT count(*) FROM job_postings "
                        "WHERE status = 'open' AND location_eligibility = 'eligible'"
                    )
                )
            ).scalar()
            or 0
        )
        avg_desc = float(
            (
                await db.execute(
                    text(
                        "SELECT coalesce(avg(length(description)), 0) FROM job_postings "
                        "WHERE status = 'open' AND location_eligibility = 'eligible'"
                    )
                )
            ).scalar()
            or 0
        )
        p95 = float(
            (
                await db.execute(
                    text(
                        "SELECT coalesce(percentile_cont(0.95) WITHIN GROUP (ORDER BY length(description)), 0) "
                        "FROM job_postings WHERE status = 'open' AND location_eligibility = 'eligible'"
                    )
                )
            ).scalar()
            or 0
        )
        print(
            json.dumps(
                {
                    "open": open_n,
                    "eligible": elig,
                    "avg_desc_len": round(avg_desc, 1),
                    "p95_desc_len": round(p95, 1),
                }
            )
        )

    skills = ["Python", "FastAPI", "Go", "PostgreSQL", "Docker", "Kubernetes", "AWS", "Redis"]
    prep = prepare_resume(
        skills=skills,
        responsibilities=["Built APIs in Python and Go on Kubernetes"],
        target_titles=["Backend Engineer"],
        years_of_experience=4.0,
        raw_text="x" * 2000,
    )
    jd = (
        "Required skills: Python, Go, Kubernetes, AWS, PostgreSQL, Redis, Kafka. "
        + ("We build scalable systems and microservices. " * 40)
    )
    n = 500
    t0 = time.perf_counter()
    for i in range(n):
        calculate_match_score_prepared(
            job_title=f"Backend Engineer {i}",
            job_description=jd,
            job_required_skills=["Go", "Python", "Kafka"],
            job_preferred_skills=["GraphQL"],
            job_min_years=3.0,
            job_max_years=7.0,
            prepared_resume=prep,
        )
    ms = (time.perf_counter() - t0) * 1000
    print(json.dumps({"bench_n": n, "total_ms": round(ms, 1), "per_job_ms": round(ms / n, 3)}))

    token = create_access_token(2, "koushikchandrasaha558", "admin")
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=120.0, headers=headers) as c:
        for label, params in (
            ("score_cold", {"limit": 50, "sort_by": "score", "offset": 7}),
            ("score_warm_cache", {"limit": 50, "sort_by": "score", "offset": 7}),
            ("score_no_total", {"limit": 50, "sort_by": "score", "offset": 57, "include_total": "false"}),
            ("first_seen", {"limit": 50, "sort_by": "first_seen_at", "offset": 3}),
        ):
            t0 = time.perf_counter()
            r = await c.get("/api/v1/jobs", params=params)
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            items = body.get("items") if isinstance(body, dict) else body
            print(
                json.dumps(
                    {
                        "label": label,
                        "status": r.status_code,
                        "ms": round((time.perf_counter() - t0) * 1000),
                        "total": body.get("total") if isinstance(body, dict) else None,
                        "items": len(items) if isinstance(items, list) else None,
                    }
                )
            )


if __name__ == "__main__":
    asyncio.run(main())
