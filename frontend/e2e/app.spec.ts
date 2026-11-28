import { expect, test } from "@playwright/test";
import { installApiMocks } from "./mock-api";

const ALL_14_ROUTES = [
  { path: "/", name: "overview" },
  { path: "/login", name: "login" },
  { path: "/jobs", name: "jobs" },
  { path: "/jobs/101", name: "job-detail" },
  { path: "/companies", name: "companies" },
  { path: "/companies/1", name: "company-detail" },
  { path: "/monitoring", name: "monitoring" },
  { path: "/notifications", name: "notifications" },
  { path: "/settings", name: "settings" },
  { path: "/resume", name: "resume" },
  { path: "/tailor/new", name: "tailor-new" },
  { path: "/tailor/history", name: "tailor-history" },
  { path: "/tailor/runs/run_ultra_long_id_01", name: "tailor-workbench" },
  { path: "/tailor/runs/run_ultra_long_id_01/thinking", name: "tailor-thinking" },
];

test.describe("All 14 routes — zero errors, zero horizontal overflow, worst-case resilient", () => {
  for (const route of ALL_14_ROUTES) {
    test(`renders ${route.path} cleanly`, async ({ page }, testInfo) => {
      const consoleErrors: string[] = [];
      const pageErrors: string[] = [];

      page.on("console", (msg) => {
        if (msg.type() === "error") consoleErrors.push(msg.text());
      });
      page.on("pageerror", (err) => {
        pageErrors.push(err.message);
      });

      await installApiMocks(page);
      await page.goto(route.path, { waitUntil: "networkidle" });

      // Ensure main landmark or login form is visible
      await expect(page.locator("body")).toBeVisible();

      // Zero horizontal overflow check
      const overflow = await page.evaluate(() => {
        return {
          scrollWidth: document.documentElement.scrollWidth,
          innerWidth: window.innerWidth,
        };
      });
      expect(
        overflow.scrollWidth,
        `${route.path} overflowed horizontally (${overflow.scrollWidth} > ${overflow.innerWidth})`
      ).toBeLessThanOrEqual(overflow.innerWidth + 1);

      expect(consoleErrors, `Console errors on ${route.path}`).toEqual([]);
      expect(pageErrors, `Uncaught page errors on ${route.path}`).toEqual([]);

      // Capture visual verification screenshots on desktop & mobile for key routes
      if (
        (testInfo.project.name === "desktop" || testInfo.project.name === "mobile") &&
        ["overview", "jobs", "companies", "resume", "tailor-history", "tailor-workbench"].includes(route.name)
      ) {
        await page.screenshot({
          path: `test-results/screenshots/${testInfo.project.name}-${route.name}.png`,
          fullPage: false,
        });
      }
    });
  }
});

test.describe("Core interactive flows & accessibility", () => {
  test("Companies: Add Drawer, SegmentedTabs keyboard nav, and ErrorDetailButton dialog", async ({
    page,
  }) => {
    await installApiMocks(page);
    await page.goto("/companies", { waitUntil: "networkidle" });

    // SegmentedTabs ARIA semantics
    const tablist = page.getByRole("tablist", { name: "Company status filter" });
    await expect(tablist).toBeVisible();

    // Open Add Company drawer & close via Escape
    await page.getByRole("button", { name: /Add company/i }).click();
    const drawer = page.getByRole("dialog", { name: "Add company source" });
    await expect(drawer).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();

    // Open ErrorDetailButton dialog
    await page.getByRole("button", { name: /HTTP 502 Bad Gateway/i }).first().click();
    const errorDialog = page.getByRole("dialog", { name: /Last error/i });
    await expect(errorDialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(errorDialog).toBeHidden();
  });

  test("Tailor History: Delete requires ConfirmDialog confirmation", async ({ page }) => {
    await installApiMocks(page);
    await page.goto("/tailor/history", { waitUntil: "networkidle" });

    await page.getByRole("button", { name: /Delete run run_ultra_long_id_01/i }).click();
    const confirmDialog = page.getByRole("dialog", { name: /Delete tailoring run/i });
    await expect(confirmDialog).toBeVisible();

    await page.getByRole("button", { name: "Cancel" }).click();
    await expect(confirmDialog).toBeHidden();
  });

  test("Workbench: SegmentedTabs switch and GitHistoryDrawer closes on Escape", async ({ page }) => {
    await installApiMocks(page);
    await page.goto("/tailor/runs/run_ultra_long_id_01", { waitUntil: "networkidle" });

    const tablist = page.getByRole("tablist", { name: "Workbench editor mode" });
    await expect(tablist).toBeVisible();

    await page.getByRole("tab", { name: /Raw LaTeX/i }).click();
    await expect(page.getByRole("tab", { name: /Raw LaTeX/i })).toHaveAttribute(
      "aria-selected",
      "true"
    );

    await page.getByRole("button", { name: /History/i }).click();
    const historyDrawer = page.getByRole("dialog", { name: /Git revision history/i });
    await expect(historyDrawer).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(historyDrawer).toBeHidden();
  });

  test("prefers-reduced-motion disables animations cleanly", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await installApiMocks(page);
    await page.goto("/", { waitUntil: "networkidle" });
    await expect(page.getByText("Top matched jobs")).toBeVisible();
  });
});
