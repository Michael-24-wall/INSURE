import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { backendDir } from "./backend-config.mjs";
import { newLoggedInPage } from "./helpers";

const accounts = JSON.parse(
  readFileSync(path.join(backendDir, ".test-accounts.e2e.json"), "utf8")
).accounts.filter((account) => account.password);

const views = [
  { key: "insurer_admin", label: "Insurer admin", path: "/provider/underwriting", heading: "Underwriting queue", nav: "Underwriting" },
  { key: "customer", label: "Customer", path: "/app/underwriting", heading: "My underwriting", nav: "Underwriting" },
  { key: "broker", label: "Broker", path: "/broker/underwriting", heading: "Broker underwriting", nav: "Underwriting" },
  { key: "admin", label: "Platform admin", path: "/admin/underwriting", heading: "Underwriting oversight", nav: "Underwriting oversight" },
];

for (const view of views) {
  test(`${view.label} can open the underwriting workspace`, async ({ browser }) => {
    const account = accounts.find((item) => item.key === view.key);
    expect(account, `Missing ${view.key} test account`).toBeTruthy();

    const session = await newLoggedInPage(browser, account);
    await session.page.goto(view.path);
    await expect(session.page.getByRole("heading", { name: view.heading, level: 1 })).toBeVisible();
    await expect(session.page.getByRole("link", { name: view.nav, exact: true })).toBeVisible();
    await session.context.close();
  });
}
