import type { Page } from "@playwright/test";
import {
  WORST_CASE_COMPANIES,
  WORST_CASE_FORGE_HEALTH,
  WORST_CASE_FORGE_SETTINGS,
  WORST_CASE_JOB_DETAIL,
  WORST_CASE_JOBS,
  WORST_CASE_MONITORING_RUNS,
  WORST_CASE_NOTIFICATION_LOGS,
  WORST_CASE_OUTBOX,
  WORST_CASE_OVERVIEW,
  WORST_CASE_PROFILE,
  WORST_CASE_RUN_DETAIL,
  WORST_CASE_RUN_PROGRESS_COMPLETED,
  WORST_CASE_RUN_SUMMARY,
  WORST_CASE_RUNS,
  WORST_CASE_SETTINGS,
} from "../src/lib/test-fixtures/worst-case";

export async function installApiMocks(page: Page) {
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    const method = req.method();

    const json = (data: unknown, status = 200) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify(data),
      });

    // Auth
    if (path === "/api/v1/auth/me") {
      return json({
        id: 1,
        username: "admin",
        is_active: true,
        last_login_at: "2026-11-28T03:00:00Z",
        created_at: "2026-01-01T00:00:00Z",
      });
    }
    if (path === "/api/v1/auth/login" && method === "POST") {
      return json({ status: "ok" });
    }
    if (path === "/api/v1/auth/logout" && method === "POST") {
      return json({ status: "ok" });
    }

    // Monitoring
    if (path === "/api/v1/monitoring/overview") {
      return json(WORST_CASE_OVERVIEW);
    }
    if (path === "/api/v1/monitoring/runs") {
      return json(WORST_CASE_MONITORING_RUNS);
    }

    // Jobs
    if (path === "/api/v1/jobs") {
      return json({
        items: WORST_CASE_JOBS,
        total: WORST_CASE_JOBS.length,
        limit: 30,
        offset: 0,
      });
    }
    if (/^\/api\/v1\/jobs\/\d+$/.test(path)) {
      return json(WORST_CASE_JOB_DETAIL);
    }
    if (path.startsWith("/api/v1/jobs/") && method === "POST") {
      return json({ queued: 1, scored: 1, sent: 1, failed: 0 });
    }

    // Companies
    if (path === "/api/v1/companies" && method === "GET") {
      return json(WORST_CASE_COMPANIES);
    }
    if (path === "/api/v1/companies" && method === "POST") {
      return json({ ...WORST_CASE_COMPANIES[1], id: 99, name: "New Test Corp" }, 201);
    }
    if (/^\/api\/v1\/companies\/\d+\/runs$/.test(path)) {
      return json(WORST_CASE_MONITORING_RUNS);
    }
    if (/^\/api\/v1\/companies\/\d+$/.test(path) && method === "GET") {
      return json(WORST_CASE_COMPANIES[0]);
    }
    if (/^\/api\/v1\/companies\/\d+/.test(path)) {
      return json({ status: "ok" });
    }

    // Notifications
    if (path === "/api/v1/notifications/outbox") {
      return json(WORST_CASE_OUTBOX);
    }
    if (path === "/api/v1/notifications/logs") {
      return json(WORST_CASE_NOTIFICATION_LOGS);
    }
    if (path.startsWith("/api/v1/notifications/") && method === "POST") {
      return json({ sent: true, status: "sent", detail: "Test message sent" });
    }

    // Settings
    if (path === "/api/v1/settings") {
      return json(WORST_CASE_SETTINGS);
    }

    // Forge APIs (/api/v1/forge/*)
    if (path === "/api/v1/forge/health") {
      return json(WORST_CASE_FORGE_HEALTH);
    }
    if (path === "/api/v1/forge/settings") {
      return json(WORST_CASE_FORGE_SETTINGS);
    }
    if (path === "/api/v1/forge/profiles") {
      return json({ profiles: [WORST_CASE_PROFILE] });
    }
    if (path === "/api/v1/forge/profile") {
      return json(WORST_CASE_PROFILE);
    }
    if (path === "/api/v1/forge/runs" && method === "GET") {
      return json({
        runs: WORST_CASE_RUNS,
        summary: WORST_CASE_RUN_SUMMARY,
      });
    }
    if (path === "/api/v1/forge/runs/run_ultra_long_id_01/progress") {
      return json(WORST_CASE_RUN_PROGRESS_COMPLETED);
    }
    if (path === "/api/v1/forge/runs/run_ultra_long_id_01/diff") {
      return json({ diff: "+ Added OpenTelemetry\n- Previous line" });
    }
    if (path === "/api/v1/forge/runs/run_ultra_long_id_01" && method === "GET") {
      return json(WORST_CASE_RUN_DETAIL);
    }
    if (path.startsWith("/api/v1/forge/runs/") && method === "DELETE") {
      return json({ status: "deleted", run_id: "run_ultra_long_id_01" });
    }
    if (path.startsWith("/api/v1/forge/")) {
      return json({ status: "ok" });
    }

    return json({});
  });
}
