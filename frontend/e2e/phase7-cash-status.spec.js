import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { backendDir } from "./backend-config.mjs";
import { newLoggedInPage } from "./helpers";

const accounts = JSON.parse(
  readFileSync(path.join(backendDir, ".test-accounts.e2e.json"), "utf8")
).accounts.filter((account) => account.password);

const views = [
  { key: "customer", label: "Customer" },
  { key: "insurer_admin", label: "Insurer admin" },
  { key: "admin", label: "Platform admin" },
];

for (const view of views) {
  test(`${view.label} can open the cash status view`, async ({ browser }) => {
    const account = accounts.find((item) => item.key === view.key);
    expect(account, `Missing ${view.key} test account`).toBeTruthy();

    const session = await newLoggedInPage(browser, account);
    await session.page.goto("/finance/cash-status");
    await expect(session.page.getByRole("main").getByRole("heading", { name: "Cash status", level: 2, exact: true })).toBeVisible();
    await expect(session.page.getByText("Cash status only")).toBeVisible();
    await expect(session.page.getByRole("heading", { name: "Premium cash status" })).toBeVisible();
    await expect(session.page.getByRole("link", { name: "Cash status", exact: true })).toBeVisible();
    await session.context.close();
  });
}
