# Probe admin page timings
_Exported on 12/10/2026 at 18:36:32 GMT+5:30 from Grok Build (3.33.38)_

---

**User**

You are exploring the FormsADDA monorepo at e:\ayan\contact360\formsadda.com\coleage_notification.

MANDATORY: Before Read/Grep/Glob for code exploration, run graphify first:
- graphify query "..." --graph frontend/graphify-out/graph.json or backend/graphify-out/graph.json

Task: Measure cold/warm load times for private/admin pages and identify which GraphQL ops each fires.

1. Confirm http://127.0.0.1:3000 and http://127.0.0.1:8000/api/health are up.
2. Time HTTP GET (Invoke-WebRequest) for these FE routes (TimeoutSec 120): /admin, /admin/organisations, /admin/crawler, /admin/notifications, /admin/tasks, /admin/settings, /admin/hubs, /admin/pipeline, /admin/users, /admin/kpis — report status + ms for each (cold once is enough if sequential).
3. From frontend/src/app/admin/, list for each main page the GraphQL documents used (useQuery/useLazyQuery) and fetchPolicy/pollInterval.
4. Check whether backend dashboard_stats / crawler_stats / organisations use public_query_cache.get_or_set (queries/__init__.py).
5. Return a compact table: route | ms | queries | cached_on_BE?

Do not modify code. Return facts only.

---

**Grok Build**

Measuring admin page load times and mapping GraphQL operations. Starting health checks and graphify queries.




Running a second pass to capture warm load times after the initial sequential run.


## Health

| Endpoint | Result |
|----------|--------|
| `http://127.0.0.1:3000` | **200** |
| `http://127.0.0.1:8000/api/health` | **200** — `{"status":"ok","service":"FormsADDA Notification Platform",...}` |

**Note:** `Invoke-WebRequest` times are **Next.js HTML document** only. GraphQL runs **client-side** after hydration (no auth token in these requests).

---

## HTTP GET timings (sequential pass 1 ≈ cold → warm dev; pass 2 warm)

| Route | Cold ms | Warm ms | Status |
|-------|--------:|--------:|--------|
| `/admin` | 860 | 462 | 200 |
| `/admin/organisations` | 530 | 251 | 200 |
| `/admin/crawler` | 377 | 368 | 200 |
| `/admin/notifications` | 474 | 291 | 200 |
| `/admin/tasks` | 314 | 352 | 200 |
| `/admin/settings` | 383 | 413 | 200 |
| `/admin/hubs` | 526 | 278 | 200 |
| `/admin/pipeline` | 432 | 538 | 200 |
| `/admin/users` | 263 | 375 | 200 |
| `/admin/kpis` | 273 | 575 | 200 |

---

## GraphQL per main admin page (`frontend/src/app/admin/`)

**Apollo defaults** where omitted: `fetchPolicy` = client default (`cache-first`); no `pollInterval`.

| Page file | `useQuery` / `useLazyQuery` | `fetchPolicy` | `pollInterval` |
|-----------|------------------------------|---------------|----------------|
| `page.tsx` → `AdminDashboardClient.tsx` | `GET_DASHBOARD_STATS`, `GET_ORGANISATIONS`, `GET_RECENT_NOTIFICATIONS`, `GET_CRAWLER_STATS`, `GET_CTA_SUMMARY` | (default) all | `30000` on dashboard + crawler stats only |
| `organisations/OrganisationsClient.tsx` | `GET_ORGANISATIONS` | `cache-and-network` | — |
| `crawler/CrawlerClient.tsx` | `GET_CRAWL_LOGS`, `GET_ORGANISATIONS` | `cache-and-network` on logs; (default) on orgs | logs: `10000` when visible & polling on (user-tunable) |
| `notifications/page.tsx` → `@/components/admin/notifications/AdminNotificationsClient.tsx` | `GET_PENDING_APPROVAL_COUNT`, `GET_NOTIFICATION_DELETE_SUMMARY`, `GET_NOTIFICATIONS` | (default); delete summary has `errorPolicy: "ignore"` | — |
| | Lazy (not on initial load): `GET_PENDING_APPROVAL_IDS`, `GET_ALL_NOTIFICATION_IDS` | `network-only` | — |
| `tasks/page.tsx` | `GET_SCHEDULED_TASKS`, `GET_CRAWLER_STATS` | `cache-and-network` on tasks; (default) on crawler stats | crawler stats: `30000` when visible |
| `settings/SettingsClient.tsx` | `GET_SETTINGS` | (default) | — |
| `hubs/page.tsx` | `GET_HUB_HEALTH`, `GET_HUBS` | `cache-and-network` both | — |
| `pipeline/PipelineClient.tsx` | `GET_PIPELINE_KPIS`; lazy `GET_PIPELINE_TRACES` | (default) KPIs; lazy `network-only` | KPIs: `30000` when visible |
| `users/UsersClient.tsx` | `GET_USERS` | `cache-and-network` | — |
| `kpis/PlatformKpiClient.tsx` | `GET_PLATFORM_KPIS` | (default) | `KPI_POLL_INTERVAL_MS` (30000) when visible |

---

## Backend `public_query_cache` (requested fields)

| Resolver | `get_or_set`? | Other cache |
|----------|-------------|-------------|
| **`dashboard_stats`** | **No** — direct `stats_service.get_dashboard_stats(db)` | — |
| **`crawler_stats`** | **No** — inline SQL aggregates | — |
| **`organisations`** (`_resolve_organisations`) | **No** | **`public_query_cache.get` + `set`** (`TTL_METADATA`) when no search text |

Related ops on these pages that **do** use `get_or_set`: `recent_notifications`, `hubs` (and `notifications` list only for published + no search, via `get_or_set` on miss path).

---

## Compact table (route | cold ms | client queries on load | BE `public_query_cache` for those fields)

| Route | ms (cold) | Queries on load | Cached on BE? |
|-------|----------:|-----------------|---------------|
| `/admin` | 860 | DashboardStats, Organisations, RecentNotifications, CrawlerStats, CtaSummary | RecentNotifications: **get_or_set**; Organisations: **get/set** (not get_or_set); DashboardStats, CrawlerStats, CtaSummary: **no** |
| `/admin/organisations` | 530 | Organisations | **get/set** if no search |
| `/admin/crawler` | 377 | CrawlLogs, Organisations | **no** / **get/set** for org list |
| `/admin/notifications` | 474 | PendingApprovalCount, NotificationDeleteSummary, Notifications | **no** (admin filters; not published-only cache path) |
| `/admin/tasks` | 314 | ScheduledTasks, CrawlerStats | **no** |
| `/admin/settings` | 383 | Settings | **no** |
| `/admin/hubs` | 526 | HubHealth, Hubs | Hubs: **get_or_set**; HubHealth: **no** |
| `/admin/pipeline` | 432 | PipelineKpis | **no** |
| `/admin/users` | 263 | Users | **no** |
| `/admin/kpis` | 273 | PlatformKpis | **no** |

