# Map admin page GraphQL ops
_Exported on 12/10/2026 at 20:58:07 GMT+5:30 from Grok Build (3.33.38)_

---

**User**

Workspace: e:\ayan\contact360\formsadda.com\coleage_notification

Before exploring run: graphify query "admin pages clients GraphQL" --graph frontend/graphify-out/graph.json

For EVERY file under frontend/src/app/admin/**/page.tsx, list:
1. route path
2. the main client/component it imports (from @/components/...)
3. GraphQL documents used (GET_* / *_MUTATION) either in the page or in that primary client component (one level deep is enough; two if the client only re-exports)

Also list REST calls if any (fetch to /api/...).

Return a compact markdown table or bullet list sorted by route. Be accurate from source — do not invent ops.

Include graphify rule compliance note briefly.

---

**Grok Build**

Running graphify, then auditing each admin `page.tsx` for routes, components, and GraphQL/REST usage.




**Graphify:** Ran `graphify query "admin pages clients GraphQL" --graph frontend/graphify-out/graph.json` before Read/Grep. Subgraph was **truncated** (65/135 nodes); details below are from source files.

| Route | Primary shell | Main `@/components/…` | GraphQL (`GET_*` / `*_MUTATION`) | REST (`/api/…`) |
| --- | --- | --- | --- | --- |
| `/admin` | `AdminDashboardClient` (local) | *(UI shells only — `OverviewCard`, `DataGrid`, …)* | `GET_DASHBOARD_STATS`, `GET_ORGANISATIONS`, `GET_RECENT_NOTIFICATIONS`, `GET_CRAWLER_STATS`, `GET_CTA_SUMMARY`, `TRIGGER_CRAWL_MUTATION` | — |
| `/admin/business-kpis` | `BusinessKpiClient` (local) | `admin/kpi/KpiPageShell` | `GET_BUSINESS_KPIS` | — |
| `/admin/changes` | `ChangeDashboardClient` (local) | `ui/PortalListLayout` | — | `GET /api/v1/changes/dashboard`, `POST /api/v1/changes/resolve-conflict` |
| `/admin/crawler` | `CrawlerClient` (local) | `admin/OrganisationDiscoverPanel` (dynamic) | `GET_CRAWL_LOGS`, `GET_ORGANISATIONS`, `TRIGGER_CRAWL_MUTATION`, `STOP_ALL_TASKS_AND_RESET_WORKERS_MUTATION`; panel: `DISCOVER_CRAWL_URL_MUTATION`, `RUN_DEEP_CRAWL_MUTATION` | — |
| `/admin/docker-logs` | redirect | → `/admin/docker_logs` | — | — |
| `/admin/docker_logs` | — | `admin/DockerLogsClient` | — | `GET /api/docker/containers`, `GET /api/docker/logs/{container}`, `EventSource /api/docker/logs/{container}/stream` |
| `/admin/editorial-kpis` | `EditorialKpiClient` (local) | `admin/kpi/KpiPageShell` | `GET_EDITORIAL_KPIS` | — |
| `/admin/hubs` | *(inline `"use client"` page)* | `admin/hubs/SeedHubsPanel`, `RolloverHubPanel`, `HubDetailPanel` (dynamic) | Page: `GET_HUB_HEALTH`, `GET_HUBS`; panels: `SEED_HUBS_MUTATION`, `ROLLOVER_HUB_MUTATION`, `GET_HUB_NOTIFICATIONS` | — |
| `/admin/intelligence` | `IntelligenceClient` (local) | *(UI shells)* | `GET_INTELLIGENCE_STATS`, `GET_NEWS_CLAIMS`, `BACKFILL_NOTIFICATION_INTELLIGENCE_MUTATION`, `RUN_NEWS_VERIFICATION_MUTATION` | — |
| `/admin/kpis` | `PlatformKpiClient` (local) | `admin/kpi/KpiPageShell` | `GET_PLATFORM_KPIS` | — |
| `/admin/moderation` | redirect | → `/admin/notifications?status=pending_review` | — | — |
| `/admin/notifications` | — | `admin/notifications/AdminNotificationsClient` | `GET_PENDING_APPROVAL_COUNT`, `GET_NOTIFICATION_DELETE_SUMMARY`, `GET_NOTIFICATIONS`, `GET_PENDING_APPROVAL_IDS`, `GET_ALL_NOTIFICATION_IDS`, `PUBLISH_NOTIFICATION_MUTATION`, `APPROVE_NOTIFICATIONS_BATCH_MUTATION`, `DELETE_NOTIFICATIONS_BATCH_MUTATION`, `REJECT_NOTIFICATION_MUTATION`, `BULK_REGENERATE_CONTENT_MUTATION`, `REGENERATE_ALL_PENDING_CONTENT_MUTATION` | — |
| `/admin/notifications/[id]` | *(inline page)* | `admin/AdminRightPanelProvider`, `ui/SafeMarkdown`, … | `GET_NOTIFICATION_BY_ID`, `GET_ARTICLE`, `PUBLISH_NOTIFICATION_MUTATION`, `REJECT_NOTIFICATION_MUTATION`, `GENERATE_CONTENT_MUTATION`, `UPDATE_NOTIFICATION_SEO_MUTATION` | — |
| `/admin/organisations` | `OrganisationsClient` (local) | `OrganisationWizardPanel`, `BulkUploadPanel`, `OrganisationDiscoverPanel` (dynamic) | Client: `GET_ORGANISATIONS`, `CREATE_ORGANISATION_MUTATION`, `UPDATE_ORGANISATION_MUTATION`, `DELETE_ORGANISATION_MUTATION`, `DELETE_ALL_ORGANISATIONS_MUTATION`, `TRIGGER_CRAWL_MUTATION`, `DISCOVER_CRAWL_URL_MUTATION`, `SUGGEST_ORGANISATION_HUB_MUTATION`, `BULK_MAP_ORGANISATION_HUBS_MUTATION`; `BulkUploadPanel`: `GET_HUBS`, `GET_IMPORT_JOB`, `PREVIEW_ORGANISATION_IMPORT_MUTATION`, `CONFIRM_ORGANISATION_IMPORT_MUTATION`; `OrganisationDiscoverPanel`: `DISCOVER_CRAWL_URL_MUTATION`, `RUN_DEEP_CRAWL_MUTATION` | — |
| `/admin/organisations/[id]` | *(inline page)* | `OrganisationPagesPanel`, `OrganisationWizardPanel`, `DeleteOrganisationPanel` (dynamic) | `GET_ORGANISATION`, `GET_CRAWL_LOGS`, `GET_NOTIFICATIONS`, `GET_ORGANISATION_PAGES`, `TRIGGER_CRAWL_MUTATION`, `UPDATE_ORGANISATION_MUTATION`, `DELETE_ORGANISATION_MUTATION`, `DISCOVER_CRAWL_URL_MUTATION`, `SUGGEST_ORGANISATION_HUB_MUTATION`; panel duplicates `GET_ORGANISATION_PAGES` | — |
| `/admin/organisations/[id]/resources` | *(inline page)* | `admin/ResourcesTable` | Page: `GET_ORGANISATION`; table uses org-scoped data from parent query (table’s global ops on `/admin/resources` only) | — |
| `/admin/organisations/[id]/resources/[resourceId]` | — | `admin/ResourceDetailView` | `GET_ORGANISATION_RESOURCE`, `REEXTRACT_ORGANISATION_RESOURCE_MUTATION` | — |
| `/admin/pipeline` | `PipelineClient` (local) | *(UI shells)* | `GET_PIPELINE_KPIS`, `GET_PIPELINE_TRACES` | — |
| `/admin/red-flags` | `RedFlagsClient` (local) | *(UI shells)* | `GET_RED_FLAG_STATS`, `GET_NOTIFICATIONS`, `REGENERATE_RED_FLAG_NOTIFICATION_MUTATION`, `BULK_REGENERATE_RED_FLAG_NOTIFICATIONS_MUTATION`, `RESOLVE_RED_FLAG_MUTATION`, `FLAG_NOTIFICATION_YELLOW_MUTATION`, `FLAG_NOTIFICATION_RED_MUTATION` | — |
| `/admin/red-flags/[id]/diff` | `NotificationDiffClient` (local) | *(no `@/components/admin`; inline UI)* | `GET_NOTIFICATION_VERSION_DIFF`, `REGENERATE_RED_FLAG_NOTIFICATION_MUTATION`, `RESOLVE_RED_FLAG_MUTATION`, `FLAG_NOTIFICATION_YELLOW_MUTATION`, `FLAG_NOTIFICATION_RED_MUTATION` | — |
| `/admin/resources` | — | `admin/ResourcesTable` | `GET_ALL_ORGANISATION_RESOURCES`, `GET_ORGANISATION_RESOURCE_IDS`, `DELETE_ORGANISATION_RESOURCES_MUTATION` | — |
| `/admin/settings` | `SettingsClient` (local) | `admin/AdminRightPanelProvider` | `GET_SETTINGS`, `UPDATE_SETTINGS_MUTATION`, `RESET_SETTINGS_MUTATION`, `TEST_LLM_PROVIDER_MUTATION`, `STOP_ALL_TASKS_AND_RESET_WORKERS_MUTATION` | — |
| `/admin/sources` | redirect | → `/admin/organisations` | — | — |
| `/admin/sources/[id]` | redirect | → `/admin/organisations/{id}` | — | — |
| `/admin/student-kpis` | `StudentKpiClient` (local) | `admin/kpi/KpiPageShell` | `GET_STUDENT_SUCCESS_KPIS` | — |
| `/admin/tasks` | *(inline page)* | `admin/tasks/TasksTable`; `CreateTaskPanel`, `EditTaskPanel` (dynamic) | Page: `GET_SCHEDULED_TASKS`, `GET_CRAWLER_STATS`, `TOGGLE_SCHEDULED_TASK_MUTATION`, `RUN_SCHEDULED_TASK_MUTATION`, `DELETE_SCHEDULED_TASK_MUTATION`, `CREATE_REGENERATE_TASK_MUTATION`, `STOP_ALL_TASKS_AND_RESET_WORKERS_MUTATION`; panels: `CREATE_SCHEDULED_TASK_MUTATION`, `GET_SCHEDULED_TASK_DETAIL`, `UPDATE_SCHEDULED_TASK_MUTATION`, `GET_ORGANISATION_STATES`, `GET_ORGANISATIONS` | — *(adhoc `POST` to `/graphql` for `organisation(id)` when deep-linking org IDs — not a named export)* |
| `/admin/tasks/[id]` | *(inline page)* | `tasks/TaskRunHistory`, `TaskPagesResourcesTable`, `TaskCreateForm`, `TaskDetailRightPanel` | Page: `GET_SCHEDULED_TASK_DETAIL`, `GET_TASK_RUNS`, `TOGGLE_SCHEDULED_TASK_MUTATION`, `RUN_SCHEDULED_TASK_MUTATION`, `DELETE_SCHEDULED_TASK_MUTATION`, `UPDATE_SCHEDULED_TASK_MUTATION`; `TaskPagesResourcesTable`: `GET_SCHEDULED_TASK_DISCOVERY_PAGES`, `REEXTRACT_TASK_PAGES_MUTATION`, `RUN_SCHEDULED_TASK_MUTATION`, `TRIGGER_CRAWL_MUTATION`; `TaskCreateForm`: `GET_ORGANISATION_STATES` | — |
| `/admin/tasks/runs/[id]` | *(inline page)* | `admin/tasks/TaskTargetList` | `GET_SCHEDULED_TASK_RUN`, `GET_SCHEDULED_TASK_DISCOVERY_PAGES` | — |
| `/admin/technical-kpis` | `TechnicalKpiClient` (local) | `admin/kpi/KpiPageShell` | `GET_TECHNICAL_KPIS` | — |
| `/admin/users` | `UsersClient` (local) | `admin/users/UsersTable`, `ManageUserRolePanel` (dynamic) | `GET_USERS`; panel: `UPDATE_USER_ROLE_MUTATION` | — |
| `/admin/visitors` | `VisitorsClient` (local) | *(UI shells)* | — | `GET /api/analytics/visitors?timeframe=…` |

**Notes**
- Local `*Client.tsx` under `app/admin/` is the page shell when present; `@/components` lists the main feature components (plus one-level dynamic panels).
- GraphQL names are only documented exports matching `GET_*` / `*_MUTATION` (some live in `@/lib/graphql/admin`, `intelligence`, `notifications`, `crawler`, not only `queries.ts`).
- **REST-only admin surfaces:** `/admin/changes`, `/admin/visitors`, `/admin/docker_logs` (plus SSE on the same `/api/docker/…` routes).

