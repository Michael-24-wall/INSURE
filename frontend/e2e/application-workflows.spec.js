import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { backendDir } from "./backend-config.mjs";
import { newLoggedInPage } from "./helpers";

const accounts = JSON.parse(
  readFileSync(path.join(backendDir, ".test-accounts.e2e.json"), "utf8")
).accounts.filter((account) => account.password);

const views = [
  { key: "customer", label: "Customer", path: "/app/application-workflows" },
  { key: "insurer_admin", label: "Insurer admin", path: "/provider/application-workflows" },
  { key: "broker", label: "Broker", path: "/broker/application-workflows" },
  { key: "admin", label: "Platform admin", path: "/admin/application-workflows" },
];

for (const view of views) {
  test(`${view.label} can open the shared application workspace`, async ({ browser }) => {
    const account = accounts.find((item) => item.key === view.key);
    expect(account, `Missing ${view.key} test account`).toBeTruthy();

    const session = await newLoggedInPage(browser, account);
    await session.page.goto(view.path);
    await expect(session.page.getByRole("heading", { name: "Insurance applications", level: 1 })).toBeVisible();
    await expect(session.page.getByRole("link", { name: "Shared applications", exact: true })).toBeVisible();
    await expect(session.page.getByRole("tab", { name: "Legacy motor applications" })).toBeVisible();
    await session.context.close();
  });
}
