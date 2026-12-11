# Error resolution & optimization — summary (Dec 2026)

This file is the **curated summary** of the local FE+BE performance and online-DB cutover work.  
For day-to-day agent instructions, use the playbooks below — do not treat old chat exports as the contract.

## Canonical instructions (use these)

| Doc | Use when |
| --- | --- |
| [docs/1/local-dev-performance-playbook.md](./1/local-dev-performance-playbook.md) | Slow GraphQL, pool exhaustion, list bandwidth, detail timeouts, regression checklist |
| [docs/1/local-against-online-db.md](./1/local-against-online-db.md) | Local API → EC2 Postgres/Redis **without** SSH tunnel |
| [docs/1/deployment.md](./1/deployment.md) | EC2 / Compose / SG |
| [docs/1/debugging.md](./1/debugging.md) | Crawler/worker ops failures |
| [AGENTS.md](../AGENTS.md) | Monorepo agent entry |

## Outcomes (kept in code)

1. **Direct online DB** — `backend/.env` points at EC2 IP `:5432` / Redis `:6379`. Tunnel scripts (`start-db-tunnel.bat`, `ENSURE_DB_TUNNEL`, `:15432`) removed.
2. **QueuePool for API, NullPool for Celery** — warm GraphQL stays in tens of ms; Celery does not pin pooled sockets.
3. **Session hygiene** — GraphQL context rolls back before pool checkin; `pool_reset_on_return=rollback`.
4. **Public cache** — `public_query_cache` (in-process TTL + single-flight) for home/hubs/feeds.
5. **List clamps + infinite scroll** — backend `limit` ≤ 100; FE notifications/colleges use offset paging.
6. **Detail page** — `notificationPage` uses `seo_slug` only; **no** `update_log ILIKE` seq-scan fallback.
7. **Tests** — `tests/test_database_pool_mode.py`, `tests/test_graphql_context_session.py`.

## Measured baselines (post-fix, direct DB)

| Call | Cold (approx.) | Warm (approx.) |
| --- | --- | --- |
| `homePage` | ~7s (WAN) | ~8ms |
| `notificationPage` | ~3s | ~11ms |
| `recentNotifications(limit:3)` | ~4–5s | faster when cached |

Exact numbers depend on network; warm hits must stay milliseconds if cache + QueuePool are intact.

## Agent workflow (small steps)

1. Orient with Graphify → env/ports/pool mode.
2. Fix connectivity before rewriting queries.
3. Prove with `/api/health` + GraphQL cold/warm + pool/session pytest.
4. Do not reintroduce NullPool-for-API, tunnels-by-default, fat list limits, or `update_log ILIKE`.
5. After confirmed fixes, strip `#region agent log` instrumentation; update playbooks if the contract changed.

## Do not regress

- Recreate SSH tunnel as the default local-dev path.
- Bind EC2 Postgres to `0.0.0.0` without an SG IP allowlist.
- Add `CAST(update_log AS TEXT) ILIKE` (or similar) on large tables.
- Force API `DB_USE_NULL_POOL=true` in normal local→online runs.
- Leave debug ingest / `debug-*.log` writers in production app paths.
