import { expect, test } from "@playwright/test";
import { ACCOUNTS, apiLogin, bearer, login } from "./helpers";

test("management analytics dashboards and report center load live scoped data", async ({ browser, request }) => {
  test.setTimeout(180_000);

  const context = await browser.newContext();
  const page = await context.newPage();

  try {
    const token = await apiLogin(request, ACCOUNTS.admin);
    const dashboardResponse = await request.get("/api/v1/analytics/v2/dashboards/platform/", {
      headers: bearer(token),
    });
    expect(dashboardResponse.ok(), `Dashboard failed: ${await dashboardResponse.text()}`).toBeTruthy();
    const dashboard = await dashboardResponse.json();
    expect(Array.isArray(dashboard.kpis)).toBeTruthy();
    expect(Array.isArray(dashboard.charts)).toBeTruthy();
    expect(Array.isArray(dashboard.tables)).toBeTruthy();

    const reportsResponse = await request.get("/api/v1/analytics/v2/reports/", {
      headers: bearer(token),
    });
    expect(reportsResponse.ok(), `Report list failed: ${await reportsResponse.text()}`).toBeTruthy();
    const reports = await reportsResponse.json();
    expect(reports.length).toBeGreaterThan(0);

    await login(page, ACCOUNTS.admin);
    await page.goto("/admin/analytics");
    await expect(page.getByRole("heading", { name: "Platform analytics", level: 1 })).toBeVisible();
    await expect(page.getByText("Start date")).toBeVisible();

    await page.goto("/admin/reports");
    await expect(page.getByRole("heading", { name: "Report center", level: 1 })).toBeVisible();
    await expect(page.getByText("Metric definitions")).toBeVisible();

    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export" }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toMatch(/^[a-z_]+-report\.csv$/);
  } finally {
    await context.close();
  }
});
